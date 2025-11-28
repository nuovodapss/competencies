# =====================================================================
# 7_🧪 Simulatore Nuovo Reparto — Pareto + Analisi Donor per Reparto
# =====================================================================

import os, random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


# --------------------------------------------------------------
# CONFIG
# --------------------------------------------------------------
st.set_page_config(
    page_title="Nuovo Reparto — Pareto & Donor Analysis",
    page_icon="🧠",
    layout="wide"
)
st.title("🧬 Simulatore Apertura Nuovo Reparto — Pareto & Analisi per Reparto Donor")


# --------------------------------------------------------------
# CARICAMENTO DATI
# --------------------------------------------------------------
file = st.sidebar.file_uploader("Carica Excel competenze", type=["xlsx"])
env  = os.getenv("EXCEL_PATH", "")

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())

# --------------------------------------------------------------
# DIMENSIONI DPS
# --------------------------------------------------------------
DEFAULT_DPS = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale"
]

st.sidebar.subheader("📌 Dimensioni DPS da usare")
enable_select = st.sidebar.checkbox("Seleziona DPS manualmente", False)

if enable_select:
    DPS = st.sidebar.multiselect(
        "Scegli dimensioni:",
        DEFAULT_DPS,
        default=DEFAULT_DPS
    )
else:
    DPS = DEFAULT_DPS

if len(DPS) == 0:
    st.error("Devi selezionare almeno una dimensione DPS.")
    st.stop()

# --------------------------------------------------------------
# PARAMETRI SIMULAZIONE
# --------------------------------------------------------------
st.sidebar.header("⚙ Parametri simulazione")

structures = sorted(df_dims["Struttura"].dropna().unique())
donor = st.sidebar.multiselect("Reparti DONOR (da cui pescare)", structures, default=structures)

pool = df_dims[df_dims["Struttura"].isin(donor)].copy()
if pool.empty:
    st.error("Nessun infermiere nei reparti DONOR selezionati.")
    st.stop()

IDs = list(pool["ID"].unique())

n_sel = st.sidebar.slider("N infermieri da trasferire", 1, len(IDs), min(8, len(IDs)))
ITER  = st.sidebar.slider("Iterazioni Monte Carlo", 500, 20000, 6000, 500)

go = st.sidebar.button("🚀 Avvia simulazione Pareto")
if not go:
    st.stop()

# --------------------------------------------------------------
# CLUSTERIZZAZIONE (per PIE e cluster per reparto)
# --------------------------------------------------------------
cluster_out = run_clustering(df_dims.copy(), DPS)
df_dims["Cluster"] = cluster_out["labels"]
pool = df_dims[df_dims["Struttura"].isin(donor)].copy()  # rifaccio pool per includere "Cluster"

# --------------------------------------------------------------
# MONTE CARLO + PARETO
# --------------------------------------------------------------
baseline = pool[DPS].mean().mean()
solutions = []

prog = st.progress(0.0)
for i in range(ITER):
    k = max(1, int(random.uniform(0.7, 1.3) * n_sel))
    sub = set(random.sample(IDs, k))

    sel = pool[pool["ID"].isin(sub)]
    rem = pool[~pool["ID"].isin(sub)]

    gain = sel[DPS].mean().mean()
    loss = max(0, baseline - rem[DPS].mean().mean())

    solutions.append((gain, loss, sub))
    prog.progress((i + 1) / ITER)

def dominated(a, b):
    """Ritorna True se b domina a (Gain>= e Loss<=, almeno uno stretto)."""
    return (b[0] >= a[0] and b[1] <= a[1]) and (b[0] > a[0] or b[1] < a[1])

pareto = [s for s in solutions if not any(dominated(s, p) for p in solutions if p != s)]
df_pareto = pd.DataFrame(
    [{"Gain": g, "Loss": l, "IDs": ids} for g, l, ids in pareto]
)

# --------------------------------------------------------------
# SELEZIONE TOP SCENARI (max 3)
# --------------------------------------------------------------
gain_best = max(pareto, key=lambda s: s[0])
bal_best  = sorted(pareto, key=lambda s: abs(s[0] - baseline))[0]
loss0     = [p for p in pareto if p[1] == 0][:1]

def freeze(sol):
    return (round(sol[0], 4), round(sol[1], 4), frozenset(sol[2]))

candidates = [freeze(gain_best), freeze(bal_best)] + [freeze(p) for p in loss0]
unique = list(dict.fromkeys(candidates))[:3]   # dedup + max 3
TOP = [(g, l, set(ids)) for (g, l, ids) in unique]

# --------------------------------------------------------------
# 1) SCATTER PARETO
# --------------------------------------------------------------
st.header("📈 Pareto Frontier — scenari ottimali")

scatter = (
    alt.Chart(df_pareto)
    .mark_circle(size=200, stroke="black")
    .encode(
        x=alt.X("Gain:Q", title="Gain medio DPS nuovo reparto"),
        y=alt.Y("Loss:Q", title="Loss media DPS reparti donor"),
        tooltip=["Gain", "Loss"]
    )
)
st.altair_chart(scatter, use_container_width=True)

# --------------------------------------------------------------
# 2) TABELLA SCENARI
# --------------------------------------------------------------
st.subheader("📊 Scenari selezionati (Top Pareto)")

tbl = pd.DataFrame(
    [{"Scenario": i + 1, "Gain": g, "Loss": l, "Team": len(ids)}
     for i, (g, l, ids) in enumerate(TOP)]
)
st.dataframe(tbl, use_container_width=True)

# --------------------------------------------------------------
# SWITCH VISUAL DPS
# --------------------------------------------------------------
st.subheader("🔍 Modalità visualizzazione competenze")
view_mode = st.radio(
    "Come visualizzare le DPS?",
    ["🔷 Barre Pre/Post/Nuovo (Nuovo reparto)", "🟥🟨🟩 Heatmap Pre/Post/Nuovo"],
    index=1
)

# --------------------------------------------------------------
# FUNZIONE PER BARRE AFFIANCATE (NON STACKED) STILE ESEMPIO
# --------------------------------------------------------------
def bar_pre_post(df_vals, y_label="DPS", title=""):
    """
    df_vals: DataFrame con colonne [y_label, 'Pre', 'Post']
    """
    long = df_vals.melt(y_label, var_name="Stato", value_name="Valore")

    chart = (
        alt.Chart(long)
        .mark_bar(stroke="black", strokeWidth=1)
        .encode(
            x=alt.X("Valore:Q", title="Valore medio (0–100)", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y(f"{y_label}:N", sort=df_vals[y_label].tolist()),
            color=alt.Color("Stato:N"),
            xOffset="Stato:N




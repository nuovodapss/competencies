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
            xOffset="Stato:N",  # BARRE AFFIANCATE
            tooltip=[y_label, "Stato", "Valore"]
        )
        .properties(title=title, height=40 * len(df_vals))
    )
    return chart

# --------------------------------------------------------------
# 3) LOOP SCENARI — NUOVO REPARTO + ANALISI PER REPARTO DONOR
# --------------------------------------------------------------
for idx, (gain, loss, team_ids) in enumerate(TOP, start=1):

    st.markdown("---")
    st.markdown(f"## 🔥 Scenario {idx} — Gain: **{gain:.1f}** | Loss: **{loss:.1f}** | Team: **{len(team_ids)}**")

    sel = pool[pool["ID"].isin(team_ids)]
    rem = pool[~pool["ID"].isin(team_ids)]

    # === NUOVO REPARTO: PRE / POST / NUOVO su TUTTI I DONOR ===
    pre_all  = pool[DPS].mean()
    post_all = rem[DPS].mean()
    new_all  = sel[DPS].mean()

    df_dps = pd.DataFrame({
        "DPS": DPS,
        "Pre": pre_all.values,
        "Post": post_all.values,
        "Nuovo": new_all.values
    })

    col1, col2 = st.columns([2, 1])

    with col1:
        st.markdown("### 🧩 Competenze Nuovo Reparto (aggregato su tutti i donor)")

        if view_mode.startswith("🔷"):
            long = df_dps.melt("DPS", var_name="Stato", value_name="Valore")

            chart = (
                alt.Chart(long)
                .mark_bar(stroke="black", strokeWidth=1)
                .encode(
                    y=alt.Y("DPS:N", sort=DPS),
                    x=alt.X("Valore:Q", title="Valore medio (0–100)", scale=alt.Scale(domain=[0, 100])),
                    color=alt.Color("Stato:N", scale=alt.Scale(
                        domain=["Pre", "Post", "Nuovo"],
                        range=["#d7191c", "#fdae61", "#1a9641"]  # rosso → arancio → verde
                    )),
                    xOffset="Stato:N",
                    tooltip=["DPS", "Stato", "Valore"]
                )
                .properties(height=45 * len(DPS))
            )
            st.altair_chart(chart, use_container_width=True)
        else:
            # Heatmap stile rosso→verde
            mat = df_dps.set_index("DPS")[["Pre", "Post", "Nuovo"]]
            st.dataframe(
                mat.style.background_gradient(cmap="RdYlGn"),
                use_container_width=True
            )

    with col2:
        st.markdown("### 🧬 Cluster mix Nuovo Reparto (team selezionato)")
        pie_data = sel["Cluster"].value_counts(normalize=True).reset_index()
        pie_data.columns = ["Cluster", "Perc"]

        if len(pie_data) == 0:
            st.info("Nessun cluster disponibile (team vuoto).")
        else:
            pie = (
                alt.Chart(pie_data)
                .mark_arc(stroke="black", strokeWidth=1)
                .encode(
                    theta="Perc:Q",
                    color="Cluster:N",
                    tooltip=["Cluster", "Perc"]
                )
                .properties(width=250, height=250)
            )
            st.altair_chart(pie, use_container_width=True)

    # ----------------------------------------------------------
    # ANALISI PER REPARTO DONOR (menu a tendina)
    # ----------------------------------------------------------
    st.markdown("### 🏥 Analisi per singolo reparto DONOR")

    donor_list = sorted(pool["Struttura"].dropna().unique())
    selected_rep = st.selectbox(
        "Seleziona reparto donor da analizzare",
        donor_list,
        key=f"rep_select_{idx}"
    )

    rep_base = pool[pool["Struttura"] == selected_rep]
    rep_pre  = rep_base[DPS].mean()
    rep_post = rep_base[~rep_base["ID"].isin(team_ids)][DPS].mean()

    # 1) BARRE PRE vs POST per DPS in quel reparto
    st.markdown(f"#### 📊 Competenze DPS nel reparto **{selected_rep}** (Pre vs Post)")

    rep_vals = pd.DataFrame({
        "DPS": DPS,
        "Pre": rep_pre.values,
        "Post": rep_post.values
    })
    chart_rep = bar_pre_post(rep_vals, y_label="DPS", title=f"Reparto {selected_rep} — Pre vs Post")
    st.altair_chart(chart_rep, use_container_width=True)

    # 2) LOSS PER DPS (pre - post) per quel reparto
    st.markdown("#### 📉 Loss DPS nel reparto selezionato (punti 0–100 persi)")

    loss_rep = rep_pre - rep_post
    df_loss_rep = pd.DataFrame({"DPS": DPS, "Loss": loss_rep.values})

    chart_loss = (
        alt.Chart(df_loss_rep)
        .mark_bar(stroke="black", strokeWidth=1)
        .encode(
            x=alt.X("Loss:Q", title="Punti persi (Pre - Post)"),
            y=alt.Y("DPS:N", sort=DPS),
            color=alt.Color("Loss:Q", scale=alt.Scale(scheme="Reds")),
            tooltip=["DPS", "Loss"]
        )
        .properties(height=40 * len(DPS))
    )
    st.altair_chart(chart_loss, use_container_width=True)

    # 3) CLUSTER MIX PRE vs POST nel reparto selezionato (barre affiancate)
    st.markdown("#### 🧬 Cluster mix reparto (Pre vs Post)")

    pre_cl = rep_base["Cluster"].value_counts(normalize=True) * 100
    post_cl = rep_base[~rep_base["ID"].isin(team_ids)]["Cluster"].value_counts(normalize=True) * 100

    clusters_all = sorted(set(pre_cl.index).union(post_cl.index))
    df_cl = pd.DataFrame({
        "Cluster": clusters_all,
        "Pre": [pre_cl.get(c, 0) for c in clusters_all],
        "Post": [post_cl.get(c, 0) for c in clusters_all]
    })

    df_cl_long = df_cl.melt("Cluster", var_name="Stato", value_name="Perc")

    chart_cl = (
        alt.Chart(df_cl_long)
        .mark_bar(stroke="black", strokeWidth=1)
        .encode(
            x=alt.X("Perc:Q", title="% sul reparto", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Cluster:N"),
            color=alt.Color("Stato:N"),
            xOffset="Stato:N",  # BARRE AFFIANCATE per cluster
            tooltip=["Cluster", "Stato", "Perc"]
        )
        .properties(height=40 * len(clusters_all))
    )
    st.altair_chart(chart_cl, use_container_width=True)

    # ----------------------------------------------------------
    # CRUSCOTTO LOSS TUTTI I REPARTI DONOR (per questo scenario)
    # ----------------------------------------------------------
    st.markdown("### 📊 Cruscotto Loss per TUTTI i reparti Donor (scenario corrente)")

    rows = []
    for rep in donor_list:
        base = pool[pool["Struttura"] == rep]
        pre_rep = base[DPS].mean()
        post_rep = base[~base["ID"].isin(team_ids)][DPS].mean()
        loss_vec = pre_rep - post_rep
        rows.append([rep] + list(loss_vec.values))

    df_loss_all = pd.DataFrame(rows, columns=["Reparto"] + DPS)
    df_loss_all = df_loss_all.set_index("Reparto")

    st.dataframe(
        df_loss_all.style.background_gradient(cmap="Reds"),
        use_container_width=True
    )

    st.caption("Colore più rosso = maggiore perdita di punti DPS (0–100) nel reparto.")



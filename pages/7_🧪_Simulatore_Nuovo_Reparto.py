# --------------------------------------------------------------
# 7_🧪_Simulatore_Nuovo_Reparto.py
# Scenario Planner apertura nuovo reparto (versione ridotta a sole dimensioni DPS)
#
# RIMOSSE le competenze singole → l’algoritmo ottimizza
# sulle 8 dimensioni teoriche DPS direttamente.
#
# OUTPUT:
# 1) KPI Gain / Loss / Score
# 2) Grafico IMPATTO per reparto (Pre vs Post) — Barre affiancate
# 3) Cluster mix Pre / Post / Nuovo reparto (Stacked 100%)
# 4) Analisi dimensioni DPS Pre/Post/Nuovo reparto → Barre affiancate
# 5) Tabella infermieri selezionati
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

# --------------------------------------------------------------
# CONFIG UI
# --------------------------------------------------------------
st.set_page_config(page_title="🧪 Simulatore Nuovo Reparto", page_icon="🧪", layout="wide")
st.title("🧪 Simulatore apertura Nuovo Reparto — Scenario Planner")

st.caption("Versione ottimizzata sulle **dimensioni DPS**, senza selezione singole competenze.")

DIMENSIONS_ORDER = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]

BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#ffffbf", "#1a9641"])

# --------------------------------------------------------------
# CARICAMENTO DATI
# --------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🔌 Sorgente dati")
    uploaded = st.file_uploader("Carica Excel", type=["xlsx"])
    excel_env = os.getenv("EXCEL_PATH", "").strip()

if excel_env:
    raw_df = pd.read_excel(excel_env)
else:
    raw_df = pd.read_excel(uploaded) if uploaded else None

if raw_df is None:
    st.warning("Carica un file o imposta EXCEL_PATH.")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(raw_df.copy())

strutture = sorted(df_dims["Struttura"].unique())

# --------------------------------------------------------------
# SIDEBAR PARAMETRI SCENARIO
# --------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🎯 Parametri scenario")

    strutture_sel = st.multiselect("Reparti origine", strutture, default=strutture)

    dims_sel = st.multiselect(
        "Dimensioni DPS da considerare",
        DIMENSIONS_ORDER,
        default=DIMENSIONS_ORDER
    )

    pool = df_dims[df_dims["Struttura"].isin(strutture_sel)]
    n_pool = len(pool)

    n_select = st.slider("Infermieri da spostare", 1, max(1, n_pool), min(5, n_pool))
    lambda_loss = st.slider("Peso Loss (λ)", 0.0, 2.0, 1.0, 0.1)

    run = st.button("Calcola scenario", type="primary")

if not run:
    st.info("Imposta i parametri e premi **Calcola scenario**")
    st.stop()

# ==============================================================
# 🔥 ALGORITMO GREEDY (solo sulle DIMENSIONI)
# ==============================================================

baseline_global = pool[dims_sel].mean().mean()
selected = set()
remaining = set(pool["ID"])

def score(ids):
    if not ids:
        return {"gain": 0, "loss": 0, "score": 0}

    sel = pool[pool["ID"].isin(ids)]
    rem = pool[pool["ID"].isin(remaining - ids)]

    gain = sel[dims_sel].mean().mean()
    loss = max(0, baseline_global - (rem[dims_sel].mean().mean() if len(rem)>0 else 0))
    return {"gain": gain, "loss": loss, "score": gain - lambda_loss * loss}

best_score = {"gain":0,"loss":0,"score":-999}

for _ in range(n_select):
    best=None
    for i in remaining - selected:
        trial = score(selected | {i})
        if trial["score"]>best_score["score"]:
            best, best_score = i, trial
    selected.add(best)

st.success("Scenario calcolato ✔️")

# ==============================================================
# 🧾 KPI RISULTATO
# ==============================================================

st.markdown("## 📊 KPI Risultato")
c1,c2,c3,c4 = st.columns(4)
c1.metric("Gain nuovo reparto", f"{best_score['gain']:.1f}")
c2.metric("Loss reparti origine", f"{best_score['loss']:.1f}")
c3.metric("Score finale", f"{best_score['score']:.2f}")
c4.metric("Infermieri spostati", len(selected))

# ===========================
# 1) IMPATTO PER REPARTO — BARRE AFFIANCATE
# ===========================

st.markdown("## 🔄 Impatto Reparti (PRE vs POST)")

pre = pool.groupby("Struttura")[dims_sel].mean().mean(axis=1)
post = pool[~pool["ID"].isin(selected)].groupby("Struttura")[dims_sel].mean().mean(axis=1)

impact = pd.DataFrame({"Reparto":pre.index,"Pre":pre.values,"Post":post.values})
impact_long = impact.melt("Reparto",var_name="Stato",value_name="Score")

chart1 = (
    alt.Chart(impact_long)
    .mark_bar(**BAR_BORDER)
    .encode(
        y=alt.Y("Reparto:N", sort=impact.Reparto.tolist()),
        x=alt.X("Score:Q", title="Media dimensioni (0–100)"),
        color=alt.Color("Stato:N"),
        tooltip=["Reparto","Stato","Score"]
    )
    .properties(height=350)
)

st.altair_chart(chart1,use_container_width=True)

# ===========================
# 2) DPS PRE/POST/NUOVO — BARRE AFFIANCATE
# ===========================

st.markdown("## 🧩 Confronto dimensioni DPS (Pre / Post / Nuovo reparto)")

pre_d = pool[dims_sel].mean()
post_d = pool[~pool["ID"].isin(selected)][dims_sel].mean()
new_d = pool[pool["ID"].isin(selected)][dims_sel].mean()

bar = pd.DataFrame({
    "Dimensione": dims_sel,
    "Pre": pre_d.values,
    "Post": post_d.values,
    "Nuovo": new_d.values
})

bar_long = bar.melt("Dimensione", var_name="Scenario", value_name="Score")

chart2 = (
    alt.Chart(bar_long)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Score:Q", title="Media (0–100)", scale=alt.Scale(domain=[0,100])),
        y=alt.Y("Dimensione:N", sort=dims_sel),
        color=alt.Color("Scenario:N"),
        tooltip=["Dimensione","Scenario","Score"]
    )
    .properties(height=350)
)

st.altair_chart(chart2,use_container_width=True)

# ===========================
# 3) CLUSTER MIX
# ===========================

st.markdown("## 🧬 Cluster mix Pre/Post/Nuovo")

cl = run_clustering(df_dims.copy(), DIMENSIONS_ORDER)
df_dims["Cluster"]=cl["labels"]

mix = lambda ids,label: (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
            .rename("Perc").reset_index().rename(columns={"index":"Cluster"}).assign(Scenario=label)

mix_df = pd.concat([
    mix(set(pool.ID),"Origine Pre"),
    mix(set(pool.ID)-selected,"Origine Post"),
    mix(selected,"Nuovo reparto")
])

chart3 = (
    alt.Chart(mix_df)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        x=alt.X("Perc:Q",stack="normalize",title="Composizione %"),
        y=alt.Y("Scenario:N",title=None),
        color=alt.Color("Cluster:N",legend=None),
        tooltip=["Scenario","Cluster","Perc"]
    ).properties(height=150)
)

st.altair_chart(chart3,use_container_width=True)

# ===========================
# 4) DETTAGLIO INFERMIERI SELEZIONATI
# ===========================

st.markdown("## 🧑‍⚕️ Infermieri Assegnati")

out= df_dims[df_dims.ID.isin(selected)][["ID","Nome","Cognome","Struttura"]+dims_sel]\
      .assign(Media=lambda d:d[dims_sel].mean(axis=1).round(1))

st.dataframe(out.sort_values("Media",ascending=False),use_container_width=True)


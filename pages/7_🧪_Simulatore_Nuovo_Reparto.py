# ======================================================================
# 🧪 SIMULATORE NUOVO REPARTO — VERSIONE FINALE RICHIESTA
# ======================================================================

import pandas as pd
import numpy as np
import streamlit as st
import altair as alt
from itertools import combinations
import random

st.set_page_config(page_title="🧪 Simulatore Nuovo Reparto", layout="wide")

# ======================================================
# ░░░ STILE COLORI DPS (STANDARD FINALE UNIFICATO) ░░░
# ======================================================
COLOR_SCALE = alt.Scale(
    domain=[0,100],
    range=["#d7191c","#1a9641"]  # Rosso → Verde fisso
)
BAR_BORDER={"stroke":"black","strokeWidth":1}

DIMENSIONS = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]

# ======================================================
# 📥 CARICAMENTO DATI E COSTRUZIONE DPS REALI
# ======================================================
uploaded = st.sidebar.file_uploader("Carica dataset DPS (.xlsx)", type=["xlsx"])
if uploaded is None:
    st.warning("Carica il file per procedere ⬅️")
    st.stop()

from utils.data_loader import prepare_dataframe

# Questo crea:
# df_rec = competenze in scala 0-5
# df_std = competenze 0-100 (singole)
# df_dims = 🔥 CON LE 8 DIMENSIONI DPS 0-100 già calcolate ← USIAMO QUESTO
df_rec, df_std, df_dims = prepare_dataframe(pd.read_excel(uploaded))

st.title("🧪 Simulatore apertura Nuovo Reparto — Modalità Ottimizzata")

# ======================================================
# PARAMETRI SIMULAZIONE — ORA USIAMO df_dims
# ======================================================
st.sidebar.subheader("Parametri")

# Selezione reparti donor
donors = st.sidebar.multiselect(
    "Reparti Donor",
    sorted(df_dims["Struttura"].unique())
)

if len(donors)==0:
    st.stop()

df_donor = df_dims[df_dims["Struttura"].isin(donors)].copy()  # <-- 🔥 FIX

N = st.sidebar.slider("Infermiere da spostare", 3,50,10)
ITER = st.sidebar.slider("Monte-Carlo iterazioni", 1000,20000,4000,step=1000)


# ======================================================
# GENERAZIONE SCENARI MONTE CARLO
# ======================================================
@st.cache_data
def simulate(df,N,it):
    scen=[]
    for i in range(it):
        team=df.sample(N)
        new=team[DIMENSIONS].mean().mean()
        origin=df.drop(team.index)[DIMENSIONS].mean().mean()  
        loss=df[DIMENSIONS].mean().mean()-origin
        scen.append({
            "team":team,
            "gain":new,
            "loss":loss
        })
    return pd.DataFrame(scen)

st.sidebar.markdown("---")
if st.sidebar.button("🚀 Genera scenari Pareto"):
    scenarios=simulate(df_donor,N,ITER)

    # Pareto extraction → best gain/min loss
    pareto=[]
    for i,row in scenarios.iterrows():
        dominated=False
        for j,row2 in scenarios.iterrows():
            if row2["gain"]>=row["gain"] and row2["loss"]<=row["loss"] and (row2["gain"]>row["gain"] or row2["loss"]<row["loss"]):
                dominated=True
                break
        if not dominated:
            pareto.append(row)

    pareto=pd.DataFrame(pareto).sort_values("gain",ascending=False).reset_index(drop=True)
    st.session_state["PARETO"]=pareto

# ======================================================
# SEZIONE OUTPUT
# ======================================================
if "PARETO" not in st.session_state:
    st.stop()

pareto=st.session_state["PARETO"]

st.header("🔥 Scenari individuati")
st.write(f"💡 Sono stati trovati **{len(pareto)} scenari efficienti**")

# ========= PARETO PLOT =========
chart=(
    alt.Chart(pareto)
    .mark_circle(size=120)
    .encode(
        x=alt.X("gain:Q",title="GAIN nuovo reparto"),
        y=alt.Y("loss:Q",title="LOSS strutture donor"),
        color=alt.value("#1a9641")
    )
)
st.altair_chart(chart,use_container_width=True)

# AUTO-SCELTA MIGLIORI X SCENARI
TOP=pareto.head(5)
st.subheader("🏆 Migliori scenari disponibili")
for i,row in TOP.iterrows():
    st.markdown(f"### **Scenario {i+1} → Gain:** `{row['gain']:.1f}` | **Loss:** `{row['loss']:.1f}`")

# ======================================================
# SCENARIO SELEZIONATO
# ======================================================
sel=st.selectbox("Seleziona scenario",range(len(pareto)))
team=pareto.loc[sel,"team"]

st.markdown(f"## 🟦 Nuovo reparto — Scenario {sel+1}")

# ======================================================
# 🔷 1) DPS NUOVO REPARTO PRE VS POST (VISTA UNICA FINALE)
# ======================================================
pre=df_donor[DIMENSIONS].mean()
post=df_donor.drop(team.index)[DIMENSIONS].mean()
new=team[DIMENSIONS].mean()

plot=pd.DataFrame({
    "Dimensione":DIMENSIONS,
    "Pre Donor":pre.values,
    "Post Donor":post.values,
    "Nuovo Reparto":new.values
})

st.subheader("📊 DPS del Nuovo Reparto con confronto Pre-Post Donor")

df_long=plot.melt("Dimensione",var_name="Stato",value_name="Valore")

chart_dps=(
    alt.Chart(df_long)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Valore:Q", title="0-100", scale=alt.Scale(domain=[0,100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS),
        color=alt.Color("Valore:Q", scale=COLOR_SCALE, legend=None),
        column=alt.Column("Stato:N", header=alt.Header(labelFontSize=14))
    )
    .properties(height=300)
)

st.altair_chart(chart_dps,use_container_width=True)

# ======================================================
# 🔶 2) CLUSTER NUOVO REPARTO — PIE
# ======================================================
st.subheader("🧬 Composizione Cluster del nuovo reparto")

if "Cluster" in team:
    pie=team["Cluster"].value_counts(normalize=True)*100
    pie_df=pd.DataFrame({"Cluster":pie.index,"Perc":pie.values})
    pie_chart=(
        alt.Chart(pie_df)
        .encode(theta="Perc:Q",color="Cluster:N",tooltip=["Cluster","Perc"])
        .mark_arc(stroke="black")
    )
    st.altair_chart(pie_chart,use_container_width=True)

# ======================================================
# 🔻 3) IMPATTO SUI REPATRI DONOR — PERDITE DPS %
# ======================================================
st.header("📉 Impatto sui Reparti Donor")

for rep in donors:
    base=df[df["Struttura"]==rep]
    after=base[~base.index.isin(team.index)]
    st.markdown(f"### 🏥 {rep}")

    d_pre=base[DIMENSIONS].mean()
    d_post=after[DIMENSIONS].mean()
    loss=(d_post-d_pre)

    df_plot=pd.DataFrame({
        "Dimensione":DIMENSIONS,
        "Pre":d_pre.values,
        "Post":d_post.values,
        "Delta%":loss.values
    })

    df_pp=df_plot.melt("Dimensione",value_vars=["Pre","Post"],var_name="Stato",value_name="Valore")

    chart_pp=(
        alt.Chart(df_pp)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Valore:Q", scale=alt.Scale(domain=[0,100])),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS),
            color=alt.Color("Valore:Q", scale=COLOR_SCALE, legend=None),
        )
    )
    st.altair_chart(chart_pp,use_container_width=True)

    st.dataframe(df_plot.round(1),use_container_width=True)
    st.markdown("---")




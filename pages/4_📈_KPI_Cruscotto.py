# 5_📈_KPI.py

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

st.set_page_config(page_title="📈 KPI Dashboard", page_icon="📈", layout="wide")
st.title("📈 KPI Dashboard")

# ----- Costanti -----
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

COLOR_SCALE = alt.Scale(domain=[0,100], range=["#d7191c","#1a9641"])  # rosso → verde
BAR_BORDER = {"stroke":"black","strokeWidth":1}

# ----- sorgente dati -----
excel_env = os.getenv("EXCEL_PATH","").strip()
with st.expander("Sorgente dati"):
    st.write("- Preferito: `EXCEL_PATH` come variabile d'ambiente")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    raw_df = pd.read_excel(excel_env)
elif uploaded is not None:
    raw_df = pd.read_excel(uploaded)
else:
    st.info("Carica excel o setta EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(raw_df.copy())

# ----- toggle filtro struttura -----
with st.sidebar:
    st.markdown("### Filtri KPI")
    use_filter = st.checkbox("Filtra per Struttura", value=False)

if use_filter:
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.sidebar.selectbox("Struttura", strutture)
    df_f = df_std[df_std["Struttura"]==struttura_sel].copy()
    st.caption(f"KPI su: **{struttura_sel}**")
else:
    df_f = df_std.copy()
    st.caption("KPI GLOBALI")

if df_f.empty:
    st.error("Nessun dato.")
    st.stop()

# ==============================
# 1) KPI MACRO DIMENSIONI DPS
# ==============================
st.subheader("1) KPI Macro Dimensioni DPS")

dims_mean = df_f[DIMENSIONS_ORDER].mean().reset_index()
dims_mean.columns=["Dimensione","Media"]

chart_kpi = (
    alt.Chart(dims_mean)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Media:Q",scale=alt.Scale(domain=[0,100]),title="Media 0–100"),
        y=alt.Y("Dimensione:N",sort=DIMENSIONS_ORDER),
        color=alt.Color("Media:Q",scale=COLOR_SCALE,legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"),alt.Tooltip("Media:Q",format=".1f")]
    )
    .properties(height=330)
)
st.altair_chart(chart_kpi,use_container_width=True)


# ==============================
# 2) CLUSTER MIX
# ==============================
st.subheader("2) Cluster Mix (GMM)")

clust_out = run_clustering(df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42)
labels = clust_out["labels"]

cluster_mix = pd.Series(labels).value_counts(normalize=True)*100
mix_df = cluster_mix.reset_index()
mix_df.columns=["Cluster","Perc"]

chart_mix=(
    alt.Chart(mix_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Perc:Q",title="%"),
        y=alt.Y("Cluster:N",sort=None),
        color=alt.Color("Perc:Q",scale=COLOR_SCALE,legend=None),
        tooltip=[alt.Tooltip("Cluster:N"),alt.Tooltip("Perc:Q",format=".1f")]
    )
    .properties(height=200)
)
st.altair_chart(chart_mix,use_container_width=True)


# ==============================
# 3) COVERAGE COMPETENZE
# soglie (A): rosso <50, warning <70, verde >=70
# ==============================
st.subheader("3) Coverage competenze (0–100)")

threshold_low = 50
threshold_warn= 70

comp_cols = df_std.columns[4:]
coverage = (df_f[comp_cols]>=threshold_low).mean()*100

cov_df=pd.DataFrame({"Competenza":comp_cols,"Coverage %":coverage.values})

cov_chart=(
    alt.Chart(cov_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Coverage %:Q",title="Coverage %"),
        y=alt.Y("Competenza:N",sort="-x"),
        color=alt.Color("Coverage %:Q",scale=COLOR_SCALE,legend=None)
    )
    .properties(height=600)
)
st.altair_chart(cov_chart,use_container_width=True)


# ==============================
# 4) ALERT sotto soglia
# ==============================
st.subheader("4) ALERT automatici")

alert_dim = dims_mean[dims_mean["Media"]<threshold_low]
alert_comp = cov_df[cov_df["Coverage %"]<threshold_low]

c1,c2=st.columns(2)
with c1:
    st.markdown("**Dimensioni DPS sotto 50**")
    st.dataframe(alert_dim,use_container_width=True,hide_index=True)

with c2:
    st.markdown("**Competenze sotto 50**")
    st.dataframe(alert_comp,use_container_width=True,hide_index=True)

st.caption("Soglie: <50 rosso / <70 warning / ≥70 verde. Tutte le barre bordo nero. 0–100 standard DPS.")

# =========================================================
# 5_📄_Riepilogo_Stampabile.py
# Dashboard riepilogativa per stampa coordinatori
# =========================================================
# - Filtro Struttura (obbligatorio)
# - Media per ogni dimensione DPS (0–100)
# - Matrice infermieri × dimensioni (0–100, int, heatmap rosso→verde)
# - Ordinamento alfabetico Cognome
# - Mini KPI di riepilogo reparto sotto tabella
# =========================================================

import os
import numpy as np
import pandas as pd
import streamlit as st
import matplotlib.colors as mcolors
import altair as alt

from utils.data_loader import prepare_dataframe

st.set_page_config(page_title="📄 Riepilogo Stampabile", page_icon="📄", layout="wide")
st.title("📄 Riepilogo Stampabile — Report di Reparto")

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
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso→verde
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# ----- Caricamento dati -----
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Usa variabile d’ambiente `EXCEL_PATH` oppure carica un file Excel locale.")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    raw_df = pd.read_excel(excel_env)
elif uploaded is not None:
    raw_df = pd.read_excel(uploaded)
else:
    st.info("Carica un file o imposta `EXCEL_PATH` per continuare.")
    st.stop()

# Preprocessing
df_rec, df_std, df_dims = prepare_dataframe(raw_df.copy())

# ----- Filtro struttura (obbligatorio) -----
with st.sidebar:
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.selectbox("Seleziona Struttura", strutture)

if not struttura_sel:
    st.warning("⚠️ Seleziona una struttura per generare il riepilogo.")
    st.stop()

df_view = df_dims[df_dims["Struttura"].astype(str) == struttura_sel].copy()
if df_view.empty:
    st.error("Nessun dato disponibile per la struttura selezionata.")
    st.stop()

st.markdown(f"### 🏥 Struttura: **{struttura_sel}**")

# =========================================================
# 1) Media per Dimensione DPS (0–100)
# =========================================================
st.markdown("#### Media reparto per ciascuna dimensione (0–100)")

dims_mean = (
    df_view[DIMENSIONS_ORDER]
    .apply(pd.to_numeric, errors="coerce")
    .mean()
    .reset_index()
    .rename(columns={"index": "Dimensione", 0: "Media"})
)
dims_mean["Media"] = dims_mean["Media"].round(1)

chart_mean = (
    alt.Chart(dims_mean)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Media:Q", title="Media (0–100)", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
    )
    .properties(height=320)
)
st.altair_chart(chart_mean, use_container_width=True)

# =========================================================
# 2) Matrice infermieri × dimensioni (heatmap)
# =========================================================
st.markdown("#### Matrice competenze per infermiere (0–100)")

# crea matrice con Cognome Nome + dimensioni DPS
mat = (
    df_view[["Cognome", "Nome"] + DIMENSIONS_ORDER]
    .copy()
    .sort_values("Cognome")
)
# valori interi per stampa
mat[DIMENSIONS_ORDER] = mat[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").round(0).astype("Int64")

# heatmap con pandas Styler
cmap = mcolors.LinearSegmentedColormap.from_list("", ["#d7191c", "#ffffbf", "#1a9641"])

def color_cell(val):
    if pd.isna(val):
        return ""
    color = mcolors.rgb2hex(cmap(val / 100))
    return f"background-color:{color}; color:black; border:1px solid black; text-align:center;"

styled = (
    mat.style
    .applymap(color_cell, subset=DIMENSIONS_ORDER)
    .format(precision=0, na_rep="-")
)

st.dataframe(styled, use_container_width=True, hide_index=True)

# =========================================================
# 3) Mini KPI riepilogo sotto tabella
# =========================================================
st.markdown("#### 📊 KPI riepilogativi del reparto")

kpi_cols = st.columns(4)
mean_score = dims_mean["Media"].mean()
high_perf = (dims_mean["Media"] >= 70).sum()
mid_perf = ((dims_mean["Media"] >= 50) & (dims_mean["Media"] < 70)).sum()
low_perf = (dims_mean["Media"] < 50).sum()

with kpi_cols[0]:
    st.metric("Media complessiva reparto", f"{mean_score:.1f}")
with kpi_cols[1]:
    st.metric("Dimensioni ≥70 (alta competenza)", high_perf)
with kpi_cols[2]:
    st.metric("Dimensioni 50–69 (intermedie)", mid_perf)
with kpi_cols[3]:
    st.metric("Dimensioni <50 (critiche)", low_perf)

st.caption("Tutti i punteggi sono standardizzati su scala 0–100.")

# =========================================================
# Riepilogo reparto
# =========================================================

import os
import pandas as pd
import streamlit as st
import altair as alt
from utils.style import inject_css

from utils.data_loader import (
    prepare_dataframe,
    load_default_mapping,
    compute_specific_dimensions,
    get_transversal_dimensions,
    get_active_specific_dimensions_for_structure,
)

st.set_page_config(page_title="Riepilogo Stampabile", page_icon="", layout="wide")
inject_css()
st.title("Riepilogo Stampabile — Report di Reparto")

COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])
GREEN_SCALE = alt.Scale(domain=[0, 100], range=["#edf8ee", "#1b7f5a"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Guida competenze** e **mappatura reparto-area**: integrate nell'applicativo."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_riepilogo")

raw_df = None
if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
    except Exception as e:
        st.error(f"Errore lettura EXCEL_PATH: {e}")
elif uploaded_def is not None:
    try:
        raw_df = pd.read_excel(uploaded_def)
    except Exception as e:
        st.error(f"Errore lettura Dataset Definitivo: {e}")

if raw_df is None:
    st.info("Carica **Dataset Definitivo** (o imposta EXCEL_PATH) per continuare.")
    st.stop()

df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df.copy(), None)
structure_map = load_default_mapping()
df_spec_dims = compute_specific_dimensions(df_rec, catalog, structure_map)
DIMENSIONS_ORDER = get_transversal_dimensions(catalog)

with st.sidebar:
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.selectbox("Seleziona Struttura", strutture)
    famiglie_sel = st.multiselect("Famiglie competenze", ["Trasversali", "Specifiche"], default=["Trasversali", "Specifiche"])

if not struttura_sel:
    st.warning(" Seleziona una struttura per generare il riepilogo.")
    st.stop()

df_view = df_dims[df_dims["Struttura"].astype(str) == struttura_sel].copy()
df_view_spec = df_spec_dims[df_spec_dims["Struttura"].astype(str) == struttura_sel].copy()
if df_view.empty:
    st.error("Nessun dato disponibile per la struttura selezionata.")
    st.stop()

st.markdown(f"###  Struttura: **{struttura_sel}**")

if "Trasversali" in famiglie_sel:
    st.markdown("#### Media reparto per ciascuna dimensione (0–100)")
    dims_mean = df_view[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean().reset_index().rename(columns={"index": "Dimensione", 0: "Media"})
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
        .properties(height=max(280, 30 * len(DIMENSIONS_ORDER)))
    )
    st.altair_chart(chart_mean, use_container_width=True)

    st.markdown("#### Matrice infermieri × dimensioni")
    mat = df_view[["Cognome", "Nome"] + DIMENSIONS_ORDER].copy()
    mat["Infermiere"] = mat["Cognome"].astype(str) + " " + mat["Nome"].astype(str)
    heat_df = mat[["Infermiere"] + DIMENSIONS_ORDER].melt(id_vars="Infermiere", var_name="Dimensione", value_name="Score")
    heat = (
        alt.Chart(heat_df)
        .mark_rect(stroke="white")
        .encode(
            x=alt.X("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            y=alt.Y("Infermiere:N", sort=alt.SortField(field="Infermiere"), title=None),
            color=alt.Color("Score:Q", scale=COLOR_SCALE, legend=None),
            tooltip=["Infermiere:N", "Dimensione:N", alt.Tooltip("Score:Q", format=".1f")],
        )
        .properties(height=max(240, 24 * mat.shape[0]))
    )
    st.altair_chart(heat, use_container_width=True)

active_spec_dims = [d for d in get_active_specific_dimensions_for_structure(struttura_sel, structure_map) if d in df_view_spec.columns]
if "Specifiche" in famiglie_sel:
    st.markdown("#### Specifiche attive della struttura")
    if active_spec_dims:
        spec_mean = df_view_spec[active_spec_dims].apply(pd.to_numeric, errors="coerce").mean().reset_index().rename(columns={"index": "Dimensione", 0: "Media"})
        spec_mean["Media"] = spec_mean["Media"].round(1)
        spec_chart = (
            alt.Chart(spec_mean)
            .mark_bar(**BAR_BORDER)
            .encode(
                x=alt.X("Media:Q", title="Media (0–100)", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=active_spec_dims, title=None),
                color=alt.Color("Media:Q", scale=GREEN_SCALE, legend=None),
                tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
            )
            .properties(height=max(220, 28 * len(active_spec_dims)))
        )
        st.altair_chart(spec_chart, use_container_width=True)
        st.dataframe(spec_mean, hide_index=True, use_container_width=True)
    else:
        st.info("Nessuna dimensione specifica attiva per questa struttura.")

st.markdown("#### KPI rapidi")
col1, col2, col3 = st.columns(3)
with col1:
    st.metric("N infermieri", int(df_view.shape[0]))
with col2:
    st.metric("Media trasversali", f"{df_view[DIMENSIONS_ORDER].apply(pd.to_numeric, errors='coerce').mean().mean():.1f}")
with col3:
    if active_spec_dims:
        st.metric("Media specifiche", f"{df_view_spec[active_spec_dims].apply(pd.to_numeric, errors='coerce').mean().mean():.1f}")
    else:
        st.metric("Media specifiche", "n.d.")

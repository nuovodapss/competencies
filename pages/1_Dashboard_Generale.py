# --------------------------------------------------------------
# 1_Dashboard_Generale.py (MERGED DASHBOARD + KPI)
# Dashboard generale DPS + KPI reparto/azienda
#
# Contenuti:
#  A) Medie aziendali per dimensione (Ospedale intero)
#  B) Medie di reparto per dimensione (sample filtrato)
#  C) KPI avanzati:
#     1) Boxplot distribuzione Ospedale e Sample filtrato (separati)
#     2) Percentili globali della media del sample filtrato (solo grafico)
#     3) Cluster mix (GMM, BIC) — Pie + barre 100% stacked
#     4) Coverage dimensioni & Alert
#  D) Sezione competenze specifiche attive
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.express as px
from utils.style import inject_css

from utils.data_loader import (
    prepare_dataframe,
    load_default_mapping,
    compute_specific_dimensions,
    get_transversal_dimensions,
    get_active_specific_dimensions_for_selection,
)
from utils.model_cluster import run_clustering


st.set_page_config(page_title=" Dashboard generale & KPI", page_icon="", layout="wide")
inject_css()
st.title("Dashboard generale & KPI")

COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])
GREEN_SCALE = alt.Scale(domain=[0, 100], range=["#edf8ee", "#1b7f5a"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
BOX_FILL = "#1a9640"
THRESH_LOW = 50
THRESH_WARN = 70
KEY_COLS = ["ID", "Nome", "Cognome", "Struttura"]

excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Guida competenze** e **mappatura reparto-area**: integrate nell'applicativo."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_dashboard")

raw_df, src_msg = None, ""
if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        src_msg = f"Definitivo da EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore lettura EXCEL_PATH: {e}")
elif uploaded_def is not None:
    try:
        raw_df = pd.read_excel(uploaded_def)
        src_msg = "Definitivo da upload"
    except Exception as e:
        st.error(f"Errore lettura Dataset Definitivo: {e}")

st.caption(f"**Sorgente dati**: {src_msg} · Guida e mappatura integrate nel repository")
if raw_df is None:
    st.stop()

df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, None)
structure_map = load_default_mapping()
df_spec_dims = compute_specific_dimensions(df_rec, catalog, structure_map)
DIMENSIONS_ORDER = get_transversal_dimensions(catalog)

for col in ["Nome", "Cognome", "Struttura"]:
    if col in df_dims.columns:
        df_dims[col] = df_dims[col].astype(str)
    if col in df_spec_dims.columns:
        df_spec_dims[col] = df_spec_dims[col].astype(str)

with st.sidebar:
    st.markdown("### Filtri")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura (vuoto = tutte)", strutture, default=[])

if struttura_sel:
    df_view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
    df_view_spec = df_spec_dims[df_spec_dims["Struttura"].isin(struttura_sel)].copy()
    use_filter = True
else:
    df_view = df_dims.copy()
    df_view_spec = df_spec_dims.copy()
    use_filter = False

if df_view.empty:
    st.error("Nessun dato per i filtri selezionati.")
    st.stop()

global_view = df_dims.copy()
global_view_spec = df_spec_dims.copy()
scope_label = ", ".join(struttura_sel) if struttura_sel else "Tutte le strutture"

overview_global = []
overview_local = []
for dim in DIMENSIONS_ORDER:
    if dim in global_view.columns:
        overview_global.append({"Dimensione": dim, "Media": float(pd.to_numeric(global_view[dim], errors="coerce").mean())})
    if dim in df_view.columns:
        overview_local.append({"Dimensione": dim, "Media": float(pd.to_numeric(df_view[dim], errors="coerce").mean())})

ov_global_df = pd.DataFrame(overview_global)
ov_local_df = pd.DataFrame(overview_local)

st.subheader("Medie aziendali per dimensione")
if not ov_global_df.empty:
    chart_global = (
        alt.Chart(ov_global_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Media:Q", title="Media 0–100 (Ospedale)", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
        )
        .properties(height=max(320, 34 * max(len(DIMENSIONS_ORDER), 1)))
    )
    st.altair_chart(chart_global, use_container_width=True)

st.subheader("Medie di reparto per dimensione")
if not ov_local_df.empty:
    chart_local = (
        alt.Chart(ov_local_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Media:Q", title="Media 0–100 (sample filtrato)", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
        )
        .properties(height=max(320, 34 * max(len(DIMENSIONS_ORDER), 1)))
    )
    st.altair_chart(chart_local, use_container_width=True)

st.markdown("---")
st.subheader("Indicatori")

st.markdown("#### Distribuzione per dimensione di competenza")
dims_available = [d for d in DIMENSIONS_ORDER if d in global_view.columns]

global_long = global_view.melt(id_vars=KEY_COLS, value_vars=dims_available, var_name="Dimensione", value_name="Score")
local_long = df_view.melt(id_vars=KEY_COLS, value_vars=dims_available, var_name="Dimensione", value_name="Score")

col_box1, col_box2 = st.columns(2)
with col_box1:
    st.markdown("**Infermieri**")
    if not global_long.empty:
        box_global = (
            alt.Chart(global_long)
            .mark_boxplot(box={"fill": BOX_FILL, "stroke": "black"}, outliers=False)
            .encode(
                x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            )
            .properties(height=max(320, 34 * max(len(DIMENSIONS_ORDER), 1)))
        )
        st.altair_chart(box_global, use_container_width=True)
with col_box2:
    st.markdown("**Reparto**")
    if not local_long.empty:
        box_local = (
            alt.Chart(local_long)
            .mark_boxplot(box={"fill": BOX_FILL, "stroke": "black"}, outliers=False)
            .encode(
                x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            )
            .properties(height=max(320, 34 * max(len(DIMENSIONS_ORDER), 1)))
        )
        st.altair_chart(box_local, use_container_width=True)

st.markdown("#### Reparto rispetto ai percentili globali")
rows = []
for dim in DIMENSIONS_ORDER:
    if dim not in global_view.columns:
        continue
    global_scores = pd.to_numeric(global_view[dim], errors="coerce").dropna().values
    local_mean = pd.to_numeric(df_view[dim], errors="coerce").mean()
    pct = (np.sum(global_scores <= local_mean) / len(global_scores)) * 100.0 if len(global_scores) else np.nan
    rows.append({"Dimensione": dim, "Media sample": float(local_mean), "Percentile globale media sample": float(pct)})
pct_df = pd.DataFrame(rows)
if not pct_df.empty:
    chart_pct = (
        alt.Chart(pct_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Percentile globale media sample:Q", title="Percentile globale (%)", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color("Percentile globale media sample:Q", scale=COLOR_SCALE, legend=None),
            tooltip=["Dimensione:N", alt.Tooltip("Media sample:Q", format=".1f"), alt.Tooltip("Percentile globale media sample:Q", format=".1f")],
        )
        .properties(height=max(320, 34 * max(len(DIMENSIONS_ORDER), 1)))
    )
    st.altair_chart(chart_pct, use_container_width=True)

st.markdown("---")
st.subheader("Composizione per cluster")
cluster_dims = [d for d in DIMENSIONS_ORDER if d in df_dims.columns]
clust_input = df_dims.dropna(subset=cluster_dims).copy()
with st.spinner("Calcolo clustering globale (GMM)…"):
    clust_out = run_clustering(clust_input.copy(), cluster_dims, k_min=2, k_max=8, random_state=42)

k_opt = clust_out["k_opt"]
labels_all = clust_out["labels"]
st.caption(f"K ottimale (BIC): **{k_opt}**")

mix_g = (pd.Series(labels_all).value_counts(normalize=True) * 100).sort_index()
mix_g.index = [f"Cluster {i}" for i in range(1, len(mix_g) + 1)]
mix_g = mix_g.rename("Perc").reset_index().rename(columns={"index": "Cluster"})
mix_g["Scope"] = "GLOBAL"

ids_view = set(df_view["ID"])
labels_view = labels_all[clust_input["ID"].isin(ids_view)]
mix_v = (pd.Series(labels_view).value_counts(normalize=True) * 100).sort_index()
mix_v.index = [f"Cluster {i}" for i in range(1, len(mix_v) + 1)]
mix_v = mix_v.rename("Perc").reset_index().rename(columns={"index": "Cluster"})
mix_v["Scope"] = scope_label if use_filter else "GLOBAL (same)"

st.markdown("##### Distribuzione Cluster")
c1, c2 = st.columns(2)
with c1:
    pie_g = px.pie(mix_g, names="Cluster", values="Perc", title="GLOBAL composition")
    pie_g.update_traces(textposition="inside", textinfo="percent+label", marker=dict(line=dict(color="black", width=1)))
    st.plotly_chart(pie_g, use_container_width=True)
if use_filter:
    with c2:
        pie_v = px.pie(mix_v, names="Cluster", values="Perc", title=f"{scope_label} composition")
        pie_v.update_traces(textposition="inside", textinfo="percent+label", marker=dict(line=dict(color="black", width=1)))
        st.plotly_chart(pie_v, use_container_width=True)

mix_df = pd.concat([mix_g, mix_v], ignore_index=True)
stack_chart = (
    alt.Chart(mix_df)
    .mark_bar(stroke="black", strokeWidth=1)
    .encode(
        y=alt.Y("Scope:N", title=None),
        x=alt.X("Perc:Q", stack="normalize", title="Composizione %"),
        color=alt.Color("Cluster:N", legend=alt.Legend(title="Cluster")),
        tooltip=[alt.Tooltip("Scope:N"), alt.Tooltip("Cluster:N"), alt.Tooltip("Perc:Q", format=".1f")],
    )
    .properties(height=140)
)
st.altair_chart(stack_chart, use_container_width=True)

st.markdown("---")
st.subheader("Copertura delle dimensioni di competenza & Alert")

df_cov = df_view.copy()
for d in DIMENSIONS_ORDER:
    if d in df_cov.columns:
        df_cov[d] = pd.to_numeric(df_cov[d], errors="coerce")
coverage = (df_cov[DIMENSIONS_ORDER] >= THRESH_LOW).mean().reset_index()
coverage.columns = ["Dimensione", "Coverage %"]
coverage["Coverage %"] = coverage["Coverage %"] * 100
cov_chart = (
    alt.Chart(coverage)
    .mark_bar(stroke="black", strokeWidth=1)
    .encode(
        x=alt.X("Coverage %:Q", title="Coverage %", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Coverage %:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Coverage %:Q", format=".1f")],
    )
    .properties(height=max(330, 34 * max(len(DIMENSIONS_ORDER), 1)))
)
st.altair_chart(cov_chart, use_container_width=True)

dims_mean = df_view[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean().reset_index()
dims_mean.columns = ["Dimensione", "Media"]
alert_dim = dims_mean[dims_mean["Media"] < THRESH_LOW]
warn_dim = dims_mean[(dims_mean["Media"] >= THRESH_LOW) & (dims_mean["Media"] < THRESH_WARN)]

c1, c2 = st.columns(2)
with c1:
    st.markdown("**ALERT (media < 50)**")
    st.dataframe(alert_dim.round(1) if not alert_dim.empty else pd.DataFrame({"Dimensione": [], "Media": []}), use_container_width=True, hide_index=True)
with c2:
    st.markdown("**WARNING (50–70)**")
    st.dataframe(warn_dim.round(1) if not warn_dim.empty else pd.DataFrame({"Dimensione": [], "Media": []}), use_container_width=True, hide_index=True)

st.markdown("---")
st.subheader("Competenze Specifiche")
active_spec_dims = [d for d in get_active_specific_dimensions_for_selection(struttura_sel, structure_map) if d in df_spec_dims.columns]
if active_spec_dims:
    spec_global = pd.DataFrame({"Dimensione": active_spec_dims, "Media": [pd.to_numeric(global_view_spec[d], errors="coerce").mean() for d in active_spec_dims]})
    spec_local = pd.DataFrame({"Dimensione": active_spec_dims, "Media": [pd.to_numeric(df_view_spec[d], errors="coerce").mean() for d in active_spec_dims]})

    s1, s2 = st.columns(2)
    with s1:
        st.markdown("**Medie aziendali specifiche attive**")
        g_chart = (
            alt.Chart(spec_global)
            .mark_bar(**BAR_BORDER)
            .encode(
                x=alt.X("Media:Q", title="Media 0–100", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=active_spec_dims, title=None),
                color=alt.Color("Media:Q", scale=GREEN_SCALE, legend=None),
                tooltip=["Dimensione:N", alt.Tooltip("Media:Q", format=".1f")],
            )
            .properties(height=max(280, 28 * len(active_spec_dims)))
        )
        st.altair_chart(g_chart, use_container_width=True)
    with s2:
        st.markdown("**Medie reparto specifiche attive**")
        l_chart = (
            alt.Chart(spec_local)
            .mark_bar(**BAR_BORDER)
            .encode(
                x=alt.X("Media:Q", title="Media 0–100", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=active_spec_dims, title=None),
                color=alt.Color("Media:Q", scale=GREEN_SCALE, legend=None),
                tooltip=["Dimensione:N", alt.Tooltip("Media:Q", format=".1f")],
            )
            .properties(height=max(280, 28 * len(active_spec_dims)))
        )
        st.altair_chart(l_chart, use_container_width=True)

    detail = spec_local.copy().rename(columns={"Media": "Media reparto"})
    st.dataframe(detail.round(1), use_container_width=True, hide_index=True)
else:
    st.info("Nessuna dimensione specifica attiva per il perimetro selezionato.")

st.caption("")

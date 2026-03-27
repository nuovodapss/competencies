# --------------------------------------------------------------
# 1_Dashboard_Generale.py (MERGED DASHBOARD + KPI)
# Dashboard generale DPS + KPI reparto/azienda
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
    get_codes_for_dimension,
    code_to_label_map,
    merge_dimension_frames,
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

try:
    df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, None)
except Exception as e:
    st.error(f"Errore nella preparazione dei dati: {e}")
    st.stop()

structure_map = load_default_mapping()
df_spec_dims = compute_specific_dimensions(df_rec, catalog, structure_map)
df_all_dims = merge_dimension_frames(df_dims, df_spec_dims)
DIMENSIONS_ORDER = [d for d in get_transversal_dimensions(catalog) if d in df_dims.columns]
CODE_TO_LABEL = code_to_label_map(catalog)

for col in ["Nome", "Cognome", "Struttura"]:
    for frame in [df_dims, df_spec_dims, df_all_dims, df_std]:
        if col in frame.columns:
            frame[col] = frame[col].astype(str)

with st.sidebar:
    st.markdown("### Filtri")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura (vuoto = tutte)", strutture, default=[])
    famiglie_sel = st.multiselect("Famiglie competenze", ["Trasversali", "Specifiche"], default=["Trasversali", "Specifiche"])
    if not famiglie_sel:
        st.warning("Seleziona almeno una famiglia di competenze.")
        st.stop()

    trans_opts = DIMENSIONS_ORDER.copy()
    trans_sel = st.multiselect("Dimensioni Trasversali", trans_opts, default=trans_opts) if "Trasversali" in famiglie_sel else []

    active_spec_dims = [d for d in get_active_specific_dimensions_for_selection(struttura_sel, structure_map) if d in df_spec_dims.columns]
    spec_sel = st.multiselect("Dimensioni Specifiche", active_spec_dims, default=active_spec_dims) if "Specifiche" in famiglie_sel else []

    spec_code_opts = []
    if "Specifiche" in famiglie_sel:
        for dim in spec_sel:
            for code in get_codes_for_dimension(catalog, dim, tipo="Specifica"):
                if code in df_std.columns:
                    spec_code_opts.append(code)
        seen = set()
        spec_code_opts = [c for c in spec_code_opts if not (c in seen or seen.add(c))]
        spec_code_labels = {f"{CODE_TO_LABEL.get(c, c)} [{c}]": c for c in spec_code_opts}
        spec_code_sel_labels = st.multiselect(
            "Competenze Specifiche",
            list(spec_code_labels.keys()),
            default=list(spec_code_labels.keys()),
        )
        spec_code_sel = [spec_code_labels[x] for x in spec_code_sel_labels]
    else:
        spec_code_sel = []

if struttura_sel:
    df_view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
    df_view_spec = df_spec_dims[df_spec_dims["Struttura"].isin(struttura_sel)].copy()
    df_view_std = df_std[df_std["Struttura"].isin(struttura_sel)].copy()
    df_view_all = df_all_dims[df_all_dims["Struttura"].isin(struttura_sel)].copy()
    use_filter = True
else:
    df_view = df_dims.copy()
    df_view_spec = df_spec_dims.copy()
    df_view_std = df_std.copy()
    df_view_all = df_all_dims.copy()
    use_filter = False

if df_view_all.empty:
    st.error("Nessun dato per i filtri selezionati.")
    st.stop()

global_view = df_dims.copy()
global_view_spec = df_spec_dims.copy()
global_view_std = df_std.copy()
scope_label = ", ".join(struttura_sel) if struttura_sel else "Tutte le strutture"

# ===== Trasversali =====
if "Trasversali" in famiglie_sel and trans_sel:
    overview_global = []
    overview_local = []
    for dim in trans_sel:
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
                y=alt.Y("Dimensione:N", sort=trans_sel, title=None),
                color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
                tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
            )
            .properties(height=max(320, 34 * max(len(trans_sel), 1)))
        )
        st.altair_chart(chart_global, use_container_width=True)

    st.subheader("Medie di reparto per dimensione")
    if not ov_local_df.empty:
        chart_local = (
            alt.Chart(ov_local_df)
            .mark_bar(**BAR_BORDER)
            .encode(
                x=alt.X("Media:Q", title="Media 0–100 (sample filtrato)", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=trans_sel, title=None),
                color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
                tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
            )
            .properties(height=max(320, 34 * max(len(trans_sel), 1)))
        )
        st.altair_chart(chart_local, use_container_width=True)

    st.markdown("---")
    st.subheader("Indicatori")
    st.markdown("#### Distribuzione per dimensione di competenza")
    global_long = global_view.melt(id_vars=KEY_COLS, value_vars=trans_sel, var_name="Dimensione", value_name="Score")
    local_long = df_view.melt(id_vars=KEY_COLS, value_vars=trans_sel, var_name="Dimensione", value_name="Score")
    col_box1, col_box2 = st.columns(2)
    with col_box1:
        st.markdown("**Infermieri**")
        if not global_long.empty:
            box_global = (
                alt.Chart(global_long)
                .mark_boxplot(box={"fill": BOX_FILL, "stroke": "black"}, outliers=False)
                .encode(
                    x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                    y=alt.Y("Dimensione:N", sort=trans_sel, title=None),
                )
                .properties(height=max(320, 34 * max(len(trans_sel), 1)))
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
                    y=alt.Y("Dimensione:N", sort=trans_sel, title=None),
                )
                .properties(height=max(320, 34 * max(len(trans_sel), 1)))
            )
            st.altair_chart(box_local, use_container_width=True)

    st.markdown("#### Reparto rispetto ai percentili globali")
    rows = []
    for dim in trans_sel:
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
                y=alt.Y("Dimensione:N", sort=trans_sel, title=None),
                color=alt.Color("Percentile globale media sample:Q", scale=COLOR_SCALE, legend=None),
                tooltip=["Dimensione:N", alt.Tooltip("Media sample:Q", format=".1f"), alt.Tooltip("Percentile globale media sample:Q", format=".1f")],
            )
            .properties(height=max(320, 34 * max(len(trans_sel), 1)))
        )
        st.altair_chart(chart_pct, use_container_width=True)

# ===== Cluster composizione su famiglie selezionate =====
st.markdown("---")
st.subheader("Composizione per cluster")
cluster_features = []
if "Trasversali" in famiglie_sel:
    cluster_features.extend([d for d in trans_sel if d in df_all_dims.columns])
if "Specifiche" in famiglie_sel:
    cluster_features.extend([d for d in spec_sel if d in df_all_dims.columns])
cluster_features = [c for c in cluster_features if c in df_all_dims.columns]

if len(cluster_features) >= 2:
    clust_input = df_all_dims[KEY_COLS + cluster_features].copy()
    for c in cluster_features:
        s = pd.to_numeric(clust_input[c], errors="coerce")
        clust_input[c] = s.fillna(s.mean()) if s.notna().sum() else 0.0
    with st.spinner("Calcolo clustering globale (GMM)…"):
        clust_out = run_clustering(clust_input.copy(), cluster_features, k_min=2, k_max=8, random_state=42)

    k_opt = clust_out["k_opt"]
    labels_all = pd.Series(clust_out["labels"], index=clust_input.index)
    uniq = sorted(labels_all.dropna().unique().tolist())
    label_map = {lab: f"Cluster {i+1}" for i, lab in enumerate(uniq)}
    cluster_named = labels_all.map(label_map)
    st.caption(f"K ottimale (BIC): **{k_opt}** · Perimetro: **{', '.join(famiglie_sel)}**")

    mix_g = (cluster_named.value_counts(normalize=True) * 100).rename_axis("Cluster").reset_index(name="Perc")
    mix_g["Scope"] = "GLOBAL"

    ids_view = set(df_view_all["ID"])
    view_mask = clust_input["ID"].isin(ids_view)
    labels_view = cluster_named.loc[view_mask]
    mix_v = (labels_view.value_counts(normalize=True) * 100).rename_axis("Cluster").reset_index(name="Perc")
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
else:
    st.info("Per il clustering seleziona almeno 2 dimensioni complessive tra Trasversali e Specifiche.")

# ===== Coverage solo Trasversali =====
if "Trasversali" in famiglie_sel and trans_sel:
    st.markdown("---")
    st.subheader("Copertura delle dimensioni di competenza & Alert")
    df_cov = df_view.copy()
    for d in trans_sel:
        df_cov[d] = pd.to_numeric(df_cov[d], errors="coerce")
    coverage = (df_cov[trans_sel] >= THRESH_LOW).mean().reset_index()
    coverage.columns = ["Dimensione", "Coverage %"]
    coverage["Coverage %"] = coverage["Coverage %"] * 100
    cov_chart = (
        alt.Chart(coverage)
        .mark_bar(stroke="black", strokeWidth=1)
        .encode(
            x=alt.X("Coverage %:Q", title="Coverage %", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Dimensione:N", sort=trans_sel, title=None),
            color=alt.Color("Coverage %:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Coverage %:Q", format=".1f")],
        )
        .properties(height=max(330, 34 * max(len(trans_sel), 1)))
    )
    st.altair_chart(cov_chart, use_container_width=True)

    dims_mean = df_view[trans_sel].apply(pd.to_numeric, errors="coerce").mean().reset_index()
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

# ===== Specifiche =====
if "Specifiche" in famiglie_sel:
    st.markdown("---")
    st.subheader("Competenze Specifiche")
    if spec_sel:
        spec_global = pd.DataFrame({"Dimensione": spec_sel, "Media": [pd.to_numeric(global_view_spec[d], errors="coerce").mean() for d in spec_sel]})
        spec_local = pd.DataFrame({"Dimensione": spec_sel, "Media": [pd.to_numeric(df_view_spec[d], errors="coerce").mean() for d in spec_sel]})

        s1, s2 = st.columns(2)
        with s1:
            st.markdown("**Medie aziendali specifiche attive**")
            g_chart = (
                alt.Chart(spec_global)
                .mark_bar(**BAR_BORDER)
                .encode(
                    x=alt.X("Media:Q", title="Media 0–100", scale=alt.Scale(domain=[0, 100])),
                    y=alt.Y("Dimensione:N", sort=spec_sel, title=None),
                    color=alt.Color("Media:Q", scale=GREEN_SCALE, legend=None),
                    tooltip=["Dimensione:N", alt.Tooltip("Media:Q", format=".1f")],
                )
                .properties(height=max(280, 28 * len(spec_sel)))
            )
            st.altair_chart(g_chart, use_container_width=True)
        with s2:
            st.markdown("**Medie reparto specifiche attive**")
            l_chart = (
                alt.Chart(spec_local)
                .mark_bar(**BAR_BORDER)
                .encode(
                    x=alt.X("Media:Q", title="Media 0–100", scale=alt.Scale(domain=[0, 100])),
                    y=alt.Y("Dimensione:N", sort=spec_sel, title=None),
                    color=alt.Color("Media:Q", scale=GREEN_SCALE, legend=None),
                    tooltip=["Dimensione:N", alt.Tooltip("Media:Q", format=".1f")],
                )
                .properties(height=max(280, 28 * len(spec_sel)))
            )
            st.altair_chart(l_chart, use_container_width=True)

        detail = spec_local.copy().rename(columns={"Media": "Media reparto"})
        st.dataframe(detail.round(1), use_container_width=True, hide_index=True)

        if spec_code_sel:
            rows_codes = []
            for code in spec_code_sel:
                dim = catalog.loc[catalog["Codice"] == code, "Dimensione"].iloc[0] if (catalog["Codice"] == code).any() else ""
                rows_codes.append({
                    "Dimensione": dim,
                    "Codice": code,
                    "Competenza": CODE_TO_LABEL.get(code, code),
                    "Media aziendale": pd.to_numeric(global_view_std[code], errors="coerce").mean() if code in global_view_std.columns else np.nan,
                    "Media reparto": pd.to_numeric(df_view_std[code], errors="coerce").mean() if code in df_view_std.columns else np.nan,
                })
            code_df = pd.DataFrame(rows_codes)
            st.markdown("#### Dettaglio competenze specifiche selezionate")
            st.dataframe(code_df.round(1), use_container_width=True, hide_index=True)
    else:
        st.info("Nessuna dimensione specifica attiva per il perimetro selezionato.")

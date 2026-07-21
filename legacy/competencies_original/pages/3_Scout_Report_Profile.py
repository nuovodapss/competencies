# --------------------------------------------------------------
# 3_Scout_Report_Profile.py
# Scout Report / Profile Lookup
# --------------------------------------------------------------

import os
import re
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.graph_objects as go
from utils.style import inject_css

from utils.data_loader import (
    prepare_dataframe,
    code_to_label_map,
    load_default_mapping,
    compute_specific_dimensions,
    get_transversal_dimensions,
    get_active_specific_dimensions_for_structure,
    get_codes_for_dimension,
)
from utils.model_cluster import run_clustering

st.set_page_config(page_title="Scout Report", page_icon="", layout="wide")
inject_css()
st.title(" Scout Report — Profilo infermiere")

BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
COLOR_DPS = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])
COLOR_SPEC = alt.Scale(domain=[0, 100], range=["#edf8ee", "#1b7f5a"])
LEVEL_LABELS = {0: "NA", 1: "N", 2: "Pav", 3: "C", 4: "A", 5: "E"}

excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Guida competenze** e **mappatura reparto-area**: integrate nell'applicativo."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_scout")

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
CODE_TO_LABEL = code_to_label_map(catalog)
DIMS_USED = get_transversal_dimensions(catalog)
COMP_COLS = [c for c in catalog["Codice"].astype(str).tolist() if c in df_std.columns]

code_dim = dict(zip(catalog["Codice"].astype(str), catalog["Dimensione"]))
code_root = dict(zip(catalog["Codice"].astype(str), catalog["Root"]))

def _code_sort_key(code: str):
    dpos = DIMS_USED.index(code_dim.get(code)) if code_dim.get(code) in DIMS_USED else 999
    r = code_root.get(code, "")
    m = re.search(r"(\d+)$", str(code))
    n = int(m.group(1)) if m else 9999
    return (dpos, r, n, code)

COMP_COLS = sorted(COMP_COLS, key=_code_sort_key)

with st.sidebar:
    st.markdown("### Filtri Scout Report")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura (opzionale)", strutture)
    famiglie_sel = st.multiselect("Famiglie competenze", ["Trasversali", "Specifiche"], default=["Trasversali", "Specifiche"])
    view = df_dims.copy()
    if struttura_sel:
        view = view[view["Struttura"].isin(struttura_sel)]
    if view.empty:
        st.warning("Nessun infermiere per i filtri selezionati.")
        st.stop()
    view = view.copy()
    view["label"] = (
        view["Cognome"].astype(str) + " " + view["Nome"].astype(str) + " (" + view["Struttura"].astype(str) + ", ID:" + view["ID"].astype(str) + ")"
    )
    target_label = st.selectbox("Seleziona infermiere", sorted(view["label"].tolist()))
    target_id = view.loc[view["label"] == target_label, "ID"].iloc[0]

row_dims = df_dims[df_dims["ID"] == target_id].iloc[0]
row_rec = df_rec[df_rec["ID"] == target_id].iloc[0]
row_spec = df_spec_dims[df_spec_dims["ID"] == target_id].iloc[0]

with st.spinner("Calcolo Cluster di appartenenza (GMM globale)…"):
    clust_input = df_dims.dropna(subset=DIMS_USED).copy()
    clust_out = run_clustering(clust_input.copy(), DIMS_USED, k_min=2, k_max=8, random_state=42)

labels_all = np.array(clust_out["labels"])
unique_labels = sorted(pd.unique(labels_all))
label_map = {lab: f"Cluster {i+1}" for i, lab in enumerate(unique_labels)}
cluster_names = np.array([label_map[lab] for lab in labels_all])

df_clustered = clust_input.copy()
df_clustered["Cluster_raw"] = labels_all
df_clustered["Cluster"] = cluster_names
cluster_target = df_clustered.loc[df_clustered["ID"] == target_id, "Cluster"].iloc[0] if target_id in df_clustered["ID"].tolist() else "n.d."

st.markdown("## Profilo Anagrafico & Profilo")
c1, c2, c3 = st.columns([2, 2, 2])
with c1:
    st.markdown("**Anagrafica**")
    st.write(f"- **ID**: {row_dims['ID']}")
    st.write(f"- **Nome**: {row_dims['Nome']}")
    st.write(f"- **Cognome**: {row_dims['Cognome']}")
    st.write(f"- **Struttura**: {row_dims['Struttura']}")
    st.write(f"- **Cluster di appartenenza (GMM globale)**: `{cluster_target}`")
with c2:
    st.markdown("**Sintesi dimensioni DPS (0–100)**")
    vals = [float(row_dims[d]) for d in DIMS_USED if pd.notna(row_dims[d])]
    mean_dps = float(np.mean(vals)) if vals else np.nan
    min_dps = float(np.min(vals)) if vals else np.nan
    max_dps = float(np.max(vals)) if vals else np.nan
    st.metric("Media DPS", f"{mean_dps:.1f}" if pd.notna(mean_dps) else "n.d.")
    st.metric("Min DPS", f"{min_dps:.1f}" if pd.notna(min_dps) else "n.d.")
    st.metric("Max DPS", f"{max_dps:.1f}" if pd.notna(max_dps) else "n.d.")

if "Trasversali" in famiglie_sel:
    st.markdown("## Radar dimensioni della Competenza")
    if DIMS_USED:
        r_vals = [float(row_dims[d]) if pd.notna(row_dims[d]) else 0.0 for d in DIMS_USED]
        radar_fig = go.Figure()
        radar_fig.add_trace(go.Scatterpolar(r=r_vals + [r_vals[0]], theta=DIMS_USED + [DIMS_USED[0]], name="Profilo", line=dict(color="black", width=2), fill="toself", fillcolor="rgba(28,130,62,0.25)"))
        radar_fig.update_layout(showlegend=False, polar=dict(radialaxis=dict(range=[0, 100])), height=420, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(radar_fig, use_container_width=True)

    st.markdown("---")
    st.markdown("## Profilo di Competenza")
    if DIMS_USED:
        dps_df = pd.DataFrame({"Dimensione": DIMS_USED, "Score": [float(row_dims[d]) if pd.notna(row_dims[d]) else np.nan for d in DIMS_USED]})
        dps_chart = (
            alt.Chart(dps_df)
            .mark_bar(**BAR_BORDER)
            .encode(
                y=alt.Y("Dimensione:N", sort=DIMS_USED, title=None),
                x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("Score:Q", scale=COLOR_DPS, legend=None),
                tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Score:Q", format=".1f")],
            )
            .properties(height=max(320, 34 * len(DIMS_USED)))
        )
        st.altair_chart(dps_chart, use_container_width=True)

    st.markdown("---")
    st.markdown("## Posizione rispetto ai percentili globali")
    rows_pct = []
    for dim in DIMS_USED:
        global_scores = pd.to_numeric(df_dims[dim], errors="coerce").dropna().values
        val = float(row_dims[dim]) if pd.notna(row_dims[dim]) else np.nan
        pct = (np.sum(global_scores <= val) / len(global_scores)) * 100.0 if len(global_scores) and pd.notna(val) else np.nan
        rows_pct.append({"Dimensione": dim, "Percentile globale": pct})
    pct_df = pd.DataFrame(rows_pct)
    if not pct_df.empty:
        pct_chart = (
            alt.Chart(pct_df)
            .mark_bar(**BAR_BORDER)
            .encode(
                y=alt.Y("Dimensione:N", sort=DIMS_USED, title=None),
                x=alt.X("Percentile globale:Q", title="Percentile globale (%)", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("Percentile globale:Q", scale=COLOR_DPS, legend=None),
                tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Percentile globale:Q", format=".1f")],
            )
            .properties(height=max(320, 34 * len(DIMS_USED)))
        )
        st.altair_chart(pct_chart, use_container_width=True)

    st.markdown("---")
    st.markdown("## Competenze dettagliate del profilo")
    rows_trans = []
    for col in COMP_COLS:
        if catalog.loc[catalog["Codice"] == col, "Tipo"].iloc[0] != "Trasversale":
            continue
        raw_level = row_rec.get(col, np.nan)
        level_int = int(raw_level) if pd.notna(raw_level) else np.nan
        rows_trans.append({"Competenza": CODE_TO_LABEL.get(col, col), "Livello": LEVEL_LABELS.get(level_int, "")})
    trans_df = pd.DataFrame(rows_trans)
    st.dataframe(trans_df, hide_index=True, use_container_width=True)

if "Specifiche" in famiglie_sel:
    active_spec_dims = [d for d in get_active_specific_dimensions_for_structure(str(row_dims["Struttura"]), structure_map) if d in df_spec_dims.columns]
    if active_spec_dims:
        st.markdown("---")
        st.markdown("## Competenze specifiche attive")
        spec_scores = [float(row_spec[d]) if pd.notna(row_spec[d]) else 0.0 for d in active_spec_dims]
        spec_radar = go.Figure()
        spec_radar.add_trace(go.Scatterpolar(r=spec_scores + [spec_scores[0]], theta=active_spec_dims + [active_spec_dims[0]], name="Specifiche", line=dict(color="#1b7f5a", width=2), fill="toself", fillcolor="rgba(27,127,90,0.20)"))
        spec_radar.update_layout(showlegend=False, polar=dict(radialaxis=dict(range=[0, 100])), height=420, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(spec_radar, use_container_width=True)

        spec_bar_df = pd.DataFrame({"Dimensione": active_spec_dims, "Score": [float(row_spec[d]) if pd.notna(row_spec[d]) else np.nan for d in active_spec_dims]})
        spec_chart = (
            alt.Chart(spec_bar_df)
            .mark_bar(**BAR_BORDER)
            .encode(
                y=alt.Y("Dimensione:N", sort=active_spec_dims, title=None),
                x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("Score:Q", scale=COLOR_SPEC, legend=None),
                tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Score:Q", format=".1f")],
            )
            .properties(height=max(280, 30 * len(active_spec_dims)))
        )
        st.altair_chart(spec_chart, use_container_width=True)

        for dim in active_spec_dims:
            with st.expander(dim, expanded=False):
                rows_dim = []
                for col in [c for c in get_codes_for_dimension(catalog, dim, tipo="Specifica") if c in df_rec.columns]:
                    raw_level = row_rec.get(col, np.nan)
                    level_int = int(raw_level) if pd.notna(raw_level) else np.nan
                    rows_dim.append({"Competenza": CODE_TO_LABEL.get(col, col), "Livello": LEVEL_LABELS.get(level_int, "")})
                if rows_dim:
                    st.dataframe(pd.DataFrame(rows_dim), hide_index=True, use_container_width=True)
    else:
        st.info("Nessuna competenza specifica attiva per la struttura selezionata.")
# --------------------------------------------------------------
# 4_Nurse_Clone.py
# Nurse Clone — trova i profili più simili a un infermiere target
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.graph_objects as go
from sklearn.metrics.pairwise import cosine_similarity
from utils.style import inject_css

from utils.data_loader import prepare_dataframe, code_to_label_map, get_transversal_dimensions, load_default_mapping, compute_specific_dimensions, get_active_specific_dimensions_for_selection

st.set_page_config(page_title="Cloner", page_icon="", layout="wide")
inject_css()
st.title("Cloner — Profilatore di Similarità")

GREEN_SCALE = alt.Scale(domain=[0, 100], range=["#eaf7ec", "#5ca36a", "#348d45", "#1f552a"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
COLOR_DPS = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])

excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Guida competenze** e **mappatura reparto-area**: integrate nell'applicativo."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_clone")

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
TRANS_DIMS = get_transversal_dimensions(catalog)
DIMS_USED = [d for d in TRANS_DIMS if d in df_dims.columns]

all_dim_order = []
for d in catalog["Dimensione"].astype(str).tolist():
    if d and d not in all_dim_order:
        all_dim_order.append(d)

dim_to_cols = {}
for _, r in catalog.iterrows():
    code = str(r["Codice"])
    dim = str(r.get("Dimensione", "")).strip()
    if dim and code in df_std.columns:
        dim_to_cols.setdefault(dim, []).append(code)

with st.sidebar:
    st.markdown("### Selezione pool e target")
    strutture = sorted(df_std["Struttura"].dropna().astype(str).unique().tolist())
    strutture_sel = st.multiselect("Strutture pool (opzionale)", strutture)
    famiglie_sel = st.multiselect("Famiglie competenze", ["Trasversali", "Specifiche"], default=["Trasversali", "Specifiche"])
    pool_df_std = df_std.copy()
    if strutture_sel:
        pool_df_std = pool_df_std[pool_df_std["Struttura"].isin(strutture_sel)]
    if pool_df_std.empty:
        st.warning("Nessun record nel pool selezionato.")
        st.stop()
    pool_df_std["label"] = pool_df_std["Nome"].astype(str) + " " + pool_df_std["Cognome"].astype(str) + " (" + pool_df_std["Struttura"].astype(str) + ")"
    target_label = st.selectbox("Infermiere target", pool_df_std["label"].tolist())
    target_id = pool_df_std.loc[pool_df_std["label"] == target_label, "ID"].iloc[0]

    st.markdown("---")
    st.markdown("### Filtri competenze")
    spec_active = [d for d in get_active_specific_dimensions_for_selection(strutture_sel, structure_map) if d in dim_to_cols]
    dim_options = []
    if "Trasversali" in famiglie_sel:
        dim_options.extend([d for d in DIMS_USED if d in dim_to_cols])
    if "Specifiche" in famiglie_sel:
        dim_options.extend(spec_active)
    dims_sel = st.multiselect("Dimensioni", dim_options)
    if not dims_sel:
        st.info("Seleziona almeno una **Dimensione** per continuare.")
        st.stop()
    candidate_comp_cols = []
    for d in dims_sel:
        candidate_comp_cols.extend(dim_to_cols.get(d, []))
    seen = set()
    candidate_comp_cols = [c for c in candidate_comp_cols if not (c in seen or seen.add(c))]
    candidate_comp_opts = [f"{CODE_TO_LABEL.get(c, c)} [{c}]" for c in candidate_comp_cols]
    opt_to_code = dict(zip(candidate_comp_opts, candidate_comp_cols))
    comps_sel = st.multiselect("Competenze (opzionale — se vuoto, usa tutte quelle delle dimensioni scelte)", candidate_comp_opts, default=[])

feat_cols = [opt_to_code[o] for o in comps_sel] if comps_sel else candidate_comp_cols
if not feat_cols:
    st.warning("Nessuna competenza disponibile per le dimensioni scelte.")
    st.stop()

row_target_std = df_std[df_std["ID"] == target_id].iloc[0]
row_target_dims = df_dims[df_dims["ID"] == target_id].iloc[0]
v_target = row_target_std[feat_cols].astype(float).fillna(row_target_std[feat_cols].astype(float).mean()).fillna(0).values.reshape(1, -1)

candidates = df_std[df_std["ID"] != target_id].copy()
if strutture_sel:
    candidates = candidates[candidates["Struttura"].isin(strutture_sel)]
X = candidates[feat_cols].astype(float).fillna(candidates[feat_cols].astype(float).mean()).fillna(0).values
sim = cosine_similarity(v_target, X).ravel()

ranking = candidates[["ID", "Nome", "Cognome", "Struttura"]].copy()
ranking["Similarity (0–100)"] = sim * 100.0
ranking = ranking.sort_values("Similarity (0–100)", ascending=False).reset_index(drop=True)

st.subheader("Risultati — profili più simili al target (0–100)")
st.caption(f"Target: **{row_target_std['Nome']} {row_target_std['Cognome']} ({row_target_std['Struttura']})**")
st.write(f"**Dimensioni selezionate:** {', '.join(dims_sel)}")
st.write(f"**Competenze usate per la similarità:** {len(feat_cols)}")
st.dataframe(ranking.assign(**{"Similarity (0–100)": ranking["Similarity (0–100)"].round(1)}), hide_index=True, use_container_width=True)

TOP_N = st.slider("Mostra TOP N (grafico)", min_value=5, max_value=min(15, len(ranking)), value=min(5, len(ranking)), step=1)
bars_df = ranking.head(TOP_N).copy()
bars_df["Etichetta"] = bars_df["Cognome"].astype(str) + " " + bars_df["Nome"].astype(str) + " (" + bars_df["Struttura"].astype(str) + ")"
bar_chart = (
    alt.Chart(bars_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Similarity (0–100):Q", title="Similarity 0–100"),
        y=alt.Y("Etichetta:N", sort=None, title=None),
        color=alt.Color("Similarity (0–100):Q", scale=GREEN_SCALE, legend=None),
        tooltip=[alt.Tooltip("Etichetta:N"), alt.Tooltip("Similarity (0–100):Q", format=".1f")],
    )
    .properties(height=36 * len(bars_df))
)
st.altair_chart(bar_chart, use_container_width=True)

st.markdown("### Confronta con un candidato del ranking")
default_labels = ranking["Cognome"].astype(str) + " " + ranking["Nome"].astype(str) + " (" + ranking["Struttura"].astype(str) + ")"
compare_choice = st.selectbox("Scegli infermiere da confrontare", bars_df["Etichetta"].tolist() if len(bars_df) else default_labels.tolist())
if compare_choice in bars_df["Etichetta"].values:
    compare_id = bars_df.loc[bars_df["Etichetta"] == compare_choice, "ID"].iloc[0]
else:
    tmp = ranking.copy(); tmp["Etichetta"] = default_labels
    compare_id = tmp.loc[tmp["Etichetta"] == compare_choice, "ID"].iloc[0]

row_compare_dims = df_dims[df_dims["ID"] == compare_id].iloc[0]
st.markdown("#### Radar — dimensioni trasversali")
r_target = [float(row_target_dims[d]) if pd.notna(row_target_dims[d]) else 0.0 for d in DIMS_USED]
r_compare = [float(row_compare_dims[d]) if pd.notna(row_compare_dims[d]) else 0.0 for d in DIMS_USED]
radar_fig = go.Figure()
radar_fig.add_trace(go.Scatterpolar(r=r_target + [r_target[0]], theta=DIMS_USED + [DIMS_USED[0]], name="Target", line=dict(color="black", width=2), fill="toself", fillcolor="rgba(28,130,62,0.25)"))
radar_fig.add_trace(go.Scatterpolar(r=r_compare + [r_compare[0]], theta=DIMS_USED + [DIMS_USED[0]], name="Comparato", line=dict(color="black", width=2), fill="toself", fillcolor="rgba(52,141,69,0.25)"))
radar_fig.update_layout(showlegend=True, polar=dict(radialaxis=dict(range=[0, 100])), height=430, margin=dict(l=10, r=10, t=10, b=10))
st.plotly_chart(radar_fig, use_container_width=True)

st.markdown("#### Confronto dimensioni DPS (Target vs Comparato)")
dims_target = pd.DataFrame({"Dimensione": DIMS_USED, "Score": [float(row_target_dims[d]) if pd.notna(row_target_dims[d]) else np.nan for d in DIMS_USED]})
dims_compare = pd.DataFrame({"Dimensione": DIMS_USED, "Score": [float(row_compare_dims[d]) if pd.notna(row_compare_dims[d]) else np.nan for d in DIMS_USED]})
col_t, col_c = st.columns(2)
with col_t:
    st.markdown("**Target**")
    chart_target = (
        alt.Chart(dims_target)
        .mark_bar(**BAR_BORDER)
        .encode(y=alt.Y("Dimensione:N", sort=DIMS_USED, title=None), x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])), color=alt.Color("Score:Q", scale=COLOR_DPS, legend=None), tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Score:Q", format=".1f")])
        .properties(height=max(320, 34 * len(DIMS_USED)))
    )
    st.altair_chart(chart_target, use_container_width=True)
with col_c:
    st.markdown("**Comparato**")
    chart_compare = (
        alt.Chart(dims_compare)
        .mark_bar(**BAR_BORDER)
        .encode(y=alt.Y("Dimensione:N", sort=DIMS_USED, title=None), x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])), color=alt.Color("Score:Q", scale=COLOR_DPS, legend=None), tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Score:Q", format=".1f")])
        .properties(height=max(320, 34 * len(DIMS_USED)))
    )
    st.altair_chart(chart_compare, use_container_width=True)

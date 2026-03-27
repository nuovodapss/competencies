from __future__ import annotations

import os
from io import BytesIO

import altair as alt
import pandas as pd
import plotly.express as px
import streamlit as st

from utils.style import inject_css
from utils.data_loader import (
    prepare_dataframe,
    load_default_mapping,
    compute_specific_dimensions,
    get_transversal_dimensions,
    get_active_specific_dimensions_for_selection,
)
from utils.model_cluster import run_clustering

st.set_page_config(page_title="Clustering DPS", page_icon="", layout="wide")
inject_css()
st.title("Modello di clustering")

BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
KEY_COLS = ["ID", "Nome", "Cognome", "Struttura"]


def normalize_key_columns(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        if c in out.columns:
            out[c] = out[c].astype(str).str.strip()
    return out


def dataframe_to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Sheet1") -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    output.seek(0)
    return output.getvalue()


def filter_by_structures(df: pd.DataFrame, selected_structures: list[str]) -> pd.DataFrame:
    if not selected_structures:
        return df.copy()
    return df[df["Struttura"].isin(selected_structures)].copy()


def build_clustered_dataframe(df_features: pd.DataFrame, clust_out: dict, feature_cols: list[str]) -> pd.DataFrame:
    labels = pd.Series(clust_out["labels"]).astype(int).to_numpy()
    df_clustered = df_features.copy()
    df_clustered["Cluster_raw"] = labels
    df_clustered["Cluster"] = [f"Cluster {int(x)}" for x in labels]
    probs_df = normalize_key_columns(clust_out["probs_df"].copy(), KEY_COLS)
    df_clustered = normalize_key_columns(df_clustered, KEY_COLS)
    df_clustered = df_clustered.merge(probs_df, on=KEY_COLS, how="left")
    prob_cols = [c for c in df_clustered.columns if c.startswith("Cluster ") and c != "Cluster"]
    for c in prob_cols + feature_cols:
        if c in df_clustered.columns:
            df_clustered[c] = pd.to_numeric(df_clustered[c], errors="coerce").round(2)
    return df_clustered


def build_original_plus_cluster_export(raw_df: pd.DataFrame, df_clustered: pd.DataFrame, feature_cols: list[str]) -> pd.DataFrame:
    raw_export = normalize_key_columns(raw_df.copy(), KEY_COLS)
    prob_cols = [c for c in df_clustered.columns if c.startswith("Cluster ") and c != "Cluster"]
    cluster_meta_cols = KEY_COLS + ["Cluster_raw", "Cluster"] + prob_cols + feature_cols
    cluster_meta_cols = [c for c in cluster_meta_cols if c in df_clustered.columns]
    return raw_export.merge(df_clustered[cluster_meta_cols].copy(), on=KEY_COLS, how="left")


excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Guida competenze** e **mappatura reparto-area**: integrate nell'applicativo."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_clustering")

raw_df = None
src_msg = ""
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
trans_cols = [d for d in get_transversal_dimensions(catalog) if d in df_dims.columns]
for c in KEY_COLS:
    if c in df_dims.columns:
        df_dims[c] = df_dims[c].astype(str).str.strip()
        df_spec_dims[c] = df_spec_dims[c].astype(str).str.strip()

with st.sidebar:
    st.markdown("### Filtri clustering")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura (vuoto = tutte)", strutture, default=[])
    famiglie_sel = st.multiselect("Famiglie competenze", ["Trasversali", "Specifiche"], default=["Trasversali", "Specifiche"])
    spec_pool = [d for d in get_active_specific_dimensions_for_selection(struttura_sel, structure_map) if d in df_spec_dims.columns]
    feature_options = []
    if "Trasversali" in famiglie_sel:
        feature_options.extend(trans_cols)
    if "Specifiche" in famiglie_sel:
        feature_options.extend(spec_pool)
    selected_features = st.multiselect("Dimensioni incluse", feature_options, default=feature_options)
    st.markdown("### Parametri embedding 3D")
    point_size = st.slider("Dimensione punti", 3, 14, 7, 1)
    opacity = st.slider("Opacità punti", 0.20, 1.00, 0.70, 0.05)

if not selected_features:
    st.error("Seleziona almeno una dimensione per il clustering.")
    st.stop()

base_df = df_dims[KEY_COLS].copy()
for col in selected_features:
    if col in df_dims.columns:
        base_df[col] = df_dims[col]
    else:
        base_df[col] = df_spec_dims[col]

base_df = filter_by_structures(base_df, struttura_sel)
if base_df.empty:
    st.error("Nessun infermiere per i filtri selezionati.")
    st.stop()

# imputazione leggera per consentire il clustering su specifiche attive miste
feature_df = base_df.copy()
for c in selected_features:
    s = pd.to_numeric(feature_df[c], errors="coerce")
    if s.notna().sum() == 0:
        feature_df[c] = 0.0
    else:
        feature_df[c] = s.fillna(s.mean())

st.markdown("## Modello di clustering")
with st.spinner("Calcolo clustering GMM..."):
    try:
        clust_out = run_clustering(feature_df.copy(), selected_features, k_min=2, k_max=8, random_state=42)
    except Exception as e:
        st.error(f"Errore nel clustering: {e}")
        st.stop()

k_opt = int(clust_out["k_opt"])
bic_table = clust_out["bic_table"].copy()
df_clustered = build_clustered_dataframe(feature_df, clust_out, selected_features)
df_view = df_clustered.copy()

st.caption(f"K ottimale (BIC): **{k_opt}** · Perimetro: **{', ' .join(famiglie_sel)}**")
with st.expander("Tabella BIC"):
    if "BIC" in bic_table.columns:
        bic_table["BIC"] = pd.to_numeric(bic_table["BIC"], errors="coerce").round(2)
    st.dataframe(bic_table, hide_index=True, use_container_width=True)

st.markdown("## Export dataset con cluster assegnato")
prob_cols = [c for c in df_clustered.columns if c.startswith("Cluster ") and c != "Cluster"]
export_cluster_cols = KEY_COLS + ["Cluster_raw", "Cluster"] + prob_cols + selected_features
export_cluster_cols = [c for c in export_cluster_cols if c in df_clustered.columns]
df_export_cluster = df_clustered[export_cluster_cols].copy()
df_export_original = build_original_plus_cluster_export(raw_df, df_clustered, selected_features)

col_dl1, col_dl2 = st.columns(2)
with col_dl1:
    st.download_button("Scarica XLSX clustering", data=dataframe_to_excel_bytes(df_export_cluster, sheet_name="Cluster assegnati"), file_name="clustering_dps_dataset_completo.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
with col_dl2:
    st.download_button("Scarica XLSX originale + cluster", data=dataframe_to_excel_bytes(df_export_original, sheet_name="Originale + cluster"), file_name="dataset_originale_con_cluster.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

st.markdown("---")
st.markdown("## Panoramica composizione cluster")
scope_label = ", ".join(struttura_sel) if struttura_sel else "Tutte le strutture"
col_info1, col_info2 = st.columns(2)
with col_info1:
    st.markdown("**Distribuzione globale del perimetro**")
    mix_global = df_clustered["Cluster"].value_counts(normalize=True).mul(100).sort_index().reset_index()
    mix_global.columns = ["Cluster", "Perc"]
    mix_global["Perc"] = mix_global["Perc"].round(1)
    st.dataframe(mix_global, hide_index=True, use_container_width=True)
with col_info2:
    st.markdown(f"**Distribuzione sul filtro ({scope_label})**")
    mix_view = df_view["Cluster"].value_counts(normalize=True).mul(100).sort_index().reset_index()
    mix_view.columns = ["Cluster", "Perc"]
    mix_view["Perc"] = mix_view["Perc"].round(1)
    st.dataframe(mix_view, hide_index=True, use_container_width=True)

st.markdown("---")
st.markdown("## Visualizzazione dei cluster")
embedding = clust_out.get("embedding_3d", None)
if embedding is not None:
    emb_df = pd.DataFrame(embedding).copy()
    emb_plot = df_clustered[KEY_COLS + ["Cluster"] + selected_features].copy()
    emb_plot["x"] = emb_df["x"].to_numpy(); emb_plot["y"] = emb_df["y"].to_numpy(); emb_plot["z"] = emb_df["z"].to_numpy()
    emb_plot["Media_clustering"] = emb_plot[selected_features].mean(axis=1).round(1)
    fig3d = px.scatter_3d(emb_plot, x="x", y="y", z="z", color="Cluster", hover_data=["ID", "Nome", "Cognome", "Struttura", "Media_clustering"])
    fig3d.update_traces(marker=dict(size=point_size, opacity=opacity, line=dict(color="black", width=0.5)))
    fig3d.update_layout(scene=dict(xaxis_title="Comp 1", yaxis_title="Comp 2", zaxis_title="Comp 3"), legend_title="Cluster")
    st.plotly_chart(fig3d, use_container_width=True)
else:
    st.info("Embedding 3D non disponibile.")

st.markdown("---")
st.markdown("## Composizione cluster per reparto")
comp_rows = []
for struttura in sorted(df_clustered["Struttura"].dropna().astype(str).unique().tolist()):
    sub = df_clustered[df_clustered["Struttura"] == struttura]
    mix = sub["Cluster"].value_counts(normalize=True).mul(100)
    for cluster_name, perc in mix.items():
        comp_rows.append({"Struttura": struttura, "Cluster": cluster_name, "Perc": float(perc)})
comp_df = pd.DataFrame(comp_rows)
if not comp_df.empty:
    chart_comp = (
        alt.Chart(comp_df)
        .mark_bar(stroke="black", strokeWidth=1)
        .encode(y=alt.Y("Struttura:N", title=None, sort=sorted(df_clustered["Struttura"].dropna().astype(str).unique().tolist())), x=alt.X("Perc:Q", stack="normalize", title="Composizione %"), color=alt.Color("Cluster:N", legend=alt.Legend(title="Cluster")), tooltip=[alt.Tooltip("Struttura:N"), alt.Tooltip("Cluster:N"), alt.Tooltip("Perc:Q", format=".1f")])
        .properties(height=max(220, 24 * comp_df["Struttura"].nunique()))
    )
    st.altair_chart(chart_comp, use_container_width=True)

st.markdown("---")
st.markdown("## Profili per cluster")
cluster_list = sorted(df_clustered["Cluster"].dropna().astype(str).unique().tolist())
sel_cluster = st.selectbox("Seleziona un cluster", cluster_list)
cluster_df = df_clustered[df_clustered["Cluster"] == sel_cluster].copy()
cluster_profile = cluster_df[selected_features].mean().reset_index(); cluster_profile.columns = ["Dimensione", "Media_cluster"]
global_profile = df_clustered[selected_features].mean().reset_index(); global_profile.columns = ["Dimensione", "Media_globale"]
prof = cluster_profile.merge(global_profile, on="Dimensione", how="left")
prof_melt = prof.melt(id_vars="Dimensione", value_vars=["Media_cluster", "Media_globale"], var_name="Tipo", value_name="Score")
prof_melt["Tipo"] = prof_melt["Tipo"].map({"Media_cluster": "Cluster", "Media_globale": "Globale"})
chart_prof = (
    alt.Chart(prof_melt)
    .mark_bar(**BAR_BORDER)
    .encode(y=alt.Y("Dimensione:N", sort=selected_features, title=None), x=alt.X("Score:Q", title="Score medio 0-100", scale=alt.Scale(domain=[0, 100])), color=alt.Color("Tipo:N", legend=alt.Legend(title="Confronto")), tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Tipo:N"), alt.Tooltip("Score:Q", format=".1f")])
    .properties(height=max(300, 36 * len(selected_features)))
)
st.altair_chart(chart_prof, use_container_width=True)
with st.expander("Centroidi cluster (media 0-100)"):
    st.dataframe(clust_out["centroids"].round(2), hide_index=True, use_container_width=True)

st.markdown("---")
st.markdown(f"## Infermieri appartenenti a {sel_cluster}")
cluster_df["Media_clustering"] = cluster_df[selected_features].mean(axis=1).round(1)
cols_to_show = KEY_COLS + ["Cluster", "Media_clustering"] + prob_cols + selected_features
cols_to_show = [c for c in cols_to_show if c in cluster_df.columns]
st.dataframe(cluster_df[cols_to_show].sort_values("Media_clustering", ascending=False), hide_index=True, use_container_width=True)

st.caption("La pagina mantiene la stessa struttura del clustering originale e permette di scegliere il perimetro su cui eseguire il modello.")

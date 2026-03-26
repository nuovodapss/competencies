
import pandas as pd
import streamlit as st

from utils.style import inject_css
from utils.data_loader import prepare_app_data
from utils.page_helpers import load_sources, validation_box, radar_chart, bar_chart

st.set_page_config(page_title="Dashboard generale", page_icon="", layout="wide")
inject_css()
st.title("Dashboard generale")

raw_df, guide_df, mapping_df = load_sources("dash", need_mapping=True)
app_data = prepare_app_data(raw_df, guide_df, mapping_df)
validation_box(app_data["validation"])

df_long = app_data["df_comp_long"]
df_trans = app_data["df_trans_dims"]
df_spec = app_data["df_spec_dims"]
trans_dims = app_data["transversal_dimensions"]
spec_dims = app_data["specific_dimensions"]

with st.sidebar:
    st.markdown("### Filtri")
    strutture = sorted(df_trans["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura", strutture, default=[])
    view_mode = st.radio("Vista", ["Tutte le competenze", "Solo Trasversali", "Solo Specifiche"], index=0)

mask = pd.Series(True, index=df_trans.index)
if struttura_sel:
    mask &= df_trans["Struttura"].astype(str).isin(struttura_sel)

sample_trans = df_trans.loc[mask].copy()
sample_spec = df_spec.loc[mask].copy()
sample_long = df_long[df_long["ID"].isin(sample_trans["ID"])].copy()

if sample_trans.empty:
    st.warning("Nessun dato disponibile per i filtri selezionati.")
    st.stop()

k1, k2, k3 = st.columns(3)
with k1:
    st.metric("Operatori inclusi", len(sample_trans))
with k2:
    st.metric("Competenze trasversali", int(sample_long[sample_long["Tipo"] == "Trasversale"]["Codice"].nunique()))
with k3:
    st.metric("Competenze specifiche attive", int(sample_long[(sample_long["Tipo"] == "Specifica") & (sample_long["Pertinente"])]["Codice"].nunique()))

def section_transversal():
    st.markdown("## Competenze Trasversali")
    mean_series = sample_trans[trans_dims].apply(pd.to_numeric, errors="coerce").mean().dropna()
    c1, c2 = st.columns([1.2, 1.2])
    with c1:
        radar_chart(mean_series, "Radar Trasversali")
    with c2:
        bar_df = mean_series.reset_index()
        bar_df.columns = ["Dimensione", "Score"]
        bar_chart(bar_df, "Dimensione", "Score", title="Media dimensioni trasversali")
    detail = (
        sample_long[(sample_long["Tipo"] == "Trasversale")]
        .groupby(["Codice", "Competenza", "Dimensione"], as_index=False)
        .agg(Score_medio=("Score_100", "mean"), Coverage=("Score_100", lambda s: s.notna().mean() * 100))
        .sort_values(["Dimensione", "Codice"])
    )
    detail["Score_medio"] = detail["Score_medio"].round(1)
    detail["Coverage"] = detail["Coverage"].round(1)
    st.dataframe(detail, use_container_width=True, hide_index=True)

def section_specific():
    st.markdown("## Competenze Specifiche")
    mean_series = sample_spec[spec_dims].apply(pd.to_numeric, errors="coerce").mean().dropna()
    if mean_series.empty:
        st.info("Nessuna dimensione specifica attiva nel campione filtrato.")
        return
    c1, c2 = st.columns([1.2, 1.2])
    with c1:
        radar_chart(mean_series, "Radar Specifiche")
    with c2:
        bar_df = mean_series.reset_index()
        bar_df.columns = ["Dimensione", "Score"]
        bar_chart(bar_df, "Dimensione", "Score", title="Media dimensioni specifiche")
    detail = (
        sample_long[(sample_long["Tipo"] == "Specifica") & (sample_long["Pertinente"])]
        .groupby(["Codice", "Competenza", "Dimensione"], as_index=False)
        .agg(Score_medio=("Score_100", "mean"), Coverage=("Score_100", lambda s: s.notna().mean() * 100))
        .sort_values(["Dimensione", "Codice"])
    )
    detail["Score_medio"] = detail["Score_medio"].round(1)
    detail["Coverage"] = detail["Coverage"].round(1)
    st.dataframe(detail, use_container_width=True, hide_index=True)

if view_mode in ["Tutte le competenze", "Solo Trasversali"]:
    section_transversal()
if view_mode in ["Tutte le competenze", "Solo Specifiche"]:
    section_specific()

st.markdown("## Tabella completa competenze")
full_detail = (
    sample_long[sample_long["Pertinente"]]
    .groupby(["Tipo", "Dimensione", "Codice", "Competenza"], as_index=False)
    .agg(Score_medio=("Score_100", "mean"), Coverage=("Score_100", lambda s: s.notna().mean() * 100))
    .sort_values(["Tipo", "Dimensione", "Codice"])
)
full_detail["Score_medio"] = full_detail["Score_medio"].round(1)
full_detail["Coverage"] = full_detail["Coverage"].round(1)
st.dataframe(full_detail, use_container_width=True, hide_index=True)

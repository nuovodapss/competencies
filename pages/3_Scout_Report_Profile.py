
import pandas as pd
import streamlit as st

from utils.style import inject_css
from utils.data_loader import prepare_app_data, get_active_specific_dimensions
from utils.model_cluster import run_clustering
from utils.page_helpers import load_sources, validation_box, radar_chart, bar_chart

st.set_page_config(page_title="Scout Report", page_icon="", layout="wide")
inject_css()
st.title("Scout Report — Profilo infermiere")

raw_df, guide_df, mapping_df = load_sources("scout", need_mapping=True)
app_data = prepare_app_data(raw_df, guide_df, mapping_df)
validation_box(app_data["validation"])

df_trans = app_data["df_trans_dims"].copy()
df_spec = app_data["df_spec_dims"].copy()
df_long = app_data["df_comp_long"].copy()
trans_dims = app_data["transversal_dimensions"]

for c in ["ID", "Nome", "Cognome", "Struttura"]:
    df_trans[c] = df_trans[c].astype(str)
    df_spec[c] = df_spec[c].astype(str)
    df_long[c] = df_long[c].astype(str)

with st.sidebar:
    strutture = sorted(df_trans["Struttura"].unique().tolist())
    struttura_sel = st.multiselect("Struttura (opzionale)", strutture)
    view = df_trans.copy()
    if struttura_sel:
        view = view[view["Struttura"].isin(struttura_sel)]
    view["label"] = view["Cognome"] + " " + view["Nome"] + " (" + view["Struttura"] + ", ID:" + view["ID"] + ")"
    target_label = st.selectbox("Seleziona infermiere", sorted(view["label"].tolist()))

target_id = view.loc[view["label"] == target_label, "ID"].iloc[0]
row_trans = df_trans[df_trans["ID"] == target_id].iloc[0]
row_spec = df_spec[df_spec["ID"] == target_id].iloc[0]
row_long = df_long[(df_long["ID"] == target_id) & (df_long["Pertinente"])].copy()
active_spec_dims = get_active_specific_dimensions(row_trans["Struttura"], app_data["structure_map"])

try:
    cluster_out = run_clustering(df_trans[["ID", "Nome", "Cognome", "Struttura"] + trans_dims].copy(), trans_dims, k_min=2, k_max=min(8, max(2, len(df_trans)-1)))
    cluster_labels = cluster_out["labels"].astype(int).tolist()
    cluster_map = {df_trans.iloc[i]["ID"]: f"Cluster {cluster_labels[i]}" for i in range(len(df_trans))}
    cluster_target = cluster_map.get(target_id, "n.d.")
except Exception:
    cluster_target = "n.d."

st.markdown("## Profilo anagrafico")
c1, c2, c3 = st.columns(3)
with c1:
    st.write(f"**ID**: {row_trans['ID']}")
    st.write(f"**Nome**: {row_trans['Nome']}")
    st.write(f"**Cognome**: {row_trans['Cognome']}")
with c2:
    st.write(f"**Struttura**: {row_trans['Struttura']}")
    st.write(f"**Cluster (trasversali)**: {cluster_target}")
with c3:
    trans_mean = pd.to_numeric(row_trans[trans_dims], errors='coerce').mean()
    spec_mean = pd.to_numeric(row_spec[active_spec_dims], errors='coerce').mean() if active_spec_dims else float('nan')
    st.metric("Media Trasversali", f"{trans_mean:.1f}" if pd.notna(trans_mean) else "n.d.")
    st.metric("Media Specifiche", f"{spec_mean:.1f}" if pd.notna(spec_mean) else "n.d.")

st.markdown("## Trasversali")
t1, t2 = st.columns([1.2, 1.2])
with t1:
    radar_chart(pd.to_numeric(row_trans[trans_dims], errors='coerce'), "Radar Trasversali")
with t2:
    trans_df = pd.DataFrame({"Dimensione": trans_dims, "Score": pd.to_numeric(row_trans[trans_dims], errors='coerce').values}).dropna()
    bar_chart(trans_df, "Dimensione", "Score", title="Profilo Trasversali")

st.markdown("## Specifiche")
if active_spec_dims:
    s1, s2 = st.columns([1.2, 1.2])
    with s1:
        radar_chart(pd.to_numeric(row_spec[active_spec_dims], errors='coerce'), "Radar Specifiche")
    with s2:
        spec_df = pd.DataFrame({"Dimensione": active_spec_dims, "Score": pd.to_numeric(row_spec[active_spec_dims], errors='coerce').values}).dropna()
        bar_chart(spec_df, "Dimensione", "Score", title="Profilo Specifiche")
else:
    st.info("Nessuna dimensione specifica attiva per questa struttura.")

st.markdown("## Dettaglio competenze")
detail = row_long[["Tipo", "Dimensione", "Codice", "Competenza", "Livello_testuale", "Score_100"]].copy()
detail["Score_100"] = pd.to_numeric(detail["Score_100"], errors="coerce").round(1)
detail = detail.sort_values(["Tipo", "Dimensione", "Codice"])
st.dataframe(detail, use_container_width=True, hide_index=True)

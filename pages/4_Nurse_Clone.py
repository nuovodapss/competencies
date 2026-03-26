
import pandas as pd
import streamlit as st
from sklearn.metrics.pairwise import cosine_similarity

from utils.style import inject_css
from utils.data_loader import prepare_app_data, get_active_specific_codes
from utils.page_helpers import load_sources, validation_box, prepare_cosine_inputs, radar_chart

st.set_page_config(page_title="Nurse Clone", page_icon="", layout="wide")
inject_css()
st.title("Nurse Clone")

raw_df, guide_df, mapping_df = load_sources("clone", need_mapping=True)
app_data = prepare_app_data(raw_df, guide_df, mapping_df)
validation_box(app_data["validation"])

df_trans = app_data["df_trans_dims"].copy()
df_spec = app_data["df_spec_dims"].copy()
df_std = app_data["df_std"].copy()
catalog = app_data["catalog"]
trans_dims = app_data["transversal_dimensions"]
spec_dims = app_data["specific_dimensions"]
code_to_label = dict(zip(catalog["Codice"].astype(str), catalog["Competenza"].astype(str)))

for d in [df_trans, df_spec, df_std]:
    for c in ["ID", "Nome", "Cognome", "Struttura"]:
        d[c] = d[c].astype(str)

base_meta = df_trans[["ID", "Nome", "Cognome", "Struttura"]].copy()
base_meta["label"] = base_meta["Cognome"] + " " + base_meta["Nome"] + " (" + base_meta["Struttura"] + ", ID:" + base_meta["ID"] + ")"

with st.sidebar:
    target_label = st.selectbox("Infermiere target", sorted(base_meta["label"].tolist()))
    pool_strutture = st.multiselect("Pool strutture", sorted(base_meta["Struttura"].unique().tolist()))
    mode = st.radio("Base similarità", ["Solo Trasversali", "Solo Specifiche", "Trasversali + Specifiche", "Manuale"], index=0)

target_id = base_meta.loc[base_meta["label"] == target_label, "ID"].iloc[0]
target_struttura = base_meta.loc[base_meta["ID"] == target_id, "Struttura"].iloc[0]

if pool_strutture:
    pool_ids = base_meta[base_meta["Struttura"].isin(pool_strutture)]["ID"].tolist()
else:
    pool_ids = base_meta["ID"].tolist()

pool_meta = base_meta[base_meta["ID"].isin(pool_ids)].copy()

if mode == "Solo Trasversali":
    feat_df = df_trans[["ID"] + trans_dims].copy()
    feature_cols = trans_dims
elif mode == "Solo Specifiche":
    active_codes = get_active_specific_codes(target_struttura, catalog, app_data["structure_map"])
    feature_cols = [c for c in active_codes if c in df_std.columns]
    feat_df = df_std[["ID"] + feature_cols].copy()
elif mode == "Trasversali + Specifiche":
    active_codes = get_active_specific_codes(target_struttura, catalog, app_data["structure_map"])
    feature_cols = trans_dims + [c for c in active_codes if c in df_std.columns]
    feat_df = df_trans[["ID"] + trans_dims].merge(df_std[["ID"] + [c for c in active_codes if c in df_std.columns]], on="ID", how="left")
else:
    with st.sidebar:
        manual_family = st.radio("Selezione manuale", ["Dimensioni trasversali", "Dimensioni specifiche", "Competenze"], index=0)
        if manual_family == "Dimensioni trasversali":
            chosen = st.multiselect("Dimensioni", trans_dims, default=trans_dims[: min(5, len(trans_dims))])
            feat_df = df_trans[["ID"] + chosen].copy()
            feature_cols = chosen
        elif manual_family == "Dimensioni specifiche":
            chosen = st.multiselect("Dimensioni", spec_dims, default=spec_dims[: min(5, len(spec_dims))])
            feat_df = df_spec[["ID"] + chosen].copy()
            feature_cols = chosen
        else:
            comp_opts = [f"{code_to_label.get(c, c)} [{c}]" for c in app_data["competence_codes"]]
            opt_map = dict(zip(comp_opts, app_data["competence_codes"]))
            chosen_opts = st.multiselect("Competenze", comp_opts, default=comp_opts[: min(8, len(comp_opts))])
            feature_cols = [opt_map[o] for o in chosen_opts]
            feat_df = df_std[["ID"] + feature_cols].copy()

feat_df = pool_meta[["ID", "Nome", "Cognome", "Struttura"]].merge(feat_df, on="ID", how="left")
matrix, used_cols = prepare_cosine_inputs(feat_df, feature_cols)
if target_id not in feat_df["ID"].tolist():
    st.error("Il target non rientra nel pool selezionato.")
    st.stop()

id_to_pos = {rid: i for i, rid in enumerate(feat_df["ID"].tolist())}
target_vec = matrix.loc[id_to_pos[target_id]:id_to_pos[target_id]].values
sims = cosine_similarity(target_vec, matrix.values).ravel()

ranking = feat_df[["ID", "Nome", "Cognome", "Struttura"]].copy()
ranking["Similarity"] = sims * 100
ranking = ranking[ranking["ID"] != target_id].sort_values("Similarity", ascending=False).reset_index(drop=True)

st.caption(f"Feature usate: {len(used_cols)}")
st.dataframe(ranking.assign(Similarity=ranking["Similarity"].round(1)), use_container_width=True, hide_index=True)

if ranking.empty:
    st.stop()

compare_id = ranking.iloc[0]["ID"]
compare_row = ranking.iloc[0]
compare_label = f"{compare_row['Cognome']} {compare_row['Nome']} ({compare_row['Struttura']})"
st.markdown(f"## Miglior match: {compare_label} — Similarità {compare_row['Similarity']:.1f}")

target_trans = df_trans[df_trans["ID"] == target_id].iloc[0]
match_trans = df_trans[df_trans["ID"] == compare_id].iloc[0]

c1, c2 = st.columns(2)
with c1:
    radar_chart(pd.to_numeric(target_trans[trans_dims], errors="coerce"), "Target — Trasversali")
with c2:
    radar_chart(pd.to_numeric(match_trans[trans_dims], errors="coerce"), "Clone — Trasversali")

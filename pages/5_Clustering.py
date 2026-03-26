
import pandas as pd
import streamlit as st
from sklearn.impute import SimpleImputer
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

from utils.style import inject_css
from utils.data_loader import prepare_app_data
from utils.page_helpers import load_sources, validation_box, heatmap_from_matrix, prepare_cosine_inputs

st.set_page_config(page_title="Clustering", page_icon="", layout="wide")
inject_css()
st.title("Clustering")

raw_df, guide_df, mapping_df = load_sources("cluster", need_mapping=True)
app_data = prepare_app_data(raw_df, guide_df, mapping_df)
validation_box(app_data["validation"])

df_trans = app_data["df_trans_dims"].copy()
df_spec = app_data["df_spec_dims"].copy()
df_std = app_data["df_std"].copy()
trans_dims = app_data["transversal_dimensions"]
spec_dims = app_data["specific_dimensions"]
catalog = app_data["catalog"]
code_to_label = dict(zip(catalog["Codice"].astype(str), catalog["Competenza"].astype(str)))

for d in [df_trans, df_spec, df_std]:
    for c in ["ID", "Nome", "Cognome", "Struttura"]:
        d[c] = d[c].astype(str)

with st.sidebar:
    strutture = sorted(df_trans["Struttura"].unique().tolist())
    struttura_sel = st.multiselect("Struttura", strutture)
    mode = st.radio("Base del clustering", ["Solo Trasversali", "Solo Specifiche", "Trasversali + Specifiche", "Manuale"], index=0)
    k = st.slider("Numero cluster", min_value=2, max_value=8, value=4)

meta = df_trans[["ID", "Nome", "Cognome", "Struttura"]].copy()
if struttura_sel:
    meta = meta[meta["Struttura"].isin(struttura_sel)]

if meta.empty:
    st.warning("Nessun dato disponibile per i filtri selezionati.")
    st.stop()

if mode == "Solo Trasversali":
    feature_cols = trans_dims
    feat_df = df_trans[["ID"] + feature_cols].copy()
elif mode == "Solo Specifiche":
    feature_cols = spec_dims
    feat_df = df_spec[["ID"] + feature_cols].copy()
elif mode == "Trasversali + Specifiche":
    feature_cols = trans_dims + spec_dims
    feat_df = df_trans[["ID"] + trans_dims].merge(df_spec[["ID"] + spec_dims], on="ID", how="left")
else:
    with st.sidebar:
        manual_kind = st.radio("Manuale su", ["Dimensioni trasversali", "Dimensioni specifiche", "Competenze"], index=0)
        if manual_kind == "Dimensioni trasversali":
            feature_cols = st.multiselect("Dimensioni", trans_dims, default=trans_dims[: min(5, len(trans_dims))])
            feat_df = df_trans[["ID"] + feature_cols].copy()
        elif manual_kind == "Dimensioni specifiche":
            feature_cols = st.multiselect("Dimensioni", spec_dims, default=spec_dims[: min(5, len(spec_dims))])
            feat_df = df_spec[["ID"] + feature_cols].copy()
        else:
            opts = [f"{code_to_label.get(c, c)} [{c}]" for c in app_data["competence_codes"]]
            opt_map = dict(zip(opts, app_data["competence_codes"]))
            sel = st.multiselect("Competenze", opts, default=opts[: min(10, len(opts))])
            feature_cols = [opt_map[o] for o in sel]
            feat_df = df_std[["ID"] + feature_cols].copy()

feat_df = meta.merge(feat_df, on="ID", how="left")
matrix, used_cols = prepare_cosine_inputs(feat_df, feature_cols)

if len(feat_df) < k:
    st.warning("Riduci il numero di cluster oppure amplia il campione.")
    st.stop()

imp = SimpleImputer(strategy="mean")
X = imp.fit_transform(matrix.values)
X = StandardScaler().fit_transform(X)
gmm = GaussianMixture(n_components=k, random_state=42, n_init=10)
labels = gmm.fit_predict(X) + 1

out = feat_df[["ID", "Nome", "Cognome", "Struttura"]].copy()
out["Cluster"] = [f"Cluster {x}" for x in labels]
st.caption(f"Feature usate: {len(used_cols)}")
st.dataframe(out, use_container_width=True, hide_index=True)

profile = feat_df[used_cols].copy()
profile["Cluster"] = out["Cluster"].values
cluster_means = profile.groupby("Cluster")[used_cols].mean().reset_index()
heat_long = cluster_means.melt(id_vars="Cluster", var_name="Feature", value_name="Valore")
heatmap_from_matrix(heat_long, "Cluster", "Feature", "Valore", title="Profili medi dei cluster", domain=[0, 100])

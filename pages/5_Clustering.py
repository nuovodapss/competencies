# --------------------------------------------------------------
# 5_🧬_Clustering_DPS.py
# Pagina SOLO clustering DPS:
#  - Clustering GMM (BIC) su 8 dimensioni DPS
#  - Plot 3D embedding (come Scout Report)
#  - Composizione per struttura (100% stacked)
#  - Profili DPS per cluster + lista infermieri
#
# NOTE:
#  - NON usa più la vecchia palette cluster verde (cluster_palette.py)
#  - Colori cluster = palette categoriale standard (come in Dashboard cluster mix)
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.express as px
from utils.style import inject_css

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering
from io import BytesIO


st.set_page_config(page_title="Clustering DPS", page_icon="", layout="wide")
inject_css()
st.title("Clustering DPS — GMM & Profili")

# ---------------------------
# Costanti DPS
# ---------------------------
DIMENSIONS_ORDER = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]

BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
COLOR_DPS = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso→verde

# ---------------------------
# Caricamento dati (Nuova struttura: Dataset Definitivo + Dataset Guida)
# ---------------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()      # Dataset Definitivo
guide_env = os.getenv("GUIDE_PATH", "").strip()     # Dataset Guida

with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Dataset Guida**: imposta `GUIDE_PATH` oppure carica qui sotto.\n"
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_clustering")
    uploaded_guide = st.file_uploader("Carica Dataset Guida (.xlsx)", type=["xlsx"], key="guide_clustering")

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

guide_df, guide_msg = None, ""
if guide_env:
    try:
        guide_df = pd.read_excel(guide_env)
        guide_msg = f"Guida da GUIDE_PATH: `{guide_env}`"
    except Exception as e:
        st.error(f"Errore lettura GUIDE_PATH: {e}")
elif uploaded_guide is not None:
    try:
        guide_df = pd.read_excel(uploaded_guide)
        guide_msg = "Guida da upload"
    except Exception as e:
        st.error(f"Errore lettura Dataset Guida: {e}")

if not guide_msg:
    guide_msg = "Guida: repository (data/catalog_competenze.csv)"

st.caption(f"**Sorgente dati**: {src_msg} · {guide_msg}")
if raw_df is None:
    st.stop()

# df_rec: 0–5; df_std: competenze 0–100; df_dims: 8 dimensioni 0–100
df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, guide_df)

# Anagrafiche come stringa
for c in ["ID", "Nome", "Cognome", "Struttura"]:
    if c in df_dims.columns:
        df_dims[c] = df_dims[c].astype(str)

# ---------------------------
# Sidebar: filtri clustering
# ---------------------------
with st.sidebar:
    st.markdown("### Filtri clustering")
    strutture = sorted(df_dims["Struttura"].dropna().unique().tolist())
    struttura_sel = st.multiselect("Struttura (vuoto = tutte)", strutture, default=[])

    st.markdown("### Parametri embedding (solo visual)")
    point_size = st.slider("Dimensione punti 3D", 3, 14, 7, 1)
    opacity = st.slider("Opacità punti 3D", 0.2, 1.0, 0.7, 0.05)

if struttura_sel:
    df_view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
    scope_label = ", ".join(struttura_sel)
else:
    df_view = df_dims.copy()
    scope_label = "Tutte le strutture"

if df_view.empty:
    st.error("Nessun infermiere per i filtri selezionati.")
    st.stop()

# ---------------------------
# Clustering GMM (globale)
# ---------------------------
st.markdown("## Modello di clustering")

with st.spinner("Calcolo clustering GMM sulle dimensioni DPS…"):
    clust_out = run_clustering(
        df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42
    )

k_opt = clust_out["k_opt"]
labels_all = np.array(clust_out["labels"])  # array di etichette cluster
st.caption(f"K ottimale (BIC): **{k_opt}**")

# Mappo etichette a "Cluster 1", "Cluster 2", ... in modo stabile
unique_labels = sorted(pd.unique(labels_all))
label_map = {lab: f"Cluster {i+1}" for i, lab in enumerate(unique_labels)}
cluster_names = np.array([label_map[lab] for lab in labels_all])

df_clustered = df_dims.copy()
df_clustered["Cluster_raw"] = labels_all
df_clustered["Cluster"] = cluster_names

# Dataset originale + cluster
raw_export = raw_df.copy()

# Converto a stringa le chiavi per merge coerente
for c in ["ID", "Nome", "Cognome", "Struttura"]:
    if c in raw_export.columns:
        raw_export[c] = raw_export[c].astype(str)

cluster_meta = df_export.copy()

raw_export = raw_export.merge(
    cluster_meta,
    on=["ID", "Nome", "Cognome", "Struttura"],
    how="left"
)

xlsx_data = to_excel_bytes(raw_export)

st.download_button(
    label="Scarica .xlsx",
    data=xlsx_data,
    file_name="dataset_originale_con_cluster.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

# Vista filtrata con cluster (usiamo i filtri scelti in sidebar)
if struttura_sel:
    df_view = df_clustered[df_clustered["Struttura"].isin(struttura_sel)].copy()
else:
    df_view = df_clustered.copy()

# Panoramica cluster global / filtrato
st.markdown("## Panoramica composizione cluster")

col_info1, col_info2 = st.columns(2)

with col_info1:
    st.markdown("**Distribuzione globale (Ospedale)**")
    mix_global = (
        df_clustered["Cluster"]
        .value_counts(normalize=True)
        .mul(100)
        .sort_index()
        .reset_index()
    )
    mix_global.columns = ["Cluster", "Perc"]
    st.dataframe(
        mix_global.assign(Perc=mix_global["Perc"].round(1)),
        hide_index=True,
        use_container_width=True,
    )

with col_info2:
    st.markdown(f"**Distribuzione sul filtro ({scope_label})**")
    if df_view.empty:
        st.info("Nessun dato per il filtro selezionato.")
        mix_view = pd.DataFrame(columns=["Cluster", "Perc"])
    else:
        mix_view = (
            df_view["Cluster"]
            .value_counts(normalize=True)
            .mul(100)
            .sort_index()
            .reset_index()
        )
        mix_view.columns = ["Cluster", "Perc"]
    st.dataframe(
        mix_view.assign(Perc=mix_view["Perc"].round(1)),
        hide_index=True,
        use_container_width=True,
    )

st.markdown("---")

# ---------------------------
#Plot 3D embedding (come Scout Report)
# ---------------------------
st.markdown("## Visualizzazione dei Cluster")

embedding = clust_out.get("embedding_3d", None)

if embedding is None:
    st.info("L'output di `run_clustering` non contiene `embedding_3d`. Impossibile costruire il plot 3D.")
else:
    emb = np.asarray(embedding)
    if emb.shape[0] != len(df_clustered):
        st.warning("Dimensione embedding 3D non coerente con il numero di righe. Plot 3D disabilitato.")
    else:
        emb_df = df_clustered.copy()
        emb_df["x"] = emb[:, 0]
        emb_df["y"] = emb[:, 1]
        emb_df["z"] = emb[:, 2]

        # Applico filtro strutture anche qui
        if struttura_sel:
            emb_df = emb_df[emb_df["Struttura"].isin(struttura_sel)].copy()

        st.caption(
            "Embedding 3D ottenuto da `run_clustering` (es. PCA/UMAP sulle 8 dimensioni DPS). "
            "Colore = cluster, hover con Nome, Cognome, Struttura e media DPS."
        )

        # Media DPS per hover
        emb_df["Media_DPS"] = emb_df[DIMENSIONS_ORDER].mean(axis=1).round(1)

        fig3d = px.scatter_3d(
            emb_df,
            x="x",
            y="y",
            z="z",
            color="Cluster",  # stessa logica di colore della sezione cluster mix
            hover_data=["ID", "Nome", "Cognome", "Struttura", "Media_DPS"],
        )
        fig3d.update_traces(
            marker=dict(
                size=point_size,
                opacity=opacity,
                line=dict(color="black", width=0.5),
            )
        )
        fig3d.update_layout(
            scene=dict(
                xaxis_title="Comp 1",
                yaxis_title="Comp 2",
                zaxis_title="Comp 3",
            ),
            legend_title="Cluster",
        )
        st.plotly_chart(fig3d, use_container_width=True)

st.markdown("---")

# ---------------------------
# 3️⃣ Composizione cluster per Struttura (100% stacked)
# ---------------------------
st.markdown("## Composizione cluster per reparto")

# Costruisco tabella: Struttura × Cluster → %
comp_rows = []
for struttura in sorted(df_clustered["Struttura"].unique()):
    sub = df_clustered[df_clustered["Struttura"] == struttura]
    if sub.empty:
        continue
    mix = sub["Cluster"].value_counts(normalize=True).mul(100)
    for cl_name, perc in mix.items():
        comp_rows.append({"Struttura": struttura, "Cluster": cl_name, "Perc": perc})

comp_df = pd.DataFrame(comp_rows)
if comp_df.empty:
    st.info("Nessuna composizione disponibile.")
else:
    chart_comp = (
        alt.Chart(comp_df)
        .mark_bar(stroke="black", strokeWidth=1)
        .encode(
            y=alt.Y(
                "Struttura:N",
                title=None,
                sort=sorted(df_clustered["Struttura"].unique().tolist()),
            ),
            x=alt.X("Perc:Q", stack="normalize", title="Composizione %"),
            color=alt.Color("Cluster:N", legend=alt.Legend(title="Cluster")),
            tooltip=[
                alt.Tooltip("Struttura:N"),
                alt.Tooltip("Cluster:N"),
                alt.Tooltip("Perc:Q", format=".1f"),
            ],
        )
        .properties(height=max(200, 25 * comp_df["Struttura"].nunique()))
    )
    st.altair_chart(chart_comp, use_container_width=True)

st.markdown("---")

# ---------------------------
# 4️⃣ Profili DPS per cluster
# ---------------------------
st.markdown("## Profili per cluster")

cluster_list = sorted(df_clustered["Cluster"].unique().tolist())
sel_cluster = st.selectbox("Seleziona un cluster", cluster_list)

cluster_df = df_clustered[df_clustered["Cluster"] == sel_cluster].copy()
cluster_profile = cluster_df[DIMENSIONS_ORDER].mean().reset_index()
cluster_profile.columns = ["Dimensione", "Media_cluster"]

global_profile = df_clustered[DIMENSIONS_ORDER].mean().reset_index()
global_profile.columns = ["Dimensione", "Media_globale"]

prof = cluster_profile.merge(global_profile, on="Dimensione", how="left")

st.markdown(f"### Profilo DPS — {sel_cluster}")

# Grafico barre orizzontali: cluster vs globale (affiancate)
prof_melt = prof.melt(
    id_vars="Dimensione",
    value_vars=["Media_cluster", "Media_globale"],
    var_name="Tipo",
    value_name="Score",
)

prof_melt["Tipo"] = prof_melt["Tipo"].map(
    {"Media_cluster": "Cluster", "Media_globale": "Globale"}
)

chart_prof = (
    alt.Chart(prof_melt)
    .mark_bar(**BAR_BORDER)
    .encode(
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        x=alt.X("Score:Q", title="Score medio 0–100", scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("Tipo:N", legend=alt.Legend(title="Confronto")),
        tooltip=[
            "Dimensione:N",
            "Tipo:N",
            alt.Tooltip("Score:Q", format=".1f"),
        ],
    )
    .properties(height=320)
)
st.altair_chart(chart_prof, use_container_width=True)

# ---------------------------
# 5️⃣ Infermieri nel cluster selezionato
# ---------------------------
st.markdown(f"### Infermieri appartenenti a {sel_cluster}")

cluster_df["Media_DPS"] = cluster_df[DIMENSIONS_ORDER].mean(axis=1).round(1)
cols_to_show = ["ID", "Nome", "Cognome", "Struttura", "Media_DPS"] + DIMENSIONS_ORDER

st.dataframe(
    cluster_df[cols_to_show].sort_values("Media_DPS", ascending=False),
    use_container_width=True,
)

st.caption(
    "Questa pagina usa lo stesso modello GMM della Dashboard (K ottimale via BIC). "
    "I colori dei cluster non usano la vecchia palette verde dello Scout Report, "
    "ma la stessa logica categoriale della sezione 'Cluster mix (GMM, Pie + barre 100% stacked)'."
)


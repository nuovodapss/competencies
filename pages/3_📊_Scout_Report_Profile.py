# --------------------------------------------------------------
# 3_📊_Scout_Report_Profile.py
# Scout Report + Profile Lookup + Best per Profile (+ 3D UMAP)
#
# Contenuti:
#  - Selezione: Struttura → Infermiere
#  - Radar Plot 8 dimensioni DPS (0–100)
#  - Barre orizzontali: appartenenza ai cluster (0–100)
#  - Percentili GLOBALI nelle 8 dimensioni
#  - Tabella singole competenze: livello nominale + score 0–100 + percentile globale
#  - Best per Profile: seleziono un cluster e vedo i TOP (tabella + barre)
#  - Visualizzazione 3D (UMAP) dei cluster con bordo nero
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.express as px

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering, best_for_cluster

st.set_page_config(page_title="Scout Report Profiler", page_icon="📊", layout="wide")
st.title("Scout Report Profilatura Competenze")

# ----- Costanti UI -----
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
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso→verde
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# ----- Sorgente dati -----
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Preferito: variabile d’ambiente `EXCEL_PATH`.")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        src_msg = f"EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore EXCEL_PATH: {e}")
        st.stop()
elif uploaded is not None:
    try:
        raw_df = pd.read_excel(uploaded)
        src_msg = "Upload locale"
    except Exception as e:
        st.error(f"Errore file upload: {e}")
        st.stop()
else:
    st.info("Carica un file o imposta EXCEL_PATH per continuare.")
    st.stop()

st.caption(f"**Sorgente dati**: {src_msg}")

# ----- Pre-processing -----
# prepare_dataframe → df_recoded (1..5), df_standardized (0..100), df_dimensions (0..100)
df_rec, df_std, df_dims = prepare_dataframe(raw_df)

# ----- Selezione Struttura → Infermiere -----
with st.sidebar:
    st.markdown("### Selezione")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.selectbox("Struttura", ["— scegli —"] + strutture)

if struttura_sel == "— scegli —":
    st.info("Seleziona una **Struttura** dalla sidebar per continuare.")
    st.stop()

df_uo_dims = df_dims[df_dims["Struttura"].astype(str) == struttura_sel].copy()
df_uo_std  = df_std [df_std ["Struttura"].astype(str) == struttura_sel].copy()
df_uo_rec  = df_rec [df_rec ["Struttura"].astype(str) == struttura_sel].copy()

if df_uo_dims.empty:
    st.warning("Nessun infermiere trovato per la struttura selezionata.")
    st.stop()

df_uo_dims["label"] = (
    df_uo_dims["Nome"].astype(str) + " " +
    df_uo_dims["Cognome"].astype(str) + " (" +
    df_uo_dims["Struttura"].astype(str) + ")"
)
options = df_uo_dims[["ID", "label"]].values.tolist()
label2id = {lab: _id for _id, lab in options}

with st.sidebar:
    nurse_label = st.selectbox("Infermiere", ["— scegli —"] + [o[1] for o in options])

if nurse_label == "— scegli —":
    st.info("Seleziona un **Infermiere** per mostrare il profilo.")
    st.stop()

nurse_id = label2id[nurse_label]

row_dims = df_uo_dims[df_uo_dims["ID"] == nurse_id].iloc[0]
row_std  = df_uo_std [df_uo_std ["ID"] == nurse_id].iloc[0]
row_rec  = df_uo_rec [df_uo_rec ["ID"] == nurse_id].iloc[0]

nome_full = f"{row_dims['Nome']} {row_dims['Cognome']}"
st.subheader(f"{nome_full} — {row_dims['Struttura']}")

# ----- Clustering (GMM + UMAP 3D) su 8 dimensioni GLOBALI -----
with st.spinner("Calcolo cluster (GMM, K via BIC) e embedding 3D UMAP..."):
    clust_out = run_clustering(df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42)

k_opt        = clust_out["k_opt"]
probs_df     = clust_out["probs_df"]        # ID, Nome, Cognome, Struttura, Cluster 1..K
labels_ser   = clust_out["labels"]          # 1..K
centroids_df = clust_out["centroids"]       # medie 0–100 per cluster
embedding_3d = clust_out["embedding_3d"]    # x,y,z,Cluster
dim_cols     = clust_out["dim_cols"]        # in pratica = DIMENSIONS_ORDER presenti

st.success(f"Cluster trovati: **{k_opt}** (selezionati con BIC).")

# ----- (1) RADAR PLOT 8 dimensioni (Plotly) -----
st.markdown("### Radar — 8 dimensioni DPS (0–100)")

radar_vals = [float(row_dims[dim]) for dim in DIMENSIONS_ORDER]

import plotly.graph_objects as go
radar_fig = go.Figure()

radar_fig.add_trace(go.Scatterpolar(
    r=radar_vals + [radar_vals[0]],
    theta=DIMENSIONS_ORDER + [DIMENSIONS_ORDER[0]],
    name=nome_full,
    line=dict(color="black", width=2),                  # bordo nero
    fill='toself',
    fillcolor="rgba(28,130,62,0.25)"                    # PALETTE LOMBARDIA MATCH nurse clone target
))

radar_fig.update_layout(
    showlegend=False,
    polar=dict(radialaxis=dict(range=[0, 100], tickfont=dict(size=10))),
    margin=dict(l=10, r=10, t=10, b=10),
    height=420
)

st.plotly_chart(radar_fig, use_container_width=True)


# ----- (2) Appartenenza ai cluster (bar orizzontali 0–100) -----
st.markdown("### Appartenenza ai cluster (0–100)")
# estraggo la riga dell'infermiere
probs_row = probs_df[probs_df["ID"] == nurse_id].iloc[0]
cluster_cols = [c for c in probs_df.columns if c.startswith("Cluster ")]
bars_df = pd.DataFrame({
    "Cluster": cluster_cols,
    "Score": [float(probs_row[c]) for c in cluster_cols]
}).sort_values("Score", ascending=True)  # ascendente per avere il più alto in alto nel grafico orizzontale

bar_chart = (
    alt.Chart(bars_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Score:Q", title="Probabilità 0–100"),
        y=alt.Y("Cluster:N", sort=None, title=None),
        color=alt.Color("Score:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[alt.Tooltip("Cluster:N"), alt.Tooltip("Score:Q", format=".1f")]
    )
    .properties(height=40 * len(bars_df))
)
st.altair_chart(bar_chart, use_container_width=True)

# ----- (3) Percentili GLOBALI nelle 8 dimensioni -----
st.markdown("### Percentili GLOBALI nelle dimensioni")
dim_percentiles = []
for dim in DIMENSIONS_ORDER:
    if dim in df_dims.columns:
        # percentile globale = rank pct sull'intero df_dims
        pct = (df_dims[dim].rank(pct=True) * 100).iloc[df_dims.index[df_dims["ID"] == nurse_id]].values[0]
        dim_percentiles.append({"Dimensione": dim, "Percentile": float(pct)})

pct_df = pd.DataFrame(dim_percentiles)

pct_chart = (
    alt.Chart(pct_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Percentile:Q", title="Percentile (globale)"),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Percentile:Q", scale=alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"]), legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Percentile:Q", format=".1f")]
    )
    .properties(height=300)
)
st.altair_chart(pct_chart, use_container_width=True)

# ----- (4) Tabella singole competenze: livello + score + percentile globale -----
st.markdown("### Dettaglio competenze (livello, score 0–100, percentile globale)")
# mapping livello inverso
REV_LEVEL_MAP = {0: "NA", 1: "N", 2: "Pav", 3: "C", 4: "A", 5: "E"}
comp_cols = df_std.columns[4:]

# percentili GLOBALI per ogni competenza (sul df_std globale)
percentile_lookup = {}
for col in comp_cols:
    percentile_lookup[col] = (df_std[col].rank(pct=True) * 100)

rows = []
for col in comp_cols:
    lvl = REV_LEVEL_MAP.get(int(row_rec[col]), "N")
    score = float(row_std[col])
    pct = float(percentile_lookup[col].iloc[df_std.index[df_std["ID"] == nurse_id]].values[0])
    rows.append({
        "Competenza": str(col),
        "Livello": lvl,
        "Score (0–100)": score,
        "Percentile (globale)": pct
    })

tbl = pd.DataFrame(rows).sort_values("Percentile (globale)", ascending=False).reset_index(drop=True)

# --- heatmap percentile rosso → verde + bordo nero ---
import matplotlib.colors as mcolors
cmap = mcolors.LinearSegmentedColormap.from_list("", ["red", "yellow", "green"])

def color_percentile(val):
    color = mcolors.rgb2hex(cmap(val/100))
    return f"background-color:{color}; border:1px solid black;"

styled_tbl = (
    tbl.assign(**{
        "Score (0–100)": tbl["Score (0–100)"].round(1),
        "Percentile (globale)": tbl["Percentile (globale)"].round(1)
    })
    .style
    .applymap(color_percentile, subset=["Percentile (globale)"])
)

st.dataframe(styled_tbl, hide_index=True, use_container_width=True)


# ----- (5) Best per Profile -----
st.markdown("### Best per Profile")
cluster_choice = st.selectbox("Scegli un cluster", cluster_cols)
TOP_N = st.slider("Mostra TOP N", min_value=5, max_value=50, value=20, step=1)

best_df = best_for_cluster(probs_df, cluster_choice, top_n=TOP_N)
best_df["Etichetta"] = (
    best_df["Cognome"].astype(str) + " " +
    best_df["Nome"].astype(str) + " (" +
    best_df["Struttura"].astype(str) + ")"
)

c1, c2 = st.columns([1.2, 1])
with c1:
    best_chart = (
        alt.Chart(best_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Etichetta:N", sort=None, title=None),
            y=alt.Y("Score Cluster (0–100):Q", title="Score Cluster (0–100)"),
            color=alt.Color("Score Cluster (0–100):Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Etichetta:N"), alt.Tooltip("Score Cluster (0–100):Q", format=".1f")]
        )
        .properties(height=420)
    )
    st.altair_chart(best_chart, use_container_width=True)

with c2:
    st.metric("Media cluster scelto (TOP N)", f"{best_df['Score Cluster (0–100)'].head(TOP_N).mean():.1f}")
    st.metric("N cluster", f"{len(cluster_cols)}")
    st.metric("K ottimale (BIC)", f"{k_opt}")

st.dataframe(best_df.drop(columns=["Etichetta"]), hide_index=True, use_container_width=True)

# ----- (6) Clustering 3D (UMAP) con bordo nero -----
st.markdown("### Visualizzazione 3D Clustering (UMAP)")
# Colori cluster (plotly assegna palette; bordo nero via marker.line)
umap_df = embedding_3d.merge(
    df_dims[["ID", "Nome", "Cognome", "Struttura"]],
    left_index=True, right_index=True, how="left"
)
umap_df["label"] = umap_df["Cognome"].astype(str) + " " + umap_df["Nome"].astype(str)

fig3d = px.scatter_3d(
    umap_df,
    x="x", y="y", z="z",
    color="Cluster",
    hover_name="label",
    hover_data={"Struttura": True, "x": False, "y": False, "z": False},
)
# bordo nero
fig3d.update_traces(marker=dict(line=dict(width=1, color="black")))
fig3d.update_layout(margin=dict(l=0, r=0, t=20, b=0), height=520)
st.plotly_chart(fig3d, use_container_width=True)

with st.expander("Dettagli modello (BIC e centroidi)"):
    st.markdown("**BIC per K** (si sceglie il minimo):")
    st.dataframe(clust_out["bic_table"].sort_values("K"), use_container_width=True)
    st.markdown("**Centroidi cluster (medie 0–100 per dimensione):**")
    st.dataframe(centroids_df, use_container_width=True)

st.caption("Palette: rosso (valori bassi) → verde (alti); tutte le barre con bordo nero. Radar e 3D con bordo nero.")


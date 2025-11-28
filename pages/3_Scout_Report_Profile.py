# --------------------------------------------------------------
# 3_📊_Scout_Report_Profile.py
# Scout Report / Profile Lookup
#
# Funzioni:
#  - Selezione infermiere (filtrabile per Struttura)
#  - Profilo sintetico DPS 0–100
#  - Radar 8 dimensioni DPS
#  - Barre DPS (heatmap 0–100 rosso→verde, bordo nero)
#  - Tabella competenze (livello 0–5 + label + 0–100)
#  - Info clustering GMM globale (K ottimale, cluster assegnato, composizione %)
#
# NOTE:
#  - Nessun plot 3D qui → il 3D vive nella pagina "Clustering DPS"
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.graph_objects as go

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

st.set_page_config(page_title="📊 Scout Report", page_icon="📊", layout="wide")
st.title("📊 Scout Report — Profilo infermiere")

# -------------------- Costanti --------------------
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

# Heatmap DPS rosso→verde con bordo nero
COLOR_DPS = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# Mapping livelli competenza
LEVEL_LABELS = {
    0: "NA",
    1: "N",
    2: "Pav",
    3: "C",
    4: "A",
    5: "E",
}

# -------------------- Sorgente dati --------------------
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

# Pre-processing: df_rec (0..5), df_std (0..100 competenze), df_dims (8 dimensioni 0..100)
df_rec, df_std, df_dims = prepare_dataframe(raw_df)

# Garantisco tipi stringa su colonne anagrafiche
for col in ["ID", "Nome", "Cognome", "Struttura"]:
    if col in df_dims.columns:
        df_dims[col] = df_dims[col].astype(str)
        df_std[col] = df_std[col].astype(str)
        df_rec[col] = df_rec[col].astype(str)

# Dimensioni effettivamente presenti
DIMS_USED = [d for d in DIMENSIONS_ORDER if d in df_dims.columns]

# Competences columns (0..100)
COMP_COLS = df_std.columns[4:].tolist()

# -------------------- Sidebar: selezione profilo --------------------
with st.sidebar:
    st.markdown("### Filtri Scout Report")

    strutture = sorted(df_dims["Struttura"].dropna().unique().tolist())
    struttura_sel = st.multiselect("Struttura (opzionale)", strutture)

    view = df_dims.copy()
    if struttura_sel:
        view = view[view["Struttura"].isin(struttura_sel)]

    if view.empty:
        st.warning("Nessun infermiere per i filtri selezionati.")
        st.stop()

    view = view.copy()
    view["label"] = (
        view["Cognome"].astype(str)
        + " "
        + view["Nome"].astype(str)
        + " ("
        + view["Struttura"].astype(str)
        + ", ID:"
        + view["ID"].astype(str)
        + ")"
    )

    target_label = st.selectbox("Seleziona infermiere", sorted(view["label"].tolist()))
    target_id = view.loc[view["label"] == target_label, "ID"].iloc[0]

# Row target in tutte le viste
row_dims = df_dims[df_dims["ID"] == target_id].iloc[0]
row_std = df_std[df_std["ID"] == target_id].iloc[0]
row_rec = df_rec[df_rec["ID"] == target_id].iloc[0]

# -------------------- 1) Header profilo & sintesi DPS --------------------
st.markdown("## 1️⃣ Profilo anagrafico & sintesi DPS")

c1, c2, c3 = st.columns([2, 2, 2])

with c1:
    st.markdown("**Anagrafica**")
    st.write(f"- **ID**: {row_dims['ID']}")
    st.write(f"- **Nome**: {row_dims['Nome']}")
    st.write(f"- **Cognome**: {row_dims['Cognome']}")
    st.write(f"- **Struttura**: {row_dims['Struttura']}")

with c2:
    st.markdown("**Sintesi dimensioni DPS (0–100)**")
    vals = [float(row_dims[d]) for d in DIMS_USED]
    mean_dps = float(np.mean(vals)) if vals else np.nan
    min_dps = float(np.min(vals)) if vals else np.nan
    max_dps = float(np.max(vals)) if vals else np.nan
    st.metric("Media DPS", f"{mean_dps:.1f}")
    st.metric("Min DPS", f"{min_dps:.1f}")
    st.metric("Max DPS", f"{max_dps:.1f}")

with c3:
    st.markdown("**Nota**")
    st.write(
        "I punteggi sono su scala 0–100, derivata da livello 0–5 delle singole "
        "competenze (0 = NA, 1 = N, 2 = Pav, 3 = C, 4 = A, 5 = E)."
    )

st.markdown("---")

# -------------------- 2) Radar 8 dimensioni DPS --------------------
st.markdown("## 2️⃣ Radar — 8 dimensioni DPS")

if not DIMS_USED:
    st.warning("Nessuna dimensione DPS disponibile nel dataframe.")
else:
    r_vals = [float(row_dims[d]) for d in DIMS_USED]

    radar_fig = go.Figure()
    radar_fig.add_trace(
        go.Scatterpolar(
            r=r_vals + [r_vals[0]],
            theta=DIMS_USED + [DIMS_USED[0]],
            name="Profilo",
            line=dict(color="black", width=2),
            fill="toself",
            fillcolor="rgba(28,130,62,0.25)",
        )
    )

    radar_fig.update_layout(
        showlegend=False,
        polar=dict(radialaxis=dict(range=[0, 100])),
        height=420,
        margin=dict(l=10, r=10, t=10, b=10),
    )

    st.plotly_chart(radar_fig, use_container_width=True)

st.markdown("---")

# -------------------- 3) Barre DPS (0–100, rosso→verde) --------------------
st.markdown("## 3️⃣ Profilo dimensioni DPS (barre 0–100)")

if DIMS_USED:
    dps_df = pd.DataFrame(
        {"Dimensione": DIMS_USED, "Score": [float(row_dims[d]) for d in DIMS_USED]}
    )

    dps_chart = (
        alt.Chart(dps_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            y=alt.Y("Dimensione:N", sort=DIMS_USED, title=None),
            x=alt.X(
                "Score:Q",
                title="Score 0–100",
                scale=alt.Scale(domain=[0, 100]),
            ),
            color=alt.Color("Score:Q", scale=COLOR_DPS, legend=None),
            tooltip=[
                alt.Tooltip("Dimensione:N"),
                alt.Tooltip("Score:Q", format=".1f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(dps_chart, use_container_width=True)
else:
    st.info("Nessuna dimensione DPS da visualizzare.")

st.markdown("---")

# -------------------- 4) Tabella competenze dettagliata --------------------
st.markdown("## 4️⃣ Competenze dettagliate del profilo")

rows = []
for col in COMP_COLS:
    level = row_rec.get(col, np.nan)
    try:
        level_int = int(level) if pd.notna(level) else np.nan
    except Exception:
        level_int = np.nan

    label = LEVEL_LABELS.get(level_int, "")
    score_0_100 = row_std.get(col, np.nan)

    rows.append(
        {
            "Competenza": col,
            "Livello (0–5)": level_int,
            "Livello": label,
            "Score 0–100": float(score_0_100) if pd.notna(score_0_100) else np.nan,
        }
    )

comp_df = pd.DataFrame(rows)

# Ordino per dimensione teorica media (facoltativo, qui semplicemente alfabetico competenza)
st.dataframe(
    comp_df.assign(**{"Score 0–100": comp_df["Score 0–100"].round(1)}),
    hide_index=True,
    use_container_width=True,
)

st.caption(
    "0 = NA, 1 = N, 2 = Pav, 3 = C, 4 = A, 5 = E. "
    "Score 0–100 = (livello / 5) · 100."
)

st.markdown("---")

# -------------------- 5) Clustering GMM globale (BIC) --------------------
st.markdown("## 5️⃣ Clustering GMM globale — appartenenza del profilo")

with st.spinner("Calcolo clustering globale (GMM) sulle dimensioni DPS…"):
    clust_out = run_clustering(
        df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42
    )

k_opt = clust_out["k_opt"]
labels_all = np.array(clust_out["labels"])  # array
st.caption(f"K ottimale (BIC): **{k_opt}**")

# Mappo etichette numeriche a 'Cluster 1..K'
unique_labels = sorted(pd.unique(labels_all))
label_map = {lab: f"Cluster {i+1}" for i, lab in enumerate(unique_labels)}
cluster_names = np.array([label_map[lab] for lab in labels_all])

df_clustered = df_dims.copy()
df_clustered["Cluster_raw"] = labels_all
df_clustered["Cluster"] = cluster_names

# cluster del target
cl_target_raw = df_clustered.loc[df_clustered["ID"] == target_id, "Cluster_raw"].iloc[0]
cl_target = label_map[cl_target_raw]

c1, c2 = st.columns(2)
with c1:
    st.metric("Cluster assegnato (GMM)", cl_target)
with c2:
    st.write(
        "Il clustering è calcolato sull’intero dataset delle 8 dimensioni DPS, "
        "usando un modello GMM con selezione K via BIC."
    )

# composizione globale cluster
mix = (
    df_clustered["Cluster"]
    .value_counts(normalize=True)
    .mul(100)
    .sort_index()
    .reset_index()
    .rename(columns={"index": "Cluster", "Cluster": "Perc"})
)

st.markdown("### Composizione % cluster (Ospedale intero)")

cluster_chart = (
    alt.Chart(mix)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Perc:Q", title="Percentuale %", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Cluster:N", sort=sorted(mix["Cluster"].tolist()), title=None),
        color=alt.Color("Cluster:N", legend=alt.Legend(title="Cluster")),
        tooltip=[
            alt.Tooltip("Cluster:N"),
            alt.Tooltip("Perc:Q", format=".1f"),
        ],
    )
    .properties(height=40 * len(mix))
)
st.altair_chart(cluster_chart, use_container_width=True)



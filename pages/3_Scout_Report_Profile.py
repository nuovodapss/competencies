# --------------------------------------------------------------
# 3_Scout_Report_Profile.py
# Scout Report / Profile Lookup
#
# Funzioni:
#  1) Profilo anagrafico & sintesi DPS (con Cluster di appartenenza GMM)
#  2) Radar 8 dimensioni DPS
#  3) Profilo dimensioni DPS (barre 0–100)
#  4) Posizione rispetto ai percentili globali (barre 0–100)
#  5) Competenze dettagliate (solo Livello: NA/N/Pav/C/A/E)
#
# NOTE:
#  - Nessuna sezione di clustering separata: il cluster viene solo mostrato
#    in anagrafica come "Cluster di appartenenza (GMM globale)".
# --------------------------------------------------------------

import os
import re
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.graph_objects as go

from utils.data_loader import prepare_dataframe, code_to_label_map
from utils.model_cluster import run_clustering

from utils.auth import require_password
require_password("Competencies — Steward")


st.set_page_config(page_title="Scout Report", page_icon="", layout="wide")
st.title(" Scout Report — Profilo infermiere")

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

# Mapping livelli competenza (df_rec 0..5 → label)
LEVEL_LABELS = {
    0: "NA",
    1: "N",
    2: "Pav",
    3: "C",
    4: "A",
    5: "E",
}

### -------------------- Sorgente dati (Nuova struttura: Definitivo + Guida) --------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()      # Dataset Definitivo
guide_env = os.getenv("GUIDE_PATH", "").strip()     # Dataset Guida

with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Dataset Guida**: imposta `GUIDE_PATH` oppure carica qui sotto.\n\n"
        "L'app mostra sempre l'**Etichetta**, ma usa i **Codici** del Dataset Guida."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_scout")
    uploaded_guide = st.file_uploader("Carica Dataset Guida (.xlsx)", type=["xlsx"], key="guide_scout")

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

# Pre-processing: df_rec (0..5), df_std (0..100 competenze), df_dims (8 dimensioni 0..100), catalog
df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, guide_df)

# Mapping Codice -> Etichetta (per UI)
CODE_TO_LABEL = code_to_label_map(catalog)

# Garantisco tipi stringa su colonne anagrafiche
for col in ["ID", "Nome", "Cognome", "Struttura"]:
    if col in df_dims.columns:
        df_dims[col] = df_dims[col].astype(str)
    if col in df_std.columns:
        df_std[col] = df_std[col].astype(str)
    if col in df_rec.columns:
        df_rec[col] = df_rec[col].astype(str)

# Dimensioni effettivamente presenti
DIMS_USED = [d for d in DIMENSIONS_ORDER if d in df_dims.columns]

# Competences columns (0..100) = Codici presenti sia in guida che nel definitivo
COMP_COLS = [c for c in catalog["Codice"].astype(str).tolist() if c in df_std.columns]

# Ordine competenze: per dimensione DPS -> (root, numero)
dim_idx = {d: i for i, d in enumerate(DIMENSIONS_ORDER)}
code_dim = dict(zip(catalog["Codice"].astype(str), catalog["Dimensione"]))
code_root = dict(zip(catalog["Codice"].astype(str), catalog["Root"]))

def _code_sort_key(code: str):
    d = code_dim.get(code)
    dpos = dim_idx.get(d, 999)
    r = code_root.get(code, "")
    m = re.search(r"(\d+)$", str(code))
    n = int(m.group(1)) if m else 9999
    return (dpos, r, n, code)

COMP_COLS = sorted(COMP_COLS, key=_code_sort_key)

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

# -------------------- Clustering GMM globale (solo per cluster del profilo) --------------------
with st.spinner("Calcolo Cluster di appartenenza (GMM globale)…"):
    clust_out = run_clustering(
        df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42
    )

labels_all = np.array(clust_out["labels"])  # array di etichette numeriche
unique_labels = sorted(pd.unique(labels_all))
label_map = {lab: f"Cluster {i+1}" for i, lab in enumerate(unique_labels)}
cluster_names = np.array([label_map[lab] for lab in labels_all])

df_clustered = df_dims.copy()
df_clustered["Cluster_raw"] = labels_all
df_clustered["Cluster"] = cluster_names

cl_target_raw = df_clustered.loc[df_clustered["ID"] == target_id, "Cluster_raw"].iloc[0]
cluster_target = label_map[cl_target_raw]

# -------------------- 1) Profilo anagrafico & sintesi DPS (con Cluster) --------------------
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
    vals = [float(row_dims[d]) for d in DIMS_USED]
    mean_dps = float(np.mean(vals)) if vals else np.nan
    min_dps = float(np.min(vals)) if vals else np.nan
    max_dps = float(np.max(vals)) if vals else np.nan
    st.metric("Media DPS", f"{mean_dps:.1f}")
    st.metric("Min DPS", f"{min_dps:.1f}")
    st.metric("Max DPS", f"{max_dps:.1f}")

# -------------------- 2) Radar 8 dimensioni DPS --------------------
st.markdown("## Radar dimensioni della Competenza")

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

# -------------------- 3) Profilo dimensioni DPS (barre 0–100) --------------------
st.markdown("## Profilo di Competenza")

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

# -------------------- 4) Percentili globali delle dimensioni DPS --------------------
st.markdown("## Posizione rispetto ai percentili globali")

rows_pct = []
for dim in DIMS_USED:
    global_scores = df_dims[dim].dropna().values
    val = float(row_dims[dim])
    if len(global_scores) > 0:
        pct = (np.sum(global_scores <= val) / len(global_scores)) * 100.0
    else:
        pct = np.nan
    rows_pct.append(
        {
            "Dimensione": dim,
            "Percentile globale": pct,
        }
    )

pct_df = pd.DataFrame(rows_pct)

if not pct_df.empty:
    pct_chart = (
        alt.Chart(pct_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            y=alt.Y("Dimensione:N", sort=DIMS_USED, title=None),
            x=alt.X(
                "Percentile globale:Q",
                title="Percentile globale (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            color=alt.Color("Percentile globale:Q", scale=COLOR_DPS, legend=None),
            tooltip=[
                alt.Tooltip("Dimensione:N"),
                alt.Tooltip("Percentile globale:Q", format=".1f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(pct_chart, use_container_width=True)
else:
    st.info("Impossibile calcolare i percentili globali per le dimensioni DPS.")

st.markdown("---")

# -------------------- 5) Competenze dettagliate del profilo (solo Livello) --------------------
st.markdown("## Competenze dettagliate del profilo")

rows_comp = []
for col in COMP_COLS:
    raw_level = row_rec.get(col, np.nan)
    try:
        level_int = int(raw_level) if pd.notna(raw_level) else np.nan
    except Exception:
        level_int = np.nan

    label = LEVEL_LABELS.get(level_int, "")
    rows_comp.append(
        {
            # In app mostriamo sempre l'etichetta (non il codice)
            "Competenza": CODE_TO_LABEL.get(col, col),
            "Livello": label,  # solo label NA/N/Pav/C/A/E
        }
    )

comp_df = pd.DataFrame(rows_comp)

st.dataframe(
    comp_df,
    hide_index=True,
    use_container_width=True,
)




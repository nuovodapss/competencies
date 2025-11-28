# --------------------------------------------------------------
# 1_🏥_Dashboard_Generale.py (MERGED DASHBOARD + KPI)
# Dashboard generale DPS + KPI reparto/azienda
#
# Contenuti:
#  A) Medie di reparto per dimensione (sample filtrato)
#  B) Medie aziendali per dimensione (tutti i reparti)
#  C) KPI avanzati:
#     - Distribuzione globale (boxplot) + posizione reparto
#     - Percentili per dimensione (reparto vs azienda)
#     - Cluster mix (GMM) globale e locale
#
# Note:
#  - Usa data_loader.prepare_dataframe → df_recoded, df_std, df_dims
#  - df_dims contiene prime 4 colonne identità + 8 colonne dimensioni 0–100
#  - Palette: rosso (0) → verde (100), barre con bordo nero
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

st.set_page_config(page_title="🏥 Dashboard + KPI DPS", page_icon="🏥", layout="wide")
st.title("🏥 Dashboard generale & KPI — Dimensioni DPS")

# ---------------------------
# Config colori DPS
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

COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso→verde
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

THRESH_LOW = 50
THRESH_WARN = 70

# ---------------------------
# Sorgente dati
# ---------------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- Preferito: imposta la variabile d’ambiente `EXCEL_PATH` col percorso dell’Excel."
        "\n- In alternativa, carica il file da qui sotto."
    )
    uploaded = st.file_uploader("Carica Excel locale", type=["xlsx"])

if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        src_msg = f"EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore lettura EXCEL_PATH: {e}")
        raw_df, src_msg = None, "Sorgente non disponibile"
elif uploaded is not None:
    try:
        raw_df = pd.read_excel(uploaded)
        src_msg = "Upload locale"
    except Exception as e:
        st.error(f"Errore lettura file: {e}")
        raw_df, src_msg = None, "Sorgente non disponibile"
else:
    raw_df, src_msg = None, "Nessuna sorgente selezionata"

st.caption(f"**Sorgente dati**: {src_msg}")
if raw_df is None:
    st.stop()

# prepare_dataframe → df_recoded (0–5), df_std (0–100 competenze singole), df_dims (0–100 dimensioni)
df_rec, df_std, df_dims = prepare_dataframe(raw_df)

# Garantisco tipi stringa su colonne anagrafiche
for col in ["Nome", "Cognome", "Struttura"]:
    if col in df_dims.columns:
        df_dims[col] = df_dims[col].astype(str)

# ---------------------------
# Sidebar: filtro Struttura
# ---------------------------
with st.sidebar:
    st.markdown("### Filtri")
    strutture = sorted(df_dims["Struttura"].dropna().unique().tolist())
    struttura_sel = st.multiselect("Struttura (vuoto = tutte)", strutture, default=[])

if struttura_sel:
    view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
else:
    view = df_dims.copy()

if view.empty:
    st.error("Nessun dato per i filtri selezionati.")
    st.stop()

# Per confronto globale
global_view = df_dims.copy()

# ---------------------------
# A) Medie di reparto per Dimensione (sample filtrato)
# ---------------------------
st.subheader("A) Medie di reparto per Dimensione (sample filtrato)")

overview_local = []
for dim in DIMENSIONS_ORDER:
    if dim in view.columns:
        overview_local.append({"Dimensione": dim, "Media": float(view[dim].mean())})
ov_local_df = pd.DataFrame(overview_local)

if not ov_local_df.empty:
    chart_local = (
        alt.Chart(ov_local_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Media:Q", title="Media 0–100", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[
                alt.Tooltip("Dimensione:N"),
                alt.Tooltip("Media:Q", format=".1f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(chart_local, use_container_width=True)

st.dataframe(
    ov_local_df.assign(Media=ov_local_df["Media"].round(1)),
    hide_index=True,
    use_container_width=True,
)

# ---------------------------
# B) Medie aziendali per Dimensione (tutto il dataset)
# ---------------------------
st.subheader("B) Medie aziendali per Dimensione (tutta l'azienda)")

overview_global = []
for dim in DIMENSIONS_ORDER:
    if dim in global_view.columns:
        overview_global.append({"Dimensione": dim, "Media": float(global_view[dim].mean())})
ov_global_df = pd.DataFrame(overview_global)

cols_AB = st.columns([2, 1])
with cols_AB[0]:
    if not ov_global_df.empty:
        chart_global = (
            alt.Chart(ov_global_df)
            .mark_bar(**BAR_BORDER)
            .encode(
                x=alt.X("Media:Q", title="Media 0–100 (azienda)", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
                color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
                tooltip=[
                    alt.Tooltip("Dimensione:N"),
                    alt.Tooltip("Media:Q", format=".1f"),
                ],
            )
            .properties(height=320)
        )
        st.altair_chart(chart_global, use_container_width=True)
with cols_AB[1]:
    if not ov_global_df.empty:
        st.dataframe(
            ov_global_df.assign(Media=ov_global_df["Media"].round(1)),
            hide_index=True,
            use_container_width=True,
        )

st.markdown("---")

# ===========================
# C) KPI avanzati (merge contenuti KPI_Cruscotto)
# ===========================
st.subheader("C) KPI avanzati su dimensioni DPS")

# 1) Distribuzione globale (boxplot) + posizione reparto selezionato
st.markdown("#### 1) Distribuzione globale e posizione del sample filtrato")

global_long = global_view.melt(
    id_vars=["ID", "Nome", "Cognome", "Struttura"],
    value_vars=[d for d in DIMENSIONS_ORDER if d in global_view.columns],
    var_name="Dimensione",
    value_name="Score",
)

local_long = view.melt(
    id_vars=["ID", "Nome", "Cognome", "Struttura"],
    value_vars=[d for d in DIMENSIONS_ORDER if d in view.columns],
    var_name="Dimensione",
    value_name="Score",
)

box_global = (
    alt.Chart(global_long)
    .mark_boxplot(color="#348d45")
    .encode(
        x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
    )
)

pts_local = (
    alt.Chart(local_long)
    .mark_circle(size=40, opacity=0.7, stroke="black")
    .encode(
        x=alt.X("Score:Q", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER),
        tooltip=[
            "Nome:N",
            "Cognome:N",
            "Struttura:N",
            "Dimensione:N",
            alt.Tooltip("Score:Q", format=".1f"),
        ],
        color=alt.value("#fdae61"),  # arancione
    )
)

st.altair_chart(box_global + pts_local, use_container_width=True)

# 2) Percentili globali vs media sample
st.markdown("#### 2) Posizione del sample filtrato rispetto ai percentili globali")

rows = []
for dim in DIMENSIONS_ORDER:
    if dim not in global_view.columns:
        continue
    global_scores = global_view[dim].dropna().values
    local_mean = view[dim].mean()
    # percentile globale della media locale
    if len(global_scores) > 0:
        pct = (np.sum(global_scores <= local_mean) / len(global_scores)) * 100.0
    else:
        pct = np.nan
    rows.append(
        {
            "Dimensione": dim,
            "Media sample": float(local_mean),
            "Percentile globale media sample": float(pct),
        }
    )

pct_df = pd.DataFrame(rows)

cols_pct = st.columns([2, 1])
with cols_pct[0]:
    if not pct_df.empty:
        chart_pct = (
            alt.Chart(pct_df)
            .mark_bar(**BAR_BORDER)
            .encode(
                x=alt.X("Percentile globale media sample:Q", title="Percentile globale (%)", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
                color=alt.Color("Percentile globale media sample:Q", scale=COLOR_SCALE, legend=None),
                tooltip=[
                    "Dimensione:N",
                    alt.Tooltip("Media sample:Q", format=".1f"),
                    alt.Tooltip("Percentile globale media sample:Q", format=".1f"),
                ],
            )
            .properties(height=320)
        )
        st.altair_chart(chart_pct, use_container_width=True)
with cols_pct[1]:
    if not pct_df.empty:
        st.dataframe(
            pct_df.assign(
                **{
                    "Media sample": pct_df["Media sample"].round(1),
                    "Percentile globale media sample": pct_df["Percentile globale media sample"].round(1),
                }
            ),
            hide_index=True,
            use_container_width=True,
        )

st.markdown("---")

# 3) Cluster mix globale e locale
st.markdown("#### 3) Cluster mix (GMM) — azienda vs sample filtrato")

# Calcolo / ricalcolo cluster se non esiste
if "Cluster" not in df_dims.columns:
    cluster_info = run_clustering(df_dims.copy(), DIMENSIONS_ORDER)
    df_dims["Cluster"] = cluster_info["labels"]
    global_view = df_dims.copy()
    if struttura_sel:
        view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
    else:
        view = df_dims.copy()

# Cluster mix globale
global_mix = (
    global_view["Cluster"].value_counts(normalize=True)
    .mul(100)
    .reset_index()
    .rename(columns={"index": "Cluster", "Cluster": "Perc"})
)

local_mix = (
    view["Cluster"].value_counts(normalize=True)
    .mul(100)
    .reset_index()
    .rename(columns={"index": "Cluster", "Cluster": "Perc"})
)

col_mix1, col_mix2 = st.columns(2)
with col_mix1:
    st.markdown("**Cluster mix aziendale (%)**")
    if not global_mix.empty:
        pie_global = (
            alt.Chart(global_mix)
            .mark_arc(stroke="black")
            .encode(
                theta="Perc:Q",
                color="Cluster:N",
                tooltip=["Cluster:N", alt.Tooltip("Perc:Q", format=".1f")],
            )
            .properties(width=260, height=260)
        )
        st.altair_chart(pie_global, use_container_width=True)
    else:
        st.info("Cluster non disponibili (globale).")

with col_mix2:
    st.markdown("**Cluster mix sample filtrato (%)**")
    if not local_mix.empty:
        pie_local = (
            alt.Chart(local_mix)
            .mark_arc(stroke="black")
            .encode(
                theta="Perc:Q",
                color="Cluster:N",
                tooltip=["Cluster:N", alt.Tooltip("Perc:Q", format=".1f")],
            )
            .properties(width=260, height=260)
        )
        st.altair_chart(pie_local, use_container_width=True)
    else:
        st.info("Cluster non disponibili (sample filtrato).")

st.caption(
    "Le medie e gli score sono sempre espressi su scala 0–100. "
    "Colori: rosso = valori più bassi, verde = valori più alti. "
)


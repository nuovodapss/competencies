# --------------------------------------------------------------
# 1_Dashboard_Generale.py (MERGED DASHBOARD + KPI)
# Dashboard generale DPS + KPI reparto/azienda
#
# Contenuti:
#  A) Medie aziendali per dimensione (Ospedale intero)
#  B) Medie di reparto per dimensione (sample filtrato)
#  C) KPI avanzati:
#     1) Boxplot distribuzione Ospedale e Sample filtrato (separati)
#     2) Percentili globali della media del sample filtrato (solo grafico)
#     3) Cluster mix (GMM, BIC) — Pie + barre 100% stacked
#     4) Coverage dimensioni & Alert
#
# Note:
#  - Usa data_loader.prepare_dataframe → df_recoded, df_std, df_dims
#  - df_dims contiene prime 4 colonne identità + 8 colonne dimensioni 0–100
#  - Palette: rosso (0) → verde (100), barre con bordo nero
#  - Asse X SEMPRE 0–100
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.express as px

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

from utils.auth import require_password
require_password("Competencies — Steward")


st.set_page_config(page_title=" Dashboard generale & KPI", page_icon="", layout="wide")
st.title("Dashboard generale & KPI")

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
BOX_FILL = "#1a9640"  # verde Lombardia pieno per boxplot

THRESH_LOW = 50
THRESH_WARN = 70

# ---------------------------
# Sorgente dati (Nuova struttura: Dataset Definitivo + Dataset Guida)
# ---------------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()      # Dataset Definitivo
guide_env = os.getenv("GUIDE_PATH", "").strip()     # Dataset Guida (catalogo Codice→Etichetta)

with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Dataset Guida**: imposta `GUIDE_PATH` oppure carica qui sotto.\n\n"
        "Il Dataset Definitivo deve avere colonne competenze con **Codici** (es. COL1, PLA7, ...)."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_dashboard")
    uploaded_guide = st.file_uploader("Carica Dataset Guida (.xlsx)", type=["xlsx"], key="guide_dashboard")

# Leggo definitivo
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

# Leggo guida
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

# prepare_dataframe → df_recoded (0–5), df_std (0–100 competenze), df_dims (0–100 dimensioni), catalog
df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, guide_df)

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

# Vista filtrata (reparto) e vista globale (ospedale)
if struttura_sel:
    df_view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
    use_filter = True
else:
    df_view = df_dims.copy()
    use_filter = False

if df_view.empty:
    st.error("Nessun dato per i filtri selezionati.")
    st.stop()

global_view = df_dims.copy()

# label per lo scope del filtro (per i grafici cluster)
if struttura_sel:
    scope_label = ", ".join(struttura_sel)
else:
    scope_label = "Tutte le strutture"

# ------------------------------------------------------
# PRE-CALCOLO MEDIE GLOBALI E LOCALI
# ------------------------------------------------------
overview_global = []
overview_local = []

for dim in DIMENSIONS_ORDER:
    if dim in global_view.columns:
        overview_global.append({"Dimensione": dim, "Media": float(global_view[dim].mean())})
    if dim in df_view.columns:
        overview_local.append({"Dimensione": dim, "Media": float(df_view[dim].mean())})

ov_global_df = pd.DataFrame(overview_global)
ov_local_df = pd.DataFrame(overview_local)

# ---------------------------
# A) Medie aziendali per Dimensione (Ospedale intero)
# ---------------------------
st.subheader("A) Medie aziendali per Dimensione (Ospedale intero)")

if not ov_global_df.empty:
    chart_global = (
        alt.Chart(ov_global_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Media:Q", title="Media 0–100 (Ospedale)", scale=alt.Scale(domain=[0, 100])),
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

# ---------------------------
# B) Medie di reparto per Dimensione (sample filtrato)
# ---------------------------
st.subheader("B) Medie di reparto per Dimensione (sample filtrato)")

if not ov_local_df.empty:
    chart_local = (
        alt.Chart(ov_local_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Media:Q", title="Media 0–100 (sample filtrato)", scale=alt.Scale(domain=[0, 100])),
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

st.markdown("---")

# ===========================
# C) KPI avanzati
# ===========================
st.subheader("C) KPI avanzati su dimensioni DPS")

# ------------------------------------------------------
# 1) BOXplot – Ospedale intero e sample filtrato SEPARATI
# ------------------------------------------------------
st.markdown("#### 1) Distribuzione per dimensione (Boxplot) — Ospedale vs Reparto filtrato")

dims_available = [d for d in DIMENSIONS_ORDER if d in global_view.columns]

global_long = global_view.melt(
    id_vars=["ID", "Nome", "Cognome", "Struttura"],
    value_vars=dims_available,
    var_name="Dimensione",
    value_name="Score",
)

local_long = df_view.melt(
    id_vars=["ID", "Nome", "Cognome", "Struttura"],
    value_vars=dims_available,
    var_name="Dimensione",
    value_name="Score",
)

col_box1, col_box2 = st.columns(2)

with col_box1:
    st.markdown("**Ospedale intero**")
    if not global_long.empty:
        box_global = (
            alt.Chart(global_long)
            .mark_boxplot(
                box={"fill": BOX_FILL, "stroke": "black"},
                outliers=False,
            )
            .encode(
                x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            )
            .properties(height=320)
        )
        st.altair_chart(box_global, use_container_width=True)
    else:
        st.info("Nessun dato disponibile per l'ospedale.")

with col_box2:
    st.markdown("**Sample filtrato (reparto selezionato)**")
    if not local_long.empty:
        box_local = (
            alt.Chart(local_long)
            .mark_boxplot(
                box={"fill": BOX_FILL, "stroke": "black"},
                outliers=False,
            )
            .encode(
                x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            )
            .properties(height=320)
        )
        st.altair_chart(box_local, use_container_width=True)
    else:
        st.info("Nessun dato disponibile per il filtro selezionato.")

# ------------------------------------------------------
# 2) Percentili globali della media del sample filtrato
# ------------------------------------------------------
st.markdown("#### 2) Posizione del sample filtrato rispetto ai percentili globali")

rows = []
for dim in DIMENSIONS_ORDER:
    if dim not in global_view.columns:
        continue
    global_scores = global_view[dim].dropna().values
    local_mean = df_view[dim].mean()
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

if not pct_df.empty:
    chart_pct = (
        alt.Chart(pct_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X(
                "Percentile globale media sample:Q",
                title="Percentile globale (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color(
                "Percentile globale media sample:Q", scale=COLOR_SCALE, legend=None
            ),
            tooltip=[
                "Dimensione:N",
                alt.Tooltip("Media sample:Q", format=".1f"),
                alt.Tooltip("Percentile globale media sample:Q", format=".1f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(chart_pct, use_container_width=True)

st.markdown("---")

# =========================================================
# 3) Cluster mix (GMM, Pie + barre 100% stacked)
# =========================================================
st.subheader("3) Cluster mix (GMM, BIC) — composizione %")

with st.spinner("Calcolo clustering globale (GMM)…"):
    clust_out = run_clustering(
        df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42
    )

k_opt = clust_out["k_opt"]
labels_all = clust_out["labels"]  # 1..K su df_dims
st.caption(f"K ottimale (BIC): **{k_opt}**")

# composizione globale
mix_g = (pd.Series(labels_all).value_counts(normalize=True) * 100).sort_index()
mix_g.index = [f"Cluster {i}" for i in range(1, len(mix_g) + 1)]
mix_g = mix_g.rename("Perc").reset_index().rename(columns={"index": "Cluster"})
mix_g["Scope"] = "GLOBAL"

# composizione vista (sample filtrato)
ids_view = set(df_view["ID"])
labels_view = labels_all[df_dims["ID"].isin(ids_view)]
mix_v = (pd.Series(labels_view).value_counts(normalize=True) * 100).sort_index()
mix_v.index = [f"Cluster {i}" for i in range(1, len(mix_v) + 1)]
mix_v = mix_v.rename("Perc").reset_index().rename(columns={"index": "Cluster"})
mix_v["Scope"] = scope_label if use_filter else "GLOBAL (same)"

# ---------- PIE ----------
st.markdown("##### Distribuzione Cluster — Pie chart")

c1, c2 = st.columns(2)

with c1:
    pie_g = px.pie(
        mix_g,
        names="Cluster",
        values="Perc",
        title="GLOBAL composition",
    )
    pie_g.update_traces(
        textposition="inside",
        textinfo="percent+label",
        marker=dict(line=dict(color="black", width=1)),
    )
    st.plotly_chart(pie_g, use_container_width=True)

if use_filter:
    with c2:
        pie_v = px.pie(
            mix_v,
            names="Cluster",
            values="Perc",
            title=f"{scope_label} composition",
        )
        pie_v.update_traces(
            textposition="inside",
            textinfo="percent+label",
            marker=dict(line=dict(color="black", width=1)),
        )
        st.plotly_chart(pie_v, use_container_width=True)

# ---------- STACKED 100% ----------
mix_df = pd.concat([mix_g, mix_v], ignore_index=True)

stack_chart = (
    alt.Chart(mix_df)
    .mark_bar(stroke="black", strokeWidth=1)
    .encode(
        y=alt.Y("Scope:N", title=None),
        x=alt.X("Perc:Q", stack="normalize", title="Composizione %"),
        color=alt.Color("Cluster:N", legend=alt.Legend(title="Cluster")),
        tooltip=[
            alt.Tooltip("Scope:N"),
            alt.Tooltip("Cluster:N"),
            alt.Tooltip("Perc:Q", format=".1f"),
        ],
    )
    .properties(height=140)
)
st.altair_chart(stack_chart, use_container_width=True)

st.markdown("---")

# =========================================================
# 4) Coverage dimensioni & Alert
# =========================================================
st.subheader("4) Coverage dimensioni & Alert")

# assicurati che le 8 colonne siano numeriche
df_cov = df_view.copy()
for d in DIMENSIONS_ORDER:
    if d in df_cov.columns:
        df_cov[d] = pd.to_numeric(df_cov[d], errors="coerce")

coverage = (df_cov[DIMENSIONS_ORDER] >= THRESH_LOW).mean().reset_index()
coverage.columns = ["Dimensione", "Coverage %"]
coverage["Coverage %"] = coverage["Coverage %"] * 100  # in percentuale

cov_chart = (
    alt.Chart(coverage)
    .mark_bar(stroke="black", strokeWidth=1)
    .encode(
        x=alt.X(
            "Coverage %:Q",
            title="Coverage %",
            scale=alt.Scale(domain=[0, 100]),
        ),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Coverage %:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[
            alt.Tooltip("Dimensione:N"),
            alt.Tooltip("Coverage %:Q", format=".1f"),
        ],
    )
    .properties(height=330)
)
st.altair_chart(cov_chart, use_container_width=True)

# alert e warning
dims_mean = (
    df_view[DIMENSIONS_ORDER]
    .apply(pd.to_numeric, errors="coerce")
    .mean()
    .reset_index()
)
dims_mean.columns = ["Dimensione", "Media"]

alert_dim = dims_mean[dims_mean["Media"] < THRESH_LOW]
warn_dim = dims_mean[
    (dims_mean["Media"] >= THRESH_LOW) & (dims_mean["Media"] < THRESH_WARN)
]

c1, c2 = st.columns(2)
with c1:
    st.markdown("**ALERT (media < 50)**")
    st.dataframe(
        alert_dim.round(1)
        if not alert_dim.empty
        else pd.DataFrame({"Dimensione": [], "Media": []}),
        use_container_width=True,
        hide_index=True,
    )
with c2:
    st.markdown("**WARNING (50–70)**")
    st.dataframe(
        warn_dim.round(1)
        if not warn_dim.empty
        else pd.DataFrame({"Dimensione": [], "Media": []}),
        use_container_width=True,
        hide_index=True,
    )

st.caption(
    "Tutti gli score sono espressi su scala 0–100, con asse X sempre bloccato 0–100. "
)




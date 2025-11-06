# 4_📈_KPI_Cruscotto.py
# KPI Dashboard su 8 dimensioni DPS (0–100) + Cluster mix (GMM)
# - Filtro opzionale per Struttura (default GLOBAL)
# - Palette diverging rosso→verde, bordo nero ovunque
# - Percentili GLOBALI; se filtro Struttura mostro anche posizione locale
# - Cluster mix calcolato con GMM globale; mix riportato anche sul subset filtrato

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

st.set_page_config(page_title="📈 KPI Dashboard", page_icon="📈", layout="wide")
st.title("📈 KPI Dashboard")

# ----- Costanti -----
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
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso → verde
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
THRESH_LOW = 50
THRESH_WARN = 70

# ----- Sorgente dati -----
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Preferito: variabile d’ambiente `EXCEL_PATH`.")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    raw_df = pd.read_excel(excel_env)
elif uploaded is not None:
    raw_df = pd.read_excel(uploaded)
else:
    st.info("Carica un file o imposta EXCEL_PATH per continuare.")
    st.stop()

# df_rec (1..5), df_std (0–100), df_dims (8 dimensioni 0–100)
_, _, df_dims = prepare_dataframe(raw_df.copy())

# ----- Filtro opzionale per Struttura -----
with st.sidebar:
    st.markdown("### Filtri")
    use_filter = st.checkbox("Filtra per Struttura", value=False)

if use_filter:
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.sidebar.selectbox("Struttura", strutture)
    df_view = df_dims[df_dims["Struttura"].astype(str) == struttura_sel].copy()
    st.caption(f"KPI su **{struttura_sel}**")
else:
    df_view = df_dims.copy()
    st.caption("KPI **GLOBALI**")

if df_view.empty:
    st.warning("Nessun dato dopo il filtro selezionato.")
    st.stop()

# =========================================================
# 1) KPI macro: medie dimensioni della VIEW corrente
# =========================================================
st.subheader("1) Media per Dimensione (0–100)")

dims_mean = df_view[DIMENSIONS_ORDER].mean().reset_index()
dims_mean.columns = ["Dimensione", "Media"]

chart_kpi = (
    alt.Chart(dims_mean)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Media:Q", title="Media 0–100", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Media:Q", format=".1f")],
    )
    .properties(height=330)
)
st.altair_chart(chart_kpi, use_container_width=True)

# Badge soglie
c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Soglia ROSSO", f"< {THRESH_LOW}")
with c2:
    st.metric("Soglia WARNING", f"< {THRESH_WARN}")
with c3:
    st.metric("Soglia VERDE", f"≥ {THRESH_WARN}")



# =========================================================
# 2) Distribuzione globale + (se filtrato) distribuzione reparto
# =========================================================
st.subheader("2) Distribuzione (boxplot) — verde lombardia, bordo nero")

# dati long GLOBAL
global_long = df_dims.melt(
    id_vars=["ID","Nome","Cognome","Struttura"],
    value_vars=DIMENSIONS_ORDER,
    var_name="Dimensione",
    value_name="Score"
)

# boxplot GLOBAL (verde lombardia + bordo nero)
box_global = (
    alt.Chart(global_long)
    .mark_boxplot(color="#348d45")
    .encode(
        x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0,100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        stroke=alt.value("black"),
        strokeWidth=alt.value(1)
    )
    .properties(height=360, title="GLOBAL")
)

if use_filter:

    # dati long LOCALE
    local_long = df_view.melt(
        id_vars=["ID","Nome","Cognome","Struttura"],
        value_vars=DIMENSIONS_ORDER,
        var_name="Dimensione",
        value_name="Score"
    )

    box_local = (
        alt.Chart(local_long)
        .mark_boxplot(color="#348d45")
        .encode(
            x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0,100])),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            stroke=alt.value("black"),
            strokeWidth=alt.value(1)
        )
        .properties(height=360, title=struttura_sel)
    )

    c1, c2 = st.columns(2)
    with c1:
        st.altair_chart(box_global, use_container_width=True)
    with c2:
        st.altair_chart(box_local, use_container_width=True)

else:
    st.altair_chart(box_global, use_container_width=True)





# =========================================================
# 3) Cluster mix (GMM, Pie + barre 100% stacked)
# =========================================================
st.subheader("3) Cluster mix (GMM, BIC) — composizione %")

with st.spinner("Calcolo clustering globale (GMM)…"):
    clust_out = run_clustering(df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42)

k_opt      = clust_out["k_opt"]
labels_all = clust_out["labels"]              # 1..K su df_dims
st.caption(f"K ottimale (BIC): **{k_opt}**")

# composizione globale
mix_g = (pd.Series(labels_all).value_counts(normalize=True)*100).sort_index()
mix_g.index = [f"Cluster {i}" for i in range(1, len(mix_g)+1)]
mix_g = mix_g.rename("Perc").reset_index().rename(columns={"index":"Cluster"})
mix_g["Scope"] = "GLOBAL"

# composizione vista
ids_view = set(df_view["ID"])
labels_view = labels_all[df_dims["ID"].isin(ids_view)]
mix_v = (pd.Series(labels_view).value_counts(normalize=True)*100).sort_index()
mix_v.index = [f"Cluster {i}" for i in range(1, len(mix_v)+1)]
mix_v = mix_v.rename("Perc").reset_index().rename(columns={"index":"Cluster"})
mix_v["Scope"] = struttura_sel if use_filter else "GLOBAL (same)"

# ---------- PIE ----------
import plotly.express as px
st.markdown("##### Distribuzione Cluster — Pie chart")

c1, c2 = st.columns(2)

with c1:
    pie_g = px.pie(
        mix_g,
        names="Cluster",
        values="Perc",
        title="GLOBAL composition",
    )
    pie_g.update_traces(textposition='inside', textinfo='percent+label',
                        marker=dict(line=dict(color='black', width=1)))
    st.plotly_chart(pie_g, use_container_width=True)

if use_filter:
    with c2:
        pie_v = px.pie(
            mix_v,
            names="Cluster",
            values="Perc",
            title=f"{struttura_sel} composition",
        )
        pie_v.update_traces(textposition='inside', textinfo='percent+label',
                            marker=dict(line=dict(color='black', width=1)))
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
        tooltip=[alt.Tooltip("Scope:N"), alt.Tooltip("Cluster:N"), alt.Tooltip("Perc:Q", format=".1f")]
    )
    .properties(height=140)
)
st.altair_chart(stack_chart, use_container_width=True)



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
        x=alt.X("Coverage %:Q", title="Coverage %", scale=alt.Scale(domain=[0,100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Coverage %:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Coverage %:Q", format=".1f")]
    )
    .properties(height=330)
)
st.altair_chart(cov_chart, use_container_width=True)

# alert e warning
dims_mean = df_view[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean().reset_index()
dims_mean.columns = ["Dimensione","Media"]

alert_dim = dims_mean[dims_mean["Media"] < THRESH_LOW]
warn_dim  = dims_mean[(dims_mean["Media"] >= THRESH_LOW) & (dims_mean["Media"] < THRESH_WARN)]

c1, c2 = st.columns(2)
with c1:
    st.markdown("**ALERT (media < 50)**")
    st.dataframe(alert_dim if not alert_dim.empty else pd.DataFrame({"Dimensione":[],"Media":[]}),
                 use_container_width=True, hide_index=True)
with c2:
    st.markdown("**WARNING (50–70)**")
    st.dataframe(warn_dim if not warn_dim.empty else pd.DataFrame({"Dimensione":[],"Media":[]}),
                 use_container_width=True, hide_index=True)

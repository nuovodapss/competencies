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
# 2) Distribuzione & Percentili GLOBALI (e marker della VIEW)
#    - Boxplot globale per ogni dimensione
#    - Punto (◇) che mostra la media della tua view (globale/selezione)
# =========================================================
st.subheader("2) Distribuzione globale + posizione della tua vista")

# Prepara dati long globali
global_long = df_dims.melt(
    id_vars=["ID", "Nome", "Cognome", "Struttura"],
    value_vars=[d for d in DIMENSIONS_ORDER if d in df_dims.columns],
    var_name="Dimensione",
    value_name="Score"
)

# Media della view corrente per marker
view_mean_map = dict(zip(dims_mean["Dimensione"], dims_mean["Media"]))

# Boxplot globale per dimensione
box = (
    alt.Chart(global_long)
    .mark_boxplot(color="black")  # bordo nero
    .encode(
        x=alt.X("Score:Q", title="Score 0–100", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None)
    )
    .properties(height=360)
)

# Marker della media VIEW
marker_df = pd.DataFrame({"Dimensione": DIMENSIONS_ORDER, "MediaView": [view_mean_map.get(d, np.nan) for d in DIMENSIONS_ORDER]})
marker = (
    alt.Chart(marker_df)
    .mark_point(shape="diamond", size=80, filled=True, color="#348d45", stroke="black", strokeWidth=1)
    .encode(
        x=alt.X("MediaView:Q", title="Score 0–100"),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("MediaView:Q", format=".1f")]
    )
)

st.altair_chart(box + marker, use_container_width=True)

# =========================================================
# 3) Cluster mix (GMM globale) + mix della VIEW corrente
#    - Fit GMM su df_dims intero (8 features)
#    - Mostra mix % globale e della view (se filtrata)
# =========================================================
st.subheader("3) Cluster mix (GMM, auto-K via BIC)")

with st.spinner("Calcolo clustering globale (GMM)…"):
    clust_out = run_clustering(df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42)

k_opt = clust_out["k_opt"]
labels_ser = clust_out["labels"]                         # 1..K (pd.Series allineata a df_dims)
probs_df = clust_out["probs_df"]                         # contains ID, Nome, Cognome, Struttura, Cluster 1..K

st.caption(f"K ottimale (BIC): **{k_opt}**")

# Mix globale
mix_global = pd.Series(labels_ser).value_counts(normalize=True).sort_index() * 100
mix_global.index = [f"Cluster {i}" for i in range(1, len(mix_global) + 1)]
mix_global_df = mix_global.reset_index()
mix_global_df.columns = ["Cluster", "Perc"]

# Mix VIEW
ids_view = set(df_view["ID"].tolist())
labels_view = labels_ser[df_dims["ID"].isin(ids_view)]
mix_view = pd.Series(labels_view).value_counts(normalize=True).sort_index() * 100
mix_view.index = [f"Cluster {i}" for i in range(1, len(mix_view) + 1)]
mix_view_df = mix_view.reset_index()
mix_view_df.columns = ["Cluster", "Perc"]

c1, c2 = st.columns(2)
with c1:
    st.markdown("**Mix globale**")
    chart_mix_g = (
        alt.Chart(mix_global_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Perc:Q", title="%", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Cluster:N", sort=None, title=None),
            color=alt.Color("Perc:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Cluster:N"), alt.Tooltip("Perc:Q", format=".1f")],
        )
        .properties(height=40 * len(mix_global_df))
    )
    st.altair_chart(chart_mix_g, use_container_width=True)

with c2:
    st.markdown("**Mix vista corrente**" + (f" — {struttura_sel}" if use_filter else ""))
    # garantisci che compaiano tutti i cluster anche se 0%
    completer = {f"Cluster {i}": 0.0 for i in range(1, k_opt + 1)}
    mix_view_full = pd.DataFrame({"Cluster": list(completer.keys())}).merge(mix_view_df, on="Cluster", how="left").fillna(0.0)

    chart_mix_v = (
        alt.Chart(mix_view_full)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Perc:Q", title="%", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Cluster:N", sort=None, title=None),
            color=alt.Color("Perc:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Cluster:N"), alt.Tooltip("Perc:Q", format=".1f")],
        )
        .properties(height=40 * len(mix_view_full))
    )
    st.altair_chart(chart_mix_v, use_container_width=True)

with st.expander("Dettagli modello (BIC)"):
    st.dataframe(clust_out["bic_table"].sort_values("K"), use_container_width=True)

# =========================================================
# 4) Coverage dimensioni vs soglie + Alert
#    - % persone sopra 50 per ciascuna dimensione
#    - elenco dimensioni sotto soglia (media view < 50)
# =========================================================
st.subheader("4) Coverage dimensioni & Alert")

# coverage: % persone nella view con score >= THRESH_LOW per ogni dimensione
coverage = (df_view[DIMENSIONS_ORDER] >= THRESH_LOW).mean().reset_index()
coverage.columns = ["Dimensione", "Coverage %"]

cov_chart = (
    alt.Chart(coverage)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Coverage %:Q", title="Coverage %", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Coverage %:Q", scale=COLOR_SCALE, legend=None),
        tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Coverage %:Q", format=".1f")],
    )
    .properties(height=330)
)
st.altair_chart(cov_chart, use_container_width=True)

# alert dimensioni: media view < 50  /  warning: < 70
alert_dim = dims_mean[dims_mean["Media"] < THRESH_LOW].copy()
warn_dim  = dims_mean[(dims_mean["Media"] >= THRESH_LOW) & (dims_mean["Media"] < THRESH_WARN)].copy()

c1, c2 = st.columns(2)
with c1:
    st.markdown("**ALERT (media < 50)**")
    if alert_dim.empty:
        st.success("Nessuna dimensione sotto 50.")
    else:
        st.dataframe(alert_dim, use_container_width=True, hide_index=True)
with c2:
    st.markdown("**WARNING (50–70)**")
    if warn_dim.empty:
        st.info("Nessuna dimensione in fascia 50–70.")
    else:
        st.dataframe(warn_dim, use_container_width=True, hide_index=True)

st.caption("Palette: rosso (basso) → verde (alto). Barre tutte con bordo nero. Medie/coverage su scala 0–100.")


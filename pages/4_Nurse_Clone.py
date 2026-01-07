# --------------------------------------------------------------
# 4_Nurse_Clone.py
# Nurse Clone — trova i profili più simili a un infermiere target
#
# Flow:
#  - Sidebar: Struttura (pool), Infermiere target
#             Dimensioni DPS (multi) → competenze figlie dinamiche (multi)
#  - Similarity = Cosine su SOLO le competenze selezionate
#    (se nessuna competenza selezionata → usa tutte quelle delle Dimensioni scelte)
#  - Output: ranking (Nome, Struttura, Similarity 0–100), barre palette Lombardia
#  - Comparison:
#       • Radar 8 dimensioni (target vs comparato)
#       • SOTTO: due grafici a barre affiancati (Target / Comparato) sulle dimensioni DPS
# --------------------------------------------------------------

import os
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
import plotly.graph_objects as go
from sklearn.metrics.pairwise import cosine_similarity

from utils.data_loader import prepare_dataframe, code_to_label_map

from utils.auth import require_password
require_password("Competencies — Steward")


st.set_page_config(page_title="Cloner", page_icon="", layout="wide")
st.title("Cloner — Profilatore di Similarità")

# -------------------- Costanti UI --------------------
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

# Palette Lombardia (monocromatico verde) per similarità + bordo nero
GREEN_SCALE = alt.Scale(domain=[0, 100], range=["#eaf7ec", "#5ca36a", "#348d45", "#1f552a"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# Palette DPS (rosso -> verde 0–100) per le dimensioni
COLOR_DPS = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])

### -------------------- Sorgente dati (Nuova struttura: Definitivo + Guida) --------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()      # Dataset Definitivo
guide_env = os.getenv("GUIDE_PATH", "").strip()     # Dataset Guida

with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Dataset Guida**: imposta `GUIDE_PATH` oppure carica qui sotto.\n"
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_clone")
    uploaded_guide = st.file_uploader("Carica Dataset Guida (.xlsx)", type=["xlsx"], key="guide_clone")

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

# Dimensioni effettivamente disponibili nel dataframe (robusto)
DIMS_USED = [d for d in DIMENSIONS_ORDER if d in df_dims.columns]

# -------------------- Helper mapping: dimension → lista competenze (via Dataset Guida) --------------------
dim_to_cols = {}
for _, r in catalog.iterrows():
    code = str(r["Codice"])
    dim = r.get("Dimensione", None)
    # OneHealth (o codici senza dimensione) esclusi dalla selezione DPS
    if dim is None:
        continue
    if code in df_std.columns:
        dim_to_cols.setdefault(dim, []).append(code)

# -------------------- Sidebar: selezioni --------------------
with st.sidebar:
    st.markdown("### Selezione pool e target")

    # Pool candidati per struttura (opzionale, MULTI)
    strutture = sorted(df_std["Struttura"].dropna().astype(str).unique().tolist())
    strutture_sel = st.multiselect("Strutture pool (opzionale)", strutture)

    # Applica filtro pool
    pool_df_std = df_std.copy()
    pool_df_dims = df_dims.copy()
    if strutture_sel:
        pool_df_std = pool_df_std[pool_df_std["Struttura"].isin(strutture_sel)]
        pool_df_dims = pool_df_dims[pool_df_dims["Struttura"].isin(strutture_sel)]

    if pool_df_std.empty:
        st.warning("Nessun record nel pool selezionato.")
        st.stop()

    # Selezione infermiere target dal POOL
    pool_df_std["label"] = (
        pool_df_std["Nome"].astype(str) + " " +
        pool_df_std["Cognome"].astype(str) + " (" +
        pool_df_std["Struttura"].astype(str) + ")"
    )
    target_label = st.selectbox("Infermiere target", pool_df_std["label"].tolist())
    target_id = pool_df_std.loc[pool_df_std["label"] == target_label, "ID"].iloc[0]

    st.markdown("---")
    st.markdown("### Filtri competenze")

    # Selezione Dimensioni DPS (multi)
    dims_sel = st.multiselect("Dimensioni DPS", [d for d in DIMS_USED if d in dim_to_cols])

    if not dims_sel:
        st.info("Seleziona almeno una **Dimensione DPS** per continuare.")
        st.stop()

    # Competenze figlie disponibili (aggregate dalle dimensioni selezionate)
    candidate_comp_cols = []
    for d in dims_sel:
        candidate_comp_cols.extend(dim_to_cols.get(d, []))
    # dedup mantenendo ordine
    seen = set()
    candidate_comp_cols = [c for c in candidate_comp_cols if not (c in seen or seen.add(c))]

    # Selezione competenze (multi) — UI mostra Etichetta (con Codice in coda per disambiguare)
    candidate_comp_opts = [f"{CODE_TO_LABEL.get(c, c)} [{c}]" for c in candidate_comp_cols]
    opt_to_code = dict(zip(candidate_comp_opts, candidate_comp_cols))

    comps_sel = st.multiselect(
        "Competenze (opzionale — se vuoto, usa tutte quelle delle dimensioni scelte)",
        candidate_comp_opts,
        default=[],
    )

# Determina set finale di competenze per similarity (sempre Codici, non etichette)
feat_cols = [opt_to_code[o] for o in comps_sel] if comps_sel else candidate_comp_cols
if not feat_cols:
    st.warning("Nessuna competenza disponibile per le dimensioni scelte.")
    st.stop()

# -------------------- Similarity computing (ONLY selected competences) --------------------
# Vettore target (0..100) sulle feature scelte
row_target_std = df_std[df_std["ID"] == target_id].iloc[0]
row_target_dims = df_dims[df_dims["ID"] == target_id].iloc[0]

v_target = row_target_std[feat_cols].astype(float).values.reshape(1, -1)

# Matrice candidati (esclude target)
candidates = df_std[df_std["ID"] != target_id].copy()
if strutture_sel:
    candidates = candidates[candidates["Struttura"].isin(strutture_sel)]

X = candidates[feat_cols].astype(float).values
sim = cosine_similarity(v_target, X).ravel()  # 0..1

ranking = candidates[["ID", "Nome", "Cognome", "Struttura"]].copy()
ranking["Similarity (0–100)"] = sim * 100.0
ranking = ranking.sort_values("Similarity (0–100)", ascending=False).reset_index(drop=True)

st.subheader("Risultati — profili più simili al target (0–100)")
st.caption(f"Target: **{row_target_std['Nome']} {row_target_std['Cognome']} ({row_target_std['Struttura']})**")
st.write(f"**Dimensioni selezionate:** {', '.join(dims_sel)}")
st.write(f"**Competenze usate per la similarità:** {len(feat_cols)}")

# Tabella ranking
st.dataframe(
    ranking.assign(**{"Similarity (0–100)": ranking["Similarity (0–100)"].round(1)}),
    hide_index=True,
    use_container_width=True,
)

# Grafico barre TOP N (palette Lombardia)
TOP_N = st.slider(
    "Mostra TOP N (grafico)",
    min_value=5,
    max_value=min(15, len(ranking)),
    value=min(5, len(ranking)),
    step=1,
)
bars_df = ranking.head(TOP_N).copy()
bars_df["Etichetta"] = (
    bars_df["Cognome"].astype(str)
    + " "
    + bars_df["Nome"].astype(str)
    + " ("
    + bars_df["Struttura"].astype(str)
    + ")"
)

bar_chart = (
    alt.Chart(bars_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Similarity (0–100):Q", title="Similarity 0–100"),
        y=alt.Y("Etichetta:N", sort=None, title=None),
        color=alt.Color("Similarity (0–100):Q", scale=GREEN_SCALE, legend=None),
        tooltip=[
            alt.Tooltip("Etichetta:N"),
            alt.Tooltip("Similarity (0–100):Q", format=".1f"),
        ],
    )
    .properties(height=36 * len(bars_df))
)
st.altair_chart(bar_chart, use_container_width=True)

# -------------------- Comparison: scegli manualmente un candidato dal ranking --------------------
st.markdown("### Confronta con un candidato del ranking")

default_labels = (
    ranking["Cognome"].astype(str)
    + " "
    + ranking["Nome"].astype(str)
    + " ("
    + ranking["Struttura"].astype(str)
    + ")"
)

compare_choice = st.selectbox(
    "Scegli infermiere da confrontare",
    bars_df["Etichetta"].tolist() if len(bars_df) else default_labels.tolist(),
)

# ID del comparato
if compare_choice in bars_df["Etichetta"].values:
    compare_id = bars_df.loc[bars_df["Etichetta"] == compare_choice, "ID"].iloc[0]
else:
    tmp = ranking.copy()
    tmp["Etichetta"] = default_labels
    compare_id = tmp.loc[tmp["Etichetta"] == compare_choice, "ID"].iloc[0]

row_compare_std = df_std[df_std["ID"] == compare_id].iloc[0]
row_compare_dims = df_dims[df_dims["ID"] == compare_id].iloc[0]

# -------------------- Radar 8 dimensioni (FULL WIDTH) --------------------
st.markdown("#### Radar — 8 dimensioni DPS")

r_target = [float(row_target_dims[d]) for d in DIMS_USED]
r_compare = [float(row_compare_dims[d]) for d in DIMS_USED]

radar_fig = go.Figure()

radar_fig.add_trace(
    go.Scatterpolar(
        r=r_target + [r_target[0]],
        theta=DIMS_USED + [DIMS_USED[0]],
        name="Target",
        line=dict(color="black", width=2),
        fill="toself",
        fillcolor="rgba(28,130,62,0.25)",
    )
)

radar_fig.add_trace(
    go.Scatterpolar(
        r=r_compare + [r_compare[0]],
        theta=DIMS_USED + [DIMS_USED[0]],
        name="Comparato",
        line=dict(color="black", width=2),
        fill="toself",
        fillcolor="rgba(52,141,69,0.25)",
    )
)

radar_fig.update_layout(
    showlegend=True,
    polar=dict(radialaxis=dict(range=[0, 100])),
    height=430,
    margin=dict(l=10, r=10, t=10, b=10),
)

st.plotly_chart(radar_fig, use_container_width=True)

# -------------------- SOTTO: DUE GRAFICI A BARRE AFFIANCATI (Target / Comparato) --------------------
st.markdown("#### Confronto dimensioni DPS (Target vs Comparato)")

dims_target = pd.DataFrame(
    {
        "Dimensione": DIMS_USED,
        "Score": [float(row_target_dims[d]) for d in DIMS_USED],
    }
)
dims_compare = pd.DataFrame(
    {
        "Dimensione": DIMS_USED,
        "Score": [float(row_compare_dims[d]) for d in DIMS_USED],
    }
)

col_t, col_c = st.columns(2)

with col_t:
    st.markdown("**Target**")
    chart_target = (
        alt.Chart(dims_target)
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
    st.altair_chart(chart_target, use_container_width=True)

with col_c:
    st.markdown("**Comparato**")
    chart_compare = (
        alt.Chart(dims_compare)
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
    st.altair_chart(chart_compare, use_container_width=True)



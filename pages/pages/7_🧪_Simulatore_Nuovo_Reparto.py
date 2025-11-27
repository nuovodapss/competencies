# --------------------------------------------------------------
# 7_🧪_Simulatore_Nuovo_Reparto.py
# Simulatore apertura nuovo reparto / Scenario Planner
#
# Funzioni:
#  - Scelta competenze richieste nel nuovo contesto
#  - Scelta numero infermieri da spostare e reparti di origine
#  - Algoritmo greedy che:
#       • massimizza il Gain di competenze nel nuovo reparto
#       • minimizza la Loss nei reparti di origine
#  - Output:
#       • KPI Gain / Loss / Score
#       • Grafico impatto per reparto (prima/dopo)
#       • Cluster mix pre/post (GMM)
#       • Heatmap percentili dimensioni (rosso→giallo→verde)
#       • Tabella infermieri selezionati
# --------------------------------------------------------------

import os
from typing import List, Set, Dict, Any

import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.dimension_mapping import DIM_MAP
from utils.model_cluster import run_clustering
from utils.cluster_palette import get_cluster_colors

# --------------------------------------------------------------
# Config pagina
# --------------------------------------------------------------
st.set_page_config(
    page_title="🧪 Simulatore Nuovo Reparto",
    page_icon="🧪",
    layout="wide"
)
st.title("🧪 Simulatore apertura Nuovo Reparto / Scenario Planner")

st.markdown(
    """
    Questa dashboard permette di **simulare l'apertura di un nuovo reparto**:
    - scegli le **competenze richieste** nel nuovo contesto,
    - seleziona da quali **reparti di origine** pescare,
    - definisci quanti **infermieri spostare**,
    - il modello costruisce uno scenario che **massimizza il Gain** del nuovo reparto e
      **minimizza la Loss** nei reparti di origine.
    """
)

# --------------------------------------------------------------
# Costanti UI / palette
# --------------------------------------------------------------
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

COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#ffffbf", "#1a9641"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}


# --------------------------------------------------------------
# Helper per mapping dimensioni → competenze
# --------------------------------------------------------------
def build_dim_to_cols(df_std: pd.DataFrame) -> Dict[str, List[str]]:
    """
    Usa DIM_MAP (index competenza → nome dimensione) per costruire
    un dizionario: dimensione -> lista colonne competenze.
    Assunzione: colonne competenze = df_std.columns[4:].
    """
    comp_cols = list(df_std.columns[4:])
    dim_to_cols: Dict[str, List[str]] = {}

    for idx, dim_name in DIM_MAP.items():
        if dim_name is None:
            continue
        # idx 0 = prima competenza = comp_cols[0]
        if 0 <= idx < len(comp_cols):
            col_name = comp_cols[idx]
            dim_to_cols.setdefault(dim_name, []).append(col_name)

    return dim_to_cols


# --------------------------------------------------------------
# Funzione obiettivo + algoritmo greedy
# --------------------------------------------------------------
def evaluate_selection(
    df_std_pool: pd.DataFrame,
    comp_cols_sel: List[str],
    selected_ids: Set[Any],
    baseline_global: float,
    lambda_loss: float,
) -> Dict[str, float]:
    """
    Calcola Gain, Loss, Score per un insieme di infermieri 'selected_ids'
    rispetto al pool df_std_pool e alle competenze comp_cols_sel.

    Ritorna dict con:
      - gain (0–100)
      - loss (0–100)
      - score (float, combinazione normalizzata)
    """
    if not comp_cols_sel:
        return {"gain": 0.0, "loss": 0.0, "score": 0.0}

    df_sel_mask = df_std_pool["ID"].isin(selected_ids)
    df_sel = df_std_pool.loc[df_sel_mask]
    df_rem = df_std_pool.loc[~df_sel_mask]

    # Gain: media competenze selezionate nel nuovo reparto (infermieri selezionati)
    if df_sel.empty:
        gain = 0.0
    else:
        gain = float(np.nanmean(df_sel[comp_cols_sel].to_numpy()))

    # Loss: differenza fra baseline globale e media globale post-spostamento
    if df_rem.empty:
        # se svuoto tutti i reparti origine → loss massima (tutto il baseline)
        loss = float(baseline_global)
    else:
        new_global = float(np.nanmean(df_rem[comp_cols_sel].to_numpy()))
        loss = max(0.0, baseline_global - new_global)

    gain_norm = gain / 100.0
    loss_norm = loss / 100.0

    score = gain_norm - lambda_loss * loss_norm
    return {"gain": gain, "loss": loss, "score": score}


def greedy_selection(
    df_std_pool: pd.DataFrame,
    comp_cols_sel: List[str],
    n_select: int,
    lambda_loss: float,
) -> Dict[str, Any]:
    """
    Algoritmo greedy:
      - df_std_pool: dataframe standardizzato (0–100) filtrato sui reparti di origine
      - comp_cols_sel: competenze su cui ottimizzare
      - n_select: numero di infermieri da spostare
      - lambda_loss: peso della perdita nei reparti di origine

    Ritorna:
      - selected_ids: set di ID degli infermieri scelti
      - metrics: dict con gain, loss, score finali
    """
    if n_select <= 0 or df_std_pool.empty or not comp_cols_sel:
        return {"selected_ids": set(), "metrics": {"gain": 0.0, "loss": 0.0, "score": 0.0}}

    all_ids = list(df_std_pool["ID"].unique())
    n_select = min(n_select, len(all_ids))

    # baseline globale (prima di qualsiasi spostamento)
    baseline_global = float(np.nanmean(df_std_pool[comp_cols_sel].to_numpy()))

    selected_ids: Set[Any] = set()
    remaining_ids: Set[Any] = set(all_ids)

    for _ in range(n_select):
        best_candidate = None
        best_score = -1e9
        best_metrics = None

        for candidate in remaining_ids:
            trial_set = set(selected_ids)
            trial_set.add(candidate)
            m = evaluate_selection(
                df_std_pool=df_std_pool,
                comp_cols_sel=comp_cols_sel,
                selected_ids=trial_set,
                baseline_global=baseline_global,
                lambda_loss=lambda_loss,
            )
            if m["score"] > best_score:
                best_score = m["score"]
                best_candidate = candidate
                best_metrics = m

        if best_candidate is None:
            break

        selected_ids.add(best_candidate)
        remaining_ids.remove(best_candidate)

    # metrics finali per il set scelto
    final_metrics = evaluate_selection(
        df_std_pool=df_std_pool,
        comp_cols_sel=comp_cols_sel,
        selected_ids=selected_ids,
        baseline_global=baseline_global,
        lambda_loss=lambda_loss,
    )

    return {
        "selected_ids": selected_ids,
        "metrics": final_metrics,
    }


# --------------------------------------------------------------
# Caricamento dati (pattern coerente con le altre pagine)
# --------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🔌 Sorgente dati")
    st.write("Usa variabile d’ambiente `EXCEL_PATH` oppure carica un file Excel locale.")
    uploaded = st.file_uploader("Carica Excel locale", type=["xlsx"])
    excel_env = os.getenv("EXCEL_PATH", "").strip()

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

# Pre-processing centralizzato
df_rec, df_std, df_dims = prepare_dataframe(raw_df.copy())

# Mapping dimensione → competenze
dim_to_cols = build_dim_to_cols(df_std)
comp_cols_all = list(df_std.columns[4:])
strutture_all = sorted(df_std["Struttura"].dropna().unique().tolist())


# --------------------------------------------------------------
# Sidebar: parametri scenario
# --------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🎯 Parametri scenario")

    strutture_pool = st.multiselect(
        "Reparti di origine (pool infermieri)",
        options=strutture_all,
        default=strutture_all,
    )

    dims_sel = st.multiselect(
        "Dimensioni DPS prioritarie",
        options=[d for d in DIMENSIONS_ORDER if d in dim_to_cols],
        default=[d for d in DIMENSIONS_ORDER if d in dim_to_cols],
    )

    # Competenze candidate = unione delle competenze figlie delle dimensioni selezionate
    if dims_sel:
        comp_candidate = sorted(
            {col for d in dims_sel for col in dim_to_cols.get(d, []) if col in comp_cols_all}
        )
    else:
        comp_candidate = comp_cols_all

    comp_sel = st.multiselect(
        "Competenze specifiche richieste (0–100)",
        options=comp_candidate,
        default=comp_candidate,
        help="Se lasciate tutte selezionate, l'ottimizzazione usa l'intero set di competenze figlie delle dimensioni scelte.",
    )

    # Pool filtrato sugli eventuali reparti selezionati
    if strutture_pool:
        df_std_pool = df_std[df_std["Struttura"].isin(strutture_pool)].copy()
    else:
        df_std_pool = df_std.copy()

    n_pool = len(df_std_pool)
    if n_pool == 0:
        st.error("Nessun infermiere nel pool dopo il filtro sui reparti.")
        st.stop()

    max_select = max(1, n_pool)  # permetto di scegliere fino a tutto il pool

    n_select = st.slider(
        "Numero di infermieri da destinare al nuovo reparto",
        min_value=1,
        max_value=max_select,
        value=min(5, max_select),
        step=1,
    )

    lambda_loss = st.slider(
        "Peso della perdita nei reparti origine (λ)",
        min_value=0.0,
        max_value=2.0,
        value=1.0,
        step=0.1,
        help="λ alto → più importanza nel minimizzare la Loss; λ basso → più focus sul Gain del nuovo reparto.",
    )

    run_button = st.button("Calcola scenario ottimizzato", type="primary")


# Se non ci sono competenze selezionate, fermiamoci
if not comp_sel:
    st.warning("Seleziona almeno una competenza specifica per eseguire la simulazione.")
    st.stop()

# Pool effettivo (per sicurezza)
if strutture_pool:
    df_std_pool = df_std[df_std["Struttura"].isin(strutture_pool)].copy()
else:
    df_std_pool = df_std.copy()

# --------------------------------------------------------------
# Scenario: calcolo greedy
# --------------------------------------------------------------
if not run_button:
    st.info("Imposta i parametri nella sidebar e premi **'Calcola scenario ottimizzato'**.")
    st.stop()

with st.spinner("Calcolo scenario ottimizzato (greedy)…"):
    scenario = greedy_selection(
        df_std_pool=df_std_pool,
        comp_cols_sel=comp_sel,
        n_select=n_select,
        lambda_loss=lambda_loss,
    )

selected_ids: Set[Any] = scenario["selected_ids"]
metrics = scenario["metrics"]

if not selected_ids:
    st.error("Non è stato possibile costruire uno scenario valido con i parametri attuali.")
    st.stop()

st.success("Scenario calcolato con successo.")


# --------------------------------------------------------------
# 1) KPI Gain / Loss / Score
# --------------------------------------------------------------
st.markdown("## 1) KPI scenario (Gain / Loss / Score)")

kpi_cols = st.columns(4)

with kpi_cols[0]:
    st.metric("Gain nuovo reparto (0–100)", f"{metrics['gain']:.1f}")
with kpi_cols[1]:
    st.metric("Loss reparti origine (0–100)", f"{metrics['loss']:.1f}")
with kpi_cols[2]:
    st.metric("Score scenario", f"{metrics['score']:.3f}")
with kpi_cols[3]:
    st.metric("N infermieri selezionati", len(selected_ids))

st.caption(
    "Gain = media competenze selezionate nel nuovo reparto; "
    "Loss = calo medio globale sulle stesse competenze nei reparti di origine; "
    "Score = combinazione normalizzata (Gain − λ·Loss)."
)


# --------------------------------------------------------------
# 2) Impatto per reparto (prima/dopo) sulle competenze selezionate
# --------------------------------------------------------------
st.markdown("## 2) Impatto per reparto sulle competenze selezionate (prima vs dopo)")

df_pool_before = df_std_pool.copy()
mask_sel = df_pool_before["ID"].isin(selected_ids)
df_pool_after = df_pool_before.loc[~mask_sel]

# calcolo media per reparto sulle competenze selezionate
by_str_before = (
    df_pool_before.groupby("Struttura")[comp_sel]
    .mean()
    .mean(axis=1)
    .rename("ScorePrima")
)
by_str_after = (
    df_pool_after.groupby("Struttura")[comp_sel]
    .mean()
    .mean(axis=1)
    .rename("ScoreDopo")
)

impact_df = (
    pd.concat([by_str_before, by_str_after], axis=1)
    .reset_index()
    .rename(columns={"Struttura": "Reparto"})
)

impact_long = impact_df.melt(
    id_vars="Reparto",
    value_vars=["ScorePrima", "ScoreDopo"],
    var_name="Scenario",
    value_name="Score",
)

scenario_label_map = {"ScorePrima": "Prima", "ScoreDopo": "Dopo"}
impact_long["Scenario"] = impact_long["Scenario"].map(scenario_label_map)

impact_long["Score"] = impact_long["Score"].astype(float).round(1)

chart_impact = (
    alt.Chart(impact_long)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Reparto:N", title=None, sort=impact_df["Reparto"].tolist()),
        y=alt.Y("Score:Q", title="Media competenze selezionate (0–100)", scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("Scenario:N", legend=alt.Legend(title="Scenario")),
        column=alt.Column("Scenario:N", title=""),
        tooltip=[alt.Tooltip("Reparto:N"), alt.Tooltip("Scenario:N"), alt.Tooltip("Score:Q", format=".1f")],
    )
    .properties(height=320)
)

st.altair_chart(chart_impact, use_container_width=True)


# --------------------------------------------------------------
# 3) Cluster mix pre/post (GMM)
# --------------------------------------------------------------
st.markdown("## 3) Cluster mix pre/post (GMM)")

with st.spinner("Calcolo clustering globale (GMM)…"):
    clust_out = run_clustering(df_dims.copy(), DIMENSIONS_ORDER, k_min=2, k_max=8, random_state=42)

k_opt = clust_out["k_opt"]
labels_all = clust_out["labels"]  # Series 1..K allineata con df_dims
st.caption(f"K ottimale (BIC): **{k_opt}**")

df_cluster = df_dims[["ID", "Struttura"]].copy()
df_cluster["Cluster"] = labels_all.values
df_cluster["ClusterName"] = df_cluster["Cluster"].apply(lambda c: f"Cluster {int(c)}")

ids_pool = set(df_std_pool["ID"])
ids_sel = set(selected_ids)

# Origine (prima) = tutti nel pool
mask_origin_before = df_cluster["ID"].isin(ids_pool)
labels_origin_before = df_cluster.loc[mask_origin_before, "ClusterName"]

# Origine (dopo) = pool senza selezionati
mask_origin_after = df_cluster["ID"].isin(ids_pool - ids_sel)
labels_origin_after = df_cluster.loc[mask_origin_after, "ClusterName"]

# Nuovo reparto = solo selezionati
mask_new = df_cluster["ID"].isin(ids_sel)
labels_new = df_cluster.loc[mask_new, "ClusterName"]

def _mix_from_labels(labels: pd.Series, scope: str) -> pd.DataFrame:
    if labels.empty:
        return pd.DataFrame(columns=["Scope", "Cluster", "Perc"])
    mix = (labels.value_counts(normalize=True) * 100).sort_index()
    mix = mix.rename("Perc").reset_index().rename(columns={"index": "Cluster"})
    mix["Scope"] = scope
    return mix

mix_origin_before = _mix_from_labels(labels_origin_before, "Origine — Prima")
mix_origin_after = _mix_from_labels(labels_origin_after, "Origine — Dopo")
mix_new = _mix_from_labels(labels_new, "Nuovo reparto")

mix_df = pd.concat([mix_origin_before, mix_origin_after, mix_new], ignore_index=True)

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
    .properties(height=160)
)

st.altair_chart(stack_chart, use_container_width=True)


# --------------------------------------------------------------
# 4) Heatmap percentili dimensioni (rosso→verde)
# --------------------------------------------------------------
st.markdown("## 4) Percentili delle dimensioni DPS (heatmap)")

# distribuzione globale per ogni dimensione
global_dims = df_dims.copy()
for d in DIMENSIONS_ORDER:
    global_dims[d] = pd.to_numeric(global_dims[d], errors="coerce")

# Origine = reparti di origine (pool)
ids_origin = ids_pool
dims_origin_before = df_dims[df_dims["ID"].isin(ids_origin)]
dims_origin_after = df_dims[df_dims["ID"].isin(ids_origin - ids_sel)]
dims_new = df_dims[df_dims["ID"].isin(ids_sel)]

# medie dimensioni per scenario
mean_origin_before = dims_origin_before[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean()
mean_origin_after = dims_origin_after[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean()
mean_new = dims_new[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean()

rows = []
for dim in DIMENSIONS_ORDER:
    global_series = pd.to_numeric(global_dims[dim], errors="coerce").dropna()

    for scenario_name, val in [
        ("Origine — Prima", mean_origin_before.get(dim, np.nan)),
        ("Origine — Dopo", mean_origin_after.get(dim, np.nan)),
        ("Nuovo reparto", mean_new.get(dim, np.nan)),
    ]:
        if np.isnan(val) or global_series.empty:
            pct = np.nan
        else:
            pct = float((global_series <= val).mean() * 100.0)

        rows.append(
            {
                "Dimensione": dim,
                "Scenario": scenario_name,
                "Percentile": pct,
            }
        )

heat_df = pd.DataFrame(rows)

heat_chart = (
    alt.Chart(heat_df)
    .mark_rect(stroke="black", strokeWidth=1)
    .encode(
        x=alt.X("Scenario:N", title=None),
        y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
        color=alt.Color("Percentile:Q", scale=COLOR_SCALE, legend=alt.Legend(title="Percentile")),
        tooltip=[
            alt.Tooltip("Dimensione:N"),
            alt.Tooltip("Scenario:N"),
            alt.Tooltip("Percentile:Q", format=".1f"),
        ],
    )
    .properties(height=320)
)

st.altair_chart(heat_chart, use_container_width=True)


# --------------------------------------------------------------
# 5) Dettaglio infermieri selezionati
# --------------------------------------------------------------
st.markdown("## 5) Dettaglio infermieri assegnati al nuovo reparto")

df_sel_dims = df_dims[df_dims["ID"].isin(ids_sel)].copy()
df_sel_dims = df_sel_dims.merge(
    df_cluster[["ID", "ClusterName"]],
    on="ID",
    how="left",
)

# media dimensioni per ogni infermiere
df_sel_dims["Media 8 dimensioni (0–100)"] = (
    df_sel_dims[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").mean(axis=1)
)

cols_view = ["ID", "Nome", "Cognome", "Struttura", "ClusterName", "Media 8 dimensioni (0–100)"] + DIMENSIONS_ORDER

df_view = df_sel_dims[cols_view].copy()
df_view["Media 8 dimensioni (0–100)"] = df_view["Media 8 dimensioni (0–100)"].round(1)

st.dataframe(df_view.sort_values(["Struttura", "Cognome", "Nome"]), use_container_width=True, hide_index=True)

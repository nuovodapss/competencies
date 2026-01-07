# =====================================================================
# 7_Simulatore Nuovo Reparto — Pareto + Top 3 Scenari + Swap Manuale
# =====================================================================

import os
import random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

from utils.auth import require_password
require_password("Competencies — Steward")


# ===========================
# CONFIG & COSTANTI
# ===========================
st.set_page_config(
    page_title="Simulatore Nuovo Reparto",
    page_icon="",
    layout="wide"
)

st.title(" Simulatore Nuovo Reparto — Pareto & Impatto sui reparti")

# Dimensioni DPS “ufficiali”
ALL_DPS = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]

# Palette: rosso (0) → verde (100), bordo nero
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}


# ===========================
# CARICAMENTO DATI (Nuova struttura: Dataset Definitivo + Dataset Guida)
# ===========================
excel_env = os.getenv("EXCEL_PATH", "").strip()      # Dataset Definitivo
guide_env = os.getenv("GUIDE_PATH", "").strip()     # Dataset Guida

with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Dataset Guida**: imposta `GUIDE_PATH` oppure carica qui sotto."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_sim")
    uploaded_guide = st.file_uploader("Carica Dataset Guida (.xlsx)", type=["xlsx"], key="guide_sim")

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

# prepare_dataframe → df_recoded, df_std, df_dims (con 8 DPS) + catalog
df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, guide_df)


# ===========================
# SIDEBAR: FILTRI & PARAMETRI
# ===========================
with st.sidebar:
    st.markdown("### ⚙ Parametri Simulazione")

    # Reparti donor
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    donor_sel = st.multiselect("Reparti DONOR (da cui pescare)", strutture, default=strutture)

    # Selezione dimensioni / competenze DPS da usare nell'algoritmo
    st.markdown("###  Competenze / Dimensioni DPS")
    dps_used = st.multiselect(
        "Seleziona le dimensioni DPS da considerare",
        ALL_DPS,
        default=ALL_DPS
    )

    n_team = st.slider("Numero infermieri nel nuovo reparto", min_value=2, max_value=40, value=8, step=1)
    n_iter = st.slider("Iterazioni MonteCarlo", min_value=500, max_value=20000, value=6000, step=500)

    run_btn = st.button(" Genera scenari")


if not donor_sel:
    st.warning("Seleziona almeno un reparto DONOR dalla sidebar.")
    st.stop()

if not dps_used:
    st.warning("Seleziona almeno una dimensione DPS dalla sidebar.")
    st.stop()

# ===========================
# PREPARO POOL E CLUSTER
# ===========================
pool = df_dims[df_dims["Struttura"].isin(donor_sel)].copy()
if pool.empty:
    st.error("Nessun infermiere nei reparti DONOR selezionati.")
    st.stop()

# Ricalcolo cluster in base alle dimensioni selezionate
cluster_info = run_clustering(df_dims.copy(), dps_used)
df_dims["Cluster"] = cluster_info["labels"]
pool = df_dims[df_dims["Struttura"].isin(donor_sel)].copy()

ids_pool = pool["ID"].tolist()
if len(ids_pool) < n_team:
    st.error("Non ci sono abbastanza infermieri nei reparti DONOR per formare il team richiesto.")
    st.stop()


# ===========================
# MONTECARLO + PARETO (con session_state)
# ===========================
def is_dominated(a, b):
    """
    True se b domina a:
    - gain_b >= gain_a
    - loss_b <= loss_a
    - almeno una stretta.
    a, b: dict con chiavi 'gain','loss'
    """
    return (
        b["gain"] >= a["gain"]
        and b["loss"] <= a["loss"]
        and (b["gain"] > a["gain"] or b["loss"] < a["loss"])
    )


def run_simulation(pool_df, dps_cols, n_team, n_iter):
    """Esegue la simulazione MonteCarlo e ritorna lista soluzioni + pareto."""
    baseline = pool_df[dps_cols].mean().mean()
    all_ids = pool_df["ID"].tolist()
    sols = []

    for _ in range(n_iter):
        team_ids = random.sample(all_ids, n_team)
        team = pool_df[pool_df["ID"].isin(team_ids)]
        remaining = pool_df[~pool_df["ID"].isin(team_ids)]

        gain = team[dps_cols].mean().mean()
        loss = max(0, baseline - remaining[dps_cols].mean().mean()) if len(remaining) > 0 else baseline

        sols.append({
            "gain": float(gain),
            "loss": float(loss),
            "team_ids": team_ids,
        })

    pareto = []
    for s in sols:
        if not any(is_dominated(s, t) for t in sols if t is not s):
            pareto.append(s)

    return sols, pareto


params_current = {
    "donor_sel": donor_sel,
    "dps_used": tuple(dps_used),
    "n_team": n_team,
    "n_iter": n_iter,
}

# Devo (ri)eseguire simulazione?
need_run = False
if "sim_results" not in st.session_state:
    need_run = True
elif run_btn:
    need_run = True
else:
    # Se i parametri sono cambiati rispetto a quelli in session, chiedo di rilanciare
    old = st.session_state["sim_results"]["params"]
    if (
        old["donor_sel"] != donor_sel
        or old["dps_used"] != tuple(dps_used)
        or old["n_team"] != n_team
        or old["n_iter"] != n_iter
    ):
        st.info("⚠ Parametri modificati rispetto all'ultima simulazione. Premi 'Genera scenari (Pareto)' per aggiornare.")
        need_run = False  # Non rilancio automaticamente.

if need_run:
    sols, pareto = run_simulation(pool, dps_used, n_team, n_iter)
    if not pareto:
        st.error("Nessuno scenario Pareto trovato (controlla parametri).")
        st.stop()
    pareto_sorted = sorted(pareto, key=lambda x: (-x["gain"], x["loss"]))
    top3 = pareto_sorted[:3]
    st.session_state["sim_results"] = {
        "solutions": sols,
        "pareto": pareto,
        "top3": top3,
        "params": params_current,
    }

if "sim_results" not in st.session_state:
    st.stop()

sim = st.session_state["sim_results"]
pareto = sim["pareto"]
top3 = sim["top3"]

# Reimposto pool in base ai parametri in session per coerenza
sess_params = sim["params"]
donor_sel = sess_params["donor_sel"]
dps_used = list(sess_params["dps_used"])
n_team = sess_params["n_team"]
pool = df_dims[df_dims["Struttura"].isin(donor_sel)].copy()

baseline = pool[dps_used].mean().mean()


# ===========================
# 1) SCENARI TESTUALI + PARETO CHART
# ===========================
st.subheader(" Scenari Pareto selezionati (Top 3)")

for i, s in enumerate(top3, start=1):
    st.markdown(
        f"- **Scenario {i}** → Gain nuovo reparto: `{s['gain']:.1f}` · Loss reparti DONOR: `{s['loss']:.1f}` · Team: `{len(s['team_ids'])}` infermieri"
    )

# Pareto chart con highlight Top3
all_pareto_df = pd.DataFrame(
    [{"Gain": s["gain"], "Loss": s["loss"]} for s in pareto]
)
top3_df = pd.DataFrame(
    [{"Gain": s["gain"], "Loss": s["loss"], "Scenario": i+1} for i, s in enumerate(top3)]
)

st.subheader(" Pareto Frontier (Gain vs Loss)")

base_scatter = (
    alt.Chart(all_pareto_df)
    .mark_circle(size=40, opacity=0.3)
    .encode(
        x=alt.X("Gain:Q", title="Gain medio DPS nuovo reparto"),
        y=alt.Y("Loss:Q", title="Loss medio DPS reparti donor"),
    )
)

highlight = (
    alt.Chart(top3_df)
    .mark_circle(size=200, stroke="black")
    .encode(
        x="Gain:Q",
        y="Loss:Q",
        color=alt.value("#1a9641"),
        tooltip=["Scenario", "Gain", "Loss"],
    )
)

st.altair_chart(base_scatter + highlight, use_container_width=True)


# ===========================
# 2) DETTAGLIO SCENARI (CON SWAP MANUALE)
# ===========================
for idx, scen in enumerate(top3, start=1):

    st.markdown("---")
    st.markdown(f"##  Scenario {idx} — Nuovo reparto")

    # === Gestione override team per swap manuale ===
    override_key = f"team_override_{idx}"
    base_team_ids = scen["team_ids"]
    current_team_ids = st.session_state.get(override_key, base_team_ids)

    team = pool[pool["ID"].isin(current_team_ids)].copy()
    remaining = pool[~pool["ID"].isin(current_team_ids)].copy()

    gain_cur = float(team[dps_used].mean().mean())
    loss_cur = float(max(0, baseline - remaining[dps_used].mean().mean())) if len(remaining) > 0 else baseline

    st.markdown(
        f"**Stato attuale scenario {idx}** → Gain: `{gain_cur:.1f}` · Loss: `{loss_cur:.1f}` · Team: `{len(current_team_ids)}` infermieri"
    )

    # ======================
    # 🔁 PANNELLO SWAP MANUALE
    # ======================
    st.markdown("###  Sostituzione manuale di un infermiere")

    if team.empty:
        st.info("Team vuoto, impossibile sostituire.")
    else:
        # Label nel formato: (ID Nome Cognome, Struttura)
        team["Label"] = (
            team["ID"].astype(str)
            + " "
            + team["Nome"].astype(str)
            + " "
            + team["Cognome"].astype(str)
            + ", "
            + team["Struttura"].astype(str)
        )
        to_remove_options = team["Label"].tolist()
        label_to_id_team = dict(zip(team["Label"], team["ID"]))

        lbl_remove = st.selectbox(
            "Infermiere da TOGLIERE dal nuovo reparto",
            to_remove_options,
            key=f"remove_{idx}"
        )

        candidates = remaining.copy()
        if candidates.empty:
            st.info("Nessun altro infermiere disponibile nei reparti DONOR per la sostituzione.")
        else:
            candidates["Label"] = (
                candidates["ID"].astype(str)
                + " "
                + candidates["Nome"].astype(str)
                + " "
                + candidates["Cognome"].astype(str)
                + ", "
                + candidates["Struttura"].astype(str)
            )
            add_options = candidates["Label"].tolist()
            label_to_id_cand = dict(zip(candidates["Label"], candidates["ID"]))

            lbl_add = st.selectbox(
                "Infermiere da INSERIRE nel nuovo reparto",
                add_options,
                key=f"add_{idx}"
            )

            if st.button(" Applica sostituzione in questo scenario", key=f"swap_btn_{idx}"):
                rm_id = label_to_id_team[lbl_remove]
                add_id = label_to_id_cand[lbl_add]

                new_ids = [i for i in current_team_ids if i != rm_id]
                if add_id not in new_ids:
                    new_ids.append(add_id)

                st.session_state[override_key] = new_ids
                st.success("Sostituzione applicata. Scenario aggiornato.")
                st.rerun()  #  nuovo rerun corretto

    # aggiornamento team dopo eventuale sostituzione (se non si è già fatto rerun)
    current_team_ids = st.session_state.get(override_key, base_team_ids)
    team = pool[pool["ID"].isin(current_team_ids)].copy()
    remaining = pool[~pool["ID"].isin(current_team_ids)].copy()
    gain_cur = float(team[dps_used].mean().mean())
    loss_cur = float(max(0, baseline - remaining[dps_used].mean().mean())) if len(remaining) > 0 else baseline

    st.markdown(
        f"**Dopo eventuali sostituzioni** → Gain: `{gain_cur:.1f}` · Loss: `{loss_cur:.1f}` · Team: `{len(current_team_ids)}`"
    )

    # ===========================
    # A) PROFILO DPS NUOVO REPARTO
    # ===========================
    st.markdown("###  Profilo DPS del Nuovo Reparto")

    new_profile = team[dps_used].mean()
    df_new = pd.DataFrame({"Dimensione": dps_used, "Valore": new_profile.values})

    chart_new = (
        alt.Chart(df_new)
        .mark_bar(**BAR_BORDER)
        .encode(
            y=alt.Y("Dimensione:N", sort=dps_used),
            x=alt.X("Valore:Q", title="Score medio 0–100", scale=alt.Scale(domain=[0, 100])),
            color=alt.Color("Valore:Q", scale=COLOR_SCALE, legend=None),
            tooltip=["Dimensione", alt.Tooltip("Valore:Q", format=".1f")],
        )
        .properties(height=45 * len(dps_used))
    )
    st.altair_chart(chart_new, use_container_width=True)

    # ===========================
    # B) CLUSTER MIX NUOVO REPARTO
    # ===========================
    st.markdown("### Composizione Cluster — Nuovo Reparto")

    if "Cluster" in team.columns:
        pie_data = team["Cluster"].value_counts(normalize=True).mul(100).reset_index()
        pie_data.columns = ["Cluster", "Perc"]

        pie_chart = (
            alt.Chart(pie_data)
            .mark_arc(stroke="black")
            .encode(
                theta="Perc:Q",
                color="Cluster:N",
                tooltip=["Cluster", alt.Tooltip("Perc:Q", format=".1f")],
            )
            .properties(width=260, height=260)
        )
        st.altair_chart(pie_chart, use_container_width=True)
    else:
        st.info("Cluster non disponibili in questo dataset.")

    # ===========================
    # C) TEAM — LISTA INFERMIERI
    # ===========================
    st.markdown("### Infermieri selezionati (Nuovo Reparto)")

    team_view = team[["ID", "Nome", "Cognome", "Struttura"] + dps_used].copy()
    team_view["Media DPS"] = team_view[dps_used].mean(axis=1).round(1)
    st.dataframe(
        team_view.sort_values("Media DPS", ascending=False),
        use_container_width=True,
    )

    # ===========================
    # D) IMPATTO SUI REPARTI DONOR (LOSS)
    # ===========================
    st.markdown("###  Impatto sui Reparti DONOR (Loss DPS)")

    loss_rows = []
    for rep in donor_sel:
        base_rep = pool[pool["Struttura"] == rep][dps_used].mean()
        post_rep = pool[(pool["Struttura"] == rep) & (~pool["ID"].isin(current_team_ids))][dps_used].mean()
        loss_vec = base_rep - post_rep
        loss_rows.append([rep] + list(loss_vec.values))

    df_loss = pd.DataFrame(loss_rows, columns=["Reparto"] + dps_used).set_index("Reparto")

    st.dataframe(
        df_loss.round(1).style.background_gradient(cmap="Reds"),
        use_container_width=True,
    )

    st.caption("Rossore maggiore = perdita più alta per quella dimensione nel reparto donor.")






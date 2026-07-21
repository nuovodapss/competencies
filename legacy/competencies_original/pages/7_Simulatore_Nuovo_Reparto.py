# =====================================================================
# 7_Simulatore Nuovo Reparto — Pareto + Top 3 Scenari + Swap Manuale
# =====================================================================

import os
import random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt
from utils.style import inject_css

from utils.data_loader import (
    prepare_dataframe,
    load_default_mapping,
    compute_specific_dimensions,
    get_transversal_dimensions,
    get_active_specific_dimensions_for_selection,
    merge_dimension_frames,
)
from utils.model_cluster import run_clustering

st.set_page_config(page_title="Simulatore Nuovo Reparto", page_icon="", layout="wide")
inject_css()
st.title(" Simulatore Nuovo Reparto — Pareto & Impatto sui reparti")

BAR_BORDER = {"stroke": "black", "strokeWidth": 1}
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#dff3e5", "#1b7f5a"])
HEAT_GREEN = alt.Scale(domain=[0, 100], range=["#edf8ee", "#1b7f5a"])

excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write(
        "- **Dataset Definitivo**: imposta `EXCEL_PATH` oppure carica qui sotto.\n"
        "- **Guida competenze** e **mappatura reparto-area**: integrate nell'applicativo."
    )
    uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key="def_sim")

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

st.caption(f"**Sorgente dati**: {src_msg} · Guida e mappatura integrate nel repository")
if raw_df is None:
    st.stop()

df_rec, df_std, df_dims, catalog = prepare_dataframe(raw_df, None)
structure_map = load_default_mapping()
df_spec_dims = compute_specific_dimensions(df_rec, catalog, structure_map)
df_all_dims = merge_dimension_frames(df_dims, df_spec_dims)
ALL_DPS = [d for d in get_transversal_dimensions(catalog) if d in df_dims.columns]

with st.sidebar:
    st.markdown("### ⚙ Parametri Simulazione")
    strutture = sorted(df_all_dims["Struttura"].dropna().astype(str).unique().tolist())
    donor_sel = st.multiselect("Reparti DONOR (da cui pescare)", strutture, default=strutture)
    famiglie_sel = st.multiselect("Famiglie competenze", ["Trasversali", "Specifiche"], default=["Trasversali", "Specifiche"])
    spec_dims_active = [d for d in get_active_specific_dimensions_for_selection(donor_sel, structure_map) if d in df_spec_dims.columns]
    feature_options = []
    if "Trasversali" in famiglie_sel:
        feature_options.extend(ALL_DPS)
    if "Specifiche" in famiglie_sel:
        feature_options.extend(spec_dims_active)
    dps_used = st.multiselect("Seleziona le dimensioni da considerare", feature_options, default=feature_options)
    n_team = st.slider("Numero infermieri nel nuovo reparto", min_value=2, max_value=40, value=8, step=1)
    n_iter = st.slider("Iterazioni MonteCarlo", min_value=500, max_value=20000, value=6000, step=500)
    run_btn = st.button(" Genera scenari")

if not donor_sel or not famiglie_sel or not dps_used:
    st.info("Seleziona almeno un reparto donor, una famiglia e una dimensione.")
    st.stop()

pool = df_all_dims[df_all_dims["Struttura"].isin(donor_sel)].copy()
if pool.shape[0] < n_team:
    st.error("Il pool disponibile è più piccolo del numero richiesto di infermieri.")
    st.stop()

# Cluster globale sul perimetro scelto, per mostrare mix nel team
try:
    clust_input = pool[KEY_COLS := ["ID", "Nome", "Cognome", "Struttura"] + dps_used].copy()
    feature_only = clust_input[dps_used].copy()
    for c in dps_used:
        s = pd.to_numeric(feature_only[c], errors="coerce")
        feature_only[c] = s.fillna(s.mean()) if s.notna().sum() else 0.0
    clust_ready = pool[["ID", "Nome", "Cognome", "Struttura"]].copy().join(feature_only)
    if len(dps_used) >= 2:
        clust_out = run_clustering(clust_ready.copy(), dps_used, k_min=2, k_max=8, random_state=42)
        labels = pd.Series(clust_out["labels"], index=clust_ready.index).astype(int)
        uniq = sorted(labels.unique().tolist())
        label_map = {lab: f"Cluster {i+1}" for i, lab in enumerate(uniq)}
        clust_ready["Cluster"] = labels.map(label_map)
        df_all_dims = df_all_dims.merge(clust_ready[["ID", "Cluster"]], on="ID", how="left")
    else:
        df_all_dims["Cluster"] = pd.NA
except Exception:
    df_all_dims["Cluster"] = pd.NA

pool = df_all_dims[df_all_dims["Struttura"].isin(donor_sel)].copy()

feature_means = pool[dps_used].apply(pd.to_numeric, errors="coerce")
baseline = float(feature_means.mean().mean())


def is_dominated(a, b):
    return (b["gain"] >= a["gain"] and b["loss"] <= a["loss"]) and (b["gain"] > a["gain"] or b["loss"] < a["loss"])


def run_simulation(pool_df: pd.DataFrame, feature_cols: list[str], n_team: int, n_iter: int):
    all_ids = pool_df["ID"].tolist()
    sols = []
    for _ in range(n_iter):
        team_ids = random.sample(all_ids, n_team)
        team = pool_df[pool_df["ID"].isin(team_ids)]
        remaining = pool_df[~pool_df["ID"].isin(team_ids)]
        gain = team[feature_cols].apply(pd.to_numeric, errors="coerce").mean().mean()
        loss = max(0, baseline - remaining[feature_cols].apply(pd.to_numeric, errors="coerce").mean().mean()) if len(remaining) > 0 else baseline
        sols.append({"gain": float(gain), "loss": float(loss), "team_ids": team_ids})
    pareto = [s for s in sols if not any(is_dominated(s, t) for t in sols if t is not s)]
    return sols, pareto

params_current = {"donor_sel": tuple(donor_sel), "famiglie_sel": tuple(famiglie_sel), "dps_used": tuple(dps_used), "n_team": n_team, "n_iter": n_iter}
need_run = False
if "sim_results" not in st.session_state:
    need_run = True
elif run_btn:
    need_run = True
else:
    old = st.session_state["sim_results"]["params"]
    if old != params_current:
        st.info("⚠ Parametri modificati rispetto all'ultima simulazione. Premi 'Genera scenari' per aggiornare.")
        need_run = False

if need_run:
    sols, pareto = run_simulation(pool, dps_used, n_team, n_iter)
    if not pareto:
        st.error("Nessuno scenario Pareto trovato (controlla parametri).")
        st.stop()
    pareto_sorted = sorted(pareto, key=lambda x: (-x["gain"], x["loss"]))
    top3 = pareto_sorted[:3]
    st.session_state["sim_results"] = {"solutions": sols, "pareto": pareto, "top3": top3, "params": params_current}

if "sim_results" not in st.session_state:
    st.stop()

sim = st.session_state["sim_results"]
pareto = sim["pareto"]
top3 = sim["top3"]
sess_params = sim["params"]
donor_sel = list(sess_params["donor_sel"])
dps_used = list(sess_params["dps_used"])
pool = df_all_dims[df_all_dims["Struttura"].isin(donor_sel)].copy()
baseline = float(pool[dps_used].apply(pd.to_numeric, errors="coerce").mean().mean())

st.subheader(" Scenari Pareto selezionati (Top 3)")
for i, s in enumerate(top3, start=1):
    st.markdown(f"- **Scenario {i}** → Gain nuovo reparto: `{s['gain']:.1f}` · Loss reparti DONOR: `{s['loss']:.1f}` · Team: `{len(s['team_ids'])}` infermieri")

all_pareto_df = pd.DataFrame([{"Gain": s["gain"], "Loss": s["loss"]} for s in pareto])
top3_df = pd.DataFrame([{"Gain": s["gain"], "Loss": s["loss"], "Scenario": i+1} for i, s in enumerate(top3)])
st.subheader(" Pareto Frontier (Gain vs Loss)")
base_scatter = alt.Chart(all_pareto_df).mark_circle(size=45, opacity=0.35, color="#1b7f5a").encode(
    x=alt.X("Gain:Q", title="Gain medio nuovo reparto"),
    y=alt.Y("Loss:Q", title="Loss medio reparti donor"),
)
highlight = alt.Chart(top3_df).mark_circle(size=210, stroke="black", strokeWidth=1.5, color="#1b7f5a").encode(
    x="Gain:Q", y="Loss:Q", tooltip=["Scenario", "Gain", "Loss"]
)
st.altair_chart(base_scatter + highlight, use_container_width=True)

for idx, scen in enumerate(top3, start=1):
    st.markdown("---")
    st.markdown(f"##  Scenario {idx} — Nuovo reparto")
    override_key = f"team_override_{idx}"
    base_team_ids = scen["team_ids"]
    current_team_ids = st.session_state.get(override_key, base_team_ids)
    team = pool[pool["ID"].isin(current_team_ids)].copy()
    remaining = pool[~pool["ID"].isin(current_team_ids)].copy()
    gain_cur = float(team[dps_used].apply(pd.to_numeric, errors="coerce").mean().mean())
    loss_cur = float(max(0, baseline - remaining[dps_used].apply(pd.to_numeric, errors="coerce").mean().mean())) if len(remaining) > 0 else baseline
    st.markdown(f"**Stato attuale scenario {idx}** → Gain: `{gain_cur:.1f}` · Loss: `{loss_cur:.1f}` · Team: `{len(current_team_ids)}` infermieri")

    st.markdown("###  Sostituzione manuale di un infermiere")
    if not team.empty:
        team["Label"] = team["ID"].astype(str) + " " + team["Nome"].astype(str) + " " + team["Cognome"].astype(str) + ", " + team["Struttura"].astype(str)
        lbl_remove = st.selectbox("Infermiere da TOGLIERE dal nuovo reparto", team["Label"].tolist(), key=f"remove_{idx}")
        label_to_id_team = dict(zip(team["Label"], team["ID"]))
        candidates = remaining.copy()
        if not candidates.empty:
            candidates["Label"] = candidates["ID"].astype(str) + " " + candidates["Nome"].astype(str) + " " + candidates["Cognome"].astype(str) + ", " + candidates["Struttura"].astype(str)
            lbl_add = st.selectbox("Infermiere da INSERIRE nel nuovo reparto", candidates["Label"].tolist(), key=f"add_{idx}")
            label_to_id_cand = dict(zip(candidates["Label"], candidates["ID"]))
            if st.button(" Applica sostituzione in questo scenario", key=f"swap_btn_{idx}"):
                rm_id = label_to_id_team[lbl_remove]
                add_id = label_to_id_cand[lbl_add]
                new_ids = [i for i in current_team_ids if i != rm_id]
                if add_id not in new_ids:
                    new_ids.append(add_id)
                st.session_state[override_key] = new_ids
                st.success("Sostituzione applicata. Scenario aggiornato.")
                st.rerun()

    current_team_ids = st.session_state.get(override_key, base_team_ids)
    team = pool[pool["ID"].isin(current_team_ids)].copy()
    remaining = pool[~pool["ID"].isin(current_team_ids)].copy()
    gain_cur = float(team[dps_used].apply(pd.to_numeric, errors="coerce").mean().mean())
    loss_cur = float(max(0, baseline - remaining[dps_used].apply(pd.to_numeric, errors="coerce").mean().mean())) if len(remaining) > 0 else baseline
    st.markdown(f"**Dopo eventuali sostituzioni** → Gain: `{gain_cur:.1f}` · Loss: `{loss_cur:.1f}` · Team: `{len(current_team_ids)}`")

    st.markdown("###  Profilo del Nuovo Reparto")
    new_profile = team[dps_used].apply(pd.to_numeric, errors="coerce").mean()
    df_new = pd.DataFrame({"Dimensione": dps_used, "Valore": new_profile.values})
    chart_new = (
        alt.Chart(df_new)
        .mark_rect(stroke="white")
        .encode(
            x=alt.X("Dimensione:N", sort=dps_used, title=None),
            y=alt.Y("Valore_label:N", title=None, axis=None),
            color=alt.Color("Valore:Q", scale=HEAT_GREEN, legend=None),
            tooltip=["Dimensione", alt.Tooltip("Valore:Q", format=".1f")],
        )
        .transform_calculate(Valore_label='"Profilo"')
        .properties(height=80)
    )
    text_new = (
        alt.Chart(df_new)
        .mark_text(fontSize=12, color="black")
        .encode(
            x=alt.X("Dimensione:N", sort=dps_used),
            y=alt.Y("Valore_label:N", axis=None),
            text=alt.Text("Valore:Q", format=".0f"),
        )
        .transform_calculate(Valore_label='"Profilo"')
    )
    st.altair_chart(chart_new + text_new, use_container_width=True)

    st.markdown("### Composizione Cluster — Nuovo Reparto")
    if "Cluster" in team.columns and team["Cluster"].notna().any():
        pie_data = team["Cluster"].value_counts(normalize=True).mul(100).reset_index()
        pie_data.columns = ["Cluster", "Perc"]
        pie_chart = alt.Chart(pie_data).mark_arc(stroke="black").encode(theta="Perc:Q", color="Cluster:N", tooltip=["Cluster", alt.Tooltip("Perc:Q", format=".1f")]).properties(width=260, height=260)
        st.altair_chart(pie_chart, use_container_width=True)
    else:
        st.info("Cluster non disponibili in questo dataset.")

    st.markdown("### Infermieri selezionati (Nuovo Reparto)")
    team_view = team[["ID", "Nome", "Cognome", "Struttura"] + dps_used].copy()
    team_view["Media"] = team_view[dps_used].apply(pd.to_numeric, errors="coerce").mean(axis=1).round(1)
    st.dataframe(team_view.sort_values("Media", ascending=False), use_container_width=True)

    st.markdown("###  Impatto sui Reparti DONOR (Loss %) ")
    involved_reps = team["Struttura"].dropna().astype(str).unique().tolist()
    loss_rows = []
    for rep in involved_reps:
        rep_pool = pool[pool["Struttura"] == rep].copy()
        rep_remaining = rep_pool[~rep_pool["ID"].isin(current_team_ids)].copy()
        base_rep = rep_pool[dps_used].apply(pd.to_numeric, errors="coerce").mean()
        post_rep = rep_remaining[dps_used].apply(pd.to_numeric, errors="coerce").mean() if not rep_remaining.empty else pd.Series(index=dps_used, dtype=float)
        loss_pct = ((base_rep - post_rep) / base_rep.replace(0, np.nan)) * 100
        loss_pct = loss_pct.clip(lower=0)
        row = {"Reparto": rep}
        row.update(loss_pct.to_dict())
        row["Loss media %"] = float(pd.to_numeric(loss_pct, errors="coerce").mean())
        loss_rows.append(row)
    df_loss_pct = pd.DataFrame(loss_rows).sort_values("Loss media %", ascending=False)
    if not df_loss_pct.empty:
        heat_long = df_loss_pct.melt(id_vars=["Reparto", "Loss media %"], var_name="Dimensione", value_name="LossPct")
        heat_long = heat_long[heat_long["Dimensione"].isin(dps_used)].copy()
        heat_long["Label"] = heat_long["LossPct"].round(0).astype("Int64").astype(str) + "%"
        heat = alt.Chart(heat_long).mark_rect(stroke="white").encode(
            x=alt.X("Dimensione:N", sort=dps_used, title=None),
            y=alt.Y("Reparto:N", sort=df_loss_pct["Reparto"].tolist(), title=None),
            color=alt.Color("LossPct:Q", scale=HEAT_GREEN, legend=alt.Legend(title="Loss %")),
            tooltip=["Reparto:N", "Dimensione:N", alt.Tooltip("LossPct:Q", format=".1f")],
        ).properties(height=max(120, 36 * len(df_loss_pct)))
        text = alt.Chart(heat_long).mark_text(fontSize=12, color="black").encode(
            x=alt.X("Dimensione:N", sort=dps_used),
            y=alt.Y("Reparto:N", sort=df_loss_pct["Reparto"].tolist()),
            text="Label:N",
        )
        st.altair_chart(heat + text, use_container_width=True)
        summary_loss = df_loss_pct[["Reparto", "Loss media %"]].copy()
        summary_loss["Loss media %"] = summary_loss["Loss media %"].round(1)
        st.dataframe(summary_loss, use_container_width=True, hide_index=True)
        st.caption("Sono mostrati solo i reparti effettivamente coinvolti nello scenario. Verde più intenso = perdita relativa maggiore.")

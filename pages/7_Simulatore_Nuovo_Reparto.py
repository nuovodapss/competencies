
import random
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.style import inject_css
from utils.data_loader import prepare_app_data
from utils.model_cluster import run_clustering
from utils.page_helpers import load_sources, validation_box, heatmap_from_matrix, series_to_heatmap

st.set_page_config(page_title="Simulatore Nuovo Reparto", page_icon="", layout="wide")
inject_css()
st.title("Simulatore Nuovo Reparto")

raw_df, guide_df, mapping_df = load_sources("sim", need_mapping=False)
app_data = prepare_app_data(raw_df, guide_df, mapping_df)
validation_box(app_data["validation"])

df_dims = app_data["df_trans_dims"].copy()
dps_cols = app_data["transversal_dimensions"]

for c in ["ID", "Nome", "Cognome", "Struttura"]:
    df_dims[c] = df_dims[c].astype(str)

try:
    clust_out = run_clustering(df_dims[["ID", "Nome", "Cognome", "Struttura"] + dps_cols].copy(), dps_cols)
    df_dims["Cluster"] = [f"Cluster {int(x)}" for x in clust_out["labels"].tolist()]
except Exception:
    df_dims["Cluster"] = "n.d."

with st.sidebar:
    strutture = sorted(df_dims["Struttura"].dropna().unique().tolist())
    donor_sel = st.multiselect("Reparti DONOR", strutture, default=strutture[: min(3, len(strutture))])
    dps_used = st.multiselect("Dimensioni DPS da ottimizzare", dps_cols, default=dps_cols)
    n_team = st.slider("Numero infermieri del nuovo reparto", min_value=2, max_value=20, value=6)
    n_iter = st.slider("Scenari casuali", min_value=100, max_value=3000, value=800, step=100)
    run_btn = st.button("Genera scenari (Pareto)")

if not donor_sel or not dps_used:
    st.info("Seleziona almeno un reparto donor e una dimensione DPS.")
    st.stop()

pool = df_dims[df_dims["Struttura"].isin(donor_sel)].copy()
if len(pool) < n_team:
    st.warning("Il pool selezionato è troppo piccolo per la numerosità del nuovo reparto.")
    st.stop()

def is_dominated(sol, other):
    return (other["gain"] >= sol["gain"] and other["loss"] <= sol["loss"]) and (other["gain"] > sol["gain"] or other["loss"] < sol["loss"])

def run_simulation(pool_df, dims, n_team, n_iter):
    baseline = pool_df[dims].mean().mean()
    all_ids = pool_df["ID"].tolist()
    sols = []
    for _ in range(n_iter):
        team_ids = random.sample(all_ids, n_team)
        team = pool_df[pool_df["ID"].isin(team_ids)]
        remaining = pool_df[~pool_df["ID"].isin(team_ids)]
        gain = float(team[dims].mean().mean())
        loss = float(max(0, baseline - remaining[dims].mean().mean())) if len(remaining) > 0 else float(baseline)
        sols.append({"gain": gain, "loss": loss, "team_ids": team_ids})
    pareto = []
    for s in sols:
        if not any(is_dominated(s, t) for t in sols if t is not s):
            pareto.append(s)
    return sols, pareto

if run_btn or "sim_results" not in st.session_state:
    sols, pareto = run_simulation(pool, dps_used, n_team, n_iter)
    if not pareto:
        st.error("Nessuno scenario Pareto trovato.")
        st.stop()
    top3 = sorted(pareto, key=lambda x: (-x["gain"], x["loss"]))[:3]
    st.session_state["sim_results"] = {"pareto": pareto, "top3": top3, "donor_sel": donor_sel, "dps_used": dps_used, "n_team": n_team}

sim = st.session_state["sim_results"]
pareto = sim["pareto"]
top3 = sim["top3"]

st.subheader("Scenari Pareto selezionati")
for i, s in enumerate(top3, start=1):
    st.markdown(f"- **Scenario {i}** → Gain: `{s['gain']:.1f}` · Loss media donor: `{s['loss']:.1f}` · Team: `{len(s['team_ids'])}`")

pareto_df = pd.DataFrame([{"Gain": s["gain"], "Loss": s["loss"]} for s in pareto])
top_df = pd.DataFrame([{"Gain": s["gain"], "Loss": s["loss"], "Scenario": f"Scenario {i+1}"} for i, s in enumerate(top3)])

chart = alt.Chart(pareto_df).mark_circle(size=50, opacity=0.25).encode(
    x=alt.X("Gain:Q", title="Gain medio DPS nuovo reparto"),
    y=alt.Y("Loss:Q", title="Loss medio DPS donor"),
)
highlight = alt.Chart(top_df).mark_circle(size=180, stroke="black").encode(
    x="Gain:Q", y="Loss:Q", color=alt.value("#1B7F5A"), tooltip=["Scenario", "Gain", "Loss"]
)
st.altair_chart(chart + highlight, use_container_width=True)

baseline_pool = pool[dps_used].mean()

for idx, scen in enumerate(top3, start=1):
    st.markdown("---")
    st.markdown(f"## Scenario {idx}")
    team = pool[pool["ID"].isin(scen["team_ids"])].copy()
    remaining = pool[~pool["ID"].isin(scen["team_ids"])].copy()

    st.markdown("### Profilo del nuovo reparto")
    new_profile = team[dps_used].mean().round(1)
    series_to_heatmap(new_profile, "Nuovo reparto", title="Heatmap profilo DPS")

    st.markdown("### Cluster mix del nuovo reparto")
    if "Cluster" in team.columns:
        mix = team["Cluster"].value_counts(normalize=True).mul(100).reset_index()
        mix.columns = ["Cluster", "Perc"]
        heatmap_from_matrix(mix.assign(Riga="Nuovo reparto"), "Riga", "Cluster", "Perc", title="Distribuzione cluster", domain=[0, 100], percent=True)
    else:
        st.info("Cluster non disponibili.")

    st.markdown("### Infermieri selezionati")
    team_view = team[["ID", "Nome", "Cognome", "Struttura"] + dps_used].copy()
    team_view["Media DPS"] = team_view[dps_used].mean(axis=1).round(1)
    st.dataframe(team_view.sort_values("Media DPS", ascending=False), use_container_width=True, hide_index=True)

    st.markdown("### Impatto sui Reparti DONOR (Loss DPS %)")
    loss_rows = []
    for rep in donor_sel:
        rep_pool = pool[pool["Struttura"] == rep].copy()
        rep_remaining = rep_pool[~rep_pool["ID"].isin(scen["team_ids"])].copy()
        base_rep = rep_pool[dps_used].mean()
        post_rep = rep_remaining[dps_used].mean() if not rep_remaining.empty else pd.Series(index=dps_used, dtype=float)
        loss_pct = ((base_rep - post_rep) / base_rep.replace(0, np.nan)) * 100.0
        loss_pct = loss_pct.clip(lower=0)
        row = {"Reparto": rep}
        row.update(loss_pct.to_dict())
        loss_rows.append(row)

    df_loss = pd.DataFrame(loss_rows).set_index("Reparto")
    if not df_loss.empty:
        row_order = df_loss.mean(axis=1, skipna=True).sort_values(ascending=False).index.tolist()
        df_loss = df_loss.loc[row_order, dps_used]
        loss_long = df_loss.reset_index().melt(id_vars="Reparto", var_name="Dimensione", value_name="Loss_pct").dropna()
        heatmap_from_matrix(loss_long, "Reparto", "Dimensione", "Loss_pct", title="Loss percentuale per reparto donor", percent=True)
        st.caption("Righe ordinate per loss media decrescente: in alto i reparti donor più impattati.")

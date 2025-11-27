# ================================================================
# 7_🧪 Simulatore Nuovo Reparto — Versione completa EPICA 🔥
# ================================================================
# ⚙️ Include:
#   ✔ Ottimizzazione genetica (GA)
#   ✔ Pannello tuning evolutivo completo
#   ✔ Barre affiancate con xOffset (PRE / POST / NUOVO)
#   ✔ Analisi DPS e reparti con confronto immediato
#   ✔ Cluster Mix 100%
# ================================================================

import os, random
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

# ------------------------------------------------------
# UI CONFIG
# ------------------------------------------------------
st.set_page_config(page_title="🧪 Nuovo Reparto — Evolution Planner", page_icon="🧬", layout="wide")
st.title("🧪 Simulatore Apertura Nuovo Reparto — *Genetic Evolution Engine*")

st.markdown("""
Seleziona i reparti di origine e il modello evolutivo cercherà un gruppo ottimale di infermieri
che massimizza la **competenza media DPS** nel nuovo reparto e minimizza la **Loss nei reparti di origine**.

### 🔥 Ora con Algoritmo Genetico Evolutivo (GA)
""")

# ------------------------------------------------------
# Costanti
# ------------------------------------------------------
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

BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# ------------------------------------------------------
# Caricamento dati
# ------------------------------------------------------
with st.sidebar:
    st.header("📁 Sorgente dati")
    up = st.file_uploader("Carica Excel", type=["xlsx"])
    env = os.getenv("EXCEL_PATH", "").strip()

if env:
    df = pd.read_excel(env)
elif up:
    df = pd.read_excel(up)
else:
    st.warning("Carica un file Excel o imposta EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())

structures = sorted(df_dims["Struttura"].dropna().unique())

# ------------------------------------------------------
# 🔥 SIDEBAR — parametri scenario
# ------------------------------------------------------
with st.sidebar:
    st.header("🎯 Parametri Scenario")

    strutture_sel = st.multiselect("Reparti origine", structures, default=structures)
    dims_sel = st.multiselect("Dimensioni DPS", DIMENSIONS_ORDER, default=DIMENSIONS_ORDER)

    pool = df_dims[df_dims["Struttura"].isin(strutture_sel)]
    NPOOL = len(pool)

    n_select = st.slider("Infermieri da spostare", 1, max(1,NPOOL), 5)
    lambda_loss = st.slider("Peso Loss λ", 0.0, 3.0, 1.0, 0.1)

    st.subheader("🧬 Parametri Algoritmo Genetico")
    POP_SIZE      = st.slider("Population Size", 10, 150, 50, 5)
    GENERATIONS   = st.slider("Generazioni GA", 10, 300, 80, 5)
    MUT_RATE      = st.slider("Mutation Rate", 0.05, 1.0, 0.25, 0.05)
    ELITISM       = st.slider("Elitismo %", 0.05, 0.40, 0.20, 0.05)

    run = st.button("🚀 AVVIA EVOLUZIONE GENETICA")

if not run:
    st.info("Configura lo scenario e premi **AVVIA EVOLUZIONE GENETICA**")
    st.stop()


# ------------------------------------------------------
# 🔥 GA – Funzione Fitness
# ------------------------------------------------------
baseline_global = pool[dims_sel].mean().mean()

def fitness(ids:set):
    sel = pool[pool.ID.isin(ids)]
    rem = pool[~pool.ID.isin(ids)]

    gain = sel[dims_sel].mean().mean()
    loss = max(0, baseline_global - rem[dims_sel].mean().mean()) if len(rem)>0 else baseline_global

    return gain - lambda_loss*loss, gain, loss


# ------------------------------------------------------
# 🧬 GENERATE INITIAL POPULATION
# ------------------------------------------------------
IDs = list(pool.ID.unique())

population = [
    set(random.sample(IDs, n_select))
    for _ in range(POP_SIZE)
]

with st.spinner("🧬 Evoluzione genetica in corso..."):

    for gen in range(GENERATIONS):

        ranked = sorted(population, key=lambda s: fitness(s)[0], reverse=True)

        # Elitismo
        new_pop = ranked[: int(POP_SIZE*ELITISM)]

        # Riproduzione
        while len(new_pop) < POP_SIZE:

            # selezione genitori tra migliori
            p1, p2 = random.sample(ranked[:20],2)
            child = set(random.sample(list(p1|p2), n_select))

            # mutazione
            if random.random() < MUT_RATE:
                out = random.choice(list(child))
                inn = random.choice([x for x in IDs if x not in child])
                child.remove(out)
                child.add(inn)

            new_pop.append(child)

        population = new_pop

best = max(population, key=lambda s: fitness(s)[0])
score_final, gain_final, loss_final = fitness(best)

st.success("⚡ Evoluzione completata — soluzione trovata!")


# ================================================================
# 📊 KPI RISULTATO
# ================================================================
st.subheader("📊 KPI Scenario")

k1,k2,k3,k4 = st.columns(4)
k1.metric("GAIN 🔼", f"{gain_final:.1f}")
k2.metric("LOSS 🔻", f"{loss_final:.1f}")
k3.metric("SCORE", f"{score_final:.3f}")
k4.metric("Infermieri selezionati", len(best))


# ================================================================
# 📌 GRAFICO 1 — IMPATTO PER REPARTO — BARRE AFFIANCATE PERFETTE
# ================================================================
st.subheader("🏥 Impatto per Reparto (Pre vs Post)")

pre = pool.groupby("Struttura")[dims_sel].mean().mean(axis=1)
post = pool[~pool.ID.isin(best)].groupby("Struttura")[dims_sel].mean().mean(axis=1)

df_imp = pd.DataFrame({"Reparto":pre.index,"Pre":pre.values,"Post":post.values})
long = df_imp.melt("Reparto", var_name="Scenario", value_name="Score")

chart1 = (
    alt.Chart(long)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        y=alt.Y("Reparto:N", sort=df_imp.Reparto.tolist()),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color=alt.Color("Scenario:N"),
        xOffset="Scenario:N",
        tooltip=["Reparto","Scenario","Score"]
    )
    .properties(height=420)
)
st.altair_chart(chart1,use_container_width=True)


# ================================================================
# 📌 GRAFICO 2 — DPS Pre/Post/Nuovo — SIDE-BY-SIDE CORRETTO
# ================================================================
st.subheader("🧩 Confronto Dimensioni DPS (Pre / Post / Nuovo)")

pre_d  = pool[dims_sel].mean()
post_d = pool[~pool.ID.isin(best)][dims_sel].mean()
new_d  = pool[pool.ID.isin(best)][dims_sel].mean()

df_dps = pd.DataFrame({"Dimensione":dims_sel,"Pre":pre_d,"Post":post_d,"Nuovo":new_d})
long_d = df_dps.melt("Dimensione",var_name="Scenario",value_name="Score")

chart2 = (
    alt.Chart(long_d)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        y=alt.Y("Dimensione:N",sort=dims_sel),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color="Scenario:N",
        xOffset="Scenario:N",      # 🔥 Barre affiancate REALI
        tooltip=["Dimensione","Scenario","Score"]
    )
    .properties(height=420)
)
st.altair_chart(chart2,use_container_width=True)


# ================================================================
# 📌 CLUSTER MIX 100%
# ================================================================
st.subheader("🧬 Cluster Mix (Pre / Post / Nuovo)")

cl = run_clustering(df_dims.copy(), DIMENSIONS_ORDER)
df_dims["Cluster"] = cl["labels"]

def mix(ids,label):
    return (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
           .rename("Perc").reset_index().rename(columns={"index":"Cluster"})\
           .assign(Scenario=label)

mix_df = pd.concat([
    mix(set(pool.ID),"Origine Pre"),
    mix(set(pool.ID)-best,"Origine Post"),
    mix(best,"Nuovo reparto")
])

chart3=(
    alt.Chart(mix_df)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        x=alt.X("Perc:Q",stack="normalize"),
        y="Scenario:N",
        color="Cluster:N",
        tooltip=["Scenario","Cluster","Perc"]
    ).properties(height=180)
)
st.altair_chart(chart3,use_container_width=True)


# ================================================================
# 📌 TAB DETTAGLIO INFERMIERI
# ================================================================
st.subheader("👩‍⚕️👨‍⚕️ Infermieri Selezionati (Nuovo reparto)")

sel = df_dims[df_dims.ID.isin(best)]
sel["Media DPS"] = sel[dims_sel].mean(axis=1).round(1)

st.dataframe(sel[["ID","Nome","Cognome","Struttura","Media DPS"]+dims_sel].sort_values("Media DPS",ascending=False))


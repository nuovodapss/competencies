# =====================================================================
# 7_🧪 Simulatore Apertura Nuovo Reparto — MONTE CARLO + PARETO + MINIMAPPA
# =====================================================================
# Build 100% manuale, leggero, nessun profilo AI:
#
# ✔ Monte-Carlo exploration → genera migliaia di scenari
# ✔ Pareto filtering → tiene solo quelli ottimali Gain/Loss
# ✔ Selezione scenario manuale tramite SLIDER
# ✔ Minimap Pareto interattiva con Highlight scenario attivo
# ✔ Barre DPS & Reparti una sotto l’altra, pulite e leggibili
# ✔ Cluster mix + elenco personale finale
# =====================================================================

import os, random
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


# -------------------------------------------------------------
# PAGE CONFIG
# -------------------------------------------------------------
st.set_page_config(page_title="🧪 Nuovo Reparto — Pareto Manuale",
                   page_icon="🧬", layout="wide")
st.title("🧪 Simulatore Apertura Nuovo Reparto — Modalità Manuale + Minimappa")


# -------------------------------------------------------------
# DATA LOAD
# -------------------------------------------------------------
with st.sidebar:
    st.header("📁 Caricamento dati")
    file = st.file_uploader("Carica Excel", type=["xlsx"])
    env = os.getenv("EXCEL_PATH","").strip()

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.warning("Carica Excel o imposta variabile EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())
structures = sorted(df_dims.Struttura.dropna().unique())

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

BAR_BORDER = {"stroke":"black","strokeWidth":1}


# -------------------------------------------------------------
# SIDEBAR PARAMETRI
# -------------------------------------------------------------
with st.sidebar:
    st.header("⚙ Parametri simulazione")

    strut = st.multiselect("Reparti origine",structures,default=structures)
    dims  = st.multiselect("Dimensioni DPS",DIMENSIONS_ORDER,default=DIMENSIONS_ORDER)

    pool = df_dims[df_dims.Struttura.isin(strut)]
    N = len(pool)

    n_select = st.slider("N infermieri da spostare",1,max(1,N),5)
    ITER     = st.slider("Monte-Carlo iterazioni",200,20000,6000,200)

    run = st.button("🚀 Genera Pareto")


if not run:
    st.info("Avvia la simulazione per generare gli scenari")
    st.stop()


baseline = pool[dims].mean().mean()
IDs = list(pool.ID.unique())
solutions=[]

prog = st.progress(0)


# -------------------------------------------------------------
# 🔥 GENERAZIONE MONTE-CARLO
# -------------------------------------------------------------
for i in range(ITER):

    k = int(random.uniform(0.7,1.3)*n_select)
    k=max(1,min(k,N))

    subset=set(random.sample(IDs,k))

    sel=pool[pool.ID.isin(subset)]
    rem=pool[~pool.ID.isin(subset)]

    gain=sel[dims].mean().mean()
    loss=max(0,baseline-rem[dims].mean().mean()) if len(rem)>0 else baseline

    solutions.append((gain,loss,subset))
    prog.progress(i/ITER)


# -------------------------------------------------------------
# 🔥 PARETO FILTER
# -------------------------------------------------------------
def dominated(a,b):
    return (b[0]>=a[0] and b[1]<=a[1]) and (b[0]>a[0] or b[1]<a[1])

pareto=[]
for s in solutions:
    if not any(dominated(s,p) for p in solutions if p!=s):
        pareto.append(s)

df_pareto=pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])


# -------------------------------------------------------------
# 1) SCATTER + MINIMAPPA
# -------------------------------------------------------------
st.subheader(f"📈 Fronte Pareto — {len(df_pareto)} scenari ottimali")


### MAIN SCATTER
chart_main = (
    alt.Chart(df_pareto)
    .mark_circle(size=200,stroke="black",strokeWidth=1)
    .encode(
        x=alt.X("Gain:Q",scale=alt.Scale(domain=[0,100])),
        y=alt.Y("Loss:Q",scale=alt.Scale(domain=[0,100])),
        tooltip=["Gain","Loss","IDs"],
        color=alt.value("#009F6B")
    )
)
st.altair_chart(chart_main,use_container_width=True)


### MINIMAPPA COMPATTA
st.markdown("#### 🔍 Minimappa Pareto (preview rapida)")

chart_mini=(
    alt.Chart(df_pareto)
    .mark_circle(size=60,stroke="black",strokeWidth=1,opacity=0.6)
    .encode(
        x=alt.X("Gain:Q"),
        y=alt.Y("Loss:Q"),
        tooltip=["Gain","Loss"]
    ).properties(height=180)
)
st.altair_chart(chart_mini,use_container_width=True)


# -------------------------------------------------------------
# SLIDER MANUALE (UNICO SISTEMA DI SCELTA)
# -------------------------------------------------------------
st.subheader("🎛 Seleziona manualmente scenario Pareto")

sel_idx = st.slider("Seleziona scenario",0,len(pareto)-1,0)

gain_final,loss_final,chosen=pareto[sel_idx]

st.success(f"Scenario attivo → Gain={gain_final:.1f} | Loss={loss_final:.1f}")


# -------------------------------------------------------------
# KPI
# -------------------------------------------------------------
st.markdown("### 📊 KPI scenario selezionato")

c1,c2,c3=st.columns(3)
c1.metric("Gain nuovo reparto",f"{gain_final:.1f}")
c2.metric("Loss reparti origine",f"{loss_final:.1f}")
c3.metric("Team selezionato",len(chosen))


# -------------------------------------------------------------
# 2) BAR DPS (una riga per dimensione)
# -------------------------------------------------------------
st.markdown("### 🧩 DPS (Pre / Post / Nuovo) — Barre affiancate ordinate")

pre_d = pool[dims].mean()
post_d= pool[~pool.ID.isin(chosen)][dims].mean()
new_d = pool[pool.ID.isin(chosen)][dims].mean()

df_dps=pd.DataFrame({"Dimensione":dims,"Pre":pre_d,"Post":post_d,"Nuovo":new_d})
long_d=df_dps.melt("Dimensione",var_name="Scenario",value_name="Score")

chart_dps=(
    alt.Chart(long_d)
    .mark_bar(**BAR_BORDER)
    .encode(
        y=alt.Y("Dimensione:N",sort=dims),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color="Scenario:N",
        xOffset="Scenario:N"
    ).properties(height=42*len(dims))
)

st.altair_chart(chart_dps,use_container_width=True)


# -------------------------------------------------------------
# 3) BAR REPARTI
# -------------------------------------------------------------
st.markdown("### 🏥 Impatto Reparti")

pre=pool.groupby("Struttura")[dims].mean().mean(axis=1)
post=pool[~pool.ID.isin(chosen)].groupby("Struttura")[dims].mean().mean(axis=1)

df_imp=pd.DataFrame({"Reparto":pre.index,"Pre":pre.values,"Post":post.values})
long=df_imp.melt("Reparto",var_name="Scenario",value_name="Score")

chart_rep=(
    alt.Chart(long)
    .mark_bar(**BAR_BORDER)
    .encode(
        y=alt.Y("Reparto:N",sort=df_imp.Reparto.tolist()),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color="Scenario:N",
        xOffset="Scenario:N"
    ).properties(height=42*len(df_imp.Reparto))
)

st.altair_chart(chart_rep,use_container_width=True)


# -------------------------------------------------------------
# 4) CLUSTER MIX
# -------------------------------------------------------------
st.markdown("### 🧬 Cluster mix")

cl=run_clustering(df_dims.copy(),DIMENSIONS_ORDER)
df_dims["Cluster"]=cl["labels"]

def mix(ids,label):
    return (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
           .rename("Perc").reset_index().rename(columns={"index":"Cluster"})\
           .assign(Scenario=label)

mix_df=pd.concat([
    mix(set(pool.ID),"Origine PRE"),
    mix(set(pool.ID)-chosen,"Origine POST"),
    mix(chosen,"Nuovo Reparto")
])

chart_mix=(
    alt.Chart(mix_df)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        x=alt.X("Perc:Q",stack="normalize"),
        y="Scenario:N",
        color="Cluster:N"
    ).properties(height=200)
)

st.altair_chart(chart_mix,use_container_width=True)


# -------------------------------------------------------------
# 5) TABELLA PERSONALE
# -------------------------------------------------------------
st.markdown("### 👩‍⚕️ Infermieri assegnati al nuovo reparto")

out=df_dims[df_dims.ID.isin(chosen)].copy()
out["Media DPS"]=out[dims].mean(axis=1).round(1)

st.dataframe(out[["ID","Nome","Cognome","Struttura","Media DPS"]+dims]
             .sort_values("Media DPS",ascending=False),
             use_container_width=True)



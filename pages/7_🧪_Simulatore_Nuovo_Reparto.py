# =============================================================
# 7_🧪 Simulatore Nuovo Reparto — Pareto + Top3 stabile
# =============================================================

import os,random
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


st.set_page_config(page_title="Nuovo Reparto — Pareto",
                   page_icon="🧠",layout="wide")
st.title("🧬 Simulatore Apertura Nuovo Reparto — Pareto MonteCarlo (DPS Only)")

# =============================================================
# CARICAMENTO DATI
# =============================================================
fx=st.sidebar.file_uploader("Carica dataset XLSX",type=["xlsx"])
env=os.getenv("EXCEL_PATH","")

if env: df=pd.read_excel(env)
elif fx: df=pd.read_excel(fx)
else: st.stop()

df_rec,df_std,df_dims=prepare_dataframe(df.copy())  # df_dims contiene già DPS aggregati

structures=sorted(df_dims.Struttura.unique())

# === USIAMO SOLO LE 8 DPS CORRETTE ===
DIMENSIONS = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale"
]

# =============================================================
# PARAMETRI
# =============================================================
st.sidebar.header("Parametri")

sel_strutt=st.sidebar.multiselect("Reparti",structures,default=structures)
pool=df_dims[df_dims.Struttura.isin(sel_strutt)]
N=len(pool)

n_sel = st.sidebar.slider("N infermieri da spostare",1,N,8)
ITER  = st.sidebar.slider("Iterazioni MonteCarlo",300,20000,6000,200)

go=st.sidebar.button("🚀 Genera Pareto")
if not go: st.stop()

baseline = pool[DIMENSIONS].mean().mean()
IDs=list(pool.ID.unique())
solutions=[]

p=st.progress(0)
for i in range(ITER):
    k=max(1,min(N,int(random.uniform(.7,1.3)*n_sel)))
    sub=set(random.sample(IDs,k))
    sel=pool[pool.ID.isin(sub)]
    rem=pool[~pool.ID.isin(sub)]
    gain=sel[DIMENSIONS].mean().mean()
    loss=max(0,baseline-rem[DIMENSIONS].mean().mean()) if len(rem)>0 else baseline
    solutions.append((gain,loss,sub))
    p.progress(i/ITER)


# =============================================================
# PARETO
# =============================================================
def dominated(a,b):
    return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])

pareto=[s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]
dfp=pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])


# =============================================================
# TOP 3 SCENARI STABILI
# =============================================================
# =============================================================
# TOP 3 SCENARI (stabili, no slider, no crash)
# =============================================================

# 🔐 Converto i set in frozenset → rendono la tupla hashabile
def freeze(sol):
    return (sol[0], sol[1], frozenset(sol[2]))   # gain, loss, ids congelati

# Scenari principali
gain_best = freeze(max(pareto, key=lambda x: x[0]))                     # massimo gain globale
bal_best  = freeze(sorted(pareto, key=lambda x: abs(x[0]-baseline))[0]) # migliore equilibrio
loss0     = [freeze(p) for p in pareto if p[1] == 0][:1]                # scenari con loss zero (se esistono)

# Costruzione TOP 3 senza duplicati
TOP_raw = [gain_best, bal_best] + loss0            # può essere 2 o 3 elementi
TOP = list(dict.fromkeys(TOP_raw))[:3]             # dedup + limite massimo 3

# Etichette intelligenti
LABELS = []
for gain,loss,ids in TOP:
    if (gain,loss,ids) == gain_best: LABELS.append("🚀 Massimo Gain")
    elif (gain,loss,ids) == bal_best: LABELS.append("⚖ Equilibrato")
    else: LABELS.append("🟢 Loss = 0 (ideale)")

# =============================================================
# SCELTA SCENARIO — niente slider fragile → solo radio stabile
# =============================================================
st.header("🎯 Scenari Pareto Selezionabili")
scelta = st.radio("Scegli uno scenario", range(len(TOP)), format_func=lambda i: LABELS[i])

gain_final, loss_final, ids_frozen = TOP[scelta]
chosen = set(ids_frozen)  # riconverto frozenset → set normale

st.success(f"Scenario attivo → Gain {gain_final:.1f} | Loss {loss_final:.1f} | Team = {len(chosen)}")


# =============================================================
# SCELTA SCENARIO (NO SLIDER BUGGATI) → solo radio button sicuro
# =============================================================
st.header("🎯 Top scenari Pareto selezionabili")
sel=st.radio("Scegli scenario",range(len(TOP)),format_func=lambda i:LABELS[i])

gain_final,loss_final,chosen=TOP[sel]
st.success(f"Scenario attivo → Gain={gain_final:.1f} | Loss={loss_final:.1f} | Team={len(chosen)}")


# =============================================================
# SCATTER + MINIMAPPA
# =============================================================
st.subheader("📈 Pareto Frontier")

big=alt.Chart(dfp).mark_circle(size=200,stroke="black").encode(x="Gain",y="Loss")
st.altair_chart(big,use_container_width=True)

st.caption("🔍 Mini mappa pareto")
mini=alt.Chart(dfp).mark_circle(size=60,opacity=.4).encode(x="Gain",y="Loss").properties(height=150)
st.altair_chart(mini,use_container_width=True)


# =============================================================
# DPS UNA SOTTO L’ALTRA ✔
# =============================================================
st.header("🧩 DPS Pre/Post/Nuovo")

pre= pool[DIMENSIONS].mean()
post=pool[~pool.ID.isin(chosen)][DIMENSIONS].mean()
new =pool[pool.ID.isin(chosen)][DIMENSIONS].mean()

df_b=pd.DataFrame({"Dimensione":DIMENSIONS,"Pre":pre,"Post":post,"Nuovo":new})
long=df_b.melt("Dimensione",var_name="Scen",value_name="Score")

bars=(
    alt.Chart(long)
    .mark_bar(stroke="black")
    .encode(y=alt.Y("Dimensione:N",sort=DIMENSIONS),
            x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
            color="Scen",xOffset="Scen")
    .properties(height=45*len(DIMENSIONS))
)
st.altair_chart(bars,use_container_width=True)


# =============================================================
# CLUSTER MIX
# =============================================================
st.header("🧬 Cluster Mix")

cl=run_clustering(df_dims.copy(),DIMENSIONS)
df_dims["Cluster"]=cl["labels"]

def mix(ids,lab):
    return (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
            .rename("Perc").reset_index().assign(Source=lab)

mixdf=pd.concat([
    mix(set(pool.ID),"Origine Pre"),
    mix(set(pool.ID)-chosen,"Origine Post"),
    mix(chosen,"Nuovo Reparto")
])

st.altair_chart(
    alt.Chart(mixdf).mark_bar(stroke="black").encode(
        x=alt.X("Perc:Q",stack="normalize"),y="Source",color="Cluster"
    ).properties(height=180),
    use_container_width=True
)


# =============================================================
# TEAM
# =============================================================
st.header("👩‍⚕️ Team Selezionato")

T=df_dims[df_dims.ID.isin(chosen)]
T["DPS"]=T[DIMENSIONS].mean(axis=1).round(1)
st.dataframe(T.sort_values("DPS",ascending=False),use_container_width=True)





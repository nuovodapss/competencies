# =====================================================================
# 7_🧪 Simulatore Nuovo Reparto — Pareto Manuale + Top-3 Autoselezione
# =====================================================================

import os, random
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


st.set_page_config(page_title="🧪 Pareto Planner", page_icon="🧬", layout="wide")
st.title("🧠 Nuovo Reparto — Pareto Monte-Carlo con Selezione Automatica Top-3")

# ---------------------------------------------------------------
# Load
# ---------------------------------------------------------------
file = st.sidebar.file_uploader("Carica Excel", type=["xlsx"])
env = os.getenv("EXCEL_PATH","")

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())
structures = sorted(df_dims.Struttura.unique())

# ---------------------------------------------------------------
# Settings
# ---------------------------------------------------------------
with st.sidebar:
    st.header("⚙ Parametri")
    strutture_sel = st.multiselect("Reparti origine", structures, default=structures)
    dims = st.multiselect("Dimensioni DPS", df_std.columns[4:], default=df_std.columns[4:])
    pool = df_dims[df_dims.Struttura.isin(strutture_sel)]
    N = len(pool)
    n_select = st.slider("N infermieri da spostare",1,N,6)
    ITER = st.slider("MonteCarlo iterazioni",300,20000,6000,200)
    run = st.button("🚀 Genera Pareto")

if not run: st.stop()

# ---------------------------------------------------------------
# Monte-Carlo
# ---------------------------------------------------------------
baseline = pool[dims].mean().mean()
IDs = list(pool.ID.unique())
sol=[]

p = st.progress(0)
for i in range(ITER):
    k = max(1,min(N,int(random.uniform(0.7,1.3)*n_select)))
    sub = set(random.sample(IDs,k))
    sel=pool[pool.ID.isin(sub)]
    rem=pool[~pool.ID.isin(sub)]
    gain=sel[dims].mean().mean()
    loss=max(0,baseline-rem[dims].mean().mean()) if len(rem)>0 else baseline
    sol.append((gain,loss,sub))
    p.progress(i/ITER)

# ---------------------------------------------------------------
# Pareto Filter
# ---------------------------------------------------------------
def dominated(a,b):
    return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])

pareto=[s for s in sol if not any(dominated(s,p) for p in sol if p!=s)]
dfp = pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])

# ---------------------------------------------------------------
# Selezione Automatica Top-3 (NO SLIDER — STABILE)
# ---------------------------------------------------------------
top_loss0 = next((p for p in sorted(pareto,key=lambda x:-x[0]) if p[1]==0), None)
top_gain  = max(pareto,key=lambda x:x[0])
top_mid   = sorted(pareto,key=lambda x:abs(x[0]-baseline))[0]

best_list=[p for p in [top_loss0,top_gain,top_mid] if p]

st.subheader("⭐⭐⭐ TOP 3 SCENARI CONSIGLIATI")
lab=[f"1) High Gain + Loss=0" if p==top_loss0 else
     f"2) Max Gain" if p==top_gain else
     f"3) Balanced" for p in best_list]

choice = st.radio("Scegli scenario", list(range(len(best_list))), format_func=lambda i: lab[i])
gain_final,loss_final,chosen=best_list[choice]

st.success(f"Scenario selezionato: Gain {gain_final:.1f} | Loss {loss_final:.1f} | Team={len(chosen)}")

# ---------------------------------------------------------------
# KPI
# ---------------------------------------------------------------
st.header("📊 KPI")
col1,col2,col3 = st.columns(3)
col1.metric("GAIN",f"{gain_final:.1f}")
col2.metric("LOSS",f"{loss_final:.1f}")
col3.metric("Team",len(chosen))

# ---------------------------------------------------------------
# DPS Bars — UNA SOTTO L’ALTRA
# ---------------------------------------------------------------
st.header("🧩 DPS (Pre / Post / Nuovo)")

pre=pool[dims].mean()
post=pool[~pool.ID.isin(chosen)][dims].mean()
new =pool[pool.ID.isin(chosen)][dims].mean()

dfv=pd.DataFrame({"Dimensione":dims,
                  "Pre":pre,"Post":post,"Nuovo":new})
L=dfv.melt("Dimensione",var_name="Scenario",value_name="Score")

chart = alt.Chart(L).mark_bar(stroke="black").encode(
    y=alt.Y("Dimensione:N",sort=dims),
    x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
    color="Scenario:N",
    xOffset="Scenario:N"
).properties(height=45*len(dims))

st.altair_chart(chart,use_container_width=True)

# ---------------------------------------------------------------
# Cluster Mix
# ---------------------------------------------------------------
st.header("🧬 Cluster Mix")

cl=run_clustering(df_dims.copy(),dims)
df_dims["Cluster"]=cl["labels"]

def mix(ids,title):
    return (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
           .rename("Perc").reset_index().assign(Scenario=title)

mixdf=pd.concat([
    mix(set(pool.ID),"Origine PRE"),
    mix(set(pool.ID)-chosen,"Origine POST"),
    mix(chosen,"Nuovo Reparto")
])

st.altair_chart(
    alt.Chart(mixdf).mark_bar(stroke="black").encode(
        x=alt.X("Perc:Q",stack="normalize"),
        y="Scenario:N",
        color="Cluster:N"
    ).properties(height=160),
    use_container_width=True
)

# ---------------------------------------------------------------
# PERSONALE
# ---------------------------------------------------------------
st.header("👩‍⚕️ Team Selezionato")
sel=df_dims[df_dims.ID.isin(chosen)].copy()
sel["Media DPS"]=sel[dims].mean(axis=1)
st.dataframe(sel.sort_values("Media DPS",ascending=False))




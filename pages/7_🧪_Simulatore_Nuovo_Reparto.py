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
st.title("Simulatore Apertura Nuovo Reparto — Pareto MonteCarlo")

# =============================================================
# LOAD DATA
# =============================================================
fx=st.sidebar.file_uploader("Carica dataset XLSX",type=["xlsx"])
env=os.getenv("EXCEL_PATH","")

if env: df=pd.read_excel(env)
elif fx: df=pd.read_excel(fx)
else: st.stop()

df_rec,df_std,df_dims=prepare_dataframe(df.copy())
structures=sorted(df_dims.Struttura.unique())
dims=list(df_std.columns[4:])


# =============================================================
# PARAMETRI
# =============================================================
st.sidebar.header("Parametri")

sel_strutt=st.sidebar.multiselect("Reparti",structures,default=structures)
pool=df_dims[df_dims.Struttura.isin(sel_strutt)]
N=len(pool)

n_sel = st.sidebar.slider("N infermieri da spostare",1,N,8)
ITER  = st.sidebar.slider("Iterazioni MonteCarlo",300,20000,6000,200)

go=st.sidebar.button("Genera Pareto")
if not go: st.stop()

baseline = pool[dims].mean().mean()
IDs=list(pool.ID.unique())
solutions=[]

pr=st.progress(0)
for i in range(ITER):
    k=max(1,min(N,int(random.uniform(.7,1.3)*n_sel)))
    pick=set(random.sample(IDs,k))
    sel=pool[pool.ID.isin(pick)]
    rem=pool[~pool.ID.isin(pick)]
    gain=sel[dims].mean().mean()
    loss=max(0,baseline-rem[dims].mean().mean()) if len(rem)>0 else baseline
    solutions.append((gain,loss,pick))
    pr.progress(i/ITER)


# =============================================================
# PARETO FILTER
# =============================================================
def dominated(a,b):
    return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])
pareto=[s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]
dfp=pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])


# =============================================================
# TOP 3 SCENARI (stabili)
# =============================================================
loss0=[p for p in pareto if p[1]==0]
best_gain=max(pareto,key=lambda x:x[0])
best_bal = sorted(pareto,key=lambda x:abs(x[0]-baseline))[0]
list_final=[best_gain,best_bal]+loss0[:1]
list_final=list(dict.fromkeys(list_final))[:3]

lab=[]
for p in list_final:
    if p==best_gain: lab.append("Massimo Gain")
    elif p==best_bal: lab.append("Equilibrato")
    else: lab.append("Loss = 0 (ideale)")

# =============================================================
# SELECTOR — nessuno slider sugli scenari grandi
# =============================================================
st.subheader("Scenari Pareto selezionabili (TOP 3)")
idx=st.radio("Seleziona scenario",range(len(list_final)),format_func=lambda i:lab[i])

gain_final,loss_final,chosen=list_final[idx]
st.success(f"Scenario attivo → Gain={gain_final:.1f} | Loss={loss_final:.1f} | Team={len(chosen)}")


# =============================================================
# SCATTER BIG + MINIMAP
# =============================================================
st.subheader("📈 Pareto Frontier")

chart_big=(
    alt.Chart(dfp).mark_circle(size=200,stroke="black")
    .encode(x="Gain:Q",y="Loss:Q",tooltip=["Gain","Loss"])
)
st.altair_chart(chart_big,use_container_width=True)

st.caption("🔍 Minimappa rapida (zoom mentale)")

chart_small=(
    alt.Chart(dfp).mark_circle(size=60,strokeWidth=1,opacity=.5)
    .encode(x="Gain:Q",y="Loss:Q")
    .properties(height=160)
)
st.altair_chart(chart_small,use_container_width=True)


# =============================================================
# DPS — UNA SOTTO L'ALTRA
# =============================================================
st.header("🧩 DPS Pre/Post/Nuovo")

pre= pool[dims].mean()
post=pool[~pool.ID.isin(chosen)][dims].mean()
new =pool[pool.ID.isin(chosen)][dims].mean()

dfv=pd.DataFrame({"Dimensione":dims,"Pre":pre,"Post":post,"Nuovo":new})
L=dfv.melt("Dimensione",var_name="Scenario",value_name="Score")

bars=(
    alt.Chart(L)
    .mark_bar(stroke="black")
    .encode(
        y=alt.Y("Dimensione:N",sort=dims),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color="Scenario",
        xOffset="Scenario"
    )
    .properties(height=45*len(dims))   # ← finalmente UNA sotto l’altra
)
st.altair_chart(bars,use_container_width=True)


# =============================================================
# CLUSTER MIX
# =============================================================
st.header("🧬 Cluster Mix")

cluster=run_clustering(df_dims.copy(),dims)
df_dims["Cluster"]=cluster["labels"]

def mix(ids,name):
    return (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
        .rename("Perc").reset_index().assign(Source=name)

mixdf=pd.concat([
    mix(set(pool.ID),"Origine PRE"),
    mix(set(pool.ID)-chosen,"Origine POST"),
    mix(chosen,"Nuovo reparto")
])

mixplot=(
    alt.Chart(mixdf).mark_bar(stroke="black")
    .encode(
        x=alt.X("Perc:Q",stack="normalize"),
        y="Source:N",
        color="Cluster:N"
    ).properties(height=180)
)
st.altair_chart(mixplot,use_container_width=True)


# =============================================================
# TEAM
# =============================================================
st.header("👩‍⚕️ Infermieri selezionati")

T=df_dims[df_dims.ID.isin(chosen)].copy()
T["Media"]=T[dims].mean(axis=1).round(1)
st.dataframe(T.sort_values("Media",ascending=False),use_container_width=True)




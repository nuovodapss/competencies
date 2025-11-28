# =============================================================
# 7_🧪 Simulatore Nuovo Reparto — SCENARI COMPARATIVI
# Pareto MonteCarlo + Donor Selection + DPS & Cluster Full View
# =============================================================

import os,random
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


st.set_page_config(page_title="Nuovo Reparto — Pareto Smart",
                   page_icon="🧠",layout="wide")
st.title("🧬 Simulatore Nuovo Reparto — Analisi Scenari Comparativi")


# =============================================================
# CARICO DATI
# =============================================================
fx=st.sidebar.file_uploader("Carica Excel",type=["xlsx"])
env=os.getenv("EXCEL_PATH","")

if env: df=pd.read_excel(env)
elif fx: df=pd.read_excel(fx)
else: st.stop()

df_rec,df_std,df_dims=prepare_dataframe(df.copy())


# =============================================================
# SELEZIONE REPARTI DONOR (NOVITÀ)
# =============================================================
structures=sorted(df_dims.Struttura.unique())

with st.sidebar:
    st.header("📍 Selezione Reparti Donor")
    donor=st.multiselect("Reparti DONOR (da cui prendo personale)",
                         structures,
                         default=structures)
    dims=[
        "Collaborazione e comunicazione",
        "Etica, Equità e Advocacy",
        "Evidence Based Practice (EBP)",
        "Leadership e cultura assistenziale",
        "Educazione",
        "Presa in carico e pianificazione dell'assistenza",
        "Sicurezza e qualità delle cure",
        "Sviluppo professionale",
    ]
    n_sel=st.slider("N infermieri da trasferire",1,30,8)
    ITER=st.slider("MonteCarlo Iterazioni",500,20000,6000,500)

go=st.sidebar.button("🚀 Calcola Pareto")

if not go: st.stop()


# =============================================================
# POOL DONOR
# =============================================================
pool=df_dims[df_dims.Struttura.isin(donor)]
IDs=list(pool.ID.unique())
baseline=pool[dims].mean().mean()


# =============================================================
# MONTE CARLO SCENARIO SEARCH
# =============================================================
solutions=[]
p=st.progress(0)

for i in range(ITER):
    k=int(random.uniform(.7,1.3)*n_sel)
    k=max(1,min(k,len(IDs)))
    sub=set(random.sample(IDs,k))
    sel=pool[pool.ID.isin(sub)]
    rem=pool[~pool.ID.isin(sub)]
    gain=sel[dims].mean().mean()
    loss=max(0, baseline-rem[dims].mean().mean())
    solutions.append((gain,loss,sub))
    p.progress(i/ITER)


# =============================================================
# PARETO FILTER
# =============================================================
def dominated(a,b):
    return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])

pareto=[s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]
dfp=pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])


# -------- TOP3 SCENARI --------
gain_best=max(pareto,key=lambda s:s[0])
bal_best=sorted(pareto,key=lambda s:abs(s[0]-baseline))[0]
loss0=[p for p in pareto if p[1]==0][:1]

SC=[gain_best,bal_best]+loss0
SC=list(dict.fromkeys((tuple([g,l,frozenset(ids)]) for g,l,ids in SC)))[:3]  # dedupe + freeze
SC=[(g,l,set(ids)) for g,l,ids in SC]


# =============================================================
# MOSTRO SCENARI COMPARATIVI
# =============================================================
st.header("📊 📊 📊 SCENARI A CONFRONTO")

df_show=pd.DataFrame([{"Scenario":i+1,"Gain":g,"Loss":l,"Team":len(ids)}
                      for i,(g,l,ids) in enumerate(SC)])

st.dataframe(df_show,use_container_width=True)


# =============================================================
# DPS STYLE FRUTTA (UNA RIGA PER DIMENSIONE)
# =============================================================
st.subheader("Confronto Pre/Post/Nuovo Reparto")

for idx,(gain,loss,sel_ids) in enumerate(SC, start=1):

    st.write(f"### 🔷 Scenario {idx}")

    sel=pool[pool.ID.isin(sel_ids)]
    rem=pool[~pool.ID.isin(sel_ids)]

    pre = pool[dims].mean()
    post= rem [dims].mean()
    new = sel [dims].mean()

    dfv=pd.DataFrame({"Dim":dims,"Pre":pre,"Post":post,"Nuovo":new})
    long=dfv.melt("Dim",var_name="Scenario",value_name="Score")

    chart=(
        alt.Chart(long)
        .mark_bar(stroke="black")
        .encode(
            y=alt.Y("Dim:N",sort=dims),
            x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
            color=alt.Color("Scenario", scale=alt.Scale(
                                            domain=["Pre","Post","Nuovo"],
                                            range=["#b22222","#ff7f7f","#3b77ff"]
                                            ))
        )
        .properties(height=40*len(dims))
    )

    st.altair_chart(chart,use_container_width=True)
    st.write("---")


# =============================================================
# CLUSTER MIX PER OGNI REPARTO DONOR
# =============================================================
st.header("🧬 Cluster Mix per Reparto Donatore")

cl=run_clustering(df_dims.copy(),dims)
df_dims["Cluster"]=cl["labels"]

for idx,(gain,loss,ids_sel) in enumerate(SC,start=1):
    st.subheader(f"🔹 Scenario {idx}")
    sel=set(ids_sel)

    for rep in donor:
        base = df_dims[df_dims.Struttura==rep]
        P = base[base.ID.isin(sel)]
        R = base[~base.ID.isin(sel)]

        dfc=pd.concat([
            P.Cluster.value_counts(normalize=True).rename("Nuovo").to_frame(),
            R.Cluster.value_counts(normalize=True).rename("Post"),
            base.Cluster.value_counts(normalize=True).rename("Pre")
        ],axis=1).fillna(0)*100

        st.write(f"**Reparto {rep}**")
        st.bar_chart(dfc,use_container_width=True)
        st.write(" ")


# =============================================================
# TEAM LIST
# =============================================================
st.header("👩‍⚕️ Squadre Selezionate")

for idx,(gain,loss,ids_sel) in enumerate(SC,start=1):
    st.write(f"### Scenario {idx}")
    subset=df_dims[df_dims.ID.isin(ids_sel)].copy()
    subset["Media"]=subset[dims].mean(axis=1)
    st.dataframe(subset.sort_values("Media",ascending=False),use_container_width=True)
    st.write("---")







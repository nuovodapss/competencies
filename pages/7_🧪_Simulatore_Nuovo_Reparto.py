# =====================================================================
# 7_🧪 NUOVO REPARTO — Simulatore Pareto Clinico
# =====================================================================

import os, random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


# =====================================================================#
# SETUP
# =====================================================================#
st.set_page_config(page_title="Simulatore Nuovo Reparto", page_icon="🧪", layout="wide")
st.title("🧪 Simulatore Nuovo Reparto — Pianificazione Competenziale")


# =====================================================================#
# LOAD DATASET
# =====================================================================#
file = st.sidebar.file_uploader("Carica dataset competenze", type=["xlsx"])
env = os.getenv("EXCEL_PATH","")

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.warning("⬅ Carica Excel o definisci EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())


# =====================================================================#
# DPS - FIXED
# =====================================================================#
DPS = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale"
]


# =====================================================================#
# PARAMETRI SIMULAZIONE PARETO
# =====================================================================#
st.sidebar.markdown("### ⚙ Parametri")
structures = sorted(df_dims.Struttura.dropna().unique())
donor = st.sidebar.multiselect("Reparti donor", structures, default=structures)

pool = df_dims[df_dims.Struttura.isin(donor)]
IDs = list(pool.ID.unique())

n_sel = st.sidebar.slider("N infermieri nel nuovo reparto", 2, min(25,len(IDs)), 8)
ITER  = st.sidebar.slider("MonteCarlo iterazioni", 1000,20000,6000)

if not st.sidebar.button("🚀 Genera scenari"):
    st.stop()


# =====================================================================#
# CLUSTER MODELLING
# =====================================================================#
cluster = run_clustering(df_dims.copy(), DPS)
df_dims["Cluster"] = cluster["labels"]
pool = df_dims[df_dims.Struttura.isin(donor)]


# =====================================================================#
# MONTE-CARLO SEARCH + PARETO
# =====================================================================#
baseline = pool[DPS].mean().mean()
solutions=[]
progress=st.progress(0)

for i in range(ITER):
    sub=set(random.sample(IDs, n_sel))
    sel=pool[pool.ID.isin(sub)]
    rem=pool[~pool.ID.isin(sub)]
    gain = sel[DPS].mean().mean()
    loss = max(0,baseline-rem[DPS].mean().mean())
    solutions.append((gain,loss,sub))
    progress.progress((i+1)/ITER)


def dominated(a,b):
    return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])

pareto=[s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]

top = sorted(pareto,key=lambda x:(-x[0],x[1]))[:3]  # pick best 3 clean


# =====================================================================#
# 1) TESTO SCENARI SINTETICO
# =====================================================================#
st.subheader("📌 Scenari identificati")

for i,(g,l,ids) in enumerate(top,1):
    st.write(f"**Scenario {i} → Gain:{g:.1f} | Loss:{l:.1f} | Team:{len(ids)}**")


# =====================================================================#
# 2) PARETO FRONTIER
# =====================================================================#
st.subheader("📈 Pareto Frontier")

dfp=pd.DataFrame([{"Gain":g,"Loss":l} for g,l,_ in pareto])
dfh=pd.DataFrame([{"Gain":g,"Loss":l} for g,l,_ in top])

chart=(
    alt.Chart(dfp).mark_circle(size=30,opacity=.3).encode(x="Gain",y="Loss") +
    alt.Chart(dfh).mark_circle(size=200,stroke="black").encode(x="Gain",y="Loss")
)
st.altair_chart(chart,use_container_width=True)



# =====================================================================#
# 3) ANALISI SCENARIO — UNO per volta
# =====================================================================#
for i,(gain,loss,ids) in enumerate(top,1):

    st.markdown("---")
    st.markdown(f"## 🔥 SCENARIO {i} — Nuovo Reparto")

    sel = pool[pool.ID.isin(ids)]
    new = sel[DPS].mean()


    # =================================================================#
    # A) PROFILO NUOVO REPARTO — GRAFICO DPS (SOLO NUOVO REPARTO)
    # =================================================================#
    st.markdown("### 🟦 Profilo DPS del Nuovo Reparto")

    df_new=pd.DataFrame({"DPS":DPS,"Valore":new}).set_index("DPS")
    st.dataframe(df_new.style.background_gradient(cmap="RdYlGn"),use_container_width=True)

    chart_new=(
        alt.Chart(df_new.reset_index())
        .mark_bar(stroke="black",strokeWidth=1)
        .encode(
            y=alt.Y("DPS:N",sort=DPS),
            x=alt.X("Valore:Q",scale=alt.Scale(domain=[0,100])),
            color=alt.Color("Valore:Q",scale=alt.Scale(scheme="redyellowgreen")),
            tooltip=["DPS","Valore"]
        ).properties(height=45*len(DPS))
    )
    st.altair_chart(chart_new,use_container_width=True)



    # =================================================================#
    # B) CLUSTER TEAM
    # =================================================================#
    st.markdown("### 🧬 Composizione Cluster Nuovo Reparto")

    pie=sel["Cluster"].value_counts(normalize=True).reset_index()
    pie.columns=["Cluster","Perc"]

    st.altair_chart(
        alt.Chart(pie).mark_arc(stroke="black")
            .encode(theta="Perc:Q",color="Cluster:N",tooltip=["Cluster","Perc"])
            .properties(width=320,height=320),
        use_container_width=True
    )


    # =================================================================#
    # C) LISTA INFERMIERI SELEZIONATI
    # =================================================================#
    st.markdown("### 👥 Team assegnato")

    df_team = sel[["ID","Nome","Cognome","Struttura","Cluster"]+DPS].copy()
    df_team["Media DPS"] = df_team[DPS].mean(axis=1)

    st.dataframe(df_team.sort_values("Media DPS",ascending=False),use_container_width=True)



    # =================================================================#
    # D) IMPATTO SU REPARTI DONOR (LOSS)
    # =================================================================#
    st.markdown("### 📉 Impatto sui reparti donor")

    rows=[]
    for rep in donor:
        base=pool[pool.Struttura==rep][DPS].mean()
        post=pool[(pool.Struttura==rep)&(~pool.ID.isin(ids))][DPS].mean()
        rows.append([rep]+list((base-post).values))

    df_loss=pd.DataFrame(rows,columns=["Reparto"]+DPS).set_index("Reparto")
    st.dataframe(df_loss.style.background_gradient(cmap="Reds"),use_container_width=True)




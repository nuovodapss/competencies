# =====================================================================
# 7_🧪 Simulatore Nuovo Reparto — PARETO + MONTE-CARLO Edition 🔥
# =====================================================================
# Multi-objective optimal planning
#
#  → Nessun singolo Score
#  → Ottimizzazione evolutiva tramite Monte-Carlo random exploration
#  → Output = FRONTE DI PARETO (Gain alto, Loss bassa)
#  → Scelta interattiva dello scenario ottimale
# =====================================================================

import os, random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering

# ===============================================================
# CONFIG UI
# ===============================================================
st.set_page_config(page_title="🧠 Nuovo Reparto — Pareto Planner", page_icon="🧪", layout="wide")
st.title("🧠 Simulatore Apertura Nuovo Reparto — Fronte di Pareto / Monte-Carlo")

st.markdown("""
### 🔥 Multi-Objective Optimization  
Il sistema genera migliaia di scenari possibili e seleziona quelli **non dominati**
→ quelli cioè in cui **non esiste alternativa migliore contemporaneamente in Gain e Loss**.

📌 *Tu scegli quale scenario adottare.*
""")

# ===============================================================
# Costanti Dimensioni
# ===============================================================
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

BAR_BORDER = {"stroke": "black","strokeWidth":1}

# ===============================================================
# Upload Data
# ===============================================================
with st.sidebar:
    st.header("📁 Sorgente dati")
    file = st.file_uploader("Carica Excel",type=["xlsx"])
    env = os.getenv("EXCEL_PATH","").strip()

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.warning("Carica Excel o imposta EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())
structures = sorted(df_dims.Struttura.dropna().unique())

# ===============================================================
# PARAMETRI SIMULAZIONE
# ===============================================================
with st.sidebar:
    st.header("⚙ Parametri Simulazione")

    strutture_sel = st.multiselect("Reparti origine",structures,default=structures)
    dims_sel = st.multiselect("Dimensioni DPS",DIMENSIONS_ORDER,default=DIMENSIONS_ORDER)

    pool = df_dims[df_dims.Struttura.isin(strutture_sel)]
    N = len(pool)

    n_select = st.slider("Numero infermieri da spostare",1,max(1,N),5)
    ITER = st.slider("Iterazioni Monte-Carlo",200,25000,7000,500)

    btn = st.button("🚀 Avvia Simulazione PARETO")

if not btn:
    st.stop()

st.info(f"🔄 Sto esplorando {ITER:,} scenari...")

baseline_global = pool[dims_sel].mean().mean()
IDs = list(pool.ID.unique())
solutions=[]


# ===============================================================
# 🔥 MONTE-CARLO RANDOM SEARCH
# ===============================================================
progress = st.progress(0)

for i in range(ITER):

    # dimensione variabile (solo per esplorazione)
    k = int(random.uniform(0.7,1.3)*n_select)
    k = max(1,min(k,N))

    subset = set(random.sample(IDs,k))
    
    sel = pool[pool.ID.isin(subset)]
    rem = pool[~pool.ID.isin(subset)]

    gain = sel[dims_sel].mean().mean()
    loss = max(0,baseline_global-rem[dims_sel].mean().mean()) if len(rem)>0 else baseline_global

    solutions.append((gain,loss,subset))

    progress.progress(i/ITER)

progress.progress(1.0)
st.success("🎲 Monte-Carlo concluso!")


# ===============================================================
# 🔥 PARETO FILTER
# ===============================================================
def dominated(a,b):
    """b domina a se:
       Gain b >= Gain a E Loss b <= Loss a
       con almeno un miglioramento netto"""
    return (b[0]>=a[0] and b[1]<=a[1]) and (b[0]>a[0] or b[1]<a[1])


pareto=[]
for s in solutions:
    if not any(dominated(s,p) for p in solutions if p!=s):
        pareto.append(s)

df_pareto=pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])


# ===============================================================
# 🔥 Scatter Gain vs Loss
# ===============================================================
st.subheader(f"📈 Fronte di Pareto — {len(df_pareto)} scenari ottimali")

chart = (
    alt.Chart(df_pareto)
    .mark_circle(size=180,stroke="black",strokeWidth=1)
    .encode(
        x=alt.X("Gain:Q",scale=alt.Scale(domain=[0,100])),
        y=alt.Y("Loss:Q",scale=alt.Scale(domain=[0,100])),
        tooltip=["Gain","Loss","IDs"],
        color=alt.value("#009F6B")
    )
)
st.altair_chart(chart,use_container_width=True)

# ===============================================================
# 📌 Scelta scenario
# ===============================================================
sel_id = st.selectbox("Scegli scenario Pareto",range(len(df_pareto)))
gain_final, loss_final, chosen = pareto[sel_id]

st.success(f"Scenario caricato → Gain={gain_final:.1f} | Loss={loss_final:.1f}")


# ===============================================================
# 1) KPI
# ===============================================================
st.markdown("### 📊 KPI Scenario Selezionato")

c1,c2,c3 = st.columns(3)
c1.metric("Gain nuovo reparto",f"{gain_final:.1f}")
c2.metric("Loss reparti origine",f"{loss_final:.1f}")
c3.metric("Dimensione team",len(chosen))


# ===============================================================
# 2) IMPATTO PER REPARTO — BARRE AFFIANCATE
# ===============================================================
st.markdown("### 🏥 Impatto Reparti (Pre → Post)")

pre = pool.groupby("Struttura")[dims_sel].mean().mean(axis=1)
post = pool[~pool.ID.isin(chosen)].groupby("Struttura")[dims_sel].mean().mean(axis=1)

df_imp = pd.DataFrame({"Reparto":pre.index,"Pre":pre.values,"Post":post.values})
long=df_imp.melt("Reparto",var_name="Scenario",value_name="Score")

chart1 = (
    alt.Chart(long)
    .mark_bar(**BAR_BORDER)
    .encode(
        y=alt.Y("Reparto:N",sort=df_imp.Reparto.tolist()),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color="Scenario:N",
        xOffset="Scenario:N"
    ).properties(height=420)
)

st.altair_chart(chart1,use_container_width=True)


# ===============================================================
# 3) DPS COMPARISON — SIDE BY SIDE
# ===============================================================
st.markdown("### 🧩 Confronto Dimensioni DPS")

pre_d=pool[dims_sel].mean()
post_d=pool[~pool.ID.isin(chosen)][dims_sel].mean()
new_d=pool[pool.ID.isin(chosen)][dims_sel].mean()

df_dps=pd.DataFrame({"Dimensione":dims_sel,"Pre":pre_d,"Post":post_d,"Nuovo":new_d})
long_d=df_dps.melt("Dimensione",var_name="Scenario",value_name="Score")

chart2=(
    alt.Chart(long_d)
    .mark_bar(**BAR_BORDER)
    .encode(
        y=alt.Y("Dimensione:N",sort=dims_sel),
        x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
        color="Scenario:N",
        xOffset="Scenario:N",
        tooltip=["Dimensione","Scenario","Score"]
    ).properties(height=450)
)
st.altair_chart(chart2,use_container_width=True)


# ===============================================================
# 4) CLUSTER MIX
# ===============================================================
st.markdown("### 🧬 Cluster Mix")

cl = run_clustering(df_dims.copy(),DIMENSIONS_ORDER)
df_dims["Cluster"]=cl["labels"]

def mix(ids,label):
    return (df_dims[df_dims.ID.isin(ids)].Cluster.value_counts(normalize=True)*100)\
           .rename("Perc").reset_index().rename(columns={"index":"Cluster"})\
           .assign(Scenario=label)

mix_df=pd.concat([
    mix(set(pool.ID),"Origine Pre"),
    mix(set(pool.ID)-chosen,"Origine Post"),
    mix(chosen,"Nuovo Reparto")
])

chart3=(
    alt.Chart(mix_df)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        x=alt.X("Perc:Q",stack="normalize"),
        y="Scenario:N",
        color="Cluster:N"
    ).properties(height=200)
)
st.altair_chart(chart3,use_container_width=True)


# ===============================================================
# 5) ELENCO PERSONALE SELEZIONATO
# ===============================================================
st.markdown("### 👩‍⚕️👨‍⚕️ Team Assegnato")

out=df_dims[df_dims.ID.isin(chosen)].copy()
out["Media DPS"]=out[dims_sel].mean(axis=1).round(1)

st.dataframe(out[["ID","Nome","Cognome","Struttura","Media DPS"]+dims_sel]
             .sort_values("Media DPS",ascending=False),
             use_container_width=True)



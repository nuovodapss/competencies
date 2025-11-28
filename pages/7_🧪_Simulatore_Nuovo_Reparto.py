# =====================================================================
# 7_🧪 NUOVO REPARTO — Pareto + Donor Analyzer + DPS View Unificata
# =====================================================================

import os, random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


# =====================================================================
# PAGE CONFIG
# =====================================================================
st.set_page_config(
    page_title="Simulatore Nuovo Reparto",
    page_icon="🧪",
    layout="wide"
)

st.title("🧪 Simulatore Nuovo Reparto — Pareto & Competence Shift")


# =====================================================================
# LOAD DATA
# =====================================================================
file = st.sidebar.file_uploader("Carica dataset competenze", type=["xlsx"])
env = os.getenv("EXCEL_PATH", "")

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.warning("⬅ Carica un file Dataset.xlsx oppure imposta EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())


# =====================================================================
# DPS
# =====================================================================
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


# =====================================================================
# PARAMETRI SIMULAZIONE
# =====================================================================
st.sidebar.markdown("### ⚙ Parametri simulazione")
structures = sorted(df_dims.Struttura.dropna().unique())

donor = st.sidebar.multiselect("Reparti donor disponibili", structures, default=structures)
pool = df_dims[df_dims.Struttura.isin(donor)]

IDs = list(pool.ID.unique())
n_sel = st.sidebar.slider("N infermieri da trasferire", 2, min(25, len(IDs)), 8)
ITER = st.sidebar.slider("Iterazioni Pareto MonteCarlo", 1000, 20000, 5000)

if not st.sidebar.button("🚀 Avvia simulazione"):
    st.stop()


# =====================================================================
# CLUSTER
# =====================================================================
cluster = run_clustering(df_dims.copy(), DPS)
df_dims["Cluster"] = cluster["labels"]
pool = df_dims[df_dims.Struttura.isin(donor)]


# =====================================================================
# MONTECARLO PARETO
# =====================================================================
baseline = pool[DPS].mean().mean()
solutions = []
prog = st.progress(0)

for i in range(ITER):
    k = random.randint(max(2, n_sel-2), min(n_sel+2,len(IDs)))
    sub = set(random.sample(IDs, k))

    sel = pool[pool.ID.isin(sub)]
    rem = pool[~pool.ID.isin(sub)]

    gain = sel[DPS].mean().mean()
    loss = max(0, baseline - rem[DPS].mean().mean())

    solutions.append((gain, loss, sub))
    prog.progress((i+1)/ITER)


def dominated(a, b):
    return b[0] >= a[0] and b[1] <= a[1] and (b[0] > a[0] or b[1] < a[1])


pareto = [s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]


# pick top 3
best_gain = max(pareto,key=lambda x:x[0])
balanced  = sorted(pareto,key=lambda x:abs(x[0]-baseline))[0]
zero_loss = [p for p in pareto if p[1]==0][:1]

TOP = []
for sol in [best_gain,balanced]+zero_loss:
    if sol not in TOP:
        TOP.append(sol)
TOP = TOP[:3]


# =====================================================================
# PARETO PLOT
# =====================================================================
st.subheader("📈 Pareto Frontier — miglior bilanciamento Gain/Loss")

df_plot = pd.DataFrame([{"Gain":g,"Loss":l} for g,l,_ in pareto])
df_high = pd.DataFrame([{"Gain":g,"Loss":l} for g,l,_ in TOP])

chart = (
    alt.Chart(df_plot).mark_circle(size=40,opacity=0.25).encode(x="Gain",y="Loss")
    + alt.Chart(df_high).mark_circle(size=200,stroke="black").encode(x="Gain",y="Loss")
)

st.altair_chart(chart, use_container_width=True)


# =====================================================================
# ANALISI SCENARIO
# =====================================================================
for idx, (gain,loss,ids) in enumerate(TOP,1):

    st.markdown("---")
    st.markdown(f"## 🔥 Scenario {idx} — Gain:{gain:.1f} | Loss:{loss:.1f} | Team:{len(ids)}")

    sel = pool[pool.ID.isin(ids)]
    rem = pool[~pool.ID.isin(ids)]

    pre  = pool[DPS].mean()
    post = rem[DPS].mean()
    new  = sel[DPS].mean()


    # ===================== NEW WARD DPS TABLE ===========================
    st.markdown("### 🏥 Competenze nuovo reparto — Heatmap DPS (0-100)")
    df_new = pd.DataFrame({"DPS":DPS,"Pre":pre,"Post":post,"Nuovo":new}).set_index("DPS")
    st.dataframe(df_new.style.background_gradient(cmap="RdYlGn"), use_container_width=True)


    # ===================== DPS VISUAL UNICA — PRE vs POST (TUTTO IN UNO) ============
    st.markdown("### 🟦 Confronto PRE / POST — Tutte le DPS insieme (barra doppia per riga)")

    df_rep_plot = pd.DataFrame({
        "DPS": np.repeat(DPS,2),
        "Stato": ["Pre","Post"] * len(DPS),
        "Valore": list(pre.values) + list(post.values)
    })

    chart_all = (
        alt.Chart(df_rep_plot)
        .mark_bar(stroke="black",strokeWidth=1)
        .encode(
            y=alt.Y("DPS:N", sort=DPS),
            x=alt.X("Valore:Q", scale=alt.Scale(domain=[0,100])),
            color=alt.Color("Valore:Q", scale=alt.Scale(scheme="redyellowgreen")),
            column=alt.Column("Stato:N"),
            tooltip=["DPS","Stato","Valore"]
        )
        .properties(height=40*len(DPS),width=350)
    )
    st.altair_chart(chart_all, use_container_width=True)


    # ===================== CLUSTER PIE ===========================
    st.markdown("### 🧬 Cluster Team")
    pie = sel["Cluster"].value_counts(normalize=True).reset_index()
    pie.columns=["Cluster","Perc"]

    if len(pie) > 0:
        st.altair_chart(
            alt.Chart(pie).mark_arc(stroke="black")
                .encode(theta="Perc:Q",color="Cluster:N",tooltip=["Cluster","Perc"])
                .properties(width=260,height=260),
            use_container_width=True
        )
    else:
        st.info("Nessun cluster selezionato.")


    # ===================== REPARTI DONOR — LOSS DPS ===========================
    st.markdown("### 📉 Perdita per reparto donor — DPS (0-100)")

    donor_loss=[]
    for rep in donor:
        base = pool[pool.Struttura==rep][DPS].mean()
        postR= pool[(pool.Struttura==rep)&(~pool.ID.isin(ids))][DPS].mean()
        donor_loss.append([rep]+list((base-postR).values))

    df_loss = pd.DataFrame(donor_loss, columns=["Reparto"]+DPS).set_index("Reparto")
    st.dataframe(df_loss.style.background_gradient(cmap="Reds"), use_container_width=True)




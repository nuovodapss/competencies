# =====================================================================
# 7_🧪 NUOVO REPARTO — PARETO + ANALISI DONOR COMPLETA
# =====================================================================

import os, random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering



# ==============================================================
# CONFIG
# ==============================================================
st.set_page_config(
    page_title="Nuovo Reparto — Pareto & Donor Analysis",
    page_icon="🧬",
    layout="wide"
)
st.title("🧪 Pianificazione Nuovo Reparto — Simulatore Pareto Clinico")



# ==============================================================
# CARICAMENTO DATI
# ==============================================================
file = st.sidebar.file_uploader("Carica Dataset.xlsx", type=["xlsx"])
env  = os.getenv("EXCEL_PATH","")

if env:
    df = pd.read_excel(env)
elif file:
    df = pd.read_excel(file)
else:
    st.warning("⬅ Carica Excel o imposta EXCEL_PATH")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())



# ==============================================================
# DPS — DEFAULT & OPZIONE SCELTA MANUALE
# ==============================================================
DEFAULT_DPS = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale"
]

st.sidebar.subheader("📌 Dimensioni DPS da considerare")
if st.sidebar.checkbox("Seleziona DPS manualmente", False):
    DPS = st.sidebar.multiselect("Scegli DPS:", DEFAULT_DPS, default=DEFAULT_DPS)
else:
    DPS = DEFAULT_DPS



# ==============================================================
# PARAMETRI SIMULAZIONE
# ==============================================================
st.sidebar.header("⚙ Parametri Simulazione Pareto")

structures = sorted(df_dims.Struttura.dropna().unique())
donor = st.sidebar.multiselect("Reparti DONOR", structures, default=structures)

pool = df_dims[df_dims.Struttura.isin(donor)]
IDs  = list(pool.ID.unique())

n_sel = st.sidebar.slider("N infermieri da trasferire",1,len(IDs),8)
ITER  = st.sidebar.slider("MonteCarlo iterazioni",1000,20000,6000,500)

go = st.sidebar.button("🚀 Avvia Pareto")

if not go:
    st.stop()



# ==============================================================
# CLUSTERIZZO POPOLAZIONE (Serve dopo)
# ==============================================================
cluster = run_clustering(df_dims.copy(), DPS)
df_dims["Cluster"] = cluster["labels"]
pool = df_dims[df_dims.Struttura.isin(donor)]   # re-sync con cluster



# ==============================================================
# MONTECARLO + PARETO
# ==============================================================
baseline = pool[DPS].mean().mean()
solutions=[]
prog=st.progress(0.0)

for i in range(ITER):
    k=max(1,int(random.uniform(.7,1.3)*n_sel))
    sub=set(random.sample(IDs,k))
    sel=pool[pool.ID.isin(sub)]
    rem=pool[~pool.ID.isin(sub)]

    gain=sel[DPS].mean().mean()
    loss=max(0,baseline-rem[DPS].mean().mean())

    solutions.append((gain,loss,sub))
    prog.progress((i+1)/ITER)


def dominated(a,b):
    return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])

pareto=[s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]



# ==============================================================
# SELEZIONE TOP SCENARI — 1) MAX GAIN 2) EQUILIBRATO 3) LOSS ZERO
# ==============================================================
gain_best = max(pareto,key=lambda s:s[0])
bal_best  = sorted(pareto,key=lambda s:abs(s[0]-baseline))[0]
loss_zero = [p for p in pareto if p[1]==0][:1]

# dedup → freeze set for hash → keep 3 max
unique = []
for sol in [gain_best,bal_best]+loss_zero:
    tup=(round(sol[0],4),round(sol[1],4),frozenset(sol[2]))
    if tup not in unique: unique.append(tup)
TOP=[(g,l,set(ids)) for (g,l,ids) in unique[:3]]



# ==============================================================
# 🔥 SCATTER PARETO
# ==============================================================
st.header("📈 Pareto Frontier — Migliori configurazioni trovate")

dfp=pd.DataFrame([{"Gain":g,"Loss":l} for g,l,_ in TOP])

scatter=(
    alt.Chart(pd.DataFrame([{"Gain":g,"Loss":l} for g,l,_ in solutions]))
    .mark_circle(size=60,opacity=.25)
    .encode(x="Gain",y="Loss")
    + alt.Chart(dfp).mark_circle(size=200,stroke="black").encode(x="Gain",y="Loss")
)
st.altair_chart(scatter,use_container_width=True)



# ==============================================================
# 🔥 TAB TOP SCENARI
# ==============================================================
st.subheader("📊 Scenari Pareto selezionati")

tbl=pd.DataFrame([
    {"Scenario":i+1,"Gain":round(g,2),"Loss":round(l,2),"Team":len(ids)}
    for i,(g,l,ids) in enumerate(TOP)
])
st.dataframe(tbl,use_container_width=True)



# ==============================================================
# FUNZIONI UTILI
# ==============================================================

def heat(val):   # R->G 0→100
    g=int(val*2.55)
    r=255-g
    return f"background-color: rgb({r},{g},0); color:white; font-weight:bold;"


def plot_single_dps(dps,pre,post):
    df=pd.DataFrame({"Stato":["Pre","Post"],"Valore":[pre,post]})
    return (
        alt.Chart(df)
        .mark_bar(stroke="black",strokeWidth=1)
        .encode(
            x=alt.X("Valore:Q",scale=alt.Scale(domain=[0,100])),
            y=alt.Y("Stato:N"),
            color=alt.Color("Valore:Q",scale=alt.Scale(scheme="redyellowgreen")),
            tooltip=["Stato","Valore"]
        )
        .properties(height=55,width=550,title=dps)
    )



# ==============================================================
# 🔥 LOOP SCENARI — NUOVO REPARTO + ANALISI DONOR
# ==============================================================
for i,(gain,loss,team_ids) in enumerate(TOP,1):

    st.markdown("---")
    st.markdown(f"## 🔥 Scenario {i} — Gain:{gain:.1f} | Loss:{loss:.1f} | Team:{len(team_ids)}")

    sel = pool[pool.ID.isin(team_ids)]
    rem = pool[~pool.ID.isin(team_ids)]

    pre = pool[DPS].mean()
    post= rem[DPS].mean()
    new = sel[DPS].mean()



    # ==========================================================
    # 🧩 NUOVO REPARTO — DPS Heatmap
    # ==========================================================
    col1,col2 = st.columns([2,1])

    with col1:
        st.subheader("📊 Competenze Nuovo Reparto (Pre/Post/Nuovo)")
        df_dps=pd.DataFrame({"DPS":DPS,"Pre":pre,"Post":post,"Nuovo":new}).set_index("DPS")
        st.dataframe(df_dps.style.background_gradient(cmap="RdYlGn"),use_container_width=True)

    with col2:
        st.subheader("🧬 Cluster Team")
        pie=sel["Cluster"].value_counts(normalize=True).reset_index()
        pie.columns=["Cluster","Perc"]
        if len(pie)>0:
            st.altair_chart(
                alt.Chart(pie).mark_arc(stroke="black")
                .encode(theta="Perc:Q",color="Cluster:N",tooltip=["Cluster","Perc"])
                .properties(width=260,height=260),
                use_container_width=True
            )
        else:
            st.info("Team vuoto → nessun cluster")



    # ==========================================================
    # 🔍 ANALISI PER REPARTO DONOR
    # ==========================================================
    st.subheader("🏥 Analisi per singolo reparto donor")

    rep_selected=st.selectbox("Seleziona reparto donor",sorted(donor),key=f"rep_{i}")
    rep_data=pool[pool.Struttura==rep_selected]
    rep_pre  = rep_data[DPS].mean()
    rep_post = rep_data[~rep_data.ID.isin(team_ids)][DPS].mean()

 st.markdown(f"## 🟦 DPS reparto {rep_selected} — Pre/Post comparate (vista unica)")

df_rep_plot = pd.DataFrame({
    "DPS": np.repeat(DPS,2),
    "Stato": ["Pre","Post"] * len(DPS),
    "Valore": list(rep_pre.values) + list(rep_post.values)
})

chart_all = (
    alt.Chart(df_rep_plot)
    .mark_bar(stroke="black",strokeWidth=1)
    .encode(
        y=alt.Y("DPS:N", sort=DPS),
        x=alt.X("Valore:Q", scale=alt.Scale(domain=[0,100])),
        color=alt.Color("Valore:Q", scale=alt.Scale(scheme="redyellowgreen")),
        column=alt.Column("Stato:N", spacing=10, header=alt.Header(title="")),
        tooltip=["DPS","Stato","Valore"]
    )
    .properties(height=40 * len(DPS), width=350)
)

st.altair_chart(chart_all, use_container_width=True)



    # ==========================================================
    # COCKPIT LOSS DPS PER TUTTI I DONOR
    # ==========================================================
    st.subheader("📉 Loss DPS globale per tutti i reparti donor (scenario corrente)")

    rows=[]
    for rep in sorted(donor):
        base=pool[pool.Struttura==rep][DPS].mean()
        postR=pool[(pool.Struttura==rep)&(~pool.ID.isin(team_ids))][DPS].mean()
        rows.append([rep]+list((base-postR).values))

    df_loss=pd.DataFrame(rows,columns=["Reparto"]+DPS).set_index("Reparto")
    st.dataframe(df_loss.style.background_gradient(cmap="Reds"),use_container_width=True)



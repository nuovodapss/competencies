# =====================================================================
# 7_🧪 NUOVO REPARTO — Pareto UX V6
# DPS SELECTABLE + BARS/HEATMAP + PIE CHART FIXED
# =====================================================================

import os, random
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.model_cluster import run_clustering


# --------------------------------------------------------------
# CONFIG
# --------------------------------------------------------------
st.set_page_config(page_title="Nuovo Reparto — Pareto UX", page_icon="🧠", layout="wide")
st.title("🧬 Simulatore Nuovo Reparto — Pareto a Scenari Multipli")

# --------------------------------------------------------------
# LOAD DATA
# --------------------------------------------------------------
file = st.sidebar.file_uploader("Carica Excel competenze", type=["xlsx"])
env  = os.getenv("EXCEL_PATH","")

if env: df=pd.read_excel(env)
elif file: df=pd.read_excel(file)
else: st.stop()

df_rec, df_std, df_dims = prepare_dataframe(df.copy())


# --------------------------------------------------------------
# SELEZIONI DPS (NOVITÀ)
# --------------------------------------------------------------
st.sidebar.subheader("📌 Selezione Competenze DPS")

default_DPS = [
 "Collaborazione e comunicazione",
 "Etica, Equità e Advocacy",
 "Evidence Based Practice (EBP)",
 "Leadership e cultura assistenziale",
 "Educazione",
 "Presa in carico e pianificazione dell'assistenza",
 "Sicurezza e qualità delle cure",
 "Sviluppo professionale"
]

enable_select = st.sidebar.checkbox("Seleziona DPS manualmente",False)

if enable_select:
    DPS = st.sidebar.multiselect("Scegli Dimensioni DPS:", default_DPS, default=default_DPS)
else:
    DPS = default_DPS


# --------------------------------------------------------------
# PARAMETRI MONTECARLO
# --------------------------------------------------------------
st.sidebar.header("⚙ Parametri Simulazione")

structures = sorted(df_dims.Struttura.unique())
donor = st.sidebar.multiselect("Reparti DONOR", structures, default=structures)

pool = df_dims[df_dims.Struttura.isin(donor)]
IDs  = list(pool.ID.unique())

n_sel = st.sidebar.slider("N infermieri da trasferire",1,len(IDs),8)
ITER  = st.sidebar.slider("Iterazioni MonteCarlo",500,20000,6000,500)

go=st.sidebar.button("🚀 Avvia Pareto")
if not go: st.stop()

# --------------------------------------------------------------
# MONTECARLO & PARETO
# --------------------------------------------------------------
baseline = pool[DPS].mean().mean()
solutions=[]
progress=st.progress(0)

for i in range(ITER):
    k=max(1,int(random.uniform(.7,1.3)*n_sel))
    sub=set(random.sample(IDs,k))
    sel=pool[pool.ID.isin(sub)]
    rem=pool[~pool.ID.isin(sub)]

    gain = sel[DPS].mean().mean()
    loss = max(0, baseline - rem[DPS].mean().mean())

    solutions.append((gain,loss,sub))
    progress.progress(i/ITER)


# FILTER PARETO
def dominated(a,b): return b[0]>=a[0] and b[1]<=a[1] and (b[0]>a[0] or b[1]<a[1])
pareto = [s for s in solutions if not any(dominated(s,p) for p in solutions if p!=s)]
dfp = pd.DataFrame([{"Gain":g,"Loss":l,"IDs":ids} for g,l,ids in pareto])


# TOP SCENARI
gain_best=max(pareto,key=lambda s:s[0])
bal_best=sorted(pareto,key=lambda s:abs(s[0]-baseline))[0]
loss0=[p for p in pareto if p[1]==0][:1]

TOP=[gain_best,bal_best]+loss0
TOP=list(dict.fromkeys((tuple([g,l,frozenset(ids)]) for g,l,ids in TOP)))[:3]
TOP=[(g,l,set(ids)) for g,l,ids in TOP]


# --------------------------------------------------------------
# CLUSTER FIX — RENDER PRIMA DI LOOP
# --------------------------------------------------------------
cluster_map = run_clustering(df_dims.copy(), DPS)
df_dims["Cluster"]=cluster_map["labels"]
pool["Cluster"]=df_dims["Cluster"]   # FIX ✔ PIE chart ora trova la colonna


# --------------------------------------------------------------
# 1) SCATTER PARETO
# --------------------------------------------------------------
st.header("📈 Pareto Frontier")

scatter = (
    alt.Chart(dfp)
    .mark_circle(size=200,stroke="black")
    .encode(x="Gain",y="Loss",tooltip=["Gain","Loss"])
)

st.altair_chart(scatter,use_container_width=True)


# --------------------------------------------------------------
# 2) TAB SCENARI
# --------------------------------------------------------------
st.subheader("📊 Migliori scenari trovati")

tbl=pd.DataFrame([{"#":i+1,"Gain":g,"Loss":l,"Team":len(ids)} for i,(g,l,ids) in enumerate(TOP)])
st.dataframe(tbl,use_container_width=True)


# --------------------------------------------------------------
# SWITCH DPS VISUAL MODE
# --------------------------------------------------------------
view=st.radio("Mostra competenze come:",
              ["🔷 Barre comparate DPS","🟥🟨🟩 Heatmap DPS"])


# --------------------------------------------------------------
# 3) SCENARI — DPS + PIE CLUSTER
# --------------------------------------------------------------
for i,(gain,loss,team) in enumerate(TOP,1):

    st.write("---")
    st.write(f"## 🔥 Scenario {i} — Gain:{gain:.1f} | Loss:{loss:.1f} | Team:{len(team)}")

    sel = pool[pool.ID.isin(team)]
    rem = pool[~pool.ID.isin(team)]

    pre = pool[DPS].mean()
    post= rem[DPS].mean()
    new = sel[DPS].mean()


    # PIE CLUSTER 🔥
    pie_data = sel["Cluster"].value_counts(normalize=True).reset_index()
    pie_data.columns=["Cluster","Perc"]

    pie = (
        alt.Chart(pie_data)
        .mark_arc(stroke="black")
        .encode(theta="Perc:Q",color="Cluster:N",tooltip=["Cluster","Perc"])
        .properties(width=240,height=240)
    )

    colA,colB = st.columns([2,1])

    with colA:

        if view=="🔷 Barre comparate DPS":
            dfv=pd.DataFrame({"DPS":DPS,"Pre":pre,"Post":post,"Nuovo":new})
            long=dfv.melt("DPS",var_name="Scenario",value_name="Score")

            chart=(
                alt.Chart(long)
                .mark_bar(stroke="black")
                .encode(
                    y=alt.Y("DPS:N",sort=DPS),
                    x=alt.X("Score:Q",scale=alt.Scale(domain=[0,100])),
                    color=alt.Color("Scenario",scale=alt.Scale(
                        domain=["Pre","Post","Nuovo"],
                        range=["#b22222","#ff7f7f","#3b77ff"]
                    )),
                    xOffset="Scenario"
                ).properties(height=45*len(DPS))
            )
            st.altair_chart(chart,use_container_width=True)

        else:
            mat=pd.DataFrame({"Pre":pre,"Post":post,"Nuovo":new},index=DPS)
            st.dataframe(mat.style.background_gradient(cmap="RdYlGn"),use_container_width=True)


    with colB:
        st.write("### 🧬 Cluster Mix Team")
        st.altair_chart(pie,use_container_width=True)


    # TEAM LIST
    squad=df_dims[df_dims.ID.isin(team)]
    squad["Media"]=squad[DPS].mean(axis=1).round(1)

    st.write("👩‍⚕️ Componenti team selezionato")
    st.dataframe(squad.sort_values("Media",ascending=False),
                 use_container_width=True)





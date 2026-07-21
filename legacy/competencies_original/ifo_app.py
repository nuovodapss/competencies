"""ifo_app.py

FORM VALUTAZIONE IFO (standalone) - modalità *submission*

Questa pagina:
- riprende automaticamente l'ultima valutazione salvata (prefill)
- NON scrive su GitHub: genera un file CSV di *submission* da scaricare

Workflow consigliato:
- IFO compila -> scarica submission -> invia ai 2-3 steward
- Steward: esegue `tools/merge_submissions.py` e fa commit su GitHub

Note:
- Oggi le competenze sono tutte trasversali, quindi vengono mostrate tutte.
- In futuro, quando avrai le specialistiche, basterà filtrare il catalogo.
"""

from __future__ import annotations
from utils.style import inject_css

from datetime import date

import pandas as pd
import streamlit as st

from utils.master_store import LEVEL_LABELS, build_submission, last_snapshot_for_id, load_anagrafica, load_catalog, load_master_long

from utils.auth import require_password
require_password("Competencies — IFO")


st.set_page_config(page_title="Form Valutazione IFO", layout="wide")
inject_css()

st.title("Form Valutazione IFO")
st.caption(
    "Compila la valutazione partendo dall'ultima disponibile. "
    "Alla fine scarica una *submission* (CSV) da inviare ai data steward per l'import/commit."
)


@st.cache_data(show_spinner=False)
def _cached_catalog() -> pd.DataFrame:
    return load_catalog()


@st.cache_data(show_spinner=False)
def _cached_anagrafica() -> pd.DataFrame:
    return load_anagrafica()


@st.cache_data(show_spinner=False)
def _cached_master_long() -> pd.DataFrame:
    return load_master_long()


catalog = _cached_catalog()
anagrafica = _cached_anagrafica()
master_long = _cached_master_long()

# --- Sidebar: meta ---
with st.sidebar:
    st.subheader("Impostazioni")
    compilatore = st.text_input("Compilatore (opzionale)", value="")
    valutazione_date = st.date_input("Data valutazione", value=date.today())
    include_all = st.toggle("Includi tutte le competenze nella submission", value=False)
    st.markdown("---")
    st.markdown(
        "**Come funziona**\n"
        "1) scegli la persona\n"
        "2) aggiorna i livelli\n"
        "3) scarica la submission\n\n"
        "Gli steward importano e fanno commit su GitHub."
    )

# --- Selezione persona ---
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Seleziona persona")

    if anagrafica.empty:
        st.warning(
            "`data/anagrafica.csv` è vuoto. Puoi comunque creare una submission inserendo manualmente i dati. "
            "(Gli steward aggiorneranno l'anagrafica in import.)"
        )

    # filtro struttura
    strutture = sorted([s for s in anagrafica["Struttura"].dropna().astype(str).unique().tolist() if s.strip()])
    struttura_filter = st.selectbox("Filtro Struttura (opzionale)", options=["Tutte"] + strutture, index=0)

    df_sel = anagrafica.copy()
    if struttura_filter != "Tutte":
        df_sel = df_sel[df_sel["Struttura"] == struttura_filter]

    df_sel = df_sel.sort_values(by=["Cognome", "Nome", "ID"], kind="mergesort")

    options = ["(Nuova persona)"] + [
        f"{r['Cognome']} {r['Nome']} (ID: {r['ID']})" for _, r in df_sel.iterrows()
    ]

    choice = st.selectbox("Persona", options=options)

with col2:
    st.subheader("Dati anagrafici")

    if choice == "(Nuova persona)":
        nurse_id = st.text_input("ID", value="")
        nome = st.text_input("Nome", value="")
        cognome = st.text_input("Cognome", value="")
        struttura = st.text_input("Struttura", value=(struttura_filter if struttura_filter != "Tutte" else ""))
    else:
        # parse ID dalla stringa
        nurse_id = choice.split("ID:")[-1].replace(")", "").strip()
        row = anagrafica[anagrafica["ID"].astype(str) == str(nurse_id)].head(1)
        if row.empty:
            nome = ""
            cognome = ""
            struttura = ""
        else:
            nome = str(row.iloc[0]["Nome"]).strip()
            cognome = str(row.iloc[0]["Cognome"]).strip()
            struttura = str(row.iloc[0]["Struttura"]).strip()

        st.text_input("ID", value=nurse_id, disabled=True)
        st.text_input("Nome", value=nome, disabled=True)
        st.text_input("Cognome", value=cognome, disabled=True)
        st.text_input("Struttura", value=struttura, disabled=True)

nurse_meta = {"ID": str(nurse_id).strip(), "Nome": nome.strip(), "Cognome": cognome.strip(), "Struttura": struttura.strip()}

if not nurse_meta["ID"]:
    st.stop()

# --- Snapshot baseline (prefill) ---
baseline = last_snapshot_for_id(master_long, catalog, nurse_meta["ID"])

# Ordine utile (per ora: per Codice)
baseline = baseline.sort_values(by=["Codice"], kind="mergesort").reset_index(drop=True)

# Ricerca competenza
search = st.text_input("Cerca competenza (Codice o Etichetta)", value="")

view_df = baseline.copy()
if search.strip():
    s = search.strip().lower()
    view_df = view_df[
        view_df["Codice"].astype(str).str.lower().str.contains(s)
        | view_df["Etichetta"].astype(str).str.lower().str.contains(s)
    ].copy()

# Data editor (Livello_label modificabile)
editor_df = view_df[["Codice", "Etichetta", "Livello_label"]].copy()

st.subheader("Competenze")
st.caption("Valori ammessi: NA, N, Pav, C, A, E. Se non modifichi una competenza, resta al valore precedente.")

edited = st.data_editor(
    editor_df,
    use_container_width=True,
    hide_index=True,
    column_config={
        "Codice": st.column_config.TextColumn("Codice", disabled=True),
        "Etichetta": st.column_config.TextColumn("Etichetta", disabled=True),
        "Livello_label": st.column_config.SelectboxColumn("Livello", options=LEVEL_LABELS),
    },
    key=f"editor_{nurse_meta['ID']}"
)

# Ricostruisce snapshot completo (se hai filtrato via ricerca)
edited_full = baseline.copy()
if not edited.empty:
    update_map = dict(zip(edited["Codice"].astype(str), edited["Livello_label"].astype(str)))
    edited_full["Livello_label"] = edited_full.apply(lambda r: update_map.get(str(r["Codice"]), r["Livello_label"]), axis=1)

# --- Genera submission ---
colA, colB = st.columns([1, 2])

with colA:
    gen = st.button("📥 Genera submission")

with colB:
    st.info(
        "La submission contiene **solo le modifiche** rispetto alla valutazione precedente (a meno che tu attivi "
        "'Includi tutte le competenze')."
    )

if gen:
    submission_df, submission_id = build_submission(
        edited_snapshot=edited_full,
        baseline_snapshot=baseline,
        nurse_meta=nurse_meta,
        valutazione_date=valutazione_date,
        compilatore=compilatore,
        include_all=include_all,
    )

    if submission_df.empty:
        st.warning("Nessuna modifica rilevata: la submission risulterebbe vuota.")
    else:
        filename = f"submission_{nurse_meta['Struttura']}_{nurse_meta['ID']}_{valutazione_date.isoformat()}_{submission_id}.csv".replace(
            " ", "_"
        )
        csv_bytes = submission_df.to_csv(index=False).encode("utf-8")
        st.success(f"Submission pronta: {len(submission_df)} righe")
        st.download_button(
            "⬇️ Scarica CSV",
            data=csv_bytes,
            file_name=filename,
            mime="text/csv",
        )

        st.caption("Anteprima")
        st.dataframe(submission_df.head(50), use_container_width=True)

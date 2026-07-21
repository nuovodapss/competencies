"""utils/master_store.py

MASTER STORE (GitHub + submission + steward commit)

Obiettivo
- Permettere un Form Streamlit che **riprende sempre l'ultima valutazione** (prefill)
- NON scrivere mai su GitHub dal form: si genera una *submission* scaricabile.
- Gli steward (2-3 persone) fondono le submission nel master versionato.

File attesi in repo:
- data/catalog_competenze.csv   (metadati: Codice, Etichetta)
- data/anagrafica.csv           (ID, Nome, Cognome, Struttura)
- data/master_long.csv          (storico valutazioni in formato long)

Formato master_long.csv (colonne minime):
- SubmissionID, Timestamp, Data_valutazione, Compilatore,
  ID, Struttura, Codice, Livello_num, Livello_label

Nota: lo "stato corrente" di una persona si ottiene con logica LOCF:
per ogni Codice prende l'ultima osservazione disponibile.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

import pandas as pd

from utils.data_loader import build_catalog, normalize_code


LEVEL_LABELS = ["NA", "N", "Pav", "C", "A", "E"]
LABEL_TO_NUM: Dict[str, int] = {"NA": 0, "N": 1, "PAV": 2, "C": 3, "A": 4, "E": 5}
NUM_TO_LABEL: Dict[int, str] = {v: k.title() if k != "NA" else "NA" for k, v in LABEL_TO_NUM.items()}
NUM_TO_LABEL[2] = "Pav"  # title-case corretto


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def data_path(*parts: str) -> Path:
    return repo_root() / "data" / Path(*parts)


def load_catalog() -> pd.DataFrame:
    """Carica e normalizza il catalogo competenze (Codice/Etichetta) da repo."""
    catalog = build_catalog(None)
    # key di matching robusto
    catalog["Codice_norm"] = catalog["Codice"].apply(normalize_code)
    return catalog


def load_anagrafica() -> pd.DataFrame:
    """Carica l'anagrafica (ID, Nome, Cognome, Struttura)."""
    path = data_path("anagrafica.csv")
    if not path.exists():
        return pd.DataFrame(columns=["ID", "Nome", "Cognome", "Struttura"])

    df = pd.read_csv(path)
    # normalizza colonne
    cols = {c: c.strip() for c in df.columns}
    df = df.rename(columns=cols)

    for c in ["ID", "Nome", "Cognome", "Struttura"]:
        if c not in df.columns:
            df[c] = ""

    df = df[["ID", "Nome", "Cognome", "Struttura"]].copy()
    df["ID"] = df["ID"].astype(str).str.strip()
    df["Nome"] = df["Nome"].astype(str).str.strip()
    df["Cognome"] = df["Cognome"].astype(str).str.strip()
    df["Struttura"] = df["Struttura"].astype(str).str.strip()

    # elimina righe vuote
    df = df[df["ID"].str.len() > 0].copy()

    return df.reset_index(drop=True)


def load_master_long() -> pd.DataFrame:
    """Carica lo storico valutazioni (formato long)."""
    path = data_path("master_long.csv")
    if not path.exists():
        return pd.DataFrame(
            columns=[
                "SubmissionID",
                "Timestamp",
                "Data_valutazione",
                "Compilatore",
                "ID",
                "Struttura",
                "Codice",
                "Livello_num",
                "Livello_label",
            ]
        )

    df = pd.read_csv(path)
    cols = {c: c.strip() for c in df.columns}
    df = df.rename(columns=cols)

    # colonne minime
    required = [
        "SubmissionID",
        "Timestamp",
        "Data_valutazione",
        "Compilatore",
        "ID",
        "Struttura",
        "Codice",
        "Livello_num",
        "Livello_label",
    ]
    for c in required:
        if c not in df.columns:
            df[c] = pd.NA

    df = df[required].copy()
    df["ID"] = df["ID"].astype(str).str.strip()
    df["Struttura"] = df["Struttura"].astype(str).str.strip()
    df["Codice"] = df["Codice"].astype(str).str.strip()

    # normalizza date
    df["Data_valutazione"] = pd.to_datetime(df["Data_valutazione"], errors="coerce").dt.date
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], errors="coerce")

    # livelli
    df["Livello_num"] = pd.to_numeric(df["Livello_num"], errors="coerce")
    df["Livello_label"] = df["Livello_label"].astype(str).str.strip()

    return df


def last_snapshot_for_id(
    master_long: pd.DataFrame,
    catalog: pd.DataFrame,
    nurse_id: str,
) -> pd.DataFrame:
    """Ritorna lo stato corrente (ultimo valore per Codice) per un ID.

    Output:
    - Codice
    - Etichetta
    - Livello_label (default 'NA')
    - Livello_num (default 0)
    - LastDate (data dell'ultima osservazione del Codice)
    """

    nurse_id = str(nurse_id).strip()

    base = catalog[["Codice", "Etichetta", "Codice_norm"]].copy()
    base["Livello_label"] = "NA"
    base["Livello_num"] = 0
    base["LastDate"] = pd.NaT

    if master_long is None or master_long.empty or not nurse_id:
        return base[["Codice", "Etichetta", "Livello_label", "Livello_num", "LastDate"]]

    df = master_long[master_long["ID"].astype(str).str.strip() == nurse_id].copy()
    if df.empty:
        return base[["Codice", "Etichetta", "Livello_label", "Livello_num", "LastDate"]]

    # matching robusto sul codice
    df["Codice_norm"] = df["Codice"].apply(normalize_code)

    # ordina per data/timestamp e prende l'ultima per codice
    df = df.sort_values(by=["Data_valutazione", "Timestamp"], ascending=[True, True])
    last = df.dropna(subset=["Codice_norm"]).groupby("Codice_norm", as_index=False).tail(1)

    # livello: preferisci num, altrimenti ricava da label
    last_num = pd.to_numeric(last["Livello_num"], errors="coerce")
    last_label = last["Livello_label"].astype(str).str.strip()

    # pulizia label (case)
    last_label_up = last_label.str.upper().replace({"": "NA", "NAN": "NA", "NONE": "NA"})
    derived_num = last_label_up.map(LABEL_TO_NUM).fillna(0).astype(int)

    last["Livello_num"] = last_num.fillna(derived_num).fillna(0).clip(0, 5).astype(int)
    last["Livello_label"] = last["Livello_num"].map(NUM_TO_LABEL).fillna("NA")
    last["LastDate"] = last["Data_valutazione"]

    merged = base.merge(
        last[["Codice_norm", "Livello_label", "Livello_num", "LastDate"]],
        on="Codice_norm",
        how="left",
        suffixes=("", "_last"),
    )

    # usa i valori last quando presenti
    merged["Livello_num"] = merged["Livello_num_last"].fillna(merged["Livello_num"]).astype(int)
    merged["Livello_label"] = merged["Livello_label_last"].fillna(merged["Livello_label"])
    merged["LastDate"] = merged["LastDate_last"].fillna(merged["LastDate"])

    merged = merged.drop(columns=[c for c in merged.columns if c.endswith("_last")])

    return merged[["Codice", "Etichetta", "Livello_label", "Livello_num", "LastDate"]]


def build_submission(
    *,
    edited_snapshot: pd.DataFrame,
    baseline_snapshot: pd.DataFrame,
    nurse_meta: Dict[str, str],
    valutazione_date: date,
    compilatore: str = "",
    include_all: bool = False,
) -> Tuple[pd.DataFrame, str]:
    """Crea una submission long.

    include_all=False: include solo le competenze modificate rispetto al baseline.
    include_all=True : include tutte le competenze (snapshot completo).

    Returns: (submission_df, submission_id)
    """

    submission_id = str(uuid.uuid4())
    ts = datetime.now().isoformat(timespec="seconds")

    # normalizza
    ed = edited_snapshot.copy()
    bl = baseline_snapshot.copy()

    ed["Codice"] = ed["Codice"].astype(str).str.strip()
    ed["Livello_label"] = ed["Livello_label"].astype(str).str.strip()
    ed["Livello_num"] = pd.to_numeric(ed.get("Livello_num"), errors="coerce")

    # se num manca, derivala da label
    if ed["Livello_num"].isna().all():
        up = ed["Livello_label"].str.upper().replace({"": "NA", "NAN": "NA", "NONE": "NA"})
        ed["Livello_num"] = up.map(LABEL_TO_NUM).fillna(0).astype(int)
    else:
        ed["Livello_num"] = ed["Livello_num"].fillna(0).clip(0, 5).astype(int)

    ed["Livello_label"] = ed["Livello_num"].map(NUM_TO_LABEL).fillna("NA")

    # baseline per confronto
    bl = bl[["Codice", "Livello_num"]].copy()
    bl["Codice"] = bl["Codice"].astype(str).str.strip()
    bl["Livello_num"] = pd.to_numeric(bl["Livello_num"], errors="coerce").fillna(0).clip(0, 5).astype(int)

    merged = ed.merge(bl, on="Codice", how="left", suffixes=("", "_baseline"))
    merged["Livello_num_baseline"] = merged["Livello_num_baseline"].fillna(0).astype(int)

    if not include_all:
        merged = merged[merged["Livello_num"] != merged["Livello_num_baseline"]].copy()

    out = pd.DataFrame(
        {
            "SubmissionID": submission_id,
            "Timestamp": ts,
            "Data_valutazione": valutazione_date.isoformat(),
            "Compilatore": compilatore,
            "ID": nurse_meta.get("ID", ""),
            "Nome": nurse_meta.get("Nome", ""),
            "Cognome": nurse_meta.get("Cognome", ""),
            "Struttura": nurse_meta.get("Struttura", ""),
            "Codice": merged["Codice"],
            "Etichetta": merged.get("Etichetta", ""),
            "Livello_label": merged["Livello_label"],
            "Livello_num": merged["Livello_num"],
        }
    )

    # ordina per codice per leggibilità
    out = out.sort_values(by=["Codice"]).reset_index(drop=True)

    return out, submission_id

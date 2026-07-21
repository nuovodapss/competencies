"""tools/merge_submissions.py

MERGE SUBMISSIONS -> MASTER (steward only)

Uso (da root repo):
    python tools/merge_submissions.py --submissions ./submissions_in

- Legge tutti i CSV nella cartella indicata (o un singolo file con --file)
- Valida Codici e Livelli
- Aggiorna:
    - data/anagrafica.csv
    - data/master_long.csv

NOTE
- Questo tool non invia nulla a GitHub: aggiorna i file locali.
  Poi gli steward fanno commit + push.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

# Permette l'esecuzione da root senza installare package
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from utils.master_store import LABEL_TO_NUM, NUM_TO_LABEL  # noqa: E402
from utils.data_loader import build_catalog, normalize_code  # noqa: E402


REQUIRED_SUBMISSION_COLS = [
    "SubmissionID",
    "Timestamp",
    "Data_valutazione",
    "Compilatore",
    "ID",
    "Nome",
    "Cognome",
    "Struttura",
    "Codice",
    "Etichetta",
    "Livello_label",
    "Livello_num",
]


def load_catalog() -> pd.DataFrame:
    cat = build_catalog(None)
    cat["Codice_norm"] = cat["Codice"].apply(normalize_code)
    return cat


def load_anagrafica(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["ID", "Nome", "Cognome", "Struttura"])
    df = pd.read_csv(path)
    for c in ["ID", "Nome", "Cognome", "Struttura"]:
        if c not in df.columns:
            df[c] = ""
    df = df[["ID", "Nome", "Cognome", "Struttura"]].copy()
    df["ID"] = df["ID"].astype(str).str.strip()
    df["Nome"] = df["Nome"].astype(str).str.strip()
    df["Cognome"] = df["Cognome"].astype(str).str.strip()
    df["Struttura"] = df["Struttura"].astype(str).str.strip()
    df = df[df["ID"].str.len() > 0].copy()
    return df.reset_index(drop=True)


def load_master(path: Path) -> pd.DataFrame:
    cols = [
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
    if not path.exists():
        return pd.DataFrame(columns=cols)

    df = pd.read_csv(path)
    for c in cols:
        if c not in df.columns:
            df[c] = pd.NA
    df = df[cols].copy()

    df["ID"] = df["ID"].astype(str).str.strip()
    df["Struttura"] = df["Struttura"].astype(str).str.strip()
    df["Codice"] = df["Codice"].astype(str).str.strip()

    return df


def read_submission(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)

    # Tolleranza: se manca Livello_num ma c'è Livello_label, lo deriviamo
    for c in REQUIRED_SUBMISSION_COLS:
        if c not in df.columns:
            df[c] = pd.NA

    df = df[REQUIRED_SUBMISSION_COLS].copy()

    df["SubmissionID"] = df["SubmissionID"].astype(str).str.strip()
    if (df["SubmissionID"] == "").all() or df["SubmissionID"].isna().all():
        # fallback: un id per-file
        df["SubmissionID"] = path.stem

    df["ID"] = df["ID"].astype(str).str.strip()
    df["Nome"] = df["Nome"].astype(str).str.strip()
    df["Cognome"] = df["Cognome"].astype(str).str.strip()
    df["Struttura"] = df["Struttura"].astype(str).str.strip()

    df["Codice"] = df["Codice"].astype(str).str.strip()
    df["Codice_norm"] = df["Codice"].apply(normalize_code)

    # date/timestamp
    df["Data_valutazione"] = pd.to_datetime(df["Data_valutazione"], errors="coerce").dt.date
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], errors="coerce")
    df.loc[df["Timestamp"].isna(), "Timestamp"] = datetime.now()

    # livelli
    df["Livello_num"] = pd.to_numeric(df["Livello_num"], errors="coerce")
    label_up = df["Livello_label"].astype(str).str.strip().str.upper().replace({"": "NA", "NAN": "NA", "NONE": "NA"})
    derived = label_up.map(LABEL_TO_NUM)
    df["Livello_num"] = df["Livello_num"].fillna(derived).fillna(0).clip(0, 5).astype(int)
    df["Livello_label"] = df["Livello_num"].map(NUM_TO_LABEL).fillna("NA")

    # righe senza ID o Codice
    df = df[(df["ID"].str.len() > 0) & (df["Codice_norm"].str.len() > 0)].copy()

    return df


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--submissions", type=str, default="", help="Cartella contenente i CSV di submission")
    parser.add_argument("--file", type=str, default="", help="Singolo file di submission")
    args = parser.parse_args()

    if not args.submissions and not args.file:
        print("Errore: specifica --submissions <cartella> oppure --file <csv>")
        return 2

    catalog = load_catalog()
    valid_norm = set(catalog["Codice_norm"].astype(str))
    norm_to_code = dict(zip(catalog["Codice_norm"].astype(str), catalog["Codice"].astype(str)))

    anag_path = REPO_ROOT / "data" / "anagrafica.csv"
    master_path = REPO_ROOT / "data" / "master_long.csv"

    anag = load_anagrafica(anag_path)
    master = load_master(master_path)

    files: list[Path] = []
    if args.file:
        files = [Path(args.file)]
    else:
        folder = Path(args.submissions)
        files = sorted(folder.glob("*.csv"))

    if not files:
        print("Nessun file trovato.")
        return 1

    total_added = 0
    total_skipped = 0

    for f in files:
        sub = read_submission(f)

        # validazione codici
        bad_codes = sorted(set(sub.loc[~sub["Codice_norm"].isin(valid_norm), "Codice"].astype(str)))
        if bad_codes:
            print(f"\n❌ {f.name}: codici non presenti nel catalogo: {bad_codes[:10]}{'...' if len(bad_codes) > 10 else ''}")
            continue

        # canonizza codice
        sub["Codice"] = sub["Codice_norm"].map(norm_to_code)

        # aggiorna anagrafica (upsert)
        up = sub[["ID", "Nome", "Cognome", "Struttura"]].drop_duplicates(subset=["ID"], keep="last")
        if not up.empty:
            if anag.empty:
                anag = up.copy()
            else:
                anag = anag.set_index("ID")
                up = up.set_index("ID")
                anag.update(up)
                # aggiunge eventuali nuovi
                new_ids = up.index.difference(anag.index)
                if len(new_ids) > 0:
                    anag = pd.concat([anag, up.loc[new_ids]], axis=0)
                anag = anag.reset_index()

        # prepara righe master
        add = sub[["SubmissionID", "Timestamp", "Data_valutazione", "Compilatore", "ID", "Struttura", "Codice", "Livello_num", "Livello_label"]].copy()

        # deduplica per (SubmissionID, ID, Codice)
        if not master.empty:
            existing = set(zip(master["SubmissionID"].astype(str), master["ID"].astype(str), master["Codice"].astype(str)))
            mask_new = ~add.apply(lambda r: (str(r["SubmissionID"]), str(r["ID"]), str(r["Codice"])) in existing, axis=1)
            add = add[mask_new].copy()

        if add.empty:
            total_skipped += 1
            print(f"⚠️  {f.name}: già importato (nessuna riga nuova)")
            continue

        master = pd.concat([master, add], ignore_index=True)
        total_added += len(add)
        print(f"✅ {f.name}: importate {len(add)} righe")

    # salva
    anag = anag.sort_values(by=["Struttura", "Cognome", "Nome", "ID"], kind="mergesort")
    anag.to_csv(anag_path, index=False)

    master.to_csv(master_path, index=False)

    print(f"\nFatto. Righe aggiunte: {total_added}. File skipped: {total_skipped}.")
    print("Ora fai commit su GitHub di data/anagrafica.csv e data/master_long.csv")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

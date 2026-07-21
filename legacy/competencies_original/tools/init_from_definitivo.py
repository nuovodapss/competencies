"""tools/init_from_definitivo.py

INIZIALIZZAZIONE (steward only)

Crea/aggiorna:
- data/anagrafica.csv
- data/master_long.csv

partendo da un Excel *wide* (Dataset Definitivo) con colonne:
ID, Nome, Cognome, Struttura, <Codici competenza...>

Uso:
    python tools/init_from_definitivo.py --excel "/percorso/Dataset Definitivo.xlsx" --data-valutazione 2026-01-07 --compilatore "IMPORT"

Note:
- I valori delle competenze possono essere 'N','Pav','C','A','E' oppure numeri 0..5.
- Le celle vuote diventano NA (=0).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from utils.data_loader import build_catalog, normalize_code, recode_competences  # noqa: E402
from utils.master_store import NUM_TO_LABEL  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--excel", required=True, type=str)
    p.add_argument("--data-valutazione", required=True, type=str)
    p.add_argument("--compilatore", default="IMPORT", type=str)
    args = p.parse_args()

    excel_path = Path(args.excel)
    if not excel_path.exists():
        print(f"File non trovato: {excel_path}")
        return 2

    df = pd.read_excel(excel_path)

    # colonne identità
    id_cols = ["ID", "Nome", "Cognome", "Struttura"]
    missing = set(id_cols) - set(df.columns)
    if missing:
        print(f"Colonne anagrafiche mancanti: {sorted(missing)}")
        return 2

    catalog = build_catalog(None)
    catalog["Codice_norm"] = catalog["Codice"].apply(normalize_code)

    # matching codici -> colonne presenti
    df_cols_norm = {normalize_code(c): c for c in df.columns}
    comp_cols = []
    rename_map = {}
    for _, r in catalog.iterrows():
        n = str(r["Codice_norm"])
        if n in df_cols_norm:
            orig = df_cols_norm[n]
            code = str(r["Codice"]).strip()
            comp_cols.append(code)
            if orig != code:
                rename_map[orig] = code

    if rename_map:
        df = df.rename(columns=rename_map)

    if not comp_cols:
        print("Nessuna colonna competenza trovata (in base al catalogo in repo).")
        return 2

    # anagrafica
    anag = df[id_cols].copy()
    for c in id_cols:
        anag[c] = anag[c].astype(str).str.strip()
    anag = anag[anag["ID"].str.len() > 0].drop_duplicates(subset=["ID"], keep="last")

    anag_path = REPO_ROOT / "data" / "anagrafica.csv"
    anag.to_csv(anag_path, index=False)

    # recode competenze 0..5
    df_rec = df[id_cols + comp_cols].copy()
    df_rec = recode_competences(df_rec, comp_cols)

    # long
    data_val = pd.to_datetime(args.data_valutazione, errors="coerce").date()
    if not data_val:
        print("Data valutazione non valida")
        return 2

    ts = datetime.now().isoformat(timespec="seconds")
    long_rows = []

    for _, row in df_rec.iterrows():
        pid = str(row["ID"]).strip()
        struttura = str(row["Struttura"]).strip()
        for code in comp_cols:
            v = int(row[code]) if pd.notna(row[code]) else 0
            v = max(0, min(5, v))
            long_rows.append(
                {
                    "SubmissionID": f"INIT_{args.data_valutazione}",
                    "Timestamp": ts,
                    "Data_valutazione": data_val.isoformat(),
                    "Compilatore": args.compilatore,
                    "ID": pid,
                    "Struttura": struttura,
                    "Codice": code,
                    "Livello_num": v,
                    "Livello_label": NUM_TO_LABEL.get(v, "NA"),
                }
            )

    master = pd.DataFrame(long_rows)
    master_path = REPO_ROOT / "data" / "master_long.csv"
    master.to_csv(master_path, index=False)

    print("Creati/aggiornati:")
    print(f"- {anag_path}")
    print(f"- {master_path}")
    print("Ora fai commit su GitHub.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

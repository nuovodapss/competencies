"""tools/build_definitivo_wide.py

ESPORTA "Dataset Definitivo" (wide) a partire da:
- data/anagrafica.csv
- data/master_long.csv
- data/catalog_competenze.csv

Logica:
- per ogni ID e ogni Codice: prende l'ultima valutazione disponibile (LOCF)
- se non esiste nessuna valutazione per quel Codice -> NA (=0)

Uso:
    python tools/build_definitivo_wide.py --out exports/Dataset_Definitivo.xlsx

Nota: lo script crea la cartella di output se manca.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from utils.master_store import last_snapshot_for_id, load_anagrafica, load_catalog, load_master_long  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=str)
    args = p.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    catalog = load_catalog()
    anag = load_anagrafica()
    master = load_master_long()

    if anag.empty:
        print("anagrafica.csv è vuoto")
        return 2

    codes = catalog["Codice"].astype(str).tolist()

    wide_rows = []
    for _, r in anag.iterrows():
        pid = str(r["ID"]).strip()
        snap = last_snapshot_for_id(master, catalog, pid)
        # usa Livello_num (0..5) come valore "definitivo" (puoi cambiarlo in label se preferisci)
        row = {
            "ID": pid,
            "Nome": str(r["Nome"]).strip(),
            "Cognome": str(r["Cognome"]).strip(),
            "Struttura": str(r["Struttura"]).strip(),
        }
        val_map = dict(zip(snap["Codice"].astype(str), snap["Livello_num"].astype(int)))
        for c in codes:
            row[c] = int(val_map.get(c, 0))
        wide_rows.append(row)

    df_wide = pd.DataFrame(wide_rows)
    df_wide.to_excel(out_path, index=False)

    print(f"Creato: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""utils/data_loader.py

DATA LOADER + PRE-PROCESSING (CENTRALE)

Nuova struttura dati (2026-01):
- **Dataset Definitivo**: colonne anagrafiche + colonne competenze a *Codice* (es. COL1, PLA7, ...).
- **Dataset Guida**: catalogo competenze con almeno `Codice` e `Etichetta`.

Obiettivi:
1) Recoding competenze (0..5):
   - 0 = NA (non applicabile / mancante)
   - 1 = N
   - 2 = Pav
   - 3 = C
   - 4 = A
   - 5 = E
2) Standardizzazione 0..100:
   score_0_100 = (valore / 5) * 100
3) Aggregazione nelle 8 dimensioni DPS (0..100) usando la *radice* del Codice.
4) UI: l'app deve mostrare sempre l'**Etichetta**, ma la logica usa i **Codici**.

Questa utility restituisce:
- df_recoded      : ID cols + competenze (Codici) 0..5
- df_standardized : ID cols + competenze (Codici) 0..100
- df_dimensions   : ID cols + 8 dimensioni DPS 0..100
- catalog         : tabella guida con Codice, Etichetta, Root, Dimensione
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Tuple

import pandas as pd

from utils.dimension_mapping import DIMENSIONS_ORDER, code_to_dimension, competence_root


# --------------------------------------------------
# Costanti
# --------------------------------------------------
IDENTITY_COLS = ["ID", "Nome", "Cognome", "Struttura"]

# Mapping robusto (case-insensitive) per il recoding.
_RECODE_MAP = {
    "NA": 0,
    "N": 1,
    "PAV": 2,
    "C": 3,
    "A": 4,
    "E": 5,
}


def build_catalog(df_guide: pd.DataFrame) -> pd.DataFrame:
    """Costruisce un catalogo pulito a partire dal Dataset Guida.

    Richiede colonne:
    - Codice
    - Etichetta
    """

    if df_guide is None or df_guide.empty:
        raise ValueError("Dataset Guida mancante o vuoto.")

    missing = {"Codice", "Etichetta"} - set(df_guide.columns)
    if missing:
        raise ValueError(
            f"Dataset Guida: colonne mancanti {sorted(missing)}. "
            "Attese: ['Codice', 'Etichetta']."
        )

    cat = df_guide.copy()
    cat = cat[["Codice", "Etichetta"]].copy()

    cat["Codice"] = cat["Codice"].astype(str).str.strip()
    cat["Etichetta"] = cat["Etichetta"].astype(str).str.strip()

    # Drop righe senza codice
    cat = cat[cat["Codice"].replace({"nan": "", "NaN": ""}).str.len() > 0].copy()

    cat["Root"] = cat["Codice"].apply(competence_root)
    cat["Dimensione"] = cat["Codice"].apply(code_to_dimension)

    # Dedup (se per errore la guida contiene duplicati di Codice, teniamo il primo)
    cat = cat.drop_duplicates(subset=["Codice"], keep="first").reset_index(drop=True)

    return cat


def _pick_competence_columns(df_definitivo: pd.DataFrame, catalog: pd.DataFrame) -> List[str]:
    """Ritorna le colonne competenze presenti nel definitivo, in base ai Codici in guida."""
    guide_codes = catalog["Codice"].astype(str).tolist()
    present = [c for c in guide_codes if c in df_definitivo.columns]
    return present


def recode_competences(df_definitivo: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    """Converte le colonne competenze (Codici) in scala numerica 0..5.

    Input atteso: stringhe ("N", "Pav", "C", "A", "E") oppure vuoto/NaN.
    Supporta anche input numerico (0..5) se già recodato.

    Tutto ciò che non mappa viene posto a 0 (NA).
    """
    df = df_definitivo.copy()

    for col in comp_cols:
        s = df[col]

        # 1) normalizzo stringhe
        s_str = (
            s.astype(str)
            .str.strip()
            .replace({"": "NA", "nan": "NA", "NaN": "NA", "None": "NA"})
            .str.replace(".", "", regex=False)  # eventuali puntini
        )
        s_up = s_str.str.upper()

        # 2) mapping diretto N/PAV/C/A/E
        mapped = s_up.map(_RECODE_MAP)

        # 3) fallback: prova a interpretare come numerico (0..5)
        num = pd.to_numeric(s_str, errors="coerce")
        mapped = mapped.where(mapped.notna(), num)

        # 4) NA e clip
        mapped = mapped.fillna(0).clip(lower=0, upper=5)

        # salvo come numerico (Int64 per gestire eventuali NA, anche se qui li abbiamo già fillati)
        df[col] = mapped.astype("Int64")

    return df


def standardize_0_100(df_recoded: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    """Porta le competenze da scala 0..5 a 0..100 con formula (val/5)*100."""

    df = df_recoded.copy()
    for col in comp_cols:
        s = pd.to_numeric(df[col], errors="coerce").fillna(0).clip(lower=0, upper=5)
        df[col] = ((s / 5.0) * 100.0).clip(lower=0, upper=100)
    return df


def compute_dimensions(
    df_standardized: pd.DataFrame,
    catalog: pd.DataFrame,
    comp_cols: Iterable[str],
) -> pd.DataFrame:
    """Aggrega le competenze nelle 8 dimensioni DPS (media 0..100)."""

    comp_cols = list(comp_cols)

    # codice -> dimensione (None = esclusa)
    code_dim = dict(zip(catalog["Codice"], catalog["Dimensione"]))

    out = df_standardized[IDENTITY_COLS].copy()

    for dim in DIMENSIONS_ORDER:
        codes_in_dim = [c for c in comp_cols if code_dim.get(c) == dim]
        if not codes_in_dim:
            out[dim] = pd.NA
        else:
            out[dim] = df_standardized[codes_in_dim].mean(axis=1)

    return out


def prepare_dataframe(
    df_definitivo: pd.DataFrame,
    df_guide: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Pipeline unica da usare in tutte le pagine.

    Returns:
        df_recoded, df_standardized, df_dimensions, catalog
    """

    if df_definitivo is None or df_definitivo.empty:
        raise ValueError("Dataset Definitivo mancante o vuoto.")

    # Verifica colonne identità
    missing_id = set(IDENTITY_COLS) - set(df_definitivo.columns)
    if missing_id:
        raise ValueError(
            f"Dataset Definitivo: colonne anagrafiche mancanti {sorted(missing_id)}. "
            f"Attese: {IDENTITY_COLS}."
        )

    catalog = build_catalog(df_guide)
    comp_cols = _pick_competence_columns(df_definitivo, catalog)

    if not comp_cols:
        raise ValueError(
            "Nessuna colonna competenza trovata nel Dataset Definitivo in base ai Codici del Dataset Guida. "
            "Controlla che le colonne del definitivo corrispondano ai Codici in guida."
        )

    # 1) Recoding 0..5
    df_recoded = df_definitivo[IDENTITY_COLS + comp_cols].copy()
    df_recoded = recode_competences(df_recoded, comp_cols)

    # 2) Standardizzazione 0..100
    df_standardized = df_recoded.copy()
    df_standardized = standardize_0_100(df_standardized, comp_cols)

    # 3) Dimensioni DPS 0..100
    df_dimensions = compute_dimensions(df_standardized, catalog, comp_cols)

    # Ordine colonne dimensioni stabile
    df_dimensions = df_dimensions[IDENTITY_COLS + DIMENSIONS_ORDER]

    return df_recoded, df_standardized, df_dimensions, catalog


def code_to_label_map(catalog: pd.DataFrame) -> Dict[str, str]:
    """Utility per UI: Codice -> Etichetta."""
    return dict(zip(catalog["Codice"].astype(str), catalog["Etichetta"].astype(str)))



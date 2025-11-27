"""
DATA LOADER + PRE-PROCESSING CENTRALE

- carica dataframe sorgente (app.py lo passa)
- recoding competenze (N=1, Pav=2, C=3, A=4, E=5)
- standardizzazione 0-100
- computazione dimensioni teoriche DPS (media 0-100)

NOTA:
nessun path hardcoded.
nessun nominativo salvato.
"""

import pandas as pd
from utils.dimension_mapping import DIM_MAP

### 1) mapping recoding centralizzato
RECODE_MAP = {
    "NA": 0,
    "N": 1,
    "Pav": 2,
    "C": 3,
    "A": 4,
    "E": 5
}


### 2) recode competenze (solo colonne competenze)
def recode_competences(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    comp_cols = df.columns[4:]  # prime 4 = identità

    for col in comp_cols:
        df[col] = (
            df[col].astype(str)
                   .str.strip()
                   .str.title()
                   .map(RECODE_MAP)
                   .fillna(0)    # se non mappa → 0 (NA)
        )
    return df


### 3) standardizza 1..5 → 0..100 lineare
def standardize_0_100(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    comp_cols = df.columns[4:]
    for col in comp_cols:
        df[col] = ((df[col] - 1) / 5) * 100
    return df


### 4) compute dimensioni DPS teoriche
def compute_dimensions(df_standardized: pd.DataFrame) -> pd.DataFrame:
    """
    restituisce dataframe:
    prime 4 colonne identità
    + 1 colonna per ogni dimensione DPS
    """

    comp_cols = df_standardized.columns[4:]
    dim_dict = {}

    for idx, dim in DIM_MAP.items():
        if dim is None:
            continue
        dim_dict.setdefault(dim, []).append(idx)

    out = df_standardized.iloc[:, :4].copy()

    for dim, indexes in dim_dict.items():
        cols = [comp_cols[i] for i in indexes]
        out[dim] = df_standardized[cols].mean(axis=1)

    return out


### 5) funzione master unica da usare in tutte le pagine
def prepare_dataframe(df: pd.DataFrame):
    """
    ritorna 3 dataframes:
    df_recoded (0..5)
    df_standardized (0..100)
    df_dimensions (macro dimensioni 0..100)
    """

    df_recoded = recode_competences(df)
    df_standardized = standardize_0_100(df_recoded)
    df_dimensions = compute_dimensions(df_standardized)

    # -------- FIX identità garantita + ordine sempre uguale
    IDENTITY_COLS = ["ID","Nome","Cognome","Struttura"]
    df_dimensions = df_dimensions[IDENTITY_COLS + [c for c in df_dimensions.columns if c not in IDENTITY_COLS]]

    return df_recoded, df_standardized, df_dimensions




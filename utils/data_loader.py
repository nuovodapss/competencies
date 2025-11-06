"""
DATA LOADER E PRE-PROCESSING CENTRALE

Questo modulo ha UN solo scopo:
- caricare il dataframe
- fare il recoding delle competenze (N=1, Pav=2, C=3, A=4, E=5)
- creare la versione standardizzata 0-100
- restituire un df pronto per tutte le pagine Streamlit

NOTA:
qui NON mettiamo mai path hardcoded dell'xls reale.
il path viene passato da app.py (locale) o da variabile d'ambiente.
"""

import pandas as pd

### 1) mapping recoding centralizzato (unica fonte di verità)
RECODE_MAP = {
    "N": 1,        # Novizio
    "Pav": 2,      # Principiante Avanzato
    "C": 3,        # Competenze (intermedio)
    "A": 4,        # Avanzato
    "E": 5         # Esperto
}


### 2) funzione: recoding intero dataframe (solo sulle colonne competenze)
def recode_competences(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    
    # assumiamo prime 4 colonne = identificative
    comp_cols = df.columns[4:]

    for col in comp_cols:
        df[col] = (
            df[col].astype(str)
                   .str.strip()
                   .str.title()      # normalizza casing
                   .map(RECODE_MAP)
                   .fillna(1)        # SE manca → diventa 1
        )

    return df


### 3) standardizzazione 0-100 (semplice lineare → base per PCA / KPI)
def standardize_0_100(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    comp_cols = df.columns[4:]

    # scala 1..5 → 0..100 lineare
    for col in comp_cols:
        df[col] = ((df[col] - 1) / 4) * 100

    return df


### 4) master pipeline che useremo ovunque
def prepare_dataframe(df: pd.DataFrame):
    """
    ritorna:
    - df_recoded:  dataframe con valori numerici 1..5
    - df_standardized: dataframe con valori 0..100
    """
    df_recoded = recode_competences(df)
    df_standardized = standardize_0_100(df_recoded)
    return df_recoded, df_standardized


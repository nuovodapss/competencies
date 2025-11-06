"""
EFA ENGINE (PAF + VARIMAX) — Kaiser > 1
- Imputazione NaN -> 1 (Novizio)
- Estrazione: PAF (principal axis factoring)
- Rotazione: Varimax
- Numero fattori: criterio di Kaiser (autovalori > 1) sulla matrice di correlazione
- Output:
    - loadings (formato STACKED: Competenza, Component, Loading)
    - variance table (per fattore: varianza, proporzione, cumulata)
    - factor scores per persona (ID, Nome, Cognome, Struttura, F1..Fk)
    - KMO, Bartlett (diagnostica)
    - funzione helper per assegnare fattore dominante ad ogni competenza
"""

from typing import Dict, Any, Tuple
import numpy as np
import pandas as pd
from factor_analyzer import FactorAnalyzer
from factor_analyzer.factor_analyzer import calculate_kmo, calculate_bartlett_sphericity
from utils.data_loader import prepare_dataframe


# -------------------------------
# 1) Utility: calcolo autovalori (correlazioni) -> Kaiser
# -------------------------------
def _kaiser_n_factors(X: np.ndarray) -> int:
    """
    Calcola numero di fattori con autovalore > 1
    sulla matrice di correlazione delle colonne di X.
    """
    # matrice di correlazione tra variabili (colonne)
    R = np.corrcoef(X, rowvar=False)
    eigvals, _ = np.linalg.eig(R)
    n = int(max(1, np.sum(eigvals > 1.0)))
    return n


# -------------------------------
# 2) EFA runner
# -------------------------------
def run_efa(df_raw: pd.DataFrame) -> Dict[str, Any]:
    """
    Esegue EFA PAF + Varimax su dati recodificati 1..5.
    Imputazione NaN -> 1 (Novizio).
    Numero fattori scelto via Kaiser.
    Ritorna dict con:
      - 'n_factors'
      - 'loadings' (stacked: Competenza, Component, Loading)
      - 'variance' (per fattore: variance, prop_var, cum_var)
      - 'scores' (factor scores per persona, con ID/Nome/Cognome/Struttura)
      - 'kmo' (overall, per-variabile)
      - 'bartlett' (chi2, p_value)
      - 'comp_cols' (lista competenze nell’ordine usato)
    """
    # 2.a) Preparo dati (recoding 1..5; lo standardizzato 0–100 non serve per EFA)
    df_recoded, _ = prepare_dataframe(df_raw)

    # 2.b) Competenze: dalla 5ª colonna in poi
    comp_cols = df_recoded.columns[4:]

    # 2.c) Imputazione NaN -> 1 (Novizio) e matrice X
    df_comp = df_recoded[comp_cols].astype(float).fillna(1.0)
    X = df_comp.values

    # 2.d) Diagnostica (KMO, Bartlett) sulla matrice X
    kmo_all, kmo_model = calculate_kmo(df_comp)
    bartlett_chi2, bartlett_p = calculate_bartlett_sphericity(df_comp)

    # 2.e) Numero fattori via Kaiser
    n_factors = _kaiser_n_factors(X)

    # 2.f) Fit EFA — PAF + Varimax
    fa = FactorAnalyzer(
        n_factors=n_factors,
        method="principal",     # PAF
        rotation="varimax"
    )
    fa.fit(df_comp)

    # 2.g) Loadings (shape: n_vars x n_factors) -> DataFrame STACKED
    L = pd.DataFrame(fa.loadings_, index=comp_cols,
                     columns=[f"Factor_{i+1}" for i in range(n_factors)])
    loadings_stacked = (
        L.reset_index()
         .melt(id_vars="index", var_name="Component", value_name="Loading")
         .rename(columns={"index": "Competenza"})
    )

    # 2.h) Varianza spiegata per fattore
    variance, prop_var, cum_var = fa.get_factor_variance()
    var_tbl = pd.DataFrame({
        "Component": [f"Factor_{i+1}" for i in range(n_factors)],
        "Variance": variance,
        "Proportion": prop_var,
        "Cumulative": cum_var
    })

    # 2.i) Factor scores per persona (regression scores)
    scores = fa.transform(df_comp.values)  # shape: n_obs x n_factors
    scores_df = pd.concat(
        [
            df_recoded.iloc[:, :4].reset_index(drop=True),  # ID, Nome, Cognome, Struttura
            pd.DataFrame(scores, columns=[f"Factor_{i+1}" for i in range(n_factors)])
        ],
        axis=1
    )

    # 2.l) Output completo
    out = {
        "n_factors": n_factors,
        "loadings": loadings_stacked,
        "variance": var_tbl,
        "scores": scores_df,
        "kmo": {"overall": float(kmo_model), "per_variable": kmo_all.tolist()},
        "bartlett": {"chi2": float(bartlett_chi2), "p_value": float(bartlett_p)},
        "comp_cols": list(comp_cols)
    }
    return out


# -------------------------------
# 3) Dominant-factor assignment (stile EFA)
# -------------------------------
def assign_dominant_factor(loadings_stacked: pd.DataFrame) -> pd.DataFrame:
    """
    Assegna ad ogni competenza il fattore dominante (loading assoluto massimo).
    Input: loadings STACKED (Competenza, Component, Loading)
    Output: DataFrame con una riga per competenza:
        Competenza | Component | Loading | AbsLoading
    """
    df = loadings_stacked.copy()
    df["AbsLoading"] = df["Loading"].abs()

    # Trova riga a massima AbsLoading per ogni Competenza
    idx = df.groupby("Competenza")["AbsLoading"].idxmax()
    dominant = df.loc[idx].reset_index(drop=True)

    # Ordina per fattore e loading assoluto
    dominant = dominant.sort_values(["Component", "AbsLoading"], ascending=[True, False]).reset_index(drop=True)
    return dominant


# -------------------------------
# 4) Helper end-to-end: EFA + dominante
# -------------------------------
def run_efa_with_assignment(df_raw: pd.DataFrame) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """
    Esegue EFA e restituisce:
      - dict risultato EFA (come run_efa)
      - dominant assignment (Competenza -> fattore dominante)
    """
    efa_out = run_efa(df_raw)
    dominant = assign_dominant_factor(efa_out["loadings"])
    return efa_out, dominant


from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd

from sklearn.impute import SimpleImputer
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

try:
    import umap
except Exception:
    umap = None


def _get_feature_matrix(df_dims: pd.DataFrame, dim_order: List[str]) -> Tuple[np.ndarray, List[str]]:
    cols = [c for c in dim_order if c in df_dims.columns]
    X = df_dims[cols].astype(float).values
    return X, cols


def _choose_k_by_bic(Xz: np.ndarray, k_min: int = 2, k_max: int = 8, random_state: int = 42) -> pd.DataFrame:
    rows = []
    n = len(Xz)
    if n < 2:
        return pd.DataFrame({"K": [1], "BIC": [0.0]})
    k_max = min(k_max, max(2, n - 1))
    for k in range(max(2, k_min), k_max + 1):
        gmm = GaussianMixture(n_components=k, covariance_type="full", random_state=random_state, n_init=5)
        gmm.fit(Xz)
        rows.append({"K": k, "BIC": gmm.bic(Xz)})
    return pd.DataFrame(rows)


def _fit_gmm(Xz: np.ndarray, k: int, random_state: int = 42) -> GaussianMixture:
    gmm = GaussianMixture(n_components=k, covariance_type="full", random_state=random_state, n_init=10)
    gmm.fit(Xz)
    return gmm


def _compute_centroids(df_dims: pd.DataFrame, labels: np.ndarray, dim_cols: List[str]) -> pd.DataFrame:
    tmp = df_dims.loc[:, ["ID", "Nome", "Cognome", "Struttura"] + dim_cols].copy()
    tmp["_cluster"] = labels
    cent = tmp.groupby("_cluster")[dim_cols].mean().reset_index()
    cent["_cluster"] = cent["_cluster"].astype(int)
    cent = cent.sort_values("_cluster").reset_index(drop=True)
    cent.rename(columns={"_cluster": "Cluster"}, inplace=True)
    cent["Cluster"] = cent["Cluster"] + 1
    return cent


def _probs_dataframe(df_dims: pd.DataFrame, probs: np.ndarray) -> pd.DataFrame:
    k = probs.shape[1]
    meta = df_dims[["ID", "Nome", "Cognome", "Struttura"]].reset_index(drop=True).copy()
    for j in range(k):
        meta[f"Cluster {j+1}"] = probs[:, j] * 100.0
    return meta


def _umap_3d(Xz: np.ndarray, labels: np.ndarray, random_state: int = 42) -> pd.DataFrame:
    if umap is not None and len(Xz) >= 5:
        reducer = umap.UMAP(n_components=3, n_neighbors=min(15, len(Xz)-1), min_dist=0.1, random_state=random_state)
        emb = reducer.fit_transform(Xz)
    else:
        emb = np.zeros((len(Xz), 3))
        if Xz.shape[1] >= 1:
            emb[:, 0] = Xz[:, 0]
        if Xz.shape[1] >= 2:
            emb[:, 1] = Xz[:, 1]
        if Xz.shape[1] >= 3:
            emb[:, 2] = Xz[:, 2]
    df = pd.DataFrame(emb, columns=["x", "y", "z"])
    df["Cluster"] = labels + 1
    return df


def run_clustering(df_dims: pd.DataFrame, dim_order: List[str], k_min: int = 2, k_max: int = 8, random_state: int = 42) -> Dict[str, Any]:
    X, dim_cols = _get_feature_matrix(df_dims, dim_order)
    if len(dim_cols) == 0:
        raise ValueError("Nessuna colonna dimensionale disponibile per il clustering.")
    if len(df_dims) < 2:
        raise ValueError("Servono almeno 2 osservazioni per il clustering.")

    imp = SimpleImputer(strategy="mean")
    X_imp = imp.fit_transform(X)

    scaler = StandardScaler()
    Xz = scaler.fit_transform(X_imp)

    if len(df_dims) == 2:
        k_opt = 2
        bic_table = pd.DataFrame({"K": [2], "BIC": [0.0]})
    else:
        bic_table = _choose_k_by_bic(Xz, k_min=k_min, k_max=k_max, random_state=random_state)
        k_opt = int(bic_table.loc[bic_table["BIC"].idxmin(), "K"])

    gmm = _fit_gmm(Xz, k_opt, random_state=random_state)
    probs = gmm.predict_proba(Xz)
    labels = gmm.predict(Xz)
    labels_series = pd.Series(labels + 1, name="Cluster")

    probs_df = _probs_dataframe(df_dims, probs)
    centroids_df = _compute_centroids(df_dims, labels, dim_cols)
    embedding_3d = _umap_3d(Xz, labels, random_state=random_state)

    return {
        "k_opt": k_opt,
        "bic_table": bic_table,
        "probs_df": probs_df,
        "labels": labels_series,
        "centroids": centroids_df,
        "embedding_3d": embedding_3d,
        "dim_cols": dim_cols,
    }


def best_for_cluster(probs_df: pd.DataFrame, cluster_name: str, top_n: int = 20) -> pd.DataFrame:
    if cluster_name not in probs_df.columns:
        raise ValueError(f"Colonna '{cluster_name}' non trovata in probs_df.")
    out = probs_df[["ID", "Nome", "Cognome", "Struttura", cluster_name]].copy()
    out = out.sort_values(cluster_name, ascending=False).head(top_n).reset_index(drop=True)
    out.rename(columns={cluster_name: "Score Cluster (0–100)"}, inplace=True)
    return out

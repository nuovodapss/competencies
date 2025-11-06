import pandas as pd
import numpy as np
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from utils.data_loader import prepare_dataframe


def varimax(Phi, gamma = 1.0, q = 20, tol = 1e-6):
    p,k = Phi.shape
    R = np.eye(k)
    d=0
    for i in range(q):
        d_old = d
        Lambda = np.dot(Phi, R)
        u,s,vh = np.linalg.svd(np.dot(Phi.T, np.asarray(Lambda)**3 - (gamma/p) *
                            np.dot(Lambda, np.diag(np.diag(np.dot(Lambda.T,Lambda))))))
        R = np.dot(u,vh)
        d = np.sum(s)
        if d_old!=0 and d/d_old < 1 + tol: break
    return np.dot(Phi, R)


def run_pca(df_raw: pd.DataFrame):

    # recode competenze e standardizzazione 0-100
    df_recoded, _ = prepare_dataframe(df_raw)

    # competenze => dalla quinta colonna in poi
# competenze dalla 5ª colonna
comp_cols = df_recoded.columns[4:]

# cast a float e IMPUTAZIONE: NaN -> 1 (Novizio)
df_comp = df_recoded[comp_cols].astype(float).fillna(1.0)

# matrice per PCA
X = df_comp.values


    # standard scaler z score
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)

    # PCA full
    pca = PCA()
    pca.fit(Xs)

    eigvals = pca.explained_variance_

    # Kaiser criterion >1
    kaiser_mask = eigvals > 1.0
    n_comp = max(1, np.sum(kaiser_mask))

    # rifit PCA con num components kaiser
    pca = PCA(n_components=n_comp)
    scores = pca.fit_transform(Xs)

    # varimax rotation
    rotated_loadings = varimax(pca.components_.T).T

    # dataframe loadings per componente
    load_df = []
    for i in range(n_comp):
        comp_name = f"Component_{i+1}"
        tmp = pd.DataFrame({
            "Competenza": comp_cols,
            "Loading": rotated_loadings[i]
        }).assign(Component=comp_name)
        load_df.append(tmp)
    loadings_df = pd.concat(load_df, ignore_index=True)

    # var explained table
    var_expl = pd.DataFrame({
        "Component":[f"Component_{i+1}" for i in range(n_comp)],
        "ExplainedVariance": pca.explained_variance_ratio_
    })

    # component scores per ID → da usare nelle altre pagine
    scores_df = pd.concat([
        df_recoded.iloc[:, :4].reset_index(drop=True),
        pd.DataFrame(scores, columns=[f"Component_{i+1}" for i in range(n_comp)])
    ], axis=1)

    return {
        "n_components": n_comp,
        "explained_variance": var_expl,
        "loadings": loadings_df,
        "scores": scores_df
    }

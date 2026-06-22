"""LCCDE multiclasse (Leader Class and Confidence Decision Ensemble) sobre SOME/IP.

Reimplementação fiel do algoritmo de Yang et al. (GLOBECOM 2022), porém **vetorizada**
(o original itera amostra a amostra — inviável para milhões de pacotes).

Ideia:
  1) treina 3 base learners: LightGBM, XGBoost, CatBoost;
  2) para cada classe, o "modelo-líder" é o que tem maior F1 naquela classe (validação);
  3) na predição, combina os 3 por regras de líder-de-classe + confiança.

Regras (idênticas ao original), com m1=LGBM, m2=XGB, m3=CatBoost e pred_i/conf_i por amostra:
  - se os 3 predizem igual -> essa classe;
  - se 2 concordam e 1 difere -> usa a predição do MODELO-LÍDER da classe majoritária;
  - se os 3 diferem -> dentre os modelos cujo "predito" tem ele próprio como líder, se houver
    exatamente 1, usa-o; senão usa o de maior confiança.

Split 70/30; líderes escolhidos numa validação separada do treino (sem olhar o teste).
Reproduzir: python src/lccde.py
"""
from __future__ import annotations

import json
import os
import time

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from lightgbm import LGBMClassifier
from xgboost import XGBClassifier
from catboost import CatBoostClassifier

CLASSES = ["normal", "dos", "fuzzy", "mitm_single", "mitm_multi"]
N = len(CLASSES)
SEED = 0
TRAIN_CAP = 3_000_000   # subamostra estratificada do treino (CatBoost em 10M é caro)
FIGDIR = "results/figuras"


def load():
    X = np.load("data/ours/X.npz")["a"]
    y = np.load("data/ours/y_multi.npz")["a"]
    return X, y


def strat_subsample(X, y, cap, rng):
    if len(y) <= cap:
        return X, y
    idx = []
    for c in range(N):
        ci = np.where(y == c)[0]
        k = max(1, int(round(cap * len(ci) / len(y))))
        idx.append(rng.choice(ci, min(k, len(ci)), replace=False))
    idx = np.concatenate(idx)
    rng.shuffle(idx)
    return X[idx], y[idx]


def train_bases(X_tr, y_tr):
    t = time.time()
    lg = LGBMClassifier(n_estimators=300, num_leaves=64, learning_rate=0.1, n_jobs=-1, verbose=-1)
    lg.fit(X_tr, y_tr)
    print(f"  LightGBM treinado ({time.time()-t:.0f}s)")
    t = time.time()
    xg = XGBClassifier(objective="multi:softprob", num_class=N, n_estimators=300, max_depth=8,
                       learning_rate=0.3, tree_method="hist", n_jobs=-1, eval_metric="mlogloss")
    xg.fit(X_tr, y_tr)
    print(f"  XGBoost treinado ({time.time()-t:.0f}s)")
    t = time.time()
    cb = CatBoostClassifier(iterations=300, depth=8, learning_rate=0.3, verbose=0,
                            boosting_type="Plain", thread_count=-1)
    cb.fit(X_tr, y_tr)
    print(f"  CatBoost treinado ({time.time()-t:.0f}s)")
    return lg, xg, cb


def leaders(models, X_val, y_val):
    """Modelo-líder por classe = maior F1 por classe na validação. Retorna array (N,) com
    índice do modelo (0=LGBM,1=XGB,2=CatBoost) e os F1 de cada base."""
    f1s = []
    for m in models:
        yp = np.asarray(m.predict(X_val)).ravel().astype(int)
        f1s.append(f1_score(y_val, yp, average=None, labels=range(N)))
    f1s = np.array(f1s)            # (3, N)
    return f1s.argmax(axis=0), f1s  # (N,), (3,N)


def lccde_predict(models, leader, X):
    """Decisão LCCDE vetorizada. `leader` é (N,) com o índice do modelo-líder por classe."""
    # probas e predições dos 3 modelos
    P = np.stack([np.asarray(m.predict_proba(X)) for m in models], axis=0)  # (3, M, N)
    preds = P.argmax(axis=2).T        # (M, 3)
    confs = P.max(axis=2).T           # (M, 3)
    M = preds.shape[0]
    p1, p2, p3 = preds[:, 0], preds[:, 1], preds[:, 2]

    all_equal = (p1 == p2) & (p2 == p3)
    all_diff = (p1 != p2) & (p2 != p3) & (p1 != p3)
    two_equal = ~all_equal & ~all_diff

    y = np.empty(M, dtype=int)

    # caso 1: todos iguais
    y[all_equal] = p1[all_equal]

    # caso 3: dois iguais -> líder da classe majoritária faz a predição
    if two_equal.any():
        # classe majoritária n
        n = np.where(p1 == p2, p1, np.where(p1 == p3, p1, p2))
        leader_model = leader[n]                       # (M,) índice do modelo-líder de n
        # predição do modelo-líder para essas amostras
        y_two = preds[np.arange(M), leader_model]
        y[two_equal] = y_two[two_equal]

    # caso 2: todos diferentes
    if all_diff.any():
        leader_of_pred = leader[preds]                 # (M,3) líder de cada classe predita
        self_leader = leader_of_pred == np.array([0, 1, 2])  # (M,3) modelo i é líder do que predisse
        count = self_leader.sum(axis=1)                # (M,)
        # default: classe do modelo de maior confiança
        best_conf = confs.argmax(axis=1)
        y_diff = preds[np.arange(M), best_conf]
        # se exatamente 1 self-leader, usa a predição desse modelo
        one = (count == 1)
        sl_idx = self_leader.argmax(axis=1)            # índice do (primeiro) self-leader
        y_diff_one = preds[np.arange(M), sl_idx]
        y_diff = np.where(one, y_diff_one, y_diff)
        y[all_diff] = y_diff[all_diff]
    return y


def plot_confusion(cm, path, title):
    cmn = cm / cm.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(cmn, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(N)); ax.set_yticks(range(N))
    ax.set_xticklabels(CLASSES, rotation=45, ha="right"); ax.set_yticklabels(CLASSES)
    ax.set_xlabel("Predito"); ax.set_ylabel("Verdadeiro"); ax.set_title(title)
    for i in range(N):
        for j in range(N):
            ax.text(j, i, f"{cmn[i,j]*100:.1f}\n({cm[i,j]:,})", ha="center", va="center",
                    fontsize=7, color="white" if cmn[i, j] > 0.5 else "black")
    fig.colorbar(im, fraction=0.046, pad=0.04)
    plt.tight_layout(); plt.savefig(path, dpi=130); plt.close()


def main():
    os.makedirs(FIGDIR, exist_ok=True)
    rng = np.random.RandomState(SEED)
    X, y = load()
    X_tr_full, X_te, y_tr_full, y_te = train_test_split(
        X, y, test_size=0.30, random_state=SEED, stratify=y)
    # subamostra de treino (CatBoost) + validação para escolher líderes
    X_tr_s, y_tr_s = strat_subsample(X_tr_full, y_tr_full, TRAIN_CAP, rng)
    X_tr, X_val, y_tr, y_val = train_test_split(
        X_tr_s, y_tr_s, test_size=0.20, random_state=SEED, stratify=y_tr_s)
    print(f"treino={len(y_tr):,}  val={len(y_val):,}  teste={len(y_te):,}")

    print("treinando base learners...")
    lg, xg, cb = train_bases(X_tr, y_tr)
    models = [lg, xg, cb]

    leader, f1s = leaders(models, X_val, y_val)
    print("\nF1 por classe (validação):")
    for mi, name in enumerate(["LightGBM", "XGBoost", "CatBoost"]):
        print(f"  {name:10}", {CLASSES[c]: round(float(f1s[mi, c]), 4) for c in range(N)})
    print("modelo-líder por classe:",
          {CLASSES[c]: ["LightGBM", "XGBoost", "CatBoost"][leader[c]] for c in range(N)})

    print("\npredizendo LCCDE no teste...")
    t = time.time()
    y_pred = lccde_predict(models, leader, X_te)
    print(f"  predição em {time.time()-t:.0f}s")

    rep = classification_report(y_te, y_pred, target_names=CLASSES, digits=4, output_dict=True)
    print("\n== LCCDE — métricas por classe ==")
    for c in CLASSES:
        r = rep[c]
        print(f"  {c:12} P={r['precision']:.4f} R={r['recall']:.4f} F1={r['f1-score']:.4f}")
    print(f"  accuracy={rep['accuracy']:.4f}  macro-F1={rep['macro avg']['f1-score']:.4f}  "
          f"weighted-F1={rep['weighted avg']['f1-score']:.4f}")

    # base models sozinhos no teste (para comparação)
    print("\n== Base learners sozinhos (macro-F1 no teste) ==")
    base_rep = {}
    for m, name in zip(models, ["LightGBM", "XGBoost", "CatBoost"]):
        yp = np.asarray(m.predict(X_te)).ravel().astype(int)
        br = classification_report(y_te, yp, target_names=CLASSES, digits=4, output_dict=True)
        base_rep[name] = br
        print(f"  {name:10} acc={br['accuracy']:.4f} macro-F1={br['macro avg']['f1-score']:.4f} "
              f"| F1: " + " ".join(f"{c}={br[c]['f1-score']:.3f}" for c in CLASSES))

    cm = confusion_matrix(y_te, y_pred)
    plot_confusion(cm, f"{FIGDIR}/matriz-confusao-lccde.png", "Matriz de Confusão — LCCDE")

    json.dump({"lccde": rep, "base": base_rep,
               "leader": {CLASSES[c]: int(leader[c]) for c in range(N)},
               "f1_val": f1s.tolist(), "confusion_matrix": cm.tolist(), "classes": CLASSES},
              open("results/lccde.json", "w"), indent=2)
    print("\n-> results/lccde.json e results/figuras/matriz-confusao-lccde.png")


if __name__ == "__main__":
    main()

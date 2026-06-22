"""IDS multiclasse com XGBoost sobre as features SOME/IP que extraímos.

5 classes: normal, dos, fuzzy, mitm_single, mitm_multi (rótulos de src/extract.py).
Split 70/30 estratificado. Gera: métricas por classe, matriz de confusão e curvas ROC/PR
(one-vs-rest). Figuras em results/figuras/, métricas em results/multiclass.json.

Reproduzir: python src/multiclass_xgb.py
"""
from __future__ import annotations

import json
import os

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.metrics import (classification_report, confusion_matrix,
                             roc_curve, auc, precision_recall_curve,
                             average_precision_score)
from sklearn.preprocessing import label_binarize
from xgboost import XGBClassifier

CLASSES = ["normal", "dos", "fuzzy", "mitm_single", "mitm_multi"]
N_CLASSES = len(CLASSES)
SEED = 0
FIGDIR = "results/figuras"


def load():
    X = np.load("data/ours/X.npz")["a"]
    y = np.load("data/ours/y_multi.npz")["a"]
    return X, y


def plot_confusion(cm, path):
    cmn = cm / cm.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(cmn, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(N_CLASSES)); ax.set_yticks(range(N_CLASSES))
    ax.set_xticklabels(CLASSES, rotation=45, ha="right"); ax.set_yticklabels(CLASSES)
    ax.set_xlabel("Predito"); ax.set_ylabel("Verdadeiro")
    ax.set_title("Matriz de Confusão (normalizada por linha)")
    for i in range(N_CLASSES):
        for j in range(N_CLASSES):
            ax.text(j, i, f"{cmn[i,j]*100:.1f}\n({cm[i,j]:,})", ha="center", va="center",
                    fontsize=7, color="white" if cmn[i, j] > 0.5 else "black")
    fig.colorbar(im, fraction=0.046, pad=0.04)
    plt.tight_layout(); plt.savefig(path, dpi=130); plt.close()


def plot_roc_pr(y_test, proba):
    yb = label_binarize(y_test, classes=range(N_CLASSES))
    # ROC
    fig, ax = plt.subplots(figsize=(7, 6))
    rocaucs = {}
    for i, name in enumerate(CLASSES):
        fpr, tpr, _ = roc_curve(yb[:, i], proba[:, i])
        a = auc(fpr, tpr); rocaucs[name] = float(a)
        step = max(len(fpr) // 2000, 1)
        ax.plot(fpr[::step], tpr[::step], lw=1.6, label=f"{name} (AUC={a:.3f})")
    ax.plot([0, 1], [0, 1], "k--", lw=0.7)
    ax.set_xlabel("Falso Positivo"); ax.set_ylabel("Verdadeiro Positivo")
    ax.set_title("Curvas ROC (one-vs-rest)"); ax.legend(loc="lower right", fontsize=8)
    plt.tight_layout(); plt.savefig(f"{FIGDIR}/roc.png", dpi=130); plt.close()
    # PR
    fig, ax = plt.subplots(figsize=(7, 6))
    praucs = {}
    for i, name in enumerate(CLASSES):
        prec, rec, _ = precision_recall_curve(yb[:, i], proba[:, i])
        ap = average_precision_score(yb[:, i], proba[:, i]); praucs[name] = float(ap)
        step = max(len(rec) // 2000, 1)
        ax.plot(rec[::step], prec[::step], lw=1.6, label=f"{name} (AP={ap:.3f})")
    ax.set_xlabel("Recall"); ax.set_ylabel("Precisão")
    ax.set_title("Curvas Precisão-Recall (one-vs-rest)"); ax.legend(loc="lower left", fontsize=8)
    plt.tight_layout(); plt.savefig(f"{FIGDIR}/pr.png", dpi=130); plt.close()
    return rocaucs, praucs


def main():
    os.makedirs(FIGDIR, exist_ok=True)
    X, y = load()
    print(f"dados: {X.shape}  classes={np.bincount(y).tolist()}")

    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.30, random_state=SEED, stratify=y)
    print(f"treino={X_tr.shape[0]:,}  teste={X_te.shape[0]:,}")

    clf = XGBClassifier(
        objective="multi:softprob", num_class=N_CLASSES,
        n_estimators=300, max_depth=8, learning_rate=0.3,
        tree_method="hist", max_bin=256, n_jobs=-1, eval_metric="mlogloss")
    print("treinando XGBoost multiclasse...")
    clf.fit(X_tr, y_tr)

    proba = clf.predict_proba(X_te)
    y_pred = proba.argmax(axis=1)

    rep = classification_report(y_te, y_pred, target_names=CLASSES,
                                digits=4, output_dict=True)
    print("\n== Métricas por classe (precisão / recall / F1) ==")
    for c in CLASSES:
        r = rep[c]
        print(f"  {c:12} P={r['precision']:.4f} R={r['recall']:.4f} F1={r['f1-score']:.4f}  (n={int(r['support']):,})")
    print(f"  accuracy={rep['accuracy']:.4f}  macro-F1={rep['macro avg']['f1-score']:.4f}  "
          f"weighted-F1={rep['weighted avg']['f1-score']:.4f}")

    cm = confusion_matrix(y_te, y_pred)
    plot_confusion(cm, f"{FIGDIR}/matriz-confusao.png")
    rocaucs, praucs = plot_roc_pr(y_te, proba)
    print("\nROC-AUC:", {k: round(v, 4) for k, v in rocaucs.items()})
    print("PR-AUC :", {k: round(v, 4) for k, v in praucs.items()})

    json.dump({"report": rep, "roc_auc": rocaucs, "pr_auc": praucs,
               "confusion_matrix": cm.tolist(), "classes": CLASSES},
              open("results/multiclass.json", "w"), indent=2)
    print("\n-> results/multiclass.json  e  results/figuras/*.png")


if __name__ == "__main__":
    main()

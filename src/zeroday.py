"""Experimento de zero-day (Fase 4) — leave-one-attack-out sobre as features SOME/IP.

Usa os rótulos MULTICLASSE que extraímos (Kim só liberou binário). Dois detectores:

  1) Novelty k-means (estilo MTH-IDS): treina SÓ no tráfego normal; pontuação = distância ao
     centróide mais próximo; limiar calibrado para ~0,5% de falso-positivo no normal. Nunca vê
     ataque -> mede detecção genuína de desconhecidos. Recall por tipo de ataque.

  2) XGBoost binário leave-one-attack-out: para cada tipo T, treina em normal + os OUTROS
     ataques (T fica de fora) e mede o recall em T (o "zero-day") vs. nos ataques conhecidos.
     Mostra o quanto a detecção supervisionada *transfere* para um ataque nunca visto.

Subamostragem para tratabilidade (14M linhas). Resultados em results/zeroday.*.
"""
from __future__ import annotations

import json
import os

import numpy as np
from sklearn.cluster import MiniBatchKMeans

ATTACKS = {1: "dos", 2: "fuzzy", 3: "mitm_single", 4: "mitm_multi"}
SEED = 0
N_NORMAL = 500_000
N_ATK = 150_000      # por tipo
KM_CLUSTERS = 128
FPR_TARGET = 0.5     # % de falso-positivo alvo p/ calibrar o limiar


def _split(idx, rng, frac=0.7):
    rng.shuffle(idx)
    cut = int(len(idx) * frac)
    return idx[:cut], idx[cut:]


def load():
    X = np.load("data/ours/X.npz")["a"]
    ym = np.load("data/ours/y_multi.npz")["a"]
    return X, ym


def subsample(ym, rng):
    """Índices treino/teste por classe (normal e cada ataque)."""
    pools = {}
    for cls, cap in [(0, N_NORMAL)] + [(a, N_ATK) for a in ATTACKS]:
        idx = np.where(ym == cls)[0]
        if len(idx) > cap:
            idx = rng.choice(idx, cap, replace=False)
        pools[cls] = _split(idx.copy(), rng)
    return pools     # cls -> (train_idx, test_idx)


def novelty_kmeans(X, pools):
    """Detector de anomalia treinado só no normal; recall por tipo de ataque."""
    ntr, nte = pools[0]
    km = MiniBatchKMeans(n_clusters=KM_CLUSTERS, random_state=SEED, n_init=3,
                         batch_size=4096).fit(X[ntr])

    def dist(rows):
        return km.transform(X[rows]).min(axis=1)

    d_tr = dist(ntr)
    thr = np.percentile(d_tr, 100 - FPR_TARGET)
    res = {"fpr_normal": float(np.mean(dist(nte) > thr) * 100)}
    for a, name in ATTACKS.items():
        _, ate = pools[a]
        res[name] = float(np.mean(dist(ate) > thr) * 100)
    res["threshold"] = float(thr)
    return res


def supervised_loao(X, pools):
    """XGBoost binário, deixando um ataque de fora do treino (zero-day)."""
    from xgboost import XGBClassifier
    ntr, nte = pools[0]
    out = {}
    for T, tname in ATTACKS.items():
        known = [a for a in ATTACKS if a != T]
        tr_idx = np.concatenate([ntr] + [pools[a][0] for a in known])
        ytr = np.concatenate([np.zeros(len(ntr))] +
                             [np.ones(len(pools[a][0])) for a in known])
        npos = int(ytr.sum()); nneg = len(ytr) - npos
        clf = XGBClassifier(n_estimators=200, max_depth=6, learning_rate=0.3,
                            tree_method="hist", n_jobs=-1,
                            scale_pos_weight=nneg / max(npos, 1), eval_metric="logloss")
        clf.fit(X[tr_idx], ytr)

        # zero-day: recall no ataque retido T
        zte = pools[T][1]
        rec_zero = float(clf.predict(X[zte]).mean() * 100)
        # conhecidos: recall nos ataques vistos (teste)
        kte = np.concatenate([pools[a][1] for a in known])
        rec_known = float(clf.predict(X[kte]).mean() * 100)
        fpr = float(clf.predict(X[nte]).mean() * 100)
        out[tname] = {"zeroday_recall": rec_zero, "known_recall": rec_known, "fpr": fpr}
    return out


def main():
    os.makedirs("results", exist_ok=True)
    rng = np.random.RandomState(SEED)
    X, ym = load()
    pools = subsample(ym, rng)
    sizes = {("normal" if c == 0 else ATTACKS[c]): (len(tr), len(te))
             for c, (tr, te) in pools.items()}
    print("amostras (treino,teste):", sizes)

    print("\n[1] Novelty k-means (treino só no normal) ...")
    nov = novelty_kmeans(X, pools)
    print(f"  FPR normal = {nov['fpr_normal']:.2f}%  (limiar p/ alvo {FPR_TARGET}%)")
    for a in ATTACKS.values():
        print(f"  recall {a:12} = {nov[a]:5.1f}%")

    print("\n[2] XGBoost leave-one-attack-out ...")
    sup = supervised_loao(X, pools)
    print(f"  {'held-out (zero-day)':20} {'recall zero-day':>15} {'recall conhecidos':>18} {'FPR':>7}")
    for t, r in sup.items():
        print(f"  {t:20} {r['zeroday_recall']:14.1f}% {r['known_recall']:17.1f}% {r['fpr']:6.2f}%")

    json.dump({"novelty_kmeans": nov, "supervised_loao": sup, "sizes": sizes},
              open("results/zeroday.json", "w"), indent=2)
    print("\n-> results/zeroday.json")


if __name__ == "__main__":
    main()

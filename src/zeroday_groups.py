"""Compara zero-day (leave-one-attack-out) com 3 grupos de features, para decidir
o que ajuda o desconhecido — e o que só memoriza ataque conhecido.

Grupos (sobre data/ours_ext, 21 features):
  (a) kim12       : os 12 fiéis ao Kim (conteúdo/timing/tamanho)
  (b) content_ext : kim12 + repeat_rate, someip_len, l4_len, src_payload_div
                    (comportamentais genéricas, sem ler identificador de header)
  (c) full        : todas as 21 (+ src_pkt_rate e as de header: is_sd, src_service_div,
                    is_relay, src_clientid_div)

Para cada grupo, XGBoost binário leave-one-attack-out: treina em normal + outros ataques,
mede recall no ataque retido (zero-day), no conhecido e o FPR no normal.

Reproduzir: python src/zeroday_groups.py
"""
from __future__ import annotations

import json
import os
import numpy as np
from xgboost import XGBClassifier

ATTACKS = {1: "dos", 2: "fuzzy", 3: "mitm_single", 4: "mitm_multi"}
SEED = 0
N_NORMAL = 500_000
N_ATK = 150_000

# índices em FEATURE_NAMES (data/ours_ext/feature_names.json)
KIM12 = list(range(12))
CONTENT_EXT = KIM12 + [12, 13, 14, 16]          # +repeat_rate, someip_len, l4_len, src_payload_div
FULL = list(range(21))
GROUPS = {"kim12": KIM12, "content_ext": CONTENT_EXT, "full": FULL}


def load():
    X = np.load("data/ours_ext/X.npz")["a"]
    ym = np.load("data/ours_ext/y_multi.npz")["a"]
    names = json.load(open("data/ours_ext/feature_names.json"))
    return X, ym, names


def subsample(ym, rng):
    pools = {}
    for cls, cap in [(0, N_NORMAL)] + [(a, N_ATK) for a in ATTACKS]:
        idx = np.where(ym == cls)[0]
        if len(idx) > cap:
            idx = rng.choice(idx, cap, replace=False)
        rng.shuffle(idx)
        cut = int(len(idx) * 0.7)
        pools[cls] = (idx[:cut], idx[cut:])
    return pools


def loao(X, pools):
    ntr, nte = pools[0]
    out = {}
    for T, tname in ATTACKS.items():
        known = [a for a in ATTACKS if a != T]
        tr = np.concatenate([ntr] + [pools[a][0] for a in known])
        ytr = np.concatenate([np.zeros(len(ntr))] + [np.ones(len(pools[a][0])) for a in known])
        npos = int(ytr.sum()); nneg = len(ytr) - npos
        clf = XGBClassifier(n_estimators=200, max_depth=6, learning_rate=0.3,
                            tree_method="hist", n_jobs=-1,
                            scale_pos_weight=nneg / max(npos, 1), eval_metric="logloss")
        clf.fit(X[tr], ytr)
        rec_zero = float(clf.predict(X[pools[T][1]]).mean() * 100)
        kte = np.concatenate([pools[a][1] for a in known])
        rec_known = float(clf.predict(X[kte]).mean() * 100)
        fpr = float(clf.predict(X[nte]).mean() * 100)
        out[tname] = {"zeroday": rec_zero, "known": rec_known, "fpr": fpr}
    return out


def main():
    os.makedirs("results", exist_ok=True)
    rng = np.random.RandomState(SEED)
    X, ym, names = load()
    pools = subsample(ym, rng)
    allres = {}
    for gname, cols in GROUPS.items():
        print(f"\n===== grupo {gname} ({len(cols)} features) =====")
        res = loao(X[:, cols], pools)
        allres[gname] = res
        print(f"  {'held-out':14}{'zero-day':>10}{'conhecido':>12}{'FPR':>8}")
        zsum = 0
        for t, r in res.items():
            print(f"  {t:14}{r['zeroday']:9.1f}%{r['known']:11.1f}%{r['fpr']:7.2f}%")
            zsum += r["zeroday"]
        print(f"  média zero-day recall: {zsum/len(res):.1f}%")
    json.dump(allres, open("results/zeroday_groups.json", "w"), indent=2)

    print("\n===== RESUMO (média de recall zero-day por grupo) =====")
    for g, res in allres.items():
        m = np.mean([r["zeroday"] for r in res.values()])
        print(f"  {g:14} {m:5.1f}%")
    print("\n-> results/zeroday_groups.json")


if __name__ == "__main__":
    main()

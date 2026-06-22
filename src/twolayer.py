"""IDS de duas camadas para SOME/IP:

  Camada 1 (REGRAS) — sinais de header/identificador como limiares determinísticos,
    aprendidos do tráfego benigno (whitelist/percentil). Deployável e interpretável.
    R_relay   : is_relay == 1 (service 0x100B ou serviço fora do conjunto benigno)
    R_flood   : src_pkt_rate acima do percentil 99,9 do benigno
    R_svcdiv  : src_service_div acima do percentil 99,9 do benigno (fuzzing de IDs)
    R_cid     : src_clientid_div > 1 (impersonação por client_id)

  Camada 2 (ML content-only) — XGBoost sobre as features content_ext (sem header),
    que generalizam melhor para o desconhecido (ver relatorio-grupos-features).

  Decisão final: ataque se a Camada 1 dispara OU a Camada 2 sinaliza.

Avalia em dois regimes: in-scope (todos os ataques conhecidos) e zero-day
(leave-one-attack-out). Compara regras-só, ML-só e combinado.
Reproduzir: python src/twolayer.py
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

# colunas (data/ours_ext/feature_names.json)
CONTENT_EXT = list(range(12)) + [12, 13, 14, 16]   # camada 2 (sem header)


def load():
    X = np.load("data/ours_ext/X.npz")["a"]
    ym = np.load("data/ours_ext/y_multi.npz")["a"]
    R = np.load("data/ours_ext/rules.npz")["a"]      # camada 1: flags de protocolo (N,4)
    rules_or = (R.sum(axis=1) > 0).astype(int)
    return X, ym, rules_or


def train_ml(X, tr_idx, ytr):
    npos = int(ytr.sum()); nneg = len(ytr) - npos
    clf = XGBClassifier(n_estimators=200, max_depth=6, learning_rate=0.3,
                        tree_method="hist", n_jobs=-1,
                        scale_pos_weight=nneg / max(npos, 1), eval_metric="logloss")
    clf.fit(X[np.ix_(tr_idx, CONTENT_EXT)], ytr)
    return clf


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


def recall(pred, idx):
    return float(pred[idx].mean() * 100) if len(idx) else 0.0


def main():
    os.makedirs("results", exist_ok=True)
    rng = np.random.RandomState(SEED)
    X, ym, rules_or = load()
    pools = subsample(ym, rng)
    ntr, nte = pools[0]

    # índices de teste por classe
    test_idx = {c: pools[c][1] for c in [0] + list(ATTACKS)}

    # ---------- Camada 1: regras determinísticas pré-computadas ----------
    def rules_on(idx):
        return rules_or[idx]

    results = {}

    # ============ REGIME A: in-scope ============
    print("\n===== A) IN-SCOPE (todos os ataques conhecidos) =====")
    tr_all = np.concatenate([ntr] + [pools[a][0] for a in ATTACKS])
    ytr_all = np.concatenate([np.zeros(len(ntr))] + [np.ones(len(pools[a][0])) for a in ATTACKS])
    ml = train_ml(X, tr_all, ytr_all)

    inscope = {}
    print(f"  {'sistema':10} " + " ".join(f"{ATTACKS[a]:>11}" for a in ATTACKS) + f"{'FPR':>8}")
    for sysname in ["regras", "ml", "combinado"]:
        rec = {}
        fpr_pred_normal = None
        for c in [0] + list(ATTACKS):
            idx = test_idx[c]
            r = rules_on(idx)
            m = ml.predict(X[np.ix_(idx, CONTENT_EXT)])
            if sysname == "regras":
                pred = r
            elif sysname == "ml":
                pred = m
            else:
                pred = ((r + m) > 0).astype(int)
            if c == 0:
                fpr_pred_normal = float(pred.mean() * 100)
            else:
                rec[ATTACKS[c]] = float(pred.mean() * 100)
        inscope[sysname] = {"recall": rec, "fpr": fpr_pred_normal}
        print(f"  {sysname:10} " + " ".join(f"{rec[ATTACKS[a]]:10.1f}%" for a in ATTACKS) +
              f"{fpr_pred_normal:7.2f}%")
    results["inscope"] = inscope

    # ============ REGIME B: zero-day (leave-one-attack-out) ============
    print("\n===== B) ZERO-DAY (leave-one-attack-out) =====")
    print(f"  {'held-out':12}{'regras':>9}{'ml':>9}{'combinado':>11}{'FPR comb':>9}")
    zd = {}
    for T, tname in ATTACKS.items():
        known = [a for a in ATTACKS if a != T]
        tr = np.concatenate([ntr] + [pools[a][0] for a in known])
        ytr = np.concatenate([np.zeros(len(ntr))] + [np.ones(len(pools[a][0])) for a in known])
        mlz = train_ml(X, tr, ytr)
        idxT = pools[T][1]
        r = rules_on(idxT)
        m = mlz.predict(X[np.ix_(idxT, CONTENT_EXT)])
        comb = ((r + m) > 0).astype(int)
        # FPR combinado no normal de teste
        rn = rules_on(nte)
        mn = mlz.predict(X[np.ix_(nte, CONTENT_EXT)])
        fpr = float(((rn + mn) > 0).mean() * 100)
        zd[tname] = {"regras": float(r.mean()*100), "ml": float(m.mean()*100),
                     "combinado": float(comb.mean()*100), "fpr": fpr}
        print(f"  {tname:12}{zd[tname]['regras']:8.1f}%{zd[tname]['ml']:8.1f}%"
              f"{zd[tname]['combinado']:10.1f}%{fpr:8.2f}%")
    results["zeroday"] = zd
    print(f"\n  média zero-day recall — regras:{np.mean([v['regras'] for v in zd.values()]):.1f}% "
          f"ml:{np.mean([v['ml'] for v in zd.values()]):.1f}% "
          f"combinado:{np.mean([v['combinado'] for v in zd.values()]):.1f}%")

    json.dump(results, open("results/twolayer.json", "w"), indent=2)
    print("\n-> results/twolayer.json")


if __name__ == "__main__":
    main()

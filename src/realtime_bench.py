"""Avaliação de execução em tempo real do modelo unificado (multiclasse content_ext).

Mede, no modelo treinado:
  - latência de inferência por pacote (ms) — predição amostra a amostra;
  - throughput em lote (pacotes/s);
  - custo de extração de features (referência, medido no extrator).

Compara com o reportado por Kim (0,556 ms/pacote end-to-end) e pelo repo `detection`
(0,79 ms/pacote, ~225 k pkt/s — só inferência).

Reproduzir: python src/realtime_bench.py
"""
from __future__ import annotations

import json
import os
import time
import platform

import numpy as np
from xgboost import XGBClassifier

CLASSES = ["normal", "dos", "fuzzy", "mitm_single", "mitm_multi"]
N = len(CLASSES)
SEED = 0
CONTENT_EXT = list(range(12)) + [12, 13, 14, 16]
TRAIN_CAP = 1_000_000   # subamostra só p/ obter um modelo do mesmo tamanho (latência indepe. do nº de treino)


def main():
    os.makedirs("results", exist_ok=True)
    X = np.load("data/ours_ext/X.npz")["a"][:, CONTENT_EXT].astype(np.float32)
    y = np.load("data/ours_ext/y_multi.npz")["a"]

    rng = np.random.RandomState(SEED)
    idx = rng.choice(len(y), TRAIN_CAP, replace=False)
    clf = XGBClassifier(objective="multi:softprob", num_class=N, n_estimators=300, max_depth=8,
                        learning_rate=0.3, tree_method="hist", n_jobs=-1, eval_metric="mlogloss")
    print(f"treinando modelo p/ benchmark (n={TRAIN_CAP:,}, 300 árvores, depth 8)...")
    clf.fit(X[idx], y[idx])

    # ---- latência por pacote (predição unitária) ----
    one = X[:1]
    for _ in range(50):
        clf.predict(one)               # warm-up
    K = 2000
    t0 = time.perf_counter()
    for i in range(K):
        clf.predict(X[i:i + 1])
    lat_ms = (time.perf_counter() - t0) / K * 1000

    # ---- throughput em lote ----
    batch = X[:1_000_000]
    clf.predict(batch[:1000])          # warm-up
    t0 = time.perf_counter()
    clf.predict(batch)
    dt = time.perf_counter() - t0
    thr = len(batch) / dt

    # ---- latência em micro-lotes (cenário streaming realista) ----
    micro = {}
    for b in (1, 8, 32, 128):
        chunk = X[:b]
        clf.predict(chunk)
        t0 = time.perf_counter()
        for r in range(500):
            clf.predict(X[r * b:(r + 1) * b])
        micro[b] = (time.perf_counter() - t0) / 500 / b * 1000   # ms/pacote

    cpu = platform.processor() or platform.machine()
    res = {
        "cpu": cpu, "n_features": len(CONTENT_EXT), "model": "XGBoost 300x depth8 (content_ext)",
        "latencia_ms_por_pacote_unitario": round(lat_ms, 4),
        "throughput_pkt_s_lote": int(thr),
        "latencia_ms_por_pacote_microlote": {str(k): round(v, 4) for k, v in micro.items()},
        "referencias": {"kim_end2end_ms": 0.556, "detection_inferencia_ms": 0.79,
                        "detection_throughput_pkt_s": 225813},
    }
    print("\n===== EXECUÇÃO EM TEMPO REAL — modelo unificado =====")
    print(f"  CPU: {cpu}")
    print(f"  Latência por pacote (unitário) : {lat_ms:.4f} ms")
    print(f"  Throughput em lote             : {thr:,.0f} pkt/s")
    print("  Latência por pacote em micro-lote (ms):")
    for k, v in micro.items():
        print(f"    lote {k:>3}: {v:.4f} ms/pacote")
    print(f"\n  ref. Kim (end-to-end): 0,556 ms  |  detection (inferência): 0,79 ms / 225k pkt/s")

    json.dump(res, open("results/realtime.json", "w"), indent=2)
    print("\n-> results/realtime.json")


if __name__ == "__main__":
    main()

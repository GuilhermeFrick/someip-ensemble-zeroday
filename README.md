# SOME/IP — Ensemble + Detecção de Zero-Day

Aplicação da **metodologia de IDS do OC2 Lab** (Yang & Shami — MTH-IDS / LCCDE) ao
tráfego **SOME/IP** (Automotive Ethernet), usando as **features comportamentais do
dataset Kim** que já reproduzimos.

A ideia não é reproduzir o trabalho do OC2 nos datasets deles (CAN/CICIDS2017), e sim
**transferir o pipeline de aprendizado de máquina** — que é agnóstico ao domínio na
camada de ML — para um conjunto de features **SOME/IP**, com dois objetivos:

1. **Detecção supervisionada melhorada:** comparar o XGBoost único do Kim com um
   **ensemble por classe-líder (LCCDE)** e *stacking*.
2. **Detecção de ataques desconhecidos (zero-day):** acoplar a camada **não-supervisionada
   CL-k-means** (cluster labeling), avaliando ataques *não vistos no treino*.

## Origem das ideias (metodologia de referência)

| Trabalho (OC2 Lab) | Contribuição reaproveitada |
|---|---|
| MTH-IDS (IEEE IoT J., 2022) | feature engineering (info gain + FCBF), SMOTE, BO-TPE, **CL-k-means para zero-day** |
| LCCDE (GLOBECOM, 2022) | ensemble LightGBM+XGBoost+CatBoost, **modelo líder por classe** |
| Tree-based IDS (GLOBECOM, 2019) | stacking de árvores, seleção por importância |

> Os datasets originais do OC2 (CAN-intrusion, CICIDS2017) **não** são usados aqui —
> são tráfego CAN/IoV, não SOME/IP.

## Dados (SOME/IP — Kim)

`data/` contém as features do dataset Kim, em `.npz` comprimido (mesmo conteúdo do
repositório `KIM-repro`):

- `X_train.npz` / `X_test.npz` — **12 features comportamentais** por pacote, normalizadas [0,1]
- `y_train.npz` / `y_test.npz` — rótulo **binário** (0 = normal, 1 = ataque)
- ~7,1M de pacotes por *split*; ~11,7% de ataques.

As features são comportamentais (intervalo de tempo, verossimilhança/entropia/Hamming
de *payload*, mudança de tamanho) — **não** usam campos de cabeçalho.

## Estrutura

```
someip-ensemble-zeroday/
├── data/            # features SOME/IP (Kim), .npz
├── src/             # pipeline (carga, ensemble, zero-day, avaliação)
├── notebooks/       # versão Colab/GPU
├── docs/            # plano de implementação e relatórios
└── results/         # métricas, matrizes de confusão, curvas
```

## Plano

Ver [`docs/plano-implementacao.md`](docs/plano-implementacao.md).

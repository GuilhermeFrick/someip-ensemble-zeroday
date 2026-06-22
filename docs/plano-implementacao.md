# Plano de Implementação — Ensemble + Zero-Day sobre SOME/IP (Kim)

**Objetivo.** Transferir a metodologia de IDS do OC2 Lab (MTH-IDS / LCCDE) para as features
**SOME/IP** do dataset Kim, em duas frentes: (1) detecção supervisionada com **ensemble por
classe-líder (LCCDE)** e *stacking*, comparada ao XGBoost único do Kim; (2) detecção de
**ataques desconhecidos (zero-day)** com a camada não-supervisionada **CL-k-means**.

---

## 0. Premissas e a questão dos rótulos

O `.npz` do Kim que copiamos é **binário** (0 = normal, 1 = ataque) — todos os tipos de
ataque foram colapsados em uma única classe. Isso tem uma consequência metodológica direta:

- **Frente 1 (ensemble supervisionado):** roda direto no binário, mas o ganho do LCCDE é
  *menor* num problema de 2 classes (a contribuição-chave do LCCDE é escolher o melhor modelo
  *por classe de ataque* — com 1 classe de ataque, vira quase um *voting* simples).
- **Frente 2 (zero-day):** uma avaliação **honesta** de zero-day exige **rótulos multiclasse**
  (DoS, Fuzzy, MITM…), para treinar com alguns ataques e **deixar um tipo de fora** do treino
  (*leave-one-attack-out*) e medir se ele é detectado como anomalia.

> **Decisão a tomar no mapeamento (próximo passo).** Os `.pcap` do Kim têm os tipos
> separados (`dos_noti_flood`, `fuzzy_sd_offer_rand_noti`, `mitm_single/multi_attacker`).
> Há dois caminhos:
> - **(A) Binário (rápido):** usa o `.npz` como está. Zero-day vira **detecção semi-supervisionada**
>   — treina só no *normal*, qualquer desvio = ataque. Simples, mas não mede "ataque novo vs. conhecido".
> - **(B) Multiclasse (recomendado):** reextrair rótulos por tipo a partir dos `.pcap`
>   (ou do pipeline de pré-processamento do Kim), habilitando *leave-one-attack-out* real e o
>   LCCDE em todo o seu potencial.
>
> **Veredito do mapeamento** (ver [`mapa-features.md`](mapa-features.md) e
> [`analise-pcaps.md`](analise-pcaps.md)): (B) **é viável**, mas com uma ressalva medida
> empiricamente — os PCAPs de ataque **têm tráfego benigno de fundo** (são em sua maioria
> normais); o ataque é um **subconjunto** rotulável **por assinatura por-pacote**, nunca pelo
> arquivo. Logo (B) exige (i) **reimplementar a extração** das 12 features (Equações 1–5) e
> (ii) um **rotulador por-pacote** (svc 0x100B p/ MITM-multi é trivial; FUZZY é o mais difícil,
> exige dissecar entradas SD). O extrator do Kim **não foi publicado**. Plano: começar por (A)
> com o `.npz` atual; tratar (B) como entrega de maior valor (zero-day real).

---

## 1. Fases

### Fase 0 — Mapeamento das features *(em andamento)*
- Abrir `KIM-repro/Kim_Colab.ipynb` e a documentação para mapear **coluna → significado**
  das 12 features e localizar onde os rótulos multiclasse existem (ou foram colapsados).
- Saída: `docs/mapa-features.md` (nome, grupo, faixa de cada uma das 12 features) e veredito (A) vs (B).

### Fase 1 — Baseline reproduzido (âncora de comparação)
- Recarregar as features SOME/IP e **reproduzir o XGBoost do Kim** como baseline binário.
- Métricas: ROC-AUC, PR-AUC, F1 da **classe de ataque** (não o F1 ponderado), matriz de confusão.
- Saída: `results/baseline_xgb.metrics.json`. (É a referência que o ensemble precisa bater.)

### Fase 2 — Ensemble supervisionado (LCCDE / stacking)
- Treinar os 3 *base learners* do LCCDE: **LightGBM, XGBoost, CatBoost**.
- Implementar a decisão **Leader Class + Confidence** (porta do `LCCDE_IDS_GlobeCom22.ipynb`),
  adaptada ao rótulo SOME/IP (binário em (A); multiclasse em (B)).
- Comparar com *stacking* (meta-XGBoost sobre as predições dos base learners).
- **Desbalanceamento:** aplicar SMOTE só no treino, como no MTH-IDS (atenção: 7,1M linhas →
  SMOTE pode ser custoso; avaliar `sampling_strategy` parcial ou *class_weight*).
- Saída: `results/lccde.metrics.json`, comparativo `results/ensemble_vs_baseline.md`.

### Fase 3 — Feature engineering (MTH-IDS)
- Seleção de features: **mutual information (info gain)** + **FCBF**, como no MTH-IDS.
- Com apenas 12 features, o objetivo aqui é menos "reduzir dimensionalidade" e mais
  **rankear quais features SOME/IP carregam o sinal** (interpretabilidade) e checar se um
  subconjunto mantém o desempenho (custo de inferência menor → relevante p/ embarcado).
- Saída: `docs/relevancia-features.md` (ranking + curva desempenho × nº de features).

### Fase 4 — Zero-day (CL-k-means) — *o núcleo da contribuição*
- **Caminho (A) semi-supervisionado:** treinar **MiniBatchKMeans** só em tráfego *normal*;
  classificar como anomalia pontos distantes do cluster mais próximo (limiar por percentil de
  distância). Avaliar recall sobre os ataques.
- **Caminho (B) leave-one-attack-out:** treinar supervisionado + CL-k-means com **N-1 tipos**
  de ataque; medir detecção do **tipo retido** (o "zero-day"). Repetir para cada tipo.
- Acoplar a camada não-supervisionada ao ensemble (arquitetura de 2 estágios do MTH-IDS:
  assinatura → anomalia).
- Saída: `results/zeroday.metrics.json`, matriz por tipo de ataque retido.

### Fase 5 — Otimização e empacotamento
- **BO-TPE** (hyperopt) nos hiperparâmetros do melhor pipeline, como no MTH-IDS.
- Notebook Colab/GPU reprodutível (`notebooks/`), relatório de experimento (`docs/`),
  README final, *push* para repositório remoto (HTTPS).

---

## 2. Estrutura de código (`src/`)

| Módulo | Função |
|---|---|
| `data.py` | carga dos `.npz` SOME/IP, *split*, (em (B)) junção de rótulos multiclasse |
| `baseline.py` | XGBoost do Kim (Fase 1) |
| `ensemble.py` | LightGBM/XGBoost/CatBoost + LCCDE + stacking (Fase 2) |
| `features.py` | info gain + FCBF (Fase 3) |
| `zeroday.py` | CL-k-means + leave-one-attack-out (Fase 4) |
| `evaluate.py` | métricas, matriz de confusão, curvas ROC/PR (compartilhado) |

## 3. Métricas (consistentes com os outros experimentos)

Sempre reportar a **classe de ataque** separadamente (não só o F1 ponderado, que é dominado
pela classe normal — lição do relatório do Kim): **precisão / recall / F1 de ataque**,
**ROC-AUC**, **PR-AUC**, matriz de confusão e tempo de inferência por amostra.

## 4. Riscos / pontos de atenção

- **Escala (7,1M linhas):** CatBoost/SMOTE podem ser pesados — usar GPU no Colab; considerar
  subamostragem estratificada para a busca de hiperparâmetros.
- **Rótulo binário** limita a frente de zero-day "real" (ver §0); decidir (A) vs (B) no mapeamento.
- **Ganho do LCCDE em binário** pode ser pequeno — manter expectativa calibrada e deixar o
  valor principal na **frente de zero-day**, que é a lacuna que estamos atacando.

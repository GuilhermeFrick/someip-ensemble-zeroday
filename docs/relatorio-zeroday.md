# Relatório — Detecção de Zero-Day (leave-one-attack-out) sobre SOME/IP

**Dados:** features e rótulos **multiclasse** que extraímos dos PCAPs do Kim
(ver [`verificacao-vs-kim.md`](verificacao-vs-kim.md)). Subamostra: 500k normal + 150k por
ataque. **Reproduzir:** `python src/zeroday.py` → `results/zeroday.json`.

Dois detectores, duas perguntas diferentes sobre "ataque desconhecido":

## 1. Novelty k-means (treinado SÓ no normal)

Nunca vê ataque algum — mede detecção genuína de desconhecidos como desvio do normal.
Limiar calibrado para FPR ~0,5% (medido: **0,49%**).

| Ataque | Recall |
|---|---:|
| DoS | 26,6% |
| FUZZY | 33,2% |
| MITM-single | **0,6%** |
| MITM-multi | **0,2%** |

**Leitura:** a anomalia pura é **fraca**, e quase cega para MITM. Faz sentido: o MITM
**impersona serviços legítimos** com payloads byte-idênticos aos normais — no espaço das 12
features comportamentais ele praticamente coincide com tráfego benigno. DoS e FUZZY desviam
um pouco mais (rajada / identificadores anômalos), mas ainda assim a maioria passa.

## 2. XGBoost leave-one-attack-out (transferência supervisionada)

Treina em normal + os **outros** ataques; o tipo retido é o "zero-day".

| Held-out (zero-day) | Recall zero-day | Recall conhecidos | FPR |
|---|---:|---:|---:|
| DoS | 85,5% | 79,8% | 8,2% |
| FUZZY | **24,2%** | 80,7% | 2,1% |
| MITM-single | 90,6% | 80,3% | 9,6% |
| MITM-multi | **29,1%** | 99,6% | 9,3% |

**Leitura — a transferência é desigual:**
- **MITM-single (90,6%)** e **DoS (85,5%)** transferem bem: há ataques *parecidos* no treino
  (MITM-multi cobre o single; o comportamento de rajada do DoS aparece em outros).
- **FUZZY (24,2%)** e **MITM-multi (29,1%)** são os **zero-days difíceis**: trazem um
  mecanismo *novo* não coberto pelos demais — o FUZZY inunda identificadores SD aleatórios;
  o MITM-multi adiciona o serviço de **relay (0x100B)**, ausente quando ele é o retido.

## Conclusão (o "gap" de zero-day, quantificado)

1. **Anomalia pura (normal-only) não basta** para ataques furtivos: MITM cai para ~0%.
2. **Detecção supervisionada não generaliza de forma confiável** para mecanismos de ataque
   inéditos: cai de ~80–99% (conhecido) para **24–29%** nos zero-days estruturalmente novos.
3. Isso **mede** exatamente a lacuna que motiva a pesquisa: um IDS treinado nos ataques de
   hoje deixa passar a maior parte de um ataque genuinamente novo. Combinar as duas camadas
   (assinatura + anomalia, à la MTH-IDS) e/ou abordagens generativas (GAN) para cobrir o
   desconhecido é o caminho indicado.

## Ressalvas

- FPR do XGBoost ficou alto (2–10%) por causa do `scale_pos_weight` com uma classe retida;
  a história *relativa* (transferência desigual) é robusta, mas os limiares pedem calibração.
- Subamostra de 150k/ataque; convém repetir com múltiplas sementes para barras de erro.
- O detector de anomalia usa k-means simples; um autoencoder/Isolation Forest pode melhorar a
  camada não-supervisionada (próximo passo natural).

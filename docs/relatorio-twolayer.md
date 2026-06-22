# Relatório — IDS de Duas Camadas (Regras + ML content-only)

**Arquitetura:** Camada 1 = regras de protocolo determinísticas (whitelist/limiar aprendidos do
benigno, estilo Luo) · Camada 2 = XGBoost sobre features **content-only** (`content_ext`).
Decisão: ataque se a Camada 1 dispara **OU** a Camada 2 sinaliza.
**Reproduzir:** `python src/rules_extract.py && python src/twolayer.py`.

Regras (genéricas, deployáveis — não dependem de conhecer o ataque):
`unknown_service` (service_id fora do conjunto benigno → relay 0x100B/serviço-fantasma),
`unknown_sd_offer` (oferta SD de service_id novo → fuzzing de IDs),
`sd_withdraw` (OfferService TTL=0 → MITM), `flood` (taxa/src acima do p99,9 benigno).

## Resultados

### A) In-scope (todos os ataques conhecidos)

| Sistema | DoS | Fuzzy | MITM-s | MITM-m | FPR |
|---|---:|---:|---:|---:|---:|
| regras | 0,0% | 1,2% | 0,1% | 38,5% | 2,31% |
| ML content-only | 99,9% | 99,7% | 99,8% | 98,9% | 0,15% |
| **combinado** | 99,9% | 99,7% | 99,8% | 98,9% | 2,45% |

### B) Zero-day (leave-one-attack-out)

| Held-out | regras | ML | **combinado** | FPR |
|---|---:|---:|---:|---:|
| DoS | 0,0% | 99,9% | 99,9% | 2,47% |
| Fuzzy | 1,2% | 12,5% | 13,3% | 2,48% |
| MITM-single | 0,1% | 72,1% | 72,2% | 2,46% |
| MITM-multi | 38,5% | 53,3% | **57,9%** | 2,38% |
| **média** | 10,0% | 59,5% | **60,8%** | |

## Interpretação — honesta

1. **As regras de protocolo limpas têm baixa cobertura NESTE dataset.** Só pegam bem o
   **MITM-multi** (38,5%, via serviço relay 0x100B). DoS, Fuzzy e MITM-single quase não
   disparam (≤1,2%) porque **o grosso dos pacotes desses ataques reutiliza identificadores
   legítimos** (notificações em 0x1001, taxas moderadas ~50 pkt/s < limiar). Não há violação de
   protocolo por-pacote para a regra capturar.

2. **In-scope, as regras não agregam** — o ML content-only já detecta tudo a ~99%; as regras só
   adicionam FPR (0,15% → 2,45%). A camada de regras **não é onde está o ganho** aqui.

3. **Zero-day: a camada de regras agrega pouco, mas de forma valiosa e barata** onde um ataque
   *novo* aciona uma regra genérica: **MITM-multi 53,3% → 57,9%** (+4,6, regra de relay) e Fuzzy
   +0,8. Para ataques que reusam campos legítimos (DoS, MITM-single) as regras somam ~0. Média
   combinada **60,8% vs 59,5%** do ML.

4. **O grande resultado não é o two-layer — é a escolha de features.** O `content_ext`
   (sem header) sozinho já entrega **~99% in-scope** e o **melhor zero-day (59,5%)**. Ou seja,
   features de **comportamento genérico** alcançam o nível das de header **sem** o overfitting
   que elas causam (ver [`relatorio-grupos-features.md`](relatorio-grupos-features.md)).

## Conclusão

- **Two-layer vale, mas com expectativa calibrada:** a Camada 1 dá catches determinísticos de
  alta precisão e interpretáveis (relay/rogue-service/withdraw), úteis especialmente para
  variantes *novas* desses mecanismos; a Camada 2 (content-only) é o carro-chefe.
- **A baixa cobertura das regras é, em si, um achado:** os ataques do dataset Kim são, em sua
  maioria, **furtivos no nível de protocolo** (reutilizam serviços/identificadores legítimos),
  o que explica por que features estatísticas de comportamento — e não regras de assinatura —
  carregam a detecção.

## Ressalvas
- O in-scope usa split aleatório (subamostra), sujeito ao mesmo viés otimista que criticamos no
  repo `detection`; **o número robusto é o zero-day**.
- FPR do combinado (~2,4%) inclui pacotes de *fundo benigno dentro dos arquivos de ataque* que
  acionam regras (ex.: tráfego que toca o serviço relay). Uma semente; limiares sem tuning fino.

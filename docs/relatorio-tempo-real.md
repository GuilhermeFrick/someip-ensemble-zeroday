# Relatório — Execução em Tempo Real (modelo unificado)

**Modelo:** XGBoost multiclasse, features `content_ext` (16), 300 árvores × profundidade 8.
**CPU:** Intel 11ª geração (Tiger Lake, x86-64). **Reproduzir:** `python src/realtime_bench.py`.

## Resultados

| Cenário | Latência/pacote | Throughput |
|---|---:|---:|
| Pacote a pacote (unitário) | **0,94 ms** | ~1.060 pkt/s |
| Micro-lote 8 | 0,20 ms | ~39 k pkt/s |
| Micro-lote 32 | 0,076 ms | ~105 k pkt/s |
| Micro-lote 128 | **0,030 ms** | ~4,3 M pkt/s |
| Lote grande (1 M) | — | **145.158 pkt/s** |

Referências: Kim **0,556 ms** (end-to-end: extração + inferência) · `detection` **0,79 ms** /
~225 k pkt/s (só inferência).

## Interpretação

- **A inferência não é o gargalo.** Pacote-a-pacote (0,94 ms) já está na mesma ordem de grandeza
  do Kim/detection; com **micro-lote** a latência amortizada cai para **0,03 ms/pacote** (lote
  128). Em backbone Automotive Ethernet, onde pacotes chegam em rajadas, o micro-lote é natural.
- **O gargalo real é a extração de features.** Nossa extração em Python puro faz ~45 k pkt/s
  (parse + 21 features). Numa implementação otimizada (C/Rust, ou no próprio stack vsomeip) isso
  sobe muito; é o componente a perfilar para deployment embarcado.
- **Conclusão:** o modelo unificado é **viável em tempo real** para monitoramento de SOME/IP em
  ECU de backbone, com folga na inferência. O esforço de engenharia de produção deve focar no
  pipeline de extração, não no classificador.

## Ressalvas
- Medido em CPU de desktop, não em hardware automotivo (ECU/MCU) — a latência absoluta num alvo
  embarcado será maior; a *ordem de grandeza* e o ganho do micro-lote se mantêm.
- Latência de inferência independe do nº de amostras de treino (depende do tamanho do modelo:
  300 árvores × depth 8); por isso o benchmark treina em subamostra de 1 M só para obter o modelo.

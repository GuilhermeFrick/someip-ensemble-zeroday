# Relatório — LCCDE Multiclasse (ensemble por classe-líder) sobre SOME/IP

**Método:** reimplementação fiel do LCCDE (Yang et al., GLOBECOM 2022) — 3 base learners
(LightGBM, XGBoost, CatBoost), modelo-líder por classe (maior F1 na validação) e decisão por
líder-de-classe + confiança. Versão **vetorizada** (o original itera amostra a amostra).
**Dados:** nossas features SOME/IP, 5 classes. Split 70/30; treino subamostrado a 3M
(estratificado) por causa do custo do CatBoost; teste completo (4,27M). **Reproduzir:**
`python src/lccde.py` (ou `notebooks/04-lccde-multiclasse.ipynb`).

## Resultados

| Modelo | accuracy | macro-F1 | F1 fuzzy | F1 mitm_multi |
|---|---:|---:|---:|---:|
| LightGBM | 0,9507 | 0,7796 | 0,502 | 0,570 |
| XGBoost | 0,9506 | 0,7790 | 0,504 | 0,569 |
| CatBoost | 0,9507 | 0,7797 | 0,501 | 0,568 |
| **LCCDE (ensemble)** | **0,9508** | **0,7805** | 0,503 | 0,570 |

LCCDE por classe: normal F1 0,974 · dos 0,890 · fuzzy 0,503 · mitm_single 0,967 ·
mitm_multi 0,570. (weighted-F1 0,941.) Matriz: `results/figuras/matriz-confusao-lccde.png`.

Modelo-líder escolhido por classe: normal→LightGBM, dos→CatBoost, fuzzy→XGBoost,
mitm_single→CatBoost, mitm_multi→LightGBM.

## Interpretação — o ensemble não traz ganho relevante

**LCCDE (macro-F1 0,7805) praticamente empata com o melhor base learner isolado** (CatBoost
0,7797): ganho de **+0,0008**, dentro do ruído. O motivo é direto e visível nos F1 de
validação: os **três base learners são quase idênticos por classe** (diferenças de 0,001–0,002
em todas as classes). Quando os modelos concordam e erram nas mesmas classes, **não há
diversidade para o ensemble explorar** — a lógica de classe-líder só ajuda quando modelos
diferentes se destacam em classes diferentes, o que aqui não acontece.

**O gargalo não é o modelo, são as features.** Todos os boosters acertam muito normal e
mitm_single e erram fuzzy e mitm_multi (que vazam para normal — ver
[`relatorio-multiclasse.md`](relatorio-multiclasse.md)). Trocar um booster por um ensemble de
três boosters semelhantes não muda isso.

### Conexão com a tese (meta-achado)
Este resultado reforça um dos **achados meta** do seu estudo comparativo: a contribuição
arquitetural de destaque (aqui, o ensemble LCCDE) **não supera de forma significativa um
baseline mais simples** quando reproduzida sob avaliação honesta. Já vimos o mesmo padrão em
Luo (multi-GRU vs single-GRU) e SISSA (atenção vs LSTM puro). O LCCDE adiciona o mesmo:
complexidade sem ganho mensurável **neste dataset**, porque o limite é a separabilidade das
features, não a capacidade do classificador.

## Implicações / próximos passos

- **Para melhorar fuzzy/mitm_multi**, o caminho é **features** (capturar relay/impersonação e
  o flood de identificadores SD) ou **rebalanceamento/limiar**, não um ensemble maior.
- O custo é assimétrico: CatBoost levou **388s** vs LightGBM 78s, para o **mesmo** desempenho.
- O LCCDE permanece útil como *baseline de ensemble* documentado para o artigo, justamente
  por mostrar que aqui ele não compensa.

## Ressalvas

- Treino subamostrado a 3M (estratificado) por custo do CatBoost; base learners no teste
  completo. Uma semente só.
- Líderes escolhidos em validação separada (sem olhar o teste) — diferente do notebook
  original do OC2, que escolhia no próprio teste (leakage); por isso nosso resultado é mais
  honesto.

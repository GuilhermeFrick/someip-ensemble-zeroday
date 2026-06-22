# Relatório — IDS Multiclasse com XGBoost (SOME/IP)

**Dados:** features e rótulos **multiclasse** extraídos por nós dos PCAPs do Kim
(ver [`verificacao-vs-kim.md`](verificacao-vs-kim.md)). 14.233.354 pacotes × 12 features.
**Split:** 70/30 estratificado (treino 9.963.347 · teste 4.270.007).
**Modelo:** XGBoost `multi:softprob`, 300 árvores, profundidade 8, `tree_method=hist`.
**Reproduzir:** `python src/multiclass_xgb.py` (ou `notebooks/03-ids-multiclasse-xgboost.ipynb`).

As 5 classes (com o nº de exemplos no total):
normal (12.578.355) · dos (306.944) · fuzzy (560.052) · mitm_single (360.510) · mitm_multi (427.493).

## Resultados

| Classe | Precisão | Recall | F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|
| normal | 0,9491 | 0,9995 | 0,9737 | 0,9521 | 0,9929 |
| dos | 0,9669 | 0,8140 | 0,8839 | 0,9989 | 0,9569 |
| **fuzzy** | 0,9815 | **0,3393** | 0,5043 | 0,9775 | 0,6754 |
| mitm_single | 0,9598 | 0,9673 | 0,9636 | 0,9998 | 0,9946 |
| **mitm_multi** | 0,9900 | **0,3988** | 0,5686 | 0,9171 | 0,5273 |

**Accuracy 0,9507 · macro-F1 0,7788 · weighted-F1 0,9408.**

Figuras: `results/figuras/matriz-confusao.png`, `roc.png`, `pr.png`.

### Matriz de confusão (normalizada por linha, %)

```
verdade\predito   normal    dos   fuzzy  mitm_s  mitm_m
normal            100.0    0.0    0.0    0.0    0.0
dos                14.3   81.4    0.0    4.3    0.1
fuzzy              65.9    0.0   33.9    0.0    0.1
mitm_single         1.2    2.0    0.1   96.7    0.0
mitm_multi         60.0    0.0    0.2    0.0   39.9
```

## Interpretação

- **A precisão é alta em todas as classes (0,96–0,99); o recall é que separa as classes
  fáceis das difíceis.** O modelo quase não gera falso-positivo, mas **deixa passar** parte
  dos ataques furtivos.
- **fuzzy (recall 0,34) e mitm_multi (0,40) vazam para a classe NORMAL** (66% e 60%,
  respectivamente). No espaço das 12 features comportamentais, boa parte desses pacotes é
  **indistinguível do tráfego benigno** — coerente com a natureza furtiva do MITM (relay/
  injeção byte-idêntica a eventos legítimos) e com pacotes "de fundo" do nó atacante.
- **mitm_single (0,97) e dos (0,81) são bem detectados.**
- **O weighted-F1 (0,94) superestima a prontidão** — é dominado pela classe normal (88% dos
  dados). O **macro-F1 (0,78)** revela o gargalo nas minorias. (Mesma lição do relatório do Kim.)

### Sobre unificar MITM-single e MITM-multi

A matriz mostra que **single e multi NÃO se confundem entre si** (≈0% nos dois sentidos).
O erro do multi vai para **normal**, não para o single. Logo, **unificar não melhora o
recall** — apenas produz uma classe MITM única com recall ≈ 66% (média ponderada das duas).
Unificar é **taxonomicamente válido** e mais limpo para deployment, mas a alavanca de
detecção está em (a) features que capturem relay/impersonação, (b) ponderação de classe /
ajuste de limiar, ou (c) granularidade do rótulo. *Decisão adiada para validação posterior.*

## Atualização — multiclasse com `content_ext` (16 features, sem header)

Repetindo o mesmo protocolo (70/30) com as features **content_ext** (12 do Kim +
`repeat_rate`, `someip_len`, `l4_len`, `src_payload_div`), o desempenho salta:

| Classe | F1 (Kim-12) | F1 (content_ext) |
|---|---:|---:|
| normal | 0,9737 | 0,9995 |
| dos | 0,8839 | 0,9909 |
| **fuzzy** | **0,5043** | **0,9979** |
| mitm_single | 0,9636 | 0,9911 |
| **mitm_multi** | **0,5686** | **0,9889** |
| **macro-F1** | **0,7788** | **0,9936** |

(accuracy 0,9987 · weighted-F1 0,9987 · ROC-AUC ≈ 1,0; `results/multiclass_content_ext.json`,
`results/figuras/matriz-confusao-content_ext.png`.)

**Conclusão:** os dois gargalos (fuzzy, mitm_multi) eram de **features**, não de modelo. As 4
features comportamentais **sem header** os resolvem — igualando o desempenho do repo `detection`
(que usa header) **sem o overfitting de header**, e com o melhor zero-day
(ver [`relatorio-grupos-features.md`](relatorio-grupos-features.md)).
**Ressalva:** split aleatório 70/30 — número absoluto otimista (mesmo viés do baseline e do
`detection`-random); a comparação Kim-12 vs content_ext é justa (mesmo protocolo). O número
robusto continua sendo o zero-day.

## Ressalvas

- Uma só semente; convém repetir com várias para barras de erro.
- Sem ponderação de classe nem ajuste de limiar — é o baseline "cru". Próximos passos podem
  elevar o recall das minorias (à custa de algum falso-positivo).
- Este é o **baseline supervisionado multiclasse** contra o qual o **LCCDE** (ensemble por
  classe-líder) será comparado na sequência.

# Relatório — Features de Conteúdo vs. Header no Zero-Day

**Pergunta:** features mais ricas ajudam a detecção de ataques desconhecidos, ou só inflam o
in-scope memorizando o ataque conhecido? E features de **header** (que o Kim evitou de
propósito) ajudam ou atrapalham o zero-day?

**Método:** XGBoost binário **leave-one-attack-out** (treina em normal + outros ataques; mede
recall no ataque retido = "zero-day"). Mesmo protocolo, 3 grupos de features sobre
`data/ours_ext` (21 features). **Reproduzir:** `python src/zeroday_groups.py`.

Grupos:
- **kim12** — os 12 fiéis ao Kim (conteúdo/timing/tamanho).
- **content_ext** — kim12 + `repeat_rate`, `someip_len`, `l4_len`, `src_payload_div`
  (comportamentais **sem ler identificador de header**).
- **full** — todas as 21 (+ `src_pkt_rate` e as de **header**: `is_sd`, `src_service_div`,
  `is_relay`, `src_clientid_div`).

## Resultados

| Grupo | Recall conhecido | FPR | **Recall zero-day (média)** |
|---|---:|---:|---:|
| kim12 (12) | ~80–99% | 2–10% | **57,4%** |
| **content_ext (16)** | ~99,5% | 0,17% | **59,5%** |
| full + header (21) | ~100% | 0,03% | **44,5%** |

Detalhe por ataque retido (recall zero-day):

| Held-out | kim12 | content_ext | full(header) |
|---|---:|---:|---:|
| DoS | 85,5% | **99,9%** | 99,6% |
| Fuzzy | 24,2% | 12,5% | **5,5%** |
| MITM-single | 90,6% | 72,1% | **37,8%** |
| MITM-multi | 29,1% | **53,3%** | 35,3% |

## Conclusões

1. **Header features inflam o in-scope e PIORAM o zero-day.** O grupo `full` atinge ~100% de
   recall no conhecido e FPR de 0,03% — mas despenca para **44,5%** de média no desconhecido,
   **abaixo até do baseline kim12**. Confirma empiricamente o que o Kim alertou: header eleva o
   risco de overfitting. As features `is_relay`/`is_sd`/`src_*_div` codificam a *identidade* do
   ataque conhecido; para um ataque novo elas não dão sinal e ainda enviesam o modelo.

2. **Extensões content-only são win-win.** O `content_ext` melhora o in-scope sobre o kim12
   (99,5% conhecido, FPR 0,17% vs 2–10%) **e** tem o melhor zero-day (**59,5%**). Features de
   comportamento genérico (repetição, diversidade de payload, tamanho) capturam *anomalia*, não
   *identidade* — então generalizam.

3. **Decisão de arquitetura confirmada.** Header pertence a uma **camada de regras**
   (onde detectar 100% do ataque conhecido com FPR ~0 é a virtude), não ao vetor de features de
   ML. A **camada de ML deve usar `content_ext`** (melhor zero-day). Isso fundamenta o
   *two-layer* (regras + ML content-only).

4. **MITM-single é o caso mais didático:** 90,6% (kim12) → 72,1% (content) → **37,8% (header)**.
   Quanto mais o modelo "aprende" a assinatura de header do MITM conhecido, **menos** reconhece
   um MITM com assinatura diferente. É overfitting de assinatura em estado puro.

## Ressalvas
- Uma semente; FPR do leave-one-attack-out ainda alto no kim12 por `scale_pos_weight`.
- Fuzzy permanece o zero-day mais difícil em todos os grupos (mecanismo distinto: flood de
  identificadores SD aleatórios) — candidato natural à camada de regras.

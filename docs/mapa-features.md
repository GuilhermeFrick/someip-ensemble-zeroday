# Mapa das Features SOME/IP (dataset Kim)

Fonte: artigo Kim et al. (2026), *Systems* 14(2):196 — **Tabela 1** e §4 (Equações 1–5).
O `X` tem **12 colunas** `float32` normalizadas em [0,1]; `y` é **binário** (0 = normal, 1 = ataque).

> ⚠️ O artigo descreve **9 tipos de feature** em **5 categorias**, mas o array entregue tem
> **12 colunas**. As 3 colunas extras vêm do desdobramento de "SOME/IP **ou** -SD" (Service
> Discovery tratado à parte). O **mapeamento exato coluna→nome não é publicado** — abaixo está
> o conjunto de features do artigo + o perfil estatístico de cada coluna (amostra de 200k linhas
> do treino), que permite inferência aproximada.

## As 5 categorias / 9 tipos de feature (Tabela 1)

| Categoria | Feature | Descrição (artigo) |
|---|---|---|
| **Time interval** | IP time interval | intervalo de tempo entre pacotes IP consecutivos |
| **Payload likelihood** | SOME/IP(-SD) likelihood | log-verossimilhança do *payload* SOME/IP sob modelo byte-a-byte do tráfego normal |
| | TCP/UDP likelihood | idem para *payload* TCP/UDP |
| **Payload entropy** | SOME/IP(-SD) entropy | entropia cruzada dos bytes de *payload* SOME/IP |
| | TCP/UDP entropy | idem para TCP/UDP |
| **Payload changes** | SOME/IP(-SD) payload changes | distância de **Hamming** entre *payloads* consecutivos (SOME/IP) |
| | TCP/UDP payload changes | idem para TCP/UDP |
| **Length changes** | IP length changes | diferença de tamanho entre pacotes IP consecutivos |
| | TCP/UDP length changes | idem para TCP/UDP |

Princípio de projeto do Kim: **só features comportamentais** (relacionais entre pacotes
consecutivos do mesmo fluxo — mesmo IP origem/destino e portas), **nenhum campo de cabeçalho**
(para não overfittar identificadores).

## Perfil estatístico das 12 colunas (amostra 200k, treino)

| col | min | max | média | std | % zeros | n_único | leitura provável |
|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0.167 | 1.000 | 0.925 | 0.120 | 0% | alto | contínua — *IP time interval* |
| 1 | 0.000 | 0.833 | 0.075 | 0.120 | 48% | alto | *likelihood* SOME/IP (0 quando sem payload SOME/IP) |
| 2 | 0.154 | 1.000 | 0.956 | 0.084 | 0% | alto | *likelihood* TCP/UDP |
| 3 | 0.000 | 1.000 | 0.990 | 0.048 | 0% | 117 | *entropy* (poucos níveis) |
| 4 | 0.000 | 0.846 | 0.044 | 0.084 | 61% | alto | *entropy/likelihood* SOME/IP |
| 5 | 0.000 | 1.000 | 0.010 | 0.048 | 95% | 117 | feature esparsa (SD/entropy) |
| 6 | 0.000 | 1.000 | 0.002 | 0.016 | 91% | 92 | *payload change* (Hamming) esparsa |
| 7 | 0.014 | 0.998 | 0.500 | 0.015 | 0% | 48 | centrada em 0.5 — feature normalizada simétrica |
| 8 | 0.000 | 0.891 | 0.032 | 0.164 | 96% | 25 | *payload change* TCP/UDP (muito esparsa) |
| 9 | 0.004 | 0.671 | 0.005 | 0.002 | 0% | alto | contínua fina — *length change* |
| 10 | 0.000 | 0.974 | 0.024 | 0.022 | 9% | 266 | *IP length change* |
| 11 | 0.000 | 0.976 | 0.017 | 0.020 | 34% | 233 | *TCP/UDP length change* |

(Colunas com alto % de zeros = features ativas só em parte do tráfego, ex.: payload SOME/IP-SD.)

## Implicação para o zero-day — veredito (A) vs (B)

O `.npz` é **binário** e **não carrega o tipo de ataque** por linha. Porém, a *descrição do
dataset* (`KIM/Dataset_description.txt`) define **cada tipo de ataque por campos determinísticos**:

| Tipo | PCAP | Assinatura rotulável |
|---|---|---|
| **DoS** | `dos_noti_flood.pcap` | notificações service=0x1001, method=0x0001 em alta taxa |
| **FUZZY** | `fuzzy_sd_offer_rand_noti(1-3).pcap` | SD fuzzing (porta UDP 30490, service=0xFFFF, method=0x8100) + notif. ADAS aleatórias |
| **MITM-single** | `mitm_single_attacker.pcap` | SD withdraw (TTL=0) + injeção ADAS |
| **MITM-multi** | `mitm_multi_attacker.pcap` | relay + SD spoof + IP forjado (172.18.0.10) |

**Consequência:**
> ⚠️ **Correção importante (ver [`analise-pcaps.md`](analise-pcaps.md)):** os PCAPs de ataque
> contêm **tráfego benigno de fundo**; o ataque é só um **subconjunto** dos pacotes. A rotulagem
> é **por assinatura por-pacote**, **nunca pelo arquivo de origem** — pacotes benignos dentro de
> um arquivo de ataque são classe 0.

- **(A) Binário / semi-supervisionado — pronto agora.** Treina k-means/autoencoder só no
  *normal*; ataque = desvio. Roda direto no `.npz`.
- **(B) Multiclasse / leave-one-attack-out — viável, com custo.** Exige (i) **reimplementar a
  extração** das 12 features (Equações 1–5) a partir dos `.pcap` **e** (ii) um **rotulador
  por-pacote** que aplique as assinaturas de cada ataque (svc 0x100B → MITM-multi; inflação SD
  :30490 + withdraw TTL=0 → MITM-single/DoS; dissecção de entradas SD → FUZZY). O extrator do
  Kim **não foi publicado** — só os `.npy` binários prontos.

**Recomendação:** começar por **(A)** para validar o pipeline ensemble + anomalia rapidamente;
planejar **(B)** como a entrega de maior valor científico (zero-day real por *leave-one-attack-out*),
reimplementando o extrator — o que, de quebra, dá controle total sobre as features e independência
do `.npy` opaco.

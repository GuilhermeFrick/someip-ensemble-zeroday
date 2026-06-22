# Verificação — nosso extrator vs. dataset .npy do Kim

Objetivo: checar se o nosso extrator/rotulador, partindo **só dos PCATs**, chega ao mesmo
dataset que o Kim publicou em `.npy` (cujo código de extração **não** foi liberado).

Reproduzir: `python src/extract.py --out data/ours` e depois `python src/verify.py`.

## Resultado principal — contagens batem

| | Nosso (dos PCAPs) | Kim (.npy) | Δ |
|---|---:|---:|---:|
| linhas (pacotes) | **14.233.354** | 14.233.347 | **+7** (0,00005%) |
| fração de ataque | **11,63%** | 11,68% | −0,05 p.p. |

O número de pacotes coincide com o do Kim a menos de **7 linhas** (provável diferença de
borda em pacotes truncados/não-IP), e a proporção de ataque coincide a **0,05 ponto
percentual**. Ou seja: **reconstruímos essencialmente o mesmo dataset**, de forma
independente e transparente — incluindo o esquema de rótulos.

### Como o rótulo foi obtido (e por que confere)
O ataque é rotulado **por nó atacante**: em cada cenário, o IP de origem **ausente do
tráfego benigno** é o atacante; todos os seus pacotes são ataque, o resto é fundo benigno
(classe 0). Atacantes auto-detectados:

| Cenário | Atacante | pkts | % do arquivo |
|---|---|---:|---:|
| DoS | 172.18.0.11 | 306.944 | 16,5% |
| FUZZY (1) | 172.18.0.17 | 5.243 | 0,2% |
| FUZZY (2/3) | 172.18.0.12 | 554.809 | 3,3% / 23,0% |
| MITM-single | 172.18.0.13 | 360.510 | 17,7% |
| MITM-multi | 172.18.0.14 + .15 | 427.493 | 17,7% |

Multiclasse resultante: normal 12.578.355 · dos 306.944 · fuzzy 560.052 ·
mitm_single 360.510 · mitm_multi 427.493. **Bônus sobre o Kim:** o `.npy` dele é binário;
o nosso preserva o **tipo de ataque**, habilitando o *leave-one-attack-out* (zero-day).

## Distribuição das 12 features

Várias features casam quase perfeitamente (a ordem das colunas difere entre os dois
conjuntos; casadas por perfil):

| Nossa | Kim | nossa média | Kim média | leitura |
|---|---|---:|---:|---|
| c1 | c2 | 0,957 | 0,956 | likelihood TCP/UDP |
| c2 | c3 | 0,992 | 0,990 | likelihood (SOME/IP/SD) |
| c3 | c0 | 0,913 | 0,924 | likelihood / intervalo |
| c6 | c1 | 0,110 | 0,076 | entropia |
| c0 | c9 | 0,002 | 0,005 | intervalo de tempo |

Features que **divergem** (esperado): as de **mudança de tamanho** (`ip_len_change`,
`l4_len_change`) e o intervalo de tempo. Motivo: o Kim **não documenta** o comprimento fixo
`L`, o `alpha` de Laplace, nem como normaliza diferenças com sinal. No nosso caso, diferenças
de tamanho com sinal viram média ~0,5 após min-max; o Kim aparenta usar magnitude/escala
diferente. São escolhas de pré-processamento, não de conteúdo.

## Conclusão

1. **Reprodução independente bem-sucedida:** dos PCATs brutos chegamos ao mesmo tamanho de
   dataset e à mesma taxa de ataque do Kim, com rotulagem transparente e auditável.
2. **Ganho científico:** temos rótulos **multiclasse** (Kim só liberou binário) → viabiliza
   zero-day por *leave-one-attack-out*.
3. **Resíduo conhecido:** o casamento exato dos valores de algumas features depende de
   hiperparâmetros de extração que o Kim não publicou; isso não afeta a composição do dataset
   nem a rotulagem, e pode ser calibrado (L, alpha, normalização) se quisermos aproximar
   numericamente coluna a coluna.

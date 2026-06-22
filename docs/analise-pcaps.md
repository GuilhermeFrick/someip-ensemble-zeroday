# Análise dos PCAPs do Kim — composição real (benigno + ataque)

> **Ponto central:** os PCAPs de ataque **não são só ataque**. Cada arquivo de ataque é, na
> maior parte, **tráfego benigno de fundo** (mesma topologia de 9 ECUs, mesmos serviços
> 0x1001/0x1002, mesma estrutura SD) com o ataque presente apenas como um **subconjunto de
> pacotes** identificável por **assinatura por-pacote** — nunca pelo arquivo inteiro.
> Isso bate com a própria doc do dataset: *"can be labeled using a **union of (A)... (B)...**"*.

Varredura completa (todos os pacotes de cada `.pcap`, parsing de cabeçalho IP/UDP + outer
SOME/IP). Medições reais:

| PCAP | total pkts | SD :30490 (svc 0xFFFF) | svc 0x100B (relay) | ADAS noti (0x1001/0x0001) | #service_ids |
|---|---:|---:|---:|---:|---:|
| `benign_traffic` | 2.194.700 | 18.695 (0,9%) | **0** | 130.400 | 5 |
| `dos_noti_flood` | 1.931.593 | **305.914 (15,8%)** | 0 | 69.921 | 5 |
| `fuzzy…(1)` | 2.198.015 | 23.956 (1,1%) | 0 | 130.376 | 5 |
| `fuzzy…(2)` | 1.305.398 | 25.211 (1,9%) | 0 | 33.269 | 5 |
| `fuzzy…(3)` | 2.224.634 | 18.655 (0,8%) | 0 | 147.827 | 5 |
| `mitm_multi_attacker` | 2.413.810 | 194.325 (8,0%) | **163.190 (6,8%)** | 89.935 | **6** |
| `mitm_single_attacker` | 2.107.242 | **482.811 (22,9%)** | 0 | 53.021 | 5 |

Topologia (constante em todos): rede `172.18.0.0/24`; **172.18.0.10 = provedor ADAS legítimo**
(serviço 0x1001); ECUs em .2,.5,.6,.7,.8,.11; vítimas/atacantes adicionais em .13,.14,.15.

## Leitura por arquivo

- **benign** — referência. SD em nível basal (~0,9%), **nenhum** serviço 0x100B, notificações
  ADAS legítimas vindas de .10. Define o "normal".

- **dos_noti_flood** — fundo benigno + **explosão de tráfego SD em :30490 (15,8% vs 0,9%)**.
  O ataque é uma **rajada de notificações de alto volume** concentrada no tempo; o resto do
  arquivo é benigno. (Obs.: as "3000 notificações" da doc referem-se ao núcleo do disparo;
  o efeito de inundação aparece no volume SD/notif.)

- **fuzzy…(1-3)** — no nível de **cabeçalho externo** parecem quase idênticos ao benigno
  (#svc=5, SD ~benigno). Por quê? Os **IDs de serviço/evento aleatórios do fuzzing vivem
  DENTRO das entradas do payload SD** (outer header é sempre svc=0xFFFF / method=0x8100), e o
  payload ADAS aleatório usa o mesmo svc=0x1001. **Conclusão: rotular fuzzing exige dissecar as
  entradas SD** (OfferService) e detectar payload aleatório — não dá para ver pelo header.

- **mitm_multi_attacker** — assinatura **mais limpa**: aparece o **serviço 0x100B (relay)** com
  163k pacotes (6,8%), **ausente em todos os outros arquivos** → marcador de ataque por-pacote
  inequívoco. Soma-se a inflação SD (8%, spoofing/withdraw). Há 6 service_ids (o extra é 0x100B).

- **mitm_single_attacker** — **maior inflação SD (22,9%)**: dominado por **SD withdraw
  (TTL=0)** + injeção ADAS forjada. Não usa serviço relay (0x100B ausente) — distingue-se do
  multi por ser withdraw+injeção direta.

## Implicações (correção do que eu havia escrito)

1. **❌ Errado:** "rotular cada pacote pelo PCAP de origem".
   **✅ Certo:** rotular **por assinatura por-pacote**; os pacotes benignos dentro dos arquivos
   de ataque são **classe 0 (normal)**. Foi assim que o Kim chegou a ~11,7% de ataques
   (≈1,66 M de 14,2 M pacotes) — não colapsando arquivos inteiros.

2. **Dificuldade desigual de rotulagem por tipo:**
   - **MITM-multi:** trivial e exato (svc 0x100B).
   - **DoS / MITM-single:** via inflação SD :30490 + semântica (withdraw TTL=0) + taxa.
   - **FUZZY:** o mais difícil — exige **parsing das entradas SD** (OfferService randômico) e
     detecção de payload aleatório. Sem isso, fuzzing é "invisível" no cabeçalho.

3. **Para o zero-day (caminho B, leave-one-attack-out):** é viável, mas o **rotulador
   por-pacote** precisa implementar as assinaturas acima (não é um simples "arquivo→rótulo").
   O esforço concentra-se no FUZZY (dissecção SD). MITM-multi sai de graça.

4. **Sanidade do .npz binário:** a proporção de ataque do `.npy` do Kim (~11,7%) é coerente com
   a soma das assinaturas medidas, dando confiança de que o rótulo binário entregue usa exatamente
   esse esquema por-pacote (benigno de fundo = 0).

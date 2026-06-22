# Plano — Simulador de Sistema + Levantamento de Sensores (geração de tráfego SOME/IP)

**Motivação.** O dataset Kim é uma **captura estática única**: balanceamento artificial, poucos
tipos de ataque, sem variação de cenário, e — como medimos — ataques furtivos que reusam campos
legítimos (limite do zero-day). Um **simulador de sistema** resolve isso: gera tráfego SOME/IP
**dinâmico e controlável**, com *ground truth* perfeito, cenários variados, balanceamento
realista e **ataques novos (zero-day) sob demanda** — exatamente o que falta para evoluir a
detecção de desconhecidos.

## 0. Referência: a cadeia de geração do Luo (e nossa versão aberta)

A ideia é **reproduzir o método de geração de dataset do Luo et al. (2023)** — que já
reproduzimos do lado do IDS — mas com ferramentas **abertas/baratas**. A cadeia original:

```
Luo:   Prescan ──► Simulink ──────► CANoe + CAPL ──────► log → CSV
       (cenário    (dinâmica do      (encapsula sinais em
        ADAS)       veículo, sinais)  SOME/IP; ATAQUE via CAPL)

Nossa: CARLA  ──► (Simulink ou ROS2/► vsomeip ───────────► PCAP → extrator → IDS
       (cenário    Python: dinâmica)  (encapsula em SOME/IP;
        + sensores)                    ATAQUE via nó malicioso)
```

| Etapa | Luo (caro) | Nossa (aberta) |
|---|---|---|
| Cenário/estrada | Prescan (Siemens) | **CARLA** |
| Dinâmica do veículo + sinais | Simulink | Simulink **ou** ROS 2/Python |
| Encapsular em SOME/IP + atacar | **CANoe + CAPL** | **vsomeip** + nó atacante |
| Saída | CSV | PCAP → nosso pipeline |

**O diferencial que o Luo destaca (e que queremos preservar):** o **payload carrega significado
ADAS real** (vem da dinâmica simulada), não bytes aleatórios — é o que permite detecção *no
payload*. CARLA + (Autoware/Simulink) fornecem essa semântica real, ao contrário de um gerador
de tráfego sintético "burro". É exatamente a vantagem que diferencia o método do Luo.

## 1. Toolchain proposta — orientada a open-source

> **Decisão de custo:** evitar ferramentas comerciais caras (Vector **CANoe**, MathWorks
> **Simulink**). O empacotamento/barramento SOME/IP é feito com **vsomeip** (implementação aberta
> do COVESA), não com CANoe. Simulink fica **opcional** (modelos de controle), com alternativa
> aberta em ROS 2/Python.

```
   CARLA  ──(sensores, física, cenários)──►  Autoware (stack autônomo, ROS 2)
     │                                              │
     │   CARLA-Autoware Bridge (ros-bridge, ROS 2)  │
     └───────────────────────┬──────────────────────┘
                              ▼
              Mapeamento serviços/eventos ROS 2  →  ECUs vsomeip
                              ▼
        vsomeip  ──►  tráfego SOME/IP real sobre Automotive Ethernet (UDP/TCP)
                              ▼
        Captura (tcpdump/scapy)  →  PCAP  →  nosso extrator (src/) → IDS (content_ext)
                              ▲
        Injetor de ataques (DoS / Fuzzy / MITM / zero-day) — nós controlados na rede
```

**Papéis:**
- **CARLA** (gratuito, Unreal): ambiente do veículo, física, sensores, cenários de tráfego.
- **Autoware** (gratuito, ROS 2): pilha de direção autônoma — produz *serviços* realistas
  (percepção, planejamento, controle) que viram tráfego SOME/IP. Integra com CARLA via o
  **CARLA-Autoware Bridge** (ros-bridge, TCP/IP ↔ ROS 2) — projeto público e mantido.
- **vsomeip** (gratuito, COVESA): cada nó/ECU vira um *application* vsomeip que oferece/assina
  serviços; gera os pacotes SOME/IP-SD + eventos/requisições reais sobre Ethernet. **Substitui o
  CANoe.**
- **Captura + IDS**: espelhamos a interface Ethernet (tcpdump/scapy) → PCAP → nosso pipeline
  (`src/someip.py`, `extract_ext.py`) → modelo unificado. Reaproveita tudo que já construímos.
- **Injeção de ataque**: um ou mais nós vsomeip maliciosos (ou um proxy) reproduzem DoS (flood),
  Fuzzy (offers/identificadores aleatórios), MITM (relay/withdraw) e **variantes novas** para
  testar zero-day com *ground truth*.

## 2. Levantamento de sensores — (a) para o simulador, (b) capacidade de processamento

Sensores típicos de um veículo autônomo (CARLA fornece todos) e sua ordem de grandeza de dados:

| Sensor | Taxa típica | Dado | Serviço SOME/IP (mapeamento) | Carga |
|---|---|---|---|---|
| Câmera (x4–8) | 30 fps, 1080p | ~1,5 Gbps bruto / ~10–30 Mbps comprimido | evento de vídeo/objetos | **Alta** (compressão na ECU) |
| LiDAR | 10–20 Hz | ~1–2 M pontos/s (~20–100 Mbps) | nuvem de pontos / objetos | **Alta** |
| Radar (x4–6) | 10–50 Hz | ~Mbps | tracks/objetos | Média |
| Ultrassom (x8–12) | 10–40 Hz | kbps | distância | Baixa |
| GPS/GNSS | 10–100 Hz | kbps | pose global | Baixa |
| IMU | 100–1000 Hz | kbps | aceleração/giro | Baixa |
| Odometria/CAN gateway | 100 Hz | kbps–Mbps | estado do veículo | Baixa |

**Implicação (b) — capacidade de processamento:** separar dois orçamentos distintos:

1. **Geração/simulação** (offline, na estação de pesquisa): CARLA + Autoware são **pesados em
   GPU** (Unreal + percepção/LiDAR). Requer GPU dedicada (≥ 8–12 GB VRAM), CPU multi-core e
   ~16–32 GB RAM. Não é o ambiente embarcado — é o "laboratório" que produz os dados.
2. **IDS inline** (alvo de deployment): já medimos
   (ver [`relatorio-tempo-real.md`](relatorio-tempo-real.md)) — inferência **0,03–0,94 ms/pacote**,
   145 k pkt/s em lote; **o gargalo é a extração de features (~45 k pkt/s em Python)**, não o
   modelo. O sensoriamento acima gera dezenas a centenas de Mbps agregados → a extração precisa
   acompanhar a taxa de pacotes do backbone (estimar pps real do mix de serviços é um sub-item).

> **Sub-tarefa de levantamento:** a partir das taxas acima, estimar **pacotes/s no backbone**
> (função do tamanho de SOME/IP por evento e da frequência de publicação) para dimensionar a
> ECU de monitoramento (extração + IDS). É o número que liga sensores ↔ capacidade.

## 3. Viabilidade do Autoware

- **Existe integração madura com CARLA** (CARLA-Autoware Bridge, ROS 2/ros-bridge). ✅
- **Vantagem:** gera *serviços* realistas (percepção→planejamento→controle), aproximando o grafo
  de comunicação SOME/IP de um veículo real — muito superior a tráfego sintético arbitrário.
- **Custo:** Autoware é pesado (ROS 2 Humble, percepção em GPU) e tem curva de setup; o bridge
  fixa versões (ex.: CARLA 0.9.x + Autoware Universe). Risco de compatibilidade de versões.
- **Veredito:** **viável e recomendado** como fonte de tráfego realista; começar com um cenário
  mínimo (1 veículo, poucos serviços) antes de escalar.

## 4. Custos / licenças

| Ferramenta | Licença | Papel | Decisão |
|---|---|---|---|
| CARLA | MIT (grátis) | ambiente/sensores | ✅ usar |
| Autoware | Apache-2.0 (grátis) | stack autônomo | ✅ usar |
| **vsomeip** | MPL-2.0 (grátis) | barramento SOME/IP | ✅ **no lugar do CANoe** |
| Vector CANoe | comercial (caro) | sim. barramento | ❌ evitar |
| Simulink | comercial (MathWorks) | modelos de controle | 🟡 opcional → alternativa ROS 2/Python |

## 5. Riscos e dependências
- **Compatibilidade de versões** CARLA↔Autoware↔ROS 2 (o bridge fixa versões).
- **Mapeamento ROS 2 → SOME/IP** não é automático: precisa de uma camada que traduza tópicos/
  serviços ROS 2 em serviços/eventos vsomeip (definir os IDs de serviço, SD, etc.). É o
  componente de engenharia mais novo do plano.
- **Recursos de hardware** para CARLA+Autoware (GPU).
- **Fidelidade do tráfego**: garantir que o SOME/IP gerado seja representativo (SD periódico,
  eventos, request/response) para que o IDS treinado nele generalize.

## 6. Roadmap incremental
1. **PoC mínima:** 2–3 ECUs vsomeip trocando eventos sintéticos → captura → roda nosso extrator
   e IDS. Valida a ponta captura→IDS **sem** CARLA. (rápido)
2. **CARLA isolado:** sensores publicando → mapear 1–2 serviços para vsomeip → tráfego dirigido
   por cenário.
3. **+ Autoware** via bridge: grafo de serviços realista.
4. **Injeção de ataques** controlada (conhecidos + novos) com *ground truth* → datasets dinâmicos.
5. **Avaliação:** re-treinar/avaliar o IDS multiclasse e o **zero-day** nos dados simulados, com
   balanceamento realista e ataques inéditos — o teste que o dataset Kim não permite.

## 7. Perguntas em aberto (para a revisão)
- Simulink é mesmo necessário, ou os modelos de controle ficam no Autoware/Python? (custo)
- Nível de fidelidade do mapeamento ROS 2 → SOME/IP exigido pela banca.
- Hardware disponível para CARLA+Autoware.
- O alvo de deployment do IDS é uma ECU específica? (define o orçamento de processamento real)

---
**Fontes (integração CARLA-Autoware):**
[CARLA-Autoware-Bridge (arXiv 2402.11239)](https://arxiv.org/abs/2402.11239) ·
[carla-simulator/carla-autoware (GitHub)](https://github.com/carla-simulator/carla-autoware)

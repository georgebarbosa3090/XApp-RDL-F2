# 01 — Arquitetura e formulação da RDL-N2

Este documento descreve o que a Fase 2 acrescenta à RDL e como o modelo aprendido está formulado, conforme o código em `cardl/`. O núcleo (percepção, TVS/EEVS, Safety Guard, grafo de conhecimento, A1, E2) é o da Fase 1 e está descrito lá: [componentes e fluxos](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/01_componentes_e_fluxos.md) e [modelo de decisão](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/02_modelo_de_decisao_h_rdl.md).

## 1. Onde a RDL-N2 entra

### 1.1 Arquitetura geral: os dois níveis, o Non-RT RIC e a RAN

Visão de ponta a ponta, conforme o que roda na bancada ([Fase 1, docs/04 §C.8](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/04_instalacao_e_operacao.md)) e na malha fechada da pilha nativa ([Fase 1, docs/08](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/08_malha_fechada.md)). As linhas cheias são mensagens; as tracejadas, configuração ou exportação.

```mermaid
flowchart TB
    subgraph NONRT["Non-RT RIC / SMO · namespace nonrtric"]
        RAPP["rApps<br/>Resource_Optimizer_GR, governança"]
        PMS["A1-PMS 2.8.1<br/>(A1MediatorAdapterI)"]
        NEO["Neo4j 5.26<br/>exportação do grafo (CronJob)"]
        RAPP --> PMS
    end

    subgraph NEAR["Near-RT RIC O-RAN SC Release J · namespace ricplt"]
        A1M["A1 Mediator"]
        E2T["E2Term"]
        PLAT["E2Mgr · SubMgr · RtMgr · AppMgr"]
        DB[("DBaaS<br/>SDL do RIC")]
    end

    subgraph XAPPS["xApps · namespace ricxapp"]
        PROP["xApps proponentes<br/>TS, AD e QP originais, qSlice, EnergySaver-GR,<br/>Load Balancer, CCO, MRO, …"]
        subgraph RDL["RDL (kpm-probe, RDL_LEVEL=N12)"]
            PER["Percepção (F1)<br/>conflitos + grafo de conhecimento"]
            ROT{"Roteador (F2)<br/>C ≥ 1,8 ou conflito<br/>recente no alvo?"}
            N1["RDL-N1 (F1)<br/>TVS / EEVS"]
            N2["RDL-N2 (F2)<br/>MAPPO com restrição"]
            SG["Refinement / Safety Guard (F1)"]
            PER --> ROT
            ROT -->|"não"| N1
            ROT -->|"sim"| N2
            N2 -.->|"reserva"| N1
            N1 --> SG
            N2 --> SG
        end
    end

    subgraph RAN["RAN simulada"]
        NORI["Bancada NORI · namespace ricsim<br/>ns-3.42 + 5G-LENA + e2sim<br/>E2 real"]
        NAT["Pilha nativa<br/>ns-3.48 + 5G-LENA v5.1<br/>sem E2: orquestrador, A1 simulada"]
    end

    PMS -->|"A1: políticas 20000, 20001, 20002"| A1M
    A1M -->|"RMR 20010"| RDL
    PROP -->|"propostas, RMR 30000"| PER
    E2T <-->|"E2AP: Setup, KPM Indication,<br/>RC Control / ACK"| NORI
    E2T <-->|"RMR"| RDL
    E2T -->|"KPM (subscrição própria)"| PROP
    PLAT --- E2T
    SG -->|"RIC Control E2SM-RC"| E2T
    RDL <-->|"estado"| DB
    RDL -.->|"exportação"| NEO
    RDL <-->|"KPM e ações por janela<br/>(co-simulação)"| NAT
```

- **Bancada NORI:** a cadeia é a da O-RAN. O KPM sai do nó E2 do NORI e chega pelo E2Term, e o Control volta pelo mesmo caminho. A governança (NetworkPolicy) impede que uma proponente fale direto com o E2Term: só a RDL envia Control.
- **Pilha nativa:** o orquestrador da Fase 1 roda as xApps e a RDL no mesmo processo e troca KPM e ações com o ns-3 a cada janela. A A1 é simulada; o SDL é o do RIC real. O multicélula pelo NORI, que poria um nó E2 por gNB, não foi concluído ([Fase 1, docs/07 §1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/01_componentes_e_fluxos.md)).
- **A1:** o tipo 20000 ajusta os pesos e limites da RDL-N1, o 20001 traz as regras do GreenRAN e o 20002 (`CARDL_Model_Policy`) liga ou desliga o MAPPO e muda a confiança mínima.

### 1.2 Dentro da RDL

A Fase 2 não tem xApp própria. Ela troca o raciocínio da `RDLxApp` da Fase 1 por um raciocínio em dois níveis e deixa todo o resto igual.

```mermaid
flowchart LR
    K["KPM (E2SM-KPM)"] --> P["Percepção (F1)<br/>conflitos diretos, indiretos, entre células"]
    X["Propostas das xApps"] --> P
    P --> R{"Roteador<br/>HierarchicalReasoning (F2)"}
    R -->|"baixa complexidade"| N1["RDL-N1: TVS/EEVS (F1)"]
    R -->|"alta complexidade"| N2{"RDL-N2<br/>CARDLReasoning (F2)"}
    N2 -->|"no escopo e com política"| M["MAPPO<br/>(checkpoint conferido por sha256)"]
    N2 -->|"fora do escopo, sem política,<br/>baixa confiança ou fora do orçamento"| N1
    M --> S["Refinement / Safety Guard (F1)"]
    N1 --> S
    S --> C["RIC Control E2SM-RC"]
    A["A1 20002 (Non-RT RIC)"] -.->|"liga/desliga o MARL,<br/>confiança mínima"| N2
```

- **A Fase 1 ainda pode barrar a decisão.** O que o MAPPO escolhe passa pelo mesmo Safety Guard e refinamento que qualquer decisão da RDL-N1.
- **A reserva é sempre a RDL-N1.** Quando o MAPPO não decide, decide o TVS/EEVS, e o motivo fica no registro.
- **Dependência, não cópia.** O pacote da Fase 1 (`xapp-rdl-f1`) é fixado por commit no `pyproject.toml`. Na malha fechada, o orquestrador da Fase 1 lê o código da Fase 2 de `RDL_F2_ROOT`.

## 2. Módulos

| Arquivo | Conteúdo |
| :-- | :-- |
| `cardl/hierarchy.py` | `HierarchicalReasoning`: decide se o conflito fica na RDL-N1 ou sobe à RDL-N2 (§3) e grava o rastro de cada decisão |
| `cardl/engine.py` | `CARDLReasoning` (subclasse do `Reasoning` da Fase 1): checagem de escopo, inferência do MAPPO, reserva com motivo, A1 20002; `build_cardl_xapp()` monta a `RDLxApp` com esse raciocínio |
| `cardl/families.py` | classificação dos conflitos em famílias (§6) e registro de políticas por família |
| `cardl/marl/env.py` | ambiente calibrado da família A (§4) |
| `cardl/marl/env_celula.py` | ambiente do próximo retreino: um teto por célula e KPM por fatia, checkpoints `celula-v3` ([docs/05](05_treino_mappo_calibrado.md) §8) |
| `cardl/marl/calibration.py` | curva teto de PRB → vazão medida no NORI (`cardl/calibration/slice_cap_curve_v5.json`, sha256 conferido ao carregar) |
| `cardl/marl/mappo.py` | MAPPO com crítico centralizado, mascaramento e multiplicador de Lagrange (§5) |
| `cardl/marl/baselines.py` | B0, B1, B2 e B3 no mesmo ambiente; B3 é o `Reasoning` real da Fase 1 |
| `cardl/marl/train.py`, `select.py` | treino com proveniência e seleção por critério fixado ([docs/05](05_treino_mappo_calibrado.md) §4) |
| `cardl/marl/env_handover_prb.py`, `env_familias.py`, `train_familias.py` | ambientes e treino das outras famílias ([docs/07](07_ambiente_ampliado_rdl_n2.md)) |

## 3. Roteamento entre os níveis

Detalhes e variáveis de ambiente em [docs/06](06_rdl_hierarquica_malha_fechada.md) §1. Em resumo, um conflito sobe à RDL-N2 quando vale qualquer uma das condições:

1. a complexidade C(c, s) da Fase 1 é pelo menos 1,8. Pela fórmula da Fase 1, isso vale para qualquer conflito indireto ou entre células, e para um conflito direto com 5 ou mais propostas ou mais de um parâmetro;
2. o grafo de conhecimento registra pelo menos 1 outro conflito no mesmo alvo (nó e parâmetro) nos últimos 5 s de tempo simulado.

O resto fica na RDL-N1, com decisão idêntica à do baseline B3.

Na RDL-N2, o conflito volta à RDL-N1 (`CARDLReasoning`) quando:

- não há checkpoint, ou o sha256 dele difere do esperado;
- o conflito está fora do escopo de qualquer política carregada (hoje, tudo o que não é disputa direta de teto de PRB);
- a probabilidade da ação escolhida fica abaixo da confiança mínima (0,5);
- a inferência passa do orçamento de tempo (20 ms);
- há mais pedidos do que a política aceita: 3 na família A e, em regra, 2 nas outras (§6.1);
- o MAPPO escolhe uma posição sem candidata. No modelo em uso, o no-op é proibido no motor; nos checkpoints `motor-v2`, ele mantém o teto em vigor ([docs/05](05_treino_mappo_calibrado.md) §7);
- a política A1 20002 desliga o MARL.

Com `CARDL_FAMILIA_A=regra`, uma regra fixa sobre o KPM por fatia decide no lugar do modelo da família A, com o mesmo roteamento ([docs/05](05_treino_mappo_calibrado.md) §8). Com `CARDL_FAMILIA_A=regra_medida`, a mesma regra usa também as vazões já medidas com outros tetos ([docs/05](05_treino_mappo_calibrado.md) §9). É o que a implantação da Fase 1 usa desde 2026-12-17, depois de vencer a `regra` no RIC real. Sem a variável, o motor usa o modelo.

## 4. Formulação: o CMDP da família A

O único modelo selecionado em `experiments/training/selection.json` é o da família A; desde 2026-12-17 a implantação usa a regra fixa no lugar dele. Ele trata a disputa direta pelo teto de PRB de uma fatia no mesmo gNB. O ambiente (`cardl/marl/env.py`) é um processo de decisão de Markov com restrição (CMDP) e dois agentes.

| Elemento | Definição no código |
| :-- | :-- |
| Agentes | 2: o teto de PRB da fatia crítica (0) e o da fatia eMBB (1) |
| Passo | uma janela de decisão; 96 passos por episódio, com perfil diário de demanda |
| Propostas por janela | até 3 por fatia: RANSlicer (teto que atende a demanda com 10 % de margem; prioridade 90 na crítica e 70 na eMBB), EnergySaver (60 % do necessário, prioridade 65), Rogue (fora dos limites, em 10 % das janelas) |
| Ações | escolher uma das 3 propostas ou manter o teto atual (no-op): 4 ações |
| Máscara | ações que o Safety Guard da Fase 1 rejeitaria (`Refinement.check_bounds`) ficam proibidas; a do Rogue sempre fica |
| Observação | 19 valores por agente: identificação do agente (2), demanda e teto das duas fatias (4), satisfação da própria fatia (1) e, para cada uma das 3 propostas, presença, valor, prioridade e se vem de xApp de energia (12) |
| Transição | vazão servida = vazão base × razão(teto), pela curva medida no NORI, limitada pela demanda |

A recompensa de cada passo é

$$R_t = 0{,}6\,\big(0{,}6\,\sigma_{\text{crit}} + 0{,}4\,\sigma_{\text{eMBB}}\big) + 0{,}3\,(1 - \rho_{\text{PRB}}) - 0{,}1\,\frac{n_{\text{mudanças}}}{2}$$

com $\sigma$ = fração da demanda atendida em cada fatia, $\rho_{\text{PRB}}$ = soma dos tetos (até 100 %) como aproximação dos PRBs ativos, e $n_{\text{mudanças}}$ = número de tetos alterados no passo.

O custo é $c_t = 1$ quando a fatia crítica recebe menos de 95 % da demanda, e 0 caso contrário. A política maximiza a recompensa descontada sujeita a $\mathbb{E}[c_t] \le 0{,}05$, ou seja, violação do SLA crítico em no máximo 5 % das janelas.

**Limite.** O ambiente é um substituto calibrado (`publication_eligible: false`). Os resultados dele servem para treinar e escolher a política, não como evidência de RAN.

## 5. MAPPO com restrição

| Item | Valor (`MappoConfig`) |
| :-- | :-- |
| Ator | compartilhado entre os agentes, 2 camadas de 64, saída categórica mascarada |
| Crítico | centralizado (estado global), com duas saídas: valor da recompensa e valor do custo |
| Otimização | PPO com clip 0,2; γ = 0,97; GAE λ = 0,95; 4 épocas; minilote de 256; entropia 0,01; taxa de aprendizado 3×10⁻⁴ no ator e 10⁻³ no crítico |
| Restrição | multiplicador de Lagrange por ascensão dual (início 0,5; passo 0,05), com alvo no limite de custo de 5 % |
| Determinismo | sementes de `random`, NumPy e PyTorch fixas, um thread, algoritmos reprodutíveis (`set_determinism`) |


### 5.1 Sequência de uma decisão (inferência)

O que acontece com um conflito de alta complexidade na janela de decisão, conforme `cardl/hierarchy.py` (`route`, `resolve`) e `cardl/engine.py` (`_resolve`, `_marl_ineligible`, `_resolve_by_mappo`). A `RDLxApp` é a da Fase 1, que também faz a percepção, a validação e o envio.

```mermaid
sequenceDiagram
    autonumber
    participant X as xApps proponentes
    participant APP as RDLxApp (F1)<br/>Percepção
    participant KG as Grafo de conhecimento
    participant R as Roteador<br/>HierarchicalReasoning
    participant N2 as RDL-N2<br/>CARDLReasoning
    participant M as Ator MAPPO<br/>(checkpoint com sha256)
    participant N1 as RDL-N1<br/>TVS / EEVS
    participant SG as Refinement /<br/>Safety Guard (F1)
    participant RAN as RAN<br/>(E2Term → NORI, ou ns-3 nativo)

    X->>APP: propostas da janela (RMR 30000)
    APP->>KG: registra o conflito
    APP->>R: resolve(conflito)
    R->>R: complexidade C(c,s)
    R->>KG: conflitos no mesmo alvo nos últimos 5 s
    alt C < 1,8 e nenhum conflito recente
        R->>N1: resolve (baixa complexidade)
        N1-->>R: ação vencedora
    else C ≥ 1,8 ou conflito recente
        R->>N2: resolve
        N2->>N2: família (classify) e elegibilidade
        Note over N2: inelegível: xApp de teste ou evento do cenário,<br/>sem checkpoint, MARL desligado pela A1 20002,<br/>tipo ou parâmetro fora do escopo, candidatas demais
        alt elegível
            N2->>M: observação (19 valores) e máscara
            Note over M: agente (fatia crítica se prioridade ≥ 90),<br/>demanda do KPM, teto vigente,<br/>até 3 candidatas × 4 atributos
            M-->>N2: probabilidades das 4 ações (3 candidatas + no-op)
            N2->>N2: argmax e conferências
            alt candidata, confiança ≥ 0,5 e tempo ≤ 20 ms
                N2-->>R: ação vencedora (origem MAPPO)
            else no-op, confiança baixa, estouro do tempo ou erro
                N2->>N1: reserva
                N1-->>R: ação vencedora (origem RDL-N1, com o motivo)
            end
        else inelegível
            N2->>N1: reserva
            N1-->>R: ação vencedora (origem RDL-N1, com o motivo)
        end
    end
    R->>R: rastro: nível, família, C, origem, confiança, latência, motivo
    R-->>APP: resolução
    APP->>SG: valida limites físicos, histerese e frequência por alvo
    alt aprovada
        SG->>RAN: RIC Control E2SM-RC
        RAN-->>SG: ACK ou Failure (sem resposta: timeout e rollback)
    else recusada
        SG-->>APP: recusa registrada
    end
```

### 5.2 Sequência do treino

O treino roda fora da RAN, no ambiente calibrado da família A (`cardl/marl/env.py`), conforme `cardl/marl/train.py` (`train_seed`) e `cardl/marl/mappo.py` (`update`).

```mermaid
sequenceDiagram
    autonumber
    participant T as train_seed
    participant ENV as CalibratedSliceEnv<br/>(2 agentes, 96 passos)
    participant A as Ator compartilhado
    participant C as Crítico centralizado<br/>(valor de R e de custo)
    participant L as Multiplicador λ

    loop a cada 4 episódios, até o total de --episodes (padrão 400)
        loop 4 episódios
            T->>ENV: reset(semente sorteada)
            loop 96 passos
                ENV->>A: observação de cada agente
                A-->>ENV: ações amostradas (máscara aplicada)
                ENV-->>T: recompensa R, custo (1 se a fatia crítica < 95 % da demanda), estado global
            end
        end
        T->>C: valores de R e do custo no estado global
        C-->>T: vantagens GAE (γ = 0,97 e λ_GAE = 0,95) de R e do custo
        T->>L: λ atual
        T->>A: PPO com clip 0,2, 4 épocas, minilote 256,<br/>vantagem lagrangiana = A_R − λ·A_custo
        T->>C: regressão dos retornos (erro quadrático)
        T->>L: λ ← max(0, λ + 0,05 · (custo médio − 0,05))
    end
    T->>T: salva o checkpoint (sha256) e o manifesto (commits, curva de calibração)
    T->>ENV: avaliação nas sementes 9001–9020 contra B0–B3
```

A seleção entre as sementes treinadas e os resultados estão em [docs/05](05_treino_mappo_calibrado.md).

## 6. Famílias de conflito

`cardl/families.py` classifica cada conflito pelo tipo (os tipos e os cenários são os da Fase 1: [docs/03 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/03_cenarios_e_conflitos.md)) e pelos parâmetros das ações. A RDL-N2 só decide uma família se houver política selecionada para ela. A coluna "Onde apareceu" vem das primeiras rodadas em malha fechada ([docs/07](07_ambiente_ampliado_rdl_n2.md) §1 e §8).

| Família | Conflito | Onde apareceu | Situação |
| :-: | :-- | :-- | :-- |
| A | direto, teto de PRB | S6 | política treinada e selecionada (semente 101, sha256 `bbbef58d…`); é a usada na campanha em malha fechada |
| B | indireto ou entre células, recursos da célula (teto de PRB, potência, peso do escalonador) | S1, S3, S6, S6E, S12 | treinada com o RIC real; repete sempre a mesma ação ([docs/07](07_ambiente_ampliado_rdl_n2.md) §13) |
| C | indireto, handover × teto de PRB | S2, S5, S11, G1 | treinada com o RIC real; repete sempre a mesma ação (§13) |
| D | energia × mobilidade (estado de célula, potência, handover) | S6E, S13, S15 | treinada com o RIC real, com só 23 conflitos; repete sempre a mesma ação; coleta encerrada (§13) |
| E | direto em potência, peso do escalonador, margem A3 ou estado de célula | S4 e S6E | treinada com o RIC real; escolhe conforme a situação (§13) |
| M | margem A3 × handover (MRO × Load Balancer ou Traffic Steering) | S5 | sem política em uso; coleta no RIC real em curso ([docs/07](07_ambiente_ampliado_rdl_n2.md) §16) |
| P | ping-pong de handover entre células | S5 | não passa pela RDL-N2: a proteção da Fase 1 decide antes do raciocínio |

Conflitos implícitos, conflitos com a xApp Rogue e eventos agendados do cenário (`fault_injector`) não pertencem a nenhuma família e ficam com a Fase 1. Detalhes em [docs/07](07_ambiente_ampliado_rdl_n2.md).

As políticas de B, C, D e E só são usadas com `CARDL_FAMILIES_SELECTION`. Sem ela, só a família A tem política, e a RDL-N2 devolve quase todos os outros conflitos à RDL-N1. Na primeira rodada do S5 com UEs em movimento, o braço N12 ficou idêntico ao B3, ação por ação ([docs/06](06_rdl_hierarquica_malha_fechada.md) §5).

> **IMPORTANTE (2026-12-31): a Beamformer mudou na Fase 1.** Ela só ajustava a potência; agora ajusta a largura do feixe (`BEAM_COLUMNS`), no cenário novo S6F ([docs/08 da Fase 1, §4.4](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/beamformer-feixes/docs/08_malha_fechada.md#44-xapps-próprias), achado 124). A mudança está no ramo `feat/beamformer-feixes` da Fase 1 e ainda não foi validada no RIC real. O efeito na RDL-N2 está no [docs/07](07_ambiente_ampliado_rdl_n2.md) §17.

### 6.1 Quantos pedidos o MAPPO aceita num conflito

Registrado em 2026-12-28. "Pedido" é uma ação candidata: o que uma xApp propõe para um alvo.

| Família | Pedidos que a política aceita | Acima disso |
| :-: | :-- | :-- |
| A | até 3 (`SLOTS`) | decide a RDL-N1 |
| B, C, D, E e M | até 2 (`max_candidates`) | decide a RDL-N1, salvo se os pedidos formarem só dois lados |

Descrição: um lado reúne os pedidos da mesma xApp para o mesmo parâmetro, como a CCO contra vários handovers do Traffic Steering ([docs/07](07_ambiente_ampliado_rdl_n2.md) §10.2). Na família A dos checkpoints `motor-v2` e `celula-v3` e das regras fixas, o valor em vigor não conta como pedido.

**De onde vem o limite.** Ele vem de como o modelo foi montado, e não do tempo de resposta:

1. **Entrada e saída fixas.** Na família A, a rede selecionada (`bbbef58d…`) recebe 19 números: 7 sobre a fatia e 4 para cada um dos 3 pedidos. Ela devolve 4 notas: uma por pedido e uma para manter o valor atual. Não há onde colocar um quarto pedido.
2. **Treino com poucas xApps.** Eram RANSlicer, EnergySaver e, em 10 % das janelas, a Rogue, sempre barrada pelo Safety Guard. A rede selecionada, portanto, só aprendeu a escolher entre dois pedidos válidos. O retreino do [docs/05](05_treino_mappo_calibrado.md) §7 já usa um terceiro pedido legítimo, mas não foi posto em uso.
3. **Combinações que dobram.** Nas outras famílias, a rede escolhe que pedidos manter. Com 2 são 4 combinações; com 3, 8; com 10, 1.024.

**Por que a RDL-N1 assume.** Cortar a lista descartaria pedidos sem avaliar. A RDL-N1 compara qualquer quantidade, e o motivo fica no registro (`fallback_reason`).

**Quanto isso pesa.** Contagem nas 20 execuções de referência do [pré-registro 23](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/preregistros/23_variacoes_mappo.md), no RIC real:

| xApps | 6 | 8 | 10 | 12 | Total |
| :-- | --: | --: | --: | --: | --: |
| Decisões | 689 | 679 | 623 | 1.344 | 3.335 |
| Devolvidas por excesso de pedidos | 94 | 37 | 34 | 48 | 213 |
| Proporção | 13,6 % | 5,4 % | 5,5 % | 3,6 % | 6,4 % |

Descrição: conta decisões, e não conflitos diferentes. Refeita por [`contar_excesso_pedidos.py`](../experiments/closed_loop/contar_excesso_pedidos.py) ([JSON](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/dados-brutos/experiments/closed_loop/excesso_pedidos_pr23.json)).

- **Todas tinham exatamente 3 pedidos.** São 203 da família B, sempre uma cota de PRB contra duas potências, e 10 da E, com três potências. A família A nunca passou do limite.
- **O peso não cresceu de 6 a 12 xApps.** Com mais xApps, ele só cresceria se mais delas disputassem na mesma janela, o que não foi medido.

#### Três formas de remover o limite

| | Caminho | Novo treino? | Efeito |
| :-: | :-- | :-: | :-- |
| 1 | a RDL-N1 separa os melhores pedidos, e o MAPPO decide entre eles | não | simples, mas a RDL-N1 pode tirar o melhor pedido antes |
| 2 | mais posições na rede | sim | só empurra o limite; nas famílias B a M, as combinações continuam dobrando |
| 3 | uma rede que dá nota a cada pedido, com os mesmos pesos | sim | aceita qualquer quantidade, sem depender da ordem de chegada |

#### A terceira forma em detalhe

> Proposta. Nada disto está implementado, treinado ou medido.

**A ideia.** A rede atual é como um formulário com três linhas: o quarto pedido não cabe, e cada linha é lida de um jeito. A proposta troca o formulário por um avaliador. Ele lê um pedido por vez, sempre com o mesmo critério, e dá uma nota. Com 3 ou 30 pedidos, o avaliador é o mesmo; só trabalha mais vezes.

```mermaid
flowchart LR
    P["Pedidos do conflito<br/>1, 2, …, n"] --> L["1. Leitura<br/>a mesma rede para cada pedido"]
    K["KPM da célula e<br/>valores em vigor"] --> L
    L --> R["2. Resumo do grupo<br/>média e máximo"]
    L --> N["3. Nota de cada pedido<br/>a mesma rede para todos"]
    R --> N
    R --> M["Nota de manter<br/>o valor em vigor"]
    N --> E["4. Escolha em cada alvo<br/>a maior nota admissível"]
    M --> E
    G["Safety Guard<br/>barra pedidos inseguros"] --> E
```

**Descrição:** as etapas 1 e 3 usam os mesmos pesos para todos os pedidos. O número de pedidos muda quantas vezes elas rodam, e não o tamanho da rede.

1. **Leitura.** Cada pedido $x_i$ (parâmetro, valor, prioridade, diferença para o valor em vigor) é lido junto com a situação da célula $g$: $h_i = \phi(x_i, g)$.
2. **Resumo do grupo.** A média e o máximo das leituras formam $m$. É assim que um pedido "sabe" contra quem disputa. Média e máximo não mudam com a ordem.
3. **Nota.** Cada pedido recebe $s_i = \psi(h_i, m, g)$. Manter o valor em vigor também recebe uma nota, $s_0 = \psi_0(m, g)$.
4. **Escolha.** Os pedidos barrados pelo Safety Guard saem. Em cada alvo (célula e parâmetro), as notas viram probabilidades (softmax) e vence a maior.

**Exemplo.** É o caso mais comum acima: ISAC Radar pede cota de PRB; Beamformer e CCO pedem potência, na mesma célula. As notas são inventadas, só para mostrar a conta.

| Alvo | Opção | Nota | Probabilidade | Resultado |
| :-- | :-- | --: | --: | :-- |
| Potência | Beamformer | 1,9 | 72 % | vence |
| Potência | CCO | 0,6 | 20 % | |
| Potência | manter | −0,3 | 8 % | |
| Cota de PRB | ISAC Radar | 0,2 | 33 % | |
| Cota de PRB | manter | 0,9 | 67 % | vence |

- **Hoje:** são 3 pedidos na família B, e o caso volta à RDL-N1.
- **Com um quarto pedido**, por exemplo de potência do EnergySaver: entra mais uma linha na tabela. A rede é a mesma, e todas as notas são refeitas, porque o resumo do grupo mudou.
- **Em outra ordem de chegada:** a tabela é a mesma.

**O que ela resolve:**

| Problema de hoje | Por que deixa de existir |
| :-- | :-- |
| limite de 2 ou 3 pedidos | a rede roda uma vez por pedido |
| combinações que dobram | cada alvo escolhe uma opção: 10 pedidos dão 10 notas, mais a de manter em cada alvo, e não 1.024 combinações |
| escolha pela posição, e não pelo conteúdo ([docs/05](05_treino_mappo_calibrado.md) §6) | não existe posição na entrada |

**O que ela não resolve:**

- **Não decide melhor só por isso.** Ela aceita mais pedidos; acertar depende dos dados de treino.
- **Quantidades nunca vistas continuam incertas.** Treinada com até 10 pedidos, ela roda com 30, mas o acerto precisa ser medido.
- **A confiança se divide.** Com muitas opções, a maior probabilidade pode cair abaixo de 0,5 mesmo quando a escolha é clara, e o caso voltaria à RDL-N1. O limiar teria de ser refeito, com a calibração do [docs/05](05_treino_mappo_calibrado.md) §10.2.
- **O resumo perde detalhe.** Média e máximo não guardam a relação entre dois pedidos específicos. Se isso pesar, o passo seguinte é a atenção entre pedidos, mais cara.

**O que seria preciso fazer:**

1. **Ambiente:** gerar de 2 a 10 pedidos legítimos por conflito, com valores, prioridades e ordem sorteados.
2. **Rede e treino:** trocar o ator e a entrada do crítico. O PPO, o custo e a máscara de segurança continuam.
3. **Dados:** as 213 decisões acima foram da RDL-N1 e não mostram o que a outra escolha daria. Falta uma coleta com exploração em conflitos de 3 ou mais pedidos.
4. **Testes antes do RIC real:** a mesma escolha em todas as ordens; empate ou ganho contra o modelo atual com 2 e 3 pedidos; acerto com mais pedidos do que no treino; e comparação com a regra com medidas.
5. **RIC real:** pré-registro próprio.

A base é a de *Deep Sets* ([Zaheer et al., 2017](https://arxiv.org/abs/1703.06114)): funções sobre conjuntos, que não dependem da ordem nem do tamanho.

**Prioridade: baixa por enquanto.** O treino do MAPPO não melhorou a satisfação no pré-registro 23, e falta comparar a RDL hierárquica com a RDL-N1 sozinha nas mesmas condições. Se a N2 não vencer a N1 onde já decide, aceitar mais pedidos não traz ganho.

## 7. Interfaces O-RAN

A Fase 2 não fala E2 nem A1 diretamente: usa as da Fase 1. As versões de E2AP, E2SM-KPM e E2SM-RC estão na [matriz de versões E2 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/e2/version-matrix.md). A única interface própria da Fase 2 é o tipo de política A1 20002 (`CARDL_Model_Policy`), cujo esquema também é definido na Fase 1. Ele liga e desliga o MARL e ajusta a confiança mínima.

## 8. Versão anterior deste documento

Até 2026-12-15 este documento descrevia uma arquitetura que não corresponde ao código:
- uma árvore `src/` que não é a da Fase 2;
- níveis de "gêmeo digital" (NDT) e um grafo em Neo4j que nunca foram implementados;
- modelos analíticos de capacidade, fila e energia que não são usados pela RDL-N2;
- números sem execução que os sustentasse.

A versão antiga continua no histórico do git (`git show 57962542:docs/01_arquitetura_e_modelagem.md`).

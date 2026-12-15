# 01 — Arquitetura e formulação da RDL-N2

Este documento descreve o que a Fase 2 acrescenta à RDL e como o modelo aprendido está formulado, conforme o código em `cardl/`. O núcleo (percepção, TVS/EEVS, Safety Guard, grafo de conhecimento, A1, E2) é o da Fase 1 e está descrito lá: [componentes e fluxos](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/01_componentes_e_fluxos.md) e [modelo de decisão](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/02_modelo_de_decisao_h_rdl.md).

## 1. Onde a RDL-N2 entra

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
| `cardl/marl/calibration.py` | curva teto de PRB → vazão medida no NORI (`cardl/calibration/slice_cap_curve_v5.json`, sha256 conferido ao carregar) |
| `cardl/marl/mappo.py` | MAPPO com crítico centralizado, mascaramento e multiplicador de Lagrange (§5) |
| `cardl/marl/baselines.py` | B0, B1, B2 e B3 no mesmo ambiente; B3 é o `Reasoning` real da Fase 1 |
| `cardl/marl/train.py`, `select.py` | treino com proveniência e seleção por critério fixado ([docs/15](15_treino_mappo_calibrado.md) §4) |
| `cardl/marl/env_handover_prb.py`, `env_familias.py`, `train_familias.py` | ambientes e treino das outras famílias ([docs/17](17_ambiente_ampliado_rdl_n2.md)) |

## 3. Roteamento entre os níveis

Detalhes e variáveis de ambiente em [docs/16](16_rdl_hierarquica_malha_fechada.md) §1. Em resumo, um conflito sobe à RDL-N2 quando vale qualquer uma das condições:

1. a complexidade C(c, s) da Fase 1 é pelo menos 1,8. Pela fórmula da Fase 1, isso vale para qualquer conflito indireto ou entre células, e para um conflito direto com 5 ou mais propostas ou mais de um parâmetro;
2. o grafo de conhecimento registra pelo menos 1 outro conflito no mesmo alvo (nó e parâmetro) nos últimos 5 s de tempo simulado.

O resto fica na RDL-N1, com decisão idêntica à do baseline B3.

Na RDL-N2, o conflito volta à RDL-N1 (`CARDLReasoning`) quando:

- não há checkpoint, ou o sha256 dele difere do esperado;
- o conflito está fora do escopo de qualquer política carregada (hoje, tudo o que não é disputa direta de teto de PRB);
- a probabilidade da ação escolhida fica abaixo da confiança mínima (0,5);
- a inferência passa do orçamento de tempo (20 ms);
- o MAPPO escolhe o no-op ou uma proposta que não está entre as candidatas;
- a política A1 20002 desliga o MARL.

## 4. Formulação: o CMDP da família A

O único modelo treinado e em uso é o da família A: disputa direta pelo teto de PRB de uma fatia no mesmo gNB. O ambiente (`cardl/marl/env.py`) é um processo de decisão de Markov com restrição (CMDP) e dois agentes.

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

Treino, seleção e resultados no ambiente estão em [docs/15](15_treino_mappo_calibrado.md).

## 6. Famílias de conflito

`cardl/families.py` classifica cada conflito pelo tipo (os tipos e os cenários são os da Fase 1: [docs/03 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/03_cenarios_e_conflitos.md)) e pelos parâmetros das ações. A RDL-N2 só decide uma família se houver política selecionada para ela. A coluna "Onde apareceu" vem das primeiras rodadas em malha fechada ([docs/17](17_ambiente_ampliado_rdl_n2.md) §1 e §8).

| Família | Conflito | Onde apareceu | Situação |
| :-: | :-- | :-- | :-- |
| A | direto, teto de PRB | S6 | política treinada e selecionada (semente 101, sha256 `bbbef58d…`); é a usada na campanha em malha fechada |
| B | indireto, recursos da célula (teto de PRB, potência, peso do escalonador) | S1, S3, S6, S12 | sem política (poucos contextos reais) |
| C | indireto, handover × teto de PRB | S2, S5, S11, G1 | ambiente calibrado implementado, sem política treinada |
| D | energia × mobilidade (estado de célula, potência, handover) | S13, S15 | treino preliminar de 2026-11-22: política constante; checkpoint fora do repositório e fora da campanha |
| E | direto em potência, peso do escalonador, margem A3 ou estado de célula | quase todo no S4 (EnergySaver × CCO) | idem |
| M | margem A3 × handover (MRO × Traffic Steering) | rodadas de 2026-11-22 | treinada, não selecionada |
| P | ping-pong de handover entre células | S5 | não passa pela RDL-N2: a proteção da Fase 1 decide antes do raciocínio |

Conflitos implícitos, conflitos com a xApp Rogue e eventos agendados do cenário (`fault_injector`) não pertencem a nenhuma família e ficam com a Fase 1. Detalhes em [docs/17](17_ambiente_ampliado_rdl_n2.md).

Consequência: com só a família A selecionada, a RDL-N2 recebe muitos conflitos e devolve quase todos à RDL-N1. Na primeira rodada do S5 com UEs em movimento, o braço N12 ficou idêntico ao B3, ação por ação ([docs/16](16_rdl_hierarquica_malha_fechada.md) §5).

## 7. Interfaces O-RAN

A Fase 2 não fala E2 nem A1 diretamente: usa as da Fase 1. As versões de E2AP, E2SM-KPM e E2SM-RC estão na [matriz de versões E2 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/e2/version-matrix.md). A única interface própria da Fase 2 é o tipo de política A1 20002 (`CARDL_Model_Policy`), cujo esquema também é definido na Fase 1. Ele liga e desliga o MARL e ajusta a confiança mínima.

## 8. Versão anterior deste documento

Até 2026-12-15 este documento descrevia uma arquitetura que não corresponde ao código:
- uma árvore `src/` que não é a da Fase 2;
- níveis de "gêmeo digital" (NDT) e um grafo em Neo4j que nunca foram implementados;
- modelos analíticos de capacidade, fila e energia que não são usados pela RDL-N2;
- números sem execução que os sustentasse.

A versão antiga continua no histórico do git (`git show 57962542:docs/01_arquitetura_e_modelagem.md`).

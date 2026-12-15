# Contrato entre a Fase 1 (RDL-N1) e a Fase 2 (RDL-N2)

A versão de referência é a da Fase 1 ([`XApp-RDL-F1/docs/compliance/PHASE1_PHASE2_SYNC_CONTRACT.md`](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/compliance/PHASE1_PHASE2_SYNC_CONTRACT.md)). Este documento registra como a Fase 2 o cumpre.

## 1. Princípios

1. **A segurança é da Fase 1.** Toda ação escolhida pela Fase 2 passa pelo Safety Guard e pelo refinamento da Fase 1.
2. **Os tipos de dados são da Fase 1.** A Fase 2 não redefine `XAppAction`, `ConflictEvent`, `ConflictSet`, `ResolutionAction` nem `RDLDecision`. Ela usa os campos opcionais que a Fase 1 reservou para ela: `context_features` e `confidence_score` em `XAppAction`; `graph_embedding` e `topology_state` em `ConflictSet`; `marl_agent_id` e `reward_estimate` em `RDLDecision`.
3. **A reserva é a Fase 1.** Quando a RDL-N2 não decide, decide a RDL-N1 (TVS/EEVS), com o motivo registrado.

## 2. Como a Fase 2 cumpre

| Item | Como |
| :-- | :-- |
| Código do núcleo | dependência do pacote `xapp-rdl-f1`, fixada por commit no `pyproject.toml`; nenhuma cópia do núcleo neste repositório |
| Ponto de extensão | `CARDLReasoning` e `HierarchicalReasoning` são subclasses do `Reasoning` da Fase 1; `install_reasoning` os põe na `RDLxApp` da Fase 1 |
| Estado compartilhado | SDL do RIC (DBaaS), como na Fase 1; sem DBaaS, o treino e os testes param |
| Política A1 | tipo 20002 (`CARDL_Model_Policy`), com esquema definido na Fase 1: liga e desliga o MARL e ajusta a confiança mínima |
| Reserva | sem checkpoint ou com sha256 divergente, conflito fora do escopo, confiança abaixo de 0,5, inferência acima de 20 ms (`CARDL_TIME_BUDGET_MS`) ou MARL desligado pela A1 |
| Rastro | cada decisão grava origem (MAPPO ou RDL-N1), família, confiança, latência e motivo da reserva; na malha fechada, isso vai ao `raw/closed_loop_log.jsonl` da Fase 1 |
| Verificação | `tests/test_cardl.py::test_reserve_gate_latency_within_budget` exige uma decisão em toda chamada; `tests/test_hierarchy.py` cobre o roteamento e o rastro; na Fase 1, `tests/unit/test_closed_loop_n12.py` cobre a integração |

## 3. Repositórios

| Repositório | Papel |
| :-- | :-- |
| `georgebarbosa3090/XApp-RDL-F1` | núcleo, xApps, cenários, malha fechada, bancada NORI, execuções e certificação |
| `georgebarbosa3090/XApp-RDL-F2` | motor da RDL-N2, ambientes de treino, MAPPO, checkpoints e seleção |

## 4. Versão anterior

A versão anterior marcava como verificados itens que não estavam, como a reserva em até 200 ms e uma `provenance_policy.yaml`. Descrevia também um "ContextEngine" com GNN que não existe. Continua no histórico do git.

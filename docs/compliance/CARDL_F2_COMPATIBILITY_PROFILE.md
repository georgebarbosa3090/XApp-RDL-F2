# Perfil de compatibilidade da Fase 2 (RDL-N2)

Situação em 2026-12-15, conferida no código e no CI da `main` (`5796254`).

## 1. Relação com a Fase 1

A Fase 2 é uma camada sobre a RDL-N1, não uma xApp à parte:

- **Dependência.** O núcleo da Fase 1 é instalado como pacote (`xapp-rdl-f1[oran]`, fixado por commit no `pyproject.toml`, hoje `609a8d31`). Na malha fechada, o orquestrador da Fase 1 lê o código da Fase 2 de `RDL_F2_ROOT`, e o manifesto de cada execução grava o commit das duas fases.
- **Barreira de segurança.** Toda ação escolhida pela RDL-N2 passa pelo `Refinement` / Safety Guard da Fase 1 (limites físicos, histerese, limite de frequência por alvo) e é recusada se violá-lo.
- **Reserva.** Sem modelo, fora do escopo, com confiança baixa ou fora do orçamento de tempo, decide a RDL-N1 ([docs/01](../01_arquitetura_e_modelagem.md) §3).
- **Versões O-RAN.** As da Fase 1 (E2AP, E2SM-KPM, E2SM-RC, O-RAN SC): ver a [matriz de versões E2 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/e2/version-matrix.md). A Fase 2 não tem codec nem conexão E2 próprios.

### Como a Fase 2 cumpre o contrato F1↔F2

O contrato é o da Fase 1 ([`PHASE1_PHASE2_SYNC_CONTRACT.md`](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/compliance/PHASE1_PHASE2_SYNC_CONTRACT.md)).

| Item | Como |
| :-- | :-- |
| Código do núcleo | dependência do pacote `xapp-rdl-f1`, fixada por commit no `pyproject.toml`; nenhuma cópia do núcleo neste repositório |
| Ponto de extensão | `CARDLReasoning` e `HierarchicalReasoning` são subclasses do `Reasoning` da Fase 1; `install_reasoning` os põe na `RDLxApp` da Fase 1 |
| Estado compartilhado | SDL do RIC (DBaaS), como na Fase 1; sem DBaaS, o treino e os testes param |
| Política A1 | tipo 20002 (`CARDL_Model_Policy`), com esquema definido na Fase 1: liga e desliga o MARL e ajusta a confiança mínima |
| Reserva | sem checkpoint ou com sha256 divergente, conflito fora do escopo, confiança abaixo de 0,5, inferência acima de 20 ms (`CARDL_TIME_BUDGET_MS`) ou MARL desligado pela A1 |
| Rastro | cada decisão grava origem (MAPPO ou RDL-N1), família, confiança, latência e motivo da reserva; na malha fechada, isso vai ao `raw/closed_loop_log.jsonl` da Fase 1 |
| Verificação | `tests/test_cardl.py::test_reserve_gate_latency_within_budget` exige uma decisão em toda chamada; `tests/test_hierarchy.py` cobre o roteamento e o rastro; na Fase 1, `tests/unit/test_closed_loop_n12.py` cobre a integração |

## 2. Portões F2-G0 a F2-G12

| Portão | Critério | Situação |
| :-- | :-- | :-- |
| F2-G0 | Nenhum dado sintético apresentado como evidência | cumprido: os dados sintéticos saíram em 2026-11-10 ([SANEAMENTO](../SANEAMENTO_20261110.md)). O treino declara `publication_eligible: false`, porque o ambiente é um substituto calibrado. O auditor de dados sintéticos roda na Fase 1, não aqui |
| F2-G1 | Testes | 55 passam no CI (2026-12-15), contra o DBaaS real do RIC (`ric-plt-dbaas` 0.6.4) e com PyTorch CPU |
| F2-G2 | Reprodutibilidade | cumprido: `set_determinism`; um segundo treino da semente 101 deu o mesmo sha256 ([docs/05](../05_treino_mappo_calibrado.md) §4) |
| F2-G3 | Codificação dos arquivos sem BOM | não reavaliado depois de 2026-11-10 |
| F2-G4 | Constantes RMR / E2AP | obsoleto: o transporte é o da Fase 1 |
| F2-G5 | Dimensões do espaço MARL | substituído: as dimensões vêm do ambiente e são gravadas no checkpoint (`Dims`; família A: 2 agentes, 19 observações, 4 ações) |
| F2-G6 | RMR em dry-run | obsoleto: o transporte é o da Fase 1 |
| F2-G7 | Proveniência | cumprido no treino: cada `training_manifest.json` grava os commits das duas fases e o sha256 da curva de calibração e do checkpoint. O motor confere o sha256 ao carregar |
| F2-G8 | Tipagem (pyright) | não verificado: o CI atual não roda pyright |
| F2-G9 | API do MARL | substituído: a API é `CARDLReasoning` / `HierarchicalReasoning` sobre o `Reasoning` da Fase 1 |
| F2-G10 | Sincronia F1↔F2 | cumprido pela dependência fixada por commit e pelos testes da Fase 2 contra ela; a malha fechada da Fase 1 carrega a Fase 2 com commit e sha256 no manifesto |
| F2-G11 | Treino com checkpoint carregado na inferência | cumprido no ambiente calibrado: MAPPO treinado (3 sementes, 2000 episódios), seleção por critério fixado e checkpoint `bbbef58d…` carregado na malha fechada. Falta evidência de RAN (validação pré-registrada) |
| F2-G12 | Blueprint OpenRAN@Brasil v3 | não validado |

O workflow `CI-Scientific-Readiness - RDL-N2 F2` falha de propósito enquanto não houver treino elegível para publicação e afirmações C1–C6 verificadas ([`specs/claims.yaml`](../../specs/claims.yaml)).

## 3. Versão anterior

A versão de 2026-11-10 descrevia metas que não foram seguidas:
- E2AP v03.01, KPM v08.00 e RC v10.00;
- MAPPO com GNN;
- 6 agentes e 60 observações;
- `nori_commit: 9b64c12`, que não existe no NORI oficial.

Ela registrava também o estado dos portões naquela data. Continua no histórico do git.

# xApp RDL — Fase 2: RDL-N2 (arbitragem aprendida sobre a RDL-N1)

Projeto de mestrado — PPGCOMP / UFPA. Autor: George Alexandro Ferreira Barbosa. Orientador: Prof. Dr. André Riker.

| Fase | Abordagem | Repositório |
| :-- | :-- | :-- |
| N1 — RDL-N1 (Fase 1) | Regras e políticas: percepção (inclusive conflitos entre células), TVS/EEVS, Safety Guard, grafo de conhecimento, janela adaptativa, A1, E2 real com NORI | [XApp-RDL-F1](https://github.com/georgebarbosa3090/XApp-RDL-F1) |
| N2 — RDL-N2 (Fase 2) | Política aprendida com restrições: MAPPO com restrição (CMDP) e mascaramento, com a RDL-N1 como reserva | este repositório |

**Nomes (desde 13/11/2026):** a RDL é hierárquica e multinível. **RDL-N1** (antes H-RDL) é o nível de regras e políticas, e **RDL-N2** (antes CA-RDL) é o nível aprendido. Registros congelados (pré-registros, evidências, relatórios datados) e identificadores de máquina (o pacote `cardl`, `HRDL_RUNTIME`) mantêm os nomes antigos.

## Arquitetura

A Fase 2 **não copia** o núcleo: depende do pacote da Fase 1 (`xapp-rdl-f1`, fixado por commit no `pyproject.toml`) e só acrescenta o motor de decisão aprendido.

```mermaid
flowchart LR
    P["Percepção (F1)<br/>conflitos diretos, indiretos, entre células"] --> R{"CARDLReasoning (F2)"}
    R -->|"PRB_QUOTA, modelo válido,<br/>confiança e orçamento ok"| M["MAPPO<br/>(checkpoint com sha256)"]
    R -->|"demais casos"| H["TVS/EEVS (F1)"]
    M --> S["Refinement / Safety Guard (F1)"]
    H --> S
    S --> E["RIC Control E2SM-RC"]
    A["A1 20002 (SMO)"] -.->|"liga/desliga o MARL,<br/>confiança mínima"| R
```

| Módulo | Conteúdo |
| :-- | :-- |
| `cardl/engine.py` | `CARDLReasoning` (subclasse do `Reasoning` da F1) e `build_cardl_xapp()` (a `RDLxApp` da F1 com o motor RDL-N2 e a política A1 20002) |
| `cardl/marl/calibration.py` | curva teto de PRB → vazão medida no NORI (`cardl/calibration/slice_cap_curve_v5.json`, sha256 verificado) |
| `cardl/marl/env.py` | ambiente CMDP multiagente calibrado: 2 fatias, propostas de RANSlicer, EnergySaver e Rogue, Safety Guard da F1 como máscara |
| `cardl/marl/mappo.py` | MAPPO com crítico centralizado, mascaramento e multiplicador de Lagrange |
| `cardl/marl/baselines.py` | B0–B2 e B3 (o `Reasoning` real da F1) no mesmo ambiente |
| `cardl/marl/train.py` | treino com proveniência (commit, versão da F1, sha256 da curva e do checkpoint) e avaliação contra B0–B3 |

## Estado (2026-12-14)

- **RDL-N1 e RDL-N2 juntas na malha fechada da Fase 1:** baseline `N12` (`cardl/hierarchy.py`): conflitos com C(c, s) ≥ 1,8 ou recorrentes no grafo de conhecimento vão à RDL-N2, o resto fica na RDL-N1; governança do Non-RT RIC ligada. Primeira rodada (S5 com UEs em movimento, ns-3): N12 idêntico ao B3, porque os 13 conflitos que subiram à RDL-N2 eram indiretos, fora do escopo do MAPPO, e voltaram à RDL-N1. Detalhes em [`docs/16_rdl_hierarquica_malha_fechada.md`](docs/16_rdl_hierarquica_malha_fechada.md).

- **Treino (retreino de 2026-12-14, com o SDL real do RIC):** `experiments/training_20261214/mappo_seed{101,102,103}`, 2000 episódios cada, no ambiente calibrado (`publication_eligible: false`). A seleção por critério fixado (validação nas sementes 8001–8010) escolheu a semente 101 (checkpoint sha256 `bbbef58d…`) e excluiu a 103 (violação do SLA crítico acima do limite do CMDP). Nas 20 sementes de avaliação, a 101 tem recompensa maior que a RDL-N1 (B3): 69,10 contra 67,05. Também usa menos PRBs ativos (0,34 contra 0,39) e muda menos o teto (0,80 contra 1,71 por passo). Paga isso na fatia eMBB (satisfação 0,84 contra 1,00) e no SLA crítico, violado em 1,9 % dos passos contra 0 % do B3. Nesse ambiente, B1, B2 e B3 coincidem, então a comparação com a RDL-N1 vale também para FIFO e prioridade estática. Números e decomposição em [`docs/15_treino_mappo_calibrado.md`](docs/15_treino_mappo_calibrado.md) §1.
- **Proveniência do treino:** núcleo da Fase 1 em `cd7dbbec` (manifesto de cada semente, campo `phase1`), com o treino reprodutível (`set_determinism`): um segundo treino da semente 101 deu o mesmo sha256. Os checkpoints anteriores (`experiments/training/mappo_seed*`, sha256 `77f88301…` na 101, núcleo em `a0cb21eb`) ficam como histórico; a seleção em vigor é `experiments/training/selection.json`.
- **Validação em malha fechada e com E2 real (NORI):** pré-registro 11 da Fase 1 (`docs/preregistros/11_campanha_malha_fechada_s0_s15.md`): S0–S15, G1 e G2 com N12 e com a ablação do grafo (N12G), e o S8 no NORI com N12. Em execução.
- **Afirmações C1–C6:** `NOT_VERIFIED` ([`specs/claims.yaml`](specs/claims.yaml)).
- **Histórico:** em 2026-11-10 saíram deste repositório os dados sintéticos ([`docs/SANEAMENTO_20261110.md`](docs/SANEAMENTO_20261110.md)) e a cópia antiga do núcleo, substituída pela dependência da Fase 1.

## Uso

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ../XApp-RDL-F1          # núcleo da Fase 1 (ou o commit fixado no pyproject)
pip install -e ".[test]"
pytest -q
python -m cardl.marl.train --seeds 101 102 103 --episodes 2000 --out experiments/training
```

Na xApp: `CARDL_CHECKPOINT` e `CARDL_CHECKPOINT_SHA256` apontam o modelo. Sem eles, ou com a política A1 20002 desligando o MARL, a decisão é a da RDL-N1.

## Licença

Apache License 2.0 — ver [`LICENSE`](LICENSE).

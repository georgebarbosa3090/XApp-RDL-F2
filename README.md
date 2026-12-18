# xApp RDL — Fase 2 (RDL-N2)

A RDL-N2 é o nível aprendido da RDL: uma política MAPPO com restrição (CMDP) que decide conflitos entre xApps de alta complexidade. A RDL-N1, de regras, fica sempre como reserva.

| Nível | Como decide | Repositório |
| :-- | :-- | :-- |
| **RDL-N1** (Fase 1) | regras e políticas: Safety Guard, TVS/EEVS, Refinement | [XApp-RDL-F1](https://github.com/georgebarbosa3090/XApp-RDL-F1) |
| **RDL-N2** (Fase 2) | MAPPO com restrição, sobre a RDL-N1 | este |

Mestrado PPGCOMP/UFPA. Autor: George Alexandro Ferreira Barbosa. Orientador: Prof. Dr. André Riker.

## Como funciona

```mermaid
flowchart LR
    P["Percepção (F1)"] --> R{"Roteador"}
    R -->|"complexidade ≥ 1,8 ou<br/>conflito recorrente no grafo"| N2["RDL-N2: MAPPO"]
    R -->|"demais"| N1["RDL-N1: TVS/EEVS"]
    N2 -->|"fora do escopo, baixa<br/>confiança ou > 20 ms"| N1
    N2 --> S["Safety Guard e Refinement (F1)"]
    N1 --> S
    S --> E["RIC Control E2SM-RC"]
```

A Fase 2 não copia o núcleo: depende do pacote da Fase 1, fixado por commit, e acrescenta só o motor aprendido (`cardl/`). Detalhes no [docs/01](docs/01_arquitetura_e_modelagem.md).

## Estado (2026-12-15)

| Item | Situação |
| :-- | :-- |
| Decisor da família A em uso | regra fixa com as vazões já medidas em outros tetos (`CARDL_FAMILIA_A=regra_medida`), desde 2026-12-17. No RIC real, melhor que a anterior na S8D e na S8E, sem piorar outra carga ([docs/05](docs/05_treino_mappo_calibrado.md) §9) |
| Decisor anterior, fora de uso | `CARDL_FAMILIA_A=regra`: a mesma regra, sem as medidas ([docs/05](docs/05_treino_mappo_calibrado.md) §8) |
| Modelo selecionado, fora de uso na implantação | semente 101, checkpoint `bbbef58d…`, retreinado com o SDL real em 2026-12-14 ([docs/05](docs/05_treino_mappo_calibrado.md)) |
| Escopo | só disputa direta de teto de PRB (família A); os demais conflitos voltam à RDL-N1 |
| No ambiente calibrado | recompensa 69,10 contra 67,05 da RDL-N1, com 1,9 % de violação do SLA crítico (limite de 5 %). O ambiente é substituto, não RAN |
| Na malha fechada da Fase 1 | braços N12 e N12G na campanha em execução ([pré-registro 11 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/preregistros/11_campanha_malha_fechada_s0_s15.md)) |
| Modelo anterior da família A | `60e5f053…`, com KPM por fatia: aprovado no ambiente simulado e fora de uso; no RIC real, o critério apontou a regra fixa no lugar dele ([docs/05](docs/05_treino_mappo_calibrado.md) §8) |
| Treino da família A com feixes | ambiente `celula-v4`, com feixes e com as vazões já medidas, calibrado no S8 do NORI. O modelo (`010fc061…`) teve mais recompensa que a regra em uso, mas violou mais o SLA crítico e foi reprovado pelo critério fixado antes; fora de uso. Rodada 2 (ordem do motor no treino, limite de custo de 2 %): modelo `5c520b41…` aprovado no ambiente simulado, com mais recompensa e menos violação do SLA crítico que a regra em uso; fora de uso até o pré-registro no RIC real ([docs/05](docs/05_treino_mappo_calibrado.md) §10) |
| Outras famílias de conflito | nova coleta N12X preparada para depois da campanha ([docs/07](docs/07_ambiente_ampliado_rdl_n2.md)) |
| Afirmações C1–C6 | `NOT_VERIFIED` ([`specs/claims.yaml`](specs/claims.yaml)) |

## Uso

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ../XApp-RDL-F1 && pip install -e ".[test]"
pytest -q                                   # exige o DBaaS do RIC
python -m cardl.marl.train --seeds 101 102 103 --episodes 2000 --out experiments/training
```

Na xApp, `CARDL_CHECKPOINT` e `CARDL_CHECKPOINT_SHA256` apontam o modelo. Sem eles, ou com a política A1 20002 desligando o MARL, decide a RDL-N1.

Documentação: [índice](docs/README.md).

## Licença

Apache License 2.0 ([`LICENSE`](LICENSE)).

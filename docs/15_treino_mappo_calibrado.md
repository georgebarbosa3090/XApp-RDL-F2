# 15 — Treino e seleção do MAPPO no ambiente calibrado

Este documento descreve como o modelo da RDL-N2 (família A: disputa direta de teto de PRB) foi treinado, escolhido e avaliado. A formulação do ambiente e do MAPPO está no [docs/01](01_arquitetura_e_modelagem.md) §4 e §5.

**Em vigor:** o retreino de 2026-12-14, semente 101, checkpoint `experiments/training_20261214/mappo_seed101/actor_critic.pt` (sha256 `bbbef58d8b6337279663c45d6e70395aeae2ce1a6a78555354df841114fdd6cd`). É o modelo carregado nos braços N12 e N12G da campanha em malha fechada da Fase 1 (pré-registro 11).

**Limite:** o ambiente é um substituto calibrado (`publication_eligible: false`). Ganho nele não é evidência de RAN. A evidência vem da malha fechada com ns-3 e da bancada NORI, na Fase 1.

## 1. Resultado em vigor (retreino de 2026-12-14)

Avaliação nas 20 sementes de teste (9001–9020), política gulosa, contra os baselines no mesmo ambiente. Fonte: `experiments/training_20261214/mappo_seed{101,102,103}/evaluation.json`.

| Política | Recompensa por episódio | Violação do SLA crítico | PRBs ativos | Satisfação crítica | Satisfação eMBB | Mudanças de teto por passo |
| :-- | :-: | :-: | :-: | :-: | :-: | :-: |
| B0 (última proposta) | 48,90 ± 0,44 | 94,9 % | 10,0 % | 0,39 | 0,42 | 0,02 |
| B1 = B2 = B3 (RDL-N1) | 67,05 ± 0,21 | 0,0 % | 38,6 % | 1,00 | 1,00 | 1,71 |
| **RDL-N2, semente 101 (selecionada)** | **69,10 ± 0,86** | 1,9 % | 33,8 % | 1,00 | 0,84 | 0,80 |
| RDL-N2, semente 102 | 67,41 ± 0,67 | 0,3 % | 32,5 % | 1,00 | 0,79 | 1,01 |
| RDL-N2, semente 103 (excluída) | 63,14 ± 0,73 | 29,4 % | 66,4 % | 0,94 | 1,00 | 0,44 |

Leitura:

1. **A RDL-N1 já é quase ótima neste ambiente.** A proposta do RANSlicer atende a demanda com margem pequena, e o TVS a escolhe sempre: nenhuma violação, mas também nenhuma economia. B1 (FIFO), B2 (prioridade estática) e B3 coincidem, porque a proposta de maior prioridade é sempre a mesma.
2. **A semente selecionada troca um pouco de SLA por menos PRBs e menos mudanças.** Ela usa 4,8 pontos percentuais a menos de PRBs ativos e muda o teto menos da metade das vezes. O custo é a fatia eMBB (satisfação 0,84) e violação do SLA crítico em 1,9 % dos passos, dentro do limite de 5 % do CMDP.
3. **Uma de três sementes não serve.** A 103 viola o SLA crítico em 29 % dos passos. Por isso a escolha do modelo segue um critério fixado antes (§3), e a reserva para a RDL-N1 fica sempre ligada.

## 2. Desenho do treino

| Item | Valor |
| :-- | :-- |
| Ambiente | `cardl/marl/env.py` (docs/01 §4): 2 agentes, 96 janelas por episódio |
| Calibração | curva teto de PRB → vazão medida no NORI (`cardl/calibration/slice_cap_curve_v5.json`, sha256 `d7c2f54e…`; satura em 40 % de PRB; vazão base 151,488 Mb/s) |
| Treino | sementes 101, 102 e 103; 2000 episódios cada; CPU; entre 117 e 142 s por semente |
| Validação (seleção) | sementes 8001–8010 |
| Teste | sementes 9001–9020, disjuntas das anteriores |
| Baselines | B0 (última proposta), B1 (FIFO), B2 (prioridade estática), B3 (o `Reasoning` real da Fase 1) |
| SDL | o Safety Guard do ambiente e o B3 usam o SDL real do RIC (`SdlRepository`, namespace `cardl-treino` ou `CARDL_SDL_NAMESPACE`). Sem DBaaS, o treino e os testes param |
| Proveniência | `training_manifest.json` de cada semente: commit da Fase 2 (`4c8263cf`, árvore com alterações), núcleo da Fase 1 (`cd7dbbec`, árvore limpa), sha256 da curva e do checkpoint |

## 3. Seleção do modelo

O critério está em `cardl/marl/select.py` e foi fixado no código antes da execução:

1. cada checkpoint é avaliado nas sementes de validação 8001–8010, com a política gulosa;
2. é elegível o que viola o SLA crítico em no máximo 5 % dos passos (o limite do CMDP);
3. entre os elegíveis, vence a maior recompensa média; empate pela menor violação, depois pela menor semente;
4. sem elegível, nenhum modelo é carregado e a RDL-N2 opera só com a RDL-N1.

Resultado (`experiments/training_20261214/selection.json`, copiado em `experiments/training/selection.json`, que é o arquivo que o motor lê por `CARDL_SELECTION`):

| Semente | Recompensa média (validação) | Violação do SLA crítico | Satisfação eMBB | Situação |
| :-: | :-: | :-: | :-: | :-- |
| 101 | 69,23 | 1,77 % | 0,861 | **selecionada** |
| 102 | 67,86 | 0,42 % | 0,834 | elegível |
| 103 | 63,57 | 26,15 % | 1,000 | excluída: violação acima do limite |

## 4. Determinismo e reserva

- **Determinismo.** `set_determinism` fixa as sementes de `random`, NumPy e PyTorch, usa um thread e algoritmos reprodutíveis. Um segundo treino da semente 101 deu o mesmo checkpoint, byte a byte (mesmo sha256).
- **Reserva.** A decisão do MAPPO só vale dentro do orçamento de tempo (`CARDL_TIME_BUDGET_MS`, 20 ms). Fora dele, e também sem checkpoint, com sha256 divergente, com confiança baixa ou com conflito fora do escopo, decide a RDL-N1. O teste `tests/test_cardl.py::test_reserve_gate_latency_within_budget` exige uma decisão em toda chamada.

## 5. Histórico: primeiro treino (2026-11-10)

O primeiro treino usou o mesmo desenho, com o armazenamento em memória que a Fase 1 tinha na época. Proveniência:
- Fase 2 em `7e6da000`, Fase 1 em `a0cb21eb`, as duas árvores limpas;
- de 158 a 283 s por semente;
- checkpoints em `experiments/training/mappo_seed{101,102,103}/`, com sha256 `77f88301…` na semente 101.

| Política (teste, 9001–9020) | Recompensa por episódio | Violação do SLA crítico | PRBs ativos | Satisfação crítica | Satisfação eMBB |
| :-- | :-: | :-: | :-: | :-: | :-: |
| B0 | 48,90 ± 0,44 | 94,9 % | 10,0 % | 0,39 | 0,42 |
| B1 = B2 = B3 (RDL-N1) | 67,05 ± 0,21 | 0,0 % | 38,6 % | 1,00 | 1,00 |
| RDL-N2 semente 101 | 68,19 ± 1,18 | 1,0 % | 34,3 % | 1,00 | 0,80 |
| RDL-N2 semente 102 | 66,17 ± 1,31 | 1,5 % | 30,8 % | 1,00 | 0,68 |
| RDL-N2 semente 103 | 62,72 ± 0,87 | 33,9 % | 65,8 % | 0,92 | 1,00 |

A seleção pelo critério da §3 deu o mesmo resultado do retreino: 101 selecionada, 102 elegível, 103 excluída. O retreino de 2026-12-14 foi necessário porque a Fase 1 tornou o SDL do RIC obrigatório e removeu o armazenamento em memória (commit `0fb61695`).

Uma rodada anterior a essa, com a árvore com alterações e sem `set_determinism`, deu números diferentes para a mesma semente e foi descartada. Foi ela que motivou o determinismo da §4.

Até 2026-12-15 este documento dizia "~15 min por semente" para o primeiro treino. Os manifestos registram de 158 a 283 s.

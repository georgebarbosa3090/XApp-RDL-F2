# 15 — Treino do MAPPO no ambiente calibrado (2026-11-10)

## 1. Desenho

| Item | Valor |
| :-- | :-- |
| Ambiente | `cardl/marl/env.py`: CMDP com 2 agentes (teto de PRB da fatia crítica e da fatia eMBB), 96 janelas por episódio (perfil diário de demanda: baixa à noite) |
| Propostas por janela | RANSlicer (teto que atende a demanda com 10 % de margem; prioridade 90 na crítica, 70 na eMBB), EnergySaver (60 % do necessário, prioridade 65), Rogue (150 %, 10 % das janelas) |
| Resposta da RAN | vazão = base × razão(teto), com a curva medida no NORI (`cardl/calibration/slice_cap_curve_v5.json`, sha256 `d7c2f54e…`, 5 pontos com E2 real; satura em 40 % de PRB) |
| Máscara | Safety Guard da Fase 1 (`Refinement.check_bounds`): o Rogue é sempre mascarado |
| Recompensa | 0,6 × satisfação (0,6 crítica + 0,4 eMBB) + 0,3 × (1 − PRBs ativos) − 0,1 × mudanças de teto |
| Custo (CMDP) | 1 quando a fatia crítica recebe menos de 95 % da demanda; limite de 5 % das janelas |
| MAPPO | ator compartilhado (64×64), crítico centralizado com saídas de recompensa e de custo, PPO com clip 0,2, multiplicador de Lagrange por ascensão dual |
| Treino | sementes 101, 102 e 103; 2000 episódios cada (~15 min por semente, CPU) |
| Avaliação | 20 sementes separadas (9001–9020), política gulosa, contra B0–B3 no mesmo ambiente; B3 é o `Reasoning` real da Fase 1 |
| Proveniência | F2 `7e6da000`, F1 `a0cb21eb`, árvores limpas (`git_dirty: false`), sha256 de cada checkpoint no manifesto |

## 2. Resultados

| Política | Recompensa por episódio | Violação do SLA crítico | PRBs ativos | Satisfação crítica | Satisfação eMBB |
| :-- | :-: | :-: | :-: | :-: | :-: |
| B0 (última proposta) | 48,90 ± 0,44 | 0,949 | 10,0 % | 0,39 | 0,42 |
| B1 = B2 = B3 (RDL-N1) | 67,05 ± 0,21 | 0,000 | 38,6 % | 1,00 | 1,00 |
| RDL-N2 semente 101 | **68,19 ± 1,18** | 0,010 | 34,3 % | 1,00 | 0,80 |
| RDL-N2 semente 102 | 66,17 ± 1,31 | 0,015 | 30,8 % | 1,00 | 0,68 |
| RDL-N2 semente 103 | 62,72 ± 0,87 | **0,339** | 65,8 % | 0,92 | 1,00 |

Arquivos: `experiments/training/mappo_seed{101,102,103}/` (`evaluation.json`, `convergence.csv`, `training_manifest.json`, `actor_critic.pt`).

## 3. Leitura

1. **A RDL-N1 é quase ótima neste ambiente.** A proposta do RANSlicer já atende a demanda com margem pequena, e o TVS a escolhe sempre: nenhuma violação, mas também nenhuma economia.
2. **Duas de três sementes aprendem a trocar SLA por energia dentro do limite do CMDP.** Elas usam 11–20 % menos PRBs ativos e violam o SLA crítico em 1–1,5 % das janelas (limite: 5 %), à custa da fatia eMBB. A semente 101 supera a RDL-N1 na recompensa (68,19 contra 67,05).
3. **A terceira semente não converge** para uma política segura: 34 % de violações. Sem um critério de seleção de modelo, o MAPPO não é utilizável como está; a reserva para a RDL-N1 e a política A1 20002 são o que evita o risco.
4. **O treino não é reprodutível na CPU.** A mesma semente produziu números diferentes numa rodada anterior, com o mesmo código e a árvore suja; essa rodada foi descartada. Para relato, fixar threads e algoritmos reprodutíveis do PyTorch.

**Estas medidas não são evidência de RAN** (`publication_eligible: false`): o ambiente é um substituto calibrado. A próxima etapa é uma validação pré-registrada na bancada NORI, com E2 real, comparando RDL-N1 e RDL-N2 (semente selecionada por critério fixado antes) no S8.

## 4. Seleção do modelo, determinismo e reserva (2026-11-11)

Resposta aos itens 3 e 4 da seção 3 e ao gate de reserva do relatório de adequação da Fase 1.

**Critério de seleção** (`cardl/marl/select.py`), fixado no código antes da execução:

1. Validação nas sementes 8001–8010, disjuntas das de treino e das de avaliação final (9001–9020).
2. É elegível o checkpoint com violação do SLA crítico até o `cost_limit` do CMDP (5 %).
3. Entre os elegíveis, vence a maior recompensa; sem elegível, a RDL-N2 opera só com a RDL-N1.

**Resultado** (`experiments/training/selection.json`):

| Semente | Situação |
| :-: | :-- |
| 101 | **selecionada** |
| 102 | elegível |
| 103 | **excluída**: violação acima do limite |

O motor carrega o checkpoint escolhido, com o sha256 conferido, por `CARDL_SELECTION=experiments/training/selection.json`.

**Determinismo:** `train_seed` fixa as sementes de `random`, NumPy e PyTorch, um thread e algoritmos reprodutíveis (`set_determinism`). Conferido no retreino de 2026-12-14 (seção 5): dois treinos da semente 101 deram o mesmo checkpoint, byte a byte.

**Gate de reserva:** `tests/test_cardl.py::test_reserve_gate_latency_within_budget` exige decisão em toda chamada. A decisão do MAPPO só vale dentro do orçamento (`CARDL_TIME_BUDGET_MS`, 20 ms); fora dele, ou sem checkpoint, sha256 divergente, baixa confiança ou conflito fora do escopo, vale a RDL-N1.

**Continua pendente:** a validação pré-registrada RDL-N2 × RDL-N1 na bancada NORI com E2 real, com a semente escolhida por este critério.

## 5. Retreino com o SDL real (2026-12-14)

A Fase 1 tornou o SDL do RIC (DBaaS) obrigatório e removeu o armazenamento em memória (commit `0fb61695`). O Safety Guard do ambiente de treino e o baseline B3 passaram a usar `SdlRepository` (namespace `cardl-treino`, ou `CARDL_SDL_NAMESPACE`), e os testes usam o DBaaS real num namespace próprio por teste. Sem DBaaS, o treino e os testes param.

O MAPPO foi retreinado com o mesmo desenho da seção 1: sementes 101–103, 2000 episódios cada. O núcleo da Fase 1 estava no commit `cd7dbbec`. O DBaaS foi o de testes da bancada (namespace `rdl-testes` do Kubernetes). A seleção seguiu o critério da seção 4, nas sementes de validação 8001–8010 (`experiments/training_20261214/selection.json`, agora também em `experiments/training/selection.json`):

| Semente | Recompensa média | Violação do SLA crítico | Satisfação do eMBB | Situação |
| :-: | :-: | :-: | :-: | :-- |
| 101 | 69,23 | 1,77 % | 0,861 | **selecionada** |
| 102 | 67,86 | 0,42 % | 0,834 | violação ≤ limite do CMDP |
| 103 | 63,57 | 26,15 % | 1,000 | violação acima do limite do CMDP |

- **Checkpoint selecionado:** `experiments/training_20261214/mappo_seed101/actor_critic.pt`, sha256 `bbbef58d8b6337279663c45d6e70395aeae2ce1a6a78555354df841114fdd6cd`.
- **Determinismo:** um segundo treino da semente 101 deu o mesmo sha256.
- **Diferença para o checkpoint anterior** (`77f88301…`, núcleo da Fase 1 em `a0cb21eb`): o núcleo da Fase 1 mudou entre os dois treinos. O resultado da seleção é o mesmo: 101 selecionada, 102 elegível, 103 excluída.

# 05 — Treino e seleção do MAPPO no ambiente calibrado

Este documento descreve como o modelo da RDL-N2 (família A: disputa direta de teto de PRB) foi treinado, escolhido e avaliado. A formulação do ambiente e do MAPPO está no [docs/01](01_arquitetura_e_modelagem.md) §4 e §5.

**Em vigor:** o retreino de 2026-12-14, semente 101, checkpoint `experiments/training_20261214/mappo_seed101/actor_critic.pt` (sha256 `bbbef58d8b6337279663c45d6e70395aeae2ce1a6a78555354df841114fdd6cd`). É o modelo carregado nos braços N12 e N12G da campanha em malha fechada da Fase 1 (pré-registro 11).

**Limite:** o ambiente é um substituto calibrado (`publication_eligible: false`). Ganho nele não é evidência de RAN, e hoje ele não chega ao uso real (§6). A evidência vem da malha fechada com ns-3 e da bancada NORI, na Fase 1.

## 1. Resultado em vigor (retreino de 2026-12-14)

Cada política jogou 20 episódios de teste (sementes 9001–9020, que nenhuma delas viu no treino), com a política gulosa e no mesmo ambiente. Fonte: `experiments/training_20261214/mappo_seed{101,102,103}/evaluation.json`.

**Como ler.** Um episódio tem 96 janelas de decisão. Em cada janela, a recompensa vai de 0 a no máximo 0,9 (fórmula no [docs/01](01_arquitetura_e_modelagem.md) §4), então um episódio soma no máximo 86,4. A referência é a RDL-N1, a regra que a RDL-N2 tenta superar e que assume quando a RDL-N2 não decide. O desvio-padrão diz quanto o resultado muda de um episódio de teste para outro: quanto menor, mais previsível a política.

**Tabela 1 — Quem ganhou** (ordenada pela recompensa; maior é melhor)

<table>
<thead>
<tr><th rowspan="2"></th><th rowspan="2">Política</th><th colspan="3">Recompensa por episódio (maior é melhor)</th><th rowspan="2">Situação</th></tr>
<tr><th>média</th><th>diferença para a RDL-N1</th><th>desvio-padrão entre os 20 episódios</th></tr>
</thead>
<tbody>
<tr><td align="center">1</td><td><b>RDL-N2, semente 101</b></td><td align="right"><b>69,10</b></td><td align="right"><b>+2,05 (+3,1 %)</b></td><td align="right">0,86</td><td><b>selecionada</b>: é o modelo em uso</td></tr>
<tr><td align="center">2</td><td>RDL-N2, semente 102</td><td align="right">67,41</td><td align="right">+0,36 (+0,5 %)</td><td align="right">0,67</td><td>elegível, mas com recompensa menor que a 101</td></tr>
<tr><td align="center">3</td><td>RDL-N1 (B1 = B2 = B3)</td><td align="right">67,05</td><td align="right">referência</td><td align="right">0,21</td><td>a reserva da RDL-N2</td></tr>
<tr><td align="center">4</td><td>RDL-N2, semente 103</td><td align="right">63,14</td><td align="right">−3,91 (−5,8 %)</td><td align="right">0,73</td><td>excluída: viola o SLA crítico acima do limite</td></tr>
<tr><td align="center">5</td><td>B0 (sem coordenação: vale a última proposta)</td><td align="right">48,90</td><td align="right">−18,15 (−27,1 %)</td><td align="right">0,44</td><td>—</td></tr>
</tbody>
</table>

**Tabela 2 — Como cada uma chega lá** (mesma ordem)

<table>
<thead>
<tr><th rowspan="2">Política</th><th rowspan="2">Janelas com o SLA crítico violado (menor é melhor; limite 5 %)</th><th rowspan="2">PRBs ativos (menor economiza mais)</th><th colspan="2">Demanda atendida</th><th rowspan="2">Mudanças de teto por janela (menor é mais estável)</th></tr>
<tr><th>fatia crítica</th><th>fatia eMBB</th></tr>
</thead>
<tbody>
<tr><td><b>RDL-N2, semente 101</b></td><td align="right">1,9 %</td><td align="right">33,8 %</td><td align="right">99,8 %</td><td align="right">84,1 %</td><td align="right">0,80</td></tr>
<tr><td>RDL-N2, semente 102</td><td align="right">0,3 %</td><td align="right">32,5 %</td><td align="right">100,0 %</td><td align="right">79,3 %</td><td align="right">1,01</td></tr>
<tr><td>RDL-N1 (B1 = B2 = B3)</td><td align="right">0,0 %</td><td align="right">38,6 %</td><td align="right">100,0 %</td><td align="right">100,0 %</td><td align="right">1,71</td></tr>
<tr><td>RDL-N2, semente 103</td><td align="right"><b>29,4 %</b></td><td align="right">66,4 %</td><td align="right">94,1 %</td><td align="right">100,0 %</td><td align="right">0,44</td></tr>
<tr><td>B0</td><td align="right"><b>94,9 %</b></td><td align="right">10,0 %</td><td align="right">39,1 %</td><td align="right">41,5 %</td><td align="right">0,02</td></tr>
</tbody>
</table>

Leitura:

1. **A RDL-N1 já é quase ótima neste ambiente.** A proposta do RANSlicer atende a demanda com margem pequena, e o TVS a escolhe sempre: nenhuma violação, mas também nenhuma economia. B1 (FIFO), B2 (prioridade estática) e B3 coincidem, porque a proposta de maior prioridade é sempre a mesma.
2. **A semente selecionada troca um pouco de SLA por menos PRBs e menos mudanças.** Ela usa 4,8 pontos percentuais a menos de PRBs ativos e muda o teto menos da metade das vezes. O custo é a fatia eMBB (84,1 % da demanda atendida, contra 100 % na RDL-N1) e violação do SLA crítico em 1,9 % dos passos, dentro do limite de 5 % do CMDP.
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

| Semente | Janelas com o SLA crítico violado (limite 5 %) | Elegível? | Recompensa média na validação (maior vence) | Demanda eMBB atendida | Resultado |
| :-: | --: | :-: | --: | --: | :-- |
| 101 | 1,77 % | sim | **69,23** | 86,1 % | **selecionada** |
| 102 | 0,42 % | sim | 67,86 | 83,4 % | elegível, perdeu na recompensa |
| 103 | **26,15 %** | não | 63,57 | 100,0 % | excluída: violação acima do limite |

## 4. Determinismo e reserva

- **Determinismo.** `set_determinism` fixa as sementes de `random`, NumPy e PyTorch, usa um thread e algoritmos reprodutíveis. Um segundo treino da semente 101 deu o mesmo checkpoint, byte a byte (mesmo sha256).
- **Reserva.** A decisão do MAPPO só vale dentro do orçamento de tempo (`CARDL_TIME_BUDGET_MS`, 20 ms). Fora dele, e também sem checkpoint, com sha256 divergente, com confiança baixa ou com conflito fora do escopo, decide a RDL-N1. O teste `tests/test_cardl.py::test_reserve_gate_latency_within_budget` exige uma decisão em toda chamada.

## 5. Histórico: primeiro treino (2026-11-10)

O primeiro treino usou o mesmo desenho, com o armazenamento em memória que a Fase 1 tinha na época. Proveniência:
- Fase 2 em `7e6da000`, Fase 1 em `a0cb21eb`, as duas árvores limpas;
- de 158 a 283 s por semente;
- checkpoints em `experiments/training/mappo_seed{101,102,103}/`, com sha256 `77f88301…` na semente 101.

Teste nas mesmas sementes 9001–9020, ordenado pela recompensa (maior é melhor); colunas como nas tabelas 1 e 2 da §1:

<table>
<thead>
<tr><th rowspan="2">Política</th><th colspan="3">Recompensa por episódio (maior é melhor)</th><th rowspan="2">Janelas com o SLA crítico violado</th><th rowspan="2">PRBs ativos</th><th colspan="2">Demanda atendida</th></tr>
<tr><th>média</th><th>diferença para a RDL-N1</th><th>desvio-padrão entre os 20 episódios</th><th>fatia crítica</th><th>fatia eMBB</th></tr>
</thead>
<tbody>
<tr><td>RDL-N2, semente 101</td><td align="right">68,19</td><td align="right">+1,14 (+1,7 %)</td><td align="right">1,18</td><td align="right">1,0 %</td><td align="right">34,3 %</td><td align="right">99,9 %</td><td align="right">79,8 %</td></tr>
<tr><td>RDL-N1 (B1 = B2 = B3)</td><td align="right">67,05</td><td align="right">referência</td><td align="right">0,21</td><td align="right">0,0 %</td><td align="right">38,6 %</td><td align="right">100,0 %</td><td align="right">100,0 %</td></tr>
<tr><td>RDL-N2, semente 102</td><td align="right">66,17</td><td align="right">−0,88 (−1,3 %)</td><td align="right">1,31</td><td align="right">1,5 %</td><td align="right">30,8 %</td><td align="right">99,8 %</td><td align="right">68,1 %</td></tr>
<tr><td>RDL-N2, semente 103</td><td align="right">62,72</td><td align="right">−4,33 (−6,5 %)</td><td align="right">0,87</td><td align="right"><b>33,9 %</b></td><td align="right">65,8 %</td><td align="right">92,3 %</td><td align="right">100,0 %</td></tr>
<tr><td>B0</td><td align="right">48,90</td><td align="right">−18,15 (−27,1 %)</td><td align="right">0,44</td><td align="right"><b>94,9 %</b></td><td align="right">10,0 %</td><td align="right">39,1 %</td><td align="right">41,5 %</td></tr>
</tbody>
</table>

A seleção pelo critério da §3 deu o mesmo resultado do retreino: 101 selecionada, 102 elegível, 103 excluída. O retreino de 2026-12-14 foi necessário porque a Fase 1 tornou o SDL do RIC obrigatório e removeu o armazenamento em memória (commit `0fb61695`).

Uma rodada anterior a essa, com a árvore com alterações e sem `set_determinism`, deu números diferentes para a mesma semente e foi descartada. Foi ela que motivou o determinismo da §4.

Até 2026-12-15 este documento dizia "~15 min por semente" para o primeiro treino. Os manifestos registram de 158 a 283 s.

## 6. Do treino ao uso: teto em vigor, ordem das candidatas e no-op (2026-12-16)

**Em resumo.** O motor observava sempre um teto de PRB de 50 %. A correção não muda nenhuma das 101 decisões gravadas em que se conhece o teto em vigor. A medição mostrou dois problemas maiores: a escolha do modelo depende da ordem em que as propostas chegam, e o ganho da §1 não chega ao uso real. A §7 traz o retreino que trata dos dois.

**O defeito corrigido.** `CARDLReasoning._observation` procurava o teto em vigor no SDL, que não o guarda. Agora ele vem da percepção da Fase 1 (`committed_action`, `cardl/engine.py`). Sem teto confirmado, o valor continua em 50 %, o ponto de partida do treino. A família C tinha o mesmo defeito em `env_handover_prb.py`, num caminho que só os testes usam; recebeu a mesma correção.

**Efeito nas disputas gravadas.** São 239 disputas diretas de teto de PRB em 118 execuções da bancada NORI, refeitas com o modelo em uso (`bbbef58d…`):

| Pergunta | Disputas | Resultado |
| :-- | --: | :-- |
| O teto em vigor muda a escolha? | 101 com teto conhecido | em nenhuma, nos 20 níveis de vazão testados (5 a 100 % da base) |
| Que candidata o modelo escolhe? | 239 | a primeira da lista em 236 |
| Inverter a ordem das candidatas muda a escolha? | 239 | em todas |
| A escolha difere da que a RDL-N1 tomou? | 238 | em 103 |

Descrição: saída de `experiments/closed_loop/efeito_teto_observado.py`, em `efeito_teto_observado.json`. Das 239 disputas, 238 foram decididas pela RDL-N1; a tabela diz o que o modelo escolheria. Nas 138 sem teto confirmado, as três últimas linhas supõem 100 %; trocar os 50 % do motor por 100 % mudaria 5 delas. A única decisão real do MAPPO (S8, semente 9604, com o modelo anterior) foi reproduzida com a mesma confiança, 0,98892, e também não muda com o teto certo.

**Efeito no ambiente calibrado.** Episódios de teste da §1, modelo em uso:

| O que o modelo recebe | Recompensa (maior é melhor) | SLA crítico violado | PRBs ativos |
| :-- | --: | --: | --: |
| Observação completa do treino | 69,10 | 1,9 % | 33,8 % |
| Só o teto fixo em 50 % | 68,92 | 0,4 % | 35,4 % |
| Só a outra fatia fixa | 63,13 | 0,6 % | 68,5 % |
| Só a satisfação fixa em 1 | 62,73 | 4,4 % | 23,6 % |
| Só o no-op proibido | 67,05 | 0,0 % | 38,6 % |
| Como no motor, antes e depois da correção | 67,05 | 0,0 % | 38,6 % |
| RDL-N1 | 67,05 | 0,0 % | 38,6 % |

Descrição: cada linha muda só o que está indicado em relação à primeira. A penúltima junta todas as diferenças; ali, as 3.840 decisões são iguais antes e depois da correção. O ambiente é um substituto calibrado e não é evidência de RAN.

**Os dois problemas do modelo em uso:**

1. **Ordem das candidatas.** No treino, a primeira posição é sempre do RANSlicer e a segunda, da EnergySaver. No uso, a ordem é a do conflito. Os números acima indicam que o modelo aprendeu a posição, não o conteúdo da proposta.
2. **No-op.** O ganho sobre a RDL-N1 vem de manter o teto atual. No motor, a máscara proíbe essa escolha, e as duas políticas ficam iguais no ambiente calibrado. Os campos fixos da observação (outra fatia e satisfação) também afastam o uso do treino.

Enquanto esse modelo estiver em uso, uma decisão da família A tomada pelo MAPPO não deve ser lida como resultado do aprendizado. Nas execuções N12 da malha nativa guardadas na máquina do autor, o MAPPO não decidiu nenhum conflito. As campanhas que rodaram em outro servidor não foram conferidas aqui.

## 7. Retreino nas condições do uso real (2026-12-16)

**Em resumo.** O modelo novo não depende da ordem das candidatas e pode decidir manter o teto em vigor. No ambiente calibrado, ele supera a RDL-N1 quando há uma terceira xApp disputando o teto (68,04 contra 57,01) e empata com ela quando não há (67,64). Ele **não foi posto em uso**: `experiments/training/selection.json` continua apontando para o modelo da §1.

**O que mudou.** Vale só para checkpoints marcados com `interface: motor-v2`; os antigos seguem como antes.

- **Motor** (`CARDLReasoning._resolve_by_mappo_v2`): as candidatas entram numa ordem fixa, por prioridade, valor e nome. A ação em vigor deixa de ocupar uma posição e passa a ser o no-op, que mantém o teto e não envia controle.
- **Ambiente** (`EnvConfig(motor=True)`, opção `--motor` do treino): a observação é montada pela mesma função que o motor usa. As propostas chegam em ordem aleatória. Sem disputa, a proposta é aplicada sem consultar o modelo, como faz a Fase 1.
- **Propostas do ambiente:** em 20 % das janelas uma das duas xApps de sempre não propõe, e em 30 % aparece uma terceira, com teto de 10 a 100 % e prioridade 60, 75 ou 85. Esses valores são hipóteses do treino, não medidas.

**Treino e seleção.** São 2.000 episódios por semente, em `experiments/training_20261216_motor/`. O critério é o da §3, sem alteração. O treino foi repetido e deu os mesmos três checkpoints, byte a byte.

| Semente | SLA crítico violado na validação (limite 5 %) | Recompensa na validação | eMBB atendida | Resultado |
| :-: | --: | --: | --: | :-- |
| 101 | 3,2 % | 65,74 | 71,5 % | elegível |
| 102 | 2,5 % | **68,11** | 98,6 % | **selecionada** (`7321ecd0…`) |
| 103 | 2,3 % | 66,83 | 78,6 % | elegível |

Descrição: saída de `select.py` em `experiments/training_20261216_motor/selection.json`.

**Comparação nas condições do uso real.** Sementes de teste 9001–9020:

| Política | Com a terceira xApp: recompensa | SLA crítico violado | PRBs ativos | Sem a terceira: recompensa | SLA crítico violado |
| :-- | --: | --: | --: | --: | --: |
| Modelo novo (102) | **68,04** | 2,8 % | 39,3 % | 67,64 | 1,8 % |
| B2 (maior prioridade) | 62,92 | 9,1 % | 43,8 % | 65,17 | 9,7 % |
| RDL-N1 | 57,01 | 1,0 % | 85,1 % | 67,64 | 1,8 % |
| Modelo em uso (§1) | 56,23 | **37,3 %** | 45,4 % | 57,66 | **49,6 %** |

Descrição: `uso_real` em `efeito_teto_observado.json`. As recompensas não se comparam com as da §1, porque o ambiente é outro. O modelo novo viola o SLA crítico um pouco mais que a RDL-N1 (2,8 % contra 1,0 %), dentro do limite de 5 %. A RDL-N1 perde recompensa porque mantém em vigor o teto alto da terceira xApp.

**Nas 239 disputas gravadas no NORI:**

| O que foi escolhido | RDL-N1 (gravado) | Modelo novo |
| :-- | --: | --: |
| A candidata de maior teto | 234 | 45 |
| A candidata de maior prioridade | 80 | 205 |
| Manter o teto em vigor | não se aplica | 6 |
| Entregue à RDL-N1 por confiança baixa | não se aplica | 4 |

Descrição: uma candidata pode ter o maior teto e a maior prioridade, por isso as linhas não somam 239. Inverter a ordem das candidatas não muda nenhuma escolha do modelo novo. Ele diverge da RDL-N1 em 185 de 238 disputas. São só 22 disputas diferentes, repetidas entre sementes. O registro não diz o que aconteceria na rede com a outra escolha.

**Limites.**

- O modelo aprendeu sobretudo a seguir a prioridade da xApp e a segurar o teto quando a proposta de maior prioridade não aparece. Isso é coerente com o ambiente, em que o RANSlicer tem o teto certo e a maior prioridade entre as duas xApps de sempre. Numa rede em que a prioridade não indique o teto certo, o resultado não se transfere.
- A demanda, a satisfação e a outra fatia não chegam ao motor por fatia, e o modelo decide sem elas.
- O ambiente não simula a histerese do Safety Guard nem o roteamento entre os níveis.
- Nada aqui é evidência de RAN. Trocar o modelo em uso pede antes uma comparação com a RDL-N1 no RIC real, e os resultados N12 anteriores deixam de ser comparáveis nas disputas de PRB.

**Primeiro teste no RIC real (2026-12-16).** No S8 do NORI v3.00, com quatro xApps e cinco sementes, o modelo novo decidiu 35 disputas de PRB, todas mantendo o teto em vigor. As escolhas foram as mesmas da RDL-N1, e a vazão empatou. Os dois mantiveram um teto de 79 %, que rendeu 224,6 Mb/s no total, contra 278,0 Mb/s medidos com 35 %. O modelo não vê essa perda, porque não recebe a vazão nem a satisfação por fatia. Plano, desvios e resultado: pré-registro 14 da Fase 1.

## 8. Retreino com KPM por fatia (2026-12-16)

**Em resumo.** O próximo modelo verá a vazão, a satisfação e a ocupação da cota de cada fatia, que faltavam no teste do S8 (§7). No ambiente simulado, o modelo novo (`60e5f053…`) superou a RDL-N1 com folga e a regra fixa por pouco. No RIC real, com quatro cargas do S8, **não superou a regra fixa pelo critério** e não foi posto em uso. O critério foi fixado antes do treino.

**O que estava errado no ambiente das §1 e §7.** Cada fatia tinha um teto próprio, sem relação com o da outra. No RIC real há um teto por célula: a eMBB recebe `v` % dos PRBs e as demais fatias, `100 − v`. O ambiente não podia ensinar essa troca.

**O que o modelo passa a ver.** O KPM que a Fase 1 já entrega ao raciocínio (`observe_kpm`), sem mudança na Fase 1. Para a eMBB e para as demais fatias juntas:

| Entrada | O que diz | No S8 com teto de 79 % |
| :-- | :-- | :-- |
| Satisfação (vazão / oferta) | quanto falta atender | eMBB 49 %, URLLC 26 % |
| Ocupação da cota | se o teto limita a fatia | eMBB 43 % (sobra), URLLC 85 % (cheia) |
| Necessidade de PRB | quanto a fatia usaria para a oferta inteira | calculada da oferta e do uso de PRB |

Descrição: valores medidos em `experiments/closed_loop/resposta_ao_teto.json`. Entram também o teto em vigor, o uso de PRB, o atraso e as propostas. Sem esse KPM, a decisão volta à RDL-N1, com o motivo registrado.

**O ambiente novo** (`cardl/marl/env_celula.py`, opção `--celula`):

- **Resposta da RAN:** a vazão da fatia é o menor valor entre a oferta, o que os UEs conseguem usar e a cota. Com os valores do S8, reproduz a menos de 2 % as vazões medidas com 35, 70, 79 e 80 %.
- **Propostas:** são as classes reais das xApps da Fase 1 (RANSlicer, isac_radar, qSlice e eMBB throughput), em malha fechada. Os tetos e as prioridades delas são sorteados, exceto as prioridades da RANSlicer, para a prioridade não indicar a resposta certa.
- **Carga:** sorteada por episódio, com faixas tiradas das execuções gravadas. Em 40 % das células só há eMBB, como no S5, no S11 e no S14; ali, reservar PRB é desperdício.
- **Objetivo:** 60 % do peso na satisfação da outra fatia e 40 % na da eMBB, menos uma penalidade por troca de teto. O custo do CMDP é a violação evitável: a outra fatia ficar abaixo de 95 % do que a melhor opção disponível daria. O termo de energia saiu, porque o teto só divide os PRBs entre as fatias.

**Uma referência a mais.** A `REGRA_KPM` é uma regra fixa que usa o mesmo KPM do modelo, sem aprendizado. Se o modelo não a superar, o ganho vem da informação, e não do aprendizado, e o certo é usar a regra.

**Critério, fixado antes do treino** (`experiments/closed_loop/comparar_celula.py`):

1. treino com as sementes 101, 102 e 103, 8.000 episódios cada; escolha pela regra da §3, com 100 episódios de validação (8001–8100);
2. teste em 1.000 episódios nunca vistos (9201–10200): violação evitável de no máximo 5 %, e recompensa acima da RDL-N1 **e** da regra fixa, com o IC 95 % da diferença todo acima de zero;
3. nas 70 disputas gravadas no S8 (pré-registro 14 da Fase 1), trocar os 79 % pelos 40 % da isac_radar em todas.

Só com os três itens o modelo vai a um teste no RIC real, com pré-registro próprio. Reprovado, o resultado é registrado do mesmo jeito.

```bash
python -m cardl.marl.train --celula --seeds 101 102 103 --out experiments/training_celula
python -m cardl.marl.select --training-dir experiments/training_celula --seeds 101 102 103 --out experiments/training_celula/selection.json
python experiments/closed_loop/comparar_celula.py --selecao experiments/training_celula/selection.json --runs <execuções>/s8mappo_S8_* --out experiments/training_celula/comparacao.json
```

**Ensaio de 2026-12-16** (sementes de treino 1 e 2, 200 episódios separados para isso, 7001–7200). Serve para saber se o treino funciona; não conta para o critério.

| Política | Recompensa | Violação evitável | Acerto nas disputas em que a escolha importa |
| :-- | --: | --: | --: |
| Modelo do ensaio (semente 1) | 28,85 | 2,2 % | 84,2 % |
| Regra fixa com o mesmo KPM | 28,30 | 0,6 % | 95,4 % |
| RDL-N1 | 28,06 | 10,9 % | 55,5 % |
| B2 (maior prioridade) | 27,17 | 0,5 % | 47,5 % |
| Melhor escolha possível em cada janela | 29,13 | 0,4 % | 100,0 % |

Descrição: `experiments/training_celula/ensaio.json`. O acerto é medido em 3887 disputas, sobre os mesmos estados para todas as políticas.

- O modelo ganhou 0,80 (IC 95 %: 0,35 a 1,23) sobre a RDL-N1 e 0,55 (IC 95 %: 0,14 a 0,98) sobre a regra fixa. Nas 70 disputas do S8, trocou 79 % por 40 % em todas.
- **O resultado varia com a semente.** A semente 2 foi barrada na validação, com 8,0 % de violação (limite de 5 %); a semente 1 teve 3,6 %. O treino definitivo pode não ter nenhum modelo aprovado.
- **O modelo acerta menos que a regra fixa em cada disputa, mas recebe mais recompensa no episódio.** As duas medidas são diferentes: o acerto olha só a janela seguinte, sobre estados da trajetória da RDL-N1.
- **Ajustes feitos nos ensaios.** Com uma recompensa única para as duas células, o modelo empatava com a RDL-N1 e perdia da regra fixa. O treino passou a usar recompensa por célula, descontada do melhor resultado possível com aquela carga, e a aprender só onde havia escolha (`MappoConfig.per_agent`). As faixas de eficiência, de uso por UE e de atraso foram alargadas para cobrir o S12 e o NORI. As sementes 9001–9200 foram vistas no primeiro ensaio e por isso saíram do teste.

**Resultado do treino definitivo (2026-12-16): aprovado para um teste no RIC real.** Treinado no commit `21b40a1`, sem ajuste depois do plano. Os quatro itens do critério passaram na única aplicação. As três sementes foram elegíveis, e a escolhida foi a 103 (`60e5f053…`).

| Semente | Violação evitável na validação (limite 5 %) | Recompensa na validação | Resultado |
| :-: | --: | --: | :-- |
| 101 | 2,1 % | 29,07 | elegível |
| 102 | 2,7 % | 29,12 | elegível |
| 103 | 3,3 % | 29,18 | **selecionada** |

Descrição: `experiments/training_celula/selection.json`.

Teste nos 1.000 episódios inéditos (9201–10200):

| Política | Recompensa | Violação evitável | Outra fatia atendida | eMBB atendida | Acerto nas disputas em que a escolha importa |
| :-- | --: | --: | --: | --: | --: |
| **Modelo (semente 103)** | 28,60 | 1,6 % | 92,1 % | 75,7 % | 77,4 % |
| Regra fixa com o mesmo KPM | 28,43 | 0,9 % | 93,3 % | 74,1 % | 88,6 % |
| RDL-N1 | 27,91 | 11,7 % | 87,4 % | 77,9 % | 49,4 % |
| B2 (maior prioridade) | 27,52 | 0,6 % | 92,3 % | 72,0 % | 50,9 % |
| Melhor escolha possível em cada janela | 28,99 | 1,0 % | 93,5 % | 76,1 % | 100,0 % |

Descrição: `experiments/training_celula/comparacao.json`. O acerto usa os 200 primeiros episódios.

- **Sobre a RDL-N1, o ganho é claro:** 0,69 (IC 95 %: 0,53 a 0,86). A violação evitável cai de 11,7 % para 1,6 %. A RDL-N1 atende um pouco mais a eMBB, às custas da outra fatia.
- **Sobre a regra fixa, o ganho é pequeno:** 0,17 (IC 95 %: 0,01 a 0,33), ou 0,6 % da recompensa. O intervalo quase toca o zero. A regra viola menos e acerta mais em cada disputa. A maior parte do ganho sobre a RDL-N1 vem de enxergar o KPM por fatia, e não do aprendizado.
- **No S8 gravado,** trocou 79 % por 40 % nas 70 disputas, com confiança mínima de 89,8 %. São 70 repetições do mesmo caso, já visto nos ensaios: confirmam que o modelo lê o KPM do RIC real, e não que generaliza.

O modelo **não foi posto em uso**: `experiments/training/selection.json` não mudou. O teste no RIC real deve incluir a regra fixa como terceiro braço, além da RDL-N1 e do modelo.

**Teste no RIC real.** A regra fixa entrou no motor (`CARDL_FAMILIA_A=regra`), com o mesmo roteador, o mesmo KPM e as mesmas reservas do modelo. É a mesma função do ambiente (`rule_choice`), e um teste confere que os dois fazem a mesma escolha. O padrão continua sendo o modelo. O desenho e o critério estão no pré-registro 15 da Fase 1.

**Previsão para o S8** (`experiments/closed_loop/prever_s8.py`, com os parâmetros de fábrica das xApps e o roteador da RDL):

| Carga | RDL-N1 (`B3`) | Regra fixa (`N12R`) | Modelo (`N12`) | Melhor possível |
| :-- | --: | --: | --: | --: |
| S8 | 0,34 (teto 81 %) | 0,48 (teto 40 %) | 0,48 (teto 40 %) | 0,49 (teto 40 %) |
| S8B | 0,62 (teto 81 %) | 0,78 (teto 40 %) | 0,62 (teto 81 %) | 0,80 (teto 40 %) |
| S8C | 0,99 (teto 65 %) | 0,99 (teto 65 %) | 0,99 (teto 65 %) | 1,00 (teto 80 %) |

Descrição: satisfação ponderada e o teto que fica mais tempo em vigor, em `experiments/closed_loop/previsao_s8_tres_bracos.json`. S8: URLLC com 300 Mb/s; S8B: com 100 Mb/s; S8C: três UEs eMBB de 80 Mb/s e URLLC de 60 Mb/s.

- Em 108 cargas do S8, a regra superou a RDL-N1 em 14 e o modelo em 11, sem perder em nenhuma. **O modelo não superou a regra em nenhuma carga** e perdeu em 3.
- O modelo só troca o teto quando a URLLC está muito mal atendida. Com 26 % de atendimento (S8), troca; com 70 % (S8B), mantém o teto alto, embora baixar fosse melhor.
- O ganho sobre a regra no teste de 1.000 episódios vem de cargas e propostas sorteadas, que o S8 não reproduz.

A previsão da S8C usava a disposição original dos UEs, trocada antes das execuções (emendas 1 e 2 do pré-registro 15).

**Resultado no RIC real (2026-12-17): o critério aponta a regra fixa no lugar do modelo.** Foram 60 execuções válidas, com as sementes 17901 a 17905:

| Carga | RDL-N1 | Regra fixa | Modelo |
| :-- | --: | --: | --: |
| S8 | 0,35 | 0,48 | 0,48 |
| S8B | 0,67 | 0,79 | 0,67 |
| S8C | 0,95 | 0,97 | 0,97 |
| S8D | 0,50 | 0,55 | 0,62 |

Descrição: satisfação ponderada média, de `experiments/s8_tres_bracos/resultado.json` da Fase 1. S8C: todos os UEs no mesmo feixe; S8D: três UEs eMBB em direções diferentes.

- **S8B:** o modelo manteve 79 % e perdeu da regra, como previsto.
- **S8D:** o modelo teve a melhor média, mas sem o mesmo sinal nas cinco sementes, o que o critério exige. Em duas sementes, a regra manteve 90 % com a URLLC mal atendida, e o modelo baixou para 40 %.
- **Decisão do autor (2026-12-17):** a regra fixa entra em uso no lugar do modelo antigo (`bbbef58d…`), pelo valor `rdl.familiaA: regra` do Helm da Fase 1. No mesmo dia, foi trocada pela versão com medidas (§9). Os trechos das §1 a §7 que falam em "modelo em uso" descrevem a situação até essa data.
- **O ambiente de treino não tem feixes.** A regra também não os considera. Um próximo ambiente deveria incluir esse efeito.

**Limites.**

- O ambiente é um modelo simples da célula, não a RAN: sem interferência entre células, sem mobilidade e sem a histerese do Safety Guard.
- A oferta por UE vem do arquivo do cenário. Numa rede real, teria de ser estimada.
- A ocupação da cota supõe a mesma eficiência de rádio nas duas fatias, como fazem as xApps da Fase 1.

## 9. Regra fixa com as vazões já medidas (2026-12-17)

**Em resumo.** A regra da §8 erra quando as fatias têm eficiências de rádio diferentes, como na S8D. A versão nova, `CARDL_FAMILIA_A=regra_medida`, usa o que cada fatia já recebeu com outros tetos. Nas execuções gravadas ela corrige o erro, e no ambiente de treino empata com a anterior. No RIC real, foi melhor na S8D e na S8E, sem piorar outra carga. **Em uso desde 2026-12-17, por decisão do autor** (`rdl.familiaA: regra_medida` no Helm da Fase 1). Nesta seção, "regra atual" é a da §8.

**O defeito.** Na S8D, semente 17902, a URLLC tinha 10 % dos PRBs e recebia 18 Mb/s dos 60 oferecidos. A regra divide a vazão da célula pelo uso de PRB e espera cerca de 25 Mb/s dessa cota. Como 18 é menos de 80 % disso, conclui que a fatia tem folga e que mais PRBs não ajudariam, e mantém 90 %. A média da célula não serve aqui: no NORI, cada direção de UE é um feixe, e os feixes dividem o tempo. Três segundos antes, com 65 % dos PRBs, a mesma fatia tinha recebido 44 Mb/s.

**A correção** (`CapHistory` e `rule_choice`, em `cardl/marl/env_celula.py`):

- a cada janela, o motor guarda a vazão da eMBB e a das demais fatias com o teto em vigor;
- entre dois tetos já medidos, a estimativa é a reta entre as medidas;
- fora da faixa medida, continua a conta de cota × eficiência, limitada pela medida mais próxima: com mais cota uma fatia não recebe menos;
- uma medida vale por 30 s e só para os mesmos UEs com a mesma oferta. Janela medida com um teto diferente do confirmado não entra.

A `regra` não mudou. O registro da decisão traz `REGRA_MEDIDA` como origem, para não misturar as duas.

**Nas execuções gravadas.** As 60 execuções do pré-registro 15 foram refeitas no motor, janela a janela. As 69 disputas que a regra decidiu saíram iguais às gravadas, o que confirma a reconstrução.

| Carga | Disputas na RDL-N2 | Com todas as opções medidas | `regra` fica com a melhor | `regra_medida` fica com a melhor |
| :-- | --: | --: | --: | --: |
| S8 | 10 | 10 | 10 | 10 |
| S8B | 40 | 40 | 40 | 40 |
| S8C | 70 | 70 | 65 | 70 |
| S8D | 35 | 21 | 3 | 19 |

Descrição: disputas dos braços da regra e do modelo, em `experiments/closed_loop/reavaliacao_regra_s8.json`. A nota de cada opção é a satisfação ponderada média medida com aquele teto, na mesma carga e semente. "Fica com a melhor" aceita diferença de até 0,02.

- **S8D, sementes 17902, 17904 e 17905:** em t = 6 s, a regra mantém 90 % e a versão nova passa a 40 %. As notas medidas são 0,41, 0,40 e 0,47 com 90 %, e 0,57, 0,61 e 0,62 com 40 %.
- **Os 2 erros que restam** são em t = 36 s, nas sementes 17902 e 17904, quando a medida de 35 % já venceu. Com a versão nova em uso, a troca teria sido feita em t = 6 s.
- **S8D, semente 17901:** a versão nova trocaria 73 % por 40 % em t = 6 s. O teto de 40 % nunca foi medido nessa semente, então o efeito é desconhecido. Com 35 % a nota foi 0,81, igual à de 80 %, o teto a que a regra chegou depois.

**No ambiente de treino**, em 1.000 episódios (10201 a 11200), as duas regras empatam: diferença de 0,01 na recompensa (IC 95 %: −0,04 a 0,07). A violação evitável foi de 0,6 % contra 0,9 %, e a versão nova troca de teto um pouco mais (0,143 contra 0,129 por janela).

```bash
python experiments/closed_loop/reavaliar_regra_s8.py --runs <execuções>/s8tb_* --episodios 1000 --out experiments/closed_loop/reavaliacao_regra_s8.json
```

**Limites.**

- O defeito foi visto nestas mesmas execuções. O resultado mostra que a correção faz o que deveria, mas não a aprova. O teste no RIC real, com sementes novas, uma carga nova (S8E) e critério fixado antes, é o pré-registro 16 da Fase 1, braço `N12RM`. Rodou em 2026-12-17: a regra com medidas foi melhor na S8D (+0,12) e na S8E (+0,09) e não piorou nenhuma carga. O critério propôs a troca, e o autor a adotou no mesmo dia. O ganho vai para a URLLC; a eMBB perdeu de 36 a 38 % nessas duas cargas. Uma das 50 execuções foi repetida fora do previsto, com registro.
- A rede não foi simulada de novo. Depois da primeira escolha diferente, as propostas das xApps também mudariam.
- Se um teto parecido nunca esteve em vigor, não há medida, e vale a conta antiga.
- Estes cálculos e a suíte de testes (93 testes) usaram o armazenamento em memória do `ricsdl`, e não o DBaaS do cluster.

## 10. Ambiente com feixes e com as vazões já medidas (2026-12-17)

**Em resumo.** O ambiente da §8 não tem feixes, e o modelo nunca viu o histórico de medidas que a regra em uso (§9) aproveita. O ambiente novo, `celula-v4` (`cardl/marl/env_feixes.py`, opção `--feixes`), tem os dois, calibrados no S8 do NORI. O critério foi fixado antes do treino. No treino de verdade, o modelo teve mais recompensa que a regra em uso, mas violou mais o SLA crítico (5,01 % só com feixes) e **foi reprovado**: a regra com medidas continua em uso. A rodada 2, com o treino na ordem em que o motor apresenta as candidatas e limite de custo de 2 %, **foi aprovada** no ambiente simulado: o modelo `5c520b41…` teve mais recompensa que a regra em uso (+0,43 e +0,44 só com feixes, IC todo acima de zero) e violou menos o SLA crítico (0,8 % contra 2,4 %; 1,0 % contra 3,7 % só com feixes). Ele não está em uso: falta o pré-registro no RIC real.

**O que o NORI mostra.** No 5G-LENA, o agendador divide os símbolos de cada slot entre os feixes ativos pela carga em fila (`LOAD_BASED`), e o teto da fatia vale dentro de cada feixe. Com as fatias em direções diferentes, a cota de uma fatia rende menos do que a eficiência média da célula promete. O ajuste por disposição dos UEs foi `vazão = mín(oferta, R × mín(f × cota, g))`, com R = 365 Mb/s (um UE com a célula inteira):

| Carga | Disposição dos UEs | Janelas | `f` eMBB | `f` outra | Teto `g` da outra fatia | Erro médio do ajuste |
| :-- | :-- | --: | --: | --: | --: | --: |
| S8, S8B | eMBB e URLLC na mesma direção | 2.214 | 1,0 | 0,97 a 0,99 | 40 % (o limite de um UE) | até 1,5 % |
| S8C | os quatro UEs no mesmo ponto | 833 | 1,0 | sempre atendida | — | até 1,7 % |
| S8D | eMBB a 0°, 90° e −90°; URLLC a 0° | 958 | 0,60 (0,52 a 0,99) | 0,53 (0,46 a 0,69) | 13 % | 5,2 % |
| S8E | eMBB a 45° e −45°; URLLC a 0° | 365 | 0,55 (0,41 a 0,90) | 0,52 (0,26 a 0,77) | 17 % | 3,7 % |

Descrição: janelas com o mesmo teto da anterior, a partir de t = 3 s, das execuções `s8tb_*`, `s8rm_*`, `s8mappo_*`, `uso_*`, `e1val_*` e `regra_*` da Fase 1. `f` é a fração da cota que vira vazão; entre parênteses, a faixa por semente. `f` = 1 é o modelo da §8. Fonte: `experiments/closed_loop/resposta_feixes_s8.json`. A semente 18200 da S8D teve canal bom nos quatro UEs e se comportou como a S8C (`f` perto de 1): o canal muda o efeito dos feixes de uma semente para outra.

**O ambiente novo** (`BeamCellEnv`, herda o da §8):

- **feixes:** em metade das células, as fatias ficam em feixes diferentes, com `f` sorteado entre 0,4 e 1,0 para cada fatia e teto próprio entre 10 e 55 % dos PRBs. Na outra metade, `f` = 1, como na §8. O uso de PRB do KPM segue `vazão / (eficiência × f^0,5)`, ajustado na S8D e na S8E;
- **o que o ator vê a mais:** para cada candidata, a satisfação de cada fatia que a regra com medidas estima para aquele teto (`cap_estimate`, a mesma conta da regra), se a estimativa vem de medida (o teto já medido, entre dois medidos ou fora da faixa), e quantos tetos já foram medidos com a carga atual. O motor guarda as medidas a cada janela, como faz para a `regra_medida`;
- **sem mudança na v3:** os episódios do `celula-v3` saem idênticos aos de antes (conferido em 30 sementes), e os checkpoints `celula-v3` continuam carregando.

**Testes** (`tests/test_env_feixes.py`, 11 testes; suíte inteira com 104, usando o DBaaS do cluster):

- com os parâmetros ajustados, o ambiente reproduz a menos de 5 % as vazões médias da S8D e da S8E com 40 e 90 %, e o uso de PRB a menos de 20 % (o pior caso é a S8D com 90 %: 0,48 contra 0,59);
- com `f` = 1, a resposta é a da §8;
- o motor e o treino montam a mesma observação, com o histórico guardado janela a janela;
- reproduz o defeito da §9: medida a célula com 40 %, a eficiência média promete à URLLC com 10 % mais de 1,5 vez o que ela recebe;
- sem feixes, as duas regras empatam; com feixes, a regra com medidas viola menos o SLA crítico.

**Referências no ambiente novo**, em 200 episódios de ensaio (7201 a 7400):

| Política | Recompensa (ambiente do treino) | Violação evitável | Recompensa (só feixes) | Violação evitável (só feixes) |
| :-- | --: | --: | --: | --: |
| Limite superior de uma janela | 26,89 | 1,2 % | 23,89 | 1,0 % |
| Ensaio do modelo (semente 99) | 26,19 | 1,5 % | 22,75 | 2,0 % |
| Regra com medidas (em uso) | 25,88 | 2,5 % | 22,77 | 4,4 % |
| Regra sem medidas | 25,82 | 3,5 % | 22,53 | 6,2 % |
| RDL-N1 (B3) | 25,39 | 12,4 % | 22,32 | 13,9 % |

Descrição: mesmos episódios para todas as políticas. "Só feixes" põe as fatias em feixes diferentes em todas as células. O ensaio treinou a semente 99 por 8.000 episódios (5,5 min na CPU), com o desenho da §8; ele não conta para o critério e não vai a uso. Fonte: `experiments/training_feixes/ensaio.json`. No ensaio, o modelo ficou 0,31 acima da regra em uso no ambiente do treino (IC 95 %: −0,07 a 0,69) e empatou só com feixes (−0,02; IC −0,43 a 0,41), com menos violação.

**Critério, fixado antes do treino** (`experiments/closed_loop/comparar_feixes.py`):

1. treino com as sementes 201, 202 e 203, 8.000 episódios cada, com o desenho da §8 (`TREINO_V3`); escolha pela regra da §3, com 200 episódios de validação (8201 a 8400);
2. teste em 1.000 episódios nunca vistos (9301 a 10300), no ambiente do treino e só com feixes;
3. aprovado para um teste no RIC real só se: violação evitável de no máximo 5 % nos dois; no ambiente do treino, recompensa acima da RDL-N1 **e** da regra em uso, com o IC 95 % da diferença todo acima de zero; só com feixes, o limite inferior do IC 95 % da diferença para a regra em uso acima de −0,3 por episódio (cerca de 1,3 % da recompensa dela) e violação não maior que a dela.

Aprovado, o modelo vai a um pré-registro próprio no RIC real (S8, S8B, S8C, S8D e S8E, braços regra em uso, modelo e RDL-N1, sementes novas). Só entra em uso se superar a regra em uso lá. Reprovado, o resultado é registrado do mesmo jeito.

```bash
python experiments/closed_loop/resposta_feixes.py <execuções>/s8tb_* <execuções>/s8rm_* ... --out experiments/closed_loop/resposta_feixes_s8.json
python -m cardl.marl.train --feixes --seeds 201 202 203 --out experiments/training_feixes
python -m cardl.marl.select --training-dir experiments/training_feixes --seeds 201 202 203 --out experiments/training_feixes/selection.json
python experiments/closed_loop/comparar_feixes.py --rodada 1 --selecao experiments/training_feixes/selection.json --out experiments/training_feixes/comparacao.json
```

**Resultado (2026-12-17): reprovado.** O treino seguiu o critério sem mudança (F2 `8f78547`, árvore limpa; cerca de 5 min por semente). As três sementes ficaram elegíveis na validação, e a regra da §3 escolheu a 201 (`010fc061…`), a de maior recompensa. No teste, o modelo teve mais recompensa que a regra em uso nos dois ambientes, com o IC 95 % todo acima de zero, mas violou mais o SLA crítico: 4,1 % no ambiente do treino e 5,01 % só com feixes, contra 2,4 % e 4,0 % da regra. Dois itens falharam: o limite de 5 % e a violação não maior que a da regra só com feixes. **O modelo não vai ao RIC real, e a regra com medidas continua em uso.**

| Política | Recompensa (ambiente do treino) | Violação evitável | Recompensa (só feixes) | Violação evitável (só feixes) | Trocas de teto por janela |
| :-- | --: | --: | --: | --: | --: |
| Limite superior de uma janela | 26,54 | 1,0 % | 24,31 | 1,3 % | 0,106 |
| **Modelo, semente 201** | **26,11** | **4,1 %** | **23,90** | **5,0 %** | 0,086 |
| Regra com medidas (em uso) | 25,85 | 2,4 % | 23,56 | 4,0 % | 0,132 |
| Regra sem medidas | 25,67 | 3,7 % | 23,24 | 5,9 % | 0,118 |
| RDL-N1 (B3) | 25,21 | 12,6 % | 23,01 | 13,5 % | 0,107 |

Descrição: 1.000 episódios nunca vistos (9301 a 10300), os mesmos para todas as políticas; a última coluna é do ambiente do treino. Diferença do modelo para a regra em uso: +0,25 no ambiente do treino (IC 95 %: 0,07 a 0,44) e +0,33 só com feixes (IC 0,13 a 0,55). Fonte: `experiments/training_feixes/comparacao.json` e `selection.json`.

Leitura:

1. **O modelo troca SLA crítico por eMBB.** Ele atende mais a eMBB (67,3 % contra 66,4 % da regra) e troca menos de teto, mas deixa a outra fatia abaixo do melhor possível em mais janelas. A recompensa pesa a satisfação média; o custo do CMDP conta janelas. O multiplicador de Lagrange terminou em zero nas três sementes, porque a violação no treino ficou abaixo de 5 %: nada empurrou o modelo para violar menos que isso.
2. **Na validação a semente 201 já era a que mais violava** (3,7 %, contra 1,8 % da 202 e 2,0 % da 203). A regra da §3 escolhe pela recompensa entre as elegíveis e não olha a violação além do limite. Trocar de semente agora, depois de ver o teste, seria escolher pelo resultado; o critério não permite.
3. **O que o resultado sugere para um próximo treino**, a decidir antes de rodar: um limite de custo menor no CMDP (por exemplo 2 %, perto da regra em uso), ou um critério de seleção que exija violação não maior que a da regra na validação. Qualquer um dos dois precisa de critério novo, fixado antes, e de sementes novas.

### Rodada 2: preparação (2026-12-17)

**O que a rodada 1 mostrou, além do resultado.** Duas diferenças entre o treino e o uso, medidas com o modelo da semente 201 em 100 episódios de ensaio (7401 a 7500):

| Como o modelo decide | Recompensa | Violação evitável |
| :-- | --: | --: |
| como no motor: candidatas em ordem canônica, ação mais provável | 24,51 | 5,2 % |
| ordem de chegada, ação mais provável | 24,77 | 4,0 % |
| ordem de chegada, ação sorteada (como no treino) | 24,71 | 2,2 % |

Descrição: mesmo checkpoint (`010fc061…`) e mesmos episódios; muda só como as candidatas chegam ao ator e como a ação é escolhida. A reserva para a RDL-N1 por confiança baixa não pesa: o modelo teve confiança abaixo de 0,5 em 1 de 2.098 disputas.

1. **Ordem das candidatas.** O ambiente entregava as candidatas na ordem de chegada, sorteada; o motor as reordena (`canonical_order`: prioridade, valor, xApp). O modelo não ficou indiferente à ordem, e é avaliado numa ordem que pouco viu como padrão fixo.
2. **Custo no treino.** O multiplicador de Lagrange vê o custo da política que sorteia a ação, perto da metade do que a política gulosa viola. Com limite de 5 %, ele chegou a zero.

**O que muda na rodada 2** (só no treino; ambiente, episódios e referências iguais):

- `--ordem-canonica`: o ambiente entrega as candidatas na ordem do motor (`BeamConfig.canonical_proposals`);
- `--cost-limit 0.02`: limite de custo do CMDP de 2 % no treino, perto da regra em uso (2,4 % no teste da rodada 1);
- seleção com `--contra-referencia REGRA_MEDIDA`: elegível só com violação de até 5 % **e** não maior que a da regra em uso nas mesmas sementes de validação; entre os elegíveis, a maior recompensa.

**Ensaio, fora do critério** (semente 98, 8.000 episódios, 200 episódios de ensaio, 7401 a 7600):

| Política | Recompensa (ambiente do treino) | Violação evitável | Recompensa (só feixes) | Violação evitável (só feixes) |
| :-- | --: | --: | --: | --: |
| Limite superior de uma janela | 25,82 | 1,7 % | 24,61 | 1,9 % |
| Ensaio, limite de 2 % e ordem do motor | 25,34 | 0,4 % | 24,08 | 0,5 % |
| Ensaio, limite de 2 % e ordem de chegada | 25,06 | 1,3 % | 23,79 | 1,7 % |
| Regra com medidas (em uso) | 25,27 | 2,7 % | 23,76 | 4,8 % |
| RDL-N1 (B3) | 24,78 | 11,8 % | 23,27 | 14,1 % |

Descrição: mesmos episódios para todas as políticas. Diferença do ensaio com as duas mudanças para a regra em uso: +0,07 no ambiente do treino (IC 95 %: −0,16 a 0,32) e +0,32 só com feixes (IC −0,01 a 0,64). Fonte: `experiments/training_feixes/ensaio_rodada2.json` e `ensaio_rodada2_ordem_de_chegada.json`. O ensaio sugere que a violação cai bem abaixo da regra; o ganho de recompensa sobre ela é pequeno e pode não passar o item 2 com 1.000 episódios.

**Critério da rodada 2, fixado antes do treino** (`comparar_feixes.py --rodada 2`):

1. treino com as sementes 211, 212 e 213, 8.000 episódios cada, `--feixes --ordem-canonica --cost-limit 0.02`, demais parâmetros da §8 (`TREINO_V3`);
2. seleção com 200 episódios de validação nunca usados (8401 a 8600), contra a regra em uso, como acima;
3. teste em 1.000 episódios nunca usados (11301 a 12300), no ambiente do treino e só com feixes;
4. aprovado para um teste no RIC real só com os itens da rodada 1 (violação de até 5 % nos dois; no ambiente do treino, recompensa acima da RDL-N1 e da regra em uso, com o IC 95 % todo acima de zero; só com feixes, limite inferior do IC acima de −0,3 e violação não maior que a da regra) **e** violação não maior que a da regra também no ambiente do treino.

```bash
python -m cardl.marl.train --feixes --ordem-canonica --cost-limit 0.02 --seeds 211 212 213 --out experiments/training_feixes_r2
python -m cardl.marl.select --training-dir experiments/training_feixes_r2 --seeds 211 212 213 --validacao 8401 8600 --contra-referencia REGRA_MEDIDA --out experiments/training_feixes_r2/selection.json
python experiments/closed_loop/comparar_feixes.py --rodada 2 --selecao experiments/training_feixes_r2/selection.json --out experiments/training_feixes_r2/comparacao.json
```

**Limites.**

- A resposta da RAN continua um modelo, ajustado em duas disposições com feixes separados (S8D e S8E) e uma célula só. Outras disposições, mobilidade e várias células não foram medidas.
- O uso de PRB do modelo erra até 19 % na S8D com 90 %.
- Na S8E, a outra fatia teve `f` de 0,26 numa semente, abaixo da faixa sorteada (0,4 a 1,0).
- Só cerca de 10 % das disputas do ambiente têm dois tetos ou mais medidos com a mesma carga: o histórico pesa pouco, como no RIC real.

### Resultado da rodada 2: aprovado no ambiente simulado (2026-12-17)

Rodada em 17/12, das 22:17 às 22:44, com a F2 em `482fc15` limpa (`cluster-leve/treino_feixes_r2.sh`, log em `cluster-leve/resultados/treino_feixes_r2.log`).

**Seleção** (validação 8401 a 8600, regra com medidas: recompensa 25,28, violação evitável 2,1 %):

| Semente | Recompensa | Violação evitável | Elegível |
| --: | --: | --: | :-: |
| 211 | 25,35 | 1,3 % | sim |
| 212 | 25,06 | 0,4 % | sim |
| **213** | **25,67** | **1,0 %** | sim, escolhida |

Descrição: as três ficaram com violação de até 5 % e abaixo da regra em uso; a regra escolhe a maior recompensa entre as elegíveis. Checkpoint escolhido: `5c520b41…` (`experiments/training_feixes_r2/mappo_seed213/actor_critic.pt`).

**Teste** (1.000 episódios nunca usados, 11301 a 12300):

| Política | Recompensa (ambiente do treino) | Violação evitável | Recompensa (só feixes) | Violação evitável (só feixes) |
| :-- | --: | --: | --: | --: |
| Limite superior de uma janela | 26,38 | 1,4 % | 23,85 | 1,6 % |
| **Modelo `5c520b41…`** | **25,99** | **0,8 %** | **23,46** | **1,0 %** |
| Regra com medidas (em uso) | 25,56 | 2,4 % | 23,02 | 3,7 % |
| Regra com KPM | 25,33 | 3,6 % | 22,59 | 6,2 % |
| RDL-N1 (B3) | 25,07 | 13,3 % | 22,39 | 15,1 % |
| B2 | 24,77 | 0,8 % | 22,58 | 0,8 % |

Descrição: mesmos episódios para todas as políticas. Diferença do modelo para a regra em uso: +0,43 no ambiente do treino (IC 95 %: 0,26 a 0,61) e +0,44 só com feixes (IC 0,25 a 0,63); para a RDL-N1, +0,92 (IC 0,75 a 1,11) e +1,07 (IC 0,87 a 1,28); para o limite superior, −0,39 (IC −0,55 a −0,23). Fonte: `experiments/training_feixes_r2/comparacao.json`.

**Critério:** os seis itens passaram (violação de até 5 % nos dois conjuntos; acima da RDL-N1 e da regra em uso com IC todo acima de zero; só com feixes, não pior que a regra e com violação não maior; violação no treino não maior que a da regra). **Aprovado para um teste no RIC real.**

Leitura:

1. As duas mudanças fizeram o que o ensaio sugeria: a violação caiu para menos da metade da regra em uso nos dois conjuntos, e a recompensa ficou acima dela com folga, ao contrário da rodada 1.
2. O modelo segue abaixo do limite superior de uma janela (−0,39): sobra espaço, e a diferença tem o mesmo tamanho nos dois conjuntos.
3. A aprovação vale para o ambiente simulado. O modelo não está em uso: o passo seguinte é um pré-registro no RIC real (S8 a S8E), com critério fixado antes, como nos pré-registros 15 e 16. Até lá, a regra com medidas continua em uso.

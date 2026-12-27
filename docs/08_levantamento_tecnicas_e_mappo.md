# 08. Existe técnica melhor que o MAPPO para a RDL-N2?

Levantamento da literatura feito em 2026-12-27. Documento só de revisão: nada foi treinado nem simulado para ele.

## 1. Resposta curta

**Não há uma técnica melhor em geral. Para o nosso problema, há duas mais adequadas, uma para cada caso.**

| Onde a RDL-N2 decide | Como é o problema | Técnica mais adequada | Força da evidência |
| :-- | :-- | :-- | :-- |
| Família A (teto de PRB) | dois agentes, uma célula cada, decisão em sequência | **IPPO** | medida aqui: +0,12 de recompensa (0,4%) sobre o MAPPO, só no ambiente calibrado |
| Famílias B, C, D, E e M | um agente, um conflito por vez, poucos dados | **aprendizado a partir de decisões registradas (bandido contextual), com política em árvore** | indicação da literatura; **não medida aqui** |

- **Trocar de algoritmo deve render pouco.** Na família A, escolher a melhor opção de cada janela faz 28,79 de recompensa, contra 28,48 do MAPPO: diferença de 1,1%. Não é um teto exato, porque essa escolha não prevê o futuro, mas dá a ordem de grandeza.
- **O limite maior está nos dados, e não no algoritmo.** Em malha fechada, nem o treino do MAPPO melhorou a satisfação ([docs/07 §14](07_ambiente_ampliado_rdl_n2.md)).
- **Não encontrei nenhum artigo que compare o MAPPO com outra técnica em conflitos entre xApps.** A comparação que existe é a nossa.

## 2. Como a busca foi feita

- **Fontes:** busca aberta na web, com leitura no arXiv dos artigos citados. Não é uma revisão sistemática: não houve busca no IEEE Xplore nem no Scopus.
- **Temas:** aprendizado multiagente, aprendizado por reforço offline e seguro, bandidos, árvores, grafos, destilação e conflitos entre xApps.
- **Leitura:** a coluna "Lido" das referências diz como cada resultado foi conferido: no texto, num extrato automático do artigo ou só no resumo. Confira o original antes de citar um número marcado como extrato.
- **Cuidado:** cada artigo usa ambiente e medida próprios. Os números não são comparáveis entre linhas nem com os nossos.

## 3. Como é o nosso problema

O MAPPO foi feito para vários agentes que cooperam ao longo do tempo. Só a família A tem essa forma.

| Característica | Família A | Famílias B, C, D, E e M |
| :-- | :-- | :-- |
| Agentes | 2 células | 1 |
| A decisão afeta o próximo passo? | sim, em 40 janelas | não: o próximo conflito é sorteado sem depender dela |
| Interferência entre agentes | nenhuma no ambiente | não se aplica |
| Dados reais | ambiente calibrado | de 23 a 501 conflitos por família |
| Probabilidade de cada ação registrada | não se aplica | sim, pela coleta N12X |

Descrição: conferido em `cardl/marl/env_celula.py` e `cardl/marl/env_familias.py`; conflitos do docs/07 §13.

**Consequência.** Nas famílias B a E e M, o que chamamos de MAPPO funciona como um PPO de um agente só, sem futuro para prever. O crítico central e a cooperação, que diferenciam o MAPPO, não têm o que fazer ali.

## 4. O que a literatura mostra

### 4.1 Outras técnicas multiagente

| Técnica | Contra o MAPPO | Serve aqui? |
| :-- | :-- | :-- |
| IPPO: um crítico por agente | quase empata em 19 de 23 mapas do StarCraft [1]; perde quando cada agente vê pouco, como em RWARE (31,8 contra 49,4) [2]; em rádio veicular fica perto e é recomendado para muitos agentes [3] | **sim, na família A** |
| QMIX e VDN: soma ou mistura de valores [4] | abaixo do MAPPO na maioria dos mapas em [1]; não aprendem com recompensa rara, mas lideram em algumas tarefas [2] | não: exigem recompensa conjunta de vários agentes |
| MADDPG | fraco em LBF e RWARE [2] | não |
| HAPPO e HATRPO: agentes diferentes entre si | melhores quando os agentes são diferentes; comparáveis quando são iguais [5] | pouco: nossas duas células são iguais |
| HASAC: entropia máxima | os autores relatam ganho na maioria das tarefas [6] | incerto; nada indica ganho com dois agentes iguais |
| MAT: transformador | os autores relatam ganho sobre MAPPO e HAPPO, com 500 mil passos ou mais por tarefa [7] | não: feito para muitos agentes e muitos dados |

**Leitura.** Estar "acima do MAPPO" depende do ambiente. O crítico central ajuda quando cada agente vê só parte do que importa. Isso explica o nosso resultado: sem interferência entre as células, o IPPO basta. Se as células passarem a interferir, a conta pode se inverter.

### 4.2 Aprender com poucos dados já registrados

| Técnica | O que a literatura mostra | Serve aqui? |
| :-- | :-- | :-- |
| Bandido contextual, como o LinUCB [8] | escolhe pelo contexto, sem prever o futuro | **sim em B a E e M;** na família A, já perdeu para o MAPPO por 0,51 (docs/05 §10.4) |
| CRM/POEM: aprende com o registro das decisões e a probabilidade de cada uma [9] | penaliza a incerteza das ações pouco testadas | **sim:** é o formato da coleta N12X |
| Estimador duplamente robusto [10] | acerta se o modelo de recompensa ou a probabilidade registrada for boa, com menos variância | **sim:** temos a probabilidade exata |
| CQL [11] | mais robusto que o Decision Transformer em rede móvel com aleatoriedade: 94,0 contra 47,7 com desvanecimento Rayleigh [12]; em fatiamento, supera a política que gerou os dados [13] | só se houver decisões em sequência gravadas; [13] usou cerca de 80 mil amostras |
| IQL [14] | alternativa ao CQL que não avalia ações fora dos dados | idem |
| EXP3 contra DQN | nenhum vence sempre: o DQN atinge melhor metas longas; o EXP3 resiste mais a dados hostis [15] | mostra que o método simples pode bastar |

### 4.3 Árvores e aprendizado supervisionado

- **Em tabelas de tamanho médio, árvores ainda superam redes profundas** [16]. Nossos conflitos são tabelas, e bem menores.
- **Uma árvore pode copiar uma política de rede neural com desempenho igual** nas tarefas testadas [17]. Em sistemas de rede, a conversão em regras quase não perde desempenho [18].
- **Em conflitos entre xApps, o XGBoost foi o melhor de cinco modelos** para prever o indicador a partir dos parâmetros [19]. São dados simulados, com uma célula e um usuário.
- **Aqui:** em B, C e D, o MAPPO repete sempre a mesma ação. Uma árvore mostraria isso às claras, e a decisão poderia ser auditada.

### 4.4 Aprendizado por reforço em O-RAN

| Trabalho | Técnica | Comparado com | Resultado | Rede |
| :-- | :-- | :-- | :-- | :-- |
| ACCoRD [20] | PPO com ator e crítico, para MRO × balanceamento de carga | sem mitigação e duas prioridades fixas | melhor nos cenários médio e grande; **no pequeno, a prioridade fixa vence** (102,5 contra 104,1; menor é melhor) | simulador |
| Escalonador de xApps [21] | A2C | xApps sem coordenação | melhora a taxa sem treinar as xApps de novo | simulador em Python |
| Destilação de xApps [22] | DQN único que imita várias xApps | xApps separadas e aprendizado em equipe | até seis vezes menos quedas em alguns casos | simulador |
| COMIX [23] | xApps com reforço e gêmeo digital | cinco regras fixas, entre elas TVS e EEVS | diferenças de vazão pequenas; ganho em energia | simulador |
| GCN com atenção [24] | multiagente com DQN | multiagente em que todos se comunicam | menos mensagens entre os agentes | dados do Colosseum |
| SafeSlice [25] | reforço com camada que corrige a ação insegura | reforço sem restrição e SAC com Lagrange | até 93,2% menos violações instantâneas de atraso | simulação |
| xSlice [26] | PPO com rede de grafo | regras, DQN e TD3 | arrependimento 67% menor | **rádio real, com FlexRIC** |
| PandORA [27] | PPO e DQN | entre si, com 23 xApps | recompensa, ações e período de decisão pesam muito no resultado | emulador Colosseum |

- **O PPO é a base mais usada nesses trabalhos.** O MAPPO é o PPO para vários agentes, e por isso continua sendo uma escolha defensável.
- **O ACCoRD relata o mesmo fenômeno que vimos:** regra simples empata ou vence quando a carga é pequena.

### 4.5 Segurança, grafos e agentes de linguagem

- **MACPO e MAPPO com Lagrange** mantêm o custo perto do limite, enquanto IPPO, MAPPO e HAPPO sem restrição o violam [28]. O nosso MAPPO e o nosso IPPO já usam Lagrange, e o Safety Guard confere o comando antes do envio.
- **Redes de grafo** servem bem para detectar conflitos: a GRAPHICA relata F1 acima de 98%, em dados sintéticos [29]. Ela detecta e não decide; não substitui o MAPPO.
- **QACM** [30] e **xTRUCE** [31] decidem por otimização, sem política treinada. São os melhores concorrentes não treinados. O xTRUCE levou 13,3 ms de mediana num rádio real.

## 5. Comparação para o nosso caso

| Técnica | Poucos dados | Usa a probabilidade registrada | Explica a decisão | Vários agentes | Esforço para testar |
| :-- | :-: | :-: | :-: | :-: | :-: |
| MAPPO (atual) | – | parcial | – | ✔ | já existe |
| IPPO | – | parcial | – | ✔ | já existe |
| Duplamente robusto ou CRM, com árvore | ✔ | ✔ | ✔ | – | baixo |
| LinUCB | ✔ | – | ✔ | – | já existe para a família A |
| CQL ou IQL | – | – | – | – | médio |
| HAPPO, HASAC ou MAT | – | – | – | ✔ | alto |
| Regra com medidas (em uso) | ✔ | não treina | ✔ | – | já existe |

Descrição: ✔ atende; – não atende. É avaliação deste levantamento, e não medição.

O que já foi medido na família A, em 1.000 episódios inéditos do ambiente calibrado (docs/05 §10.4):

| Política | Recompensa | Contra o MAPPO | Violação evitável |
| :-- | --: | :-- | --: |
| Melhor escolha de cada janela | 28,79 | referência, não é uma política | 0,8% |
| **IPPO** | **28,60** | melhor | 2,0% |
| MAPPO | 28,48 | – | 1,7% |
| Regra com medidas (em uso) | 28,21 | pior | 0,6% |
| LinUCB | 27,96 | pior | 3,9% |
| RDL-N1 | 27,72 | pior | 11,2% |

## 6. Conclusão

1. **Família A:** o IPPO é o melhor candidato a substituto. É mais simples e foi um pouco melhor. O ganho de 0,4% é pequeno, ele viola um pouco mais e nunca rodou no RIC real.
2. **Famílias B a E e M:** a técnica certa para o formato do problema é o bandido contextual que aprende com o registro. Isso é uma indicação, e só um teste pode confirmar.
3. **MAPPO:** continua defensável na família A e como ponto de comparação. Nas outras famílias, chamá-lo de multiagente não descreve o que ele faz ali.
4. **HAPPO, HASAC e MAT:** não compensam agora. Os ganhos relatados são com muitos agentes, agentes diferentes ou milhões de passos.
5. **Regra com medidas:** toda técnica nova tem de vencê-la, e não só o MAPPO.

## 7. Teste sugerido

Nada disto foi iniciado. O critério seria registrado antes, como nos outros testes.

| Item | Proposta |
| :-- | :-- |
| Dados | os conflitos já coletados pela N12X, sem simulação nova |
| Comparados | MAPPO atual, duplamente robusto com árvore, LinUCB, melhor ação fixa e RDL-N1 |
| Famílias | B e E, as únicas com mais de 450 conflitos |
| Separação | execuções inteiras fora do treino, para não misturar treino e avaliação |
| Relato | várias sementes e intervalo de confiança, como recomendam [32] e [33] |
| Malha fechada | só se alguma técnica passar da melhor ação fixa, com pré-registro próprio |

## 8. Limites deste levantamento

- Não é revisão sistemática, e pode haver artigo recente que a busca não trouxe.
- Vários resultados são dos próprios autores da técnica, sem repetição independente.
- A maioria dos trabalhos de conflito entre xApps usa simulador próprio, com duas xApps e sem teste estatístico.
- As recomendações para as famílias B a E e M são argumento, e não medição.

## 9. Referências

"Lido": **texto**, o resultado citado foi conferido no corpo do artigo; **extrato**, veio de um extrato automático do corpo do artigo; **resumo**, só o resumo foi lido.

| Nº | Referência | Lido |
| --: | :-- | :-: |
| 1 | C. Yu, A. Velu, E. Vinitsky, J. Gao, Y. Wang, A. Bayen e Y. Wu, "The Surprising Effectiveness of PPO in Cooperative, Multi-Agent Games", *NeurIPS Datasets and Benchmarks*, 2022. [arXiv:2103.01955](https://arxiv.org/abs/2103.01955) | texto |
| 2 | G. Papoudakis, F. Christianos, L. Schäfer e S. V. Albrecht, "Benchmarking Multi-Agent Deep Reinforcement Learning Algorithms in Cooperative Tasks", *NeurIPS Datasets and Benchmarks*, 2021. [arXiv:2006.07869](https://arxiv.org/abs/2006.07869) | texto |
| 3 | S. Wang, L. Lei, P. Maheshwari, S. Bellefeuille e K. Zheng, "Multi-Agent Reinforcement Learning for V2X Resource Allocation: Disentangling MARL Challenges Through Benchmarking", arXiv, 2026. [arXiv:2603.06607](https://arxiv.org/abs/2603.06607) | extrato |
| 4 | T. Rashid, M. Samvelyan, C. Schroeder de Witt, G. Farquhar, J. Foerster e S. Whiteson, "QMIX: Monotonic Value Function Factorisation for Deep Multi-Agent Reinforcement Learning", *ICML*, 2018. [arXiv:1803.11485](https://arxiv.org/abs/1803.11485) | resumo |
| 5 | Y. Zhong, J. G. Kuba, X. Feng, S. Hu, J. Ji e Y. Yang, "Heterogeneous-Agent Reinforcement Learning", *Journal of Machine Learning Research*, v. 25, 2024. [arXiv:2304.09870](https://arxiv.org/abs/2304.09870) | texto |
| 6 | J. Liu, Y. Zhong, S. Hu, H. Fu, Q. Fu, X. Chang e Y. Yang, "Maximum Entropy Heterogeneous-Agent Reinforcement Learning", *ICLR*, 2024. [arXiv:2306.10715](https://arxiv.org/abs/2306.10715) | texto |
| 7 | M. Wen, J. G. Kuba, R. Lin, W. Zhang, Y. Wen, J. Wang e Y. Yang, "Multi-Agent Reinforcement Learning is a Sequence Modeling Problem", *NeurIPS*, 2022. [arXiv:2205.14953](https://arxiv.org/abs/2205.14953) | texto |
| 8 | L. Li, W. Chu, J. Langford e R. E. Schapire, "A Contextual-Bandit Approach to Personalized News Article Recommendation", *WWW*, 2010. [doi:10.1145/1772690.1772758](https://doi.org/10.1145/1772690.1772758) | resumo |
| 9 | A. Swaminathan e T. Joachims, "Counterfactual Risk Minimization: Learning from Logged Bandit Feedback", *ICML*, 2015. [arXiv:1502.02362](https://arxiv.org/abs/1502.02362) | resumo |
| 10 | M. Dudík, J. Langford e L. Li, "Doubly Robust Policy Evaluation and Learning", *ICML*, 2011. [arXiv:1103.4601](https://arxiv.org/abs/1103.4601) | resumo |
| 11 | A. Kumar, A. Zhou, G. Tucker e S. Levine, "Conservative Q-Learning for Offline Reinforcement Learning", arXiv, 2020. [arXiv:2006.04779](https://arxiv.org/abs/2006.04779) | resumo |
| 12 | N. Helson, P. Alizadeh e A. Giovanidis, "Selecting Offline Reinforcement Learning Algorithms for Stochastic Network Control", versão curta em *NOMS-IPSN*, 2026. [arXiv:2603.03932](https://arxiv.org/abs/2603.03932) | texto |
| 13 | K. Yang, S. Yeh, M. Zhang, J. Sydir, J. Yang e C. Shen, "Advancing RAN Slicing with Offline Reinforcement Learning", arXiv, 2023. [arXiv:2312.10547](https://arxiv.org/abs/2312.10547) | texto |
| 14 | I. Kostrikov, A. Nair e S. Levine, "Offline Reinforcement Learning with Implicit Q-Learning", arXiv, 2021. [arXiv:2110.06169](https://arxiv.org/abs/2110.06169) | resumo |
| 15 | A. Abo-eleneen, M. Helmy, A. A. Abdellatif, A. Erbad, A. Mohamed e M. Abdallah, "Learn to Slice, Slice to Learn: Unveiling Online Optimization and Reinforcement Learning for Slicing AI Services", arXiv, 2024. [arXiv:2411.03686](https://arxiv.org/abs/2411.03686) | extrato |
| 16 | L. Grinsztajn, E. Oyallon e G. Varoquaux, "Why do tree-based models still outperform deep learning on tabular data?", *NeurIPS Datasets and Benchmarks*, 2022. [arXiv:2207.08815](https://arxiv.org/abs/2207.08815) | resumo |
| 17 | O. Bastani, Y. Pu e A. Solar-Lezama, "Verifiable Reinforcement Learning via Policy Extraction", *NeurIPS*, 2018. [arXiv:1805.08328](https://arxiv.org/abs/1805.08328) | resumo |
| 18 | Z. Meng, M. Wang, J. Bai, M. Xu, H. Mao e H. Hu, "Interpreting Deep Learning-Based Networking Systems", *ACM SIGCOMM*, 2020. [doi:10.1145/3387514.3405859](https://doi.org/10.1145/3387514.3405859) | resumo |
| 19 | P. Sharma, S. Sun, S. Deshpande, A. Stavrou e H. Wang, "Towards xApp Conflict Evaluation with Explainable Machine Learning and Causal Inference in O-RAN", *IEEE NFV-SDN*, 2025. [doi:10.1109/NFV-SDN66355.2025.11349452](https://doi.org/10.1109/NFV-SDN66355.2025.11349452) | texto |
| 20 | C. Adamczyk e A. Kliks, "ACCoRD: Actor-Critic Conflict Resolution with Deep learning for O-RAN xApps", *IEEE INFOCOM*, 2026. [arXiv:2605.22306](https://arxiv.org/abs/2605.22306) | texto |
| 21 | I. Cinemre, T. Mahmoodi e A. Farzaneh, "xApp Conflict Mitigation with Scheduler", 2025. [doi:10.23919/JCN.2025.000131](https://doi.org/10.23919/JCN.2025.000131) | extrato |
| 22 | H. Erdol, X. Wang, R. Piechocki, G. Oikonomou e A. Parekh, "xApp Distillation: AI-based Conflict Mitigation in B5G O-RAN", *Computer Networks*, v. 274, 111848, 2026. [arXiv:2407.03068](https://arxiv.org/abs/2407.03068) | texto |
| 23 | A. Giannopoulos, S. Spantideas, G. Levis, A. Kalafatelis e P. Trakadas, "COMIX: Generalized Conflict Management in O-RAN xApps – Architecture, Workflow, and a Power Control Case", *IEEE Access*, v. 13, p. 116684–116700, 2025. [arXiv:2501.14619](https://arxiv.org/abs/2501.14619) | extrato |
| 24 | S. Bakri, I. Dey, H. Siljak, M. Ruffini e N. Marchetti, "Mitigating xApp conflicts for efficient network slicing in 6G O-RAN: a graph convolutional-based attention network approach", arXiv, 2025. [arXiv:2504.17590](https://arxiv.org/abs/2504.17590) | extrato |
| 25 | A. M. Nagib, H. Abou-Zeid e H. S. Hassanein, "SafeSlice: Enabling SLA-Compliant O-RAN Slicing via Safe Deep Reinforcement Learning", *IEEE ICMLCN*, 2025. [arXiv:2503.12753](https://arxiv.org/abs/2503.12753) | texto |
| 26 | P. Yan, J. Lu, H. Zeng e Y. T. Hou, "Near-Real-Time Resource Slicing for QoS Optimization in 5G O-RAN using Deep Reinforcement Learning", *IEEE Transactions on Networking*, v. 34, p. 1596–1611, 2026. [doi:10.1109/TON.2025.3628209](https://doi.org/10.1109/TON.2025.3628209) | texto |
| 27 | M. Tsampazi, S. D'Oro, M. Polese, L. Bonati, G. Poitau, M. Healy, M. Alavirad e T. Melodia, "PandORA: Automated Design and Comprehensive Evaluation of Deep Reinforcement Learning Agents for Open RAN", arXiv, 2024. [arXiv:2407.11747](https://arxiv.org/abs/2407.11747) | extrato |
| 28 | S. Gu, J. G. Kuba, M. Wen, R. Chen, Z. Wang, Z. Tian, J. Wang, A. Knoll e Y. Yang, "Multi-Agent Constrained Policy Optimisation", arXiv, 2021. [arXiv:2110.02793](https://arxiv.org/abs/2110.02793) | extrato |
| 29 | M. Al Shami, J. Yan e E. T. Fapi, "O-RAN xApps Conflict Prediction Using Graph Convolutional Networks", 2025. [doi:10.1109/TMC.2026.3665440](https://doi.org/10.1109/TMC.2026.3665440) | texto |
| 30 | A. Wadud, F. Golpayegani e N. Afraz, "QACM: QoS-Aware xApp Conflict Mitigation in Open RAN", *IEEE Transactions on Green Communications and Networking*, v. 8, n. 3, p. 978–993, 2024. [doi:10.1109/TGCN.2024.3431945](https://doi.org/10.1109/TGCN.2024.3431945) | extrato |
| 31 | L. Xia, R. Q. Hu, P. S. Kudyba, Z. An e H. Sun, "xTRUCE: A Provably Safe Arbiter for Multi-xApp Conflict Mitigation in Agentic O-RAN", arXiv, 2026. [arXiv:2608.28532](https://arxiv.org/abs/2608.28532) | extrato |
| 32 | R. Agarwal, M. Schwarzer, P. S. Castro, A. Courville e M. G. Bellemare, "Deep Reinforcement Learning at the Edge of the Statistical Precipice", *NeurIPS*, 2021. [arXiv:2108.13264](https://arxiv.org/abs/2108.13264) | resumo |
| 33 | R. Gorsane, O. Mahjoub, R. de Kock, R. Dubb, S. Singh e A. Pretorius, "Towards a Standardised Performance Evaluation Protocol for Cooperative MARL", *NeurIPS*, 2022. [arXiv:2209.10485](https://arxiv.org/abs/2209.10485) | resumo |

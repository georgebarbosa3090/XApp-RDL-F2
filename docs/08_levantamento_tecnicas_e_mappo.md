# 08. Existe técnica melhor que o MAPPO para a RDL-N2?

Levantamento da literatura feito em 2026-12-27. Documento só de revisão: nada foi treinado nem simulado para ele.

## 1. Resposta curta

**Não há uma técnica melhor em geral. Para o nosso problema, há duas mais adequadas, uma para cada caso.**

| Onde a RDL-N2 decide | Como é o problema | Técnica mais adequada | Força da evidência |
| :-- | :-- | :-- | :-- |
| Família A (teto de PRB) | dois agentes, uma célula cada, decisão em sequência | **IPPO** | medida aqui: +0,12 de recompensa (0,4%) sobre o MAPPO, só no ambiente calibrado |
| Famílias B, C, D, E e M | um agente, um conflito por vez, poucos dados | **aprendizado a partir de decisões registradas (bandido contextual), com política em árvore** | literatura; medida aqui em B e E, **sem diferença detectada** para o MAPPO (§8) |

- **Trocar de algoritmo deve render pouco.** Na família A, escolher a melhor opção de cada janela faz 28,79 de recompensa, contra 28,48 do MAPPO: diferença de 1,1%. Não é um teto exato, porque essa escolha não prevê o futuro, mas dá a ordem de grandeza.
- **O limite maior está nos dados, e não no algoritmo.** Em malha fechada, nem o treino do MAPPO melhorou a satisfação ([docs/07 §14](07_ambiente_ampliado_rdl_n2.md)).
- **Medido em B e E:** árvore e LinUCB não superaram o MAPPO além da margem de erro (§8).
- **Não encontrei nenhum artigo que compare o MAPPO com outra técnica em conflitos entre xApps.** A comparação que existe é a nossa.

## 2. Como a busca foi feita

- **Fontes:** busca aberta na web, com leitura no arXiv dos artigos citados. Não é uma revisão sistemática: não houve busca no IEEE Xplore nem no Scopus.
- **Temas:** aprendizado multiagente, reforço offline e seguro, bandidos, árvores, XGBoost, redes de grafo, CNN, destilação, aprendizado federado e conflitos entre xApps.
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

### 4.5 Segurança e otimização

- **MACPO e MAPPO com Lagrange** mantêm o custo perto do limite, enquanto IPPO, MAPPO e HAPPO sem restrição o violam [28]. O nosso MAPPO e o nosso IPPO já usam Lagrange, e o Safety Guard confere o comando antes do envio.
- **Redes de grafo:** ver o §4.6.
- **QACM** [30] e **xTRUCE** [31] decidem por otimização, sem política treinada. São os melhores concorrentes não treinados. O xTRUCE levou 13,3 ms de mediana num rádio real.

### 4.6 Redes neurais de grafo (GNN)

Uma GNN lê a rede como grafo: células, usuários ou xApps são nós, e as relações são ligações. Ela é a rede **dentro** do algoritmo. Dá para ter MAPPO com GNN; uma coisa não exclui a outra.

| Trabalho | Para que usa a GNN | Resultado | Rede |
| :-- | :-- | :-- | :-- |
| Zolghadr et al. [34] | reconstruir o grafo de conflitos entre xApps | 100% de acerto a partir de 450 amostras, com quatro xApps | dados sintéticos |
| GRAPHICA [29] | prever o tipo de conflito | F1 acima de 98% | dados sintéticos |
| Wadud et al. [35] | classificar conflitos, com 5 a 50 xApps | 99,05% no ns-3; a rede recorrente (Bi-LSTM) fez 100%; cerca de 0,12 ms por decisão, contra 0,41 ms da regra, que define o gabarito | sintéticos e ns-3 |
| Fang et al. [36] | **MAPPO com GNN** entre veículos | supera o MAPPO sem grafo; o texto não dá o ganho em número | simulador próprio |
| Yan et al. [37] | handover com ator e crítico central, no tempo | latência de cauda 34% menor e perda de pacotes 46% menor que os métodos do estado da arte | **rádio real, cinco células** |
| Semiari et al. [38] | balancear carga com DQN | 53% menos violações de QoS que escolher o maior sinal | simulador |
| Orhan et al. [39] | associar usuários a células com DQN | até 10% mais vazão que escolher o maior sinal | simulador |

- **Contra CNN e rede comum, o grafo ganha quando a rede cresce.** Em controle de potência com 30 enlaces, a GNN fez 102,4% da referência, a rede comum 85,3% e a CNN 79,3%. Precisou de 2 mil amostras, contra 20 mil das outras [40]. Um segundo estudo dos mesmos autores confirma a vantagem sobre a rede comum [41].
- **Em conflitos entre xApps, os trabalhos com GNN detectam e classificam.** A GNN não decide o que fazer em nenhum dos três; em [35], a decisão fica com o QACM.
- **Aqui:** o grafo de conhecimento já faz a detecção, por regra. Uma GNN só se justifica quando as células interferirem entre si ou quando o número de células variar.

### 4.7 Redes convolucionais (CNN)

Uma CNN procura padrões em dados com ordem, como imagem, espectro ou série no tempo.

| Trabalho | O que a CNN lê | Resultado | Rede |
| :-- | :-- | :-- | :-- |
| Lacava et al. [42] | oito medidas por célula, para escolher o handover com CQL | cerca de 50% mais vazão e eficiência que as heurísticas; treinada com **mais de 40 milhões** de registros | ns-3 com RIC real |
| Chiejina et al. [43] | imagem do espectro, para achar interferência | 98% de acerto, contra 97,9% de uma rede comum que lê o KPM | rádio real |
| TRACTOR [44] | janela de 17 medidas ao longo do tempo, para reconhecer a fatia | até 99% fora de linha e 92% ao vivo, entre CNN e transformador | emulador Colosseum |

- **Nenhum deles usa CNN para resolver conflito entre xApps.**
- **Em [43], a CNN empatou com a rede comum que lê o KPM.** O KPM é o dado que nós temos.
- **Aqui não serve hoje:** cada conflito é uma lista de 44 números, sem ordem de espaço nem de tempo. Só faria sentido se a RDL-N2 passasse a ler o histórico do KPM, com muito mais dados.

### 4.8 XGBoost

O XGBoost soma muitas árvores pequenas, cada uma corrigindo o erro das anteriores [45]. Ele prevê um valor. Para decidir, prevê o resultado de cada ação e fica com a melhor.

| Trabalho | Uso | Resultado |
| :-- | :-- | :-- |
| Kurtulan et al. [46] | **resolve conflitos entre três xApps:** prevê os indicadores dos 5 s seguintes para cada combinação de comandos e aplica a melhor | utilidade 2,18% maior (IC 95% de 1,74 a 2,62) que sem coordenação, em 200 sementes, com ns-3 e FlexRIC; decisão em 76 ms num servidor de 128 núcleos |
| Sharma et al. [19] | prever indicadores a partir dos parâmetros | melhor de cinco modelos, em mil amostras simuladas |
| Grinsztajn et al. [16] | 45 tabelas, com 3 mil amostras ou mais | árvores superam redes profundas; **os autores não testaram tabelas muito pequenas** |
| London et al. [47] | árvores somadas que aprendem direto do registro de decisões | podem superar redes profundas e a previsão da recompensa, em dados públicos |

- **O trabalho [46] é o mais próximo do nosso:** mesmo tipo de conflito, ns-3 e RIC. Ele só compara com a rede sem coordenação. Não compara com regras, com MAPPO nem com outra técnica, e isso deixa espaço para a nossa contribuição.
- **Aqui, é um candidato real para as famílias B a E e M.** Pode prever a recompensa de cada ação no lugar da regressão linear.
- **Riscos:** temos cerca de 470 conflitos por família, contra 300 simulações de 60 s em [46]. Com pouco dado, ele pode decorar o ruído. Também explica menos que uma árvore única.
- **Prazo de decisão:** a RDL-N2 tem 20 ms. Os 76 ms de [46] avaliam 40 previsões; aqui seriam só duas ou três ações, mas o tempo precisa ser medido.

## 5. Comparação para o nosso caso

| Técnica | Poucos dados | Usa a probabilidade registrada | Explica a decisão | Vários agentes | Esforço para testar |
| :-- | :-: | :-: | :-: | :-: | :-: |
| MAPPO (atual) | – | parcial | – | ✔ | já existe |
| IPPO | – | parcial | – | ✔ | já existe |
| Duplamente robusto ou CRM, com árvore | ✔ | ✔ | ✔ | – | baixo |
| LinUCB | ✔ | – | ✔ | – | já existe para a família A |
| CQL ou IQL | – | – | – | – | médio |
| XGBoost por ação | com risco | ✔, como peso | em parte | – | baixo |
| MAPPO ou IPPO com GNN | – | parcial | – | ✔ | alto |
| CNN | – | – | – | – | alto, e sem dado adequado |
| Destilação em árvore | ✔ | não treina | ✔ | – | baixo |
| Aprendizado federado | – | – | – | ✔ | alto: exige vários RICs |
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
2. **Famílias B a E e M:** o formato do problema é o de bandido contextual. No teste em B e E, a árvore que aprende do registro empatou com o MAPPO, dentro da margem de erro (§8). A vantagem dela é ser simples e explicável, e não decidir melhor.
3. **MAPPO:** continua defensável na família A e como ponto de comparação. Nas outras famílias, chamá-lo de multiagente não descreve o que ele faz ali.
4. **HAPPO, HASAC e MAT:** não compensam agora. Os ganhos relatados são com muitos agentes, agentes diferentes ou milhões de passos.
5. **Regra com medidas:** toda técnica nova tem de vencê-la, e não só o MAPPO.
6. **XGBoost:** testado nas famílias B e E (§8.1). Não superou a árvore na B; na E superou, mas o ganho depende de três sementes.
7. **GNN:** passa a valer a pena quando houver interferência entre células ou muitas células. **CNN:** não combina com o dado que temos.
8. **Destilação:** próxima etapa natural da Fase 2. **Aprendizado federado:** Fase 3, quando houver vários RICs (§7).

## 7. Destilação e aprendizado federado como próximas fases

| Pergunta | Destilação | Aprendizado federado |
| :-- | :-- | :-- |
| O que é | um modelo pequeno aprende a copiar um maior | vários locais treinam um modelo comum sem trocar os dados |
| Pode ser a próxima etapa? | **sim, já** | **ainda não; cabe na Fase 3** |
| O que resolve aqui | decisão que se explica e se audita, sem PyTorch no RIC | nada hoje: há um RIC só, e os dados já estão juntos |
| O que falta | medir a árvore no RIC | vários RICs com cenários diferentes e uma política que valha a pena compartilhar |
| Tamanho | etapa curta da Fase 2 | fase inteira |

### 7.1 Destilação

- **A literatura apoia.** Em rádio, um aluno de 3,5 a 15 mil parâmetros perdeu no máximo 1% de vazão contra o professor de 105 mil. A mesma rede pequena, treinada sem professor, perdeu de 10% a 25% [48]. Em sistemas de rede, trocar a rede neural por árvore custou menos de 2% [18].
- **Há um cuidado.** Em fatiamento, a destilação sozinha pode parar numa política pior; combinada com o reuso da política, foi melhor [49].
- **Medimos aqui:** uma árvore de até duas perguntas copia o MAPPO da família E em **95% a 96%** dos 139 conflitos de validação, nas quatro sementes que não viraram regra fixa. Repetir sempre a ação mais comum acerta de 55% a 63%.

| Semente do MAPPO | Árvore copia | Ação mais comum acerta |
| :-- | --: | --: |
| 209 (a escolhida) | 95,7% | 62,6% |
| 207 | 95,0% | 58,3% |
| 205 | 95,7% | 59,7% |
| 210 | 96,4% | 54,7% |

Descrição: árvore ajustada em 362 conflitos e conferida em outros 139, de execuções diferentes (`experiments/tecnicas_n2/copia_em_arvore.py`). Mede se a decisão é a mesma, e não se ela é boa.

- **O ganho não é velocidade.** A nossa rede já é pequena: 7.300 parâmetros e de 0,2 a 2,1 ms por decisão. O ganho é explicar a decisão.
- **Limite:** o aluno herda os erros do professor. Se o MAPPO não supera a regra fixa, copiá-lo também não supera.
- **Destilar várias xApps numa só [22] não combina com a RDL.** Exige abrir as xApps e treinar de novo a cada xApp nova. A RDL existe para arbitrar xApps de fornecedores diferentes sem mexer nelas.

### 7.2 Aprendizado federado

- **Já foi usado para coordenar xApps.** Duas xApps do mesmo RIC, potência e blocos de rádio, aprenderam juntas: 11% mais vazão e 33% menos atraso que aprendendo separadas. Ficaram um pouco abaixo do treino centralizado [50].
- **Entre regiões, acelera o treino.** Num estudo de economia de energia, com um RIC por área e a soma feita numa rApp, o treino convergiu até 43,75% mais rápido [51]. Há também uma proposta que combina o federado com evolução de redes para deixar as xApps mais robustas [52].
- **Destilar de forma federada reduz a troca de dados,** porque os locais trocam exemplos resumidos em vez dos pesos [53].
- **Por que não agora:** o treino centralizado é o teto em [50], e nós já podemos fazê-lo. Dividir os nossos poucos conflitos entre locais só enfraqueceria o treino. As duas filas de simulação repetem os mesmos cenários e não contam como dois RICs.
- **O que o tornaria válido:** pelo menos dois ou três RICs com topologia e carga diferentes, um motivo para não juntar os dados, como operadoras distintas, e comparação com treino local e centralizado.

### 7.3 Ordem sugerida

1. **Partir do teste do §8.** Na B há política melhor que a RDL-N1; na E, não.
2. **Destilar a política que for usada no RIC** numa árvore e conferir na malha fechada, com pré-registro.
3. **Montar vários RICs** com cenários diferentes.
4. **Só então testar o federado,** contra o treino local e o centralizado.

## 8. Teste nas famílias B e E

**Nenhuma técnica superou o MAPPO além da margem de erro.** Teste feito em 2026-12-27, com o [critério publicado antes do treino](../experiments/tecnicas_n2/criterio.md). Detalhes no [resultado](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/dados-brutos/experiments/tecnicas_n2/resultado.md).

![Ganho de cada técnica sobre a RDL-N1](assets/tecnicas_n2.png)

Descrição: ganho por conflito, medido na rede 1 s depois da decisão, em 466 conflitos da B e 478 da E, sem simulação nova.

- **Árvore e LinUCB contra o MAPPO:** sem diferença detectada nas duas famílias. A árvore ficou na frente nas duas, dentro da margem.
- **Árvore contra a melhor ação fixa:** melhor nas duas famílias; na E, no limite. O MAPPO não superou a melhor ação fixa em nenhuma.
- **Contra a RDL-N1:** na B, MAPPO, árvore e LinUCB são melhores. Na E, nenhuma é.
- **Consequência:** nenhuma técnica vai para a malha fechada. O XGBoost foi testado depois (§8.1). A GNN não entrou; exige critério próprio.
- **Relato:** várias sementes e intervalo por reamostragem, como recomendam [32] e [33].

### 8.1 XGBoost contra a árvore curta

**Na família E, o XGBoost superou a árvore pelo critério, mas o ganho ainda precisa de confirmação. Na B, não houve diferença detectada.** Teste feito em 2026-12-31, nas mesmas 43 execuções, com o [critério publicado antes do treino](../experiments/tecnicas_n2/criterio_xgboost.md) (commit `5dd61ed`). Detalhes no [resultado](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/dados-brutos/experiments/tecnicas_n2/resultado_xgboost.md).

| XGBoost contra | Família B | Família E |
| :-- | :-- | :-- |
| Árvore (principal, 97,5%) | sem diferença detectada: −0,7 (−4,1 a 2,0) | **melhor:** +1,8 (0,4 a 3,6) |
| Melhor ação fixa (95%) | sem diferença detectada: +3,9 (−0,1 a 7,7) | **melhor:** +3,7 (1,3 a 6,7) |
| LinUCB (95%) | sem diferença detectada: +3,1 (−2,0 a 7,8) | **melhor:** +2,8 (1,5 a 4,2) |
| RDL-N1 (95%) | **melhor:** +8,1 (3,2 a 12,2) | **melhor:** +3,4 (0,2 a 7,3) |

Descrição: diferença em centésimos de recompensa por conflito, com intervalo por reamostragem de execuções. As três últimas linhas não têm correção para várias comparações.

- **O ganho na E depende de poucas sementes.** Três delas têm 469 dos 478 conflitos. Reamostrando sementes em vez de execuções, o intervalo vai de −0,6 a 8,3 e passa por zero. Essa conferência foi feita depois, fora do critério.
- **Uso:** na B fica a árvore, que se pode ler. Na E, a escolha espera dados com mais sementes.
- **Tempo de uma decisão:** 3,5 ms na mediana e 18,2 ms no máximo, medido fora do RIC. O prazo da RDL-N2 é de 20 ms.
- **Contra o MAPPO:** sem diferença detectada, +1,4 (−3,2 a 5,7) na B e +3,1 (−0,6 a 7,6) na E. Comparação feita depois, fora do critério.
- **De onde vem o ganho do MAPPO na B:** dos 6,7 centésimos sobre a RDL-N1, 4,4 vêm de decisões com o mesmo efeito na rede e 1,3 de mandar menos comandos. Onde a rede muda de outro jeito, o ganho é 0,9 (−1,2 a 3,7), sem diferença detectada.
- **Respostas guardadas:** a resposta das seis técnicas em cada conflito e os 60 modelos do MAPPO estão no [ramo de dados](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/dados-brutos/experiments/tecnicas_n2/respostas/LEIAME.md). O MAPPO foi treinado de novo e repetiu os valores publicados.

### 8.2 Quantas sementes para confirmar

**Recomendação: 30 sementes novas, uma por execução, com 6 a 12 xApps.** As mesmas execuções servem para todas as técnicas, porque a comparação usa as decisões gravadas. As técnicas treinam nas 43 execuções atuais e são testadas só nas novas.

| Comparação | B: sementes para ganho de 2 | B: menor ganho com 30 | E: sementes para ganho de 2 | E: menor ganho com 30 |
| :-- | --: | --: | --: | --: |
| XGBoost × árvore | 78 | 3,2 | 12 | 1,2 |
| XGBoost × melhor ação fixa | 121 | 4,0 | 47 | 2,5 |
| Árvore × melhor ação fixa | 23 | 1,7 | 24 | 1,8 |
| Árvore × RDL-N1 | 95 | 3,6 | 38 | 2,2 |

Descrição: ganhos em centésimos de recompensa por conflito, com 95% de confiança e 80% de chance de detectar. Calculado com [`sementes_necessarias.py`](../experiments/tecnicas_n2/sementes_necessarias.py). A variação vem de 11 execuções e só três sementes, então os números são aproximados.

- **Com 30:** dá para confirmar o ganho do XGBoost sobre a árvore na E (medido: 1,8) e o da árvore sobre a RDL-N1 na B (medido: 8,7).
- **Não compensa:** separar o XGBoost da árvore na B. A diferença medida foi de 0,7, e a árvore se pode ler.

## 9. Limites deste levantamento

- Não é revisão sistemática, e pode haver artigo recente que a busca não trouxe.
- Vários resultados são dos próprios autores da técnica, sem repetição independente.
- A maioria dos trabalhos de conflito entre xApps usa simulador próprio, com duas xApps e sem teste estatístico.
- As recomendações para as famílias C e D são argumento, e não medição. Na M, o MAPPO virou regra fixa ([docs/07 §16](07_ambiente_ampliado_rdl_n2.md)).

## 10. Referências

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
| 34 | A. Zolghadr, J. F. Santos, L. A. DaSilva e J. Kibiłda, "Learning and Reconstructing Conflicts in O-RAN: A Graph Neural Network Approach", *IEEE WCNC*, 2025. [arXiv:2412.14119](https://arxiv.org/abs/2412.14119) | texto |
| 35 | A. Wadud, N. Afraz e F. Golpayegani, "AI-Powered Conflict Management in Open RAN: Detection, Classification, and Mitigation", *Computer Networks*, v. 286, 112432, 2026. [arXiv:2602.19758](https://arxiv.org/abs/2602.19758) | extrato |
| 36 | H. Fang, X. Li, C. Guo, L. Liang e S. Jin, "AoI-Driven Queue Management and Power Control in V2V Networks: A GNN-Enhanced MARL Approach", arXiv, 2026. [arXiv:2601.19372](https://arxiv.org/abs/2601.19372) | extrato |
| 37 | P. Yan, Y. Chen, J. Lu, Q. Wang e H. Zeng, "Mobility Management for Delay-Critical Edge AI Offloading in 5G Open RAN", aceito no *IEEE INFOCOM*, 2027. [arXiv:2604.24501](https://arxiv.org/abs/2604.24501) | texto |
| 38 | O. Semiari, H. Nikopour e S. Talwar, "Graph Reinforcement Learning for QoS-Aware Load Balancing in Open Radio Access Networks", *IEEE ICC* (workshop DDINS), 2025. [arXiv:2504.19499](https://arxiv.org/abs/2504.19499) | texto |
| 39 | O. Orhan, V. N. Swamy, T. Tetzlaff, M. Nassar, H. Nikopour e S. Talwar, "Connection Management xAPP for O-RAN RIC: A Graph Neural Network and Reinforcement Learning Approach", *ICMLA*, 2021. [arXiv:2110.07525](https://arxiv.org/abs/2110.07525) | texto |
| 40 | Y. Shen, Y. Shi, J. Zhang e K. B. Letaief, "A Graph Neural Network Approach for Scalable Wireless Power Control", arXiv, 2019. [arXiv:1907.08487](https://arxiv.org/abs/1907.08487) | texto |
| 41 | Y. Shen, Y. Shi, J. Zhang e K. B. Letaief, "Graph Neural Networks for Scalable Radio Resource Management: Architecture Design and Theoretical Analysis", aceito no *IEEE Journal on Selected Areas in Communications*, 2020. [arXiv:2007.07632](https://arxiv.org/abs/2007.07632) | extrato |
| 42 | A. Lacava, M. Polese, R. Sivaraj, R. Soundrarajan, B. S. Bhati, T. Singh, T. Zugno, F. Cuomo e T. Melodia, "Programmable and Customized Intelligence for Traffic Steering in 5G Networks Using Open RAN Architectures", arXiv, 2022. [arXiv:2209.14171](https://arxiv.org/abs/2209.14171) | texto |
| 43 | A. Chiejina, B. Kim, K. Chowhdury e V. K. Shah, "System-level Analysis of Adversarial Attacks and Defenses on Intelligence in O-RAN based Cellular Networks", *ACM WiSec*, 2024. [arXiv:2402.06846](https://arxiv.org/abs/2402.06846) | texto |
| 44 | J. Groen, Z. Yang, D. Muruganandham, M. Belgiovine, L. Ying e K. Chowdhury, "From Classification to Optimization: Slicing and Resource Management with TRACTOR", arXiv, 2023. [arXiv:2312.07896](https://arxiv.org/abs/2312.07896) | texto |
| 45 | T. Chen e C. Guestrin, "XGBoost: A Scalable Tree Boosting System", *ACM KDD*, 2016. [doi:10.1145/2939672.2939785](https://doi.org/10.1145/2939672.2939785) | resumo |
| 46 | C. Kurtulan, O. Kalinagac, E. Ozdemir, B. Gorkemli, G. Karakus, S. Aktas e M. Basaran, "ML-driven network orchestrator for 6G O-RAN: Resolving multi-xApp conflicts in near-RT RIC", *ITU Journal on Future and Evolving Technologies*, v. 7, n. 2, p. 145–159, 2026. [PDF na ITU](https://www.itu.int/dms_pub/itu-s/opb/jnl/S-JNL-VOL7.ISSUE2-2026-A11-PDF-E.pdf) | texto |
| 47 | B. London, L. Lu, T. Sandler e T. Joachims, "Boosted Off-Policy Learning", *AISTATS*, 2023. [arXiv:2208.01148](https://arxiv.org/abs/2208.01148) | resumo |
| 48 | S. Khosravi, B. Demirel, L. Zhou, J. Rasines e P. Soldati, "Practical Policy Distillation for Reinforcement Learning in Radio Access Networks", *IEEE PIMRC*, 2025. [arXiv:2511.06563](https://arxiv.org/abs/2511.06563) | extrato |
| 49 | A. M. Nagib, H. Abou-Zeid e H. S. Hassanein, "Safe and Accelerated Deep Reinforcement Learning-based O-RAN Slicing: A Hybrid Transfer Learning Approach", aceito no *IEEE Journal on Selected Areas in Communications*, 2023. [arXiv:2309.07265](https://arxiv.org/abs/2309.07265) | extrato |
| 50 | H. Zhang, H. Zhou e M. Erol-Kantarci, "Federated Deep Reinforcement Learning for Resource Allocation in O-RAN Slicing", arXiv, 2022. [arXiv:2208.01736](https://arxiv.org/abs/2208.01736) | texto |
| 51 | X. Liang, A. Al-Tahmeesschi, S. Chetty, C. Cavdar, B. Canberk e H. Ahmadi, "Scalable machine learning-based approaches for energy saving in densely deployed Open RAN", arXiv, 2026. [arXiv:2604.00201](https://arxiv.org/abs/2604.00201) | resumo |
| 52 | M. Kouchaki, A. S. Abdalla e V. Marojevic, "Federated Neuroevolution O-RAN: Enhancing the Robustness of Deep Reinforcement Learning xApps", aceito na *IEEE Communications Magazine*, 2025. [arXiv:2506.12812](https://arxiv.org/abs/2506.12812) | resumo |
| 53 | H. Cha, J. Park, H. Kim, M. Bennis e S.-L. Kim, "Proxy Experience Replay: Federated Distillation for Distributed Reinforcement Learning", *IEEE Intelligent Systems*, 2020. [arXiv:2005.06105](https://arxiv.org/abs/2005.06105) | texto |

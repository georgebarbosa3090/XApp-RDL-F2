# 03 — Conflitos e cenários, vistos pela RDL-N2

A definição dos tipos de conflito e dos cenários é a da Fase 1, que roda as simulações: [docs/03 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/03_cenarios_e_conflitos.md). Este documento resume o que importa para a Fase 2:
- que conflitos existem;
- em que cenários aparecem;
- quais deles a RDL-N2 consegue decidir hoje.

## 1. Tipos de conflito (Fase 1)

| Tipo | O que é | Exemplo | Quem decide hoje |
| :-- | :-- | :-- | :-- |
| Direto | duas xApps pedem valores diferentes para o mesmo parâmetro do mesmo nó | teto de PRB de 75 % contra 30 % | RDL-N1 (TVS); na RDL-N2, o MAPPO quando é teto de PRB (família A) |
| Indireto | parâmetros diferentes do mesmo nó que afetam os mesmos KPIs | redução de potência junto com reserva de PRB | RDL-N1 (EEVS) |
| Entre células | ações em nós diferentes que interferem entre si | handover para uma célula que outra xApp desliga | RDL-N1 (EEVS e regras entre células) |
| Temporal | alternância de valores no mesmo alvo | ping-pong de handover | RDL-N1 (histerese de 1 s e proteção de ping-pong) |
| Ação insegura | valor fora dos limites físicos | 60 dBm, PRB de 150 % | Safety Guard da Fase 1, antes da arbitragem |
| Implícito | o KPM contradiz uma ação já confirmada | | governança da Fase 1 |

O roteador da Fase 2 manda à RDL-N2 os conflitos de alta complexidade (indiretos, entre células, recorrentes). A RDL-N2 decide pelo MAPPO só os que estão no escopo de uma política selecionada. Os outros voltam à RDL-N1 com o motivo registrado ([docs/01](01_arquitetura_e_modelagem.md) §3 e §6).

## 2. Cenários

Todos rodam no ns-3.48 com 5G-LENA, em malha fechada pela Fase 1. A exceção é o S8, que roda na bancada NORI com E2 real até o Near-RT RIC. As topologias estão nas figuras da Fase 1 (geradas da configuração dos cenários):
- [S0–S8](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/figures/02_cenarios_e_topologias/topologias_s0_s8_claro.png);
- [S9–S15, G1 e G2](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/figures/02_cenarios_e_topologias/topologias_fase2_s9_s15_g1_g2_claro.png).

| Id | Situação | Conflito principal |
| :-: | :-- | :-- |
| S0 | 2 gNBs, 30 UEs, sem conflito | controle |
| S1 | 1 gNB saturado | teto de PRB: xSlice contra Energy Saving (direto) |
| S2 | macro e small cell, fatias URLLC, eMBB e mMTC | teto de PRB contra handover (indireto) |
| S3 | 2 gNBs próximos | potência alta contra potência baixa na mesma célula |
| S4 | macro e small cell | handover para a small cell contra Energy Saving reduzindo a potência dela (entre células) |
| S5 | 2 gNBs, UEs no meio | ping-pong de handover entre Traffic Steering e Load Balancer |
| S6 | 4 gNBs | tempestade: cinco xApps disputando PRB e potência |
| S7 | 2 gNBs | xApp maliciosa (60 dBm, PRB de 150 %) contra propostas legítimas |
| S8 | bancada NORI, 1 gNB | teto de PRB direto, com E2 real |
| S9 | NTN, 2 feixes LEO | handover para um feixe contra o desligamento dele |
| S10 | gNB em UAV | handover para o UAV contra redução de potência para poupar bateria |
| S11 | rodovia, 3 gNBs | ping-pong de handover a 120 km/h |
| S12 | fábrica (IIoT), 1 gNB | teto de PRB direto |
| S13 | desastre rural, 3 gNBs | falha de uma gNB, evacuação por handover e desligamento da vizinha |
| S14 | ISAC como disputa de recursos, 1 gNB | teto de PRB do sensoriamento contra o do xSlice |
| S15 | NTN com xApp maliciosa | handover para célula inexistente e 90 dBm contra propostas legítimas |
| G1 | campus GreenRAN, 2 RUs | teto de PRB: câmeras contra EnergySaver |
| G2 | GreenRAN à noite, 2 RUs | as duas RUs pedem sleep contra handover entre elas |

Na malha fechada, as propostas vêm das xApps rodando, não de um catálogo. A única xApp original de terceiros é o Traffic Steering do O-RAN SC (`ric-app-ts`), com o AD e o QP originais. As demais são próprias do projeto ou derivadas (qSlice no papel do xSlice, EnergySaver-GreenRAN, Load Balancer, ISAC Radar, Beamformer, CCO, MRO, escalonador por UE). Detalhes na Fase 1 ([docs/12](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/12_xapps_originais_malha_fechada.md)).

## 3. O que chega à RDL-N2

Contagem das primeiras rodadas em malha fechada ([docs/17](17_ambiente_ampliado_rdl_n2.md) §1 e §8; xApps de antes das correções de 2026-11-21 e rodadas de 2026-11-22):

| Família | Conflito | Onde apareceu | MAPPO decide? |
| :-: | :-- | :-- | :-- |
| A | direto, teto de PRB | S6 | sim, com a política selecionada |
| B | indireto, recursos da célula | S1, S3, S6, S12 | não |
| C | indireto, handover × teto de PRB | S2, S5, S11, G1 | não |
| D | energia × mobilidade | S13, S15 | não |
| E | direto em potência (EnergySaver × CCO) | quase todo no S4 | não |
| M | margem A3 × handover (MRO × Traffic Steering) | rodadas de 2026-11-22 | não |
| P | ping-pong de handover | S5 | não passa pela RDL-N2 |

Consequência: com só a família A selecionada, a RDL-N2 recebe muitos conflitos e devolve quase todos à RDL-N1. Na primeira rodada do S5 com UEs em movimento, o braço N12 ficou idêntico ao B3, ação por ação ([docs/16](16_rdl_hierarquica_malha_fechada.md) §5). A campanha do pré-registro 11 da Fase 1 mede isso em S0–S15, G1 e G2.

## 4. Versão anterior deste documento

Até 2026-12-15 este documento trazia descrições de cenários que não correspondem aos implementados na Fase 1 (por exemplo, o S8 como coexistência ISAC em 28 GHz). Também dizia que o xSlice e o Energy Saving eram xApps de terceiros, e trazia ilustrações e números sem execução que os sustentasse. A versão antiga continua no histórico do git (`git show 57962542:docs/03_taxonomia_de_conflitos_e_cenarios.md`).

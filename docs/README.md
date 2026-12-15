# Documentação — Fase 2 (RDL-N2)

A documentação do núcleo (percepção, TVS/EEVS, Safety Guard, grafo de conhecimento, janela adaptativa, A1/SMO, E2, cenários e certificação) está na Fase 1: [XApp-RDL-F1/docs](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/main/docs). Aqui fica só o que é próprio da Fase 2.

| Documento | Conteúdo | Situação |
| :-- | :-- | :-- |
| [15_treino_mappo_calibrado.md](15_treino_mappo_calibrado.md) | ambiente calibrado, MAPPO com restrição, resultados contra B0–B3 | atual |
| [16_rdl_hierarquica_malha_fechada.md](16_rdl_hierarquica_malha_fechada.md) | RDL-N1 e RDL-N2 juntas na malha fechada da Fase 1: critério de roteamento, integração, escopo do MAPPO, primeira rodada (S5 com UEs em movimento) | atual |
| [17_ambiente_ampliado_rdl_n2.md](17_ambiente_ampliado_rdl_n2.md) | proposta: ambiente de treino e políticas da RDL-N2 para outras famílias de conflito (PRB × potência, handover × PRB, energia × mobilidade), calibração, seleção e decisões pendentes | proposta |
| [SANEAMENTO_20261110.md](SANEAMENTO_20261110.md) | remoção dos dados sintéticos e da cópia antiga do núcleo | atual |
| [compliance/CARDL_F2_COMPATIBILITY_PROFILE.md](compliance/CARDL_F2_COMPATIBILITY_PROFILE.md) | portões F2-G0 a F2-G12 | atual |
| [compliance/PHASE1_PHASE2_SYNC_CONTRACT.md](compliance/PHASE1_PHASE2_SYNC_CONTRACT.md) | contrato F1↔F2 | atual |
| [01_arquitetura_e_modelagem.md](01_arquitetura_e_modelagem.md) | formulação CMDP/MAPPO original | histórico; números sem evidência |
| [03_taxonomia_de_conflitos_e_cenarios.md](03_taxonomia_de_conflitos_e_cenarios.md) | taxonomia de conflitos, S0–S15 | conceitual |
| [06_roadmap_e_pesquisa_futura_6g.md](06_roadmap_e_pesquisa_futura_6g.md) | Fase 3, 6G | planejamento |
| [08_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md](08_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md) | revisão bibliográfica | atual |
| [14_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md](14_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md) | publicações 2026–2028 | depende de resultados que ainda não existem |
| [e2/](e2/version-matrix.md) | versões E2AP/E2SM | referência |

Figuras: as ilustrações de arquitetura e de cenários estão em [`figures/`](figures/) e [`assets/`](assets/), só as citadas nos documentos; as não citadas saíram da árvore em 2026-12-15 e seguem no histórico do git (`git checkout 03cac33 -- <caminho>`). Os gráficos de resultados sintéticos foram removidos em 2026-11-10.

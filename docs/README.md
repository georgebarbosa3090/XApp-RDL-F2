# Documentação — Fase 2 (RDL-N2)

A documentação do núcleo (percepção, TVS/EEVS, Safety Guard, grafo de conhecimento, janela adaptativa, A1/SMO, E2, cenários e certificação) está na Fase 1: [XApp-RDL-F1/docs](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/main/docs). Aqui fica só o que é próprio da Fase 2.

**Por onde começar:** [01](01_arquitetura_e_modelagem.md) (o que a RDL-N2 é e como está formulada), [15](15_treino_mappo_calibrado.md) (o modelo em uso e como foi escolhido) e [16](16_rdl_hierarquica_malha_fechada.md) (como os dois níveis rodam juntos).

| Documento | Conteúdo | Situação |
| :-- | :-- | :-- |
| [01_arquitetura_e_modelagem.md](01_arquitetura_e_modelagem.md) | onde a RDL-N2 entra, módulos, roteamento, CMDP da família A, MAPPO, famílias de conflito | atual |
| [03_taxonomia_de_conflitos_e_cenarios.md](03_taxonomia_de_conflitos_e_cenarios.md) | tipos de conflito e cenários S0–S15, G1 e G2 (da Fase 1), e o que chega à RDL-N2 | atual |
| [15_treino_mappo_calibrado.md](15_treino_mappo_calibrado.md) | treino, seleção e avaliação do MAPPO no ambiente calibrado | atual |
| [16_rdl_hierarquica_malha_fechada.md](16_rdl_hierarquica_malha_fechada.md) | RDL-N1 e RDL-N2 juntas na malha fechada da Fase 1: roteamento, integração, primeira rodada (S5 com UEs em movimento) | atual |
| [17_ambiente_ampliado_rdl_n2.md](17_ambiente_ampliado_rdl_n2.md) | ambientes e políticas para outras famílias de conflito (PRB × potência, handover × PRB, energia × mobilidade) | proposta, com a base implementada |
| [06_roadmap_e_pesquisa_futura_6g.md](06_roadmap_e_pesquisa_futura_6g.md) | situação das fases, próximos passos e ideias para uma Fase 3 | planejamento |
| [14_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md](14_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md) | plano de artigos 2026–2028 | depende da campanha em execução |
| [08_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md](08_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md) | revisão bibliográfica (setembro de 2026) | referência |
| [SANEAMENTO_20261110.md](SANEAMENTO_20261110.md) | remoção dos dados sintéticos e da cópia antiga do núcleo | registro histórico |
| [compliance/CARDL_F2_COMPATIBILITY_PROFILE.md](compliance/CARDL_F2_COMPATIBILITY_PROFILE.md) | portões F2-G0 a F2-G12 | atual |
| [compliance/PHASE1_PHASE2_SYNC_CONTRACT.md](compliance/PHASE1_PHASE2_SYNC_CONTRACT.md) | contrato F1↔F2 | atual |
| [e2/](e2/version-matrix.md) | versões E2AP/E2SM | referência |

Os números 02, 04, 05, 07 e 09–13 não existem mais: eram documentos com resultados sem execução que os sustentasse, removidos em 2026-11-10 ([SANEAMENTO_20261110.md](SANEAMENTO_20261110.md)).

Figuras: as topologias dos cenários estão na Fase 1, geradas da configuração. As ilustrações antigas de arquitetura e de cenários desta pasta não correspondem ao que foi implementado e deixaram de ser citadas em 2026-12-15. Os gráficos de resultados sintéticos foram removidos em 2026-11-10.

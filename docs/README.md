# Documentação — Fase 2 (RDL-N2)

A documentação do núcleo (percepção, TVS/EEVS, Safety Guard, grafo de conhecimento, janela adaptativa, A1/SMO, E2, cenários e certificação) está na Fase 1: [XApp-RDL-F1/docs](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/main/docs). Aqui fica só o que é próprio da Fase 2.

**O que não está aqui:** o que já está documentado na Fase 1 (tipos de conflito, cenários, E2, contrato F1↔F2, conformidade O-RAN) fica só lá.

**Por onde começar:** [01](01_arquitetura_e_modelagem.md) (o que a RDL-N2 é, como está formulada e que conflitos decide), [05](05_treino_mappo_calibrado.md) (o modelo em uso e como foi escolhido) e [06](06_rdl_hierarquica_malha_fechada.md) (como os dois níveis rodam juntos).

| Documento | Conteúdo | Situação |
| :-- | :-- | :-- |
| [01_arquitetura_e_modelagem.md](01_arquitetura_e_modelagem.md) | onde a RDL-N2 entra, módulos, roteamento, CMDP da família A, MAPPO, famílias de conflito | atual |
| [02_roadmap_e_pesquisa_futura_6g.md](02_roadmap_e_pesquisa_futura_6g.md) | situação das fases, próximos passos e ideias para uma Fase 3 | planejamento |
| [03_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md](03_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md) | revisão bibliográfica (setembro de 2026) | referência |
| [04_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md](04_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md) | plano de artigos 2026–2028 | depende da campanha em execução |
| [05_treino_mappo_calibrado.md](05_treino_mappo_calibrado.md) | treino, seleção e avaliação do MAPPO no ambiente calibrado | atual |
| [06_rdl_hierarquica_malha_fechada.md](06_rdl_hierarquica_malha_fechada.md) | RDL-N1 e RDL-N2 juntas na malha fechada da Fase 1: roteamento, integração, primeira rodada (S5 com UEs em movimento) | atual |
| [07_ambiente_ampliado_rdl_n2.md](07_ambiente_ampliado_rdl_n2.md) | ambientes e políticas para outras famílias de conflito (PRB × potência, handover × PRB, energia × mobilidade) | proposta, com a base implementada |
| [SANEAMENTO_20261110.md](SANEAMENTO_20261110.md) | remoção dos dados sintéticos e da cópia antiga do núcleo | registro histórico |
| [compliance/CARDL_F2_COMPATIBILITY_PROFILE.md](compliance/CARDL_F2_COMPATIBILITY_PROFILE.md) | relação com a Fase 1, como a Fase 2 cumpre o contrato F1↔F2, portões F2-G0 a F2-G12 | atual |

**Numeração.** Em 2026-12-15 os documentos foram renumerados em sequência, na mesma ordem: 06 → 02, 08 → 03, 14 → 04, 15 → 05, 16 → 06 e 17 → 07 (o 01 ficou). Os buracos vinham de remoções: em 2026-11-10 saíram documentos com resultados sem execução que os sustentasse ([SANEAMENTO_20261110.md](SANEAMENTO_20261110.md)); em 2026-12-15 saíram o antigo 03 (conflitos e cenários), a pasta `e2/` e a cópia do contrato F1↔F2, por repetirem a Fase 1 (a parte própria do antigo 03, o que chega à RDL-N2, está no 01 §6). Citações a números antigos em relatórios e commits anteriores a 2026-12-15 seguem essa correspondência.

Figuras: as topologias dos cenários estão na Fase 1, geradas da configuração. As ilustrações antigas de arquitetura e de cenários (`docs/figures/`) foram removidas em 2026-12-15, porque não correspondiam ao que foi implementado; continuam no histórico do git. Os gráficos de resultados sintéticos foram removidos em 2026-11-10.

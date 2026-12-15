# 06 — Roteiro: onde estão as fases e o que vem depois

## 1. Situação de cada fase (2026-12-15)

| Fase | Conteúdo | Situação |
| :-- | :-- | :-- |
| 1 — RDL-N1 | regras e políticas: percepção (inclusive entre células), TVS/EEVS, Safety Guard, grafo de conhecimento, A1, E2 real com NORI | implementada; G5 (S8, E2 real, 30 pares) certificado na Release I; campanha em malha fechada S0–S15, G1 e G2 (pré-registro 11) em execução |
| 2 — RDL-N2 | política aprendida com restrição (MAPPO) sobre a RDL-N1, com reserva para ela | MAPPO da família A treinado e selecionado no ambiente calibrado ([docs/15](15_treino_mappo_calibrado.md)); integrado à malha fechada (braços N12 e N12G); outras famílias em proposta ([docs/17](17_ambiente_ampliado_rdl_n2.md)) |
| 3 | extensões da seção 2 | não iniciada |

As afirmações C1–C6 seguem `NOT_VERIFIED` até a análise da campanha.

## 2. Próximos passos da Fase 2

1. **Analisar a campanha do pré-registro 11:** N12 e N12G contra B3, para medir quantos conflitos sobem à RDL-N2, quantos o MAPPO decide e o efeito na RAN.
2. **Políticas para outras famílias** (docs/17): família C (handover × teto de PRB) primeiro, com dados de exploração (braço N12X) para ter o contrafactual que falta.
3. **Levar à RDL-N1 os campos de que as políticas precisam:** carga da célula, RSRP, SINR e satisfação do UE. Hoje esses campos não chegam ao raciocínio pelo `KPMReport`.
4. **RDL-N2 no S8 (bancada NORI):** a decisão lá roda na xApp `kpm-probe`. Levar o N12 até ela exige o pacote da Fase 2, o checkpoint no ConfigMap e o PyTorch no pod.

## 3. Ideias para uma Fase 3

São direções de pesquisa, sem trabalho iniciado no projeto:

- **Políticas por intenção:** traduzir metas do operador em restrições do CMDP, entregues por A1.
- **Aprendizado federado entre vários Near-RT RICs:** compartilhar modelos sem compartilhar dados de usuários.
- **Redes integradas espaço-ar-terra:** os cenários S9 (NTN), S10 (UAV) e S13 (desastre) já existem na Fase 1 como ponto de partida, mas com os limites de modelagem declarados lá: célula desligada emulada com potência mínima e bateria do UAV representada só pela proposta de economia.
- **Bancada física GreenRAN/UFPA:** levar a cadeia E2 da bancada NORI para rádio real (srsRAN e SDR). Os perfis de bancada estão em `docs/compliance/` da Fase 1. Não há cronograma de hardware aprovado.

## 4. Versão anterior deste documento

A versão anterior marcava a Fase 2 como "concluída" e a Fase 1 com "zero violação de SLA", sem execução que sustentasse isso. Trazia também um cronograma de hardware (USRP, analisador de potência) sem registro de aprovação nem de execução. A versão antiga continua no histórico do git (`git show 57962542:docs/06_roadmap_e_pesquisa_futura_6g.md`).

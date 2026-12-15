# 04 — Plano de publicações (2026–2028)

Plano de artigos do projeto. Nenhum resultado citado aqui está pronto para publicação: as afirmações C1–C6 seguem `NOT_VERIFIED` ([`specs/claims.yaml`](../specs/claims.yaml)), e os números de cada artigo virão das campanhas pré-registradas da Fase 1 (pré-registro 11, em execução). O mapa de artigos para o SBRC 2027 foi conferido na Fase 1: [docs/07, Parte A](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/main/docs/07_certificacao_e_achados.md). Ali estão a data, os prazos e as correções de atribuição de trabalhos relacionados.

## 1. Artigos

| # | Tema | Veículo pretendido | Depende de | Situação |
| :-: | :-- | :-- | :-- | :-- |
| 1 | RDL-N1: detecção e arbitragem de conflitos entre xApps com Safety Guard, em malha fechada com E2 real | SBRC 2027 (trilha principal); depois, versão ampliada em periódico (IEEE TNSM) | campanha S0–S15 do pré-registro 11 (B0 × B3); S8 no NORI (G5, já certificado na Release I) | campanha em execução |
| 2 | RDL multinível: RDL-N1 com a RDL-N2 (MAPPO com restrição) para conflitos de alta complexidade | periódico (IEEE TCCN ou equivalente) | braços N12 e N12G do pré-registro 11; políticas para outras famílias de conflito (docs/07) | MAPPO treinado só para a família A; outras famílias em proposta |
| 3 | Governança em várias escalas de tempo: rApp (Non-RT RIC, A1) sobre xApps (Near-RT RIC) | revista (IEEE Network ou equivalente) | rApps de governança e GreenRAN da Fase 1 com A1 real | ideia |
| 4 | Bancada reprodutível: ns-3 + 5G-LENA + NORI + Near-RT RIC do O-RAN SC, com auditoria de proveniência | periódico (Computer Networks ou equivalente) | campanhas com hashes e certificados (Fase 1) | material existe; texto não iniciado |
| 5 | Revisão sistemática sobre conflitos entre xApps | IEEE COMST ou equivalente | [docs/03](03_estado_da_arte_governanca_conflitos_xapp_rdl_2020_2026.md) | levantamento inicial feito |

Fronteira entre os artigos 1 e 2: o artigo 1 avalia só a RDL-N1, e o artigo 2 avalia o ganho do nível aprendido sobre ela. As latências de decisão de cada um saem das execuções da campanha, medidas no mesmo laço.

## 2. Regras para os textos

- **Só números com fonte.** Cada número precisa vir de uma execução versionada, com manifesto e hashes (`experiments/runs/` da Fase 1), ou de um treino com manifesto (`experiments/training*/` desta fase).
- **Ambiente calibrado não é RAN.** O ganho do MAPPO no ambiente calibrado (docs/05) pode motivar o artigo 2, mas não substitui a malha fechada.
- **Conformidade, não certificação.** "Implementado conforme E2SM-RC e E2SM-KPM do O-RAN WG3", nunca "homologado" ou "certificado pela O-RAN Alliance".
- **Origem das xApps.** Na malha fechada, só o Traffic Steering (com AD e QP) é xApp original de terceiros; as outras são próprias ou derivadas, e o texto precisa dizer isso.
- **Validade.** Cada artigo traz uma seção de ameaças à validade: interna (sementes, aquecimento), externa (modelos de canal do 5G-LENA, uma única gNB no NORI), de construto (definição das métricas de conflito) e de reprodutibilidade (código, sementes, manifestos).

## 3. Versão anterior deste documento

A versão de 2026-09-28 trazia números sem execução que os sustentasse, incluindo:
- latência de arbitragem de 0,052–0,262 ms e de 0,118 ms;
- latência fim a fim de 32,38 ms;
- efeito causal de 100 %;
- 30 sementes 1001–1030;
- um PCAP em `experiments/results/` que não existe.

Trazia também prazos de submissão que já passaram e um sexto artigo (uma *letter* sobre envelopes de segurança em dApps) sem trabalho correspondente no projeto. A versão antiga continua no histórico do git (`git show 57962542:docs/04_plano_editorial_estrategico_matriz_publicacoes_2026_2028.md`).

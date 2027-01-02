# 07 — Ambiente de treino ampliado da RDL-N2: outras famílias de conflito

**Situação (2026-12-15):** proposta de 2026-11-21 com a base implementada (§7: registro de famílias, ambiente da família C, calibração e extrator do dataset). Um treino preliminar de 2026-11-22 (§8) produziu políticas constantes para as famílias D e E, que não entraram em nenhuma campanha; os checkpoints não estão no repositório. A campanha em malha fechada em execução usa só a política da família A (docs/05). Responde à decisão do autor "integrar já, retreinar depois" (docs/06, §3): hoje o MAPPO só decide disputas diretas de teto de PRB no mesmo gNB, e a RDL-N2 devolve todo o resto à RDL-N1. Este documento especifica o ambiente e o treino para que ela passe a decidir outros tipos de conflito. Nada aqui muda a Fase 1.

## 1. O que aparece de fato nos cenários da Fase 1

**Correção (2026-11-21, depois do "Comparativo xApps originais e próprias"):**
- **Uma só xApp original.** Onde este documento fala em "xApps originais", leia no singular. Na malha fechada roda uma única xApp original de terceiros, o Traffic Steering do O-RAN SC (`ric-app-ts`, commit `beb44e0`), com a lógica de decisão sem alteração, adaptador E2 e AD e QP emulados. As demais são próprias ou derivadas.
- **Famílias sem a original.** As famílias com participação da original são as que têm handover (C, D e P). As famílias A e B só têm xApps próprias, e o texto dos artigos precisa dizer isso.
- **Dados antigos.** As rodadas contadas abaixo usam as xApps de antes das correções da Fase 1 (docs/08 da Fase 1, §10.16):
  - o xSlice derivado oscilava e parava de propor depois de uma recusa (hoje é a qSlice; até 2026-11-22, URLLC Slice Guard);
  - a EnergySaver subia a potência de 4 para 30 dBm ao "reduzir";
  - o Beamformer era inerte.
  
  A calibração do ambiente (§5) e as contagens serão refeitas com as campanhas novas.

Contagem das resoluções registradas em `raw/closed_loop_log.jsonl` das execuções em malha fechada com as xApps da malha fechada e B3 (RDL-N1). S0–S7: rodadas `cl_s0s7` (semente 16905), `cl_s1245` (16907), `cl_p1x85`, `cl_p1uex85` e `cl_p3v5` (S5, 16907) e a parte já concluída da `cl_n12` (S0–S3, 16908). S9–S15 e G1–G2: piloto `cl_piloto` (16901).

| Família | Tipo | Parâmetros | Cenários | Resoluções | Decisão da RDL-N1 |
| :-- | :-- | :-- | :-- | :-: | :-- |
| A | direto, mesmo gNB | teto de PRB × teto de PRB | S6 | 3 | TVS escolhe uma |
| B | indireto, mesmo gNB | teto de PRB × potência | S1, S3, S6, S12 | 22 | EEVS mantém as duas |
| C | indireto, mesmo gNB | handover × teto de PRB | S2, S5, S11, G1 | 23 | EEVS mantém as duas |
| D | indireto ou entre células | estado de célula ou potência × handover; estado de célula × potência | S13, S15 | 16, dos quais 11 com a Rogue ou o `fault_injector`; 5 entre xApps legítimas | EEVS mantém todas em 12; descarta uma em 4 (3 entre células) |
| P | entre células | handover × handover em sentidos opostos (ping-pong) | S5 | 67 | proteção da ação recente (`PINGPONG_GUARD`) |

Descrição: cada linha agrupa as resoluções pelo tipo de conflito e pelos parâmetros das ações envolvidas. Em S0, S4 e S7 nenhuma resolução foi registrada. A família P é decidida pela `RDLxApp` antes do raciocínio e não passa pela RDL-N2. Desde 2026-11-21, conflitos com a Rogue (teste de segurança) ou com o `fault_injector` (evento agendado do cenário) não pertencem a nenhuma família: `cardl/families.py` os deixa fora (`TEST_XAPPS`), a RDL-N2 os devolve à RDL-N1 com o motivo registrado, e o extrator marca essas resoluções (`test_xapp`). Na família D do piloto 16901, 11 das 16 resoluções eram desse tipo (contagem por script com `classify_params` sobre as 9 execuções B3 do piloto). A `cl_n12` foi abortada em 2026-11-21. As contagens serão refeitas com as campanhas novas, de 5 sementes, só no modo multinível.

**Consequência para o desenho.** Nas famílias B, C e D, o EEVS manteve as duas ações em 57 de 58 conflitos indiretos. Copiar a RDL-N1 não acrescenta nada; a decisão que uma política aprendida pode melhorar é outra: **segurar uma das ações** (ou as duas) quando a combinação piora a rede, por exemplo baixar a potência no mesmo momento em que um handover traz UEs para a célula. A família A é a única em que a escolha é "qual vence".

Também fica registrado o caso da P3 do S5 (docs/08 da Fase 1, §10.15): o vaivém de um UE pedido pela mesma xApp não é conflito entre xApps; quem o conteve foi o limite de frequência do Safety Guard. Esse caso está fora do escopo de qualquer política de conflito.

## 2. Desenho proposto

Uma política por família, com o mesmo MAPPO com restrição do docs/05 (ator compartilhado, crítico centralizado com saídas de recompensa e de custo, multiplicador de Lagrange). Políticas separadas mantêm cada observação pequena, permitem selecionar e desligar cada uma pelo seu critério, e não perdem a política da família A, que já está selecionada.

| Item | Família B (PRB × potência) | Família C (handover × PRB) | Família D (energia × mobilidade) |
| :-- | :-- | :-- | :-- |
| Agentes | um por gNB em conflito | um por gNB em conflito | um por célula envolvida |
| Ações (2 candidatas) | manter as duas, só o teto, só a potência, nenhuma (4) | manter as duas, só o handover, só o teto, nenhuma (4) | idem, sobre as ações de estado, potência e handover (4; 8 com 3 candidatas) |
| Máscara | Safety Guard da Fase 1 (`check_bounds` e limite de frequência) sobre cada ação | idem | idem |
| Observação da célula | teto de PRB, uso de PRB, potência, UEs, vazão, atraso | idem | idem, mais estado (dormindo ou não) |
| Observação das candidatas | parâmetro, valor, prioridade, xApp de energia ou não | idem, mais UE, célula de destino, RSRP nas duas células, SINR | idem |
| Recompensa | satisfação ponderada das fatias + economia de energia − mudanças | satisfação dos UEs (vazão sobre oferta) − handovers − voltas em até 5 s | economia de energia + satisfação − mudanças |
| Custo do CMDP | fatia crítica abaixo de 95 % da demanda | perda de conexão em até 3 s depois de um handover | UE sem conexão (cobertura) |

Descrição: "manter as duas" reproduz a decisão do EEVS e é o ponto de partida; a política só ganha se aprender quando segurar uma ação. As observações usam só campos que o KPM da malha fechada já entrega (por célula: potência, estado, teto, uso de PRB, UEs, vazão, atraso; por UE: célula, conexão, vazão, atraso, SINR e RSRP em cada célula), para que a mesma política rode no ns-3 sem mudar a Fase 1.

**Roteamento.** O critério do docs/06 não muda (C(c, s) ≥ 1,8 ou recorrência no grafo). Muda só a checagem de escopo (`CARDLReasoning._marl_ineligible`): em vez de aceitar apenas conflito direto de teto de PRB, ela consulta um registro de famílias, cada uma com o seu checkpoint e sha256 em `experiments/training/selection.json`. Família sem política selecionada continua indo à RDL-N1, com o motivo no log. A A1 20002 ganha a lista de famílias ligadas.

## 3. Calibração

Cada família precisa de um modelo de resposta da RAN, como a curva teto de PRB → vazão do docs/05 (medida no NORI). As fontes possíveis:

| Família | Resposta a calibrar | Fonte |
| :-- | :-- | :-- |
| B | vazão da célula em função do teto e da potência; uso de PRB | KPM antes e depois das ações em S1, S3, S6 e S12 (ns-3); a curva de PRB do NORI continua valendo para o teto |
| C | vazão, SINR e conexão do UE depois do handover, em função da diferença de RSRP e da carga das duas células | KPM por UE nas janelas seguintes a cada handover em S2, S5, S11 e G1 (ns-3) |
| D | cobertura e vazão com célula dormindo ou com potência reduzida | S13 e S15 (ns-3) |
| todas | energia consumida | modelo já decidido na Fase 1 (docs/10 da Fase 1, Parte A): 3GPP TR 38.864 V18.1.0 como principal e EARTH (Auer et al., 2011) como robustez, aplicados à ocupação medida no ns-3 (`scripts/certification/energy_model.py`, parâmetros conferidos por sha256). Conclusão sobre energia só vale se o sinal for o mesmo nos dois modelos (H13.3 da Fase 1) |

Descrição: a calibração ajusta distribuições e curvas a partir das janelas registradas, e o ambiente sorteia a partir delas; não reproduz execuções.

**Volume.** Os conflitos reais são poucos (dezenas por família), mas a calibração usa todas as janelas com KPM antes e depois de cada ação aplicada, não só as que tiveram conflito. Mesmo assim, as curvas terão incerteza larga; isso entra nos limites de cada treino.

**Separação.** Calibrar com as rodadas das sementes 16901, 16905 e 16907 e reservar a `cl_n12` (16908) para validar o ambiente, comparando a resposta prevista com a medida.

## 4. Treino, seleção e avaliação

1. **Ambiente** por família em `cardl/marl/` (o atual vira a família A sem mudança), com testes de unidade da dinâmica e da máscara.
2. **Treino** com `set_determinism`, 3 sementes por família, proveniência como no docs/05 (commits das duas fases, sha256 das curvas e dos checkpoints).
3. **Seleção** pelo critério já fixado (`cardl/marl/select.py`): sementes de validação disjuntas, violação do custo até o limite do CMDP, maior recompensa entre as elegíveis; sem elegível, a família fica na RDL-N1.
4. **Avaliação no ambiente** contra B0–B3, com o B3 sendo o raciocínio real da Fase 1 (EEVS), como no docs/05.
5. **Malha fechada:** N12 com as famílias selecionadas contra B3 em S0–S7 e S9–S15, nova semente, em pré-registro.

## 5. Decisões do autor

- **Modelo de energia** (famílias B e D): resolvido pela Fase 1 (TR 38.864 e EARTH, docs/10 da Fase 1, Parte A). Falta só integrar o ramo `modelo-energia-c17` da Fase 1 ao `malha-fechada`, para que as execuções em malha fechada gravem a ocupação usada pelo modelo; uma verificação anterior com `git merge-tree` não achou conflito, mas foi feita antes do commit `39bee5cc` e precisa ser refeita.
- **Ordem das famílias.** Recomendação: B primeiro (física por célula, a parte de PRB já tem curva medida no NORI), depois C (o conflito do S5) e por último D (só aparece em S13 e S15).
- **Ping-pong (família P):** continuar só com a regra da RDL-N1, como proposto aqui, ou também levá-lo à RDL-N2.

## 6. Limites

- A calibração da família C usa a perda de conexão em até 3 s depois do handover como efeito do handover; parte dessas perdas pode vir do cenário (UEs de borda que perdem a conexão de qualquer forma). Sem execuções com o handover segurado, não há contrafactual.
- O raciocínio da Fase 1 não recebe hoje, pelo `KPMReport`, a carga das células, o RSRP, o SINR e a satisfação do UE; na malha fechada, a observação da família C fica com esses campos no valor neutro (`observe_from_reasoning`). Levar esses campos até o raciocínio é pré-requisito para usar a política no N12.

- Os ambientes serão substitutos calibrados (`publication_eligible: false`), como o do docs/05. Ganho no ambiente não é evidência de RAN; a evidência vem da malha fechada e da bancada NORI.
- Na bancada NORI só o teto de PRB do gNB 0 é atuável (S8). As famílias B, C e D só podem ser validadas no ns-3, até que a bancada atue potência, handover e estado de célula.
- As afirmações C1–C6 continuam `NOT_VERIFIED`.

## 7. Implementação inicial (2026-11-21)

| Peça | Arquivo | O que faz |
| :-- | :-- | :-- |
| Famílias | `cardl/families.py` | classifica o conflito (A, B, C, D, P) pelo tipo e pelos parâmetros; registro de políticas por família (`FamilyRegistry`), com o campo opcional `families` da A1 20002 |
| Motor | `cardl/engine.py` | a checagem de escopo consulta o registro; família com política decide que ações manter, com máscara e ordem canônica; segurar todas volta à RDL-N1 (a Fase 1 trata resolução vazia como rejeição do Safety Guard); família sem política: reserva e motivo de antes |
| Roteador | `cardl/hierarchy.py` | a família do conflito entra no rastro de cada resolução |
| MAPPO | `cardl/marl/mappo.py` | dimensões por ambiente (`Dims`); o checkpoint grava as dimensões. O checkpoint selecionado (semente 101) dá as mesmas probabilidades antes e depois da mudança, byte a byte |
| Ambiente da família C | `cardl/marl/env_handover_prb.py` | ações manter as duas, segurar o handover, segurar o teto, segurar as duas; o teto já em vigor (incumbente) não pode ser segurado; custo do CMDP: perda de conexão do UE |
| Calibração | `fit_response`, `contexts_from_transitions` | perda de conexão logística na diferença de RSRP destino − origem; satisfação do UE depois do handover por faixa de carga do destino; contextos dos conflitos reais da família C |
| Dataset offline | `experiments/closed_loop/extrair_transicoes.py` | transições por janela (KPM, propostas, decisão, resoluções com família, ações, KPM seguinte), eventos de handover e manifesto com sha256 das entradas e saídas |
| Efeito de manter | `experiments/closed_loop/efeito_manter_acoes.py` | variação da vazão da célula depois dos conflitos indiretos e das ações isoladas |
| Testes | `tests/test_families.py` | classificação, registro, motor com política de teste, máscara do incumbente, ambiente, recuperação dos parâmetros da logística, ida e volta do checkpoint com outras dimensões, extrator |

**Primeiras medidas** (execuções em malha fechada da Fase 1 com semente 16901, 16905, 16907 e S0–S3 da 16908; 65 execuções com `SUCCESS`; 609 janelas com propostas, 187 handovers aplicados com UE):

- **Fora do escopo hoje:** nas execuções N12 já feitas (S5 da P3 e S0–S3 da `cl_n12`), 17 conflitos subiram à RDL-N2 e os 17 voltaram à RDL-N1 como indiretos fora do escopo do MAPPO.
- **Família C real:** 19 contextos distintos; em 18 o teto de PRB já estava em vigor quando o handover chegou. Na prática, a decisão da família C é segurar ou não o handover.
- **Perda de conexão depois do handover:** 44 de 187 em até 3 s. Ajuste logístico: probabilidade de 0,60 com o destino 5 dB mais fraco, 0,28 com RSRP igual e 0,03 com o destino 10 dB mais forte.
- **Políticas fixas no ambiente calibrado** (20 sementes, 9001–9020):

  <table>
  <thead>
  <tr><th rowspan="2">Política fixa</th><th colspan="2">Recompensa por episódio (maior é melhor)</th><th rowspan="2">Janelas com perda</th><th rowspan="2">Dentro do limite de 5 %?</th></tr>
  <tr><th>média</th><th>desvio-padrão entre os 20 episódios</th></tr>
  </thead>
  <tbody>
  <tr><td>manter as duas ações</td><td align="right">48,56</td><td align="right">1,54</td><td align="right">15,2 %</td><td align="center">não</td></tr>
  <tr><td>segurar sempre o handover</td><td align="right">35,47</td><td align="right">0,40</td><td align="right">0,0 %</td><td align="center">sim</td></tr>
  </tbody>
  </table>

  Há um compromisso a aprender: segurar o handover só nos contextos de risco.

Descrição: as medidas vêm de `extrair_transicoes.py`, `fit_response` e das políticas fixas `REFERENCE_POLICIES` no ambiente da família C; nenhuma política foi treinada. O ambiente é substituto calibrado e não é evidência de RAN.

**Próximos passos:** treinar a família C com o MAPPO com restrição (dimensões da família C) e selecionar pelo critério do docs/05; levar carga, RSRP, SINR e satisfação do UE até o raciocínio da Fase 1; validar o ambiente com a campanha `cl_n12` completa; depois, intervenções com o handover segurado em malha fechada, para ter contrafactual.

## 8. Todas as famílias de alta complexidade no MAPPO e rodada de exploração (2026-11-22)

**Pedido do autor.** Rodar S0–S8 em malha fechada com 30 sementes e os braços N12, B3 e B0, com o MAPPO resolvendo os conflitos de alta complexidade (indiretos, entre células, temporais ou recorrentes, e diretos complexos) e a RDL-N1 os de baixa complexidade, onde o custo é menor. O roteador do docs/06 já separa os dois níveis (C(c, s) ≥ 1,8 ou recorrência no grafo); faltava o MAPPO cobrir os conflitos que de fato sobem.

**Diagnóstico** (20 execuções N12 depois das correções de 2026-11-21 da Fase 1: aquecimento `aq_adqp`, validações e as primeiras do `cl_s9s15`):

| Conflitos que subiram à RDL-N2 | Decididos pelo MAPPO | Motivo da reserva |
| :-- | :-- | :-- |
| 274 diretos de `TX_POWER` (EnergySaver × CCO, quase todos no S4) | 0 | parâmetro fora do escopo |
| 143 entre células `HANDOVER` + `TX_POWER` | 0 | tipo fora do escopo |
| 120 indiretos (50 de `A3_OFFSET` × `HANDOVER`, MRO × TS; 48 de `HANDOVER` × `TX_POWER`; 19 de `HANDOVER` × `PRB_QUOTA`) | 0 | tipo fora do escopo |

Descrição: contagem dos traços de roteamento (`level`, `fallback_reason`) nos logs das execuções N12; o escopo do MAPPO era só o conflito direto de `PRB_QUOTA` (`cardl/engine.py`).

**Famílias** (`cardl/families.py`): **E** (direto em potência, peso do escalonador, margem A3 ou estado de célula) e **M** (margem A3 × handover) entram; **B** passa a cobrir pares de recursos da célula (teto de PRB, potência, peso do escalonador). Conflitos implícitos têm uma ação só e continuam com a governança da Fase 1.

**Ambiente empírico** (`cardl/marl/env_familias.py`): contextos dos conflitos reais de cada família; ações manter as duas, segurar a primeira, segurar a segunda (no direto, só escolher uma); efeito de cada ação aplicada sozinha na sua célula, do KPM da decisão até 1 s depois, sorteado entre os efeitos medidos nos contextos mais parecidos (carga, UEs, potência, satisfação, tamanho da mudança); handover pela perda de conexão logística da família C. Recompensa: satisfação + economia de energia − atraso − controles aplicados; custo do CMDP: perda de conexão ou queda de satisfação da célula acima de 0,15.

**Treino e seleção** (`cardl/marl/train_familias.py`): validação nas sementes 8001–8010 com contextos de execuções separadas do treino; elegível se o custo não passar do maior entre 0,05 e o da RDL-N1 e a recompensa superar a da RDL-N1. O motor carrega a seleção com o sha256 de cada checkpoint (`load_family_policies`) e observa o KPM da janela (`observe_kpm`); o orquestrador da Fase 1 passa a entregar esse KPM (até aqui o raciocínio da malha fechada não recebia KPM).

**Treino preliminar** (dados de 23 execuções pós-21/11; 10 sementes por família, 800 episódios):

Recompensa: maior é melhor. Custo: o custo do CMDP (perda de conexão ou queda de satisfação acima de 0,15); menor é melhor. Uma política só é selecionada se superar a recompensa da RDL-N1 sem passar do limite de custo (critério no parágrafo anterior).

<table>
<thead>
<tr><th rowspan="2">Família</th><th rowspan="2">Contextos</th><th colspan="2">RDL-N1 (referência)</th><th colspan="2">Política aprendida</th><th rowspan="2">Selecionada?</th><th rowspan="2">O que a política aprendida faz</th></tr>
<tr><th>recompensa</th><th>custo</th><th>recompensa</th><th>custo</th></tr>
</thead>
<tbody>
<tr><td>E</td><td align="right">274</td><td align="right">−10,09</td><td align="right">0,000</td><td align="right"><b>8,13</b></td><td align="right">0,000</td><td><b>sim</b></td><td>sempre manter a EnergySaver (segura o aumento de potência da CCO)</td></tr>
<tr><td>D</td><td align="right">48</td><td align="right">−4,14</td><td align="right">0,044</td><td align="right"><b>6,38</b></td><td align="right">0,033</td><td><b>sim</b></td><td>sempre segurar a potência e manter o handover</td></tr>
<tr><td>M</td><td align="right">47</td><td align="right">−0,79</td><td align="right">0,236</td><td align="right">−1,19</td><td align="right">0,000</td><td>não: recompensa menor que a da RDL-N1</td><td>sempre segurar o handover</td></tr>
<tr><td>B</td><td align="right">3</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td>não treinada (menos de 20 contextos)</td><td>—</td></tr>
</tbody>
</table>

Descrição: métricas de validação de `selection.json`; as 10 sementes de cada família deram a mesma política gulosa.

**Leitura.** As políticas viraram regras fixas: os dados só mostram o efeito da escolha que a RDL-N1 sempre faz (no S4, a CCO sempre vence), e a redução de potência tem uma medida só. Rodar a campanha com elas testaria uma regra, não uma decisão por contexto. O treinador passou a marcar política constante (`constant_policy`) e a mirar, no multiplicador de Lagrange, o mesmo limite de custo da seleção.

**Decisão do autor (rodada de exploração).** Antes das 30 sementes: S0–S7 com 5 sementes no braço **N12X** (igual ao N12, mas a RDL-N2 sorteia, nas famílias B, C, D, E e M, uma ação admissível com probabilidade ε = 0,5; senão, a da RDL-N1), com a probabilidade de cada ação no registro (`propensity`). Treino final com esses dados e com o B0/B3 do `cl_s9s15`; depois, S0–S8 × 30 sementes × N12/B3/B0. O N12X só coleta dados e nunca entra em comparação de braços. O S8 roda na bancada NORI (ns-3 + 5G-LENA no pod, E2 real até o Near-RT RIC); o N12 lá exige a RDL-N2 hierárquica na xApp kpm-probe.

## 9. Previsão do QP na observação (2026-11-26)

Melhoria sugerida pelo autor (relatório "TS, AD e QP" e docs/08 §A.7 da Fase 1, alternativa 2). Cada handover do Traffic Steering chega à RDL-N2 com a previsão do QP que o TS usou (campo `qp` da proposta, levado pelo `context_features` da ação, como a marca do AD). A observação das famílias ganha quatro valores do handover entre as candidatas (`qp_flags`): previsão presente, ganho previsto (destino − origem), ganho pelo limite inferior conformal e incerteza (previsto − limite inferior), todos em fração da oferta do UE. Sem previsão (outras xApps, dados antigos sem anotação), zeros.

- **Por que:** o MAPPO aprende a aceitar ou segurar o handover pelo resultado medido (recompensa e custo do CMDP), e a previsão do QP passa a ser uma evidência a mais, não a decisão. Os erros do QP podem ser corrigidos pela recompensa sem que a RDL-N2 treine o QP.
- **Dados antigos:** `extrair_transicoes.py --anotacoes-qp` junta a previsão recalculada pela Fase 1 (`qp_ue.py anotar`) às propostas sem `qp`; o arquivo e o sha256 vão ao `manifesto.json`. Na semente 16915 do `cl_s9s15`, os 52 conflitos da família D passaram a ter a previsão na observação.
- **Compatibilidade:** a observação passa de `OBS_DIM_SEM_QP` para `OBS_DIM` (+4). Uma seleção treinada antes (dimensão antiga no `selection.json`) continua carregando: `make_observe` corta a observação para a dimensão da política.

## 10. Levantamento da exploração e nova coleta N12X (2026-12-15)

**Decisão do autor:** o MAPPO deve passar a tratar os conflitos das outras famílias. O caminho tem três passos: refazer a coleta N12X; depois da campanha cl_pr11 da Fase 1, treinar as famílias com esses dados, corrigindo o viés pela probabilidade registrada; por fim, abrir um novo pré-registro (12) com um braço em que a RDL-N2 decide essas famílias. A cl_pr11 segue como foi registrada: nela, a RDL-N2 só decide disputa direta de teto de PRB.

### 10.1 O que a primeira coleta deu

Foram 34 execuções `aq_ex_*_N12X_completo_seed1682x` (S2, S4, S5, S9, S11, S13, S15; 2026-11-30). Delas, 30 terminaram com `SUCCESS` e 4 com `FAILED` (S13, sementes 16822 a 16825). As contagens abaixo usam só as bem-sucedidas, a partir das resoluções da RDL-N2 em `raw/closed_loop_log.jsonl`.

<table>
<thead>
<tr><th rowspan="2">Família</th><th rowspan="2">Cenário</th><th rowspan="2">Conflitos na RDL-N2</th><th colspan="2">Sorteados</th><th rowspan="2">Não sorteados</th></tr>
<tr><th>total</th><th>fora da escolha da RDL-N1</th></tr>
</thead>
<tbody>
<tr><td>C</td><td>S2</td><td align="right">29</td><td align="right">29</td><td align="right">9</td><td align="right">0</td></tr>
<tr><td>D</td><td>S4</td><td align="right">745</td><td align="right">382</td><td align="right">120</td><td align="right">363</td></tr>
<tr><td>E</td><td>S4</td><td align="right">38</td><td align="right">38</td><td align="right">13</td><td align="right">0</td></tr>
<tr><td>M</td><td>S5</td><td align="right">38</td><td align="right">37</td><td align="right">14</td><td align="right">1</td></tr>
<tr><td>B</td><td>—</td><td align="right">0</td><td align="right">0</td><td align="right">0</td><td align="right">0</td></tr>
</tbody>
</table>

"Fora da escolha da RDL-N1" conta os sorteios cuja ação difere da que a RDL-N1 tomaria (origem `EXPLORACAO`; a origem `EXPLORACAO_N1` é o sorteio que coincidiu com ela). É esse dado que mostra o efeito da ação alternativa.

Leitura:

- **Pouco contrafactual.** Fora da família D, cada família tem de 9 a 14 sorteios fora da escolha da RDL-N1, e cada uma aparece num único cenário. Isso não basta para uma política que dependa do contexto.
- **Metade da família D ficou de fora.** Os 363 conflitos não sorteados são `INTER_CELL` entre a CCO (uma ou duas potências) e de 2 a 14 handovers do Traffic Steering. A exploração só aceitava duas candidatas.
- **Proveniência.** As 34 execuções gravam a Fase 2 no commit `ab1eaedf` (árvore limpa), que não existe no GitHub nem no clone do WSL. A Fase 1 (`1c30374c`) existe. Os dados continuam legíveis, porque a probabilidade de cada sorteio está no registro, mas o código da coleta não pode ser auditado.

Por isso a coleta será refeita antes do treino.

### 10.2 O que muda para a nova coleta

- **Dois lados com várias candidatas** (`cardl/families.py`, `candidate_sides`): as candidatas são agrupadas por (parâmetro, xApp). Com exatamente dois grupos, cada grupo é um lado, e as ações de sempre (manter os dois lados, segurar o primeiro, segurar o segundo) valem sobre os lados inteiros. No S4, a CCO fica de um lado e os handovers do TS do outro. Com três grupos ou mais, o conflito fica com a RDL-N1. O registro ganha `explore_sides`, com os ids de cada lado.
- **Escolha da RDL-N1 fora das ações:** quando a RDL-N1 mantém só parte de um lado (por exemplo, alguns handovers), a escolha dela não é uma das ações, e o sorteio é uniforme entre as admissíveis. A probabilidade registrada continua correta.
- **Código auditável** (Fase 1, `scripts/closed_loop/orchestrator.py`): o N12X recusa a execução se a árvore da Fase 2 tiver alterações ou se o commit não estiver num ramo remoto. O cabeçalho do registro grava `f2_git_published` em todos os braços hierárquicos.

### 10.3 Protocolo proposto

- **Quando:** depois do fim da cl_pr11, com as duas fases em commits publicados e o WSL atualizado.
- **Braço:** N12X, ε = 0,5, com a semente da exploração igual à da execução. Com um lado já em vigor, vale o sorteio do §12. O N12X só coleta dados e nunca entra em comparação de braços.
- **Cenários:** os que geraram conflitos das famílias na primeira coleta: S2 (C), S4 (D e E) e S5 (M). Os demais (S9, S11, S13, S15) não geraram conflito de família na RDL-N2 e ficam de fora.
- **Sementes:** novas, disjuntas das campanhas registradas. O número fica para o autor decidir com estas taxas da primeira coleta, em sorteios fora da escolha da RDL-N1 por semente: C 1,8; E 2,6; M 2,8; D cerca de 24 com duas candidatas, mais a parte `INTER_CELL` que agora entra. Para chegar a cerca de 100 sorteios fora da RDL-N1 por família seriam cerca de 55 sementes do S2, 40 do S4 e 35 do S5. O S4 leva de 3 a 4,5 h por execução nesta máquina.
- **Depois:** treino por família com correção pela probabilidade registrada; seleção pelo critério de sempre (uma política só é ligada se superar a RDL-N1 sem passar do limite de custo; senão, a família fica com a RDL-N1); e o pré-registro 12, escrito antes de olhar a avaliação.

## 11. Correções no treinador antes do treino das famílias (2026-12-15)

**Decisão do autor:** o MAPPO deve decidir também os conflitos das famílias B, C, D, E e M, além da disputa direta de teto de PRB (A).

| Defeito | Efeito | Correção |
| :-- | :-- | :-- |
| O extrator não reconhecia `A3_OFFSET` no id da proposta, por causa do dígito | os conflitos da família M saíam sem família | expressão regular (`extrair_transicoes.py`) |
| O extrator não copiava a probabilidade do sorteio | não havia como corrigir o viés da coleta | copia `propensity`, `action_probabilities`, `family_action` e `explore_sides` |
| Nas execuções N12X, a ação sorteada era lida como decisão da RDL-N1 | a referência da seleção ficava errada | a decisão da RDL-N1 vem das probabilidades registradas; quando não dá para saber, o contexto treina, mas não valida |
| O treino não usava a probabilidade do sorteio | ações raras pesavam menos do que deviam | peso inverso da probabilidade, com teto de 10, nos efeitos e na perda de conexão |
| Conflitos com mais de duas candidatas eram descartados | perdiam-se 349 conflitos da família D na primeira coleta | os dois lados do §10.2 valem no ambiente e no motor; a observação ganha o número de candidatas de cada lado |
| A família C não era treinada por `train_familias.py` | ficava fora da seleção | entra no ambiente comum |
| Ação já em vigor recebia efeito sorteado | a política era premiada ou punida por algo que não muda a rede | manter ou segurar uma ação já em vigor não tem efeito nem custo |

Uma política só é ligada se superar a RDL-N1 sem passar do limite de custo (§8). Sem isso, a família continua com a RDL-N1. Falta a nova coleta N12X (§10.3), feita com o código corrigido da Fase 1.

## 12. Sorteio sem gastar casos com ações já em vigor (2026-12-16)

**Problema.** No S5 pelo RIC real, os conflitos da família M são quase sempre uma margem A3 aplicada antes contra um handover novo do Load Balancer. Segurar a margem não muda a rede, porque ela já está em vigor. Com três ações e ε = 0,5, só 1 em cada 6 sorteios trazia o dado que falta: o handover segurado.

**Mudança** (`cardl/engine.py`, `_resolve_by_exploration`). Quando um lado inteiro já está em vigor, o sorteio fica entre os dois resultados possíveis: deixar passar ou segurar o lado novo. O ε (no máximo 0,5) passa a ser a probabilidade de sair da escolha da RDL-N1; com ε = 0,5, são 50% para cada um. Vale para as famílias B, C, D e M, com um ou vários candidatos por lado.

- **Sem mudança:** os dois lados novos (três ações) e os conflitos diretos, em que segurar a ação em vigor aplica a outra.
- **Os dois lados em vigor:** não há sorteio; decide a RDL-N1.
- **O que está em vigor:** vem de `Perception.get_committed_action`, da Fase 1, ligado em `install_reasoning`. É o mesmo teste que a Fase 1 usa para não reenviar uma ação.
- **Registro:** ganha `n1_action` (o que a RDL-N1 faria) e `side_in_force` (o lado em vigor). Com 50% cada, a maior probabilidade não revela mais a escolha da RDL-N1, e o treinador precisa dela para validar. Registros antigos continuam lidos pela regra do §11.

Medida com os 9 conflitos da família M das cinco execuções `leve2` do S5, 20 sorteios por conflito:

| Sorteio | Handover segurado | Margem em vigor segurada (sem efeito) | Igual à RDL-N1 |
| :-- | --: | --: | --: |
| Antes | 30 (17%) | 33 (18%) | 117 (65%) |
| Agora | 95 (53%) | 0 | 85 (47%) |

Descrição: decisões refeitas com as propostas e o KPM gravados, fora da simulação; nenhum handover segurado foi enviado. Não mede o efeito na rede.

Com 1,8 conflito da família M por execução, cerca de 100 handovers segurados pedem perto de 110 execuções do S5, contra 330 antes. É uma estimativa grosseira, de só cinco execuções.

## 13. Treino das famílias B, C e E com a coleta do RIC real (2026-12-26)

**Resultado.** O MAPPO passou a RDL-N1 nas três famílias, no modelo de treino. Só na E ele aprendeu a escolher conforme a situação. Em B e C ele repete sempre a mesma ação, o que uma regra fixa também faz.

![RDL-N1, melhor regra fixa e MAPPO em cada família](assets/familias_n12x_treino.png)

Descrição: recompensa média nos conflitos de validação; maior é melhor. A escala é própria de cada família.

| Família | Conflitos (treino + validação) | RDL-N1 | Melhor regra fixa | MAPPO escolhido | Sementes que não viraram regra fixa |
| :-- | --: | --: | --: | --: | --: |
| B | 394 + 85 | −2,8 | 0,0 | 0,0 (semente 201) | 0 de 10 |
| C | 31 + 6 | −7,6 | 0,0 | 0,0 (semente 201) | 0 de 10 |
| E | 362 + 139 | 0,0 | 1,4 | 3,0 (semente 209) | 4 de 10 |

![O que cada política faz com o conflito](assets/familias_n12x_conflitos.png)

Descrição: decisões nos conflitos de validação. Na família B, 461 dos 479 casos são cota de PRB contra potência; os outros envolvem o peso do escalonador.

**Dados.** 43 execuções `N12X` válidas no RIC real, das partes 1, 2 e 3 da coleta, publicadas no ramo `feat/coleta-n12x-parte3` da Fase 1. São 879 transições, sem nenhuma execução pulada. A lista está em `experiments/training/familias_n12x/dados_manifesto.json`.

**Treino.** 10 sementes (201 a 210) e 800 episódios por família, com o critério de escolha já fixado no `train_familias.py`. Código da Fase 2 em `ce9c799` e da Fase 1 em `4411a538`. A seleção é `experiments/training/familias_n12x/selection.json`, usada com `CARDL_FAMILIES_SELECTION`. Ela não é o padrão do motor.

**D treinada depois, a pedido do autor (2026-12-26).** O autor havia encerrado a coleta e treinado só B, C e E. No mesmo dia pediu a D, com os mesmos dados, código, sementes e critério.

| Item | Família D |
| :-- | :-- |
| Conflitos | 23: 17 de potência contra handover e 6 de potência contra estado de célula |
| Treino + validação | 22 + **1** |
| Recompensa na validação | RDL-N1 −1,3; melhor regra fixa 0,0; MAPPO 0,0 (semente 201) |
| Sementes que não viraram regra fixa | 0 de 10 |
| O que a política faz | libera a potência e segura o handover ou o estado de célula, nos 23 conflitos |
| Decisões que mudam ao refazer 23 execuções `N12` gravadas | 1 janela em 3 das 20 da parte 1 do pré-registro 19; nenhuma nas 3 de referência do pré-registro 23 |

Com um único conflito de validação, a escolha da D não tem base estatística: serve de registro, não de evidência de que o MAPPO decide melhor. A seleção com a D está em `experiments/training/familias_n12x/selection_com_d.json`, separada. A `selection.json`, com B, C e E, não mudou. A campanha do pré-registro 23 recomeçou com a seleção que tem a D (emenda 1).

**A M fica com a RDL-N1.** Ela não foi coletada nesta parte; o treino dela veio depois (§16).

**Limites**

- **Não é resultado de rede.** A recompensa vem do ambiente calibrado. Só a malha fechada mostra se a rede atende melhor.
- **A família C tem pouca base:** 6 conflitos de validação. Segurar sempre o handover evita o custo dele no modelo, e pode prender o usuário numa célula ruim.
- **Escolha da E:** 6 das 10 sementes viraram regra fixa. O resultado vale para a semente 209, e não para o MAPPO em geral.
- **Controle sem treino:** as mesmas redes, sem nenhuma atualização, estão em `experiments/training/nao_treinada/`, para o pré-registro 23 da Fase 1.

## 14. O que o treino mudou na malha fechada (2026-12-27)

**A satisfação não melhorou; a estabilidade, sim.** São 45 execuções no RIC real, S6E com 6 a 12 xApps, da campanha do pré-registro 23 da Fase 1. A comparação é entre estas políticas (A, B, C, D e E) e as mesmas redes sem treino (`nao_treinada/`).

| Medida, com 6 / 8 / 10 / 12 xApps | Com treino | Sem treino |
| :-- | :-: | :-: |
| Satisfação | 0,677 / 0,678 / 0,675 / 0,669 | 0,681 / 0,677 / 0,680 / 0,682 |
| Reversões por execução | 1,0 / 2,0 / 0,8 / 1,2 | 3,8 / 2,2 / 3,8 / 10,0 |
| Comandos por execução | 18 / 17 / 16 / 17 | 38 / 38 / 42 / 46 |

Descrição: médias de cinco sementes. A satisfação é "igual" nos quatro degraus, pela margem de 0,02; as reversões são "melhor" com treino só com 12 xApps e "misto" nos outros.

- **O ganho no modelo de treino (§13) não apareceu como atendimento na rede.**
- **Na família B, a política repete uma ação** em 695 de 695 conflitos: segura a primeira. A estabilidade vem daí, e uma regra fixa faria o mesmo.
- **Sem treino, 912 de 2.041 conflitos voltam à RDL-N1** por pouca confiança.
- **A família A ainda depende da ordem de chegada** ([docs/05 §6](05_treino_mappo_calibrado.md)): os mesmos três pedidos deram três vencedores diferentes com limiar 1,2.
- **Limites:** não compara com a RDL-N1 sozinha. As reversões variam muito entre repetições da mesma semente, e a queda com 12 xApps pede confirmação.

Resultado completo, figuras e dados: `docs/preregistros/23_variacoes_mappo.md` e `reports/avaliacao/rdl_n2_pr23_resultado_20261227.json`, na Fase 1.

## 15. Os indiretos fora do escopo seriam melhor atendidos pelo MAPPO?

Critério escrito em 2026-12-27, antes de qualquer treino ou recompensa calculada. É análise de execuções que já existem; nada é simulado.

**O que são.** Conflitos em que duas xApps pedem, na mesma célula, parâmetros diferentes que mexem no mesmo indicador, e o par não forma nenhuma família. Hoje decide a RDL-N1.

**O que já se sabia.** Só contagens, em 323 execuções no RIC real (pré-registros 18, 19, 22 e 23 da Fase 1, parte do 13 e do 20, e a coleta `N12X`):

| Item | Valor |
| :-- | --: |
| Conflitos | 12.915 |
| Indiretos fora do escopo | 95, em 20 execuções |
| A RDL-N1 manteve os dois pedidos | 95 de 95 |
| Um dos pedidos já estava em vigor | 87 de 95 |
| Treino e validação (execuções separadas) | 68 e 27 |

Descrição: contagem de `testar_indiretos.py --contar`. O S11, o S13 e o G2 ficam fora, porque têm UEs da mesma fatia com demandas diferentes, e o leitor recusa.

**Hipótese.** O MAPPO não atende esses conflitos melhor que a RDL-N1 e tende a virar regra fixa.

**Teste.** Os 95 conflitos entram como uma família provisória, com o ambiente, as 10 sementes (201 a 210), os 800 episódios e a regra de seleção do §13.

| Parte | Confirmada se | Refutada se |
| :-- | :-- | :-- |
| não atende melhor | nenhuma semente é elegível, ou a escolhida fica a menos de 0,02 da satisfação da RDL-N1 | a escolhida passa a RDL-N1 em 0,02 ou mais na satisfação |
| vira regra fixa | pelo menos 8 das 10 sementes repetem uma só ação na validação | menos de 8 |

Descrição: 0,02 é a margem de satisfação do pré-registro 23. Satisfação é a mudança média da célula depois da decisão, nos conflitos de validação.

- **Se a regra fixa for tão boa quanto o MAPPO,** o ganho é da regra, e não do aprendizado.
- **Recompensa maior com satisfação igual não conta como atender melhor:** a recompensa também premia mandar menos comandos.
- **Limite:** a rede é o ambiente calibrado, e ninguém segurou um desses pedidos numa execução real. Um resultado positivo pede malha fechada; nenhum resultado liga o MAPPO nesses conflitos.

### Resultado (2026-12-27)

**As duas partes tiveram respostas opostas.** O MAPPO não atende melhor pela margem fixada, mas não vira regra fixa na maioria das sementes.

| Parte | Medido | Resposta |
| :-- | :-- | :-- |
| não atende melhor | a escolhida (semente 204) fica 0,017 acima da RDL-N1; a margem é 0,02 | confirmada, por pouco |
| vira regra fixa | 4 de 10 sementes repetem uma só ação | refutada |

| Quem decide, nos 27 conflitos de validação | Satisfação | Recompensa | Custo |
| :-- | --: | --: | --: |
| RDL-N1 (mantém os dois) | 0,044 | 1,1 | 0,056 |
| Melhor regra fixa (segura sempre o segundo lado) | 0,051 | 2,0 | 0,038 |
| MAPPO escolhido (semente 204) | 0,062 | 2,8 | 0,038 |

Descrição: satisfação é a mudança média da célula depois da decisão, no ambiente calibrado; custo é a fração de decisões com degradação. As 10 sementes foram elegíveis e ficaram entre 0,007 e 0,017 acima da RDL-N1.

- **O que o MAPPO faz de diferente:** segura um dos pedidos. A escolhida segura o segundo lado em 23 dos 27 conflitos e o primeiro nos outros 4.
- **Decisão:** nada muda no motor. Esses conflitos continuam com a RDL-N1.
- **Limites:** os 27 conflitos de validação vêm de só quatro execuções, todas do S6E. São 0,7% dos conflitos, e em 87 dos 95 um dos pedidos já estava em vigor. Mais dados podem levar a diferença para qualquer lado da margem.

Dados: `experiments/training/indiretos_fora_do_escopo/resultado.json`.

## 16. Onde a família M atua (2026-12-27)

**O que é.** Duas xApps mexem na mobilidade ao mesmo tempo: a MRO muda a margem A3, que define quando o usuário troca de célula, e outra xApp manda um usuário trocar de célula agora.

| Item | Família M |
| :-- | :-- |
| Pedidos em conflito | `A3_OFFSET` (MRO) contra `HANDOVER` (Load Balancer ou Traffic Steering) |
| Tipo | indireto, na mesma célula, ou entre células vizinhas |
| Cenário | S5, com usuários em movimento |
| Frequência no RIC real | 18 conflitos em 629 execuções: 17 com o Load Balancer e 1 com o Traffic Steering |
| Situação típica | a margem já está em vigor, e o handover é novo |
| O que a política escolhe | deixar os dois, segurar a margem ou segurar o handover |
| Quem decide hoje | a RDL-N1 |

- **O que não é da M:** handover contra teto de PRB é da C; handover contra potência ou estado de célula é da D; ping-pong entre células é da P, decidido pela proteção da Fase 1. Duas margens A3 na mesma célula são da E.
- **Por que não tinha política:** o treino de novembro não foi selecionado, e as partes 1 a 3 da coleta não trouxeram nenhum conflito da M.
- **Coleta:** parte 4, S5 no RIC real com o sorteio do §12, concluída em 2026-12-27. O treino segue o critério do §13.
- **Depois do treino:** uma política escolhida só entra na malha fechada com um pré-registro novo.

### Resultado do treino (2026-12-27)

**O MAPPO não aprendeu a escolher na família M.** As 10 sementes viraram a mesma regra fixa: segurar sempre o handover. No modelo de treino ela é melhor que a RDL-N1. Na rede medida, a vantagem não passa da margem de erro.

![Família M no modelo de treino e na rede medida](assets/familia_m.png)

Descrição: recompensa de manter os dois pedidos e de segurar o handover. As duas escalas são diferentes: à esquerda, a soma de um episódio; à direita, centésimos por conflito.

```mermaid
flowchart LR
    M["MRO<br/>margem A3, já em vigor"] --> C{"conflito da<br/>família M"}
    L["Load Balancer<br/>handover novo"] --> C
    C -->|"RDL-N1"| D["mantém os dois:<br/>o usuário troca de célula"]
    C -->|"MAPPO, 9 de 9"| S["segura o handover:<br/>nada muda na rede"]
```

| Item | Valor |
| :-- | :-- |
| Coleta | 13 execuções válidas do S5, 28 conflitos em 10 delas, todos do Load Balancer contra a MRO |
| Treino e validação | 19 e 9 conflitos, em execuções separadas |
| Modelo de treino | RDL-N1 −2,2; melhor regra fixa 0,0; MAPPO 0,0 (semente 201) |
| Sementes que não viraram regra fixa | 0 de 10 |

| Na rede medida, 1 s depois | Manter os dois (10) | Segurar o handover (18) | Diferença | Intervalo de 95% |
| :-- | --: | --: | --: | :-: |
| Recompensa | −9,9 | −4,9 | +5,0 | −2,0 a +11,0 |
| Sem o custo de mandar o comando | −7,9 | −4,9 | +3,0 | −4,0 a +9,0 |

Descrição: centésimos de recompensa por conflito, na célula de origem. A ação foi sorteada em cada conflito, então a comparação é direta. Esta conta foi feita depois do treino e não faz parte do critério.

- **Por que virou regra fixa:** a margem já estava em vigor nos 28 conflitos. Segurar o handover equivale a não fazer nada, e no modelo isso vale zero, sem custo nem risco.
- **Decisão:** nada muda no motor. A família M continua com a RDL-N1, e a política fica registrada em `experiments/training/familias_n12x/fam_M/`, fora da `selection.json`.
- **O que faltaria para usar a regra:** um pré-registro novo e malha fechada. Para isso basta a regra fixa; o MAPPO não acrescenta nada aqui.

**Limites**

- São poucos dados: 9 conflitos de validação, de só duas execuções.
- A medida olha a célula de origem 1 s depois. O efeito na célula de destino e no usuário fica fora.
- Segurar sempre pode prender o usuário numa célula carregada, e esta conta não mostra isso.

**Dados e código:** execuções no ramo `feat/coleta-n12x-m` da Fase 1 (`e68f8bf`); código da Fase 2 em `66d32d0` e da Fase 1 em `9c759cc`; lista em `dados_manifesto_com_m.json`; conta da rede em `experiments/tecnicas_n2/conferir_familia_m.py`.

## 17. A Beamformer passou a ajustar o feixe (2026-12-31)

**O que mudou na Fase 1** (ramo `feat/beamformer-feixes`, achado 124):

| Item | Antes | Agora |
| :-- | :-- | :-- |
| O que a Beamformer pede | potência (`TX_POWER`) | no S6F, a largura do feixe da célula (`BEAM_COLUMNS`); no S6G, o feixe de cada UE numa grade de 32 (`BEAM_INDEX`) |
| Cenário | S6 e S6E, com antena de um elemento (sem feixe) | S6F e S6G, com antena de 4 por 8 elementos |
| Conflito com a CCO | direto, na potência (família E) | indireto, pela SINR |
| Conflito com o Load Balancer | nenhum do mesmo UE | no S6G, indireto: feixe e handover do mesmo UE |
| Situação | usada em todas as coletas até aqui | validada no RIC real em 2026-12-31, uma execução por cenário |

**Quanto dos dados da RDL-N2 depende da Beamformer antiga** (conflitos sorteados da N12X, 43 execuções):

| Família | Conflitos | Com a Beamformer antiga |
| :-: | --: | --: |
| B | 466 | 203 (44 %) |
| E | 478 | 467 (98 %) |

**Consequências:**
- **Os resultados já obtidos continuam válidos** para a disputa de potência entre duas xApps. Não valem para uma disputa de feixe, e o texto dos artigos precisa dizer isso.
- **Com a Beamformer nova, a família E quase não tem conflito.** Sobra a CCO contra a EnergySaver, com 11 dos 478.
- **`BEAM_COLUMNS` e `BEAM_INDEX` não pertencem a nenhuma família por enquanto.** O conflito volta à RDL-N1, porque nenhuma política foi treinada com eles. O teste `test_beam_conflicts_stay_with_n1` garante isso.
- **A Beamformer antiga lia a falta de medida de SINR como sinal ruim** (achado 126 da Fase 1). No S6 da Fase 1, 30 % dos aumentos de potência que ela pediu vieram disso, todos no primeiro segundo. Os conflitos sorteados da N12X acima ainda não foram conferidos.
- **Para a RDL-N2 decidir conflitos de feixe:** coletar no S6F e no S6G com a N12X, incluir o parâmetro na observação e treinar de novo. Isso muda o tamanho da observação, e as políticas atuais não servem.
- **Antes de coletar no S6F ou no S6G, usar o canal e a medida corrigidos** (achados 128 e 129 da Fase 1, 2027-01-01). O canal não acompanhava o UE que anda; o patch 0014 do NORI corrige isso. A medida de feixe errava para UEs sem visada; o patch 0015 corrige. Os dois foram validados no RIC real em 2027-01-01, com uma execução do S6G: o SINR subiu em 7 das 8 trocas, +6,5 dB em média. No S6F, só foram testados sem o RIC. No pré-registro 35, com o canal parado, trocar o feixe piorou o SINR dos UEs que andam em 4,6 dB. Uma política treinada com esses dados aprenderia a não trocar o feixe. No pré-registro 36, com a correção, a troca melhorou o SINR em 4,1 dB, e a satisfação da rede ficou igual (2027-01-02, cinco sementes). A RDL-N2 estava ligada nos dois braços, mas nenhuma política dela foi treinada com o feixe: esses conflitos foram para a RDL-N1, que aceitou os 76 pedidos de feixe. **Dados do S6G como está não ensinam a arbitrar feixe,** porque nenhum pedido de feixe foi recusado. A comparação com a prioridade estática está no pré-registro 37 da Fase 1, ainda sem execuções; nela, a RDL-N2 decide a disputa da cota de PRB pela regra medida da família A.
- **Desempate do feixe corrigido na RDL-N1** (achado 130 da Fase 1, 2027-01-02). Com prioridades iguais, ela escolhia o feixe de menor número. Agora fica o feixe em vigor e, sem ele, o primeiro pedido que chegou. Como os conflitos de feixe voltam à RDL-N1, a mudança vale também com a RDL-N2 ligada. Ainda não rodou no RIC real.
- **Cenário com disputa de feixe, desenhado em 2027-01-02** (S6H, docs/03 da Fase 1; sem execuções no RIC real). Uma segunda xApp junta UEs em menos feixes, contra a Beamformer. No teste sem o RIC, juntar aumentou a vazão eMBB nas células com 10 ou mais feixes em uso e a reduziu nas com 8. A escolha certa depende do estado da célula, e é aí que uma política da RDL-N2 pode ajudar. Ela precisa do feixe na observação e de dados com escolhas sorteadas, e deve ser comparada com uma regra que usa as mesmas medidas.
- **Pré-registro 33 da Fase 1:** usa commits anteriores à mudança e não é afetado.

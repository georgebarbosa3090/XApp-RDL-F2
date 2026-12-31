# Confirmação: XGBoost e árvore curta em 30 execuções novas

Escrito e publicado em 2026-12-31, **antes** de qualquer execução nova. A campanha está no [pré-registro 33 da Fase 1](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/pr33-tecnicas-n2/docs/preregistros/33_tecnicas_n2_30_sementes.md).

## Pergunta

Os ganhos medidos nas 43 execuções antigas ([docs/08 §8](../../docs/08_levantamento_tecnicas_e_mappo.md)) se repetem em sementes que nenhuma técnica viu?

## Dados

- **Treino:** as 43 execuções N12X antigas, com o `transicoes.jsonl` de sha256 `4ac06f7e…` (ramo `dados-brutos`). São 466 conflitos na família B e 478 na E.
- **Teste:** as execuções válidas do pré-registro 33, uma por semente, com 6, 8, 10 e 12 xApps. Elas não entram em treino, escolha de tamanho, multiplicador de custo nem modelo de recompensa.
- **Extração:** `experiments/closed_loop/extrair_transicoes_ric.py`, a mesma dos dados de treino.

## Técnicas

Melhor ação fixa, árvore de até duas perguntas, LinUCB e XGBoost, com as configurações dos testes anteriores ([1](criterio.md) e [2](criterio_xgboost.md)). O MAPPO entra com as políticas já treinadas nas mesmas 43 execuções: semente 201 na B e 209 na E, conferidas pelo sha256. Assim ele ganha o intervalo que faltava.

## Medida

A mesma recompensa medida na rede 1 s depois, o mesmo custo, o estimador duplamente robusto e o SNIPS de conferência. O modelo de recompensa do estimador é ajustado só no treino.

## Decisão

| | Comparação principal | Família | Medido antes | Confirmada se |
| :-: | :-- | :-: | --: | :-- |
| H33.1 | XGBoost × árvore | E | +1,8 | "melhor" |
| H33.2 | árvore × RDL-N1 | B | +8,7 | "melhor" |

Descrição: ganho em centésimos de recompensa por conflito.

- **"Melhor":** intervalo de 97,5% todo acima de zero, SNIPS do mesmo lado e custo dentro do limite. **"Pior":** intervalo todo abaixo de zero. No resto, "sem diferença detectada".
- **Intervalo:** reamostragem de execuções, 10.000 vezes. Como cada execução tem uma semente própria, isso também cobre a variação entre sementes, que era a dúvida na E.
- **Secundárias, com 95% e sem correção:** as outras comparações da lista `SECUNDARIAS` de `confirmar_tecnicas.py`, nas duas famílias.
- **Se H33.1 não se confirmar,** fica a árvore, porque se pode ler.
- **Uma análise só,** depois da última execução. O comando fixado é o do cabeçalho de `confirmar_tecnicas.py`.
- **Malha fechada:** nada vai para o motor por este teste. Exige pré-registro próprio.

## O que 30 sementes detectam

O menor ganho detectável, calculado antes ([docs/08 §8.2](../../docs/08_levantamento_tecnicas_e_mappo.md)), é de 1,2 na H33.1 e de 3,6 na H33.2, com 95% de confiança e 80% de chance. Com os 97,5% usados aqui, sobe cerca de 10%. A conta usa 11 execuções de três sementes e é aproximada.

- **XGBoost × árvore na B:** precisaria de 78 sementes. Um resultado sem diferença não prova igualdade.
- **XGBoost × ação fixa:** precisaria de 121 sementes na B e 47 na E.

## Ensaio do programa

Antes deste registro, o programa rodou uma vez para conferir se funciona, com as 43 execuções antigas divididas: treino nas 32 do S2 e do S6E com 4 xApps, teste nas 11 de 6 a 12. Na E, esse treino só tem 9 conflitos, então as políticas não dizem nada sobre a técnica. Nenhuma regra mudou depois do ensaio.

## Limites conhecidos

- Os dos testes anteriores: decisões isoladas e outras ações no mesmo segundo.
- O treino tem conflitos das três sementes antigas com 6 a 12 xApps. O teste usa a mesma rede com outras sementes, e não outra rede.

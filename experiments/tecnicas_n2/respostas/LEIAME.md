# Respostas de cada técnica em cada conflito

Uma linha por conflito, com a resposta das seis técnicas: RDL-N1, melhor ação fixa, árvore, LinUCB, XGBoost e MAPPO. Com estes arquivos, qualquer comparação pode ser refeita sem treinar de novo.

| Arquivo | Conteúdo |
| :-- | :-- |
| `respostas_B.csv`, `respostas_E.csv` | 466 conflitos da família B e 478 da E |
| `respostas_B.json`, `respostas_E.json` | sha256 do CSV e do arquivo de decisões usado |
| `modelos_mappo_por_parte.tar.gz` | os 60 modelos do MAPPO: 2 famílias, 3 partes, 10 sementes |
| `mappo_parcelas_do_ganho.json` | de onde vem o ganho do MAPPO sobre a RDL-N1 |

## Colunas

- **`execucao`, `t`:** a execução e o instante do conflito.
- **`parte`:** a parte dos dados em que o conflito foi testado. A técnica treinou nas outras duas.
- **`xapps`, `gnbs`, `parametros`, `valores`, `mudancas`:** os dois pedidos, na mesma ordem.
- **`acao_sorteada`, `probabilidade`, `recompensa`, `custo`:** o que foi registrado na execução real.
- **`recompensa_a0` a `_a2`, `custo_a0` a `_a2`:** estimativa de cada resposta. `0` aceita os dois, `1` segura o primeiro e `2` segura o segundo.
- **`rdl_n1`, `fixa`, `arvore`, `linucb`, `xgboost`, `mappo`:** a resposta escolhida pela técnica.
- **`mappo_semente_escolhida` e `mappo_201` a `mappo_210`:** a semente usada e a resposta de cada uma das dez.

## Conferência

O MAPPO foi treinado de novo em 2026-12-31, porque os modelos do teste de 2026-12-27 não tinham sido guardados. As respostas reproduzem o [resultado publicado](../resultado.md): mesma recompensa, custo, número de respostas de cada tipo e sementes escolhidas, nas duas famílias.

## O que as respostas permitem dizer agora

| Diferença, em centésimos de recompensa por conflito | Família B | Família E |
| :-- | :-- | :-- |
| XGBoost × MAPPO | sem diferença detectada: +1,4 (−3,2 a 5,7) | sem diferença detectada: +3,1 (−0,6 a 7,6) |
| Ganho do MAPPO sobre a RDL-N1 | 6,7 (3,3 a 10,7) | 0,3 (−0,8 a 1,9) |
| Parcela em que a rede muda de outro jeito | 0,9 (−1,2 a 3,7) | 1,3 (0,2 a 2,9) |

Descrição: intervalo de 95% por reamostragem de execuções, sem correção para várias comparações. Análise exploratória, feita depois dos testes.

- **Na B, o ganho do MAPPO não pode ser atribuído às escolhas dele.** Dos 6,7 centésimos, 4,4 vêm de decisões com o mesmo efeito da RDL-N1 na rede, e 1,3 vem de mandar menos comandos.
- **Na E, três sementes têm 469 dos 478 conflitos.** O resultado depende delas.

## Como repetir

```bash
mkdir dados mappo && gunzip -c experiments/tecnicas_n2/transicoes_n12x_43.jsonl.gz > dados/transicoes.jsonl
tar -xzf experiments/tecnicas_n2/respostas/modelos_mappo_por_parte.tar.gz -C mappo
python experiments/tecnicas_n2/respostas_por_conflito.py --dados dados --mappo mappo --out respostas
```

O programa está no ramo `feat/teste-xgboost`.

# Resultado: o XGBoost superou a árvore na família E, e o ganho depende de três sementes

Medido em 2026-12-31, com o [critério](criterio_xgboost.md) publicado antes do treino (commit `5dd61ed`). Números completos: [resultado_xgboost.json](resultado_xgboost.json).

## Decisão pelo critério

| Comparação | Família | Diferença | Intervalo de 97,5% | Resultado |
| :-- | :-: | --: | :-: | :-- |
| XGBoost × árvore | B | −0,7 | −4,1 a +2,0 | sem diferença detectada |
| XGBoost × árvore | E | +1,8 | +0,4 a +3,6 | **melhor** |

Descrição: diferença em centésimos de recompensa por conflito, medida na rede 1 s depois da decisão.

- **Na B, fica a árvore,** porque se pode ler.
- **Nada vai para a malha fechada por este teste.** Isso exige pré-registro próprio.

## Comparações secundárias

| XGBoost contra | Família B | Família E |
| :-- | :-- | :-- |
| Melhor ação fixa | sem diferença detectada: +3,9 (−0,1 a 7,7) | **melhor:** +3,7 (1,3 a 6,7) |
| LinUCB | sem diferença detectada: +3,1 (−2,0 a 7,8) | **melhor:** +2,8 (1,5 a 4,2) |
| RDL-N1 | **melhor:** +8,1 (3,2 a 12,2) | **melhor:** +3,4 (0,2 a 7,3) |

Descrição: intervalo de 95%, sem correção para várias comparações.

## Cuidados na leitura

- **Na E, três sementes têm 469 dos 478 conflitos.** Reamostrando sementes em vez de execuções, o intervalo contra a árvore vai de −0,6 a 8,3 e passa por zero. Conferência feita depois, fora do critério, com `conferir_sementes_xgboost.py`.
- **A diferença na E vem de 66 decisões** em que as duas técnicas discordam.
- **O tamanho do modelo mudou entre as partes,** de 25 a 200 árvores na B. É sinal de pouco dado.
- **A minha previsão errou na E.** Eu esperava nenhuma diferença detectada nas duas famílias.
- **MAPPO:** sem diferença detectada contra o XGBoost: +1,4 (−3,2 a 5,7) na B e +3,1 (−0,6 a 7,6) na E. Comparação feita depois, fora do critério, com as [respostas por conflito](respostas/LEIAME.md).

## Tempo de uma decisão

| Família | Mediana | 99% das decisões até | Máximo |
| :-- | --: | --: | --: |
| B | 3,5 ms | 7,5 ms | 18,2 ms |
| E | 3,3 ms | 6,3 ms | 9,3 ms |

Descrição: medido fora do RIC, com uma linha de execução e outra carga na máquina. O prazo da RDL-N2 é de 20 ms.

## Como repetir

```bash
mkdir dados && gunzip -c experiments/tecnicas_n2/transicoes_n12x_43.jsonl.gz > dados/transicoes.jsonl
pip install -e ".[tecnicas]"
python experiments/tecnicas_n2/xgboost_registro.py --dados dados --json resultado_xgboost.json
python experiments/tecnicas_n2/conferir_sementes_xgboost.py --dados dados --familia E
```

O código está no ramo `feat/teste-xgboost`, com o XGBoost 3.5.0.

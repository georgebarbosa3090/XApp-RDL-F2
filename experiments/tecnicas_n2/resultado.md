# Resultado: nenhuma técnica superou o MAPPO nas famílias B e E

Medido em 2026-12-27, com o [critério](criterio.md) publicado antes do treino (commit `87da66e`). Números completos: [resultado.json](resultado.json).

![Ganho de cada técnica sobre a RDL-N1](../../docs/assets/tecnicas_n2.png)

Descrição: quanto maior a barra, melhor. Os valores são centésimos de recompensa por conflito, medidos na rede 1 s depois da decisão.

## Decisão pelo critério

| Comparação | Família | Diferença | Intervalo de 98,75% | Resultado |
| :-- | :-: | --: | :-: | :-- |
| Árvore × MAPPO | B | +2,1 | −2,0 a +6,2 | sem diferença detectada |
| LinUCB × MAPPO | B | −1,7 | −4,6 a +0,9 | sem diferença detectada |
| Árvore × MAPPO | E | +1,3 | −2,3 a +5,5 | sem diferença detectada |
| LinUCB × MAPPO | E | +0,4 | −4,3 a +5,4 | sem diferença detectada |

- **Nenhuma técnica vai para a malha fechada.** Para isso, teria de superar o MAPPO e a melhor ação fixa.
- **"Sem diferença detectada" não prova empate.** A árvore ficou na frente nas duas famílias, mas dentro da margem de erro.

## As outras comparações

| Comparação | Família B | Família E |
| :-- | :-- | :-- |
| Árvore × melhor ação fixa | **melhor:** +4,5 (2,0 a 7,6) | **melhor, no limite:** +1,9 (0,03 a 3,9) |
| MAPPO × melhor ação fixa | sem diferença detectada: +2,5 (−1,7 a 7,3) | sem diferença detectada: +0,6 (−1,5 a 2,6) |
| LinUCB × melhor ação fixa | sem diferença detectada: +0,7 (−3,8 a 5,4) | sem diferença detectada: +0,9 (−1,4 a 3,5) |
| MAPPO × RDL-N1 | **melhor:** +6,7 (3,3 a 10,7) | sem diferença detectada: +0,3 (−0,8 a 1,9) |
| Árvore × RDL-N1 | **melhor:** +8,7 (5,5 a 12,1) | sem diferença detectada: +1,6 (−0,6 a 4,2) |

Descrição: diferença em centésimos de recompensa por conflito, com intervalo de 95%, sem correção para várias comparações.

## O que isso ensina

- **Na família B, vale a pena não manter as duas ações.** A RDL-N1 mantém sempre as duas, e todas as técnicas a superam em recompensa. A melhor ação fixa passa do limite de custo (17,5% contra 16,3%); as outras três ficam abaixo dele.
- **Na família E, nada superou a RDL-N1 com segurança.** No ambiente de treino, o MAPPO parecia muito melhor (docs/07 §13). Na rede medida, essa vantagem não apareceu.
- **A árvore não achou uma regra estável.** Cada uma das três partes gerou perguntas diferentes. Não há uma árvore única pronta para uso.
- **A minha previsão errou em parte.** Eu esperava que nenhuma técnica superasse a melhor ação fixa, e a árvore superou.

A primeira árvore da família B, como exemplo:

```mermaid
flowchart TD
    A{"prioridade da segunda ação<br/>até 70?"} -->|sim| B{"conflito repetido<br/>no máximo 1 vez?"}
    A -->|não| C{"satisfação da célula<br/>até 31%?"}
    B -->|sim| D["segurar a segunda"]
    B -->|não| E["segurar a primeira"]
    C -->|sim| F["segurar a segunda"]
    C -->|não| G["segurar a primeira"]
```

## Cuidados na leitura

- **A melhor ação fixa foi escolhida só com os dados de treino,** e mudou de uma parte para outra. Isso a enfraquece. Conferência feita depois, fora do critério: na E, segurar sempre a segunda ação rende quase o mesmo que a árvore (1,6 contra 2,1 no SNIPS).
- **Na E, os dois estimadores discordam no nível** (árvore −2,0 e +2,1), embora concordem na ordem entre a árvore e o MAPPO. Três sementes concentram quase todos os conflitos.
- **A medida é de decisões isoladas, 1 s depois.** Na malha fechada, o treino do MAPPO não melhorou a satisfação (docs/07 §14). Um ganho aqui não garante ganho lá.
- **Para confirmar a vantagem da árvore na B,** a margem teria de cair à metade. Seriam pelo menos quatro vezes mais execuções, mais de 120.

## Como repetir

A comparação foi refeita com os mesmos dados e políticas e deu números idênticos.

```bash
python experiments/tecnicas_n2/comparar_tecnicas.py dividir --dados <pasta> --out <saida>
python -m cardl.marl.train_familias --dados <saida>/B/parte0 --families B --out <saida>/B/mappo0   # partes 0 a 2, B e E
python experiments/tecnicas_n2/comparar_tecnicas.py comparar --dados <pasta> --out <saida> --json resultado.json
python scripts/figura_tecnicas_n2.py
```

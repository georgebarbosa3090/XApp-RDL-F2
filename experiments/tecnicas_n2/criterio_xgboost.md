# Teste: o XGBoost decide melhor que a árvore curta nas famílias B e E?

Escrito e publicado em 2026-12-31, **antes** de treinar o XGBoost nestes dados. O resultado das outras técnicas já era conhecido ([docs/08 §8](../../docs/08_levantamento_tecnicas_e_mappo.md)): a árvore de até duas perguntas teve o maior ganho estimado nas duas famílias. Por isso, este é um teste exploratório.

## Pergunta

Nos conflitos reais das famílias B e E, somar muitas árvores decide melhor que uma árvore só, que se pode ler?

## Dados

- As mesmas 43 execuções N12X no RIC real do [teste anterior](criterio.md): 466 conflitos na B (31 execuções) e 478 na E (15). Nenhuma simulação nova.
- `transicoes.jsonl` foi refeito a partir das execuções. O sha256 do arquivo mudou, de `f75511b5…` para `4ac06f7e…`, e a causa não foi achada. A recompensa da RDL-N1, da ação fixa, da árvore e do LinUCB nas duas famílias é igual à publicada em 12 casas decimais.

## Medida

A mesma recompensa medida na rede, o mesmo custo, o mesmo estimador duplamente robusto e o mesmo SNIPS de conferência do [teste anterior](criterio.md).

## XGBoost

- **O que aprende:** as mesmas notas duplamente robustas que a árvore usa. Um modelo por ação para a recompensa e um por ação para o custo.
- **Como decide:** a ação permitida com a maior recompensa prevista, menos o multiplicador vezes o custo previsto. O multiplicador é o menor da mesma lista que respeita o limite de custo no treino.
- **Tamanho:** profundidade 1, 2 ou 3, com 25, 50, 100 ou 200 árvores. A escolha usa só o treino, em três partes separadas por semente, pela recompensa estimada fora da parte. No empate, vence o modelo menor.
- **Fixos:** taxa de aprendizado 0,1; peso mínimo por folha de 10% dos conflitos de treino, como na árvore; regularização L2 igual a 1; todas as linhas e colunas; uma linha de execução. O treino não tem sorteio.
- **Custo no treino:** é medido nas previsões fora da parte, porque um modelo maior decora o próprio treino.

## Separação

As mesmas três partes por semente do teste anterior. A parte avaliada não entra no treino nem na escolha do tamanho.

## Decisão

- **Comparações principais, duas:** XGBoost × árvore, em cada família. Intervalo por reamostragem de execuções, 10.000 vezes, 97,5%.
- **"Melhor", "pior" e "sem diferença detectada":** as mesmas regras do teste anterior.
- **Secundárias, com 95% e sem correção:** XGBoost × ação fixa, × LinUCB e × RDL-N1.
- **Desempate de uso:** sem diferença detectada, fica a árvore, porque se pode ler.
- **MAPPO:** fica fora das comparações com intervalo, porque as políticas de cada parte não foram guardadas. O valor publicado aparece só como referência.
- **Tempo:** mede-se o tempo de uma decisão, contra o prazo de 20 ms da RDL-N2.
- **Malha fechada:** nada vai para o motor por este teste. Exige pré-registro próprio.

## O que espero

Sem diferença detectada nas duas famílias. Há cerca de 310 conflitos de treino por parte, pouco para muitas árvores.

## Limites conhecidos

- São os do teste anterior: decisões isoladas, outras ações no mesmo segundo e, na E, três sementes com quase todos os conflitos.
- A família B e a família E já foram usadas em outro teste. Um ganho aqui precisa de confirmação em dados novos.

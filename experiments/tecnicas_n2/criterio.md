# Teste: alguma técnica decide melhor que o MAPPO nas famílias B e E?

Escrito e publicado em 2026-12-27, **antes** de treinar ou avaliar qualquer técnica. Antes do critério, foram vistos só o número de conflitos, o tempo de treino e o ruído da recompensa, sem separar por ação. Levantamento que motivou o teste: [docs/08](../../docs/08_levantamento_tecnicas_e_mappo.md).

## Pergunta

Nos conflitos reais das famílias B e E, uma técnica que aprende com as decisões registradas decide melhor que o MAPPO?

## Dados

- 43 execuções N12X no RIC real, já publicadas (docs/07 §13). Nenhuma simulação nova.
- Entram os conflitos com sorteio e com KPM 1 s depois: 466 na B (31 execuções) e 478 na E (15 execuções).
- `transicoes.jsonl`: sha256 `f75511b58da52826cf3201597cd881fd862661daa2fb669d3cc79a2667dcf6e8`.

## Medida

A recompensa é **medida na rede**, e não tirada do ambiente calibrado. Usa os mesmos pesos do treino, nas células do conflito, da janela da decisão até 1 s depois:

`Δsatisfação + 0,3 × economia de energia − 0,2 × aumento do atraso − 0,02 × controles novos aplicados`

O custo vale 1 quando a satisfação de alguma célula do conflito cai mais de 0,15.

A ação foi sorteada com probabilidade conhecida. Por isso, dá para estimar o que outra política obteria pelo estimador duplamente robusto. O estimador por peso inverso normalizado (SNIPS) serve de conferência.

## Técnicas

| Técnica | Como aprende |
| :-- | :-- |
| RDL-N1 | não aprende; é a decisão que ela tomaria em cada conflito |
| Melhor ação fixa | a ação com maior recompensa estimada no treino |
| MAPPO | `train_familias.py` sem mudança: 10 sementes, 800 episódios e a mesma seleção |
| Árvore duplamente robusta | árvore de até 2 perguntas, escolhida por busca completa; cada folha com pelo menos 10% dos conflitos de treino |
| LinUCB | uma regressão linear por ação, sobre o registro; decide sem bônus de exploração |

As três que aprendem do registro usam o mesmo limite de custo do MAPPO: o maior entre 0,05 e o custo da RDL-N1.

## Separação

Três partes, cada uma avaliada pela política treinada nas outras duas. Execuções com a mesma semente ficam sempre na mesma parte, porque repetem a posição dos usuários. O MAPPO, o modelo de efeitos e as demais técnicas são treinados de novo em cada divisão.

## Decisão

- **Comparações principais, quatro:** árvore × MAPPO e LinUCB × MAPPO, em cada família.
- **Intervalo:** reamostragem por execução, 10.000 vezes, 98,75% (correção para quatro comparações).
- **"Melhor que o MAPPO":** o intervalo fica todo acima de zero, o SNIPS aponta o mesmo lado e o custo estimado não passa do limite.
- **"Pior":** o intervalo fica todo abaixo de zero.
- **"Sem diferença detectada":** os demais casos. Isso não prova que são iguais.
- **Vai para a malha fechada** só a técnica que também superar a melhor ação fixa, com intervalo de 95% acima de zero. Exige pré-registro próprio.

## O que espero

Nenhuma técnica deve superar a melhor ação fixa com folga. O treino do MAPPO já convergiu para uma ação só na família B.

## Limites conhecidos

- Outras decisões acontecem dentro do mesmo segundo. Elas somam ruído, e não favorecem técnica nenhuma, porque o sorteio é independente.
- Na E, três sementes concentram quase todos os conflitos.
- O teste vale para decisões isoladas, com as outras seguindo a coleta. Não mede a política em uso contínuo.
- O teste compara cada técnica com a forma como ela usa os dados: o MAPPO treina no ambiente calibrado; as outras, no resultado medido.

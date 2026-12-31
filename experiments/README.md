# Experimentos da RDL-N2

Autor: George Barbosa

Na `main` ficam só os scripts e os modelos selecionados que a RDL carrega. Os demais resultados estão no ramo [`dados-brutos`](https://github.com/georgebarbosa3090/XApp-RDL-F2/tree/dados-brutos/experiments) do repositório original: todas as sementes treinadas, curvas de convergência, avaliações, registros e análises em JSON.

| Na `main` | Conteúdo |
| :-- | :-- |
| `closed_loop/*.py`, `tecnicas_n2/*.py` | scripts de análise e de comparação de técnicas |
| `training/selection.json` e `training_20261214/mappo_seed101/` | modelo selecionado da família A |
| `training/familias_n12x/selection.json` e `fam_B`, `fam_C`, `fam_E` | modelos selecionados das famílias B, C e E |
| `training_celula/` | seleção e modelo com KPM por fatia, usado nos testes |

O framework de treino é o pacote `cardl/marl`. Para repetir as figuras `scripts/figura_familia_m.py` e `scripts/figura_tecnicas_n2.py`, use o ramo `dados-brutos`:

```bash
git clone --depth 1 --branch dados-brutos https://github.com/georgebarbosa3090/XApp-RDL-F2.git
```

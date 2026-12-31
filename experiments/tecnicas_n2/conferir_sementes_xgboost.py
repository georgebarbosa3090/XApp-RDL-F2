#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Conferência feita depois do teste do XGBoost, fora do critério: o mesmo ganho, reamostrando sementes em vez de execuções.
Execuções com a mesma semente repetem a posição dos usuários.

    python experiments/tecnicas_n2/conferir_sementes_xgboost.py --dados <pasta> --familia E
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xgboost_registro as xr  # noqa: E402

ct = xr.ct


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dados", required=True)
    ap.add_argument("--familia", required=True, choices=ct.FAMILIAS)
    a = ap.parse_args()
    cs = ct.casos(ct.ler(Path(a.dados) / "transicoes.jsonl"), a.familia)
    onde = ct.partes(Counter(c.run for c in cs))
    parte, runs = np.array([onde[c.run] for c in cs]), np.array([c.run for c in cs])
    sementes = np.array([re.search(r"seed(\d+)", r).group(1) for r in runs])
    X, mask, acao, prob, rec, _ = ct.matriz(cs)
    g, e = np.zeros((len(cs), xr.ACOES)), {k: np.zeros(len(cs), int) for k in ("arvore", "xgboost")}
    for k in range(ct.PARTES):
        te = parte == k
        treino = [c for c, t in zip(cs, te) if not t]
        g[te] = ct.dr(ct.ajustar(X[~te], acao[~te], prob[~te], rec[~te])(X[te]), acao[te], prob[te], rec[te])
        e["arvore"][te] = ct.treinar(treino)["arvore"]["politica"](X[te], mask[te])
        e["xgboost"][te] = xr.treinar_xgb(treino)["politica"](X[te], mask[te])
    i = np.arange(len(cs))
    d = g[i, e["xgboost"]] - g[i, e["arvore"]]
    print("conflitos por semente:", dict(Counter(sementes.tolist()).most_common()))
    print(f"XGBoost - árvore: {d.mean():.4f}; IC de 97,5% por execução {ct.intervalo(d, runs, 0.975)}; "
          f"por semente {ct.intervalo(d, sementes, 0.975)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

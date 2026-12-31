#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Quantas execuções, cada uma com uma semente nova, são precisas para detectar um ganho entre duas técnicas.
Usa a variação entre execuções da coleta N12X com 6 a 12 xApps; 95% de confiança e 80% de chance de detectar.

    python experiments/tecnicas_n2/sementes_necessarias.py --dados <pasta> --familia E
"""
import argparse
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xgboost_registro as xr  # noqa: E402

ct = xr.ct
Z = 1.959964 + 0.841621
PARES = (("xgboost", "arvore"), ("xgboost", "fixa"), ("arvore", "fixa"), ("arvore", "rdl_n1"))


def desvio(d: np.ndarray, runs: np.ndarray) -> float:
    """Desvio entre execuções do ganho médio por conflito (razão linearizada: execuções têm números diferentes)."""
    u = np.unique(runs)
    s, n = np.array([d[runs == k].sum() for k in u]), np.array([(runs == k).sum() for k in u], float)
    return float(((s - d.mean() * n) / n.mean()).std(ddof=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dados", required=True)
    ap.add_argument("--familia", required=True, choices=ct.FAMILIAS)
    a = ap.parse_args()
    cs = ct.casos(ct.ler(Path(a.dados) / "transicoes.jsonl"), a.familia)
    onde = ct.partes(Counter(c.run for c in cs))
    parte, runs = np.array([onde[c.run] for c in cs]), np.array([c.run for c in cs])
    X, mask, acao, prob, rec, _ = ct.matriz(cs)
    g, e = np.zeros((len(cs), xr.ACOES)), {k: np.zeros(len(cs), int) for k in ("rdl_n1", "fixa", "arvore", "xgboost")}
    for k in range(ct.PARTES):
        te = parte == k
        treino = [c for c, t in zip(cs, te) if not t]
        g[te] = ct.dr(ct.ajustar(X[~te], acao[~te], prob[~te], rec[~te])(X[te]), acao[te], prob[te], rec[te])
        e["rdl_n1"][te] = [c.ctx.n1_choice for c, t in zip(cs, te) if t]
        pols = {**ct.treinar(treino), "xgboost": xr.treinar_xgb(treino)}
        for n in ("fixa", "arvore", "xgboost"):
            e[n][te] = pols[n]["politica"](X[te], mask[te])
    i, cheia = np.arange(len(cs)), np.array(["S6Ex04" not in r for r in runs])
    print(f"família {a.familia}: {cheia.sum() / len(set(runs[cheia])):.0f} conflitos por execução com 6 a 12 xApps")
    for x, y in PARES:
        s = desvio(100 * (g[i, e[x]] - g[i, e[y]])[cheia], runs[cheia])
        n = {ef: math.ceil((Z * s / ef) ** 2) for ef in (1.5, 2, 3)}
        print(f"{x} x {y}: desvio {s:.2f}; sementes por ganho {n}; menor ganho com 30 sementes {Z * s / 30 ** 0.5:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

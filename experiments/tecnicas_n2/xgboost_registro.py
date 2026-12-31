#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Compara o XGBoost com a árvore curta nas decisões registradas pela N12X (critério: ``criterio_xgboost.md``).

    pip install -e ".[tecnicas]"
    python experiments/tecnicas_n2/xgboost_registro.py --dados <pasta> --json resultado_xgboost.json
"""
import argparse
import hashlib
import itertools
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Dict, Sequence

import numpy as np
import xgboost as xgb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comparar_tecnicas as ct  # noqa: E402

PROFUNDIDADES, ARVORES, TAXA = (1, 2, 3), (25, 50, 100, 200), 0.1
ACOES = ct.ef.ACTION_DIM


def ajustar_xgb(X, notas, profundidade: int):
    """Um modelo por ação, com o maior número de árvores; a previsão aceita um número menor."""
    par = {"max_depth": profundidade, "eta": TAXA, "lambda": 1.0, "min_child_weight": ct.FOLHA_MINIMA * len(X),
           "objective": "reg:squarederror", "tree_method": "exact", "nthread": 1, "seed": 0}
    modelos = [xgb.train(par, xgb.DMatrix(X, notas[:, k], nthread=1), max(ARVORES)) for k in range(ACOES)]

    def prever(V, arvores: int):
        D = xgb.DMatrix(np.atleast_2d(V), nthread=1)
        return np.stack([m.predict(D, iteration_range=(0, arvores)) for m in modelos], 1)
    return prever


def treinar_xgb(cs: Sequence[ct.Caso]) -> Dict:
    """Tamanho e multiplicador de custo escolhidos só com o treino, por previsões fora da parte."""
    X, mask = ct.matriz(cs)[:2]
    gr, gc = ct.dr_cruzado(cs, 4), ct.dr_cruzado(cs, 5)
    i = np.arange(len(cs))
    limite = max(ct.CFG.cost_limit, float(gc[i, [k.ctx.n1_choice for k in cs]].mean()))
    onde = ct.partes(Counter(c.run for c in cs))
    f = np.array([onde[c.run] for c in cs])
    fora = {t: (np.zeros_like(gr), np.zeros_like(gc)) for t in itertools.product(PROFUNDIDADES, ARVORES)}
    for p in PROFUNDIDADES:
        for k in range(ct.PARTES):
            te = f == k
            mr, mc = ajustar_xgb(X[~te], gr[~te], p), ajustar_xgb(X[~te], gc[~te], p)
            for n in ARVORES:
                fora[p, n][0][te], fora[p, n][1][te] = mr(X[te], n), mc(X[te], n)

    def politica(qr, qc):
        """Menor multiplicador que respeita o limite; se nenhum respeita, o maior (como nas outras técnicas)."""
        for lam in ct.MULTIPLICADORES:
            e = ct.escolher(qr - lam * qc, mask)
            custo = float(gc[i, e].mean())
            if custo <= limite:
                break
        return lam, custo, float(gr[i, e].mean())

    notas = {t: politica(*q) for t, q in fora.items()}
    validos = {t: v for t, v in notas.items() if v[1] <= limite} or notas
    tam = max(sorted(validos, key=lambda t: (t[0], t[1])), key=lambda t: round(validos[t][2], 12))
    lam, custo, valor = notas[tam]
    mr, mc = ajustar_xgb(X, gr, tam[0]), ajustar_xgb(X, gc, tam[0])
    return {"politica": lambda V, M: ct.escolher(mr(V, tam[1]) - lam * mc(V, tam[1]), M), "profundidade": tam[0],
            "arvores": tam[1], "multiplicador": lam, "custo_treino": custo, "recompensa_treino": valor, "limite": limite}


def comparar(transicoes, familia: str) -> Dict:
    cs = ct.casos(transicoes, familia)
    onde = ct.partes(Counter(c.run for c in cs))
    f, runs = np.array([onde[c.run] for c in cs]), np.array([c.run for c in cs])
    X, mask, a, p, r, c = ct.matriz(cs)
    i = np.arange(len(cs))
    gr, gc = np.zeros((len(cs), ACOES)), np.zeros((len(cs), ACOES))
    esc = {k: np.zeros(len(cs), int) for k in ("rdl_n1", "fixa", "linucb", "arvore", "xgboost")}
    detalhe, tempos = [], []
    for k in range(ct.PARTES):
        te = f == k
        treino = [x for x, t in zip(cs, te) if not t]
        for g, y in ((gr, r), (gc, c)):
            g[te] = ct.dr(ct.ajustar(X[~te], a[~te], p[~te], y[~te])(X[te]), a[te], p[te], y[te])
        esc["rdl_n1"][te] = [x.ctx.n1_choice for x, t in zip(cs, te) if t]
        pols = {**ct.treinar(treino), "xgboost": treinar_xgb(treino)}
        for nome, d in pols.items():
            esc[nome][te] = d["politica"](X[te], mask[te])
        for j in np.flatnonzero(te):
            t0 = time.perf_counter()
            pols["xgboost"]["politica"](X[j:j + 1], mask[j:j + 1])
            tempos.append(1000 * (time.perf_counter() - t0))
        detalhe.append({"parte": k, "treino": len(treino), "teste": int(te.sum()),
                        "xgboost": {q: v for q, v in pols["xgboost"].items() if q != "politica"}})
    limite = max(ct.CFG.cost_limit, float(gc[i, esc["rdl_n1"]].mean()))
    valor = {n: {"recompensa": float(gr[i, e].mean()), "ic95": ct.intervalo(gr[i, e], runs, 0.95),
                 "snips": ct.snips(e, a, p, r), "custo": float(gc[i, e].mean()),
                 "acoes": {str(k): int(v) for k, v in sorted(Counter(e.tolist()).items())}} for n, e in esc.items()}

    def par(y, nivel):
        d = gr[i, esc["xgboost"]] - gr[i, esc[y]]
        lo, hi = ct.intervalo(d, runs, nivel)
        ds = valor["xgboost"]["snips"] - valor[y]["snips"]
        melhor = lo > 0 and ds > 0 and valor["xgboost"]["custo"] <= limite
        return {"diferenca": float(d.mean()), "ic": [lo, hi], "nivel": nivel, "snips": ds,
                "veredito": "melhor" if melhor else "pior" if hi < 0 else "sem diferença detectada",
                "decisoes_diferentes": int((esc["xgboost"] != esc[y]).sum())}

    return {"casos": len(cs), "execucoes": len(set(runs)), "limite_custo": limite, "politicas": valor, "partes": detalhe,
            "principal": {"xgboost_x_arvore": par("arvore", 0.975)},
            "secundarias": {f"xgboost_x_{y}": par(y, 0.95) for y in ("fixa", "linucb", "rdl_n1")},
            "tempo_ms": {"mediana": float(np.median(tempos)), "p99": float(np.quantile(tempos, 0.99)),
                         "maximo": float(max(tempos))}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dados", required=True)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    arq = Path(a.dados) / "transicoes.jsonl"
    T = ct.ler(arq)
    res = {"criterio": "experiments/tecnicas_n2/criterio_xgboost.md", "publication_eligible": False,
           "xgboost": xgb.__version__, "transicoes_sha256": hashlib.sha256(arq.read_bytes()).hexdigest(),
           "familias": {fam: comparar(T, fam) for fam in ct.FAMILIAS}}
    texto = json.dumps(res, indent=1, ensure_ascii=False)
    Path(a.json).write_text(texto + "\n", encoding="utf-8") if a.json else print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

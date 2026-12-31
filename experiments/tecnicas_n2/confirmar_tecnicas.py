#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Confirma em execuções novas o ganho das técnicas (critério: ``criterio_confirmacao.md``). As técnicas aprendem só com as 43
execuções N12X antigas; as novas servem apenas para medir.

    pip install -e ".[tecnicas]"
    python experiments/tecnicas_n2/confirmar_tecnicas.py --treino <pasta> --teste <pasta> [--mappo <familias_n12x>] --json saida.json

Cada pasta tem o ``transicoes.jsonl`` de ``extrair_transicoes_ric.py``. ``--mappo`` é a pasta com ``selection.json`` e as
políticas treinadas nas mesmas 43 execuções (ramo ``dados-brutos``).
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, Sequence

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xgboost_registro as xr  # noqa: E402

ct = xr.ct
PRINCIPAL = {"B": ("arvore", "rdl_n1"), "E": ("xgboost", "arvore")}
SECUNDARIAS = (("xgboost", "arvore"), ("arvore", "rdl_n1"), ("xgboost", "fixa"), ("arvore", "fixa"), ("xgboost", "rdl_n1"),
               ("linucb", "rdl_n1"), ("fixa", "rdl_n1"), ("mappo", "rdl_n1"), ("arvore", "mappo"), ("xgboost", "mappo"))


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def semente(run: str) -> str:
    return re.search(r"seed(\d+)", run).group(1)


def mappo_treinado(pasta: Path, familia: str):
    """A política que a seleção escolheu, conferida pelo sha256 gravado na seleção."""
    from cardl.marl.mappo import MAPPO
    from cardl.marl.train_familias import DIMS
    sel = json.loads((pasta / "selection.json").read_text(encoding="utf-8"))["families"][familia]["selected"]
    arq = pasta / f"fam_{familia}" / familia / f"mappo_seed{sel['seed']}" / "actor_critic.pt"
    if sha256(arq) != sel["sha256"]:
        raise SystemExit(f"{arq}: sha256 diferente do gravado na seleção")
    ag = MAPPO.load(str(arq), expected=DIMS)
    return lambda cs: np.array([int(np.argmax(ag.probabilities(k.obs, k.mask))) for k in cs])


def comparar(treino: Sequence, teste: Sequence, familia: str, mappo=None) -> Dict:
    """``treino`` e ``teste``: transições. O modelo de recompensa do estimador também vem só do treino."""
    tr, te = ct.casos(treino, familia), ct.casos(teste, familia)
    if comum := {semente(c.run) for c in tr} & {semente(c.run) for c in te}:
        raise SystemExit(f"família {familia}: sementes no treino e no teste: {sorted(comum)}")
    X, mask, a, p, r, c = ct.matriz(tr)
    V, vm, va, vp, vr, vc = ct.matriz(te)
    runs, i = np.array([k.run for k in te]), np.arange(len(te))
    gr, gc = (ct.dr(ct.ajustar(X, a, p, y)(V), va, vp, w) for y, w in ((r, vr), (c, vc)))
    pols = {**ct.treinar(tr), "xgboost": xr.treinar_xgb(tr)}
    esc = {"rdl_n1": np.array([k.ctx.n1_choice for k in te]), **{n: d["politica"](V, vm) for n, d in pols.items()}}
    if mappo:
        esc["mappo"] = mappo(te)
    limite = max(ct.CFG.cost_limit, float(gc[i, esc["rdl_n1"]].mean()))
    valor = {n: {"recompensa": float(gr[i, e].mean()), "ic95": ct.intervalo(gr[i, e], runs, 0.95),
                 "snips": ct.snips(e, va, vp, vr), "custo": float(gc[i, e].mean()),
                 "acoes": {str(k): int(v) for k, v in sorted(Counter(e.tolist()).items())}} for n, e in esc.items()}

    def par(x, y, nivel):
        d = gr[i, esc[x]] - gr[i, esc[y]]
        lo, hi = ct.intervalo(d, runs, nivel)
        ds = valor[x]["snips"] - valor[y]["snips"]
        melhor = lo > 0 and ds > 0 and valor[x]["custo"] <= limite
        return {"diferenca": float(d.mean()), "ic": [lo, hi], "nivel": nivel, "snips": ds,
                "veredito": "melhor" if melhor else "pior" if hi < 0 else "sem diferença detectada",
                "decisoes_diferentes": int((esc[x] != esc[y]).sum())}

    x, y = PRINCIPAL[familia]
    return {"casos_treino": len(tr), "casos": len(te), "execucoes": len(set(runs)), "limite_custo": limite,
            "casos_por_execucao": dict(sorted(Counter(runs.tolist()).items())), "politicas": valor,
            "aprendido": {n: {k: v for k, v in d.items() if k != "politica"} for n, d in pols.items()},
            "principal": {f"{x}_x_{y}": par(x, y, 0.975)},
            "secundarias": {f"{x}_x_{y}": par(x, y, 0.95) for x, y in SECUNDARIAS
                            if (x, y) != PRINCIPAL[familia] and x in esc and y in esc}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--treino", required=True, type=Path)
    ap.add_argument("--teste", required=True, type=Path)
    ap.add_argument("--mappo", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    arqs = {k: getattr(a, k) / "transicoes.jsonl" for k in ("treino", "teste")}
    T = {k: ct.ler(p) for k, p in arqs.items()}
    res = {"criterio": "experiments/tecnicas_n2/criterio_confirmacao.md", "publication_eligible": False,
           "xgboost": xr.xgb.__version__, "transicoes_sha256": {k: sha256(p) for k, p in arqs.items()},
           "familias": {f: comparar(T["treino"], T["teste"], f, a.mappo and mappo_treinado(a.mappo, f)) for f in ct.FAMILIAS}}
    texto = json.dumps(res, indent=1, ensure_ascii=False)
    a.json.write_text(texto + "\n", encoding="utf-8") if a.json else print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

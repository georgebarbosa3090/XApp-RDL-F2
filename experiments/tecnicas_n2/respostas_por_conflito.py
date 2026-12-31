#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Guarda a resposta de cada técnica em cada conflito registrado pela N12X: uma linha por conflito, num CSV.

    python experiments/tecnicas_n2/respostas_por_conflito.py --dados <pasta> --mappo <pasta> --out <pasta>

``--mappo``: a mesma pasta ``--out`` do ``comparar_tecnicas.py comparar``, com ``<família>/mappo<parte>``. Cada técnica
responde só na parte que não viu no treino. As notas ``recompensa_a*`` e ``custo_a*`` são as estimativas de cada ação
usadas na comparação: com elas e com as respostas, qualquer comparação pode ser refeita sem treinar de novo.
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comparar_tecnicas as ct  # noqa: E402

TECNICAS = ("rdl_n1", "fixa", "arvore", "linucb", "xgboost", "mappo")


def respostas(transicoes, familia: str, mappo: Path) -> List[Dict]:
    import xgboost_registro as xr
    cs = ct.casos(transicoes, familia)
    onde = ct.partes(Counter(c.run for c in cs))
    f = np.array([onde[c.run] for c in cs])
    X, mask, a, p, r, c = ct.matriz(cs)
    linhas: List[Dict] = [{} for _ in cs]
    for k in range(ct.PARTES):
        te = f == k
        treino, teste = [x for x, t in zip(cs, te) if not t], [x for x, t in zip(cs, te) if t]
        gr = ct.dr(ct.ajustar(X[~te], a[~te], p[~te], r[~te])(X[te]), a[te], p[te], r[te])
        gc = ct.dr(ct.ajustar(X[~te], a[~te], p[~te], c[~te])(X[te]), a[te], p[te], c[te])
        pols = {**ct.treinar(treino), "xgboost": xr.treinar_xgb(treino)}
        esc = {n: d["politica"](X[te], mask[te]) for n, d in pols.items()}
        esc["rdl_n1"] = np.array([x.ctx.n1_choice for x in teste])
        escolhida, todas, semente = ct.mappo_da_parte(mappo / familia / f"mappo{k}", familia)
        esc["mappo"] = escolhida(teste)
        sementes = {s: fn(teste) for s, fn in sorted(todas.items())}
        for j, i in enumerate(np.flatnonzero(te)):
            x = cs[i]
            linhas[i] = {
                "familia": familia, "parte": k, "execucao": x.run, "t": x.t,
                "xapps": "+".join(q["xapp_id"] for q in x.pedidos), "gnbs": "+".join(str(q["gnb"]) for q in x.pedidos),
                "parametros": "+".join(q["parameter"] for q in x.pedidos),
                "valores": "+".join(f"{float(q['value']):g}" for q in x.pedidos),
                "mudancas": "+".join(f"{q[1]:g}" for q in x.ctx.cands),
                "acao_sorteada": x.acao, "probabilidade": x.prob, "recompensa": x.recompensa, "custo": x.custo,
                **{f"recompensa_a{q}": float(gr[j, q]) if mask[i, q] > 0.5 else "" for q in range(ct.ef.ACTION_DIM)},
                **{f"custo_a{q}": float(gc[j, q]) if mask[i, q] > 0.5 else "" for q in range(ct.ef.ACTION_DIM)},
                **{n: int(esc[n][j]) for n in TECNICAS}, "mappo_semente_escolhida": semente or "",
                **{f"mappo_{s}": int(v[j]) for s, v in sementes.items()}}
    return linhas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dados", required=True)
    ap.add_argument("--mappo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--familias", nargs="+", default=list(ct.FAMILIAS), choices=ct.FAMILIAS)
    a = ap.parse_args(argv)
    arq, out = Path(a.dados) / "transicoes.jsonl", Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    T, entrada = ct.ler(arq), hashlib.sha256(arq.read_bytes()).hexdigest()
    for fam in a.familias:
        linhas = respostas(T, fam, Path(a.mappo))
        alvo = out / f"respostas_{fam}.csv"
        with open(alvo, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(linhas[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(linhas)
        res = {"arquivo": alvo.name, "conflitos": len(linhas), "transicoes_sha256": entrada,
               "sha256": hashlib.sha256(alvo.read_bytes()).hexdigest()}
        alvo.with_suffix(".json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(fam, len(linhas), "conflitos", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Família M na rede medida: manter os dois pedidos contra segurar o handover (docs/07 §16).

Usa só os conflitos da coleta, em que a ação foi sorteada, e a recompensa medida 1 s depois (a de ``comparar_tecnicas.py``).
Também refaz a conta sem o custo de mandar um comando. Intervalo de 95% por reamostragem das execuções. Uso, na raiz:

    python experiments/tecnicas_n2/conferir_familia_m.py <pasta com transicoes.jsonl> --json saida.json
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comparar_tecnicas import CFG, HOLD_ACTIONS, casos, ler, matriz  # noqa: E402


def media_e_ic(y, a, runs, n=10000):
    rng, nomes = np.random.default_rng(1), sorted(set(runs))
    onde = {u: np.flatnonzero(runs == u) for u in nomes}

    def contas(j):
        m, s = y[j][a[j] == 0], y[j][a[j] == 2]
        return (m.mean(), s.mean(), s.mean() - m.mean()) if len(m) and len(s) else None
    amostras = [contas(np.concatenate([onde[u] for u in rng.choice(nomes, len(nomes))])) for _ in range(n)]
    ics = np.percentile([x for x in amostras if x], [2.5, 97.5], axis=0).T
    return {k: {"media": float(v), "ic95": [float(i) for i in ic]}
            for k, v, ic in zip(("manter_os_dois", "segurar_o_handover", "diferenca"), contas(np.arange(len(y))), ics)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    p.add_argument("dados")
    p.add_argument("--json", required=True)
    args = p.parse_args()
    cs = casos(ler(Path(args.dados) / "transicoes.jsonl"), "M")
    _, _, a, _, r, _ = matriz(cs)
    runs = np.array([c.run for c in cs])
    novos = np.array([sum(not m[7] for i in HOLD_ACTIONS[int(x)] for m in c.ctx.sides[i]) for c, x in zip(cs, a)])
    saida = {"publication_eligible": False, "conflitos": len(cs), "execucoes": len(set(runs)),
             "manter_os_dois": int((a == 0).sum()), "segurar_o_handover": int((a == 2).sum()),
             "recompensa": media_e_ic(r, a, runs), "recompensa_sem_custo_do_comando": media_e_ic(r + CFG.c_control * novos, a, runs)}
    Path(args.json).write_text(json.dumps(saida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(saida, ensure_ascii=False))


if __name__ == "__main__":
    main()

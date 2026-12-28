"""Quantas decisões a RDL-N2 devolveu à RDL-N1 por haver mais pedidos do que a política aceita (docs/01 §6.1).

Lê o ``window_decision`` da ``kpm-probe`` em execuções da Fase 1 no RIC real, sem refazer nada. Conta resoluções, e não
conflitos diferentes: o mesmo conflito pode voltar em outra janela.

Uso: python experiments/closed_loop/contar_excesso_pedidos.py [--json saida.json] ../XApp-RDL-F1/experiments/runs/pr23ref_*
"""
import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

EXCESSO = re.compile(r"mais de \d+ candidatas")


def resolucoes(run: Path):
    with gzip.open(run / "ric" / "kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as f:
        for linha in f:
            evento = json.loads(linha)
            if evento.get("event") == "window_decision":
                yield from (evento.get("decision") or {}).get("resolutions") or []


def conta(runs) -> dict:
    por = defaultdict(lambda: {"execucoes": 0, "resolucoes": 0, "devolvidas_por_excesso": 0})
    familia, pedidos, xapps = Counter(), Counter(), Counter()
    for run in map(Path, runs):
        cenario = re.search(r"_(S\w+?)_", run.name)[1]
        por[cenario]["execucoes"] += 1
        for r in resolucoes(run):
            por[cenario]["resolucoes"] += 1
            if EXCESSO.search(r.get("fallback_reason") or ""):
                por[cenario]["devolvidas_por_excesso"] += 1
                familia[r.get("family")] += 1
                pedidos[len(r["involved"])] += 1
                xapps[" × ".join(sorted(f"{i.split('-')[0]} {i.split('-')[2]}" for i in r["involved"]))] += 1
    total = {k: sum(c[k] for c in por.values()) for k in ("execucoes", "resolucoes", "devolvidas_por_excesso")}
    return {"total": total, "por_cenario": dict(sorted(por.items())), "por_familia": dict(familia),
            "por_numero_de_pedidos": {str(k): v for k, v in sorted(pedidos.items())}, "por_xapps": dict(xapps.most_common())}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    texto = json.dumps(conta(a.execucoes), ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).write_text(texto + "\n", encoding="utf-8")
    print(texto)

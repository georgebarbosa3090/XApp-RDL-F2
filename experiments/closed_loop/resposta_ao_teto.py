# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Como cada fatia responde ao teto de PRB nas execuções gravadas da Fase 1: de onde saem as faixas de ``CellConfig``
(docs/05 §8). Usa as janelas com o mesmo teto há pelo menos 1 s, depois dos 2 s iniciais, de
``raw/closed_loop_log.jsonl`` (malha nativa e NORI). Mediana por cenário e teto.

  python experiments/closed_loop/resposta_ao_teto.py <dir das execuções> [--out saida.json]
"""
import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


def janelas(arquivo: Path):
    """(cenário, teto, uso de PRB, {"embb"|"outra": (oferta, vazão, atraso máximo)}) por célula e janela estável."""
    abre = gzip.open if arquivo.suffix == ".gz" else open
    oferta, fatia, desde, cenario = {}, {}, {}, None
    with abre(arquivo, "rt", encoding="utf-8") as fh:
        for r in map(json.loads, fh):
            if r.get("type") == "header":
                h = r.get("hello") or {}
                oferta = {int(k): float(v) for k, v in (h.get("ue_offered_mbps") or {}).items()}
                fatia = {int(k): int(v) for k, v in (h.get("ue_sst") or {}).items()}
                cenario = r.get("scenario")
            if r.get("type") != "window":
                continue
            kpm, t = r.get("kpm") or {}, r["t"]
            for c in kpm.get("cells") or []:
                teto, g = c.get("prb_quota"), c["gnb"]
                if desde.get(g, (None,))[0] != teto:
                    desde[g] = (teto, t)
                if teto is None or teto >= 100 or not c.get("prb_util") or t < 2.0 or t - desde[g][1] < 1.0:
                    continue
                s = {"embb": [0.0, 0.0, 0.0], "outra": [0.0, 0.0, 0.0]}
                for u in kpm.get("ues") or []:
                    if u.get("cell_id") == c["cell_id"] and u.get("connected"):
                        v = s["embb" if int(u.get("sst") or fatia.get(int(u["ue"]), 1)) == 1 else "outra"]
                        v[0] += oferta.get(int(u["ue"]), 0.0)
                        v[1] += float(u.get("thp_mbps") or 0.0)
                        v[2] = max(v[2], float(u.get("delay_ms") or 0.0))
                if s["embb"][0] > 0 and s["embb"][1] + s["outra"][1] > 0:
                    yield cenario, teto, float(c["prb_util"]), s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs")
    ap.add_argument("--out")
    a = ap.parse_args()
    grupos, execucoes = defaultdict(list), defaultdict(set)
    for f in sorted(Path(a.runs).glob("*/raw/closed_loop_log.jsonl*")):
        for cen, teto, uso, s in janelas(f):
            total = s["embb"][1] + s["outra"][1]
            cota = {"embb": teto / 100, "outra": 1 - teto / 100}
            grupos[cen, teto].append({
                "uso_de_prb": uso, "mbps_por_ponto_de_prb": total / (100 * uso),
                **{f"{n}_atendida": v[1] / v[0] if v[0] > 0 else None for n, v in s.items()},
                **{f"{n}_ocupacao_da_cota": uso * v[1] / total / cota[n] if v[0] > 0 else None for n, v in s.items()},
                "outra_atraso_max_ms": s["outra"][2] or None})
            execucoes[cen, teto].add(f.parts[-3])
    out = []
    for (cen, teto), linhas in sorted(grupos.items()):
        if len(linhas) < 20:
            continue
        med = {k: [x[k] for x in linhas if x[k] is not None] for k in linhas[0]}
        out.append({"cenario": cen, "teto_embb_pct": teto, "execucoes": len(execucoes[cen, teto]), "janelas": len(linhas),
                    **{k: round(median(v), 3) if v else None for k, v in med.items()}})
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n".join(json.dumps(x, ensure_ascii=False) for x in out))


if __name__ == "__main__":
    main()

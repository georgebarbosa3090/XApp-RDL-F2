# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Resposta de cada fatia ao teto de PRB no S8 do NORI v3.00, por disposição dos UEs: de onde saem as faixas dos feixes do
``BeamConfig`` (``cardl/marl/env_feixes.py``, docs/05 §10).

No 5G-LENA, o agendador divide os símbolos de cada slot entre os feixes ativos (``SymPerBeamType`` = ``LOAD_BASED``), e o
teto da fatia (o ``max`` do RIC Control) vale dentro de cada feixe. Com as fatias em feixes diferentes, a cota de uma
fatia não vira vazão como a eficiência média da célula prevê. Para cada disposição e fatia, o script ajusta

    vazão = min(oferta, R · min(f · cota, g))

em que R é a vazão da célula inteira para um UE (``R_MBPS``), f a fração do tempo que o feixe da fatia consegue quando
está sem atendimento e g o teto que a divisão do tempo com os outros feixes impõe. Com f = g = 1 é o modelo de um feixe
(``CellCapEnv``). O ajuste é feito por disposição (todas as sementes juntas) e por semente.

Janelas usadas: com o mesmo teto da janela anterior, a partir de t = 3 s, com a fatia de todos os UEs no KPM.

  python experiments/closed_loop/resposta_feixes.py <execuções>/s8tb_* <execuções>/s8rm_* ... [--out saida.json]
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

R_MBPS = 365.0       # um UE com a célula inteira: 76 Mb/s com 21 % no S8 e 238 Mb/s com 64 % na S8C com os UEs juntos
UE_MAX_MBPS = 147.5  # o que um UE sozinho alcança no NORI (S8 e S8B com 40 %: 146 a 147,5 Mb/s)
F_GRADE = [round(0.01 * i, 2) for i in range(5, 101)]
G_GRADE = [round(0.01 * i, 2) for i in range(2, 101)]


def le(run: Path):
    """(cenário, semente, disposição, oferta por fatia, nº de UEs por fatia, [(teto, eMBB, outra)])."""
    linhas = [json.loads(x) for x in (run / "raw/closed_loop_log.jsonl").open(encoding="utf-8")]
    cab = linhas[0]
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    pontos = tuple(tuple(p[:2]) for g in cen.get("ues", []) for p in (g.get("posicao") or {}).get("pontos", []))
    oferta = {int(k): float(v) for k, v in cab["hello"]["ue_offered_mbps"].items()}
    janelas, antes = [], None
    for w in (x for x in linhas if x["type"] == "window"):
        cel, ues = w["kpm"]["cells"][0], w["kpm"]["ues"]
        teto = cel["prb_quota"]
        if teto == antes and w["t"] >= 3 and cel["thp_mbps"] and ues and all(u.get("sst") for u in ues):
            janelas.append((float(teto), sum(u["thp_mbps"] for u in ues if u["sst"] == 1),
                            sum(u["thp_mbps"] for u in ues if u["sst"] != 1), {u["ue"]: u["sst"] for u in ues}))
        antes = teto
    sst = janelas[0][3] if janelas else {}
    of = {"embb": sum(v for k, v in oferta.items() if sst.get(k) == 1), "outra": sum(v for k, v in oferta.items() if sst.get(k, 1) != 1)}
    n = {"embb": sum(1 for v in sst.values() if v == 1), "outra": sum(1 for v in sst.values() if v != 1)}
    return cab["scenario"], cab["seed"], pontos, of, n, [j[:3] for j in janelas]


def preve(f: float, g: float, quer: float, cota_pct: float) -> float:
    return min(quer, R_MBPS * min(f * cota_pct / 100.0, g))


def ajusta(pontos):
    """(f, g, erro relativo médio ponderado) para [(cota %, quer, vazão medida, janelas)]."""
    melhor = None
    for f in F_GRADE:
        for g in G_GRADE:
            e = sum(n * abs(preve(f, g, q, c) - v) / max(v, 1.0) for c, q, v, n in pontos) / sum(n for *_, n in pontos)
            if melhor is None or e < melhor[2] - 1e-12:
                melhor = (f, g, e)
    return melhor


def tabela(runs):
    grupos = defaultdict(lambda: {"tetos": defaultdict(list), "sementes": defaultdict(lambda: defaultdict(list))})
    for run in runs:
        cen, semente, pontos, of, n, janelas = le(run)
        k = (cen, pontos)
        grupos[k]["oferta"], grupos[k]["ues"] = of, n
        for teto, e, o in janelas:
            grupos[k]["tetos"][teto].append((e, o))
            grupos[k]["sementes"][semente][teto].append((e, o))
    saida = []
    for (cen, pontos), g in sorted(grupos.items(), key=lambda x: str(x[0])):
        of, n = g["oferta"], g["ues"]
        quer = {f: min(of[f], n[f] * UE_MAX_MBPS) for f in ("embb", "outra")}

        def pontos_de(tetos):
            return {f: [(c if f == "embb" else 100.0 - c, quer[f], mean(x[i] for x in v), len(v)) for c, v in tetos.items()]
                    for i, f in enumerate(("embb", "outra"))}

        p = pontos_de(g["tetos"])
        ajuste = {f: dict(zip(("f", "g", "erro_relativo"), (round(a, 3) for a in ajusta(p[f])))) for f in p}
        por_semente = {}
        for s, tetos in sorted(g["sementes"].items()):
            if sum(1 for v in tetos.values() if len(v) >= 3) >= 2:            # pelo menos dois tetos com 3 janelas
                ps = pontos_de({c: v for c, v in tetos.items() if len(v) >= 3})
                por_semente[s] = {f: dict(zip(("f", "g", "erro_relativo"), (round(a, 3) for a in ajusta(ps[f])))) for f in ps}
        saida.append({
            "cenario": cen, "pontos_dos_ues": [list(x) for x in pontos], "oferta_mbps": of, "ues_por_fatia": n,
            "janelas": sum(len(v) for v in g["tetos"].values()),
            "tetos": [{"teto_embb_pct": c, "janelas": len(v), "embb_mbps": round(mean(x[0] for x in v), 1),
                       "outra_mbps": round(mean(x[1] for x in v), 1),
                       "previsto": {f: round(preve(ajuste[f]["f"], ajuste[f]["g"], quer[f], c if f == "embb" else 100 - c), 1)
                                    for f in ajuste}}
                      for c, v in sorted(g["tetos"].items())],
            "ajuste": ajuste, "ajuste_por_semente": por_semente})
    return saida


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    t = tabela([r for r in a.runs if (r / "raw/closed_loop_log.jsonl").is_file()])
    for g in t:
        print(f"{g['cenario']:4s} {g['pontos_dos_ues']} janelas {g['janelas']:5d} ajuste {g['ajuste']}")
        for s, aj in g["ajuste_por_semente"].items():
            print(f"      semente {s}: {aj}")
    if a.out:
        a.out.write_text(json.dumps({"r_mbps": R_MBPS, "ue_max_mbps": UE_MAX_MBPS, "disposicoes": t}, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

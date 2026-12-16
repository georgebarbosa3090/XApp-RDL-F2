# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Critério de aceitação do retreino com KPM por fatia (``CELULA_V3``, docs/05 §8), fixado antes do treino.

1. ``teste``: modelo, B0–B3, regra fixa sobre o mesmo KPM e limite superior, nos mesmos 1.000 episódios (9201–10200).
   As sementes 9001–9200 foram vistas no primeiro ensaio e ficaram fora. ``--ensaio`` usa 7001–7200. Diferenças pareadas por episódio, com IC 95 % por reamostragem.
2. ``s8``: as disputas gravadas no S8 do NORI v3.00 (pré-registro 14 da Fase 1), com o KPM por fatia de cada janela. A
   rede não é simulada de novo: conta-se o que o modelo escolheria no lugar de manter 79 %.

Aprovado para um teste no RIC real só se: violação evitável <= 5 %; recompensa acima da RDL-N1 **e** da regra fixa, com o
IC 95 % da diferença todo acima de zero; e, no S8, trocar os 79 % pelos 40 % da isac_radar em todas as disputas.

  python experiments/closed_loop/comparar_celula.py --selecao <selection.json> --runs <dir>/s8mappo_S8_* [--out saida.json]
"""
import argparse
import gzip
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np

F2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F2))

from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction  # noqa: E402

from cardl.engine import CARDLReasoning  # noqa: E402
from cardl.families import A, FamilyRegistry  # noqa: E402
from cardl.marl.env import N_AGENTS  # noqa: E402
from cardl.marl.env_celula import CELULA_V3, CellConfig  # noqa: E402
from cardl.marl.mappo import MAPPO, MappoConfig  # noqa: E402
from cardl.marl.train import evaluate, greedy_policy, references  # noqa: E402

TESTE, ENSAIO = list(range(9201, 10201)), list(range(7001, 7201))
OFERTA = {1: 300.0, 2: 300.0}                                      # oferta de cada UE no S8


def por_episodio(policy, sementes):
    rows = []
    for seed in sementes:
        env = CellConfig().make(seed)
        env.reset(seed=seed)
        total, done = 0.0, False
        while not done:
            _, r, _, done, _ = env.step(policy(env))
            total += r
        rows.append(total)
    return np.array(rows)


def teste(modelo, sementes):
    politicas = {"MODELO": greedy_policy(modelo), **references(CELULA_V3)}
    metricas = {n: {k: round(v, 4) for k, v in evaluate(p, sementes, CellConfig()).items()} for n, p in politicas.items()}
    ganho, rng, base = {}, np.random.default_rng(0), por_episodio(politicas["MODELO"], sementes)
    for ref in ("B3", "REGRA_KPM", "LIMITE"):
        d = base - por_episodio(politicas[ref], sementes)
        boot = rng.choice(d, size=(10_000, len(d))).mean(axis=1)
        ganho[ref] = {"media": round(float(d.mean()), 4), "ic95": [round(float(x), 4) for x in np.percentile(boot, [2.5, 97.5])]}
    return metricas, ganho, acertos(politicas, sementes[:200])


def acertos(politicas, sementes):
    """Nas disputas em que a opção muda a satisfação em mais de 0,02: parcela em que cada política fica com a melhor, ou a
    menos de 0,02 dela. Todas decidem sobre os mesmos estados (os da trajetória da RDL-N1)."""
    total, certo = 0, Counter()
    for seed in sementes:
        env = CellConfig().make(seed)
        env.reset(seed=seed)
        done = False
        while not done:
            casos = [(a, {k: env.score(a, v) for k, v in env.options(a).items()}) for a in range(N_AGENTS) if env.contested(a)]
            casos = [(a, v) for a, v in casos if max(v.values()) - min(v.values()) > 0.02]
            acoes = {n: p(env) for n, p in politicas.items()}
            total += len(casos)
            for n, ac in acoes.items():
                certo[n] += sum(v.get(ac[a], -1.0) >= max(v.values()) - 0.02 for a, v in casos)
            done = env.step(acoes["B3"])[3]
    return {"disputas": total, **{n: round(certo[n] / max(1, total), 3) for n in politicas}}


def disputas_s8(run: Path):
    """(candidatas novas, ação em vigor, KPM nativo) de cada disputa decidida com um teto já em vigor."""
    janelas = {round(r["t"]): r["kpm"] for r in map(json.loads, (run / "raw/closed_loop_log.jsonl").open(encoding="utf-8"))
               if r.get("type") == "window"}
    props, vigor = {}, None
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for e in map(json.loads, fh):
            if e["event"] != "window_decision":
                continue
            props.update({p["id"]: p for p in e["proposals"]})
            t = round(e["t_ms"] / 1000)
            for r in e["decision"].get("resolutions") or []:
                cands = [props[i] for i in r["involved"]]
                novas = [c for c in cands if c["t"] >= t - 1e-9]
                if vigor is not None and r["conflict_type"] == "DIRECT" and novas:
                    yield novas, vigor, janelas[t]
            for i in e["decision"].get("selected") or []:
                vigor = props[i]


def s8(modelo, runs):
    escolhas, confianca = Counter(), []
    for run in runs:
        for novas, vigor, kpm in disputas_s8(run):
            eng = CARDLReasoning.__new__(CARDLReasoning)
            eng.policy, eng.min_confidence, eng.families, eng._family = modelo, 0.5, FamilyRegistry(), A
            eng.committed_lookup = lambda node, alvo: SimpleNamespace(value=vigor["value"], action_id="em-vigor")
            eng.observe_kpm(kpm, OFERTA)
            acoes = [XAppAction(xapp_id=c["xapp_id"], node_id="gnb_0", parameter="PRB_QUOTA", value=float(c["value"]),
                                priority=int(c["priority"])) for c in novas]
            res, rec = eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, acoes))
            w = None if res is None else res.winning_actions[0]
            escolhas["RDL-N1 (confiança baixa)" if w is None else f"{vigor['value']:g} % -> {w.value:g} %"] += 1
            confianca.append(rec.confidence)
    return {"disputas": sum(escolhas.values()), "escolhas": dict(escolhas),
            "confianca_min": round(min(confianca), 3) if confianca else None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selecao", required=True)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--ensaio", action="store_true", help="sementes de ensaio; o resultado não conta para o critério")
    ap.add_argument("--out")
    a = ap.parse_args()
    sel = json.loads(Path(a.selecao).read_text(encoding="utf-8"))["selected"]
    if sel is None:
        print("nenhum modelo elegível: a RDL-N1 continua decidindo")
        return
    ckpt = Path(sel["checkpoint"])
    modelo = MAPPO.load(str(ckpt if ckpt.is_absolute() else F2 / ckpt))
    sementes = ENSAIO if a.ensaio else TESTE
    metricas, ganho, acerto = teste(modelo, sementes)
    nori = s8(modelo, [Path(r) for r in a.runs])
    criterio = {"violacao_ate_5pct": metricas["MODELO"]["critical_sla_violation_rate"] <= MappoConfig().cost_limit,
                "acima_da_rdl_n1": ganho["B3"]["ic95"][0] > 0, "acima_da_regra_fixa": ganho["REGRA_KPM"]["ic95"][0] > 0,
                "s8_troca_79_por_40": nori["disputas"] > 0 and set(nori["escolhas"]) == {"79 % -> 40 %"}}
    out = {"selecionado": sel, "ensaio": a.ensaio, "sementes": [sementes[0], sementes[-1]], "teste": metricas, "ganho_do_modelo": ganho,
           "acerto_nas_disputas_que_importam": acerto,
           "s8_gravado": nori, "criterio": criterio, "aprovado_para_o_ric": all(criterio.values()), "publication_eligible": False}
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

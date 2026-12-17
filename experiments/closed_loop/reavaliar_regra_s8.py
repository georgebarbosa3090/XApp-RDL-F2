# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Regra fixa com medidas (``regra_medida``, docs/05 §9) nas disputas gravadas do S8 no RIC real (pré-registro 15 da Fase 1).

Cada execução é refeita janela a janela no motor, com o KPM gravado. Em cada disputa que subiu à RDL-N2, compara a escolha
da ``regra``, a da ``regra_medida`` e a que foi gravada. A rede não é simulada de novo: a nota de cada opção é a satisfação
ponderada média **medida** com aquele teto, na mesma carga e semente, em qualquer um dos braços. Opção que nunca esteve em
vigor fica sem nota. Serve para desenvolver a regra, e não para aprová-la: o defeito foi visto nestas mesmas execuções.

``--episodios N`` compara as duas regras também em N episódios do ambiente de treino (que não tem feixes).

  python experiments/closed_loop/reavaliar_regra_s8.py --runs <dir>/s8tb_* [--episodios 1000] [--out saida.json]
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

F2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F2))

from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction  # noqa: E402

from cardl.engine import RULES, CARDLReasoning  # noqa: E402
from cardl.families import A, FamilyRegistry  # noqa: E402
from cardl.marl.env_celula import CELULA_V3, CellConfig, CapHistory, slice_kpm  # noqa: E402
from cardl.marl.train import evaluate, references  # noqa: E402

PESO_URLLC = CellConfig().critical_weight


def le(run: Path):
    linhas = [json.loads(x) for x in (run / "raw/closed_loop_log.jsonl").open(encoding="utf-8")]
    return linhas[0], [x for x in linhas if x["type"] == "window"]


def nota(kpm, oferta) -> float:
    s = slice_kpm(kpm, oferta, 0)
    return sum(w * min(1.0, s[f][0] / s[f][1]) for f, w in (("outra", PESO_URLLC), ("embb", 1 - PESO_URLLC)))


def motor(decisor, validade_s):
    eng = CARDLReasoning.__new__(CARDLReasoning)
    eng.policy, eng.min_confidence, eng.families, eng._family = None, 0.5, FamilyRegistry(), A
    eng.closed_loop_offered = {}
    eng.use_family_a(decisor)
    if eng.cap_history is not None:
        eng.cap_history = CapHistory(validade_s)
    return eng


def disputas(janela):
    """Candidatas novas das disputas de teto de PRB que subiram à RDL-N2 nesta janela, com o teto escolhido na hora."""
    props = {p["id"]: p for p in janela["proposals"]}
    for r in janela["decision"].get("resolutions") or []:
        novas = [props[i] for i in r["involved"] if i in props]
        if r.get("level") == "N2" and r["conflict_type"] == "DIRECT" and novas:
            venceu = props.get(r["winners"][0])
            yield novas, None if venceu is None else float(venceu["value"]), r["source"]


def refaz(run: Path, validade_s: float):
    cabecalho, janelas = le(run)
    oferta = cabecalho["hello"]["ue_offered_mbps"]
    motores = {d: motor(d, validade_s) for d in RULES}
    for j in janelas:
        teto = float(j["kpm"]["cells"][0]["prb_quota"])
        vigor = None if teto == 100.0 else SimpleNamespace(value=teto, action_id="em-vigor")
        for eng in motores.values():
            eng.committed_lookup = lambda node, alvo, vigor=vigor: vigor
            eng.observe_kpm(j["kpm"], oferta)
        for novas, gravada, fonte in disputas(j):
            acoes = [XAppAction(xapp_id=c["xapp_id"], node_id="gnb_0", parameter="PRB_QUOTA", value=float(c["value"]),
                                priority=int(c["priority"])) for c in novas]
            escolha = {d: float(eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, list(acoes)))[0]
                                .winning_actions[0].value) for d, eng in motores.items()}
            yield {"t": j["t"], "em_vigor": teto, "opcoes": sorted({teto, *(float(c["value"]) for c in novas)}),
                   "gravada": teto if gravada is None else gravada, "fonte": fonte, **escolha}


def medidas(runs):
    """(carga, semente) -> teto -> satisfação ponderada média das janelas medidas com ele, em todos os braços."""
    soma = defaultdict(lambda: defaultdict(list))
    for run in runs:
        cab, janelas = le(run)
        for j in janelas:
            if j["kpm"]["cells"][0]["thp_mbps"]:
                soma[cab["scenario"], cab["seed"]][float(j["kpm"]["cells"][0]["prb_quota"])].append(
                    nota(j["kpm"], cab["hello"]["ue_offered_mbps"]))
    return {k: {teto: sum(v) / len(v) for teto, v in tetos.items()} for k, tetos in soma.items()}


def reavalia(runs, validade_s):
    notas, detalhe = medidas(runs), []
    for run in runs:
        cab, _ = le(run)
        if cab["baseline"].startswith("N12"):
            medido = notas[cab["scenario"], cab["seed"]]
            for d in refaz(run, validade_s):
                detalhe.append({"carga": cab["scenario"], "braco": cab["baseline"], "semente": cab["seed"], **d,
                                "nota_medida": {f"{o:g}": round(medido[o], 3) if o in medido else None for o in d["opcoes"]}})
    resumo = {}
    for carga in sorted({d["carga"] for d in detalhe}):
        ds = [d for d in detalhe if d["carga"] == carga]
        com_nota = [d for d in ds if None not in d["nota_medida"].values()]
        resumo[carga] = {"disputas": len(ds), "com_todas_as_opcoes_medidas": len(com_nota)}
        for regra in RULES:
            perda = [max(d["nota_medida"].values()) - d["nota_medida"][f"{d[regra]:g}"] for d in com_nota]
            resumo[carga][regra] = {"ficou_com_a_melhor_medida": sum(p <= 0.02 for p in perda),
                                    "perda_media": round(sum(perda) / len(perda), 4) if perda else None,
                                    "perda_maxima": round(max(perda), 4) if perda else None}
        resumo[carga]["mudou_de_escolha"] = sum(d["regra"] != d["regra_medida"] for d in ds)
    regra = [d for d in detalhe if d["fonte"] == RULES["regra"]]
    return {"validade_s": validade_s, "resumo": resumo,
            "conferencia": {"disputas_decididas_pela_regra": len(regra), "refeitas_iguais": sum(d["regra"] == d["gravada"] for d in regra)},
            "disputas": detalhe}


def ambiente(n):
    sementes, refs = list(range(10201, 10201 + n)), references(CELULA_V3)

    def recompensas(politica):
        out = []
        for seed in sementes:
            env, total, done = CellConfig().make(seed), 0.0, False
            env.reset(seed=seed)
            while not done:
                _, r, _, done, _ = env.step(politica(env))
                total += r
            out.append(total)
        return np.array(out)
    d = recompensas(refs["REGRA_MEDIDA"]) - recompensas(refs["REGRA_KPM"])
    boot = np.random.default_rng(0).choice(d, size=(10_000, n)).mean(axis=1)
    return {"sementes": [sementes[0], sementes[-1]],
            "metricas": {b: {k: round(v, 4) for k, v in evaluate(refs[b], sementes, CellConfig()).items()}
                         for b in ("B3", "REGRA_KPM", "REGRA_MEDIDA", "LIMITE")},
            "ganho_da_regra_medida": {"media": round(float(d.mean()), 4),
                                      "ic95": [round(float(x), 4) for x in np.percentile(boot, [2.5, 97.5])]}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--validade", type=float, default=CapHistory().max_age_s, help="validade de uma medida, em segundos")
    ap.add_argument("--episodios", type=int, default=0)
    ap.add_argument("--out")
    a = ap.parse_args()
    out = {"publication_eligible": False, "execucoes": len(a.runs), **reavalia([Path(r) for r in a.runs], a.validade)}
    if a.episodios:
        out["ambiente_de_treino"] = ambiente(a.episodios)
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "disputas"}, ensure_ascii=False, indent=1))
    vistas = set()
    for d in out["disputas"]:
        linha = (d["carga"], d["semente"], d["em_vigor"], tuple(d["opcoes"]), d["regra"], d["regra_medida"])
        if d["regra"] != d["regra_medida"] and linha not in vistas:
            vistas.add(linha)
            print(d["carga"], d["braco"], d["semente"], f"t={d['t']:g} em vigor {d['em_vigor']:g} %: regra {d['regra']:g} %,",
                  f"regra_medida {d['regra_medida']:g} %, notas medidas {d['nota_medida']}")


if __name__ == "__main__":
    main()

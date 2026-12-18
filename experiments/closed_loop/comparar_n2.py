# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Bandido contextual e IPPO contra o MAPPO da família A (docs/05 §10), com o critério fixado antes do treino.

Políticas, todas no ambiente ``CELULA_V3`` e nos mesmos 1.000 episódios nunca usados antes (11201–12200):

- ``MAPPO``: o modelo selecionado em ``experiments/training_celula/selection.json``, como o motor decide (ordem
  canônica e RDL-N1 com confiança abaixo de 0,5); ``MAPPO_SEM_RESERVA``: o mesmo, sempre com a ação do modelo;
- ``IPPO``: o mesmo treino com o crítico por agente (``MappoConfig.ippo``), selecionado pela mesma regra (§3);
- ``LINUCB``: bandido contextual, uma decisão por janela, selecionado pela mesma regra;
- referências: ``REGRA_MEDIDA`` (em uso), ``REGRA_KPM``, ``B3`` (RDL-N1) e ``LIMITE`` (melhor escolha de cada janela).

Critério (diferenças pareadas por episódio, IC 95 % por reamostragem com 10.000 réplicas):

1. **horizonte do MAPPO:** compensa só se ``MAPPO − LINUCB`` tiver o IC 95 % todo acima de zero;
2. **crítico central:** faz diferença só se ``MAPPO − IPPO`` tiver o IC 95 % todo acima de zero (todo abaixo: o IPPO é
   melhor; cruzando o zero: sem diferença detectável);
3. as duas comparações valem só para políticas com violação evitável de no máximo 5 % no teste.

  python experiments/closed_loop/comparar_n2.py --out experiments/training_celula/comparacao_n2.json
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

F2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F2))

from cardl.marl.bandit import LinUCB  # noqa: E402
from cardl.marl.baselines import BASELINES  # noqa: E402
from cardl.marl.env_celula import CellConfig, MeasuredRule, kpm_rule, oracle  # noqa: E402
from cardl.marl.mappo import MAPPO, MappoConfig  # noqa: E402
from cardl.marl.select import VALIDATION_SEEDS_V3, select  # noqa: E402
from cardl.marl.train import bandit_policy, evaluate, greedy_policy, mappo_policy  # noqa: E402

TESTE_N2 = list(range(11201, 12201))
LIMITE_CUSTO = MappoConfig().cost_limit


def episodios(factory, sementes):
    """Recompensa e violação evitável de cada episódio; ``factory()`` dá uma política nova por episódio (a regra com
    medidas guarda memória e não pode levar a de um episódio para o outro)."""
    out = {"recompensa": [], "violacao": [], "outra": [], "embb": [], "trocas": []}
    for seed in sementes:
        env, policy = CellConfig().make(seed), factory()
        env.reset(seed=seed)
        total, done, cost, sat0, sat1, trocas = 0.0, False, [], [], [], []
        while not done:
            antes = tuple(env.caps)
            _, r, c, done, info = env.step(policy(env))
            total += r
            cost.append(c); sat0.append(info.satisfaction[0]); sat1.append(info.satisfaction[1])
            trocas.append(sum(a != b for a, b in zip(antes, info.caps)))
        out["recompensa"].append(total); out["violacao"].append(np.mean(cost))
        out["outra"].append(np.mean(sat0)); out["embb"].append(np.mean(sat1)); out["trocas"].append(np.mean(trocas))
    return {k: np.array(v) for k, v in out.items()}


def resumo(e):
    return {"recompensa": round(float(e["recompensa"].mean()), 4), "violacao_evitavel": round(float(e["violacao"].mean()), 4),
            "outra_fatia_atendida": round(float(e["outra"].mean()), 4), "embb_atendida": round(float(e["embb"].mean()), 4),
            "trocas_de_teto_por_janela": round(float(e["trocas"].mean()), 4)}


def diferenca(a, b, rng):
    d = a["recompensa"] - b["recompensa"]
    boot = rng.choice(d, size=(10_000, len(d))).mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"media": round(float(d.mean()), 4), "ic95": [round(float(lo), 4), round(float(hi), 4)],
            "relativa_pct": round(100 * float(d.mean() / abs(b["recompensa"].mean())), 2)}


def selecionar_linucb(pasta: Path, sementes):
    """A regra da §3 para o bandido: validação em 8001–8100, violação até o limite do CMDP, maior recompensa."""
    cands = []
    for s in sementes:
        f = pasta / f"linucb_seed{s}" / "linucb.npz"
        if not f.is_file():
            cands.append({"seed": s, "eligible": False, "reason": "checkpoint ausente"})
            continue
        m = evaluate(bandit_policy(LinUCB.load(str(f))), VALIDATION_SEEDS_V3, CellConfig())
        ok = m["critical_sla_violation_rate"] <= LIMITE_CUSTO
        cands.append({"seed": s, "eligible": ok, "checkpoint": f.relative_to(F2).as_posix() if f.is_relative_to(F2) else str(f),
                      "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "validation": m})
    ok = [c for c in cands if c["eligible"]]
    best = min(ok, key=lambda c: (-c["validation"]["episode_reward_mean"], c["validation"]["critical_sla_violation_rate"], c["seed"])) if ok else None
    return {"candidates": cands, "selected": None if best is None else {k: best[k] for k in ("seed", "checkpoint", "sha256")}}


def caminho(p: str) -> Path:
    return Path(p) if Path(p).is_absolute() else F2 / p


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mappo-selecao", default="experiments/training_celula/selection.json")
    ap.add_argument("--ippo-dir", default="experiments/training_celula_ippo")
    ap.add_argument("--linucb-dir", default="experiments/training_celula_linucb")
    ap.add_argument("--sementes", nargs="+", type=int, default=[101, 102, 103])
    ap.add_argument("--episodios", type=int, default=len(TESTE_N2), help="menos episódios só para ensaio")
    ap.add_argument("--out")
    a = ap.parse_args()
    teste = TESTE_N2[:a.episodios]

    sel_mappo = json.loads(caminho(a.mappo_selecao).read_text(encoding="utf-8"))["selected"]
    mappo = MAPPO.load(str(caminho(sel_mappo["checkpoint"])))
    sel_ippo = select(caminho(a.ippo_dir), a.sementes)
    sel_lin = selecionar_linucb(caminho(a.linucb_dir), a.sementes)

    politicas = {"MAPPO": lambda: greedy_policy(mappo), "MAPPO_SEM_RESERVA": lambda: mappo_policy(mappo),
                 "REGRA_MEDIDA": MeasuredRule, "REGRA_KPM": lambda: kpm_rule, "B3": lambda: BASELINES["B3"], "LIMITE": lambda: oracle}
    if sel_ippo["selected"]:
        ippo = MAPPO.load(str(caminho(sel_ippo["selected"]["checkpoint"])))
        politicas["IPPO"] = lambda: greedy_policy(ippo)
    if sel_lin["selected"]:
        lin = LinUCB.load(str(caminho(sel_lin["selected"]["checkpoint"])))
        politicas["LINUCB"] = lambda: bandit_policy(lin)

    eps = {n: episodios(f, teste) for n, f in politicas.items()}
    rng = np.random.default_rng(0)
    pares = [("MAPPO", "LINUCB"), ("MAPPO", "IPPO"), ("MAPPO", "REGRA_MEDIDA"), ("LINUCB", "REGRA_MEDIDA"),
             ("IPPO", "REGRA_MEDIDA"), ("MAPPO", "B3"), ("LINUCB", "B3")]
    dif = {f"{x} - {y}": diferenca(eps[x], eps[y], rng) for x, y in pares if x in eps and y in eps}
    tab = {n: resumo(e) for n, e in eps.items()}

    def leitura(x, y, sim, nao, melhor):
        k = f"{x} - {y}"
        if k not in dif:
            return f"{y} sem política selecionada"
        if any(tab[p]["violacao_evitavel"] > LIMITE_CUSTO for p in (x, y)):
            return "não se aplica: violação evitável acima de 5 % no teste"
        lo, hi = dif[k]["ic95"]
        return sim if lo > 0 else (melhor if hi < 0 else nao)

    criterio = {
        "horizonte_do_mappo": leitura("MAPPO", "LINUCB", "compensa: o MAPPO supera o bandido",
                                      "não compensa: o bandido alcança o MAPPO", "não compensa: o bandido supera o MAPPO"),
        "critico_central": leitura("MAPPO", "IPPO", "faz diferença: o MAPPO supera o IPPO",
                                   "sem diferença detectável", "o IPPO supera o MAPPO"),
    }
    out = {"sementes_teste": [teste[0], teste[-1]], "episodios": len(teste), "mappo": sel_mappo,
           "selecao_ippo": sel_ippo, "selecao_linucb": sel_lin, "teste": tab, "diferencas": dif,
           "criterio": criterio, "publication_eligible": False}
    if a.out:
        caminho(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"teste": tab, "diferencas": dif, "criterio": criterio}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

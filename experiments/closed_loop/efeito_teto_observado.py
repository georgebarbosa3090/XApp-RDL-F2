"""Efeito do teto de PRB que a família A observa: 50 % fixo (defeito até 2026-12-16) contra o teto em vigor.

Até essa data, ``CARDLReasoning._observation`` procurava o teto em vigor no SDL, que não o guarda, e usava sempre 50 %.
Duas medidas, sem treinar nem implantar nada (docs/05 §6):

1. ``registros``: refaz, com o código de observação do motor, as disputas diretas de teto de PRB gravadas pela kpm-probe
   (``kpm_probe_events.jsonl`` da Fase 1). O teto em vigor é o último que a RAN confirmou no mesmo alvo, na execução.
   A maioria foi decidida pela RDL-N1: conta-se o que o MAPPO decidiria, não o que aconteceu. Mede também se a escolha
   muda com a ordem das candidatas e se difere da RDL-N1.
2. ``calibrado``: joga os episódios de teste do ambiente calibrado (docs/05, sementes 9001–9020) com a observação do
   treino e com a que o motor monta. Não é evidência de RAN.

Uso (WSL, com DBaaS e a Fase 1 no PYTHONPATH):
  python experiments/closed_loop/efeito_teto_observado.py ../XApp-RDL-F1/experiments/xapp_logs [--out resultado.json]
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

from src.conflict_types import XAppAction  # noqa: E402

from cardl.engine import CARDLReasoning  # noqa: E402
from cardl.marl.baselines import b3_hrdl  # noqa: E402
from cardl.marl.env import ACTION_DIM, N_AGENTS, SLOTS, CalibratedSliceEnv, EnvConfig  # noqa: E402
from cardl.marl.mappo import MAPPO  # noqa: E402
from cardl.marl.train import evaluate, mappo_policy  # noqa: E402

MODELOS = {"77f88301 (até 2026-12-13)": "experiments/training/mappo_seed101/actor_critic.pt",
           "bbbef58d (em uso)": "experiments/training_20261214/mappo_seed101/actor_critic.pt"}
TESTE = list(range(9001, 9021))
CONFIANCA = 0.5                                # CARDL_MIN_CONFIDENCE
I_TETO = N_AGENTS + 2
RESERVA = "RDL-N1"


def motor(teto, vazao=None):
    """Só a montagem da observação do motor, com o teto em vigor e a vazão (Mb/s) dados."""
    m = CARDLReasoning.__new__(CARDLReasoning)
    m.base_throughput_mbps, m.memory, m.latest_kpm = 151.488, None, None
    m.committed_lookup = lambda node, alvo: None if teto is None else SimpleNamespace(value=teto)
    m.kpm_by_node = {} if vazao is None else {"g": SimpleNamespace(node_id="g", drb_thp_dl=vazao)}
    return m


def decide(modelo, candidatas, teto, vazao=None):
    """Índice da candidata escolhida, ou a reserva (no-op ou confiança baixa), e a confiança."""
    mask = np.zeros(ACTION_DIM, dtype=np.float32)
    mask[:len(candidatas)] = 1.0
    p = modelo.probabilities(motor(teto, vazao)._observation(candidatas), mask)
    a = int(np.argmax(p))
    return (a if a < len(candidatas) and p[a] >= CONFIANCA else RESERVA), float(p[a])


# ---------------------------------------------------------------------- 1. disputas gravadas
def disputas(arquivo: Path):
    """(candidatas na ordem do conflito, teto em vigor ou None, resolução gravada) de cada disputa direta de PRB."""
    em_vigor, enviados, propostas, vistas, out = {}, [], {}, set(), []
    abre = gzip.open if arquivo.suffix == ".gz" else open
    for linha in abre(arquivo, "rt", encoding="utf-8"):
        e = json.loads(linha)
        if e.get("event") == "control_outcome" and enviados:   # respostas na ordem dos pedidos
            pedido = enviados.pop(0)
            em_vigor.update(pedido if e.get("outcome") == "ACK" else {})
        d = e.get("decision")
        if e.get("event") not in ("control_request", "control_decision") or not isinstance(d, dict):
            continue
        propostas.update({p["action_id"]: p for p in d.get("proposals") or []})
        for r in d.get("resolutions") or []:
            inv = [propostas.get(i) for i in r.get("involved") or []]
            chave = (r.get("t_route"), tuple(r.get("involved") or []))
            if r.get("conflict_type") != "DIRECT" or None in inv or {p["parameter"] for p in inv} != {"PRB_QUOTA"} \
                    or chave in vistas:
                continue
            vistas.add(chave)
            out.append(([XAppAction(xapp_id=p["xapp_id"], node_id="g", parameter="PRB_QUOTA", value=float(p["value"]),
                                    priority=int(p["priority"])) for p in inv], em_vigor.get(inv[0].get("target")), r))
        if e["event"] == "control_request":
            escolhidas = [p if isinstance(p, dict) else propostas.get(p) or {} for p in d.get("selected") or []]
            enviados.append({p.get("target"): float(p["value"]) for p in escolhidas if p.get("parameter") == "PRB_QUOTA"})
    return out


def registros(raizes, modelos):
    casos, execucoes, mais_de_3 = [], Counter(), 0
    for raiz in raizes:
        for f in sorted(p for p in Path(raiz).rglob("*events.jsonl*") if "probe" in p.name):
            for cands, teto, r in disputas(f):
                if len(cands) > SLOTS:
                    mais_de_3 += 1
                    continue
                casos.append((f.parent.name, cands, teto, r))
                execucoes[f.parent.name] += 1
    out = {"execucoes": len(execucoes), "disputas": len(casos), "com_teto_confirmado": sum(c[2] is not None for c in casos),
           "mais_de_3_candidatas": mais_de_3, "decididas_pelo_mappo": [], "modelos": {}}
    vazoes = [None] + [151.488 * x / 20 for x in range(1, 21)]
    for nome, m in modelos.items():
        res = {"com_teto": Counter(), "sem_teto_100": Counter(), "por_vazao": Counter(), "trocas": Counter(),
               "escolha_corrigida": Counter(), "contra_a_rdl_n1": Counter(), "ordem_invertida": Counter()}
        for _, cands, teto, r in casos:
            hoje = decide(m, cands, None)[0]
            alvo = "com_teto" if teto is not None else "sem_teto_100"
            real = decide(m, cands, 100.0 if teto is None else teto)[0]
            res[alvo]["muda" if real != hoje else "igual"] += 1
            res["escolha_corrigida"]["posição %s de %d" % (real, len(cands)) if real != RESERVA else RESERVA] += 1
            if r.get("source") != "MAPPO":
                ganhou = next((i for i, w in enumerate(r["involved"]) if w in r["winners"]), None)
                res["contra_a_rdl_n1"]["igual" if real in (RESERVA, ganhou) else "diferente"] += 1
            inv = decide(m, cands[::-1], 100.0 if teto is None else teto)[0]
            inv = inv if inv == RESERVA else len(cands) - 1 - inv
            res["ordem_invertida"]["muda" if inv != real else "igual"] += 1
            if teto is not None:
                if real != hoje:
                    xapp = lambda a: a if a == RESERVA else cands[a].xapp_id  # noqa: E731
                    res["trocas"][f"{xapp(hoje)} -> {xapp(real)} (em vigor {teto:g} %)"] += 1
                res["por_vazao"]["muda em alguma vazão" if any(
                    decide(m, cands, teto, v)[0] != decide(m, cands, None, v)[0] for v in vazoes) else "igual em todas"] += 1
        out["modelos"][nome] = {k: dict(v) for k, v in res.items()}
    for run, cands, teto, r in casos:
        if r.get("source") == "MAPPO":
            out["decididas_pelo_mappo"].append({
                "execucao": run, "gravada": [r["winners"], r["confidence"]], "teto_em_vigor": teto,
                "refeita": {n: {"50 %": decide(m, cands, None), "em vigor": decide(m, cands, teto)} for n, m in modelos.items()}})
    return out


# ---------------------------------------------------------------------- 2. ambiente calibrado
# Campos que o motor não conhece e preenche com valor fixo (a demanda da fatia vem da vazão do KPM)
TETO, OUTRA_FATIA, SATISFACAO = {I_TETO: 0.5}, {N_AGENTS + 1: 0.5, N_AGENTS + 3: 0.5}, {N_AGENTS + 4: 1.0}


def politica(modelo, fixos, reserva_n1: bool):
    """Política gulosa com os campos ``fixos`` da observação e, como no motor, no-op e confiança baixa na RDL-N1."""
    def age(env):
        reserva, out = None, []
        for a in range(N_AGENTS):
            obs = env.observe(a)
            for i, v in fixos.items():
                obs[i] = v
            p = modelo.probabilities(obs, env.action_mask(a))
            k = int(np.argmax(p))
            if reserva_n1 and (k >= SLOTS or p[k] < CONFIANCA):
                reserva = reserva or b3_hrdl(env)
                k = reserva[a]
            out.append(k)
        return out
    return age


def calibrado(modelos):
    cfg = EnvConfig()
    out = {"RDL-N1": evaluate(b3_hrdl, TESTE, cfg)}
    for nome, m in modelos.items():
        neutros = {**OUTRA_FATIA, **SATISFACAO}
        variantes = {"observação do treino": mappo_policy(m), "só o teto fixo em 50 %": politica(m, TETO, False),
                     "só a outra fatia fixa": politica(m, OUTRA_FATIA, False),
                     "só a satisfação fixa em 1": politica(m, SATISFACAO, False),
                     "só a reserva do motor (no-op vai à RDL-N1)": politica(m, {}, True),
                     "campos do motor, sem a reserva": politica(m, {**neutros, **TETO}, False),
                     "motor, teto fixo em 50 % (antes)": politica(m, {**neutros, **TETO}, True),
                     "motor, teto em vigor (corrigido)": politica(m, neutros, True)}
        res = {k: evaluate(v, TESTE, cfg) for k, v in variantes.items()}
        antes, depois, dif, n = variantes["motor, teto fixo em 50 % (antes)"], variantes["motor, teto em vigor (corrigido)"], 0, 0
        for s in TESTE:                          # mesmos estados: a trajetória da política corrigida
            env, fim = CalibratedSliceEnv(cfg, seed=s), False
            env.reset(seed=s)
            while not fim:
                x, y = antes(env), depois(env)
                dif, n = dif + sum(i != j for i, j in zip(x, y)), n + N_AGENTS
                _, _, _, fim, _ = env.step(y)
        out[nome] = {"variantes": res, "decisoes_que_mudam": [dif, n]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("registros", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    modelos = {n: MAPPO.load(str(F2 / c)) for n, c in MODELOS.items()}
    res = {"registros": registros(a.registros, modelos), "calibrado": calibrado(modelos), "publication_eligible": False}
    texto = json.dumps(res, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()

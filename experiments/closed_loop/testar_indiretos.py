#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Os conflitos indiretos fora do escopo seriam melhor atendidos pelo MAPPO? (docs/07 §15)

Indireto fora do escopo: conflito ``INDIRECT`` de dois lados cujos parâmetros não formam nenhuma família de
``cardl/families.py``, sem xApp de teste. O teste trata esses conflitos como uma família provisória (``I``) e usa o mesmo
ambiente, treinador e regra de seleção das famílias B, C, D e E. Nada aqui entra no motor.

Uso:
    python experiments/closed_loop/testar_indiretos.py <dados de extrair_transicoes_ric.py> --contar
    python experiments/closed_loop/testar_indiretos.py <dados> --out <pasta> [--seeds 201 ... 210] [--episodes 800]
"""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np

from cardl.families import classify_params, involves_test_xapp
from cardl.marl.env_familias import (EnvConfig, action_mask, contexts_from_transitions, fit_effects, fixed_policy, n1_policy,
                                     observation)
from cardl.marl.mappo import MAPPO, MappoConfig
from cardl.marl.train_familias import DIMS, VALIDATION_SEEDS, evaluate, greedy, sha256_file, split, train_seed

I = "I"


def marcar(transitions):
    """Marca os indiretos fora do escopo com a família provisória e conta os conflitos."""
    c = {"conflitos": 0, "indiretos_fora": 0, "n1_manteve_os_dois": 0, "execucoes": 0, "pares": Counter(),
         "por_execucao": Counter()}
    vistos = {}
    for rec in transitions:
        props = vistos.setdefault(rec.get("run_id", ""), {})
        props.update({p["id"]: p for p in rec.get("proposals") or []})
        for r in rec.get("resolutions") or []:
            c["conflitos"] += 1
            inv = [props.get(i) for i in r.get("involved") or []]
            if r.get("conflict_type") != "INDIRECT" or len(inv) < 2 or any(p is None for p in inv):
                continue
            xapps, params = [p["xapp_id"] for p in inv], [p["parameter"] for p in inv]
            if involves_test_xapp(xapps) or classify_params("INDIRECT", params, xapps) is not None:
                continue
            r["family"] = I
            c["indiretos_fora"] += 1
            c["n1_manteve_os_dois"] += set(r.get("winners") or []) == set(r["involved"])
            c["pares"][" x ".join(sorted({f"{p['xapp_id']} {p['parameter']}" for p in inv}))] += 1
            c["por_execucao"][rec.get("run_id", "")] += 1
    c["execucoes"] = len(vistos)
    return c


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dados", type=Path)
    p.add_argument("--contar", action="store_true", help="só contagens, sem nenhum efeito calculado")
    p.add_argument("--out", type=Path)
    p.add_argument("--seeds", nargs="+", type=int, default=list(range(201, 211)))
    p.add_argument("--episodes", type=int, default=800)
    a = p.parse_args(argv)
    transitions = [json.loads(l) for l in open(a.dados / "transicoes.jsonl", encoding="utf-8")]
    contagem = marcar(transitions)
    ctx = contexts_from_transitions(transitions, [I])[I]
    partes = split(ctx) if ctx else {"train": [], "valid": [], "rule": ""}
    partes["valid"] = [c for c in partes["valid"] if c.n1_choice >= 0]
    res = {"schema": "xapp-rdl-f2/indiretos-fora-do-escopo/v1", "publication_eligible": False,
           **{k: v for k, v in contagem.items() if not isinstance(v, Counter)},
           "pares": dict(contagem["pares"].most_common()), "execucoes_com_indireto": len(contagem["por_execucao"]),
           "contextos": len(ctx), "contextos_distintos": len(set(ctx)), "treino": len(partes["train"]),
           "validacao": len(partes["valid"]), "escolhas_n1": {str(k): v for k, v in Counter(c.n1_choice for c in ctx).items()},
           "lado_em_vigor": sum(any(m[7] for s in c.sides for m in s) for c in ctx)}
    if a.contar:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    if a.out is None:
        p.error("--out é obrigatório sem --contar")
    a.out.mkdir(parents=True, exist_ok=True)
    handovers = [json.loads(l) for l in open(a.dados / "handovers.jsonl", encoding="utf-8")]
    data_sha = {f: sha256_file(a.dados / f) for f in ("transicoes.jsonl", "handovers.jsonl", "manifesto.json")
                if (a.dados / f).exists()}
    model, env_cfg = fit_effects(transitions, handovers), EnvConfig()

    def mede(politica):
        return evaluate(politica, I, partes["valid"], model, VALIDATION_SEEDS, env_cfg)

    ref = mede(n1_policy)
    limite = max(env_cfg.cost_limit, ref["cost_rate"])
    res.update(data_sha256=data_sha, regra_divisao=partes["rule"], efeitos=model.to_dict(), limite_custo=limite, rdl_n1=ref,
               fixas={n: mede(fixed_policy(x)) for n, x in (("manter_os_dois", 0), ("segurar_primeiro", 1), ("segurar_segundo", 2))},
               sementes=[])
    cfg = MappoConfig(**{**asdict(MappoConfig()), "cost_limit": limite})
    for s in a.seeds:
        train_seed(I, s, partes["train"], model, a.episodes, a.out, env_cfg, cfg, data_sha)
        agente = MAPPO.load(str(a.out / I / f"mappo_seed{s}" / "actor_critic.pt"), expected=DIMS)
        met = mede(greedy(agente))
        acoes = [int(np.argmax(agente.probabilities(observation(c), action_mask(c.direct)))) for c in partes["valid"]]
        met.update(semente=s, acoes={str(k): acoes.count(k) for k in sorted(set(acoes))}, regra_fixa=len(set(acoes)) <= 1,
                   elegivel=met["cost_rate"] <= limite and met["episode_reward_mean"] > ref["episode_reward_mean"])
        res["sementes"].append(met)
        print(json.dumps({k: met[k] for k in ("semente", "elegivel", "regra_fixa", "acoes", "episode_reward_mean",
                                             "d_satisfaction_mean", "cost_rate")}, ensure_ascii=False), flush=True)
    (a.out / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

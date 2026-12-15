# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Treino e seleção das políticas das famílias B, C, D, E e M da RDL-N2 (docs/07 §8 e §11).

Uso:
    python -m cardl.marl.train_familias --dados <pasta de extrair_transicoes.py> --seeds 201 ... 210 \
        --episodes 800 --out experiments/training/familias

Para cada família com pelo menos ``MIN_CONTEXTS`` contextos reais:

1. **Divisão** dos contextos: com 3 ou mais execuções, as execuções de validação são uma em cada cinco (ordem do
   ``run_id``); com menos, um em cada cinco contextos. Treino e validação nunca compartilham contexto.
2. **Treino** do MAPPO com restrição (docs/05) em ``FamilyEnv`` com os contextos de treino, uma pasta por semente
   (checkpoint, curva de convergência e manifesto com sha256 dos dados, do modelo e do checkpoint).
3. **Seleção** (critério fixado aqui, antes de olhar resultados): cada checkpoint é avaliado nas sementes de
   validação 8001–8010, sobre os contextos de validação, com a política gulosa, contra a RDL-N1 (a decisão real
   de cada conflito; contextos em que ela não é conhecida treinam, mas não validam). É elegível se o custo for ≤ max(``cost_limit``, custo da RDL-N1) e a recompensa média for
   maior que a da RDL-N1. Entre os elegíveis, vence a maior recompensa (empate: menor custo, menor semente). Sem
   elegível, a família fica com a RDL-N1.

Saída: ``<out>/<família>/mappo_seed<semente>/`` e ``<out>/selection.json`` (o motor carrega esse arquivo com
``CARDL_FAMILIES_SELECTION``). ``publication_eligible`` é sempre ``false``.
"""

import argparse
import csv
import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Dict, List, Sequence

import numpy as np

from cardl.marl.env_familias import (ACTION_DIM, FAMILIES_ENV, GLOBAL_DIM, MIN_CONTEXTS, N_AGENTS, OBS_DIM, EnvConfig,
                                     FamilyEnv, contexts_from_transitions, fit_effects, fixed_policy, n1_policy)
from cardl.marl.mappo import MAPPO, Dims, MappoConfig
from cardl.marl.train import REPO, _f1_version, _git_dirty, _git_sha, set_determinism

DIMS = Dims(obs=OBS_DIM, global_=GLOBAL_DIM, actions=ACTION_DIM, agents=N_AGENTS)
VALIDATION_SEEDS = list(range(8001, 8011))


def collect_episode(env: FamilyEnv, agent: MAPPO, seed: int) -> Dict[str, np.ndarray]:
    """Um episódio com o agente único das famílias (o ``collect_episode`` de train.py é o da família A, com 2)."""
    obs = env.reset(seed=seed)
    rec: Dict[str, List] = {k: [] for k in ("obs", "mask", "action", "logp", "state", "next_state", "reward", "cost", "done")}
    done = False
    while not done:
        masks = [env.action_mask(a) for a in range(N_AGENTS)]
        state = env.global_state()
        actions, logps = agent.act(obs, masks)
        next_obs, reward, cost, done, _ = env.step(actions)
        rec["obs"].append(np.stack(obs)); rec["mask"].append(np.stack(masks))
        rec["action"].append(actions); rec["logp"].append(logps)
        rec["state"].append(state); rec["next_state"].append(env.global_state())
        rec["reward"].append(reward); rec["cost"].append(cost); rec["done"].append(float(done))
        obs = next_obs
    return {k: np.asarray(v, dtype=np.float32 if k != "action" else np.int64) for k, v in rec.items()}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split(contexts: Sequence) -> Dict[str, List]:
    runs = sorted({c.run_id for c in contexts})
    if len(runs) >= 3:
        val_runs = set(runs[4::5]) or {runs[-1]}
        return {"train": [c for c in contexts if c.run_id not in val_runs],
                "valid": [c for c in contexts if c.run_id in val_runs], "rule": f"execuções de validação: {sorted(val_runs)}"}
    return {"train": [c for i, c in enumerate(contexts) if i % 5 != 4],
            "valid": [c for i, c in enumerate(contexts) if i % 5 == 4], "rule": "um em cada cinco contextos"}


def evaluate(policy: Callable, family: str, contexts: Sequence, model, seeds: Sequence[int],
             cfg: EnvConfig) -> Dict[str, float]:
    rewards, costs, lost, degraded, energy, dsat = [], [], [], [], [], []
    for s in seeds:
        env = FamilyEnv(family, contexts, model, cfg, seed=s)
        env.reset(seed=s)
        done, ep = False, 0.0
        while not done:
            _, r, c, done, info = env.step(policy(env))
            ep += r
            costs.append(c); lost.append(info.lost); degraded.append(info.degraded)
            energy.append(info.energy); dsat.append(info.d_sat)
        rewards.append(ep)
    return {"episode_reward_mean": float(np.mean(rewards)), "episode_reward_sd": float(np.std(rewards, ddof=1)),
            "cost_rate": float(np.mean(costs)), "ue_loss_rate": float(np.mean(lost)),
            "degradation_rate": float(np.mean(degraded)), "energy_saving_mean": float(np.mean(energy)),
            "d_satisfaction_mean": float(np.mean(dsat))}


def greedy(agent: MAPPO) -> Callable:
    return lambda env: agent.act([env.observe()], [env.action_mask()], greedy=True)[0]


def train_seed(family: str, seed: int, contexts: Sequence, model, episodes: int, out: Path, env_cfg: EnvConfig,
               cfg: MappoConfig, data_sha: Dict[str, str], episodes_per_update: int = 4) -> Dict:
    set_determinism(seed)
    run_dir = out / family / f"mappo_seed{seed}"
    run_dir.mkdir(parents=True, exist_ok=True)
    env = FamilyEnv(family, contexts, model, env_cfg, seed=seed)
    agent = MAPPO(cfg, seed=seed, dims=DIMS)
    rng = np.random.default_rng(seed)
    rows, t0 = [], time.time()
    for ep in range(0, episodes, episodes_per_update):
        batches = [collect_episode(env, agent, int(rng.integers(0, 2**31 - 1))) for _ in range(episodes_per_update)]
        batch = {k: np.concatenate([b[k] for b in batches]) for k in batches[0]}
        stats = agent.update(batch)
        rows.append({"episode": ep + episodes_per_update, "reward_per_episode": float(batch["reward"].sum() / episodes_per_update),
                     "cost_rate": stats["mean_cost"], "lagrange": stats["lagrange"], "entropy": stats["entropy"]})
    with (run_dir / "convergence.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ckpt = run_dir / "actor_critic.pt"
    agent.save(str(ckpt), {"family": family, "seed": seed, "data_sha256": data_sha})
    manifest = {"schema": "xapp-rdl-f2/mappo-family-training/v1", "environment": "CALIBRATED_SURROGATE",
                "publication_eligible": False, "family": family, "seed": seed, "episodes": episodes,
                "training_time_s": round(time.time() - t0, 1), "git_sha": _git_sha(REPO), "git_dirty": _git_dirty(REPO),
                "phase1": _f1_version(), "data_sha256": data_sha, "train_contexts": len(contexts),
                "env_config": asdict(env_cfg), "mappo_config": asdict(cfg), "dims": DIMS.as_dict(),
                "checkpoint": {"file": ckpt.name, "sha256": sha256_file(ckpt)}, "final": rows[-1]}
    (run_dir / "training_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dados", required=True, help="pasta com transicoes.jsonl, handovers.jsonl e manifesto.json")
    p.add_argument("--seeds", nargs="+", type=int, default=list(range(201, 211)))
    p.add_argument("--episodes", type=int, default=800)
    p.add_argument("--families", nargs="+", default=list(FAMILIES_ENV))
    p.add_argument("--out", default=str(REPO / "experiments" / "training" / "familias"))
    a = p.parse_args(argv)
    dados, out = Path(a.dados), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    transitions = [json.loads(l) for l in open(dados / "transicoes.jsonl", encoding="utf-8")]
    handovers = [json.loads(l) for l in open(dados / "handovers.jsonl", encoding="utf-8")]
    data_sha = {f: sha256_file(dados / f) for f in ("transicoes.jsonl", "handovers.jsonl", "manifesto.json")
                if (dados / f).exists()}
    model = fit_effects(transitions, handovers)
    contexts = contexts_from_transitions(transitions, a.families)
    env_cfg, cfg = EnvConfig(), MappoConfig()
    selection = {"schema": "xapp-rdl-f2/family-selection/v1", "publication_eligible": False,
                 "rule": ("validação nas sementes 8001–8010 com contextos de execuções (ou contextos) separados do treino; "
                          "elegível se custo ≤ max(cost_limit, custo da RDL-N1) e recompensa > a da RDL-N1; maior "
                          "recompensa entre os elegíveis; sem elegível, a família fica com a RDL-N1"),
                 "cost_limit": env_cfg.cost_limit, "validation_seeds": VALIDATION_SEEDS, "data_sha256": data_sha,
                 "effect_model": model.to_dict(), "dims": DIMS.as_dict(), "families": {}}
    for fam in a.families:
        ctx = contexts.get(fam, [])
        entry: Dict = {"contexts": len(ctx), "sorteados": sum(c.explored > 0 for c in ctx),
                       "sorteados_fora_da_rdl_n1": sum(c.explored == 2 for c in ctx),
                       "distinct": len(set(ctx)), "runs": len({c.run_id for c in ctx}),
                       "selected": None}
        if len(ctx) < MIN_CONTEXTS:
            entry["reason"] = f"menos de {MIN_CONTEXTS} contextos reais: a família fica com a RDL-N1"
            selection["families"][fam] = entry
            print(json.dumps({"family": fam, **entry}, ensure_ascii=False), flush=True)
            continue
        parts = split(ctx)
        parts["valid"] = [c for c in parts["valid"] if c.n1_choice >= 0]
        entry.update(split_rule=parts["rule"], train=len(parts["train"]), valid=len(parts["valid"]))
        if not parts["valid"]:
            entry["reason"] = "sem contexto de validação com a decisão da RDL-N1 conhecida: a família fica com a RDL-N1"
            selection["families"][fam] = entry
            continue
        ref = evaluate(n1_policy, fam, parts["valid"], model, VALIDATION_SEEDS, env_cfg)
        entry["rdl_n1"] = ref
        entry["fixed"] = {name: evaluate(fixed_policy(act), fam, parts["valid"], model, VALIDATION_SEEDS, env_cfg)
                          for name, act in (("segurar_primeira", 1), ("segurar_segunda", 2))}
        limit = max(env_cfg.cost_limit, ref["cost_rate"])
        # o multiplicador de Lagrange do treino mira o mesmo limite da seleção (não ser menos seguro que a RDL-N1);
        # com 0,05 fixo, a família M aprendia a segurar todo handover e perdia recompensa
        fam_cfg = MappoConfig(**{**asdict(cfg), "cost_limit": limit})
        cands = []
        for seed in a.seeds:
            man = train_seed(fam, seed, parts["train"], model, a.episodes, out, env_cfg, fam_cfg, data_sha)
            ckpt = out / fam / f"mappo_seed{seed}" / "actor_critic.pt"
            agent = MAPPO.load(str(ckpt), expected=DIMS)
            met = evaluate(greedy(agent), fam, parts["valid"], model, VALIDATION_SEEDS, env_cfg)
            # diagnóstico: ações gulosas nos contextos de validação; uma ação só = política equivalente a regra fixa
            from cardl.marl.env_familias import action_mask, observation
            acts = [int(np.argmax(agent.probabilities(observation(c), action_mask(c.direct)))) for c in parts["valid"]]
            met["greedy_actions"] = {str(k): acts.count(k) for k in sorted(set(acts))}
            met["constant_policy"] = len(set(acts)) <= 1
            ok = met["cost_rate"] <= limit and met["episode_reward_mean"] > ref["episode_reward_mean"]
            cands.append({"seed": seed, "eligible": ok,
                          "reason": "custo ≤ limite e recompensa acima da RDL-N1" if ok else
                          ("custo acima do limite" if met["cost_rate"] > limit else "recompensa ≤ RDL-N1"),
                          "checkpoint": ckpt.relative_to(REPO).as_posix() if ckpt.is_relative_to(REPO) else str(ckpt),
                          "sha256": man["checkpoint"]["sha256"], "validation": met})
            print(json.dumps({"family": fam, "seed": seed, "eligible": ok, "reward": round(met["episode_reward_mean"], 3),
                              "cost": round(met["cost_rate"], 4), "rdl_n1_reward": round(ref["episode_reward_mean"], 3),
                              "constant_policy": met["constant_policy"], "actions": met["greedy_actions"]},
                             ensure_ascii=False), flush=True)
        el = [c for c in cands if c["eligible"]]
        best = min(el, key=lambda c: (-c["validation"]["episode_reward_mean"], c["validation"]["cost_rate"], c["seed"])) if el else None
        entry.update(cost_limit_used=limit, candidates=cands,
                     selected=None if best is None else {k: best[k] for k in ("seed", "checkpoint", "sha256")})
        if best is None:
            entry["reason"] = "nenhuma semente elegível: a família fica com a RDL-N1"
        selection["families"][fam] = entry
    (out / "selection.json").write_text(json.dumps(selection, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({f: (e.get("selected") or {}).get("seed") for f, e in selection["families"].items()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

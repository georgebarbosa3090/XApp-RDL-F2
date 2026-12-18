# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Seleção do modelo MAPPO por critério fixado antes de olhar os resultados (docs/05 §4).

Problema que resolve: das três sementes treinadas, uma não converge para uma política segura (34 % de
violações do SLA crítico). Sem critério de seleção, nada impede que esse checkpoint vá para a inferência.

Critério (fixado neste arquivo, antes da execução):

1. Cada checkpoint é avaliado nas sementes de **validação** 8001–8010, disjuntas das de treino e das de
   avaliação final (9001–9020), com a política gulosa.
2. É **elegível** se a taxa de violação do SLA crítico na validação for ≤ ``cost_limit`` do CMDP (5 %).
3. Entre os elegíveis, vence a maior recompensa média de validação; empate: menor violação; depois, a
   menor semente.
4. Sem elegível, nenhum modelo é selecionado e a RDL-N2 opera só com a RDL-N1 (reserva).

Com ``--contra-referencia`` (rodada 2 da ``CELULA_V4``, docs/05 §10), o item 2 exige também violação não maior que a da
política de referência (a regra em uso) nas mesmas sementes de validação.

Saída: ``experiments/training/selection.json`` (métricas de validação por semente, regra, escolha e sha256
do checkpoint escolhido). O motor usa esse arquivo com ``CARDL_SELECTION``.
"""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from cardl.marl.env_celula import CELULA_V3
from cardl.marl.env_feixes import CELULA_V4
from cardl.marl.mappo import MAPPO, MappoConfig
from cardl.marl.train import REPO, env_config, evaluate, greedy_policy, references

VALIDATION_SEEDS = list(range(8001, 8011))
# ``CELULA_V3`` (docs/05 §8): cada episódio sorteia outra célula e outras xApps, e dez não bastam. Fixado antes do treino.
VALIDATION_SEEDS_V3 = list(range(8001, 8101))
# ``CELULA_V4`` (docs/05 §10): outras sementes, fixadas antes do treino. A rodada 2 usa ``--validacao 8401 8600``.
VALIDATION_SEEDS_V4 = list(range(8201, 8401))


def select(training_dir: Path, seeds: List[int], validation_seeds: Optional[List[int]] = None,
           cost_limit: float = MappoConfig().cost_limit, reference: Optional[str] = None) -> Dict[str, Any]:
    candidates, ref = [], None
    for seed in seeds:
        ckpt = training_dir / f"mappo_seed{seed}" / "actor_critic.pt"
        if not ckpt.is_file():
            candidates.append({"seed": seed, "eligible": False, "reason": "checkpoint ausente"})
            continue
        model = MAPPO.load(str(ckpt))
        validation_seeds = validation_seeds or {CELULA_V3: VALIDATION_SEEDS_V3, CELULA_V4: VALIDATION_SEEDS_V4}.get(model.interface, VALIDATION_SEEDS)
        # cada checkpoint é avaliado nas condições em que foi treinado e em que o motor o usa
        metrics = evaluate(greedy_policy(model), validation_seeds, env_config(model.interface))
        eligible, reason = metrics["critical_sla_violation_rate"] <= cost_limit, "violação ≤ limite do CMDP"
        if not eligible:
            reason = "violação acima do limite do CMDP"
        if reference and ref is None:
            ref = evaluate(references(model.interface)[reference], validation_seeds, env_config(model.interface))
        if eligible and ref is not None and metrics["critical_sla_violation_rate"] > ref["critical_sla_violation_rate"]:
            eligible, reason = False, f"violação acima da {reference}"
        elif eligible and ref is not None:
            reason += f" e ≤ {reference}"
        candidates.append({"seed": seed, "eligible": eligible, "reason": reason,
                           "checkpoint": ckpt.relative_to(REPO).as_posix() if ckpt.is_relative_to(REPO) else str(ckpt),
                           "sha256": hashlib.sha256(ckpt.read_bytes()).hexdigest(), "validation": metrics})
    eligible = [c for c in candidates if c["eligible"]]
    chosen = min(eligible, key=lambda c: (-c["validation"]["episode_reward_mean"],
                                          c["validation"]["critical_sla_violation_rate"], c["seed"])) if eligible else None
    return {
        "schema": "xapp-rdl-f2/model-selection/v1",
        "rule": (f"validação nas sementes {(validation_seeds or [0])[0]}–{(validation_seeds or [0])[-1]}; elegível se violação do SLA crítico ≤ cost_limit"
                 + ("" if reference else "; ")
                 + (f" e ≤ a violação da {reference} nas mesmas sementes; " if reference else "")
                 + "maior recompensa entre os elegíveis; sem elegível, só RDL-N1"),
        "cost_limit": cost_limit, "validation_seeds": validation_seeds,
        **({"reference": {"policy": reference, "validation": ref}} if reference else {}),
        "candidates": candidates,
        "selected": None if chosen is None else {"seed": chosen["seed"], "checkpoint": chosen["checkpoint"],
                                                 "sha256": chosen["sha256"]},
        "publication_eligible": False,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--training-dir", default=str(REPO / "experiments" / "training"))
    p.add_argument("--seeds", nargs="+", type=int, default=[101, 102, 103])
    p.add_argument("--out", default=str(REPO / "experiments" / "training" / "selection.json"))
    p.add_argument("--validacao", nargs=2, type=int, metavar=("PRIMEIRA", "ULTIMA"), help="sementes de validação")
    p.add_argument("--contra-referencia", help="elegível só com violação não maior que a desta referência (ex.: REGRA_MEDIDA)")
    args = p.parse_args(argv)
    validation = list(range(args.validacao[0], args.validacao[1] + 1)) if args.validacao else None
    result = select(Path(args.training_dir), args.seeds, validation, reference=args.contra_referencia)
    Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"selected": result["selected"],
                      "candidates": [{k: c.get(k) for k in ("seed", "eligible", "reason")} for c in result["candidates"]]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

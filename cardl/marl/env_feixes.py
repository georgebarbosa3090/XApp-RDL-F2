# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Ambiente da família A com feixes e com as vazões já medidas em outros tetos (checkpoints ``CELULA_V4``; docs/05 §10).

O que muda em relação a ``CellCapEnv`` (``CELULA_V3``, docs/05 §8), medido no S8 do NORI v3.00
(``experiments/closed_loop/resposta_feixes.py``):

- **feixes**: no 5G-LENA, o agendador divide os símbolos do slot entre os feixes ativos pela carga em fila
  (``LOAD_BASED``) e o teto da fatia vale dentro de cada feixe. Com os UEs das fatias em direções diferentes (S8D, S8E),
  a cota de uma fatia rende só uma fração ``f`` do que a eficiência média da célula prevê, e cada fatia tem um teto
  próprio (``limit``). Com todos no mesmo feixe (S8, S8B, S8C), ``f`` = 1 e nada muda. Medido na S8D e na S8E, por
  semente (o canal muda): ``f`` de 0,41 a 0,99 na eMBB e de 0,26 a 0,77 na outra fatia; teto da outra fatia de 13 a
  17 % dos PRBs;
- **o ator vê, para cada candidata, a satisfação estimada de cada fatia** como a regra com medidas a estima
  (``cap_estimate``, com ``CapHistory``) e se ela vem de medida, montada por ``beam_observation`` no treino e no motor.

A resposta da RAN continua um modelo; os resultados não são evidência de RAN (``publication_eligible: false``).
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

from cardl.marl.env import ACTION_DIM, N_AGENTS, SLOTS, canonical_order
from cardl.marl.env_celula import (CELL_FEATURES, SLOT_FEATURES_V3, CapHistory, CellCapEnv, CellConfig, cap_estimate,
                                   cell_observation, slice_kpm)

CELULA_V4 = "celula-v4"
CELL_FEATURES_V4 = CELL_FEATURES + 1          # + quantos tetos já foram medidos com a carga atual
SLOT_FEATURES_V4 = SLOT_FEATURES_V3 + 3       # + satisfação estimada da eMBB e da outra fatia, e se vem de medida
OBS_DIM_V4 = CELL_FEATURES_V4 + SLOTS * SLOT_FEATURES_V4
PRIVILEGED_V4 = 8                             # só o crítico vê: os 6 da v3 e o fator de feixe de cada fatia
GLOBAL_DIM_V4 = N_AGENTS * (OBS_DIM_V4 + PRIVILEGED_V4) + 1
DIMS_V4 = {"obs": OBS_DIM_V4, "global": GLOBAL_DIM_V4, "actions": ACTION_DIM, "agents": N_AGENTS}


def beam_observation(proposals: Sequence[Any], cap_in_force: Optional[float], kpm: Dict[str, Any],
                     offered: Dict[Any, float], gnb: int,
                     measured: Optional[Dict[float, Tuple[float, float]]] = None) -> np.ndarray:
    """A observação da v3 (``cell_observation``) e, por candidata, a estimativa da regra com medidas."""
    base = cell_observation(proposals, cap_in_force, kpm, offered, gnb)
    measured = measured or {}
    obs = np.zeros(OBS_DIM_V4, dtype=np.float32)
    obs[:CELL_FEATURES] = base[:CELL_FEATURES]
    obs[CELL_FEATURES] = min(1.0, len(measured) / 4.0)
    s = slice_kpm(kpm, offered, gnb)
    has_thp = s["embb"][0] + s["outra"][0] > 0
    caps = sorted(measured)
    for k, p in enumerate(proposals[:SLOTS]):
        j, j3 = CELL_FEATURES_V4 + k * SLOT_FEATURES_V4, CELL_FEATURES + k * SLOT_FEATURES_V3
        obs[j:j + SLOT_FEATURES_V3] = base[j3:j3 + SLOT_FEATURES_V3]
        if not has_thp:
            continue
        v = float(p.value)
        est = cap_estimate(v, cap_in_force, s, measured)
        src = 1.0 if v in measured else 0.5 if caps and caps[0] < v < caps[-1] else 0.0
        obs[j + SLOT_FEATURES_V3:j + SLOT_FEATURES_V4] = (est[0] or 0.0, est[1] or 0.0, src)
    return obs


@dataclass
class BeamConfig(CellConfig):
    """``CellConfig`` com feixes. Faixas de ``experiments/closed_loop/resposta_feixes_s8.json`` (docs/05 §10)."""
    beams_probability: float = 0.5                    # células com as fatias em feixes diferentes
    beam_factor: Tuple[float, float] = (0.4, 1.0)     # fração da cota que vira vazão (0,26 a 0,99 por semente no NORI)
    beam_limit_pct: Tuple[float, float] = (10.0, 55.0)  # teto de cada fatia em feixes separados (13 a 50 no NORI)
    util_beam_exponent: float = 0.5                   # uso de PRB ~ vazão / (eficiência × f^0,5), ajustado no S8D e no S8E
    history_max_age_s: float = 30.0
    # Candidatas na ordem em que o motor as apresenta (``canonical_order``), e não na de chegada. Rodada 2 (docs/05 §10):
    # na rodada 1 o modelo treinou com a ordem de chegada e foi avaliado na do motor, e as duas dão resultados diferentes.
    # Os episódios não mudam; a avaliação pelo motor (``motor_policy``) já reordena.
    canonical_proposals: bool = False
    interface: str = CELULA_V4

    def make(self, seed: int = 0) -> "BeamCellEnv":
        return BeamCellEnv(self, seed=seed)


class BeamCellEnv(CellCapEnv):
    def __init__(self, config: Optional[BeamConfig] = None, safety_guard=None, seed: int = 0):
        super().__init__(config or BeamConfig(), safety_guard=safety_guard, seed=seed)

    def reset(self, seed: Optional[int] = None):
        self.history = CapHistory(self.config.history_max_age_s)
        return super().reset(seed)

    def _make_proposals(self) -> None:
        super()._make_proposals()
        if self.config.canonical_proposals:
            self.proposals = [[p[i] for i in canonical_order(p)] for p in self.proposals]

    def _draw_cell(self, c: int) -> None:
        cfg, r, rng = self.config, self.regime[c], self.rng
        if rng.random() < cfg.beams_probability:
            r["beam"] = [float(rng.uniform(*cfg.beam_factor)) for _ in range(2)]
            r["limit"] = [float(rng.uniform(*cfg.beam_limit_pct)) for _ in range(2)]
        else:
            r["beam"] = [1.0, 1.0]

    # ------------------------------------------------------------------ resposta da RAN
    def throughput(self, c: int, cap: Optional[float]) -> Tuple[float, float]:
        r = self.regime[c]
        full = 100.0 * r["eff"]
        want = [min(d, lim * r["eff"], f * full) for d, lim, f in zip(r["demand"], r["limit"], r["beam"])]
        if cap is not None:
            return (min(want[0], cap * r["eff"] * r["beam"][0]), min(want[1], (100.0 - cap) * r["eff"] * r["beam"][1]))
        if sum(want) <= full:
            return (want[0], want[1])
        small = min(want)
        first = min(small, full / 2)
        rest = full - first
        return (first, min(want[1], rest)) if want[0] <= want[1] else (min(want[0], rest), first)

    def prb_util(self, c: int, thp: Tuple[float, float]) -> float:
        r, e = self.regime[c], self.config.util_beam_exponent
        return r["util"] * sum(t / (100.0 * r["eff"] * f ** e) for t, f in zip(thp, r["beam"]))

    def _measure(self, empty: bool = False) -> None:
        super()._measure(empty)
        for c in range(N_AGENTS):                       # o que o motor guarda em ``observe_kpm`` (``_record_caps``)
            self.history.record(c, self.kpm["t"], self.caps[c], slice_kpm(self.kpm, self.offered, c))

    # ------------------------------------------------------------------ observação
    def measured(self, agent: int) -> Dict[float, Tuple[float, float]]:
        return self.history.measured(agent, slice_kpm(self.kpm, self.offered, agent))

    def motor_obs(self, agent: int, proposals: Sequence[Any]) -> np.ndarray:
        return beam_observation(proposals, self.caps[agent], self.kpm, self.offered, agent, self.measured(agent))

    def global_state(self) -> np.ndarray:
        parts = []
        for c, r in enumerate(self.regime):
            cap = 100.0 * r["eff"]
            parts += [self.observe(c), np.array([r["eff"] / 4.0, min(3.0, r["demand"][0] / cap), min(3.0, r["demand"][1] / cap),
                                                 r["limit"][0] / 100.0, r["limit"][1] / 100.0, r["util"],
                                                 r["beam"][0], r["beam"][1]], dtype=np.float32)]
        return np.concatenate(parts + [np.array([self.t / self.config.steps_per_episode], dtype=np.float32)])

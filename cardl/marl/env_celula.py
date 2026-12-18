# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Ambiente da família A com um teto por célula e KPM por fatia (checkpoints ``CELULA_V3``; docs/05 §8).

Diferenças para ``CalibratedSliceEnv`` (docs/05 §1 e §7), todas para aproximar o treino do que a RAN faz:

- **um teto por célula**, como no RIC Control: a eMBB (SST 1) recebe ``v`` % dos PRBs e as demais fatias, ``100 − v``.
  O que uma ganha a outra perde. Antes, cada fatia tinha um teto próprio, sem relação com o da outra;
- **o ator vê o KPM por fatia** (satisfação, ocupação da cota e necessidade), montado por ``cell_observation`` a partir
  do mesmo KPM que a Fase 1 entrega ao raciocínio (``observe_kpm``), no treino e no motor;
- **as propostas vêm das xApps da Fase 1** (as classes reais, em malha fechada com o ambiente), com parâmetros e
  prioridades sorteados por episódio, para a prioridade não indicar a resposta certa.

Os agentes são duas células, que não interferem uma na outra. A resposta da RAN é um modelo: vazão da fatia = mínimo
entre a oferta, o que os UEs conseguem usar e a cota × eficiência. Os resultados não são evidência de RAN
(``publication_eligible: false``).
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from cardl.marl.env import (ACTION_DIM, N_AGENTS, SLOTS, CalibratedSliceEnv, Proposal, StepInfo,
                            _default_safety_guard)

CELULA_V3 = "celula-v3"
EMBB_SST, OUTRA_SST = 1, 2
CELL_FEATURES = 12             # teto em vigor (2), eMBB (4), outra fatia (4), uso de PRB e atraso da outra fatia
SLOT_FEATURES_V3 = 4           # presente, valor, prioridade, diferença para o teto em vigor
OBS_DIM_V3 = CELL_FEATURES + SLOTS * SLOT_FEATURES_V3
PRIVILEGED = 6                 # só o crítico vê: eficiência, demandas, limites dos UEs e fator de uso
GLOBAL_DIM_V3 = N_AGENTS * (OBS_DIM_V3 + PRIVILEGED) + 1
DIMS_V3 = {"obs": OBS_DIM_V3, "global": GLOBAL_DIM_V3, "actions": ACTION_DIM, "agents": N_AGENTS}


# ---------------------------------------------------------------------- observação (treino e motor)
def slice_kpm(kpm: Dict[str, Any], offered: Dict[Any, float], gnb: int) -> Dict[str, Any]:
    """Vazão, oferta e atraso da eMBB e das demais fatias da célula, do KPM que a Fase 1 entrega ao raciocínio. Sem a
    célula, o uso de PRB ou a oferta de um UE, erro: o motor volta à RDL-N1 em vez de supor valores. ``carga`` identifica
    os UEs da célula e as ofertas deles: medidas de cargas diferentes não se comparam (``CapHistory``)."""
    cell = next((c for c in kpm.get("cells") or [] if int(c["gnb"]) == int(gnb)), None)
    if cell is None or cell.get("prb_util") is None:
        raise RuntimeError(f"KPM sem a célula gnb_{gnb} ou sem o uso de PRB dela")
    off = {int(k): float(v) for k, v in (offered or {}).items()}
    out: Dict[str, Any] = {"util": float(cell["prb_util"]), "embb": [0.0, 0.0, 0.0], "outra": [0.0, 0.0, 0.0]}
    load = []
    for u in kpm.get("ues") or []:
        if not u.get("connected", True) or u.get("cell_id") != cell["cell_id"]:
            continue
        if u.get("sst") is None or int(u["ue"]) not in off:
            raise RuntimeError(f"UE {u['ue']} sem fatia ou sem oferta no KPM")
        s = out["embb" if int(u["sst"]) == EMBB_SST else "outra"]
        s[0] += float(u.get("thp_mbps") or 0.0)
        s[1] += off[int(u["ue"])]
        s[2] = max(s[2], float(u.get("delay_ms") or 0.0))
        load.append((int(u["ue"]), int(u["sst"]), off[int(u["ue"])]))
    out["carga"] = tuple(sorted(load))
    return out


class CapHistory:
    """O que cada fatia recebeu com cada teto que já esteve em vigor, por célula: a última janela medida de cada teto.

    A medida só vale para a mesma carga (``slice_kpm``) e por ``max_age_s`` segundos, porque o canal muda."""

    def __init__(self, max_age_s: float = 30.0):
        self.max_age_s = float(max_age_s)
        self._cells: Dict[int, Dict[float, Tuple[float, Any, Tuple[float, float]]]] = {}
        self._last: Dict[int, float] = {}

    def record(self, gnb: int, t: float, cap: Optional[float], s: Dict[str, Any]) -> None:
        if t < self._last.get(gnb, t):                 # o relógio voltou: outra simulação
            self._cells.pop(gnb, None)
        self._last[gnb] = t
        if cap is not None and s["embb"][0] + s["outra"][0] > 0:
            self._cells.setdefault(gnb, {})[float(cap)] = (t, s["carga"], (s["embb"][0], s["outra"][0]))

    def measured(self, gnb: int, s: Dict[str, Any]) -> Dict[float, Tuple[float, float]]:
        """Teto -> (vazão da eMBB, vazão das demais), das medidas ainda válidas para a carga atual."""
        now = self._last.get(gnb, 0.0)
        return {cap: thp for cap, (t, load, thp) in self._cells.get(gnb, {}).items()
                if load == s["carga"] and now - t <= self.max_age_s}


def cell_observation(proposals: Sequence[Any], cap_in_force: Optional[float], kpm: Dict[str, Any],
                     offered: Dict[Any, float], gnb: int) -> np.ndarray:
    """O que o ator vê de uma célula. A parcela de PRB de cada fatia é a parcela dela na vazão da célula vezes o uso de
    PRB: supõe a mesma eficiência nas duas, como as xApps da Fase 1 (``samples_from_closed_loop``)."""
    s = slice_kpm(kpm, offered, gnb)
    total = s["embb"][0] + s["outra"][0]
    obs = np.zeros(OBS_DIM_V3, dtype=np.float32)
    obs[0:2] = (0.0, 0.5) if cap_in_force is None else (1.0, cap_in_force / 100.0)
    for j, (name, share) in enumerate((("embb", 1.0 if cap_in_force is None else cap_in_force / 100.0),
                                       ("outra", 1.0 if cap_in_force is None else 1.0 - cap_in_force / 100.0))):
        thp, off, _ = s[name]
        if off <= 0:
            continue
        used = s["util"] * thp / total if total > 0 else 0.0
        obs[2 + 4 * j:6 + 4 * j] = (1.0, min(1.0, thp / off), min(1.5, used / max(share, 0.01)),
                                    min(1.5, s["util"] * off / total) if total > 0 else 1.5)
    obs[10], obs[11] = s["util"], min(1.5, s["outra"][2] / 20.0)
    for k, p in enumerate(proposals[:SLOTS]):
        j = CELL_FEATURES + k * SLOT_FEATURES_V3
        delta = 0.0 if cap_in_force is None else (float(p.value) - cap_in_force) / 100.0
        obs[j:j + SLOT_FEATURES_V3] = (1.0, float(p.value) / 100.0, p.priority / 100.0, delta)
    return obs


def rule_choice(options: Dict[int, Optional[float]], priorities: Dict[int, int], cap_in_force: Optional[float],
                s: Dict[str, Any], critical_weight: float = 0.6,
                measured: Optional[Dict[float, Tuple[float, float]]] = None) -> int:
    """Regra fixa sobre o KPM por fatia (``slice_kpm``): estima a vazão de cada fatia em cada opção por cota × eficiência
    medida, até a oferta (ou até a vazão medida, se a fatia não enche a cota), e fica com a melhor satisfação ponderada. No
    empate, mantém o teto em vigor. Sem vazão medida na célula, fica com a maior prioridade.

    ``options``: posição da ação -> teto que ela deixa (``SLOTS``: manter). O ambiente e o motor usam esta função.

    ``measured`` (``CapHistory.measured``): vazões já medidas com outros tetos. Entre dois tetos medidos, a estimativa é a
    reta entre eles; fora da faixa medida, é a de cota × eficiência, sem passar do que foi medido: com mais cota uma
    fatia não recebe menos, nem com menos cota recebe mais. Sem ``measured``, nada muda. A eficiência média da célula erra
    quando as fatias têm eficiências diferentes (no NORI, um feixe por direção de UE)."""
    total = s["embb"][0] + s["outra"][0]
    if total <= 0 or len(options) == 1:
        return max(options, key=lambda k: priorities[k] if k < SLOTS else -1)
    w = (1.0 - critical_weight, critical_weight)

    def value(v: float) -> float:
        return sum(w[i] * e for i, e in enumerate(cap_estimate(v, cap_in_force, s, measured)) if e is not None)
    return max(options, key=lambda k: (round(value(options[k]), 3), k == SLOTS))


def cap_estimate(v: float, cap_in_force: Optional[float], s: Dict[str, Any],
                 measured: Optional[Dict[float, Tuple[float, float]]] = None) -> List[Optional[float]]:
    """Satisfação estimada (vazão / oferta) da eMBB e das demais fatias com o teto ``v``, como em ``rule_choice``; ``None``
    para a fatia sem oferta. Precisa de vazão medida na célula."""
    total, cap = s["embb"][0] + s["outra"][0], cap_in_force
    eff = total / (100.0 * s["util"])

    def bounded(i: int, share: float, estimate: float) -> float:
        points = sorted((c if i == 0 else 100.0 - c, thp[i]) for c, thp in (measured or {}).items())
        below = max((p for p in points if p[0] <= share), default=None)
        above = min((p for p in points if p[0] >= share), default=None)
        if below and above:
            (x0, y0), (x1, y1) = below, above
            return y0 if x1 == x0 else y0 + (y1 - y0) * (share - x0) / (x1 - x0)
        return max(estimate, below[1]) if below else min(estimate, above[1]) if above else estimate

    out: List[Optional[float]] = []
    for i, ((thp, off, _), share, now) in enumerate(zip((s["embb"], s["outra"]), (v, 100.0 - v),
                                                        (cap or 100.0, 100.0 - cap if cap is not None else 100.0))):
        if off > 0:
            slack = thp < 0.8 * now * eff and thp < 0.95 * off
            out.append(min(off, bounded(i, share, min(thp if slack else off, share * eff))) / off)
        else:
            out.append(None)
    return out


# ---------------------------------------------------------------------- ambiente
@dataclass
class CellConfig:
    """Faixas sorteadas por episódio. Os valores medidos estão em ``experiments/closed_loop/resposta_ao_teto.json`` e, no
    NORI v3.00, no pré-registro 14 da Fase 1 (docs/05 §8)."""
    steps_per_episode: int = 40                       # janelas de 1 s (o S8 no NORI tem 39)
    critical_sla: float = 0.95                        # fração do melhor resultado possível para a outra fatia
    w_sla: float = 0.9
    w_stability: float = 0.1
    critical_weight: float = 0.6
    efficiency: Tuple[float, float] = (0.25, 4.0)     # Mb/s por ponto de cota (0,28 no S12; 0,8 no S5; 3,7 no NORI)
    other_slice_probability: float = 0.6              # S5, S11 e S14 só têm eMBB
    load_embb: Tuple[float, float] = (0.1, 2.0)       # oferta / capacidade da célula (0,8 no S8; acima de 2 no S2)
    load_other: Tuple[float, float] = (0.02, 1.2)     # 0,8 no S8; bem menor no S2
    ue_limit_probability: float = 0.35                # fatia cujos UEs não usam mais que ``ue_limit_pct`` dos PRBs
    ue_limit_pct: Tuple[float, float] = (8.0, 60.0)   # 8 no S12 (cobertura ruim); 40 no NORI (um UE só)
    util_factor: Tuple[float, float] = (0.85, 1.0)    # uso de PRB medido / cota cheia (0,85 no NORI; 1,0 na malha nativa)
    delay_free_ms: Tuple[float, float] = (2.0, 6.0)
    delay_full_ms: Tuple[float, float] = (2.0, 40.0)  # fatia saturada (2,0 no KPM do NORI; 292 no S12)
    demand_noise: float = 0.05
    load_change_probability: float = 0.05             # mudança de carga no meio do episódio
    ro_probability: float = 0.7                       # episódio em que o rApp RO sobe o alvo da RANSlicer
    motor: bool = True                                # regras de disputa e de no-op do motor (as de ``EnvConfig.motor``)
    interface: str = CELULA_V3

    def make(self, seed: int = 0) -> "CellCapEnv":
        return CellCapEnv(self, seed=seed)


class _NoTransport:
    """As xApps rodam aqui só pela regra de decisão; nada é enviado."""
    on_result = None


def _loguniform(rng, lo_hi) -> float:
    return float(np.exp(rng.uniform(np.log(lo_hi[0]), np.log(lo_hi[1]))))


class CellCapEnv(CalibratedSliceEnv):
    def __init__(self, config: Optional[CellConfig] = None, safety_guard=None, seed: int = 0):
        self.config = config or CellConfig()
        self.rng = np.random.default_rng(seed)
        self.safety_guard = safety_guard or _default_safety_guard()
        self.curve = None

    # ------------------------------------------------------------------ episódio
    def _draw_load(self, c: int) -> None:
        cfg, r = self.config, self.regime[c]
        cap = 100.0 * r["eff"]
        r["offered"] = [_loguniform(self.rng, cfg.load_embb) * cap,
                        _loguniform(self.rng, cfg.load_other) * cap if r["other"] else 0.0]

    def _draw_xapps(self) -> List[Any]:
        from src.greenran.ranslicer_greenran import RanSlicer
        from src.xapps.proprias import EmbbThroughput, IsacRadar, QSlice
        rng = self.rng
        prio = lambda: int(rng.choice([60, 65, 70, 75, 80, 85, 90]))  # noqa: E731
        pct = lambda lo, hi: float(rng.integers(lo, hi + 1))          # noqa: E731
        options = [(RanSlicer, {}),
                   (IsacRadar, {"isac_sensing_cap_pct": pct(15, 70), "isac_priority": prio(),
                                "isac_period_s": float(rng.integers(2, 7)), "isac_max_load_pct": pct(70, 100)}),
                   (QSlice, {"qs_protect_cap_pct": pct(15, 50), "qs_relax_cap_pct": pct(60, 95),
                             "qs_priority": prio(), "qs_relax_priority": prio()}),
                   (EmbbThroughput, {"embb_cap_pct": pct(50, 95), "embb_priority": prio()})]
        chosen = rng.choice(len(options), size=int(rng.integers(2, SLOTS + 1)), replace=False)
        apps = []
        for i in sorted(chosen):
            cls, params = options[i]
            app = cls(transport=_NoTransport())
            app.DEFAULTS = {**cls.DEFAULTS, **params}
            apps.append(app)
        return apps

    def reset(self, seed: Optional[int] = None) -> List[np.ndarray]:
        if seed is not None:
            self.rng = np.random.default_rng(seed)
        cfg, rng = self.config, self.rng
        self.t = 0
        self.caps: List[Optional[float]] = [None] * N_AGENTS
        self.in_force = [None] * N_AGENTS
        self.regime: List[Dict[str, Any]] = []
        for c in range(N_AGENTS):
            limit = lambda: float(rng.uniform(*cfg.ue_limit_pct)) if rng.random() < cfg.ue_limit_probability else 100.0  # noqa: E731
            self.regime.append({"eff": _loguniform(rng, cfg.efficiency), "other": rng.random() < cfg.other_slice_probability,
                                "limit": [limit(), limit()], "util": float(rng.uniform(*cfg.util_factor)),
                                "free": float(rng.uniform(*cfg.delay_free_ms)), "full": float(rng.uniform(*cfg.delay_full_ms)),
                                "xapps": self._draw_xapps(),
                                "ro_at": int(rng.integers(2, 6)) if rng.random() < cfg.ro_probability else None})
            self._draw_cell(c)
            self._draw_load(c)
            self.regime[c]["demand"] = list(self.regime[c]["offered"])
        self.kpm, self.offered = {}, {}
        self._measure(empty=True)                      # a primeira janela do NORI chega sem tráfego medido
        self._make_proposals()
        return [self.observe(a) for a in range(N_AGENTS)]

    def _draw_cell(self, c: int) -> None:
        """Sorteios de célula das subclasses (``env_feixes``); aqui nenhum, para não mudar os episódios desta interface."""

    # ------------------------------------------------------------------ resposta da RAN
    def prb_util(self, c: int, thp: Tuple[float, float]) -> float:
        """Uso de PRB que o KPM mostra com as vazões ``thp``."""
        r = self.regime[c]
        return r["util"] * sum(thp) / (100.0 * r["eff"])

    def throughput(self, c: int, cap: Optional[float]) -> Tuple[float, float]:
        """Vazão (Mb/s) da eMBB e da outra fatia com o teto ``cap`` (%); ``None``: sem teto, célula compartilhada."""
        r = self.regime[c]
        want = [min(d, lim * r["eff"]) for d, lim in zip(r["demand"], r["limit"])]
        if cap is not None:
            return (min(want[0], cap * r["eff"]), min(want[1], (100.0 - cap) * r["eff"]))
        total = 100.0 * r["eff"]
        if sum(want) <= total:
            return (want[0], want[1])
        small = min(want)
        first = min(small, total / 2)
        rest = total - first
        return (first, min(want[1], rest)) if want[0] <= want[1] else (min(want[0], rest), first)

    def satisfaction(self, c: int, cap: Optional[float]) -> Tuple[float, float]:
        """(outra fatia, eMBB): vazão / oferta. Fatia sem oferta conta como atendida."""
        thp, d = self.throughput(c, cap), self.regime[c]["demand"]
        return tuple(min(1.0, thp[i] / d[i]) if d[i] > 0 else 1.0 for i in (1, 0))

    def _measure(self, empty: bool = False) -> None:
        cells, ues, self.offered = [], [], {}
        for c, r in enumerate(self.regime):
            thp = (0.0, 0.0) if empty else self.throughput(c, self.caps[c])
            cells.append({"gnb": c, "cell_id": c + 1, "prb_util": self.prb_util(c, thp)})
            for i, sst in enumerate((EMBB_SST, OUTRA_SST)):
                if r["demand"][i] <= 0:
                    continue
                full = thp[i] < 0.99 * r["demand"][i]
                ue = 2 * c + i
                self.offered[ue] = r["offered"][i]
                ues.append({"ue": ue, "gnb": c, "cell_id": c + 1, "connected": True, "sst": sst, "thp_mbps": thp[i],
                            "delay_ms": None if empty else r["full"] if full else r["free"], "rsrp_dbm": {}})
        self.kpm = {"t": float(self.t), "cells": cells, "ues": ues}

    # ------------------------------------------------------------------ propostas
    def _make_proposals(self) -> None:
        from src.greenran.common import samples_from_closed_loop
        samples = samples_from_closed_loop(self.kpm)
        self.proposals = []
        for c, r in enumerate(self.regime):
            sample, props = samples[f"gnb_{c}"], []
            if r["ro_at"] is not None and self.t >= r["ro_at"]:       # rapps/ro.py: 90 % da oferta, e margem maior em risco
                target = 0.9 * r["offered"][0]
                risk = sample.slices[EMBB_SST].thp_mbps < target
                ro = {"embb_min_thp_mbps": max(1.0, target), "slice_safety_margin": 0.30 if risk else 0.15}
            else:
                ro = {}
            for app in r["xapps"]:
                if app.XAPP_ID == "ranslicer_greenran":
                    app.a1.active_policies["21000:ro"] = ro
                app.observe(sample)
                props += [Proposal(p["xapp_id"], float(p["value"]), int(p["priority"]), False)
                          for p in app.decide(float(self.t)) if p["parameter"] == "PRB_QUOTA"]
            props = [p for p in props if self.safety_guard(c, p)][:SLOTS]
            self.proposals.append([props[i] for i in self.rng.permutation(len(props))])

    def _refuse(self, c: int, proposals: Sequence[Proposal]) -> None:
        """Recusa devolvida à xApp, como o ``RDL_ACTION_RESULT`` da Fase 1."""
        for p in proposals:
            for app in self.regime[c]["xapps"]:
                if app.XAPP_ID == p.xapp_id:
                    app.on_result({"xapp_id": p.xapp_id, "node_id": f"gnb_{c}", "parameter": "PRB_QUOTA",
                                   "reason": "LOST_ARBITRATION"})

    def action_mask(self, agent: int) -> np.ndarray:
        if self.proposals[agent]:
            return super().action_mask(agent)
        mask = np.zeros(ACTION_DIM, dtype=np.float32)
        mask[SLOTS] = 1.0                              # nenhuma proposta: nada a decidir
        return mask

    # ------------------------------------------------------------------ observação
    def motor_obs(self, agent: int, proposals: Sequence[Proposal]) -> np.ndarray:
        return cell_observation(proposals, self.caps[agent], self.kpm, self.offered, agent)

    def observe(self, agent: int) -> np.ndarray:
        return self.motor_obs(agent, self.proposals[agent])

    def global_state(self) -> np.ndarray:
        parts = []
        for c, r in enumerate(self.regime):
            cap = 100.0 * r["eff"]
            parts += [self.observe(c), np.array([r["eff"] / 4.0, min(3.0, r["demand"][0] / cap), min(3.0, r["demand"][1] / cap),
                                                 r["limit"][0] / 100.0, r["limit"][1] / 100.0, r["util"]], dtype=np.float32)]
        return np.concatenate(parts + [np.array([self.t / self.config.steps_per_episode], dtype=np.float32)])

    # ------------------------------------------------------------------ passo
    def options(self, agent: int) -> Dict[int, Optional[float]]:
        """Ação admissível -> teto que ela deixa em vigor."""
        mask = self.action_mask(agent)
        return {k: self.caps[agent] if k == SLOTS else self.proposals[agent][k].value
                for k in range(ACTION_DIM) if mask[k] > 0}

    def score(self, agent: int, cap: Optional[float]) -> float:
        """Satisfação ponderada da célula com o teto ``cap``."""
        crit, embb = self.satisfaction(agent, cap)
        w = self.config.critical_weight if self.regime[agent]["other"] else 0.0
        return w * crit + (1.0 - w) * embb

    def best_score(self, agent: int) -> float:
        """Melhor satisfação ponderada com um teto qualquer. Só depende da carga, não do que a política fez: descontá-la
        da recompensa tira a variação entre episódios sem mudar a melhor política."""
        return max(self.score(agent, float(v)) for v in range(0, 101, 5))

    def step(self, actions: List[int]) -> Tuple[List[np.ndarray], float, float, bool, StepInfo]:
        cfg = self.config
        chosen, changed, options = [], [0] * N_AGENTS, [self.options(c) for c in range(N_AGENTS)]
        for c, a in enumerate(actions):
            p = self.proposals[c][a] if a in options[c] and a < SLOTS else None
            self._refuse(c, [q for q in self.proposals[c] if q is not p])
            if p is not None:
                changed[c] = int(self.caps[c] != p.value)
                self.caps[c], self.in_force[c] = p.value, p
            chosen.append(p)
        self.t += 1
        for c, r in enumerate(self.regime):            # o efeito aparece na janela seguinte, com a carga dela
            if self.rng.random() < cfg.load_change_probability:
                self._draw_load(c)
            r["demand"] = [o * float(np.clip(1.0 + self.rng.normal(0.0, cfg.demand_noise), 0.5, 1.5)) for o in r["offered"]]
        sat = [self.satisfaction(c, self.caps[c]) for c in range(N_AGENTS)]
        # custo do CMDP: a outra fatia ficou abaixo de 95 % do que a melhor opção disponível daria (violação evitável)
        costs = [float(sat[c][0] < cfg.critical_sla * max(self.satisfaction(c, v)[0] for v in options[c].values()))
                 for c in range(N_AGENTS)]
        scores = [self.score(c, self.caps[c]) for c in range(N_AGENTS)]
        cost = float(np.mean(costs))
        reward = cfg.w_sla * float(np.mean(scores)) - cfg.w_stability * sum(changed) / N_AGENTS
        signal = [cfg.w_sla * (scores[c] - self.best_score(c)) - cfg.w_stability * changed[c] for c in range(N_AGENTS)]
        self._measure()
        info = StepInfo(caps=tuple(self.caps), satisfaction=tuple(float(np.mean([s[i] for s in sat])) for i in (0, 1)),
                        energy_ratio=float(np.mean([c["prb_util"] for c in self.kpm["cells"]])), cost=cost, chosen=chosen,
                        agent_reward=signal, agent_cost=costs)
        done = self.t >= cfg.steps_per_episode
        self._make_proposals()
        return [self.observe(a) for a in range(N_AGENTS)], float(reward), cost, done, info


# ---------------------------------------------------------------------- referências só deste ambiente
def kpm_rule(env: CellCapEnv) -> List[int]:
    """Regra fixa com a mesma observação do modelo, sem aprendizado (``rule_choice``, a mesma do motor)."""
    out = []
    for c in range(N_AGENTS):
        opts = env.options(c)
        priorities = {k: env.proposals[c][k].priority for k in opts if k < SLOTS}
        out.append(rule_choice(opts, priorities, env.caps[c], slice_kpm(env.kpm, env.offered, c), env.config.critical_weight))
    return out


class MeasuredRule:
    """``kpm_rule`` com a memória das vazões medidas em cada teto (``CapHistory``). Precisa ver todas as janelas."""

    def __init__(self, max_age_s: float = 30.0):
        self.history = CapHistory(max_age_s)

    def __call__(self, env: CellCapEnv) -> List[int]:
        out = []
        for c in range(N_AGENTS):
            s, opts = slice_kpm(env.kpm, env.offered, c), env.options(c)
            self.history.record(c, env.kpm["t"], env.caps[c], s)
            priorities = {k: env.proposals[c][k].priority for k in opts if k < SLOTS}
            out.append(rule_choice(opts, priorities, env.caps[c], s, env.config.critical_weight, self.history.measured(c, s)))
        return out


def oracle(env: CellCapEnv) -> List[int]:
    """Limite superior de uma janela: conhece a resposta da RAN e a carga atual."""
    out = []
    for c in range(N_AGENTS):
        opts = env.options(c)
        out.append(max(opts, key=lambda k: (round(env.score(c, opts[k]), 4), k == SLOTS)))
    return out

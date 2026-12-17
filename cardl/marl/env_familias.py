# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Ambiente empírico das famílias B, C, D, E e M da RDL-N2 (docs/07 §8 e §11).

Os conflitos de alta complexidade que sobem à RDL-N2 na malha fechada são, quase todos, de famílias sem política:
potência direta e recorrente (EnergySaver × CCO, família E), handover × potência entre células (D), margem A3 ×
handover (MRO × Traffic Steering, M) e pares de recursos da célula (B). Este ambiente treina uma política por
família com o mesmo MAPPO com restrição do docs/05, a partir das execuções em malha fechada da Fase 1:

- **Contexto** (``Context``): cada conflito real da família (``transicoes.jsonl`` de ``extrair_transicoes.py``),
  com o KPM da janela da decisão (célula alvo, célula de destino ou vizinha, UE do handover), as duas candidatas
  em ordem canônica, a recorrência no grafo e a decisão da RDL-N1 naquele conflito.
- **Ações** (``cardl.families.HOLD_ACTIONS``): manter as duas, segurar a primeira, segurar a segunda. Segurar as
  duas fica mascarado, porque o motor devolve essa escolha à RDL-N1 (resolução vazia é rejeição na Fase 1). Num
  conflito direto (família E) manter as duas também fica mascarado: no mesmo alvo só uma vale, e a política
  escolhe qual.
- **Resposta da RAN** (``EffectModel``): efeito medido de cada ação aplicada sozinha na sua célula, da janela da
  decisão até 1 s depois (satisfação da célula = vazão / oferta dos UEs nela, atraso, UEs na célula e potência),
  agrupado por parâmetro, sentido da mudança e faixa de carga, e escalado pelo tamanho da mudança. O handover usa a
  perda de conexão logística e a satisfação depois do handover da família C (``env_handover_prb.fit_response``).
  Com as duas ações mantidas, os efeitos se somam (sem termo de interação: limite declarado).
- **Recompensa:** satisfação + economia de energia − atraso − custo de cada controle aplicado.
- **Custo do CMDP:** perda de conexão do UE no handover ou queda da satisfação da célula acima de
  ``degradation_limit`` (degradação severa).

O ambiente é um substituto calibrado (``publication_eligible: false``): ganho aqui não é evidência de RAN; a
evidência vem da malha fechada (N12 × B3 × B0).
"""

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from cardl.families import B, C, D, E, HOLD_ACTIONS, HOLD_BOTH, HOLD_FIRST, HOLD_SECOND, KEEP_BOTH, M, classify_params
from cardl.marl.env_handover_prb import propensity_weight

FAMILIES_ENV = (B, C, D, E, M)
PARAMS = ("PRB_QUOTA", "TX_POWER", "SCHEDULER_WEIGHT", "A3_OFFSET", "HANDOVER", "CELL_STATE")
SCALE = {"PRB_QUOTA": 100.0, "TX_POWER": 20.0, "SCHEDULER_WEIGHT": 100.0, "A3_OFFSET": 10.0, "HANDOVER": 1.0,
         "CELL_STATE": 1.0}
CELL_FIELD = {"PRB_QUOTA": "prb_quota", "TX_POWER": "tx_power_dbm", "SCHEDULER_WEIGHT": "scheduler_weight",
              "A3_OFFSET": "a3_offset_db"}
DEFAULT = {"PRB_QUOTA": 100.0, "TX_POWER": 4.0, "SCHEDULER_WEIGHT": 100.0, "A3_OFFSET": 3.0, "CELL_STATE": 1.0}
SLOT = len(PARAMS) + 6     # one-hot do parâmetro, mudança normalizada, prioridade, xApp de energia, marca do AD (3)
OBS_FEATURES = (["carga", "ues", "satisfacao", "atraso", "potencia", "dormindo", "a3",
                 "carga_destino", "satisfacao_destino", "gap_rsrp", "sinr_ue", "satisfacao_ue"]
                + [f"c{k}_{n}" for k in (0, 1) for n in list(PARAMS) + ["mudanca", "prioridade", "energia", "ad_marcado", "ad_vazao", "ad_radio"]]
                + ["recorrencia", "direto"])
OBS_DIM_SEM_QP = len(OBS_FEATURES)          # políticas treinadas antes da previsão do QP na observação
# previsão do QP que o TS usou no handover (relatório "TS, AD e QP" da Fase 1, alternativa 2; melhoria sugerida pelo
# autor): presente, ganho previsto, ganho pelo limite inferior e incerteza, em fração da oferta do UE
OBS_FEATURES += ["qp_presente", "qp_ganho", "qp_ganho_conservador", "qp_incerteza"]
OBS_DIM_SEM_LADOS = len(OBS_FEATURES)       # políticas treinadas antes dos conflitos com dois lados de várias candidatas
OBS_FEATURES += ["lado1_n", "lado2_n"]      # candidatas de cada lado / 10 (docs/07 §10.2)
OBS_DIM = len(OBS_FEATURES)
N1_DESCONHECIDA = -1                        # a decisão da RDL-N1 não é uma das ações ou não dá para saber
GLOBAL_DIM = OBS_DIM + 2
ACTION_DIM = len(HOLD_ACTIONS)
N_AGENTS = 1
LOAD_BINS = (0.33, 0.66)
MIN_CONTEXTS = 20                           # abaixo disso a família não é treinada (fica na RDL-N1)


def _load_bin(load: float) -> int:
    return sum(load > b for b in LOAD_BINS)


def gnb_of(node_or_gnb: Any) -> int:
    s = str(node_or_gnb)
    return int(s.split("_")[-1]) if "_" in s else int(float(s))


def ad_flags(ad: Optional[Dict[str, Any]]) -> Tuple[float, float, float]:
    """Marca do AD na proposta (handover do TS; docs/08 §A.5 da Fase 1): (marcado, degradação de vazão, degradação de
    rádio RSRP/RSRQ). Sem marca, zeros: propostas de outras xApps e dados anteriores a 2026-11-24."""
    if not ad:
        return (0.0, 0.0, 0.0)
    deg = str(ad.get("degradation") or "")
    return (1.0, 1.0 if "Throughput" in deg else 0.0, 1.0 if ("RSRP" in deg or "RSRQ" in deg) else 0.0)


def qp_flags(qp: Optional[Dict[str, Any]]) -> Tuple[float, float, float, float]:
    """Previsão do QP no handover do TS (campo ``qp`` da proposta; ``qp_ue.qp_context`` da Fase 1): (presente,
    ganho previsto, ganho pelo limite inferior, incerteza), com ganho = (destino − origem) / oferta em [−1, 1] e
    incerteza = (previsto − limite inferior) / oferta em [0, 1]. Sem limite inferior, o conservador repete o previsto
    e a incerteza fica 0. Sem previsão (propostas de outras xApps, dados anteriores a 2026-11-26 sem anotação), zeros."""
    if not qp or qp.get("dst_mbps") is None or qp.get("srv_mbps") is None:
        return (0.0, 0.0, 0.0, 0.0)
    srv, dst = float(qp["srv_mbps"]), float(qp["dst_mbps"])
    low = dst if qp.get("dst_low_mbps") is None else float(qp["dst_low_mbps"])
    ref = float(qp.get("oferta_mbps") or 0.0) or max(srv, dst, 1e-6)
    clip = lambda v, lo, hi: float(min(hi, max(lo, v)))  # noqa: E731
    return (1.0, clip((dst - srv) / ref, -1, 1), clip((low - srv) / ref, -1, 1), clip((dst - low) / ref, 0, 1))


def is_energy_xapp(xapp_id: str) -> bool:
    return str(xapp_id).casefold().startswith(("energy", "es_", "energysaver"))


def order_key(c: Dict[str, Any]) -> Tuple:
    """Ordem canônica das candidatas (a mesma no treino e no motor): parâmetro, xApp, id."""
    return (PARAMS.index(c["parameter"]) if c["parameter"] in PARAMS else 99, str(c["xapp_id"]), str(c.get("id", "")))


def current_value(cell: Optional[Dict[str, Any]], parameter: str) -> float:
    if parameter == "CELL_STATE":
        return 0.0 if (cell or {}).get("sleeping") else 1.0
    v = (cell or {}).get(CELL_FIELD.get(parameter, ""))
    return float(v) if v is not None else DEFAULT.get(parameter, 0.0)


def cell_demand(cell: Optional[Dict[str, Any]], ues: Sequence[Dict[str, Any]], offered: Dict[int, float]) -> float:
    if not cell:
        return 0.0
    return float(sum(offered.get(int(u["ue"]), 0.0) for u in ues if u.get("cell_id") == cell.get("cell_id")
                     and u.get("connected", True)))


def cell_satisfaction(cell: Optional[Dict[str, Any]], ues: Sequence[Dict[str, Any]], offered: Dict[int, float]) -> float:
    if not cell:
        return 0.5
    demand = cell_demand(cell, ues, offered)
    if demand <= 0:
        return 1.0
    return float(min(1.0, (cell.get("thp_mbps") or 0.0) / demand))


# ---------------------------------------------------------------------- contexto
@dataclass(frozen=True)
class Context:
    family: str
    direct: bool
    cell: Tuple[float, ...]                   # carga, ues, satisfação, atraso, potência, dormindo, a3 (normalizados)
    dst: Tuple[float, float]                  # carga e satisfação do destino / vizinha
    ue: Tuple[float, float, float]            # gap de RSRP (dB), SINR (dB), satisfação do UE
    # (parâmetro, mudança em unidades do parâmetro, prioridade, energia, marca do AD: (marcado, vazão, rádio))
    cands: Tuple[Tuple[str, float, int, bool, Tuple[float, float, float]], ...]
    recurrence: int = 0
    n1_choice: int = KEEP_BOTH                # o que a RDL-N1 decidiu (ação de HOLD_ACTIONS)
    load: float = 0.5
    load_dst: float = 0.5
    run_id: str = ""
    qp: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)   # qp_flags do handover entre as candidatas
    # candidatas de cada lado, com a célula e o UE de cada uma: (gnb, parâmetro, mudança, célula, gap de RSRP,
    # satisfação do UE, carga do destino, já em vigor). ``cands`` é a primeira de cada lado.
    sides: Tuple[Tuple[Tuple, ...], ...] = ()
    explored: int = 0                         # 0: sem sorteio; 1: sorteio igual à RDL-N1; 2: fora da RDL-N1


def split_sides(cands: List[Any], key=lambda c: (c["parameter"], c["xapp_id"])) -> Optional[List[List[Any]]]:
    """Os dois lados, na ordem canônica (a regra de ``cardl.families.candidate_sides``); duas candidatas são sempre
    dois lados."""
    if len(cands) == 2:
        return [[cands[0]], [cands[1]]]
    groups: Dict[Any, List[Any]] = {}
    for c in cands:
        groups.setdefault(key(c), []).append(c)
    return list(groups.values()) if len(groups) == 2 else None


def n1_choice_from(resolution: Dict[str, Any], side_ids: Sequence[Sequence[str]], direct: bool) -> int:
    """Decisão da RDL-N1 no conflito, como ação de ``HOLD_ACTIONS``, ou ``N1_DESCONHECIDA``.

    Num sorteio (N12X) ``winners`` é a ação sorteada; a da RDL-N1 vem em ``n1_action`` (nulo: não era uma das ações).
    Registros sem esse campo: é a de maior probabilidade, e empate quer dizer que não era uma das ações. Se o MAPPO
    decidiu, ``winners`` também não é dela."""
    mask = action_mask(direct)
    if resolution.get("propensity") and "n1_action" in resolution:
        a = resolution["n1_action"]
        return int(a) if a is not None and mask[int(a)] > 0 else N1_DESCONHECIDA
    probs = resolution.get("action_probabilities")
    if resolution.get("propensity") and probs:
        top = [i for i, p in enumerate(probs) if p >= max(probs) - 1e-9]
        return top[0] if len(top) == 1 and mask[top[0]] > 0 else N1_DESCONHECIDA
    if resolution.get("source") == "MAPPO" or str(resolution.get("source", "")).startswith("EXPLORACAO"):
        return N1_DESCONHECIDA
    kept = set(resolution.get("winners") or [])
    for a, k in HOLD_ACTIONS.items():
        if mask[a] > 0 and kept == {i for s in k for i in side_ids[s]}:
            return a
    return N1_DESCONHECIDA


def build_context(family: str, direct: bool, cands: List[Dict[str, Any]], cells: Sequence[Dict[str, Any]],
                  ues: Sequence[Dict[str, Any]], offered: Dict[int, float], recurrence: int = 0,
                  winners: Optional[Sequence[str]] = None, run_id: str = "",
                  resolution: Optional[Dict[str, Any]] = None, current: Optional[set] = None) -> Optional[Context]:
    """Contexto de um conflito a partir do KPM da janela (formato do log da malha fechada) e das candidatas."""
    groups = split_sides(sorted(cands, key=order_key)) if len(cands) >= 2 else None
    if groups is None:
        return None
    cands = [g[0] for g in groups]
    by_gnb = {int(c["gnb"]): c for c in cells}
    first = cands[0]
    cell = by_gnb.get(int(first["gnb"]))
    if cell is None:
        return None
    ho = next((c for c in cands if c["parameter"] == "HANDOVER"), None)
    other = next((c for c in cands if int(c["gnb"]) != int(first["gnb"])), None)
    dst = None
    if ho is not None:
        dst = by_gnb.get(int(round(float(ho["value"]))))
    elif other is not None:
        dst = by_gnb.get(int(other["gnb"]))
    gap, sinr, ue_sat = 0.0, 10.0, 0.5
    if ho is not None and ho.get("ue") is not None and int(ho["ue"]) >= 0:
        u = next((x for x in ues if int(x.get("ue", -1)) == int(ho["ue"])), None)
        if u is not None:
            src_cell = by_gnb.get(int(ho["gnb"]))
            rsrp = u.get("rsrp_dbm") or {}
            if dst is not None and src_cell is not None:
                gap = float(rsrp.get(str(dst["cell_id"]), 0.0)) - float(rsrp.get(str(src_cell["cell_id"]), 0.0))
            sinr = float(u.get("sinr_db") or 10.0)
            off = offered.get(int(ho["ue"]))
            ue_sat = float(min(1.0, (u.get("thp_mbps") or 0.0) / off)) if off else 0.5
    load = float(cell.get("prb_util") or 0.0)
    cvec = (load, min(1.0, (cell.get("n_ues") or 0) / 40.0), cell_satisfaction(cell, ues, offered),
            min(1.0, (cell.get("delay_ms") or 0.0) / 20.0), current_value(cell, "TX_POWER") / 20.0,
            1.0 if cell.get("sleeping") else 0.0, current_value(cell, "A3_OFFSET") / 10.0)
    dvec = (float((dst or {}).get("prb_util") or 0.0), cell_satisfaction(dst, ues, offered) if dst else 0.5)
    slots = []
    for c in cands:
        p = c["parameter"]
        here = by_gnb.get(int(c["gnb"]))
        delta = 0.0 if p == "HANDOVER" else float(c["value"]) - current_value(here, p)
        slots.append((p, delta, int(c.get("priority", 50)), is_energy_xapp(c.get("xapp_id", "")), ad_flags(c.get("ad"))))
    res = dict(resolution or {}, **({} if winners is None else {"winners": list(winners)}))
    choice = n1_choice_from(res, [[c.get("id") for c in g] for g in groups], direct) if res else N1_DESCONHECIDA
    explored = 0 if not res.get("propensity") else (1 if res.get("family_action") == choice else 2)

    def member(c):
        here, p = by_gnb.get(int(c["gnb"])), c["parameter"]
        if here is None:
            return None
        mgap, msat, mdst = 0.0, 0.5, 0.0
        if p == "HANDOVER":
            to = by_gnb.get(int(round(float(c["value"]))))
            u = next((x for x in ues if int(x.get("ue", -1)) == int(c.get("ue", -1))), None)
            if u is not None and to is not None:
                rsrp = u.get("rsrp_dbm") or {}
                mgap = float(rsrp.get(str(to["cell_id"]), 0.0)) - float(rsrp.get(str(here["cell_id"]), 0.0))
                off = offered.get(int(c["ue"]))
                msat = float(min(1.0, (u.get("thp_mbps") or 0.0) / off)) if off else 0.5
            mdst = float((to or {}).get("prb_util") or 0.0)
        mcell = (float(here.get("prb_util") or 0.0), min(1.0, (here.get("n_ues") or 0) / 40.0),
                 cell_satisfaction(here, ues, offered), min(1.0, (here.get("delay_ms") or 0.0) / 20.0),
                 current_value(here, "TX_POWER") / 20.0)
        delta = 0.0 if p == "HANDOVER" else float(c["value"]) - current_value(here, p)
        return (int(c["gnb"]), p, delta, mcell, mgap, msat, mdst, current is not None and c.get("id") not in current)

    sides = tuple(tuple(member(c) for c in g) for g in groups)
    if any(m is None for s in sides for m in s):
        return None
    return Context(family=family, direct=direct, cell=cvec, dst=dvec, ue=(gap, sinr, ue_sat), cands=tuple(slots),
                   recurrence=int(recurrence), n1_choice=choice, load=load, load_dst=dvec[0], run_id=run_id,
                   qp=qp_flags(ho.get("qp")) if ho is not None else (0.0, 0.0, 0.0, 0.0), sides=sides, explored=explored)


def observation(c: Context) -> np.ndarray:
    obs = list(c.cell) + list(c.dst) + [(np.clip(c.ue[0], -20, 20) + 20) / 40.0, (np.clip(c.ue[1], -10, 30) + 10) / 40.0,
                                        c.ue[2]]
    for p, delta, prio, energy, ad in c.cands:
        onehot = [1.0 if p == q else 0.0 for q in PARAMS]
        obs += onehot + [float(np.clip(delta / SCALE.get(p, 1.0), -1, 1)), prio / 100.0, 1.0 if energy else 0.0] + list(ad)
    obs += [min(c.recurrence, 5) / 5.0, 1.0 if c.direct else 0.0]
    obs += list(c.qp)
    obs += [min(1.0, len(s) / 10.0) for s in c.sides]
    return np.asarray(obs, dtype=np.float32)


def action_mask(direct: bool) -> np.ndarray:
    mask = np.ones(ACTION_DIM, dtype=np.float32)
    mask[HOLD_BOTH] = 0.0
    if direct:
        mask[KEEP_BOTH] = 0.0
    return mask


def contexts_from_transitions(transitions: Sequence[Dict[str, Any]], families: Sequence[str] = FAMILIES_ENV
                              ) -> Dict[str, List[Context]]:
    """Contextos dos conflitos reais por família (resoluções com dois lados, sem xApp de teste)."""
    out: Dict[str, List[Context]] = {f: [] for f in families}
    seen: Dict[str, Dict[str, Dict]] = {}       # propostas já vistas por execução (incumbentes de janelas anteriores)
    for rec in transitions:
        props = seen.setdefault(rec.get("run_id", ""), {})
        current = {p["id"] for p in rec.get("proposals") or []}
        props.update({p["id"]: p for p in rec.get("proposals") or []})
        offered = {int(k): float(v) for k, v in (rec.get("ue_offered_mbps") or {}).items()}
        for r in rec.get("resolutions") or []:
            inv = [props.get(i) for i in r.get("involved") or []]
            if any(p is None for p in inv) or len(inv) < 2:
                continue
            fam = r.get("family") or classify_params(r.get("conflict_type", ""), [p["parameter"] for p in inv],
                                                     [p["xapp_id"] for p in inv])
            if fam not in out:
                continue
            ctx = build_context(fam, r.get("conflict_type") == "DIRECT", inv, rec.get("cells") or [],
                                rec.get("ues") or [], offered, recurrence=_recurrence(r.get("route_reason", "")),
                                resolution=r, run_id=rec.get("run_id", ""), current=current)
            if ctx is not None:
                out[fam].append(ctx)
    return out


def _recurrence(route_reason: str) -> int:
    import re
    m = re.search(r"grafo: (\d+) conflito", route_reason or "")
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------------- resposta da RAN
@dataclass
class EffectModel:
    """Efeitos medidos por (parâmetro, sentido, faixa de carga): vetores [Δsatisfação, Δatraso, ΔUEs, energia]
    por unidade de mudança de referência (``ref``: mediana de |mudança| no grupo). Cada efeito guarda as
    características da célula em que foi medido (``features``: carga, UEs, potência, satisfação, |mudança|); o
    sorteio escolhe entre os ``k`` efeitos medidos em contextos mais parecidos (vizinhos mais próximos), para que a
    resposta dependa do contexto do conflito e não só do parâmetro."""
    effects: Dict[str, List[List[float]]]
    ref: Dict[str, float]
    loss_a: float = -5.0
    loss_b: float = 0.0
    sat_after_ho: Optional[Tuple[float, float, float]] = None
    n_actions: Dict[str, int] = field(default_factory=dict)
    source: str = "prior"
    features: Dict[str, List[List[float]]] = field(default_factory=dict)
    k_neighbors: int = 5
    weights: Dict[str, List[float]] = field(default_factory=dict)   # 1 / probabilidade do sorteio (N12X); 1 sem sorteio

    @staticmethod
    def key(parameter: str, sign: int, load_bin: Optional[int] = None) -> str:
        return f"{parameter}|{sign}" + ("" if load_bin is None else f"|{load_bin}")

    @staticmethod
    def feature_vector(cell_vec: Sequence[float], parameter: str, delta: float) -> List[float]:
        """Características do contexto: carga, UEs, potência, satisfação (de ``Context.cell``) e |mudança|."""
        return [float(cell_vec[0]), float(cell_vec[1]), float(cell_vec[4]), float(cell_vec[2]),
                float(min(1.0, abs(delta) / SCALE.get(parameter, 1.0)))]

    def _pick(self, rng: np.random.Generator, k: str, feats: Optional[Sequence[float]]) -> int:
        n = len(self.effects[k])
        f = self.features.get(k)
        if feats is None or not f or len(f) != n or n <= self.k_neighbors:
            return self._draw(rng, k, np.arange(n))
        d = np.linalg.norm(np.asarray(f, dtype=np.float64) - np.asarray(feats, dtype=np.float64), axis=1)
        nearest = np.argsort(d, kind="stable")[:self.k_neighbors]
        return self._draw(rng, k, nearest)

    def _draw(self, rng: np.random.Generator, k: str, idx: np.ndarray) -> int:
        w = self.weights.get(k)
        if not w or len({w[i] for i in idx}) == 1:
            return int(idx[int(rng.integers(len(idx)))])
        p = np.asarray([w[i] for i in idx], dtype=np.float64)
        return int(rng.choice(idx, p=p / p.sum()))

    def sample(self, rng: np.random.Generator, parameter: str, delta: float, load: float,
               feats: Optional[Sequence[float]] = None) -> np.ndarray:
        sign = 1 if delta > 0 else (-1 if delta < 0 else 0)
        for k in (self.key(parameter, sign, _load_bin(load)), self.key(parameter, sign), self.key(parameter, 0)):
            if self.effects.get(k):
                vec = np.asarray(self.effects[k][self._pick(rng, k, feats)], dtype=np.float64)
                ref = self.ref.get(k, 0.0)
                scale = 1.0 if ref <= 0 or delta == 0 else float(np.clip(abs(delta) / ref, 0.0, 3.0))
                return vec * np.array([scale, scale, scale, 1.0])
        return np.zeros(4)

    def p_loss(self, gap_db: float) -> float:
        z = self.loss_a + self.loss_b * gap_db
        return 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, z))))

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["effects"] = {k: len(v) for k, v in self.effects.items()}
        d.pop("features", None)
        d["weighted_effects"] = {k: sum(x > 1 for x in v) for k, v in d.pop("weights").items() if any(x > 1 for x in v)}
        return d


def _energy(before: Dict[str, Any], after: Dict[str, Any]) -> float:
    """Economia relativa de potência irradiada (linear) da célula; dormir conta como economia total."""
    if after.get("sleeping") and not before.get("sleeping"):
        return 1.0
    p0, p1 = current_value(before, "TX_POWER"), current_value(after, "TX_POWER")
    return float(1.0 - 10 ** ((p1 - p0) / 10.0))


def fit_effects(transitions: Sequence[Dict[str, Any]], handovers: Sequence[Dict[str, Any]] = ()) -> EffectModel:
    """Calibra os efeitos com as ações aplicadas sozinhas na sua célula (nenhuma outra ação na mesma célula na
    janela), comparando o KPM da janela com o de 1 s depois."""
    effects: Dict[str, List[List[float]]] = {}
    feats: Dict[str, List[List[float]]] = {}
    deltas: Dict[str, List[float]] = {}
    counts: Dict[str, int] = {}
    weights: Dict[str, List[float]] = {}
    for rec in transitions:
        later = rec.get("cells_1s")
        if not later:
            continue
        props = {p["id"]: p for p in rec.get("proposals") or []}
        applied = [props[i] for i in rec.get("actions") or [] if i in props]
        per_cell: Dict[int, int] = {}
        for a in applied:
            per_cell[int(a["gnb"])] = per_cell.get(int(a["gnb"]), 0) + 1
        before = {int(c["gnb"]): c for c in rec.get("cells") or []}
        after = {int(c["gnb"]): c for c in later}
        offered = {int(k): float(v) for k, v in (rec.get("ue_offered_mbps") or {}).items()}
        ues = rec.get("ues") or []
        prop: Dict[str, float] = {}             # ação que só foi aplicada por sorteio: probabilidade registrada
        for r in rec.get("resolutions") or []:
            for i in (r.get("winners") or []) if r.get("propensity") else []:
                prop[i] = prop.get(i, 1.0) * float(r["propensity"])
        for a in applied:
            g, p = int(a["gnb"]), a["parameter"]
            if p == "HANDOVER" or per_cell.get(g) != 1 or g not in before or g not in after:
                continue
            b, f = before[g], after[g]
            delta = float(a["value"]) - current_value(b, p)
            sign = 1 if delta > 0 else (-1 if delta < 0 else 0)
            demand = cell_demand(b, ues, offered)      # a mesma demanda antes e depois (UEs da janela da decisão)
            sat0 = cell_satisfaction(b, ues, offered)
            sat1 = float(min(1.0, (f.get("thp_mbps") or 0.0) / demand)) if demand > 0 else sat0
            vec = [sat1 - sat0, float(np.clip(((f.get("delay_ms") or 0.0) - (b.get("delay_ms") or 0.0)) / 20.0, -1, 1)),
                   ((f.get("n_ues") or 0) - (b.get("n_ues") or 0)) / 40.0, _energy(b, f)]
            cvec = (float(b.get("prb_util") or 0.0), min(1.0, (b.get("n_ues") or 0) / 40.0), sat0, 0.0,
                    current_value(b, "TX_POWER") / 20.0)
            fv = EffectModel.feature_vector(cvec, p, delta)
            for k in (EffectModel.key(p, sign, _load_bin(float(b.get("prb_util") or 0.0))), EffectModel.key(p, sign),
                      EffectModel.key(p, 0)):
                effects.setdefault(k, []).append(vec)
                feats.setdefault(k, []).append(fv)
                deltas.setdefault(k, []).append(abs(delta))
                weights.setdefault(k, []).append(propensity_weight(prop.get(a["id"])))
            counts[p] = counts.get(p, 0) + 1
    ref = {k: float(np.median(v)) for k, v in deltas.items() if v}
    model = EffectModel(effects=effects, ref=ref, n_actions=counts, source="calibrado", features=feats,
                        weights=weights)
    if handovers:
        from cardl.marl.env_handover_prb import fit_response
        ho = fit_response(handovers)
        model.loss_a, model.loss_b, model.sat_after_ho = ho.loss_a, ho.loss_b, ho.sat_after_ho
        model.n_actions["HANDOVER"] = ho.n_handovers
    return model


# ---------------------------------------------------------------------- ambiente
@dataclass
class EnvConfig:
    steps_per_episode: int = 64
    w_sat: float = 1.0
    w_energy: float = 0.3
    w_delay: float = 0.2
    c_control: float = 0.02
    degradation_limit: float = 0.15      # queda de satisfação da célula que conta como degradação severa
    cost_limit: float = 0.05


@dataclass
class StepInfo:
    action: int
    applied: Tuple[bool, bool]
    lost: bool
    degraded: bool
    d_sat: float
    energy: float


class FamilyEnv:
    def __init__(self, family: str, contexts: Sequence[Context], model: EffectModel,
                 config: Optional[EnvConfig] = None, seed: int = 0):
        if not contexts:
            raise ValueError(f"família {family}: sem contextos")
        self.family = family
        self.contexts = list(contexts)
        self.model = model
        self.config = config or EnvConfig()
        self.rng = np.random.default_rng(seed)
        self.t = 0
        self.ctx = self.contexts[0]

    def _sample(self) -> Context:
        return self.contexts[int(self.rng.integers(len(self.contexts)))]

    def action_mask(self, agent: int = 0) -> np.ndarray:
        return action_mask(self.ctx.direct)

    def observe(self, agent: int = 0) -> np.ndarray:
        return observation(self.ctx)

    def global_state(self) -> np.ndarray:
        phase = 2 * np.pi * (self.t / self.config.steps_per_episode)
        return np.concatenate([self.observe(), np.array([np.sin(phase), np.cos(phase)], dtype=np.float32)])

    def reset(self, seed: Optional[int] = None) -> List[np.ndarray]:
        if seed is not None:
            self.rng = np.random.default_rng(seed)
        self.t = 0
        self.ctx = self._sample()
        return [self.observe()]

    def outcome(self, action: int) -> Tuple[float, float, StepInfo]:
        cfg, c = self.config, self.ctx
        if self.action_mask()[action] < 0.5:
            action = c.n1_choice if self.action_mask()[c.n1_choice] > 0.5 else HOLD_SECOND
        kept = HOLD_ACTIONS[action]
        d_delay = energy = 0.0
        d_cell: Dict[int, float] = {}
        lost, n = False, 0
        for gnb, p, delta, cell, gap, ue_sat, load_dst, incumbent in (m for i in kept for m in c.sides[i]):
            if incumbent:                       # já em vigor: mantê-la ou segurá-la não muda a rede agora
                continue
            n += 1
            if p == "HANDOVER":
                fell = bool(self.rng.random() < self.model.p_loss(gap))
                lost = lost or fell
                sat = self.model.sat_after_ho
                after = 0.0 if fell else (ue_sat if sat is None else float(sat[_load_bin(load_dst)]))
                d_cell[gnb] = d_cell.get(gnb, 0.0) + (after - ue_sat) / max(1.0, 40.0 * cell[1])   # um UE na célula
                continue
            vec = self.model.sample(self.rng, p, delta, cell[0], EffectModel.feature_vector(cell, p, delta))
            d_cell[gnb] = d_cell.get(gnb, 0.0) + float(vec[0])
            d_delay += float(vec[1]); energy += float(vec[3])
        d_sat = sum(d_cell.values())
        degraded = any(v < -cfg.degradation_limit for v in d_cell.values())
        reward = cfg.w_sat * d_sat + cfg.w_energy * energy - cfg.w_delay * max(0.0, d_delay) - cfg.c_control * n
        cost = 1.0 if (lost or degraded) else 0.0
        info = StepInfo(action=action, applied=(0 in kept, 1 in kept), lost=lost, degraded=degraded, d_sat=d_sat,
                        energy=energy)
        return float(reward), cost, info

    def step(self, actions: List[int]):
        reward, cost, info = self.outcome(int(actions[0]))
        self.t += 1
        done = self.t >= self.config.steps_per_episode
        if not done:
            self.ctx = self._sample()
        return [self.observe()], reward, cost, done, info


def n1_policy(env: FamilyEnv) -> List[int]:
    """Referência: a decisão que a RDL-N1 tomou no conflito real (TVS/EEVS)."""
    return [env.ctx.n1_choice]


def fixed_policy(action: int):
    return lambda env: [action]


# ---------------------------------------------------------------------- motor (malha fechada)
def candidates_from_actions(actions: list) -> List[Dict[str, Any]]:
    return [{"id": a.action_id, "xapp_id": a.xapp_id, "gnb": gnb_of(a.node_id), "parameter": a.parameter,
             "value": float(a.value), "priority": int(a.priority),
             "ue": -1 if getattr(a, "ue_id", None) is None else int(a.ue_id),
             "ad": (getattr(a, "context_features", None) or {}).get("ad"),
             "qp": (getattr(a, "context_features", None) or {}).get("qp")} for a in actions]


def make_observe(family: str, obs_dim: int = OBS_DIM):
    """Observação de um conflito real: KPM da janela entregue ao raciocínio (``observe_kpm``) e candidatas. Com
    ``obs_dim`` = ``OBS_DIM_SEM_QP`` (política treinada antes da previsão do QP), a observação sai sem ela."""
    if obs_dim not in (OBS_DIM, OBS_DIM_SEM_LADOS, OBS_DIM_SEM_QP):
        raise ValueError(f"dimensão da observação {obs_dim}: esperado {OBS_DIM}, {OBS_DIM_SEM_LADOS} ou {OBS_DIM_SEM_QP}")
    def observe(reasoning, candidates: list) -> np.ndarray:
        kpm = getattr(reasoning, "closed_loop_kpm", None)
        if not kpm:
            raise RuntimeError("sem KPM da malha fechada no raciocínio")
        offered = {int(k): float(v) for k, v in (getattr(reasoning, "closed_loop_offered", None) or {}).items()}
        info = getattr(reasoning, "_route_info", {}) or {}
        conflict_direct = len({a.parameter for a in candidates}) == 1 and len({a.node_id for a in candidates}) == 1
        ctx = build_context(family, conflict_direct, candidates_from_actions(candidates), kpm.get("cells") or [],
                            kpm.get("ues") or [], offered, recurrence=int(info.get("kg_recent_conflicts", 0)))
        if ctx is None:
            raise RuntimeError("contexto incompleto (célula ausente no KPM)")
        return observation(ctx)[:obs_dim]
    return observe


def order_actions(candidates: list) -> list:
    return sorted(candidates, key=lambda a: order_key({"parameter": a.parameter, "xapp_id": a.xapp_id,
                                                       "id": a.action_id}))


def mask_actions(reasoning, candidates: list) -> np.ndarray:
    direct = len({a.parameter for a in candidates}) == 1 and len({a.node_id for a in candidates}) == 1
    return action_mask(direct)

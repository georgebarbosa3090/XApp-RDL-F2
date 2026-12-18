"""
Motor de decisão da RDL-N2: MAPPO sobre o núcleo RDL-N1 da Fase 1.

``CARDLReasoning`` estende ``src.core.reasoning.Reasoning`` (Fase 1). Para conflitos diretos de
``PRB_QUOTA`` com uma política carregada, consulta o MAPPO; nos demais casos, e sempre que o
MAPPO não decidir dentro do orçamento, usa a arbitragem TVS/EEVS da Fase 1 (reserva
reprodutível do contrato F1↔F2). O Refinement da Fase 1 continua validando a ação escolhida
no pipeline da ``RDLxApp``, qualquer que seja a origem.

Reserva para a RDL-N1 quando:
- não há checkpoint, ou o sha256 dele difere do esperado;
- o conflito não é de ``PRB_QUOTA`` (o MAPPO foi treinado só para tetos de PRB por fatia);
- a probabilidade da ação escolhida fica abaixo de ``min_confidence``;
- a inferência passa de ``time_budget_ms``;
- o MAPPO escolhe uma proposta que não está entre as candidatas, ou o no-op;
- a política A1 20002 desliga o MARL.

Famílias de conflito (docs/07, ``cardl/families.py``): além do checkpoint da família A (teto de PRB direto),
outras famílias podem ter política registrada em ``self.families`` (``FamilyRegistry``). Nelas a política decide
que ações manter. Sem política registrada para a família do conflito, a reserva e o motivo são os de antes.
Segurar todas as ações volta à RDL-N1, porque a Fase 1 trata uma resolução vazia como rejeição do Safety Guard.

Família A sem modelo: com ``CARDL_FAMILIA_A=regra``, uma regra fixa sobre o mesmo KPM por fatia decide no lugar do
MAPPO, no mesmo escopo e com as mesmas opções (docs/05 §8). É o braço de comparação do teste no RIC real: mede quanto
do resultado vem da informação e quanto do aprendizado. Com ``CARDL_FAMILIA_A=regra_medida``, a mesma regra usa também as
vazões que cada fatia já teve com outros tetos na mesma carga (``CapHistory``; docs/05 §9).

Cada decisão registra a origem, a família e, na reserva, o motivo (``last_decision``).
"""

import hashlib
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from src.conflict_types import ConflictEvent, ResolutionAction, ResolutionStrategy, XAppAction, target_parameter
from src.core.reasoning import Reasoning

from cardl.families import (A, HOLD_ACTIONS, HOLD_FIRST, HOLD_SECOND, KEEP_BOTH, FamilyRegistry, classify,
                            involves_test_xapp)
from cardl.marl.env import (ACTION_DIM, MOTOR_V2, OBS_DIM, SLOT_FEATURES, SLOTS, canonical_order,
                            motor_observation)
from cardl.marl.env_celula import CELULA_V3, CapHistory, cell_observation, rule_choice, slice_kpm
from cardl.marl.env_feixes import CELULA_V4, beam_observation
from cardl.marl.env_familias import gnb_of


REGRA_KPM, REGRA_MEDIDA = "REGRA_KPM", "REGRA_MEDIDA"
RULES = {"regra": REGRA_KPM, "regra_medida": REGRA_MEDIDA}      # regra fixa da família A -> origem no registro
FAMILY_A_DECIDERS = ("modelo", *RULES)


@dataclass
class DecisionRecord:
    source: str                      # "MAPPO", REGRA_KPM ou REGRA_MEDIDA (regras da família A) ou "H_RDL"
    reason: str = ""
    confidence: Optional[float] = None
    latency_ms: Optional[float] = None
    probabilities: List[float] = field(default_factory=list)
    context: Dict[str, float] = field(default_factory=dict)   # grafo de conhecimento da Fase 1
    family: Optional[str] = None     # família do conflito (cardl/families.py)
    policy_sha256: Optional[str] = None   # checkpoint da política da família que decidiu
    action: Optional[int] = None          # ação escolhida (HOLD_ACTIONS) pela política da família
    sides: List[List[str]] = field(default_factory=list)   # exploração: ids das candidatas de cada lado
    n1_action: Optional[int] = None       # exploração: o que a RDL-N1 faria (None: não é uma das ações)
    side_in_force: Optional[int] = None   # exploração: lado que já estava em vigor


class CARDLReasoning(Reasoning):
    def __init__(self, memory: Any, config: Optional[dict] = None, inter_cell_rules=None,
                 checkpoint_path: Optional[str] = None, expected_sha256: Optional[str] = None,
                 min_confidence: float = 0.5, time_budget_ms: float = 20.0,
                 base_throughput_mbps: float = 151.488):
        super().__init__(memory, config=config, inter_cell_rules=inter_cell_rules)
        self.min_confidence = float(min_confidence)
        self.time_budget_ms = float(time_budget_ms)
        self.base_throughput_mbps = float(base_throughput_mbps)
        self.marl_enabled = True
        self.family_a = "modelo"              # quem decide a família A: ``use_family_a``
        self.cap_history: Optional[CapHistory] = None      # só com ``regra_medida`` ou checkpoint ``CELULA_V4``
        self.policy = None
        self.committed_lookup = None          # (nó, alvo) -> ação em vigor na RAN; posto por ``install_reasoning``
        self.policy_sha256: Optional[str] = None
        self.last_decision: Optional[DecisionRecord] = None
        # Grafo de conhecimento da Fase 1 (o mesmo da RDLxApp); fornece o contexto de cada decisão
        self.knowledge_graph = None
        self.families = FamilyRegistry()
        self.families_info: Dict[str, Any] = {}
        self._family: Optional[str] = None
        # KPM bruto da janela da malha fechada (células e UEs) e taxa oferecida por UE (HELLO do ns-3): observação
        # das políticas das famílias B, D, E e M (``observe_kpm``, chamado pelo orquestrador da Fase 1)
        self.closed_loop_kpm: Optional[Dict[str, Any]] = None
        self.closed_loop_offered: Dict[str, float] = {}
        self._route_info: Dict[str, Any] = {}
        if checkpoint_path:
            self.load_policy(checkpoint_path, expected_sha256)

    def use_family_a(self, decider: str) -> None:
        """Quem decide a disputa de teto de PRB: ``modelo`` (checkpoint), ``regra`` (fixa, sobre o KPM por fatia) ou
        ``regra_medida`` (a mesma, com as vazões já medidas em outros tetos)."""
        if decider not in FAMILY_A_DECIDERS:
            raise ValueError(f"CARDL_FAMILIA_A={decider!r}: use {' ou '.join(FAMILY_A_DECIDERS)}")
        self.family_a = decider
        self.cap_history = CapHistory() if decider == "regra_medida" or self._needs_history() else None

    def _needs_history(self) -> bool:
        """Checkpoint ``CELULA_V4``: o ator vê as vazões já medidas em outros tetos (docs/05 §10)."""
        return getattr(getattr(self, "policy", None), "interface", None) == CELULA_V4

    def observe_kpm(self, kpm: Dict[str, Any], offered: Optional[Dict[str, float]] = None) -> None:
        """KPM da janela entregue pelo orquestrador da malha fechada antes da decisão da janela."""
        self.closed_loop_kpm = kpm
        if offered:
            self.closed_loop_offered = dict(offered)
        if getattr(self, "cap_history", None) is not None:
            self._record_caps()

    def _record_caps(self) -> None:
        """Guarda o que cada fatia recebeu na janela com o teto em vigor. Janela sem teto confirmado, sem KPM por fatia ou
        medida com outro teto não entra."""
        for cell in self.closed_loop_kpm.get("cells") or []:
            gnb = int(cell["gnb"])
            committed, quota = self.committed_action(f"gnb_{gnb}", "PRB_QUOTA"), cell.get("prb_quota")
            cap = None if committed is None else float(committed.value)
            if cap is None or (quota is not None and abs(float(quota) - cap) > 0.5):
                continue
            try:
                s = slice_kpm(self.closed_loop_kpm, self.closed_loop_offered, gnb)
            except RuntimeError:
                continue
            self.cap_history.record(gnb, float(self.closed_loop_kpm["t"]), cap, s)

    def load_family_policies(self, selection_path: str) -> Dict[str, Any]:
        """Registra as políticas selecionadas das famílias (``cardl/marl/train_familias.py``), conferindo o sha256
        de cada checkpoint. Família sem seleção fica com a RDL-N1."""
        import json
        from pathlib import Path
        from cardl.families import FamilyPolicy
        from cardl.marl.env_familias import OBS_DIM as OBS_DIM_FAMILIAS, make_observe, mask_actions, order_actions
        from cardl.marl.mappo import MAPPO, Dims
        sel_path = Path(selection_path)
        data = json.loads(sel_path.read_text(encoding="utf-8"))
        dims = Dims.from_dict(data["dims"])
        root = sel_path.resolve().parents[3]          # <repo>/experiments/training/familias/selection.json
        info = {"selection": sel_path.name, "selection_sha256": hashlib.sha256(sel_path.read_bytes()).hexdigest(),
                "families": {}}
        for fam, entry in (data.get("families") or {}).items():
            chosen = entry.get("selected")
            if not chosen:
                info["families"][fam] = None
                continue
            ckpt = Path(chosen["checkpoint"])
            ckpt = ckpt if ckpt.is_absolute() else root / ckpt
            digest = hashlib.sha256(ckpt.read_bytes()).hexdigest()
            if digest != chosen["sha256"]:
                raise ValueError(f"família {fam}: sha256 do checkpoint {digest} difere do selecionado {chosen['sha256']}")
            model = MAPPO.load(str(ckpt), expected=dims)
            model.probabilities(np.zeros(dims.obs, dtype=np.float32), np.ones(dims.actions, dtype=np.float32))
            self.families.register(FamilyPolicy(family=fam, model=model, sha256=digest,
                                                observe=make_observe(fam, dims.obs),
                                                max_candidates=2, order=order_actions, mask=mask_actions,
                                                sides=dims.obs == OBS_DIM_FAMILIAS))
            info["families"][fam] = {"seed": chosen["seed"], "sha256": digest}
        self.families_info = info
        return info

    # ---------------------------------------------------------------- modelo
    def load_policy(self, path: str, expected_sha256: Optional[str]) -> None:
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if expected_sha256 and digest != expected_sha256:
            raise ValueError(f"checkpoint {path}: sha256 {digest} difere do esperado {expected_sha256}")
        from cardl.marl.mappo import MAPPO
        self.policy = MAPPO.load(path)
        self.policy_sha256 = digest
        if self._needs_history() and getattr(self, "cap_history", None) is None:
            self.cap_history = CapHistory()
        # Aquecimento: a primeira inferência do PyTorch é bem mais lenta e estouraria o orçamento
        mask = np.ones(ACTION_DIM, dtype=np.float32)
        self.policy.probabilities(np.zeros(self.policy.dims.obs, dtype=np.float32), mask)

    def apply_model_policy(self, policy: Dict[str, Any]) -> None:
        """Política A1 20002 (CARDL_Model_Policy): liga/desliga o MARL e ajusta a confiança mínima."""
        self.marl_enabled = bool(policy.get("marl_enabled", True))
        if "min_confidence" in policy:
            self.min_confidence = float(policy["min_confidence"])
        self.families.apply_model_policy(policy)

    # ---------------------------------------------------------------- decisão
    def _context(self, conflict: ConflictEvent) -> Dict[str, float]:
        if self.knowledge_graph is None or not conflict.involved_xapps:
            return {}
        first = conflict.involved_xapps[0]
        try:
            return self.knowledge_graph.context_features(first.node_id, first.parameter)
        except Exception:
            return {}

    def resolve(self, conflict: ConflictEvent) -> ResolutionAction:
        self._family = classify(conflict)
        resolution = self._resolve(conflict)
        if self.last_decision is not None:
            self.last_decision.context = self._context(conflict)
            self.last_decision.family = self._family
        return resolution

    # ---------------------------------------------------------------- exploração (coleta de dados)
    def enable_exploration(self, epsilon: float, seed: int = 0) -> None:
        """Rodada de exploração (docs/07 §8): nas famílias B, C, D, E e M com dois lados, com probabilidade
        ``epsilon`` a decisão é uma ação admissível sorteada (manter os dois lados, segurar o primeiro ou o segundo;
        no direto, um dos dois); senão, a da RDL-N1. Um lado é uma candidata ou, com mais de duas, o grupo de
        candidatas do mesmo (parâmetro, xApp) (``candidate_sides``). A probabilidade da ação tomada vai ao registro
        (``propensity``), com os lados (``sides``), para o treino corrigir o viés da coleta. Quando a RDL-N1 mantém
        só parte de um lado, a escolha dela não é uma das ações e o sorteio é uniforme. Só para coleta de dados,
        nunca para avaliação.

        Quando um lado inteiro já está em vigor (a margem A3 aplicada antes, contra um handover novo), segurá-lo não
        muda a rede: restam dois resultados, deixar passar ou segurar o lado novo. O sorteio é só entre eles, e
        ``epsilon`` (no máximo 0,5) é a probabilidade de sair da escolha da RDL-N1 (docs/07 §12)."""
        self.explore_epsilon = float(epsilon)
        self.explore_rng = np.random.default_rng(seed)

    def committed_action(self, node_id: str, target: str) -> Optional[XAppAction]:
        """Ação em vigor no alvo (``target_parameter``), ou ``None``. Na aplicação real ela está na percepção da Fase 1
        (``committed_lookup``); o SDL (``SdlRepository``) não a guarda."""
        lookup = self.committed_lookup or getattr(self.memory, "get_committed_action", None)
        return lookup(node_id, target) if callable(lookup) else None

    def _in_force(self, action: XAppAction) -> bool:
        """Ação já confirmada pela RAN (o mesmo teste da Fase 1, ``is_incumbent``)."""
        committed = self.committed_action(action.node_id, target_parameter(action))
        return committed is not None and committed.action_id == action.action_id

    @staticmethod
    def _probabilities_with_side_in_force(held_new: int, held_old: int, n1_choice: Optional[int], eps: float):
        """Sorteio entre deixar passar e segurar o lado novo. Deixar passar é a ação da RDL-N1, se for essa a dela."""
        passes = held_old if n1_choice == held_old else KEEP_BOTH
        if n1_choice is None:
            return {passes: 0.5, held_new: 0.5}
        away = min(eps, 0.5)
        return {a: 1 - away if a == n1_choice else away for a in (passes, held_new)}

    def _resolve_by_exploration(self, conflict: ConflictEvent):
        from cardl.families import B, C, D, E, M, candidate_sides
        from cardl.marl.env_familias import action_mask, order_actions
        if self._family not in (B, C, D, E, M):
            return None, None
        candidates = order_actions(list(conflict.involved_xapps))
        sides = candidate_sides(candidates)
        if sides is None:
            return None, None
        direct = len({a.parameter for a in candidates}) == 1 and len({a.node_id for a in candidates}) == 1
        mask = action_mask(direct)
        n1 = super().resolve(conflict)
        kept_ids = {a.action_id for a in n1.winning_actions}
        n1_choice = next((a for a, k in HOLD_ACTIONS.items()
                          if {c.action_id for i in k for c in sides[i]} == kept_ids and mask[a] > 0), None)
        admissible = [a for a in range(len(mask)) if mask[a] > 0]
        eps = self.explore_epsilon
        old = [i for i, side in enumerate(sides) if all(self._in_force(c) for c in side)]
        if len(old) == 2:                         # nada de novo: a RDL-N1 decide
            return None, None
        if old and not direct:
            held = (HOLD_FIRST, HOLD_SECOND)
            probs = self._probabilities_with_side_in_force(held[1 - old[0]], held[old[0]], n1_choice, eps)
            admissible = sorted(probs)
        elif n1_choice is None:                   # RDL-N1 fora das ações admissíveis: sorteio uniforme
            probs = {a: 1.0 / len(admissible) for a in admissible}
        else:
            probs = {a: eps / len(admissible) + (1 - eps) * (a == n1_choice) for a in admissible}
        choice = int(self.explore_rng.choice(admissible, p=[probs[a] for a in admissible]))
        record = DecisionRecord("EXPLORACAO", reason=f"exploração ε={eps:g}", confidence=probs[choice],
                                probabilities=[float(probs.get(a, 0.0)) for a in range(len(mask))], family=self._family)
        record.action = choice
        record.sides = [[c.action_id for c in side] for side in sides]
        record.n1_action, record.side_in_force = n1_choice, old[0] if old else None
        if choice == n1_choice:
            record.source = "EXPLORACAO_N1"
            return n1, record
        kept = [c for i in HOLD_ACTIONS[choice] for c in sides[i]]
        return ResolutionAction(conflict_id=conflict.conflict_id, strategy_used=ResolutionStrategy.MARL_AGENT,
                                winning_actions=kept, modified_value=kept[0].value if len(kept) == 1 else None,
                                confidence=probs[choice], validation_level=0), record

    def _resolve(self, conflict: ConflictEvent) -> ResolutionAction:
        if getattr(self, "explore_epsilon", 0.0) > 0 and self.marl_enabled and \
                not involves_test_xapp(a.xapp_id for a in conflict.involved_xapps):
            resolution, record = self._resolve_by_exploration(conflict)
            if resolution is not None:
                self.last_decision = record
                return resolution
        reason = self._marl_ineligible(conflict)
        if reason is None:
            t0 = time.perf_counter()
            try:
                resolution, record = self._resolve_by_mappo(conflict)
            except Exception as exc:  # falha do modelo nunca derruba a decisão
                resolution, record = None, DecisionRecord("H_RDL", f"erro no MAPPO: {exc}")
            elapsed = (time.perf_counter() - t0) * 1000.0
            if resolution is not None and elapsed <= self.time_budget_ms:
                record.latency_ms = elapsed
                self.last_decision = record
                return resolution
            reason = record.reason if resolution is None else f"orçamento estourado ({elapsed:.1f} ms)"
        self.last_decision = DecisionRecord("H_RDL", reason)
        return super().resolve(conflict)

    def _marl_ineligible(self, conflict: ConflictEvent) -> Optional[str]:
        if involves_test_xapp(a.xapp_id for a in conflict.involved_xapps):
            return "conflito com xApp de teste ou evento do cenário (Rogue, fault_injector): decide a RDL-N1"
        family_policy = self.families.get(self._family)
        if family_policy is not None and self.marl_enabled:
            if family_policy.split(list(conflict.involved_xapps)) is None:
                return f"mais de {family_policy.max_candidates} candidatas na família {self._family}"
            return None
        rule = getattr(self, "family_a", "modelo") in RULES
        if self.policy is None and not rule:
            return "sem checkpoint"
        if not self.marl_enabled:
            return "MARL desligado por política A1"
        if conflict.conflict_type.name != "DIRECT":
            return f"conflito {conflict.conflict_type.name} fora do escopo do MAPPO"
        if any(a.parameter != "PRB_QUOTA" for a in conflict.involved_xapps):
            return "parâmetro fora do escopo do MAPPO"
        v2 = rule or getattr(self.policy, "interface", None) in (MOTOR_V2, CELULA_V3, CELULA_V4)   # a ação em vigor é o no-op, sem posição
        if sum(1 for a in conflict.involved_xapps if not (v2 and self._in_force(a))) > SLOTS:
            return f"mais de {SLOTS} candidatas"
        return None

    def _observation(self, candidates: List[XAppAction]) -> np.ndarray:
        """Observação no formato do ambiente de treino, a partir do KPM e das candidatas."""
        critical = max(c.priority for c in candidates) >= 90
        agent = 0 if critical else 1
        obs = np.zeros(OBS_DIM, dtype=np.float32)
        obs[agent] = 1.0
        node = candidates[0].node_id
        report = self.kpm_by_node.get(node, self.latest_kpm)
        thp = getattr(report, "drb_thp_dl", None) if report is not None and report.node_id == node else None
        demand = min(1.0, float(thp) / self.base_throughput_mbps) if thp else 0.5
        committed = self.committed_action(node, "PRB_QUOTA")
        cap = float(committed.value) if committed is not None else 50.0
        base = 2
        obs[base + 0] = demand
        obs[base + 1] = 0.5
        obs[base + 2] = cap / 100.0
        obs[base + 3] = 0.5
        obs[base + 4] = 1.0
        for k, c in enumerate(candidates[:SLOTS]):
            j = base + 5 + k * SLOT_FEATURES
            obs[j:j + SLOT_FEATURES] = (1.0, min(float(c.value), 150.0) / 100.0, c.priority / 100.0,
                                        float(c.xapp_id.casefold().startswith("energy")))
        return obs

    def _resolve_by_family(self, conflict: ConflictEvent):
        """Família com política registrada: a política escolhe que candidatas manter (``HOLD_ACTIONS``)."""
        fp = self.families.get(self._family)
        candidates = fp.ordered(list(conflict.involved_xapps))
        obs = fp.observe(self, candidates)
        mask = np.zeros(fp.model.dims.actions, dtype=np.float32)
        mask[:len(HOLD_ACTIONS)] = 1.0
        if fp.mask is not None:
            mask = mask * fp.mask(self, candidates)
        probs = fp.model.probabilities(obs, mask)
        choice = int(np.argmax(probs))
        confidence = float(probs[choice])
        record = DecisionRecord("MAPPO", confidence=confidence, probabilities=[float(p) for p in probs],
                                family=self._family)
        record.policy_sha256, record.action = fp.sha256, choice
        sides = fp.split(candidates) or []
        kept = [c for i in HOLD_ACTIONS.get(choice, ()) if i < len(sides) for c in sides[i]]
        if not kept:
            record.source, record.reason = "H_RDL", f"família {self._family}: política segurou todas as ações"
            return None, record
        if confidence < self.min_confidence:
            record.source, record.reason = "H_RDL", f"confiança {confidence:.2f} < {self.min_confidence:.2f}"
            return None, record
        return ResolutionAction(
            conflict_id=conflict.conflict_id,
            strategy_used=ResolutionStrategy.MARL_AGENT,
            winning_actions=kept,
            modified_value=kept[0].value if len(kept) == 1 else None,
            confidence=confidence,
            validation_level=0,
        ), record

    def _resolve_by_mappo_v2(self, conflict: ConflictEvent):
        """Checkpoints ``MOTOR_V2``, ``CELULA_V3`` e ``CELULA_V4`` (docs/05 §7, §8 e §10) e a regra fixa: candidatas novas em ordem canônica e o
        no-op como decisão de manter o teto em vigor. A Fase 1 reconhece a ação já confirmada e não envia controle."""
        rule = RULES.get(getattr(self, "family_a", "modelo"))
        new = [c for c in conflict.involved_xapps if not self._in_force(c)]
        if not new:
            return None, DecisionRecord("H_RDL", "nenhuma candidata nova")
        new = [new[i] for i in canonical_order(new)]
        committed = self.committed_action(new[0].node_id, "PRB_QUOTA")
        mask = np.zeros(ACTION_DIM, dtype=np.float32)
        mask[:len(new)], mask[SLOTS] = 1.0, float(committed is not None)
        cap = None if committed is None else float(committed.value)
        if rule or self.policy.interface in (CELULA_V3, CELULA_V4):
            if not self.closed_loop_kpm:
                return None, DecisionRecord("H_RDL", "sem KPM por fatia da janela")
            gnb = gnb_of(new[0].node_id)
            if rule or self.policy.interface == CELULA_V4:
                s = slice_kpm(self.closed_loop_kpm, self.closed_loop_offered, gnb)
                hist = getattr(self, "cap_history", None)
                measured = hist.measured(gnb, s) if hist is not None and rule in (REGRA_MEDIDA, None) else None
            if rule:
                options = {k: cap if k == SLOTS else float(new[k].value) for k in range(ACTION_DIM) if mask[k] > 0}
                choice = rule_choice(options, {k: c.priority for k, c in enumerate(new)}, cap, s, measured=measured)
                return self._decided(conflict, new, committed, choice, DecisionRecord(rule, confidence=1.0))
            if self.policy.interface == CELULA_V4:
                obs = beam_observation(new, cap, self.closed_loop_kpm, self.closed_loop_offered, gnb, measured)
            else:
                obs = cell_observation(new, cap, self.closed_loop_kpm, self.closed_loop_offered, gnb)
        else:
            obs = motor_observation(new, cap)
        probs = self.policy.probabilities(obs, mask)
        choice = int(np.argmax(probs))
        record = DecisionRecord("MAPPO", confidence=float(probs[choice]), probabilities=[float(p) for p in probs])
        if record.confidence < self.min_confidence:
            record.source, record.reason = "H_RDL", f"confiança {record.confidence:.2f} < {self.min_confidence:.2f}"
            return None, record
        return self._decided(conflict, new, committed, choice, record)

    @staticmethod
    def _decided(conflict: ConflictEvent, new: List[XAppAction], committed: Any, choice: int, record: DecisionRecord):
        winner = committed if choice == SLOTS else new[choice]
        record.action = choice
        return ResolutionAction(conflict_id=conflict.conflict_id, strategy_used=ResolutionStrategy.MARL_AGENT,
                                winning_actions=[winner], modified_value=winner.value, confidence=record.confidence,
                                validation_level=0), record

    def _resolve_by_mappo(self, conflict: ConflictEvent):
        if self._family != A and self.families.get(self._family) is not None:
            return self._resolve_by_family(conflict)
        if getattr(self, "family_a", "modelo") in RULES or getattr(self.policy, "interface", None) in (MOTOR_V2, CELULA_V3, CELULA_V4):
            return self._resolve_by_mappo_v2(conflict)
        candidates = list(conflict.involved_xapps)
        obs = self._observation(candidates)
        mask = np.zeros(ACTION_DIM, dtype=np.float32)
        mask[:len(candidates)] = 1.0
        probs = self.policy.probabilities(obs, mask)
        choice = int(np.argmax(probs))
        confidence = float(probs[choice])
        record = DecisionRecord("MAPPO", confidence=confidence, probabilities=[float(p) for p in probs])
        if choice >= len(candidates):
            record.source, record.reason = "H_RDL", "MAPPO escolheu no-op"
            return None, record
        if confidence < self.min_confidence:
            record.source, record.reason = "H_RDL", f"confiança {confidence:.2f} < {self.min_confidence:.2f}"
            return None, record
        winner = candidates[choice]
        return ResolutionAction(
            conflict_id=conflict.conflict_id,
            strategy_used=ResolutionStrategy.MARL_AGENT,
            winning_actions=[winner],
            modified_value=winner.value,
            confidence=confidence,
            validation_level=0,
        ), record


def selected_checkpoint():
    """Checkpoint e sha256: de ``CARDL_SELECTION`` (seleção por critério, cardl/marl/select.py) ou de
    ``CARDL_CHECKPOINT``. Seleção sem modelo elegível: nenhum checkpoint (só RDL-N1)."""
    selection = os.getenv("CARDL_SELECTION")
    if selection:
        import json
        from pathlib import Path
        data = json.loads(Path(selection).read_text(encoding="utf-8"))
        chosen = data.get("selected")
        if not chosen:
            return None, None
        path = Path(chosen["checkpoint"])
        if not path.is_absolute():
            path = Path(selection).resolve().parents[2] / path
        return str(path), chosen["sha256"]
    return os.getenv("CARDL_CHECKPOINT") or None, os.getenv("CARDL_CHECKPOINT_SHA256") or None


def build_cardl_xapp():
    """RDLxApp da Fase 1 com o raciocínio RDL-N2 e a política A1 20002."""
    from src.rdl_xapp import RDLxApp

    app = RDLxApp()
    checkpoint, expected = selected_checkpoint()
    reasoning = CARDLReasoning(
        app.memory, config={}, inter_cell_rules=app.inter_cell_rules,
        checkpoint_path=checkpoint,
        expected_sha256=expected,
        min_confidence=float(os.getenv("CARDL_MIN_CONFIDENCE", "0.5")),
        time_budget_ms=float(os.getenv("CARDL_TIME_BUDGET_MS", "20")),
    )
    install_reasoning(app, reasoning)
    return app


def install_reasoning(app: Any, reasoning: CARDLReasoning) -> None:
    """Põe o raciocínio na xApp: grafo de conhecimento, ações em vigor, pesos da A1 20001 e liga/desliga da A1 20002."""
    reasoning.knowledge_graph = app.knowledge_graph
    reasoning.committed_lookup = app.perception.get_committed_action
    app.reasoning = reasoning
    # O tipo A1 20002 (CARDL_Model_Policy) é definido na Fase 1, fonte única dos esquemas
    previous = app._apply_a1_policy

    def apply(policy: Dict[str, Any]) -> None:
        previous(policy)
        reasoning.apply_model_policy(policy)

    app.a1_policies._listeners = [apply if cb == previous else cb for cb in app.a1_policies._listeners]
    apply(app.a1_policies.effective_policy())

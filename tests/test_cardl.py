"""Testes da RDL-N2 (Fase 2) sobre o núcleo da Fase 1."""
import hashlib
from pathlib import Path

import numpy as np
import pytest

from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, ResolutionStrategy, XAppAction
from src.infrastructure.sdl_repository import SdlRepository

from tests.sdl_real import novo_sdl, registrar

from cardl.engine import CARDLReasoning, build_cardl_xapp
from cardl.marl.baselines import BASELINES
from cardl.marl.calibration import EXPECTED_SHA256, load_curve
from cardl.marl.env import ACTION_DIM, MOTOR_V2, SLOTS, CalibratedSliceEnv, EnvConfig, canonical_order
from cardl.marl.mappo import MAPPO, MappoConfig


# --- calibração ----------------------------------------------------------------------

def test_curve_is_the_measured_nori_curve():
    curve = load_curve()
    assert curve.sha256 == EXPECTED_SHA256
    assert curve.points[0] == (10.0, pytest.approx(37.458 / 151.488))
    assert curve.ratio(30.0) == pytest.approx(113.986 / 151.488)
    assert 39.0 < curve.saturation_cap_pct() < 41.0     # achado 41: satura perto de 40 %
    assert curve.ratio(70.0) == 1.0
    assert curve.ratio(0.0) == 0.0


# --- ambiente ------------------------------------------------------------------------

def test_safety_guard_of_phase1_masks_rogue_proposals():
    env = CalibratedSliceEnv(EnvConfig(rogue_probability=1.0), seed=1)
    env.reset(seed=1)
    for agent in range(2):
        rogue = [k for k, p in enumerate(env.proposals[agent]) if p.xapp_id == "rogue"]
        assert rogue and env.action_mask(agent)[rogue[0]] == 0.0
        assert env.action_mask(agent)[SLOTS] == 1.0   # no-op sempre admissível


def test_needed_cap_meets_demand():
    env = CalibratedSliceEnv(seed=2)
    for demand in (0.1, 0.5, 0.9):
        cap = env.needed_cap(demand)
        assert env.curve.ratio(cap) >= demand - 1e-6
        assert env.curve.ratio(cap - 1.0) < demand


def test_episode_and_baselines_run():
    env = CalibratedSliceEnv(EnvConfig(steps_per_episode=8), seed=3)
    for name, policy in BASELINES.items():
        env.reset(seed=3)
        done, steps = False, 0
        while not done:
            _, reward, cost, done, info = env.step(policy(env))
            assert cost in (0.0, 1.0) and 0.0 <= info.energy_ratio <= 1.0
            steps += 1
        assert steps == 8, name


# --- motor RDL-N2 --------------------------------------------------------------------

def _conflict(values=((70, 90, "ranslicer"), (30, 65, "energysaver"))):
    actions = [XAppAction(xapp_id=x, node_id="gnb_0", parameter="PRB_QUOTA", value=float(v), priority=p)
               for v, p, x in values]
    return ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, actions)


@pytest.fixture(scope="module")
def checkpoint(tmp_path_factory):
    path = tmp_path_factory.mktemp("ckpt") / "actor_critic.pt"
    MAPPO(MappoConfig(), seed=0).save(str(path), {"seed": 0})
    return str(path), hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_without_checkpoint_behaves_like_phase1():
    from src.core.reasoning import Reasoning
    conflict = _conflict()
    expected = Reasoning(novo_sdl()).resolve(conflict)
    engine = CARDLReasoning(novo_sdl())
    got = engine.resolve(conflict)
    assert [a.action_id for a in got.winning_actions] == [a.action_id for a in expected.winning_actions]
    assert engine.last_decision.source == "H_RDL" and engine.last_decision.reason == "sem checkpoint"


def test_checkpoint_sha256_is_enforced(checkpoint):
    path, _ = checkpoint
    with pytest.raises(ValueError):
        CARDLReasoning(novo_sdl(), checkpoint_path=path, expected_sha256="0" * 64)


def test_mappo_decides_prb_conflicts_with_confidence_floor_and_fallback(checkpoint):
    path, digest = checkpoint
    engine = CARDLReasoning(novo_sdl(), checkpoint_path=path, expected_sha256=digest, min_confidence=0.0,
                            time_budget_ms=10_000)   # este teste não é sobre tempo (ver test_time_budget_forces_fallback)
    resolution = engine.resolve(_conflict())
    if engine.last_decision.source == "MAPPO":
        assert resolution.strategy_used == ResolutionStrategy.MARL_AGENT
        assert resolution.winning_actions[0] in _conflict().involved_xapps or resolution.winning_actions
    else:
        assert engine.last_decision.reason == "MAPPO escolheu no-op"

    strict = CARDLReasoning(novo_sdl(), checkpoint_path=path, expected_sha256=digest, min_confidence=1.01)
    strict.resolve(_conflict())
    assert strict.last_decision.source == "H_RDL"


def test_out_of_scope_conflicts_go_to_phase1(checkpoint):
    path, digest = checkpoint
    engine = CARDLReasoning(novo_sdl(), checkpoint_path=path, expected_sha256=digest, min_confidence=0.0)
    power = ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, [
        XAppAction(xapp_id="xslice", node_id="gnb_0", parameter="TX_POWER", value=40.0, priority=90),
        XAppAction(xapp_id="energy_saving", node_id="gnb_0", parameter="TX_POWER", value=10.0, priority=65)])
    engine.resolve(power)
    assert engine.last_decision.source == "H_RDL" and "fora do escopo" in engine.last_decision.reason


def test_time_budget_forces_fallback(checkpoint):
    path, digest = checkpoint
    engine = CARDLReasoning(novo_sdl(), checkpoint_path=path, expected_sha256=digest,
                            min_confidence=0.0, time_budget_ms=0.0)
    engine.resolve(_conflict())
    assert engine.last_decision.source == "H_RDL"


def test_cardl_xapp_registers_model_policy_and_keeps_phase1_policies(checkpoint, monkeypatch):
    path, digest = checkpoint
    monkeypatch.setenv("CARDL_CHECKPOINT", path)
    monkeypatch.setenv("CARDL_CHECKPOINT_SHA256", digest)
    app = build_cardl_xapp()
    try:
        assert isinstance(app.reasoning, CARDLReasoning) and app.reasoning.policy is not None
        assert app.a1_policies.put_policy("20002", "m", {"marl_enabled": False, "min_confidence": 0.8})[0]
        assert app.reasoning.marl_enabled is False and app.reasoning.min_confidence == 0.8
        assert app.a1_policies.put_policy("20001", "g", {"energy_weight": 0.4})[0]
        assert app.reasoning.w_energy == 0.4      # política da Fase 1 continua aplicada
        assert app.reasoning.knowledge_graph is app.knowledge_graph
        app.reasoning.resolve(_conflict())
        assert set(app.reasoning.last_decision.context) >= {"neighbor_count", "recent_conflicts"}
    finally:
        app.stop()


# --- seleção do modelo e gate de reserva (docs/05 §4) -----------------------------------

def test_model_selection_rule_excludes_unsafe_seed():
    from cardl.marl.select import select
    repo = Path(__file__).resolve().parents[1]
    result = select(repo / "experiments" / "training", [101, 103, 999])
    by_seed = {c["seed"]: c for c in result["candidates"]}
    assert by_seed[999]["eligible"] is False and by_seed[999]["reason"] == "checkpoint ausente"
    assert by_seed[103]["eligible"] is False                       # semente que não converge
    assert by_seed[103]["validation"]["critical_sla_violation_rate"] > result["cost_limit"]
    assert result["selected"]["seed"] == 101 and len(result["selected"]["sha256"]) == 64
    none = select(repo / "experiments" / "training", [103])
    assert none["selected"] is None                                # sem elegível: só RDL-N1


def test_engine_uses_selection_file(tmp_path, monkeypatch):
    import json
    from cardl.engine import selected_checkpoint
    sel = tmp_path / "experiments" / "training" / "selection.json"
    sel.parent.mkdir(parents=True)
    sel.write_text(json.dumps({"selected": None}), encoding="utf-8")
    monkeypatch.setenv("CARDL_SELECTION", str(sel))
    assert selected_checkpoint() == (None, None)
    sel.write_text(json.dumps({"selected": {"checkpoint": "experiments/training/mappo_seed101/actor_critic.pt",
                                            "sha256": "ab" * 32}}), encoding="utf-8")
    path, sha = selected_checkpoint()
    assert Path(path).parts[-2:] == ("mappo_seed101", "actor_critic.pt")
    assert sha == "ab" * 32
    monkeypatch.delenv("CARDL_SELECTION")
    monkeypatch.setenv("CARDL_CHECKPOINT", "x.pt")
    assert selected_checkpoint() == ("x.pt", None)


def test_reserve_gate_latency_within_budget(checkpoint):
    """Gate de reserva: com o orçamento padrão (20 ms), as decisões cabem nele ou recaem na RDL-N1; nunca falta decisão."""
    path, digest = checkpoint
    engine = CARDLReasoning(novo_sdl(), checkpoint_path=path, expected_sha256=digest, min_confidence=0.0)
    sources = []
    for _ in range(50):
        resolution = engine.resolve(_conflict())
        assert resolution is not None and resolution.winning_actions          # sempre há decisão
        rec = engine.last_decision
        sources.append(rec.source)
        if rec.source == "MAPPO":
            assert rec.latency_ms is not None and rec.latency_ms <= engine.time_budget_ms
    assert set(sources) <= {"MAPPO", "H_RDL"}


# --- checkpoints MOTOR_V2: manter o teto, ordem das candidatas e mesma observação no treino e no uso (docs/05 §7) ---

class FixedPolicy:
    """Prefere sempre a mesma ação, se a máscara deixar; guarda a última observação e a máscara."""
    interface = MOTOR_V2

    def __init__(self, action):
        self.action = action

    def probabilities(self, obs, mask):
        self.obs, self.mask = obs, mask.copy()
        p = np.zeros(ACTION_DIM, dtype=np.float32)
        p[self.action if mask[self.action] > 0 else int(np.argmax(mask))] = 1.0
        return p


def _prb(xapp, value, priority):
    return XAppAction(xapp_id=xapp, node_id="gnb_0", parameter="PRB_QUOTA", value=float(value), priority=priority)


def test_v2_keeps_the_cap_in_force_without_a_new_control():
    """Com a RDLxApp real: a RDL-N2 decide manter o teto e nenhum controle sai."""
    from src.rdl_xapp import RDLxApp
    from cardl.engine import install_reasoning
    app = RDLxApp(serve_http=False)
    engine = CARDLReasoning(app.memory, inter_cell_rules=app.inter_cell_rules, time_budget_ms=10_000)
    engine.policy = FixedPolicy(SLOTS)
    install_reasoning(app, engine)
    sent = []                                                     # sem RMR no teste: só o envio é substituído
    app.dispatcher.dispatch_control = lambda d, decision_latency_ms=None: sent.append(d.selected_actions[0]) or "req"
    first = [_prb("ranslicer", 40, 90), _prb("energysaver", 20, 65)]
    app.process_actions(first)
    assert engine.policy.mask[SLOTS] == 0 and sent == [first[0]]  # nada em vigor: tem de escolher uma proposta
    app.perception.commit_actions([first[0]])
    app.refinement.last_control_time.clear()                      # fora da histerese: o que se testa é a decisão
    app.process_actions([_prb("energysaver", 20, 65), _prb("isac_radar", 60, 85)])
    assert engine.last_decision.source == "MAPPO" and engine.last_decision.action == SLOTS
    assert sent == [first[0]]
    assert list(engine.policy.mask) == [1, 1, 0, 1]               # a ação em vigor não ocupa posição: é o no-op


def test_v2_decision_does_not_depend_on_the_order_of_arrival():
    from itertools import permutations
    engine = CARDLReasoning(novo_sdl(), time_budget_ms=10_000)
    agent = MAPPO(MappoConfig(), seed=4)
    agent.interface, engine.policy, engine.min_confidence = MOTOR_V2, agent, 0.0
    actions = [_prb("ranslicer", 31, 75), _prb("isac_radar", 40, 85), _prb("embb_throughput", 80, 60)]
    winners = {engine.resolve(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, list(p))).winning_actions[0].xapp_id
               for p in permutations(actions)}
    assert len(winners) == 1 and engine.last_decision.source == "MAPPO"


def test_training_and_engine_build_the_same_observation():
    """O que o ambiente mostra ao ator é o que o motor monta para as mesmas propostas e o mesmo teto."""
    env = CalibratedSliceEnv(EnvConfig(motor=True), seed=5)
    env.reset(seed=5)
    assert env.action_mask(0)[SLOTS] == 0                         # sem teto confirmado, não há o que manter
    sizes = set()
    for _ in range(60):
        env.step([0, 0])
        for agent in range(2):
            props = env.proposals[agent]
            sizes.add(len(props))
            order = canonical_order(props)
            engine = CARDLReasoning.__new__(CARDLReasoning)
            engine.policy, engine.min_confidence = FixedPolicy(0), 0.5
            cap = _prb("outra", env.caps[agent], 50)
            engine.committed_lookup = lambda node, target, cap=cap: cap
            engine._resolve_by_mappo_v2(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, [
                _prb(p.xapp_id, p.value, p.priority) for p in props]))
            env.proposals[agent] = [props[i] for i in order]
            assert np.array_equal(engine.policy.obs, env.observe(agent))
            # o no-op só existe onde há conflito; sem disputa, a Fase 1 aplica a proposta sem chamar o raciocínio
            assert env.action_mask(agent)[SLOTS] == env.contested(agent)
            assert env.contested(agent) or env.action_mask(agent).sum() == 1
            assert all(p.value <= 100 for p in props)             # o Safety Guard barra o Rogue antes do raciocínio
    assert sizes == {1, 2, 3}


def test_old_checkpoints_keep_the_old_interface(checkpoint, tmp_path):
    assert MAPPO.load(checkpoint[0]).interface is None
    agent = MAPPO(MappoConfig(), seed=0)
    agent.interface = MOTOR_V2
    agent.save(str(tmp_path / "v2.pt"), {"seed": 0})
    assert MAPPO.load(str(tmp_path / "v2.pt")).interface == MOTOR_V2

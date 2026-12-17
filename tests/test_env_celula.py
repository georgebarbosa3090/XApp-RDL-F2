"""Família A com um teto por célula e KPM por fatia (``CELULA_V3``, docs/05 §8)."""
from types import SimpleNamespace

import numpy as np
import pytest

from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction

from cardl.engine import CARDLReasoning
from cardl.families import A, FamilyRegistry
from cardl.marl.env import ACTION_DIM, MOTOR_V2, N_AGENTS, SLOTS, Proposal, canonical_order
from cardl.marl.env_celula import (CELULA_V3, OBS_DIM_V3, CapHistory, CellCapEnv, CellConfig, MeasuredRule, cell_observation,
                                   kpm_rule, oracle, slice_kpm)
from cardl.marl.mappo import MAPPO, MappoConfig, dims_of
from cardl.marl.train import evaluate, greedy_policy


def _prb(xapp, value, priority):
    return XAppAction(xapp_id=xapp, node_id="gnb_0", parameter="PRB_QUOTA", value=float(value), priority=priority)


def _nori_s8(env):
    """A célula do S8 no NORI v3.00: um UE de 300 Mb/s por fatia, 3,7 Mb/s por ponto de PRB, 40 % por UE."""
    env.reset(seed=1)
    env.regime[0].update(eff=3.69, other=True, limit=[40.0, 40.0], util=0.85, offered=[300.0, 300.0],
                         demand=[300.0, 300.0], full=3.5, free=2.0)
    return env


@pytest.mark.parametrize("cap, embb, urllc", [(35, 130.6, 147.5), (70, 147.5, 110.9), (79, 147.5, 77.2), (80, 147.5, 74.4)])
def test_ran_model_matches_the_measured_nori_throughput(cap, embb, urllc):
    """Vazões medidas no RIC real (pré-registro 14 da Fase 1), a menos de 2 %."""
    thp = _nori_s8(CellCapEnv()).throughput(0, float(cap))
    assert thp == pytest.approx((embb, urllc), rel=0.02)


def test_what_one_slice_gains_the_other_loses():
    env = _nori_s8(CellCapEnv())
    assert env.satisfaction(0, 79.0)[0] < env.satisfaction(0, 40.0)[0]      # URLLC
    assert env.score(0, 40.0) > env.score(0, 79.0)
    env.regime[0]["demand"][1], env.regime[0]["other"] = 0.0, False         # só eMBB: reservar PRB é desperdício
    env.regime[0]["limit"][0] = 100.0
    assert env.score(0, 79.0) > env.score(0, 40.0)


def test_observation_shows_slack_and_saturation():
    """Com 79 % a eMBB tem folga e a URLLC enche a cota: é o que o modelo anterior não via."""
    env = _nori_s8(CellCapEnv())
    env.caps[0] = 79.0
    env._measure()
    obs = env.motor_obs(0, [Proposal("isac_radar", 40.0, 85, False)])
    assert obs.shape == (OBS_DIM_V3,)
    assert obs[4] == pytest.approx(0.43, abs=0.02) and obs[8] == pytest.approx(0.85, abs=0.02)   # como no RIC real
    assert list(obs[12:16]) == pytest.approx([1.0, 0.40, 0.85, -0.39])


@pytest.mark.parametrize("seed", [3, 4, 5])
def test_training_and_engine_build_the_same_observation(seed):
    env = CellCapEnv(seed=seed)
    env.reset(seed=seed)
    seen = {}
    policy = SimpleNamespace(interface=CELULA_V3, probabilities=lambda o, m: seen.update(obs=o, mask=m) or np.eye(ACTION_DIM)[0])
    checked = 0
    for _ in range(CellConfig().steps_per_episode - 1):
        for a in range(N_AGENTS):
            props = [env.proposals[a][i] for i in canonical_order(env.proposals[a])]
            if not props:
                continue
            eng = CARDLReasoning.__new__(CARDLReasoning)
            eng.policy, eng.min_confidence, eng.families, eng._family = policy, 0.5, FamilyRegistry(), A
            cap = env.caps[a]
            vigor = None if cap is None else SimpleNamespace(value=cap, action_id="em-vigor")
            eng.committed_lookup = lambda node, alvo, vigor=vigor: vigor
            eng.observe_kpm(env.kpm, env.offered)
            actions = [XAppAction(xapp_id=p.xapp_id, node_id=f"gnb_{a}", parameter="PRB_QUOTA", value=p.value,
                                  priority=p.priority) for p in reversed(props)]
            eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, actions))
            assert np.array_equal(seen["obs"], env.motor_obs(a, props))
            assert seen["mask"][SLOTS] == float(cap is not None)
            checked += 1
        env.step(oracle(env))
    assert checked > 5


def test_engine_falls_back_to_rdl_n1_without_the_slice_kpm():
    from tests.sdl_real import novo_sdl
    eng = CARDLReasoning(novo_sdl(), time_budget_ms=10_000)
    eng.policy = MAPPO(MappoConfig(), dims=dims_of(CELULA_V3))
    eng.policy.interface = CELULA_V3
    conflict = ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, [_prb("a", 40, 85), _prb("b", 80, 60)])
    assert eng.resolve(conflict).winning_actions and eng.last_decision.source == "H_RDL"
    assert eng.last_decision.reason == "sem KPM por fatia da janela"
    kpm = {"cells": [{"gnb": 0, "cell_id": 1, "prb_util": 0.5}],
           "ues": [{"ue": 1, "cell_id": 1, "connected": True, "sst": 1, "thp_mbps": 10.0, "delay_ms": 2.0}]}
    eng.observe_kpm(kpm, {})                                            # UE sem oferta conhecida: nada é suposto
    assert eng.resolve(conflict).winning_actions and "sem oferta" in eng.last_decision.reason
    eng.observe_kpm(kpm, {1: 50.0})
    eng.min_confidence = 0.0
    assert eng.resolve(conflict).winning_actions and eng.last_decision.source == "MAPPO"


def test_checkpoint_of_another_interface_is_refused(tmp_path):
    agent = MAPPO(MappoConfig(), seed=0, dims=dims_of(CELULA_V3))
    agent.interface = CELULA_V3
    agent.save(str(tmp_path / "v3.pt"), {"seed": 0})
    assert MAPPO.load(str(tmp_path / "v3.pt")).interface == CELULA_V3
    agent.interface = MOTOR_V2                                          # dimensões da v3 com a interface da v2
    agent.save(str(tmp_path / "trocado.pt"), {"seed": 0})
    with pytest.raises(ValueError):
        MAPPO.load(str(tmp_path / "trocado.pt"))


def test_rejected_xapps_hear_about_it_and_episodes_are_reproducible():
    env = CellCapEnv()
    env.reset(seed=7)
    heard = 0
    for _ in range(30):
        env.step(oracle(env))
    heard = sum(len(app.results) for r in env.regime for app in r["xapps"])
    assert heard > 0
    cfg, seeds = CellConfig(), list(range(8001, 8006))
    assert evaluate(oracle, seeds, cfg) == evaluate(oracle, seeds, cfg)
    agent = MAPPO(MappoConfig(), seed=1, dims=dims_of(CELULA_V3))
    agent.interface = CELULA_V3
    assert evaluate(greedy_policy(agent), seeds, cfg)["episode_reward_mean"] > 0


def test_the_kpm_rule_only_sees_what_the_model_sees():
    """A regra de referência usa o KPM e as opções, nunca o regime escondido: com ele adulterado, decide igual."""
    env = CellCapEnv()
    env.reset(seed=11)
    for _ in range(10):
        env.step(oracle(env))
    before = kpm_rule(env)
    for r in env.regime:
        r["eff"], r["demand"], r["limit"] = 99.0, [1.0, 1.0], [1.0, 1.0]
    assert kpm_rule(env) == before


def test_cell_without_kpm_raises():
    with pytest.raises(RuntimeError):
        cell_observation([], None, {"cells": [], "ues": []}, {}, 0)


def test_the_rule_in_the_engine_is_the_rule_of_the_environment():
    """Mesma escolha, nos mesmos estados, com as ações chegando em outra ordem; sem checkpoint e sem modelo."""
    assert sum(_check_rule_episode(seed) for seed in range(1, 9)) > 20


def _check_rule_episode(seed):
    env = CellCapEnv(seed=seed)
    env.reset(seed=seed)
    checked = 0
    for _ in range(CellConfig().steps_per_episode - 1):
        expected = kpm_rule(env)
        for a in range(N_AGENTS):
            props = env.proposals[a]
            if not env.contested(a):                                    # sem disputa, o raciocínio não é chamado
                continue
            eng = CARDLReasoning.__new__(CARDLReasoning)
            eng.policy, eng.min_confidence, eng.families, eng._family = None, 0.5, FamilyRegistry(), A
            eng.use_family_a("regra")
            cap = env.caps[a]
            vigor = None if cap is None else SimpleNamespace(value=cap, action_id="em-vigor")
            eng.committed_lookup = lambda node, alvo, vigor=vigor: vigor
            eng.observe_kpm(env.kpm, env.offered)
            actions = [XAppAction(xapp_id=p.xapp_id, node_id=f"gnb_{a}", parameter="PRB_QUOTA", value=p.value,
                                  priority=p.priority) for p in reversed(props)]
            res, rec = eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, actions))
            assert rec.source == "REGRA_KPM"
            assert res.winning_actions[0].value == env.options(a)[expected[a]]
            checked += 1
        env.step(expected)
    return checked


def test_the_rule_obeys_the_same_scope_and_fallbacks_as_the_model():
    from tests.sdl_real import novo_sdl
    eng = CARDLReasoning(novo_sdl(), time_budget_ms=10_000)
    conflict = ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, [_prb("a", 40, 85), _prb("b", 80, 90)])
    assert eng.resolve(conflict).winning_actions and eng.last_decision.reason == "sem checkpoint"
    eng.use_family_a("regra")
    assert eng.resolve(conflict).winning_actions and eng.last_decision.reason == "sem KPM por fatia da janela"
    kpm = {"cells": [{"gnb": 0, "cell_id": 1, "prb_util": 0.52}],
           "ues": [{"ue": 1, "cell_id": 1, "connected": True, "sst": 1, "thp_mbps": 147.5, "delay_ms": 2.0},
                   {"ue": 2, "cell_id": 1, "connected": True, "sst": 2, "thp_mbps": 77.2, "delay_ms": 2.0}]}
    eng.observe_kpm(kpm, {1: 300.0, 2: 300.0})
    eng.committed_lookup = lambda node, alvo: SimpleNamespace(value=79.0, action_id="em-vigor")      # o S8 do NORI
    res = eng.resolve(conflict)
    assert eng.last_decision.source == "REGRA_KPM" and res.winning_actions[0].value == 40
    eng.apply_model_policy({"marl_enabled": False})                     # a A1 20002 desliga a regra também
    eng.resolve(conflict)
    assert eng.last_decision.source == "H_RDL" and "A1" in eng.last_decision.reason
    with pytest.raises(ValueError):
        eng.use_family_a("outra")


# S8D no RIC real, semente 17902 (pré-registro 15 da Fase 1): teto -> (uso de PRB, vazão da eMBB, vazão da URLLC)
S8D = {35.0: (0.39, 71.0, 44.0), 80.0: (0.63, 133.2, 34.8), 90.0: (0.62, 134.4, 18.3)}


def _s8d_kpm(t, cap, quota=None):
    util, embb, urllc = S8D[cap]
    return {"t": t, "cells": [{"gnb": 0, "cell_id": 1, "prb_util": util, "prb_quota": cap if quota is None else quota}],
            "ues": [{"ue": 1, "cell_id": 1, "connected": True, "sst": 1, "thp_mbps": embb, "delay_ms": 4.0},
                    {"ue": 2, "cell_id": 1, "connected": True, "sst": 2, "thp_mbps": urllc, "delay_ms": 4.0}]}


def _engine(decider):
    eng = CARDLReasoning.__new__(CARDLReasoning)
    eng.policy, eng.min_confidence, eng.families, eng._family, eng.closed_loop_offered = None, 0.5, FamilyRegistry(), A, {}
    eng.use_family_a(decider)
    return eng


def _in_force(eng, cap):
    vigor = None if cap is None else SimpleNamespace(value=cap, action_id="em-vigor")
    eng.committed_lookup = lambda node, alvo: vigor


@pytest.mark.parametrize("decider, expected", [
    ("regra", 90.0),            # o defeito: 18 Mb/s com 10 % dos PRBs parece folga pela eficiência média da célula
    ("regra_medida", 40.0),     # com 65 % dos PRBs a URLLC já tinha recebido 44 Mb/s
])
def test_measured_caps_fix_the_s8d_decision(decider, expected):
    eng = _engine(decider)
    for t, cap in ((3.0, 35.0), (5.0, 80.0), (6.0, 90.0)):
        _in_force(eng, cap)
        eng.observe_kpm(_s8d_kpm(t, cap), {1: 240.0, 2: 60.0})
    res, rec = eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, [_prb("isac_radar", 40, 85)]))
    assert res.winning_actions[0].value == expected
    assert rec.source == {"regra": "REGRA_KPM", "regra_medida": "REGRA_MEDIDA"}[decider]


def test_only_windows_measured_with_the_cap_in_force_are_kept():
    eng, offered = _engine("regra_medida"), {1: 240.0, 2: 60.0}
    _in_force(eng, None)
    eng.observe_kpm(_s8d_kpm(1.0, 35.0), offered)                       # nenhum teto confirmado
    _in_force(eng, 80.0)
    eng.observe_kpm(_s8d_kpm(2.0, 35.0), offered)                       # a janela ainda foi medida com 35 %
    assert eng.cap_history.measured(0, slice_kpm(_s8d_kpm(2.0, 35.0), offered, 0)) == {}
    eng.observe_kpm(_s8d_kpm(3.0, 80.0), {2: 60.0})                     # UE sem oferta conhecida: não derruba a janela
    eng.observe_kpm(_s8d_kpm(4.0, 80.0), offered)
    assert eng.cap_history.measured(0, slice_kpm(_s8d_kpm(4.0, 80.0), offered, 0)) == {80.0: (133.2, 34.8)}


def test_measurements_expire_with_load_time_and_a_new_simulation():
    h, s = CapHistory(max_age_s=30.0), slice_kpm(_s8d_kpm(0.0, 35.0), {1: 240.0, 2: 60.0}, 0)
    outra = slice_kpm(_s8d_kpm(0.0, 35.0), {1: 120.0, 2: 60.0}, 0)
    h.record(0, 3.0, 35.0, s)
    assert set(h.measured(0, s)) == {35.0} and h.measured(0, outra) == {} and h.measured(1, s) == {}
    h.record(0, 33.0, 80.0, s)
    assert set(h.measured(0, s)) == {35.0, 80.0}
    h.record(0, 34.0, 80.0, s)
    assert set(h.measured(0, s)) == {80.0}
    h.record(0, 2.0, 90.0, s)                                           # o relógio voltou
    assert set(h.measured(0, s)) == {90.0}


def test_the_measured_rule_in_the_engine_is_the_one_of_the_environment():
    checked = 0
    for seed in range(1, 9):
        env, rule, eng = CellCapEnv(seed=seed), MeasuredRule(), _engine("regra_medida")
        env.reset(seed=seed)
        for _ in range(CellConfig().steps_per_episode - 1):
            expected = rule(env)
            eng.committed_lookup = lambda node, alvo, caps=tuple(env.caps): (
                None if caps[int(node[-1])] is None else SimpleNamespace(value=caps[int(node[-1])], action_id="em-vigor"))
            eng.observe_kpm(env.kpm, env.offered)
            for a in range(N_AGENTS):
                if env.contested(a):
                    actions = [XAppAction(xapp_id=p.xapp_id, node_id=f"gnb_{a}", parameter="PRB_QUOTA", value=p.value,
                                          priority=p.priority) for p in reversed(env.proposals[a])]
                    res, _ = eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, actions))
                    assert res.winning_actions[0].value == env.options(a)[expected[a]]
                    checked += 1
            env.step(expected)
    assert checked > 20

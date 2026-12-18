"""Família A com feixes e com as vazões já medidas (``CELULA_V4``, docs/05 §10)."""
from types import SimpleNamespace

import numpy as np
import pytest

from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction

from cardl.engine import CARDLReasoning
from cardl.families import A, FamilyRegistry
from cardl.marl.env import ACTION_DIM, N_AGENTS, SLOTS, Proposal, canonical_order
from cardl.marl.env_celula import CellCapEnv, CellConfig, MeasuredRule, kpm_rule, oracle, slice_kpm
from cardl.marl.env_feixes import CELL_FEATURES_V4, CELULA_V4, OBS_DIM_V4, SLOT_FEATURES_V4, BeamCellEnv, BeamConfig
from cardl.marl.mappo import MAPPO, MappoConfig, dims_of
from cardl.marl.train import env_config, evaluate, greedy_policy, references

EFF = 3.65          # Mb/s por ponto de PRB de um UE com a célula inteira no NORI v3.00 (resposta_feixes.R_MBPS / 100)

# Ajuste por disposição (experiments/closed_loop/resposta_feixes_s8.json): fator de feixe f e teto de cada fatia (%)
# e as médias medidas nos tetos com mais de 50 janelas: teto -> (eMBB, outra fatia, uso de PRB)
NORI = {
    "S8D": {"beam": [0.60, 0.53], "limit": [38.0, 13.0], "offered": [240.0, 60.0],
            "medido": {40.0: (87.0, 46.9, 0.409), 90.0: (136.4, 19.4, 0.592)}},
    "S8E": {"beam": [0.55, 0.52], "limit": [50.0, 17.0], "offered": [300.0, 90.0],
            "medido": {40.0: (79.5, 62.0, 0.430), 90.0: (188.1, 19.1, 0.658)}},
}


def _nori(name):
    env, n = BeamCellEnv(), NORI[name]
    env.reset(seed=1)
    env.regime[0].update(eff=EFF, other=True, limit=list(n["limit"]), beam=list(n["beam"]), util=0.85,
                         offered=list(n["offered"]), demand=list(n["offered"]), full=3.5, free=2.0)
    return env


@pytest.mark.parametrize("name, cap", [(n, c) for n in NORI for c in NORI[n]["medido"]])
def test_beams_match_the_measured_nori_throughput(name, cap):
    """Vazão de cada fatia a menos de 5 % da média medida; uso de PRB a menos de 20 % (o pior é o S8D com 90 %)."""
    env = _nori(name)
    embb, outra, util = NORI[name]["medido"][cap]
    thp = env.throughput(0, cap)
    assert thp == pytest.approx((embb, outra), rel=0.05)
    assert env.prb_util(0, thp) == pytest.approx(util, rel=0.2)


def test_the_cell_average_misleads_the_kpm_rule_with_beams():
    """O defeito do S8D: medida a célula com 40 %, a eficiência média promete à outra fatia com 10 % mais do que ela
    recebe; só a medida com 90 % corrige."""
    env = _nori("S8D")
    env.caps[0] = 40.0
    env._measure()
    s = slice_kpm(env.kpm, env.offered, 0)
    eff_media = (s["embb"][0] + s["outra"][0]) / (100.0 * s["util"])
    assert 10.0 * eff_media > 1.5 * env.throughput(0, 90.0)[1]


def test_one_beam_is_the_celula_v3_model():
    """Com f = 1 (todos no mesmo feixe, S8 do NORI), a resposta é a da v3."""
    v3, v4 = CellCapEnv(), BeamCellEnv()
    for env in (v3, v4):
        env.reset(seed=1)
        env.regime[0].update(eff=3.69, other=True, limit=[40.0, 40.0], util=0.85, offered=[300.0, 300.0],
                             demand=[300.0, 300.0], full=3.5, free=2.0)
    v4.regime[0]["beam"] = [1.0, 1.0]
    for cap in (None, 35.0, 40.0, 70.0, 79.0, 90.0):
        assert v4.throughput(0, cap) == pytest.approx(v3.throughput(0, cap))
        assert v4.prb_util(0, v4.throughput(0, cap)) == pytest.approx(v3.regime[0]["util"] * sum(v3.throughput(0, cap)) / 369.0)


def test_observation_carries_the_measured_estimates():
    env = _nori("S8D")
    for t, cap in enumerate((35.0, 80.0, 90.0), start=1):
        env.t, env.caps[0] = t, cap
        env._measure()
    props = [Proposal("isac_radar", 40.0, 85, False), Proposal("ranslicer_greenran", 80.0, 70, False),
             Proposal("embb_throughput", 95.0, 60, False)]
    obs = env.motor_obs(0, props)
    assert obs.shape == (OBS_DIM_V4,) and obs[CELL_FEATURES_V4 - 1] == pytest.approx(0.75)
    slot = lambda k: obs[CELL_FEATURES_V4 + k * SLOT_FEATURES_V4:CELL_FEATURES_V4 + (k + 1) * SLOT_FEATURES_V4]  # noqa: E731
    assert slot(0)[-1] == 0.5 and slot(1)[-1] == 1.0 and slot(2)[-1] == 0.0   # entre medidas, medido, fora
    assert slot(1)[-2] == pytest.approx(env.throughput(0, 80.0)[1] / 60.0, rel=1e-4)
    assert slot(0)[-2] > slot(1)[-2]                    # mais cota para a outra fatia com 40 %
    assert slot(0)[1] == pytest.approx(0.40)            # o que a v3 já via vem antes, igual


def _engine_v4(policy):
    eng = CARDLReasoning.__new__(CARDLReasoning)
    eng.policy, eng.min_confidence, eng.families, eng._family, eng.closed_loop_offered = policy, 0.5, FamilyRegistry(), A, {}
    eng.use_family_a("modelo")
    return eng


def test_training_and_engine_build_the_same_observation():
    """O motor guarda as medidas a cada janela (``observe_kpm``) e monta a mesma observação do treino."""
    checked = with_history = 0
    for seed in range(3, 11):
        c, h = _same_observation_episode(seed)
        checked, with_history = checked + c, with_history + h
    assert checked > 40 and with_history > 5


def _same_observation_episode(seed):
    env = BeamCellEnv(seed=seed)
    env.reset(seed=seed)
    seen = {}
    policy = SimpleNamespace(interface=CELULA_V4, probabilities=lambda o, m: seen.update(obs=o, mask=m) or np.eye(ACTION_DIM)[0])
    eng, checked, with_history = _engine_v4(policy), 0, 0
    assert eng.cap_history is not None
    for _ in range(CellConfig().steps_per_episode - 1):
        eng.committed_lookup = lambda node, alvo, caps=tuple(env.caps): (
            None if caps[int(node[-1])] is None else SimpleNamespace(value=caps[int(node[-1])], action_id="em-vigor"))
        eng.observe_kpm(env.kpm, env.offered)
        for a in range(N_AGENTS):
            props = [env.proposals[a][i] for i in canonical_order(env.proposals[a])]
            if not props:
                continue
            actions = [XAppAction(xapp_id=p.xapp_id, node_id=f"gnb_{a}", parameter="PRB_QUOTA", value=p.value,
                                  priority=p.priority) for p in reversed(props)]
            eng._resolve_by_mappo(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, actions))
            assert np.array_equal(seen["obs"], env.motor_obs(a, props))
            checked += 1
            with_history += int(seen["obs"][CELL_FEATURES_V4 - 1] > 0.25)       # dois tetos ou mais já medidos
        env.step(oracle(env) if env.t % 3 else [0] * N_AGENTS)     # troca o teto de vez em quando, para medir outros
    return checked, with_history


def test_checkpoint_v4_loads_with_its_history(tmp_path):
    agent = MAPPO(MappoConfig(), seed=0, dims=dims_of(CELULA_V4))
    agent.interface = CELULA_V4
    agent.save(str(tmp_path / "v4.pt"), {"seed": 0})
    assert MAPPO.load(str(tmp_path / "v4.pt")).dims.obs == OBS_DIM_V4
    eng = CARDLReasoning.__new__(CARDLReasoning)
    eng.load_policy(str(tmp_path / "v4.pt"), None)
    assert eng.cap_history is not None
    assert isinstance(env_config(CELULA_V4), BeamConfig) and "REGRA_MEDIDA" in references(CELULA_V4)


def test_episodes_are_reproducible_and_the_kpm_rule_sees_only_the_kpm():
    cfg, seeds = BeamConfig(), list(range(7201, 7206))
    assert evaluate(oracle, seeds, cfg) == evaluate(oracle, seeds, cfg)
    agent = MAPPO(MappoConfig(), seed=1, dims=dims_of(CELULA_V4))
    agent.interface = CELULA_V4
    assert evaluate(greedy_policy(agent), seeds, cfg)["episode_reward_mean"] > 0
    env = BeamCellEnv()
    env.reset(seed=11)
    for _ in range(10):
        env.step(oracle(env))
    before = kpm_rule(env)
    for r in env.regime:
        r["beam"], r["eff"] = [0.1, 0.1], 99.0
    assert kpm_rule(env) == before


def test_the_measured_rule_beats_the_cell_average_only_with_beams():
    """Sem feixes as duas regras empatam; com feixes, a regra com medidas viola menos o SLA crítico (o que o S8D mostrou
    no RIC real, pré-registro 16 da Fase 1)."""
    seeds = list(range(7201, 7261))
    one, beams = BeamConfig(beams_probability=0.0), BeamConfig(beams_probability=1.0)
    assert evaluate(MeasuredRule(), seeds, one)["episode_reward_mean"] == pytest.approx(
        evaluate(kpm_rule, seeds, one)["episode_reward_mean"], abs=0.1)
    assert (evaluate(MeasuredRule(), seeds, beams)["critical_sla_violation_rate"]
            < evaluate(kpm_rule, seeds, beams)["critical_sla_violation_rate"])


def test_selection_against_the_rule_in_use(tmp_path):
    """Rodada 2 (docs/05 §10): elegível só com violação não maior que a da regra em uso na mesma validação."""
    from cardl.marl.select import select
    for seed in (1, 2):
        agent = MAPPO(MappoConfig(), seed=seed, dims=dims_of(CELULA_V4))
        agent.interface = CELULA_V4
        (tmp_path / f"mappo_seed{seed}").mkdir()
        agent.save(str(tmp_path / f"mappo_seed{seed}" / "actor_critic.pt"), {"seed": seed})
    seeds = [7201, 7202, 7203]
    plain = select(tmp_path, [1, 2], seeds)
    against = select(tmp_path, [1, 2], seeds, reference="REGRA_MEDIDA")
    ref = against["reference"]["validation"]["critical_sla_violation_rate"]
    assert ref == evaluate(MeasuredRule(), seeds, BeamConfig())["critical_sla_violation_rate"]
    assert "reference" not in plain and "REGRA_MEDIDA" in against["rule"]
    for p, c in zip(plain["candidates"], against["candidates"]):
        v = c["validation"]["critical_sla_violation_rate"]
        assert c["eligible"] == (p["eligible"] and v <= ref)


def test_round_two_also_compares_the_violation_in_the_training_environment():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("comparar_feixes", Path(__file__).parents[1] / "experiments/closed_loop/comparar_feixes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    m = lambda viol: {"critical_sla_violation_rate": viol}  # noqa: E731
    d = {"B3": {"ic95": [0.1, 0.2]}, "REGRA_MEDIDA": {"ic95": [0.1, 0.2]}}
    r = {"treino": {"metricas": {"MODELO": m(0.03), "REGRA_MEDIDA": m(0.02)}, "diferenca_do_modelo": d},
         "so_feixes": {"metricas": {"MODELO": m(0.03), "REGRA_MEDIDA": m(0.04)}, "diferenca_do_modelo": d}}
    assert all(mod.criterio(r, 1).values())
    assert mod.criterio(r, 2)["treino_violacao_nao_maior"] is False
    assert not set(mod.RODADAS[1]["teste"]) & set(mod.RODADAS[2]["teste"])


def test_canonical_order_changes_only_the_order_of_the_candidates():
    """Rodada 2: as mesmas candidatas e os mesmos episódios, na ordem em que o motor as apresenta."""
    a, b = BeamConfig().make(5), BeamConfig(canonical_proposals=True).make(5)
    a.reset(seed=5), b.reset(seed=5)
    for _ in range(20):
        for c in range(N_AGENTS):
            assert b.proposals[c] == [a.proposals[c][i] for i in canonical_order(a.proposals[c])]
        a.step(oracle(a)), b.step(oracle(b))
    seeds = [7201, 7202]
    assert evaluate(oracle, seeds, BeamConfig()) == evaluate(oracle, seeds, BeamConfig(canonical_proposals=True))

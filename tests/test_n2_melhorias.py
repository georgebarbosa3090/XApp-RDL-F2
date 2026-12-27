"""Bandido contextual, IPPO e temperatura da confiança (docs/05 §10), no ambiente CELULA_V3 e com o modelo selecionado."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from cardl.marl.bandit import LinUCB
from cardl.marl.env import N_AGENTS
from cardl.marl.env_celula import CELULA_V3, CellConfig
from cardl.marl.mappo import MAPPO, MappoConfig, dims_of
from cardl.marl.train import bandit_policy, collect_episode, train_bandit_seed, train_seed

F2 = Path(__file__).resolve().parents[1]
SELECAO = json.loads((F2 / "experiments/training_celula/selection.json").read_text(encoding="utf-8"))["selected"]


def _modelo():
    return MAPPO.load(str(F2 / SELECAO["checkpoint"]))


def _script(nome):
    spec = importlib.util.spec_from_file_location(nome, F2 / "experiments/closed_loop" / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ippo_critic_sees_only_the_agent_observation():
    dims = dims_of(CELULA_V3)
    agent = MAPPO(MappoConfig(per_agent=True, ippo=True, minibatch=64), seed=1, dims=dims)
    assert agent.critic.net[0].in_features == dims.obs and agent.critic.net[-1].out_features == 2
    central = MAPPO(MappoConfig(per_agent=True), seed=1, dims=dims)
    assert central.critic.net[0].in_features == dims.global_ and central.critic.net[-1].out_features == 2 * dims.agents
    env = CellConfig().make(5)
    env_ep = collect_episode(env, agent, 5)
    assert env_ep["next_obs"].shape == env_ep["obs"].shape
    stats = agent.update(env_ep)
    assert np.isfinite(stats["critic_loss"])
    with pytest.raises(ValueError):
        MAPPO(MappoConfig(ippo=True), dims=dims)                  # IPPO sem sinais por agente


def test_ippo_checkpoint_round_trip(tmp_path):
    train_seed(1, 32, tmp_path, CellConfig(), MappoConfig(per_agent=True, ippo=True, gamma=0.9), 32)
    back = MAPPO.load(str(tmp_path / "mappo_seed1" / "actor_critic.pt"))
    assert back.cfg.ippo and back.critic.net[0].in_features == back.dims.obs


def test_temperature_keeps_the_choice_and_only_moves_the_confidence():
    m = _modelo()
    env = CellConfig().make(11)
    env.reset(seed=11)
    obs, mask = env.observe(0), env.action_mask(0)
    p1 = m.probabilities(obs, mask)
    m.temperature = 3.0
    p3 = m.probabilities(obs, mask)
    m.temperature = 1.0
    assert int(np.argmax(p1)) == int(np.argmax(p3)) and p3.max() <= p1.max() + 1e-9
    assert np.isclose(p3.sum(), 1.0) and np.all(p3[mask < 0.5] < 1e-6)


def test_engine_reads_the_temperature(monkeypatch):
    from cardl.engine import CARDLReasoning
    from src.infrastructure.sdl_repository import SdlRepository
    monkeypatch.setenv("CARDL_TEMPERATURE", "2.5")
    eng = CARDLReasoning(SdlRepository(namespace="cardl-teste-temperatura"), config={})
    eng.load_policy(str(F2 / SELECAO["checkpoint"]), SELECAO["sha256"])
    assert eng.policy.temperature == 2.5


def test_linucb_trains_saves_and_decides_the_same(tmp_path):
    m = train_bandit_seed(1, 32, tmp_path, CellConfig(), 32)
    f = tmp_path / "linucb_seed1" / "linucb.npz"
    assert m["checkpoint"]["sha256"] and f.is_file()
    a, b = LinUCB.load(str(f)), LinUCB.load(str(f))
    assert a.n.sum() > 0 and a.interface == CELULA_V3
    env1, env2 = CellConfig().make(21), CellConfig().make(21)
    env1.reset(seed=21); env2.reset(seed=21)
    for _ in range(10):
        x, y = bandit_policy(a)(env1), bandit_policy(b)(env2)
        assert x == y and len(x) == N_AGENTS
        assert all(env1.action_mask(k)[x[k]] > 0 for k in range(N_AGENTS))
        env1.step(x); env2.step(y)


def test_calibration_measures_on_the_selected_model():
    cal = _script("calibrar_confianca")
    dados = cal.amostras(_modelo(), [11201, 11202])
    assert dados
    e1, tab = cal.ece(dados, 1.0)
    assert 0.0 <= e1 <= 1.0 and sum(t["n"] for t in tab) == len(dados)
    lim = cal.no_limiar(dados, 1.0)
    assert 0.0 <= lim["para_rdl_n1"] <= 1.0
    assert cal.nll(dados, 1.0) >= 0.0

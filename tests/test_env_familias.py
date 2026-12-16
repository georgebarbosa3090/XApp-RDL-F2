"""Ambiente empírico, treino e motor das famílias B, D, E e M da RDL-N2 (docs/07 §8)."""
import json

import numpy as np

from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction
from tests.sdl_real import novo_sdl

from cardl.families import E, HOLD_BOTH, HOLD_FIRST, HOLD_SECOND, KEEP_BOTH, M
from cardl.hierarchy import HierarchicalReasoning
from cardl.marl import env_familias as ef
from cardl.marl.mappo import MAPPO, MappoConfig

CELLS = [{"gnb": 0, "cell_id": 1, "tx_power_dbm": 7.0, "sleeping": False, "prb_quota": 100.0, "prb_util": 0.9,
          "n_ues": 10, "thp_mbps": 40.0, "delay_ms": 10.0},
         {"gnb": 1, "cell_id": 2, "tx_power_dbm": 7.0, "sleeping": False, "prb_quota": 100.0, "prb_util": 0.2,
          "n_ues": 2, "thp_mbps": 8.0, "delay_ms": 4.0}]
UES = [{"ue": u, "cell_id": 1 if u < 10 else 2, "connected": True, "thp_mbps": 4.0 if u < 10 else 4.0, "sinr_db": 5.0,
        "rsrp_dbm": {"1": -100.0, "2": -104.0}} for u in range(12)]
OFFERED = {u: 5.0 for u in range(12)}


def _prop(i, xapp, gnb, param, value, prio=70, ue=-1):
    return {"id": f"{xapp}-g{gnb}-{param}-1.000-{i}", "xapp_id": xapp, "gnb": gnb, "parameter": param, "value": value,
            "priority": prio, "ue": ue}


def test_context_observation_and_masks():
    es, cco = _prop(1, "energysaver_greenran", 0, "TX_POWER", 4.0), _prop(2, "cco", 0, "TX_POWER", 10.0, 75)
    ctx = ef.build_context(E, True, [es, cco], CELLS, UES, OFFERED, recurrence=3, winners=[cco["id"]])
    assert [c[0] for c in ctx.cands] == ["TX_POWER", "TX_POWER"]
    assert ctx.cands[0][1] == 3.0 and ctx.cands[1][1] == -3.0     # ordem canônica: cco antes de energysaver
    assert ctx.n1_choice == HOLD_SECOND                           # a RDL-N1 manteve a primeira (cco)
    assert ef.observation(ctx).shape == (ef.OBS_DIM,)
    assert list(ef.action_mask(True)) == [0, 1, 1, 0] and list(ef.action_mask(False)) == [1, 1, 1, 0]
    ho, a3 = _prop(3, "traffic_steering", 0, "HANDOVER", 1, 80, ue=2), _prop(4, "mro", 0, "A3_OFFSET", 4.0, 60)
    cm = ef.build_context(M, False, [ho, a3], CELLS, UES, OFFERED)
    assert cm.ue[0] == -4.0 and cm.dst[0] == 0.2                  # gap de RSRP destino − origem e carga do destino


def test_ad_mark_enters_the_observation_from_proposal_and_from_action():
    ho = dict(_prop(3, "traffic_steering", 0, "HANDOVER", 1, 80, ue=2), ad={"degradation": "Throughput"})
    a3 = _prop(4, "mro", 0, "A3_OFFSET", 4.0, 60)
    ctx = ef.build_context(M, False, [ho, a3], CELLS, UES, OFFERED)
    assert ctx.cands[1][4] == (1.0, 1.0, 0.0) and ctx.cands[0][4] == (0.0, 0.0, 0.0)   # A3 antes de HANDOVER
    i = ef.OBS_FEATURES.index("c1_ad_marcado")
    assert list(ef.observation(ctx)[i:i + 3]) == [1.0, 1.0, 0.0]
    act = XAppAction(xapp_id="traffic_steering", node_id="gnb_0", parameter="HANDOVER", value=1.0, priority=80,
                     context_features={"ad": {"degradation": "RSRP RSRQ"}})
    assert ef.ad_flags(ef.candidates_from_actions([act])[0]["ad"]) == (1.0, 0.0, 1.0)


def test_qp_prediction_enters_the_observation_from_proposal_and_from_action():
    """Alternativa 2 do relatório "TS, AD e QP" da Fase 1: a previsão do QP que o TS usou vai à observação."""
    qp = {"fonte": "ue+conformal", "srv_mbps": 2.0, "dst_mbps": 4.0, "dst_low_mbps": 1.0, "oferta_mbps": 5.0}
    assert ef.qp_flags(qp) == (1.0, 0.4, -0.2, 0.6)
    assert ef.qp_flags(dict(qp, dst_low_mbps=None)) == (1.0, 0.4, 0.4, 0.0)
    assert ef.qp_flags(None) == (0.0, 0.0, 0.0, 0.0)
    ho = dict(_prop(3, "traffic_steering", 0, "HANDOVER", 1, 80, ue=2), qp=qp)
    a3 = _prop(4, "mro", 0, "A3_OFFSET", 4.0, 60)
    ctx = ef.build_context(M, False, [ho, a3], CELLS, UES, OFFERED)
    obs = ef.observation(ctx)
    i = ef.OBS_FEATURES.index("qp_presente")
    assert obs.shape == (ef.OBS_DIM,) and ef.OBS_DIM_SEM_LADOS == ef.OBS_DIM_SEM_QP + 4
    assert np.allclose(obs[i:i + 4], [1.0, 0.4, -0.2, 0.6])
    act = XAppAction(xapp_id="traffic_steering", node_id="gnb_0", parameter="HANDOVER", value=1.0, priority=80,
                     context_features={"qp": qp})
    assert ef.candidates_from_actions([act])[0]["qp"] == qp


def test_policy_trained_without_qp_keeps_old_observation():
    class R:
        closed_loop_kpm = {"cells": CELLS, "ues": UES}
        closed_loop_offered = OFFERED
        _route_info = {}
    acts = [XAppAction(xapp_id="traffic_steering", node_id="gnb_0", parameter="HANDOVER", value=1.0, priority=80,
                       ue_id=2), XAppAction(xapp_id="mro", node_id="gnb_0", parameter="A3_OFFSET", value=4.0, priority=60)]
    assert ef.make_observe(M, ef.OBS_DIM_SEM_QP)(R(), acts).shape == (ef.OBS_DIM_SEM_QP,)
    assert ef.make_observe(M)(R(), acts).shape == (ef.OBS_DIM,)


def _transitions():
    """Uma redução e um aumento de potência aplicados sozinhos, com o KPM 1 s depois."""
    out = []
    for value, thp_after in ((4.0, 38.0), (10.0, 48.0)):
        p = _prop(1, "x", 0, "TX_POWER", value)
        later = [dict(CELLS[0], tx_power_dbm=value, thp_mbps=thp_after), CELLS[1]]
        out.append({"run_id": "r1", "ue_offered_mbps": {str(k): v for k, v in OFFERED.items()}, "cells": CELLS,
                    "ues": UES, "proposals": [p], "actions": [p["id"]], "cells_1s": later, "resolutions": []})
    return out


def test_fit_effects_signs_and_env_reward_tradeoff():
    model = ef.fit_effects(_transitions())
    down, up = model.effects["TX_POWER|-1"][0], model.effects["TX_POWER|1"][0]
    assert down[0] < 0 < up[0]                                    # satisfação: cai ao reduzir, sobe ao aumentar
    assert down[3] > 0 > up[3]                                    # energia: economia ao reduzir, gasto ao aumentar
    es, cco = _prop(1, "energysaver_greenran", 0, "TX_POWER", 4.0), _prop(2, "cco", 0, "TX_POWER", 10.0, 75)
    ctx = ef.build_context(E, True, [es, cco], CELLS, UES, OFFERED)
    env = ef.FamilyEnv(E, [ctx], model, seed=1)
    env.reset(seed=1)
    r_keep_cco, _, i1 = env.outcome(HOLD_SECOND)                  # mantém a primeira (cco, +3 dB)
    r_keep_es, _, i2 = env.outcome(HOLD_FIRST)                    # mantém a segunda (energysaver, −3 dB)
    assert i1.applied == (True, False) and i2.applied == (False, True)
    assert i2.energy > 0 > i1.energy
    _, _, masked = env.outcome(KEEP_BOTH)                         # mascarada no direto: vale a decisão da RDL-N1
    assert masked.action != KEEP_BOTH and env.outcome(HOLD_BOTH)[2].action != HOLD_BOTH


def test_family_policy_decides_direct_power_conflict_from_kpm(tmp_path):
    from cardl.marl.train_familias import DIMS
    sel_dir = tmp_path / "experiments" / "training" / "familias"
    (sel_dir / E / "mappo_seed1").mkdir(parents=True)
    ckpt = sel_dir / E / "mappo_seed1" / "actor_critic.pt"
    agent = MAPPO(MappoConfig(), seed=1, dims=DIMS)
    with __import__("torch").no_grad():                           # política fixa: sempre segurar a primeira
        last = agent.actor.net[-1]
        last.weight.zero_(); last.bias.copy_(__import__("torch").tensor([0.0, 9.0, 0.0, 0.0]))
    agent.save(str(ckpt), {"family": E})
    sha = __import__("hashlib").sha256(ckpt.read_bytes()).hexdigest()
    (sel_dir / "selection.json").write_text(json.dumps({"dims": DIMS.as_dict(), "families": {
        E: {"selected": {"seed": 1, "checkpoint": str(ckpt), "sha256": sha}}, M: {"selected": None}}}), encoding="utf-8")
    engine = HierarchicalReasoning(novo_sdl())
    info = engine.load_family_policies(str(sel_dir / "selection.json"))
    assert info["families"][E]["sha256"] == sha and info["families"][M] is None
    es = XAppAction(xapp_id="energysaver_greenran", node_id="gnb_0", parameter="TX_POWER", value=4.0, priority=70)
    cco = XAppAction(xapp_id="cco", node_id="gnb_0", parameter="TX_POWER", value=10.0, priority=75)
    conflict = ConflictEvent(ConflictType.DIRECT, ConflictSeverity.MEDIUM, [es, cco])
    engine.complexity_threshold = 0.5                             # sobe à RDL-N2 (alta complexidade)
    engine.resolve(conflict)
    assert engine.trace_last()["source"] == "H_RDL" and "sem KPM" in engine.trace_last()["fallback_reason"]
    engine.observe_kpm({"cells": CELLS, "ues": UES}, {str(k): v for k, v in OFFERED.items()})
    res = engine.resolve(conflict)
    trace = engine.trace_last()
    assert trace["source"] == "MAPPO" and trace["family"] == E and trace["family_policy_sha256"] == sha
    assert [a.xapp_id for a in res.winning_actions] == ["energysaver_greenran"]   # segurou a primeira (cco)


def test_exploration_samples_admissible_actions_with_propensity():
    es = XAppAction(xapp_id="energysaver_greenran", node_id="gnb_0", parameter="TX_POWER", value=4.0, priority=70)
    cco = XAppAction(xapp_id="cco", node_id="gnb_0", parameter="TX_POWER", value=10.0, priority=75)
    conflict = ConflictEvent(ConflictType.DIRECT, ConflictSeverity.MEDIUM, [es, cco])
    engine = HierarchicalReasoning(novo_sdl())
    engine.complexity_threshold = 0.5
    engine.enable_exploration(1.0, seed=3)                        # ε = 1: uniforme entre as admissíveis
    seen = set()
    for _ in range(30):
        res = engine.resolve(conflict)
        t = engine.trace_last()
        assert t["source"].startswith("EXPLORACAO") and t["propensity"] == 0.5
        assert len(res.winning_actions) == 1                      # direto: nunca as duas
        seen.add(res.winning_actions[0].xapp_id)
    assert seen == {"cco", "energysaver_greenran"}
    engine.enable_exploration(1e-9, seed=3)                       # ε ≈ 0: sempre a decisão da RDL-N1
    res = engine.resolve(conflict)
    assert engine.trace_last()["source"] == "EXPLORACAO_N1" and engine.trace_last()["propensity"] > 0.99


def _margin_and_handover(node="gnb_0"):
    a3 = XAppAction(xapp_id="mro", node_id=node, parameter="A3_OFFSET", value=4.0, priority=60)
    ho = XAppAction(xapp_id="load_balancer", node_id=node, parameter="HANDOVER", value=1.0, priority=70, ue_id=2)
    return a3, ho


def _explorer(in_force, epsilon=0.5, seed=3):
    engine = HierarchicalReasoning(novo_sdl())
    engine.complexity_threshold = 0.5
    engine.committed_lookup = lambda node, target: in_force.get((node, target))
    engine.enable_exploration(epsilon, seed=seed)
    return engine


def test_exploration_does_not_spend_draws_on_the_side_in_force():
    """Margem A3 já aplicada contra um handover novo: só se sorteia entre passar e segurar o handover, 50% cada."""
    a3, ho = _margin_and_handover()
    conflict = ConflictEvent(ConflictType.INDIRECT, ConflictSeverity.MEDIUM, [ho, a3])
    engine = _explorer({("gnb_0", "A3_OFFSET"): a3})
    actions = []
    for _ in range(200):
        res = engine.resolve(conflict)
        t = engine.trace_last()
        assert t["propensity"] == 0.5 and t["action_probabilities"] == [0.5, 0.0, 0.5, 0.0]   # A3 é o primeiro lado
        assert t["n1_action"] == KEEP_BOTH and t["side_in_force"] == 0
        assert ("handover" in str([a.parameter for a in res.winning_actions]).lower()) == (t["family_action"] == KEEP_BOTH)
        actions.append(t["family_action"])
    assert 70 < actions.count(HOLD_SECOND) < 130
    engine = _explorer({("gnb_0", "HANDOVER#ue2"): ho})           # o contrário: handover feito, margem nova
    engine.resolve(conflict)
    assert engine.trace_last()["action_probabilities"] == [0.5, 0.5, 0.0, 0.0]
    engine = _explorer({("gnb_0", "A3_OFFSET"): a3}, epsilon=1e-9)
    assert engine.resolve(conflict) and engine.trace_last()["source"] == "EXPLORACAO_N1"


def test_exploration_keeps_three_actions_when_both_sides_are_new():
    a3, ho = _margin_and_handover()
    other = XAppAction(xapp_id="mro", node_id="gnb_0", parameter="A3_OFFSET", value=2.0, priority=60)
    conflict = ConflictEvent(ConflictType.INDIRECT, ConflictSeverity.MEDIUM, [ho, a3])
    engine = _explorer({("gnb_0", "A3_OFFSET"): other})           # em vigor está outra margem, não a candidata
    engine.resolve(conflict)
    t = engine.trace_last()
    assert np.allclose(t["action_probabilities"], [2 / 3, 1 / 6, 1 / 6, 0]) and t["side_in_force"] is None
    engine = _explorer({("gnb_0", "A3_OFFSET"): a3, ("gnb_0", "HANDOVER#ue2"): ho})           # nada novo
    engine.resolve(conflict)
    assert engine.trace_last()["source"] == "H_RDL"


def test_exploration_in_direct_conflict_still_picks_one_of_the_two():
    es = XAppAction(xapp_id="energysaver_greenran", node_id="gnb_0", parameter="TX_POWER", value=4.0, priority=70)
    cco = XAppAction(xapp_id="cco", node_id="gnb_0", parameter="TX_POWER", value=10.0, priority=75)
    engine = _explorer({("gnb_0", "TX_POWER"): cco})              # segurar a potência em vigor aplica a outra
    engine.resolve(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.MEDIUM, [es, cco]))
    assert sorted(engine.trace_last()["action_probabilities"]) == [0.0, 0.0, 0.25, 0.75]


def test_n1_choice_of_a_tied_draw_comes_from_the_record():
    """Com 50% cada, a maior probabilidade não diz mais o que a RDL-N1 faria: vale ``n1_action``."""
    a3, ho = _prop(4, "mro", 0, "A3_OFFSET", 4.0, 60), _prop(3, "load_balancer", 0, "HANDOVER", 1, 70, ue=2)
    draw = {"propensity": 0.5, "action_probabilities": [0.5, 0.0, 0.5, 0.0], "source": "EXPLORACAO",
            "family_action": HOLD_SECOND, "winners": [a3["id"]]}
    ctx = ef.build_context(M, False, [ho, a3], CELLS, UES, OFFERED, resolution=dict(draw, n1_action=KEEP_BOTH))
    assert ctx.n1_choice == KEEP_BOTH and ctx.explored == 2
    assert ef.n1_choice_from(dict(draw, n1_action=None), [["a"], ["b"]], False) == ef.N1_DESCONHECIDA
    assert ef.n1_choice_from(draw, [["a"], ["b"]], False) == ef.N1_DESCONHECIDA          # registro antigo: empate


def test_train_familias_end_to_end(tmp_path):
    from cardl.marl import train_familias as tf
    rng = np.random.default_rng(0)
    trans = []
    for k in range(30):                                           # 30 conflitos diretos de potência em 3 execuções
        es, cco = _prop(2 * k, "energysaver_greenran", 0, "TX_POWER", 4.0), _prop(2 * k + 1, "cco", 0, "TX_POWER", 10.0, 75)
        trans.append({"run_id": f"r{k % 3}", "ue_offered_mbps": {str(u): 5.0 for u in range(12)}, "cells": CELLS,
                      "ues": UES, "proposals": [es, cco], "actions": [cco["id"]],
                      "cells_1s": [dict(CELLS[0], tx_power_dbm=10.0, thp_mbps=40.0 + rng.normal()), CELLS[1]],
                      "resolutions": [{"conflict_type": "DIRECT", "family": E, "involved": [es["id"], cco["id"]],
                                       "winners": [cco["id"]], "route_reason": "grafo: 2 conflito(s) no alvo em 5 s"}]})
    dados = tmp_path / "dados"
    dados.mkdir()
    (dados / "transicoes.jsonl").write_text("\n".join(json.dumps(t) for t in trans) + "\n", encoding="utf-8")
    (dados / "handovers.jsonl").write_text("", encoding="utf-8")
    out = tmp_path / "familias"
    assert tf.main(["--dados", str(dados), "--seeds", "1", "--episodes", "8", "--families", "E", "B",
                    "--out", str(out)]) == 0
    sel = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    assert sel["families"]["B"]["selected"] is None and "menos de" in sel["families"]["B"]["reason"]
    e = sel["families"]["E"]
    assert e["contexts"] == 30 and e["train"] + e["valid"] == 30 and len(e["candidates"]) == 1
    assert (out / "E" / "mappo_seed1" / "training_manifest.json").exists()


def test_exploration_with_two_sides_of_several_candidates():
    """S4: a CCO com duas potências contra vários handovers do TS (INTER_CELL, família D) tem dois lados; a
    exploração sorteia entre manter os dois lados e segurar um deles inteiro, e registra os lados."""
    from cardl.families import D, candidate_sides
    cco = [XAppAction(xapp_id="cco", node_id=f"gnb_{g}", parameter="TX_POWER", value=10.0, priority=75)
           for g in (0, 1)]
    ts = [XAppAction(xapp_id="traffic_steering", node_id="gnb_0", parameter="HANDOVER", value=1.0, priority=80,
                     ue_id=u) for u in (3, 7, 9)]
    assert [len(s) for s in candidate_sides(ef.order_actions(cco + ts))] == [2, 3]
    conflict = ConflictEvent(ConflictType.INTER_CELL, ConflictSeverity.MEDIUM, cco + ts)
    engine = HierarchicalReasoning(novo_sdl())
    engine.complexity_threshold = 0.5
    engine.enable_exploration(1.0, seed=5)                        # ε = 1: uniforme entre as três admissíveis
    kept_sets = set()
    for _ in range(40):
        res = engine.resolve(conflict)
        t = engine.trace_last()
        assert t["family"] == D and t["source"].startswith("EXPLORACAO")
        assert abs(t["propensity"] - 1 / 3) < 1e-9 and [len(s) for s in t["explore_sides"]] == [2, 3]
        kept_sets.add(frozenset(a.xapp_id for a in res.winning_actions))
    assert kept_sets == {frozenset({"cco", "traffic_steering"}), frozenset({"cco"}), frozenset({"traffic_steering"})}


def test_candidate_sides_needs_exactly_two_groups():
    from cardl.families import candidate_sides
    a = XAppAction(xapp_id="cco", node_id="gnb_0", parameter="TX_POWER", value=10.0, priority=75)
    b = XAppAction(xapp_id="energysaver_greenran", node_id="gnb_0", parameter="TX_POWER", value=4.0, priority=70)
    c = XAppAction(xapp_id="traffic_steering", node_id="gnb_0", parameter="HANDOVER", value=1.0, priority=80)
    assert [len(s) for s in candidate_sides([a, b])] == [1, 1]
    assert candidate_sides([a, b, c]) is None                     # três grupos: fica com a RDL-N1

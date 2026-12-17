"""Extração e ambiente das famílias com registros reais da coleta N12X (S2, S4 e S5; docs/07 §10.1).

``tests/dados/*.jsonl.gz`` são linhas copiadas da saída de ``extrair_transicoes.py`` sobre as execuções
``aq_ex_*_N12X_completo_seed1682x``, sem alteração."""
import gzip
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from cardl.families import C, D, E, HOLD_FIRST, HOLD_SECOND, KEEP_BOTH, M
from cardl.marl import env_familias as ef
from cardl.marl.env_handover_prb import fit_response, propensity_weight, weighted_median

ROOT = Path(__file__).resolve().parents[1]


def _ler(nome):
    with gzip.open(ROOT / "tests" / "dados" / nome, "rt", encoding="utf-8") as f:
        return [json.loads(x) for x in f]


@pytest.fixture(scope="module")
def transicoes():
    return _ler("transicoes_n12x.jsonl.gz")


@pytest.fixture(scope="module")
def contextos(transicoes):
    return ef.contexts_from_transitions(transicoes)


def test_parametro_com_digito_no_id():
    spec = importlib.util.spec_from_file_location("ex", ROOT / "experiments" / "closed_loop" / "extrair_transicoes.py")
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    assert ex.param_of("mro-g1-A3_OFFSET-24.800-5") == "A3_OFFSET"
    assert ex.param_of("traffic_steering-g1-HANDOVER-25.600-16") == "HANDOVER"


def test_sorteio_nao_vira_decisao_da_rdl_n1(transicoes, contextos):
    """Sorteio fora da RDL-N1: a referência é a ação mais provável do registro, não a que foi aplicada."""
    assert {f for f in (C, D, E, M) if any(c.explored == 2 for c in contextos[f])} == {C, D, E, M}
    sorteios = [r for t in transicoes for r in t["resolutions"] if r.get("source") == "EXPLORACAO"]
    assert sorteios
    for r in sorteios:
        lados = [[i] for i in sorted(r["involved"])]
        n1 = ef.n1_choice_from(r, lados, r["conflict_type"] == "DIRECT")
        assert n1 == int(np.argmax(r["action_probabilities"])) != r["family_action"]
    assert ef.n1_choice_from({"source": "MAPPO", "winners": ["a"]}, [["a"], ["b"]], False) == ef.N1_DESCONHECIDA


def test_conflito_com_varias_candidatas_tem_dois_lados(contextos):
    varios = [c for c in contextos[D] if sum(len(s) for s in c.sides) > 2]
    assert (2, 4) in {tuple(len(s) for s in c.sides) for c in varios}
    for c in varios:
        assert {m[1] for m in c.sides[0]} == {"TX_POWER"} and {m[1] for m in c.sides[1]} == {"HANDOVER"}
        assert ef.observation(c).shape == (ef.OBS_DIM,)
    # a RDL-N1 manteve só parte dos handovers: a decisão dela não é uma das ações da política
    assert any(c.n1_choice == ef.N1_DESCONHECIDA for c in varios)


def test_acao_ja_em_vigor_nao_tem_efeito(transicoes, contextos):
    modelo = ef.fit_effects(transicoes, _ler("handovers_n12x.jsonl.gz"))
    c = next(c for c in contextos[E] if c.sides[0][0][-1] and not c.sides[1][0][-1])
    env = ef.FamilyEnv(E, [c], modelo, seed=1)
    env.reset(seed=1)
    recompensa, custo, info = env.outcome(HOLD_SECOND)            # fica a que já valia: nada muda na rede
    assert (recompensa, custo, info.energy) == (0.0, 0.0, 0.0)
    assert env.outcome(HOLD_FIRST)[0] != 0.0


def test_peso_inverso_da_probabilidade_no_ajuste():
    handovers = _ler("handovers_n12x.jsonl.gz")
    assert any(h["propensity"] for h in handovers)
    com, sem = fit_response(handovers), fit_response([dict(h, propensity=None) for h in handovers])
    assert com.n_handovers == sem.n_handovers and com.loss_a != sem.loss_a
    assert propensity_weight(None) == 1.0 and propensity_weight(1 / 6) == pytest.approx(6.0)
    assert propensity_weight(0.01) == 10.0
    assert weighted_median([(1.0, 1.0), (2.0, 1.0), (3.0, 1.0)]) == 2.0
    assert weighted_median([(1.0, 1.0), (2.0, 1.0), (3.0, 5.0)]) == 3.0


def test_motor_decide_conflito_de_dois_lados_pelo_mappo():
    from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction
    from cardl.families import FamilyPolicy
    from cardl.hierarchy import HierarchicalReasoning
    from cardl.marl.mappo import MAPPO, MappoConfig
    from cardl.marl.train_familias import DIMS
    from tests.sdl_real import novo_sdl
    alvo = next(t for t in _ler("transicoes_n12x.jsonl.gz") for r in t["resolutions"] if len(r["involved"]) == 6)
    r = next(r for r in alvo["resolutions"] if len(r["involved"]) == 6)
    props = {p["id"]: p for t in _ler("transicoes_n12x.jsonl.gz") if t["run_id"] == alvo["run_id"] for p in t["proposals"]}
    acoes = [XAppAction(xapp_id=p["xapp_id"], node_id=f"gnb_{p['gnb']}", parameter=p["parameter"], value=float(p["value"]),
                        priority=p["priority"], ue_id=p["ue"] if p["ue"] >= 0 else None)
             for p in (props[i] for i in r["involved"])]
    motor = HierarchicalReasoning(novo_sdl())
    motor.complexity_threshold = 0.5
    motor.min_confidence = 0.0
    modelo = MAPPO(MappoConfig(), seed=1, dims=DIMS)              # sem treino: aqui só interessa o caminho da decisão
    motor.families.register(FamilyPolicy(D, modelo, "sem-checkpoint", ef.make_observe(D), order=ef.order_actions,
                                         mask=ef.mask_actions, sides=True))
    motor.observe_kpm({"cells": alvo["cells"], "ues": alvo["ues"]}, alvo["ue_offered_mbps"])
    conflito = ConflictEvent(ConflictType[r["conflict_type"]], ConflictSeverity.MEDIUM, acoes)
    res, t = motor.resolve(conflito), motor.trace_last()
    assert t["source"] == "MAPPO" and t["family"] == D
    mantidas = {"TX_POWER": 2, "HANDOVER": 4}
    esperado = {KEEP_BOTH: 6, HOLD_FIRST: mantidas["HANDOVER"], HOLD_SECOND: mantidas["TX_POWER"]}
    assert len(res.winning_actions) == esperado[t["family_action"]]

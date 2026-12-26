"""Controle do pré-registro 23 da Fase 1: a mesma rede da política em uso, sem treino, e sempre a mesma."""
import json

import torch

from cardl.marl.mappo import MAPPO
from experiments.closed_loop import politica_nao_treinada as p


def test_untrained_twin_has_same_network_other_weights_and_is_reproducible(tmp_path, monkeypatch):
    escolhida = json.loads((p.TREINO / "selection.json").read_text(encoding="utf-8"))["selected"]
    treinada = MAPPO.load(str(p.REPO / escolhida["checkpoint"]))
    copia = {**escolhida, "checkpoint": str(p.REPO / escolhida["checkpoint"])}
    monkeypatch.setattr(p, "REPO", tmp_path)
    a, b = p.nao_treinada(copia, tmp_path / "a"), p.nao_treinada(copia, tmp_path / "b")
    um, dois = (MAPPO.load(str(tmp_path / x["checkpoint"])) for x in (a, b))
    assert um.dims == treinada.dims and um.interface == treinada.interface
    pesos = [m.actor.state_dict() for m in (treinada, um, dois)]
    assert all(torch.equal(pesos[1][k], pesos[2][k]) for k in pesos[1])
    assert any(not torch.equal(pesos[0][k], pesos[1][k]) for k in pesos[0])
    assert a["untrained_twin_of"] == escolhida["sha256"]

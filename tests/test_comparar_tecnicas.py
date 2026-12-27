"""Comparação de técnicas nas famílias (experiments/tecnicas_n2), com registros reais da coleta N12X."""
import gzip
import importlib.util
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from cardl.marl import env_familias as ef

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("comparar_tecnicas", ROOT / "experiments/tecnicas_n2/comparar_tecnicas.py")
ct = importlib.util.module_from_spec(_spec)
sys.modules["comparar_tecnicas"] = ct
_spec.loader.exec_module(ct)


@pytest.fixture(scope="module")
def transicoes():
    with gzip.open(ROOT / "tests/dados/transicoes_n12x.jsonl.gz", "rt", encoding="utf-8") as f:
        return [json.loads(x) for x in f]


@pytest.fixture(scope="module", params=["D", "E", "M"])
def cs(request, transicoes):
    out = ct.casos(transicoes, request.param)
    assert out
    return out


def test_contexto_igual_ao_do_treino(cs, transicoes):
    todos = Counter(ef.contexts_from_transitions(transicoes)[cs[0].ctx.family])
    assert not Counter(c.ctx for c in cs) - todos


def test_probabilidade_e_acao_do_registro(cs):
    for c in cs:
        assert 0 < c.prob <= 1 and c.mask[c.acao] > 0 and c.custo in (0.0, 1.0) and np.isfinite(c.recompensa)


def test_semente_fica_numa_parte_so(cs):
    onde = ct.partes(Counter(c.run for c in cs))
    por = {}
    for r, k in onde.items():
        por.setdefault(r.split("seed")[1], set()).add(k)
    assert all(len(v) == 1 for v in por.values()) and set(onde.values()) <= set(range(ct.PARTES))


def test_dr_corrige_so_a_acao_sorteada(cs):
    X, _, a, p, r, _ = ct.matriz(cs)
    q = ct.ajustar(X, a, p, r)(X)
    g = ct.dr(q, a, p, r)
    i = np.arange(len(a))
    fora = np.ones_like(g, bool)
    fora[i, a] = False
    assert np.allclose(g[fora], q[fora]) and np.allclose(g[i, a], q[i, a] + (r - q[i, a]) / p)


def test_arvore_nao_perde_para_acao_fixa_e_respeita_mascara(cs):
    X, mask, a, p, r, _ = ct.matriz(cs)
    g = ct.dr(np.zeros((len(a), ef.ACTION_DIM)), a, p, r)
    e = ct.aplicar_arvore(ct.arvore(X, g, mask), X)
    i = np.arange(len(a))
    ok = np.flatnonzero(mask.min(0) > 0.5)
    assert set(e) <= set(ok) and g[i, e].sum() >= g[:, ok].sum(0).max() - 1e-9


def test_arvore_acha_o_melhor_corte_de_um_nivel(cs):
    X, mask, a, p, r, _ = ct.matriz(cs)
    g = ct.dr(np.zeros((len(a), ef.ACTION_DIM)), a, p, r)
    ok = np.flatnonzero(mask.min(0) > 0.5)
    m = max(1, int(np.ceil(ct.FOLHA_MINIMA * len(X))))
    melhor = g[:, ok].sum(0).max()
    for j, t in ct.cortes(X):
        e = X[:, j] <= t
        if m <= e.sum() <= len(X) - m:
            melhor = max(melhor, max(g[e][:, x].sum() + g[~e][:, y].sum() for x, y in itertools.product(ok, ok)))
    v = ct.aplicar_arvore(ct.arvore(X, g, mask), X)
    assert g[np.arange(len(a)), v].sum() >= melhor - 1e-9


def test_politica_da_coleta_tem_a_media_medida(cs):
    """SNIPS da ação de fato tomada é a média ponderada observada; o intervalo contém a média por conflito."""
    _, _, a, p, r, _ = ct.matriz(cs)
    assert ct.snips(a, a, p, r) == pytest.approx(np.average(r, weights=1 / p))
    runs = np.array([c.run for c in cs])
    lo, hi = ct.intervalo(r, runs, 0.95)
    assert lo - 1e-9 <= r.mean() <= hi + 1e-9

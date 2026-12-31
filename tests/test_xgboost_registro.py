"""XGBoost sobre as decisões registradas (experiments/tecnicas_n2/xgboost_registro.py), com registros reais da N12X."""
import gzip
import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("xgboost")
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("xgboost_registro", ROOT / "experiments/tecnicas_n2/xgboost_registro.py")
xr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(xr)


@pytest.fixture(scope="module")
def cs():
    """Situações reais do arquivo de teste (poucas), repetidas em seis sementes com ação e recompensa sorteadas."""
    with gzip.open(ROOT / "tests/dados/transicoes_n12x.jsonl.gz", "rt", encoding="utf-8") as f:
        T = [json.loads(x) for x in f]
    reais, rng, out = [c for fam in "DEM" for c in xr.ct.casos(T, fam)], np.random.default_rng(7), []
    for n in range(180):
        c = reais[n % len(reais)]
        ok = np.flatnonzero(c.mask > 0.5)
        out.append(replace(c, run=f"x_seed{n % 6}", acao=int(rng.choice(ok)), prob=1 / len(ok),
                           recompensa=float(rng.normal()), custo=float(rng.random() < 0.1)))
    return out


def test_aprende_corte_simples():
    X = np.random.default_rng(1).normal(size=(300, 5))
    notas = np.zeros((300, xr.ACOES))
    notas[:, 1], notas[:, 2] = X[:, 3] > 0, X[:, 3] <= 0
    e = xr.ajustar_xgb(X, notas, 1)(X, 100).argmax(1)
    assert (e == np.where(X[:, 3] > 0, 1, 2)).mean() > 0.97


def test_politica_respeita_mascara_e_repete(cs):
    X, mask = xr.ct.matriz(cs)[:2]
    a, b = xr.treinar_xgb(cs), xr.treinar_xgb(cs)
    e = a["politica"](X, mask)
    assert (mask[np.arange(len(cs)), e] > 0.5).all() and (e == b["politica"](X, mask)).all()
    assert a["profundidade"] in xr.PROFUNDIDADES and a["arvores"] in xr.ARVORES

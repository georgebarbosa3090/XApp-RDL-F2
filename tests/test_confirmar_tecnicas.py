"""Confirmação das técnicas (experiments/tecnicas_n2/confirmar_tecnicas.py), com registros reais da N12X."""
import gzip
import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("xgboost")
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("confirmar_tecnicas", ROOT / "experiments/tecnicas_n2/confirmar_tecnicas.py")
cf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cf)


def test_recusa_semente_no_treino_e_no_teste():
    with gzip.open(ROOT / "tests/dados/transicoes_n12x.jsonl.gz", "rt", encoding="utf-8") as f:
        T = [json.loads(x) for x in f]
    assert cf.ct.casos(T, "E")
    with pytest.raises(SystemExit, match="sementes no treino e no teste"):
        cf.comparar(T, T, "E")


def test_recusa_politica_diferente_da_selecionada(tmp_path):
    arq = tmp_path / "fam_B/B/mappo_seed201/actor_critic.pt"
    arq.parent.mkdir(parents=True)
    arq.write_bytes(b"")
    (tmp_path / "selection.json").write_text(json.dumps({"families": {"B": {"selected": {"seed": 201, "sha256": "72f6f117"}}}}))
    with pytest.raises(SystemExit, match="sha256 diferente"):
        cf.mappo_treinado(tmp_path, "B")

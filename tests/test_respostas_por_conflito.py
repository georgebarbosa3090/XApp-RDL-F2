# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""O gravador guarda uma linha por conflito, com a resposta de cada técnica e de cada semente do MAPPO."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("xgboost")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "tecnicas_n2"))
import comparar_tecnicas as ct  # noqa: E402
import respostas_por_conflito as rc  # noqa: E402


def test_main_grava_csv_e_resumo(tmp_path, monkeypatch):
    linha = {"familia": "B", "execucao": "x_seed1", **{n: 1 for n in rc.TECNICAS}, "mappo_201": 2}
    monkeypatch.setattr(rc, "respostas", lambda T, fam, m: [linha, linha])
    (tmp_path / "transicoes.jsonl").write_text("", encoding="utf-8")
    pasta, saida = str(tmp_path), str(tmp_path / "o")
    assert rc.main(["--dados", pasta, "--mappo", pasta, "--out", saida, "--familias", "B"]) == 0
    with open(tmp_path / "o" / "respostas_B.csv", encoding="utf-8") as fh:
        lidas = list(csv.DictReader(fh))
    assert len(lidas) == 2 and lidas[0]["mappo_201"] == "2" and set(rc.TECNICAS) <= set(lidas[0])
    assert json.loads((tmp_path / "o" / "respostas_B.json").read_text(encoding="utf-8"))["conflitos"] == 2
    assert not (tmp_path / "o" / "respostas_E.csv").exists()


def test_caso_guarda_instante_e_pedidos():
    c = ct.Caso(None, "r", 1, 0.5, 0.0, 0.0, 1.8, ({"xapp_id": "cco"},))
    assert c.t == 1.8 and c.pedidos[0]["xapp_id"] == "cco" and np.isfinite(c.prob)

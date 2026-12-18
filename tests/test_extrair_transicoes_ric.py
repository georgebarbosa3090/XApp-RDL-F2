# Autor: George Barbosa
"""Leitor das execuções com o RIC real (extrair_transicoes_ric.py) sobre um recorte real: as janelas até 8,0 s da
execução nori3_S2_N12_seed9904 da campanha nori3 (registro da kpm-probe sem alteração, só filtrado por janela)."""

import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments" / "closed_loop"))
import extrair_transicoes_ric as ric  # noqa: E402

RUN = ROOT / "tests" / "dados" / "ric_recorte" / "nori3_S2_N12_seed9904"


@pytest.fixture(scope="module")
def lido():
    return ric.read_ric_run(RUN)


def _eventos():
    return [json.loads(x) for x in gzip.open(RUN / "ric" / "kpm-probe_events.jsonl.gz", "rt", encoding="utf-8")]


def test_janelas_e_cabecalho(lido):
    manifest, header, windows = lido
    decisoes = [e for e in _eventos() if e["event"] == "window_decision"]
    assert sorted(windows) == sorted(round(e["t_ms"] / 1000, 1) for e in decisoes)
    assert header["scenario"] == "S2" and header["baseline"] == "N12" and header["seed"] == 9904
    assert header["hello"]["gnbs"] == [{"gnb": 0, "cell_id": 1}, {"gnb": 1, "cell_id": 2}]
    assert manifest["repo_git_sha"]


def test_demanda_pelo_perfil_da_fatia(lido):
    """56 Mb/s (eMBB: 1400 B a cada 200 µs), 1,024 Mb/s (URLLC) e 0,00512 Mb/s (mMTC), pela fatia do KPM."""
    _, header, windows = lido
    sst = {}
    for e in _eventos():
        for u in e.get("ues") or []:
            if u.get("DRB.NetworkSlicing.SST"):
                sst[str(u["ue_id"])] = int(u["DRB.NetworkSlicing.SST"])
    esperado = {1: 56.0, 2: 1.024, 3: 0.00512}
    oferta = header["hello"]["ue_offered_mbps"]
    assert oferta and all(oferta[u] == pytest.approx(esperado[sst[u]]) for u in oferta)


def test_kpm_casado_pelo_sha256(lido):
    """A célula da janela usa a Indication que a RDL usou (kpm_sha256), com uso = PrbUsedDl / PrbAvailDl."""
    _, _, windows = lido
    ev = _eventos()
    by_sha = {e["sha256"]: e for e in ev if e["event"] == "kpm"}
    w = next(e for e in ev if e["event"] == "window_decision" and e["t_ms"] == 2000)
    for meid, shas in w["kpm_sha256"].items():
        node = by_sha[shas["node"]]["node"]
        cell = next(c for c in windows[2.0]["kpm"]["cells"] if c["gnb"] == ric.gnb_of_meid(meid))
        assert cell["prb_util"] == pytest.approx(node["RRU.PrbUsedDl"] / node["RRU.PrbAvailDl"])
        assert cell["n_ues"] == node["RRC.ConnMean"]


def test_ue_em_unidades_do_ts_28552(lido):
    """Vazão de kb/s para Mb/s e atraso de 0,1 ms para ms, sem outra transformação."""
    _, _, windows = lido
    ev = _eventos()
    by_sha = {e["sha256"]: e for e in ev if e["event"] == "kpm"}
    w = next(e for e in ev if e["event"] == "window_decision" and e["t_ms"] == 4000)
    brutos = {int(u["ue_id"]): u for shas in w["kpm_sha256"].values() for s in shas["ues"].split(",")
              for u in by_sha[s].get("ues") or []}
    lidos = {u["ue"]: u for u in windows[4.0]["kpm"]["ues"] if u["connected"]}
    assert set(lidos) == set(brutos)
    for k, u in lidos.items():
        assert u["thp_mbps"] == pytest.approx(brutos[k]["DRB.UEThpDl"] / 1000.0)
        if brutos[k].get("DRB.RlcSduDelayDl") is not None:
            assert u["delay_ms"] == pytest.approx(brutos[k]["DRB.RlcSduDelayDl"] / 10.0)


def test_acoes_so_com_ack_e_contadas_uma_vez(tmp_path):
    ev = _eventos()
    ack = {o["control_seq"] for o in ev if o["event"] == "control_outcome" and o["outcome"] == "ACK"}
    ids = {c["action_id"] for c in ev if c["event"] == "control_request" and c["control_seq"] in ack}
    assert ric.main([str(tmp_path), str(RUN)]) == 0
    T = [json.loads(l) for l in open(tmp_path / "transicoes.jsonl", encoding="utf-8")]
    aplicadas = [a for t in T for a in t["actions"]]
    assert set(aplicadas) <= ids and len(aplicadas) == len({(t["t"], a) for t in T for a in t["actions"]})
    man = json.loads((tmp_path / "manifesto.json").read_text(encoding="utf-8"))
    assert man["execucoes"][0]["run_id"] == RUN.name and not man["puladas"]


def test_execucao_invalida_fica_de_fora(tmp_path):
    copia = tmp_path / "copia"
    for f in ("execution_manifest.json", "raw/cenario_resolvido.json", "ric/kpm-probe_events.jsonl.gz"):
        (copia / f).parent.mkdir(parents=True, exist_ok=True)
        (copia / f).write_bytes((RUN / f).read_bytes())
    conf = json.loads((RUN / "ric" / "conferencia.json").read_text(encoding="utf-8"))
    (copia / "ric" / "conferencia.json").write_text(json.dumps(dict(conf, valida=False)), encoding="utf-8")
    assert ric.main([str(tmp_path / "saida"), str(copia)]) == 0
    man = json.loads((tmp_path / "saida" / "manifesto.json").read_text(encoding="utf-8"))
    assert man["transicoes"] == 0 and man["puladas"][0]["motivo"] == "conferência inválida"

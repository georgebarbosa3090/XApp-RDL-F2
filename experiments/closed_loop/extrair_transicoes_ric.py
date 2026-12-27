#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Dataset offline da RDL-N2 a partir das execuções com o RIC real (NORI v3.00, decisão por janela; Fase 1, docs/09).

As execuções com o RIC não gravam ``raw/closed_loop_log.jsonl``: o registro é o da ``kpm-probe``
(``ric/kpm-probe_events.jsonl.gz``). Este leitor monta, janela a janela, o mesmo formato da malha nativa e grava as
mesmas saídas de ``extrair_transicoes.py`` (``transicoes.jsonl``, ``handovers.jsonl`` e ``manifesto.json``), que
``cardl.marl.train_familias`` lê sem mudança.

Como cada campo é obtido (nada é estimado ou completado):

- **KPM da janela:** as Indications que a RDL usou na decisão, casadas pelo sha256 que o ``window_decision`` registra
  (``kpm_sha256``), não pela hora de chegada;
- **célula** (``cell_id`` = índice do gNB + 1, como nos ``control_request``): uso de PRB = ``RRU.PrbUsedDl`` /
  ``RRU.PrbAvailDl`` (patch 0005 do NORI: ``PrbAvailDl`` é o total da portadora), UEs = ``RRC.ConnMean``,
  vazão = soma das vazões dos UEs da célula, atraso = média dos atrasos dos UEs com tráfego; potência, margem do A3 e
  sono pelo último ``ran_state`` até a janela; cota de PRB e peso do escalonador pelo último controle confirmado
  (ACK) antes da janela (100 % e sem peso enquanto não houver controle);
- **UE:** vazão = ``DRB.UEThpDl`` / 1000 (kb/s → Mb/s), atraso = ``DRB.RlcSduDelayDl`` / 10 (unidade de 0,1 ms do
  TS 28.552), SINR = ``RF.serving.RSSINR``, RSRP por célula = ``RF.RSRP.cell.<id>``; um UE já visto na execução que
  não aparece em nenhuma Indication da janela fica ``connected: false``;
- **demanda por UE** (``ue_offered_mbps``): bytes × 8 / intervalo do perfil da fatia do UE no cenário resolvido
  (``raw/cenario_resolvido.json``), com a fatia lida do KPM (``DRB.NetworkSlicing.SST``); um perfil com mais de um
  fluxo soma os fluxos; fatias com perfis diferentes entre grupos de UEs são recusadas;
- **ações aplicadas:** os ``control_request`` da janela com resposta ACK.

Só entram execuções com ``ric/conferencia.json`` válida. Uso:

    python experiments/closed_loop/extrair_transicoes_ric.py <saida> <execução ou padrão glob> [...]
"""

import argparse
import glob
import gzip
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from extrair_transicoes import handover_events, sha256_file, transitions  # noqa: E402

CELL_RE = re.compile(r"(\d+)$")


def gnb_of_meid(meid: str) -> int:
    """``gnb_268_341_00000003`` → 2 (índice do gNB; o ``cell_id`` é o índice + 1)."""
    return int(CELL_RE.search(meid).group(1), 16) - 1


def offered_by_sst(scenario: Dict[str, Any]) -> Dict[int, float]:
    """Demanda (Mb/s) de um UE de cada fatia, pelo perfil do cenário resolvido."""
    out: Dict[int, float] = {}
    for group in scenario.get("ues") or []:
        for perfil in group.get("perfis") or []:
            mbps = sum(8.0 * float(f["bytes"]) / float(f["intervaloUs"]) for f in perfil.get("trafego") or [])
            sst = int(perfil["sst"])
            if sst in out and abs(out[sst] - mbps) > 1e-9:
                raise ValueError(f"fatia {sst} com perfis diferentes entre grupos de UEs: {out[sst]} e {mbps} Mb/s")
            out[sst] = mbps
    return out


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) else None


def read_ric_run(run: Path) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[float, Dict[str, Any]]]:
    """(manifesto, cabeçalho, janelas) no formato de ``extrair_transicoes.read_run``."""
    manifest = json.loads((run / "execution_manifest.json").read_text(encoding="utf-8"))
    scenario = json.loads((run / "raw" / "cenario_resolvido.json").read_text(encoding="utf-8"))
    events = [json.loads(x) for x in gzip.open(run / "ric" / "kpm-probe_events.jsonl.gz", "rt", encoding="utf-8")]
    start = next(e for e in events if e["event"] == "window_run_start")
    by_sha: Dict[str, Dict[str, Any]] = {}
    for e in events:
        if e["event"] == "kpm" and e.get("sha256"):
            by_sha.setdefault(e["sha256"], e)
    outcome = {o["control_seq"]: o for o in events if o["event"] == "control_outcome"}
    acked = [c for c in events if c["event"] == "control_request"
             and (outcome.get(c["control_seq"]) or {}).get("outcome") == "ACK"]
    ran_states = sorted(((int(e["t_ms"]), e["cells"]) for e in events if e["event"] == "ran_state"), key=lambda x: x[0])
    decisions = [e for e in events if e["event"] == "window_decision"]
    gnbs = sorted({gnb_of_meid(m) for m in start.get("nodes") or []})
    per_sst = offered_by_sst(scenario)

    seen_ues: Dict[int, int] = {}                 # UE -> SST, de todas as janelas já lidas
    windows: Dict[float, Dict[str, Any]] = {}
    for w in decisions:
        t_ms = int(w["t_ms"])
        node_of: Dict[int, Dict[str, Any]] = {}
        ue_rows: Dict[int, Dict[str, Any]] = {}
        for meid, shas in (w.get("kpm_sha256") or {}).items():
            g = gnb_of_meid(meid)
            node_ev = by_sha.get(shas.get("node") or "")
            if node_ev is not None:
                node_of[g] = node_ev.get("node") or {}
            for sha in (shas.get("ues") or "").split(","):
                ev = by_sha.get(sha)
                for u in (ev or {}).get("ues") or []:
                    uid = int(u["ue_id"])
                    sst = u.get("DRB.NetworkSlicing.SST")
                    if sst:
                        seen_ues[uid] = int(sst)
                    thp, delay = _num(u.get("DRB.UEThpDl")), _num(u.get("DRB.RlcSduDelayDl"))
                    rsrp = {k.rsplit(".", 1)[1]: float(v) for k, v in u.items()
                            if k.startswith("RF.RSRP.cell.") and isinstance(v, (int, float))}
                    ue_rows[uid] = {"ue": uid, "cell_id": g + 1, "connected": True,
                                    "thp_mbps": None if thp is None else thp / 1000.0,
                                    "delay_ms": None if delay is None else delay / 10.0,
                                    "sinr_db": _num(u.get("RF.serving.RSSINR")), "rsrp_dbm": rsrp}
        for uid in seen_ues:
            ue_rows.setdefault(uid, {"ue": uid, "cell_id": None, "connected": False, "thp_mbps": None,
                                     "delay_ms": None, "sinr_db": None, "rsrp_dbm": {}})
        state = {}
        for t, cells in ran_states:
            if t > t_ms:
                break
            state = cells
        if not state:
            state = start.get("ran_state") or {}
        cells = []
        for g in gnbs:
            rs = state.get(f"gnb_{g}") or {}
            quota, weight = 100.0, None
            for c in acked:
                if int(c["t_ms"]) < t_ms and int(c.get("cell_id") or 0) == g + 1:
                    if c["parameter"] == "PRB_QUOTA":
                        quota = float(c["value"])
                    elif c["parameter"] == "SCHEDULER_WEIGHT":
                        weight = float(c["value"])
            node = node_of.get(g) or {}
            used, avail = _num(node.get("RRU.PrbUsedDl")), _num(node.get("RRU.PrbAvailDl"))
            mine = [u for u in ue_rows.values() if u["cell_id"] == g + 1]
            delays = [u["delay_ms"] for u in mine if u["delay_ms"] and (u["thp_mbps"] or 0) > 0]
            cells.append({"gnb": g, "cell_id": g + 1, "tx_power_dbm": _num(rs.get("tx_power_dbm")),
                          "sleeping": bool(rs.get("sleeping")), "prb_quota": quota, "scheduler_weight": weight,
                          "a3_offset_db": _num(rs.get("a3_offset_db")),
                          "prb_util": None if not avail or used is None else used / avail,
                          "n_ues": None if node.get("RRC.ConnMean") is None else int(node["RRC.ConnMean"]),
                          "thp_mbps": sum(u["thp_mbps"] or 0.0 for u in mine),
                          "delay_ms": sum(delays) / len(delays) if delays else None})
        dec = w.get("decision") or {}
        windows[round(t_ms / 1000.0, 1)] = {
            "t": round(t_ms / 1000.0, 1), "kpm": {"cells": cells, "ues": sorted(ue_rows.values(), key=lambda u: u["ue"])},
            "a1": w.get("a1_policy"), "proposals": w.get("proposals") or [],
            "decision": {"selected": dec.get("selected"), "rule": "hrdl-pipeline", "resolutions": dec.get("resolutions") or []},
            "actions": [{"id": c.get("action_id"), "xapp_id": c.get("xapp_id"), "gnb": int(c["cell_id"]) - 1,
                         "parameter": c["parameter"], "value": c["value"],
                         "ue": -1 if c.get("ue_id") is None else int(c["ue_id"])}
                        for c in acked if int(c["t_ms"]) == t_ms]}
    m = re.search(r"_seed(\d+)", run.name)
    offered = {str(u): per_sst[s] for u, s in sorted(seen_ues.items()) if s in per_sst}
    header = {"scenario": start.get("scenario"), "baseline": start.get("arm"), "seed": int(m.group(1)) if m else None,
              "hello": {"gnbs": [{"gnb": g, "cell_id": g + 1} for g in gnbs], "ue_offered_mbps": offered},
              "rdl_n2": start.get("rdl_n2")}
    return manifest, header, windows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("saida", type=Path)
    ap.add_argument("execucoes", nargs="+")
    args = ap.parse_args(argv)
    runs = sorted({Path(p) for pat in args.execucoes for p in (glob.glob(pat) or [pat])})
    args.saida.mkdir(parents=True, exist_ok=True)
    tr_path, ho_path = args.saida / "transicoes.jsonl", args.saida / "handovers.jsonl"
    lidas, puladas, n_tr, n_ho, familias, explorados = [], [], 0, 0, {}, {}
    with open(tr_path, "w", encoding="utf-8", newline="\n") as ftr, open(ho_path, "w", encoding="utf-8", newline="\n") as fho:
        for run in runs:
            conf, log = run / "ric" / "conferencia.json", run / "ric" / "kpm-probe_events.jsonl.gz"
            if not log.exists() or not conf.exists() or not (run / "execution_manifest.json").exists():
                puladas.append({"run_id": run.name, "motivo": "sem registro da kpm-probe, conferência ou manifesto"})
                continue
            if json.loads(conf.read_text(encoding="utf-8")).get("valida") is not True:
                puladas.append({"run_id": run.name, "motivo": "conferência inválida"})
                continue
            manifest, header, windows = read_ric_run(run)
            for rec in transitions(run.name, manifest, header, windows):
                # um handover de célula vira um controle por UE com o mesmo action_id: a ação conta uma vez
                # (fit_effects descarta ações que dividem a célula na janela); os UEs seguem em handovers.jsonl
                rec["actions"] = list(dict.fromkeys(rec["actions"]))
                ftr.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n_tr += 1
                for r in rec["resolutions"]:
                    f = str(r["family"])
                    familias[f] = familias.get(f, 0) + 1
                    if r.get("propensity"):
                        k = explorados.setdefault(f, {"sorteios": 0, "fora_da_n1": 0})
                        k["sorteios"] += 1
                        k["fora_da_n1"] += r.get("source") == "EXPLORACAO"
            for ev in handover_events(run.name, header, windows):
                fho.write(json.dumps(ev, ensure_ascii=False) + "\n")
                n_ho += 1
            lidas.append({"run_id": run.name, "scenario": header.get("scenario"), "baseline": header.get("baseline"),
                          "seed": header.get("seed"), "repo_git_sha": manifest.get("repo_git_sha"),
                          "f2_git_sha": (header.get("rdl_n2") or {}).get("f2_git_sha"),
                          "explore_epsilon": (header.get("rdl_n2") or {}).get("explore_epsilon"),
                          "log_sha256": sha256_file(log)})
    out = {"fonte": "kpm-probe (RIC real, decisão por janela)", "execucoes": lidas, "puladas": puladas,
           "transicoes": n_tr, "handovers": n_ho, "resolucoes_por_familia": familias, "exploracao": explorados,
           "saidas": {p.name: sha256_file(p) for p in (tr_path, ho_path)}}
    (args.saida / "manifesto.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("transicoes", "handovers", "resolucoes_por_familia", "exploracao")},
                     ensure_ascii=False), f"| execuções: {len(lidas)} lidas, {len(puladas)} puladas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

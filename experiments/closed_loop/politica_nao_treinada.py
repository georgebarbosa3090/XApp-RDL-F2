#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Políticas não treinadas para o controle do pré-registro 23 da Fase 1: as mesmas redes das políticas em uso, com os
pesos iniciais da mesma semente, sem nenhuma atualização. Medem o que o treino acrescenta.

    python experiments/closed_loop/politica_nao_treinada.py

Para cada política selecionada (família A e, com ``--familias``, as outras), grava o checkpoint não treinado e uma seleção
no mesmo formato, que o motor lê por ``CARDL_SELECTION`` e ``CARDL_FAMILIES_SELECTION``. Família sem política selecionada
continua sem política. A configuração, as dimensões e a interface saem do checkpoint treinado.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from cardl.marl.mappo import MAPPO, Dims, MappoConfig  # noqa: E402

TREINO = REPO / "experiments" / "training"


def nao_treinada(escolhida, pasta: Path):
    origem = REPO / escolhida["checkpoint"]
    sha = hashlib.sha256(origem.read_bytes()).hexdigest()
    if sha != escolhida["sha256"]:
        raise ValueError(f"{origem}: sha256 {sha} difere do selecionado {escolhida['sha256']}")
    c = torch.load(origem, map_location="cpu", weights_only=False)
    agente = MAPPO(MappoConfig(**c["config"]), seed=int(escolhida["seed"]), dims=Dims.from_dict(c["dims"]))
    agente.interface = c.get("interface")
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / "actor_critic.pt"
    agente.save(str(destino), {"seed": int(escolhida["seed"]), "episodes": 0, "untrained_twin_of": sha})
    return {"seed": escolhida["seed"], "checkpoint": destino.relative_to(REPO).as_posix(),
            "sha256": hashlib.sha256(destino.read_bytes()).hexdigest(), "untrained_twin_of": sha}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selecao", type=Path, default=TREINO / "selection.json")
    ap.add_argument("--familias", type=Path, help="seleção das outras famílias (train_familias.py)")
    a = ap.parse_args()
    base = TREINO / "nao_treinada"
    regra = "controle sem treino: pesos iniciais da semente da política em uso"
    escolhida = json.loads(a.selecao.read_text(encoding="utf-8"))["selected"]
    saida = {"schema": "xapp-rdl-f2/untrained-control/v1", "rule": regra, "publication_eligible": False,
             "selected": nao_treinada(escolhida, base / "A")}
    # o motor acha a raiz do repositório pela posição do arquivo: seleção da família A direto em experiments/training
    (TREINO / "selection_nao_treinada.json").write_text(json.dumps(saida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if a.familias:
        d = json.loads(a.familias.read_text(encoding="utf-8"))
        familias = {f: {"selected": nao_treinada(e["selected"], base / f) if e.get("selected") else None}
                    for f, e in d["families"].items()}
        saida = {"schema": "xapp-rdl-f2/untrained-control/v1", "rule": regra, "publication_eligible": False,
                 "dims": d["dims"], "families": familias}
        (base / "selection.json").write_text(json.dumps(saida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(saida, ensure_ascii=False))


if __name__ == "__main__":
    main()

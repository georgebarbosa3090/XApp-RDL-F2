#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Quanto uma árvore de até duas perguntas copia do MAPPO da família E (docs/08 §7.1).

Ajusta a árvore nos conflitos de treino da seleção original e confere nos de validação, de outras execuções. Mede
imitação, e não recompensa. Uso, na raiz do repositório:

    python experiments/tecnicas_n2/copia_em_arvore.py <pasta com transicoes.jsonl>
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comparar_tecnicas import aplicar_arvore, arvore, descrever, ler  # noqa: E402

from cardl.marl import env_familias as ef  # noqa: E402
from cardl.marl.mappo import MAPPO  # noqa: E402
from cardl.marl.train_familias import DIMS, REPO, split  # noqa: E402

SEMENTES = (209, 207, 205, 210)        # as que não viraram regra fixa (docs/07 §13)


def main(dados: str) -> None:
    partes = split(ef.contexts_from_transitions(ler(Path(dados) / "transicoes.jsonl"), ["E"])["E"])
    for s in SEMENTES:
        ag = MAPPO.load(str(REPO / f"experiments/training/familias_n12x/fam_E/E/mappo_seed{s}/actor_critic.pt"),
                        expected=DIMS)
        X, A = {}, {}
        for k in ("train", "valid"):
            obs = [ef.observation(c) for c in partes[k]]
            M = np.stack([ef.action_mask(c.direct) for c in partes[k]])
            X[k] = np.stack(obs).astype(float)
            A[k] = np.array([int(np.argmax(ag.probabilities(o, m))) for o, m in zip(obs, M)])
            if k == "train":
                no = arvore(X[k], np.eye(ef.ACTION_DIM)[A[k]], M)
        comum = np.bincount(A["train"]).argmax()
        print(json.dumps({"semente": s, "treino": len(A["train"]), "validacao": len(A["valid"]),
                          "arvore_copia": round(float((aplicar_arvore(no, X["valid"]) == A["valid"]).mean()), 3),
                          "acao_mais_comum": round(float((A["valid"] == comum).mean()), 3),
                          "arvore": descrever(no)}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])

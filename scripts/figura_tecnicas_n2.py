#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Gráfico da comparação de técnicas (docs/08 §8), lido de ``experiments/tecnicas_n2/resultado.json``."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
TECNICAS = (("fixa", "melhor\nação fixa", "#8FBAE8"), ("linucb", "LinUCB", "#A9A9A9"), ("mappo", "MAPPO", "#1F6FB4"),
            ("arvore", "árvore", "#D9822B"))
TITULO = {"B": "Família B\ncota de PRB × potência", "E": "Família E\npotência × potência"}
num = lambda v: f"{v:.1f}".replace(".", ",").replace("-", "−")  # noqa: E731

dados = json.loads((RAIZ / "experiments/tecnicas_n2/resultado.json").read_text(encoding="utf-8"))["familias"]
fig, eixos = plt.subplots(1, 2, figsize=(12, 5.6), sharey=True)
for ax, (fam, d) in zip(eixos, dados.items()):
    for i, (nome, rotulo, cor) in enumerate(TECNICAS):
        r = d["contra_rdl_n1"][f"{nome}_x_rdl_n1"]
        v, (lo, hi) = 100 * r["diferenca"], (100 * x for x in r["ic"])
        ax.bar(i, v, width=0.62, color=cor)
        ax.plot([i, i], [lo, hi], color="#333333", lw=1.6)
        ax.text(i, hi + 0.35, num(v), ha="center", va="bottom", fontsize=16, fontweight="bold")
    ax.axhline(0, color="#222222", lw=1.2)
    ax.set_xticks(range(len(TECNICAS)), [t[1] for t in TECNICAS], fontsize=13)
    ax.set_title(TITULO[fam] + "\n", fontsize=15, fontweight="bold")
    iguais = all(p["veredito"] == "sem diferença detectada" for p in d["principais"].values())
    ax.text(0.5, 1.01, "= sem diferença detectada para o MAPPO" if iguais else "▲ há técnica melhor que o MAPPO",
            transform=ax.transAxes, ha="center", fontsize=13, fontweight="bold", color="#222222")
    ax.set_ylim(-4.5, 14)
    ax.tick_params(axis="x", length=0, pad=8)
    ax.set_yticks([])
    for lado in ("top", "right", "left", "bottom"):
        ax.spines[lado].set_visible(False)
fig.text(0.5, 0.015, "Ganho sobre a RDL-N1, em centésimos de recompensa por conflito. Traço: intervalo de 95%.",
         ha="center", fontsize=12.5)
fig.tight_layout(rect=(0, 0.05, 1, 1))
fig.savefig(RAIZ / "docs/assets/tecnicas_n2.png", dpi=150, facecolor="white")

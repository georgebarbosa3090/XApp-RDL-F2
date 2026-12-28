#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Gráfico da família M (docs/07 §16): recompensa no modelo de treino e na rede medida."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
CINZA, AZUL = "#A9A9A9", "#1F6FB4"
num = lambda v: f"{v:.1f}".replace(".", ",").replace("-", "−")  # noqa: E731
sel = json.loads((RAIZ / "experiments/training/familias_n12x/fam_M/selection.json").read_text(encoding="utf-8"))["families"]["M"]
medida = json.loads((RAIZ / "experiments/training/familias_n12x/fam_M/rede_medida.json").read_text(encoding="utf-8"))
med = medida["recompensa"]
escolhida = next(c for c in sel["candidates"] if c["seed"] == sel["selected"]["seed"])["validation"]
paineis = (("No modelo de treino\n(9 conflitos de validação)", "▲ MAPPO melhor", [sel["rdl_n1"]["episode_reward_mean"], escolhida["episode_reward_mean"]], None),
           (f"Na rede medida\n({medida["conflitos"]} conflitos sorteados)", "= sem diferença detectada",
            [100 * med[k]["media"] for k in ("manter_os_dois", "segurar_o_handover")],
            [[100 * x for x in med[k]["ic95"]] for k in ("manter_os_dois", "segurar_o_handover")]))
fig, eixos = plt.subplots(1, 2, figsize=(12, 5.6))
for ax, (titulo, marca, v, ic) in zip(eixos, paineis):
    fundo = min([*v, *([x[0] for x in ic] if ic else [])])
    for i, (x, cor) in enumerate(zip(v, (CINZA, AZUL))):
        ax.bar(i, x, width=0.6, color=cor)
        if ic:
            ax.plot([i, i], ic[i], color="#333333", lw=1.6)
        ax.text(i, (ic[i][0] if ic else x) + 0.04 * fundo, num(x), ha="center", va="top", fontsize=17, fontweight="bold")
    ax.axhline(0, color="#222222", lw=1.2)
    ax.set_title(titulo + "\n", fontsize=15, fontweight="bold")
    ax.text(0.5, 1.01, marca, transform=ax.transAxes, ha="center", fontsize=13, fontweight="bold", color=AZUL if "▲" in marca else "#222222")
    ax.set(ylim=(1.3 * fundo, -0.12 * fundo), xlim=(-0.6, 1.6), xticks=[], yticks=[])
    for lado in ax.spines.values():
        lado.set_visible(False)
fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=c) for c in (CINZA, AZUL)], labels=["manter os dois pedidos (RDL-N1)", "segurar o handover (MAPPO)"],
           loc="lower center", ncol=2, frameon=False, fontsize=13, bbox_to_anchor=(0.5, 0.05))
fig.text(0.5, 0.015, "Quanto mais perto de zero, melhor. À direita: centésimos por conflito, com intervalo de 95%.", ha="center", fontsize=12)
fig.tight_layout(rect=(0, 0.12, 1, 1))
fig.savefig(RAIZ / "docs/assets/familia_m.png", dpi=150, facecolor="white")

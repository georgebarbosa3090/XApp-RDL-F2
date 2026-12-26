#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Gráfico e grafo do treino das famílias B, C e E (docs/07 §13), só com o que está em ``selection.json``.

    python scripts/figuras_familias_n12x.py
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SEL = json.loads((ROOT / "experiments/training/familias_n12x/selection.json").read_text(encoding="utf-8"))["families"]
OUT = ROOT / "docs/assets"
GRAY, LIGHT, BLUE, ORANGE, INK = "#a9a9a9", "#8fbbe8", "#1f6fb5", "#d9822b", "#222222"
NAMES = {"B": "Família B\ncota de PRB × potência", "C": "Família C\ncota de PRB × handover", "E": "Família E\npotência × potência"}


def br(x):
    return f"{x:.1f}".replace(".", ",").replace("-", "−").replace("−0,0", "0,0")


def values(fam):
    e = SEL[fam]
    chosen = next(c for c in e["candidates"] if c["seed"] == e["selected"]["seed"])["validation"]
    fixed = max(v["episode_reward_mean"] for v in e["fixed"].values())
    return e["rdl_n1"]["episode_reward_mean"], fixed, chosen["episode_reward_mean"], chosen


def bars():
    fig, axes = plt.subplots(1, 3, figsize=(14, 6))
    for ax, fam in zip(axes, "BCE"):
        *v, chosen = values(fam)
        span = max(max(v), 0) - min(min(v), 0)
        for i, (x, color) in enumerate(zip(v, (GRAY, LIGHT, BLUE))):
            ax.bar(i, x, color=color, width=0.75)
            ax.text(i, x + (0.03 if x >= 0 else -0.03) * span, br(x), ha="center", va="bottom" if x >= 0 else "top", fontsize=16, fontweight="bold")
        ax.axhline(0, color=INK, lw=1)
        ax.set(ylim=(min(min(v), 0) - 0.15 * span, max(max(v), 0) + 0.3 * span), xticks=[], yticks=[])
        ax.set_title(NAMES[fam], fontsize=15, fontweight="bold")
        same = chosen["constant_policy"]
        ax.text(0.5, 0.93, "= igual à regra fixa" if same else "▲ melhor que a regra fixa", transform=ax.transAxes, ha="center", fontsize=14,
                fontweight="bold", color=INK if same else BLUE)
        for side in ax.spines.values():
            side.set_visible(False)
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=c, label=t) for c, t in ((GRAY, "RDL-N1"), (LIGHT, "melhor regra fixa"), (BLUE, "MAPPO escolhido"))],
               loc="lower center", ncol=3, frameon=False, fontsize=14)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.87, bottom=0.12, wspace=0.08)
    fig.savefig(OUT / "familias_n12x_treino.png", dpi=130)


def graph():
    rows = [("B", "cota de PRB", "potência", "sempre segura a cota\ne deixa a potência"),
            ("C", "cota de PRB", "handover", "sempre segura o handover\ne deixa a cota"),
            ("E", "potência\n(Beamformer)", "potência\n(CCO)", None)]
    fig, ax = plt.subplots(figsize=(14, 7.2))

    def box(x, y, text, edge, face="white", w=2.3, bold=False):
        ax.add_patch(plt.Rectangle((x - w / 2, y - 0.42), w, 0.84, fc=face, ec=edge, lw=2, zorder=2))
        ax.text(x, y, text, ha="center", va="center", fontsize=13.5, fontweight="bold" if bold else "normal", zorder=3)

    for k, (fam, a, b, does) in enumerate(rows):
        y = 6 - 2.4 * k
        e, chosen = SEL[fam], values(fam)[3]
        if chosen["constant_policy"] != (does is not None):
            raise SystemExit(f"família {fam}: a política não é a que a figura descreve")
        if does is None:
            n = chosen["greedy_actions"]
            does = f"escolhe caso a caso: segura\num em {n['1']} casos, o outro em {n['2']}"
        color = ORANGE if chosen["constant_policy"] else BLUE
        box(1.4, y + 0.55, a, GRAY)
        box(1.4, y - 0.55, b, GRAY)
        box(5.2, y, f"conflito da família {fam}\n{e['contexts']} casos na coleta", INK, "#f3f3f3", 3.1, True)
        box(9.6, y, does, color, "#fdf1e3" if color == ORANGE else "#e8f1fa", 3.9)
        ax.text(12.0, y, "regra fixa" if color == ORANGE else "aprendeu a\nescolher", fontsize=15, fontweight="bold", color=color, va="center")
        for p, q in (((2.6, y + 0.55), (3.6, y + 0.12)), ((2.6, y - 0.55), (3.6, y - 0.12)), ((6.8, y), (7.6, y))):
            ax.annotate("", q, p, arrowprops={"arrowstyle": "-|>", "color": "#777777", "lw": 2})
    for x, t in ((1.4, "xApps pedem"), (5.2, "a RDL-N2 recebe"), (9.6, "o MAPPO treinado")):
        ax.text(x, 7.35, t, ha="center", fontsize=15, fontweight="bold")
    ax.set(xlim=(0, 13.8), ylim=(0.0, 7.7))
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(OUT / "familias_n12x_conflitos.png", dpi=130)


if __name__ == "__main__":
    bars()
    graph()

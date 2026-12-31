#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Compara o MAPPO com técnicas que aprendem das decisões registradas pela N12X (critério: ``criterio.md``).

    python experiments/tecnicas_n2/comparar_tecnicas.py dividir  --dados <pasta> --out <pasta>
    python -m cardl.marl.train_familias --dados <out>/B/parte0 --families B --out <out>/B/mappo0     (cada parte)
    python experiments/tecnicas_n2/comparar_tecnicas.py comparar --dados <pasta> --out <out> --json resultado.json
"""
import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Sequence

import numpy as np

from cardl.families import HOLD_ACTIONS
from cardl.marl import env_familias as ef

FAMILIAS, PARTES, AMOSTRAS, SEMENTE = ("B", "E"), 3, 10_000, 20261227
MULTIPLICADORES = (0.0, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0)
FOLHA_MINIMA, L2 = 0.10, 1.0
CFG = ef.EnvConfig()


@dataclass
class Caso:
    ctx: ef.Context
    run: str
    acao: int
    prob: float
    recompensa: float
    custo: float
    t: float = 0.0
    pedidos: tuple = ()          # propostas do conflito, como registradas

    @property
    def obs(self):
        return ef.observation(self.ctx)

    @property
    def mask(self):
        return ef.action_mask(self.ctx.direct)


def medir(rec: Dict, ctx: ef.Context, acao: int):
    """Recompensa e custo medidos nas células do conflito, da janela da decisão até 1 s depois."""
    antes, depois = ({int(c["gnb"]): c for c in rec[k]} for k in ("cells", "cells_1s"))
    ofertas = {int(k): float(v) for k, v in (rec.get("ue_offered_mbps") or {}).items()}
    total, custo = 0.0, 0.0
    for g in sorted({m[0] for lado in ctx.sides for m in lado}):
        if g not in antes or g not in depois:
            return None
        b, d = antes[g], depois[g]
        demanda = ef.cell_demand(b, rec["ues"], ofertas)
        s0 = ef.cell_satisfaction(b, rec["ues"], ofertas)
        s1 = min(1.0, (d.get("thp_mbps") or 0.0) / demanda) if demanda > 0 else s0
        atraso = float(np.clip(((d.get("delay_ms") or 0.0) - (b.get("delay_ms") or 0.0)) / 20.0, -1, 1))
        total += CFG.w_sat * (s1 - s0) + CFG.w_energy * ef._energy(b, d) - CFG.w_delay * max(0.0, atraso)
        custo = max(custo, float(s1 - s0 < -CFG.degradation_limit))
    novos = sum(not m[7] for i in HOLD_ACTIONS[acao] for m in ctx.sides[i])
    return total - CFG.c_control * novos, custo


def casos(transicoes: Sequence[Dict], familia: str) -> List[Caso]:
    """Um caso por conflito sorteado com KPM de 1 s depois. Mesma leitura de ``contexts_from_transitions``."""
    out, vistas = [], {}
    for rec in transicoes:
        props = vistas.setdefault(rec["run_id"], {})
        atuais = {p["id"] for p in rec.get("proposals") or []}
        props.update({p["id"]: p for p in rec.get("proposals") or []})
        ofertas = {int(k): float(v) for k, v in (rec.get("ue_offered_mbps") or {}).items()}
        for r in rec.get("resolutions") or []:
            if r.get("family") != familia or not r.get("propensity") or not rec.get("cells_1s"):
                continue
            inv = [props.get(i) for i in r["involved"]]
            if any(p is None for p in inv):
                continue
            ctx = ef.build_context(familia, r["conflict_type"] == "DIRECT", inv, rec["cells"], rec["ues"], ofertas,
                                   recurrence=ef._recurrence(r.get("route_reason", "")), resolution=r,
                                   run_id=rec["run_id"], current=atuais)
            m = None if ctx is None else medir(rec, ctx, int(r["family_action"]))
            if m is not None and ctx.n1_choice >= 0:
                out.append(Caso(ctx, rec["run_id"], int(r["family_action"]), float(r["propensity"]), *m,
                                float(rec["t"]), tuple(inv)))
    return out


def partes(runs: Dict[str, int]) -> Dict[str, int]:
    """Parte de cada execução: a semente inteira numa parte só, da maior para a menor, sempre na parte mais vazia."""
    peso = Counter()
    for r, n in runs.items():
        peso[re.search(r"seed(\d+)", r).group(1)] += n
    carga, onde = [0] * PARTES, {}
    for s, n in sorted(peso.items(), key=lambda x: (-x[1], x[0])):
        k = carga.index(min(carga))
        onde[s], carga[k] = k, carga[k] + n
    return {r: onde[re.search(r"seed(\d+)", r).group(1)] for r in runs}


# ---------------------------------------------------------------- estimadores
def matriz(cs: Sequence[Caso]):
    X = np.stack([c.obs for c in cs]).astype(float)
    return X, np.stack([c.mask for c in cs]), np.array([c.acao for c in cs]), np.array([c.prob for c in cs]), \
        np.array([c.recompensa for c in cs]), np.array([c.custo for c in cs])


def ajustar(X, a, p, y) -> Callable:
    """Regressão linear com L2 por ação, com peso inverso da probabilidade; sem dado da ação, a média geral."""
    mu, sd = X.mean(0), X.std(0)
    sd = np.where(sd < 1e-9, 1.0, sd)
    Z = lambda V: (V - mu) / sd  # noqa: E731
    coef, geral = {}, float(np.average(y, weights=1 / p))
    for k in range(ef.ACTION_DIM):
        i = a == k
        if i.sum() < 2:
            coef[k] = (geral, np.zeros(X.shape[1]))
            continue
        w = 1 / p[i]
        w = w / w.mean()
        z, m = Z(X[i]), float(np.average(y[i], weights=w))
        zm = np.average(z, axis=0, weights=w)
        A = ((z - zm) * w[:, None]).T @ (z - zm) + L2 * np.eye(X.shape[1])
        b = np.linalg.solve(A, ((z - zm) * w[:, None]).T @ (y[i] - m))
        coef[k] = (m - float(b @ zm), b)
    lo, hi = float(y.min()), float(y.max())
    return lambda V: np.clip(np.stack([coef[k][0] + Z(V) @ coef[k][1] for k in range(ef.ACTION_DIM)], 1), lo, hi)


def dr(q, a, p, y):
    """Recompensa de cada ação em cada caso, duplamente robusta."""
    g = q.copy()
    i = np.arange(len(a))
    g[i, a] += (y - q[i, a]) / p
    return g


def dr_cruzado(cs: Sequence[Caso], alvo: int):
    """Notas do treino, com o modelo de cada caso ajustado sem a semente dele. ``alvo``: 4 recompensa, 5 custo."""
    M = matriz(cs)
    X, a, p, y = M[0], M[2], M[3], M[alvo]
    onde = partes(Counter(c.run for c in cs))
    f = np.array([onde[c.run] for c in cs])
    g = np.zeros((len(cs), ef.ACTION_DIM))
    for k in range(PARTES):
        i = f == k
        if i.any():
            g[i] = dr(ajustar(X[~i], a[~i], p[~i], y[~i])(X[i]), a[i], p[i], y[i])
    return g


# ---------------------------------------------------------------- técnicas
def escolher(notas, mask):
    return np.argmax(np.where(mask > 0.5, notas, -np.inf), 1)


def cortes(X):
    out = []
    for j in range(X.shape[1]):
        for t in np.unique(np.quantile(X[:, j], np.arange(0.1, 0.95, 0.1))):
            if 0 < (X[:, j] <= t).sum() < len(X):
                out.append((j, float(t)))
    return out


def arvore(X, notas, mask):
    """Árvore de até 2 níveis com a maior soma de notas (busca completa)."""
    n, minimo = len(X), max(1, int(np.ceil(FOLHA_MINIMA * len(X))))
    ok = mask.min(0) > 0.5
    N = np.where(ok, notas, -1e6)
    cs = cortes(X)
    S = np.stack([X[:, j] <= t for j, t in cs], 1).astype(float) if cs else np.zeros((n, 0))

    def folha(m):
        s = m @ N
        return float(s.max()), int(s.argmax())

    def melhor(m):                                   # melhor subárvore de 1 nível dentro da máscara
        v, k = folha(m)
        best = (v, k)
        if S.shape[1]:
            ne = (S * m[:, None]).sum(0)
            esq = (S * m[:, None]).T @ N
            tot = m @ N
            val = esq.max(1) + (tot - esq).max(1)
            val[(ne < minimo) | (m.sum() - ne < minimo)] = -np.inf
            j = int(val.argmax())
            if val[j] > v + 1e-9:
                best = (float(val[j]), (cs[j], int(esq[j].argmax()), int((tot - esq[j]).argmax())))
        return best

    top = melhor(np.ones(n))
    for j, c in enumerate(cs):
        m = S[:, j]
        if minimo <= m.sum() <= n - minimo:
            e, d = melhor(m), melhor(1 - m)
            if e[0] + d[0] > top[0] + 1e-9:
                top = (e[0] + d[0], (c, e[1], d[1]))
    return top[1]


def aplicar_arvore(no, X):
    if isinstance(no, int):
        return np.full(len(X), no)
    (j, t), e, d = no
    i = X[:, j] <= t
    return np.where(i, aplicar_arvore(e, X), aplicar_arvore(d, X))


def descrever(no) -> object:
    if isinstance(no, int):
        return ("manter as duas", "segurar a primeira", "segurar a segunda", "segurar as duas")[no]
    (j, t), e, d = no
    return {"pergunta": f"{ef.OBS_FEATURES[j]} <= {t:.4g}", "sim": descrever(e), "nao": descrever(d)}


def treinar(cs: Sequence[Caso]) -> Dict[str, Dict]:
    """As três políticas aprendidas do registro, com o menor multiplicador de custo que respeita o limite."""
    X, mask, a, p, r, c = matriz(cs)
    gr, gc = dr_cruzado(cs, 4), dr_cruzado(cs, 5)
    qr, qc = ajustar(X, a, p, r), ajustar(X, a, p, c)
    i = np.arange(len(cs))
    n1 = np.array([k.ctx.n1_choice for k in cs])
    limite = max(CFG.cost_limit, float(gc[i, n1].mean()))
    out: Dict[str, Dict] = {}

    def fixa(lam):
        k = int(escolher((gr - lam * gc).mean(0)[None], mask.min(0)[None])[0])
        return (lambda V, M: np.full(len(V), k)), descrever(k)

    def arv(lam):
        no = arvore(X, gr - lam * gc, mask)
        return (lambda V, M: aplicar_arvore(no, V)), descrever(no)

    def lin(lam):
        return (lambda V, M: escolher(qr(V) - lam * qc(V), M)), "regressão linear por ação"

    for nome, faz in (("fixa", fixa), ("arvore", arv), ("linucb", lin)):
        for lam in MULTIPLICADORES:
            pol, texto = faz(lam)
            custo = float(gc[i, pol(X, mask)].mean())
            if custo <= limite:
                break
        out[nome] = {"politica": pol, "descricao": texto, "multiplicador": lam, "custo_treino": custo, "limite": limite}
    return out


def mappo_da_parte(pasta: Path, familia: str):
    """A política escolhida pela seleção e todas as sementes: funções (casos) -> ação gulosa."""
    from cardl.marl.mappo import MAPPO
    from cardl.marl.train_familias import DIMS
    e = json.loads((pasta / "selection.json").read_text(encoding="utf-8"))["families"][familia]

    def faz(arq):
        ag = MAPPO.load(str(arq), expected=DIMS)
        return lambda cs: np.array([int(np.argmax(ag.probabilities(k.obs, k.mask))) for k in cs])

    pastas = sorted((pasta / familia).glob("mappo_seed*"))
    if len(pastas) != len(e.get("candidates") or []):
        raise SystemExit(f"{pasta}: treino incompleto")
    todas = {q.name[10:]: faz(q / "actor_critic.pt") for q in pastas}
    sel = e.get("selected")
    return (todas[str(sel["seed"])] if sel else lambda cs: np.array([k.ctx.n1_choice for k in cs])), todas, \
        (sel or {}).get("seed")


# ---------------------------------------------------------------- comparação
def intervalo(d: np.ndarray, runs: np.ndarray, nivel: float) -> List[float]:
    """Intervalo da média por conflito, reamostrando execuções inteiras."""
    u = np.unique(runs)
    s = np.array([d[runs == k].sum() for k in u])
    n = np.array([(runs == k).sum() for k in u], float)
    j = np.random.default_rng(SEMENTE).integers(len(u), size=(AMOSTRAS, len(u)))
    m = s[j].sum(1) / n[j].sum(1)
    return [float(x) for x in np.quantile(m, [(1 - nivel) / 2, 1 - (1 - nivel) / 2])]


def snips(pi, a, p, y) -> float:
    w = (pi == a) / p
    return float((w * y).sum() / w.sum()) if w.sum() > 0 else float("nan")


def comparar(transicoes, familia: str, out: Path) -> Dict:
    cs = casos(transicoes, familia)
    onde = partes(Counter(c.run for c in cs))
    f, runs = np.array([onde[c.run] for c in cs]), np.array([c.run for c in cs])
    X, mask, a, p, r, c = matriz(cs)
    i = np.arange(len(cs))
    gr, gc = np.zeros((len(cs), ef.ACTION_DIM)), np.zeros((len(cs), ef.ACTION_DIM))
    esc = {k: np.zeros(len(cs), int) for k in ("rdl_n1", "fixa", "mappo", "arvore", "linucb")}
    sementes: Dict[str, np.ndarray] = {}
    detalhe = []
    for k in range(PARTES):
        te, tr = f == k, f != k
        if not te.any():
            continue
        treino, teste = [x for x, t in zip(cs, tr) if t], [x for x, t in zip(cs, te) if t]
        gr[te] = dr(ajustar(X[tr], a[tr], p[tr], r[tr])(X[te]), a[te], p[te], r[te])
        gc[te] = dr(ajustar(X[tr], a[tr], p[tr], c[tr])(X[te]), a[te], p[te], c[te])
        esc["rdl_n1"][te] = [x.ctx.n1_choice for x in teste]
        pols = treinar(treino)
        for nome, d in pols.items():
            esc[nome][te] = d["politica"](X[te], mask[te])
        escolhida, todas, semente = mappo_da_parte(out / familia / f"mappo{k}", familia)
        esc["mappo"][te] = escolhida(teste)
        for s, fn in todas.items():
            sementes.setdefault(s, np.zeros(len(cs), int))[te] = fn(teste)
        detalhe.append({"parte": k, "treino": int(tr.sum()), "teste": int(te.sum()), "mappo_semente": semente,
                        "execucoes_teste": sorted(set(runs[te])),
                        **{n: {q: v for q, v in d.items() if q != "politica"} for n, d in pols.items()}})
    limite = max(CFG.cost_limit, float(gc[i, esc["rdl_n1"]].mean()))
    valor = {n: {"recompensa": float(gr[i, e].mean()), "ic95": intervalo(gr[i, e], runs, 0.95),
                 "snips": snips(e, a, p, r), "custo": float(gc[i, e].mean()),
                 "acoes": {str(k): int(v) for k, v in sorted(Counter(e.tolist()).items())}} for n, e in esc.items()}
    vs = {s: float(gr[i, e].mean()) for s, e in sorted(sementes.items())}

    def par(x, y, nivel):
        d = gr[i, esc[x]] - gr[i, esc[y]]
        lo, hi = intervalo(d, runs, nivel)
        ds = valor[x]["snips"] - valor[y]["snips"]
        if lo > 0 and ds > 0 and valor[x]["custo"] <= limite:
            v = "melhor"
        else:
            v = "pior" if hi < 0 else "sem diferença detectada"
        return {"diferenca": float(d.mean()), "ic": [lo, hi], "nivel": nivel, "snips": ds, "veredito": v,
                "decisoes_diferentes": int((esc[x] != esc[y]).sum())}

    return {"casos": len(cs), "execucoes": len(set(runs)), "limite_custo": limite, "politicas": valor,
            "mappo_por_semente": vs, "partes": detalhe,
            "principais": {f"{t}_x_mappo": par(t, "mappo", 0.9875) for t in ("arvore", "linucb")},
            "contra_fixa": {f"{t}_x_fixa": par(t, "fixa", 0.95) for t in ("arvore", "linucb", "mappo")},
            "contra_rdl_n1": {f"{t}_x_rdl_n1": par(t, "rdl_n1", 0.95) for t in ("fixa", "mappo", "arvore", "linucb")}}


def ler(p: Path) -> List[Dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8")]


def dividir(dados: Path, out: Path) -> None:
    """Grava os dados de treino de cada parte, sem nenhuma execução da parte avaliada."""
    T, H = ler(dados / "transicoes.jsonl"), ler(dados / "handovers.jsonl")
    for fam in FAMILIAS:
        onde = partes(Counter(c.run for c in casos(T, fam)))
        for k in range(PARTES):
            fora = {re.search(r"seed(\d+)", r).group(1) for r, q in onde.items() if q == k}
            fica = lambda r: re.search(r"seed(\d+)", r["run_id"]).group(1) not in fora  # noqa: E731
            d = out / fam / f"parte{k}"
            d.mkdir(parents=True, exist_ok=True)
            for nome, linhas in (("transicoes.jsonl", T), ("handovers.jsonl", H)):
                (d / nome).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in linhas if fica(x)),
                                      encoding="utf-8")
            print(fam, k, "sementes avaliadas", sorted(fora), "transições de treino", sum(map(fica, T)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("passo", choices=("dividir", "comparar"))
    ap.add_argument("--dados", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    if a.passo == "dividir":
        dividir(Path(a.dados), Path(a.out))
        return 0
    from cardl.marl.train_familias import sha256_file
    T = ler(Path(a.dados) / "transicoes.jsonl")
    res = {"criterio": "experiments/tecnicas_n2/criterio.md", "publication_eligible": False,
           "transicoes_sha256": sha256_file(Path(a.dados) / "transicoes.jsonl"),
           "familias": {fam: comparar(T, fam, Path(a.out)) for fam in FAMILIAS}}
    texto = json.dumps(res, indent=1, ensure_ascii=False)
    Path(a.json).write_text(texto + "\n", encoding="utf-8") if a.json else print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

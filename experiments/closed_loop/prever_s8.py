# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Previsão do teste do S8 no RIC real com três braços (pré-registro 15 da Fase 1), feita antes das execuções.

Usa o modelo de célula da docs/05 §8 com os valores medidos no NORI v3.00 (3,7 Mb/s por ponto de PRB; um UE não passa de
40 % dos PRBs) e as quatro xApps do S8 com os parâmetros de fábrica. Serve para escolher as cargas e para registrar o que
se espera de cada braço. É cálculo, não é evidência de RAN.

  python experiments/closed_loop/prever_s8.py --selecao experiments/training_celula/selection.json [--out saida.json]
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

F2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F2))

from cardl.marl.env_celula import CELULA_V3, CellCapEnv, CellConfig  # noqa: E402
from cardl.marl.mappo import MAPPO  # noqa: E402
from cardl.marl.train import greedy_policy, references  # noqa: E402

EFICIENCIA, LIMITE_POR_UE_PCT = 3.7, 40.0


class S8(CellCapEnv):
    """Uma célula do S8 (a outra fica vazia de decisões para a conta): carga fixa, sem sorteio."""

    def __init__(self, ues_embb, embb_mbps, urllc_mbps):
        super().__init__(CellConfig(demand_noise=0.0, load_change_probability=0.0))
        self.carga = (ues_embb, float(embb_mbps), float(urllc_mbps))

    def _draw_xapps(self):
        from src.greenran.ranslicer_greenran import RanSlicer
        from src.xapps.proprias import EmbbThroughput, IsacRadar, QSlice
        from cardl.marl.env_celula import _NoTransport
        return [c(transport=_NoTransport()) for c in (RanSlicer, IsacRadar, QSlice, EmbbThroughput)]

    def reset(self, seed=None):
        super().reset(seed)
        n, embb, urllc = self.carga
        for r in self.regime:
            r.update(eff=EFICIENCIA, other=True, limit=[min(100.0, n * LIMITE_POR_UE_PCT), LIMITE_POR_UE_PCT], util=0.85,
                     free=2.0, full=3.5, ro_at=2, offered=[embb, urllc], demand=[embb, urllc], xapps=self._draw_xapps())
        self._measure(empty=True)
        self._make_proposals()


class ComRoteador:
    """Como no RIC: a disputa simples e isolada fica na RDL-N1; a que se repete em até 5 s sobe à RDL-N2."""

    def __init__(self, politica, n1):
        self.politica, self.n1, self.ultima = politica, n1, None

    def __call__(self, env):
        if not env.contested(0):
            return self.n1(env)
        recente = self.ultima is not None and env.t - self.ultima <= 5
        self.ultima = env.t
        return (self.politica if recente else self.n1)(env)


def roda(politica, carga, n1=None):
    politica = ComRoteador(politica, n1) if n1 is not None else politica
    env = S8(*carga)
    env.reset(0)
    tetos, notas, vazao, disputas, done = Counter(), [], [], 0, False
    while not done:
        disputas += int(env.contested(0) and env.in_force[0] is not None)
        done = env.step(politica(env))[3]
        if env.t > 2:                                     # como na medida: do segundo 2 ao fim
            tetos[f"{env.caps[0]:g}"] += 1
            notas.append(env.score(0, env.caps[0]))
            vazao.append(env.throughput(0, env.caps[0]))
    n = len(notas)
    return {"satisfacao_ponderada": round(sum(notas) / n, 3), "embb_mbps": round(sum(v[0] for v in vazao) / n, 1),
            "urllc_mbps": round(sum(v[1] for v in vazao) / n, 1), "segundos_por_teto": dict(tetos), "disputas": disputas}


def roteado(braco, bracos):
    return bracos["B3"] if braco.startswith("N12") else None


def varredura(bracos, margem=0.02):
    """Em quantas cargas cada braço fica à frente do outro por mais de ``margem`` de satisfação ponderada."""
    notas = {}
    for n in (1, 2, 3):
        for embb in (50, 100, 150, 200, 300, 450):
            for urllc in (30, 60, 100, 150, 200, 300):
                notas[f"{n}x{embb / n:g}+{urllc}"] = {b: roda(p, (n, embb, urllc), roteado(b, bracos))["satisfacao_ponderada"]
                                                      for b, p in bracos.items()}
    out = {"cargas": len(notas), "margem": margem,
           "media": {b: round(sum(v[b] for v in notas.values()) / len(notas), 3) for b in bracos}}
    for x, y in (("N12", "B3"), ("N12R", "B3"), ("N12", "N12R")):
        d = {c: round(v[x] - v[y], 3) for c, v in notas.items()}
        melhor, pior = max(d, key=d.get), min(d, key=d.get)
        out[f"{x} contra {y}"] = {"melhor": sum(v > margem for v in d.values()), "pior": sum(v < -margem for v in d.values()),
                                  "maior_ganho": {melhor: d[melhor]}, "maior_perda": {pior: d[pior]}}
    return {**out, "notas": notas}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selecao", required=True)
    ap.add_argument("--cargas", nargs="+", default=["1x300+300"], help="<UEs eMBB>x<Mb/s de cada>+<Mb/s da URLLC>")
    ap.add_argument("--varredura", action="store_true", help="resume 1 a 3 UEs eMBB, 50 a 450 Mb/s no total, URLLC 30 a 300")
    ap.add_argument("--out")
    a = ap.parse_args()
    sel = json.loads(Path(a.selecao).read_text(encoding="utf-8"))["selected"]
    refs = references(CELULA_V3)
    bracos = {"B3": refs["B3"], "N12R": refs["REGRA_KPM"], "N12": greedy_policy(MAPPO.load(str(F2 / sel["checkpoint"]))),
              "limite": refs["LIMITE"]}
    out = {"modelo": sel["sha256"][:8], "eficiencia_mbps_por_pct": EFICIENCIA, "limite_por_ue_pct": LIMITE_POR_UE_PCT,
           "publication_eligible": False, "cargas": {}}
    for txt in a.cargas:
        n, resto = txt.split("x")
        cada, urllc = map(float, resto.split("+"))
        out["cargas"][txt] = {b: roda(p, (int(n), int(n) * cada, urllc), roteado(b, bracos)) for b, p in bracos.items()}
        print(txt, *(f"{b}: {r['satisfacao_ponderada']:.3f} {r['embb_mbps']:g}/{r['urllc_mbps']:g} {r['segundos_por_teto']}"
                     for b, r in out["cargas"][txt].items()), sep="\n   ")
    if a.varredura:
        out["varredura"] = varredura(bracos)
        print(json.dumps(out["varredura"], ensure_ascii=False, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

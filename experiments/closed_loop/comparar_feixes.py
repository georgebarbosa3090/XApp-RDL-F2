# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Critério de aceitação do treino com feixes e com as vazões já medidas (``CELULA_V4``, docs/05 §10), fixado antes do
treino.

Teste em 1.000 episódios nunca vistos, duas vezes: no ambiente do treino (metade das células com as fatias em feixes
diferentes) e só com células em feixes diferentes. Modelo, B0–B3, as duas regras fixas e o limite superior jogam os
mesmos episódios. Diferenças pareadas por episódio, com IC 95 % por reamostragem. ``--ensaio`` usa as sementes de
ensaio da rodada e não conta para o critério.

Rodadas (``--rodada``), cada uma com sementes que a anterior não usou:
- 1 (2026-12-17, reprovada): teste 9301–10300, ensaio 7201–7400; itens 1 a 3 abaixo;
- 2: teste 11301–12300, ensaio 7401–7600; itens 1 a 4.

Aprovado para um teste no RIC real só se:
1. violação evitável <= 5 % nos dois testes;
2. no ambiente do treino, recompensa acima da RDL-N1 (B3) e da regra em uso (``REGRA_MEDIDA``), com o IC 95 % da
   diferença todo acima de zero;
3. só com feixes, não pior que a regra em uso: limite inferior do IC 95 % da diferença acima de −0,3 por episódio, e
   violação evitável não maior que a dela. A margem é cerca de 1,3 % da recompensa da regra só com feixes e 1,5 vez a
   meia largura esperada do IC com 1.000 episódios (desvio-padrão da diferença pareada perto de 3 no ensaio);
4. (rodada 2) também no ambiente do treino, violação evitável não maior que a da regra em uso.

  python experiments/closed_loop/comparar_feixes.py --rodada 2 --selecao <selection.json> [--ensaio] [--out saida.json]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

F2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F2))

from cardl.marl.env_feixes import CELULA_V4, BeamConfig  # noqa: E402
from cardl.marl.mappo import MAPPO, MappoConfig  # noqa: E402
from cardl.marl.train import evaluate, greedy_policy, references  # noqa: E402

RODADAS = {1: {"teste": list(range(9301, 10301)), "ensaio": list(range(7201, 7401)), "violacao_no_treino": False},
           2: {"teste": list(range(11301, 12301)), "ensaio": list(range(7401, 7601)), "violacao_no_treino": True}}
MARGEM = 0.3                                               # não inferioridade só com feixes, por episódio
AMBIENTES = {"treino": BeamConfig(), "so_feixes": BeamConfig(beams_probability=1.0)}


def por_episodio(policy, sementes, cfg):
    rows = []
    for seed in sementes:
        env = cfg.make(seed)
        env.reset(seed=seed)
        total, done = 0.0, False
        while not done:
            _, r, _, done, _ = env.step(policy(env))
            total += r
        rows.append(total)
    return np.array(rows)


def teste(modelo, sementes, cfg):
    politicas = lambda: {"MODELO": greedy_policy(modelo), **references(CELULA_V4)}  # noqa: E731  (regra com memória nova)
    metricas = {n: {k: round(v, 4) for k, v in evaluate(p, sementes, cfg).items()} for n, p in politicas().items()}
    ganho, rng, ps = {}, np.random.default_rng(0), politicas()
    base = por_episodio(ps["MODELO"], sementes, cfg)
    for ref in ("B3", "REGRA_KPM", "REGRA_MEDIDA", "LIMITE"):
        d = base - por_episodio(ps[ref], sementes, cfg)
        boot = rng.choice(d, size=(10_000, len(d))).mean(axis=1)
        ganho[ref] = {"media": round(float(d.mean()), 4), "ic95": [round(float(x), 4) for x in np.percentile(boot, [2.5, 97.5])]}
    return {"metricas": metricas, "diferenca_do_modelo": ganho}


def criterio(r, rodada=1):
    limite = MappoConfig().cost_limit
    t, f = r["treino"], r["so_feixes"]
    extra = {"treino_violacao_nao_maior": (t["metricas"]["MODELO"]["critical_sla_violation_rate"]
                                           <= t["metricas"]["REGRA_MEDIDA"]["critical_sla_violation_rate"])}
    return {**(extra if RODADAS[rodada]["violacao_no_treino"] else {}),
        "violacao_ate_5pct": all(x["metricas"]["MODELO"]["critical_sla_violation_rate"] <= limite for x in (t, f)),
        "acima_da_rdl_n1": t["diferenca_do_modelo"]["B3"]["ic95"][0] > 0,
        "acima_da_regra_em_uso": t["diferenca_do_modelo"]["REGRA_MEDIDA"]["ic95"][0] > 0,
        "feixes_nao_pior_que_a_regra": f["diferenca_do_modelo"]["REGRA_MEDIDA"]["ic95"][0] > -MARGEM,
        "feixes_violacao_nao_maior": (f["metricas"]["MODELO"]["critical_sla_violation_rate"]
                                      <= f["metricas"]["REGRA_MEDIDA"]["critical_sla_violation_rate"]),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rodada", type=int, choices=sorted(RODADAS), required=True)
    ap.add_argument("--selecao", help="selection.json do cardl.marl.select")
    ap.add_argument("--checkpoint", help="no ensaio, um checkpoint qualquer no lugar da seleção")
    ap.add_argument("--ensaio", action="store_true", help="sementes de ensaio; o resultado não conta para o critério")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.checkpoint and not a.ensaio:
        ap.error("--checkpoint só no ensaio; o critério usa o modelo selecionado")
    if a.checkpoint:
        ckpt = Path(a.checkpoint)
    else:
        sel = json.loads(Path(a.selecao).read_text(encoding="utf-8"))["selected"]
        if sel is None:
            print("nenhum modelo elegível: a regra em uso continua decidindo")
            return
        ckpt = Path(sel["checkpoint"])
        ckpt = ckpt if ckpt.is_absolute() else F2 / ckpt
    modelo = MAPPO.load(str(ckpt))
    if modelo.interface != CELULA_V4:
        raise SystemExit(f"{ckpt}: interface {modelo.interface!r}, esperado {CELULA_V4!r}")
    sementes = RODADAS[a.rodada]["ensaio" if a.ensaio else "teste"]
    r = {nome: teste(modelo, sementes, cfg) for nome, cfg in AMBIENTES.items()}
    out = {"schema": "xapp-rdl-f2/comparacao-feixes/v1", "rodada": a.rodada, "ensaio": a.ensaio, "sementes": [sementes[0], sementes[-1]],
           "checkpoint": ckpt.relative_to(F2).as_posix() if ckpt.is_relative_to(F2) else ckpt.name,
           "checkpoint_sha256": hashlib.sha256(ckpt.read_bytes()).hexdigest(), "margem_feixes": MARGEM, **r, "criterio": criterio(r, a.rodada)}
    out["aprovado"] = not a.ensaio and all(out["criterio"].values())
    texto = json.dumps(out, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(texto + "\n", encoding="utf-8")
    print(json.dumps({"criterio": out["criterio"], "aprovado": out["aprovado"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

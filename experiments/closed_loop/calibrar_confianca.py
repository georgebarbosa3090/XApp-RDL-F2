# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""Calibra a confiança do modelo da família A, comparada com o limiar de 0,5 no motor (docs/05 §10).

O motor só usa a ação do modelo se a probabilidade dela for pelo menos ``min_confidence`` (0,5); senão, decide a RDL-N1.
Essa probabilidade nunca foi conferida: um modelo que diz 0,9 deveria acertar em cerca de 90 % das vezes.

**Acerto:** nas disputas em que a escolha importa (opções com satisfação diferente em mais de 0,02), a ação fica a menos
de 0,02 da melhor opção da janela, a mesma medida de ``comparar_celula.py``. Os estados são os da trajetória do próprio
motor (modelo com a reserva da RDL-N1), na ordem canônica das candidatas.

**Calibração por temperatura** (Guo et al., 2017): divide os logits por ``T``. A ação escolhida não muda; só a
probabilidade, e com ela quais decisões passam do limiar. ``T`` é escolhido nos episódios de validação 8001–8100,
minimizando a log-verossimilhança negativa do acerto (``−log Σ p_T`` das ações certas), numa grade de 0,25 a 8.
A medida é o erro de calibração esperado (ECE, 10 faixas) nos episódios de teste 11201–11400, antes e depois.

Também mostra, com o limiar de 0,5, quantas decisões vão à RDL-N1 e quanto acertam o modelo e a RDL-N1 nelas.

  python experiments/closed_loop/calibrar_confianca.py --out experiments/training_celula/calibracao_confianca.json
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

F2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F2))

from cardl.marl.baselines import BASELINES  # noqa: E402
from cardl.marl.env import N_AGENTS, SLOTS, canonical_order  # noqa: E402
from cardl.marl.env_celula import CellConfig  # noqa: E402
from cardl.marl.mappo import MAPPO  # noqa: E402
from cardl.marl.train import greedy_policy  # noqa: E402

VALIDACAO, TESTE = list(range(8001, 8101)), list(range(11201, 11401))
GRADE = np.exp(np.linspace(np.log(0.25), np.log(8.0), 61))


def amostras(modelo, sementes):
    """(logits, máscara, certas, escolha do modelo, a RDL-N1 acertaria) de cada disputa em que a escolha importa."""
    out = []
    for seed in sementes:
        env, motor = CellConfig().make(seed), greedy_policy(modelo)
        env.reset(seed=seed)
        done = False
        while not done:
            n1 = BASELINES["B3"](env)
            for a in range(N_AGENTS):
                if not env.contested(a):
                    continue
                opts = env.options(a)
                notas = {k: env.score(a, v) for k, v in opts.items()}
                if max(notas.values()) - min(notas.values()) <= 0.02:
                    continue
                order = canonical_order(env.proposals[a])
                mask = env.action_mask(a)
                mask[:len(order)] = mask[:SLOTS][order]
                obs = env.motor_obs(a, [env.proposals[a][i] for i in order])
                with torch.no_grad():
                    logits = modelo.actor.net(torch.as_tensor(obs[None], dtype=torch.float32))[0].numpy().astype(np.float64)
                real = [order[k] if k < SLOTS and k < len(order) else SLOTS for k in range(len(mask))]
                melhor = max(notas.values())
                certas = np.array([mask[k] > 0.5 and notas.get(real[k], -1.0) >= melhor - 0.02 for k in range(len(mask))])
                out.append((logits, mask > 0.5, certas, notas.get(n1[a], -1.0) >= melhor - 0.02))
            done = env.step(motor(env))[3]
    return out


def probs(logits, mask, T):
    z = np.where(mask, logits / T, -np.inf)
    z = z - z.max()
    e = np.exp(z)
    return e / e.sum()


def nll(dados, T):
    return float(-np.mean([np.log(max(1e-12, probs(l, m, T)[c].sum())) for l, m, c, _ in dados]))


def ece(dados, T, faixas=10):
    conf = np.array([probs(l, m, T).max() for l, m, c, _ in dados])
    acerto = np.array([c[int(np.argmax(probs(l, m, T)))] for l, m, c, _ in dados], dtype=float)
    lim = np.linspace(0, 1, faixas + 1)
    tab, total = [], 0.0
    for i in range(faixas):
        sel = (conf > lim[i]) & (conf <= lim[i + 1]) if i else (conf <= lim[1])
        if sel.any():
            total += sel.mean() * abs(acerto[sel].mean() - conf[sel].mean())
            tab.append({"faixa": [round(lim[i], 1), round(lim[i + 1], 1)], "n": int(sel.sum()),
                        "confianca_media": round(float(conf[sel].mean()), 3), "acerto": round(float(acerto[sel].mean()), 3)})
    return round(float(total), 4), tab


def no_limiar(dados, T, limiar=0.5):
    """Com o limiar, parcela que vai à RDL-N1 e acerto do modelo e da RDL-N1 nessas e nas demais."""
    p = [probs(l, m, T) for l, m, c, _ in dados]
    vai = np.array([q.max() < limiar for q in p])
    mod = np.array([c[int(np.argmax(q))] for q, (_, _, c, _) in zip(p, dados)], dtype=float)
    n1 = np.array([x for *_, x in dados], dtype=float)
    r = lambda v, s: round(float(v[s].mean()), 3) if s.any() else None
    return {"para_rdl_n1": round(float(vai.mean()), 4), "acerto_modelo_onde_vai_a_n1": r(mod, vai),
            "acerto_n1_onde_vai_a_n1": r(n1, vai), "acerto_modelo_onde_fica": r(mod, ~vai),
            "acerto_do_motor": round(float(np.where(vai, n1, mod).mean()), 4)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selecao", default="experiments/training_celula/selection.json")
    ap.add_argument("--validacao", type=int, default=len(VALIDACAO))
    ap.add_argument("--teste", type=int, default=len(TESTE))
    ap.add_argument("--out")
    a = ap.parse_args()
    sel = json.loads((F2 / a.selecao).read_text(encoding="utf-8"))["selected"]
    ckpt = Path(sel["checkpoint"])
    modelo = MAPPO.load(str(ckpt if ckpt.is_absolute() else F2 / ckpt))
    val, tst = amostras(modelo, VALIDACAO[:a.validacao]), amostras(modelo, TESTE[:a.teste])
    T = float(min(GRADE, key=lambda t: nll(val, t)))
    antes, depois = ece(tst, 1.0), ece(tst, T)
    out = {"modelo": sel, "disputas": {"validacao": len(val), "teste": len(tst)},
           "temperatura": round(T, 4), "nll_validacao": {"T=1": round(nll(val, 1.0), 4), "T": round(nll(val, T), 4)},
           "ece_teste": {"antes": antes[0], "depois": depois[0]},
           "confiabilidade_teste": {"antes": antes[1], "depois": depois[1]},
           "limiar_0_5_teste": {"antes": no_limiar(tst, 1.0), "depois": no_limiar(tst, T)},
           "uso": f"CARDL_TEMPERATURE={round(T, 4)}", "publication_eligible": False}
    if a.out:
        (F2 / a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

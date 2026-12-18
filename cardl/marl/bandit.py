# Autor: George Barbosa
# Software próprio do projeto RDL-N2 (Fase 2). Licença: Apache-2.0 (ver LICENSE).
"""
Bandido contextual (LinUCB) para a família A, no mesmo ambiente do MAPPO (docs/05 §10).

Cada disputa de teto é tratada como uma decisão de um passo: o bandido vê a observação do agente na janela, escolhe uma
das ações admissíveis e aprende só com a recompensa daquela janela. Não há horizonte: nenhum valor futuro, nenhum
crítico. Se ele alcançar o MAPPO, o horizonte temporal do MAPPO não está compensando.

Tudo o mais é igual ao MAPPO por agente (``MappoConfig.per_agent``): a mesma observação e máscara do motor, o mesmo
sinal por célula (satisfação descontada da melhor possível, menos a troca de teto), o mesmo custo do CMDP (violação
evitável) com o multiplicador de Lagrange pelo mesmo limite e o mesmo passo da ascensão dual, e aprendizado só nos
passos com mais de uma ação admissível.

LinUCB com braços disjuntos (Li et al., 2010): por ação ``a``, ``A_a = I + Σ x xᵀ``, ``b_a`` da recompensa e ``c_a`` do
custo. Escolha ``argmax θ_aᵀx − λ φ_aᵀx + α √(xᵀ A_a⁻¹ x)``; na avaliação, sem o bônus (gulosa). ``α`` = 0,5, fixado
antes do treino.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np


@dataclass
class LinUCBConfig:
    alpha: float = 0.5
    cost_limit: float = 0.05          # os mesmos do MappoConfig
    lr_lagrange: float = 0.05
    lagrange_init: float = 0.5


class LinUCB:
    def __init__(self, obs_dim: int, actions: int, config: Optional[LinUCBConfig] = None):
        self.cfg = config or LinUCBConfig()
        self.d = obs_dim + 1                                   # + termo constante
        self.actions = actions
        self.A_inv = np.stack([np.eye(self.d) for _ in range(actions)])
        self.b = np.zeros((actions, self.d))
        self.c = np.zeros((actions, self.d))
        self.n = np.zeros(actions, dtype=np.int64)
        self.lagrange = float(self.cfg.lagrange_init)
        self.interface: Optional[str] = None
        self.temperature = 1.0

    def _x(self, obs: np.ndarray) -> np.ndarray:
        return np.append(np.asarray(obs, dtype=np.float64), 1.0)

    def scores(self, obs: np.ndarray, mask: np.ndarray, explore: bool) -> np.ndarray:
        x = self._x(obs)
        theta = np.einsum("aij,aj->ai", self.A_inv, self.b)
        phi = np.einsum("aij,aj->ai", self.A_inv, self.c)
        s = theta @ x - self.lagrange * (phi @ x)
        if explore:
            s = s + self.cfg.alpha * np.sqrt(np.einsum("i,aij,j->a", x, self.A_inv, x))
        return np.where(np.asarray(mask) > 0.5, s, -np.inf)

    def act(self, obs: List[np.ndarray], masks: List[np.ndarray], greedy: bool = False) -> Tuple[List[int], List[float]]:
        return [int(np.argmax(self.scores(o, m, explore=not greedy))) for o, m in zip(obs, masks)], [0.0] * len(obs)

    def update_one(self, obs: np.ndarray, action: int, reward: float, cost: float) -> None:
        x = self._x(obs)
        Ai = self.A_inv[action]
        Ax = Ai @ x
        self.A_inv[action] = Ai - np.outer(Ax, Ax) / (1.0 + x @ Ax)          # Sherman–Morrison
        self.b[action] += reward * x
        self.c[action] += cost * x
        self.n[action] += 1

    def dual_step(self, mean_cost: float) -> None:
        self.lagrange = max(0.0, self.lagrange + self.cfg.lr_lagrange * (mean_cost - self.cfg.cost_limit))

    def save(self, path: str, extra: dict) -> str:
        np.savez(path, A_inv=self.A_inv, b=self.b, c=self.c, n=self.n, lagrange=self.lagrange,
                 config=json.dumps(asdict(self.cfg)), interface=self.interface or "", extra=json.dumps(extra))
        p = Path(path if path.endswith(".npz") else path + ".npz")
        return hashlib.sha256(p.read_bytes()).hexdigest()

    @classmethod
    def load(cls, path: str) -> "LinUCB":
        z = np.load(path, allow_pickle=False)
        agent = cls(z["A_inv"].shape[1] - 1, z["A_inv"].shape[0], LinUCBConfig(**json.loads(str(z["config"]))))
        agent.A_inv, agent.b, agent.c, agent.n = z["A_inv"], z["b"], z["c"], z["n"]
        agent.lagrange, agent.interface = float(z["lagrange"]), str(z["interface"]) or None
        return agent

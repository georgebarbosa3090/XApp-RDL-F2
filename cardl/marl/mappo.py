"""
MAPPO com restrição (CMDP, multiplicador de Lagrange) e mascaramento de ações.

- Ator compartilhado entre os agentes (a identidade do agente vai na observação).
- Crítico centralizado sobre o estado global (CTDE).
- Custo do CMDP: violação do SLA da fatia crítica; o multiplicador λ sobe enquanto o custo
  médio do episódio passa do limite e desce quando fica abaixo (ascensão dual projetada).
- Ações mascaradas (rejeitadas pelo Safety Guard da Fase 1) recebem logit −1e9.
- Dimensões (observação, estado global, ações, agentes) por ambiente (``Dims``); o padrão é o do ambiente
  calibrado de teto de PRB (família A, ``cardl/marl/env.py``), e o checkpoint grava as dimensões com que
  foi treinado.
"""

from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn

from cardl.marl.env import ACTION_DIM, GLOBAL_DIM, N_AGENTS, OBS_DIM
from cardl.marl.env_celula import CELULA_V3, DIMS_V3


@dataclass(frozen=True)
class Dims:
    obs: int = OBS_DIM
    global_: int = GLOBAL_DIM
    actions: int = ACTION_DIM
    agents: int = N_AGENTS

    def as_dict(self) -> Dict[str, int]:
        return {"obs": self.obs, "global": self.global_, "actions": self.actions, "agents": self.agents}

    @classmethod
    def from_dict(cls, d: Dict[str, int]) -> "Dims":
        return cls(obs=int(d["obs"]), global_=int(d["global"]), actions=int(d["actions"]), agents=int(d["agents"]))


def dims_of(interface: Optional[str]) -> Dims:
    """Dimensões do ator da família A em cada interface do motor."""
    return Dims.from_dict(DIMS_V3) if interface == CELULA_V3 else Dims()


@dataclass
class MappoConfig:
    hidden: int = 64
    lr_actor: float = 3e-4
    lr_critic: float = 1e-3
    gamma: float = 0.97
    gae_lambda: float = 0.95
    clip: float = 0.2
    epochs: int = 4
    minibatch: int = 256
    entropy: float = 0.01
    cost_limit: float = 0.05
    lr_lagrange: float = 0.05
    lagrange_init: float = 0.5
    # Agentes que não interferem um no outro (``CELULA_V3``): cada um com a própria recompensa e o próprio custo, e o
    # ator só aprende nos passos em que havia mais de uma ação admissível.
    per_agent: bool = False
    # IPPO (docs/05 §10): o mesmo treino com um crítico por agente que vê só a observação dele, no lugar do crítico
    # central sobre o estado global. Exige ``per_agent``. É a única peça trocada, para medir se o crítico central ajuda.
    ippo: bool = False


class Actor(nn.Module):
    def __init__(self, hidden: int, dims: Dims = Dims()):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(dims.obs, hidden), nn.Tanh(), nn.Linear(hidden, hidden), nn.Tanh(),
                                 nn.Linear(hidden, dims.actions))

    def dist(self, obs: torch.Tensor, mask: torch.Tensor) -> torch.distributions.Categorical:
        logits = self.net(obs)
        logits = torch.where(mask > 0.5, logits, torch.full_like(logits, -1e9))
        return torch.distributions.Categorical(logits=logits)


class Critic(nn.Module):
    def __init__(self, hidden: int, outputs: int = 2, dims: Dims = Dims(), inputs: Optional[int] = None):
        super().__init__()                     # saídas: valor da recompensa e do custo (por agente, com ``per_agent``)
        self.net = nn.Sequential(nn.Linear(inputs or dims.global_, hidden), nn.Tanh(), nn.Linear(hidden, hidden), nn.Tanh(),
                                 nn.Linear(hidden, outputs))

    def forward(self, state: torch.Tensor) -> torch.Tensor:
        return self.net(state)


class MAPPO:
    def __init__(self, config: MappoConfig, seed: int = 0, dims: Optional[Dims] = None):
        torch.manual_seed(seed)
        self.cfg = config
        self.dims = dims or Dims()
        self.actor = Actor(config.hidden, self.dims)
        if config.ippo and not config.per_agent:
            raise ValueError("IPPO exige per_agent: cada agente com a própria recompensa e o próprio custo")
        self.critic = (Critic(config.hidden, 2, dims=self.dims, inputs=self.dims.obs) if config.ippo
                       else Critic(config.hidden, 2 * self.dims.agents if config.per_agent else 2, dims=self.dims))
        self.opt_actor = torch.optim.Adam(self.actor.parameters(), lr=config.lr_actor)
        self.opt_critic = torch.optim.Adam(self.critic.parameters(), lr=config.lr_critic)
        self.lagrange = float(config.lagrange_init)
        # como observar e agir (``env.MOTOR_V2``, ``env_celula.CELULA_V3``); None: checkpoints antigos
        self.interface: Optional[str] = None
        # Temperatura da confiança (docs/05 §10): divide os logits só em ``probabilities``, que o motor compara com a
        # confiança mínima. Não muda a ação escolhida (o argmax) nem o treino. 1,0: sem calibração.
        self.temperature: float = 1.0

    # ---------------------------------------------------------------- inferência
    @torch.no_grad()
    def act(self, obs: List[np.ndarray], masks: List[np.ndarray], greedy: bool = False) -> Tuple[List[int], List[float]]:
        o = torch.as_tensor(np.stack(obs), dtype=torch.float32)
        m = torch.as_tensor(np.stack(masks), dtype=torch.float32)
        d = self.actor.dist(o, m)
        a = torch.argmax(d.probs, dim=-1) if greedy else d.sample()
        return a.tolist(), d.log_prob(a).tolist()

    @torch.no_grad()
    def probabilities(self, obs: np.ndarray, mask: np.ndarray) -> np.ndarray:
        o, m = torch.as_tensor(obs[None], dtype=torch.float32), torch.as_tensor(mask[None], dtype=torch.float32)
        if self.temperature == 1.0:
            return self.actor.dist(o, m).probs[0].numpy()
        logits = torch.where(m > 0.5, self.actor.net(o) / self.temperature, torch.full_like(m, -1e9))
        return torch.softmax(logits, dim=-1)[0].numpy()

    # ---------------------------------------------------------------- treino
    def update(self, batch: Dict[str, np.ndarray]) -> Dict[str, float]:
        cfg = self.cfg
        T = batch["reward"].shape[0]
        K = self.dims.agents if cfg.per_agent else 1           # sinais separados: um por agente, ou um do time
        crit_in, crit_next = (("obs", "next_obs") if cfg.ippo else ("state", "next_state"))
        with torch.no_grad():
            values = self.critic(torch.as_tensor(batch[crit_in], dtype=torch.float32)).numpy().reshape(T, K, 2)
            next_values = self.critic(torch.as_tensor(batch[crit_next], dtype=torch.float32)).numpy().reshape(T, K, 2)
        adv = np.zeros((T, K, 2), dtype=np.float32)
        last = np.zeros((K, 2), dtype=np.float32)
        signals = np.stack([batch["reward"].reshape(T, K), batch["cost"].reshape(T, K)], axis=2)
        for t in reversed(range(T)):
            nonterminal = 1.0 - batch["done"][t]
            delta = signals[t] + cfg.gamma * next_values[t] * nonterminal - values[t]
            last = delta + cfg.gamma * cfg.gae_lambda * nonterminal * last
            adv[t] = last
        returns = adv + values
        # Vantagem lagrangiana: recompensa menos λ × custo
        lag_adv = adv[:, :, 0] - self.lagrange * adv[:, :, 1]
        decides = batch["mask"].sum(axis=-1) > 1.5             # T × N: havia o que decidir
        ref = lag_adv[decides] if cfg.per_agent and decides.any() else lag_adv
        lag_adv = (lag_adv - ref.mean()) / (ref.std() + 1e-8)

        obs = torch.as_tensor(batch["obs"], dtype=torch.float32)          # T × N × OBS
        masks = torch.as_tensor(batch["mask"], dtype=torch.float32)
        actions = torch.as_tensor(batch["action"], dtype=torch.int64)
        old_logp = torch.as_tensor(batch["logp"], dtype=torch.float32)
        state = torch.as_tensor(batch[crit_in], dtype=torch.float32)   # T × N × OBS no IPPO
        ret = torch.as_tensor(returns.reshape(T, 2 * K), dtype=torch.float32)
        weight = torch.as_tensor(decides, dtype=torch.float32)
        adv_t = torch.as_tensor(lag_adv, dtype=torch.float32)

        idx = np.arange(T)
        stats = {"actor_loss": 0.0, "critic_loss": 0.0, "entropy": 0.0}
        for _ in range(cfg.epochs):
            np.random.shuffle(idx)
            for start in range(0, T, cfg.minibatch):
                mb = torch.as_tensor(idx[start:start + cfg.minibatch])
                d = self.actor.dist(obs[mb].reshape(-1, self.dims.obs), masks[mb].reshape(-1, masks.shape[-1]))
                logp = d.log_prob(actions[mb].reshape(-1)).reshape(-1, self.dims.agents)
                ratio = torch.exp(logp - old_logp[mb])
                a = adv_t[mb]                                  # minibatch × K, repetido entre os agentes se K = 1
                gain = torch.min(ratio * a, torch.clamp(ratio, 1 - cfg.clip, 1 + cfg.clip) * a)
                if cfg.per_agent:
                    w = weight[mb] / weight[mb].sum().clamp(min=1.0)
                    loss_actor, ent = -(gain * w).sum(), (d.entropy().reshape(-1, self.dims.agents) * w).sum()
                else:
                    loss_actor, ent = -gain.mean(), d.entropy().mean()
                self.opt_actor.zero_grad()
                (loss_actor - cfg.entropy * ent).backward()
                nn.utils.clip_grad_norm_(self.actor.parameters(), 0.5)
                self.opt_actor.step()

                loss_critic = ((self.critic(state[mb]).reshape(len(mb), -1) - ret[mb]) ** 2).mean()
                self.opt_critic.zero_grad()
                loss_critic.backward()
                nn.utils.clip_grad_norm_(self.critic.parameters(), 0.5)
                self.opt_critic.step()
                stats["actor_loss"] = float(loss_actor.detach())
                stats["critic_loss"] = float(loss_critic.detach())
                stats["entropy"] = float(ent.detach())

        # Ascensão dual: custo médio por passo contra o limite
        mean_cost = float(batch["cost"].mean())
        self.lagrange = max(0.0, self.lagrange + cfg.lr_lagrange * (mean_cost - cfg.cost_limit))
        stats["lagrange"] = self.lagrange
        stats["mean_cost"] = mean_cost
        return stats

    # ---------------------------------------------------------------- persistência
    def save(self, path: str, extra: Dict) -> None:
        torch.save({"actor": self.actor.state_dict(), "critic": self.critic.state_dict(),
                    "lagrange": self.lagrange, "config": asdict(self.cfg),
                    "dims": self.dims.as_dict(),
                    **({"interface": self.interface} if self.interface else {}),
                    **extra}, path)

    @classmethod
    def load(cls, path: str, expected: Optional[Dims] = None) -> "MAPPO":
        """Carrega o checkpoint com as dimensões gravadas nele, que têm de ser ``expected`` (padrão: as da família A
        para a interface gravada): um checkpoint de outro ambiente é recusado."""
        ckpt = torch.load(path, map_location="cpu", weights_only=False)
        dims = Dims.from_dict(ckpt["dims"])
        if dims != (expected or dims_of(ckpt.get("interface"))):
            raise ValueError(f"checkpoint incompatível com o ambiente esperado: {ckpt['dims']}")
        agent = cls(MappoConfig(**ckpt["config"]), dims=dims)
        agent.actor.load_state_dict(ckpt["actor"])
        agent.critic.load_state_dict(ckpt["critic"])
        agent.lagrange = float(ckpt["lagrange"])
        agent.interface = ckpt.get("interface")
        return agent

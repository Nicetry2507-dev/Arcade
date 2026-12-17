"""Deep reinforcement learning for Creature Lab: Proximal Policy Optimization (PPO), written from
scratch in numpy (forward pass, backpropagation, Adam optimiser). One shared brain controls many
copies of the creature; it learns from rewards (progress each moment) by gradient descent.
"""
import math
from dataclasses import dataclass

import numpy as np

from sim import Env


class MLP:
    def __init__(self, sizes, rng, out_scale=1.0):
        self.W, self.b = [], []
        for i, (a, c) in enumerate(zip(sizes[:-1], sizes[1:])):
            s = math.sqrt(2.0 / (a + c)) * (out_scale if i == len(sizes) - 2 else 1.0)
            self.W.append(rng.normal(0, s, (a, c)))
            self.b.append(np.zeros(c))

    def forward(self, x):
        acts = [x]
        h = x
        for i, (W, b) in enumerate(zip(self.W, self.b)):
            z = h @ W + b
            h = np.tanh(z) if i < len(self.W) - 1 else z
            acts.append(h)
        return h, acts

    def backward(self, acts, dout):
        gW, gb = [None] * len(self.W), [None] * len(self.W)
        d = dout
        for i in range(len(self.W) - 1, -1, -1):
            gW[i] = acts[i].T @ d
            gb[i] = d.sum(0)
            if i > 0:
                d = (d @ self.W[i].T) * (1 - acts[i] ** 2)
        return gW, gb

    def params(self):
        return self.W + self.b


class Adam:
    def __init__(self, params, lr):
        self.lr = lr
        self.m = [np.zeros_like(p) for p in params]
        self.v = [np.zeros_like(p) for p in params]
        self.t = 0

    def step(self, params, grads, max_norm=0.5):
        norm = math.sqrt(sum(float((g ** 2).sum()) for g in grads)) + 1e-8
        k = min(1.0, max_norm / norm)
        self.t += 1
        b1, b2 = 0.9, 0.999
        for p, g, m, v in zip(params, grads, self.m, self.v):
            g = g * k
            m *= b1
            m += (1 - b1) * g
            v *= b2
            v += (1 - b2) * g * g
            mh = m / (1 - b1 ** self.t)
            vh = v / (1 - b2 ** self.t)
            p -= self.lr * mh / (np.sqrt(vh) + 1e-8)


class RunningNorm:
    def __init__(self, n):
        self.mean = np.zeros(n)
        self.var = np.ones(n)
        self.count = 1e-4

    def update(self, x):
        bm, bv, bc = x.mean(0), x.var(0), x.shape[0]
        delta = bm - self.mean
        tot = self.count + bc
        self.mean = self.mean + delta * bc / tot
        self.var = (self.var * self.count + bv * bc + delta ** 2 * self.count * bc / tot) / tot
        self.count = tot

    def __call__(self, x):
        return np.clip((x - self.mean) / np.sqrt(self.var + 1e-8), -5, 5)


@dataclass
class RLSettings:
    envs: int = 32
    hidden: int = 64
    lr: float = 3e-4
    epochs: int = 6
    minibatch: int = 2048
    gamma: float = 0.99
    lam: float = 0.95
    clip: float = 0.2
    seconds: float = 12.0
    eyes: bool = True
    memory: bool = True          # the brain also sees its own last move
    reward_scale: float = 60.0


class PPO:
    method = "Deep learning"

    def __init__(self, body, challenge, settings=None, seed=None):
        self.body, self.challenge = body, challenge
        self.s = settings or RLSettings()
        self.rng = np.random.default_rng(seed)
        self.env = Env(body, challenge, self.s.envs, eyes=self.s.eyes, prev_action=self.s.memory)
        nin, nout, H = self.env.obs_dim, self.env.n_muscles, self.s.hidden
        self.pi = MLP([nin, H, H, nout], self.rng, out_scale=0.1)
        self.vf = MLP([nin, H, H, 1], self.rng, out_scale=1.0)
        self.log_std = np.full(nout, -0.5)
        self.norm = RunningNorm(nin)
        self.opt_pi = Adam(self.pi.params() + [self.log_std], self.s.lr)
        self.opt_vf = Adam(self.vf.params(), self.s.lr * 3)
        self.gen = 0               # number of learning updates (shown as "generation" in the app)
        self.history = []
        self.best_ever = -1e9
        self.best_brain = None
        self.samples_seen = 0

    # ---- one round: play a full episode on every copy, then learn from it
    def step(self):
        s, env = self.s, self.env
        env.reset()
        T = int(s.seconds * 60)
        E, nin, nout = s.envs, env.obs_dim, env.n_muscles
        obs_b = np.zeros((T, E, nin))
        act_b = np.zeros((T, E, nout))
        logp_b = np.zeros((T, E))
        val_b = np.zeros((T + 1, E))
        rew_b = np.zeros((T, E))
        std = np.exp(self.log_std)
        raw_obs = []
        for t in range(T):
            o_raw = env.observe()
            raw_obs.append(o_raw)
            o = self.norm(o_raw)
            mu, _ = self.pi.forward(o)
            a = mu + std * self.rng.normal(size=mu.shape)
            logp_b[t] = self._logp(a, mu, std)
            val_b[t] = self.vf.forward(o)[0][:, 0]
            rew_b[t] = env.step(a) * s.reward_scale
            obs_b[t], act_b[t] = o, a
        # time limit reached: bootstrap from the value of the last state
        val_b[T] = self.vf.forward(self.norm(env.observe()))[0][:, 0]
        self.norm.update(np.concatenate(raw_obs, 0))
        scores = env.score()
        # advantages (GAE)
        adv = np.zeros((T, E))
        last = np.zeros(E)
        for t in range(T - 1, -1, -1):
            delta = rew_b[t] + s.gamma * val_b[t + 1] - val_b[t]
            last = delta + s.gamma * s.lam * last
            adv[t] = last
        ret = adv + val_b[:T]
        O, A, LP, R, ADV = (obs_b.reshape(T * E, nin), act_b.reshape(T * E, nout), logp_b.ravel(), ret.ravel(), adv.ravel())
        ADV = (ADV - ADV.mean()) / (ADV.std() + 1e-8)
        n = O.shape[0]
        for _ in range(s.epochs):
            idx = self.rng.permutation(n)
            for k in range(0, n, s.minibatch):
                mb = idx[k:k + s.minibatch]
                self._update(O[mb], A[mb], LP[mb], R[mb], ADV[mb])
        self.samples_seen += n
        order = np.argsort(-scores)
        self.history.append((float(scores[order[0]]), float(scores.mean()), float(np.median(scores))))
        mean_policy_score = self.evaluate()
        if mean_policy_score > self.best_ever:
            self.best_ever = mean_policy_score
            self.best_brain = self.to_json()
        self.gen += 1
        return self.history[-1]

    def _logp(self, a, mu, std):
        return (-0.5 * ((a - mu) / std) ** 2 - np.log(std) - 0.5 * math.log(2 * math.pi)).sum(-1)

    def _update(self, O, A, LP_old, R, ADV):
        s = self.s
        std = np.exp(self.log_std)
        mu, acts = self.pi.forward(O)
        z = (A - mu) / std
        logp = (-0.5 * z ** 2 - self.log_std - 0.5 * math.log(2 * math.pi)).sum(-1)
        ratio = np.exp(np.clip(logp - LP_old, -20, 20))
        unclipped = ratio * ADV
        clipped = np.clip(ratio, 1 - s.clip, 1 + s.clip) * ADV
        use = (unclipped <= clipped) | ((ratio > 1 - s.clip) & (ratio < 1 + s.clip))
        m = len(O)
        # d(loss)/d(logp), loss = -mean(min(...))
        dlogp = np.where(use, -ADV * ratio, 0.0) / m
        dmu = dlogp[:, None] * (z / std)
        dlogstd = (dlogp[:, None] * (z ** 2 - 1)).sum(0) - 0.001   # small entropy bonus keeps exploring
        gW, gb = self.pi.backward(acts, dmu)
        self.opt_pi.step(self.pi.params() + [self.log_std], gW + gb + [dlogstd])
        np.clip(self.log_std, -2.5, 0.5, out=self.log_std)
        v, vacts = self.vf.forward(O)
        dv = (v[:, 0] - R)[:, None] / m
        gW, gb = self.vf.backward(vacts, dv)
        self.opt_vf.step(self.vf.params(), gW + gb)

    def act(self, raw_obs, deterministic=True):
        o = self.norm(raw_obs)
        mu, acts = self.pi.forward(o)
        if deterministic:
            return mu, acts
        return mu + np.exp(self.log_std) * self.rng.normal(size=mu.shape), acts

    def evaluate(self):
        """Score of the brain's best guess (no random exploration)."""
        env = Env(self.body, self.challenge, 1, eyes=self.s.eyes, prev_action=self.s.memory)
        for _ in range(int(self.s.seconds * 60)):
            a, _ = self.act(env.observe())
            env.step(a)
        return float(env.score()[0])

    def replay(self, n=8):
        """Creature 0 uses the brain's best guess; the others add exploration noise (ghosts)."""
        env = Env(self.body, self.challenge, n, eyes=self.s.eyes, prev_action=self.s.memory)
        frames = []
        for tick in range(int(self.s.seconds * 60)):
            raw = env.observe()
            mu, acts = self.act(raw)
            a = mu.copy()
            a[1:] += np.exp(self.log_std) * self.rng.normal(size=a[1:].shape)
            env.step(a)
            if tick % 2 == 0:
                frames.append((float(env.t[0]), env.pos.copy(), np.clip(a, -1, 1), [h.copy() for h in acts[1:-1]], self.norm(raw) / 3))
        return env.score(), frames, [W for W in self.pi.W], self.to_json()

    def summary(self):
        return (f"Training method: deep reinforcement learning (PPO, backpropagation, Adam). {self.s.envs} copies learn together, "
                f"policy network {self.env.obs_dim}→{self.s.hidden}→{self.s.hidden}→{self.env.n_muscles}, eyes {'on' if self.s.eyes else 'off'}, "
                f"memory of last move {'on' if self.s.memory else 'off'}, learning rate {self.s.lr}, exploration noise "
                f"{float(np.exp(self.log_std).mean()):.2f}, {self.samples_seen:,} moments of experience so far.")

    def to_json(self):
        return {"kind": "ppo", "n_in": self.env.obs_dim, "n_out": self.env.n_muscles, "hidden": self.s.hidden,
                "eyes": self.s.eyes, "memory": self.s.memory,
                "W": [w.tolist() for w in self.pi.W], "b": [b.tolist() for b in self.pi.b], "log_std": self.log_std.tolist(),
                "norm_mean": self.norm.mean.tolist(), "norm_var": self.norm.var.tolist(), "norm_count": self.norm.count}

    @staticmethod
    def from_json(body, challenge, d, settings=None):
        s = settings or RLSettings()
        s.hidden, s.eyes, s.memory = d["hidden"], d["eyes"], d["memory"]
        p = PPO(body, challenge, s)
        if p.env.obs_dim != d["n_in"] or p.env.n_muscles != d["n_out"]:
            raise ValueError("This brain was trained for a different body.")
        p.pi.W = [np.array(w) for w in d["W"]]
        p.pi.b = [np.array(b) for b in d["b"]]
        p.log_std = np.array(d["log_std"])
        p.norm.mean, p.norm.var, p.norm.count = np.array(d["norm_mean"]), np.array(d["norm_var"]), d["norm_count"]
        p.opt_pi = Adam(p.pi.params() + [p.log_std], s.lr)
        p.best_brain = d
        return p

"""Creature Lab engine: soft-body creatures, a shared vectorised physics environment,
and neuroevolution (genetic algorithm over recurrent neural-network brains).

A creature is point masses (joints) linked by bones (stiff springs) and muscles (springs whose
length the brain sets). Every creature senses its body, its speed, a clock, and with its eyes the
height of the ground ahead.
"""
import json
import math
from dataclasses import dataclass

import numpy as np

G = 9.81
DT = 1 / 240          # physics step
SUB = 4               # physics steps per brain tick (60 brain ticks per second)
TICK = DT * SUB
K_BONE = 4000.0
K_MUSCLE = 1400.0
DAMP = 18.0
MUSCLE_RANGE = 0.38   # muscles can stretch or shrink by this fraction of their rest length
MUSCLE_SPEED = 2.0    # fastest a muscle can change, in rest-lengths per second
FRICTION = 0.82       # share of sideways speed lost per step while a joint touches the ground
EYES = (0.3, 0.6, 1.0, 1.5, 2.2)   # metres ahead of the body where the eyes look at the ground


@dataclass
class Body:
    name: str
    nodes: list           # [(x, y)] metres, y up
    bones: list           # [(i, j)]
    muscles: list         # [(i, j)]
    color: str = "#5ad1ff"

    def to_json(self):
        return {"name": self.name, "nodes": [list(p) for p in self.nodes], "bones": [list(b) for b in self.bones],
                "muscles": [list(m) for m in self.muscles], "color": self.color}

    @staticmethod
    def from_json(d):
        return Body(str(d.get("name", "Custom")), [tuple(map(float, p)) for p in d["nodes"]],
                    [tuple(map(int, b)) for b in d.get("bones", [])], [tuple(map(int, m)) for m in d["muscles"]],
                    d.get("color", "#5ad1ff"))

    def problems(self):
        n = len(self.nodes)
        out = []
        if n < 2:
            out.append("needs at least 2 joints")
        if not self.muscles:
            out.append("needs at least 1 muscle")
        if n > 24:
            out.append("has more than 24 joints")
        for a, b in list(self.bones) + list(self.muscles):
            if not (0 <= a < n and 0 <= b < n) or a == b:
                out.append("has a link to a joint that does not exist")
                break
        linked = {i for ab in list(self.bones) + list(self.muscles) for i in ab}
        if n and len(linked) < n:
            out.append("has a loose joint with nothing attached")
        return out


PRESETS = [
    Body("Crawler", [(0, 0.02), (0.5, 0.02), (0.25, 0.45), (0.75, 0.3)],
         [(0, 2), (1, 2), (1, 3)], [(0, 1), (2, 3), (0, 3)], "#5ad1ff"),
    Body("Hopper", [(0, 0.02), (0.6, 0.02), (0.3, 0.35), (0.3, 0.75)],
         [(0, 2), (1, 2), (2, 3)], [(0, 1), (0, 3), (1, 3)], "#ffb84d"),
    Body("Biped", [(0.0, 0.02), (0.45, 0.02), (0.05, 0.45), (0.4, 0.45), (0.22, 0.85), (0.22, 1.2)],
         [(0, 2), (1, 3), (2, 4), (3, 4), (4, 5)], [(2, 3), (0, 4), (1, 4), (0, 1), (2, 5), (3, 5)], "#ff6fa8"),
    Body("Quadruped", [(0, 0.02), (0.25, 0.02), (0.85, 0.02), (1.1, 0.02), (0.15, 0.45), (0.95, 0.45), (1.25, 0.7)],
         [(4, 5), (5, 6), (0, 4), (2, 5)], [(1, 4), (3, 5), (0, 1), (2, 3), (1, 5), (4, 6)], "#7ef29a"),
    Body("Worm", [(0, 0.05), (0.35, 0.05), (0.7, 0.05), (1.05, 0.05), (1.4, 0.05), (0.17, 0.3), (0.52, 0.3), (0.87, 0.3), (1.22, 0.3)],
         [(0, 5), (1, 5), (1, 6), (2, 6), (2, 7), (3, 7), (3, 8), (4, 8)], [(0, 1), (1, 2), (2, 3), (3, 4), (5, 6), (6, 7), (7, 8)], "#c79bff"),
]

CHALLENGES = {
    "Run": "Travel as far right as possible in the time limit.",
    "High jump": "Get the body's centre as high as possible.",
    "Hill climb": "Travel as far as possible up a steady slope.",
    "Hurdles": "Travel as far as possible over a row of hurdles.",
}


def ground(x, challenge):
    """Ground height at x (works on arrays)."""
    if challenge == "Hill climb":
        return np.where(x > 1.5, (x - 1.5) * 0.18, 0.0)
    if challenge == "Hurdles":
        ph = np.mod(x - 2.5, 2.5)
        return np.where((x > 2.4) & (ph < 0.25), 0.18, 0.0)
    return np.zeros_like(x)


class Env:
    """n copies of one body in one challenge, all stepped together."""

    def __init__(self, body, challenge, n, eyes=True, prev_action=False):
        self.body, self.challenge, self.n = body, challenge, n
        self.eyes = eyes
        self.prev_action = prev_action
        self.nodes = np.array(body.nodes, dtype=float)
        springs = [(a, b, False) for a, b in body.bones] + [(a, b, True) for a, b in body.muscles]
        self.A = np.array([s[0] for s in springs])
        self.B = np.array([s[1] for s in springs])
        is_m = np.array([s[2] for s in springs])
        self.rest = np.linalg.norm(self.nodes[self.A] - self.nodes[self.B], axis=1)
        self.k = np.where(is_m, K_MUSCLE, K_BONE)
        self.m_idx = np.where(is_m)[0]
        self.n_muscles = len(self.m_idx)
        self.reset()

    @property
    def obs_dim(self):
        N = len(self.nodes)
        return 3 * N + 2 + 2 + 4 + 1 + (len(EYES) if self.eyes else 0) + (self.n_muscles if self.prev_action else 0)

    def reset(self, mask=None):
        start = np.repeat(self.nodes[None], self.n, 0)
        start[:, :, 1] += ground(start[:, :, 0], self.challenge) - self.nodes[:, 1].min() + 0.01
        if mask is None:
            self.pos = start
            self.vel = np.zeros_like(start)
            self.targets = np.repeat(self.rest[None], self.n, 0)
            self.t = np.zeros(self.n)
            self.com0 = self.pos.mean(1)
            self.best_h = self.com0[:, 1].copy()
            self.last_x = self.com0[:, 0].copy()
            self.last_best_h = self.best_h.copy()
            self.alive = np.ones(self.n, bool)
            self.act = np.zeros((self.n, self.n_muscles))
        else:
            self.pos[mask] = start[mask]
            self.vel[mask] = 0
            self.targets[mask] = self.rest
            self.t[mask] = 0
            c = self.pos[mask].mean(1)
            self.com0[mask] = c
            self.best_h[mask] = c[:, 1]
            self.last_x[mask] = c[:, 0]
            self.last_best_h[mask] = c[:, 1]
            self.alive[mask] = True
            self.act[mask] = 0

    def observe(self):
        pos, vel = self.pos, self.vel
        com = pos.mean(1)
        comv = vel.mean(1)
        g_here = ground(pos[:, :, 0], self.challenge)
        touch = (pos[:, :, 1] <= g_here + 0.02).astype(float)
        rel = pos - com[:, None, :]
        d01 = pos[:, -1] - pos[:, 0]
        ang = np.arctan2(d01[:, 1], d01[:, 0])
        tt = self.t[:, None]
        clock = np.concatenate([np.sin(tt * 2 * np.pi), np.cos(tt * 2 * np.pi), np.sin(tt * 4 * np.pi), np.cos(tt * 4 * np.pi)], 1)
        parts = [touch, rel[:, :, 0], rel[:, :, 1], comv * 0.5, np.sin(ang)[:, None], np.cos(ang)[:, None], clock,
                 (com[:, 1] - ground(com[:, 0], self.challenge))[:, None]]
        if self.eyes:
            look = np.stack([ground(com[:, 0] + dx, self.challenge) for dx in EYES], 1)
            parts.append((look - ground(com[:, 0], self.challenge)[:, None]) * 4.0)
        if self.prev_action:
            parts.append(self.act)
        return np.concatenate(parts, 1)

    def step(self, action):
        """action: (n, muscles) in [-1, 1]. Returns progress made this tick (metres, or new height for the jump)."""
        action = np.clip(action, -1, 1)
        self.act = action
        m = self.m_idx
        want = self.rest[m] * (1 + MUSCLE_RANGE * action)
        step_max = self.rest[m] * MUSCLE_SPEED * TICK
        self.targets[:, m] += np.clip(want - self.targets[:, m], -step_max, step_max)
        pos, vel, A, B = self.pos, self.vel, self.A, self.B
        for _ in range(SUB):
            d = pos[:, B] - pos[:, A]
            L = np.linalg.norm(d, axis=2) + 1e-9
            u = d / L[:, :, None]
            rv = np.einsum("psk,psk->ps", vel[:, B] - vel[:, A], u)
            f = (self.k * (L - self.targets) + DAMP * rv)[:, :, None] * u
            F = np.zeros_like(pos)
            np.add.at(F, (slice(None), A), f)
            np.add.at(F, (slice(None), B), -f)
            F[:, :, 1] -= G
            vel += F * DT
            vel *= 0.999
            pos += vel * DT
            gh = ground(pos[:, :, 0], self.challenge)
            below = pos[:, :, 1] < gh
            if below.any():
                pos[:, :, 1] = np.where(below, gh, pos[:, :, 1])
                vel[:, :, 1] = np.where(below & (vel[:, :, 1] < 0), 0.0, vel[:, :, 1])
                vel[:, :, 0] = np.where(below, vel[:, :, 0] * (1 - FRICTION), vel[:, :, 0])
        self.t += TICK
        bad = ~np.isfinite(pos).all(axis=(1, 2)) | (np.abs(vel).max(axis=(1, 2)) > 200)
        if bad.any():
            self.alive &= ~bad
            pos[bad] = np.repeat(self.nodes[None], bad.sum(), 0)
            vel[bad] = 0
        com = pos.mean(1)
        if self.challenge == "High jump":
            self.best_h = np.maximum(self.best_h, com[:, 1])
            prog = self.best_h - self.last_best_h
            self.last_best_h = self.best_h.copy()
        else:
            prog = com[:, 0] - self.last_x
            self.last_x = com[:, 0].copy()
        return np.where(self.alive, prog, 0.0)

    def score(self):
        """Challenge score so far: distance travelled, or best height reached."""
        com = self.pos.mean(1)
        s = (self.best_h - self.com0[:, 1]) if self.challenge == "High jump" else (com[:, 0] - self.com0[:, 0])
        return np.where(self.alive, s, -1.0)


# ---------------------------------------------------------------- neuroevolution
class Brains:
    """A population of recurrent neural networks (the hidden layer also sees its own last state: memory)."""

    def __init__(self, n_in, n_hidden, n_out, pop, rng, memory=True):
        self.n_in, self.n_hidden, self.n_out, self.memory = n_in, n_hidden, n_out, memory
        n_src = n_in + (n_hidden if memory else 0)
        self.W1 = rng.normal(0, 1 / math.sqrt(n_src), (pop, n_src, n_hidden))
        self.b1 = rng.normal(0, 0.3, (pop, n_hidden))
        self.W2 = rng.normal(0, 1 / math.sqrt(n_hidden), (pop, n_hidden, n_out))
        self.b2 = rng.normal(0, 0.3, (pop, n_out))
        self.h = np.zeros((pop, n_hidden))

    @property
    def pop(self):
        return self.W1.shape[0]

    def reset_state(self):
        self.h = np.zeros((self.pop, self.n_hidden))

    def forward(self, x):
        src = np.concatenate([x, self.h], 1) if self.memory else x
        h = np.tanh(np.einsum("pi,pih->ph", src, self.W1) + self.b1)
        self.h = h
        o = np.tanh(np.einsum("ph,pho->po", h, self.W2) + self.b2)
        return h, o

    def take(self, idx):
        b = Brains.__new__(Brains)
        b.n_in, b.n_hidden, b.n_out, b.memory = self.n_in, self.n_hidden, self.n_out, self.memory
        b.W1, b.b1, b.W2, b.b2 = self.W1[idx].copy(), self.b1[idx].copy(), self.W2[idx].copy(), self.b2[idx].copy()
        b.h = np.zeros((len(idx), self.n_hidden))
        return b

    def to_json(self, i):
        return {"kind": "evolved", "n_in": self.n_in, "n_hidden": self.n_hidden, "n_out": self.n_out, "memory": self.memory,
                "w": np.concatenate([self.W1[i].ravel(), self.b1[i], self.W2[i].ravel(), self.b2[i]]).tolist()}

    @staticmethod
    def from_json(d, pop=1):
        b = Brains.__new__(Brains)
        b.n_in, b.n_hidden, b.n_out, b.memory = d["n_in"], d["n_hidden"], d["n_out"], d.get("memory", False)
        n_src = b.n_in + (b.n_hidden if b.memory else 0)
        w = np.array(d["w"], dtype=float)
        a = n_src * b.n_hidden
        b.W1 = np.repeat(w[:a].reshape(1, n_src, b.n_hidden), pop, 0)
        b.b1 = np.repeat(w[a:a + b.n_hidden][None], pop, 0)
        c = a + b.n_hidden
        b.W2 = np.repeat(w[c:c + b.n_hidden * b.n_out].reshape(1, b.n_hidden, b.n_out), pop, 0)
        b.b2 = np.repeat(w[c + b.n_hidden * b.n_out:][None], pop, 0)
        b.h = np.zeros((pop, b.n_hidden))
        return b

    def layers(self, i=0):
        """Weights to draw: input→hidden (senses only), hidden→muscles."""
        return [self.W1[i][: self.n_in], self.W2[i]]


@dataclass
class Settings:
    pop: int = 80
    hidden: int = 12
    mutation: float = 0.25
    mut_prob: float = 0.15
    elite: float = 0.1
    seconds: float = 12.0
    eyes: bool = True
    memory: bool = True


def run_brains(body, brains, challenge, seconds, eyes=True, record=None, rec_every=2):
    env = Env(body, challenge, brains.pop, eyes=eyes)
    brains.reset_state()
    frames = []
    for tick in range(int(seconds * 60)):
        x = env.observe()
        hid, out = brains.forward(x)
        env.step(out)
        if record is not None and tick % rec_every == 0:
            frames.append((float(env.t[0]), env.pos[record].copy(), out[record].copy(), [hid[record].copy()], x[record].copy()))
    return env.score(), frames


class Evolution:
    method = "Evolution"

    def __init__(self, body, challenge, settings=None, seed=None):
        self.body, self.challenge = body, challenge
        self.s = settings or Settings()
        self.rng = np.random.default_rng(seed)
        n_in = Env(body, challenge, 1, eyes=self.s.eyes).obs_dim
        self.brains = Brains(n_in, self.s.hidden, len(body.muscles), self.s.pop, self.rng, memory=self.s.memory)
        self.gen = 0
        self.history = []
        self.best_ever = -1e9
        self.best_brain = None
        self.ranked = None

    def step(self):
        fit, _ = run_brains(self.body, self.brains, self.challenge, self.s.seconds, eyes=self.s.eyes)
        order = np.argsort(-fit)
        self.history.append((float(fit[order[0]]), float(np.mean(fit)), float(np.median(fit))))
        if fit[order[0]] > self.best_ever:
            self.best_ever = float(fit[order[0]])
            self.best_brain = self.brains.to_json(int(order[0]))
        self.ranked = self.brains.take(order[:10])
        self._breed(order)
        self.gen += 1
        return self.history[-1]

    def _breed(self, order):
        P = self.s.pop
        n_el = max(1, int(P * self.s.elite))
        parents = order[: max(2, int(P * 0.4))]
        b = self.brains
        new = b.take(order[:n_el])
        rng = self.rng
        kids = P - n_el
        pa, pb = rng.choice(parents, kids), rng.choice(parents, kids)
        arrs = []
        for name in ("W1", "b1", "W2", "b2"):
            X = getattr(b, name)
            child = np.where(rng.random(X[pa].shape) < 0.5, X[pa], X[pb])
            child = child + (rng.random(child.shape) < self.s.mut_prob) * rng.normal(0, self.s.mutation, child.shape)
            arrs.append(np.concatenate([getattr(new, name), child], 0))
        b.W1, b.b1, b.W2, b.b2 = arrs
        b.h = np.zeros((P, b.n_hidden))

    def replay(self, n=8):
        top = (self.ranked if self.ranked is not None else self.brains).take(np.arange(min(n, self.s.pop)))
        fit, frames = run_brains(self.body, top, self.challenge, self.s.seconds, eyes=self.s.eyes, record=list(range(top.pop)))
        return fit, frames, top.layers(0), top.to_json(0)

    def summary(self):
        return (f"Training method: neuroevolution (genetic algorithm). Population {self.s.pop}, recurrent brain with "
                f"{self.s.hidden} hidden neurons, memory {'on' if self.s.memory else 'off'}, eyes {'on' if self.s.eyes else 'off'}, "
                f"mutation size {self.s.mutation}, {self.s.seconds:.0f} s per try.")


def seeded_evolution(body, challenge, brain_json, settings=None, seed=None):
    ev = Evolution(body, challenge, settings, seed)
    if brain_json and brain_json.get("kind", "evolved") == "evolved" and brain_json["n_in"] == ev.brains.n_in \
            and brain_json["n_out"] == len(body.muscles) and brain_json.get("memory", False) == ev.s.memory:
        b = Brains.from_json(brain_json, ev.s.pop)
        for name in ("W1", "b1", "W2", "b2"):
            X = getattr(b, name)
            noise = ev.rng.normal(0, ev.s.mutation, X.shape) * (ev.rng.random(X.shape) < ev.s.mut_prob)
            noise[0] = 0
            setattr(b, name, X + noise)
        ev.brains = b
        ev.s.hidden = b.n_hidden
    return ev


def save_creature(path, body, brain_json, challenge, meta):
    with open(path, "w") as f:
        json.dump({"app": "Creature Lab", "body": body.to_json(), "brain": brain_json, "challenge": challenge, "meta": meta}, f)


def load_creature(path):
    with open(path) as f:
        d = json.load(f)
    return Body.from_json(d["body"]), d.get("brain"), d.get("challenge", "Run"), d.get("meta", {})

"""Tabular Q-learning for a small, isolated environment. The agent sees opaque state and action IDs."""

import json
import random
from hashlib import sha256

from .memory import encode
from .planning import check


class Agent:
    def __init__(self, actions, seed, values=None):
        self.rng = random.Random(seed)
        self.actions = tuple(actions)
        self.values = values or {}

    def row(self, state):
        return self.values.setdefault(str(state), [0.0] * len(self.actions))

    def choose(self, state, epsilon=0):
        row = self.row(state)
        if self.rng.random() < epsilon:
            return self.rng.choice(self.actions)
        return self.actions[row.index(max(row))]

    def update(self, state, action, reward, nxt, done):
        idx = self.actions.index(action)
        row = self.row(state)
        target = reward if done else reward + 0.92 * max(self.row(nxt))
        row[idx] += 0.45 * (target - row[idx])


def train(agent, env, episodes=550, horizon=48):
    check(
        type(episodes) is int
        and 1 <= episodes <= 1000
        and type(horizon) is int
        and 1 <= horizon <= 64,
        "training bound",
    )
    successes = steps = 0
    for episode in range(episodes):
        state = env.reset()
        for _ in range(horizon):
            act = agent.choose(state, max(0.12, 0.85 * (1 - episode / episodes)))
            nxt, reward, done = env.step(act)
            agent.update(state, act, reward, nxt, done)
            state = nxt
            steps += 1
            if done:
                successes += 1
                break
    return {"episodes": episodes, "completed": successes, "steps": steps}


class Maze:
    # The motor mapping, geometry and destination are private to the environment.
    def __init__(self, rows, seed):
        self.rows = rows
        self.free = [(i, j) for i, row in enumerate(rows) for j, c in enumerate(row) if c != "#"]
        self.goal = next(c for c in self.free if rows[c[0]][c[1]] == "G")
        self.start = next(c for c in self.free if rows[c[0]][c[1]] == "S")
        self.actions = (0, 1, 2, 3)
        rng = random.Random(seed)
        rng.shuffle(self.free)
        dirs = [(0, -1), (1, 0), (0, 1), (-1, 0)]
        rng.shuffle(dirs)
        self.motion = dirs
        self.id = sha256(encode(["maze1", rows, seed]).encode()).hexdigest()

    def reset(self):
        self.pos = self.start
        return self.free.index(self.pos)

    def step(self, action):
        dr, dc = self.motion[action]
        new = (self.pos[0] + dr, self.pos[1] + dc)
        blocked = new not in self.free
        if not blocked:
            self.pos = new
        done = self.pos == self.goal
        return self.free.index(self.pos), 20 if done else (-2 if blocked else -1), done


def evaluate(agent, env):
    state = env.reset()
    trace = []
    for i in range(48):
        action = agent.choose(state)
        state, _, done = env.step(action)
        trace.append(action)
        if done:
            break
    return {"solved": done, "steps": i + 1, "actions": trace}


def save(memory, env, agent):
    with memory.db:
        memory.db.execute("CREATE TABLE IF NOT EXISTS q_lab(id TEXT PRIMARY KEY, body TEXT)")
        memory.db.execute(
            "INSERT OR REPLACE INTO q_lab VALUES(?,?)", (env.id, encode(agent.values))
        )


def restore(memory, env):
    row = memory.db.execute("SELECT body FROM q_lab WHERE id=?", (env.id,)).fetchone()
    check(bool(row), "Ambiente sem política treinada")
    return Agent(env.actions, 0, json.loads(row[0]))

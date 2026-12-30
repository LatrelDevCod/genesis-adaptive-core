"""Repeatable, simulation-only robustness audit. No Roblox or user files."""

import json
from collections import deque

from genesis.aprender import MAPS
from genesis.inference import apply, infer
from genesis.paths import DATA, prepare
from genesis.reinforcement import Agent, Maze, evaluate, train


def minimum(rows):
    start = next((r, line.index("S")) for r, line in enumerate(rows) if "S" in line)
    queue = deque([(start, 0)])
    seen = {start}
    while queue:
        (r, c), n = queue.popleft()
        if rows[r][c] == "G":
            return n
        for dr, dc in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            i, j = r + dr, c + dc
            if (
                0 <= i < len(rows)
                and 0 <= j < len(rows[i])
                and rows[i][j] != "#"
                and (i, j) not in seen
            ):
                seen.add((i, j))
                queue.append(((i, j), n + 1))


def main():
    prepare()
    results = []
    for idx, rows in enumerate(MAPS):
        shortest = minimum(rows)
        for seed in range(10):
            env = Maze(rows, seed)
            agent = Agent(env.actions, 70 + seed)
            before = evaluate(agent, env)
            training = train(agent, env)
            after = evaluate(agent, env)
            results.append(
                dict(
                    layout=idx + 1,
                    seed=seed,
                    agent_seed=70 + seed,
                    minimum=shortest,
                    cold=before["solved"],
                    completed=training["completed"],
                    solved=after["solved"],
                    steps=after["steps"],
                    optimal=after["solved"] and after["steps"] == shortest,
                )
            )
    examples = [[[3, 2, 1, 2], [1, 2, 3]], [[5, 3, 3], [3, 5]], [[10, -1, -1], [-1, 10]]]
    first = infer(examples)
    q = list(first["suggested_input"])
    answer = sorted(set(q))
    second = infer(examples + [[q, answer]])
    novel = [3, -4, 3, 1]
    pred = apply(second["ops"], novel)
    total = {k: sum(r[k] for r in results) for k in ("cold", "solved", "optimal")}
    rows = dict(
        runs=results,
        total=total,
        ambiguity=dict(
            first=first, additional_label=answer, second=second, novel=novel, prediction=pred
        ),
    )
    (DATA / "robustness.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(total, pred)
    if pred != [-4, 1, 3] or total["solved"] != 30:
        raise RuntimeError("validation failed")


if __name__ == "__main__":
    main()

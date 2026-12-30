"""Run isolated experiments or infer a new transformation from a local JSON document."""

import argparse
import json
import tempfile
from contextlib import closing
from pathlib import Path

from .inference import apply, experiment, learn
from .memory import Memory
from .paths import DATA, DB, ROOT, prepare
from .planning import load
from .reinforcement import Agent, Maze, evaluate, restore, save, train

MAPS = [
    ("S..#..", ".#.#.#", ".#...#", "..##.G"),
    ("S#....", ".#.##.", "...#..", "##...#", "G..#.."),
    ("S..#..G", "##.#.#.", "...#.#.", ".###.#.", "......."),
]


def validate(folder):
    db = folder / "session.db"
    report = {"inference": [], "reinforcement": []}
    samples = [
        (
            load(ROOT / "exemplo_aprender.json")["examples"],
            [
                ["  Vila  Nova  17 ", "vila-nova-17"],
                ["CÉU   Azul", "céu-azul"],
                ["a 2  b", "a-2-b"],
            ],
        ),
        (
            [[[2, 2, -4, 3, 6], 8], [[-2, 4, 7, 10, 4], 14], [[3, -1, 0, 5], 0], [[8, 4, -6], 12]],
            [[[6, 6, 4, 9, -10], 10], [[-10, 3, 5], 0], [[0, 20, 10, 4, 4, -1], 34]],
        ),
        (
            [["ab-321", "123"], ["s52x1", "125"], ["9/7/2", "279"]],
            [["t3 m0 a1", "103"], ["1234", "4321"], ["sem número", ""]],
        ),
    ]
    for examples, heldout in samples:
        with closing(Memory(db)) as memory:
            result = learn(memory, examples)
            if result["status"] != "candidate":
                raise RuntimeError(result)
        with closing(Memory(db)) as memory:
            reused = learn(memory, examples)
            if not reused["reused"] or reused["ops"] != result["ops"]:
                raise RuntimeError("reuse")
            predicted = [apply(reused["ops"], x) for x, y in heldout]
            if predicted != [y for x, y in heldout]:
                raise RuntimeError("holdout")
            if memory.approved():
                raise RuntimeError("promotion")
        report["inference"].append(
            dict(
                examples=examples,
                heldout=heldout,
                predicted=predicted,
                search=result,
                reused=reused["reused"],
            )
        )
    for i, rows in enumerate(MAPS):
        env = Maze(rows, 101 + i)
        a = Agent(env.actions, 501 + i)
        before = evaluate(a, env)
        stats = train(a, env)
        with closing(Memory(db)) as mem:
            save(mem, env, a)
        with closing(Memory(db)) as mem:
            fresh = Maze(rows, 101 + i)
            after = evaluate(restore(mem, fresh), fresh)
        report["reinforcement"].append(
            dict(
                map=rows,
                env_seed=101 + i,
                agent_seed=501 + i,
                before=before,
                training=stats,
                after=after,
            )
        )
        if not after["solved"]:
            raise RuntimeError("unsolved")
    return report


def run_demo():
    prepare()
    with tempfile.TemporaryDirectory(dir=DATA) as folder:
        return validate(Path(folder))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--save-report", action="store_true")
    args = parser.parse_args()
    prepare()
    if args.file:
        with closing(Memory(DB)) as mem:
            result = experiment(mem, load(args.file))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "candidate" else 2
    data = run_demo()
    for row in data["inference"]:
        print("Regra descoberta", " > ".join(row["search"]["ops"]), "| 3/3 em entradas novas")
    for i, row in enumerate(data["reinforcement"]):
        print(
            "Mapa",
            i + 1,
            "| antes",
            row["before"]["solved"],
            "| depois",
            row["after"]["solved"],
            "| passos após reabrir banco",
            row["after"]["steps"],
        )
    if args.save_report:
        file = DATA / "reports/learning.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

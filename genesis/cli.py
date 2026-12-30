"""Command line for local missions, goals and the environment model."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import VERSION
from .adapters import Adapters
from .agent import Agent
from .engine import Engine, VerificationError
from .learning import derive, summary
from .memory import Memory, encode
from .paths import DATA, DB, bundled, prepare
from .planner import AutoPlanner
from .planning import compile_plan, load, validname
from .world import World

EFFECTS = {
    "desktop.observe": "desktop metadata",
    "studio.discover": "Studio metadata",
    "lab.read": "launch or read test window",
    "lab.press": "operate test window",
    "learn.lab": "local simulation",
    "learn.transform": "local computation",
    "project.build": "write sample files",
    "project.test": "run fixed Python tests",
    "project.inspect": "read sample files",
    "oficina.seed": "write sample files with deliberate fault",
    "oficina.fix": "patch sample file",
    "oficina.test": "run fixed Python tests",
    "oficina.inspect": "read sample files",
    "records.stats": "read local dataset",
}


def preview(plan, tools):
    for step in plan:
        kind = step["kind"]
        names = [step[kind]] + step.get("fallback", []) if kind in ("wait", "tool") else []
        yield dict(
            path=step["path"],
            kind=kind,
            tools=names,
            effects=sorted({EFFECTS.get(n, "local computation") for n in names}),
            requires_approval=any(tools[n].write for n in names),
            repeat=step.get("repeat", 1),
        )
        for branch in ("body", "then", "else"):
            yield from preview(step.get(branch, []), tools)


def main(argv=None):
    parser = argparse.ArgumentParser(description="GENESIS • Local mission runner / Executor local")
    parser.add_argument("--version", action="version", version="GENESIS " + VERSION)
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("demo", "list", "history", "tools", "gui", "goals", "world"):
        cmd = sub.add_parser(name)
        if name == "world":
            cmd.add_argument("--refresh", action="store_true")
    goal = sub.add_parser("goal")
    goal.add_argument("goal", nargs="?", default="")
    goal.add_argument("--resume")
    goal.add_argument("--max-attempts", type=int, default=3)
    goal.add_argument("--pause-after", type=int, default=None)
    goal.add_argument("--provider", choices=["offline", "llm"], default="offline")
    for name in ("check", "plan", "run", "propose", "review", "derive", "learn", "report"):
        cmd = sub.add_parser(name)
        if name == "derive":
            cmd.add_argument("file", nargs="?", help="JSON path; omit for goal runs")
        elif name != "report":
            cmd.add_argument("file", help="JSON path or @mission / caminho JSON ou @missão")
        if name == "run":
            cmd.add_argument("--resume")
            cmd.add_argument("--pause-after", type=int, default=None)
        if name in ("derive", "report"):
            cmd.add_argument("--run-id", required=True)
        if name == "derive":
            cmd.add_argument("--name", required=True)
            cmd.add_argument("--allow-writes", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.mode == "list":
            print(encode(sorted(bundled())))
            return 0
        if args.mode == "gui":
            from .console import main as gui

            gui()
            return 0
        if args.mode == "demo":
            from .aprender import run_demo

            report = run_demo()
            print(
                encode(
                    dict(
                        rules=[r["search"]["ops"] for r in report["inference"]],
                        held_out=sum(len(r["predicted"]) for r in report["inference"]),
                        maze_steps=[r["after"]["steps"] for r in report["reinforcement"]],
                    )
                )
            )
            return 0
        return dispatch(args)
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        VerificationError,
        sqlite3.Error,
        RecursionError,
        EOFError,
    ) as exc:
        print(f"GENESIS | {exc}", file=sys.stderr)
        return 2


def dispatch(args):
    prepare()
    pause = getattr(args, "pause_after", None)
    if pause is not None and (type(pause) is not int or not 1 <= pause <= 500):
        raise ValueError("pause-after deve estar entre 1 e 500")
    mem = Memory(DB)
    progress = {"verified": 0}

    def ask(name, params):
        return input(f"Allow once / Autorizar uma vez {name} {encode(params)}? [YES/SIM] ") in (
            "SIM",
            "YES",
        )

    def stop():
        return pause is not None and progress["verified"] >= pause

    def emit(row):
        if row.get("kind") == "verified":
            progress["verified"] += 1
        print(encode(row))

    try:
        with Adapters(DATA) as env:
            engine = Engine(mem, env.tools(), allow=ask, stop=stop, emit=emit)
            if args.mode == "history":
                print(encode(mem.history()))
                return 0
            if args.mode == "tools":
                print(encode(engine.catalog()))
                return 0
            if args.mode == "goals":
                print(encode(mem.goal_list()))
                return 0
            if args.mode == "world":
                world = World(mem)
                if args.refresh:
                    print(
                        encode(
                            {
                                "refreshed": world.refresh(engine.tools),
                                "snapshot": world.snapshot(),
                            }
                        )
                    )
                else:
                    print(encode(world.snapshot()))
                return 0
            if args.mode == "goal":
                if args.resume and args.goal:
                    raise ValueError("use --resume ID sem texto de objetivo")
                if not args.resume and not args.goal.strip():
                    raise ValueError("informe um objetivo ou --resume ID")
                if not 1 <= args.max_attempts <= 5:
                    raise ValueError("max-attempts deve estar entre 1 e 5")
                planner = AutoPlanner()
                if args.provider == "llm":
                    from .providers import LLMPlanner, OpenAICompatible

                    planner = AutoPlanner(llm=LLMPlanner(OpenAICompatible.from_env()))
                agent = Agent(
                    engine,
                    planner=planner,
                    world=World(mem),
                    max_attempts=args.max_attempts,
                    emit=emit,
                )
                result = agent.achieve(args.goal, resume=args.resume)
                print(encode(result))
                return 0 if result["status"] == "complete" else 1
            if args.mode == "report":
                print(encode(summary(mem, args.run_id)))
                return 0
            if args.mode == "derive" and args.file is None:
                obj = derive(engine, args.run_id, None, args.name, args.allow_writes)
                target = DATA / ("proposal-" + args.run_id + ".json")
                with target.open("x", encoding="utf8") as f:
                    json.dump(obj, f, ensure_ascii=False, indent=2)
                print(target)
                return 0
            path = bundled()[args.file[1:]] if args.file.startswith("@") else Path(args.file)
            obj = load(path)
            if not isinstance(obj, dict):
                raise ValueError("Expected a JSON object / Objeto JSON obrigatório")
            if args.mode == "learn":
                from .inference import experiment

                result = experiment(mem, obj)
                print(encode(result))
                return 0 if result["status"] == "candidate" else 2
            if args.mode == "derive":
                obj = derive(engine, args.run_id, obj, args.name, args.allow_writes)
                target = DATA / ("proposal-" + args.run_id + ".json")
                with target.open("x", encoding="utf8") as f:
                    json.dump(obj, f, ensure_ascii=False, indent=2)
                print(target)
                return 0
            if args.mode in ("propose", "review"):
                if set(obj) != {"name", "steps"} or not validname(obj["name"]):
                    raise ValueError("skill")
                compile_plan(
                    dict(schema=2, id="review", steps=obj["steps"]), engine.tools, mem.approved()
                )
                print(json.dumps(obj, indent=2, ensure_ascii=False))
                if args.mode == "propose":
                    mem.propose(obj["name"], obj["steps"])
                elif input("Approve / Aprovar [APPROVE/APROVAR] ") in ("APPROVE", "APROVAR"):
                    mem.review(obj["name"], obj["steps"])
                else:
                    return 2
                return 0
            if obj.get("schema") == 1:
                from .legacy import bridge, executor

                try:
                    executor.validate(obj)
                except bridge.BridgeError as exc:
                    raise ValueError(str(exc)) from exc
                if args.mode != "check":
                    raise ValueError("V1 validation only / V1 apenas para validação")
                print(encode({"valid": True, "schema": 1}))
                return 0
            _, plan = compile_plan(obj, engine.tools, mem.approved())
            if args.mode == "check":
                print(encode({"valid": True, "mission": obj["id"]}))
                return 0
            if args.mode == "plan":
                print(json.dumps(list(preview(plan, engine.tools)), indent=2))
                return 0
            result = engine.run(obj, args.resume)
            return 0 if result["status"] == "complete" else 1
    finally:
        mem.close()

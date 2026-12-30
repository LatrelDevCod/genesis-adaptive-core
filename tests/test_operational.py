"""Operational core contracts: goals, environment model, adapters, providers, workshop recovery."""

import json
import os
import sqlite3
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from genesis.adapters import Adapters
from genesis.agent import Agent
from genesis.engine import Engine, Tool, VerificationError
from genesis.learning import derive
from genesis.memory import Memory
from genesis.perception import Observation
from genesis.planner import AutoPlanner, RulePlanner, UnsupportedGoal
from genesis.planning import compile_plan
from genesis.providers import LLMPlanner, OpenAICompatible
from genesis.world import World


def mission(*steps, **options):
    return dict(schema=2, id="test_goal", steps=list(steps), **options)


def plan_tools(steps):
    names = []
    for step in steps:
        if "tool" in step:
            names.append(step["tool"])
        for branch in ("then", "else", "body"):
            names.extend(plan_tools(step.get(branch, [])))
    return names


class Operational(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.env = Adapters(self.path)
        self.addCleanup(self.env.stack.close)
        self.mem = Memory(self.path / "m.db")
        self.addCleanup(self.mem.close)
        self.tools = self.env.tools()
        self.catalog = {n: t.schema() for n, t in self.tools.items()}
        self.asks, self.events = [], []
        self.allowed = True

    def engine(self, emit=None, stop=lambda: False):
        def allow(name, args):
            self.asks.append(name)
            return self.allowed

        return Engine(
            self.mem,
            self.tools,
            allow=allow,
            stop=stop,
            emit=self.events.append if emit is None else emit,
        )

    def agent(self, allow=True, max_attempts=3, world=None, planner=None, emit=None):
        self.allowed = allow
        runner = self.engine(emit=emit)
        return Agent(
            runner,
            planner=planner,
            world=world,
            max_attempts=max_attempts,
            emit=self.events.append if emit is None else emit,
        )

    # --- goal interpretation and composition ---------------------------------

    def test_rule_planner_composes_goals(self):
        planner = RulePlanner()
        combined = planner.propose("somar 10 e 7; somar 25 e 17", self.catalog, {"approved": []})
        self.assertEqual(planner.last["operators"], ["sum", "sum"])
        self.assertEqual(planner.last["planner"], "rules")
        self.assertEqual(planner.last["confidence"], 1.0)
        _, plan = compile_plan(combined, self.tools, {})
        self.assertEqual(
            [s["path"] for s in plan],
            ["c1_sum1", "c1_check", "c2_sum1", "c2_check"],
        )
        sequential = planner.propose(
            "corrigir oficina e depois observar desktop", self.catalog, {"approved": []}
        )
        self.assertEqual(planner.last["operators"], ["oficina", "desktop"])
        _, plan = compile_plan(sequential, self.tools, {})
        self.assertTrue(any(s.get("tool") == "desktop.observe" for s in plan))

    def test_rule_planner_accepts_supported_goal_families(self):
        planner = RulePlanner()
        goals = {
            "somar 10, 7 e 25": "sum",
            "somar -4 e 9": "sum",
            "contar 3 cliques na bancada": "lab_count",
            "bancada com 4 cliques": "lab_count",
            "criar projeto cronometro e testar": "software",
            "construir cronometro": "software",
            "corrigir oficina": "oficina",
            "observar desktop": "desktop",
            "descobrir studio": "studio",
            "mapear ambiente": "ambiente",
            "analisar": "records",
            "aprender": "learning",
        }
        for goal, operator in goals.items():
            mission_doc = planner.propose(goal, self.catalog, {"approved": []})
            self.assertEqual(planner.last["operators"], [operator], goal)
            _, plan = compile_plan(mission_doc, self.tools, {})
            self.assertGreater(len(plan), 0, goal)
        lab = planner.propose("bancada com 4 cliques", self.catalog, {"approved": []})
        self.assertEqual(lab["vars"]["c1_limit"]["value"], 4)

    def test_rule_planner_rejects_unknown_or_invalid(self):
        planner = RulePlanner()
        for goal in (
            "dançar tango",
            "somar",
            "somar 1",
            "somar " + " e ".join(map(str, range(13))),
        ):
            with self.assertRaises(UnsupportedGoal, msg=goal):
                planner.propose(goal, self.catalog)
        with self.assertRaises(ValueError):
            planner.propose("", self.catalog)
        limited = {k: v for k, v in self.catalog.items() if k != "math.sum"}
        with self.assertRaises(UnsupportedGoal):
            planner.propose("somar 2 e 3", limited)

    def test_auto_planner_json_and_rationale(self):
        planner = AutoPlanner()
        text = json.dumps(
            mission(
                {
                    "id": "s",
                    "tool": "math.sum",
                    "args": {"a": 2, "b": 3},
                    "after": ["$last.total", "eq", 5],
                }
            )
        )
        proposal = planner.propose(text, self.catalog)
        self.assertEqual(proposal["id"], "test_goal")
        self.assertEqual(planner.last["planner"], "deterministic")
        _, plan = compile_plan(proposal, self.tools, {})
        result = self.engine().run(proposal)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["state"]["last"]["total"], 5)

    # --- dynamic environment model -------------------------------------------

    def test_world_ttl_stale_and_missing(self):
        now = [1000.0]
        world = World(self.mem, clock=lambda: now[0], ttls={"desktop": 10, "project": 5})
        world.observe("desktop", Observation("DeskDive.MCP", {"available": True}, 0.9))
        world.observe("project", Observation("filesystem", {"matches": True}))
        snap = world.snapshot()
        self.assertEqual(snap["desktop"]["status"], "fresh")
        self.assertEqual(snap["desktop"]["confidence"], 0.9)
        self.assertEqual(snap["project"]["status"], "fresh")
        now[0] += 6
        snap = world.snapshot()
        self.assertEqual(snap["desktop"]["status"], "fresh")
        self.assertEqual(snap["project"]["status"], "stale")
        self.assertEqual(snap["project"]["age_s"], 6.0)
        summary = world.summary()
        self.assertEqual(summary["fresh"], ["desktop"])
        self.assertEqual(summary["stale"], ["project"])
        self.assertEqual(world.missing(["desktop", "project", "studio"]), ["project", "studio"])
        self.mem.world_set("manual", {"facts": {"x": 1}, "confidence": 1.0, "observed": now[0]})
        self.assertEqual(self.mem.world_all()["manual"]["facts"], {"x": 1})

    def test_world_refresh_uses_only_verified_read_probes(self):
        called = []

        def write_probe():
            called.append("write")
            return Observation("x", {"state": "buggy"})

        def desktop():
            called.append("desktop")
            return Observation("DeskDive.MCP", {"available": True}, 0.95)

        def oficina():
            called.append("oficina")
            return Observation("filesystem", {"state": "buggy"}, 0.5)

        def project():
            called.append("project")
            raise ConnectionError("offline")

        tools = {
            "desktop.observe": Tool({}, desktop),
            "project.inspect": Tool({}, project),
            "oficina.inspect": Tool({}, oficina),
            "studio.discover": Tool({}, write_probe, True, desktop),
        }
        now = [2000.0]
        world = World(self.mem, clock=lambda: now[0])
        report = world.refresh(tools)
        self.assertEqual(report["desktop"]["status"], "fresh")
        self.assertEqual(report["project"], {"status": "error", "error": "ConnectionError"})
        self.assertEqual(report["oficina"], {"status": "uncertain", "confidence": 0.5})
        self.assertEqual(report["studio"], {"status": "unavailable"})
        self.assertEqual(called, ["desktop", "project", "oficina"])
        stored = world.snapshot()
        self.assertEqual(set(stored), {"desktop"})
        self.assertEqual(stored["desktop"]["facts"], {"available": True})

    def test_world_context_excludes_stale_facts_and_invalidate(self):
        now = [300.0]
        world = World(self.mem, clock=lambda: now[0], ttls={"desktop": 10})
        world.observe("desktop", Observation("DeskDive.MCP", {"available": True}))
        world.observe("oficina", Observation("filesystem", {"state": "fixed"}))
        ctx = world.context()
        self.assertEqual(ctx["fresh"], ["desktop", "oficina"])
        self.assertEqual(
            ctx["facts"], {"desktop": {"available": True}, "oficina": {"state": "fixed"}}
        )
        now[0] += 11
        ctx = world.context()
        self.assertEqual(ctx["fresh"], ["oficina"])
        self.assertEqual(ctx["stale"], ["desktop"])
        self.assertEqual(ctx["facts"], {"oficina": {"state": "fixed"}})
        self.assertNotIn("facts", world.summary())
        self.assertEqual(world.invalidate(["oficina", "missing"]), ["oficina"])
        self.assertEqual(world.missing(["oficina", "desktop"]), ["oficina", "desktop"])
        self.assertEqual(world.invalidate(["oficina"]), [])

    def test_rule_planner_uses_fresh_world_facts(self):
        planner = RulePlanner()

        def propose(goal, facts):
            ctx = {"approved": []}
            if facts is not None:
                ctx["world"] = {"facts": facts}
            mission_doc = planner.propose(goal, self.catalog, ctx)
            return planner.last, plan_tools(mission_doc["steps"])

        fixed, tools = propose("corrigir oficina", {"oficina": {"state": "fixed", "passed": True}})
        self.assertEqual(fixed["world"], ["oficina"])
        self.assertEqual(fixed["environment"], {"oficina": "fixed"})
        self.assertEqual(fixed["operators"], ["oficina_recovery"])
        self.assertEqual(tools[0], "oficina.inspect")

        buggy, tools = propose("corrigir oficina", {"oficina": {"state": "buggy"}})
        self.assertEqual(buggy["environment"], {"oficina": "buggy"})
        self.assertEqual(buggy["operators"], ["oficina_recovery"])
        self.assertEqual(tools[0], "oficina.inspect")

        absent, tools = propose("corrigir oficina", {"oficina": {"state": "absent"}})
        self.assertEqual(absent["environment"], {"oficina": "absent"})
        self.assertEqual(absent["operators"], ["oficina"])
        self.assertEqual(tools, ["oficina.seed", "oficina.test", "oficina.fix", "oficina.test"])

        legacy, legacy_tools = propose("corrigir oficina", None)
        self.assertEqual(legacy["world"], ["oficina"])
        self.assertNotIn("environment", legacy)
        self.assertEqual(legacy["operators"], ["oficina"])
        self.assertEqual(legacy_tools, tools)
        stale, stale_tools = propose("corrigir oficina", {})
        self.assertEqual(stale["world"], ["oficina"])
        self.assertNotIn("environment", stale)
        self.assertEqual(stale_tools, tools)

        project, tools = propose(
            "criar projeto cronometro e testar", {"project": {"matches": True}}
        )
        self.assertEqual(project["environment"], {"project": "matches"})
        self.assertEqual(project["world"], ["project"])
        self.assertEqual(tools, ["project.test"])
        differ, tools = propose(
            "criar projeto cronometro e testar", {"project": {"matches": False}}
        )
        self.assertEqual(differ["environment"], {"project": "differs"})
        self.assertIn("project.inspect", tools)
        self.assertIn("project.build", tools)

    # --- workshop with deliberate fault --------------------------------------

    def test_oficina_cycle_detects_failure_and_verifies_fix(self):
        self.assertEqual(self.env.oficina_state(), "absent")
        self.assertFalse(self.env.oficina_inspect().facts["matches"])
        with self.assertRaises(PermissionError):
            self.env.oficina_test()
        seed = self.env.oficina_seed()
        self.assertEqual(sorted(seed), ["media.py", "test_media.py"])
        self.assertEqual(self.env.oficina_state(), "buggy")
        broken = self.env.oficina_test()
        self.assertFalse(broken.facts["passed"])
        self.assertEqual(broken.facts["state"], "buggy")
        self.assertIn("Ran 3 tests", broken.facts["summary"])
        with self.assertRaises(FileExistsError):
            self.env.oficina_seed()
        self.assertEqual(self.env.oficina_fix(), ["media.py"])
        self.assertEqual(self.env.oficina_state(), "fixed")
        self.assertTrue(self.env.oficina_test().facts["passed"])
        with self.assertRaises(FileExistsError):
            self.env.oficina_fix()
        with self.assertRaises(PermissionError):
            self.env.oficina_seed_undo(seed)  # preserving the fixed file
        self.env.oficina_fix_undo(["media.py"])
        self.assertEqual(self.env.oficina_state(), "buggy")
        self.env.oficina_seed_undo(seed)
        self.assertEqual(self.env.oficina_state(), "absent")

    def test_oficina_preserves_changed_files(self):
        seed = self.env.oficina_seed()
        target = self.env.oficina() / "media.py"
        target.write_text("# user edit\n", encoding="utf8")
        self.assertEqual(self.env.oficina_state(), "changed")
        self.assertFalse(self.env.oficina_inspect().facts["matches"])
        with self.assertRaises(PermissionError):
            self.env.oficina_test()
        with self.assertRaises(FileExistsError):
            self.env.oficina_fix()
        with self.assertRaises(PermissionError):
            self.env.oficina_seed_undo(seed)
        self.assertEqual(target.read_text(encoding="utf8"), "# user edit\n")

    # --- goal supervisor -----------------------------------------------------

    def test_agent_completes_workshop_then_uses_fresh_world_on_second_run(self):
        world = World(self.mem)
        agent = self.agent(world=world)
        first = agent.achieve("corrigir oficina")
        self.assertEqual(first["status"], "complete", first)
        self.assertEqual([a["status"] for a in first["attempts"]], ["complete"])
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        self.assertEqual(self.env.oficina_state(), "fixed")
        self.assertEqual(first["confidence"], 1.0)
        stored = world.snapshot()
        self.assertEqual(stored["oficina"]["facts"]["state"], "fixed")
        self.assertTrue(stored["oficina"]["facts"]["passed"])
        goal_events = [e for e in self.events if e["path"] == "goal"]
        refresh = [e for e in goal_events if e["kind"] == "world_refresh"]
        self.assertEqual(len(refresh), 1)
        self.assertEqual(refresh[0]["data"]["sources"], ["oficina"])
        self.assertEqual(refresh[0]["data"]["report"]["oficina"]["status"], "fresh")
        first_plan = next(e for e in goal_events if e["kind"] == "plan")
        self.assertEqual(first_plan["data"]["operators"], ["oficina"])
        self.assertEqual(first_plan["data"]["world"], ["oficina"])
        self.assertEqual(first_plan["data"]["environment"], {"oficina": "absent"})

        self.asks.clear()
        self.events.clear()
        second = agent.achieve("corrigir oficina")
        self.assertEqual(second["status"], "complete", second)
        self.assertEqual([a["status"] for a in second["attempts"]], ["complete"])
        self.assertEqual(self.asks, [])
        goal_events = [e for e in self.events if e["path"] == "goal"]
        self.assertFalse(any(e["kind"] == "world_refresh" for e in goal_events))
        plans = [e for e in goal_events if e["kind"] == "plan"]
        self.assertEqual(plans[0]["data"]["operators"], ["oficina_recovery"])
        self.assertEqual(plans[0]["data"]["environment"], {"oficina": "fixed"})
        self.assertEqual(plans[0]["data"]["world"], ["oficina"])
        self.assertEqual(self.mem.goal_get(second["id"])["status"], "complete")
        run = second["attempts"][0]["run"]
        verified = [
            r[0]
            for r in self.mem.db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='verified' AND tool LIKE 'oficina.%'",
                (run,),
            )
        ]
        self.assertEqual(verified, ["oficina.inspect", "oficina.test"])
        self.assertIsNotNone(self.mem.mission_get(run))

    def test_agent_without_world_replans_on_existing_workshop(self):
        self.env.oficina_seed()
        self.env.oficina_fix()
        agent = self.agent()
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual([a["status"] for a in result["attempts"]], ["failed", "complete"])
        self.assertEqual(result["attempts"][0]["failure"]["tool"], "oficina.seed")
        self.assertEqual(self.asks, ["oficina.seed"])
        plans = [e for e in self.events if e["path"] == "goal" and e["kind"] == "plan"]
        self.assertEqual(plans[1]["data"]["operators"], ["oficina_recovery"])
        self.assertIsNone(plans[0]["data"]["environment"])

    def test_agent_refreshes_stale_world_before_planning(self):
        now = [1000.0]
        world = World(self.mem, clock=lambda: now[0], ttls={"oficina": 30})
        world.observe(
            "oficina",
            Observation(
                "filesystem",
                {"project": "oficina", "state": "fixed", "matches": True, "passed": True},
            ),
        )
        now[0] += 31
        agent = self.agent(world=world)
        result = agent.achieve("corrigir oficina")
        # The stale "fixed" fact is refreshed to the real "absent" state before deciding.
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual([a["status"] for a in result["attempts"]], ["complete"])
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        goal_events = [e for e in self.events if e["path"] == "goal"]
        refresh = [e for e in goal_events if e["kind"] == "world_refresh"]
        self.assertEqual(len(refresh), 1)
        self.assertEqual(refresh[0]["data"]["sources"], ["oficina"])
        self.assertEqual(refresh[0]["data"]["report"]["oficina"]["status"], "fresh")
        plan = next(e for e in goal_events if e["kind"] == "plan")
        self.assertEqual(plan["data"]["operators"], ["oficina"])
        self.assertEqual(plan["data"]["environment"], {"oficina": "absent"})
        self.assertEqual(plan["data"]["world"], ["oficina"])
        snap = world.snapshot()
        self.assertEqual(snap["oficina"]["status"], "fresh")
        self.assertEqual(snap["oficina"]["facts"]["state"], "fixed")
        self.assertTrue(snap["oficina"]["facts"]["passed"])

    def test_agent_survives_failed_world_refresh(self):
        world = World(self.mem)

        def offline():
            raise ConnectionError("offline")

        self.tools["oficina.inspect"] = Tool({}, offline)
        agent = self.agent(world=world)
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        goal_events = [e for e in self.events if e["path"] == "goal"]
        refresh = next(e for e in goal_events if e["kind"] == "world_refresh")
        self.assertEqual(
            refresh["data"]["report"]["oficina"], {"status": "error", "error": "ConnectionError"}
        )
        plan = next(e for e in goal_events if e["kind"] == "plan")
        self.assertEqual(plan["data"]["operators"], ["oficina"])
        self.assertIsNone(plan["data"]["environment"])

    def test_agent_world_protocol_refreshes_custom_planner(self):
        now = [500.0]
        world = World(self.mem, clock=lambda: now[0], ttls={"oficina": 10})
        world.observe("oficina", Observation("filesystem", {"state": "fixed"}))
        now[0] += 11
        seen = []

        class NeedsWorld:
            name = "needs-world"
            last = None

            def propose(self, goal, catalog, context):
                facts = (context.get("world") or {}).get("facts", {})
                seen.append(dict(facts.get("oficina", {})))
                self.last = {"planner": "needs-world", "confidence": 0.7, "world": ["oficina"]}
                return mission(
                    {
                        "id": "s",
                        "tool": "math.sum",
                        "args": {"a": 2, "b": 5},
                        "after": ["$last.total", "eq", 7],
                    }
                )

        agent = self.agent(planner=NeedsWorld(), world=world)
        result = agent.achieve("somar 2 e 5")
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(seen, [{}, {"project": "oficina", "state": "absent", "matches": False}])
        goal_events = [e for e in self.events if e["path"] == "goal"]
        refreshes = [e for e in goal_events if e["kind"] == "world_refresh"]
        self.assertEqual(len(refreshes), 1)
        self.assertEqual(refreshes[0]["data"]["sources"], ["oficina"])

    def test_agent_invalidates_world_after_failed_attempt_and_never_overwrites(self):
        self.env.oficina_seed()
        target = self.env.oficina() / "media.py"
        target.write_text("# custom\n", encoding="utf8")
        world = World(self.mem)
        agent = self.agent(world=world)
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "stalled", result)
        self.assertEqual([a["status"] for a in result["attempts"]], ["failed"])
        self.assertEqual(self.asks, [])
        self.assertEqual(target.read_text(encoding="utf8"), "# custom\n")
        goal_events = [e for e in self.events if e["path"] == "goal"]
        plans = [e for e in goal_events if e["kind"] == "plan"]
        self.assertEqual(plans[0]["data"]["environment"], {"oficina": "changed"})
        # Attempt 1 refreshes the missing source; the failed attempt invalidates it again,
        # so attempt 2 refreshes once more before the repeated plan is blocked.
        refreshes = [e for e in goal_events if e["kind"] == "world_refresh"]
        self.assertEqual(len(refreshes), 2)
        snap = world.snapshot()
        self.assertEqual(snap["oficina"]["status"], "fresh")
        self.assertEqual(snap["oficina"]["facts"]["state"], "changed")

    def test_agent_uses_fresh_project_world_and_detects_tampering(self):
        world = World(self.mem)
        agent = self.agent(world=world)
        first = agent.achieve("criar projeto cronometro e testar")
        self.assertEqual(first["status"], "complete", first)
        self.assertEqual([a["status"] for a in first["attempts"]], ["complete"])
        self.assertEqual(self.asks, ["project.build"])
        plans = [e for e in self.events if e["path"] == "goal" and e["kind"] == "plan"]
        self.assertEqual(plans[0]["data"]["operators"], ["software"])
        self.assertEqual(plans[0]["data"]["environment"], {"project": "differs"})
        stored = world.snapshot()["project"]["facts"]
        self.assertTrue(stored["matches"])
        self.assertTrue(stored["passed"])

        self.asks.clear()
        self.events.clear()
        second = agent.achieve("criar projeto cronometro e testar")
        self.assertEqual(second["status"], "complete", second)
        self.assertEqual([a["status"] for a in second["attempts"]], ["complete"])
        self.assertEqual(self.asks, [])
        goal_events = [e for e in self.events if e["path"] == "goal"]
        self.assertFalse(any(e["kind"] == "world_refresh" for e in goal_events))
        plan = next(e for e in goal_events if e["kind"] == "plan")
        self.assertEqual(plan["data"]["operators"], ["software"])
        self.assertEqual(plan["data"]["environment"], {"project": "matches"})
        run = second["attempts"][0]["run"]
        verified = [
            r[0]
            for r in self.mem.db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='verified' AND tool LIKE 'project.%'",
                (run,),
            )
        ]
        self.assertEqual(verified, ["project.test"])

        # Tampering after the fresh observation: the test-only plan fails, the failed
        # attempt invalidates the source and the edited file is preserved.
        target = self.env.project() / "tempo.py"
        target.write_text("# custom\n", encoding="utf8")
        self.asks.clear()
        self.events.clear()
        third = agent.achieve("criar projeto cronometro e testar")
        self.assertEqual(third["status"], "denied", third)
        self.assertEqual([a["status"] for a in third["attempts"]], ["failed"])
        self.assertEqual(third["attempts"][0]["failure"]["category"], "permission")
        self.assertEqual(self.asks, [])
        self.assertEqual(target.read_text(encoding="utf8"), "# custom\n")
        self.assertNotIn("project", world.snapshot())

        # A fresh goal refreshes the truth first and still never overwrites the edit.
        self.asks.clear()
        fourth = agent.achieve("criar projeto cronometro e testar")
        self.assertEqual(fourth["status"], "stalled", fourth)
        self.assertEqual([a["status"] for a in fourth["attempts"]], ["failed", "failed"])
        self.assertEqual(self.asks, ["project.build"])
        self.assertEqual(target.read_text(encoding="utf8"), "# custom\n")
        self.assertEqual(
            world.snapshot()["project"]["facts"], {"matches": False, "project": "cronometro"}
        )

    def test_agent_repairs_buggy_workshop_after_failed_attempt(self):
        self.env.oficina_seed()
        agent = self.agent()
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual([a["status"] for a in result["attempts"]], ["failed", "complete"])
        self.assertEqual(result["attempts"][0]["failure"]["tool"], "oficina.seed")
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        self.assertEqual(self.env.oficina_state(), "fixed")
        run = result["attempts"][1]["run"]
        verified = [
            r[0]
            for r in self.mem.db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='verified' AND tool LIKE 'oficina.%'",
                (run,),
            )
        ]
        self.assertEqual(verified, ["oficina.inspect", "oficina.fix", "oficina.test"])

    def test_agent_reseeds_after_rollback_to_absent(self):
        real = self.tools["oficina.fix"]
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("transient write failure")
            return real.call()

        self.tools["oficina.fix"] = Tool(
            real.params, flaky, True, real.verify, real.undo, matches=real.matches, scope=real.scope
        )
        agent = self.agent()
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual([a["status"] for a in result["attempts"]], ["failed", "complete"])
        first_run = result["attempts"][0]["run"]
        rollbacks = [
            r[0]
            for r in self.mem.db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='rollback'", (first_run,)
            )
        ]
        self.assertEqual(rollbacks, ["oficina.seed"])
        self.assertEqual(self.env.oficina_state(), "fixed")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix", "oficina.seed", "oficina.fix"])
        run = result["attempts"][1]["run"]
        verified = [
            r[0]
            for r in self.mem.db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='verified' AND tool LIKE 'oficina.%'",
                (run,),
            )
        ]
        self.assertEqual(
            verified,
            ["oficina.inspect", "oficina.seed", "oficina.test", "oficina.fix", "oficina.test"],
        )

    def test_agent_never_overwrites_changed_workshop(self):
        self.env.oficina_seed()
        target = self.env.oficina() / "media.py"
        target.write_text("# custom\n", encoding="utf8")
        agent = self.agent()
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "stalled", result)
        self.assertEqual([a["status"] for a in result["attempts"]], ["failed", "failed"])
        self.assertEqual(self.asks, ["oficina.seed"])
        self.assertEqual(target.read_text(encoding="utf8"), "# custom\n")

    def test_agent_permission_denied_never_retries(self):
        agent = self.agent(allow=False)
        result = agent.achieve("corrigir oficina")
        self.assertEqual(result["status"], "denied", result)
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(result["attempts"][0]["failure"]["category"], "permission")
        self.assertEqual(self.asks, ["oficina.seed"])
        self.assertEqual(self.env.oficina_state(), "absent")

    def test_agent_stalls_repeated_plan_and_allows_one_communication_retry(self):
        calls = {"n": 0}

        def offline():
            calls["n"] += 1
            raise ConnectionError("offline")

        self.tools["probe.read"] = Tool({}, offline)
        plan = mission({"id": "read", "tool": "probe.read"})

        class Constant:
            name = "constant"
            last = {"planner": "constant", "confidence": 0.5}

            def propose(self, goal, catalog):
                return json.loads(json.dumps(plan))

        agent = self.agent(planner=Constant())
        result = agent.achieve("consultar sonda")
        self.assertEqual(result["status"], "stalled", result)
        self.assertEqual(len(result["attempts"]), 2)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(self.mem.goal_get(result["id"])["status"], "stalled")

        calls["n"] = 0

        def broken():
            calls["n"] += 1
            raise OSError("permanent")

        self.tools["probe.read"] = Tool({}, broken)
        agent = self.agent(planner=Constant())
        result = agent.achieve("consultar sonda")
        self.assertEqual(result["status"], "stalled", result)
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(calls["n"], 1)

    def test_agent_pause_resume_and_checkpoint_rules(self):
        state = {"n": 0, "limit": 1}
        events = []

        def emit(event):
            events.append(event)
            if event["kind"] == "verified":
                state["n"] += 1

        self.allowed = True
        runner = Engine(
            self.mem,
            self.tools,
            allow=lambda n, a: True,
            stop=lambda: state["limit"] is not None and state["n"] >= state["limit"],
            emit=emit,
        )
        world = World(self.mem)
        agent = Agent(runner, world=world, emit=events.append)
        paused = agent.achieve("somar 10 e 7; somar 25 e 17")
        self.assertEqual(paused["status"], "paused", paused)
        self.assertEqual([a["status"] for a in paused["attempts"]], ["paused"])
        record = self.mem.goal_get(paused["id"])
        self.assertEqual(record["status"], "paused")
        run_id = paused["attempts"][0]["run"]
        self.assertEqual(self.mem.mission_get(run_id), record["state"]["current"]["mission"])

        state["limit"] = None
        events.clear()
        resumed = agent.achieve(resume=paused["id"])
        self.assertEqual(resumed["status"], "complete", resumed)
        self.assertEqual(resumed["confidence"], 1.0)
        self.assertEqual([a["status"] for a in resumed["attempts"]], ["complete"])
        self.assertEqual(self.mem.goal_get(paused["id"])["status"], "complete")
        row = self.mem.db.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
        self.assertEqual(row[0], "complete")
        totals = [
            json.loads(value)["total"]
            for (value,) in self.mem.db.execute(
                "SELECT value FROM events WHERE run=? AND kind='verified' AND tool='math.sum' ORDER BY rowid",
                (run_id,),
            )
        ]
        self.assertEqual(totals, [17, 42])
        self.assertTrue(any(e["path"] == "goal" and e["kind"] == "resume" for e in events))
        with self.assertRaises(ValueError):
            agent.achieve(resume=paused["id"])
        with self.assertRaises(ValueError):
            agent.achieve(resume="missing")

    def _pausing_engine(self, limit):
        state = {"verified": 0, "limit": limit}

        def emit(event):
            if event["kind"] == "verified":
                state["verified"] += 1
            self.events.append(event)

        runner = Engine(
            self.mem,
            self.tools,
            allow=lambda n, a: self.asks.append(n) or True,
            stop=lambda: state["limit"] is not None and state["verified"] >= state["limit"],
            emit=emit,
        )
        return runner, state

    def test_resume_revalidates_latest_write_per_shared_scope(self):
        store = {"value": 0, "calls": []}

        def observe_value():
            return Observation("sim.chain", {"value": store["value"]})

        def bump(amount):
            def call():
                store["value"] += amount
                store["calls"].append(amount)
                return store["value"]

            return call

        self.tools["chain.one"] = Tool(
            {}, bump(1), True, observe_value, matches=lambda r, f: f["value"] == r, scope="value"
        )
        self.tools["chain.two"] = Tool(
            {}, bump(2), True, observe_value, matches=lambda r, f: f["value"] == r, scope="value"
        )
        plan = mission(
            {"id": "a", "tool": "chain.one", "after": ["$last.value", "eq", 1]},
            {"id": "b", "tool": "chain.two", "after": ["$last.value", "eq", 3], "needs": ["a"]},
            {"id": "c", "tool": "chain.one", "after": ["$last.value", "eq", 4], "needs": ["b"]},
        )
        runner, state = self._pausing_engine(2)
        paused = runner.run(plan)
        self.assertEqual(paused["status"], "paused", paused)
        self.assertEqual(len(paused["state"]["undo"]), 2)
        self.assertEqual(len(paused["state"]["undo"][0]), 6)
        self.assertEqual(store, {"value": 3, "calls": [1, 2]})
        state["limit"] = None
        resumed = runner.run(plan, paused["id"])
        self.assertEqual(resumed["status"], "complete", resumed)
        self.assertEqual(store, {"value": 4, "calls": [1, 2, 1]})

    def test_resume_still_checks_independent_scopes(self):
        store = {"value": 0, "other": 0, "calls": []}

        def observe(name):
            return lambda: Observation("sim." + name, {name: store[name]})

        def bump(name, amount):
            def call():
                store[name] += amount
                store["calls"].append(name)
                return store[name]

            return call

        self.tools["value.one"] = Tool(
            {},
            bump("value", 1),
            True,
            observe("value"),
            matches=lambda r, f: f["value"] == r,
            scope="value",
        )
        self.tools["other.one"] = Tool(
            {},
            bump("other", 1),
            True,
            observe("other"),
            matches=lambda r, f: f["other"] == r,
            scope="other",
        )
        self.tools["value.two"] = Tool(
            {},
            bump("value", 2),
            True,
            observe("value"),
            matches=lambda r, f: f["value"] == r,
            scope="value",
        )
        plan = mission(
            {"id": "a", "tool": "value.one", "after": ["$last.value", "eq", 1]},
            {"id": "b", "tool": "other.one", "after": ["$last.other", "eq", 1], "needs": ["a"]},
            {"id": "c", "tool": "value.two", "after": ["$last.value", "eq", 3], "needs": ["b"]},
        )
        runner, state = self._pausing_engine(2)
        paused = runner.run(plan)
        self.assertEqual(paused["status"], "paused", paused)
        store["value"] = 99
        state["limit"] = None
        with self.assertRaises(VerificationError):
            runner.run(plan, paused["id"])
        self.assertEqual(store["calls"], ["value", "other"])
        row = self.mem.db.execute("SELECT status FROM runs WHERE id=?", (paused["id"],)).fetchone()
        self.assertEqual(row[0], "paused")

    def test_resume_default_scope_keeps_strict_argument_checks(self):
        slots = {}

        def put(slot, value):
            slots[slot] = value
            return value

        def observe_slots(**_):
            return Observation("sim.slots", {"slots": dict(slots)})

        self.tools["plain.put"] = Tool(
            {"slot": str, "value": int},
            put,
            True,
            observe_slots,
            matches=lambda r, f: r in f["slots"].values(),
        )
        self.tools["plain.read"] = Tool({}, lambda: observe_slots())
        plan = mission(
            {
                "id": "a",
                "tool": "plain.put",
                "args": {"slot": "a", "value": 11},
                "after": ["$last.slots.a", "eq", 11],
            },
            {
                "id": "b",
                "tool": "plain.put",
                "args": {"slot": "b", "value": 22},
                "after": ["$last.slots.b", "eq", 22],
                "needs": ["a"],
            },
            {"id": "c", "tool": "plain.read", "needs": ["b"]},
        )
        runner, state = self._pausing_engine(2)
        paused = runner.run(plan)
        self.assertEqual(paused["status"], "paused", paused)
        self.assertEqual(slots, {"a": 11, "b": 22})
        slots["a"] = 99
        state["limit"] = None
        with self.assertRaises(VerificationError):
            runner.run(plan, paused["id"])
        self.assertEqual(slots, {"a": 99, "b": 22})

    def test_agent_resume_after_pause_between_chained_oficina_writes(self):
        runner, state = self._pausing_engine(3)
        agent = Agent(runner, emit=self.events.append)
        paused = agent.achieve("corrigir oficina")
        self.assertEqual(paused["status"], "paused", paused)
        self.assertEqual([a["status"] for a in paused["attempts"]], ["paused"])
        self.assertEqual(self.env.oficina_state(), "fixed")
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        run_id = paused["attempts"][0]["run"]
        snapshot = json.loads(
            self.mem.db.execute("SELECT snapshot FROM runs WHERE id=?", (run_id,)).fetchone()[0]
        )
        self.assertEqual(len(snapshot["undo"]), 2)
        self.assertEqual(self.mem.goal_get(paused["id"])["status"], "paused")

        state["limit"] = None
        resumed = agent.achieve(resume=paused["id"])
        self.assertEqual(resumed["status"], "complete", resumed)
        self.assertEqual(resumed["confidence"], 1.0)
        self.assertEqual(self.env.oficina_state(), "fixed")
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        self.assertEqual(self.mem.goal_get(paused["id"])["status"], "complete")
        verified = [
            row[0]
            for row in self.mem.db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='verified' AND tool LIKE 'oficina.%' ORDER BY rowid",
                (run_id,),
            )
        ]
        self.assertEqual(verified, ["oficina.seed", "oficina.test", "oficina.fix", "oficina.test"])

    def test_agent_resume_rejects_diverged_chained_workshop(self):
        runner, state = self._pausing_engine(3)
        agent = Agent(runner, emit=self.events.append)
        paused = agent.achieve("corrigir oficina")
        self.assertEqual(paused["status"], "paused", paused)
        target = self.env.oficina() / "media.py"
        target.write_text("# custom\n", encoding="utf8")
        state["limit"] = None
        with self.assertRaises(VerificationError):
            agent.achieve(resume=paused["id"])
        self.assertEqual(target.read_text(encoding="utf8"), "# custom\n")
        self.assertEqual(self.asks, ["oficina.seed", "oficina.fix"])
        self.assertEqual(self.mem.goal_get(paused["id"])["status"], "paused")

    def test_agent_unplanned_goal(self):
        agent = self.agent()
        result = agent.achieve("dançar tango")
        self.assertEqual(result["status"], "unplanned", result)
        self.assertEqual(result["attempts"], [])
        self.assertEqual(self.mem.goal_get(result["id"])["status"], "unplanned")
        self.assertTrue(any(e["path"] == "goal" and e["kind"] == "unplanned" for e in self.events))

    # --- reusable skills -----------------------------------------------------

    def test_derive_review_and_reuse_read_only_skill(self):
        runner = self.engine()
        planner = RulePlanner()
        mission_doc = planner.propose("somar 10 e 7", self.catalog, {"approved": []})
        run = runner.run(mission_doc)
        self.assertEqual(run["status"], "complete")
        rid = run["id"]
        self.mem.mission_put(rid, mission_doc)

        agent = self.agent()
        unplanned = agent.achieve("usar habilidade somar_dez_sete")
        self.assertEqual(unplanned["status"], "unplanned", unplanned)
        self.assertEqual(self.asks, [])

        proposal = derive(runner, rid, None, "somar_dez_sete")
        self.assertEqual(proposal["name"], "somar_dez_sete")
        self.assertEqual(proposal["steps"][0]["tool"], "math.sum")
        self.assertEqual(proposal["steps"][0]["args"], {"a": 10, "b": 7})
        compile_plan(mission(proposal["steps"][0], proposal["steps"][1]), self.tools, {})
        self.mem.propose(proposal["name"], proposal["steps"])
        self.assertNotIn("somar_dez_sete", self.mem.approved())
        self.mem.review(proposal["name"], proposal["steps"])
        self.assertIn("somar_dez_sete", self.mem.approved())

        self.events.clear()
        used = agent.achieve("usar habilidade somar_dez_sete")
        self.assertEqual(used["status"], "complete", used)
        totals = []
        for (value,) in self.mem.db.execute(
            "SELECT value FROM events WHERE run=? AND kind='verified' AND tool='math.sum'",
            (used["attempts"][0]["run"],),
        ):
            totals.append(json.loads(value)["total"])
        self.assertEqual(totals, [17])
        plan_event = next(e for e in self.events if e["path"] == "goal" and e["kind"] == "plan")
        self.assertEqual(plan_event["data"]["operators"], ["skill"])
        self.assertEqual(plan_event["data"]["confidence"], 1.0)

    def test_derive_write_skill_requires_opt_in_and_reuse_needs_approval(self):
        self.env.oficina_seed()
        runner = self.engine()
        fix_mission = mission(
            {
                "id": "repair",
                "tool": "oficina.fix",
                "after": ["$last.passed", "eq", True],
            }
        )
        run = runner.run(fix_mission)
        self.assertEqual(run["status"], "complete")
        rid = run["id"]
        self.mem.mission_put(rid, fix_mission)
        with self.assertRaises(ValueError):
            derive(runner, rid, None, "corrigir_media")
        proposal = derive(runner, rid, None, "corrigir_media", allow_writes=True)
        self.assertEqual(proposal["steps"][0]["tool"], "oficina.fix")
        self.assertIn("after", proposal["steps"][0])
        compile_plan(mission(proposal["steps"][0]), self.tools, {})
        self.mem.propose(proposal["name"], proposal["steps"])
        self.mem.review(proposal["name"], proposal["steps"])
        self.env.oficina_fix_undo(["media.py"])
        self.assertEqual(self.env.oficina_state(), "buggy")
        self.asks.clear()
        agent = self.agent()
        used = agent.achieve("usar habilidade corrigir_media")
        self.assertEqual(used["status"], "complete", used)
        self.assertEqual(self.asks, ["oficina.fix"])
        self.assertEqual(self.env.oficina_state(), "fixed")

    # --- optional intelligence providers -------------------------------------

    def test_provider_protocol_validation(self):
        with self.assertRaises(ValueError):
            OpenAICompatible("http://example.com/v1", "model")
        with self.assertRaises(ValueError):
            OpenAICompatible("ftp://localhost/v1", "model")
        with self.assertRaises(ValueError):
            OpenAICompatible("https://example.com/v1", "")
        ok = OpenAICompatible("https://api.example.com/v1/", "model")
        self.assertEqual(ok.url, "https://api.example.com/v1/chat/completions")
        with patch.dict(
            os.environ, {"GENESIS_LLM_URL": "", "GENESIS_LLM_MODEL": "", "GENESIS_LLM_KEY": ""}
        ):
            with self.assertRaises(ValueError):
                OpenAICompatible.from_env()
        with patch.dict(
            os.environ,
            {"GENESIS_LLM_URL": "http://127.0.0.1:11434/v1", "GENESIS_LLM_MODEL": "local"},
        ):
            configured = OpenAICompatible.from_env()
            self.assertEqual(configured.model, "local")
            self.assertEqual(configured.url, "http://127.0.0.1:11434/v1/chat/completions")

    def test_llm_planner_http_roundtrip_and_agent_execution(self):
        planned = mission(
            {
                "id": "sum",
                "tool": "math.sum",
                "args": {"a": 2, "b": 3},
                "after": ["$last.total", "eq", 5],
            }
        )
        received = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                received.append(
                    {
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "body": json.loads(self.rfile.read(length).decode("utf8")),
                    }
                )
                payload = json.dumps(
                    {
                        "choices": [
                            {"message": {"content": "```json\n" + json.dumps(planned) + "\n```"}}
                        ]
                    }
                ).encode("utf8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            provider = OpenAICompatible(
                f"http://127.0.0.1:{server.server_port}/v1", "local-model", api_key="token"
            )
            planner = AutoPlanner(llm=LLMPlanner(provider))
            proposal = planner.propose("faz aquela conta secreta", self.catalog, {"approved": []})
            self.assertEqual(proposal["id"], "test_goal")
            self.assertEqual(planner.last["planner"], "llm")
            self.assertEqual(planner.last["confidence"], 0.6)
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0]["path"], "/v1/chat/completions")
            self.assertEqual(received[0]["auth"], "Bearer token")
            self.assertEqual(received[0]["body"]["model"], "local-model")
            self.assertEqual(received[0]["body"]["messages"][0]["role"], "system")
            self.assertIn("faz aquela conta secreta", received[0]["body"]["messages"][1]["content"])

            agent = self.agent(planner=planner)
            result = agent.achieve("faz aquela conta secreta")
            self.assertEqual(result["status"], "complete", result)
            self.assertEqual(result["confidence"], 0.6)
            run_id = result["attempts"][0]["run"]
            row = self.mem.db.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
            self.assertEqual(row[0], "complete")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_invalid_provider_plan_is_recorded_and_not_repeated(self):
        class Bad:
            def complete(self, system, prompt):
                return "sorry, no json here"

        planner = AutoPlanner(llm=LLMPlanner(Bad()))
        with self.assertRaises(ValueError):
            planner.propose("faz algo estranho", self.catalog, {"approved": []})
        agent = self.agent(planner=planner)
        result = agent.achieve("faz algo estranho")
        self.assertEqual(result["status"], "stalled", result)
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(result["attempts"][0]["status"], "invalid_plan")
        self.assertEqual(result["attempts"][0]["failure"]["category"], "planning")
        kinds = [e["kind"] for e in self.events if e["path"] == "goal"]
        self.assertIn("plan_failed", kinds)
        self.assertIn("stalled", kinds)
        self.assertEqual(self.mem.goal_get(result["id"])["status"], "stalled")

    # --- CLI end-to-end (no external integrations) ---------------------------

    def invoke(self, home, *args, code=0, answer=None):
        env = {**os.environ, "GENESIS_HOME": str(home)}
        result = subprocess.run(
            [sys.executable, "-m", "genesis", *args],
            capture_output=True,
            text=True,
            env=env,
            input=answer,
            timeout=40,
        )
        self.assertEqual(result.returncode, code, result.stderr[-500:])
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def test_cli_goal_pause_resume_world_and_skills(self):
        home = self.path / "cli home"
        out = self.invoke(home, "goal", "somar 10 e 7; somar 25 e 17", "--pause-after", "1", code=1)
        paused = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(paused["status"], "paused")
        self.assertEqual(paused["attempts"][0]["status"], "paused")
        run_id = paused["attempts"][0]["run"]

        out = self.invoke(home, "goal", "--resume", paused["id"])
        resumed = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(resumed["status"], "complete")
        self.assertEqual(resumed["confidence"], 1.0)
        self.assertEqual(resumed["id"], paused["id"])

        goals = json.loads(self.invoke(home, "goals"))
        self.assertIn(
            [paused["id"], "somar 10 e 7; somar 25 e 17", "complete"], [g[:3] for g in goals]
        )
        world = json.loads(self.invoke(home, "world"))
        self.assertEqual(world, {})

        proposal_path = Path(
            self.invoke(home, "derive", "--run-id", run_id, "--name", "somar_cli").strip()
        )
        self.assertTrue(proposal_path.is_file())
        proposal = json.loads(proposal_path.read_text(encoding="utf8"))
        self.assertEqual(proposal["name"], "somar_cli")
        self.assertEqual(proposal["steps"][0]["tool"], "math.sum")
        self.invoke(home, "propose", str(proposal_path))
        self.invoke(home, "review", str(proposal_path), answer="APROVAR\n")
        out = self.invoke(home, "goal", "usar habilidade somar_cli")
        used = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(used["status"], "complete")
        verified = [json.loads(line) for line in out.splitlines()]
        totals = [
            row["data"]["total"]
            for row in verified
            if row.get("kind") == "verified" and row.get("tool") == "math.sum"
        ]
        self.assertEqual(totals, [17, 42])

        out = self.invoke(home, "goal", "corrigir oficina", answer="SIM\nSIM\n")
        fixed = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(fixed["status"], "complete")
        world = json.loads(self.invoke(home, "world"))
        self.assertEqual(world["oficina"]["status"], "fresh")
        self.assertEqual(world["oficina"]["facts"]["state"], "fixed")
        self.assertTrue(world["oficina"]["facts"]["passed"])

        workshop_run = fixed["attempts"][0]["run"]
        err = subprocess.run(
            [
                sys.executable,
                "-m",
                "genesis",
                "derive",
                "--run-id",
                workshop_run,
                "--name",
                "oficina_cli",
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "GENESIS_HOME": str(home)},
            timeout=40,
        )
        self.assertEqual(err.returncode, 2)
        self.assertNotIn("Traceback", err.stderr)
        self.assertIn("read-only skill", err.stderr)
        write_proposal = Path(
            self.invoke(
                home,
                "derive",
                "--run-id",
                workshop_run,
                "--name",
                "oficina_cli",
                "--allow-writes",
            ).strip()
        )
        self.assertTrue(write_proposal.is_file())
        self.assertIn("oficina.fix", write_proposal.read_text(encoding="utf8"))

        unsupported = self.invoke(home, "goal", "usar habilidade fantasma", code=1)
        self.assertEqual(json.loads(unsupported.strip().splitlines()[-1])["status"], "unplanned")

    def test_cli_chained_workshop_resume_and_divergence(self):
        home = self.path / "cli chain"
        out = self.invoke(
            home, "goal", "corrigir oficina", "--pause-after", "3", code=1, answer="SIM\nSIM\n"
        )
        paused = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(paused["status"], "paused")
        db = sqlite3.connect(home / "genesis.sqlite3")
        before = db.execute("SELECT COALESCE(MAX(rowid), 0) FROM events").fetchone()[0]
        db.close()
        out = self.invoke(home, "goal", "--resume", paused["id"])
        resumed = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(resumed["status"], "complete")
        self.assertEqual(resumed["confidence"], 1.0)
        rows = [json.loads(line) for line in out.strip().splitlines() if line.startswith("{")]
        self.assertEqual([r for r in rows if r.get("kind") == "authorization"], [])
        verified = [
            r.get("tool") for r in rows if r.get("kind") == "verified" and r.get("path") != "goal"
        ]
        self.assertEqual(verified, ["oficina.test", ""])
        db = sqlite3.connect(home / "genesis.sqlite3")
        new_grants = db.execute(
            "SELECT tool FROM events WHERE run=? AND kind='granted' AND rowid>?",
            (resumed["attempts"][-1]["run"], before),
        ).fetchall()
        all_grants = db.execute(
            "SELECT tool FROM events WHERE run=? AND kind='granted' ORDER BY rowid",
            (resumed["attempts"][-1]["run"],),
        ).fetchall()
        db.close()
        self.assertEqual(new_grants, [])
        self.assertEqual(all_grants, [("oficina.seed",), ("oficina.fix",)])
        self.assertEqual(
            [
                r.get("tool")
                for r in rows
                if r.get("path") == "goal" and r.get("kind") == "complete"
            ],
            [""],
        )

        home2 = self.path / "cli diverge"
        out = self.invoke(
            home2, "goal", "corrigir oficina", "--pause-after", "3", code=1, answer="SIM\nSIM\n"
        )
        paused2 = json.loads(out.strip().splitlines()[-1])
        media2 = home2 / "oficina" / "media.py"
        fixed2 = media2.read_bytes()
        media2.write_text("# custom\n", encoding="utf8")
        refused = subprocess.run(
            [sys.executable, "-m", "genesis", "goal", "--resume", paused2["id"]],
            capture_output=True,
            text=True,
            env={**os.environ, "GENESIS_HOME": str(home2)},
            timeout=40,
        )
        self.assertEqual(refused.returncode, 2)
        self.assertNotIn("Traceback", refused.stderr)
        self.assertIn("checkpoint diverged", refused.stderr)
        self.assertEqual(media2.read_text(encoding="utf8"), "# custom\n")
        goals = json.loads(self.invoke(home2, "goals"))
        self.assertIn([paused2["id"], "corrigir oficina", "paused"], [g[:3] for g in goals])

        media2.write_bytes(fixed2)
        out = self.invoke(home2, "goal", "--resume", paused2["id"])
        self.assertEqual(json.loads(out.strip().splitlines()[-1])["status"], "complete")
        self.assertEqual(media2.read_bytes(), fixed2)

    def test_cli_world_aware_second_run_without_approvals(self):
        home = self.path / "cli world"
        out = self.invoke(home, "goal", "corrigir oficina", answer="SIM\nSIM\n")
        first = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(first["status"], "complete")
        self.assertEqual([a["status"] for a in first["attempts"]], ["complete"])
        db = sqlite3.connect(home / "genesis.sqlite3")
        first_grants = [
            r[0]
            for r in db.execute(
                "SELECT tool FROM events WHERE run=? AND kind='granted' ORDER BY rowid",
                (first["attempts"][0]["run"],),
            )
        ]
        db.close()
        self.assertEqual(first_grants, ["oficina.seed", "oficina.fix"])
        rows = [json.loads(line) for line in out.strip().splitlines() if line.startswith("{")]
        refresh = [r for r in rows if r.get("path") == "goal" and r.get("kind") == "world_refresh"]
        self.assertEqual(len(refresh), 1)
        self.assertEqual(refresh[0]["data"]["sources"], ["oficina"])
        self.assertEqual(refresh[0]["data"]["report"]["oficina"]["status"], "fresh")

        out = self.invoke(home, "goal", "corrigir oficina", answer="")
        second = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(second["status"], "complete")
        self.assertEqual([a["status"] for a in second["attempts"]], ["complete"])
        rows = [json.loads(line) for line in out.strip().splitlines() if line.startswith("{")]
        self.assertEqual([r for r in rows if r.get("kind") == "authorization"], [])
        db = sqlite3.connect(home / "genesis.sqlite3")
        second_grants = db.execute(
            "SELECT tool FROM events WHERE run=? AND kind='granted'",
            (second["attempts"][0]["run"],),
        ).fetchall()
        db.close()
        self.assertEqual(second_grants, [])
        self.assertEqual(
            [r for r in rows if r.get("path") == "goal" and r.get("kind") == "world_refresh"], []
        )
        plan = next(r for r in rows if r.get("path") == "goal" and r.get("kind") == "plan")
        self.assertEqual(plan["data"]["operators"], ["oficina_recovery"])
        self.assertEqual(plan["data"]["environment"], {"oficina": "fixed"})
        verified = [
            r.get("tool") for r in rows if r.get("kind") == "verified" and r.get("path") != "goal"
        ]
        self.assertEqual(verified, ["oficina.inspect", "oficina.test", ""])


if __name__ == "__main__":
    unittest.main()

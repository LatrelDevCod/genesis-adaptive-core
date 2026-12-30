import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from genesis.adapters import Adapters
from genesis.engine import Engine, Tool, VerificationError, category
from genesis.memory import Memory
from genesis.paths import DATA, ROOT
from genesis.perception import Cache, Observation, relative, select
from genesis.planning import Deterministic, load


def mission(*steps, **options):
    return dict(schema=2, id="test", steps=list(steps), **options)


def sample(i):
    return load(next((ROOT / "missions").glob(f"{i:02}*.json")))


def read(n="a", **options):
    return dict(id=n, tool="read", **options)


def write(**options):
    return dict(id="w", tool="write", after=["$last.value", "eq", 1], **options)


class Core(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=DATA)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.env = Adapters(self.path)
        self.addCleanup(self.env.stack.close)
        self.mem = Memory(self.path / "m.db")
        self.addCleanup(self.mem.close)
        self.events = []
        self.calls = []
        self.value = 0

        def get():
            self.calls.append("read")
            return Observation("lab", dict(value=self.value))

        def put():
            self.calls.append("write")
            self.value += 1
            return self.value - 1

        def undo(n):
            self.value = n

        self.tools = dict(
            self.env.tools(), read=Tool({}, get), write=Tool({}, put, True, get, undo)
        )
        self.runner = Engine(self.mem, self.tools, allow=lambda *_: True, emit=self.events.append)

    def invalid(self, m):
        with self.assertRaises(ValueError):
            self.runner.run(m)
        self.assertEqual(self.calls, [])

    def test_version(self):
        self.invalid(dict(mission(read()), schema=True))

    def test_full_preflight(self):
        self.invalid(mission(write(), dict(id="bad", tool="os.system")))

    def test_hidden_branch(self):
        self.invalid(
            mission(
                dict(id="b", branch=[1, "eq", 1], then=[write()], **{"else": [read(shell="cmd")]})
            )
        )

    def test_strict_vars(self):
        self.invalid(mission(read(), vars=dict(x=dict(type="int", value=True))))

    def test_unknown_reference(self):
        self.invalid(mission(read(before=["$unknown", "eq", 0])))

    def test_type_at_dispatch(self):
        s = sample(3)
        s["steps"][1]["args"]["b"] = "$last.total"
        self.tools["math.sum"] = Tool(
            {"a": int, "b": int}, lambda **_: Observation("x", {"total": True})
        )
        s["steps"][0].pop("after")
        self.assertEqual(self.runner.run(s)["status"], "failed")
        self.assertEqual(sum(x["kind"] == "dispatch" for x in self.events), 1)

    def test_injection_fields(self):
        self.invalid(mission(read(args={"command": "shell"})))

    def test_parse_duplicate(self):
        f = self.path / "d.json"
        f.write_text('{"id":"a","id":"b"}')
        with self.assertRaises(ValueError):
            load(f)

    def test_parse_nonfinite(self):
        f = self.path / "d.json"
        f.write_text('{"a":NaN}')
        with self.assertRaises(ValueError):
            load(f)

    def test_cycle(self):
        self.invalid(mission(read(needs=["b"]), read("b", needs=["a"])))

    def test_dependency(self):
        self.runner.run(mission(read(needs=["b"]), read("b")))
        self.assertEqual(
            [e["path"] for e in self.events if e["kind"] == "dispatch"], ["b.0", "a.0"]
        )

    def test_recursive(self):
        s = dict(id="x", skill="foo")
        self.invalid(mission(s, skills={"foo": [s]}))

    def test_limit(self):
        self.invalid(mission(read(repeat=21)))

    def test_budget(self):
        self.assertEqual(self.runner.run(mission(read(repeat=3), budget=2))["status"], "failed")
        self.assertEqual(self.calls, ["read"])

    def test_write_requires_postcondition(self):
        self.invalid(mission(dict(id="x", tool="write")))

    def test_write_no_fallback(self):
        self.invalid(mission(write(fallback=["read"])))

    def test_write_no_retry(self):
        self.invalid(mission(write(attempts=2)))

    def test_wait_read_only(self):
        self.invalid(mission(dict(id="x", wait="write", until=[1, "eq", 1])))

    def test_deny_default(self):
        self.assertEqual(Engine(self.mem, self.tools).run(mission(write()))["status"], "failed")
        self.assertFalse(self.calls)

    def test_no_verifier(self):
        self.tools["write"] = Tool({}, lambda: self.calls.append("bad"), True)
        self.assertEqual(self.runner.run(mission(write()))["status"], "failed")
        self.assertFalse(self.calls)

    def test_precondition(self):
        self.runner.run(mission(write(before=[False, "eq", 0])))
        self.assertFalse(self.calls)

    def test_skip(self):
        self.runner.run(mission(write(when=[2, "lt", 1])))
        self.assertFalse(self.calls)

    def test_write_rollback(self):
        s = write()
        s["after"][-1] = 99
        self.assertEqual(self.runner.run(mission(s))["status"], "failed")
        self.assertEqual(self.value, 0)
        self.assertIn("rollback", [e["kind"] for e in self.events])

    def test_ambiguous_timeout(self):
        def dropped():
            self.calls.append("sent")
            raise TimeoutError()

        self.tools["write"] = Tool({}, dropped, True, self.tools["read"].call)
        r = self.runner.run(mission(write()))
        self.assertEqual((r["status"], self.calls), ("uncertain", ["sent"]))
        with self.assertRaises(ValueError):
            self.runner.run(mission(write()), r["id"])

    def test_keyboard_interrupt(self):
        def interrupt():
            raise KeyboardInterrupt()

        self.tools["write"] = Tool({}, interrupt, True, self.tools["read"].call)
        self.assertEqual(self.runner.run(mission(write()))["status"], "uncertain")

    def test_resume_once(self):
        self.runner.stop = lambda: self.value == 1
        m = mission(write(), read())
        p = self.runner.run(m)
        self.assertEqual(p["status"], "paused")
        self.runner.stop = lambda: False
        self.assertEqual(self.runner.run(m, p["id"])["status"], "complete")
        self.assertEqual(self.calls.count("write"), 1)
        with self.assertRaises(ValueError):
            self.runner.run(m, p["id"])

    def test_drift(self):
        self.runner.stop = lambda: self.value == 1
        m = mission(write(), read())
        p = self.runner.run(m)
        self.value = 4
        with self.assertRaises(VerificationError):
            self.runner.run(m, p["id"])
        self.assertEqual(self.value, 4)

    def test_checkpoint_binding(self):
        self.runner.stop = lambda: True
        r = self.runner.run(mission(read()))
        with self.assertRaises(ValueError):
            self.runner.run(mission(write()), r["id"])

    def test_selector(self):
        nodes = [dict(id=3, role="button"), dict(id=2, role="button", protected=True)]
        self.assertEqual(select(nodes, dict(role="button"))["id"], 3)
        with self.assertRaises(LookupError):
            select(nodes * 2, dict(role="button"))

    def test_screen(self):
        b = dict(x=-1920, y=0, width=1920, height=1080)
        self.assertEqual(relative(b, 1, 1), (-1, 1079))
        with self.assertRaises(ValueError):
            relative(b, -1, 0)

    def test_cache(self):
        cache = Cache()
        getter = Mock(return_value=12)
        for ttl in (4, 4, 0):
            cache.read("one", ttl, getter)
        cache.invalidate()
        cache.read("one", 4, getter)
        self.assertEqual(getter.call_count, 3)

    def test_changes(self):
        d = Observation("sim", dict(a=1, b=0)).document()
        self.assertEqual(Observation("sim", dict(b=1, c=2)).document(d)["changes"], ["a", "b", "c"])

    def test_low_confidence(self):
        self.tools["read"] = Tool({}, lambda: Observation("test", {}, 0.1))
        self.assertEqual(self.runner.run(mission(read()))["status"], "failed")

    def test_wait(self):
        values = iter([False, True])
        self.tools["read"] = Tool({}, lambda: Observation("test", dict(ok=next(values))))
        r = self.runner.run(
            mission(dict(id="wait", wait="read", until=["$last.ok", "eq", True], attempts=2))
        )
        self.assertEqual(r["status"], "complete")

    def test_rank(self):
        def broken():
            self.calls.append("broken")
            raise ConnectionError()

        self.tools["primary"] = Tool({}, broken)
        m = mission(dict(id="a", tool="primary", fallback=["read"]))
        for i in range(2):
            self.assertEqual(self.runner.run(m)["status"], "complete")
        self.assertEqual(self.calls, ["broken", "read", "read"])

    def test_unknown_permission_no_retry(self):
        self.tools["primary"] = Tool({}, Mock(side_effect=PermissionError))
        self.runner.run(mission(dict(id="a", tool="primary", fallback=["read"])))
        self.assertFalse(self.calls)

    def test_decay(self):
        self.mem.learn("a", "b", True)
        self.assertEqual(self.mem.strategy("a", "b")[1], "verified")
        with patch("genesis.memory.time.time", return_value=time.time() + 31 * 86400):
            self.assertEqual(self.mem.strategy("a", "b"), (0.5, "stale"))

    def test_review(self):
        self.mem.propose("x", [read()])
        self.assertFalse(self.mem.approved())
        with self.assertRaises(ValueError):
            self.mem.review("x", [write()])
        self.mem.review("x", [read()])
        self.runner.run(mission(dict(id="a", skill="x", repeat=2)))
        self.assertEqual(self.calls, ["read", "read"])

    def test_software(self):
        for i in range(2):
            self.assertEqual(self.runner.run(sample(2))["status"], "complete")
        self.assertEqual(
            sum(e["tool"] == "project.build" and e["kind"] == "dispatch" for e in self.events), 1
        )

    def test_software_undo(self):
        m = sample(2)
        m["steps"].append({"id": "fail", "assert": [1, "eq", 2]})
        self.assertEqual(self.runner.run(m)["status"], "failed")
        self.assertEqual(list(self.env.project().iterdir()), [])

    def test_no_overwrite(self):
        self.env.project().mkdir()
        file = self.env.project() / "test_tempo.py"
        file.write_text("original")
        self.assertEqual(self.runner.run(sample(2))["status"], "failed")
        self.assertEqual(file.read_text(), "original")
        self.assertFalse((self.env.project() / "tempo.py").exists())
        with self.assertRaises(PermissionError):
            self.env.test()

    def test_external_edit(self):
        files = self.env.build()
        f = self.env.project() / files[0]
        f.write_text("edited")
        with self.assertRaises(PermissionError):
            self.env.rollback(files)
        self.assertEqual(f.read_text(), "edited")

    def test_provider(self):
        self.assertEqual(
            self.runner.run_goal(json.dumps(sample(3)), Deterministic())["state"]["last"]["total"],
            42,
        )

    def test_provider_revalidated(self):
        planner = Mock()
        planner.propose.return_value = mission(read(eval="x"))
        with self.assertRaises(ValueError):
            self.runner.run_goal("x", planner)

    def test_category(self):
        self.assertEqual(
            [
                category(e())
                for e in [
                    TimeoutError,
                    OSError,
                    LookupError,
                    PermissionError,
                    ValueError,
                    RuntimeError,
                ]
            ],
            ["communication", "tool", "environment", "permission", "planning", "implementation"],
        )

    def test_derive(self):
        from genesis.learning import derive, summary

        s = sample(3)
        rid = self.runner.run(s)["id"]
        new = derive(self.runner, rid, s, "trained")
        self.assertEqual(new["steps"][0]["args"]["b"], 7)
        self.assertFalse(self.mem.approved())
        self.mem.propose("trained", new["steps"])
        self.mem.review("trained", new["steps"])
        r = self.runner.run(mission(dict(id="new", skill="trained")))
        self.assertEqual(r["state"]["last"]["total"], 42)
        self.assertNotIn("facts", json.dumps(summary(self.mem, rid)))
        s["vars"]["extra"]["value"] = 0
        with self.assertRaises(ValueError):
            derive(self.runner, rid, s, "bad")

    def test_no_derive_writes(self):
        from genesis.learning import derive

        m = mission(write())
        r = self.runner.run(m)
        with self.assertRaises(ValueError):
            derive(self.runner, r["id"], m, "bad")

    def test_no_derive_failed(self):
        from genesis.learning import derive

        m = mission(read(after=[1, "eq", 0]))
        r = self.runner.run(m)
        with self.assertRaises(ValueError):
            derive(self.runner, r["id"], m, "bad")

    def test_no_derive_unknown(self):
        from genesis.learning import derive

        with self.assertRaises(ValueError):
            derive(self.runner, "unknown", sample(3), "bad")

    def test_timeout(self):
        now = [0]

        def delayed():
            now[0] = 5
            return Observation("test", {})

        self.tools["read"] = Tool({}, delayed)
        with patch("genesis.engine.time.monotonic", side_effect=lambda: now[0]):
            self.assertEqual(self.runner.run(mission(read(timeout=1)))["status"], "failed")

    def test_expansion_guard(self):
        steps = [read("x" + str(i)) for i in range(50)]
        self.invalid(
            mission(
                *[dict(id="s" + str(i), skill="large") for i in range(6)], skills=dict(large=steps)
            )
        )

    def test_replay_legacy(self):
        from genesis.legacy import executor

        for path in (Path(__file__).parent / "missoes").glob("*.json"):
            executor.validate(load(path))

    def test_stats(self):
        r = self.runner.run(sample(6))
        self.assertEqual(r["status"], "complete")
        self.assertEqual(r["state"]["last"]["count"], 6)
        self.assertEqual(r["state"]["last"]["minimum"], 83)

    def test_stats_custom(self):
        r = self.runner.run(load(ROOT / "exemplo_dados.json"))
        self.assertEqual(r["state"]["last"]["mean"], 102)
        self.assertEqual(r["state"]["last"]["count"], 2)

    def test_stats_no_path(self):
        m = sample(6)
        m["steps"][0]["args"]["source"] = "../sandbox/test"
        self.assertEqual(self.runner.run(m)["status"], "failed")

    def test_stats_no_text(self):
        m = sample(6)
        m["steps"][0]["args"]["field"] = "decision.kind"
        self.assertEqual(self.runner.run(m)["status"], "failed")

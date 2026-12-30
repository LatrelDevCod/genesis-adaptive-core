import json
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from genesis.aprender import MAPS, run_demo
from genesis.connect import StudioAuthError, discover
from genesis.inference import apply, experiment, infer, learn
from genesis.memory import Memory
from genesis.reinforcement import Agent, Maze, evaluate, restore, save, train
from genesis.studio import CONTROL, TARGET, Studio, TargetError


class FakeStudio:
    def __init__(self):
        self.tools = {n: {"inputSchema": {"properties": {"studio_id": {}}}} for n in CONTROL}
        self.mode = "Edit"
        self.sid = "abc"
        self.cloud = False
        self.effect = []
        self.lag = 0
        self.count = 1
        self.place = 0

    def call(self, name, args, timeout):
        if name == "list_roblox_studios":
            m = self.mode
            if self.lag:
                self.lag -= 1
                m = "Edit"
            d = dict(
                id=self.sid, file=TARGET, mode=m, persistedToCloud=self.cloud, placeId=self.place
            )
            return {
                "content": [{"type": "text", "text": json.dumps({"studios": [d] * self.count})}]
            }
        if self.sid != args["studio_id"]:
            raise AssertionError("wrong studio")
        if name == "get_studio_state":
            m = self.mode
            s = "Client" if m == "Play" else "Edit"
            text = f"- Current Studio Mode: {m}\n- Available DataModels: {s}\n- Focused DataModel in the viewport: {s}"
            return {"content": [{"type": "text", "text": text}]}
        if name == "start_stop_play":
            self.effect.append(args["is_start"])
            self.mode = "Play" if args["is_start"] else "Edit"
            return {"content": [{"type": "text", "text": "Success"}]}
        raise AssertionError(name)


class StudioCases(unittest.TestCase):
    def setUp(self):
        self.c = FakeStudio()

    def test_ok(self):
        log = []
        with Studio(self.c, log.append).play():
            self.assertEqual(self.c.mode, "Play")
        self.assertEqual(self.c.effect, [True, False])
        self.assertEqual([r["verified"] for r in log if "verified" in r], ["Edit", "Play", "Edit"])

    def test_wait_no_duplicate(self):
        previous = self.c.call

        def delay(n, a, t):
            r = previous(n, a, t)
            if n == "start_stop_play" and a["is_start"]:
                self.c.lag = 2
            return r

        self.c.call = delay
        with patch("genesis.studio.time.sleep"), Studio(self.c).play():
            pass
        self.assertEqual(self.c.effect, [True, False])

    def test_cloud(self):
        self.c.cloud = True
        with self.assertRaises(TargetError):
            Studio(self.c)

    def test_duplicate(self):
        self.c.count = 2
        with self.assertRaises(TargetError):
            Studio(self.c)

    def test_place(self):
        self.c.place = 3
        with self.assertRaises(TargetError):
            Studio(self.c)

    def test_id_switch(self):
        with self.assertRaises(TargetError):
            with Studio(self.c).play():
                self.c.sid = "xyz"
        self.assertEqual(self.c.effect, [True])

    def test_forbidden(self):
        with self.assertRaises(PermissionError):
            Studio(self.c).call("open_cloud_invoke")

    def test_stop_cleanup(self):
        with self.assertRaises(ZeroDivisionError):
            with Studio(self.c).play():
                1 / 0
        self.assertEqual(self.c.effect, [True, False])

    def test_stop_user_play(self):
        self.c.mode = "Play"
        with self.assertRaises(TargetError):
            with Studio(self.c).play():
                pass
        self.assertFalse(self.c.effect)

    def test_cancel(self):
        with self.assertRaises(InterruptedError):
            with Studio(self.c).play(lambda: True):
                pass
        self.assertFalse(self.c.effect)

    def test_no_target_schema(self):
        self.c.tools["get_studio_state"] = {}
        with self.assertRaises(TargetError):
            Studio(self.c)

    def test_race_preflight(self):
        with self.assertRaises(LookupError):
            Studio(self.c, race=True)
        self.assertFalse(self.c.effect)

    def test_auth_not_retried(self):
        c = Mock(tools={}, stderr_tail=["server rejected the token TEST_SECRET"])
        with self.assertRaises(StudioAuthError) as e:
            discover(c, "roblox")
        self.assertNotIn("TEST_SECRET", str(e.exception))
        self.assertEqual(c.catalog.call_count, 1)

    def test_catalog_refresh(self):
        c = Mock(tools={}, stderr_tail=[])

        def deliver():
            if c.catalog.call_count == 2:
                c.tools = self.c.tools

        c.catalog.side_effect = deliver
        with patch("genesis.connect.time.sleep"):
            discover(c, "roblox")
        self.assertEqual(c.catalog.call_count, 2)

    def test_empty_catalog_budget(self):
        c = Mock(tools={}, stderr_tail=[])
        with patch("genesis.connect.time.sleep"), self.assertRaises(LookupError):
            discover(c, "roblox")
        self.assertEqual(c.catalog.call_count, 2)


class LearningCases(unittest.TestCase):
    def test_ambiguity(self):
        self.assertEqual(
            infer([[" 123 ", "123"], [" 12", "12"], [" 4", "4"]])["status"], "ambiguous"
        )

    def test_unknown(self):
        self.assertEqual(infer([[1, 17], [2, 19], [3, 23]])["status"], "unsolved")

    def test_conflict(self):
        with self.assertRaises(ValueError):
            infer([[1, 2], [1, 3], [2, 4]])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            infer([[True, 1], [False, 2], [2, 3]])

    def test_budget(self):
        self.assertEqual(infer([[1, 2], [2, 4], [3, 6]], 1)["status"], "budget")

    def test_forbidden_action(self):
        with self.assertRaises(ValueError):
            apply(["shell"], "x")

    def test_predict(self):
        with closing(Memory(":memory:")) as mem:
            result = experiment(mem, dict(examples=[[4, 8], [5, 10], [6, 12]], inputs=[-3, 0]))
            self.assertEqual(result["predictions"], [-6, 0])
            self.assertFalse(mem.approved())

    def test_new_case(self):
        examples = [[[3, 2, 1, 2], [1, 2, 3]], [[5, 3, 3], [3, 5]], [[10, -1, -1], [-1, 10]]]
        ambiguous = infer(examples)
        self.assertEqual(ambiguous["status"], "ambiguous")
        q = list(ambiguous["suggested_input"])
        self.assertNotEqual(*ambiguous["possible_outputs"])
        result = infer(examples + [[q, sorted(set(q))]])
        self.assertEqual(apply(result["ops"], [3, -4, 3, 1]), [-4, 1, 3])

    def test_cache_by_input(self):
        with closing(Memory(":memory:")) as mem:
            x = [[1, 2], [2, 4], [3, 6]]
            self.assertFalse(learn(mem, x)["reused"])
            self.assertTrue(learn(mem, x)["reused"])
            self.assertFalse(learn(mem, [[1, -1], [2, -2], [3, -3]])["reused"])

    def test_train_bound(self):
        env = Maze(MAPS[0], 12)
        with self.assertRaises(ValueError):
            train(Agent(env.actions, 0), env, episodes=1001)

    def test_policy_context(self):
        env = Maze(MAPS[0], 12)
        a = Agent(env.actions, 0)
        train(a, env)
        with closing(Memory(":memory:")) as m:
            save(m, env, a)
            self.assertTrue(evaluate(restore(m, env), env)["solved"])
            with self.assertRaises(ValueError):
                restore(m, Maze(MAPS[0], 15))

    def test_demo(self):
        d = run_demo()
        self.assertEqual(len(d["inference"]), 3)
        for row in d["reinforcement"]:
            self.assertFalse(row["before"]["solved"])
            self.assertTrue(row["after"]["solved"])


class StdioCase(unittest.TestCase):
    def test_local_child_stdio(self):
        import sys

        from genesis.connect import Session

        events = []
        with Session(
            [sys.executable, "-I", str(Path(__file__).parent / "fixtures/mcp_stdio.py")]
        ) as client:
            discover(client, "roblox")
            with Studio(client, events.append).play():
                pass
        self.assertEqual(
            [x["verified"] for x in events if "verified" in x], ["Edit", "Play", "Edit"]
        )
        self.assertEqual([x["command"] for x in events if "command" in x], ["start", "stop"])

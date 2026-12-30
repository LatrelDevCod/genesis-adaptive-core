import json
import unittest
from pathlib import Path

from genesis import navigation as nav
from genesis.festival import Driver, actions


def snapshot(x=0, z=0, speed=14):
    return dict(
        progress=0,
        ground=True,
        x=x,
        z=z,
        y=10,
        speed=speed,
        impulse=50,
        gravity=196.2,
        floor={key: [10] * 77 for key in nav.AXES},
    )


class Navigation(unittest.TestCase):
    def test_v014_failure(self):
        # Distance from -64.849 to the last support (-63.5) and next platform (-58.5).
        delay, flight, (lo, hi) = nav.jump_window(1.349, 6.349, 14, 50, 196.2, 0.16)
        self.assertTrue(0 < delay < 100 and lo <= delay * 14 / 1000 <= hi)
        self.assertGreater(flight, 500)

    def test_shifted_velocity(self):
        seen = set()
        for x in [-0.25, 0, 0.24]:
            for speed in [13.7, 14, 14.4]:
                d = snapshot(x=x, speed=speed)
                d["floor"]["D"] = [
                    10 if i / 4 + x <= 3.3 or i / 4 + x >= 8.3 else False for i in range(77)
                ]
                a = nav.plan(d, [[15, 10, 0]], {"speeds": [13.8, 14.1]})
                self.assertEqual(a["kind"], "jump")
                takeoff = x + speed * a["lead"] / 1000
                self.assertLess(takeoff, 3.3)
                self.assertGreater(takeoff + 2 * speed * 50 / 196.2, 8.3)
                seen.add(a["lead"])
        self.assertGreater(len(seen), 3)

    def test_axis(self):
        for dx, dz, k in [(0, -12, "W"), (0, 12, "S"), (12, 0, "D"), (-12, 0, "A")]:
            self.assertEqual(nav.plan(snapshot(), [[dx, 10, dz]], {})["key"], k)

    def test_realign(self):
        self.assertEqual(nav.plan(snapshot(x=2), [[0, 10, -11]], {})["key"], "A")

    def test_unsafe(self):
        with self.assertRaises(nav.UnsafePath):
            nav.jump_window(1, 8, 14, 50, 196.2, 0.2)

    def test_wall(self):
        with self.assertRaises(nav.UnsafePath):
            nav.gap([1, 1, 1, 4, 4, 4, 4, 4])

    def test_unknown_landing(self):
        with self.assertRaises(nav.UnsafePath):
            nav.gap([1, 1, None, None, 1, 1])

    def test_movement(self):
        state = {}
        prev = snapshot()
        move = dict(kind="walk", key="D", ms=500)
        nav.feedback(state, prev, move, snapshot(x=6.8))
        self.assertEqual(state["speeds"], [13.6])
        nav.feedback(state, prev, move, prev)
        with self.assertRaises(nav.UnsafePath):
            nav.feedback(state, prev, move, prev)

    def test_displacement(self):
        with self.assertRaises(nav.UnsafePath):
            nav.feedback({}, snapshot(), dict(kind="walk", key="W", ms=500), snapshot(x=8, z=-7))

    def test_no_start(self):
        d = Driver()
        for i in range(10):
            self.assertEqual(d.step({})["kind"], "wait")
        with self.assertRaises(nav.UnsafePath):
            d.step({})

    def test_keys(self):
        steps = actions(dict(key="W", kind="jump", lead=91, ms=615))
        self.assertEqual(
            [s["key_code"] for s in steps if "key_code" in s], ["W", "Space", "Space", "W"]
        )
        self.assertEqual(sum(s.get("wait_time_ms", 0) for s in steps), 706)

    def test_synthetic_trace(self):
        # Audit of a synthetic session. Does not start Roblox.
        trace = json.loads(
            (Path(__file__).parents[1] / "genesis/data/datasets/studio.json").read_text(
                encoding="utf-8-sig"
            )
        )
        self.assertTrue(trace["returnedEdit"])
        log = trace["log"]
        self.assertEqual(
            [r["cash"] for r in log if r["decision"]["kind"] in ("start", "repeat", "done")],
            [500, 850, 950],
        )
        jumps = [i for i, r in enumerate(log) if r["decision"]["kind"] == "jump"]
        self.assertEqual(len(jumps), 6)
        for i in jumps:
            nav.feedback({}, log[i], log[i]["decision"], log[i + 1])
        for end in ["repeat", "done"]:
            j = next(i for i, r in enumerate(log) if r["decision"]["kind"] == end)
            self.assertEqual(log[j - 1]["progress"], 9)
            self.assertTrue(log[j]["visible"])
            self.assertEqual(log[j]["progress"], 0)

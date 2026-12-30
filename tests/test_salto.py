import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from genesis.legacy import salto as s
from tests.test_percurso import BASE, MoveFake

D = dict(BASE, x=-75.0, y=27.0, z=-148.0, speed=14.0, progress=3, started=100.0)
F = [not 22 <= i <= 27 for i in range(51)]
SCAN = dict(x=-75.0, z=-148.0, grounded=True, gravity=196.2, velocity=50.0, floor=F)


def result(d):
    return {"content": [{"type": "text", "text": "GENESIS_GAP:" + json.dumps(d)}], "isError": False}


class TestSalto(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(s.decode(result(SCAN)), SCAN)
        for bad in [
            dict(SCAN, floor=[True]),
            dict(SCAN, gravity=float("nan")),
            dict(SCAN, grounded=1),
        ]:
            self.assertIsNone(s.decode(result(bad)))

    def test_geometry(self):
        self.assertEqual(s.gap(SCAN), (-85.5, -89.0))

    def test_no_gap(self):
        with self.assertRaises(b.BridgeError):
            s.gap(dict(SCAN, floor=[True] * 51))

    def test_multiple_gaps(self):
        f = F.copy()
        f[10] = False
        with self.assertRaises(b.BridgeError):
            s.gap(dict(SCAN, floor=f))

    def test_wrong_direction(self):
        self.assertFalse(s.lane(dict(D, dx=0.9, dz=-0.1)))

    def test_fall(self):
        self.assertFalse(s.lane(dict(D, y=21)))

    def test_cross(self):
        states = [
            dict(D, x=-80.6),
            dict(D, x=-83.4),
            dict(D, x=-90.2),
            dict(D, x=-97.2, progress=4),
        ]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("genesis.legacy.salto.observe", return_value=SCAN),
            patch("genesis.legacy.salto.step", side_effect=states) as step,
        ):
            r = b.Report(Path(tmp) / "r")
            out = s.cross(None, r, "x", D)
            self.assertEqual(out["progress"], 4)
            self.assertEqual(
                sum(len(c.args) == 6 and c.args[-1] is True for c in step.call_args_list), 1
            )
            self.assertTrue(any(e["step"] == "QA pipa 4" and e["status"] == "OK" for e in r.events))

    def test_insufficient_jump(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("genesis.legacy.salto.observe", return_value=dict(SCAN, velocity=25.0)),
            patch(
                "genesis.legacy.salto.step", side_effect=[dict(D, x=-80.6), dict(D, x=-83.4)]
            ) as step,
        ):
            with self.assertRaises(b.BridgeError):
                s.cross(None, b.Report(Path(tmp) / "r"), "x", D)
            self.assertEqual(step.call_count, 2)

    def test_step_no_progress(self):
        with (
            patch("genesis.legacy.salto.input_key"),
            patch("genesis.legacy.salto.time.sleep"),
            patch("genesis.legacy.salto.p.probe", return_value=D),
        ):
            with self.assertRaises(b.BridgeError):
                s.step(None, None, "x", D, 200)

    def test_step_timer_change(self):
        with (
            patch("genesis.legacy.salto.input_key"),
            patch("genesis.legacy.salto.time.sleep"),
            patch("genesis.legacy.salto.p.probe", return_value=dict(D, x=-80, started=101)),
        ):
            with self.assertRaises(b.BridgeError):
                s.step(None, None, "x", D, 400)

    def test_jump_actions(self):
        class Fake(MoveFake):
            def call(self, name, args=None, timeout=35):
                if name == "user_keyboard_input":
                    self.keys.append(args["actions"])
                    return {"isError": False}
                return super().call(name, args, timeout)

        c = Fake([])
        with tempfile.TemporaryDirectory() as tmp:
            s.input_key(c, b.Report(Path(tmp) / "r"), "x", 600, True)
        self.assertEqual(
            c.keys[0],
            [
                {"action": "keyDown", "key_code": "A"},
                {"action": "keyDown", "key_code": "Space"},
                {"action": "wait", "wait_time_ms": 90},
                {"action": "keyUp", "key_code": "Space"},
                {"action": "wait", "wait_time_ms": 510},
                {"action": "keyUp", "key_code": "A"},
            ],
        )

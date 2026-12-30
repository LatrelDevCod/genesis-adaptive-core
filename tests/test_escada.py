import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from genesis.legacy import escada as e
from tests.test_percurso import BASE, MoveFake

# Probe state matching the real report, then synthetic ascending positions.
D = dict(BASE, z=-71.83338, y=3.38, progress=1, started=100.0)


class EscadaTests(unittest.TestCase):
    def check(self, initial, states, index=1, success=False):
        c = MoveFake(states)
        with tempfile.TemporaryDirectory() as tmp, patch("genesis.legacy.escada.time.sleep"):
            r = b.Report(Path(tmp) / "r")
            if success:
                result = e.leg(c, r, "x", initial, index)
                self.assertEqual(result["progress"], index + 1)
            else:
                with self.assertRaises(b.BridgeError):
                    e.leg(c, r, "x", initial, index)
            return c.keys

    def test_second(self):
        states = [
            dict(D, z=z, y=y, progress=n)
            for z, y, n in [(-80, 4, 1), (-88, 6, 1), (-96, 8, 1), (-104, 10, 1), (-112, 12, 2)]
        ]
        self.assertEqual(len(self.check(D, states, success=True)), 5)

    def test_third(self):
        a = dict(D, z=-112, y=12, progress=2)
        states = [
            dict(a, z=z, y=y, progress=n)
            for z, y, n in [
                (-120, 15, 2),
                (-128, 19, 2),
                (-136, 23, 2),
                (-144, 26, 2),
                (-147, 27, 3),
            ]
        ]
        self.assertEqual(len(self.check(a, states, index=2, success=True)), 5)

    def test_wrong_direction(self):
        self.assertFalse(self.check(dict(D, dz=1), []))

    def test_wrong_progress(self):
        self.assertFalse(self.check(dict(D, progress=0), []))

    def test_stuck(self):
        self.assertEqual(len(self.check(D, [D])), 1)

    def test_fall(self):
        self.assertEqual(len(self.check(D, [dict(D, z=-80, y=-4)])), 1)

    def test_timer_change(self):
        self.assertEqual(len(self.check(D, [dict(D, z=-80, started=101)])), 1)

    def test_false_checkpoint(self):
        self.assertEqual(len(self.check(D, [dict(D, z=-80, progress=2)])), 1)

    def test_pulse_limit(self):
        self.assertEqual(len(self.check(D, [dict(D, z=D["z"] - i, y=5) for i in range(1, 13)])), 12)

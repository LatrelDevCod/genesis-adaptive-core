import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import avancado as a
from genesis.legacy import bridge as b
from tests.test_percurso import BASE

D = dict(BASE, x=-97.28, y=27.0, z=-147.73, dx=0.0, dz=-0.97, speed=14.0, progress=4, started=100.0)
L = dict(D, x=-100.0, y=35.0, z=-186.0, progress=5)
F = [not 22 <= i <= 28 for i in range(51)]
SCAN = dict(x=-100.0, z=-186.0, grounded=True, gravity=196.2, velocity=50.0, floor=F)


class AdvancedTests(unittest.TestCase):
    def report(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return b.Report(Path(tmp.name) / "r")

    def test_geometry(self):
        self.assertEqual(a.geometry(SCAN, -100), (-89.5, -85.5))

    def test_ambiguous_geometry(self):
        f = F.copy()
        f[8] = False
        with self.assertRaises(b.BridgeError):
            a.geometry(dict(SCAN, floor=f), -100)

    def test_no_gap(self):
        with self.assertRaises(b.BridgeError):
            a.geometry(dict(SCAN, floor=[True] * 51), -100)

    def test_center(self):
        with (
            patch("genesis.legacy.avancado.floor_scan", return_value=dict(SCAN, floor=[True] * 9)),
            patch("genesis.legacy.avancado.move", return_value=dict(D, x=-100.0)) as move,
        ):
            self.assertEqual(
                a.center(None, self.report(), "x", D, a.POINTS[3], 4, "x")["x"], -100.0
            )
            self.assertEqual(move.call_args.args[4], "A")

    def test_center_missing_floor(self):
        with (
            patch(
                "genesis.legacy.avancado.floor_scan", return_value=dict(SCAN, floor=[True, False])
            ),
            patch("genesis.legacy.avancado.move") as move,
        ):
            with self.assertRaises(b.BridgeError):
                a.center(None, self.report(), "x", D, a.POINTS[3], 4, "x")
            move.assert_not_called()

    def test_ramp(self):
        start = dict(D, x=-100.0)
        states = [
            dict(start, z=z, y=y, progress=n)
            for z, y, n in [
                (-155, 28, 4),
                (-163, 30, 4),
                (-171, 32, 4),
                (-179, 34, 4),
                (-183, 35, 5),
            ]
        ]
        with (
            patch("genesis.legacy.avancado.center", return_value=start),
            patch("genesis.legacy.avancado.move", side_effect=states) as move,
        ):
            self.assertEqual(a.ramp(None, self.report(), "x", D, 4)["progress"], 5)
            self.assertTrue(all(call.args[4] == "W" for call in move.call_args_list))

    def test_ramp_fall(self):
        start = dict(D, x=-100.0)
        with (
            patch("genesis.legacy.avancado.center", return_value=start),
            patch("genesis.legacy.avancado.move", return_value=dict(start, z=-156, y=20)) as move,
        ):
            with self.assertRaises(b.BridgeError):
                a.ramp(None, self.report(), "x", D, 4)
            self.assertEqual(move.call_count, 1)

    def test_lateral(self):
        states = [
            dict(L, x=-94.5),
            dict(L, x=-91.6),
            dict(L, x=-84.9),
            dict(L, x=-78.0, progress=6),
        ]
        with (
            patch("genesis.legacy.avancado.center", return_value=L),
            patch("genesis.legacy.avancado.floor_scan", return_value=SCAN),
            patch("genesis.legacy.avancado.move", side_effect=states) as move,
        ):
            self.assertEqual(a.lateral(None, self.report(), "x", L, 5)["progress"], 6)
            self.assertEqual(
                sum(len(call.args) == 7 and call.args[-1] is True for call in move.call_args_list),
                1,
            )

    def test_lateral_short_jump(self):
        with (
            patch("genesis.legacy.avancado.center", return_value=L),
            patch("genesis.legacy.avancado.floor_scan", return_value=dict(SCAN, velocity=25.0)),
            patch(
                "genesis.legacy.avancado.move", side_effect=[dict(L, x=-94.5), dict(L, x=-91.6)]
            ) as move,
        ):
            with self.assertRaises(b.BridgeError):
                a.lateral(None, self.report(), "x", L, 5)
            self.assertEqual(move.call_count, 2)

    def test_bad_camera(self):
        self.assertFalse(a.basic(dict(D, dx=0.6), 100.0))

    def test_timer_change(self):
        with (
            patch("genesis.legacy.avancado.keyboard"),
            patch("genesis.legacy.avancado.time.sleep"),
            patch("genesis.legacy.avancado.p.probe", return_value=dict(D, x=-98.0, started=101.0)),
        ):
            with self.assertRaises(b.BridgeError):
                a.move(None, self.report(), "x", D, "A", 200)

    def test_no_movement(self):
        with (
            patch("genesis.legacy.avancado.keyboard"),
            patch("genesis.legacy.avancado.time.sleep"),
            patch("genesis.legacy.avancado.p.probe", return_value=D),
        ):
            with self.assertRaises(b.BridgeError):
                a.move(None, self.report(), "x", D, "W", 200)

    def test_run_sequence(self):
        with (
            patch("genesis.legacy.avancado.salto.run"),
            patch("genesis.legacy.avancado.p.probe", return_value=D),
            patch(
                "genesis.legacy.avancado.ramp", side_effect=[dict(D, progress=i) for i in (5, 7, 8)]
            ) as ramp,
            patch(
                "genesis.legacy.avancado.lateral", side_effect=[dict(D, progress=i) for i in (6, 9)]
            ) as lat,
            patch("genesis.legacy.avancado.g.evidence"),
        ):
            a.run(None, self.report(), "x")
            self.assertEqual([x.args[-1] for x in ramp.call_args_list], [4, 6, 7])
            self.assertEqual([x.args[-1] for x in lat.call_args_list], [5, 8])

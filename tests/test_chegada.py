import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import avancado as a
from genesis.legacy import bridge as b
from genesis.legacy import chegada as f
from tests.test_avancado import D

# Reproduces the actual 0.0.12 failure: last gap 5 studs, takeoff 2.05 studs back.
L = dict(D, x=-65.54985046386719, y=48.999996185302737, z=-263.92034912109377, progress=8)
SCAN = dict(
    x=L["x"],
    z=L["z"],
    grounded=True,
    gravity=196.2,
    velocity=50.0,
    floor=[not 24 <= i <= 32 for i in range(57)],
)
# In the real response the off samples are indexes 24..32; supports are -63.5,-58.5.
BEFORE = dict(
    kites=0, cash=500, best=0, pendant=0, visible=False, texts=["", "", "", ""], racing=True
)
AFTER = dict(
    kites=1,
    cash=850,
    best=70000,
    pendant=1,
    visible=True,
    texts=["NOVO RECORDE!", "70,00 s", "+ $350   •   Cordão Estrela", "Melhor volta"],
    racing=False,
)
EIGHT = dict(L, x=-74.88)
NINE = dict(L, x=-47.0, z=-264.0, progress=9)


def response(d):
    return {
        "content": [{"type": "text", "text": "GENESIS_FINISH:" + json.dumps(d)}],
        "isError": False,
    }


class FinishTests(unittest.TestCase):
    def report(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return b.Report(Path(tmp.name) / "r")

    def test_real_gap_geometry(self):
        self.assertEqual(a.geometry(SCAN, -75), (-63.5, -58.5))

    def test_precise_approach_then_jump(self):
        states = [
            dict(L, x=-69.0499),
            L,
            dict(L, x=-64.7),
            dict(L, x=-57.9),
            dict(L, x=-50.8, progress=9),
        ]
        with (
            patch("genesis.legacy.avancado.center", return_value=EIGHT),
            patch("genesis.legacy.avancado.floor_scan", return_value=SCAN),
            patch("genesis.legacy.avancado.move", side_effect=states) as move,
        ):
            self.assertEqual(a.lateral(None, self.report(), "x", EIGHT, 8)["progress"], 9)
            self.assertTrue(50 <= move.call_args_list[2].args[5] <= 95)
            self.assertTrue(move.call_args_list[3].args[-1])

    def test_short_physics_no_move(self):
        with (
            patch("genesis.legacy.avancado.center", return_value=EIGHT),
            patch("genesis.legacy.avancado.floor_scan", return_value=dict(SCAN, velocity=40.0)),
            patch("genesis.legacy.avancado.move", side_effect=[dict(L, x=-69.0499), L]) as move,
        ):
            with self.assertRaises(b.BridgeError):
                a.lateral(None, self.report(), "x", EIGHT, 8)
            self.assertEqual(move.call_count, 2)

    def test_approach_overshoot_aborts(self):
        with (
            patch("genesis.legacy.avancado.center", return_value=EIGHT),
            patch("genesis.legacy.avancado.floor_scan", return_value=SCAN),
            patch(
                "genesis.legacy.avancado.move",
                side_effect=[dict(L, x=-69.0499), L, dict(L, x=-63.9)],
            ) as move,
        ):
            with self.assertRaises(b.BridgeError):
                a.lateral(None, self.report(), "x", EIGHT, 8)
            self.assertEqual(move.call_count, 3)

    def test_profile_decode(self):
        self.assertEqual(f.decode(response(AFTER)), AFTER)
        self.assertIsNone(f.decode(response(dict(AFTER, cash=True))))

    def test_reward(self):
        self.assertTrue(f.reward(BEFORE, AFTER))

    def test_no_reward_false_win(self):
        self.assertFalse(f.reward(BEFORE, dict(AFTER, cash=500)))

    def test_hidden_result_false_win(self):
        self.assertFalse(f.reward(BEFORE, dict(AFTER, visible=False)))

    def test_repeat_prize(self):
        self.assertTrue(
            f.reward(
                dict(BEFORE, kites=2, cash=800, best=65000),
                dict(
                    AFTER,
                    kites=3,
                    cash=900,
                    best=65000,
                    texts=["CHEGOU AO TOPO!", "+ $100   •   10 pipas"],
                ),
            )
        )

    def test_finish(self):
        states = [
            dict(NINE, z=-271.0),
            dict(NINE, z=-278.0),
            dict(NINE, z=-284.0, progress=0, started=0, racing=False),
        ]
        with (
            patch("genesis.legacy.chegada.a.center", return_value=NINE),
            patch("genesis.legacy.chegada.a.floor_scan", return_value={"floor": [True] * 10}),
            patch("genesis.legacy.chegada.a.keyboard") as key,
            patch("genesis.legacy.chegada.p.probe", side_effect=states),
            patch("genesis.legacy.chegada.profile", return_value=AFTER),
            patch("genesis.legacy.chegada.time.sleep"),
        ):
            self.assertEqual(f.finish(None, self.report(), "x", NINE, BEFORE), AFTER)
            self.assertEqual(key.call_count, 3)

    def test_finish_no_floor(self):
        with (
            patch("genesis.legacy.chegada.a.center", return_value=NINE),
            patch("genesis.legacy.chegada.a.floor_scan", return_value={"floor": [True, False]}),
            patch("genesis.legacy.chegada.a.keyboard") as key,
        ):
            with self.assertRaises(b.BridgeError):
                f.finish(None, self.report(), "x", NINE, BEFORE)
            key.assert_not_called()

    def test_finish_without_reward(self):
        with (
            patch("genesis.legacy.chegada.a.center", return_value=NINE),
            patch("genesis.legacy.chegada.a.floor_scan", return_value={"floor": [True]}),
            patch("genesis.legacy.chegada.a.keyboard") as key,
            patch(
                "genesis.legacy.chegada.p.probe",
                side_effect=[
                    dict(NINE, z=-271.0),
                    dict(NINE, z=-278.0),
                    dict(NINE, z=-284.0, progress=0, started=0, racing=False),
                ],
            ),
            patch("genesis.legacy.chegada.profile", return_value=dict(AFTER, cash=500)),
            patch("genesis.legacy.chegada.time.sleep"),
        ):
            with self.assertRaises(b.BridgeError):
                f.finish(None, self.report(), "x", NINE, BEFORE)
            self.assertEqual(key.call_count, 3)

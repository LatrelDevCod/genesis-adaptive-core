import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from genesis.legacy import bridge as b
from genesis.legacy import repetir as q
from tests.test_avancado import D
from tests.test_chegada import AFTER

END = dict(D, x=-47.0, z=-285.0, y=49.0, racing=False, progress=0, started=0)
START = dict(D, x=-75.0, z=-59.0, y=4.0, racing=True, progress=0, started=0)
ACTIVE = dict(AFTER, racing=True, visible=False)
SECOND = dict(AFTER, kites=2, cash=950, best=69000)


def button(v="true"):
    return {"content": [{"type": "text", "text": "GENESIS_REPEAT:" + v}]}


class RepeatTests(unittest.TestCase):
    def report(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return b.Report(Path(d.name) / "r")

    def attempt(self, states, profiles, btn):
        c = Mock()
        c.call.return_value = btn
        r = self.report()
        with (
            patch("genesis.legacy.repetir.p.probe", side_effect=states),
            patch("genesis.legacy.repetir.f.profile", side_effect=profiles),
            patch("genesis.legacy.repetir.g.check_client"),
            patch("genesis.legacy.repetir.b.rb_args", return_value={}),
            patch("genesis.legacy.repetir.g.click") as click,
            patch("genesis.legacy.repetir.time.sleep"),
        ):
            try:
                q.restart(c, r, "x", AFTER)
                return True, click.call_count
            except b.BridgeError:
                return False, click.call_count

    def test_success(self):
        self.assertEqual(self.attempt([END, START], [AFTER, ACTIVE], button()), (True, 1))

    def test_no_visible_button(self):
        self.assertEqual(self.attempt([END], [AFTER], button("false")), (False, 0))

    def test_no_click_if_far(self):
        self.assertEqual(self.attempt([dict(END, z=-59.0)], [], button()), (False, 0))

    def test_changed_reward(self):
        self.assertEqual(
            self.attempt([END, START], [AFTER, dict(ACTIVE, cash=950)], button()), (False, 1)
        )

    def test_no_repeat_click(self):
        self.assertEqual(self.attempt([END] * 5, [AFTER] * 5, button()), (False, 1))

    def test_wrong_start(self):
        self.assertEqual(
            self.attempt([END] + [dict(START, progress=1)] * 4, [AFTER] + [ACTIVE] * 4, button()),
            (False, 1),
        )

    def test_ambiguous_button(self):
        self.assertFalse(
            q.button_ready({"content": button()["content"] + button("false")["content"]})
        )

    def test_two_laps(self):
        r = self.report()
        with (
            patch("genesis.legacy.repetir.f.run", side_effect=[AFTER, SECOND]) as finish,
            patch("genesis.legacy.repetir.restart") as restart,
            patch("genesis.legacy.repetir.g.evidence"),
        ):
            q.run(None, r, "x")
            self.assertEqual(finish.call_count, 2)
            restart.assert_called_once()

    def test_wrong_second_prize(self):
        with (
            patch("genesis.legacy.repetir.f.run", side_effect=[AFTER, dict(SECOND, cash=1200)]),
            patch("genesis.legacy.repetir.restart"),
            patch("genesis.legacy.repetir.g.evidence"),
        ):
            with self.assertRaises(b.BridgeError):
                q.run(None, self.report(), "x")

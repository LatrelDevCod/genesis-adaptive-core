import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from genesis.legacy import executor as e
from tests.test_executor import Fake

HERE = Path(__file__).parent


class RealFormatTests(unittest.TestCase):
    def setup_case(self):
        m = e.load(HERE / "missoes" / "03_CORRIGIR_FESTIVAL_LOCAL.json")
        c = Fake()
        c.source = json.loads((HERE / "fixtures" / "festival_read.json").read_text())["content"][0][
            "text"
        ]
        return c, m

    def test_actual_festival(self):
        c, m = self.setup_case()
        before = e.source_lines(c.source)
        with (
            tempfile.TemporaryDirectory() as d,
            patch("genesis.legacy.bridge.ask", return_value="ALTERAR"),
        ):
            e.execute(c, b.Report(Path(d) / "relatorios" / "r"), c.row, m)
        s = m["steps"][0]
        self.assertEqual(
            e.source_lines(c.source), [s["new"] if x == s["old"] else x for x in before]
        )
        self.assertEqual(sum(n == "multi_edit" for n, a in c.calls), 1)

    def test_cloud_refused(self):
        c, m = self.setup_case()
        c.row["persistedToCloud"] = True
        with tempfile.TemporaryDirectory() as d, self.assertRaises(b.BridgeError):
            e.execute(c, b.Report(Path(d) / "r"), c.row, m)
        self.assertFalse(c.calls)

    def test_unknown_refused(self):
        c, m = self.setup_case()
        del c.row["persistedToCloud"]
        self.assertFalse(e.matches(c.row, m["target"]))

    def test_wrong_source_refused(self):
        c, m = self.setup_case()
        c.source = c.source.replace("local Players", "local OtherPlayers", 1)
        with (
            tempfile.TemporaryDirectory() as d,
            patch("genesis.legacy.bridge.ask", return_value="ALTERAR"),
            self.assertRaises(b.BridgeError),
        ):
            e.execute(c, b.Report(Path(d) / "r"), c.row, m)
        self.assertFalse(any(n == "multi_edit" for n, a in c.calls))

    def test_numbering_refused(self):
        with self.assertRaises(b.BridgeError):
            e.source_lines("  1→a\r\n  3→b")

    def test_newline(self):
        self.assertEqual(e.source_lines("  1→a\r\n  2→"), ["a", ""])

    def test_invalid_local_copy(self):
        _, m = self.setup_case()
        m["target"]["local_copy"] = False
        with self.assertRaises(b.BridgeError):
            e.validate(m)


if __name__ == "__main__":
    unittest.main()

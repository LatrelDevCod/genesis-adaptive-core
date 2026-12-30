import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from tests.test_bridge import FAKE

HERE = Path(__file__).parent
PLAY = json.loads((HERE / "fixtures" / "play_state.json").read_text())
CONSOLE = json.loads((HERE / "fixtures" / "play_console.json").read_text())
EDIT = {
    "content": [
        {
            "type": "text",
            "text": "- Current Studio Mode: Edit\n- Available DataModels: Edit\n- Focused DataModel in the viewport: Edit",
        }
    ]
}


class PlayFormatTests(unittest.TestCase):
    def test_actual_play_response(self):
        self.assertEqual(b.studio_state(PLAY), ("play", {"Client", "Server"}))

    def test_unrecognized_extra_line(self):
        x = json.loads(json.dumps(PLAY))
        x["content"][0]["text"] += "\nUnexpected content"
        self.assertEqual(b.studio_state(x), ("unknown", set()))

    def test_wrong_fourth_line(self):
        x = json.loads(json.dumps(PLAY))
        x["content"][0]["text"] = x["content"][0]["text"].replace(
            "Edit is also available during this playtest to tools whose description says so",
            "Unexpected",
        )
        self.assertEqual(b.studio_state(x), ("unknown", set()))

    def test_edit_with_play_note_rejected(self):
        x = json.loads(json.dumps(EDIT))
        x["content"][0]["text"] += (
            "\n- Edit is also available during this playtest to tools whose description says so"
        )
        self.assertEqual(b.studio_state(x), ("unknown", set()))

    def test_wait_state_transition(self):
        with (
            patch("genesis.legacy.bridge.tool_call", side_effect=[EDIT, PLAY]) as calls,
            patch("genesis.legacy.bridge.rb_args", return_value={"studio_id": "test"}),
            patch("genesis.legacy.bridge.time.sleep"),
        ):
            self.assertEqual(b.wait_for_mode(None, None, "test", "play"), PLAY)
            self.assertEqual(calls.call_count, 2)

    def test_wait_state_bounded(self):
        with (
            patch("genesis.legacy.bridge.tool_call", return_value=EDIT) as calls,
            patch("genesis.legacy.bridge.rb_args", return_value={"studio_id": "test"}),
            patch("genesis.legacy.bridge.time.sleep"),
        ):
            self.assertEqual(b.wait_for_mode(None, None, "test", "play"), EDIT)
            self.assertEqual(calls.call_count, 4)

    def test_wait_rpc_failure_no_retry(self):
        with (
            patch("genesis.legacy.bridge.tool_call", return_value=None) as calls,
            patch("genesis.legacy.bridge.rb_args", return_value={"studio_id": "test"}),
            patch("genesis.legacy.bridge.time.sleep"),
        ):
            self.assertIsNone(b.wait_for_mode(None, None, "test", "play"))
            self.assertEqual(calls.call_count, 1)

    def test_real_console_counts(self):
        with tempfile.TemporaryDirectory() as d:
            r = b.Report(Path(d) / "r")
            b.summarize_morro_tests(r, CONSOLE)
            total = [x for x in r.events if x["step"] == "Testes internos total"][0]
            self.assertIn("36/36", total["detail"])
            self.assertEqual(total["status"], "INFO")

    def test_no_stop_when_play_unknown(self):
        import sys

        fake = FAKE.replace(
            "- Edit is also available during this playtest to tools whose description says so",
            "- unexpected mode note",
        )
        with tempfile.TemporaryDirectory() as d:
            r = b.Report(Path(d) / "r")
            with (
                patch("genesis.legacy.bridge.ask", side_effect=["1", "TESTAR"]),
                patch("genesis.legacy.bridge.time.sleep"),
            ):
                b.roblox_diagnostic(r, [sys.executable, "-u", "-c", fake])
            self.assertEqual(sum(x["step"] == "roblox.start_stop_play" for x in r.events), 1)
            self.assertTrue(
                any(x["step"] == "Encerramento Play" and x["status"] == "AVISO" for x in r.events)
            )


if __name__ == "__main__":
    unittest.main()

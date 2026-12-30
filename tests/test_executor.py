import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from genesis.legacy import executor as e


class Fake:
    def __init__(self, cloud=False):
        self.row = {"id": "x", "name": "Morro Local", "placeId": 12345, "persistedToCloud": cloud}
        self.source = "local x = 1\nreturn x"
        self.calls = []
        self.tools = {
            n: {
                "inputSchema": {
                    "properties": {"studio_id": {}, "datamodel_type": {}, "capture_id": {}}
                }
            }
            for n in [
                "get_studio_state",
                "search_game_tree",
                "script_read",
                "screen_capture",
                "get_console_output",
                "multi_edit",
            ]
        }

    def call(self, name, args=None, timeout=35):
        self.calls.append((name, args))
        args = args or {}
        if name == "list_roblox_studios":
            out = json.dumps({"studios": [self.row]})
        elif name == "get_studio_state":
            out = "- Current Studio Mode: Edit\n- Available DataModels: Edit\n- Focused DataModel in the viewport: Edit"
        elif name == "script_read":
            out = self.source
        elif name == "multi_edit":
            self.source = self.source.replace(
                args["edits"][0]["old_string"], args["edits"][0]["new_string"], 1
            )
            out = "Edited"
        elif name == "screen_capture":
            return {
                "content": [
                    {
                        "type": "image",
                        "mimeType": "image/png",
                        "data": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jr1sAAAAASUVORK5CYII=",
                    }
                ]
            }
        else:
            out = "[]"
        return {"content": [{"type": "text", "text": out}], "isError": False}


def edit_mission():
    return {
        "schema": 1,
        "id": "test",
        "target": {"local_name": "Morro Local"},
        "steps": [
            {
                "op": "replace_line",
                "path": "game.ServerScriptService.Test",
                "sha256": e.digest("local x = 1\nreturn x"),
                "old": "local x = 1",
                "new": "local x = 2",
            }
        ],
    }


class TestExecutor(unittest.TestCase):
    def test_real_mission(self):
        m = e.load(Path(__file__).parent / "missoes" / "01_MAPEAR_MORRO.json")
        self.assertEqual(len(m["steps"]), 9)
        with tempfile.TemporaryDirectory() as d:
            c = Fake(True)
            r = b.Report(Path(d) / "relatorios" / "r")
            e.execute(c, r, c.row, m)
            self.assertEqual(sum(n == "search_game_tree" for n, a in c.calls), 5)
            self.assertEqual(sum(n == "script_read" for n, a in c.calls), 2)
            self.assertFalse(any(n == "multi_edit" for n, a in c.calls))
            self.assertEqual(len(list(r.path.glob("*.png"))), 1)

    def test_edit_verified(self):
        with tempfile.TemporaryDirectory() as d:
            c = Fake()
            r = b.Report(Path(d) / "relatorios" / "r")
            with patch("genesis.legacy.bridge.ask", return_value="ALTERAR"):
                e.execute(c, r, c.row, edit_mission())
            self.assertEqual(c.source, "local x = 2\nreturn x")
            self.assertEqual(sum(n == "multi_edit" for n, a in c.calls), 1)
            self.assertEqual(len(list((Path(d) / "backups_locais").glob("*.txt"))), 1)
            self.assertTrue(any(x["step"] == "Edicao" and x["status"] == "OK" for x in r.events))

    def test_cloud_blocked(self):
        c = Fake(True)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(b.BridgeError):
                e.execute(c, b.Report(Path(d) / "r"), c.row, edit_mission())
        self.assertFalse(c.calls)

    def test_wrong_hash(self):
        with tempfile.TemporaryDirectory() as d:
            c = Fake()
            c.source = "changed"
            r = b.Report(Path(d) / "relatorios" / "r")
            with (
                patch("genesis.legacy.bridge.ask", return_value="ALTERAR"),
                self.assertRaises(b.BridgeError),
            ):
                e.execute(c, r, c.row, edit_mission())
            self.assertFalse(any(n == "multi_edit" for n, a in c.calls))

    def test_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            c = Fake()
            r = b.Report(Path(d) / "relatorios" / "r")
            with (
                patch("genesis.legacy.bridge.ask", return_value=""),
                self.assertRaises(b.BridgeError),
            ):
                e.execute(c, r, c.row, edit_mission())
            self.assertFalse(any(n == "multi_edit" for n, a in c.calls))

    def test_bad_ops(self):
        for op in ["shell", "execute_luau", "publish", "upload_image", "desktop_act"]:
            m = edit_mission()
            m["steps"] = [{"op": op}]
            with self.assertRaises(b.BridgeError):
                e.validate(m)

    def test_bad_path(self):
        m = edit_mission()
        m["steps"][0]["path"] = "game.ServerScriptService..Bad"
        with self.assertRaises(b.BridgeError):
            e.validate(m)

    def test_cloud_mission_edit_forbidden(self):
        m = edit_mission()
        m["target"] = {"place_id": 12345}
        with self.assertRaises(b.BridgeError):
            e.validate(m)

    def test_no_retry_on_bad_readback(self):
        with tempfile.TemporaryDirectory() as d:
            c = Fake()
            r = b.Report(Path(d) / "relatorios" / "r")
            call = c.call

            def bad(name, args=None, timeout=35):
                out = call(name, args, timeout)
                if name == "multi_edit":
                    c.source = "unexpected"
                return out

            c.call = bad
            with (
                patch("genesis.legacy.bridge.ask", return_value="ALTERAR"),
                self.assertRaises(b.BridgeError),
            ):
                e.execute(c, r, c.row, edit_mission())
            self.assertEqual(sum(n == "multi_edit" for n, a in c.calls), 1)
            self.assertTrue(any(x["step"] == "Edicao" and x["status"] == "AVISO" for x in r.events))

    def test_strict_fields(self):
        m = edit_mission()
        m["steps"][0]["studio_id"] = "other"
        with self.assertRaises(b.BridgeError):
            e.validate(m)


if __name__ == "__main__":
    unittest.main()

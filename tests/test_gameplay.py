import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from genesis.legacy import gameplay as g

READY = dict(
    ready=True,
    customized=False,
    racing=False,
    menu=True,
    hud=False,
    character=True,
    start=True,
    leave=False,
    camera="Scriptable",
)
RACING = dict(
    READY,
    customized=True,
    racing=True,
    menu=False,
    hud=True,
    start=False,
    leave=True,
    camera="Custom",
)
EXITED = dict(RACING, racing=False, leave=False)
PLAY = json.loads((Path(__file__).parent / "fixtures" / "play_state.json").read_text())


def payload(d):
    return {"content": [{"type": "text", "text": "GENESIS_QA:" + json.dumps(d)}], "isError": False}


class Fake:
    def __init__(self, cloud=False):
        self.tools = {
            k: {
                "inputSchema": {
                    "properties": {"studio_id": {}, "datamodel_type": {}, "capture_id": {}}
                }
            }
            for k in (
                "get_studio_state",
                "execute_luau",
                "user_mouse_input",
                "screen_capture",
                "get_console_output",
            )
        }
        self.cloud = cloud
        self.state = READY
        self.clicks = []
        self.calls = []
        self.ignore_click = False
        self.invalid = False

    def call(self, name, args=None, timeout=35):
        self.calls.append((name, args))
        args = args or {}
        if name == "list_roblox_studios":
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {
                                "studios": [
                                    {
                                        "id": "x",
                                        "name": "MORRO_FREEROAM_TESTE.rbxl",
                                        "persistedToCloud": self.cloud,
                                    }
                                ]
                            }
                        ),
                    }
                ]
            }
        if name == "get_studio_state":
            return PLAY
        if name == "execute_luau":
            assert args["datamodel_type"] == "Client" and args["code"] == g.PROBE
            return (
                payload(self.state)
                if not self.invalid
                else {"content": [{"type": "text", "text": "unknown"}]}
            )
        if name == "user_mouse_input":
            assert args["datamodel_type"] == "Client" and args["studio_id"] == "x"
            path = args["actions"][1]["instance_path"]
            self.clicks.append(path)
            if not self.ignore_click:
                self.state = RACING if path == g.START else EXITED
            return {"content": [{"type": "text", "text": "accepted"}]}
        if name == "screen_capture":
            return {
                "content": [
                    {
                        "type": "image",
                        "mimeType": "image/png",
                        "data": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jr1sAAAAASUVORK5CYII=",
                    }
                ]
            }
        return {"content": [{"type": "text", "text": "[]"}]}


class QA(unittest.TestCase):
    def runqa(self, c):
        with tempfile.TemporaryDirectory() as d, patch("genesis.legacy.gameplay.time.sleep"):
            r = b.Report(Path(d) / "r")
            g.run(c, r, "x")
            return r.events

    def test_success(self):
        c = Fake()
        ev = self.runqa(c)
        self.assertEqual(c.clicks, [g.START, g.EXIT])
        self.assertTrue(any(e["step"] == "QA interativa" and e["status"] == "OK" for e in ev))

    def test_cloud(self):
        c = Fake(True)
        self.runqa(c)
        self.assertFalse(c.clicks)
        self.assertFalse(any(n == "execute_luau" for n, a in c.calls))

    def test_unknown_probe(self):
        c = Fake()
        c.invalid = True
        self.runqa(c)
        self.assertFalse(c.clicks)

    def test_no_click_retry(self):
        c = Fake()
        c.ignore_click = True
        ev = self.runqa(c)
        self.assertEqual(c.clicks, [g.START])
        self.assertTrue(any(e["step"] == "QA interativa" and e["status"] == "FALHA" for e in ev))

    def test_unready(self):
        c = Fake()
        c.state = dict(READY, ready=False)
        self.runqa(c)
        self.assertFalse(c.clicks)

    def test_unknown_path(self):
        c = Fake()
        self.assertRaises(b.BridgeError, g.click, c, None, "x", "LocalPlayer.PlayerGui.Other")
        self.assertFalse(c.calls)

    def test_decoder(self):
        self.assertEqual(g.decode_probe(payload(READY)), READY)
        self.assertEqual(
            g.decode_probe(
                {
                    "content": [
                        {"type": "text", "text": json.dumps("GENESIS_QA:" + json.dumps(READY))}
                    ]
                }
            ),
            READY,
        )
        self.assertIsNone(g.decode_probe(payload(dict(READY, ready="true"))))
        self.assertIsNone(g.decode_probe(payload(dict(READY, extra=True))))

    def test_conflicting_probe(self):
        x = payload(READY)
        x["content"] += payload(RACING)["content"]
        self.assertIsNone(g.decode_probe(x))

    def test_no_action_if_already_racing(self):
        c = Fake()
        c.state = RACING
        self.runqa(c)
        self.assertFalse(c.clicks)


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy import bridge as b
from genesis.legacy import percurso as p
from tests.test_gameplay import Fake

BASE = dict(
    x=-75.0,
    y=3.5,
    z=-59.0,
    dx=0.0,
    dz=-1.0,
    speed=16.0,
    alive=True,
    seated=False,
    focused=False,
    racing=True,
    customized=True,
    camera="Custom",
    progress=0,
    started=0,
)


def payload(d):
    return {
        "content": [{"type": "text", "text": "GENESIS_MOVE:" + json.dumps(d)}],
        "isError": False,
    }


class MoveFake(Fake):
    def __init__(self, states, cloud=False, fail=False):
        super().__init__(cloud)
        self.states = list(states)
        self.keys = []
        self.fail = fail
        self.tools["user_keyboard_input"] = {
            "inputSchema": {"properties": {"studio_id": {}, "datamodel_type": {}, "actions": {}}}
        }

    def call(self, name, args=None, timeout=35):
        if name == "execute_luau":
            assert args["code"] == p.PROBE and args["datamodel_type"] == "Client"
            return payload(self.states.pop(0)) if self.states else {"isError": True}
        if name == "user_keyboard_input":
            assert args["studio_id"] == "x" and args["datamodel_type"] == "Client"
            a = args["actions"]
            assert (
                a[0] == {"action": "keyDown", "key_code": "W"}
                and a[-1] == {"action": "keyUp", "key_code": "W"}
                and 200 <= a[1]["wait_time_ms"] <= 600
            )
            self.keys.append(a)
            return {"isError": self.fail, "content": [{"type": "text", "text": "Success"}]}
        return super().call(name, args, timeout)


class TestPercurso(unittest.TestCase):
    def check(self, c, success=False):
        with tempfile.TemporaryDirectory() as d, patch("genesis.legacy.percurso.time.sleep"):
            r = b.Report(Path(d) / "r")
            if success:
                p.run(c, r, "x")
                self.assertTrue(
                    any(e["step"] == "QA primeira pipa" and e["status"] == "OK" for e in r.events)
                )
            else:
                with self.assertRaises(b.BridgeError):
                    p.run(c, r, "x")
                self.assertFalse(any(e["step"] == "QA primeira pipa" for e in r.events))

    def test_success(self):
        c = MoveFake([BASE, dict(BASE, z=-68.0), dict(BASE, z=-73.0, progress=1, started=100.0)])
        self.check(c, True)
        self.assertEqual(len(c.keys), 2)

    def test_cloud(self):
        c = MoveFake([BASE], cloud=True)
        self.check(c)
        self.assertFalse(c.keys)

    def test_direction(self):
        c = MoveFake([dict(BASE, dz=1)])
        self.check(c)
        self.assertFalse(c.keys)

    def test_focused(self):
        c = MoveFake([dict(BASE, focused=True)])
        self.check(c)
        self.assertFalse(c.keys)

    def test_no_movement(self):
        c = MoveFake([BASE, BASE])
        self.check(c)
        self.assertEqual(len(c.keys), 1)

    def test_key_error(self):
        c = MoveFake([BASE], fail=True)
        self.check(c)
        self.assertEqual(len(c.keys), 1)

    def test_unexpected_progress(self):
        c = MoveFake([BASE, dict(BASE, z=-70, progress=2, started=100)])
        self.check(c)
        self.assertEqual(len(c.keys), 1)

    def test_timer_not_confirmed(self):
        c = MoveFake([BASE, dict(BASE, z=-70, progress=1)])
        self.check(c)
        self.assertEqual(len(c.keys), 1)

    def test_limit(self):
        c = MoveFake([BASE, dict(BASE, z=-61), dict(BASE, z=-63), dict(BASE, z=-65)])
        self.check(c)
        self.assertEqual(len(c.keys), 3)

    def test_decode(self):
        self.assertEqual(p.decode(payload(BASE)), BASE)
        self.assertIsNone(p.decode(payload(dict(BASE, x=float("nan")))))
        self.assertIsNone(p.decode(payload(dict(BASE, progress=1.5))))
        self.assertIsNone(p.decode(payload(dict(BASE, alive=1))))
        self.assertIsNone(p.decode(payload(dict(BASE, speed="16"))))
        a = payload(BASE)
        a["content"] += payload(dict(BASE, z=-60))["content"]
        self.assertIsNone(p.decode(a))

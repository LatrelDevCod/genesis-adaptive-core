import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis.legacy.bridge import (
    MCP,
    BridgeError,
    Report,
    clean_text,
    discover_studios,
    model_state,
    pick_studios,
    roblox_diagnostic,
    roblox_launcher,
    studio_state,
    tool_call,
)

FAKE = r"""
import json,sys,base64
state='edit'
schema=lambda props,required: {'type':'object','properties':{k:{'type':v} for k,v in props.items()},'required':required}
props={'studio_id':'string'}
tools=[{'name':'list_roblox_studios','inputSchema':schema({},[])},
{'name':'get_studio_state','inputSchema':schema(props,['studio_id'])},
{'name':'get_console_output','inputSchema':schema(props,['studio_id'])},
{'name':'screen_capture','inputSchema':schema(dict(props,capture_id='string',datamodel_type='string'),['studio_id','capture_id','datamodel_type'])},
{'name':'start_stop_play','inputSchema':schema(dict(props,is_start='boolean'),['studio_id','is_start'])}]
for line in sys.stdin:
    q=json.loads(line)
    if 'id' not in q: continue
    method=q['method']; p=q.get('params',{})
    if method=='initialize': r={'protocolVersion':'2025-11-25','serverInfo':{'name':'mock','version':'1'},'capabilities':{'tools':{}}}
    elif method=='tools/list': r={'tools':tools}
    elif method=='tools/call':
        n=p['name']; a=p['arguments']
        if n=='list_roblox_studios': data={'studios':[{'id':'TEST-STUDIO','name':'Morro mock','persistedToCloud':False}]}
        elif a.get('studio_id')!='TEST-STUDIO': data={'error':'incorrect target'}
        elif n=='get_studio_state':
            data='- Current Studio Mode: Edit\n- Available DataModels: Edit\n- Focused DataModel in the viewport: Edit' if state=='edit' else '- Current Studio Mode: Play\n- Available DataModels: Client, Server\n- Focused DataModel in the viewport: Client\n- Edit is also available during this playtest to tools whose description says so'
            print(json.dumps({'jsonrpc':'2.0','id':q['id'],'result':{'content':[{'type':'text','text':data}],'isError':False}}),flush=True); continue
        elif n=='get_console_output': data={'log':'mock log'}
        elif n=='screen_capture':
            if a.get('datamodel_type') != ('Edit' if state=='edit' else 'Client'):
                print(json.dumps({'jsonrpc':'2.0','id':q['id'],'result':{'isError':True,'content':[]}}),flush=True); continue
            r={'content':[{'type':'image','mimeType':'image/png','data':'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jr1sAAAAASUVORK5CYII='}]}; print(json.dumps({'jsonrpc':'2.0','id':q['id'],'result':r}),flush=True); continue
        elif n=='start_stop_play': state='play' if a['is_start'] else 'edit'; data={'ok':True}
        else: data={}
        r={'content':[{'type':'text','text':json.dumps(data)}]}
    else: r={}
    print(json.dumps({'jsonrpc':'2.0','id':q['id'],'result':r}),flush=True)
"""


def fake_command():
    return [sys.executable, "-u", "-c", FAKE]


class BridgeTests(unittest.TestCase):
    def test_roblox_launcher_no_escaped_quotes(self):
        with tempfile.TemporaryDirectory(prefix="bridge folder ") as d:
            batch = Path(d) / "mcp.bat"
            batch.write_text("@echo off\necho BRIDGE_OK\n")
            cmd, cwd = roblox_launcher(batch)
            self.assertEqual(cwd, d)
            self.assertEqual(cmd[1:], ["/d", "/v:off", "/c", "call", r".\mcp.bat"])
            self.assertNotIn('\\"', subprocess.list2cmdline(cmd))

    def test_roblox_launcher_missing(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(BridgeError):
                roblox_launcher(Path(d) / "mcp.bat")

    @unittest.skipUnless(os.name == "nt", "requires actual Windows cmd.exe")
    def test_windows_batch_execution(self):
        with tempfile.TemporaryDirectory(prefix="bridge folder ") as d:
            batch = Path(d) / "mcp.bat"
            batch.write_bytes(b"@echo off\r\necho BRIDGE_OK\r\n")
            cmd, cwd = roblox_launcher(batch)
            result = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=10, check=True)
            self.assertIn(b"BRIDGE_OK", result.stdout)

    def test_mcp(self):
        with MCP(fake_command()) as c:
            self.assertEqual(c.info["protocolVersion"], "2025-11-25")
            self.assertEqual(len(c.catalog()), 5)
            rows = pick_studios(c.call("list_roblox_studios"))
            self.assertEqual(rows[0]["id"], "TEST-STUDIO")

    def test_schema_reject_missing(self):
        with MCP(fake_command()) as c:
            c.catalog()
            with self.assertRaises(BridgeError):
                c.call("get_studio_state")
            with self.assertRaises(BridgeError):
                c.call("start_stop_play", {"studio_id": "TEST-STUDIO", "is_start": "true"})

    def test_unknown_state(self):
        self.assertEqual(
            model_state({"content": [{"type": "text", "text": "maybe playing"}]}), "unknown"
        )

    def test_state(self):
        self.assertEqual(
            model_state({"structuredContent": {"availableDatamodelTypes": ["Edit"]}}), "edit"
        )
        self.assertEqual(
            model_state({"structuredContent": {"availableDatamodelTypes": ["Client", "Server"]}}),
            "play",
        )

    def test_image_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with MCP(fake_command()) as c:
                c.catalog()
                x = tool_call(
                    c,
                    r,
                    "roblox",
                    "screen_capture",
                    {"studio_id": "TEST-STUDIO", "capture_id": "mock", "datamodel_type": "Edit"},
                )
                self.assertIsNotNone(x)
            self.assertEqual(len(list(r.path.glob("*.png"))), 1)
            self.assertTrue(r.finish().is_file())

    def test_deny_actions(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with self.assertRaises(BridgeError):
                tool_call(None, r, "roblox", "execute_luau", {})
            with self.assertRaises(BridgeError):
                tool_call(None, r, "roblox", "start_stop_play", {})
            with self.assertRaises(BridgeError):
                tool_call(None, r, "deskdive", "desktop_act", {})

    def test_readonly_run(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with patch("genesis.legacy.bridge.ask", side_effect=["1", ""]):
                roblox_diagnostic(r, fake_command())
            self.assertFalse(any(x["step"] == "roblox.start_stop_play" for x in r.events))
            self.assertTrue(
                any(
                    x["step"] == "roblox.get_console_output" and x["status"] == "OK"
                    for x in r.events
                )
            )

    def test_play_run(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with (
                patch("genesis.legacy.bridge.ask", side_effect=["1", "TESTAR"]),
                patch("genesis.legacy.bridge.time.sleep"),
            ):
                roblox_diagnostic(r, fake_command())
            self.assertEqual(
                sum(
                    x["step"] == "roblox.start_stop_play" and x["status"] == "OK" for x in r.events
                ),
                2,
            )
            self.assertTrue(any(x["step"] == "Play" and x["status"] == "OK" for x in r.events))
            self.assertEqual(len(list(r.path.glob("*.png"))), 2)
            self.assertTrue(
                any(x["step"] == "Retorno a Edit" and x["status"] == "OK" for x in r.events)
            )

    def test_real_edit_text(self):
        result = {
            "content": [
                {
                    "type": "text",
                    "text": "- Current Studio Mode: Edit\n- Available DataModels: Edit\n- Focused DataModel in the viewport: Edit",
                }
            ],
            "isError": False,
        }
        self.assertEqual(studio_state(result), ("edit", {"Edit"}))

    def test_contradictory_state(self):
        self.assertEqual(
            studio_state(
                {
                    "content": [
                        {
                            "type": "text",
                            "text": "- Current Studio Mode: Edit\n- Available DataModels: Edit, Client\n- Focused DataModel in the viewport: Edit",
                        }
                    ]
                }
            ),
            ("unknown", set()),
        )

    def test_cloud_no_play(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            cmd = [
                sys.executable,
                "-u",
                "-c",
                FAKE.replace("'persistedToCloud':False", "'persistedToCloud':True"),
            ]
            with patch("genesis.legacy.bridge.ask", side_effect=["1"]):
                roblox_diagnostic(r, cmd)
            self.assertTrue(
                any(x["step"] == "Play automatico" and x["status"] == "PULADO" for x in r.events)
            )
            self.assertFalse(any(x["step"] == "roblox.start_stop_play" for x in r.events))

    def test_discovery_delayed_registration(self):
        empty = {"content": [{"type": "text", "text": '{"studios":[]}'}], "isError": False}
        ready = {
            "content": [
                {"type": "text", "text": '{"studios":[{"id":"TEST-STUDIO","name":"Morro"}]}'}
            ],
            "isError": False,
        }
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with (
                patch("genesis.legacy.bridge.tool_call", side_effect=[empty, empty, ready]) as call,
                patch("genesis.legacy.bridge.time.sleep") as sleep,
            ):
                self.assertEqual(discover_studios(None, r)[0]["id"], "TEST-STUDIO")
                self.assertEqual(call.call_count, 3)
                self.assertEqual([x.args[0] for x in sleep.call_args_list], [2, 4])

    def test_discovery_empty_is_bounded(self):
        empty = {"content": [{"type": "text", "text": '{"studios":[]}'}], "isError": False}
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with (
                patch("genesis.legacy.bridge.tool_call", return_value=empty) as call,
                patch("genesis.legacy.bridge.time.sleep"),
            ):
                self.assertEqual(discover_studios(None, r), [])
                self.assertEqual(call.call_count, 4)

    def test_discovery_error_stops(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with patch("genesis.legacy.bridge.tool_call", return_value=None) as call:
                self.assertIsNone(discover_studios(None, r))
                self.assertEqual(call.call_count, 1)

    def test_redaction(self):
        self.assertNotIn("sk-" + "1" * 23, clean_text("key sk-" + "1" * 23))
        self.assertNotIn("hunter2", clean_text("password=hunter2"))

    def test_cancel_select(self):
        with tempfile.TemporaryDirectory() as d:
            r = Report(Path(d) / "report")
            with patch("genesis.legacy.bridge.ask", return_value=""):
                roblox_diagnostic(r, fake_command())
            self.assertFalse(any(x["step"] == "roblox.get_console_output" for x in r.events))


if __name__ == "__main__":
    unittest.main()

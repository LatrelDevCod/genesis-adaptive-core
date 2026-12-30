"""Offline public package contracts."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from genesis import VERSION
from genesis.cli import main
from genesis.paths import ROOT


class PublicCLI(unittest.TestCase):
    def invoke(self, *args, code=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(main(list(args)), code, stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())
        return stdout.getvalue()

    def test_catalog(self):
        names = json.loads(self.invoke("list"))
        self.assertEqual(len(names), 7)
        for name in names:
            self.assertTrue(json.loads(self.invoke("check", "@" + name))["valid"])

    def test_no_dispatch_in_plan(self):
        with (
            patch("genesis.engine.Engine.run", side_effect=AssertionError),
            patch("genesis.adapters.connect", side_effect=AssertionError),
        ):
            rows = json.loads(self.invoke("plan", "@bancada"))
            self.assertEqual([r["tools"] for r in rows if r["requires_approval"]], [["lab.press"]])
            self.assertIn("desktop metadata", [effect for r in rows for effect in r["effects"]])

    def test_branch_approval(self):
        rows = json.loads(self.invoke("plan", "@software"))
        self.assertTrue(any("else" in s["path"] and s["requires_approval"] for s in rows))
        self.assertTrue(any("then" in s["path"] for s in rows))

    def test_missing_input(self):
        self.invoke("check", "@missing", code=2)

    def test_walkthrough(self):
        events = [json.loads(x) for x in self.invoke("run", "@retomar").splitlines()]
        self.assertEqual(events[-1]["kind"], "complete")
        self.assertTrue(any(x["data"] == {"total": 42} for x in events))
        summary = json.loads(self.invoke("report", "--run-id", events[-1]["run"]))
        self.assertEqual(summary["status"], "complete")

    def test_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "broken.json"
            for text in (
                "[]",
                '{"id":2,"id":3}',
                '{"schema":2,"id":"bad","steps":[{"id":"send","tool":"shell"}]}',
            ):
                f.write_text(text)
                self.invoke("plan", str(f), code=2)

    def test_sample(self):
        self.assertEqual(
            json.loads(self.invoke("learn", str(ROOT / "exemplo_aprender.json")))["predictions"],
            ["vila-nova-17", "céu-azul"],
        )

    def test_synthetic(self):
        self.assertTrue(json.loads((ROOT / "datasets/studio.json").read_text())["synthetic"])

    def test_legacy_validation_only(self):
        file = Path(__file__).parent / "missoes/01_MAPEAR_MORRO.json"
        self.assertTrue(json.loads(self.invoke("check", str(file)))["valid"])
        self.invoke("run", str(file), code=2)

    def test_custom_home(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d) / "workspace with spaces"
            env = {**os.environ, "GENESIS_HOME": str(home)}
            for args in [["--version"], ["run", "@retomar"]]:
                r = subprocess.run(
                    [sys.executable, "-m", "genesis", *args],
                    capture_output=True,
                    env=env,
                    timeout=12,
                )
                self.assertEqual(r.returncode, 0, r.stderr)
                if args == ["--version"]:
                    self.assertIn(VERSION.encode(), r.stdout)
                    self.assertFalse(home.exists())
            self.assertTrue((home / "genesis.sqlite3").is_file())

    def test_isolated_demo(self):
        self.assertEqual(json.loads(self.invoke("demo"))["maze_steps"], [8, 8, 18])

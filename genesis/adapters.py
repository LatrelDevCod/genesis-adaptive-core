"""Trusted capabilities. Never dispatch a raw MCP name, command or path supplied by JSON."""

import json
import os
import queue
import subprocess
import sys
import threading
from contextlib import ExitStack
from pathlib import Path

from .engine import Tool
from .perception import Cache, Observation, select
from .records import summarize

SOURCE = '''def format_time(ms):
    """Convert nonnegative milliseconds to m:ss.mmm."""
    if type(ms) is not int or ms < 0:
        raise ValueError("milliseconds")
    minutes, rest = divmod(ms, 60000)
    return f"{minutes}:{rest//1000:02d}.{rest%1000:03d}"
'''
TEST = """import unittest

class TestTime(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(format_time(0), "0:00.000")
    def test_lap(self):
        self.assertEqual(format_time(79520), "1:19.520")
    def test_invalid(self):
        with self.assertRaises(ValueError):
            format_time(-1)

if __name__ == "__main__":
    unittest.main()
"""
PROJECT = {"tempo.py": SOURCE, "test_tempo.py": "from tempo import format_time\n" + TEST}

OFICINA_BUG = '''def media(values):
    """Return the arithmetic mean; reject an empty series."""
    if not values:
        raise ValueError("values")
    return sum(values)
'''
OFICINA_FIX = OFICINA_BUG.replace(
    "    return sum(values)\n", "    return sum(values) / len(values)\n"
)
OFICINA_TEST = """import unittest

from media import media

class TestMedia(unittest.TestCase):
    def test_pair(self):
        self.assertEqual(media([2, 4]), 3)
    def test_single(self):
        self.assertEqual(media([10]), 10)
    def test_empty(self):
        with self.assertRaises(ValueError):
            media([])

if __name__ == "__main__":
    unittest.main()
"""
OFICINA = {
    "buggy": {"media.py": OFICINA_BUG, "test_media.py": OFICINA_TEST},
    "fixed": {"media.py": OFICINA_FIX, "test_media.py": OFICINA_TEST},
}


def connect(domain):
    """Resolve optional integrations only when a mission actually uses them."""
    from .connect import connect as open_session

    return open_session(domain)


class Lab:
    def __init__(self):
        self.p = subprocess.Popen(
            [sys.executable, "-I", str(Path(__file__).with_name("lab.py"))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf8",
        )
        self.q = queue.Queue()

        def pump():
            for line in self.p.stdout:
                self.q.put(line)

        threading.Thread(target=pump, daemon=True).start()

    def request(self, cmd="read"):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()
        try:
            d = json.loads(self.q.get(timeout=4))
        except queue.Empty:
            raise TimeoutError("lab")
        if d["pid"] != self.p.pid:
            raise RuntimeError("window changed")
        return d

    def observe(self):
        return Observation("Tk.widget", self.request())

    def press(self, name):
        d = self.request()
        if select(d["elements"], dict(name=name, role="button", enabled=True))["id"] != "add":
            raise LookupError("button")
        self.request("press")
        return [self.p.pid, d["count"]]

    def undo(self, receipt, **_):
        if self.p.pid != receipt[0] or self.request()["count"] != receipt[1] + 1:
            raise RuntimeError("lab changed")
        if self.request("undo")["count"] != receipt[1]:
            raise RuntimeError("undo")

    def close(self):
        self.p.stdin.close()
        try:
            self.p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.p.stdout.close()


def displays():
    if os.name != "nt":
        return []
    import ctypes as c
    from ctypes import wintypes as w

    monitors = []
    callback = c.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, c.POINTER(w.RECT), w.LPARAM)

    @callback
    def visit(h, dc, r, data):
        v = r.contents
        x, y = w.UINT(), w.UINT()
        try:
            dpi = (
                x.value
                if c.windll.shcore.GetDpiForMonitor(h, 0, c.byref(x), c.byref(y)) == 0
                else None
            )
        except (OSError, AttributeError):
            dpi = None
        monitors.append(
            dict(x=v.left, y=v.top, width=v.right - v.left, height=v.bottom - v.top, dpi=dpi)
        )
        return True

    c.windll.user32.EnumDisplayMonitors(None, None, visit, 0)
    return monitors


class Adapters:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(exist_ok=True, parents=True)
        self.stack = ExitStack()
        self.clients = {}
        self.cache = Cache()
        self.app = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stack.close()

    def lab(self):
        if not self.app:
            self.app = Lab()
            self.stack.callback(self.app.close)
        return self.app

    def client(self, domain):
        if domain not in self.clients:
            self.clients[domain] = self.stack.enter_context(connect(domain))
        return self.clients[domain]

    def schemas(self, domain):
        def fetch():
            existing = domain in self.clients
            client = self.client(domain)
            offered = client.catalog() if existing else client.tools
            return {n: t.get("inputSchema", {}) for n, t in offered.items()}

        return self.cache.read(domain, 30, fetch)

    def desktop(self):
        tools = self.schemas("deskdive")
        if "include_image" not in tools.get("desktop_observe", {}).get("properties", {}):
            raise LookupError("semantic-only mode unavailable")
        r = self.client("deskdive").call("desktop_observe", {"include_image": False}, 8)
        if r.get("isError"):
            raise OSError("DeskDive unavailable")
        sem = r["structuredContent"]["semantic"]
        window = sem["window"]
        # Do not record titles, typed text, process names or raw nodes from other applications.
        own = bool(self.app and self.app.p.pid == window.get("process_id"))
        nodes = [
            {k: v for k, v in node.items() if k in ("id", "role", "bounds")}
            for node in sem["nodes"][:80]
            if not node.get("protected")
        ]
        return Observation(
            "DeskDive.MCP",
            dict(
                available=True,
                app="lab" if own else "other",
                focused=own,
                monitors=displays(),
                topology=sem["topology_revision"],
                elements=nodes if own else [],
                tools=sorted(tools),
                node_count=len(nodes),
                truncated=sem.get("truncated", False),
            ),
        )

    def studios(self):
        from .legacy.bridge import pick_studios

        c = self.client("roblox")
        data = pick_studios(c.call("list_roblox_studios", {}, 10))
        return Observation(
            "Roblox.MCP",
            dict(
                instances=len(data),
                local_count=sum(r.get("persistedToCloud") is False for r in data),
                catalog_size=len(self.schemas("roblox")),
            ),
        )

    def project(self):
        path = self.root / "cronometro"
        if path.resolve() != path or path.is_symlink():
            raise PermissionError("unexpected link")
        return path

    def build(self):
        path = self.project()
        made = []
        path.mkdir(exist_ok=True)
        try:
            for name, content in PROJECT.items():
                file = path / name
                if file.is_symlink() or file.resolve() != file:
                    raise PermissionError("link")
                if file.exists():
                    if file.read_bytes() != content.encode():
                        raise FileExistsError(name)
                    continue
                with file.open("xb") as f:
                    f.write(content.encode())
                made.append(name)
        except Exception:
            self.rollback(made)
            raise
        return made

    def rollback(self, made):
        for name in made:
            file = self.project() / name
            if (
                name not in PROJECT
                or file.resolve() != file
                or file.read_bytes() != PROJECT[name].encode()
            ):
                raise PermissionError("edited file preserved")
            file.unlink()

    def inspect(self):
        path = self.project()
        matches = all(
            (path / n).resolve() == path / n
            and (path / n).is_file()
            and (path / n).read_bytes() == body.encode()
            for n, body in PROJECT.items()
        )
        return Observation("filesystem", dict(matches=matches, project="cronometro"))

    def test(self):
        if not self.inspect().facts["matches"]:
            raise PermissionError("project changed")
        # Run only the independently matched sources, with no project imports or user site.
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-"],
            input=SOURCE + "\n" + TEST,
            text=True,
            capture_output=True,
            timeout=6,
        )
        return Observation(
            "python.unittest",
            dict(
                project="cronometro",
                matches=True,
                passed=done.returncode == 0 and "Ran 3 tests" in done.stderr,
                summary=done.stderr.strip()[-180:],
            ),
        )

    def oficina(self):
        path = self.root / "oficina"
        if path.is_symlink() or path.resolve() != path:
            raise PermissionError("unexpected link")
        return path

    def oficina_state(self):
        path = self.root / "oficina"
        if not path.exists():
            if path.is_symlink():
                raise PermissionError("unexpected link")
            return "absent"
        if path.is_symlink() or path.resolve() != path or not path.is_dir():
            raise PermissionError("unexpected link")
        names = set(OFICINA["buggy"])
        present = {p.name for p in path.iterdir()}
        if not present:
            return "absent"
        if present != names:
            return "changed"
        for state in ("buggy", "fixed"):
            if all(
                (path / n).resolve() == path / n
                and (path / n).is_file()
                and (path / n).read_bytes() == OFICINA[state][n].encode()
                for n in names
            ):
                return state
        return "changed"

    def oficina_inspect(self):
        state = self.oficina_state()
        return Observation(
            "filesystem", dict(project="oficina", state=state, matches=state in ("buggy", "fixed"))
        )

    def oficina_seed(self):
        state = self.oficina_state()
        if state != "absent":
            raise FileExistsError("oficina já existe: " + state)
        path = self.oficina()
        made = []
        path.mkdir(exist_ok=True)
        try:
            for name, content in OFICINA["buggy"].items():
                file = path / name
                if file.is_symlink() or file.resolve() != file:
                    raise PermissionError("link")
                if file.exists():
                    raise FileExistsError(name)
                with file.open("xb") as f:
                    f.write(content.encode())
                made.append(name)
        except Exception:
            self.oficina_seed_undo(made)
            raise
        return made

    def oficina_seed_undo(self, made):
        path = self.oficina()
        for name in made:
            file = path / name
            if (
                name not in OFICINA["buggy"]
                or file.resolve() != file
                or not file.is_file()
                or file.read_bytes() != OFICINA["buggy"][name].encode()
            ):
                raise PermissionError("edited file preserved")
            file.unlink()
        try:
            path.rmdir()
        except OSError:
            pass

    def oficina_test(self):
        state = self.oficina_state()
        if state not in ("buggy", "fixed"):
            raise PermissionError("oficina ausente ou alterada: " + state)
        source = OFICINA[state]["media.py"]
        test = OFICINA_TEST.replace("from media import media\n", "")
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-"],
            input=source + "\n" + test,
            text=True,
            capture_output=True,
            timeout=6,
        )
        return Observation(
            "python.unittest",
            dict(
                project="oficina",
                state=state,
                passed=done.returncode == 0 and "Ran 3 tests" in done.stderr,
                summary=done.stderr.strip()[-180:],
            ),
        )

    def oficina_fix(self):
        if self.oficina_state() != "buggy":
            raise FileExistsError("oficina não está no estado com falha")
        with (self.oficina() / "media.py").open("wb") as f:
            f.write(OFICINA["fixed"]["media.py"].encode())
        return ["media.py"]

    def oficina_fix_undo(self, receipt, **_):
        if receipt != ["media.py"] or self.oficina_state() != "fixed":
            raise PermissionError("edited file preserved")
        with (self.oficina() / "media.py").open("wb") as f:
            f.write(OFICINA["buggy"]["media.py"].encode())

    def lab_learning(self):
        from .aprender import run_demo

        report = run_demo()
        maps = report["reinforcement"]
        return Observation(
            "simulation.Q-learning",
            dict(
                rules=[r["search"]["ops"] for r in report["inference"]],
                examples_correct=sum(len(r["predicted"]) for r in report["inference"]),
                before=sum(int(r["before"]["solved"]) for r in maps),
                after=sum(int(r["after"]["solved"]) for r in maps),
                steps=[r["after"]["steps"] for r in maps],
            ),
        )

    def transform(self, examples, item):
        from .inference import apply, infer

        result = infer(json.loads(examples))
        if result["status"] == "candidate":
            result["output"] = apply(result["ops"], json.loads(item))
        return Observation("simulation.inference", result)

    def tools(self):
        return {
            "learn.lab": Tool({}, self.lab_learning),
            "learn.transform": Tool({"examples": str, "item": str}, self.transform),
            "records.stats": Tool(
                {"source": str, "table": str, "field": str, "where": str, "equals": str}, summarize
            ),
            "desktop.observe": Tool({}, self.desktop),
            "studio.discover": Tool({}, self.studios),
            "lab.read": Tool({}, lambda: self.lab().observe()),
            "lab.press": Tool(
                {"name": str},
                lambda name: self.lab().press(name),
                True,
                lambda name: self.lab().observe(),
                lambda r, name: self.lab().undo(r),
                matches=lambda r, f: f["pid"] == r[0] and f["count"] == r[1] + 1,
                scope="lab",
            ),
            "project.build": Tool(
                {}, self.build, True, self.inspect, self.rollback, scope="project"
            ),
            "project.inspect": Tool({}, self.inspect),
            "project.test": Tool({}, self.test),
            "oficina.seed": Tool(
                {},
                self.oficina_seed,
                True,
                self.oficina_inspect,
                self.oficina_seed_undo,
                matches=lambda r, f: f.get("state") == "buggy" and f.get("matches") is True,
                scope="oficina",
            ),
            "oficina.inspect": Tool({}, self.oficina_inspect),
            "oficina.test": Tool({}, self.oficina_test),
            "oficina.fix": Tool(
                {},
                self.oficina_fix,
                True,
                self.oficina_test,
                self.oficina_fix_undo,
                matches=lambda r, f: f.get("state") == "fixed" and f.get("passed") is True,
                scope="oficina",
            ),
            "math.sum": Tool(
                {"a": int, "b": int}, lambda a, b: Observation("python", {"total": a + b})
            ),
        }

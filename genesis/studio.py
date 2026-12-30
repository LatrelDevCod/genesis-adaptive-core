"""Local Studio via official stdio only. No API keys, no host connector and no cloud fallback."""

import argparse
import json
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from genesis.legacy import bridge

from .connect import StudioAuthError, connect
from .paths import DATA

TARGET = "MORRO_FREEROAM_TESTE.rbxl"

CONTROL = {"list_roblox_studios", "get_studio_state", "start_stop_play"}
RACE = {"execute_luau", "user_keyboard_input", "user_mouse_input"}


class TargetError(RuntimeError):
    pass


class Studio:
    def __init__(self, c, record=lambda e: None, race=False):
        self.c, self.record = c, record
        self.allowed = CONTROL | (RACE if race else set())
        if not self.allowed <= set(c.tools):
            raise LookupError("Faltam ferramentas do Studio para a tarefa.")
        for k in self.allowed - {"list_roblox_studios"}:
            if "studio_id" not in c.tools[k].get("inputSchema", {}).get("properties", {}):
                raise TargetError("Servidor sem destino explícito.")
        self.sid = None
        self.target()

    def target(self):
        rows = bridge.pick_studios(self.c.call("list_roblox_studios", {}, 10))
        candidates = [
            x
            for x in rows
            if x.get("persistedToCloud") is False
            and x.get("file") == TARGET
            and x.get("placeId") in (None, 0, "0")
            and x.get("universeId") in (None, 0, "0")
        ]
        if len(candidates) != 1:
            raise TargetError("Abra apenas uma cópia local de " + TARGET + " em Edit.")
        x = candidates[0]
        ident = x.get("id") or x.get("studio_id")
        if not ident or (self.sid is not None and self.sid != ident):
            raise TargetError("Instância do Studio trocada. Interrompido.")
        self.sid = ident
        return x.get("mode")

    def call(self, name, **args):
        if name not in self.allowed or name == "list_roblox_studios":
            raise PermissionError(name)
        reply = self.c.call(name, bridge.rb_args(self.c, name, self.sid, **args), 45)
        if not isinstance(reply, dict) or reply.get("isError"):
            raise RuntimeError("O Studio recusou " + name)
        return reply

    def verify(self, mode, timeout=0):
        limit = time.monotonic() + timeout
        while True:
            if self.target() == mode:
                current, models = bridge.studio_state(self.call("get_studio_state"))
                if current == mode.lower() and ("Client" if mode == "Play" else "Edit") in models:
                    self.record({"verified": mode, "models": sorted(models)})
                    return
            if time.monotonic() >= limit:
                raise TargetError("Estado não confirmado pelo Studio. Esperado " + mode)
            time.sleep(0.3)

    @contextmanager
    def play(self, stop=lambda: False):
        self.verify("Edit")
        if stop():
            raise InterruptedError("Cancelado antes de iniciar.")
        self.record({"command": "start"})
        self.call("start_stop_play", is_start=True)
        try:
            self.verify("Play", 25)
            yield self
        finally:
            current = self.target()
            if current == "Play":
                self.record({"command": "stop"})
                self.call("start_stop_play", is_start=False)
            elif current != "Edit":
                raise TargetError(
                    "Confira o modo do Studio. A instância não confirmou Play nem Edit."
                )
            self.verify("Edit", 20)


def check(play=False, emit=print, stop=lambda: False):
    t = time.monotonic()
    report = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "route": "python-stdio-mcp.bat",
        "target": TARGET,
        "play": play,
        "events": [],
        "status": "failed",
    }

    def event(item):
        report["events"].append(dict(item, ms=round((time.monotonic() - t) * 1000)))
        emit(str(item))

    try:
        with connect("roblox") as c:
            event({"tools": len(c.tools), "race_tools": RACE <= set(c.tools)})
            studio = Studio(c, event)
            if play:
                with studio.play(stop):
                    pass
                if [e["verified"] for e in report["events"] if "verified" in e] != [
                    "Edit",
                    "Play",
                    "Edit",
                ]:
                    raise TargetError("Transição incompleta.")
                if [e["command"] for e in report["events"] if "command" in e] != ["start", "stop"]:
                    raise TargetError("Ciclo de controle incompleto.")
            else:
                studio.verify("Edit")
        report["status"] = "complete"
    except (Exception, KeyboardInterrupt) as exc:
        report["error"] = type(exc).__name__
        if isinstance(
            exc, (StudioAuthError, TargetError, ConnectionError, LookupError)
        ) and not isinstance(exc, KeyError):
            emit(str(exc))
        else:
            emit(
                "Falha no teste local. Confira o modo do Studio e o servidor MCP. "
                + type(exc).__name__
            )
    finally:
        folder = DATA / "reports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ("standalone-" + str(time.time_ns()) + ".json")
        with path.open("x", encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        emit(str(path))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-local-play", action="store_true")
    args = parser.parse_args()
    r = check(args.test_local_play)
    print("Resultado", r["status"])
    raise SystemExit(0 if r["status"] == "complete" else 1)

"""Conexões stdio aos dois programas locais instalados. Sem download ou comandos externos em missões."""

import os
import time
from contextlib import contextmanager
from pathlib import Path

from genesis.legacy import bridge


class Session(bridge.MCP):
    def rpc(self, *args, **kwargs):
        try:
            return super().rpc(*args, **kwargs)
        except bridge.BridgeError as exc:
            if "tempo limite" in str(exc) or "encerrad" in str(exc):
                raise ConnectionError("MCP desconectado ou sem resposta") from exc
            raise OSError("MCP recusou a solicitação") from exc


class StudioAuthError(PermissionError):
    pass


def discover(client, domain):
    for attempt in range(2):
        client.catalog()
        if domain != "roblox":
            break
        if any(
            "rejected" in line.lower() and "token" in line.lower() for line in client.stderr_tail
        ):
            raise StudioAuthError(
                "O Studio recusou a sessão MCP. Execute python -m genesis.studio "
                "no terminal do Windows com o mesmo usuário do Studio e o MCP habilitado."
            )
        if "list_roblox_studios" in client.tools:
            return
        if not attempt:
            time.sleep(0.5)
    if not client.tools:
        raise LookupError("Catálogo MCP vazio. Confira o servidor no aplicativo.")
    if domain == "roblox":
        raise LookupError("O servidor não oferece a lista de instâncias do Studio.")


@contextmanager
def connect(domain):
    if os.name != "nt":
        raise OSError("This adapter requires Windows / Este adaptador requer Windows")
    roots = [Path.home() / "AppData/Local"]
    local = os.environ.get("LOCALAPPDATA")
    if local and Path(local).is_absolute():
        roots.insert(0, Path(local))
    relative = {"deskdive": "DeskDive/bin/deskdive.exe", "roblox": "Roblox/mcp.bat"}[domain]
    file = next((r / relative for r in roots if (r / relative).is_file()), None)
    if not file:
        raise FileNotFoundError(relative)
    cmd, cwd = (
        bridge.roblox_launcher(file)
        if domain == "roblox"
        else ([str(file), "mcp"], str(file.parent))
    )
    with Session(cmd, cwd=cwd) as client:
        discover(client, domain)
        yield client


if __name__ == "__main__":
    for domain, tool in [("deskdive", "session_status"), ("roblox", "list_roblox_studios")]:
        try:
            with connect(domain) as c:
                print(
                    domain,
                    len(c.tools),
                    "ok" if not c.call(tool).get("isError") else "indisponível",
                    flush=True,
                )
                if domain == "deskdive":
                    d = c.call("desktop_observe", {"include_image": False})
                    print("observation", bool(d.get("structuredContent")), flush=True)
        except Exception as e:
            print(domain, str(e)[:340], flush=True)

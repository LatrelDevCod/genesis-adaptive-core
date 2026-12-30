"""Bounded first-checkpoint QA, using real W input, no teleports or remote calls."""

import json
import math
import time

from genesis.legacy import bridge as b
from genesis.legacy import gameplay as g

# Route point verified in the 0.31.0 audit (RotaPipas.lua).
X, Z = -75.0, -74.0
PROBE = r"""
local p=game:GetService("Players").LocalPlayer
local m=p and p.Character
local h=m and m:FindFirstChildOfClass("Humanoid")
local root=m and m:FindFirstChild("HumanoidRootPart")
local cam=workspace.CurrentCamera
if not p or not h or not root or not cam then return "GENESIS_MOVE:missing" end
local v=root.Position
local look=cam.CFrame.LookVector
return "GENESIS_MOVE:"..game:GetService("HttpService"):JSONEncode({
 x=v.X,y=v.Y,z=v.Z,dx=look.X,dz=look.Z,speed=h.WalkSpeed,
 alive=h.Health>0,seated=h.SeatPart~=nil,focused=game:GetService("UserInputService"):GetFocusedTextBox()~=nil,
 racing=p:GetAttribute("Corrida")==true,customized=p:GetAttribute("MorroCustomized")==true,
 camera=cam.CameraType.Name,progress=p:GetAttribute("PipasNaVolta"),started=p:GetAttribute("InicioVolta")})
"""
NUM = {"x", "y", "z", "dx", "dz", "speed", "progress", "started"}
BOOL = {"alive", "seated", "focused", "racing", "customized"}


def decode(result):
    if not isinstance(result, dict) or result.get("isError"):
        return None
    found = []
    for item in result.get("content", []):
        if not isinstance(item, dict) or item.get("type") != "text":
            continue
        text = item.get("text", "")
        if not isinstance(text, str) or not text.startswith("GENESIS_MOVE:"):
            continue
        try:
            d = json.loads(text[len("GENESIS_MOVE:") :])
        except ValueError:
            return None
        if not isinstance(d, dict) or set(d) != NUM | BOOL | {"camera"}:
            return None
        if not all(type(d[k]) in (int, float) and math.isfinite(d[k]) for k in NUM):
            return None
        if not all(type(d[k]) is bool for k in BOOL) or not isinstance(d["camera"], str):
            return None
        if not (
            0 <= d["progress"] <= 10 and int(d["progress"]) == d["progress"] and d["started"] >= 0
        ):
            return None
        found.append(d)
    return found[0] if found and all(d == found[0] for d in found) else None


def probe(c, r, sid):
    g.check_client(c, r, sid)
    res = c.call(
        "execute_luau",
        b.rb_args(c, "execute_luau", sid, datamodel_type="Client", code=PROBE, timeout=15),
        25,
    )
    r.save("percurso_probe", res)
    d = decode(res)
    if d is None:
        raise b.BridgeError("Sonda percurso invalida; sem novo input.")
    r.event("Estado percurso", "INFO", json.dumps(d, sort_keys=True))
    return d


def distance(d):
    return math.hypot(d["x"] - X, d["z"] - Z)


def safe(d):
    return (
        d["alive"]
        and not d["seated"]
        and not d["focused"]
        and d["racing"]
        and d["customized"]
        and d["camera"] == "Custom"
        and 6 <= d["speed"] <= 32
    )


def aligned(d):
    n = math.hypot(d["dx"], d["dz"])
    dist = distance(d)
    return (
        n > 0.1
        and dist > 0.1
        and ((X - d["x"]) * d["dx"] + (Z - d["z"]) * d["dz"]) / (n * dist) > 0.90
    )


def pulse(c, r, sid, ms):
    if type(ms) is not int or not 200 <= ms <= 600:
        raise b.BridgeError("Pulso fora do limite.")
    g.check_client(c, r, sid)
    actions = [
        {"action": "keyDown", "key_code": "W"},
        {"action": "wait", "wait_time_ms": ms},
        {"action": "keyUp", "key_code": "W"},
    ]
    res = c.call(
        "user_keyboard_input",
        b.rb_args(c, "user_keyboard_input", sid, datamodel_type="Client", actions=actions),
        25,
    )
    r.save("percurso_teclado", res)
    if res.get("isError"):
        raise b.BridgeError(
            "Teclado retornou erro; nao repetir. O Play sera encerrado pelo fluxo externo."
        )
    r.event("Teclado", "INFO", f"W por {ms} ms; efeito a verificar.")


def run(c, r, sid):
    d = probe(c, r, sid)
    if (
        not safe(d)
        or d["progress"] != 0
        or d["started"] != 0
        or not 5 < distance(d) <= 25
        or abs(d["y"] - 0.44) > 8
    ):
        raise b.BridgeError("Largada esperada nao confirmada; sem movimento.")
    origin = d
    for _ in range(3):
        if not safe(d) or not aligned(d):
            raise b.BridgeError("Camera ou estado divergente; sem novo movimento.")
        ms = int(max(200, min(600, (distance(d) - 2) / d["speed"] * 1000)))
        pulse(c, r, sid, ms)
        time.sleep(0.6)
        nxt = probe(c, r, sid)
        moved = math.hypot(nxt["x"] - d["x"], nxt["z"] - d["z"])
        if not safe(nxt):
            raise b.BridgeError("Estado alterado apos movimento; sem novo input.")
        if moved < 0.8 or moved > 28 or distance(nxt) > distance(d) - 0.5:
            raise b.BridgeError("Deslocamento para a primeira pipa nao confirmado; sem repetir.")
        r.event(
            "QA movimento",
            "OK",
            f"Deslocamento {moved:.2f} studs; distancia restante {distance(nxt):.2f}.",
        )
        if nxt["progress"] == 1 and nxt["started"] > 0:
            r.event(
                "QA primeira pipa",
                "OK",
                f"Progresso replicado 1/10 e cronometro iniciado; deslocamento desde largada {math.hypot(nxt['x'] - origin['x'], nxt['z'] - origin['z']):.2f} studs.",
            )
            return
        if nxt["progress"] != 0 or nxt["started"] != 0:
            raise b.BridgeError("Progresso inesperado; sem novo movimento.")
        d = nxt
    raise b.BridgeError("Primeira pipa nao confirmada em 3 pulsos; sem novo movimento.")

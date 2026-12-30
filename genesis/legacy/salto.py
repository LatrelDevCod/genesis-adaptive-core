"""Fourth checkpoint: observe actual collision floor and cross one verified gap by input.
Fixed local QA only, no game edits or synthetic scoring.
"""

import json
import math
import time

from genesis.legacy import bridge as b
from genesis.legacy import escada
from genesis.legacy import gameplay as g
from genesis.legacy import percurso as p

# Fixed lane from audited 0.31.0 route, from checkpoint 3 to 4.
# Sample the actual collidable surface in three tracks around the player.
PROBE = r"""
local p=game:GetService("Players").LocalPlayer
local m=p and p.Character
local h=m and m:FindFirstChildOfClass("Humanoid")
local root=m and m:FindFirstChild("HumanoidRootPart")
if not h or not root then return "GENESIS_GAP:missing" end
local ray=RaycastParams.new()
ray.FilterType=Enum.RaycastFilterType.Exclude
ray.FilterDescendantsInstances={m}
ray.RespectCanCollide=true
local z=root.Position.Z
local rows={}
for i=0,50 do
 local x=-75-i*.5
 local good=true
 for _,offset in {-0.65,0,0.65} do
  local hit=workspace:Raycast(Vector3.new(x,30,z+offset),Vector3.new(0,-7,0),ray)
  if not hit or math.abs(hit.Position.Y-24)>0.85 then good=false end
 end
 rows[i+1]=good
end
return "GENESIS_GAP:"..game:GetService("HttpService"):JSONEncode({
 x=root.Position.X,z=z,grounded=h.FloorMaterial~=Enum.Material.Air,
 gravity=workspace.Gravity,velocity=h.UseJumpPower and h.JumpPower or math.sqrt(2*workspace.Gravity*h.JumpHeight),
 floor=rows})
"""


def decode(result):
    if not isinstance(result, dict) or result.get("isError"):
        return None
    found = []
    for item in result.get("content", []):
        if not isinstance(item, dict) or item.get("type") != "text":
            continue
        t = item.get("text", "")
        if not isinstance(t, str) or not t.startswith("GENESIS_GAP:"):
            continue
        try:
            d = json.loads(t[len("GENESIS_GAP:") :])
        except ValueError:
            return None
        if not isinstance(d, dict) or set(d) != {
            "x",
            "z",
            "grounded",
            "gravity",
            "velocity",
            "floor",
        }:
            return None
        if any(
            type(d[k]) not in (int, float) or not math.isfinite(d[k])
            for k in ("x", "z", "gravity", "velocity")
        ):
            return None
        if (
            type(d["grounded"]) is not bool
            or not isinstance(d["floor"], list)
            or len(d["floor"]) != 51
            or any(type(v) is not bool for v in d["floor"])
        ):
            return None
        found.append(d)
    return found[0] if found and all(d == found[0] for d in found) else None


def gap(d):
    rows = d["floor"]
    off = [i for i, v in enumerate(rows) if not v]
    if not off or off != list(range(off[0], off[-1] + 1)) or off[0] < 5 or off[-1] > 45:
        raise b.BridgeError("Piso nao confirma um unico vao com apoios; sem salto.")
    width = (len(off) + 1) * 0.5  # conservative upper bound
    if not 2.5 <= width <= 5:
        raise b.BridgeError("Largura do vao divergente; sem salto.")
    return -75 - (off[0] - 1) * 0.5, -75 - (off[-1] + 1) * 0.5


def lane(d):
    return (
        p.safe(d)
        and d["started"] > 0
        and d["progress"] in (3, 4)
        and -104 <= d["x"] <= -70
        and abs(d["z"] + 150) <= 3.2
        and 24.6 <= d["y"] <= 32
        and abs(d["dx"]) <= 0.08
        and d["dz"] < -0.85
    )


def observe(c, r, sid, d):
    g.check_client(c, r, sid)
    result = c.call(
        "execute_luau",
        b.rb_args(c, "execute_luau", sid, datamodel_type="Client", code=PROBE, timeout=15),
        25,
    )
    r.save("salto_piso", result)
    scan = decode(result)
    if (
        scan is None
        or not scan["grounded"]
        or abs(scan["x"] - d["x"]) > 0.6
        or abs(scan["z"] - d["z"]) > 0.6
    ):
        raise b.BridgeError("Piso ou posicao atual nao confirmados; sem input.")
    return scan


def input_key(c, r, sid, ms, jump=False):
    if type(ms) is not int or not 100 <= ms <= 750 or (jump and ms < 400):
        raise b.BridgeError("Duracao invalida.")
    g.check_client(c, r, sid)
    actions = [{"action": "keyDown", "key_code": "A"}]
    if jump:
        actions += [
            {"action": "keyDown", "key_code": "Space"},
            {"action": "wait", "wait_time_ms": 90},
            {"action": "keyUp", "key_code": "Space"},
        ]
    actions += [
        {"action": "wait", "wait_time_ms": ms - (90 if jump else 0)},
        {"action": "keyUp", "key_code": "A"},
    ]
    result = c.call(
        "user_keyboard_input",
        b.rb_args(c, "user_keyboard_input", sid, datamodel_type="Client", actions=actions),
        25,
    )
    r.save("salto_teclado", result)
    if result.get("isError"):
        raise b.BridgeError("Input falhou; nao repetir.")
    r.event("QA input lateral", "INFO", f"A por {ms}ms; salto={jump}; efeito a verificar.")


def step(c, r, sid, d, ms, jump=False):
    input_key(c, r, sid, ms, jump)
    time.sleep(0.85 if jump else 0.45)
    nxt = p.probe(c, r, sid)
    if (
        not lane(nxt)
        or nxt["started"] != d["started"]
        or nxt["progress"] < d["progress"]
        or not 0.5 <= d["x"] - nxt["x"] <= 20
        or abs(nxt["z"] - d["z"]) > 1.5
    ):
        raise b.BridgeError("Movimento lateral, altura ou cronometro divergente; sem novo input.")
    return nxt


def cross(c, r, sid, d):
    if not lane(d) or d["progress"] != 3 or math.hypot(d["x"] + 75, d["z"] + 150) > 5.3:
        raise b.BridgeError("Terceira pipa e camera nao confirmadas; sem input lateral.")
    deadline = time.monotonic() + 55
    jumped = False
    for _ in range(10):
        if time.monotonic() > deadline:
            raise b.BridgeError("Limite do trecho atingido.")
        scan = observe(c, r, sid, d)
        near, far = gap(scan)
        r.event(
            "QA geometria",
            "INFO",
            f"Apoio antes {near:.2f}; apoio depois {far:.2f}; x={d['x']:.2f}.",
        )
        if d["progress"] == 4:
            if not jumped or d["x"] > far or math.hypot(d["x"] + 100, d["z"] + 150) > 5.3:
                raise b.BridgeError("Quarta pipa sem travessia comprovada.")
            r.event(
                "QA pipa 4",
                "OK",
                "4/10 confirmado, travessia por A+Space, piso e cronometro preservados.",
            )
            return d
        if d["x"] >= near + 1.0 and not jumped:
            remaining = d["x"] - near
            if remaining > 2.7:
                ms = int(max(100, min(400, (remaining - 2.1) / d["speed"] * 1000)))
                d = step(c, r, sid, d, ms)
                continue
            # Estimate a level jump envelope. Fail rather than jump a gap beyond it.
            if not 100 <= scan["gravity"] <= 300 or not 25 <= scan["velocity"] <= 80:
                raise b.BridgeError("Fisica de salto fora do esperado.")
            reach = 2 * scan["velocity"] / scan["gravity"] * d["speed"]
            need = d["x"] - far + 0.5
            if not need + 0.3 <= reach <= 14:
                raise b.BridgeError("Alcance de salto insuficiente ou incerto.")
            ms = int(max(400, min(750, (need + 1.0) / d["speed"] * 1000)))
            d = step(c, r, sid, d, ms, True)
            jumped = True
            if d["x"] > far + 0.3:
                raise b.BridgeError("Aterrissagem apos o vao nao confirmada.")
            continue
        if jumped and d["x"] <= far + 0.3:
            # The remaining sampled lane is solid; continue toward checkpoint 4.
            ms = int(max(100, min(500, (d["x"] + 100 - 2) / d["speed"] * 1000)))
            if d["x"] <= -100:
                raise b.BridgeError("Ponto ultrapassado sem progresso.")
            d = step(c, r, sid, d, ms)
            continue
        raise b.BridgeError("Borda ou estado incerto; sem novo input.")
    raise b.BridgeError("Limite de 10 movimentos laterais atingido.")


def run(c, r, sid):
    escada.run(c, r, sid)
    d = p.probe(c, r, sid)
    cross(c, r, sid, d)
    g.evidence(c, r, sid)

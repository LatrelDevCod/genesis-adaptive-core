"""Fixed audited route through checkpoint 9; local QA, keyboard only.
No scoring, remote calls, teleporting, or source changes.
"""

import math
import time

from genesis.legacy import bridge as b
from genesis.legacy import gameplay as g
from genesis.legacy import percurso as p
from genesis.legacy import salto

# RotaPipas.lua, collected from the real 0.31.0 game.
POINTS = (
    (-75, 0.44, -74),
    (-75, 9, -116),
    (-75, 24, -150),
    (-100, 24, -150),
    (-100, 32, -186),
    (-75, 32, -186),
    (-75, 39, -226),
    (-75, 46, -264),
    (-47, 46, -264),
    (-47, 46, -288),
)


def dist(d, t):
    return math.hypot(d["x"] - t[0], d["z"] - t[2])


def require(ok, msg):
    if not ok:
        raise b.BridgeError(msg)


def basic(d, started):
    return (
        p.safe(d)
        and d["started"] == started
        and started > 0
        and abs(d["dx"]) <= 0.08
        and d["dz"] < -0.85
    )


def keyboard(c, r, sid, key, ms, jump=False):
    require(
        key in ("W", "A", "D", "S")
        and type(ms) is int
        and 50 <= ms <= 750
        and (ms >= 100 or (key == "D" and not jump))
        and (not jump or key == "D" and ms >= 400),
        "Input fora dos limites.",
    )
    g.check_client(c, r, sid)
    actions = [{"action": "keyDown", "key_code": key}]
    if jump:
        actions += [
            {"action": "keyDown", "key_code": "Space"},
            {"action": "wait", "wait_time_ms": 90},
            {"action": "keyUp", "key_code": "Space"},
        ]
    actions += [
        {"action": "wait", "wait_time_ms": ms - (90 if jump else 0)},
        {"action": "keyUp", "key_code": key},
    ]
    result = c.call(
        "user_keyboard_input",
        b.rb_args(c, "user_keyboard_input", sid, datamodel_type="Client", actions=actions),
        25,
    )
    r.save("avancado_teclado", result)
    require(isinstance(result, dict) and not result.get("isError"), "Teclado falhou; nao repetir.")
    r.event("QA input avancado", "INFO", f"{key} por {ms}ms; salto={jump}; efeito a verificar.")


def move(c, r, sid, d, key, ms, jump=False):
    keyboard(c, r, sid, key, ms, jump)
    time.sleep(0.85 if jump else 0.45)
    n = p.probe(c, r, sid)
    axis, other, sign = {
        "W": ("z", "x", -1),
        "S": ("z", "x", 1),
        "D": ("x", "z", 1),
        "A": ("x", "z", -1),
    }[key]
    along = (n[axis] - d[axis]) * sign
    require(
        basic(n, d["started"])
        and 0.35 <= along <= 20
        and abs(n[other] - d[other]) <= 1.5
        and n["progress"] in (d["progress"], d["progress"] + 1),
        "Movimento ou estado divergente; sem novo input.",
    )
    return n


def floor_scan(c, r, sid, d, origin, axis, span, level):
    # The only Lua interpolated values are numeric fixed route coordinates.
    # Samples along one axis with three tracks around current cross-axis position.
    require(axis in ("x", "z") and type(span) is int and 1 <= span <= 30, "Geometria invalida.")
    coord = "origin+i*.5" if axis == "x" else "root.Position.X+offset"
    zcoord = "root.Position.Z+offset" if axis == "x" else "origin+i*.5"
    code = f"""
local p=game:GetService("Players").LocalPlayer
local m=p and p.Character
local h=m and m:FindFirstChildOfClass("Humanoid")
local root=m and m:FindFirstChild("HumanoidRootPart")
if not h or not root then return "GENESIS_GAP:missing" end
local ray=RaycastParams.new()
ray.FilterType=Enum.RaycastFilterType.Exclude
ray.FilterDescendantsInstances={{m}}
ray.RespectCanCollide=true
local origin={float(origin)}
local rows={{}}
for i=0,{span * 2} do
 local good=true
 for _,offset in {{-.65,0,.65}} do
  local hit=workspace:Raycast(Vector3.new({coord},{float(level) + 6},{zcoord}),Vector3.new(0,-7,0),ray)
  if not hit or math.abs(hit.Position.Y-({float(level)}))>.85 then good=false end
 end
 rows[i+1]=good
end
return "GENESIS_GAP:"..game:GetService("HttpService"):JSONEncode({{x=root.Position.X,z=root.Position.Z,grounded=h.FloorMaterial~=Enum.Material.Air,gravity=workspace.Gravity,velocity=h.UseJumpPower and h.JumpPower or math.sqrt(2*workspace.Gravity*h.JumpHeight),floor=rows}})
"""
    g.check_client(c, r, sid)
    result = c.call(
        "execute_luau",
        b.rb_args(c, "execute_luau", sid, datamodel_type="Client", code=code, timeout=15),
        25,
    )
    r.save("avancado_piso", result)
    import json

    require(isinstance(result, dict) and not result.get("isError"), "Sonda de piso falhou.")
    found = []
    for item in result.get("content", []):
        if not isinstance(item, dict) or item.get("type") != "text":
            continue
        t = item.get("text", "")
        if not isinstance(t, str) or not t.startswith("GENESIS_GAP:"):
            continue
        try:
            data = json.loads(t[len("GENESIS_GAP:") :])
        except ValueError:
            raise b.BridgeError("Formato de piso invalido.")
        require(
            isinstance(data, dict)
            and set(data) == {"x", "z", "grounded", "gravity", "velocity", "floor"},
            "Campos de piso invalidos.",
        )
        rows = data["floor"]
        require(
            isinstance(rows, list)
            and len(rows) == span * 2 + 1
            and all(type(v) is bool for v in rows),
            "Amostras de piso invalidas.",
        )
        require(
            type(data["grounded"]) is bool
            and all(
                type(data[k]) in (int, float) and math.isfinite(data[k])
                for k in ("x", "z", "gravity", "velocity")
            ),
            "Dados de piso invalidos.",
        )
        found.append(data)
    require(found and all(v == found[0] for v in found), "Piso ambiguo.")
    s = found[0]
    require(
        s["grounded"] and abs(s["x"] - d["x"]) <= 0.6 and abs(s["z"] - d["z"]) <= 0.6,
        "Piso ou posicao nao confirmados.",
    )
    return s


def center(c, r, sid, d, point, index, axis):
    # Center on the current checkpoint before turning toward a narrow ramp/gap.
    coord = point[0] if axis == "x" else point[2]
    keypos, keyneg = ("D", "A") if axis == "x" else ("S", "W")
    start = d["started"]
    for _ in range(4):
        require(
            basic(d, start)
            and d["progress"] == index
            and dist(d, point) <= 6
            and point[1] + 0.6 <= d["y"] <= point[1] + 8,
            "Ponto de alinhamento nao confirmado.",
        )
        err = coord - d[axis]
        if abs(err) <= 0.85:
            return d
        # Scan entire correction segment before sending an input (including endpoints).
        lo = math.floor(min(coord, d[axis]) - 0.5)
        span = math.ceil(max(coord, d[axis]) + 0.5 - lo)
        s = floor_scan(c, r, sid, d, lo, axis, span, point[1])
        require(all(s["floor"]), "Alinhamento sem apoio continuo; sem input.")
        ms = int(max(100, min(250, abs(err) / d["speed"] * 1000)))
        n = move(c, r, sid, d, keypos if err > 0 else keyneg, ms)
        require(
            abs(coord - n[axis]) < abs(err) and n["progress"] == index and abs(n["y"] - d["y"]) < 2,
            "Alinhamento nao confirmado.",
        )
        d = n
    require(abs(coord - d[axis]) <= 0.85, "Limite de alinhamento.")
    return d


def ramp(c, r, sid, d, index):
    a, t = POINTS[index - 1], POINTS[index]
    start = d["started"]
    deadline = time.monotonic() + 45
    require(
        index in (4, 6, 7) and d["progress"] == index and dist(d, a) <= 6,
        "Inicio de rampa nao confirmado.",
    )
    d = center(c, r, sid, d, a, index, "x")

    def lane(v):
        return (
            basic(v, start)
            and abs(v["x"] - t[0]) <= 2.4
            and t[2] - 5 <= v["z"] <= a[2] + 6
            and a[1] + 0.4 <= v["y"] <= t[1] + 8
        )

    for _ in range(12):
        require(
            time.monotonic() < deadline and lane(d) and d["progress"] == index and d["z"] > t[2],
            "Rampa fora dos limites.",
        )
        ms = int(max(100, min(600, (d["z"] - t[2] - 2) / d["speed"] * 1000)))
        n = move(c, r, sid, d, "W", ms)
        require(lane(n) and dist(n, t) < dist(d, t) - 0.3, "Desvio ou queda na rampa.")
        if n["progress"] == index + 1:
            require(
                dist(n, t) <= 5.3 and t[1] + 0.6 <= n["y"] <= t[1] + 8,
                "Progresso sem posicao esperada.",
            )
            r.event(
                "QA pipa " + str(index + 1),
                "OK",
                f"{index + 1}/10 confirmado na rampa; cronometro preservado.",
            )
            return n
        require(n["progress"] == index, "Progresso inesperado.")
        d = n
    raise b.BridgeError("Limite de rampa atingido.")


def geometry(s, origin):
    off = [i for i, v in enumerate(s["floor"]) if not v]
    require(
        off
        and off == list(range(off[0], off[-1] + 1))
        and off[0] >= 4
        and off[-1] < len(s["floor"]) - 4,
        "Piso nao confirma vao unico.",
    )
    near, far = origin + (off[0] - 1) * 0.5, origin + (off[-1] + 1) * 0.5
    require(2.5 <= far - near <= 5.5, "Largura de vao divergente.")
    return near, far


def lateral(c, r, sid, d, index):
    a, t = POINTS[index - 1], POINTS[index]
    start = d["started"]
    deadline = time.monotonic() + 55
    require(
        index in (5, 8) and d["progress"] == index and dist(d, a) <= 6,
        "Inicio lateral nao confirmado.",
    )
    d = center(c, r, sid, d, a, index, "z")
    jumped = False
    precision = 0

    def lane(v):
        return (
            basic(v, start)
            and abs(v["z"] - t[2]) <= 2
            and a[0] - 5 <= v["x"] <= t[0] + 5
            and a[1] + 0.6 <= v["y"] <= a[1] + 8
        )

    for _ in range(12):
        require(time.monotonic() < deadline and lane(d), "Trecho lateral fora dos limites.")
        scan = floor_scan(c, r, sid, d, a[0], "x", t[0] - a[0], a[1])
        near, far = geometry(scan, a[0])
        r.event("QA vao avancado", "INFO", f"Apoios {near:.2f} e {far:.2f}, x={d['x']:.2f}.")
        if d["progress"] == index + 1:
            require(
                jumped and d["x"] >= far - 0.3 and dist(d, t) <= 5.3,
                "Progresso sem travessia comprovada.",
            )
            r.event(
                "QA pipa " + str(index + 1),
                "OK",
                f"{index + 1}/10 confirmado por D+Space; piso e cronometro preservados.",
            )
            return d
        require(d["progress"] == index, "Progresso inesperado.")
        if not jumped:
            remaining = near - d["x"]
            require(remaining >= 1, "Borda incerta.")
            if remaining > 2.7:
                d = move(
                    c,
                    r,
                    sid,
                    d,
                    "D",
                    int(max(100, min(400, (remaining - 2.1) / d["speed"] * 1000))),
                )
                continue
            require(
                100 <= scan["gravity"] <= 300 and 25 <= scan["velocity"] <= 80,
                "Fisica de salto divergente.",
            )
            reach = 2 * scan["velocity"] / scan["gravity"] * d["speed"]
            need = far - d["x"] + 0.5
            # The real 0.0.12 run stopped 2.05 studs before the final gap.
            # Only on that audited gap, allow a short supported approach. Keep the
            # original ballistic estimate and margin; never relax them to jump.
            if need + 0.3 > reach and index == 8 and precision < 2:
                target = 1.2
                require(
                    reach <= 14 and far - near + target + 0.8 <= reach and remaining >= 1.55,
                    "Alcance insuficiente ou incerto.",
                )
                ms = int(min(95, (remaining - target) / d["speed"] * 1000))
                require(
                    50 <= ms <= 95 and remaining - d["speed"] * ms / 1000 >= 1.15,
                    "Aproximacao de precisao sem margem.",
                )
                n = move(c, r, sid, d, "D", ms)
                require(
                    n["progress"] == index
                    and lane(n)
                    and near - n["x"] >= 1
                    and near - n["x"] < remaining
                    and abs(n["y"] - d["y"]) < 0.8,
                    "Aproximacao de borda nao confirmada.",
                )
                precision += 1
                d = n
                continue
            require(need + 0.3 <= reach <= 14, "Alcance insuficiente ou incerto.")
            d = move(
                c, r, sid, d, "D", int(max(400, min(750, (need + 1) / d["speed"] * 1000))), True
            )
            jumped = True
            require(d["x"] >= far - 0.3, "Aterrissagem nao confirmada.")
            continue
        require(d["x"] >= far - 0.3 and d["x"] < t[0], "Posicao apos salto divergente.")
        d = move(
            c, r, sid, d, "D", int(max(100, min(500, (t[0] - d["x"] - 2) / d["speed"] * 1000)))
        )
    raise b.BridgeError("Limite lateral atingido.")


def run(c, r, sid):
    salto.run(c, r, sid)
    d = p.probe(c, r, sid)
    for index in (4, 5, 6, 7, 8):
        d = (lateral if index in (5, 8) else ramp)(c, r, sid, d, index)
        g.evidence(c, r, sid)
    r.event("QA avancado", "OK", "9/10 confirmado; etapa de navegacao.")
    return d

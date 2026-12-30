"""Fixed route finish: keyboard only, read-only replicated profile and result GUI.
A completed lap clears PipasNaVolta to zero; never infer a win from zero alone.
"""

import json
import math
import time

from genesis.legacy import avancado as a
from genesis.legacy import bridge as b
from genesis.legacy import gameplay as g
from genesis.legacy import percurso as p

PROFILE = r"""
local p=game:GetService("Players").LocalPlayer
local pg=p and p:FindFirstChild("PlayerGui")
local hud=pg and pg:FindFirstChild("FestivalHUD")
local result=hud and hud:FindFirstChild("Resultado")
if not p then return "GENESIS_FINISH:missing" end
local texts={}
if result then
 for _,o in result:GetChildren() do
  if o:IsA("TextLabel") then table.insert(texts,o.Text) end
 end
end
return "GENESIS_FINISH:"..game:GetService("HttpService"):JSONEncode({
 kites=p:GetAttribute("MorroProfile_kites"),cash=p:GetAttribute("MorroProfile_cash"),
 best=p:GetAttribute("MorroProfile_bestRun"),pendant=p:GetAttribute("MorroProfile_pendant"),
 visible=hud~=nil and hud.Enabled and result~=nil and result.Visible,
 texts=texts, racing=p:GetAttribute("Corrida")==true})
"""


def decode(res):
    if not isinstance(res, dict) or res.get("isError"):
        return None
    found = []
    for item in res.get("content", []):
        if not isinstance(item, dict) or item.get("type") != "text":
            continue
        t = item.get("text", "")
        if not isinstance(t, str) or not t.startswith("GENESIS_FINISH:"):
            continue
        try:
            d = json.loads(t.split(":", 1)[1])
        except ValueError:
            return None
        if not isinstance(d, dict) or set(d) != {
            "kites",
            "cash",
            "best",
            "pendant",
            "visible",
            "texts",
            "racing",
        }:
            return None
        if (
            not all(type(d[k]) is int and 0 <= d[k] <= 1000000 for k in ("kites", "cash", "best"))
            or type(d["pendant"]) is not int
            or not 0 <= d["pendant"] <= 3
        ):
            return None
        if type(d["visible"]) is not bool or type(d["racing"]) is not bool:
            return None
        if (
            not isinstance(d["texts"], list)
            or len(d["texts"]) > 20
            or not all(isinstance(t, str) and len(t) <= 300 for t in d["texts"])
        ):
            return None
        found.append(d)
    return found[0] if found and all(d == found[0] for d in found) else None


def profile(c, r, sid):
    g.check_client(c, r, sid)
    res = c.call(
        "execute_luau",
        b.rb_args(c, "execute_luau", sid, datamodel_type="Client", code=PROFILE, timeout=15),
        25,
    )
    r.save("chegada_perfil", res)
    d = decode(res)
    a.require(d is not None, "Perfil/resultado nao reconhecido; sem novo input.")
    r.event("Perfil Festival", "INFO", json.dumps(d, sort_keys=True))
    return d


def reward(before, after):
    prize = 350 if before["kites"] == 0 else 100
    return (
        not after["racing"]
        and after["visible"]
        and after["kites"] == before["kites"] + 1
        and after["cash"] == before["cash"] + prize
        and 11000 <= after["best"] <= 180000
        and (before["best"] == 0 or after["best"] <= before["best"])
        and any(t in ("NOVO RECORDE!", "CHEGOU AO TOPO!") for t in after["texts"])
        and any(t.startswith("+ $" + str(prize) + "   ") for t in after["texts"])
    )


def finish(c, r, sid, d, before):
    start = d["started"]
    t = a.POINTS[9]
    previous = a.POINTS[8]
    a.require(
        a.basic(d, start) and d["progress"] == 9 and a.dist(d, previous) <= 5.3,
        "Pipa 9 nao confirmada.",
    )
    d = a.center(c, r, sid, d, previous, 9, "x")

    def lane(v):
        return (
            v["alive"]
            and not v["seated"]
            and not v["focused"]
            and v["customized"]
            and v["camera"] == "Custom"
            and abs(v["dx"]) <= 0.08
            and v["dz"] < -0.85
            and abs(v["x"] - t[0]) <= 2
            and t[2] - 3 <= v["z"] <= previous[2] + 5
            and t[1] + 0.6 <= v["y"] <= t[1] + 8
        )

    deadline = time.monotonic() + 35
    for _ in range(7):
        a.require(
            time.monotonic() < deadline
            and lane(d)
            and a.basic(d, start)
            and d["progress"] == 9
            and d["z"] > t[2],
            "Trecho final fora dos limites.",
        )
        # Verify support all along the remaining straight segment.
        origin = math.floor(t[2] - 0.5)
        span = math.ceil(d["z"] + 0.5 - origin)
        s = a.floor_scan(c, r, sid, d, origin, "z", span, t[1])
        a.require(all(s["floor"]), "Chegada sem apoio continuo.")
        ms = int(max(100, min(500, (d["z"] - t[2] - 2) / d["speed"] * 1000)))
        a.keyboard(c, r, sid, "W", ms)
        time.sleep(0.55)
        n = p.probe(c, r, sid)
        a.require(
            lane(n)
            and 0.35 <= d["z"] - n["z"] <= 15
            and abs(n["x"] - d["x"]) <= 1.5
            and a.dist(n, t) < a.dist(d, t),
            "Movimento final divergente.",
        )
        if not n["racing"]:
            a.require(
                n["progress"] == 0 and n["started"] == 0 and a.dist(n, t) <= 5.3,
                "Fim sem posicao/reset esperados.",
            )
            for delay in (0, 0.5, 1, 2):
                if delay:
                    time.sleep(delay)
                after = profile(c, r, sid)
                if reward(before, after):
                    r.event(
                        "QA chegada",
                        "OK",
                        f"10/10 confirmado por posicao, tela de resultado e perfil: voltas {before['kites']}->{after['kites']}; carteira {before['cash']}->{after['cash']}.",
                    )
                    return after
            raise b.BridgeError(
                "Corrida terminou, mas premio ou tela nao confirmados; sem novos cliques."
            )
        a.require(a.basic(n, start) and n["progress"] == 9, "Estado final inesperado.")
        d = n
    raise b.BridgeError("Limite de chegada atingido.")


def run(c, r, sid):
    before = profile(c, r, sid)
    prize = 350 if before["kites"] == 0 else 100
    a.require(
        before["racing"]
        and not before["visible"]
        and before["kites"] < 1000000
        and before["cash"] + prize <= 1000000,
        "Perfil inicial nao permite verificar recompensa.",
    )
    d = a.run(c, r, sid)
    return finish(c, r, sid, d, before)

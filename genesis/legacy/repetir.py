"""Two authorized local laps with a single verified Repetir click.
Read-only probes, no remote calls, no profile/score/position writes.
"""

import time

from genesis.legacy import avancado as a
from genesis.legacy import bridge as b
from genesis.legacy import chegada as f
from genesis.legacy import gameplay as g
from genesis.legacy import percurso as p

BUTTON = r"""
local p=game:GetService("Players").LocalPlayer
local pg=p and p:FindFirstChild("PlayerGui")
local hud=pg and pg:FindFirstChild("FestivalHUD")
local result=hud and hud:FindFirstChild("Resultado")
local btn=result and result:FindFirstChild("DeNovo")
local ok=btn~=nil and btn:IsA("TextButton") and btn.Text=="Repetir" and btn.Active and btn.Visible and result.Visible and hud.Enabled and btn.AbsoluteSize.X>0 and btn.AbsoluteSize.Y>0 and p:GetAttribute("MorroProfileReady")==true and p:GetAttribute("MorroCustomized")==true and p:GetAttribute("Corrida")~=true and (p:GetAttribute("MorroJob") or "")==""
return "GENESIS_REPEAT:"..tostring(ok==true)
"""


def button_ready(res):
    if not isinstance(res, dict) or res.get("isError"):
        return False
    values = [
        x.get("text")
        for x in res.get("content", [])
        if isinstance(x, dict) and x.get("type") == "text"
    ]
    return values == ["GENESIS_REPEAT:true"]


def same_reward(before, after):
    return all(before[k] == after[k] for k in ("cash", "kites", "best", "pendant"))


def restart(c, r, sid, first):
    d = p.probe(c, r, sid)
    a.require(
        d["alive"]
        and not d["seated"]
        and not d["focused"]
        and d["customized"]
        and not d["racing"]
        and d["progress"] == 0
        and d["started"] == 0
        and a.dist(d, a.POINTS[-1]) <= 5.3,
        "Chegada atual nao confirmada para Repetir.",
    )
    now = f.profile(c, r, sid)
    a.require(
        now["visible"] and not now["racing"] and same_reward(first, now),
        "Resultado ou perfil mudou; sem clique.",
    )
    g.check_client(c, r, sid)
    res = c.call(
        "execute_luau",
        b.rb_args(c, "execute_luau", sid, datamodel_type="Client", code=BUTTON, timeout=15),
        25,
    )
    r.save("repetir_botao", res)
    a.require(button_ready(res), "Botao Repetir nao confirmado; sem clique.")
    g.click(c, r, sid, g.REPEAT)
    for delay in (0.5, 1, 2, 3):
        time.sleep(delay)
        d = p.probe(c, r, sid)
        now = f.profile(c, r, sid)
        a.require(same_reward(first, now), "Premio ou recorde mudou ao repetir; sem novo input.")
        if (
            p.safe(d)
            and d["progress"] == 0
            and d["started"] == 0
            and 5 < p.distance(d) <= 25
            and abs(d["y"] - 0.44) <= 8
            and now["racing"]
            and not now["visible"]
        ):
            r.event(
                "QA Repetir",
                "OK",
                "Um clique reiniciou na largada, 0/10, cronometro zerado, sem novo premio.",
            )
            return
    raise b.BridgeError("Reinicio nao confirmado; nao repetir clique.")


def run(c, r, sid):
    first = f.run(c, r, sid)
    g.evidence(c, r, sid)
    restart(c, r, sid, first)
    g.evidence(c, r, sid)
    second = f.run(c, r, sid)
    a.require(
        second["kites"] == first["kites"] + 1
        and second["cash"] == first["cash"] + 100
        and second["best"] <= first["best"],
        "Segunda volta ou premio de $100 nao confirmado.",
    )
    r.event(
        "QA duas voltas",
        "OK",
        f"Voltas {first['kites']}->{second['kites']}; carteira {first['cash']}->{second['cash']}; recorde {first['best']}->{second['best']} ms.",
    )

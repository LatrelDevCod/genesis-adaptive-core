"""Fixed, bounded interactive smoke test; no arbitrary mission Lua or mouse input."""

import json
import time

from genesis.legacy import bridge as b

START = "LocalPlayer.PlayerGui.MorroOnboarding.BoasVindas.Correr"
EXIT = "LocalPlayer.PlayerGui.FestivalHUD.Percurso.Sair"
REPEAT = "LocalPlayer.PlayerGui.FestivalHUD.Resultado.DeNovo"
# Fixed read-only client probe. JSONEncode serializes locally; it is not HTTP.
PROBE = r"""
local p=game:GetService("Players").LocalPlayer
local function child(o,n) return o and o:FindFirstChild(n) end
local pg=child(p,"PlayerGui")
local menu=child(pg,"MorroOnboarding")
local cover=child(menu,"BoasVindas")
local hud=child(pg,"FestivalHUD")
local bar=child(hud,"Percurso")
local function shown(o)
 if not o or not o:IsA("GuiButton") or not o.Active then return false end
 local q=o
 while q and q~=pg do
  if q:IsA("GuiObject") and not q.Visible then return false end
  if q:IsA("LayerCollector") and not q.Enabled then return false end
  q=q.Parent
 end
 return q==pg and o.AbsoluteSize.X>0 and o.AbsoluteSize.Y>0
end
local camera=workspace.CurrentCamera
local start=child(cover,"Correr")
local leave=child(bar,"Sair")
local result={ready=p~=nil and p:GetAttribute("MorroProfileReady")==true,
 customized=p~=nil and p:GetAttribute("MorroCustomized")==true,
 racing=p~=nil and p:GetAttribute("Corrida")==true,
 menu=menu~=nil and menu:IsA("ScreenGui") and menu.Enabled,
 hud=hud~=nil and hud:IsA("ScreenGui") and hud.Enabled,
 character=child(p and p.Character,"HumanoidRootPart")~=nil,
 start=shown(start) and start:IsA("TextButton") and string.find(start.Text,"CORRER NAS LAJES",1,true)~=nil,
 leave=shown(leave) and leave:IsA("TextButton") and leave.Text=="Sair da corrida",
 camera=camera and camera.CameraType.Name or "unknown"}
return "GENESIS_QA:"..game:GetService("HttpService"):JSONEncode(result)
"""
FLAGS = {"ready", "customized", "racing", "menu", "hud", "character", "start", "leave"}


def decode_probe(result):
    """Accept only a complete, typed probe payload; otherwise no input is sent."""
    if not isinstance(result, dict) or result.get("isError"):
        return None
    values = []

    def visit(v, depth=0):
        if depth > 5:
            return
        if isinstance(v, dict):
            if (
                set(v) == FLAGS | {"camera"}
                and all(type(v[k]) is bool for k in FLAGS)
                and isinstance(v["camera"], str)
            ):
                values.append(v)
                return
            for k in (
                "content",
                "structuredContent",
                "text",
                "result",
                "value",
                "output",
                "returnValue",
                "returnValues",
            ):
                if k in v:
                    visit(v[k], depth + 1)
        elif isinstance(v, list):
            for x in v[:12]:
                visit(x, depth + 1)
        elif isinstance(v, str) and len(v) < 16000:
            try:
                decoded = json.loads(v)
            except ValueError:
                decoded = None
            if decoded is not None:
                visit(decoded, depth + 1)
            for line in v.splitlines():
                if "GENESIS_QA:" not in line:
                    continue
                raw = line.split("GENESIS_QA:", 1)[1].strip()
                try:
                    obj = json.loads(raw)
                except ValueError:
                    continue
                visit(obj, depth + 1)

    visit(result)
    return values[0] if values and all(x == values[0] for x in values) else None


def check_client(c, r, sid):
    if not b.local_still_selected(c, r, sid):
        raise b.BridgeError("Alvo local nao confirmado.")
    state = b.tool_call(c, r, "roblox", "get_studio_state", b.rb_args(c, "get_studio_state", sid))
    mode, models = b.studio_state(state)
    if mode != "play" or "Client" not in models:
        raise b.BridgeError("Client Play nao confirmado.")
    return state


def probe(c, r, sid):
    check_client(c, r, sid)
    args = b.rb_args(c, "execute_luau", sid, datamodel_type="Client", code=PROBE, timeout=15)
    result = c.call("execute_luau", args, 25)
    r.save("qa_probe", result)
    data = decode_probe(result)
    if data is None:
        raise b.BridgeError("Formato da leitura Client nao reconhecido; nenhum clique adicional.")
    r.event("Estado jogador", "INFO", json.dumps(data, ensure_ascii=True, sort_keys=True))
    return data


def poll(c, r, sid, predicate):
    data = None
    for delay in (0, 2, 3, 5):
        if delay:
            time.sleep(delay)
        data = probe(c, r, sid)
        if predicate(data):
            return data
    return None


def click(c, r, sid, path):
    if path not in (START, EXIT, REPEAT):
        raise b.BridgeError("Botao fora da lista fixa.")
    check_client(c, r, sid)
    args = b.rb_args(
        c,
        "user_mouse_input",
        sid,
        datamodel_type="Client",
        actions=[
            {"action": "moveTo", "instance_path": path},
            {"action": "mouseButtonClick", "mouse_button": "left", "instance_path": path},
        ],
    )
    result = c.call("user_mouse_input", args, 25)
    r.save("qa_click", result)
    if result.get("isError"):
        raise b.BridgeError("Clique retornou erro. Nao sera repetido.")
    r.event("Clique", "INFO", path + "; resposta recebida, efeito ainda nao confirmado.")


def evidence(c, r, sid):
    st = check_client(c, r, sid)
    b.capture_roblox(c, r, sid, st)
    b.tool_call(c, r, "roblox", "get_console_output", b.rb_args(c, "get_console_output", sid))


def run(c, r, sid, route=False):
    """Only invoked after the enclosing bridge started an authorized local Play."""
    try:
        ready = poll(
            c,
            r,
            sid,
            lambda d: (
                d["ready"] and d["character"] and d["menu"] and d["start"] and not d["racing"]
            ),
        )
        if not ready:
            raise b.BridgeError("Menu/perfil nao prontos para o teste; nenhum clique.")
        r.event("QA menu", "OK", "Perfil, personagem e botao Correr confirmados.")
        click(c, r, sid, START)
        racing = poll(
            c,
            r,
            sid,
            lambda d: (
                d["customized"]
                and d["racing"]
                and not d["menu"]
                and d["hud"]
                and d["leave"]
                and d["camera"] == "Custom"
            ),
        )
        if not racing:
            evidence(c, r, sid)
            raise b.BridgeError("Entrada na corrida nao confirmada; nao repetir clique.")
        r.event(
            "QA entrar corrida",
            "OK",
            "Personalizacao confirmada, menu oculto, HUD ativo, Corrida=true, camera Custom.",
        )
        evidence(c, r, sid)
        if route:
            if route == "repetir":
                from genesis.legacy import repetir

                repetir.run(c, r, sid)
                evidence(c, r, sid)
                r.event(
                    "QA interativa",
                    "OK",
                    "Duas voltas, Repetir e premios locais confirmados. Nao testa rejeicao por trabalho ou ocorrencia.",
                )
                return
            elif route == "final":
                from genesis.legacy import chegada

                chegada.run(c, r, sid)
                evidence(c, r, sid)
                r.event(
                    "QA interativa", "OK", "Chegada e premio local confirmados. Nao testa Repetir."
                )
                return
            elif route == "avancado":
                from genesis.legacy import avancado

                avancado.run(c, r, sid)
            elif route == "salto":
                from genesis.legacy import salto

                salto.run(c, r, sid)
            elif route == "escada":
                from genesis.legacy import escada

                escada.run(c, r, sid)
            else:
                from genesis.legacy import percurso

                percurso.run(c, r, sid)
            evidence(c, r, sid)
        # Recheck actual state immediately before the exit click.
        now = probe(c, r, sid)
        if not (now["racing"] and now["hud"] and now["leave"]):
            raise b.BridgeError("Botao Sair nao confirmado; nao clicar.")
        click(c, r, sid, EXIT)
        exited = poll(
            c, r, sid, lambda d: not d["racing"] and not d["menu"] and d["hud"] and not d["leave"]
        )
        if not exited:
            evidence(c, r, sid)
            raise b.BridgeError("Saida da corrida nao confirmada.")
        r.event("QA sair corrida", "OK", "Corrida=false; HUD ativo e botao Sair oculto.")
        evidence(c, r, sid)
        r.event(
            "QA interativa",
            "OK",
            "Entrada e saida confirmadas. Nao testa percurso completo, premio ou Repetir.",
        )
    except Exception as exc:
        r.event("QA interativa", "FALHA", exc)
        # No repeated clicks or alternative actions on uncertain state. Outer finally stops Play.

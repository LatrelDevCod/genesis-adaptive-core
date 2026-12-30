"""Test double. Talks only to the parent test via stdin and stdout."""

import json
import sys

mode = "Edit"
schemas = {
    "list_roblox_studios": {},
    "get_studio_state": {"studio_id": {"type": "string"}},
    "start_stop_play": {"studio_id": {"type": "string"}, "is_start": {"type": "boolean"}},
}
for line in sys.stdin:
    req = json.loads(line)
    if "id" not in req:
        continue
    if req["method"] == "initialize":
        result = {
            "protocolVersion": req["params"]["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "Simulated", "version": "1"},
        }
    elif req["method"] == "tools/list":
        result = {
            "tools": [
                {
                    "name": k,
                    "inputSchema": {"type": "object", "required": list(props), "properties": props},
                }
                for k, props in schemas.items()
            ]
        }
    elif req["method"] == "tools/call":
        name = req["params"]["name"]
        args = req["params"]["arguments"]
        if name != "list_roblox_studios" and args["studio_id"] != "fixture":
            raise SystemExit(2)
        if name == "list_roblox_studios":
            text = json.dumps(
                {
                    "studios": [
                        dict(
                            id="fixture",
                            mode=mode,
                            persistedToCloud=False,
                            file="MORRO_FREEROAM_TESTE.rbxl",
                        )
                    ]
                }
            )
        elif name == "get_studio_state":
            model = "Edit" if mode == "Edit" else "Client"
            text = f"- Current Studio Mode: {mode}\n- Available DataModels: {model}\n- Focused DataModel in the viewport: {model}"
        elif name == "start_stop_play":
            if args["is_start"] != (mode == "Edit"):
                raise SystemExit(3)
            mode = "Play" if args["is_start"] else "Edit"
            text = "Success"
        else:
            raise SystemExit(1)
        result = {"content": [dict(type="text", text=text)]}
    else:
        raise SystemExit(4)
    print(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result}), flush=True)

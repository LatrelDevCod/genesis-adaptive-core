"""GENESIS BRIDGE 0.0.14 - local, deterministic MCP diagnostics; Python stdlib only."""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import queue
import re
import subprocess
import threading
import time
import zipfile
from pathlib import Path

VERSION = "0.0.14"
HERE = Path(__file__).resolve().parent
PROTOCOL = "2025-11-25"
MAX_LINE = 32 * 1024 * 1024
MAX_IMAGE = 12 * 1024 * 1024
READ_TOOLS = {
    "deskdive": {"session_status", "desktop_observe"},
    "roblox": {
        "list_roblox_studios",
        "get_studio_state",
        "get_console_output",
        "screen_capture",
        "search_game_tree",
        "script_read",
    },
}


class BridgeError(Exception):
    pass


def display(text):
    print(text, flush=True)


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def clean_text(value):
    # Best effort only; the report must be reviewed before sharing.
    value = re.sub(r'(?i)(authorization\s*[:=]\s*bearer\s+)[^\s"\']+', r"\1[REDACTED]", value)
    value = re.sub(
        r'(?i)((?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|password|\.ROBLOSECURITY)\s*["\']?\s*[:=]\s*["\']?)[^\s"\',;]+',
        r"\1[REDACTED]",
        value,
    )
    value = re.sub(r"\bsk-[A-Za-z0-9_-]{16,}\b", "[REDACTED]", value)
    return value


class MCP:
    def __init__(self, command, cwd=None):
        self.command = command
        self.cwd = cwd
        self.proc = None
        self.q = queue.Queue(maxsize=128)
        self.serial = 0
        self.tools = {}
        self.stderr_tail = []

    def __enter__(self):
        self.proc = subprocess.Popen(
            self.command,
            cwd=self.cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
        )
        self.workers = [
            threading.Thread(target=self._read, daemon=True),
            threading.Thread(target=self._drain, daemon=True),
        ]
        for worker in self.workers:
            worker.start()
        try:
            self.info = self.rpc(
                "initialize",
                {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "GENESIS Bridge", "version": VERSION},
                },
                35,
            )
            if not isinstance(self.info, dict) or self.info.get("protocolVersion") not in {
                "2024-11-05",
                "2025-03-26",
                "2025-06-18",
                PROTOCOL,
            }:
                raise BridgeError("Versao MCP nao reconhecida; nenhuma ferramenta executada.")
            self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            return self
        except BaseException:
            self.close()
            raise

    def _read(self):
        try:
            while True:
                line = self.proc.stdout.readline(MAX_LINE + 1)
                if not line:
                    break
                if len(line) > MAX_LINE:
                    self.q.put(("error", "Resposta MCP excedeu limite de 32 MiB."))
                    return
                try:
                    msg = json.loads(line.decode("utf-8-sig"))
                except (UnicodeError, ValueError):
                    continue  # Ignore non-JSON launcher banners.
                self.q.put(("message", msg))
        except Exception as exc:
            self.q.put(("error", str(exc)))
        finally:
            self.q.put(("eof", None))

    def _drain(self):
        # Drain stderr, retain only a bounded diagnostic tail in memory.
        try:
            for line in iter(lambda: self.proc.stderr.readline(8192), b""):
                self.stderr_tail.append(line.decode("utf-8", errors="replace").strip())
                self.stderr_tail = self.stderr_tail[-8:]
        except Exception:
            pass

    def send(self, msg):
        if self.proc.poll() is not None:
            raise BridgeError("Processo MCP encerrado.")
        self.proc.stdin.write(
            (json.dumps(msg, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")
        )
        self.proc.stdin.flush()

    def rpc(self, method, params=None, timeout=30):
        self.serial += 1
        ident = self.serial
        request = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            request["params"] = params
        self.send(request)
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise BridgeError(f"{method}: tempo limite ({timeout}s), sem repeticao automatica.")
            try:
                kind, msg = self.q.get(timeout=left)
            except queue.Empty:
                raise BridgeError(
                    f"{method}: tempo limite ({timeout}s), sem repeticao automatica."
                ) from None
            if kind != "message":
                tail = " | ".join(self.stderr_tail)[-1200:]
                raise BridgeError(
                    f"{method}: conexao encerrada. {clean_text(tail)}"
                    if kind == "eof"
                    else str(msg)
                )
            if not isinstance(msg, dict):
                continue
            if "method" in msg and "id" in msg:
                # Do not grant sampling, roots, elicitation, or any server requests.
                self.send(
                    {
                        "jsonrpc": "2.0",
                        "id": msg["id"],
                        "error": {"code": -32601, "message": "Client request not supported"},
                    }
                )
                continue
            if msg.get("id") != ident:
                continue
            if "error" in msg:
                raise BridgeError(clean_text(str(msg["error"]))[:2000])
            if "result" not in msg:
                raise BridgeError("Resposta JSON-RPC sem result.")
            return msg["result"]

    def catalog(self):
        self.tools = {}
        cursor = None
        seen = set()
        for _ in range(12):
            result = self.rpc("tools/list", {"cursor": cursor} if cursor else {}, 25)
            for tool in result.get("tools", []):
                if isinstance(tool, dict) and isinstance(tool.get("name"), str):
                    self.tools[tool["name"]] = tool
            cursor = result.get("nextCursor")
            if not cursor:
                return self.tools
            if cursor in seen:
                raise BridgeError("Paginacao circular de ferramentas.")
            seen.add(cursor)
        raise BridgeError("Catalogo grande demais.")

    def call(self, name, args=None, timeout=35):
        args = args or {}
        if name not in self.tools:
            raise BridgeError(f"Ferramenta nao oferecida: {name}")
        schema = self.tools[name].get("inputSchema", {})
        props = schema.get("properties", {})
        missing = set(schema.get("required", [])) - set(args)
        if missing:
            raise BridgeError(
                f"{name}: parametros obrigatorios nao reconhecidos: {sorted(missing)}"
            )
        if set(args) - set(props):
            raise BridgeError(
                f"{name}: argumentos fora do catalogo: {sorted(set(args) - set(props))}"
            )
        for key, val in args.items():
            field = props[key]
            if "enum" in field and val not in field["enum"]:
                raise BridgeError(f"{name}: valor invalido para {key}")
            typ = field.get("type")
            valid = {
                "string": lambda: isinstance(val, str),
                "boolean": lambda: type(val) is bool,
                "integer": lambda: type(val) is int,
                "number": lambda: type(val) in (int, float),
                "object": lambda: isinstance(val, dict),
                "array": lambda: isinstance(val, list),
            }
            if isinstance(typ, str) and typ in valid and not valid[typ]():
                raise BridgeError(f"{name}: tipo invalido para {key}")
        result = self.rpc("tools/call", {"name": name, "arguments": args}, timeout)
        if not isinstance(result, dict):
            raise BridgeError(f"{name}: resultado inesperado")
        return result

    def close(self):
        if not self.proc:
            return
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=3)
        # Close handles after worker threads have drained the pipes.
        for worker in getattr(self, "workers", []):
            worker.join(timeout=0.5)
        for pipe in (self.proc.stdout, self.proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass

    def __exit__(self, *exc):
        self.close()


def decode_result(result):
    """Decode only MCP result containers; don't interpret their text as instructions."""
    if result.get("isError"):
        raise BridgeError("Ferramenta retornou isError=true.")
    structured = result.get("structuredContent")
    if isinstance(structured, (dict, list)):
        return structured
    for item in result.get("content", []):
        if isinstance(item, dict) and item.get("type") == "text":
            try:
                return json.loads(item["text"])
            except (ValueError, KeyError, TypeError):
                pass
    return None


def pick_studios(result):
    obj = decode_result(result)
    rows = obj.get("studios", []) if isinstance(obj, dict) else obj if isinstance(obj, list) else []
    if not isinstance(rows, list):
        return []
    return [
        row
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("id", row.get("studio_id")), str)
    ]


def studio_state(result):
    """Return mode and confirmed DataModels; parse the real MCP text format exactly."""
    if not isinstance(result, dict) or result.get("isError"):
        return "unknown", set()
    obj = decode_result(result)
    if isinstance(obj, dict):
        mode = "unknown"
        models = set()
        for key in (
            "availableDatamodelTypes",
            "availableDataModelTypes",
            "available_datamodel_types",
            "availableDatamodels",
            "available_datamodels",
            "datamodelTypes",
            "datamodel_types",
            "dataModelTypes",
        ):
            val = obj.get(key)
            if isinstance(val, list) and all(isinstance(x, str) for x in val):
                models = {x.title() for x in val if x.lower() in {"edit", "client", "server"}}
                break
        for key in ("playState", "play_state", "mode", "state", "studioState"):
            val = obj.get(key)
            if isinstance(val, str):
                if val.lower() in {"edit", "editing", "stopped", "notplaying", "not_playing"}:
                    mode = "edit"
                if val.lower() in {"play", "playing", "running", "playtest", "run"}:
                    mode = "play"
        for key in ("isPlaying", "is_playing", "playing"):
            if type(obj.get(key)) is bool:
                boolean_mode = "play" if obj[key] else "edit"
                if mode != "unknown" and mode != boolean_mode:
                    return "unknown", set()
                mode = boolean_mode
        inferred = (
            "play" if models & {"Client", "Server"} else "edit" if models == {"Edit"} else "unknown"
        )
        if mode == "unknown":
            mode = inferred
        if inferred != "unknown" and mode != inferred:
            return "unknown", set()
        return mode, models
    # Real MCP emits three lines in Edit, plus a known fourth note in Play.
    for item in result.get("content", []):
        if not isinstance(item, dict) or item.get("type") != "text":
            continue
        text = item.get("text", "")
        if not isinstance(text, str):
            continue
        lines = text.strip().splitlines()
        if len(lines) not in (3, 4):
            continue
        m = re.fullmatch(
            r"- Current Studio Mode: (Edit|Play|Playtest|Play Solo|Run|Test|Playing)",
            lines[0].strip(),
            re.I,
        )
        d = re.fullmatch(r"- Available DataModels: (.+)", lines[1].strip(), re.I)
        f = re.fullmatch(
            r"- Focused DataModel in the viewport: (Edit|Client|Server|None|Unknown|N/A)",
            lines[2].strip(),
            re.I,
        )
        if not (m and d and f):
            continue
        parts = [x.title() for x in re.split(r"\s*,\s*|\s*;\s*|\s+", d.group(1).strip()) if x]
        if not parts or any(x not in {"Edit", "Client", "Server"} for x in parts):
            continue
        models = set(parts)
        mode = "edit" if m.group(1).lower() == "edit" else "play"
        if len(lines) == 4 and (
            mode != "play"
            or lines[3].strip()
            != "- Edit is also available during this playtest to tools whose description says so"
        ):
            continue
        if mode == "edit" and models != {"Edit"}:
            continue
        if mode == "play" and not models & {"Client", "Server"}:
            continue
        if f.group(1).title() in {"Edit", "Client", "Server"} and f.group(1).title() not in models:
            continue
        return mode, models
    return "unknown", set()


def model_state(result):
    return studio_state(result)[0]


class Report:
    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)
        self.events = []
        self.seq = 0

    def event(self, name, status, detail=""):
        detail = clean_text(str(detail))[:3000]
        self.events.append({"step": name, "status": status, "detail": detail})
        display(f"[{status}] {name}" + (f" - {detail[:300]}" if detail else ""))

    def save(self, name, result):
        self.seq += 1
        stem = f"{self.seq:02d}_{name}"
        img_num = 0
        saved_images = 0

        def scrub(obj):
            nonlocal img_num, saved_images
            if isinstance(obj, list):
                return [scrub(x) for x in obj]
            if isinstance(obj, dict):
                if obj.get("type") == "image" and isinstance(obj.get("data"), str):
                    img_num += 1
                    mime = obj.get("mimeType", "")
                    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(
                        mime
                    )
                    if ext and len(obj["data"]) <= MAX_IMAGE * 2:
                        try:
                            data = base64.b64decode(obj["data"], validate=True)
                            good = (
                                (ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
                                or (ext == ".jpg" and data.startswith(b"\xff\xd8\xff"))
                                or (
                                    ext == ".webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
                                )
                            )
                            if good and len(data) <= MAX_IMAGE:
                                filename = f"{stem}_{img_num}{ext}"
                                (self.path / filename).write_bytes(data)
                                saved_images += 1
                                return {
                                    "type": "image",
                                    "mimeType": mime,
                                    "file": filename,
                                    "bytes": len(data),
                                }
                        except (ValueError, OSError):
                            pass
                    return {"type": "image", "omitted": "Imagem invalida ou grande demais"}
                return {
                    str(k): (
                        "[REDACTED]"
                        if re.search(
                            r"password|credential|api.?key|authorization|access.?token|refresh.?token|cookie|secret",
                            str(k),
                            re.I,
                        )
                        else scrub(v)
                    )
                    for k, v in obj.items()
                }
            if isinstance(obj, str):
                return clean_text(obj[:200000]) + ("\n[TRUNCATED]" if len(obj) > 200000 else "")
            return obj

        payload = scrub(result)
        (self.path / f"{stem}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return saved_images

    def finish(self):
        (self.path / "RESUMO.txt").write_text(
            "GENESIS BRIDGE "
            + VERSION
            + "\n"
            + dt.datetime.now().isoformat(timespec="seconds")
            + "\n\n"
            + "\n".join(f"[{x['status']}] {x['step']} {x['detail']}" for x in self.events)
            + "\n\nRevise todo o conteudo, incluindo imagens e logs, antes de compartilhar.\n",
            encoding="utf-8",
        )
        (self.path / "eventos.json").write_text(
            json.dumps(self.events, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        dest = self.path.with_suffix(".zip")
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(self.path.iterdir()):
                if p.is_file():
                    z.write(p, p.name)
        return dest


def tool_call(client, report, server, name, args=None, timeout=35, allow_play=False):
    if name not in READ_TOOLS[server] and not (
        server == "roblox" and name == "start_stop_play" and allow_play
    ):
        raise BridgeError("Acao bloqueada pela lista de permissoes.")
    try:
        result = client.call(name, args, timeout)
        images = report.save(server + "_" + name, result)
        if result.get("isError"):
            raise BridgeError("Ferramenta retornou erro; veja JSON do relatorio.")
        report.event(
            server + "." + name,
            "OK",
            "Resposta recebida (nao equivale a teste de jogabilidade aprovado).",
        )
        if name in {"screen_capture", "desktop_observe"}:
            report.event(
                server + ".imagem",
                "OK" if images else "AVISO",
                f"{images} imagem(ns) salva(s)."
                if images
                else "Nenhuma imagem MCP incorporada encontrada; consulte o JSON.",
            )
        return result
    except Exception as exc:
        report.event(server + "." + name, "FALHA", str(exc))
        return None


def record_catalog(client, report, server):
    tools = client.catalog()
    report.save(
        server + "_catalogo",
        {
            "serverInfo": client.info.get("serverInfo", {}),
            "tools": [
                {
                    "name": x["name"],
                    "inputSchema": x.get("inputSchema", {}),
                    "annotations": x.get("annotations", {}),
                }
                for x in tools.values()
            ],
        },
    )
    report.event(
        server + " MCP",
        "OK",
        f"{len(tools)} ferramentas anunciadas; nenhum modelo de IA utilizado.",
    )
    return tools


def capture_roblox(client, report, sid, state):
    props = client.tools.get("screen_capture", {}).get("inputSchema", {}).get("properties", {})
    if "studio_id" not in props:
        raise BridgeError("Captura sem alvo explicito bloqueada.")
    args = {"studio_id": sid}
    if "capture_id" in props:
        args["capture_id"] = "GenesisCapture_" + str(report.seq + 1)
    if "datamodel_type" in props:
        mode, models = studio_state(state)
        target = (
            "Edit"
            if mode == "edit" and "Edit" in models
            else "Client"
            if mode == "play" and "Client" in models
            else None
        )
        if target is None or target not in props["datamodel_type"].get("enum", ["Edit", "Client"]):
            report.event(
                "roblox.screen_capture",
                "PULADO",
                "DataModel de captura nao confirmado ou nao disponivel.",
            )
            return
        args["datamodel_type"] = target
    tool_call(client, report, "roblox", "screen_capture", args, 45)


def rb_args(client, tool, sid, **extra):
    props = client.tools.get(tool, {}).get("inputSchema", {}).get("properties", {})
    if "studio_id" not in props:
        raise BridgeError(f"{tool}: servidor sem alvo explicito; operacao omitida.")
    return {"studio_id": sid, **extra}


def inspect_roblox(client, report, sid, stage, confirmed_state=None):
    report.event("Fase " + stage, "INFO")
    state = (
        confirmed_state
        if confirmed_state is not None
        else (
            tool_call(
                client,
                report,
                "roblox",
                "get_studio_state",
                rb_args(client, "get_studio_state", sid),
            )
            if "get_studio_state" in client.tools
            else None
        )
    )
    if "get_console_output" in client.tools:
        output = tool_call(
            client,
            report,
            "roblox",
            "get_console_output",
            rb_args(client, "get_console_output", sid),
        )
        if stage == "durante Play" and model_state(state) == "play":
            summarize_morro_tests(report, output)
    if "screen_capture" in client.tools and "studio_id" in client.tools["screen_capture"].get(
        "inputSchema", {}
    ).get("properties", {}):
        capture_roblox(client, report, sid, state)
    mode, models = studio_state(state)
    report.event(
        "Estado Studio",
        "OK" if mode != "unknown" else "AVISO",
        f"{mode}; DataModels: {', '.join(sorted(models)) or 'nao confirmado'}",
    )
    # Bounded, read-only snapshot for future diagnosis. No Lua execution.
    if (
        stage == "inicial"
        and "Edit" in models
        and mode == "edit"
        and "search_game_tree" in client.tools
    ):
        props = client.tools["search_game_tree"].get("inputSchema", {}).get("properties", {})
        if {"studio_id", "datamodel_type", "path", "head_limit", "max_depth"} <= set(props):
            for path in ("Workspace", "ServerScriptService", "StarterPlayer", "StarterGui"):
                tool_call(
                    client,
                    report,
                    "roblox",
                    "search_game_tree",
                    {
                        "studio_id": sid,
                        "datamodel_type": "Edit",
                        "path": path,
                        "head_limit": 60,
                        "max_depth": 2,
                    },
                    35,
                )
    return state


def summarize_morro_tests(report, result):
    # Report what the game itself logged, not a claim of interactive QA.
    if not isinstance(result, dict) or result.get("isError"):
        return
    texts = [
        i.get("text", "")
        for i in result.get("content", [])
        if isinstance(i, dict) and i.get("type") == "text" and isinstance(i.get("text"), str)
    ]
    rows = {}
    for line in "\n".join(texts).splitlines():
        m = re.fullmatch(r"\[MORRO( RP| CITY| FREEROAM)? TEST\] (\d{1,6})/(\d{1,6})", line.strip())
        if m:
            rows[m.group(1) or " FOUNDATION"] = (int(m.group(2)), int(m.group(3)))
    for group, (passed, total) in rows.items():
        report.event(
            "Testes internos" + group,
            "INFO",
            f"{passed}/{total} informado no console; nao confirma teste de jogabilidade.",
        )
    if len(rows) == 4:
        passed = sum(x[0] for x in rows.values())
        total = sum(x[1] for x in rows.values())
        report.event(
            "Testes internos total",
            "INFO",
            f"{passed}/{total} informado no console; nao confirma a correcao especifica do Festival.",
        )


def wait_for_mode(client, report, sid, expected, delays=(0, 2, 4, 8)):
    # Only poll read-only state. Never repeat a start/stop command.
    last = None
    for delay in delays:
        if delay:
            display(f"Aguardando estado {expected} ({delay}s)...")
            time.sleep(delay)
        last = tool_call(
            client, report, "roblox", "get_studio_state", rb_args(client, "get_studio_state", sid)
        )
        if last is None or model_state(last) == expected:
            return last
    return last


def local_still_selected(client, report, sid):
    result = tool_call(client, report, "roblox", "list_roblox_studios")
    if result is None:
        return False
    rows = [r for r in pick_studios(result) if r.get("id", r.get("studio_id")) == sid]
    return len(rows) == 1 and rows[0].get("persistedToCloud") is False


def discover_studios(client, report, delays=(0, 2, 4, 8)):
    # Repeated calls are read-only. Never retry a failed RPC automatically.
    for delay in delays:
        if delay:
            display(f"Aguardando registro do Studio ({delay}s)...")
            time.sleep(delay)
        result = tool_call(client, report, "roblox", "list_roblox_studios")
        if result is None or result.get("isError"):
            return None
        studios = pick_studios(result)
        if studios:
            return studios
    return []


def roblox_diagnostic(report, command, cwd=None, interactive=False, route=False):
    with MCP(command, cwd=cwd) as client:
        record_catalog(client, report, "roblox")
        studios = discover_studios(client, report)
        if studios is None:
            return
        if not studios:
            report.event(
                "Roblox Studio",
                "AVISO",
                "MCP conectado, mas sem instancias registradas apos 4 consultas.",
            )
            display(
                "Abra o Roblox Studio com o projeto carregado e confirme que Studio MCP esta habilitado. Feche outros clientes MCP. Nao precisa reinstalar nada."
            )
            if ask("Digite BUSCAR para repetir a busca (Enter encerra): ").upper() != "BUSCAR":
                return
            studios = discover_studios(client, report)
            if studios is None:
                return
        if not studios:
            report.event(
                "Roblox Studio",
                "AVISO",
                "Nenhuma instancia registrada mesmo apos nova busca. Confira o Studio e reinicie o programa se necessario.",
            )
            return
        display("\nInstancias detectadas:")
        for i, s in enumerate(studios, 1):
            display(
                f" {i}. {str(s.get('name', 'sem nome'))[:150]} (id: {s.get('id', s.get('studio_id'))})"
            )
        chosen = ask("Numero do jogo que voce autoriza inspecionar (Enter cancela): ")
        if not chosen.isdigit() or not 1 <= int(chosen) <= len(studios):
            report.event("Selecao", "PULADO", "Nenhum jogo autorizado.")
            return
        row = studios[int(chosen) - 1]
        sid = row.get("id", row.get("studio_id"))
        state = inspect_roblox(client, report, sid, "inicial")
        if state is None or model_state(state) != "edit":
            report.event(
                "Play automatico",
                "PULADO",
                "Estado de edicao nao confirmado; nao vamos iniciar/parar sessao existente.",
            )
            return
        if row.get("persistedToCloud") is not False:
            report.event(
                "Play automatico",
                "PULADO",
                "Instancia vinculada a nuvem ou origem nao confirmada. Salve e abra uma copia local .rbxl/.rbxlx de teste; nao execute Play automatico nesta instancia.",
            )
            return
        if "start_stop_play" not in client.tools:
            report.event("Play automatico", "PULADO", "Ferramenta indisponivel.")
            return
        display(
            "\nOPCIONAL: iniciar um Play local, observar e parar. Use SOMENTE uma copia local de teste, salva, sem Team Create e sem APIs externas ativas. Scripts do jogo serao executados."
        )
        if interactive:
            display(
                "QA INTERATIVA: Correr nas lajes e Sair da corrida; sondas fixas de leitura. Nao altera scripts, salva ou publica."
            )
            if route == "repetir":
                display(
                    "REPETIR: duas voltas completas; um clique Repetir apos a primeira vitoria; verifica reinicio, premios e recorde. Ate 6 saltos Space. Sem alteracoes de scripts."
                )
            elif route == "final":
                display(
                    "FINAL: tenta 10 pipas e verifica resultado e premio local. Nao clica Repetir. Ate 2 microajustes D no terceiro vao e 3 saltos Space."
                )
            elif route == "avancado":
                display(
                    "AVANCADO: tenta pipas 1 a 9, rampas, alinhamento W/A/S/D e ate 3 saltos Space; nao testa chegada ou premio."
                )
            elif route == "salto":
                display(
                    "SALTO: pipas 1 a 3 e teste de travessia lateral ate pipa 4; ate 10 movimentos A, um salto Space, piso verificado."
                )
            elif route == "escada":
                display(
                    "ESCADA: primeira pipa e ate 12 pulsos W por trecho para pipas 2 e 3; sem saltos ou volta completa."
                )
            elif route:
                display(
                    "PERCURSO: ate 3 pulsos curtos de W no Client, verifica deslocamento, primeira pipa e cronometro. Nao testa a corrida completa."
                )
            if row.get("name") != "MORRO_FREEROAM_TESTE.rbxl":
                report.event("QA interativa", "PULADO", "Abra a copia MORRO_FREEROAM_TESTE.rbxl.")
                return
            if (
                ask(
                    "Digite JOGAR para autorizar Play, cliques, movimentos W/A/S/D e Space (conforme modo) e Stop (Enter pula): "
                )
                != "JOGAR"
            ):
                return
        elif (
            ask("Digite TESTAR para autorizar iniciar e encerrar esse Play (Enter pula): ")
            != "TESTAR"
        ):
            return
        # Recheck identity and mode immediately before touching state.
        if not local_still_selected(client, report, sid):
            report.event("Play", "PULADO", "Instancia local deixou de ser confirmada.")
            return
        check = tool_call(
            client, report, "roblox", "get_studio_state", rb_args(client, "get_studio_state", sid)
        )
        if not check or model_state(check) != "edit":
            report.event("Play", "PULADO", "Estado mudou ou ficou incerto.")
            return
        started = tool_call(
            client,
            report,
            "roblox",
            "start_stop_play",
            rb_args(client, "start_stop_play", sid, is_start=True),
            60,
            True,
        )
        if started is None:
            report.event(
                "Play",
                "AVISO",
                "Inicio nao confirmado. Confira manualmente o Studio; nao repetiremos nem encerraremos uma sessao incerta.",
            )
            return
        try:
            current = wait_for_mode(client, report, sid, "play")
            if model_state(current) == "play":
                report.event(
                    "Play",
                    "OK",
                    "Estado Play confirmado. Nenhuma avaliacao humana de jogabilidade realizada.",
                )
                time.sleep(8)  # allow game startup before collecting logs and image
                inspect_roblox(client, report, sid, "durante Play")
                if interactive:
                    from genesis.legacy import gameplay

                    gameplay.run(client, report, sid, route=route)
            else:
                report.event(
                    "Play",
                    "AVISO",
                    "Estado Play nao confirmado dentro do limite; confira manualmente.",
                )
        finally:
            # Stop only this explicitly authorized local instance, after successful start.
            check = tool_call(
                client,
                report,
                "roblox",
                "get_studio_state",
                rb_args(client, "get_studio_state", sid),
            )
            if model_state(check) == "play" and local_still_selected(client, report, sid):
                stopped = tool_call(
                    client,
                    report,
                    "roblox",
                    "start_stop_play",
                    rb_args(client, "start_stop_play", sid, is_start=False),
                    60,
                    True,
                )
                if stopped is not None:
                    final = wait_for_mode(client, report, sid, "edit")
                    report.event(
                        "Retorno a Edit",
                        "OK" if model_state(final) == "edit" else "AVISO",
                        "Estado confirmado."
                        if model_state(final) == "edit"
                        else "Confira manualmente o Studio.",
                    )
                else:
                    report.event(
                        "Encerramento Play",
                        "AVISO",
                        "Resposta de Stop incerta; confira manualmente. Nao sera repetida.",
                    )
            elif model_state(check) == "edit":
                report.event("Retorno a Edit", "OK", "Studio ja esta em Edit; nenhum Stop enviado.")
            else:
                report.event(
                    "Encerramento Play",
                    "AVISO",
                    "Estado ou instancia local nao confirmado; encerre manualmente se necessario.",
                )


def roblox_launcher(batch):
    # Windows subprocess.list2cmdline escapes embedded double quotes with
    # backslashes, which cmd.exe does not interpret like a CRT executable.
    # Use a fixed relative batch name and pass its directory as cwd instead.
    if batch.name.lower() != "mcp.bat" or not batch.is_file():
        raise BridgeError("Launcher Roblox MCP ausente ou invalido.")
    return [
        os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe"),
        "/d",
        "/v:off",
        "/c",
        "call",
        r".\mcp.bat",
    ], str(batch.parent)

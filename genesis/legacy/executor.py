"""Bounded JSON missions: no AI, shell commands, network or arbitrary tool dispatch."""

import hashlib
import json
import re

from genesis.legacy import bridge as b

ROOTS = {
    "Workspace",
    "ServerScriptService",
    "StarterPlayer",
    "StarterGui",
    "ReplicatedStorage",
    "ServerStorage",
    "Lighting",
}
SCRIPT_ROOTS = ROOTS - {"Lighting", "Workspace"}
OPS = {"tree", "read", "console", "capture", "replace_line"}


def path_ok(path, script=False):
    if not isinstance(path, str) or len(path) > 240:
        return False
    chunks = path.removeprefix("game.").split(".")
    return (
        chunks[0] in (SCRIPT_ROOTS if script else ROOTS)
        and (not script or len(chunks) > 1)
        and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ -]{0,79}", x) for x in chunks)
    )


def validate(m):
    if (
        not isinstance(m, dict)
        or set(m) != {"schema", "id", "target", "steps"}
        or type(m["schema"]) is not int
        or m["schema"] != 1
    ):
        raise b.BridgeError("Formato de missao invalido.")
    if not isinstance(m["id"], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", m["id"]):
        raise b.BridgeError("ID invalido.")
    target = m["target"]
    steps = m["steps"]
    if not isinstance(target, dict) or set(target) not in (
        {"place_id"},
        {"local_name"},
        {"local_copy"},
    ):
        raise b.BridgeError("Alvo invalido.")
    if "place_id" in target and (type(target["place_id"]) is not int or target["place_id"] <= 0):
        raise b.BridgeError("place_id invalido.")
    if "local_copy" in target and target["local_copy"] is not True:
        raise b.BridgeError("Copia local exige true.")
    if "local_name" in target and (
        not isinstance(target["local_name"], str) or not 1 <= len(target["local_name"]) <= 150
    ):
        raise b.BridgeError("Nome local invalido.")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 24:
        raise b.BridgeError("Limite: 1 a 24 passos.")
    edits = 0
    for s in steps:
        if not isinstance(s, dict) or not isinstance(s.get("op"), str) or s["op"] not in OPS:
            raise b.BridgeError("Operacao nao permitida.")
        op = s["op"]
        keys = {"op"}
        if op in {"tree", "read", "replace_line"}:
            keys.add("path")
            if not path_ok(s.get("path"), op != "tree"):
                raise b.BridgeError("Caminho fora do escopo.")
        if op == "tree":
            keys |= {"depth", "limit"}
            if (
                type(s.get("depth")) is not int
                or not 1 <= s["depth"] <= 5
                or type(s.get("limit")) is not int
                or not 1 <= s["limit"] <= 150
            ):
                raise b.BridgeError("Limites da arvore invalidos.")
        if op == "replace_line":
            edits += 1
            keys |= {"sha256", "old", "new"}
            if not is_local_target(target) or edits > 1:
                raise b.BridgeError("Edicao exige alvo local; maximo de uma por missao.")
            if not isinstance(s.get("sha256"), str) or not re.fullmatch(
                "[0-9a-f]{64}", s["sha256"]
            ):
                raise b.BridgeError("Hash obrigatorio.")
            for k in ("old", "new"):
                if (
                    not isinstance(s.get(k), str)
                    or not 1 <= len(s[k]) <= 1000
                    or any(c in s[k] for c in "\r\n\x00")
                ):
                    raise b.BridgeError("Edicao limitada a uma linha nao vazia.")
            if s["old"] == s["new"]:
                raise b.BridgeError("Edicao sem mudanca.")
        if set(s) != keys:
            raise b.BridgeError("Campos inesperados na missao.")
    return m


def load(path):
    if path.stat().st_size > 128 * 1024:
        raise b.BridgeError("Missao grande demais.")
    return validate(json.loads(path.read_text(encoding="utf-8-sig")))


def is_local_target(target):
    return "local_name" in target or target.get("local_copy") is True


def matches(row, target):
    if "place_id" in target:
        return row.get("placeId") == target["place_id"]
    return row.get("persistedToCloud") is False and (
        target.get("local_copy") is True or row.get("name") == target.get("local_name")
    )


def read_text(result):
    # Do not guess at source format. Hash exact text returned by the server.
    if not isinstance(result, dict) or result.get("isError"):
        raise b.BridgeError("Leitura de script falhou.")
    content = result.get("content")
    if (
        not isinstance(content, list)
        or len(content) != 1
        or not isinstance(content[0], dict)
        or content[0].get("type") != "text"
    ):
        raise b.BridgeError("Formato de leitura nao reconhecido.")
    text = content[0].get("text")
    if not isinstance(text, str) or not text or len(text) > 150000:
        raise b.BridgeError("Fonte vazia ou grande demais.")
    return text


def source_lines(text):
    # Actual Studio MCP format: consecutive line numbers followed by U+2192.
    lines = text.split("\n")
    lines = [line.removesuffix("\r") for line in lines]
    numbered = [re.fullmatch(r" *([0-9]+)→(.*)", line) for line in lines]
    if any(numbered):
        if not all(m and int(m.group(1)) == i for i, m in enumerate(numbered, 1)):
            raise b.BridgeError("Numeracao da fonte incompleta ou inesperada.")
        return [m.group(2) for m in numbered]
    return lines


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_script(c, r, sid, path):
    res = b.tool_call(
        c,
        r,
        "roblox",
        "script_read",
        b.rb_args(
            c,
            "script_read",
            sid,
            datamodel_type="Edit",
            target_file=path,
            should_read_entire_file=True,
        ),
        45,
    )
    if res is None:
        raise b.BridgeError("Leitura falhou: " + path)
    text = read_text(res)
    r.event("Fonte " + path, "OK", "SHA256 resposta textual integral: " + digest(text))
    return text


def confirmed(c, r, sid, target):
    res = b.tool_call(c, r, "roblox", "list_roblox_studios")
    if (
        not res
        or len(
            [
                x
                for x in b.pick_studios(res)
                if x.get("id", x.get("studio_id")) == sid and matches(x, target)
            ]
        )
        != 1
    ):
        raise b.BridgeError("Alvo deixou de ser confirmado.")
    st = b.tool_call(c, r, "roblox", "get_studio_state", b.rb_args(c, "get_studio_state", sid))
    if b.studio_state(st) != ("edit", {"Edit"}):
        raise b.BridgeError("Studio fora de Edit confirmado.")
    return st


def replace(c, r, sid, target, s):
    # Explicitly scoped existing-script change; never run Lua, create scripts or publish.
    if not is_local_target(target):
        raise b.BridgeError("Alteracao na nuvem bloqueada.")
    if (
        b.ask(
            "Salvou uma copia local separada para restauracao? Digite ALTERAR para autorizar UMA substituicao (Enter cancela): "
        )
        != "ALTERAR"
    ):
        raise b.BridgeError("Alteracao cancelada.")
    confirmed(c, r, sid, target)
    before = read_script(c, r, sid, s["path"])
    if digest(before) != s["sha256"] or before.count(s["old"]) != 1:
        raise b.BridgeError("Precondicao divergente; nada alterado.")
    # Require a complete unique source line, not just a substring of the MCP display.
    lines = source_lines(before)
    if lines.count(s["old"]) != 1:
        raise b.BridgeError("Linha integral nao confirmada; nada alterado.")
    if "\n".join(lines).count(s["old"]) != 1:
        raise b.BridgeError("Trecho ambiguo; nada alterado.")
    expected = [s["new"] if line == s["old"] else line for line in lines]
    schema = c.tools.get("multi_edit", {}).get("inputSchema", {})
    if "required" in schema and not {"file_path", "edits", "datamodel_type", "studio_id"} <= set(
        schema["properties"]
    ):
        raise b.BridgeError("Schema de edicao mudou; nada alterado.")
    backup = r.path.parent.parent / "backups_locais"
    backup.mkdir(exist_ok=True)
    p = backup / (r.path.name + "_script_read.txt")
    p.write_bytes(before.encode("utf-8"))
    r.event(
        "Backup textual",
        "OK",
        "Resposta original guardada localmente, fora do ZIP. Nao substitui a copia .rbxl do usuario.",
    )
    confirmed(c, r, sid, target)
    # Check once more after revalidation, then make exactly one call. No automatic retries/rollback.
    if read_script(c, r, sid, s["path"]) != before:
        raise b.BridgeError("Fonte mudou; nada alterado.")
    args = b.rb_args(
        c,
        "multi_edit",
        sid,
        datamodel_type="Edit",
        file_path=s["path"],
        edits=[{"old_string": s["old"], "new_string": s["new"], "replace_all": False}],
    )
    try:
        result = c.call("multi_edit", args, 45)
        r.save("roblox_multi_edit", result)
        if result.get("isError"):
            raise b.BridgeError("Servidor indicou erro.")
        after = read_script(c, r, sid, s["path"])
        if source_lines(after) != expected:
            raise b.BridgeError("Leitura posterior divergente.")
    except BaseException:
        r.event(
            "Edicao",
            "AVISO",
            "Resultado incerto. Confira a copia local manualmente; nenhuma repeticao ou rollback automatico.",
        )
        raise
    r.event(
        "Edicao",
        "OK",
        "Substituicao confirmada pela leitura posterior. Nao salva, publica ou testa jogabilidade.",
    )


def execute(c, r, row, m):
    validate(m)
    target = m["target"]
    sid = row.get("id", row.get("studio_id"))
    if not matches(row, target):
        raise b.BridgeError("Instancia nao corresponde a missao.")
    r.save("missao", m)
    st = confirmed(c, r, sid, target)
    for i, s in enumerate(m["steps"], 1):
        op = s["op"]
        r.event(f"Missao passo {i}", "INFO", op + " " + s.get("path", ""))
        # Revalidate state before each operation; all target args set by executor.
        st = confirmed(c, r, sid, target)
        if op == "tree":
            result = b.tool_call(
                c,
                r,
                "roblox",
                "search_game_tree",
                b.rb_args(
                    c,
                    "search_game_tree",
                    sid,
                    datamodel_type="Edit",
                    path=s["path"],
                    max_depth=s["depth"],
                    head_limit=s["limit"],
                ),
            )
            if result is None:
                raise b.BridgeError("Arvore falhou.")
        elif op == "read":
            read_script(c, r, sid, s["path"])
        elif op == "console":
            if (
                b.tool_call(
                    c, r, "roblox", "get_console_output", b.rb_args(c, "get_console_output", sid)
                )
                is None
            ):
                raise b.BridgeError("Console falhou.")
        elif op == "capture":
            count = (
                len(list(r.path.glob("*.jpg")))
                + len(list(r.path.glob("*.png")))
                + len(list(r.path.glob("*.webp")))
            )
            b.capture_roblox(c, r, sid, st)
            if (
                len(list(r.path.glob("*.jpg")))
                + len(list(r.path.glob("*.png")))
                + len(list(r.path.glob("*.webp")))
                <= count
            ):
                raise b.BridgeError("Imagem nao confirmada.")
        elif op == "replace_line":
            replace(c, r, sid, target, s)
    r.event("Missao", "OK", "Todos os passos retornaram. Nao equivale a jogo testado.")

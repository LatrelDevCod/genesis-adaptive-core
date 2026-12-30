"""Derive an inspectable, inert skill proposal from a verified flat episode."""

import hashlib
import json

from .memory import encode
from .planning import check, compile_plan, validname


def fingerprint(m, plan, catalog):
    return hashlib.sha256(encode([m, plan, catalog]).encode()).hexdigest()


def derive(engine, run, m, name, allow_writes=False):
    check(validname(name), "skill name")
    if m is None:
        m = engine.mem.mission_get(run)
        check(m is not None, "missão da execução não encontrada")
    variables, plan = compile_plan(m, engine.tools, engine.mem.approved())
    row = engine.mem.db.execute("SELECT status,signature FROM runs WHERE id=?", (run,)).fetchone()
    check(row == ("complete", fingerprint(m, plan, engine.catalog())), "unverified or changed plan")
    events = engine.mem.db.execute(
        "SELECT step,tool FROM events WHERE run=? AND kind='verified' ORDER BY rowid", (run,)
    ).fetchall()
    check(
        [s["id"] + ".0" for s in plan] == [p for p, t in events],
        "only a linear verified episode can be extracted",
    )
    steps = []

    def freeze(v):
        if isinstance(v, str) and v.startswith("$vars."):
            v = variables[v[6:]]
            check(not isinstance(v, str) or not v.startswith("$"), "ambiguous literal")
        return v

    for s, (_, tool) in zip(plan, events):
        check(
            s["kind"] in ("tool", "assert") and not {"when", "repeat"} & set(s),
            "unsupported control flow",
        )
        item = {"id": s["id"]}
        if tool:
            check(tool in [s["tool"]] + s.get("fallback", []), "declared tool")
            if engine.tools[tool].write:
                check(allow_writes, "read-only skill")
                check(
                    s.get("attempts", 1) == 1 and not s.get("fallback") and "after" in s,
                    "verified write",
                )
            item.update(tool=tool, args={k: freeze(v) for k, v in s.get("args", {}).items()})
            if "timeout" in s:
                item["timeout"] = s["timeout"]
        for key in ("before", "after", "assert"):
            if key in s:
                item[key] = list(map(freeze, s[key]))
        steps.append(item)
    compile_plan(dict(schema=2, id="proposal", steps=steps), engine.tools, engine.mem.approved())
    return {"name": name, "steps": steps}


def summary(memory, rid):
    row = memory.db.execute("SELECT mission,status,updated FROM runs WHERE id=?", (rid,)).fetchone()
    check(row, "unknown run")
    events = []
    for step, kind, tool, value, ms in memory.db.execute(
        "SELECT step,kind,tool,value,latency_ms FROM events WHERE run=? ORDER BY rowid", (rid,)
    ):
        event = dict(step=step, kind=kind, tool=tool, ms=round(ms, 3))
        data = json.loads(value)
        if kind == "observation":
            event.update(
                source=data["source"], changes=data["changes"], confidence=data["confidence"]
            )
        if kind == "failure":
            event["cause"] = data
        events.append(event)
    return dict(run=rid, mission=row[0], status=row[1], updated=row[2], events=events)

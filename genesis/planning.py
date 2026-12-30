"""Mission V2. Data only. Expand reusable subplans before the first side effect."""

import json
import math
import operator
import re
from typing import Protocol


class Planner(Protocol):
    def propose(self, goal: str, catalog: dict) -> dict: ...


class Deterministic:
    def propose(self, goal, catalog):
        return json.loads(goal)


NAME = re.compile(r"[a-zA-Z][a-zA-Z_0-9-]{0,47}")
TYPES = {"int": int, "str": str, "bool": bool, "float": float}
OPS = {
    "eq": operator.eq,
    "ne": operator.ne,
    "gt": operator.gt,
    "lt": operator.lt,
    "le": operator.le,
    "ge": operator.ge,
    "in": lambda a, b: a in b,
}


def check(ok, desc):
    if not ok:
        raise ValueError(desc)


def load(path):
    def pairs(items):
        check(len(dict(items)) == len(items), "duplicate key")
        return dict(items)

    check(path.stat().st_size <= 131072, "file size")
    return json.loads(
        path.read_text(encoding="utf-8-sig"),
        object_pairs_hook=pairs,
        parse_constant=lambda _: check(False, "nonfinite"),
    )


def validname(n):
    return isinstance(n, str) and NAME.fullmatch(n)


def value(x, context, validate=False):
    if isinstance(x, str) and x.startswith("$"):
        parts = x[1:].split(".")
        check(len(parts) <= 8 and all(validname(n) for n in parts), "reference")
        if parts[0] == "vars":
            check(len(parts) == 2 and parts[1] in context["vars"], "variable")
            return context["vars"][parts[1]]
        check(
            parts[0] in ("last", "results", "index") and (parts[0] != "results" or len(parts) >= 2),
            "scope",
        )
        if validate:
            return None
        for part in parts:
            if not isinstance(context, dict) or part not in context:
                raise LookupError("unknown fact: " + x)
            context = context[part]
        return context
    check(
        type(x) in (str, bool, int, float)
        and len(str(x)) < 1024
        and (type(x) is not float or math.isfinite(x)),
        "scalar",
    )
    return x


def condition(expr, ctx, validate=False):
    check(
        isinstance(expr, list) and len(expr) == 3 and isinstance(expr[1], str) and expr[1] in OPS,
        "condition",
    )
    a = value(expr[0], ctx, validate)
    b = value(expr[2], ctx, validate)
    if validate:
        return
    if expr[1] in ("eq", "ne") and type(a) is not type(b):
        return expr[1] == "ne"
    return OPS[expr[1]](a, b)


def order(steps):
    check(type(steps) is list and 0 < len(steps) <= 64, "steps")
    pending = {}
    for s in steps:
        check(type(s) is dict and validname(s.get("id")) and s["id"] not in pending, "step id")
        needs = s.get("needs", [])
        check(type(needs) is list and all(validname(n) for n in needs), "dependency")
        pending[s["id"]] = s
    done = []
    while pending:
        for name, s in pending.items():
            if set(s.get("needs", [])) <= set(done):
                break
        else:
            raise ValueError("missing or circular dependency")
        done.append(name)
        yield pending.pop(name)


def compile_plan(m, tools, library):
    check(
        type(m) is dict
        and set(m) <= {"schema", "id", "vars", "skills", "steps", "budget", "timeout"}
        and type(m.get("schema")) is int
        and m["schema"] == 2
        and validname(m.get("id")),
        "mission v2",
    )
    check(
        type(m.get("budget", 80)) is int
        and 1 <= m.get("budget", 80) <= 300
        and type(m.get("timeout", 60)) is int
        and 1 <= m.get("timeout", 60) <= 600,
        "budget",
    )
    variables = {}
    check(isinstance(m.get("vars", {}), dict), "vars")
    for name, item in m.get("vars", {}).items():
        check(
            validname(name)
            and isinstance(item, dict)
            and set(item) == {"type", "value"}
            and type(item["value"]) is TYPES.get(item["type"]),
            "typed variable",
        )
        val = item["value"]
        check(
            len(str(val)) <= 256 and (type(val) is not float or math.isfinite(val)), "variable size"
        )
        variables[name] = val
    ctx = {"vars": variables}
    skills = m.get("skills", {})
    check(
        type(skills) is dict
        and all(validname(k) for k in skills)
        and not set(skills) & set(library),
        "skill collision",
    )
    available = {**library, **skills}
    counter = [0]

    def expand(steps, prefix="", stack=()):
        tasks = []
        for s in order(steps):
            counter[0] += 1
            check(counter[0] <= 256 and len(stack) <= 6, "expansion limit")
            n = s["id"]
            common = {"id", "needs", "when", "repeat"}
            if "when" in s:
                condition(s["when"], ctx, True)
            times = s.get("repeat", 1)
            check(type(times) is int and 1 <= times <= 20, "repeat")
            kinds = set(s) & {"skill", "tool", "assert", "wait", "branch"}
            check(len(kinds) == 1, "one operation per step")
            kind = kinds.pop()
            extra = {
                "skill": set(),
                "tool": {"args", "before", "after", "fallback", "attempts", "timeout"},
                "wait": {"args", "until", "timeout", "attempts"},
                "assert": set(),
                "branch": {"then", "else"},
            }[kind]
            check(set(s) <= common | {kind} | extra, "unexpected field")
            spec = {**s, "kind": kind, "path": prefix + n}
            if kind == "skill":
                key = s["skill"]
                check(
                    validname(key) and key in available and key not in stack,
                    "unknown or recursive skill",
                )
                spec["body"] = expand(available[key], prefix + n + "/", stack + (key,))
            elif kind == "branch":
                condition(s["branch"], ctx, True)
                for side in ("then", "else"):
                    spec[side] = expand(s.get(side), prefix + n + "/" + side + "/", stack + ("",))
            elif kind == "assert":
                condition(s["assert"], ctx, True)
            else:
                fb = s.get("fallback", [])
                check(type(fb) is list and len(fb) <= 4, "fallback")
                choices = [s[kind]] + fb
                check(
                    all(type(x) is str and x in tools for x in choices)
                    and len(set(choices)) == len(choices),
                    "unknown tool",
                )
                check(
                    type(s.get("attempts", 1)) is int and 1 <= s.get("attempts", 1) <= 25,
                    "attempts",
                )
                check(
                    type(s.get("timeout", 10)) is int and 1 <= s.get("timeout", 10) <= 120,
                    "timeout",
                )
                for name in choices:
                    t = tools[name]
                    args = s.get("args", {})
                    check(
                        isinstance(args, dict) and set(args) == set(t.params), "arguments: " + name
                    )
                    for k, v in args.items():
                        result = value(v, ctx, True)
                        check(result is None or type(result) is t.params[k], "type: " + k)
                    check(
                        not t.write
                        or (
                            kind == "tool"
                            and "after" in s
                            and len(choices) == 1
                            and s.get("attempts", 1) == 1
                        ),
                        "write requires verification and one attempt",
                    )
                for key in ("before", "after", "until"):
                    if key in s:
                        condition(s[key], ctx, True)
                check(kind != "wait" or "until" in s, "wait predicate")
            tasks.append(spec)
        return tasks

    plan = expand(m.get("steps"))
    for key in skills:
        expand(skills[key], stack=(key,))
    return variables, plan

"""Single-writer runtime. An acknowledgement never substitutes for verification."""

import time
import uuid
from dataclasses import dataclass
from typing import Callable

from .learning import fingerprint
from .memory import encode
from .perception import Observation
from .planning import check, compile_plan, condition, value


class Pause(Exception):
    pass


class VerificationError(Exception):
    pass


class Budget(Exception):
    pass


@dataclass(frozen=True)
class Tool:
    params: dict
    call: Callable
    write: bool = False
    verify: Callable | None = None
    undo: Callable | None = None
    version: str = "1"
    matches: Callable | None = None
    scope: str | Callable | None = None

    def schema(self):
        doc = {
            "params": {k: v.__name__ for k, v in self.params.items()},
            "write": self.write,
            "version": self.version,
        }
        if self.scope:
            doc["scope"] = (
                self.scope
                if isinstance(self.scope, str)
                else getattr(self.scope, "__name__", "custom")
            )
        return doc


def category(exc):
    if isinstance(exc, PermissionError):
        return "permission"
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return "communication"
    if isinstance(exc, (LookupError, FileNotFoundError)):
        return "environment"
    if isinstance(exc, (VerificationError, Budget, ValueError)):
        return "planning"
    if isinstance(exc, OSError):
        return "tool"
    return "implementation"


class Engine:
    def __init__(
        self,
        memory,
        tools,
        allow=lambda name, args: False,
        stop=lambda: False,
        emit=lambda event: None,
    ):
        self.mem, self.tools, self.allow, self.stop, self.emit = memory, tools, allow, stop, emit

    def catalog(self):
        return {n: t.schema() for n, t in self.tools.items()}

    def scope_key(self, name, args):
        """Group writes whose observable state is superseded by the latest write in the group.

        Tools without an explicit scope keep strict per-call validation on resume, so undeclared
        tools never lose divergence checks. A shared scope is a tool-author contract that the
        latest write's verification covers the current state of that resource.
        """
        scope = self.tools[name].scope
        if callable(scope):
            scope = scope(args)
        if isinstance(scope, str) and scope.strip():
            return "scope:" + scope.strip()
        return "identity:" + name + ":" + encode(args)

    def run_goal(self, goal, planner, resume=None):
        proposal = planner.propose(goal, self.catalog())
        return self.run(proposal, resume)

    def run(self, m, resume=None):
        variables, plan = compile_plan(m, self.tools, self.mem.approved())
        sig = fingerprint(m, plan, self.catalog())
        rid = resume or uuid.uuid4().hex
        st = (
            self.mem.resume(rid, sig)
            if resume
            else dict(
                vars=variables,
                results={},
                last={},
                done=[],
                choices={},
                undo=[],
                budget=m.get("budget", 80),
                index=0,
            )
        )
        deadline = time.monotonic() + st.get("remaining", m.get("timeout", 60))
        pending_write = False

        def save(status):
            st["remaining"] = max(0, deadline - time.monotonic())
            self.mem.save(rid, m["id"], sig, status, st)

        def log(path, kind, tool="", detail=None, ms=0):
            self.mem.event(rid, path, kind, tool, detail, ms)
            self.emit(
                dict(run=rid, path=path, kind=kind, tool=tool, data=detail, count=len(st["done"]))
            )

        def guard():
            if time.monotonic() >= deadline:
                raise Budget("mission timeout")
            if self.stop():
                raise Pause()

        def charge():
            if st["budget"] <= 0:
                raise Budget("execution budget")
            st["budget"] -= 1

        def verify(t, args):
            obs = t.verify(**args)
            if not isinstance(obs, Observation) or obs.confidence < 0.8:
                raise VerificationError("missing independent observation")
            return obs

        def dispatch(s, path):
            nonlocal pending_write
            kind = s["kind"]
            if "before" in s and not condition(s["before"], st):
                raise VerificationError("precondition")
            args = {k: value(x, st) for k, x in s.get("args", {}).items()}
            choices = [s[kind]] + s.get("fallback", [])
            context = sig + ":" + s["path"]
            choices.sort(key=lambda name: -self.mem.strategy(context, name)[0])
            end = min(
                deadline,
                time.monotonic() + s.get("timeout", 45 if self.tools[choices[0]].write else 10),
            )
            trials = s.get("attempts", 10 if kind == "wait" else len(choices))
            if kind != "wait":
                trials = min(trials, len(choices))
            for attempt in range(trials):
                guard()
                charge()
                if time.monotonic() >= end:
                    raise TimeoutError(path)
                name = choices[attempt % len(choices)]
                t = self.tools[name]
                check(all(type(args[k]) is typ for k, typ in t.params.items()), "dynamic argument")
                if t.write:
                    if not t.verify:
                        raise PermissionError(name)
                    log(path, "authorization", name)
                    granted = self.allow(name, args)
                    log(path, "granted" if granted else "denied", name)
                    guard()
                    if not granted:
                        raise PermissionError(name)
                    if time.monotonic() >= end:
                        raise TimeoutError(path)
                start = time.monotonic()
                log(path, "dispatch", name, {"attempt": attempt + 1})
                try:
                    pending_write = t.write
                    output = t.call(**args)
                    if t.write:
                        st["undo"].append(
                            [
                                name,
                                args,
                                output,
                                s["after"],
                                st["index"],
                                self.scope_key(name, args),
                            ]
                        )
                        obs = verify(t, args)
                    else:
                        obs = output
                    if not isinstance(obs, Observation) or obs.confidence < 0.8:
                        raise VerificationError("insufficient confidence")
                    ms = (time.monotonic() - start) * 1000
                    doc = obs.document(st.get("observation"))
                    log(path, "observation", name, doc, ms)
                    if time.monotonic() >= end:
                        raise TimeoutError(path)
                    predicate = s.get("until", s.get("after"))
                    if t.write and t.matches and not t.matches(output, obs.facts):
                        raise VerificationError("effect")
                    if predicate and not condition(predicate, {**st, "last": obs.facts}):
                        raise VerificationError("condition not observed")
                    st.update(last=obs.facts, observation=doc)
                    st["results"][s["id"]] = obs.facts
                    self.mem.learn(context, name, True)
                    log(path, "verified", name, obs.facts, ms)
                    return
                except Exception as exc:
                    reason = category(exc)
                    self.mem.learn(context, name, False)
                    log(path, "failure", name, {"category": reason, "type": type(exc).__name__})
                    if (
                        t.write
                        or reason in ("permission", "implementation")
                        or attempt + 1 >= trials
                    ):
                        raise
                    if kind == "wait":
                        time.sleep(min(0.15, max(0, end - time.monotonic())))
                    log(path, "replan", name, reason)

        def execute(tasks, root="", parent_index=0):
            nonlocal pending_write
            for position, s in enumerate(tasks):
                for i in range(s.get("repeat", 1)):
                    path = root + s["id"] + "." + str(i)
                    if path in st["done"]:
                        continue
                    guard()
                    st["index"] = i if "repeat" in s else parent_index
                    if path not in st["choices"]:
                        charge()
                        take = "when" not in s or condition(s["when"], st)
                        if not take:
                            pick = "skip"
                        elif s["kind"] == "branch":
                            pick = "then" if condition(s["branch"], st) else "else"
                        else:
                            pick = s["kind"]
                        st["choices"][path] = pick
                    pick = st["choices"][path]
                    if pick == "skip":
                        log(path, "skipped")
                    elif pick in ("then", "else", "skill"):
                        execute(s["body" if pick == "skill" else pick], path + "/", st["index"])
                    elif pick == "assert":
                        if not condition(s["assert"], st):
                            raise VerificationError("assertion " + path)
                        log(path, "verified")
                    else:
                        dispatch(s, path)
                    st["done"].append(path)
                    save("running")
                    pending_write = False
                    if not root:
                        log(
                            path,
                            "checkpoint",
                            detail={
                                "percent": round(
                                    100 * (position + (i + 1) / s.get("repeat", 1)) / len(tasks)
                                )
                            },
                        )

        if resume:
            # Re-observe the latest write of each scope. Earlier writes in the same scope were
            # verified when they ran and were superseded by later verified writes on that state.
            checked = set()
            for entry in reversed(st["undo"]):
                name, args, receipt, predicate, index = entry[:5]
                key = entry[5] if len(entry) > 5 else "identity:" + name + ":" + encode(args)
                if key in checked:
                    continue
                checked.add(key)
                try:
                    obs = verify(self.tools[name], args)
                except VerificationError:
                    raise
                except Exception as exc:
                    raise VerificationError("checkpoint diverged") from exc
                if not condition(predicate, {**st, "last": obs.facts, "index": index}):
                    raise VerificationError("checkpoint diverged")
                matches = self.tools[name].matches
                if matches and not matches(receipt, obs.facts):
                    raise VerificationError("context diverged")
            self.mem.claim(rid, sig, st)
        else:
            save("running")
        try:
            execute(plan)
            status = "complete"
        except (Pause, KeyboardInterrupt):
            status = "uncertain" if pending_write else "paused"
        except Exception as exc:
            status = (
                "uncertain"
                if pending_write and isinstance(exc, (TimeoutError, ConnectionError))
                else "failed"
            )
            log("mission", "failed", detail={"category": category(exc), "error": str(exc)[:180]})
            for entry in reversed(st["undo"]):
                name, args, receipt = entry[0], entry[1], entry[2]
                try:
                    undo = self.tools[name].undo
                    if not undo:
                        raise RuntimeError("not reversible")
                    undo(receipt, **args)
                    log("mission", "rollback", name)
                except Exception as failure:
                    log("mission", "rollback_failed", name, type(failure).__name__)
        save(status)
        log("mission", status, detail=rid)
        return {"id": rid, "status": status, "state": st}

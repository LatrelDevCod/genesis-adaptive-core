"""Goal supervisor: plan, execute, verify, replan on failure and resume paused checkpoints."""

import hashlib
import inspect
import json
import time
import uuid

from .memory import encode
from .planner import AutoPlanner, UnsupportedGoal
from .planning import check, compile_plan

PLANNING_ERRORS = (ValueError, TypeError, KeyError, LookupError, RecursionError, OSError)
WORLD_SOURCES = {
    "desktop.observe": "desktop",
    "studio.discover": "studio",
    "project.inspect": "project",
    "project.build": "project",
    "project.test": "project",
    "oficina.inspect": "oficina",
    "oficina.seed": "oficina",
    "oficina.fix": "oficina",
    "oficina.test": "oficina",
    "lab.read": "lab",
    "lab.press": "lab",
}


def _propose(planner, goal, catalog, context):
    try:
        signature = inspect.signature(planner.propose)
        parameters = list(signature.parameters.values())
        positional = [
            p for p in parameters if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
        ]
        variadic = any(p.kind == p.VAR_POSITIONAL for p in parameters)
        keyword = any(p.name in ("context", "ctx") and p.kind == p.KEYWORD_ONLY for p in parameters)
    except (TypeError, ValueError):
        positional, variadic, keyword = [], False, False
    if variadic or len(positional) >= 3 or keyword:
        return planner.propose(goal, catalog, context)
    return planner.propose(goal, catalog)


class Agent:
    def __init__(self, engine, planner=None, world=None, max_attempts=3, emit=lambda e: None):
        check(type(max_attempts) is int and 1 <= max_attempts <= 5, "max_attempts")
        self.engine, self.planner, self.world = engine, planner, world
        self.max_attempts, self.emit = max_attempts, emit

    def _event(self, gid, kind, tool="", detail=None):
        self.engine.mem.event(gid, "goal", kind, tool, detail)
        self.emit(
            {
                "run": gid,
                "path": "goal",
                "kind": kind,
                "tool": tool,
                "data": detail,
                "count": 0,
            }
        )

    def _snapshot(self):
        if not self.world:
            return None
        try:
            return self.world.context()
        except Exception:
            return None

    @staticmethod
    def _world_needs(rationale):
        """Sources a planner declared it needs fresh before its proposal can be trusted."""
        needed = rationale.get("world") if isinstance(rationale, dict) else None
        if not isinstance(needed, (list, tuple)):
            return []
        return [s for s in needed if isinstance(s, str) and s.strip()]

    def _world_missing(self, needed):
        if not self.world or not needed:
            return []
        try:
            return self.world.missing(needed)
        except Exception:
            return []

    def _refresh_world(self, sources):
        try:
            report = self.world.refresh(self.engine.tools, sources)
        except Exception as exc:
            return {"error": type(exc).__name__}
        return report if isinstance(report, dict) else {}

    def _invalidate_world(self, rid):
        """A failed attempt may have changed a source after its last observation."""
        if not self.world or not hasattr(self.world, "invalidate"):
            return
        try:
            rows = self.engine.mem.db.execute(
                "SELECT DISTINCT tool FROM events WHERE run=? AND tool<>''", (rid,)
            ).fetchall()
            sources = sorted({WORLD_SOURCES[t] for (t,) in rows if t in WORLD_SOURCES})
            if sources:
                self.world.invalidate(sources)
        except Exception:
            pass

    def _learn_world(self, rid):
        """Feed the environment model only with independently verified observations."""
        if not self.world:
            return
        try:
            observations = {}
            rows = self.engine.mem.db.execute(
                "SELECT step,kind,tool,value FROM events WHERE run=? AND kind IN ('observation','verified') ORDER BY rowid",
                (rid,),
            ).fetchall()
            for step, kind, tool, value in rows:
                if not tool:
                    continue
                try:
                    data = json.loads(value) if value else {}
                except ValueError:
                    continue
                if kind == "observation" and isinstance(data, dict):
                    observations[(step, tool)] = data
                elif kind == "verified" and isinstance(data, dict):
                    source = WORLD_SOURCES.get(tool)
                    if source:
                        seen = observations.get((step, tool), {})
                        self.world.observe(
                            source,
                            facts=data,
                            confidence=seen.get("confidence", 1.0),
                        )
        except Exception:
            pass

    def _propose(self, goal, context):
        planner = self.planner or AutoPlanner()
        mission = _propose(planner, goal, self.engine.catalog(), context)
        check(isinstance(mission, dict), "plano não é um objeto JSON")
        _, plan = compile_plan(mission, self.engine.tools, self.engine.mem.approved())
        identity = hashlib.sha256(
            encode([mission, plan, self.engine.catalog()]).encode()
        ).hexdigest()
        rationale = getattr(planner, "last", None)
        if not isinstance(rationale, dict):
            rationale = None
        return mission, identity, rationale, len(plan)

    def _attempt(self, state, n, run, mission_id, status, **extra):
        row = {"n": n, "run": run, "mission_id": mission_id, "status": status}
        row.update(extra)
        state["attempts"].append(row)
        return row

    def _continue_after_failure(self, gid, state, failure, attempt_number):
        category = (failure or {}).get("category", "implementation")
        if category == "permission":
            return "denied"
        if attempt_number >= self.max_attempts:
            return "failed"
        self._event(
            gid,
            "replan",
            tool=(failure or {}).get("tool", ""),
            detail={
                "after_attempt": attempt_number,
                "category": category,
                "step": (failure or {}).get("step"),
                "next_attempt": attempt_number + 1,
            },
        )
        return None

    def achieve(self, goal="", resume=None):
        mem, engine = self.engine.mem, self.engine
        started = time.monotonic()
        status = None
        if resume:
            record = mem.goal_get(resume)
            if not record:
                raise ValueError("objetivo desconhecido")
            check(record["status"] == "paused", "objetivo não está pausado")
            gid, goal, state = resume, record["goal"], record["state"]
            current = state.get("current") or {}
            check(current.get("run") and current.get("mission"), "checkpoint de objetivo ausente")
            self._event(gid, "resume", detail={"run": current["run"]})
            t0 = time.monotonic()
            result = engine.run(current["mission"], current["run"])
            elapsed = round((time.monotonic() - t0) * 1000, 1)
            row = next(
                (a for a in reversed(state["attempts"]) if a.get("run") == result["id"]), None
            )
            if row is None:
                row = self._attempt(
                    state,
                    len(state["attempts"]) + 1,
                    result["id"],
                    current["mission"].get("id"),
                    result["status"],
                )
            row.update(status=result["status"], ms=round(row.get("ms", 0) + elapsed, 1))
            if result["status"] in ("complete", "paused"):
                self._learn_world(result["id"])
            if result["status"] == "failed":
                failure = mem.last_failure(result["id"])
                row["failure"] = failure
                self._invalidate_world(result["id"])
                status = self._continue_after_failure(gid, state, failure, len(state["attempts"]))
            else:
                row.pop("failure", None)
                status = result["status"]
        else:
            check(isinstance(goal, str) and 0 < len(goal.strip()) <= 2000, "objetivo")
            gid = uuid.uuid4().hex
            state = {"attempts": [], "current": None, "started": time.time()}
            self._event(gid, "goal", detail={"goal": goal.strip()[:200]})
            mem.goal_save(gid, goal.strip(), "running", state)
            status = None

        goal_text = goal.strip()
        while status is None and len(state["attempts"]) < self.max_attempts:
            n = len(state["attempts"]) + 1
            failures = [a["failure"] for a in state["attempts"] if a.get("failure")]
            context = {
                "attempt": n,
                "failures": failures,
                "approved": sorted(mem.approved()),
                "world": self._snapshot(),
                "previous": [
                    {k: a.get(k) for k in ("n", "status", "mission_id", "failure")}
                    for a in state["attempts"]
                ],
            }
            try:
                refreshed = set()
                while True:
                    mission, identity, rationale, steps = self._propose(goal_text, context)
                    needed = self._world_needs(rationale)
                    missing = [s for s in self._world_missing(needed) if s not in refreshed]
                    if not missing or len(refreshed) >= 8:
                        break
                    # Planning is side-effect free: refresh only the missing/stale sources with
                    # read-only probes, then let the planner decide again from fresh facts.
                    refreshed.update(missing)
                    report = self._refresh_world(missing)
                    self._event(
                        gid,
                        "world_refresh",
                        detail={"attempt": n, "sources": missing, "report": report},
                    )
                    context["world"] = self._snapshot()
            except UnsupportedGoal as exc:
                self._event(gid, "unplanned", detail={"attempt": n, "error": str(exc)[:200]})
                status = "unplanned"
                break
            except PLANNING_ERRORS as exc:
                key = (
                    "invalid:"
                    + hashlib.sha256(f"{type(exc).__name__}:{exc}".encode()).hexdigest()[:16]
                )
                if key in [a.get("fingerprint") for a in state["attempts"]]:
                    self._event(gid, "stalled", detail={"reason": "plano inválido repetido"})
                    status = "stalled"
                    break
                failure = {
                    "category": "planning",
                    "step": "plan",
                    "tool": "",
                    "type": type(exc).__name__,
                    "error": str(exc)[:180],
                }
                self._attempt(
                    state,
                    n,
                    None,
                    None,
                    "invalid_plan",
                    fingerprint=key,
                    failure=failure,
                    confidence=None,
                    ms=0,
                )
                self._event(
                    gid,
                    "plan_failed",
                    detail={"attempt": n, "type": type(exc).__name__, "error": str(exc)[:180]},
                )
                continue

            prior = [
                (a.get("fingerprint"), (a.get("failure") or {}).get("category"))
                for a in state["attempts"]
                if a.get("failure")
            ]
            same = [c for fp, c in prior if fp == identity]
            last_category = prior[-1][1] if prior else None
            if same and not (last_category == "communication" and len(same) < 2):
                self._event(
                    gid,
                    "stalled",
                    detail={
                        "reason": "plano repetido após falha",
                        "attempt": n,
                        "fingerprint": identity[:12],
                    },
                )
                status = "stalled"
                break
            confidence = rationale.get("confidence") if rationale else None
            self._event(
                gid,
                "plan",
                tool=mission.get("id", ""),
                detail={
                    "attempt": n,
                    "fingerprint": identity[:12],
                    "steps": steps,
                    "confidence": confidence,
                    "planner": (rationale or {}).get("planner"),
                    "operators": (rationale or {}).get("operators"),
                    "world": (rationale or {}).get("world"),
                    "environment": (rationale or {}).get("environment"),
                },
            )
            mem.goal_save(gid, goal_text, "running", state)
            t0 = time.monotonic()
            result = engine.run(mission)
            elapsed = round((time.monotonic() - t0) * 1000, 1)
            mem.mission_put(result["id"], mission)
            failure = mem.last_failure(result["id"]) if result["status"] == "failed" else None
            row = self._attempt(
                state,
                n,
                result["id"],
                mission.get("id"),
                result["status"],
                fingerprint=identity,
                confidence=confidence,
                ms=elapsed,
            )
            if failure:
                row["failure"] = failure
            if result["status"] in ("complete", "paused", "uncertain"):
                self._learn_world(result["id"])
            elif result["status"] == "failed":
                self._invalidate_world(result["id"])
            state["current"] = {"run": result["id"], "mission": mission}
            if result["status"] == "complete":
                status = "complete"
                break
            if result["status"] in ("paused", "uncertain"):
                status = result["status"]
                break
            status = self._continue_after_failure(gid, state, failure, n)

        if status is None:
            status = "failed"
        state["finished"] = time.time()
        mem.goal_save(gid, goal_text, status, state)
        total_ms = round((time.monotonic() - started) * 1000, 1)
        summary = {
            "id": gid,
            "goal": goal_text,
            "status": status,
            "confidence": (
                state["attempts"][-1].get("confidence")
                if status == "complete" and state["attempts"]
                else None
            ),
            "attempts": [
                {
                    k: a.get(k)
                    for k in ("n", "run", "mission_id", "status", "failure", "confidence", "ms")
                }
                for a in state["attempts"]
            ],
            "ms": total_ms,
        }
        self._event(
            gid,
            status,
            detail={
                "attempts": len(state["attempts"]),
                "ms": total_ms,
                "confidence": summary["confidence"],
            },
        )
        return summary

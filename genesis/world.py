"""Dynamic environment model built only from normalized, sourced observations."""

import time

from .perception import Observation

DEFAULT_TTL = 60.0
TTLS = {"desktop": 60.0, "studio": 30.0, "project": 120.0, "oficina": 30.0, "lab": 20.0}
REFRESH = {
    "desktop": "desktop.observe",
    "studio": "studio.discover",
    "project": "project.inspect",
    "oficina": "oficina.inspect",
}


class World:
    def __init__(self, memory, clock=time.time, ttls=None):
        self.mem, self.clock = memory, clock
        self.ttls = {**TTLS, **(ttls or {})}

    def observe(self, source, observation=None, facts=None, confidence=None):
        if isinstance(observation, Observation):
            facts, confidence = observation.facts, observation.confidence
        doc = {
            "source": source,
            "facts": facts,
            "confidence": float(confidence if confidence is not None else 1.0),
            "observed": self.clock(),
        }
        self.mem.world_set(source, doc)
        return doc

    def snapshot(self, now=None, ttl=None):
        now = self.clock() if now is None else now
        out = {}
        for source, doc in sorted(self.mem.world_all().items()):
            limit = self.ttls.get(source, DEFAULT_TTL) if ttl is None else ttl
            age = max(0.0, now - doc["observed"])
            stale = limit is not None and age > limit
            out[source] = {
                "facts": doc["facts"],
                "confidence": doc["confidence"],
                "age_s": round(age, 1),
                "status": "stale" if stale else "fresh",
            }
        return out

    def summary(self, now=None):
        snap = self.snapshot(now)
        return {
            "sources": {
                k: {"status": v["status"], "age_s": v["age_s"], "confidence": v["confidence"]}
                for k, v in snap.items()
            },
            "fresh": sorted(k for k, v in snap.items() if v["status"] == "fresh"),
            "stale": sorted(k for k, v in snap.items() if v["status"] == "stale"),
        }

    def missing(self, sources, now=None):
        snap = self.snapshot(now)
        return [s for s in sources if s not in snap or snap[s]["status"] != "fresh"]

    def context(self, now=None):
        """Summary plus facts of fresh sources only; stale facts never reach a decision."""
        now = self.clock() if now is None else now
        snap = self.snapshot(now)
        return {
            "sources": {
                k: {"status": v["status"], "age_s": v["age_s"], "confidence": v["confidence"]}
                for k, v in snap.items()
            },
            "fresh": sorted(k for k, v in snap.items() if v["status"] == "fresh"),
            "stale": sorted(k for k, v in snap.items() if v["status"] == "stale"),
            "facts": {k: v["facts"] for k, v in sorted(snap.items()) if v["status"] == "fresh"},
        }

    def invalidate(self, sources):
        """Forget observations whose source may have changed after a failed attempt."""
        removed = [s for s in sources if s in self.mem.world_all()]
        self.mem.world_del(removed)
        return removed

    def refresh(self, tools, sources=None):
        """Run read-only probes already present in the catalog. One failure never hides others."""
        report = {}
        for source in REFRESH if sources is None else sources:
            name = REFRESH.get(source)
            tool = tools.get(name) if name else None
            if not tool or tool.write:
                report[source] = {"status": "unavailable"}
                continue
            try:
                obs = tool.call()
                if not isinstance(obs, Observation):
                    raise TypeError("observation")
                if obs.confidence < 0.8:
                    report[source] = {"status": "uncertain", "confidence": obs.confidence}
                    continue
                doc = self.observe(source, obs)
                report[source] = {"status": "fresh", "confidence": doc["confidence"]}
            except Exception as exc:
                report[source] = {"status": "error", "error": type(exc).__name__}
        return report

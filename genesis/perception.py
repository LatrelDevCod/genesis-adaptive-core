"""Normalized, explicitly sourced observations and unambiguous selectors."""

import time
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Observation:
    source: str
    facts: dict
    confidence: float = 1.0

    def document(self, previous=None):
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence")
        old = previous["facts"] if previous else {}
        return dict(
            **asdict(self),
            time=time.time(),
            changes=sorted(
                k
                for k in old.keys() | self.facts.keys()
                if old.get(k) != self.facts.get(k) or (k in old) != (k in self.facts)
            ),
        )


def select(items, selector):
    if (
        not selector
        or not set(selector)
        <= dict.fromkeys(("id", "role", "name", "enabled", "app", "focused")).keys()
    ):
        raise ValueError("selector")
    hits = [
        item
        for item in items
        if all(item.get(k) == v for k, v in selector.items()) and not item.get("protected", False)
    ]
    if len(hits) != 1:
        raise LookupError("seletor ausente ou ambíguo")
    return hits[0]


def relative(bounds, u, v):
    if not (0 <= u <= 1 and 0 <= v <= 1 and bounds["width"] > 0 and bounds["height"] > 0):
        raise ValueError("outside bounds")
    return tuple(
        round(bounds[k] + a * (bounds[s] - 1))
        for k, a, s in [("x", u, "width"), ("y", v, "height")]
    )


class Cache:
    def __init__(self):
        self.values = {}
        self.hits = 0

    def read(self, key, ttl, fetch):
        if key in self.values and time.monotonic() - self.values[key][0] < ttl:
            self.hits += 1
            return self.values[key][1]
        result = fetch()
        self.values[key] = (time.monotonic(), result)
        return result

    def invalidate(self):
        self.values.clear()

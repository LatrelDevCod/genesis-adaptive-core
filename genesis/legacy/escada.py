"""Bounded continuation of validated first checkpoint, using actual W input only."""

import math
import time

from genesis.legacy import bridge as b
from genesis.legacy import percurso as p

# Exact checkpoint positions from audited RotaPipas.lua, version 0.31.0.
POINTS = ((-75.0, 0.44, -74.0), (-75.0, 9.0, -116.0), (-75.0, 24.0, -150.0))
MAX_PULSES = 12


def dist(d, point):
    return math.hypot(d["x"] - point[0], d["z"] - point[2])


def corridor(d, a, t):
    return (
        p.safe(d)
        and abs(d["x"] - t[0]) <= 5.5
        and t[2] - 6 <= d["z"] <= a[2] + 7
        and a[1] - 1 <= d["y"] <= t[1] + 9
        and d["started"] > 0
    )


def aligned(d, t):
    n = math.hypot(d["dx"], d["dz"])
    r = dist(d, t)
    return (
        n > 0.1
        and r > 0.1
        and ((t[0] - d["x"]) * d["dx"] + (t[2] - d["z"]) * d["dz"]) / (n * r) > 0.94
    )


def leg(c, r, sid, d, index):
    a, t = POINTS[index - 1], POINTS[index]
    if d["progress"] != index or not corridor(d, a, t) or dist(d, a) > 7:
        raise b.BridgeError("Inicio do trecho nao confirmado; sem input.")
    start = d["started"]
    deadline = time.monotonic() + 45
    for _ in range(MAX_PULSES):
        if (
            time.monotonic() >= deadline
            or not corridor(d, a, t)
            or not aligned(d, t)
            or d["progress"] != index
        ):
            raise b.BridgeError("Limite ou direcao do trecho divergente; sem novo input.")
        ms = int(max(200, min(600, (dist(d, t) - 2) / d["speed"] * 1000)))
        p.pulse(c, r, sid, ms)
        time.sleep(0.6)
        nxt = p.probe(c, r, sid)
        moved = math.hypot(nxt["x"] - d["x"], nxt["z"] - d["z"])
        if (
            not corridor(nxt, a, t)
            or nxt["started"] != start
            or moved < 0.8
            or moved > 24
            or dist(nxt, t) > dist(d, t) - 0.5
        ):
            raise b.BridgeError("Movimento, altura ou cronometro divergente; sem repetir.")
        r.event(
            "QA subida",
            "OK",
            f"Trecho {index + 1}: {moved:.2f} studs; altura {nxt['y']:.2f}; restante {dist(nxt, t):.2f}.",
        )
        if nxt["progress"] == index + 1:
            if dist(nxt, t) > 6 or not t[1] + 0.6 <= nxt["y"] <= t[1] + 8:
                raise b.BridgeError("Progresso sem posicao/altura esperadas; sem novo input.")
            r.event(
                "QA pipa " + str(index + 1),
                "OK",
                f"Progresso {index + 1}/10; altura {nxt['y']:.2f}; cronometro preservado.",
            )
            return nxt
        if nxt["progress"] != index:
            raise b.BridgeError("Progresso inesperado; sem novo input.")
        d = nxt
    raise b.BridgeError("Limite de pulsos do trecho atingido; sem novo input.")


def run(c, r, sid):
    from genesis.legacy import gameplay as g

    p.run(c, r, sid)
    d = p.probe(c, r, sid)
    for i in (1, 2):
        d = leg(c, r, sid, d, i)
        g.evidence(c, r, sid)
    r.event(
        "QA escada",
        "OK",
        "Primeiras tres pipas confirmadas por input real; nao testa volta completa nem premios.",
    )

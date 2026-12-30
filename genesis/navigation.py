"""Feedback controller for cardinal, ordered platform courses. Units are world units and ms."""

import math
from statistics import median


class UnsafePath(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise UnsafePath(message)


def gap(samples, step=0.25):
    """Identify the first discontinuity and the first stable landing at takeoff height."""
    require(len(samples) >= 4 and samples[0] is not None, "missing support")
    floor = samples[0]
    for i, y in enumerate(samples[1:], 1):
        if y is not None and abs(y - floor) <= 0.52:
            floor = y
            continue
        if y is not None and y > floor + 0.52:
            raise UnsafePath("obstacle")
        for j in range(i + 1, len(samples) - 4):
            if all(h is not None and abs(h - floor) < 0.45 for h in samples[j : j + 5]):
                return ((i - 1) * step, j * step)
        raise UnsafePath("landing not visible")
    return None


def jump_window(near, far, speed, impulse, gravity, sigma):
    require(
        0 < near < far
        and 6 <= speed <= 32
        and 25 <= impulse <= 80
        and 100 <= gravity <= 300
        and 0 <= sigma <= 0.85,
        "unknown physics",
    )
    reach = 2 * impulse * speed / gravity
    # Launch while moving. Keep a conservative reserve at BOTH edges.
    low = max(0.0, far + 0.55 + sigma - reach)
    high = near - 0.48 - sigma
    require(low <= high, "no feasible takeoff interval")
    run = (low + high) * 0.5
    return round(run * 1000 / speed), round(2000 * impulse / gravity + 105), (low, high)


AXES = {"D": ("x", 1), "A": ("x", -1), "W": ("z", -1), "S": ("z", 1)}


def plan(d, goals, memory):
    """Pure decision. Rebuild from observed position, never from the commanded displacement."""
    i = d["progress"]
    require(type(i) is int and 0 <= i < len(goals) and d["ground"], "unconfirmed state")
    target = goals[i]
    origin = goals[i - 1] if i else (d["x"], d["y"], d["z"])
    axis = "x" if abs(target[0] - origin[0]) > abs(target[2] - origin[2]) else "z"
    other = "x" if axis == "z" else "z"
    delta = {"x": target[0] - d["x"], "z": target[2] - d["z"]}
    # Recenter before a turn. A checkpoint is credited before its centre.
    centering = abs(delta[other]) > 0.92
    if centering:
        axis = other
    left = abs(delta[axis])
    require(left > 0.16, "target unverified at centre")
    key = next(k for k, (a, s) in AXES.items() if a == axis and s * delta[axis] > 0)
    scan = [None if v is False else v for v in d["floor"][key]]
    scan = scan[: min(len(scan), math.ceil(left * 4) + 1)]
    require(
        len(scan) >= 4 and len(scan) >= min(49, math.ceil(left * 4) + 1), "insufficient samples"
    )
    edges = gap(scan)
    speed = d["speed"]
    require(6 <= speed <= 32, "unexpected speed")
    history = memory.get("speeds", [])
    estimate = min(speed * 1.06, max(speed * 0.86, median(history + [speed])))
    spread = median([abs(x - estimate) for x in history] + [0.15])
    sigma = 0.14 + min(0.45, spread * 0.12)
    if edges:
        near, far = edges
        require(not centering, "unsupported alignment")
        if near <= 4.6:
            run, flight, window = jump_window(near, far, speed, d["impulse"], d["gravity"], sigma)
            require(
                0 <= run <= 380
                and 300 <= flight <= 850
                and (run + flight) * speed / 1000 + sigma < min(left + 2, (len(scan) - 1) / 4 + 1),
                "short landing",
            )
            return dict(kind="jump", key=key, ms=flight, lead=run, window=window)
        left = min(left, near - 3.22)
    else:
        left = left if centering else max(0.6, left - 1.6)
    ms = round(1000 * left / estimate)
    return dict(
        kind="align" if centering else "walk",
        key=key,
        ms=max(55, min(ms, 350 if centering else 730)),
    )


def feedback(memory, prev, action, current):
    axis, sign = AXES[action["key"]]
    distance = (current[axis] - prev[axis]) * sign
    if distance < 0.22:
        memory["stuck"] = memory.get("stuck", 0) + 1
        require(memory["stuck"] <= 1, "no progress")
    else:
        memory["stuck"] = 0
    require(
        distance <= 22
        and abs(current["z" if axis == "x" else "x"] - prev["z" if axis == "x" else "x"]) < 2,
        "unexplained displacement",
    )
    if action["kind"] == "walk" and action["ms"] >= 225 and distance > 0:
        observed = distance * 1000 / action["ms"]
        if 0.6 * prev["speed"] < observed < 1.4 * prev["speed"]:
            memory["speeds"] = (memory.get("speeds", []) + [observed])[-9:]
    if action["kind"] == "jump":
        require(
            distance > action["window"][0] + 1 and current["y"] > prev["y"] - 1,
            "landing unverified",
        )
    return distance

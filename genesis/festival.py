"""Adapter for two real laps. No source edits, warps, remote calls or profile writes."""

import argparse
import json
import math
import time
from pathlib import Path

from genesis.legacy import chegada, gameplay

from .connect import connect
from .navigation import feedback, plan, require
from .studio import Studio

PROBE = Path(__file__).with_name("probe.lua").read_text(encoding="utf8")

BUTTONS = {"start": gameplay.START, "repeat": gameplay.REPEAT}
FIELDS = (
    "x",
    "y",
    "z",
    "speed",
    "progress",
    "cash",
    "kites",
    "best",
    "pendant",
    "started",
    "racing",
    "visible",
)


def decide(state, d):
    state["ticks"] = state.get("ticks", 0) + 1
    require(state["ticks"] <= 145, "tick budget")
    if not d or not d.get("ready") or not d.get("ground"):
        state["waits"] = state.get("waits", 0) + 1
        require(state["waits"] <= 10, "observation timeout")
        return dict(kind="wait")
    state["waits"] = 0
    goals = state.setdefault("goals", d["goals"])
    require(
        d["safe"]
        and d["job"] == ""
        and d["goals"] == goals
        and len(goals) == 10
        and all(len(q) == 3 and all(math.isfinite(x) and abs(x) < 2000 for x in q) for q in goals),
        "invalid context",
    )
    phase = state.get("phase", "menu")
    if phase == "menu":
        require(
            d["menu"] and not d["racing"] and not d["visible"] and d["kites"] == 0, "initial menu"
        )
        state.update(phase="start", initial={k: d[k] for k in FIELDS}, laps=[])
        return dict(kind="start")
    if phase in ("start", "repeat"):
        require(
            all(d[k] == state["initial"][k] for k in ("cash", "kites", "best", "pendant")),
            "unexpected reward",
        )
        if not d["racing"] or d["visible"] or d["camera"] != "Custom":
            state["transition"] = state.get("transition", 0) + 1
            require(state["transition"] <= 6, "transition failed, no repeated click")
            return dict(kind="wait")
        require(
            d["progress"] == 0
            and d["started"] == 0
            and not d["menu"]
            and 5 < math.hypot(d["x"] - goals[0][0], d["z"] - goals[0][2]) < 25,
            "restart not verified",
        )
        state.update(phase="run", transition=0, prev=None)
    require(
        d["customized"] and d["camera"] == "Custom" and abs(d["dx"]) < 0.08 and d["dz"] < -0.85,
        "camera/focus",
    )
    prev = state.get("prev")
    if not d["racing"]:
        end = goals[-1]
        require(
            prev
            and prev["progress"] == 9
            and d["progress"] == d["started"] == 0
            and math.hypot(d["x"] - end[0], d["z"] - end[2]) <= 5.3
            and 0.4 < d["y"] - end[1] < 8,
            "finish outside target",
        )
        if not chegada.reward(state["initial"], d):
            state["settle"] = state.get("settle", 0) + 1
            require(state["settle"] <= 4, "unconfirmed reward")
            return dict(kind="wait")
        snapshot = {k: d[k] for k in FIELDS}
        state["laps"].append(snapshot)
        state.update(initial=snapshot, phase="repeat", settle=0)
        return dict(kind="done" if len(state["laps"]) == 2 else "repeat")
    require(d["progress"] in range(10) and not d["visible"] and not d["menu"], "race status")
    if prev:
        require(
            d["progress"] in (prev["progress"], prev["progress"] + 1)
            and (not prev["started"] or prev["started"] == d["started"]),
            "progress/timer",
        )
        if prev["progress"] != d["progress"]:
            point = goals[d["progress"] - 1]
            require(
                math.hypot(point[0] - d["x"], point[2] - d["z"]) <= 6.8, "position inconsistent"
            )
        feedback(state, prev, state["action"], d)
    move = plan(d, goals, state)
    state.update(prev={k: d[k] for k in FIELDS}, action=move)
    return move


def actions(move):
    key = move["key"]
    result = [dict(action="keyDown", key_code=key)]
    if move.get("lead"):
        result.append(dict(action="wait", wait_time_ms=move["lead"]))
    ms = move["ms"]
    if move["kind"] == "jump":
        result.extend(
            [
                dict(action="keyDown", key_code="Space"),
                dict(action="wait", wait_time_ms=90),
                dict(action="keyUp", key_code="Space"),
            ]
        )
        ms -= 90
    return result + [dict(action="wait", wait_time_ms=ms), dict(action="keyUp", key_code=key)]


class Driver:
    def __init__(self):
        self.state = {}
        self.log = []

    def step(self, d):
        row = {k: d.get(k) for k in FIELDS}
        row["time"] = time.time()
        self.log.append(row)
        move = decide(self.state, d)
        row["decision"] = move
        if "key" in move:
            return dict(tool="user_keyboard_input", actions=actions(move))
        if move["kind"] in BUTTONS:
            return dict(
                tool="user_mouse_input",
                actions=[
                    dict(
                        action="mouseButtonClick",
                        mouse_button="left",
                        instance_path=BUTTONS[move["kind"]],
                    )
                ],
            )
        return move


def run(stop=lambda: False, emit=print):
    driver = Driver()
    from .paths import DATA

    output = DATA / "reports"
    output.mkdir(parents=True, exist_ok=True)
    trace = output / ("festival-" + str(time.time_ns()) + ".json")
    with connect("roblox") as c:
        studio = Studio(c, race=True)
        try:
            with studio.play(stop):
                expiry = time.monotonic() + 375
                while True:
                    require(not stop() and time.monotonic() < expiry, "cancelled or timed out")
                    studio.verify("Play")
                    response = studio.call(
                        "execute_luau", datamodel_type="Client", code=PROBE, timeout=15
                    )
                    values = [e["text"] for e in response["content"] if e.get("type") == "text"]
                    require(
                        len(values) == 1
                        and (values[0] == "WAIT" or values[0].startswith("GENESIS:")),
                        "ambiguous probe",
                    )
                    d = {} if values[0] == "WAIT" else json.loads(values[0][8:])
                    move = driver.step(d)
                    emit(str(driver.log[-1]))
                    if move.get("kind") == "done":
                        break
                    if move.get("tool"):
                        studio.verify("Play")
                        require(not stop(), "cancelled")
                        studio.call(move["tool"], datamodel_type="Client", actions=move["actions"])
                    time.sleep(0.4)
        finally:
            trace.write_text(json.dumps(driver.log, indent=2), encoding="utf8")
        return driver.state["laps"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local-play", action="store_true")
    if (
        parser.parse_args().local_play
        and input(
            "Cópia local salva, sem Team Create e sem APIs. Digite JOGAR para autorizar duas voltas: "
        )
        == "JOGAR"
    ):
        print(run())

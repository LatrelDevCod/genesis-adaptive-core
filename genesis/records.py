"""Read-only adapter for bounded, local JSON tables. Never returns the raw rows."""

import math
import os
from statistics import mean, median

from .perception import Observation
from .planning import check, load, validname


def summarize(source, table, field, where, equals):
    from .paths import DATA
    from .paths import ROOT as base

    check(validname(source), "dataset id")
    if source == "studio":
        file = base / "datasets/studio.json"
    else:
        file = (base if source == "tempos" else DATA) / "datasets" / (source + ".json")
    # Python 3.13 added os.path.isreserved on Windows. Path.is_reserved was removed in 3.15.
    reserved = (
        os.path.isreserved(file)
        if hasattr(os.path, "isreserved")
        else (os.name == "nt" and file.is_reserved())
    )
    if reserved or file.resolve() != file or file.is_symlink():
        raise PermissionError("unexpected path")

    def pick(obj, path):
        if not path:
            return obj
        parts = path.split(".")
        check(len(parts) <= 6 and all(validname(p) for p in parts), "field")
        for key in parts:
            if not isinstance(obj, dict) or key not in obj:
                raise LookupError("missing field")
            obj = obj[key]
        return obj

    rows = pick(load(file), table)
    check(isinstance(rows, list) and 0 < len(rows) <= 4096, "table")
    values = []
    for row in rows:
        if where and pick(row, where) != equals:
            continue
        v = pick(row, field)
        check(type(v) in (float, int) and abs(v) <= 10**12 and math.isfinite(v), "numeric field")
        values.append(v)
    check(values, "no matches")
    return Observation(
        "JSON.local",
        dict(
            count=len(values),
            minimum=min(values),
            maximum=max(values),
            total=sum(values),
            mean=mean(values),
            median=median(values),
            delta=values[-1] - values[0],
        ),
    )

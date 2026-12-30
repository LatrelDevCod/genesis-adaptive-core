"""Bounded search for pure transformations. No external effects or executable task content."""

import json
import time
from collections import deque
from hashlib import sha256

from .memory import encode
from .planning import check

OPS = {
    str: {
        "trim": str.strip,
        "lower": str.lower,
        "upper": str.upper,
        "dash": lambda x: x.replace(" ", "-"),
        "underscore": lambda x: x.replace(" ", "_"),
        "collapse": lambda x: " ".join(x.split()),
        "letters": lambda x: "".join(c for c in x if c.isalpha()),
        "digits": lambda x: "".join(c for c in x if c.isdecimal()),
        "reverse": lambda x: x[::-1],
        "length": len,
    },
    tuple: {
        "positive": lambda x: tuple(i for i in x if i > 0),
        "even": lambda x: tuple(i for i in x if i % 2 == 0),
        "odd": lambda x: tuple(i for i in x if i % 2),
        "absolute": lambda x: tuple(map(abs, x)),
        "unique": lambda x: tuple(dict.fromkeys(x)),
        "sort": lambda x: tuple(sorted(x)),
        "reverse": lambda x: x[::-1],
        "sum": sum,
        "length": len,
    },
    int: {"negate": lambda x: -x, "absolute": abs, "double": lambda x: 2 * x},
}
PROBES = {
    str: ("  Rd  M1-ç ", "AN_3 z", "aA_0", "B3 (x)  C "),
    tuple: ((2, -2, 2, 0, -7, 1, 4, 3), (-5, -1, -1, 0, 3, 6), (8, 6, 2, 4, 6), ()),
    int: (-5, 0, 2, 13),
}


def normalize(x):
    if type(x) is str and len(x) <= 256:
        return x
    if type(x) is int and abs(x) <= 10**9:
        return x
    if type(x) is list and len(x) <= 64 and all(type(i) is int and abs(i) <= 10**6 for i in x):
        return tuple(x)
    raise ValueError("Use texto, inteiro ou lista curta de inteiros.")


def apply(ops, x):
    check(isinstance(ops, list) and len(ops) <= 4, "invalid recipe")
    v = normalize(x)
    for op in ops:
        check(type(op) is str and op in OPS[type(v)], "invalid operator")
        v = OPS[type(v)][op](v)
    return list(v) if type(v) is tuple else v


def pairs(examples):
    check(type(examples) is list and 3 <= len(examples) <= 16, "3 a 16 exemplos")
    seen = {}
    for pair in examples:
        check(type(pair) is list and len(pair) == 2, "formato [entrada, saída]")
        x, y = map(normalize, pair)
        check(x not in seen or seen[x] == y, "exemplos contraditórios")
        seen[x] = y
    check(
        len(seen) >= 3
        and len({type(x) for x in seen}) == 1
        and len({type(y) for y in seen.values()}) == 1,
        "use pelo menos 3 entradas distintas do mesmo tipo",
    )
    return tuple(seen), tuple(seen.values())


def infer(examples, budget=12000):
    inputs, outputs = pairs(examples)
    probes = PROBES[type(inputs[0])]
    start = inputs + probes
    seen = {start}
    q = deque([(start, [])])
    tested = 0
    answer = None
    witness = None
    while q:
        values, ops = q.popleft()
        if answer is not None and len(ops) > len(answer):
            break
        if values[: len(inputs)] == outputs:
            if answer is not None:
                idx = next(i for i, (a, b) in enumerate(zip(witness, values)) if a != b)
                return {
                    "status": "ambiguous",
                    "tested": tested,
                    "reason": "Várias regras mínimas. Acrescente um exemplo que diferencie as saídas.",
                    "suggested_input": start[idx],
                    "possible_outputs": [witness[idx], values[idx]],
                }
            answer = ops
            witness = values
            continue
        if len(ops) == 4 or answer is not None:
            continue
        for op, fn in OPS[type(values[0])].items():
            if tested >= budget:
                return {"status": "budget", "tested": tested}
            tested += 1
            nxt = tuple(fn(v) for v in values)
            if nxt in seen:
                continue
            seen.add(nxt)
            q.append((nxt, ops + [op]))
    if answer is None:
        return {"status": "unsolved", "tested": tested}
    return {"status": "candidate", "tested": tested, "ops": answer}


def learn(memory, examples):
    inputs, outputs = pairs(examples)
    key = sha256(encode(["ops-1", examples]).encode()).hexdigest()
    db = memory.db
    db.execute("""CREATE TABLE IF NOT EXISTS candidates(
           id TEXT PRIMARY KEY,body TEXT,updated REAL)""")
    row = db.execute("SELECT body,updated FROM candidates WHERE id=?", (key,)).fetchone()
    if row and time.time() - row[1] < 30 * 86400:
        ops = json.loads(row[0])
        if all(apply(ops, x) == y for x, y in examples):
            return {"status": "candidate", "ops": ops, "tested": 0, "reused": True}
    result = infer(examples)
    if result["status"] == "candidate":
        with db:
            db.execute(
                "INSERT OR REPLACE INTO candidates VALUES(?,?,?)",
                (key, encode(result["ops"]), time.time()),
            )
    return dict(result, reused=False)


def experiment(memory, data):
    check(type(data) is dict and set(data) == {"examples", "inputs"}, "esperado examples e inputs")
    queries = data["inputs"]
    check(type(queries) is list and 1 <= len(queries) <= 64, "entradas de previsão")
    result = learn(memory, data["examples"])
    if result["status"] == "candidate":
        kind = type(normalize(data["examples"][0][0]))
        check(all(type(normalize(x)) is kind for x in queries), "tipo de entrada")
        result["predictions"] = [apply(result["ops"], x) for x in queries]
    return result

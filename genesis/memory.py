"""One local SQLite file per installation. No raw desktop data."""

import json
import sqlite3
import time


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class Memory:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,mission TEXT,signature TEXT,
          status TEXT,snapshot TEXT,updated REAL);
        CREATE TABLE IF NOT EXISTS events(run TEXT,step TEXT,kind TEXT,tool TEXT,
          value TEXT,latency_ms REAL,created REAL);
        CREATE TABLE IF NOT EXISTS strategies(context TEXT,tool TEXT,wins INTEGER,
          losses INTEGER,updated REAL,PRIMARY KEY(context,tool));
        CREATE TABLE IF NOT EXISTS skills(name TEXT PRIMARY KEY,body TEXT,status TEXT,updated REAL);
        """)

    def save(self, rid, mission, sig, status, state):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO runs VALUES(?,?,?,?,?,?)",
                (rid, mission, sig, status, encode(state), time.time()),
            )

    def resume(self, rid, sig):
        row = self.db.execute(
            "SELECT signature,status,snapshot FROM runs WHERE id=?", (rid,)
        ).fetchone()
        if not row or row[0] != sig or row[1] != "paused":
            raise ValueError("checkpoint incompatível ou encerrado")
        return json.loads(row[2])

    def claim(self, rid, sig, state):
        with self.db:
            n = self.db.execute(
                """UPDATE runs SET status='running' WHERE id=? AND signature=?
                                  AND status='paused' AND snapshot=?""",
                (rid, sig, encode(state)),
            ).rowcount
            if n != 1:
                raise ValueError("checkpoint já utilizado")

    def event(self, rid, step, kind, tool="", value=None, ms=0):
        with self.db:
            self.db.execute(
                "INSERT INTO events VALUES(?,?,?,?,?,?,?)",
                (rid, step, kind, tool, encode(value), ms, time.time()),
            )

    def learn(self, context, tool, won):
        with self.db:
            self.db.execute(
                """INSERT INTO strategies VALUES(?,?,?,?,?)
                ON CONFLICT(context,tool) DO UPDATE SET wins=wins+excluded.wins,
                losses=losses+excluded.losses,updated=excluded.updated""",
                (context, tool, int(won), int(not won), time.time()),
            )

    def strategy(self, ctx, tool):
        row = self.db.execute(
            "SELECT wins,losses,updated FROM strategies WHERE context=? AND tool=?", (ctx, tool)
        ).fetchone()
        if not row:
            return 0.5, "hypothesis"
        wins, losses, stamp = row
        if time.time() - stamp > 30 * 86400:
            return 0.5, "stale"
        return (wins + 1) / (wins + losses + 2), "verified" if wins > losses else "hypothesis"

    def propose(self, name, steps):
        with self.db:
            self.db.execute(
                "INSERT INTO skills VALUES(?,?,?,?)", (name, encode(steps), "pending", time.time())
            )

    def review(self, name, body):
        with self.db:
            if (
                self.db.execute(
                    "UPDATE skills SET status='approved' WHERE name=? AND body=?",
                    (name, encode(body)),
                ).rowcount
                != 1
            ):
                raise ValueError("proposta ausente ou alterada")

    def approved(self):
        return {
            name: json.loads(body)
            for name, body in self.db.execute(
                "SELECT name,body FROM skills WHERE status='approved'"
            )
        }

    def history(self, limit=20):
        return self.db.execute(
            "SELECT id,mission,status FROM runs ORDER BY updated DESC LIMIT ?", (limit,)
        ).fetchall()

    def close(self):
        self.db.close()

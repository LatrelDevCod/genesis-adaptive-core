"""Read-only packaged examples and a separate, user-owned workspace."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "data"
DATA = Path(os.environ.get("GENESIS_HOME") or Path.home() / ".genesis").expanduser().resolve()
DB = DATA / "genesis.sqlite3"


def prepare():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    return DATA


def bundled():
    return {p.stem.split("_", 1)[1]: p for p in sorted((ROOT / "missions").glob("*.json"))}

"""Check the Git index for release hygiene, without printing matched content."""

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def audit():
    names = [x.decode("utf8") for x in git("ls-files", "-z").split(b"\0") if x]
    if not names:
        raise RuntimeError("Empty index")
    errors = []
    sensitive = re.compile(
        r"(?i)(?:[A-Z]:[\\/]Users[\\/]|/hom[e]/[^/\s]+/|/User[s]/[^/\s]+/|gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[\w]{30,}|sk-[a-z0-9_-]{25,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----)"
    )
    for name in names:
        file = Path(name)
        if (
            file.suffix.lower()
            in {
                ".sqlite3",
                ".db",
                ".log",
                ".png",
                ".rbxl",
                ".rbxlx",
                ".zip",
                ".pem",
                ".key",
                ".token",
                ".exe",
                ".dll",
                ".pyc",
            }
            or file.name.startswith(".env")
            or set(file.parts) & {"sandbox", "evidence", "reports", "__pycache__", "backups_locais"}
        ):
            errors.append((name, "local artifact"))
            continue
        data = git("show", ":" + name)
        if len(data) > 512000 or b"\0" in data:
            errors.append((name, "size or binary"))
            continue
        text = data.decode("utf8")
        if sensitive.search(text):
            errors.append((name, "potential private data"))
        if file.suffix == ".md":
            for href in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
                href = unquote(href.split("#", 1)[0])
                if not href or href.startswith(("https://", "http://")):
                    continue
                target = os.path.normpath(str(file.parent / href)).replace(os.sep, "/")
                if target not in names:
                    errors.append((name, "broken local link " + target))
    for f, msg in errors:
        print(f, msg, file=sys.stderr)
    print(f"Reviewed {len(names)} indexed paths, {len(errors)} issue(s)")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(audit())

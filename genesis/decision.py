"""One-step interface for hosts which already maintain their own Studio MCP session.
Reads one snapshot on stdin, returns only a bounded recommendation. No MCP access.
"""

import json
import sys

from .festival import Driver
from .navigation import UnsafePath


def main():
    driver = Driver()
    data = json.loads(sys.stdin.read())
    driver.state = data["state"]
    try:
        move = driver.step(data["snapshot"])
    except (UnsafePath, ValueError, KeyError, TypeError, IndexError) as e:
        move = {"kind": "abort", "reason": str(e)}
    print(json.dumps([move, driver.state, driver.log[-1]], separators=(",", ":")))


if __name__ == "__main__":
    main()

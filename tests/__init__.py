"""Tests use a private data directory and synthetic fixtures."""

import atexit
import os
import tempfile

_home = tempfile.TemporaryDirectory(prefix="genesis-test-")
atexit.register(_home.cleanup)
os.environ["GENESIS_HOME"] = _home.name

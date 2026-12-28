"""Request shutdown of one operator-owned smoke session. Never signal a PID."""

import os
import re
import sys
from pathlib import Path

name = sys.argv[1]
if not re.fullmatch("tsr06-[a-z0-9_]{8}", name):
    sys.exit("Pass the handle printed by the smoke command.")
folder = Path("/tmp") / name
if (
    folder.is_symlink()
    or not (folder / "grant.sock").is_socket()
    or folder.stat().st_uid != os.getuid()
    or folder.stat().st_mode & 0o077
):
    sys.exit("No active private launch.")
(folder / "stop").touch(exist_ok=False)

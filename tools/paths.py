"""Where the RPCS3 game copy (extract/) and the git-ignored work files (work/) are.

extract/ and work/ are junctions in the project folder (docs/STATUS.md, "Resuming on the Windows GPU PC"). Some
processes refuse to follow junctions made without admin rights ("untrusted mount point"), so the junction's
target is read and used directly. BN3_EXTRACT / BN3_WORK override both.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _resolve(name):
    env = os.environ.get("BN3_" + name.upper())
    if env: return Path(env)
    p = ROOT / name
    try:
        t = os.readlink(p)  # reads a junction/symlink without traversing it
    except OSError:
        return p  # a normal folder (e.g. the Mac layout)
    for prefix in ("\\\\?\\", "\\??\\"):
        if t.startswith(prefix): t = t[len(prefix):]
    return Path(t)


EXTRACT = _resolve("extract")
WORK = _resolve("work")
USRDIR = EXTRACT / "PS3_GAME" / "USRDIR"
BUILD = ROOT / "build"

if __name__ == "__main__":
    for k in ("ROOT", "EXTRACT", "WORK", "USRDIR", "BUILD"):
        v = globals()[k]; print(f"{k:8s} {v}  ({'ok' if v.exists() else 'MISSING'})")

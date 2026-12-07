"""Join files that the PC package had to cut into pieces (make_pc_package.py).

A file too big for one Telegram part (the history database can be) arrives as
<name>.piece1of2, <name>.piece2of2 ... in different part zips. Unzipped into
one folder, START_DASHBOARD.bat runs this before the dashboard opens: when
every piece is there it writes <name> and deletes the pieces. Standard library
only, so it works before the Python environment is built.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIECE = re.compile(r"^(?P<name>.+)\.piece(?P<index>\d+)of(?P<count>\d+)$")


def join(root: Path = ROOT) -> list[str]:
    groups: dict[Path, dict[int, Path]] = {}
    counts: dict[Path, int] = {}
    for path in root.rglob("*.piece*of*"):
        if ".venv" in path.parts or ".git" in path.parts:
            continue
        match = PIECE.match(path.name)
        if not match:
            continue
        target = path.with_name(match["name"])
        groups.setdefault(target, {})[int(match["index"])] = path
        counts[target] = int(match["count"])
    joined = []
    for target, pieces in groups.items():
        count = counts[target]
        if sorted(pieces) != list(range(1, count + 1)):
            missing = sorted(set(range(1, count + 1)) - set(pieces))
            print(f"{target.name}: piece(s) {missing} of {count} not here yet; unzip every part into this folder.")
            continue
        temp = target.with_name(target.name + ".joining")
        with temp.open("wb") as out:
            for index in range(1, count + 1):
                out.write(pieces[index].read_bytes())
        temp.replace(target)
        for piece in pieces.values():
            piece.unlink()
        joined.append(str(target.relative_to(root)))
        print(f"Joined {target.relative_to(root)} from {count} pieces.")
    return joined


if __name__ == "__main__":
    join(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT)

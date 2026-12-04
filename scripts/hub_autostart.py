"""Start the Bot Hub by itself when this Windows user signs in.

    python scripts/hub_autostart.py           # turn on
    python scripts/hub_autostart.py --remove  # turn off

It puts a shortcut "Story Bot Hub" in the user's Startup folder. At sign-in the
shortcut runs hub.py with pythonw (no black window) and --start-all: every bot's
dashboard starts in the background and the browser opens the hub at
http://127.0.0.1:8100. Double-clicking START_HUB.bat later just opens the page
when the hub is already running.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "Story Bot Hub.lnk"


def startup_folder() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def install() -> Path:
    pythonw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.is_file():
        raise SystemExit("No .venv/Scripts/pythonw.exe: run START_DASHBOARD.bat once first.")
    link = startup_folder() / NAME
    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
        "$s.TargetPath=$env:TGT;$s.Arguments=$env:ARGS;$s.WorkingDirectory=$env:WD;"
        "$s.Description='Story Bot Hub: starts every bot dashboard at sign-in';$s.WindowStyle=7;$s.Save()"
    )
    env = dict(os.environ, LNK=str(link), TGT=str(pythonw), ARGS=f'"{ROOT / "hub.py"}" --start-all', WD=str(ROOT))
    subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   env=env, check=True)
    return link


def remove() -> bool:
    link = startup_folder() / NAME
    if link.exists():
        link.unlink()
        return True
    return False


if __name__ == "__main__":
    if "--remove" in sys.argv:
        print("Removed: the hub no longer starts at sign-in." if remove() else "It was not set to start at sign-in.")
    else:
        print(f"On: the Bot Hub starts at sign-in ({install()}).")

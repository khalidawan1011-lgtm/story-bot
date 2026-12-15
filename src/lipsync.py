"""Real lip sync for the drawn and 3D characters (Rhubarb Lip Sync, MIT licence).

Rhubarb listens to the narration and returns mouth shapes with times:

    X rest   A closed (M, B, P)   B slightly open   C open   D wide open
    E rounded (O)   F puckered (OO, W)   G teeth on lip (F, V)   H tongue (L)

The Remotion scenes (stick/StickStory.tsx, why3d/Character.tsx) use them for
any character that is talking instead of a mouth that flaps on a timer. The
program (about 90 MB) is downloaded once into tools/rhubarb/. Off with
ENABLE_LIPSYNC=false; if anything fails the mouths flap as before.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import zipfile
from pathlib import Path

from .config import settings

VERSION = "1.14.0"
TOOLS = settings.root / "tools" / "rhubarb"


def enabled() -> bool:
    return os.getenv("ENABLE_LIPSYNC", "true").strip().lower() not in ("false", "0", "off", "no")


def _asset() -> str:
    system = platform.system()
    name = {"Windows": "Windows", "Darwin": "macOS"}.get(system, "Linux")
    return f"Rhubarb-Lip-Sync-{VERSION}-{name}"


def rhubarb_bin() -> Path | None:
    """The rhubarb program: RHUBARB_BIN, an earlier download, or a fresh download."""
    own = os.getenv("RHUBARB_BIN", "").strip()
    if own and Path(own).exists():
        return Path(own)
    exe = "rhubarb.exe" if platform.system() == "Windows" else "rhubarb"
    found = next(iter(sorted(TOOLS.glob(f"**/{exe}"))), None)
    if found:
        return found
    url = f"https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v{VERSION}/{_asset()}.zip"
    try:
        import requests

        TOOLS.mkdir(parents=True, exist_ok=True)
        archive = TOOLS / f"{_asset()}.zip"
        with requests.get(url, stream=True, timeout=120) as reply:
            reply.raise_for_status()
            with archive.open("wb") as handle:
                for block in reply.iter_content(1 << 20):
                    handle.write(block)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(TOOLS)
        archive.unlink(missing_ok=True)
        found = next(iter(sorted(TOOLS.glob(f"**/{exe}"))), None)
        if found and platform.system() != "Windows":
            found.chmod(0o755)
        print(f"[lipsync] Rhubarb {VERSION} downloaded")
        return found
    except Exception as exc:
        print(f"[lipsync] Rhubarb not available ({exc}); mouths flap as before")
        shutil.rmtree(TOOLS, ignore_errors=True)
        return None


def parse_cues(data: dict) -> list[list]:
    """Rhubarb's JSON -> [[start, end, shape], ...], rests (X) left out."""
    cues = []
    for cue in data.get("mouthCues") or []:
        shape = str(cue.get("value") or "X")
        if shape != "X":
            cues.append([round(float(cue["start"]), 3), round(float(cue["end"]), 3), shape])
    return cues


def mouth_cues(audio: Path, work_dir: Path | None = None) -> list[list]:
    """Mouth shapes for the whole narration in `audio`, in its own seconds."""
    if not enabled():
        return []
    audio = Path(audio)
    work = Path(work_dir or audio.parent)
    try:
        program = rhubarb_bin()
        if program is None or not audio.exists():
            return []
        from .visuals import ffmpeg_bin

        wav = work / "lipsync_in.wav"
        subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000",
                        str(wav)], check=True, timeout=300)
        out = work / "lipsync.json"
        # The phonetic recogniser works for any language and is quicker than the
        # English word recogniser.
        subprocess.run([str(program), "-q", "-f", "json", "-r", "phonetic", "-o", str(out), str(wav)],
                       check=True, timeout=1800, capture_output=True)
        cues = parse_cues(json.loads(out.read_text(encoding="utf-8")))
        print(f"[lipsync] {len(cues)} mouth shapes")
        return cues
    except Exception as exc:
        print(f"[lipsync] skipped ({exc}); mouths flap as before")
        return []

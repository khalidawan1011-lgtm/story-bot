"""3D "why" Short sample: voice + word timings + Remotion render (remotion/src/why3d).

    python scripts/why3d_sample.py [--out D:\\path\\video.mp4] [--no-render] [--still FRAME]

Writes remotion/public/why3d_tmp/{voice.wav,timeline.json} (ignored by git),
then renders the Why3D composition on the CPU (--gl=swangle).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parents[1]
REMOTION = ROOT / "remotion"
TMP = REMOTION / "public" / "why3d_tmp"
VOICE = "en-US-AndrewNeural"
FPS = 30

# (set, narration, characters [(who, x 0..720, expression, pose, talking)])
SCENES = [
    ("classroom", "Why do most pencils have six sides, instead of being round?", [("kid", 360, "think", "chin", True)]),
    ("classroom", "Picture a busy classroom, a long time ago.",
     [("teacher", 210, "happy", "stand", False), ("kid", 520, "happy", "stand", False)]),
    ("floor", "Every few minutes... clack! Another round pencil rolled off a desk.", [("kid", 560, "surprised", "arms_up", False)]),
    ("classroom", "And the teacher had to crawl under the desks to find it. Again.", [("teacher", 360, "annoyed", "hips", True)]),
    ("factory", "But pencil makers already knew the fix.", [("boss", 360, "think", "chin", True)]),
    ("desk", "Give a pencil flat sides, and it simply stops rolling.", []),
    ("classroom", "Six sides is just enough to stop the roll, but it still feels smooth in your hand.", [("kid", 360, "happy", "wave", True)]),
    ("classroom", "You hold a pencil with three fingers, and six sides give every finger its own flat spot.",
     [("teacher", 360, "happy", "point", True)]),
    ("boards", "Hexagons also fit together with no gaps, so a factory gets more pencils out of the same board of wood.",
     [("boss", 170, "happy", "point", False)]),
    ("factory", "Less waste. More pencils.", [("boss", 360, "happy", "arms_up", True)]),
    ("street", "So pencils have six sides to stay on your desk, sit nicely in your hand, and save wood. "
               "Follow for more everyday things explained!",
     [("teacher", 150, "happy", "wave", False), ("kid", 365, "happy", "arms_up", True), ("boss", 585, "happy", "wave", False)]),
]


async def _tts(text: str, path: Path) -> list[tuple[float, float, str]]:
    com = edge_tts.Communicate(text, VOICE, rate="+6%", boundary="WordBoundary")
    words = []
    with open(path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def build_timeline() -> dict:
    TMP.mkdir(parents=True, exist_ok=True)
    parts, scenes, t = [], [], 0.4
    for i, (set_name, text, chars) in enumerate(SCENES):
        mp3 = TMP / f"line_{i:02d}.mp3"
        words = asyncio.run(_tts(text, mp3))
        d = _duration(mp3) + 0.25
        scenes.append({
            "set": set_name, "start": round(t, 3), "end": round(t + d, 3), "text": text,
            "chars": [{"who": w, "x": x, "expr": e, "pose": p, "talking": talk} for w, x, e, p, talk in chars],
            "words": [[round(t + a, 3), round(t + b, 3), w] for a, b, w in words],
        })
        parts.append((mp3, t))
        t += d
    total = t + 0.6
    inputs, filters = [], []
    for k, (mp3, start) in enumerate(parts):
        inputs += ["-i", str(mp3)]
        ms = int(start * 1000)
        filters.append(f"[{k}]adelay={ms}|{ms}[a{k}]")
    mix = (";".join(filters) + ";" + "".join(f"[a{k}]" for k in range(len(parts)))
           + f"amix=inputs={len(parts)}:normalize=0,apad,atrim=0:{total:.2f}[out]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", mix, "-map", "[out]", "-ar", "44100",
                    str(TMP / "voice.wav")], check=True)
    for mp3, _ in parts:
        mp3.unlink(missing_ok=True)
    timeline = {"fps": FPS, "total": round(total, 3), "audio": "why3d_tmp/voice.wav", "scenes": scenes}
    (TMP / "timeline.json").write_text(json.dumps(timeline, indent=1), encoding="utf-8")
    return timeline


def _npx() -> str:
    return shutil.which("npx") or shutil.which("npx.cmd") or "npx"


def render(out: Path, still: int | None = None, concurrency: int = 3) -> None:
    props = TMP / "timeline.json"
    if still is not None:
        cmd = [_npx(), "remotion", "still", "src/why3d/index.ts", "Why3D", str(out), f"--frame={still}",
               f"--props={props}", "--gl=swangle", "--log=error"]
    else:
        cmd = [_npx(), "remotion", "render", "src/why3d/index.ts", "Why3D", str(out), f"--props={props}",
               "--gl=swangle", f"--concurrency={concurrency}", "--crf=18", "--log=error"]
    t0 = time.time()
    subprocess.run(cmd, cwd=REMOTION, check=True, shell=sys.platform == "win32")
    print(f"[why3d] {'still' if still is not None else 'video'} -> {out} in {time.time() - t0:.0f}s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(r"D:\agent_v1.0.0\channel_kits\why_sample\why_pencils_3d.mp4")))
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--keep-timeline", action="store_true", help="reuse the saved voice and timeline")
    ap.add_argument("--still", type=int, nargs="*", help="render these frames as PNGs next to --out")
    ap.add_argument("--concurrency", type=int, default=3)
    args = ap.parse_args()
    if args.keep_timeline and (TMP / "timeline.json").is_file():
        timeline = json.loads((TMP / "timeline.json").read_text(encoding="utf-8"))
    else:
        timeline = build_timeline()
    print(f"[why3d] {len(timeline['scenes'])} scenes, {timeline['total']:.1f}s")
    if args.no_render:
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.still:
        for f in args.still:
            render(out.with_name(f"still_{f:05d}.png"), still=f)
        return 0
    render(out, concurrency=args.concurrency)
    return 0


if __name__ == "__main__":
    sys.exit(main())

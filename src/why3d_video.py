"""Real 3D cartoon videos ("visuals": "3d"): "why is it made like this" explainers.

The channel's own script (the queued lesson) is kept word for word. Each scene
line is cut into short beats (one sentence each, stick_video.split_beats), and
every beat becomes one 3D shot rendered by remotion/src/why3d (Why3D for a
Short, 720x1280; Why3DWide for a long video, 1280x720):

  plan      one AI call per ~18 beats picks, for each beat, a set, who of the
            recurring cast is in it (kid, teacher, boss) with expression and
            pose, who talks, an optional hero object with a 1-2 word label,
            and a wide or close shot, ONLY from the lists below; anything else
            is dropped, and a beat the model could not plan gets a shot from
            its own words (fallback_scene)
  voice     each beat is spoken (Edge TTS) with word timings for the captions
            (map_video.voice, as the stick channel)
  render    react-three-fiber on the CPU (--gl=swangle, 3 tabs): soft shadows,
            camera moves, characters that blink and lip-sync, newcomers walking
            in one after another; word-by-word captions sit low (66% down a
            Short) so faces stay clear; then the channel's music and the
            LIKE/SHARE/SUBSCRIBE end card (video.py)

Everything is built in code from primitives (no stock footage, no generated
pictures), so nothing on screen can be unrelated footage. Slow: about 14 s of
CPU rendering per second of video on a 4-core PC without a graphics card.

Run: python -m src.why3d_video "Why Pencils Have Six Sides" --script lines.txt --out out.mp4 [--long]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from .config import settings
from .stick_video import split_beats

REMOTION_DIR = settings.root / "remotion"
VOICE = "en-US-AndrewNeural"
FPS = 30

# Keep in step with remotion/src/why3d (Why3D.tsx SetName, Character.tsx, Props.tsx).
SETS = ("studio", "table", "kitchen", "workshop", "lab", "classroom", "street", "factory")
CAST = ("kid", "teacher", "boss")
EXPRS = ("happy", "surprised", "annoyed", "think")
POSES = ("stand", "wave", "arms_up", "point", "chin", "hips")
PROPS = ("pencil", "ball", "box", "bottle", "mug", "can", "book", "phone", "bulb", "clock", "key", "coin", "gear",
         "question", "battery", "plant")
SHOTS = ("wide", "close")
PLAN_BATCH = 18
CONCURRENCY = 3


def is_3d_channel(channel) -> bool:
    return getattr(channel, "visuals", "") == "3d"


# ------------------------------------------------------------ scene plan

_SET_WORDS = (
    ("kitchen", ("kitchen", "home", "house", "cook", "food", "fridge", "eat", "drink", "cup", "bottle", "family")),
    ("workshop", ("factory", "make", "made", "build", "machine", "manufactur", "produc", "cheap", "cost", "mass")),
    ("lab", ("scien", "research", "study", "test", "engineer", "design", "lab", "office", "invent", "data")),
    ("classroom", ("school", "learn", "teacher", "student", "class", "kid", "child", "write")),
    ("street", ("street", "city", "outside", "car", "road", "town", "people", "everyone", "world")),
)
_PROP_WORDS = {
    "pencil": ("pencil", "pen", "write"), "ball": ("ball", "round", "sphere", "roll"), "box": ("box", "package", "ship"),
    "bottle": ("bottle", "water", "plastic"), "mug": ("mug", "coffee", "tea", "cup"), "can": ("can ", "soda", "tin"),
    "book": ("book", "page", "read"), "phone": ("phone", "screen", "app"), "bulb": ("light", "bulb", "idea", "lamp"),
    "clock": ("time", "clock", "minute", "hour", "second"), "key": ("key", "lock", "door"),
    "coin": ("coin", "money", "cost", "cheap", "price", "dollar", "save"), "gear": ("machine", "gear", "engine", "motor"),
    "battery": ("battery", "power", "charge", "energy"), "plant": ("plant", "tree", "grow", "nature"),
}


def _subject_word(title: str) -> str:
    """The thing the video is about, from its title ("Why Do Pencils Have..." -> "Pencils")."""
    stop = {"why", "do", "does", "did", "are", "is", "the", "a", "an", "how", "what", "so", "most", "all", "some",
            "really", "actually", "have", "has", "you", "your", "we", "our", "made", "like", "this", "that", "always"}
    words = [w.strip("?.!,:'\"") for w in title.split()]
    keep = [w for w in words if w and w.lower() not in stop]
    return (keep[0] if keep else "").title()[:14]


def fallback_scene(text: str, index: int, title: str = "") -> dict:
    """A shot from the beat's own words when the model gave none."""
    low = f" {text.lower()} "
    the_set = next((s for s, words in _SET_WORDS if any(w in low for w in words)), ("studio", "classroom", "lab")[index % 3])
    prop = ""
    for name, words in _PROP_WORDS.items():
        if any(w in low for w in words):
            prop = name
            break
    who = CAST[index % 3]
    expr = "surprised" if "!" in text else "think" if "?" in text else "happy"
    pose = {"surprised": "arms_up", "think": "chin", "happy": ("point", "wave", "stand")[index % 3]}[expr]
    scene = {"set": the_set, "chars": [{"who": who, "expr": expr, "pose": pose, "talking": True}], "shot": "wide",
             "prop": None}
    if the_set in ("studio", "table") or (prop and index % 2 == 0):
        scene["prop"] = {"name": prop or "question", "label": _subject_word(title) if index == 0 else ""}
    if the_set == "table":
        scene["chars"] = []
    return scene


def clean_scene(raw, text: str, index: int, title: str = "") -> dict:
    """Only known sets, cast, poses and objects; short labels. Unusable -> fallback_scene."""
    if not isinstance(raw, dict):
        return fallback_scene(text, index, title)
    the_set = str(raw.get("set") or "").lower().strip()
    if the_set not in SETS:
        return fallback_scene(text, index, title)
    chars, seen = [], set()
    for c in (raw.get("cast") or raw.get("chars") or [])[:3]:
        if not isinstance(c, dict):
            continue
        who = str(c.get("who") or "").lower().strip()
        if who not in CAST or who in seen:
            continue
        seen.add(who)
        expr = str(c.get("expr") or c.get("expression") or "happy").lower().strip()
        pose = str(c.get("pose") or "stand").lower().strip()
        chars.append({"who": who, "expr": expr if expr in EXPRS else "happy", "pose": pose if pose in POSES else "stand",
                      "talking": bool(c.get("talking"))})
    if chars and not any(c["talking"] for c in chars):
        chars[0]["talking"] = True
    prop = raw.get("prop")
    if isinstance(prop, dict) and str(prop.get("name") or "").lower().strip() in PROPS:
        label = re.sub(r"[^A-Za-z0-9 '&-]", "", str(prop.get("label") or "")).strip()
        prop = {"name": str(prop["name"]).lower().strip(), "label": " ".join(label.split()[:2])[:14]}
    elif isinstance(prop, str) and prop.lower().strip() in PROPS:
        prop = {"name": prop.lower().strip(), "label": ""}
    else:
        prop = None
    if the_set == "table":
        chars = []
        prop = prop or {"name": "question", "label": ""}
    if the_set == "studio":
        chars = chars[:2]
        prop = prop or {"name": "question", "label": _subject_word(title)}
    if prop and len(chars) > 1 and the_set != "studio":
        chars = [next((c for c in chars if c["talking"]), chars[0])]
    if not chars and the_set not in ("table", "studio"):
        chars = [{"who": CAST[index % 3], "expr": "happy", "pose": "stand", "talking": True}]
    shot = str(raw.get("shot") or "wide").lower().strip()
    return {"set": the_set, "chars": chars, "prop": prop,
            "shot": shot if shot in SHOTS and len(chars) == 1 and not prop else "wide",
            "diagram": clean_diagram(raw.get("diagram"))}


DIAGRAMS = ("gears", "forces", "steps", "compare", "layers", "flow")


def clean_diagram(raw) -> dict | None:
    """An explainer diagram (remotion/src/why3d/Diagram.tsx), or None."""
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").lower().strip()
    if kind not in DIAGRAMS:
        return None
    labels = []
    for item in raw.get("labels") or []:
        text = " ".join(re.sub(r"[^A-Za-z0-9 '&%-]", "", str(item or "")).split()[:3])[:16]
        if text:
            labels.append(text)
    if len(labels) < 2:
        return None
    title = " ".join(re.sub(r"[^A-Za-z0-9 '&%?-]", "", str(raw.get("title") or "")).split()[:4])[:26]
    return {"kind": kind, "title": title, "labels": labels[:4]}


def space_diagrams(beats: list[dict]) -> None:
    """Never on the first line, at most one line in four, and at most 3 per video."""
    last, count = -9, 0
    for i, beat in enumerate(beats):
        if not beat["scene"].get("diagram"):
            continue
        if i == 0 or i - last < 4 or count >= 3:
            beat["scene"]["diagram"] = None
            continue
        last, count = i, count + 1


def _plan_prompt(title: str, beats: list[dict], start: int, tone: str) -> str:
    listing = "\n".join(f"{start + i}. {b['text']}" for i, b in enumerate(beats))
    return (
        "You direct a 3D cartoon explainer (a \"why is it made like this\" video). Each numbered narration line "
        "below is one shot shown while it is spoken.\n"
        f"Video: {title}\n" + (f"Channel tone: {tone}\n" if tone else "") +
        f"\nNarration lines:\n{listing}\n\n"
        "For EVERY line pick a shot that SHOWS what the line says. Rules:\n"
        f"- set, one of: {', '.join(SETS)}. studio = the object of the video on a pedestal (good for the first "
        "line, the reveal and the ending); table = a close-up of an object on a table (no people); kitchen = "
        "home and everyday life; workshop/factory = making things, cost, machines; lab = science, design, "
        "engineers, testing; classroom = school and learning; street = the outside world, everyone, the ending.\n"
        f"- cast: 0-3 of our recurring characters: kid (curious child), teacher (explains), boss (the maker / "
        f"factory boss). Each: expr one of {', '.join(EXPRS)}; pose one of {', '.join(POSES)} "
        "(chin = thinking, hips = annoyed or proud, arms_up = excited, point = explaining); talking true for the "
        "one who says the line. Usually 1, sometimes 2; 3 only for a big ending.\n"
        f"- prop: optional object shown big, name one of: {', '.join(PROPS)}, with label = 1-2 words naming it "
        "(\"Pencil\", \"Soda Can\"); use the object the line talks about, or \"question\" for a mystery; with "
        "a prop keep the cast to 1 person (studio allows 2).\n"
        "- shot: \"wide\" or \"close\" (close = a face close-up of the single speaker, no prop; use it for "
        "jokes and reactions).\n"
        "- diagram: optional, ONLY for a line that explains HOW or WHY the thing works; that line then shows "
        "an animated diagram instead of people: {\"kind\": one of " + ", ".join(DIAGRAMS) + ", \"title\": "
        "\"2-4 words\", \"labels\": [2-4 labels of 1-3 words]}. gears = parts driving each other; forces = "
        "something pushing on an object (labels: the object, then the forces); steps = a process in order; "
        "compare = without vs with (2 labels); layers = what it is made of, top to bottom; flow = something "
        "moving from A to B (labels: from, to, what moves). Use it for at most one line in four, never the "
        "first line.\n"
        "- Change the set or the cast often so the video never looks frozen; keep a set for 2-3 lines at most.\n"
        'Return JSON only: {"scenes": [{"n": 1, "set": "studio", "cast": [{"who": "kid", "expr": "think", '
        '"pose": "chin", "talking": true}], "prop": {"name": "pencil", "label": "Pencils"}, "shot": "wide"}]} '
        "with exactly one scene per line, numbered like the lines.")


def plan_scenes(beats: list[dict], title: str, channel=None) -> list[dict]:
    """Adds "scene" to every beat (in place) and returns the beats."""
    from .genre_topics import _script_json

    tone = str(getattr(channel, "tone", "") or "")
    planned = fallbacks = 0
    for start in range(0, len(beats), PLAN_BATCH):
        chunk = beats[start:start + PLAN_BATCH]
        got: dict[int, dict] = {}
        try:
            raw = _script_json(_plan_prompt(title, chunk, start + 1, tone))
            rows = raw.get("scenes") if isinstance(raw, dict) else None
            for k, row in enumerate(rows or []):
                if not isinstance(row, dict):
                    continue
                n = row.get("n")
                n = int(n) - 1 if isinstance(n, (int, float)) or str(n).isdigit() else start + k
                if start <= n < start + len(chunk):
                    got[n] = row
        except Exception as exc:
            print(f"[3d] scene plan failed for lines {start + 1}-{start + len(chunk)} ({exc}); shots from the words")
        for i, beat in enumerate(chunk, start=start):
            if i in got:
                beat["scene"] = clean_scene(got[i], beat["text"], i, title)
                planned += 1
            else:
                beat["scene"] = fallback_scene(beat["text"], i, title)
                fallbacks += 1
    _vary(beats)
    space_diagrams(beats)
    diagrams = sum(1 for b in beats if b["scene"].get("diagram"))
    print(f"[3d] {len(beats)} shots: {planned} planned, {fallbacks} from the words, {diagrams} diagram(s)")
    return beats


def _vary(beats: list[dict]) -> None:
    """Never the same set four times in a row, and never one identical shot twice."""
    def key(s):
        return json.dumps([s["set"], [(c["who"], c["pose"]) for c in s["chars"]], (s.get("prop") or {}).get("name")])

    run = 1
    for a, b in zip(beats, beats[1:]):
        sa, sb = a["scene"], b["scene"]
        run = run + 1 if sa["set"] == sb["set"] else 1
        if run > 3:
            sb["set"] = next(s for s in ("lab", "kitchen", "classroom", "workshop") if s != sa["set"])
            if not sb["chars"]:
                sb["chars"] = [{"who": "teacher", "expr": "happy", "pose": "point", "talking": True}]
            run = 1
        if key(sa) == key(sb) and sb["chars"]:
            order = ("point", "chin", "wave", "hips", "arms_up", "stand")
            cur = sb["chars"][0]["pose"]
            sb["chars"][0]["pose"] = next(p for p in order if p != cur)


# ------------------------------------------------------------ render

def composition(wide: bool) -> str:
    return "Why3DWide" if wide else "Why3D"


def timeline(story: dict) -> dict:
    """The Remotion props: one scene per beat, words as [start, end, word]."""
    scenes = []
    beats = story["beats"]
    for n, b in enumerate(beats):
        words = b.get("words") or []
        end = beats[n + 1]["start"] if n + 1 < len(beats) else story["seconds"]
        ws = []
        for k, w in enumerate(words):
            t0 = float(w["t"])
            t1 = float(words[k + 1]["t"]) if k + 1 < len(words) else float(b["end"])
            ws.append([round(t0, 3), round(max(t0 + 0.08, t1 - 0.02), 3), str(w["w"])])
        sc = b["scene"]
        scenes.append({"set": sc["set"], "start": round(float(b["start"]) if n else 0.0, 3), "end": round(float(end), 3),
                       "text": b["text"], "chars": sc["chars"], "prop": sc.get("prop"), "shot": sc.get("shot", "wide"),
                       "diagram": sc.get("diagram"), "words": ws})
    return {"fps": FPS, "total": story["seconds"], "audio": "", "note": "", "captions": True, "scenes": scenes,
            "mouth": story.get("mouth") or []}


def _npx() -> str:
    return shutil.which("npx") or shutil.which("npx.cmd") or "npx"


def render(story: dict, run_dir: Path, out: Path) -> Path:
    """Silent 3D video (Remotion, CPU) + the narration -> out."""
    from .visuals import ffmpeg_bin

    run_dir = run_dir.resolve()
    wide = bool(story.get("wide"))
    if "mouth" not in story:
        # Real mouth shapes from the narration (lipsync.py); [] = mouths flap as before.
        from .lipsync import mouth_cues

        story["mouth"] = mouth_cues(run_dir / "voice.wav", run_dir)
    props_file = run_dir / "why3d_props.json"
    props_file.write_text(json.dumps(timeline(story)), encoding="utf-8")
    silent = run_dir / "why3d_silent.mp4"
    started = time.time()
    subprocess.run([_npx(), "remotion", "render", "src/why3d/index.ts", composition(wide), str(silent),
                    f"--props={props_file}", "--gl=swangle", f"--concurrency={CONCURRENCY}", "--crf=18",
                    "--log=error"], cwd=REMOTION_DIR, check=True, timeout=6 * 3600)
    took = time.time() - started
    story["render_seconds"] = round(took, 1)
    print(f"[3d] rendered {story['seconds']:.0f} s of video in {took / 60:.1f} min "
          f"({took / max(1.0, story['seconds']):.1f} s per video second)")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-i", str(silent), "-i", str(run_dir / "voice.wav"),
                    # rendered at 720p (CPU speed); upscaled to 1080p so it is not flagged as low resolution
                    "-map", "0:v", "-map", "1:a", "-t", str(story["seconds"]),
                    "-vf", f"scale={'1920:1080' if wide else '1080:1920'}:flags=lanczos:out_range=tv,format=yuv420p",
                    "-pix_fmt", "yuv420p", "-color_range", "tv",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac",
                    "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True)
    return out


def still(props: dict, run_dir: Path, out: Path, frame: int, wide: bool, scale: float = 1.5) -> Path:
    """One frame as a PNG (the thumbnail's picture), without captions."""
    run_dir = Path(run_dir).resolve()
    props = dict(props, captions=False, note="", audio="")
    props_file = run_dir / "why3d_still_props.json"
    props_file.write_text(json.dumps(props), encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([_npx(), "remotion", "still", "src/why3d/index.ts", composition(wide), str(Path(out).resolve()),
                    f"--props={props_file}", f"--frame={frame}", f"--scale={scale}", "--gl=swangle", "--log=error"],
                   cwd=REMOTION_DIR, check=True, timeout=1200)
    return out


def describe(scene: dict) -> str:
    """What the shot shows, in words (the storyboard row of Video QA)."""
    parts = [f"3D cartoon {scene['set']} set"]
    for c in scene.get("chars", []):
        parts.append(f"the {c['who']} ({c['expr']}, {c['pose'].replace('_', ' ')})" + (" talking" if c.get("talking") else ""))
    if scene.get("prop"):
        parts.append(f"a big {scene['prop']['name']}" + (f" labelled \"{scene['prop']['label']}\"" if scene['prop'].get('label') else ""))
    return ", ".join(parts)


def make_video(title: str, lines: list[str], run_dir: Path, wide: bool, channel=None, voice: str = VOICE,
               lesson=None) -> tuple[dict, Path]:
    """The whole video in run_dir/video.mp4 from the script lines. Reuses a saved plan."""
    from .map_video import voice as speak

    run_dir = Path(run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    story_file = run_dir / "why3d_story.json"
    if story_file.exists():
        story = json.loads(story_file.read_text(encoding="utf-8"))
    else:
        beats = split_beats(lines)
        if not beats:
            raise RuntimeError("the 3D video has no narration")
        plan_scenes(beats, title, channel)
        story = {"title": title, "wide": wide, "beats": beats}
        story_file.write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
    video = run_dir / "video.mp4"
    if not (video.exists() and video.stat().st_size > 100_000 and "seconds" in story):
        spoken = {"lines": story["beats"]}
        speak(spoken, run_dir, voice)
        story["seconds"] = spoken["seconds"]
        story_file.write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
        render(story, run_dir, video)
        story_file.write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
        try:
            from .music import add_background_music

            mixed = add_background_music(video, run_dir, title, channel, lesson)
            if Path(mixed) != video and Path(mixed).exists():
                Path(mixed).replace(video)
        except Exception as exc:
            print(f"[3d] music left out: {exc}")
        try:  # LIKE / SHARE / SUBSCRIBE / COMMENT on every video
            from .video import add_end_card

            add_end_card(video, run_dir, "long" if wide else "short")
        except Exception as exc:
            print(f"[3d] end buttons left out: {exc}")
    (run_dir / "scene_timings.json").write_text(json.dumps({"starts": [b["start"] for b in story["beats"]]}),
                                                encoding="utf-8")
    return story, video


# ------------------------------------------------------------ daily pipeline

def build_for_pipeline(lesson, channel, run_dir: Path, content_type: str = "short"):
    """The 3D channel's video for pipeline.run_pipeline, as stick_video does:
    the lesson's own script, one 3D shot per beat; the lesson is rebuilt with
    one scene per beat so subtitles, QA and the description match the video.
    Returns (lesson, video_path, voice_path, line_audio_paths)."""
    from .models import Lesson, Scene
    from .visuals import ffmpeg_bin

    wide = content_type == "long"
    lines = [scene.speech or scene.line for scene in lesson.scenes]
    if lesson.intro:
        lines.insert(0, lesson.intro)
    if lesson.outro:
        lines.append(lesson.outro)
    story, video = make_video(lesson.title, lines, run_dir, wide, channel,
                              str(getattr(channel, "voice", "") or VOICE), lesson)
    key = lesson.topic_key
    scenes = [Scene(label=f"Part {n}", line=b["text"], image=f"assets/generated/{key}_{n:02}.jpg",
                    image_prompt=describe(b["scene"]))
              for n, b in enumerate(story["beats"], start=1)]
    new = Lesson(topic_key=key, title=lesson.title, category=lesson.category, intro="", outro="", scenes=scenes)
    # A frame for the ordinary thumbnail if the 3D card fails.
    gen = Path(run_dir) / "gen"
    gen.mkdir(parents=True, exist_ok=True)
    frame = gen / f"{Path(scenes[0].image).stem}_fresh_1.jpg"
    subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-ss", f"{story['seconds'] * 0.3:.2f}", "-i", str(video),
                    "-frames:v", "1", "-q:v", "2", str(frame)], check=False)
    return new, video, Path(run_dir) / "voice.wav", sorted(Path(run_dir).glob("line_*.mp3"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("title")
    parser.add_argument("--script", required=True, help="a text file, one narration line per line")
    parser.add_argument("--out", required=True)
    parser.add_argument("--work", default="")
    parser.add_argument("--long", action="store_true", help="16:9 long video (default: the vertical Short)")
    parser.add_argument("--voice", default=VOICE)
    args = parser.parse_args()
    work = Path(args.work) if args.work else settings.root / "runs" / ("why3d_long_test" if args.long else "why3d_test")
    lines = [x for x in Path(args.script).read_text(encoding="utf-8").splitlines() if x.strip()]
    _story, made = make_video(args.title, lines, work, args.long, voice=args.voice)
    shutil.copy2(made, args.out)
    print(args.out)

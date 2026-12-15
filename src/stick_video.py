"""Stick-figure explainer videos ("visuals": "stick", the Socially Sketched channel).

The channel's own script (the queued lesson) is kept word for word. Each scene
line is cut into short beats (one sentence each), and every beat gets its own
little drawing on a black board:

  plan      one AI call per ~18 beats names, for each beat, the figures (pose,
            hair, where they stand), an optional speech or thought bubble, up to
            three drawn props and a 1-4 word handwritten caption, chosen only
            from the lists below; anything else is dropped, and a beat the model
            could not plan gets a drawing from its own words (fallback_scene)
  voice     each beat is spoken (Edge TTS) with word timings for the subtitles
            (the map channel's voice step, map_video.voice)
  render    remotion/src/stick (StickStory / StickStoryWide) draws the figures
            on in chalk-white lines with one yellow accent, boils them a little
            like hand animation and cuts hard between beats; then the channel's
            music (music.py) and the LIKE/SHARE/SUBSCRIBE end card (video.py)

Everything is drawn in code: no stock footage, no generated pictures, so no
footage can be unrelated to what is said. Our own look (black board, white
chalk, one yellow accent, Patrick Hand lettering, OFL).

Run: python -m src.stick_video "Why Some People Are Instantly Easy to Talk To" --script lines.txt --out out.mp4 [--long]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from .config import settings

REMOTION_DIR = settings.root / "remotion"
VOICE = "en-US-ChristopherNeural"

POSES = ("stand", "walk", "run", "wave", "think", "shrug", "point", "sad", "happy", "sit", "fall", "talk")
VARIANTS = ("plain", "tuft", "long")
PROPS = ("clock", "heart", "phone", "dots", "lightbulb", "question", "exclaim", "check", "cross", "arrow", "brain",
         "chair", "door", "coffee", "calendar", "money", "trophy", "warning", "magnifier", "tombstone", "chart_up",
         "chart_down")
SPOTS = ("auto", "left", "right", "center", "top", "hand", "above")
BEAT_WORDS = (5, 26)      # a beat is one sentence; tiny ones join the next, long ones split at a comma
PLAN_BATCH = 18


def is_stick_channel(channel) -> bool:
    return getattr(channel, "visuals", "") == "stick"


# ------------------------------------------------------------ beats

def _split_long(sentence: str) -> list[str]:
    words = sentence.split()
    if len(words) <= BEAT_WORDS[1]:
        return [sentence]
    # Cut at the comma (or ";", " and ", " but ") nearest the middle.
    best, mid = None, len(sentence) / 2
    for m in re.finditer(r"[,;:]\s+|\s+(?:and|but|because|so)\s+", sentence):
        if best is None or abs(m.start() - mid) < abs(best.start() - mid):
            best = m
    if best is None:
        half = len(words) // 2
        return [" ".join(words[:half]), " ".join(words[half:])]
    left = sentence[:best.start()].strip() + ("," if best.group().strip() in ",;:" else "")
    right = sentence[best.start():].strip(" ,;:")
    return [*_split_long(left), *_split_long(right)]


def split_beats(lines: list[str]) -> list[dict]:
    """[{"text", "scene_no"}]: every scene line cut into sentence-sized beats."""
    beats: list[dict] = []
    for n, line in enumerate(lines, start=1):
        text = re.sub(r"\s+", " ", str(line or "")).strip()
        if not text:
            continue
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])", text) if s.strip()]
        merged: list[str] = []
        for s in sentences:
            if merged and len(merged[-1].split()) < BEAT_WORDS[0]:
                merged[-1] = f"{merged[-1]} {s}"
            else:
                merged.append(s)
        if len(merged) > 1 and len(merged[-1].split()) < BEAT_WORDS[0]:
            merged[-2] = f"{merged[-2]} {merged.pop()}"
        for s in merged:
            for part in _split_long(s):
                beats.append({"text": part, "scene_no": n})
    return beats


# ------------------------------------------------------------ scene plan

_PROP_WORDS = {
    "clock": ("second", "minute", "hour", "time", "late", "wait", "fast", "quick", "moment"),
    "heart": ("love", "like", "crush", "date", "kind", "care", "warm", "friend"),
    "phone": ("phone", "text", "message", "call", "scroll", "social media", "notification", "reply"),
    "dots": ("talk", "conversation", "chat", "say", "said", "small talk", "words", "silence"),
    "lightbulb": ("idea", "realize", "learn", "trick", "secret", "tip", "solution", "simple"),
    "question": ("why", "what", "how", "?", "wonder", "confus", "unsure"),
    "exclaim": ("surpris", "shock", "suddenly", "wow", "!"),
    "brain": ("brain", "mind", "think", "memory", "remember", "psycholog", "neuro"),
    "calendar": ("day", "week", "year", "month", "2014", "years"),
    "money": ("money", "pay", "salary", "rich", "cost", "job", "work"),
    "trophy": ("win", "success", "best", "confiden", "achiev"),
    "warning": ("mistake", "danger", "avoid", "never", "careful", "red flag"),
    "magnifier": ("notice", "study", "research", "scientist", "detail", "look closer"),
    "coffee": ("coffee", "morning", "cafe", "drink"),
    "door": ("leave", "enter", "room", "door", "exit", "walk in"),
    "chart_up": ("more", "increase", "grow", "better", "rise", "percent"),
    "chart_down": ("less", "drop", "fall", "worse", "decline"),
    "tombstone": ("dead", "die", "kill", "over", "ruin"),
    "chair": ("sit", "seat", "chair", "meeting", "interview"),
    "check": ("right", "yes", "correct", "works", "good"),
    "cross": ("wrong", "no ", "don't", "fail", "bad"),
}
_POSE_WORDS = (
    ("sad", ("sad", "lonely", "embarrass", "awkward", "anxious", "regret", "cringe", "hurt", "reject", "shy")),
    ("happy", ("happy", "laugh", "joy", "excite", "love", "great", "best", "smile")),
    ("think", ("think", "wonder", "remember", "why", "brain", "mind", "overthink", "realize", "decide")),
    ("talk", ("say", "talk", "ask", "tell", "speak", "conversation", "chat", "question")),
    ("wave", ("hello", "hi ", "meet", "greet", "introduc", "first impression")),
    ("shrug", ("maybe", "unsure", "don't know", "whatever", "random")),
    ("point", ("look", "this", "here", "notice", "study", "research", "show")),
    ("run", ("run", "escape", "avoid", "flee", "rush")),
    ("walk", ("walk", "enter", "leave", "go ", "move")),
    ("fall", ("fail", "fall", "crash", "trip", "mistake")),
    ("sit", ("sit", "wait", "alone at", "chair", "home")),
)


def _caption_from(text: str) -> str:
    """1-4 strong words of a line ("7 SECONDS"): a number phrase, else the longest words."""
    m = re.search(r"\b(\d[\d,.%]*\s+\w+)", text)
    if m:
        return m.group(1)[:24]
    stop = {"the", "a", "an", "and", "but", "you", "your", "that", "this", "with", "they", "their", "what",
            "when", "because", "about", "from", "have", "just", "really", "people", "there", "those", "these"}
    words = [w.strip(".,!?;:\"'") for w in text.split()]
    keep = [w for w in words if len(w) > 4 and w.lower() not in stop][:2]
    return " ".join(keep)


def fallback_scene(text: str, index: int) -> dict:
    """A drawing from the beat's own words when the model gave none."""
    low = f" {text.lower()} "
    pose = next((p for p, words in _POSE_WORDS if any(w in low for w in words)), "stand")
    props = [name for name, words in _PROP_WORDS.items() if any(w in low for w in words)][:2]
    two = any(w in low for w in (" talk", " convers", " someone", " stranger", " friend", " date", " they ", " meet"))
    chars = [{"pose": pose, "variant": "tuft" if index % 2 else "plain"}]
    if two:
        chars.append({"pose": "talk" if pose != "talk" else "think", "variant": "long"})
    scene = {"characters": chars, "props": [{"name": p, "at": "auto"} for p in props],
             "caption": _caption_from(text) if index % 3 == 0 else "", "accent": "prop:0" if props else "caption",
             "bubble": None}
    if two and pose == "talk":
        scene["bubble"] = {"who": 0, "text": "...", "kind": "speech"}
    elif pose == "think" and not props:
        scene["bubble"] = {"who": 0, "text": "?", "kind": "thought"}
    if not two and any(w in low for w in (" everyone", " everybody", " crowd", " most people", " party")):
        scene["group"] = 5
        scene["characters"] = chars[:1]
    return scene


def clean_scene(raw, text: str, index: int) -> dict:
    """Only allowed poses, props and places; short texts. Unusable -> fallback_scene."""
    if not isinstance(raw, dict):
        return fallback_scene(text, index)
    chars = []
    for c in (raw.get("characters") or [])[:3]:
        if not isinstance(c, dict):
            continue
        pose = str(c.get("pose") or "stand").lower().strip()
        pose = pose if pose in POSES else "stand"
        variant = str(c.get("variant") or "plain").lower().strip()
        out = {"pose": pose, "variant": variant if variant in VARIANTS else "plain"}
        label = re.sub(r"\s+", " ", str(c.get("label") or "")).strip()[:14].strip()
        if label:
            out["label"] = label
        face = str(c.get("face") or "").lower()
        if face in ("left", "right"):
            out["face"] = face
        chars.append(out)
    group = raw.get("group")
    group = int(group) if isinstance(group, (int, float)) and 3 <= int(group) <= 7 else 0
    if group and len(chars) > 1:
        chars = chars[:1]
    props = []
    for pr in (raw.get("props") or [])[:3]:
        name = str((pr.get("name") if isinstance(pr, dict) else pr) or "").lower().strip().replace(" ", "_")
        name = {"question_mark": "question", "exclamation": "exclaim", "bulb": "lightbulb", "speech_dots": "dots",
                "cup": "coffee", "magnifying_glass": "magnifier", "graph_up": "chart_up", "graph_down": "chart_down",
                "x": "cross", "tick": "check"}.get(name, name)
        if name not in PROPS or any(p["name"] == name for p in props):
            continue
        at = str((pr.get("at") if isinstance(pr, dict) else "") or "auto").lower().strip()
        props.append({"name": name, "at": at if at in SPOTS else "auto"})
    bubble = raw.get("bubble")
    if isinstance(bubble, dict) and str(bubble.get("text") or "").strip() and chars:
        words = str(bubble["text"]).strip().split()
        bubble = {"who": max(0, min(len(chars) - 1, int(bubble.get("who") or 0) if str(bubble.get("who") or "0").isdigit() else 0)),
                  "text": " ".join(words[:6])[:40],
                  "kind": "thought" if str(bubble.get("kind") or "").lower().startswith("th") else "speech"}
    else:
        bubble = None
    caption = re.sub(r"\s+", " ", str(raw.get("caption") or "")).strip()
    caption = " ".join(caption.split()[:4])[:30]
    accent = str(raw.get("accent") or raw.get("accent_target") or "").lower().strip()
    if not re.fullmatch(r"(caption|bubble|prop:[0-2]|char:[0-2])?", accent):
        accent = ""
    if accent.startswith("prop:") and int(accent[5:]) >= len(props):
        accent = "caption" if caption else ""
    if accent.startswith("char:") and int(accent[5:]) >= len(chars):
        accent = ""
    if not chars and not group and not props and not caption:
        return fallback_scene(text, index)
    scene = {"characters": chars, "props": props, "caption": caption, "accent": accent, "bubble": bubble}
    if group:
        scene["group"] = group
    return scene


def _plan_prompt(title: str, beats: list[dict], start: int, tone: str) -> str:
    listing = "\n".join(f"{start + i}. {b['text']}" for i, b in enumerate(beats))
    return (
        "You storyboard a YouTube explainer drawn as simple stick figures on a black chalkboard (white lines, "
        "one yellow accent). Each numbered narration line below is one drawing shown while it is spoken.\n"
        f"Video: {title}\n" + (f"Channel tone: {tone}\n" if tone else "") +
        f"\nNarration lines:\n{listing}\n\n"
        "For EVERY line, design a drawing that SHOWS what the line says (a little situation with people, "
        "not decoration). Vary the drawings from line to line; never repeat the same drawing twice in a row.\n"
        "Rules:\n"
        f"- characters: 0-3 figures (usually 1-2). pose one of: {', '.join(POSES)}. variant one of: "
        f"{', '.join(VARIANTS)} (tuft = short spiky hair, long = long hair). Optional label naming WHO the "
        "figure is (1-2 words: \"you\", \"her\", \"boss\"; only when it helps, never a thing like \"brain\") "
        "and face (left/right).\n"
        "- group: 3-7 to draw a small crowd of people (then at most 1 character).\n"
        f"- props: 0-3 drawn objects, name one of: {', '.join(PROPS)}; at one of: {', '.join(SPOTS)}.\n"
        "- bubble: optional {\"who\": index of the figure, \"text\": 1-5 words the figure says or thinks, "
        "\"kind\": \"speech\" or \"thought\"}. Natural, funny or relatable words; never repeat the narration.\n"
        "- caption: 0-4 words handwritten at the top, taken from THAT line (a key word or a number it says); "
        "empty on most lines. Captions and bubbles never add a fact, number or claim the narration does not make.\n"
        "- accent: what is drawn in yellow: \"caption\", \"bubble\", \"prop:0\", \"char:1\" ... or \"\".\n"
        "- A Short is narrow: keep it to 2 figures when you can.\n"
        'Return JSON only: {"scenes": [{"n": 1, "characters": [{"pose": "wave", "variant": "tuft", "label": "you"}], '
        '"group": 0, "props": [{"name": "clock", "at": "auto"}], "bubble": {"who": 0, "text": "Hi!", "kind": "speech"}, '
        '"caption": "", "accent": "prop:0"}]} with exactly one scene per line, numbered like the lines.')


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
            print(f"[stick] scene plan failed for lines {start + 1}-{start + len(chunk)} ({exc}); drawing from the words")
        for i, beat in enumerate(chunk, start=start):
            if i in got:
                beat["scene"] = clean_scene(got[i], beat["text"], i)
                planned += 1
            else:
                beat["scene"] = fallback_scene(beat["text"], i)
                fallbacks += 1
    _vary(beats)
    print(f"[stick] {len(beats)} drawings: {planned} planned, {fallbacks} from the words")
    return beats


def _vary(beats: list[dict]) -> None:
    """Two identical drawings in a row look frozen: change the second one's pose."""
    def key(s):
        return json.dumps([[c["pose"] for c in s.get("characters", [])], [p["name"] for p in s.get("props", [])],
                           s.get("group", 0)])

    order = ("think", "talk", "point", "shrug", "wave", "happy", "stand")
    for a, b in zip(beats, beats[1:]):
        if key(a["scene"]) == key(b["scene"]) and b["scene"].get("characters"):
            cur = b["scene"]["characters"][0]["pose"]
            b["scene"]["characters"][0]["pose"] = next(p for p in order if p != cur)


# ------------------------------------------------------------ render

def composition(wide: bool) -> str:
    return "StickStoryWide" if wide else "StickStory"


def render(story: dict, run_dir: Path, out: Path) -> Path:
    """Silent drawing (Remotion) + the narration -> out."""
    from .visuals import ffmpeg_bin

    run_dir = run_dir.resolve()
    wide = bool(story.get("wide"))
    if "mouth" not in story:
        # Real mouth shapes from the narration (lipsync.py); [] = mouths flap as before.
        from .lipsync import mouth_cues

        story["mouth"] = mouth_cues(run_dir / "voice.wav", run_dir)
    props = {"title": story["title"], "seconds": story["seconds"], "wide": wide, "captions": True,
             "beats": [{k: b[k] for k in ("text", "start", "end", "words", "scene")} for b in story["beats"]],
             "mouth": story.get("mouth") or []}
    props_file = run_dir / "stick_props.json"
    props_file.write_text(json.dumps(props), encoding="utf-8")
    silent = run_dir / "stick_silent.mp4"
    extra = [f"--concurrency={max(1, os.cpu_count() or 2)}", "--x264-preset=veryfast", "--crf=18"]
    started = time.time()
    subprocess.run([shutil.which("npx") or "npx", "remotion", "render", "src/stick/index.ts", composition(wide),
                    str(silent), f"--props={props_file}", "--log=error", *extra],
                   cwd=REMOTION_DIR, check=True, timeout=3 * 3600)
    took = time.time() - started
    story["render_seconds"] = round(took, 1)
    print(f"[stick] rendered {story['seconds'] / 60:.1f} min of video in {took / 60:.1f} min")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-i", str(silent), "-i", str(run_dir / "voice.wav"),
                    "-map", "0:v", "-map", "1:a", "-t", str(story["seconds"]), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True)
    return out


def describe(scene: dict) -> str:
    """What the drawing shows, in words (the storyboard row of Video QA)."""
    parts = []
    for c in scene.get("characters", []):
        parts.append(f"a stick figure {c['pose']}ing" + (f" ({c['label']})" if c.get("label") else ""))
    if scene.get("group"):
        parts.append(f"a crowd of {scene['group']} stick figures")
    if scene.get("bubble"):
        parts.append(f"{scene['bubble']['kind']} bubble \"{scene['bubble']['text']}\"")
    parts += [f"a drawn {p['name'].replace('_', ' ')}" for p in scene.get("props", [])]
    if scene.get("caption"):
        parts.append(f"caption \"{scene['caption']}\"")
    return "stick-figure drawing: " + ", ".join(parts or ["an empty board"])


def make_video(title: str, lines: list[str], run_dir: Path, wide: bool, channel=None, voice: str = VOICE,
               lesson=None) -> tuple[dict, Path]:
    """The whole video in run_dir/video.mp4 from the script lines. Reuses a saved plan."""
    from .map_video import voice as speak

    run_dir = Path(run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    story_file = run_dir / "story.json"
    if story_file.exists():
        story = json.loads(story_file.read_text(encoding="utf-8"))
    else:
        beats = split_beats(lines)
        if not beats:
            raise RuntimeError("the stick video has no narration")
        plan_scenes(beats, title, channel)
        story = {"title": title, "wide": wide, "beats": beats}
        story_file.write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
    video = run_dir / "video.mp4"
    if not (video.exists() and video.stat().st_size > 100_000 and "seconds" in story):
        # map_video.voice speaks story["lines"]; the beats are those lines.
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
            print(f"[stick] music left out: {exc}")
        try:  # LIKE / SHARE / SUBSCRIBE / COMMENT on every video (owner, 2026-12-03)
            from .video import add_end_card

            add_end_card(video, run_dir, "long" if wide else "short")
        except Exception as exc:
            print(f"[stick] end buttons left out: {exc}")
    (run_dir / "scene_timings.json").write_text(json.dumps({"starts": [b["start"] for b in story["beats"]]}),
                                                encoding="utf-8")
    return story, video


# ------------------------------------------------------------ daily pipeline

def build_for_pipeline(lesson, channel, run_dir: Path, content_type: str = "short"):
    """The stick channel's video for pipeline.run_pipeline. The lesson's own
    script is drawn beat by beat; the lesson is rebuilt with one scene per beat
    (what is said and what is drawn), so subtitles, QA and the description
    match the video. Returns (lesson, video_path, voice_path, line_audio_paths)."""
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
    # A frame for the ordinary thumbnail if the stick card fails.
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
    work = Path(args.work) if args.work else settings.root / "runs" / ("stick_long_test" if args.long else "stick_test")
    lines = [x for x in Path(args.script).read_text(encoding="utf-8").splitlines() if x.strip()]
    _story, made = make_video(args.title, lines, work, args.long, voice=args.voice)
    shutil.copy2(made, args.out)
    print(args.out)

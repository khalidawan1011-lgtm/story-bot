"""3D channel thumbnails ("thumbnail_style": "3d").

The same 3D world as the videos (why3d_video.py): a still frame of the studio
set, the video's object big on the pedestal and one of our cast reacting next
to it, rendered by remotion/src/why3d. Over it, a big 2-4 word headline in
white with a thick black outline, the key word in yellow.

  Long  (1280x720): the headline on the left over a soft dark fade, the 3D
                    picture on the right.
  Short (1080x1920): the headline in the upper third (below the strip YouTube
                    crops in its lists), the picture below it.

One AI call writes the headline (key word in *stars*); without it the headline
comes from the title's own words. The object and the reacting character come
from the video's own plan when the video was made first (why3d_story.json in
the run folder), else from the title.

    channels.json: "visuals": "3d", "thumbnail_style": "3d"
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import settings

FONT = settings.root / "fonts" / "Montserrat-ExtraBold.ttf"
WHITE = (255, 255, 255)
YELLOW = (255, 214, 45)
INK = (12, 10, 18)


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


# ------------------------------------------------------------------ plan

def plan_headline(title: str, vertical: bool) -> str:
    from .genre_topics import _script_json

    raw = _script_json(
        f"Write a YouTube thumbnail headline for this 3D cartoon explainer: {title}\n"
        f"Return ONLY JSON: {{\"headline\": str}}. 2 to {3 if vertical else 4} words, a curiosity hook that does "
        "NOT repeat the title word for word (\"NOT AN ACCIDENT\", \"THE *HIDDEN* REASON\"); mark the ONE key word "
        "with *stars* (drawn in yellow). No emojis, no question of more than 4 words.")
    headline = re.sub(r"\s+", " ", str(raw.get("headline") or "")).strip()
    if not 1 <= len(headline.replace("*", "").split()) <= 5:
        raise ValueError(f"unusable headline {headline!r}")
    if "*" not in headline:
        words = headline.split()
        words[-1] = f"*{words[-1]}*"
        headline = " ".join(words)
    return headline


def fallback_headline(title: str, vertical: bool) -> str:
    from .stick_thumbnail import fallback_plan

    return fallback_plan(title, vertical)["headline"]


def _hero(run_dir: Path, title: str) -> tuple[dict, dict]:
    """(prop, character) for the picture: the video's own object and a reacting cast member."""
    from .why3d_video import _subject_word

    prop, char = None, None
    story_file = run_dir / "why3d_story.json"
    if story_file.is_file():
        try:
            beats = json.loads(story_file.read_text(encoding="utf-8")).get("beats") or []
            for b in beats:
                sc = b.get("scene") or {}
                if not prop and sc.get("prop") and sc["prop"].get("name") not in (None, "", "question"):
                    prop = dict(sc["prop"])
                if not char and sc.get("chars"):
                    char = dict(sc["chars"][0])
        except (OSError, ValueError):
            pass
    if not prop:
        from .why3d_video import _PROP_WORDS

        low = f" {title.lower()} "
        name = next((n for n, words in _PROP_WORDS.items() if any(w in low for w in words)), "question")
        prop = {"name": name}
    prop["label"] = ""  # the headline names it; a sign would fight with the headline
    who = (char or {}).get("who") or "kid"
    char = {"who": who, "expr": "surprised", "pose": "arms_up" if who == "kid" else "point", "talking": False}
    return prop, char


def render_picture(run_dir: Path, title: str, out: Path, vertical: bool) -> Path:
    from .why3d_video import FPS, still

    prop, char = _hero(run_dir, title)
    props = {"fps": FPS, "total": 3, "audio": "", "scenes": [
        {"set": "studio", "start": 0, "end": 3, "text": title, "chars": [char], "prop": prop, "shot": "wide",
         "words": []}]}
    # Frame 60: the character has walked in and is reacting.
    return still(props, run_dir, out, frame=60, wide=not vertical, scale=1.5)


# ------------------------------------------------------------------ drawing

def _lines(headline: str, font, max_w: int, draw) -> list[list[tuple[str, bool]]]:
    words = [(t.replace("*", ""), "*" in t) for t in headline.upper().split()]
    lines, cur = [], []
    for w in words:
        test = " ".join(x for x, _ in cur + [w])
        if cur and draw.textlength(test, font=font) > max_w:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def _draw_headline(img: Image.Image, headline: str, box: tuple[int, int, int, int], align: str, max_size: int) -> None:
    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    size = max_size
    while size > 40:
        font = _font(size)
        lines = _lines(headline, font, x1 - x0, draw)
        if len(lines) <= 3 and len(lines) * size * 1.08 <= y1 - y0 and all(
                draw.textlength(" ".join(w for w, _ in ln), font=font) <= x1 - x0 for ln in lines):
            break
        size -= 6
    font = _font(size)
    lines = _lines(headline, font, x1 - x0, draw)
    stroke = max(4, size // 9)
    top = y0 + ((y1 - y0) - len(lines) * size * 1.08) / 2
    for i, line in enumerate(lines):
        text = " ".join(w for w, _ in line)
        lw = draw.textlength(text, font=font)
        x = x0 if align == "left" else x0 + ((x1 - x0) - lw) / 2
        y = top + i * size * 1.08
        for word, key in line:
            # a soft drop shadow, then the outlined word
            shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(shadow).text((x + stroke * 0.6, y + stroke * 0.9), word, font=font, fill=(0, 0, 0, 150),
                                        stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
            img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(stroke * 0.6)))
            draw = ImageDraw.Draw(img)
            draw.text((x, y), word, font=font, fill=YELLOW if key else WHITE, stroke_width=stroke, stroke_fill=INK)
            x += draw.textlength(word + " ", font=font)


def compose(picture: Path, headline: str, out: Path, vertical: bool) -> Path:
    W, H = (1080, 1920) if vertical else (1280, 720)
    base = Image.open(picture).convert("RGB")
    # cover-crop to the card
    scale = max(W / base.width, H / base.height)
    base = base.resize((round(base.width * scale), round(base.height * scale)), Image.LANCZOS)
    left, top = (base.width - W) // 2, (base.height - H) // 2
    img = base.crop((left, top, left + W, top + H)).convert("RGBA")
    if vertical:
        # slide the scene down so the headline sits above the character's head, not over the face;
        # the freed top is the plain backdrop, stretched
        drop = int(H * 0.12)
        moved = Image.new("RGBA", (W, H))
        moved.paste(img.crop((0, 0, W, 24)).resize((W, drop + 2)), (0, 0))
        moved.paste(img.crop((0, 0, W, H - drop)), (0, drop))
        img = moved
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    if vertical:
        for y in range(int(H * 0.42)):
            a = int(120 * (1 - y / (H * 0.42)))
            d.line([(0, y), (W, y)], fill=(10, 8, 20, a))
        box = (70, int(H * 0.11), W - 70, int(H * 0.31))
    else:
        for x in range(int(W * 0.62)):
            a = int(150 * (1 - x / (W * 0.62)) ** 1.3)
            d.line([(x, 0), (x, H)], fill=(10, 8, 20, a))
        box = (50, 70, int(W * 0.56), H - 70)
    img.alpha_composite(shade)
    _draw_headline(img, headline, box, "center" if vertical else "left", 210 if vertical else 150)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=90)
    return out


def compose_for_lesson(lesson, output_path: Path, channel=None, content_type: str = "long") -> Path:
    vertical = content_type == "short"
    output_path = Path(output_path)
    try:
        headline = plan_headline(lesson.title, vertical)
    except Exception as exc:
        print(f"[thumbnail] 3d headline from the title words ({exc})")
        headline = fallback_headline(lesson.title, vertical)
    picture = render_picture(output_path.parent, lesson.title,
                             output_path.with_name(f"why3d_thumb_{'short' if vertical else 'long'}.png"), vertical)
    print(f"[thumbnail] 3d: {headline}")
    return compose(picture, headline, output_path, vertical)

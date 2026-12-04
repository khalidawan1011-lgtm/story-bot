"""Socially Sketched thumbnails ("thumbnail_style": "stick").

The same look as the videos (stick_video.py): a black board, one or two big
chalk-white stick figures in an expressive pose, ONE yellow accent (a drawn
prop, a bubble or the key word) and a handwritten headline of 2-4 words.
High contrast and few things, so it reads at phone size.

  Long  (1280x720): figures on the left half, the headline on the right.
  Short (1080x1920): the headline at the top, the figures below it.

One AI call picks the headline (key word in *stars*), the poses, the prop and
the bubble word; without it the card is made from the title's own words.

    channels.json: "thumbnail_style": "stick"
"""
from __future__ import annotations

import hashlib
import math
import random
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import settings

BG = (12, 12, 14)
INK = (240, 240, 236)
ACCENT = (255, 210, 63)
FONT = settings.root / "fonts" / "PatrickHand-Regular.ttf"
POSES = ("stand", "wave", "think", "shrug", "point", "sad", "happy", "talk")
PROPS = ("question", "exclaim", "heart", "clock", "phone", "lightbulb", "brain", "warning", "check", "cross", "dots")


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


# ------------------------------------------------------------------ plan

def plan_for(title: str, vertical: bool = False) -> dict:
    from .genre_topics import _script_json

    raw = _script_json(
        "Design a YouTube thumbnail drawn as simple stick figures on a black chalkboard (white lines, one "
        f"yellow accent) for this video: {title}\n"
        "Return ONLY JSON: {\"headline\": str, \"poses\": [str], \"prop\": str, \"bubble\": str}.\n"
        f"- headline: 2 to {3 if vertical else 4} words, a curiosity hook that does NOT repeat the title word for "
        "word; mark the ONE key word with *stars* (it is drawn in yellow). No emojis.\n"
        f"- poses: 1 or 2 of {', '.join(POSES)}: an expressive little situation (two people: someone "
        "talking and someone reacting).\n"
        f"- prop: one of {', '.join(PROPS)} or \"\".\n"
        "- bubble: 0-2 words a figure says or thinks (\"Hmm?\", \"Wait...\") or \"\".")
    headline = re.sub(r"\s+", " ", str(raw.get("headline") or "")).strip()
    words = headline.replace("*", "").split()
    if not (1 <= len(words) <= 5):
        raise ValueError(f"unusable headline {headline!r}")
    poses = [p for p in (raw.get("poses") or []) if p in POSES][:2] or ["shrug"]
    prop = str(raw.get("prop") or "")
    return {"headline": headline, "poses": poses, "prop": prop if prop in PROPS else "",
            "bubble": " ".join(str(raw.get("bubble") or "").split()[:2])[:14]}


def fallback_plan(title: str, vertical: bool = False) -> dict:
    stop = {"why", "how", "what", "the", "a", "an", "of", "to", "is", "are", "do", "does", "you", "your", "so",
            "some", "people", "and", "in", "it", "that", "this", "we", "our"}
    words = [w.strip("?.!,:") for w in title.split()]
    keep = [w for w in words if w.lower() not in stop][: (2 if vertical else 3)] or words[:3]
    keep[0] = f"*{keep[0]}*"
    return {"headline": " ".join(keep).upper() + ("?" if title.strip().endswith("?") else ""),
            "poses": ["talk", "shrug"], "prop": "question", "bubble": ""}


# ------------------------------------------------------------------ drawing

def _rough(points, rng: random.Random, amp: float, step: float):
    out = []
    for i in range(len(points) - 1):
        (x0, y0), (x1, y1) = points[i], points[i + 1]
        length = math.hypot(x1 - x0, y1 - y0) or 1e-6
        n = max(1, math.ceil(length / step))
        nx, ny = -(y1 - y0) / length, (x1 - x0) / length
        for k in range(0 if i == 0 else 1, n + 1):
            f = k / n
            edge = (i == 0 and k == 0) or (i == len(points) - 2 and k == n)
            d = (rng.random() - 0.5) * 2 * amp * (0.3 if edge else 1)
            out.append((x0 + (x1 - x0) * f + nx * d, y0 + (y1 - y0) * f + ny * d))
    return out


def _stroke(draw, points, width: int, color, rng):
    for k, (w, a) in enumerate(((width, 0.24), (max(2, width // 2), 0.32))):
        pts = _rough(points, rng, width * a, width * 2.5)
        draw.line(pts, fill=color if k == 0 else tuple(int(c * 0.8) for c in color), width=w, joint="curve")
        r = w / 2
        for x, y in (pts[0], pts[-1]):
            draw.ellipse([x - r, y - r, x + r, y + r], fill=color)


def _arc(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


# Unit space as in remotion/src/stick: head centre (0,0), radius 1, feet at y 5.9.
_POSE = {
    "stand": {"armL": [(-0.75, 2.45), (-1.0, 3.35)], "armR": [(0.75, 2.45), (1.0, 3.35)], "mouth": "smile"},
    "wave": {"armL": [(-0.75, 2.45), (-1.0, 3.35)], "armR": [(1.0, 1.25), (1.4, 0.05)], "mouth": "grin"},
    "think": {"armL": [(0.15, 2.75), (0.85, 2.45)], "armR": [(0.95, 2.4), (0.4, 1.1)], "mouth": "flat"},
    "shrug": {"armL": [(-1.05, 2.0), (-1.6, 1.35)], "armR": [(1.05, 2.0), (1.6, 1.35)], "mouth": "flat", "head": (0.12, 0.04)},
    "point": {"armL": [(-0.75, 2.45), (-1.0, 3.35)], "armR": [(0.95, 1.95), (2.05, 1.65)], "mouth": "open"},
    "sad": {"armL": [(-0.35, 2.6), (-0.42, 3.65)], "armR": [(0.55, 2.6), (0.5, 3.65)], "mouth": "frown",
            "head": (0.32, 0.42), "neck": (0.2, 1.35)},
    "happy": {"armL": [(-0.95, 0.85), (-1.35, -0.35)], "armR": [(0.95, 0.85), (1.35, -0.35)], "mouth": "grin"},
    "talk": {"armL": [(-0.75, 2.45), (-1.0, 3.35)], "armR": [(0.95, 2.3), (1.55, 1.85)], "mouth": "open"},
}


def _figure(draw, x, y_head, unit, pose, flip, color, rng, hair="plain"):
    spec = _POSE.get(pose, _POSE["stand"])
    s = -1 if flip else 1

    def P(px, py):
        return (x + s * px * unit, y_head + py * unit)

    hx, hy = spec.get("head", (0, 0))
    neck, hip = spec.get("neck", (0, 1)), (0, 3.4)
    sh = (neck[0] + (hip[0] - neck[0]) * 0.27, neck[1] + (hip[1] - neck[1]) * 0.27)
    width = max(4, int(unit * 0.17))
    _stroke(draw, [P(hx + math.cos(math.radians(a)), hy + math.sin(math.radians(a))) for a in range(-100, 276, 15)],
            width, color, rng)
    _stroke(draw, [P(*neck), P(*hip)], width, color, rng)
    for arm in ("armL", "armR"):
        _stroke(draw, [P(*sh), P(*spec[arm][0]), P(*spec[arm][1])], width, color, rng)
    _stroke(draw, [P(*hip), P(-0.45, 4.65), P(-0.72, 5.9)], width, color, rng)
    _stroke(draw, [P(*hip), P(0.45, 4.65), P(0.72, 5.9)], width, color, rng)
    r = unit * 0.11
    for ex in (-0.36, 0.36):
        cx, cy = P(hx + ex, hy - 0.18)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    mouth = {
        "smile": [P(hx + 0.42 * math.cos(math.radians(a)), hy + 0.12 + 0.33 * math.sin(math.radians(a))) for a in range(25, 160, 15)],
        "grin": [P(hx + 0.5 * math.cos(math.radians(a)), hy + 0.05 + 0.45 * math.sin(math.radians(a))) for a in range(15, 170, 15)],
        "frown": [P(hx + 0.38 * math.cos(math.radians(a)), hy + 0.72 + 0.25 * math.sin(math.radians(a))) for a in range(205, 340, 15)],
        "flat": [P(hx - 0.28, hy + 0.45), P(hx + 0.3, hy + 0.43)],
        "open": [P(hx + 0.05 + 0.17 * math.cos(math.radians(a)), hy + 0.47 + 0.17 * math.sin(math.radians(a))) for a in range(0, 380, 30)],
    }[spec["mouth"]]
    _stroke(draw, mouth, max(3, int(width * 0.8)), color, rng)
    if hair == "tuft":
        for a, b in (((-0.25, -0.95), (-0.45, -1.5)), ((0, -1), (0.02, -1.6)), ((0.25, -0.95), (0.5, -1.45))):
            _stroke(draw, [P(hx + a[0], hy + a[1]), P(hx + b[0], hy + b[1])], width, color, rng)
    elif hair == "long":
        _stroke(draw, [P(hx + 1.15 * math.cos(math.radians(a)), hy + 1.18 * math.sin(math.radians(a))) for a in range(190, 355, 15)],
                width, color, rng)
        _stroke(draw, [P(hx - 1.1, hy - 0.2), P(hx - 1.22, hy + 1.7)], width, color, rng)
        _stroke(draw, [P(hx + 1.1, hy - 0.2), P(hx + 1.22, hy + 1.7)], width, color, rng)


def _prop(draw, name, cx, cy, size, color, rng):
    w = max(5, int(size * 0.09))
    if name in ("question", "exclaim"):
        f = _font(int(size * 2.2))
        draw.text((cx, cy), "?" if name == "question" else "!", font=f, fill=color, anchor="mm")
        return
    if name == "heart":
        pts = [(cx + size * 16 * math.sin(a) ** 3 / 17,
                cy - size * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) / 17)
               for a in [i / 36 * 2 * math.pi for i in range(37)]]
        _stroke(draw, pts, w, color, rng)
    elif name == "clock":
        _stroke(draw, _arc(cx, cy, size * 0.95, size * 0.95, -100, 275), w, color, rng)
        _stroke(draw, [(cx, cy), (cx, cy - size * 0.6)], w, color, rng)
        _stroke(draw, [(cx, cy), (cx + size * 0.42, cy + size * 0.12)], w, color, rng)
    elif name == "phone":
        _stroke(draw, [(cx - size * .55, cy - size), (cx + size * .55, cy - size), (cx + size * .55, cy + size),
                       (cx - size * .55, cy + size), (cx - size * .55, cy - size)], w, color, rng)
        _stroke(draw, [(cx - size * .2, cy + size * .8), (cx + size * .2, cy + size * .8)], w, color, rng)
    elif name == "lightbulb":
        _stroke(draw, _arc(cx, cy - size * .3, size * .68, size * .68, 140, 400), w, color, rng)
        for y in (0.65, 0.82):
            _stroke(draw, [(cx - size * .3, cy + size * y), (cx + size * .3, cy + size * y)], w, color, rng)
        for a in (-90, -40, -140):
            ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
            _stroke(draw, [(cx + ca * size * .95, cy - size * .3 + sa * size * .95),
                           (cx + ca * size * 1.3, cy - size * .3 + sa * size * 1.3)], w, color, rng)
    elif name == "brain":
        pts = [(cx + math.cos(a) * size * (0.86 + 0.07 * abs(math.sin(a * 3.5))) * 1.1,
                cy + math.sin(a) * size * (0.86 + 0.07 * abs(math.sin(a * 3.5))) * 0.8)
               for a in [i / 40 * 2 * math.pi for i in range(41)]]
        _stroke(draw, pts, w, color, rng)
        _stroke(draw, [(cx, cy - size * .7), (cx + size * .08, cy - size * .25), (cx - size * .06, cy + size * .2), (cx, cy + size * .65)], w, color, rng)
    elif name == "warning":
        _stroke(draw, [(cx, cy - size * .95), (cx + size * .95, cy + size * .75), (cx - size * .95, cy + size * .75), (cx, cy - size * .95)], w, color, rng)
        draw.text((cx, cy + size * .2), "!", font=_font(int(size)), fill=color, anchor="mm")
    elif name == "check":
        _stroke(draw, [(cx - size * .8, cy), (cx - size * .25, cy + size * .6), (cx + size * .9, cy - size * .75)], int(w * 1.4), color, rng)
    elif name == "cross":
        _stroke(draw, [(cx - size * .7, cy - size * .7), (cx + size * .7, cy + size * .7)], int(w * 1.4), color, rng)
        _stroke(draw, [(cx + size * .7, cy - size * .7), (cx - size * .7, cy + size * .7)], int(w * 1.4), color, rng)
    elif name == "dots":
        _stroke(draw, _arc(cx, cy, size * 1.05, size * .7, 0, 360, 30), w, color, rng)
        r = size * .12
        for x in (-0.45, 0, 0.45):
            draw.ellipse([cx + x * size - r, cy - r, cx + x * size + r, cy + r], fill=color)


def _bubble(draw, text, cx, cy, size, color, rng, tip):
    f = _font(int(size))
    tw = draw.textlength(text, font=f)
    rx, ry = max(size * 1.6, tw / 2 + size * 0.7), size * 0.95
    cx = cx
    _stroke(draw, _arc(cx, cy, rx, ry, -95, 272, 34), max(4, int(size * 0.1)), color, rng)
    _stroke(draw, [(cx - size * 0.35, cy + ry * 0.92), tip, (cx + size * 0.35, cy + ry * 0.9)], max(4, int(size * 0.1)), color, rng)
    draw.text((cx, cy), text, font=f, fill=INK, anchor="mm")


def _headline_lines(headline: str, font, max_w: int, draw) -> list[list[tuple[str, bool]]]:
    words = []
    for token in headline.split():
        words.append((token.replace("*", ""), "*" in token))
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


def _draw_headline(canvas, draw, headline, box, align, max_size, rng):
    x0, y0, x1, y1 = box
    size = max_size
    while size > 40:
        font = _font(size)
        lines = _headline_lines(headline.upper(), font, x1 - x0, draw)
        height = len(lines) * size * 1.0
        if len(lines) <= 3 and height <= y1 - y0 and all(
                draw.textlength(" ".join(w for w, _ in ln), font=font) <= x1 - x0 for ln in lines):
            break
        size -= 6
    font = _font(size)
    lines = _headline_lines(headline.upper(), font, x1 - x0, draw)
    top = y0 + ((y1 - y0) - len(lines) * size) / 2
    for i, line in enumerate(lines):
        text = " ".join(w for w, _ in line)
        lw = draw.textlength(text, font=font)
        x = x0 if align == "left" else x0 + ((x1 - x0) - lw) / 2
        y = top + i * size
        for word, key in line:
            ww = draw.textlength(word, font=font)
            draw.text((x, y), word, font=font, fill=ACCENT if key else INK)
            if key:
                _stroke(draw, [(x, y + size * 1.02), (x + ww, y + size * 0.98)], max(5, size // 14), ACCENT, rng)
            x += ww + draw.textlength(" ", font=font)


def compose(plan: dict, out: Path, vertical: bool = False) -> Path:
    W, H = (1080, 1920) if vertical else (1280, 720)
    seed = int(hashlib.md5(plan["headline"].encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    poses = plan.get("poses") or ["shrug"]
    two = len(poses) >= 2
    if vertical:
        unit = 92 if two else 110
        feet = 1620
        xs = [300, 780] if two else [540]
        headline_box = (70, 150, 1010, 560)
        prop_at = (540, feet - 8.3 * unit) if two else (840, feet - 7.6 * unit)
    else:
        unit = 66 if two else 74
        feet = 680
        xs = [165, 480] if two else [300]
        headline_box = (640, 90, 1230, 630)
        prop_at = ((xs[0] + xs[-1]) / 2, feet - 7.6 * unit) if two else (520, feet - 6.6 * unit)
    hair = ["tuft", "long"]
    for i, pose in enumerate(poses[:2]):
        y_head = feet - 5.9 * unit
        _figure(draw, xs[i], y_head, unit, pose, flip=two and i == 1, color=INK, rng=rng, hair=hair[i % 2])
    bubble = plan.get("bubble") or ""
    if plan.get("prop"):
        _prop(draw, plan["prop"], prop_at[0], prop_at[1], unit * (1.0 if two else 1.2), ACCENT, rng)
    elif bubble:
        pass
    if bubble and not (two and plan.get("prop")):
        who = 0
        head_top = feet - 6.9 * unit
        bx = xs[who] + unit * 1.4
        size = int(unit * 0.62)
        by = max(size * 1.3, head_top - unit * 1.6)  # never off the top edge
        _bubble(draw, bubble, bx, by, size, INK, rng, (xs[who] + unit * 0.3, max(by + size, head_top - unit * 0.1)))
    _draw_headline(img, draw, plan["headline"], headline_box, "center" if vertical else "left",
                   200 if vertical else 150, rng)
    # A little chalk softness, as on the board in the videos.
    soft = img.filter(ImageFilter.GaussianBlur(1.2))
    img = Image.blend(img, soft, 0.18)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=95)
    return out


def compose_for_lesson(lesson, output_path: Path, channel=None, content_type: str = "long") -> Path:
    vertical = content_type == "short"
    try:
        plan = plan_for(lesson.title, vertical)
    except Exception as exc:
        print(f"[thumbnail] stick plan from the title words ({exc})")
        plan = fallback_plan(lesson.title, vertical)
    print(f"[thumbnail] stick: {plan['headline']} / {plan['poses']} / {plan['prop']}")
    return compose(plan, Path(output_path), vertical)

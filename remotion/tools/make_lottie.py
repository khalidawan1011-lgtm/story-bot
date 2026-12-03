"""Writes the bundled Lottie animations in remotion/public/lottie/.

Original drawings made from code (no third-party artwork), in the look of the
Pondermals doodles: thick black outlines, flat bright colours, big round white
eyes. Each file is a 512x512, 30 fps, 3-second loop.

    python remotion/tools/make_lottie.py

Released by the project under CC0 (see remotion/public/anim/CREDITS.md).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "public" / "lottie"
FR, OP, W, H = 30, 90, 512, 512
INK = "#1A1A1A"
LINE = 11


# ------------------------------------------------------------ primitives

def rgb(hex_colour: str, alpha: float = 1.0) -> list[float]:
    h = hex_colour.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [alpha]


def static(value):
    return {"a": 0, "k": value}


def anim(keys: list[tuple[int, object]], ease: float = 0.45):
    """Keyframes [(frame, value), ...] with a soft ease in and out."""
    out = []
    for n, (t, v) in enumerate(keys):
        v = v if isinstance(v, list) else [v]
        k = {"t": t, "s": v}
        if n < len(keys) - 1:
            dims = len(v)
            k["i"] = {"x": [1 - ease] * dims, "y": [1] * dims}
            k["o"] = {"x": [ease] * dims, "y": [0] * dims}
        out.append(k)
    return {"a": 1, "k": out}


def loop(values: list, frames: list[int] | None = None, ease: float = 0.45):
    """A seamless loop through `values` over the whole animation."""
    frames = frames or [round(i * OP / len(values)) for i in range(len(values))]
    return anim(list(zip(frames, values)) + [(OP, values[0])], ease)


def ellipse(x, y, w, h=None):
    return {"ty": "el", "p": static([x, y]), "s": static([w, h if h is not None else w]), "d": 1}


def rect(x, y, w, h, r=0):
    return {"ty": "rc", "p": static([x, y]), "s": static([w, h]), "r": static(r), "d": 1}


def path(points, closed=True, smooth=0.0):
    """Points [(x, y)...]; `smooth` > 0 rounds the corners (Catmull-Rom tangents)."""
    n = len(points)
    ins, outs = [], []
    for i, (x, y) in enumerate(points):
        if smooth and (closed or 0 < i < n - 1):
            px, py = points[(i - 1) % n]
            nx, ny = points[(i + 1) % n]
            tx, ty = (nx - px) * smooth / 2, (ny - py) * smooth / 2
            ins.append([-tx, -ty])
            outs.append([tx, ty])
        else:
            ins.append([0, 0])
            outs.append([0, 0])
    return {"ty": "sh", "ks": static({"i": ins, "o": outs, "v": [list(p) for p in points], "c": closed}), "d": 1}


def bezier(vertices, ins, outs, closed=True):
    """A path with explicit tangents (relative to each vertex)."""
    return {"ty": "sh", "ks": static({"i": [list(p) for p in ins], "o": [list(p) for p in outs],
                                      "v": [list(p) for p in vertices], "c": closed}), "d": 1}


def fill(colour, opacity=100):
    return {"ty": "fl", "c": static(rgb(colour)), "o": static(opacity), "r": 1}


def stroke(colour=INK, width=LINE, opacity=100):
    return {"ty": "st", "c": static(rgb(colour)), "o": static(opacity), "w": static(width), "lc": 2, "lj": 2}


def transform(p=(0, 0), a=(0, 0), s=None, r=None, o=None):
    def prop(v, default):
        if v is None:
            return static(default)
        return v if isinstance(v, dict) else static(list(v) if isinstance(v, tuple) else v)
    return {"ty": "tr", "p": prop(p, [0, 0]), "a": prop(a, [0, 0]), "s": prop(s, [100, 100]),
            "r": prop(r, 0), "o": prop(o, 100), "sk": static(0), "sa": static(0)}


def group(shapes, colour=None, line=LINE, outline=True, pivot=(0, 0), s=None, r=None, o=None, p=None, name="g"):
    """One drawn part. `shapes` are drawn with `colour` fill and an ink outline;
    s/r/o animate the part around `pivot`."""
    items = list(shapes)
    if outline and line:
        items.append(stroke(width=line))
    if colour:
        items.append(fill(colour))
    items.append(transform(p=p if p is not None else pivot, a=pivot, s=s, r=r, o=o))
    return {"ty": "gr", "nm": name, "it": items}


def stack(*parts):
    """Back-to-front parts -> Lottie order (first item is on top)."""
    return list(reversed(parts))


def eyes(xs, y, r=34, look=(4, 3), lids=True):
    """Big round white doodle eyes that blink twice per loop."""
    parts = []
    for x in xs:
        parts.append(stack(
            group([ellipse(x, y, r * 2, r * 2.15)], "#FFFFFF", line=9),
            group([ellipse(x + look[0], y + look[1], r * 0.95, r * 1.05)], INK, outline=False),
            group([ellipse(x + look[0] + r * 0.2, y + look[1] - r * 0.25, r * 0.32)], "#FFFFFF", outline=False),
        ))
    blink = None
    if lids:
        blink = anim([(0, [100, 100]), (38, [100, 100]), (41, [100, 8]), (44, [100, 100]),
                      (74, [100, 100]), (77, [100, 8]), (80, [100, 100]), (OP, [100, 100])], 0.3)
    return group([g for part in parts for g in part], None, outline=False,
                 pivot=(sum(xs) / len(xs), y), s=blink, name="eyes")


def smile(x, y, w=60, depth=24, colour=None, line=9):
    pts = [(x - w / 2, y), (x, y + depth), (x + w / 2, y)]
    shapes = [path(pts, closed=bool(colour), smooth=0.9 if not colour else 0.6)]
    return group(shapes, colour, line=line, name="mouth")


def cheeks(xs, y, colour="#FF8FA3"):
    return group([ellipse(x, y, 34, 20) for x in xs], colour, outline=False, o=static(80), name="cheeks")


def character(name, parts, bob=10, squash=4, layer_extra=None):
    """One layer holding the drawing, gently bobbing and squashing."""
    ks = {
        "o": static(100), "r": static(0),
        "p": loop([[256, 262], [256, 262 - bob]]),
        "a": static([256, 262]),
        "s": loop([[100, 100], [100 + squash, 100 - squash]]),
    }
    layers = [{"nm": name, "ks": ks, "shapes": stack(*parts)}]
    return document(name, list(layer_extra or []) + layers)  # extras drawn on top


def plain_layer(name, shapes, p=None, s=None, r=None, o=None, a=(256, 256)):
    return {"nm": name, "shapes": shapes,
            "ks": {"o": o or static(100), "r": r or static(0), "p": p or static([256, 256]),
                   "a": static(list(a)), "s": s or static([100, 100])}}


def swing(deg, phase=0):
    """A rotation that rocks +-deg around 0, looped."""
    frames = [0, 22, 45, 67]
    vals = [0, deg, 0, -deg]
    shift = phase % 4
    vals = vals[shift:] + vals[:shift]
    return loop(vals, frames)


def document(name, layers):
    for n, layer in enumerate(layers, start=1):
        layer.update({"ddd": 0, "ind": n, "ty": 4, "sr": 1, "ao": 0, "ip": 0, "op": OP, "st": 0, "bm": 0})
    return {"v": "5.7.4", "fr": FR, "ip": 0, "op": OP, "w": W, "h": H, "nm": name, "ddd": 0,
            "assets": [], "layers": layers}


def rising(name, shapes, x, y, length, delay, rise=210, drift=0, spin=0):
    """A layer that floats up from (x, y) and fades, starting at `delay`."""
    end = delay + length
    p = anim([(0, [x, y]), (delay, [x, y]), (end, [x + drift, y - rise]), (OP, [x + drift, y - rise])], 0.0)
    o = anim([(0, 0), (delay, 0), (delay + 8, 100), (end - 10, 100), (end, 0), (OP, 0)], 0.3)
    r = anim([(0, -spin), (delay, -spin), (end, spin), (OP, spin)], 0.0)
    return plain_layer(name, shapes, p=p, o=o, r=r, a=(0, 0))


# ------------------------------------------------------------ animals

def cat():
    body = "#FF9F1C"
    return character("cat", [
        group([path([(330, 400), (400, 385), (425, 320), (405, 280)], closed=False, smooth=0.8)],
              None, line=30, pivot=(330, 400), r=swing(14), name="tail-ink"),
        group([path([(330, 400), (400, 385), (425, 320), (405, 280)], closed=False, smooth=0.8),
               stroke(body, 16)], None, outline=False, pivot=(330, 400), r=swing(14), name="tail"),
        group([ellipse(256, 380, 250, 170)], body, name="body"),
        group([ellipse(256, 400, 120, 100)], "#FFE2B8", line=0, outline=False, name="belly"),
        group([path([(160, 190), (150, 80), (225, 140)], smooth=0.15)], body, pivot=(185, 160), r=swing(6), name="ear-l"),
        group([path([(352, 190), (362, 80), (287, 140)], smooth=0.15)], body, pivot=(327, 160), r=swing(6, 2), name="ear-r"),
        group([ellipse(256, 225, 250, 210)], body, name="head"),
        group([path([(170, 150), (160, 100), (200, 133)])], "#FF7AA2", outline=False, name="ear-in-l"),
        group([path([(342, 150), (352, 100), (312, 133)])], "#FF7AA2", outline=False, name="ear-in-r"),
        eyes((210, 302), 210, r=32),
        group([path([(244, 258), (268, 258), (256, 272)], smooth=0.2)], "#FF5D8F", line=6, name="nose"),
        group([path([(232, 282), (244, 292), (256, 280), (268, 292), (280, 282)], closed=False, smooth=0.6)], None, line=7),
        group([path([(150, 255), (95, 245)], closed=False), path([(150, 270), (95, 278)], closed=False),
               path([(362, 255), (417, 245)], closed=False), path([(362, 270), (417, 278)], closed=False)], None, line=6),
        cheeks((175, 335), 268),
    ])


def dog():
    fur, dark = "#D9A066", "#8B5A2B"
    return character("dog", [
        group([path([(340, 410), (395, 360), (405, 320)], closed=False, smooth=0.8)], None, line=24,
              pivot=(340, 410), r=swing(22), name="tail"),
        group([ellipse(256, 395, 240, 160)], fur, name="body"),
        group([ellipse(150, 230, 80, 170)], dark, pivot=(160, 160), r=swing(10), name="ear-l"),
        group([ellipse(362, 230, 80, 170)], dark, pivot=(352, 160), r=swing(10, 2), name="ear-r"),
        group([ellipse(256, 220, 230, 215)], fur, name="head"),
        group([ellipse(305, 180, 70, 60)], "#F4D3A8", outline=False, name="patch"),
        group([ellipse(256, 280, 130, 92)], "#FFF1DC", name="snout"),
        group([path([(256, 312), (256, 350)], closed=False)], None, line=0, outline=False),
        group([ellipse(256, 320, 42, 52)], "#FF6F91", pivot=(256, 300),
              s=loop([[100, 100], [100, 125]]), name="tongue"),
        group([path([(220, 298), (238, 310), (256, 296), (274, 310), (292, 298)], closed=False, smooth=0.6)], None, line=7),
        group([ellipse(256, 262, 52, 36)], INK, outline=False, name="nose"),
        eyes((205, 307), 195, r=30),
    ], bob=14)


def fish():
    body = "#2EC4F1"
    bubbles = [rising(f"bubble{n}", stack(group([ellipse(0, 0, 34 - n * 6)], "#DFF7FF", line=6)),
                      x, 250, 60, delay) for n, (x, delay) in enumerate(((395, 0), (420, 15), (380, 30)))]
    return character("fish", [
        group([path([(140, 280), (60, 200), (75, 280), (60, 360)], smooth=0.2)], "#FFB703", pivot=(140, 280),
              r=swing(16), name="tail"),
        group([path([(230, 180), (300, 120), (330, 190)], smooth=0.4)], "#FFB703", name="fin-top"),
        group([ellipse(260, 280, 290, 210)], body, name="body"),
        group([path([(215, 205), (195, 280), (215, 355)], closed=False, smooth=0.8)], None, line=8),
        group([path([(250, 320), (300, 345), (265, 365)], smooth=0.4)], "#FFB703", pivot=(255, 330),
              r=swing(18, 1), name="fin-side"),
        group([ellipse(185, 300, 0, 0)], None, outline=False),
        eyes((330,), 250, r=36, look=(6, 2)),
        group([path([(372, 310), (390, 322), (372, 334)], closed=False, smooth=0.6)], None, line=8),
        cheeks((320,), 318),
    ], bob=16, squash=2, layer_extra=bubbles)


def bird():
    body = "#FFD23F"
    flap = anim([(0, 0), (6, -38), (12, 0), (18, -38), (24, 0), (OP, 0)], 0.3)
    return character("bird", [
        group([path([(240, 420), (232, 465)], closed=False), path([(275, 420), (283, 465)], closed=False)], None, line=9),
        group([path([(150, 300), (95, 330), (115, 280)], smooth=0.2)], "#F4A100", name="tail"),
        group([ellipse(256, 290, 250, 240)], body, name="body"),
        group([ellipse(256, 340, 140, 110)], "#FFF3B0", outline=False, name="belly"),
        group([ellipse(195, 300, 120, 80)], "#F4A100", pivot=(230, 290), r=flap, name="wing"),
        group([path([(250, 150), (240, 110), (265, 140), (275, 105), (280, 155)], smooth=0.2)], "#FF6B35", line=8, name="crest"),
        eyes((235, 305), 235, r=30, look=(5, 3)),
        group([path([(262, 268), (318, 282), (262, 300)], smooth=0.2)], "#FF8C1A", line=8, pivot=(262, 284),
              s=loop([[100, 100], [100, 70]]), name="beak"),
        cheeks((215, 330), 300),
    ], bob=20)


def owl():
    body, belly = "#9C6B3F", "#E8C9A0"
    return character("owl", [
        group([ellipse(150, 330, 80, 190)], "#7A4E2A", pivot=(170, 260), r=swing(10), name="wing-l"),
        group([ellipse(362, 330, 80, 190)], "#7A4E2A", pivot=(342, 260), r=swing(10, 2), name="wing-r"),
        group([path([(256, 90), (370, 150), (385, 330), (330, 450), (182, 450), (127, 330), (142, 150)], smooth=0.9)],
              body, name="body"),
        group([path([(170, 140), (150, 70), (215, 120)], smooth=0.1)], body, name="tuft-l"),
        group([path([(342, 140), (362, 70), (297, 120)], smooth=0.1)], body, name="tuft-r"),
        group([ellipse(256, 365, 150, 140)], belly, outline=False, name="belly"),
        group([path([(225, 350), (240, 365), (256, 350), (272, 365), (288, 350)], closed=False, smooth=0.6),
               path([(225, 385), (240, 400), (256, 385), (272, 400), (288, 385)], closed=False, smooth=0.6)],
              None, line=6, name="feathers"),
        group([ellipse(205, 215, 110), ellipse(307, 215, 110)], "#FFC93C", line=9, name="eye-rings"),
        eyes((205, 307), 215, r=36, look=(0, 2)),
        group([path([(240, 262), (272, 262), (256, 296)], smooth=0.2)], "#FF8C1A", line=8, name="beak"),
        group([path([(220, 452), (220, 475)], closed=False), path([(292, 452), (292, 475)], closed=False)], None, line=10),
    ], bob=8)


def frog():
    green = "#5BC236"
    return character("frog", [
        group([ellipse(180, 430, 120, 50), ellipse(332, 430, 120, 50)], green, name="feet"),
        group([ellipse(256, 370, 270, 170)], green, name="body"),
        group([ellipse(256, 395, 160, 100)], "#C9F29B", outline=False, name="belly"),
        group([ellipse(185, 175, 120, 110), ellipse(327, 175, 120, 110)], green, name="eye-bumps"),
        group([ellipse(256, 265, 330, 200)], green, name="head"),
        group([ellipse(185, 185, 100, 80), ellipse(327, 185, 100, 80)], green, outline=False),
        eyes((185, 327), 178, r=34, look=(3, 4)),
        group([path([(150, 270), (200, 320), (256, 330), (312, 320), (362, 270)], closed=False, smooth=0.7)],
              None, line=10, pivot=(256, 300), s=loop([[100, 100], [108, 115]]), name="mouth"),
        cheeks((150, 362), 300),
    ], bob=22, squash=8)


def bee():
    yellow = "#FFD23F"
    buzz = anim([(t, [100, 100] if (t // 3) % 2 == 0 else [100, 35]) for t in range(0, OP + 1, 3)], 0.2)
    return character("bee", [
        group([ellipse(215, 175, 110, 150)], "#DDF4FF", pivot=(235, 230), s=buzz, name="wing-l"),
        group([ellipse(300, 175, 110, 150)], "#DDF4FF", pivot=(280, 230), s=buzz, name="wing-r"),
        group([path([(395, 300), (440, 290), (395, 325)], smooth=0.1)], INK, line=6, name="sting"),
        group([ellipse(256, 300, 300, 210)], yellow, name="body"),
        group([path([(250, 216), (240, 300), (250, 384)], closed=False, smooth=0.8),
               path([(310, 218), (301, 300), (310, 382)], closed=False, smooth=0.8),
               path([(362, 246), (357, 300), (362, 354)], closed=False, smooth=0.8)], None, line=26, name="stripes"),
        group([ellipse(175, 285, 170, 170)], yellow, name="head"),
        group([path([(150, 205), (125, 135)], closed=False, smooth=0), path([(195, 205), (215, 135)], closed=False)],
              None, line=8, pivot=(172, 205), r=swing(8), name="antennae"),
        group([ellipse(125, 130, 22), ellipse(215, 130, 22)], INK, outline=False, pivot=(172, 205), r=swing(8)),
        eyes((145, 210), 270, r=28, look=(-3, 3)),
        smile(175, 320, 50, 18),
        cheeks((120, 230), 310),
    ], bob=24, squash=2)


def turtle():
    shell, skin = "#2A9D8F", "#9BE564"
    return character("turtle", [
        group([ellipse(170, 400, 70, 60), ellipse(340, 400, 70, 60)], skin, name="legs"),
        group([path([(420, 345), (455, 355), (425, 365)], smooth=0.2)], skin, line=8, name="tail"),
        group([ellipse(110, 300, 130, 120)], skin, pivot=(165, 320), r=swing(6), name="head"),
        eyes((95,), 285, r=24, look=(-4, 2)),
        group([path([(70, 330), (90, 340), (110, 332)], closed=False, smooth=0.8)], None, line=7, pivot=(165, 320), r=swing(6)),
        group([path([(150, 370), (160, 230), (256, 175), (352, 230), (365, 370)], smooth=0.6)], shell, name="shell"),
        group([path([(256, 210), (300, 245), (290, 300), (222, 300), (212, 245)]),
               path([(212, 245), (170, 270)], closed=False), path([(300, 245), (342, 270)], closed=False),
               path([(222, 300), (205, 365)], closed=False), path([(290, 300), (307, 365)], closed=False)],
              None, line=8, name="hex"),
        group([rect(256, 372, 240, 26, 13)], "#F4E285", line=9, name="rim"),
    ], bob=6, squash=3)


def monkey():
    fur, face = "#8D5524", "#F1C27D"
    return character("monkey", [
        group([path([(330, 420), (420, 410), (430, 330), (385, 320)], closed=False, smooth=0.8)], None, line=20,
              pivot=(330, 420), r=swing(12), name="tail"),
        group([ellipse(256, 410, 220, 140)], fur, name="body"),
        group([ellipse(125, 235, 90), ellipse(387, 235, 90)], fur, name="ears"),
        group([ellipse(125, 235, 50), ellipse(387, 235, 50)], face, outline=False, name="ears-in"),
        group([ellipse(256, 230, 240, 220)], fur, name="head"),
        group([ellipse(215, 215, 100, 110), ellipse(297, 215, 100, 110), ellipse(256, 280, 170, 110)], face,
              outline=False, name="face"),
        eyes((215, 297), 210, r=30),
        group([ellipse(245, 262, 10, 8), ellipse(267, 262, 10, 8)], INK, outline=False, name="nostrils"),
        smile(256, 290, 80, 26, colour="#C0392B", line=8),
    ], bob=18)


def elephant():
    grey = "#A9B4C2"
    return character("elephant", [
        group([ellipse(130, 240, 170, 210)], grey, pivot=(185, 220), s=loop([[100, 100], [85, 100]]), name="ear-l"),
        group([ellipse(382, 240, 170, 210)], grey, pivot=(327, 220), s=loop([[100, 100], [85, 100]]), name="ear-r"),
        group([ellipse(130, 240, 100, 140)], "#F2B5C4", outline=False, pivot=(185, 220),
              s=loop([[100, 100], [85, 100]])),
        group([ellipse(382, 240, 100, 140)], "#F2B5C4", outline=False, pivot=(327, 220),
              s=loop([[100, 100], [85, 100]])),
        group([ellipse(256, 410, 220, 130)], grey, name="body"),
        group([ellipse(256, 230, 220, 210)], grey, name="head"),
        group([path([(256, 290), (262, 360), (300, 420), (335, 400)], closed=False, smooth=0.8)], None, line=52,
              pivot=(256, 290), r=swing(12), name="trunk-ink"),
        group([path([(256, 290), (262, 360), (300, 420), (335, 400)], closed=False, smooth=0.8), stroke(grey, 32)],
              None, outline=False, pivot=(256, 290), r=swing(12), name="trunk"),
        eyes((210, 302), 220, r=28),
        cheeks((185, 327), 268),
    ], bob=8, squash=3)


# ------------------------------------------------------------ reactions

def reaction(name, parts, layer_extra=None, bob=10, squash=6):
    return character(name, parts, bob=bob, squash=squash, layer_extra=layer_extra)


def question():
    q = [(190, 190), (215, 120), (290, 110), (330, 170), (300, 230), (256, 260), (256, 320)]
    return reaction("question", [
        group([path(q, closed=False, smooth=0.8)], None, line=78, pivot=(256, 260), r=swing(10), name="q-ink"),
        group([path(q, closed=False, smooth=0.8), stroke("#FFC928", 52)], None, outline=False,
              pivot=(256, 260), r=swing(10), name="q"),
        group([ellipse(256, 410, 70)], "#FFC928", pivot=(256, 410), s=loop([[100, 100], [118, 118]]), name="dot"),
    ], bob=16)


def idea():
    rays = []
    for n in range(8):
        a = math.radians(-90 + (n - 3.5) * 28)
        if n in (0, 7):
            continue
        r1, r2 = 150, 205
        rays.append(path([(256 + r1 * math.cos(a), 215 + r1 * math.sin(a)),
                          (256 + r2 * math.cos(a), 215 + r2 * math.sin(a))], closed=False))
    return reaction("idea", [
        group(rays, None, line=14, pivot=(256, 215), s=loop([[90, 90], [112, 112]]),
              o=loop([60, 100]), name="rays"),
        group([path([(206, 300), (200, 250), (170, 210), (170, 160), (210, 105), (256, 92), (302, 105),
                     (342, 160), (342, 210), (312, 250), (306, 300)], smooth=0.6)], "#FFE14D", name="bulb"),
        group([ellipse(220, 160, 40, 60)], "#FFFFFF", outline=False, o=static(80), name="shine"),
        group([rect(256, 322, 110, 30, 10), rect(256, 356, 96, 30, 10)], "#9AA5B1", name="base"),
        group([rect(256, 386, 56, 24, 12)], "#5C6770", name="tip"),
    ], bob=6, squash=0)


def heart():
    shape = bezier(
        [(256, 440), (112, 245), (185, 132), (256, 188), (327, 132), (400, 245)],
        [(70, -55), (0, 70), (-48, 0), (0, -30), (-48, 0), (0, -70)],
        [(-70, -55), (0, -70), (48, 0), (0, -30), (48, 0), (0, 70)],
    )
    beat = anim([(0, [100, 100]), (8, [118, 118]), (14, [100, 100]), (22, [112, 112]), (30, [100, 100]),
                 (45, [100, 100]), (53, [118, 118]), (59, [100, 100]), (67, [112, 112]), (75, [100, 100]),
                 (OP, [100, 100])], 0.35)
    return reaction("heart", [
        group([shape], "#FF4D6D", pivot=(256, 280), s=beat, name="heart"),
        group([ellipse(185, 200, 50, 32)], "#FFFFFF", outline=False, o=static(85), pivot=(256, 280), s=beat),
    ], bob=6, squash=0)


def zzz():
    layers = []
    for n, (size, x, delay) in enumerate(((120, 190, 0), (90, 290, 20), (64, 370, 40))):
        h = size / 2
        z = [(-h, -h), (h, -h), (-h, h), (h, h)]
        shapes = stack(
            group([path(z, closed=False)], None, line=size * 0.36),
            group([path(z, closed=False), stroke("#7FD1FF", size * 0.2)], None, outline=False),
        )
        layers.append(rising(f"z{n}", shapes, x, 420, 48, delay, rise=290, drift=30, spin=12))
    return document("zzz", layers)


def surprise():
    burst = []
    for n in range(10):
        a = math.radians(n * 36 + 18)
        burst.append(path([(256 + 170 * math.cos(a), 265 + 170 * math.sin(a)),
                           (256 + 225 * math.cos(a), 265 + 225 * math.sin(a))], closed=False))
    pop = anim([(0, [60, 60]), (8, [115, 115]), (14, [100, 100]), (60, [100, 100]), (68, [112, 112]),
                (76, [100, 100]), (OP, [60, 60])], 0.4)
    return reaction("surprise", [
        group(burst, None, line=14, pivot=(256, 265), s=loop([[85, 85], [110, 110]]), o=loop([100, 50]), name="burst"),
        group([path([(225, 120), (287, 120), (275, 300), (237, 300)], smooth=0.25)], "#FF4D4D", pivot=(256, 265),
              s=pop, name="bar"),
        group([ellipse(256, 370, 72)], "#FF4D4D", pivot=(256, 265), s=pop, name="dot"),
    ], bob=0, squash=0)


ALL = {
    "cat": cat, "dog": dog, "fish": fish, "bird": bird, "owl": owl, "frog": frog, "bee": bee,
    "turtle": turtle, "monkey": monkey, "elephant": elephant,
    "question": question, "idea": idea, "heart": heart, "zzz": zzz, "surprise": surprise,
}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in ALL.items():
        (OUT / f"{name}.json").write_text(json.dumps(make(), separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(ALL)} animations to {OUT}")

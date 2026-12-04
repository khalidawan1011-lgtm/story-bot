"""How sharp a rendered video looks: blurry or upscaled (pixelated) frames.

The measure is the "detail ratio" of a frame's central region: the variance
of its Laplacian at full resolution over the variance of the Laplacian of the
same region at half resolution. Natural, sharp pictures are roughly
scale-invariant, so both are of the same order (ratio ~0.4-0.6 after H.264);
a picture upscaled k times has almost nothing in the top octave, so the ratio
collapses (~0.2 at 2.6x). It does not depend on how much texture or contrast
the scene has, which a raw Laplacian variance does (sea vs mountains).

Measured on real renders (median over 12 frames):
  map Shorts, sharp ............ 0.45-0.54   (Portugal, Canada, Brazil; reference video 0.48)
  map Short zoomed 2.6x (bug) .. 0.19        (Moldova in an Eastern Europe story)
  stock-footage channels ....... 0.24-0.34   (single frames down to 0.16)
"""
from __future__ import annotations

import io
import subprocess
from pathlib import Path

FLAT = 4.0  # half-resolution Laplacian variance under this: a fade, black or empty sky, not judged


def detail_ratio(image) -> tuple[float, float] | None:
    """(ratio, detail) for a PIL image, or None when the region is too flat to judge."""
    import numpy as np
    from PIL import Image

    gray = image.convert("L")
    w, h = gray.size
    # The middle of the frame: clear of the title (top) and the captions (lower band).
    crop = gray.crop((int(w * 0.15), int(h * 0.25), int(w * 0.85), int(h * 0.68)))
    full = np.asarray(crop, dtype=np.float32)
    half = np.asarray(crop.resize((max(3, crop.width // 2), max(3, crop.height // 2)), Image.BOX),
                      dtype=np.float32)

    def lap(g):
        return 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]

    full_v, half_v = float(lap(full).var()), float(lap(half).var())
    if half_v < FLAT:
        return None
    return full_v / half_v, half_v


def sample_frames(video: Path, count: int = 12) -> list[tuple[float, object]]:
    """`count` frames spread over the video (skipping the first and last 5%)."""
    from PIL import Image

    from .visuals import ffmpeg_bin, ffprobe_bin

    duration = float(subprocess.run([ffprobe_bin(), "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", str(video)], capture_output=True, text=True,
                                    timeout=60).stdout.strip() or 0)
    frames = []
    for i in range(count):
        at = duration * (0.05 + 0.9 * i / max(1, count - 1))
        png = subprocess.run([ffmpeg_bin(), "-v", "error", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1",
                              "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, timeout=120).stdout
        if png:
            frames.append((at, Image.open(io.BytesIO(png))))
    return frames


def measure(video: Path, count: int = 12) -> dict:
    """{"median", "frames": [{"at", "ratio"}], "judged"}; median None when nothing could be judged."""
    rows = []
    for at, image in sample_frames(video, count):
        got = detail_ratio(image)
        if got:
            rows.append({"at": round(at, 2), "ratio": round(got[0], 3)})
    ratios = sorted(r["ratio"] for r in rows)
    median = ratios[len(ratios) // 2] if ratios else None
    return {"median": median, "frames": rows, "judged": len(rows), "sampled": count}

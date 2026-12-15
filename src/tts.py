from __future__ import annotations

import asyncio
import os
from pathlib import Path

import edge_tts
import edge_tts.communicate

from .config import settings

# Since 12 Oct 2026 Microsoft refuses speech on the old speech.platform.bing.com
# host with a 403 everywhere, which stopped every channel's videos. Edge itself
# now speaks through api.msedgeservices.com, which accepts the same token
# (rany2/edge-tts#490, #491). Only the old address is replaced, so a later
# edge-tts release that ships its own fix is left alone.
if "speech.platform.bing.com" in edge_tts.communicate.WSS_URL:
    from edge_tts.constants import TRUSTED_CLIENT_TOKEN

    edge_tts.communicate.WSS_URL = (
        "wss://api.msedgeservices.com/tts/cognitiveservices/websocket/v1"
        f"?Ocp-Apim-Subscription-Key={TRUSTED_CLIENT_TOKEN}"
    )


# Microsoft answers "429 Too Many Requests" (and now and then 503) when one
# address asks for speech too fast. GitHub runners share addresses, so a whole
# video used to fail on the first refusal. Requests are now spaced out, and a
# refusal is retried after a growing pause before the video is given up.
_MIN_GAP_SECONDS = 2.0
# A long video asks for ~25 voices in a row; on a busy runner address the
# service refused one for over five minutes (a Crime long video was lost), so
# the last waits run to four minutes.
_RETRY_WAITS = (10, 20, 40, 60, 90, 120, 180, 240)
_last_request = 0.0


def _busy_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(code in text for code in ("429", "503", "502", "504", "too many", "timed out", "timeout"))


def _with_retries(action, label: str):
    import random
    import time

    global _last_request
    for attempt in range(len(_RETRY_WAITS) + 1):
        wait = _MIN_GAP_SECONDS - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        try:
            return action()
        except Exception as exc:
            if attempt == len(_RETRY_WAITS) or not _busy_error(exc):
                raise
            pause = _RETRY_WAITS[attempt] + random.uniform(0, 3)
            print(f"[tts] {label}: speech service busy ({str(exc)[:60]}); retry {attempt + 1} in {pause:.0f}s")
            time.sleep(pause)


def prosody_for(channel) -> dict:
    """Speaking rate and pitch for a channel: the cinematic motivation look
    reads slower and deeper, with room between the lines."""
    from .video import is_cinematic

    if is_cinematic(channel):
        return {"rate": "-12%", "pitch": "-6Hz"}
    if channel is None:
        return {}
    # The channel's own pace: its voice_rate/voice_pitch, else its edit style's.
    from .channel_style import style_for

    style = style_for(channel)
    return {"rate": str(getattr(channel, "voice_rate", "") or style.get("rate") or "") or None,
            "pitch": str(getattr(channel, "voice_pitch", "") or style.get("pitch") or "") or None}


def _communicate(text: str, voice: str, rate: str | None, pitch: str | None):
    if voice.startswith("ur-"):
        from .language import urdu_for_voice

        text = urdu_for_voice(text)
        rate = rate or settings.urdu_rate
    return edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate or settings.edge_rate,
        pitch=pitch or "+0Hz",
        volume=settings.edge_volume,
    )


async def _speak(text: str, output_path: Path, voice: str, rate: str | None = None, pitch: str | None = None) -> None:
    await _communicate(text, voice, rate, pitch).save(str(output_path))


def generate_voice(text: str, output_path: Path, voice: str | None = None,
                   rate: str | None = None, pitch: str | None = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    voice = voice or settings.edge_voice
    try:
        _with_retries(lambda: asyncio.run(_speak(text, output_path, voice, rate, pitch)), output_path.name)
    except Exception as exc:
        if not _kokoro_allowed(voice):
            raise
        print(f"[tts] {output_path.name}: Edge voice failed ({str(exc)[:80]}); using the Kokoro voice instead")
        _kokoro_speak(text, output_path, voice, rate)
    return output_path


# Backup voice: Kokoro (Apache-2.0 weights, runs on CPU, no account). Used only
# when Microsoft's Edge voice still refuses after every retry, so a video is
# not lost if that service goes down. English voices only (Kokoro has no Urdu);
# an Urdu video still fails as before. KOKORO_FALLBACK=off turns it off.
KOKORO_FILES = ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
_FEMALE = ("jenny", "aria", "ava", "emma", "michelle", "ana", "sonia", "libby", "natasha", "clara", "sara",
           "nancy", "jane", "amber", "ashley", "cora", "elizabeth", "monica", "maisie", "hollie", "olivia")
_kokoro_model = None
last_engine = "edge"


def _kokoro_allowed(voice: str) -> bool:
    off = (os.getenv("KOKORO_FALLBACK") or "on").strip().lower() in ("off", "false", "0", "no")
    return not off and voice.lower().startswith("en-")


def _kokoro_voice(edge_voice: str) -> tuple[str, str]:
    """(Kokoro voice, language) closest to an Edge voice: same accent and gender."""
    name = edge_voice.lower()
    female = any(f in name for f in _FEMALE)
    if name.startswith("en-gb"):
        return ("bf_emma" if female else "bm_george"), "en-gb"
    return ("af_heart" if female else "am_michael"), "en-us"


def _kokoro():
    global _kokoro_model
    if _kokoro_model is None:
        import urllib.request

        from kokoro_onnx import Kokoro

        folder = Path(os.getenv("KOKORO_DIR") or Path.home() / ".cache" / "kokoro")
        folder.mkdir(parents=True, exist_ok=True)
        for name in KOKORO_FILES:
            path = folder / name
            if not path.exists() or path.stat().st_size == 0:
                print(f"[tts] downloading the Kokoro voice model ({name})")
                part = path.with_suffix(path.suffix + ".part")
                urllib.request.urlretrieve(KOKORO_URL + name, part)
                part.replace(path)
        _kokoro_model = Kokoro(str(folder / KOKORO_FILES[0]), str(folder / KOKORO_FILES[1]))
    return _kokoro_model


def _kokoro_speak(text: str, output_path: Path, edge_voice: str, rate: str | None = None) -> float:
    """Speak `text` into output_path (any format ffmpeg writes); returns its length in seconds."""
    import subprocess
    import tempfile
    import wave

    import numpy as np

    from .visuals import ffmpeg_bin

    global last_engine
    voice, lang = _kokoro_voice(edge_voice)
    speed = 1.0
    try:  # Edge's "-12%" / "+5%" -> Kokoro speed 0.88 / 1.05
        speed = max(0.6, min(1.5, 1 + float(str(rate or settings.edge_rate).strip().rstrip("%")) / 100))
    except ValueError:
        pass
    samples, rate_hz = _kokoro().create(text, voice=voice, speed=speed, lang=lang)
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "kokoro.wav"
        with wave.open(str(wav), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate_hz)
            out.writeframes(pcm)
        subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-i", str(wav), "-ar", "24000", str(output_path)],
                       check=True, timeout=300)
    last_engine = "kokoro"
    return len(samples) / rate_hz


# One spoken word with its start time and duration, both in SECONDS relative to
# the start of this audio clip. Used to drive karaoke-style caption highlighting.
WordMark = tuple[str, float, float]


def _split_boundary_into_words(text: str, start: float, length: float) -> list[WordMark]:
    """Spread a sentence/word boundary's time across its words in proportion to
    word length, so each word can be highlighted in turn. Edge-TTS 7.x usually
    reports SentenceBoundary (not per word), so this gives smooth word karaoke."""
    words = [w for w in text.split() if w]
    if not words:
        return []
    if len(words) == 1:
        return [(words[0], start, length)]
    total_chars = sum(len(w) for w in words) or len(words)
    marks: list[WordMark] = []
    cursor = start
    for word in words:
        share = length * (len(word) / total_chars)
        marks.append((word, cursor, share))
        cursor += share
    return marks


async def _speak_with_marks(text: str, output_path: Path, voice: str, rate: str | None = None, pitch: str | None = None) -> list[WordMark]:
    communicate = _communicate(text, voice, rate, pitch)
    marks: list[WordMark] = []
    with open(output_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_file.write(chunk["data"])
            elif ctype in ("WordBoundary", "SentenceBoundary"):
                # Edge-TTS reports offset/duration in 100-nanosecond units.
                start = chunk["offset"] / 1e7
                length = chunk["duration"] / 1e7
                text_piece = chunk.get("text", "")
                if ctype == "WordBoundary":
                    marks.append((text_piece, start, length))
                else:
                    marks.extend(_split_boundary_into_words(text_piece, start, length))
    return marks


def generate_voice_with_marks(
    text: str, output_path: Path, voice: str | None = None,
    rate: str | None = None, pitch: str | None = None,
) -> tuple[Path, list[WordMark]]:
    """Generate the voice-over AND capture per-word timings for karaoke captions.

    Returns (audio_path, marks). If the service sends no word boundaries, marks is
    an empty list and callers should fall back to a plain caption.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        marks = _with_retries(
            lambda: asyncio.run(_speak_with_marks(text, output_path, voice or settings.edge_voice, rate, pitch)),
            output_path.name,
        )
    except Exception:
        # Never let caption timing break audio generation — fall back to a plain save.
        global last_engine
        last_engine = "edge"
        generate_voice(text, output_path, voice, rate, pitch)
        if last_engine == "kokoro":
            # Kokoro gives no word times: spread the words over the clip so the
            # karaoke captions still follow the voice.
            from .visuals import ffprobe_bin
            import subprocess

            probe = subprocess.run([ffprobe_bin(), "-v", "error", "-show_entries", "format=duration",
                                    "-of", "default=nw=1:nk=1", str(output_path)],
                                   capture_output=True, text=True, timeout=60)
            length = float(probe.stdout.strip() or 0)
            return output_path, _split_boundary_into_words(text, 0.0, length) if length else []
        return output_path, []
    if not output_path.exists() or output_path.stat().st_size == 0:
        generate_voice(text, output_path, voice, rate, pitch)
        return output_path, []
    return output_path, marks


"""Send the full PC package (scripts/make_pc_package.py) to the owner's Telegram.

    python scripts/send_pc_package.py              # on GitHub Actions (pc-package.yml)
    python scripts/send_pc_package.py --from-pc    # on the owner's PC, from its own files

The package holds .env, the YouTube logins and the API keys, so it is never put
at a public URL: it goes as a FILE to the owner's private chat
(settings.telegram_chat_id) with Telegram's sendDocument, then is deleted from
disk. It is written to a temporary folder, never inside the project folder.

On the new PC: unzip, run START_DASHBOARD.bat. The packed .env is this setup's
own, with only DASHBOARD_AUTOMATION=false (and no Windows ffmpeg paths), so the
second PC does not upload on its own.

Size: a Telegram bot may send files up to 50 MB. The package is written with
maximum zip compression and without anything rebuilt or downloaded on first use
(.venv, runs/, logs/, caches, node_modules, models/). The music (~76 MB of mp3)
and the history database (~50 MB on GitHub, mostly stored thumbnail cards)
cannot shrink, so a bigger package is sent as several complete zips
(..._part1of3.zip ...), each under 48 MB, each its own message. Unzipped into the
same folder they make the full setup; part 1 holds the code, database and
private files, the later parts the music and pictures.

GitHub (CI) package vs. --from-pc
    The same files, rules and .env change, with these differences:
    - Code: CI packs the pushed commit; the PC packs its own git checkout.
    - Database and data/*.json: CI packs the bot-state branch, i.e. the daily
      runs' history (the database the GitHub runs really use, with the stored
      thumbnail cards). The PC packs its own copies.
    - Private files: CI packs what BOT_SECRETS_B64 holds (.env, channels.json,
      client secrets, YouTube tokens, social/Telegram settings, API key files,
      brand kit), as of the PC's last "Send to GitHub"; the PC packs its files.
    - Missing on CI (never sent to GitHub), present in a --from-pc package:
        data/youtube_accounts.json   extra YouTube accounts per channel; without
                                     it each channel has its "main" account,
                                     exactly as the GitHub runs upload
        data/account_emails.json, data/project_emails.json
                                     Gmail labels shown next to accounts/projects
        data/api_keys.json, data/connected_bots.json   Bot API keys
        data/github_identity.json, data/welcome_runs.json
        data/guide/* (setup screenshots), assets/** (kids picture bank)
      The CI package starts and works without them: those features start empty
      on the new PC, exactly as on a fresh install.
    - .bat files from a Linux checkout have LF line ends; they are packed with
      CRLF so cmd finds START_DASHBOARD.bat's labels.

Nothing secret is printed: not the token, not the chat id, not file contents.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import make_pc_package  # noqa: E402

# Telegram's bot upload limit is 50 MB; keep room for the form around the file.
MAX_PART_BYTES = 48_000_000
API_BASE = "https://api.telegram.org"
CAPTION_LIMIT = 1024
NOTE = ("Nayi PC par unzip karein aur START_DASHBOARD.bat chalayein. "
        "Yeh file password jaisi hai, kisi ko na bhejein.")


def build_multipart(fields: dict[str, str], file_field: str, filename: str, data: bytes,
                    content_type: str = "application/zip") -> tuple[bytes, str]:
    """A multipart/form-data body with text fields and one file; (body, header)."""
    boundary = f"----storybot{uuid.uuid4().hex}"
    out: list[bytes] = []
    for name, value in fields.items():
        out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n".encode())
        out.append(str(value).encode("utf-8") + b"\r\n")
    safe_name = filename.replace('"', "").replace("\r", "").replace("\n", "")
    out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; "
               f"filename=\"{safe_name}\"\r\nContent-Type: {content_type}\r\n\r\n".encode())
    out.append(data + b"\r\n")
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


def send_document(token: str, chat_id: str, path: Path, caption: str,
                  api_base: str = API_BASE, timeout: int = 600, tries: int = 3) -> dict:
    """Upload one file to the chat with sendDocument. Errors never show the token."""
    body, content_type = build_multipart(
        {"chat_id": chat_id, "caption": caption[:CAPTION_LIMIT]}, "document", path.name, path.read_bytes())
    url = f"{api_base}/bot{token}/sendDocument"
    last = ""
    for attempt in range(1, tries + 1):
        request = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": content_type})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                answer = json.loads(response.read())
            if answer.get("ok"):
                return answer
            last = str(answer.get("description") or "not ok")
        except urllib.error.HTTPError as exc:
            try:
                last = f"HTTP {exc.code}: {json.loads(exc.read()).get('description', '')}"
            except Exception:
                last = f"HTTP {exc.code}"
            if 400 <= exc.code < 500 and exc.code != 429:
                break  # a wrong chat or a too-big file does not get better by retrying
        except Exception as exc:
            last = type(exc).__name__ + ": " + str(exc)
        if attempt < tries:
            time.sleep(10 * attempt)
    raise RuntimeError(f"sendDocument failed for {path.name}: {last.replace(token, '***')}")


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def captions(parts: int, from_pc: bool) -> list[str]:
    commit = _git("log", "-1", "--format=%h %s") or (os.getenv("GITHUB_SHA", "")[:7] or "unknown")
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    head = [
        "Story Bot - full PC setup (PRIVATE)",
        f"Commit: {commit[:300]}",
        f"Date: {when}",
        "From: " + ("this PC" if from_pc else "GitHub (daily runs' database)"),
    ]
    out = []
    for index in range(1, parts + 1):
        lines = list(head)
        if parts > 1:
            lines.insert(1, f"Part {index} of {parts}")
            lines.append(f"Yeh {parts} parts hain. Sab {parts} zip files ek hi folder (jaise C:\\StoryBot) "
                         "mein unzip karein; Windows merge ka pooche to Yes. Phir START_DASHBOARD.bat.")
        lines.append(NOTE)
        out.append("\n".join(lines))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-pc", action="store_true",
                        help="pack this PC's own files (the default is the GitHub Actions run)")
    parser.add_argument("--out-dir", help="build into this folder and do NOT send (to check the size)")
    args = parser.parse_args(argv)

    on_github = os.getenv("GITHUB_ACTIONS", "").lower() == "true"
    if not on_github and not args.from_pc and not args.out_dir:
        raise SystemExit("Not on GitHub Actions. On your PC use: python scripts/send_pc_package.py --from-pc")
    if not (ROOT / ".env").is_file():
        raise SystemExit(".env is missing: the package would not start on a new PC "
                         "(on GitHub: the BOT_SECRETS_B64 step must run first).")
    if not (ROOT / "bot.sqlite3").is_file():
        raise SystemExit("bot.sqlite3 is missing: the package would start without its history.")

    if args.out_dir:
        folder = Path(args.out_dir).resolve()
        keep = True
    else:
        from src import notifier
        from src.config import settings

        if not notifier.is_configured():
            raise SystemExit("Telegram is not set up (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID).")
        folder = Path(tempfile.mkdtemp(prefix="storybot_pc_", dir=os.getenv("RUNNER_TEMP") or None)).resolve()
        keep = False
    if folder == ROOT.resolve() or ROOT.resolve() in folder.parents:
        raise SystemExit("The package must not be written inside the project folder.")
    folder.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    target = folder / f"StoryBot_PRIVATE_full_setup_{stamp}.zip"
    try:
        written = make_pc_package.write_package(target, max_part_bytes=MAX_PART_BYTES)
        total = sum(p.stat().st_size for p in written)
        print(f"Package: {len(written)} zip(s), {total / 1e6:.1f} MB in all "
              f"({', '.join(f'{p.stat().st_size / 1e6:.1f}' for p in written)} MB)")
        if keep:
            print(f"Built in {folder} (not sent).")
            return 0
        for path, caption in zip(written, captions(len(written), args.from_pc)):
            send_document(settings.telegram_bot_token, settings.telegram_chat_id, path, caption)
            print(f"Sent {path.name} to the owner's Telegram chat.")
        return 0
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)
            print("Deleted the package from disk.")


if __name__ == "__main__":
    sys.exit(main())

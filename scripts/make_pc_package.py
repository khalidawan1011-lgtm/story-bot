"""Pack everything a second PC needs to run this dashboard, in one zip.

    .venv\\Scripts\\python.exe scripts\\make_pc_package.py

Unlike build_release.py (a program-only zip that is safe to share), this one
is a full copy of THIS setup: the code, every channel and topic bank, the
history database, and the private files (.env, Google projects and YouTube
logins, Facebook Page token, API keys). Treat the zip like a password: keep
it on your own drives, never send it to anyone or upload it anywhere.

On the new PC: unzip, run START_DASHBOARD.bat. It builds the Python
environment the first time. The packed .env has DASHBOARD_AUTOMATION=false,
so the second PC does not make or upload videos on its own while the daily
GitHub run is doing that; every button still works.
"""
from __future__ import annotations

import subprocess
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ci_secrets  # noqa: E402

# Working files that are not in git but make the dashboard "yours".
EXTRA_GLOBS = [
    "bot.sqlite3",
    "channels.json",                 # the PC's copy, with channels made on the dashboard
    "data/*.json",                   # topic banks, accounts, emails, history
    "data/*_api_key.txt", "data/*_api_token.txt", "data/cloudflare_account_id.txt",
    "data/guide/*",                  # setup-guide screenshots
    "assets/**/*",                   # kids picture bank
]
# Re-created or downloaded on first use; would only make the zip huge.
SKIP_PARTS = {".venv", "runs", "logs", "dist", "build", "__pycache__", ".git", "models",
              "node_modules", "out", ".cache", ".pytest_cache", ".mypy_cache"}
# This PC's own switches stay here; the new PC starts with automation OFF.
SKIP_NAMES = {"dashboard_automation.txt", "github_sync.json"}
# Already compressed: deflate cannot shrink them, so they go last (part 2+ when
# the package is split) and part 1 alone holds a working dashboard.
MEDIA_SUFFIXES = {".mp3", ".mp4", ".wav", ".m4a", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".ttf", ".otf"}
# A file too big for one part is packed as <name>.piece1of2, .piece2of2 ...
PIECE_MARK = ".piece"
# A .bat with LF line ends (a Linux checkout) can make cmd lose its :labels.
CRLF_SUFFIXES = {".bat", ".cmd"}


def _tracked_files(root: Path) -> list[Path]:
    out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True).stdout
    return [root / line for line in out.splitlines() if line.strip()]


def _private_files(root: Path) -> list[Path]:
    """ci_secrets' list of private files (the BOT_SECRETS_B64 set), under `root`."""
    found = [root / name for name in ci_secrets.SECRET_FILES]
    for pattern in ci_secrets.SECRET_GLOBS:
        found += [p for p in sorted(root.glob(pattern)) if not p.name.endswith(".bak")]
    return [p for p in found if p.is_file()]


def collect_files(root: Path = ROOT) -> dict[str, Path]:
    """Zip name -> file on disk: git's files, the private files, the working files."""
    files: dict[str, Path] = {}
    for path in [*_tracked_files(root), *_private_files(root)]:
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path
    for pattern in EXTRA_GLOBS:
        for path in root.glob(pattern):
            if path.name in SKIP_NAMES:
                continue
            if path.is_file() and not SKIP_PARTS & set(path.relative_to(root).parts):
                files[path.relative_to(root).as_posix()] = path
    return files


def _content(name: str, path: Path) -> bytes:
    data = path.read_bytes()
    if name == ".env":
        # The second PC follows GitHub instead of uploading on its own,
        # and finds its own ffmpeg (setup writes the path).
        lines = [
            line for line in data.decode("utf-8").splitlines()
            if not line.startswith(("DASHBOARD_AUTOMATION=", "FFMPEG_BIN=", "FFPROBE_BIN="))
        ]
        lines.append("DASHBOARD_AUTOMATION=false")
        return ("\n".join(lines) + "\n").encode("utf-8")
    if Path(name).suffix.lower() in CRLF_SUFFIXES and b"\r\n" not in data:
        return data.replace(b"\n", b"\r\n")
    return data


def _deflated_size(data: bytes) -> int:
    """Exactly what zipfile stores for this entry at compresslevel 9."""
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return len(packer.compress(data)) + len(packer.flush())


def write_package(target: Path, root: Path = ROOT, max_part_bytes: int | None = None,
                  readme: str | None = None) -> list[Path]:
    """Write the package to `target`, with maximum zip compression.

    With max_part_bytes, a package that would be bigger is written as several
    complete zips (<stem>_part1of3.zip ...), each one under the limit; unzipped
    into the same folder they make the full setup. Returns the zip(s) written.
    """
    files = collect_files(root)
    entries = [("OPEN_ME_FIRST.txt", (readme or README).encode("utf-8"))]
    order = sorted(files, key=lambda n: (Path(n).suffix.lower() in MEDIA_SUFFIXES, n))
    parts: list[list[tuple[str, bytes]]] = [[]]
    used = 0
    items: list[tuple[str, bytes, int]] = []
    for name, data in [*entries, *((n, _content(n, files[n])) for n in order)]:
        # Local header + central directory entry (+ zip64 extras), generously.
        size = _deflated_size(data) + 2 * len(name.encode("utf-8")) + 200
        if max_part_bytes and size + 1024 > max_part_bytes:
            # One file bigger than a part (the history database can be): cut it
            # into pieces, each in its own part. START_DASHBOARD.bat joins them
            # (scripts/join_pieces.py) before the dashboard opens.
            step = max_part_bytes - 256 * 1024
            count = (len(data) + step - 1) // step
            for i in range(count):
                piece = data[i * step:(i + 1) * step]
                piece_name = f"{name}{PIECE_MARK}{i + 1}of{count}"
                items.append((piece_name, piece, _deflated_size(piece) + 2 * len(piece_name) + 200))
            continue
        items.append((name, data, size))
    for name, data, size in items:
        if max_part_bytes and size + 1024 > max_part_bytes:
            raise SystemExit(f"{name} alone is too big for one part ({size / 1048576:.1f} MB)")
        if max_part_bytes and parts[-1] and used + size + 1024 > max_part_bytes:
            parts.append([])
            used = 0
        parts[-1].append((name, data))
        used += size

    written: list[Path] = []
    for index, part in enumerate(parts, 1):
        path = target if len(parts) == 1 else target.with_name(
            f"{target.stem}_part{index}of{len(parts)}{target.suffix}")
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, data in part:
                archive.writestr(name, data)
        written.append(path)
    return written


def main() -> None:
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    target = ROOT.parent / f"StoryBot_PRIVATE_full_setup_{stamp}.zip"
    (written,) = write_package(target)
    size = written.stat().st_size / 1048576
    print(f"Wrote {written} ({len(collect_files())} files, {size:.0f} MB)")
    print("PRIVATE: it holds your logins and keys. Copy it by USB or your own drive only.")


README = """STORY BOT STUDIO - full copy of your setup (PRIVATE)

This zip holds your YouTube logins, Google projects, Facebook Page token and
API keys. Do not send it to anyone and do not upload it anywhere.

On the new PC
1. Unzip this file to a simple folder, e.g. C:\\StoryBot
   If it came in parts (..._part1of3.zip, ..._part2of3.zip ...), unzip
   EVERY part into that SAME folder (say Yes if Windows asks to merge).
2. Double-click START_DASHBOARD.bat. That is all.
   The first start installs Python (if missing), the packages and FFmpeg by
   itself (10-20 minutes, needs internet), puts a "Story Bot Dashboard"
   shortcut on the Desktop and opens http://127.0.0.1:8000.
   Next time just use the Desktop shortcut.
   If Windows asks "Do you want to allow this app..." for Python or FFmpeg,
   press Yes.

Automation
The daily videos are made and uploaded by GitHub, so this copy starts with
its automation OFF: the dashboard does only what you click. Switch it ON in
System > "This PC's automation" only if GitHub stops doing the daily run,
or both will upload.

Changes
A channel, login or key changed on one PC reaches GitHub only after
"Send to GitHub" on that PC. Use one PC for changes to keep things simple.
"""


if __name__ == "__main__":
    main()

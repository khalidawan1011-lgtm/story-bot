"""Copy this bot's code into another copy of the bot (the studio bot B, the kids/stories bot K).

Run it from this (the MASTER) bot's folder:

    python scripts/sync_bots.py --target D:\\story_bot_studio\\story_bot_studio --profile B
    python scripts/sync_bots.py --target D:\\story_bot_studio\\story_bot_studio --profile B --apply
    python scripts/sync_bots.py --restore D:\\story_bot_studio\\story_bot_studio_sync_backups\\20261203_101500

Without --apply nothing is written (a dry run): it lists the files it would
add, change, and the ones the target has that this bot does not ("removed";
deleted only with --prune). With --apply every file it replaces or deletes is
copied first into <target>_sync_backups/<time>/ (next to the target folder,
outside its git repository), with a manifest; --restore puts that back.

Only code moves. Never written: channels.json, .env, credentials, tokens,
client secrets, databases, data/ (except the shared map files, add-only),
the target's own extras (B tests/, K assets/ ...). Fonts and remotion/public
are add-only: a font the target already has is never replaced. .gitignore
gets the missing lines appended. It never runs git in the target: no add,
commit or push (the owner checks and commits there).

Finally it prints what the target still needs from its profile
(bot_profiles/<name>.json): repository variables to set on GitHub, .env lines
(only names are read from the target's .env, never values), and the
channels.json keys to add by hand.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]

# Copied (and overwritten) from this bot.
INCLUDE = (
    "src/**", "scripts/**", "docs/**", "third_party/**", ".github/workflows/**",
    "remotion/src/**", "remotion/package.json", "remotion/package-lock.json",
    "remotion/tsconfig.json", "remotion/README.md",
    "web_dashboard.py", "requirements.txt", "requirements-optional.txt", ".env.example",
    "README.md", "START_HERE.txt", "START_HERE_NEW_PC.md", "START_DASHBOARD.bat",
    "hub.py", "START_HUB.bat",
    "MULTIPLE_YOUTUBE_CHANNELS.md", "MOVE_TO_NEW_PC.md", "GITHUB_ACTIONS_SETUP.md",
    "FREE_IMAGE_SETUP.md", "ADD_MORE_UPLOAD_QUOTA.md",
)
# Copied only when the target does not have the file yet.
ADD_ONLY = ("fonts/**", "remotion/public/**", "data/models/**", "data/geo/**", "data/map_reference/**")
# Never written, never deleted, whatever the rules above say.
NEVER = (
    "channels.json", ".env", ".env.*", "client_secret*.json", "token*.json", "*.bak", "*.WRONG-kids-bak",
    "credentials/**", "*.sqlite3*", "data/**", "assets/**", "runs/**", "logs/**", "build/**", "dist/**",
    "*.spec", "site_extra/**", "tests/**", "idental/**", "CLAUDE.md", ".clinerules/**", ".clinerules",
    "PROJECT_FOLLOWUP*", "scripts/build_release.py", "scripts/make_full_backup.py", "bot_profiles/**",
    "scripts/sync_bots.py", ".git/**", ".venv/**", "**/__pycache__/**", "**/node_modules/**",
    "remotion/out/**", ".claude/**", ".vscode/**", "scratch/**", "state_backup_*/**", "*.pyc",
)
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "runs", "logs", "build", "dist", ".claude"}


def _regex(pattern: str) -> "re.Pattern":
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def _match(path: str, patterns, anywhere: bool = False) -> bool:
    """Glob match on the whole relative path ('**' crosses folders). With
    anywhere, a pattern without '/' also matches a file name in any folder."""
    name = path.rsplit("/", 1)[-1]
    for pattern in patterns:
        if _regex(pattern).match(path):
            return True
        if anywhere and "/" not in pattern and _regex(pattern).match(name):
            return True
    return False


SHARED_DATA = ("data/models/**", "data/geo/**", "data/map_reference/**")


def _kind(path: str) -> str | None:
    """'copy', 'add' or None (not this script's business)."""
    if _match(path, NEVER, anywhere=True) and not _match(path, (*SHARED_DATA, ".env.example")):
        return None
    if _match(path, INCLUDE):
        return "copy"
    if _match(path, ADD_ONLY):
        return "add"
    return None


def _source_files() -> list[str]:
    """This bot's committed files (read-only `git ls-files`), else every file on disk."""
    try:
        out = subprocess.run(["git", "-C", str(SOURCE), "ls-files", "-z"], capture_output=True, check=True)
        names = [n for n in out.stdout.decode("utf-8").split("\0") if n]
        return sorted(n for n in names if (SOURCE / n).is_file())
    except Exception:
        return sorted(_walk(SOURCE))


def _walk(root: Path) -> list[str]:
    found = []
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
            continue
        if path.is_file():
            found.append(rel)
    return found


def _is_text(data: bytes) -> bool:
    if b"\0" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _norm(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n") if _is_text(data) else data


def _crlf_target(target: Path) -> bool:
    """Does the target keep its text files with Windows line ends (git autocrlf)?"""
    probe = target / "src" / "cli.py"
    return probe.is_file() and b"\r\n" in probe.read_bytes()[:4096]


def _for_target(data: bytes, existing: bytes | None, crlf: bool) -> bytes:
    """The source bytes in the target's line-end style (text files only)."""
    if not _is_text(data):
        return data
    lf = data.replace(b"\r\n", b"\n")
    use_crlf = (b"\r\n" in existing) if existing is not None else crlf
    return lf.replace(b"\n", b"\r\n") if use_crlf else lf


def plan(target: Path) -> dict:
    src = {rel: _kind(rel) for rel in _source_files()}
    src = {rel: kind for rel, kind in src.items() if kind}
    out = {"add": [], "change": [], "same": [], "kept_add_only": [], "removed": [], "gitignore": []}
    for rel, kind in sorted(src.items()):
        there = target / rel
        if not there.is_file():
            out["add"].append(rel)
        elif kind == "add":
            if _norm(there.read_bytes()) != _norm((SOURCE / rel).read_bytes()):
                out["kept_add_only"].append(rel)
        elif _norm(there.read_bytes()) == _norm((SOURCE / rel).read_bytes()):
            out["same"].append(rel)
        else:
            out["change"].append(rel)
    for rel in _walk(target):
        if rel not in src and _kind(rel) == "copy":
            out["removed"].append(rel)
    ours = (SOURCE / ".gitignore")
    if ours.is_file():
        theirs = (target / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines() \
            if (target / ".gitignore").is_file() else []
        have = {line.strip() for line in theirs}
        out["gitignore"] = [line for line in ours.read_text(encoding="utf-8").splitlines()
                            if line.strip() and not line.startswith("#") and line.strip() not in have]
    return out


def apply(target: Path, todo: dict, prune: bool, backup_root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = backup_root / stamp
    backup.mkdir(parents=True, exist_ok=False)
    manifest = {"target": str(target), "source": str(SOURCE), "time": stamp,
                "replaced": [], "added": [], "deleted": [], "gitignore_before": None}
    crlf = _crlf_target(target)

    def keep(rel: str) -> None:
        dest = backup / "files" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target / rel, dest)

    for rel in todo["change"]:
        keep(rel)
        existing = (target / rel).read_bytes()
        (target / rel).write_bytes(_for_target((SOURCE / rel).read_bytes(), existing, crlf))
        manifest["replaced"].append(rel)
    for rel in todo["add"]:
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(_for_target((SOURCE / rel).read_bytes(), None, crlf))
        manifest["added"].append(rel)
    if prune:
        for rel in todo["removed"]:
            keep(rel)
            (target / rel).unlink()
            manifest["deleted"].append(rel)
    if todo["gitignore"]:
        ignore = target / ".gitignore"
        if ignore.is_file():
            keep(".gitignore")
            manifest["gitignore_before"] = ".gitignore"
        else:
            manifest["added"].append(".gitignore")
        text = ignore.read_text(encoding="utf-8", errors="replace") if ignore.is_file() else ""
        nl = "\r\n" if "\r\n" in text or (not text and crlf) else "\n"
        if text and not text.endswith(("\n", "\r\n")):
            text += nl
        text += nl.join(["# Added by scripts/sync_bots.py", *todo["gitignore"]]) + nl
        ignore.write_bytes(text.encode("utf-8"))
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return backup


def restore(backup: Path) -> None:
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    target = Path(manifest["target"])
    for rel in manifest["added"]:
        (target / rel).unlink(missing_ok=True)
        print(f"  removed (was added)  {rel}")
        # Folders the sync made for it go too, when nothing else is in them.
        folder = (target / rel).parent
        while folder != target and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    for rel in [*manifest["replaced"], *manifest["deleted"],
                *([manifest["gitignore_before"]] if manifest.get("gitignore_before") else [])]:
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup / "files" / rel, dest)
        print(f"  restored             {rel}")
    print(f"Restored {target} to how it was before {manifest['time']}.")


def _env_names(target: Path) -> set[str]:
    """Names set in the target's .env (values are never read out)."""
    env = target / ".env"
    if not env.is_file():
        return set()
    names = set()
    for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            names.add(line.split("=", 1)[0].strip())
    return names


def profile_report(target: Path, profile: dict) -> None:
    print(f"\nWhat {profile.get('bot', '?')} still needs (bot_profiles/{profile.get('bot', '?')}.json):")
    variables = profile.get("repository_variables") or {}
    if variables:
        print("  GitHub repository variables (Settings > Secrets and variables > Actions > Variables):")
        for name, value in variables.items():
            print(f"    {name} = {value}")
    env_lines = profile.get("env_lines") or {}
    if env_lines:
        have = _env_names(target)
        print("  .env lines (on the PC; 'Send to GitHub' packs .env for the runs):")
        for name, value in env_lines.items():
            print(f"    {name}={value}    [{'already set, check its value' if name in have else 'missing'}]")
    additions = profile.get("channels_json_additions") or {}
    if additions:
        current = {}
        try:
            current = {c.get("id"): c for c in json.loads((target / "channels.json").read_text(encoding="utf-8"))["channels"]}
        except Exception:
            pass
        print("  channels.json keys to add by hand (this script never writes channels.json):")
        for cid, keys in additions.items():
            missing = {k: v for k, v in keys.items() if (current.get(cid) or {}).get(k) != v}
            state = "no such channel in channels.json!" if current and cid not in current else (
                "already as suggested" if not missing else "")
            print(f"    {cid}: {json.dumps(missing or keys, ensure_ascii=False)}" + (f"   [{state}]" if state else ""))
    for note in profile.get("notes") or []:
        print(f"  note: {note}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--target", help="The other bot's folder.")
    parser.add_argument("--profile", help="B or K (bot_profiles/<name>.json), or a path to a profile file.")
    parser.add_argument("--apply", action="store_true", help="Write the files (default: dry run).")
    parser.add_argument("--dry-run", action="store_true", help="List only (the default).")
    parser.add_argument("--prune", action="store_true", help="With --apply: also delete files this bot does not have.")
    parser.add_argument("--backup-dir", help="Where backups go (default: <target>_sync_backups next to the target).")
    parser.add_argument("--restore", help="A backup folder made by --apply: put the target back as it was.")
    parser.add_argument("--list-same", action="store_true", help="Also list the files that are already the same.")
    args = parser.parse_args()

    if args.restore:
        restore(Path(args.restore).resolve())
        return 0
    if not args.target:
        parser.error("--target is required")
    target = Path(args.target).resolve()
    if not target.is_dir():
        parser.error(f"no folder {target}")
    if target == SOURCE:
        parser.error("the target is this bot itself")
    if not (target / "src").is_dir():
        parser.error(f"{target} does not look like a copy of the bot (no src folder)")
    profile = {}
    if args.profile:
        path = Path(args.profile)
        if not path.suffix:
            path = SOURCE / "bot_profiles" / f"{args.profile}.json"
        profile = json.loads(path.read_text(encoding="utf-8"))

    todo = plan(target)
    print(f"From {SOURCE}\nTo   {target}\n")
    for title, key in (("ADDED", "add"), ("CHANGED", "change"),
                       ("KEPT (add-only, the target's own version differs)", "kept_add_only"),
                       ("REMOVED in this bot (" + ("deleted: --prune" if args.prune else "kept; --prune deletes") + ")", "removed")):
        print(f"{title}: {len(todo[key])}")
        for rel in todo[key]:
            print(f"  {rel}")
    if args.list_same:
        print(f"SAME: {len(todo['same'])}")
        for rel in todo["same"]:
            print(f"  {rel}")
    else:
        print(f"SAME: {len(todo['same'])} files")
    if todo["gitignore"]:
        print(f".gitignore lines to append: {len(todo['gitignore'])}")
        for line in todo["gitignore"]:
            print(f"  {line}")

    if args.apply and not args.dry_run:
        backup_root = Path(args.backup_dir).resolve() if args.backup_dir else target.parent / f"{target.name}_sync_backups"
        if backup_root == target or target in backup_root.parents:
            parser.error("the backup folder must be outside the target (and its git repository)")
        backup = apply(target, todo, args.prune, backup_root)
        print(f"\nWritten. Backup of every replaced or deleted file: {backup}")
        print(f"Undo with: python scripts/sync_bots.py --restore \"{backup}\"")
        print("Nothing was committed: check the changes in the target and commit there.")
    else:
        print("\nDry run: nothing was written. Add --apply to copy.")
    if profile:
        profile_report(target, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())

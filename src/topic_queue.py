"""The line of next videos: topics the owner (or the SEO Expert) wants made next.

The line lives in data/topic_queue.json on the main branch, so a topic queued
on the dashboard reaches the GitHub runs: the dashboard writes it there through
the GitHub API (gh CLI). Each daily run takes the first waiting topic of the
right kind for a channel before it looks at competitors or the topic bank, and
records it as used in the bot's database (topic_queue_used), which travels with
the bot's state, so main never has to change when a topic is used.

Item: {"id", "channel", "title", "hook", "kind": short|long|any,
       "source": owner|seo|competitor, "from_title", "ratio", "added_at"}
"""
from __future__ import annotations

import base64
import json
import sqlite3
import subprocess
import uuid
from datetime import datetime, timezone

from .config import settings

QUEUE_FILE = settings.root / "data" / "topic_queue.json"
REPO_PATH = "data/topic_queue.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load() -> list[dict]:
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    return [item for item in data.get("items", []) if isinstance(item, dict) and item.get("id")]


def _dump(items: list[dict]) -> str:
    return json.dumps({"_note": "Next videos, written by the dashboard. The daily GitHub run makes them "
                                "in order; used ones are recorded in the bot's database.",
                       "items": items}, indent=1, ensure_ascii=False) + "\n"


# ------------------------------------------------------------ used (state)

def _conn(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or settings.db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS topic_queue_used (
        id TEXT PRIMARY KEY, channel TEXT, used_at TEXT, kind TEXT, our_title TEXT)""")
    return conn


def used(db_path=None) -> dict[str, dict]:
    try:
        conn = _conn(db_path)
    except sqlite3.Error:
        return {}
    try:
        return {r["id"]: dict(r) for r in conn.execute("SELECT * FROM topic_queue_used")}
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def view(channel_id: str, db_path=None) -> list[dict]:
    """The channel's line with each item's state (waiting / used and its title)."""
    done = used(db_path)
    rows = []
    for item in load():
        if item.get("channel") != channel_id:
            continue
        row = dict(item)
        hit = done.get(item["id"])
        row["state"] = "used" if hit else "waiting"
        row["used_at"] = (hit or {}).get("used_at", "")
        row["our_title"] = (hit or {}).get("our_title", "")
        rows.append(row)
    rows.sort(key=lambda r: (r["state"] == "used", r.get("added_at", "")))
    return rows


_TAKEN: set[str] = set()   # handed out in this process (a Short and a long video of one run)


def take(channel, kind: str) -> dict | None:
    """The first waiting topic of this kind for the channel. It counts as used once
    its script is written (record_used); a script that fails leaves it in line."""
    done = used()
    for item in load():
        if item.get("channel") != channel.id or item["id"] in done or item["id"] in _TAKEN:
            continue
        if item.get("kind", "any") not in ("any", kind):
            continue
        _TAKEN.add(item["id"])
        return item
    return None


def record_used(item_id: str, channel_id: str, kind: str, our_title: str) -> None:
    conn = _conn()
    try:
        conn.execute("INSERT OR REPLACE INTO topic_queue_used (id, channel, used_at, kind, our_title) "
                     "VALUES (?, ?, ?, ?, ?)", (item_id, channel_id, _now(), kind, our_title[:200]))
        conn.commit()
    finally:
        conn.close()


def as_idea(item: dict) -> dict:
    """The shape competitors.next_idea returns, so the daily run can use it the same way."""
    return {"video_id": f"queue:{item['id']}", "title": item.get("from_title") or item["title"],
            "ratio": float(item.get("ratio") or 0), "queue": item, "own": item.get("source") != "competitor"}


def brief(item: dict) -> str:
    """The instruction added to the script prompt for a queued topic."""
    if item.get("source") == "competitor" and item.get("from_title"):
        from .competitors import inspiration_brief

        return inspiration_brief({"title": item["from_title"], "ratio": float(item.get("ratio") or 1)})
    text = f"\nMAKE THIS VIDEO ABOUT (the channel owner chose it): {item['title']}.\n"
    if item.get("hook"):
        text += f"Open with this hook, in your own words: {item['hook']}\n"
    text += "Keep it true and inside the channel's rules; you may improve the title wording.\n"
    return text


# ------------------------------------------------------------ dashboard side

def _repo() -> str:
    url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=settings.root,
                         capture_output=True, text=True).stdout.strip()
    return url.rstrip("/").removesuffix(".git").split("github.com")[-1].lstrip(":/")


def _gh(args: list[str], stdin: str | None = None) -> str:
    out = subprocess.run(["gh", *args], cwd=settings.root, input=stdin, capture_output=True,
                         text=True, encoding="utf-8", timeout=60)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout).strip()[:300])
    return out.stdout


def _save_everywhere(items: list[dict], message: str) -> str:
    """Write the line here and on GitHub's main branch (where the runs read it)."""
    text = _dump(items)
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.write_text(text, encoding="utf-8")
    repo = _repo()
    sha = ""
    try:
        sha = json.loads(_gh(["api", f"repos/{repo}/contents/{REPO_PATH}?ref=main"])).get("sha", "")
    except RuntimeError:
        pass  # first topic: the file is created
    body = {"message": message, "branch": "main",
            "content": base64.b64encode(text.encode("utf-8")).decode("ascii")}
    if sha:
        body["sha"] = sha
    _gh(["api", "-X", "PUT", f"repos/{repo}/contents/{REPO_PATH}", "--input", "-"], json.dumps(body))
    # Keep the local checkout in step so a later git pull/commit does not clash.
    subprocess.run(["git", "pull", "-q", "--ff-only"], cwd=settings.root, capture_output=True)
    return repo


def _fresh_from_github() -> list[dict]:
    """GitHub's copy wins: another PC may have changed the line."""
    try:
        raw = json.loads(_gh(["api", f"repos/{_repo()}/contents/{REPO_PATH}?ref=main"]))
        data = json.loads(base64.b64decode(raw["content"]).decode("utf-8"))
        return [i for i in data.get("items", []) if isinstance(i, dict) and i.get("id")]
    except Exception:
        return load()


def add(channel_id: str, title: str, hook: str = "", kind: str = "any", source: str = "owner",
        from_title: str = "", ratio: float = 0) -> str:
    title = " ".join(title.split())[:200]
    if not title:
        raise ValueError("A topic needs a title.")
    items = _fresh_from_github()
    if any(i.get("channel") == channel_id and i.get("title", "").lower() == title.lower() for i in items):
        return f"'{title[:60]}' is already in the line."
    items.append({"id": uuid.uuid4().hex[:10], "channel": channel_id, "title": title,
                  "hook": " ".join(hook.split())[:300], "kind": kind if kind in ("short", "long") else "any",
                  "source": source, "from_title": from_title[:200], "ratio": round(float(ratio or 0), 2),
                  "added_at": _now()})
    repo = _save_everywhere(items, f"Next video for {channel_id}: {title[:60]}")
    return f"'{title[:60]}' is in the line on GitHub ({repo}); the next daily run for this channel makes it."


def remove(item_id: str) -> str:
    items = _fresh_from_github()
    keep = [i for i in items if i.get("id") != item_id]
    if len(keep) == len(items):
        return "That topic is not in the line."
    _save_everywhere(keep, "Topic taken out of the line")
    return "Topic taken out of the line."


def move_up(item_id: str) -> str:
    items = _fresh_from_github()
    for n, item in enumerate(items):
        if item.get("id") == item_id:
            same = [k for k in range(n) if items[k].get("channel") == item.get("channel")]
            if not same:
                return "It is already first."
            k = same[-1]
            items[k], items[n] = items[n], items[k]
            _save_everywhere(items, "Topic moved up the line")
            return "Moved up."
    return "That topic is not in the line."

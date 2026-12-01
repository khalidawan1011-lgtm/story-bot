"""Hand a channel's waiting videos to the owner for a YouTube Studio upload.

YouTube's API quota allows about five uploads a day per project; the website
has no such quota. Run on GitHub (studio-export workflow): for every video of
the channel still waiting to upload, this gets its files back from the kept
artifacts, writes the exact title / description / tags the bot would have used
and a suggested schedule time, and marks the video "studio_manual" so the bot
never uploads it as well.

    python scripts/studio_export.py --channel pondermals --out studio
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.channels import get_channel  # noqa: E402
from src.config import settings  # noqa: E402
from src.github_artifacts import KEPT_FILES, github, restore_run_files  # noqa: E402
from src.lessons import load_lesson_for  # noqa: E402
from src.seo import build_metadata  # noqa: E402

# Between the bot's own release times (13:00 / 18:00 / 23:00 UTC for
# Pondermals), so a Studio video never lands on the same minute as a bot one.
STUDIO_TIMES_UTC = ("15:30", "20:30")
PK = ZoneInfo("Asia/Karachi")


def _slots(count: int):
    day = datetime.now(timezone.utc).date() + timedelta(days=1)
    while count > 0:
        for hhmm in STUDIO_TIMES_UTC:
            if count <= 0:
                break
            h, m = map(int, hhmm.split(":"))
            yield datetime(day.year, day.month, day.day, h, m, tzinfo=timezone.utc)
            count -= 1
        day += timedelta(days=1)


def _restore_latest() -> None:
    """Unpack the newest kept-videos artifact once (each restore_run_files call
    would download the whole ~800 MB artifact again)."""
    import io
    import zipfile

    artifacts = json.loads(github("actions/artifacts?per_page=100")).get("artifacts", [])
    for artifact in sorted(artifacts, key=lambda a: a["created_at"], reverse=True):
        if artifact.get("expired") or not artifact["name"].startswith("videos-"):
            continue
        with zipfile.ZipFile(io.BytesIO(github(artifact["archive_download_url"]))) as bundle:
            for name in bundle.namelist():
                parts = Path(name).parts
                if len(parts) >= 2 and parts[-1] in KEPT_FILES:
                    target = settings.root / "runs" / parts[-2] / parts[-1]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(bundle.read(name))
        print(f"unpacked {artifact['name']}")
        return


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", required=True)
    parser.add_argument("--out", default="studio")
    args = parser.parse_args()
    channel = get_channel(args.channel)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM videos WHERE channel = ? AND status = 'daily_upload_pending' AND hidden_at IS NULL ORDER BY id",
        (channel.id,)).fetchall()
    print(f"{channel.id}: {len(rows)} waiting video(s)")
    if rows:
        _restore_latest()
    exported = []
    slots = _slots(len(rows))
    for row in rows:
        video_path = Path(str(row["video_path"]))
        run_dir = settings.root / "runs" / video_path.parent.name
        video_path = run_dir / video_path.name
        if not video_path.exists():
            restore_run_files(run_dir)
        if not video_path.exists():
            print(f"#{row['id']}: files not found in the kept artifacts; left for the bot")
            continue
        lesson = load_lesson_for(channel, row["topic"])
        meta = build_metadata(lesson, channel, content_type=row["content_type"] or "short", run_dir=run_dir)
        when = next(slots)
        folder = out / f"{len(exported) + 1:02d}_video_{row['id']}"
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(video_path, folder / "video.mp4")
        thumb = run_dir / "thumbnail.jpg"
        if thumb.exists():
            shutil.copy2(thumb, folder / "thumbnail.jpg")
        tags = [str(t) for t in meta.get("tags") or []]
        local = when.astimezone(PK)
        (folder / "UPLOAD_INFO.txt").write_text(
            f"SCHEDULE (Pakistan time): {local:%d %B %Y, %I:%M %p}\n"
            "Visibility: Schedule  |  Made for kids: No  |  Thumbnail: thumbnail.jpg in this folder\n\n"
            f"TITLE:\n{meta['title']}\n\n"
            f"DESCRIPTION:\n{meta['description']}\n\n"
            f"TAGS (paste in 'Tags', comma separated):\n{', '.join(tags)}\n",
            encoding="utf-8")
        conn.execute(
            "UPDATE videos SET status = 'studio_manual', error = ? WHERE id = ?",
            (f"Handed to the owner for a YouTube Studio upload, scheduled {when.isoformat()} "
             f"(the bot will not upload it). Package {folder.name}.", row["id"]))
        exported.append(folder.name)
        print(f"#{row['id']}: {folder.name} -> {local:%d %b %I:%M %p} PKT  {meta['title']}")
    conn.commit()
    conn.close()
    (out / "list.json").write_text(json.dumps(exported), encoding="utf-8")
    print(f"exported {len(exported)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

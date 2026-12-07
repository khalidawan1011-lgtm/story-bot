"""Bot Hub: every bot's dashboard in one browser page, one tab per bot.

Start it with START_HUB.bat (or `python hub.py`), then open http://127.0.0.1:8100

Each bot keeps its own folder, .env, channels.json, logins, database and GitHub
repository. The hub never mixes them: it starts each bot's own web_dashboard.py
as a separate program, in that bot's folder, on that bot's own port, and shows
it in a frame. The bots keep running from GitHub Actions exactly as before; the
hub is only a convenience on this PC.

The list of bots is %USERPROFILE%\\.story_bot_hub\\hub.json (outside every git
repository; STORY_BOT_HUB_HOME moves it). On the first run it holds only the
master bot. "New bot" makes a new bot folder from the master's code with the
same rules as scripts/sync_bots.py (code only: never the master's .env,
logins, channels.json, data or database). "Update all bots" runs
scripts/sync_bots.py for every other bot: a dry run first, Apply per bot (with
the script's own backup). The hub never commits and never pushes.

    python hub.py [--port 8100] [--master D:\\path\\to\\master] [--no-browser] [--start-all]

Start with Windows: `python scripts/hub_autostart.py` (undo: `--remove`).
"""
from __future__ import annotations

import argparse
import atexit
import importlib.util
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template_string, request, url_for

HERE = Path(__file__).resolve().parent
HOME = Path(os.getenv("STORY_BOT_HUB_HOME") or (Path.home() / ".story_bot_hub"))
REGISTRY = HOME / "hub.json"
LOGS = HOME / "logs"
GH_HOMES = HOME / "github"  # one GitHub login per bot (gh config folder), outside every repo
DEFAULT_MASTER = Path(r"D:\agent_v1.0.0\story_bot_v1.0.0")
DEFAULT_HUB_PORT = 8100
FIRST_BOT_PORT = 8101
WIN = os.name == "nt"

app = Flask(__name__)
app.secret_key = secrets.token_bytes(32)
app.config["SESSION_COOKIE_NAME"] = "story_bot_hub_session"
CSRF = secrets.token_urlsafe(24)
PROCS: dict[str, subprocess.Popen] = {}
_LOCK = threading.RLock()
_ACTIONS_CACHE: dict[str, tuple[float, dict]] = {}
HUB_PORT = DEFAULT_HUB_PORT
_LOGINS: dict[str, dict] = {}
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if WIN else 0


# ---------------------------------------------------------------- registry

def _same(a, b) -> bool:
    return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))


def _repo_from_git(folder: Path) -> str:
    try:
        url = subprocess.run(["git", "-C", str(folder), "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""
    return _repo_slug(url) or ""


def _repo_slug(url: str) -> str | None:
    """owner/name from a GitHub URL, git@ address or owner/name; None if it is not one."""
    url = (url or "").strip()
    m = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)?([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
                     r"([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def load_registry() -> dict:
    with _LOCK:
        if REGISTRY.is_file():
            return json.loads(REGISTRY.read_text(encoding="utf-8"))
        master = Path(os.getenv("STORY_BOT_HUB_MASTER") or (DEFAULT_MASTER if DEFAULT_MASTER.is_dir() else HERE))
        reg = {"hub_port": DEFAULT_HUB_PORT, "bots": [{
            "id": "v1", "name": "Master v1", "folder": str(master), "port": FIRST_BOT_PORT,
            "repo": _repo_from_git(master) or "khalidawan1011-lgtm/story-bot", "master": True,
        }]}
        save_registry(reg)
        return reg


def save_registry(reg: dict) -> None:
    with _LOCK:
        HOME.mkdir(parents=True, exist_ok=True)
        tmp = REGISTRY.with_suffix(".tmp")
        tmp.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, REGISTRY)


def bots() -> list[dict]:
    return load_registry()["bots"]


def bot(bot_id: str) -> dict:
    for b in bots():
        if b["id"] == bot_id:
            return b
    abort(404)


def master() -> dict:
    found = [b for b in bots() if b.get("master")]
    if len(found) != 1:
        raise RuntimeError("hub.json must mark exactly one bot as master")
    return found[0]


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) != 0


def free_port(reg: dict) -> int:
    taken = {b["port"] for b in reg["bots"]} | {reg.get("hub_port", DEFAULT_HUB_PORT), HUB_PORT}
    port = FIRST_BOT_PORT
    while port in taken or not _port_free(port):
        port += 1
    return port


# ---------------------------------------------------------------- processes

def _python_for(b: dict) -> str:
    for candidate in (b.get("python"), Path(b["folder"]) / ".venv" / "Scripts" / "python.exe",
                      Path(b["folder"]) / ".venv" / "bin" / "python",
                      Path(master()["folder"]) / ".venv" / "Scripts" / "python.exe"):
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return sys.executable


def _env_names(path: Path) -> set[str]:
    names = set()
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                names.add(line.split("=", 1)[0].strip().removeprefix("export ").strip())
    return names


def _child_env(b: dict) -> dict:
    """The hub's environment, minus every setting a bot's .env may hold, so
    each bot reads only its own .env (python-dotenv never overrides a variable
    that is already set)."""
    folder = Path(b["folder"])
    env = dict(os.environ)
    for name in _env_names(folder / ".env") | _env_names(folder / ".env.example") | {"DASHBOARD_PORT"}:
        env.pop(name, None)
    env.update(DASHBOARD_PORT=str(b["port"]), STORY_BOT_HUB="1", DASHBOARD_NO_BROWSER="1",
               PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    if gh_connected(b["id"]):
        # "Send to GitHub" and every gh call in this bot use the bot's own account.
        env.pop("GH_TOKEN", None)
        env.pop("GITHUB_TOKEN", None)
        env["GH_CONFIG_DIR"] = str(gh_dir(b["id"]))
    return env


def whoami(port: int) -> dict | None:
    """What answers on this port: {'root', 'pid'} from a dashboard, {} from
    anything else, None when nothing does."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/__hub/whoami", timeout=1.5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        return {}
    except Exception:
        return None if _port_free(port) else {}


def status(b: dict) -> dict:
    proc = PROCS.get(b["id"])
    alive = proc is not None and proc.poll() is None
    who = whoami(b["port"])
    if who and who.get("root") and _same(who["root"], b["folder"]):
        state = "running" if alive else "running_outside"
    elif who is not None:
        state = "starting" if alive else "port_busy"
    else:
        state = "starting" if alive else "stopped"
    if proc is not None and not alive and state == "stopped":
        state = "crashed" if proc.returncode not in (0, None) else "stopped"
    return {"id": b["id"], "state": state, "port": b["port"], "pid": (who or {}).get("pid")}


def start_bot(b: dict) -> str:
    with _LOCK:
        st = status(b)
        if st["state"] in ("running", "running_outside", "starting"):
            return f"{b['name']} is already running."
        if st["state"] == "port_busy":
            raise RuntimeError(f"Port {b['port']} is used by another program. Close it, or give this bot "
                               f"another port in {REGISTRY}.")
        folder = Path(b["folder"])
        if not (folder / "web_dashboard.py").is_file():
            raise RuntimeError(f"No web_dashboard.py in {folder}")
        LOGS.mkdir(parents=True, exist_ok=True)
        log = open(LOGS / f"{b['id']}.log", "a", encoding="utf-8")
        log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} start on port {b['port']} =====\n")
        log.flush()
        # Same console as the hub (no new window): closing the hub window
        # stops every bot it started, as closing START_DASHBOARD's window did.
        PROCS[b["id"]] = subprocess.Popen(
            [_python_for(b), "web_dashboard.py"], cwd=str(folder), env=_child_env(b),
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            # Started at Windows sign-in (pythonw, no console): no black window per bot.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if WIN and sys.stdout is None else 0)
        log.close()
        return f"Starting {b['name']} on port {b['port']}..."


def _kill_tree(pid: int) -> None:
    if WIN:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30)
    else:
        os.kill(pid, 15)


def stop_bot(b: dict) -> str:
    with _LOCK:
        proc = PROCS.pop(b["id"], None)
        if proc is not None and proc.poll() is None:
            _kill_tree(proc.pid)
            proc.wait(timeout=30)
            return f"Stopped {b['name']}."
        who = whoami(b["port"])
        if who and who.get("pid") and who.get("root") and _same(who["root"], b["folder"]):
            _kill_tree(int(who["pid"]))
            return f"Stopped {b['name']} (it was started outside the hub)."
        return f"{b['name']} was not running."


def wait_until_up(b: dict, seconds: float = 60) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if status(b)["state"] in ("running", "running_outside"):
            return True
        proc = PROCS.get(b["id"])
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.5)
    return False


@atexit.register
def _stop_all() -> None:
    for bot_id, proc in list(PROCS.items()):
        if proc.poll() is None:
            try:
                _kill_tree(proc.pid)
            except Exception:
                pass


# ---------------------------------------------------------------- GitHub (read-only)

def _gh() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    default = Path(r"C:\Program Files\GitHub CLI\gh.exe")
    return str(default) if default.is_file() else None


def last_actions_run(b: dict) -> dict:
    repo = b.get("repo") or _repo_from_git(Path(b["folder"]))
    if not repo:
        return {"error": "no GitHub repository set"}
    cached = _ACTIONS_CACHE.get(repo)
    if cached and time.time() - cached[0] < 120:
        return cached[1]
    gh = _gh()
    if not gh:
        out = {"error": "gh (GitHub CLI) is not installed", "actions_url": f"https://github.com/{repo}/actions"}
    else:
        try:
            # The daily video run is the one that matters; any run if it has none yet.
            for extra in (["--workflow", "daily-videos.yml"], []):
                res = subprocess.run([gh, "run", "list", "-R", repo, "-L", "1", *extra, "--json",
                                      "status,conclusion,url,displayTitle,createdAt,workflowName"],
                                     capture_output=True, text=True, timeout=20, creationflags=_NO_WINDOW,
                                     env=gh_env(b["id"]) if gh_connected(b["id"]) else None)
                if res.returncode == 0 and res.stdout.strip() not in ("", "[]"):
                    break
            runs = json.loads(res.stdout or "[]") if res.returncode == 0 else None
            if runs is None:
                out = {"error": (res.stderr.strip().splitlines() or ["gh failed"])[-1][:200]}
            else:
                out = {"run": runs[0] if runs else None}
        except Exception as exc:
            out = {"error": str(exc)[:200]}
        out["actions_url"] = f"https://github.com/{repo}/actions"
    _ACTIONS_CACHE[repo] = (time.time(), out)
    return out


# ---------------------------------------------------------------- GitHub connect (one login per bot)
#
# "Connect GitHub" runs `gh auth login --web` with a gh config folder that
# belongs to one bot (%USERPROFILE%\.story_bot_hub\github\<bot>), so every
# bot keeps its own GitHub account and the PC's normal gh login is never
# touched. The token stays in that folder (outside every git repository).

def _slot_ok(slot: str) -> str:
    if not re.fullmatch(r"_?[a-z0-9_]{1,48}", slot or ""):
        abort(400)
    return slot


def gh_dir(slot: str) -> Path:
    return GH_HOMES / _slot_ok(slot)


def gh_env(slot: str) -> dict:
    env = dict(os.environ)
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GH_HOST"):
        env.pop(name, None)
    env.update(GH_CONFIG_DIR=str(gh_dir(slot)), GH_PROMPT_DISABLED="1", NO_COLOR="1")
    return env


def gh_connected(slot: str) -> bool:
    try:
        return (gh_dir(slot) / "hosts.yml").is_file()
    except Exception:
        return False


def _gh_run(slot: str, *args: str, timeout: int = 40) -> subprocess.CompletedProcess:
    gh = _gh()
    if not gh:
        raise RuntimeError("GitHub CLI (gh) is not installed: https://cli.github.com")
    return subprocess.run([gh, *args], capture_output=True, text=True, timeout=timeout, env=gh_env(slot),
                          stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)


def gh_account(slot: str) -> str:
    if not gh_connected(slot):
        return ""
    res = _gh_run(slot, "api", "user", "--jq", ".login", timeout=20)
    return res.stdout.strip() if res.returncode == 0 else ""


def gh_login_start(slot: str) -> dict:
    gh = _gh()
    if not gh:
        raise RuntimeError("GitHub CLI (gh) is not installed: https://cli.github.com")
    with _LOCK:
        cur = _LOGINS.get(slot)
        if cur and cur["proc"].poll() is None and time.time() - cur["started"] < 840:
            return {"code": cur.get("code", "")}
        if cur and cur["proc"].poll() is None:
            cur["proc"].kill()
        folder = gh_dir(slot)
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)  # a fresh login replaces the old one
        folder.mkdir(parents=True, exist_ok=True)
        env = gh_env(slot)
        env.pop("GH_PROMPT_DISABLED", None)
        proc = subprocess.Popen(
            [gh, "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web",
             "--skip-ssh-key", "--insecure-storage", "--scopes", "workflow"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        state = {"proc": proc, "started": time.time(), "code": "", "lines": [], "event": threading.Event()}
        _LOGINS[slot] = state

        def read() -> None:
            for line in proc.stdout:
                state["lines"].append(line.rstrip()[:300])
                m = re.search(r"one-time code:\s*([A-Z0-9]{4}-[A-Z0-9]{4})", line)
                if m:
                    state["code"] = m.group(1)
                    state["event"].set()
            state["event"].set()

        threading.Thread(target=read, daemon=True).start()
    state["event"].wait(20)
    if not state["code"]:
        raise RuntimeError("GitHub did not give a code: " + " ".join(state["lines"][-3:]))
    return {"code": state["code"]}


def gh_login_state(slot: str) -> dict:
    cur = _LOGINS.get(slot)
    if cur and cur["proc"].poll() is None:
        if time.time() - cur["started"] > 900:
            cur["proc"].kill()
            return {"done": False, "error": "The code ran out (15 minutes). Press Connect GitHub again."}
        return {"done": False, "waiting": True, "code": cur.get("code", "")}
    if gh_connected(slot):
        account = gh_account(slot)
        if account:
            return {"done": True, "account": account}
    if cur:
        return {"done": False, "error": "Sign-in did not finish: " + " ".join(cur["lines"][-2:])[:300]}
    return {"done": False}


def gh_repos(slot: str) -> list[str]:
    res = _gh_run(slot, "repo", "list", "--limit", "200", "--json", "nameWithOwner", "--jq", ".[].nameWithOwner")
    if res.returncode != 0:
        raise RuntimeError((res.stderr.strip().splitlines() or ["gh repo list failed"])[-1][:200])
    return sorted(x for x in res.stdout.split() if x)


def gh_disconnect(slot: str) -> None:
    """Forget this bot's GitHub login on this PC (the folder only: `gh auth
    logout` is not used, so no other login is touched)."""
    with _LOCK:
        cur = _LOGINS.pop(slot, None)
        if cur and cur["proc"].poll() is None:
            cur["proc"].kill()
        shutil.rmtree(gh_dir(slot), ignore_errors=True)


def gh_create_repo(slot: str, full_name: str) -> None:
    res = _gh_run(slot, "repo", "create", full_name, "--private",
                  "--description", "Story bot (made by the Bot Hub)", timeout=60)
    if res.returncode != 0:
        text = (res.stderr or res.stdout).strip()
        if "already exists" in text.lower():
            raise ValueError(f"{full_name} already exists on GitHub. Pick it from the list or use another name.")
        raise RuntimeError(f"Could not make the repo {full_name}: {text[-200:]}")


def _use_bot_login_for_git(folder: Path, slot: str) -> None:
    """`git push` in this folder signs in with the bot's own GitHub account."""
    gh = (_gh() or "gh").replace("\\", "/")
    cfg = str(gh_dir(slot)).replace("\\", "/")
    _git(folder, "config", "--local", "--unset-all", "credential.https://github.com.helper", ok=(0, 5))
    _git(folder, "config", "--local", "--add", "credential.https://github.com.helper", "")
    _git(folder, "config", "--local", "--add", "credential.https://github.com.helper",
         f"!f() {{ GH_CONFIG_DIR='{cfg}' '{gh}' auth git-credential \"$@\"; }}; f")


def _pick_repo(slot: str, choice: str, new_name: str, bot_name: str) -> tuple[str, bool]:
    """(owner/name, must_create) from the GitHub box of a form."""
    account = gh_account(slot)
    if not account:
        raise ValueError("GitHub is not connected yet. Press Connect GitHub first, or leave it.")
    if choice == "__new__":
        name = (new_name or "").strip() or ("story-bot-" + _slug(bot_name).replace("_", "-"))
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", name) or name.strip(".") == "":
            raise ValueError("A repo name may use only letters, numbers, - _ and .")
        return f"{account}/{name}", True
    repo = _repo_slug(choice or "")
    if not repo:
        raise ValueError("Pick a repo from the list, or 'Make a new private repo'.")
    return repo, False


# ---------------------------------------------------------------- new bot / sync

def _sync_module(master_folder: Path):
    """The master's scripts/sync_bots.py, so a new bot gets exactly its file rules."""
    path = master_folder / "scripts" / "sync_bots.py"
    spec = importlib.util.spec_from_file_location("_hub_sync_bots", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:24] or "bot"


def create_bot(name: str, folder_text: str, repo_url: str, gh_slot: str = "", repo_choice: str = "",
               new_repo: str = "") -> dict:
    name = re.sub(r"\s+", " ", name or "").strip()[:40]
    if not name:
        raise ValueError("Give the bot a name.")
    if not folder_text.strip():
        raise ValueError("Give the folder for the new bot.")
    folder = Path(folder_text.strip().strip('"')).expanduser()
    if not folder.is_absolute():
        raise ValueError("The folder must be a full path, like D:\\my_new_bot")
    folder = folder.resolve()
    repo, must_create, account = None, False, ""
    if gh_slot and gh_connected(gh_slot):
        repo, must_create = _pick_repo(gh_slot, repo_choice, new_repo, name)
        account = gh_account(gh_slot)
    elif repo_url.strip():
        repo = _repo_slug(repo_url)
        if not repo:
            raise ValueError("The GitHub repo must look like https://github.com/owner/name")
    reg = load_registry()
    src = Path(master()["folder"]).resolve()
    for b in reg["bots"]:
        there = Path(b["folder"]).resolve()
        if _same(there, folder) or there in folder.parents or folder in there.parents:
            raise ValueError(f"That folder is inside (or contains) the bot '{b['name']}' at {there}.")
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"{folder} already exists and is not empty. Pick a new folder.")
    taken = {b["id"] for b in reg["bots"]}
    bot_id, n = _slug(name), 2
    while bot_id in taken:
        bot_id, n = f"{_slug(name)}_{n}", n + 1

    if must_create:
        gh_create_repo(gh_slot, repo)
    sync = _sync_module(src)
    created = not folder.exists()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        todo = sync.plan(folder)
        crlf = sync._crlf_target(src)
        for rel in todo["add"]:
            dest = folder / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(sync._for_target((src / rel).read_bytes(), None, crlf))
        if (src / ".gitignore").is_file():
            shutil.copy2(src / ".gitignore", folder / ".gitignore")
        nl = "\r\n" if crlf else "\n"
        (folder / "channels.json").write_text(json.dumps({"channels": []}, indent=2) + "\n", encoding="utf-8")
        example = folder / ".env.example"
        header = (f"# Settings for the bot '{name}'. Made by the Bot Hub from .env.example.{nl}"
                  f"# Put this bot's own API keys here. Never commit this file.{nl}{nl}")
        body = example.read_text(encoding="utf-8") if example.is_file() else ""
        # The daily GitHub run makes and uploads the videos; the PC dashboard
        # only does what is clicked, so nothing is made twice.
        body = re.sub(r"(?m)^DASHBOARD_AUTOMATION=.*$", "DASHBOARD_AUTOMATION=false", body)
        (folder / ".env").write_bytes(header.encode("utf-8") + body.replace("\n", nl).encode("utf-8"))
        for d in ("data", "credentials"):
            (folder / d).mkdir(exist_ok=True)
        _git(folder, "init")
        _git(folder, "symbolic-ref", "HEAD", "refs/heads/main")
        if repo:
            _git(folder, "remote", "add", "origin", f"https://github.com/{repo}.git")
    except Exception:
        if created:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    if account:
        # The pending login becomes this bot's own login.
        with _LOCK:
            _LOGINS.pop(gh_slot, None)
            shutil.rmtree(gh_dir(bot_id), ignore_errors=True)
            shutil.move(str(gh_dir(gh_slot)), str(gh_dir(bot_id)))
        _use_bot_login_for_git(folder, bot_id)
    entry = {"id": bot_id, "name": name, "folder": str(folder), "port": free_port(reg),
             "repo": repo or "", "github": account, "master": False,
             "created": time.strftime("%Y-%m-%d %H:%M")}
    reg["bots"].append(entry)
    save_registry(reg)
    return {**entry, "files": len(todo["add"]), "repo_created": must_create}


def _git(folder: Path, *args: str, ok: tuple[int, ...] = (0,)) -> None:
    res = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=60,
                         creationflags=_NO_WINDOW)
    if res.returncode not in ok:
        raise RuntimeError(f"git {' '.join(args)}: {(res.stderr or res.stdout).strip()}")


def _profile_arg(b: dict, master_folder: Path) -> str:
    """bot_profiles/<profile>.json when the bot names one, else the empty default."""
    name = b.get("profile")
    if name and (master_folder / "bot_profiles" / f"{name}.json").is_file():
        return name
    default = master_folder / "bot_profiles" / "default.json"
    if default.is_file():
        return "default"
    HOME.mkdir(parents=True, exist_ok=True)
    fallback = HOME / "default_profile.json"
    fallback.write_text(json.dumps({"bot": "default", "repository_variables": {}, "env_lines": {},
                                    "channels_json_additions": {}, "notes": []}), encoding="utf-8")
    return str(fallback)


def run_sync(b: dict, apply: bool) -> dict:
    m = master()
    if b.get("master"):
        raise ValueError("The master is where the code comes from; it is not updated.")
    if b.get("no_sync"):
        # An older bot added as it is (its own code, channels and keys): the
        # master's code would remove features it still has, until those are
        # moved into the master. Set "no_sync": false in hub.json to allow it.
        raise ValueError(f"{b['name']} keeps its own code (\"no_sync\" in {REGISTRY}); "
                         "the master's code is not copied into it.")
    master_folder = Path(m["folder"])
    cmd = [_python_for(m), str(master_folder / "scripts" / "sync_bots.py"),
           "--target", b["folder"], "--profile", _profile_arg({**b, "profile": b.get("profile")}, master_folder)]
    if apply:
        cmd.append("--apply")
    res = subprocess.run(cmd, cwd=str(master_folder), capture_output=True, text=True, timeout=600,
                         encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    text = (res.stdout or "") + (res.stderr or "")

    def count(label: str) -> int | None:
        found = re.search(rf"^{label}: (\d+)", text, re.M)
        return int(found.group(1)) if found else None
    return {"id": b["id"], "ok": res.returncode == 0, "added": count("ADDED"), "changed": count("CHANGED"),
            "removed": count(r"REMOVED[^:]*"), "output": text, "applied": apply}


# ---------------------------------------------------------------- web

@app.before_request
def _guard():
    host = (request.host or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.method == "POST" and request.form.get("csrf") != CSRF:
        abort(403, "Stale page: reload the hub and try again.")


@app.after_request
def _headers(resp):
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _back(msg: str = "", err: str = "", bot_id: str = ""):
    return redirect(url_for("home", bot=bot_id or request.form.get("bot") or None, msg=msg or None, err=err or None))


@app.get("/")
def home():
    reg = load_registry()
    with ThreadPoolExecutor(8) as pool:
        states = dict(zip([b["id"] for b in reg["bots"]], pool.map(status, reg["bots"])))
    selected = request.args.get("bot") or (reg["bots"][0]["id"] if reg["bots"] else "")
    return render_template_string(PAGE, bots=reg["bots"], states=states, selected=selected, csrf=CSRF,
                                  msg=request.args.get("msg", ""), err=request.args.get("err", ""),
                                  registry=str(REGISTRY), logs=str(LOGS))


@app.get("/api/status")
def api_status():
    reg = load_registry()
    with ThreadPoolExecutor(8) as pool:
        return jsonify(list(pool.map(status, reg["bots"])))


@app.get("/api/actions/<bot_id>")
def api_actions(bot_id):
    return jsonify(last_actions_run(bot(bot_id)))


@app.post("/bot/<bot_id>/<action>")
def bot_action(bot_id, action):
    b = bot(bot_id)
    try:
        if action == "start":
            msg = start_bot(b)
            msg = f"{b['name']} is running." if wait_until_up(b) else \
                f"{b['name']} did not start. See its log: {LOGS / (b['id'] + '.log')}"
        elif action == "stop":
            msg = stop_bot(b)
        elif action == "restart":
            stop_bot(b)
            start_bot(b)
            msg = f"{b['name']} restarted." if wait_until_up(b) else \
                f"{b['name']} did not start. See its log: {LOGS / (b['id'] + '.log')}"
        elif action == "forget":
            if b.get("master"):
                raise ValueError("The master stays in the hub.")
            stop_bot(b)
            reg = load_registry()
            reg["bots"] = [x for x in reg["bots"] if x["id"] != bot_id]
            save_registry(reg)
            return redirect(url_for("home", msg=f"{b['name']} removed from the hub. "
                                    f"Its folder was NOT deleted: {b['folder']}"))
        else:
            abort(404)
    except Exception as exc:
        return _back(err=str(exc), bot_id=bot_id)
    return _back(msg, bot_id=bot_id)


@app.get("/bot/<bot_id>/log")
def bot_log(bot_id):
    b = bot(bot_id)
    path = LOGS / f"{b['id']}.log"
    text = path.read_text(encoding="utf-8", errors="replace")[-20000:] if path.is_file() else "(no log yet)"
    return app.response_class(text, mimetype="text/plain")


@app.route("/new", methods=["GET", "POST"])
def new_bot():
    form, err, made = {}, "", None
    slot = "_p_" + secrets.token_hex(5)
    if request.method == "POST":
        form = request.form
        slot = form.get("gh_slot") or slot
        try:
            made = create_bot(form.get("name", ""), form.get("folder", ""), form.get("repo", ""),
                              gh_slot=form.get("gh_slot", ""), repo_choice=form.get("repo_choice", ""),
                              new_repo=form.get("new_repo", ""))
        except Exception as exc:
            err = str(exc)
    return render_template_string(NEW_PAGE, form=form, err=err, made=made, csrf=CSRF, slot=slot,
                                  gh_box=render_template_string(GH_BOX, slot=slot, csrf=CSRF), master=master(),
                                  suggested=str(Path(master()["folder"]).parent / "story_bot_new"))


@app.route("/bot/<bot_id>/github", methods=["GET", "POST"])
def bot_github(bot_id):
    """Connect GitHub for a bot that is already in the hub."""
    b = bot(bot_id)
    err, done = "", ""
    if request.method == "POST":
        try:
            if not gh_connected(b["id"]):
                raise ValueError("Press Connect GitHub first.")
            repo, must_create = _pick_repo(b["id"], request.form.get("repo_choice", ""),
                                           request.form.get("new_repo", ""), b["name"])
            if must_create:
                gh_create_repo(b["id"], repo)
            folder = Path(b["folder"])
            if (folder / ".git").exists():
                url = f"https://github.com/{repo}.git"
                if subprocess.run(["git", "-C", str(folder), "remote", "get-url", "origin"], capture_output=True,
                                  creationflags=_NO_WINDOW).returncode == 0:
                    _git(folder, "remote", "set-url", "origin", url)
                else:
                    _git(folder, "remote", "add", "origin", url)
                _use_bot_login_for_git(folder, b["id"])
            reg = load_registry()
            for x in reg["bots"]:
                if x["id"] == b["id"]:
                    x["repo"], x["github"] = repo, gh_account(b["id"])
            save_registry(reg)
            _ACTIONS_CACHE.pop(repo, None)
            done = repo
        except Exception as exc:
            err = str(exc)
    return render_template_string(GH_PAGE, b=bot(bot_id), err=err, done=done, csrf=CSRF, slot=b["id"],
                                  gh_box=render_template_string(GH_BOX, slot=b["id"], csrf=CSRF))


@app.post("/api/gh/<slot>/login")
def api_gh_login(slot):
    try:
        return jsonify(gh_login_start(_slot_ok(slot)))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.get("/api/gh/<slot>/state")
def api_gh_state(slot):
    return jsonify(gh_login_state(_slot_ok(slot)))


@app.get("/api/gh/<slot>/repos")
def api_gh_repos(slot):
    try:
        return jsonify({"repos": gh_repos(_slot_ok(slot))})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.post("/api/gh/<slot>/disconnect")
def api_gh_disconnect(slot):
    gh_disconnect(_slot_ok(slot))
    if not slot.startswith("_"):
        reg = load_registry()
        for x in reg["bots"]:
            if x["id"] == slot:
                x["github"] = ""
        save_registry(reg)
    return jsonify({"ok": True})


@app.get("/update")
def update_all():
    others = [b for b in bots() if not b.get("master")]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda b: _safe_sync(b, False), others))
    return render_template_string(UPDATE_PAGE, rows=list(zip(others, results)), csrf=CSRF, master=master(),
                                  applied=None)


@app.post("/update/<bot_id>/apply")
def update_apply(bot_id):
    b = bot(bot_id)
    result = _safe_sync(b, True)
    return render_template_string(UPDATE_PAGE, rows=[(b, result)], csrf=CSRF, master=master(), applied=b)


def _safe_sync(b: dict, apply: bool) -> dict:
    try:
        return run_sync(b, apply)
    except Exception as exc:
        return {"id": b["id"], "ok": False, "output": str(exc), "added": None, "changed": None, "removed": None}


_STYLE = """<style>
*{box-sizing:border-box}body{margin:0;}body.hub{display:flex;flex-direction:column;height:100vh;overflow:hidden}body{font-family:system-ui,Segoe UI,sans-serif;background:#f3f4f6;color:#111}
header{background:#111827;color:#fff;display:flex;align-items:center;gap:6px;padding:6px 10px;flex-wrap:wrap}
header .brand{font-weight:700;margin-right:10px}
.tab{color:#d1d5db;text-decoration:none;padding:7px 12px;border-radius:7px;cursor:pointer;display:flex;gap:7px;align-items:center;border:0;background:none;font:inherit}
.tab.on{background:#374151;color:#fff}.tab:hover{background:#1f2937}
.dot{width:9px;height:9px;border-radius:50%;background:#6b7280;display:inline-block}
.dot.running,.dot.running_outside{background:#22c55e}.dot.starting{background:#eab308}.dot.crashed,.dot.port_busy{background:#ef4444}
.spacer{flex:1}.btn{background:#2563eb;color:#fff;border:0;border-radius:7px;padding:7px 12px;text-decoration:none;font:inherit;cursor:pointer}
.btn.gray{background:#4b5563}.btn.red{background:#b91c1c}.btn.light{background:#e5e7eb;color:#111}
.bar{display:none;align-items:center;gap:10px;padding:6px 12px;background:#fff;border-bottom:1px solid #e5e7eb;flex-wrap:wrap;font-size:14px}
.bar.on{display:flex}.bar form{display:inline}.muted{color:#6b7280}
.frame{display:none;border:0;width:100%;flex:1;min-height:0;background:#fff}.frame.on{display:block}
.path{max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl}
.off{display:none;padding:50px;text-align:center;color:#374151}.off.on{display:block}
.msg{padding:8px 14px;background:#dcfce7}.err{padding:8px 14px;background:#fee2e2}
main.page{max-width:980px;margin:24px auto;padding:0 18px}label{display:block;margin:12px 0 4px;font-weight:600}
input[type=text]{width:100%;padding:9px;border:1px solid #d1d5db;border-radius:7px;font:inherit}
table{border-collapse:collapse;width:100%;background:#fff}td,th{border:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}
pre{white-space:pre-wrap;font-size:12px;max-height:340px;overflow:auto;background:#f9fafb;padding:8px}
ol li{margin:8px 0}code{background:#eef;padding:1px 4px;border-radius:4px}
.ghbox{background:#fff;border:1px solid #d1d5db;border-radius:8px;padding:12px}.ghcode{font:700 26px monospace;letter-spacing:3px}
select{padding:8px;border:1px solid #d1d5db;border-radius:7px;font:inherit;max-width:100%}.ok{color:#15803d;font-weight:600}
</style>"""

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Bot Hub</title>""" + _STYLE + """</head><body class="hub">
<header><span class="brand">Bot Hub</span>
{% for b in bots %}<button class="tab{{' on' if b.id==selected}}" data-bot="{{b.id}}" onclick="show('{{b.id}}')">
<span class="dot {{states[b.id].state}}" id="dot-{{b.id}}"></span>{{b.name}}{% if b.master %} <small class="muted">(master)</small>{% endif %}</button>{% endfor %}
<span class="spacer"></span>
<a class="btn" href="/new">+ New bot</a> <a class="btn gray" href="/update">Update all bots from master</a>
</header>
{% if msg %}<div class="msg">{{msg}}</div>{% endif %}{% if err %}<div class="err">{{err}}</div>{% endif %}
{% for b in bots %}{% set st = states[b.id] %}
<div class="bar{{' on' if b.id==selected}}" id="bar-{{b.id}}">
  <b>{{b.name}}</b> <span id="state-{{b.id}}" class="muted">{{st.state.replace('_',' ')}}</span>
  <span class="muted">port {{b.port}}</span> <span class="muted path" title="{{b.folder}}">{{b.folder}}</span>
  {% if b.repo %}<a href="https://github.com/{{b.repo}}" target="_blank" rel="noopener">{{b.repo}} ↗</a>{% else %}<span class="muted">no GitHub repo yet</span>{% endif %}
  {% if b.repo %}<span id="gh-{{b.id}}" class="muted"></span>{% endif %}
  <a class="btn light" href="/bot/{{b.id}}/github" title="Sign in to this bot's own GitHub account">{% if b.github %}GitHub: {{b.github}}{% else %}Connect GitHub{% endif %}</a>
  <span class="spacer"></span>
  {% for act, label, cls in [('start','Start',''),('restart','Restart','gray'),('stop','Stop','red')] %}
  <form method="post" action="/bot/{{b.id}}/{{act}}" {% if act!='start' %}onsubmit="return confirm('{{label}} {{b.name}}? A video being made right now on this PC stops too.')"{% endif %}>
    <input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="bot" value="{{b.id}}"><button class="btn {{cls}}">{{label}}</button></form>{% endfor %}
  <a class="btn light" href="http://127.0.0.1:{{b.port}}/" target="_blank" rel="noopener">Open in own window ↗</a>
  <a class="btn light" href="/bot/{{b.id}}/log" target="_blank">Log</a>
  {% if not b.master %}<form method="post" action="/bot/{{b.id}}/forget" onsubmit="return confirm('Remove {{b.name}} from the hub? Its folder is kept.')"><input type="hidden" name="csrf" value="{{csrf}}"><button class="btn light">Remove from hub</button></form>{% endif %}
</div>
<div class="off{{' on' if b.id==selected and st.state not in ('running','running_outside')}}" id="off-{{b.id}}">
  <h2>{{b.name}} is not running</h2><p>Press <b>Start</b> above. / Upar <b>Start</b> dabayein.</p>
  {% if st.state=='port_busy' %}<p class="err">Port {{b.port}} is used by another program.</p>{% endif %}
</div>
<iframe class="frame{{' on' if b.id==selected and st.state in ('running','running_outside')}}" id="frame-{{b.id}}"
  data-src="http://127.0.0.1:{{b.port}}/" {% if b.id==selected and st.state in ('running','running_outside') %}src="http://127.0.0.1:{{b.port}}/"{% endif %}></iframe>
{% endfor %}
{% if not bots %}<main class="page"><p>No bots yet. Press <b>+ New bot</b>.</p></main>{% endif %}
<script>
let current = {{selected|tojson}}; const states = {};
function up(s){ return s==='running' || s==='running_outside'; }
function show(id){
  current = id; history.replaceState(null,'','/?bot='+encodeURIComponent(id));
  document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on', t.dataset.bot===id));
  document.querySelectorAll('.bar').forEach(e=>e.classList.toggle('on', e.id==='bar-'+id));
  render(); loadGh(id);
}
function render(){
  document.querySelectorAll('iframe.frame').forEach(f=>{
    const id=f.id.slice(6), on = id===current && up(states[id]);
    if(on && !f.getAttribute('src')) f.src=f.dataset.src;
    f.classList.toggle('on', on);
    document.getElementById('off-'+id).classList.toggle('on', id===current && !up(states[id]));
  });
}
async function poll(){
  try{ const r = await fetch('/api/status'); for(const s of await r.json()){
    states[s.id]=s.state; const d=document.getElementById('dot-'+s.id); if(d) d.className='dot '+s.state;
    const t=document.getElementById('state-'+s.id); if(t) t.textContent=s.state.replace('_',' ');
  } render(); }catch(e){}
}
const ghDone = {};
async function loadGh(id){
  if(ghDone[id]) return; ghDone[id]=1; const el=document.getElementById('gh-'+id); if(!el) return;
  el.textContent='checking GitHub...';
  try{ const j = await (await fetch('/api/actions/'+encodeURIComponent(id))).json();
    el.textContent=''; const a=document.createElement('a'); a.target='_blank'; a.rel='noopener';
    if(j.run){ a.href=j.run.url; a.textContent=(j.run.workflowName||'last run')+': '+(j.run.conclusion||j.run.status)+' · '+(j.run.createdAt||'').slice(0,16).replace('T',' ')+' ↗'; }
    else if(j.actions_url){ a.href=j.actions_url; a.textContent='Actions ↗'+(j.error?' (could not read runs)':''); a.title=j.error||''; }
    else { el.textContent=j.error||''; return; }
    el.appendChild(a);
  }catch(e){ el.textContent=''; }
}
{% for b in bots %}states[{{b.id|tojson}}]={{states[b.id].state|tojson}};{% endfor %}
setInterval(poll, 4000); if(current) loadGh(current);
</script></body></html>"""

NEW_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>New bot - Bot Hub</title>""" + _STYLE + """</head><body>
<header><a class="tab" href="/">← Bot Hub</a></header><main class="page">
{% if made %}
<h2>✅ New bot "{{made.name}}" is ready</h2>
<p class="muted">{{made.files}} code files copied from the master ({{master.folder}}) into <code>{{made.folder}}</code>.
Nothing secret was copied: no .env values, logins, channels or database. Port {{made.port}}.
{% if made.repo %}Git remote: <code>https://github.com/{{made.repo}}.git</code>{% if made.repo_created %} (new private repo made){% endif %}
(nothing was pushed).{% endif %}{% if made.github %} GitHub: signed in as <b>{{made.github}}</b>; this bot's
"Send to GitHub" and <code>git push</code> use that account.{% endif %}</p>
<h3>Ab aage kya karna hai (next steps)</h3>
<ol>
<li><b>Bot chalayein:</b> Hub mein <b>{{made.name}}</b> ka tab kholein aur <b>Start</b> dabayein. Dashboard khali hoga, yeh theek hai.</li>
<li><b>Pehla channel banayein:</b> usi tab mein "New channel" page khulega. Channel ka topic likhein, <b>Plan</b> aur phir <b>Create</b> dabayein.
  Har naya channel isi tarah usi bot ke tab se banayein.</li>
<li><b>YouTube channel connect karein:</b> channel ke page par <b>Connect YouTube</b> dabayein. Google ka sign-in
  Hub ke andar nahi khulta, is liye ek button aata hai jo nayi tab mein khulta hai. Wahan apna YouTube channel chunein.</li>
<li><b>API keys daalein:</b> bot ke folder mein <code>{{made.folder}}\\.env</code> ko Notepad mein kholein aur
  is bot ki apni keys likhein (jaise <code>GEMINI_API_KEY</code>, <code>PEXELS_API_KEY</code>, <code>GROQ_API_KEY</code>).
  Phir Hub mein <b>Restart</b> dabayein. Doosre bot ki keys copy na karein agar woh alag account ka hai.</li>
<li><b>GitHub repo banayein:</b> is bot ke GitHub account mein ek nayi <b>private</b> repository banayein
  {% if made.repo %}(<code>{{made.repo}}</code>, jo aap ne diya){% else %}aur us ka address yahan nahi diya gaya, to folder mein
  <code>git remote add origin https://github.com/OWNER/NAAM.git</code> chalayein{% endif %}.
  Phir is folder ka code GitHub par bhejein (GitHub Desktop ya <code>git add . &amp;&amp; git commit &amp;&amp; git push -u origin main</code>).
  Hub khud kabhi push nahi karta.</li>
<li><b>"Send to GitHub":</b> bot ke dashboard mein <b>Send to GitHub</b> dabayein, taake channels, logins aur keys GitHub ke
  daily run tak pohanch jayein. Is ke liye <code>gh auth login</code> isi bot ke GitHub account se hona chahiye.</li>
<li><b>Code update:</b> jab master mein naya code aaye, Hub mein <b>Update all bots from master</b> dabayein.</li>
</ol>
<p><a class="btn" href="/?bot={{made.id}}">Open {{made.name}}'s tab</a></p>
{% else %}
<h2>New bot</h2>
<p class="muted">Makes a new bot folder with the master's code (from <code>{{master.folder}}</code>), an empty channel list
and a fresh .env from .env.example. Nothing secret is copied and nothing is pushed.</p>
{% if err %}<div class="err">{{err}}</div>{% endif %}
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">
<label>Bot name</label><input type="text" name="name" value="{{form.name or ''}}" placeholder="e.g. Bot C" required>
<label>Folder (new or empty)</label><input type="text" name="folder" value="{{form.folder or suggested}}" required>
<label>GitHub (optional)</label>
{{ gh_box|safe }}
<details style="margin-top:8px"><summary class="muted">Or only type a repo address (no sign-in)</summary>
<input type="text" name="repo" value="{{form.repo or ''}}" placeholder="https://github.com/owner/repo"></details>
<p><button class="btn">Create the bot</button></p></form>
{% endif %}</main></body></html>"""

GH_BOX = """<div class="ghbox" id="ghbox" data-slot="{{slot}}" data-csrf="{{csrf}}">
<input type="hidden" name="gh_slot" value="{{slot}}">
<div id="gh-off"><button type="button" class="btn" id="gh-go" style="background:#24292f">Connect GitHub</button>
 <span class="muted">GitHub ka page nayi tab mein khulega. Wahan sign in karein aur <b>Authorize</b> dabayein.</span></div>
<div id="gh-wait" style="display:none"><p>1. Yeh code GitHub ke page par likhein (copy ho chuka hai, bas paste karein):</p>
 <div class="ghcode" id="gh-code"></div>
 <p>2. <b>Continue</b> → <b>Authorize github</b> dabayein. <a href="https://github.com/login/device" target="_blank" rel="noopener">GitHub page dobara kholein ↗</a></p>
 <p class="muted">Yeh page khud aage barh jayega...</p></div>
<div id="gh-on" style="display:none"><p class="ok">✅ GitHub connected: <span id="gh-who"></span>
 <button type="button" class="btn light" id="gh-out">Use another account</button></p>
 <label>Repository</label><select name="repo_choice" id="gh-repo"><option value="__new__">➕ Make a new private repo</option></select>
 <div id="gh-newname"><label>New repo name</label><input type="text" name="new_repo" placeholder="story-bot-c (blank = from the bot name)"></div></div>
<div id="gh-err" class="err" style="display:none"></div>
</div>
<script>
(function(){
 const box=document.getElementById('ghbox'), slot=box.dataset.slot, csrf=box.dataset.csrf;
 const $=id=>document.getElementById(id); let timer=null;
 function view(v){ ['gh-off','gh-wait','gh-on'].forEach(x=>$(x).style.display=(x===v?'':'none')); }
 function err(t){ $('gh-err').style.display=t?'':'none'; $('gh-err').textContent=t||''; }
 async function post(path){ const f=new FormData(); f.append('csrf',csrf); return (await fetch('/api/gh/'+slot+'/'+path,{method:'POST',body:f})).json(); }
 async function repos(){ try{ const j=await (await fetch('/api/gh/'+slot+'/repos')).json(); const s=$('gh-repo');
   s.length=1; (j.repos||[]).forEach(r=>{const o=document.createElement('option'); o.value=r; o.textContent=r; s.appendChild(o);});
   if(j.error) err(j.error); }catch(e){} }
 async function check(){ const j=await (await fetch('/api/gh/'+slot+'/state')).json();
   if(j.done){ clearInterval(timer); timer=null; $('gh-who').textContent=j.account; view('gh-on'); err(''); repos(); return; }
   if(j.error){ clearInterval(timer); timer=null; view('gh-off'); err(j.error); } }
 $('gh-go').onclick=async()=>{ err(''); const w=window.open('about:blank','_blank');
   $('gh-go').disabled=true; $('gh-go').textContent='GitHub se code le raha hoon...';
   try{ const j=await post('login'); if(j.error) throw new Error(j.error);
     $('gh-code').textContent=j.code; try{ await navigator.clipboard.writeText(j.code); }catch(e){}
     if(w) w.location='https://github.com/login/device'; view('gh-wait');
     if(!timer) timer=setInterval(check,2500);
   }catch(e){ if(w) w.close(); err(String(e.message||e)); }
   $('gh-go').disabled=false; $('gh-go').textContent='Connect GitHub'; };
 $('gh-out').onclick=async()=>{ if(!confirm('Is bot ka GitHub login is PC se hata dein?')) return; await post('disconnect'); view('gh-off'); };
 $('gh-repo').onchange=()=>{ $('gh-newname').style.display=$('gh-repo').value==='__new__'?'':'none'; };
 check();
})();
</script>"""

GH_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>GitHub - Bot Hub</title>""" + _STYLE + """</head><body>
<header><a class="tab" href="/?bot={{b.id}}">← Bot Hub</a></header><main class="page">
<h2>GitHub for {{b.name}}</h2>
<p class="muted">Har bot ka apna GitHub account: yeh login sirf <b>{{b.name}}</b> ke liye hai
(is PC ka baqi gh login nahi badalta). Folder: <code>{{b.folder}}</code>
{% if b.repo %}<br>Abhi ka repo: <a href="https://github.com/{{b.repo}}" target="_blank" rel="noopener">{{b.repo}} ↗</a>{% endif %}</p>
{% if err %}<div class="err">{{err}}</div>{% endif %}
{% if done %}<div class="msg">✅ {{b.name}} ab <b>{{done}}</b> se juda hai. Is ka "Send to GitHub" aur git push isi account se honge.
Bot ke tab mein <b>Restart</b> dabayein.</div><p><a class="btn" href="/?bot={{b.id}}">Back to the hub</a></p>
{% else %}<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">
{{ gh_box|safe }}
<p><button class="btn">Save</button></p></form>{% endif %}
</main></body></html>"""

UPDATE_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Update bots - Bot Hub</title>""" + _STYLE + """</head><body>
<header><a class="tab" href="/">← Bot Hub</a></header><main class="page">
<h2>{% if applied %}Updated {{applied.name}} from master{% else %}Update all bots from master (dry run){% endif %}</h2>
<p class="muted">Code comes from {{master.folder}} through its scripts/sync_bots.py: code only, never .env, logins,
channels.json or databases. Apply keeps a backup of every replaced file. Nothing is committed or pushed.</p>
{% if not rows %}<p>No other bots yet. Make one with <b>+ New bot</b>.</p>{% endif %}
<table><tr><th>Bot</th><th>Added</th><th>Changed</th><th>Only in the bot</th><th></th></tr>
{% for b, r in rows %}<tr><td><b>{{b.name}}</b><br><span class="muted">{{b.folder}}</span></td>
<td>{{r.added if r.added is not none else '?'}}</td><td>{{r.changed if r.changed is not none else '?'}}</td>
<td>{{r.removed if r.removed is not none else '?'}}</td>
<td>{% if not r.ok %}<span class="err">failed</span>{% elif not applied and ((r.added or 0) + (r.changed or 0)) %}
<form method="post" action="/update/{{b.id}}/apply" onsubmit="return confirm('Copy the master code into {{b.name}}?')">
<input type="hidden" name="csrf" value="{{csrf}}"><button class="btn">Apply</button></form>
{% elif applied %}Done. Press <b>Restart</b> on its tab.{% else %}Up to date{% endif %}</td></tr>
<tr><td colspan="5"><details><summary>Details</summary><pre>{{r.output}}</pre></details></td></tr>{% endfor %}
</table><p><a class="btn light" href="/update">Check again</a></p></main></body></html>"""


def main() -> int:
    global HUB_PORT
    parser = argparse.ArgumentParser(description="Bot Hub: every bot's dashboard in one page.")
    parser.add_argument("--port", type=int, help="Hub port (default 8100, or HUB_PORT).")
    parser.add_argument("--master", help="First run only: the master bot's folder.")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--start-all", action="store_true",
                        help="Start every bot's dashboard as soon as the hub is up (used at Windows sign-in).")
    args = parser.parse_args()
    if sys.stdout is None or sys.stderr is None:
        # pythonw (Windows sign-in): no console, so the hub writes to its own log.
        LOGS.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(LOGS / "hub.log", "a", encoding="utf-8", buffering=1)
    if args.master:
        os.environ["STORY_BOT_HUB_MASTER"] = str(Path(args.master).resolve())
    reg = load_registry()
    HUB_PORT = args.port or int(os.getenv("HUB_PORT") or reg.get("hub_port") or DEFAULT_HUB_PORT)
    if not _port_free(HUB_PORT):
        # Already running (e.g. started at sign-in): just show it.
        print(f"Port {HUB_PORT} is already in use: the Bot Hub is probably already open at http://127.0.0.1:{HUB_PORT}")
        if not args.no_browser:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{HUB_PORT}")
        return 0
    if args.start_all:
        def _start_everything() -> None:
            for b in bots():
                try:
                    print(start_bot(b))
                except Exception as exc:
                    print(f"[hub] {b.get('name')}: not started ({exc})")
        threading.Thread(target=_start_everything, daemon=True).start()
    print(f"Bot Hub: http://127.0.0.1:{HUB_PORT}   (bots list: {REGISTRY})")
    print("Close this window to stop the hub and every bot it started.")
    if not args.no_browser:
        import webbrowser
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{HUB_PORT}")).start()
    app.run(host="127.0.0.1", port=HUB_PORT, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

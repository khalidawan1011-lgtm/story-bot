"""Every outside API and service the bot uses, and a cheap live check for each.

The dashboard's "API Connections" tab is built from SERVICES. Each entry says
what the bot uses the service for, which .env keys it reads, where the owner
gets a key, and has a check() that makes one small read-only call (never one
that posts, sends a message or spends a paid quota) with a 10 s timeout.

check() returns a dict:
    status   "ok"      connected and working
             "fail"    key set, but the call failed (detail says why)
             "warn"    works, with a problem worth knowing (e.g. quota used up)
             "unset"   no key saved
             "nokey"   needs no key (reachable)
    account  the account email / name behind the key, when the service tells
    detail   one short line, secrets stripped
    rows     for per-channel services (YouTube, Facebook, Zernio): one row each

Results are cached for CACHE_SECONDS; results(force=True) re-checks. Key
values never leave this module unmasked: mask() and scrub() are used on
everything the dashboard shows.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

from .config import settings

TIMEOUT = 10
CACHE_SECONDS = 600
USER_AGENT = "StoryBotStudio/1.0 (api check)"

GROUPS = [
    ("text", "🧠 AI text"),
    ("images", "🎨 AI images"),
    ("stock", "🎞 Stock footage & pictures"),
    ("publish", "📤 Publishing"),
    ("notify", "🔔 Notifications"),
    ("infra", "🧰 Infra"),
    ("free", "🆓 No key needed"),
]

# Keys that also live in a file the dashboard wrote before .env was used.
_FILE_FALLBACK = {
    "PEXELS_API_KEY": "data/pexels_api_key.txt",
    "POLLINATIONS_API_KEY": "data/pollinations_api_key.txt",
    "CLOUDFLARE_ACCOUNT_ID": "data/cloudflare_account_id.txt",
    "CLOUDFLARE_API_TOKEN": "data/cloudflare_api_token.txt",
}
_TELEGRAM_FILE = {"TELEGRAM_BOT_TOKEN": "token", "TELEGRAM_CHAT_ID": "chat_id"}

# Values that must never be shown; filled as keys and tokens are read.
_SECRETS: set[str] = set()
_SECRETS_LOCK = threading.Lock()


def _remember(*values: object) -> None:
    with _SECRETS_LOCK:
        for value in values:
            text = str(value or "").strip()
            if len(text) >= 6:
                _SECRETS.add(text)


# ------------------------------------------------------------------ helpers
def mask(value: str) -> str:
    """A hint that never reveals the key: 'sk_…a1b2'."""
    value = str(value or "").strip()
    if not value:
        return ""
    if len(value) <= 8:
        return "…" + value[-2:] if len(value) > 4 else "•••"
    if len(value) <= 16:
        return "…" + value[-4:]
    return value[:3] + "…" + value[-4:]


_TOKENISH = re.compile(r"[A-Za-z0-9_\-.:]{28,}")
_URL_SECRET = re.compile(r"((?:key|api_key|access_token|token|input_token)=)[^&\s\"']+", re.I)
_BEARER = re.compile(r"(Bearer\s+)\S+", re.I)
_TG_URL = re.compile(r"/bot\d+:[A-Za-z0-9_\-]+")


def scrub(text: object, limit: int = 180) -> str:
    """Strip every known key, URL key, bearer token and long token-like string."""
    out = str(text or "")
    with _SECRETS_LOCK:
        secrets = sorted(_SECRETS, key=len, reverse=True)
    for secret in secrets:
        if secret in out:
            out = out.replace(secret, mask(secret))
    out = _URL_SECRET.sub(r"\1…", out)
    out = _BEARER.sub(r"\1…", out)
    out = _TG_URL.sub("/bot…", out)
    out = _TOKENISH.sub(lambda m: mask(m.group(0)), out)
    out = " ".join(out.split())
    return out if len(out) <= limit else out[: limit - 1] + "…"


def value(name: str) -> tuple[str, str]:
    """(value, where) of one key: .env / environment first, then the old files."""
    env = os.getenv(name, "").strip()
    if not env:
        env = str(getattr(settings, name.lower(), "") or "").strip()
    if env:
        _remember(env)
        return env, ".env"
    path = _FILE_FALLBACK.get(name)
    if path:
        try:
            text = (settings.root / path).read_text(encoding="utf-8").strip()
        except OSError:
            text = ""
        if text:
            _remember(text)
            return text, path
    if name in _TELEGRAM_FILE:
        try:
            data = json.loads((settings.root / "credentials" / "telegram.json").read_text(encoding="utf-8"))
            text = str(data.get(_TELEGRAM_FILE[name]) or "").strip()
        except Exception:
            text = ""
        if text:
            _remember(text)
            return text, "credentials/telegram.json"
    return "", ""


class CheckError(RuntimeError):
    def __init__(self, message: str, code: int = 0):
        super().__init__(message)
        self.code = code


def _http(url: str, headers: dict | None = None, data: bytes | None = None,
          method: str | None = None, timeout: int = TIMEOUT) -> tuple[dict | list | str, dict]:
    """GET/POST and decode JSON. Raises CheckError with a short, scrubbed reason."""
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(400_000).decode("utf-8", errors="replace")
            head = {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(4000).decode("utf-8", errors="replace")
            parsed = json.loads(body)
            err = parsed.get("error", parsed) if isinstance(parsed, dict) else parsed
            if isinstance(err, dict):
                body = str(err.get("message") or err.get("description") or err.get("error_description")
                           or err.get("code") or err)
            elif isinstance(parsed, dict) and parsed.get("errors"):
                first = parsed["errors"][0]
                body = str(first.get("message") if isinstance(first, dict) else first)
            elif isinstance(parsed, dict) and parsed.get("description"):
                body = str(parsed["description"])
            else:
                body = str(err)
        except Exception:
            pass
        raise CheckError(scrub(f"HTTP {exc.code}: {body or exc.reason}"), exc.code) from None
    except urllib.error.URLError as exc:
        raise CheckError(scrub(f"Not reachable: {exc.reason}")) from None
    except TimeoutError:
        raise CheckError("No answer within 10 s") from None
    except OSError as exc:
        raise CheckError(scrub(f"Network error: {exc}")) from None
    try:
        return json.loads(raw), head
    except ValueError:
        return raw, head


def _result(status: str, account: str = "", detail: str = "", rows: list | None = None) -> dict:
    return {"status": status, "account": scrub(account, 120), "detail": scrub(detail),
            "rows": rows or []}


def _fail(exc: Exception) -> dict:
    return _result("fail", detail=str(exc) if isinstance(exc, CheckError) else scrub(exc))


# ------------------------------------------------------------------ the service list
@dataclass
class Service:
    id: str
    name: str
    group: str
    used_for: str
    env: tuple = ()               # keys pasted here, saved in .env
    url: str = ""                 # where the key is made
    required: bool = False
    free_tier: str = ""
    check: Callable[[], dict] | None = None
    help_ur: str = ""             # short Roman Urdu help
    connect_section: str = ""     # per-channel flow on the Connections tab instead of a key box
    labels: dict = field(default_factory=dict)  # env name -> input label

    @property
    def savable(self) -> bool:
        return bool(self.env) and not self.connect_section

    @property
    def needs_key(self) -> bool:
        return self.group != "free"

    def masked(self) -> list[dict]:
        out = []
        for name in self.env:
            val, where = value(name)
            out.append({"name": name, "label": self.labels.get(name, name), "set": bool(val),
                        "hint": mask(val), "where": where})
        return out


def _need(*names: str) -> list[str] | None:
    """The values of these keys, or None when the first one is missing."""
    vals = [value(n)[0] for n in names]
    return vals if vals[0] else None


# ---- AI text
def _check_gemini(name: str) -> Callable[[], dict]:
    def check() -> dict:
        vals = _need(name)
        if not vals:
            return _result("unset")
        try:
            data, _ = _http("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",
                            headers={"x-goog-api-key": vals[0]})
        except CheckError as exc:
            return _fail(exc)
        models = [m.get("name", "") for m in (data.get("models") or [])] if isinstance(data, dict) else []
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
        has = any(m.endswith("/" + model) for m in models)
        return _result("ok", "", f"{len(models)} models open" + (f", {model} ✓" if has else "")
                       + " · Google does not say which account owns a key")
    return check


def _check_openai_style(base: str, name: str, label: str) -> Callable[[], dict]:
    def check() -> dict:
        vals = _need(name)
        if not vals:
            return _result("unset")
        try:
            data, _ = _http(f"{base}/models", headers={"Authorization": f"Bearer {vals[0]}"})
        except CheckError as exc:
            return _fail(exc)
        count = len(data.get("data") or []) if isinstance(data, dict) else 0
        return _result("ok", "", f"{count} models open · {label} does not say which account owns a key")
    return check


def _check_pollinations() -> dict:
    vals = _need("POLLINATIONS_API_KEY")
    text_on = os.getenv("ENABLE_POLLINATIONS_TEXT", "true").lower() == "true"
    if not vals:
        return _result("unset", detail="Works without a key too (slower, shared queue)."
                       + ("" if text_on else " Text use is off (ENABLE_POLLINATIONS_TEXT=false)."))
    key = vals[0]
    if key.startswith("pk_"):
        return _result("warn", detail="pk_ is a publishable app key; the API wants the secret sk_ key.")
    headers = {"Authorization": f"Bearer {key}"}
    try:
        profile, _ = _http("https://gen.pollinations.ai/account/profile", headers=headers)
    except CheckError as exc:
        return _fail(exc)
    profile = profile if isinstance(profile, dict) else {}
    who = profile.get("email") or profile.get("name") or profile.get("githubUsername") or ""
    detail = ""
    try:
        balance, _ = _http("https://gen.pollinations.ai/account/balance", headers=headers)
        if isinstance(balance, dict) and balance.get("balance") is not None:
            detail = f"Balance: {balance.get('balance')} pollen"
    except CheckError:
        pass
    if not text_on:
        detail = (detail + " · " if detail else "") + "text use off (ENABLE_POLLINATIONS_TEXT=false)"
    if not profile.get("email") and not profile.get("name") and who:
        who = f"GitHub: {who}"
    return _result("ok", who, detail)


# ---- AI images
def _check_cloudflare() -> dict:
    token, _ = value("CLOUDFLARE_API_TOKEN")
    account, _ = value("CLOUDFLARE_ACCOUNT_ID")
    if not token:
        return _result("unset")
    if not account:
        return _result("fail", detail="API token saved, but CLOUDFLARE_ACCOUNT_ID is missing.")
    headers = {"Authorization": f"Bearer {token}"}
    try:
        try:
            _http("https://api.cloudflare.com/client/v4/user/tokens/verify", headers=headers)
        except CheckError as exc:
            if exc.code not in (400, 401, 403, 404):
                raise
            # Account-owned tokens are verified under the account instead.
            _http(f"https://api.cloudflare.com/client/v4/accounts/{urllib.parse.quote(account)}/tokens/verify",
                  headers=headers)
    except CheckError as exc:
        return _fail(exc)
    name = ""
    try:
        data, _ = _http(f"https://api.cloudflare.com/client/v4/accounts/{urllib.parse.quote(account)}",
                        headers=headers)
        name = str((data.get("result") or {}).get("name") or "") if isinstance(data, dict) else ""
    except CheckError:
        try:
            data, _ = _http("https://api.cloudflare.com/client/v4/accounts?per_page=5", headers=headers)
            rows = data.get("result") or [] if isinstance(data, dict) else []
            name = next((str(r.get("name")) for r in rows if r.get("id") == account), "")
        except CheckError:
            pass
    if os.getenv("CLOUDFLARE_OFF", "").strip().lower() in ("1", "true", "yes"):
        return _result("warn", name, "Token works, but CLOUDFLARE_OFF is set in this process.")
    used = _cloudflare_neurons_today(account, headers)
    if used is None:
        return _result("ok", name, "Token valid. Free: 10,000 Neurons a day.")
    if used >= 10_000:
        return _result("warn", name, f"Today's free allocation is used up ({used:,} of 10,000 Neurons); "
                                     "it resets at 00:00 UTC.")
    return _result("ok", name, f"{used:,} of 10,000 free Neurons used today (UTC).")


def _cloudflare_neurons_today(account: str, headers: dict) -> int | None:
    """Neurons used today from the read-only GraphQL analytics (needs Analytics:Read).

    Returns None when the token may not read analytics; a 429 or a
    "daily free allocation" answer anywhere means it is used up."""
    today = datetime.now(timezone.utc).date().isoformat()
    query = {"query": "query($a:String!,$d:Date!){viewer{accounts(filter:{accountTag:$a}){"
                      "aiInferenceAdaptiveGroups(limit:1,filter:{date:$d}){sum{totalNeurons}}}}}",
             "variables": {"a": account, "d": today}}
    try:
        data, _ = _http("https://api.cloudflare.com/client/v4/graphql",
                        headers={**headers, "Content-Type": "application/json"},
                        data=json.dumps(query).encode())
    except CheckError as exc:
        if exc.code == 429 or "daily free allocation" in str(exc).lower():
            return 10_000
        return None
    try:
        accounts = data["data"]["viewer"]["accounts"]
        groups = accounts[0]["aiInferenceAdaptiveGroups"] if accounts else []
        return int(round(float(groups[0]["sum"]["totalNeurons"]))) if groups else 0
    except Exception:
        text = json.dumps(data)[:2000].lower() if not isinstance(data, str) else data.lower()
        return 10_000 if "daily free allocation" in text else None


def _check_google_cse() -> dict:
    key, _ = value("GOOGLE_IMAGE_API_KEY")
    cx, _ = value("GOOGLE_IMAGE_CX")
    if not key:
        return _result("unset")
    if not cx:
        return _result("fail", detail="GOOGLE_IMAGE_CX (search engine id) is missing.")
    return _result("warn", detail="Saved, not tested: every test spends one of the 100 free searches a day.")


def _check_openai_images() -> dict:
    return _check_openai_style("https://api.openai.com/v1", "OPENAI_API_KEY", "OpenAI")()


# ---- stock
def _check_pexels() -> dict:
    vals = _need("PEXELS_API_KEY")
    if not vals:
        return _result("unset")
    try:
        _, head = _http("https://api.pexels.com/v1/search?query=sky&per_page=1",
                        headers={"Authorization": vals[0]})
    except CheckError as exc:
        return _fail(exc)
    left = head.get("x-ratelimit-remaining")
    return _result("ok", "", f"{left} requests left this month" if left else "Search works")


def _check_query_key(url: str, label: str, name: str, header: str = "") -> Callable[[], dict]:
    def check() -> dict:
        vals = _need(name)
        if not vals:
            return _result("unset")
        try:
            if header:
                _, head = _http(url, headers={header: vals[0]})
            else:
                _, head = _http(url + urllib.parse.quote(vals[0]))
        except CheckError as exc:
            return _fail(exc)
        left = head.get("x-ratelimit-remaining")
        return _result("ok", "", f"{left} requests left this hour" if left else "Search works")
    return check


# ---- publishing (per channel)
def _channels():
    try:
        from .channels import load_channels

        return load_channels()
    except Exception:
        return []


def _google_access_token(path) -> tuple[str, dict]:
    """A working access token from a saved Google login, refreshed in memory only."""
    data = json.loads(path.read_text(encoding="utf-8"))
    _remember(data.get("token"), data.get("refresh_token"), data.get("client_secret"))
    token = str(data.get("token") or "")
    expiry = str(data.get("expiry") or "")
    fresh = False
    if token and expiry:
        try:
            when = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            fresh = when - datetime.now(timezone.utc) > timedelta(seconds=90)
        except ValueError:
            fresh = False
    if not fresh:
        if not data.get("refresh_token"):
            raise CheckError("Login has no refresh token: connect again")
        body = urllib.parse.urlencode({
            "client_id": data.get("client_id", ""), "client_secret": data.get("client_secret", ""),
            "refresh_token": data.get("refresh_token", ""), "grant_type": "refresh_token",
        }).encode()
        try:
            got, _ = _http(str(data.get("token_uri") or "https://oauth2.googleapis.com/token"), data=body,
                           headers={"Content-Type": "application/x-www-form-urlencoded"})
        except CheckError as exc:
            if "invalid_grant" in str(exc) or "expired or revoked" in str(exc).lower():
                raise CheckError("Login expired or was revoked: connect again", exc.code) from None
            raise
        token = str(got.get("access_token") or "") if isinstance(got, dict) else ""
        _remember(token)
    if not token:
        raise CheckError("No access token")
    body = urllib.parse.urlencode({"access_token": token}).encode()
    info, _ = _http("https://oauth2.googleapis.com/tokeninfo", data=body,
                    headers={"Content-Type": "application/x-www-form-urlencoded"})
    return token, info if isinstance(info, dict) else {}


def _rollup(rows: list[dict], empty: str) -> dict:
    """One status for a per-channel service: channels left unconnected are not a failure."""
    if not rows:
        return _result("unset", detail=empty)
    ok = sum(1 for r in rows if r["status"] == "ok")
    bad = sum(1 for r in rows if r["status"] in ("fail", "warn"))
    if not ok and not bad:
        status = "unset"
    elif bad:
        status = "warn" if ok else "fail"
    else:
        status = "ok"
    accounts = sorted({r["account"] for r in rows if r.get("account") and "@" in r["account"]})
    return _result(status, ", ".join(accounts), f"{ok} of {len(rows)} channels connected", rows)


def _row(label: str, status: str, account: str = "", detail: str = "", link: str = "") -> dict:
    return {"label": label, "status": status, "account": scrub(account, 120), "detail": scrub(detail),
            "link": link}


def _check_youtube(analytics: bool = False) -> Callable[[], dict]:
    def check() -> dict:
        from . import youtube_accounts

        rows = []
        for ch in _channels():
            title = ""
            try:
                title = json.loads((settings.root / "data" / "brand" / ch.id / "youtube.json")
                                   .read_text(encoding="utf-8")).get("title", "")
            except Exception:
                pass
            for acc in youtube_accounts.list_accounts(ch.id):
                path = acc.token_path
                if analytics:
                    path = path.with_name(f"{path.stem}_analytics{path.suffix}")
                label = f"{ch.name} · {acc.label}" if acc.id != "main" else ch.name
                link = f"/?channel={ch.id}#youtube"
                if not path.is_file():
                    rows.append(_row(label, "unset", detail="Not connected", link=link))
                    continue
                saved = youtube_accounts.account_email(ch.id, acc.id)
                try:
                    _, info = _google_access_token(path)
                except Exception as exc:
                    rows.append(_row(label, "fail", saved, str(exc) if isinstance(exc, CheckError) else scrub(exc),
                                     link))
                    continue
                email = str(info.get("email") or "") or saved
                shown = (title + " — " if title and acc.id == "main" else "") + (email or "email not saved")
                rows.append(_row(label, "ok", shown, "Login works", link))
        return _rollup(rows, "No channels yet")
    return check


def _check_drive() -> dict:
    path = settings.root / "credentials" / "drive_token.json"
    if not path.is_file():
        on = os.getenv("ENABLE_DRIVE_STORAGE", "false").lower() == "true"
        return _result("unset", detail="Only needed when ENABLE_DRIVE_STORAGE=true." if not on
                       else "ENABLE_DRIVE_STORAGE is on but Drive is not connected.")
    try:
        _, info = _google_access_token(path)
    except Exception as exc:
        return _fail(exc)
    return _result("ok", str(info.get("email") or ""), "Login works")


def _check_facebook() -> dict:
    """From the saved state only. Page tokens are deliberately NOT used from this PC:
    the same tokens used from Pakistan and from GitHub's servers within hours made
    Facebook lock the account (see social_accounts.facebook_place)."""
    from . import social_accounts

    rows = []
    for ch in _channels():
        fb = social_accounts.account(ch.id, "facebook")
        _remember(fb.get("page_access_token"))
        link = f"/?channel={ch.id}#facebook"
        if not (fb.get("page_id") and fb.get("page_access_token")):
            rows.append(_row(ch.name, "unset", detail="Not connected", link=link))
        elif fb.get("verified_name"):
            owner = fb.get("owner_name") if fb.get("owner_name") not in (None, "", "-") else ""
            rows.append(_row(ch.name, "ok", fb["verified_name"] + (f" (owner: {owner})" if owner else ""),
                             "Page token saved and verified", link))
        else:
            rows.append(_row(ch.name, "fail", detail="Saved but not verified: press Verify on Connections", link=link))
    result = _rollup(rows, "No channels yet")
    result["detail"] += " · from saved state (not re-checked from this PC, on purpose)"
    return result


def _check_zernio() -> dict:
    from . import social_accounts

    rows, seen = [], {}
    for ch in _channels():
        tt = social_accounts.account(ch.id, "tiktok")
        key = str(tt.get("zernio_api_key") or "")
        link = f"/?channel={ch.id}#tiktok"
        if not key:
            rows.append(_row(ch.name, "unset", detail="No Zernio key", link=link))
            continue
        _remember(key)
        if key not in seen:
            try:
                data, _ = _http("https://zernio.com/api/v1/accounts", headers={"Authorization": f"Bearer {key}"})
                accs = data.get("accounts", []) if isinstance(data, dict) else []
                seen[key] = ("ok", ", ".join(
                    f"@{str(a.get('username') or a.get('displayName') or '?').lstrip('@')} ({a.get('platform')})"
                    for a in accs if a.get("isActive", True)) or "no accounts connected in Zernio")
            except CheckError as exc:
                seen[key] = ("fail", str(exc))
        status, text = seen[key]
        rows.append(_row(ch.name, status, text if status == "ok" else "", "" if status == "ok" else text, link))
    return _rollup(rows, "No channels yet")


# ---- notifications / infra
def _check_telegram() -> dict:
    token, _ = value("TELEGRAM_BOT_TOKEN")
    chat, _ = value("TELEGRAM_CHAT_ID")
    if not token:
        return _result("unset")
    try:
        data, _ = _http(f"https://api.telegram.org/bot{token}/getMe")
    except CheckError as exc:
        if not exc.code:
            return _result("fail", detail=f"{exc} — api.telegram.org is not reachable from this PC "
                                          "(GitHub runs can still send).")
        return _fail(exc)
    me = data.get("result", {}) if isinstance(data, dict) else {}
    who = f"@{me.get('username')}" if me.get("username") else "bot"
    if not chat:
        return _result("warn", who, "No chat id yet: open the bot, press Start, then Connect on System.")
    return _result("ok", who, f"Chat id {mask(chat)}")


def _check_github() -> dict:
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        _remember(token)
        try:
            user, _ = _http("https://api.github.com/user", headers={"Authorization": f"Bearer {token}"})
        except CheckError as exc:
            return _fail(exc)
        user = user if isinstance(user, dict) else {}
        return _result("ok", f"{user.get('login', '')}" + (f" ({user['email']})" if user.get("email") else ""),
                       "GITHUB_TOKEN works")
    try:
        from . import github_identity

        info = github_identity.identity()
    except Exception as exc:
        return _fail(exc)
    if info.get("error") or not info.get("login"):
        return _result("unset", detail=info.get("error") or "Run: gh auth login")
    detail = "Signed in with the GitHub CLI (gh)" + (f" · repo {info['repo']}" if info.get("repo") else "")
    if info.get("warning"):
        return _result("warn", info["login"], info["warning"])
    return _result("ok", info["login"] + (f" ({info['email']})" if info.get("email") else ""), detail)


def _check_kaggle() -> dict:
    token, _ = value("KAGGLE_API_TOKEN")
    user, _ = value("KAGGLE_USERNAME")
    if not token:
        return _result("unset", detail="Only for the AIN NEWS anchor (anchor_lipsync).")
    if not user:
        return _result("fail", detail="KAGGLE_USERNAME is missing.")
    try:
        _http("https://www.kaggle.com/api/v1/datasets/list?mine=true&page=1",
              headers={"Authorization": f"Bearer {token}"})
    except CheckError as exc:
        return _fail(exc)
    return _result("ok", user, "Token works")


def _reachable(url: str, method: str = "GET") -> Callable[[], dict]:
    def check() -> dict:
        try:
            _http(url, method=method, headers={"Accept": "*/*"})
        except CheckError as exc:
            # A HEAD the server refuses still proves it is up.
            if exc.code in (400, 403, 405):
                return _result("nokey", detail="Reachable")
            return _result("fail", detail=str(exc))
        return _result("nokey", detail="Reachable")
    return check


def _check_edge_tts() -> dict:
    try:
        import asyncio

        import edge_tts  # noqa: F401
        from . import tts  # noqa: F401  (applies the bot's endpoint patch)

        voices = asyncio.run(asyncio.wait_for(edge_tts.list_voices(), TIMEOUT))
    except Exception as exc:
        return _result("fail", detail=scrub(exc) or "Voice list did not load")
    return _result("nokey", detail=f"{len(voices)} voices available")


SERVICES: list[Service] = [
    # AI text
    Service("gemini", "Google Gemini", "text", "Scripts, titles, topics, fact checks (main AI).",
            ("GEMINI_API_KEY",), "https://aistudio.google.com/apikey", True,
            "Free tier: per-minute and per-day limits per model; no card needed.",
            _check_gemini("GEMINI_API_KEY"), "Ye bot ka main AI hai. Google AI Studio se free key banayein."),
    Service("gemini2", "Google Gemini (2nd key)", "text", "Extra Gemini key, used when the first one hits its daily limit.",
            ("GEMINI_API_KEY_2",), "https://aistudio.google.com/apikey", False,
            "Free; best from a different Google account (own daily limit).",
            _check_gemini("GEMINI_API_KEY_2"), "Doosre Gmail se key banayein to limit double ho jati hai."),
    Service("gemini3", "Google Gemini (3rd key)", "text", "A third Gemini key for even more free requests.",
            ("GEMINI_API_KEY_3",), "https://aistudio.google.com/apikey", False,
            "Free; from a third Google account.", _check_gemini("GEMINI_API_KEY_3")),
    Service("groq", "Groq", "text", "Fast free fallback AI when Gemini is busy.",
            ("GROQ_API_KEY",), "https://console.groq.com/keys", False,
            "Free tier with per-minute / per-day limits.",
            _check_openai_style("https://api.groq.com/openai/v1", "GROQ_API_KEY", "Groq"),
            "Gemini band ho to ye kaam aata hai. Free key."),
    Service("openai", "OpenAI", "text", "Optional paid AI for text and gpt-image pictures/thumbnails.",
            ("OPENAI_API_KEY",), "https://platform.openai.com/api-keys", False,
            "Paid (prepaid credit); the check only lists models and costs nothing.",
            _check_openai_images, "Ye paid hai; zaroori nahi."),
    Service("pollinations", "Pollinations", "images", "Free AI pictures (flux) and backup AI text.",
            ("POLLINATIONS_API_KEY",), "https://enter.pollinations.ai/keys", False,
            "Free without a key; a free sk_ key gives a faster queue.", _check_pollinations,
            "Key ke baghair bhi chalta hai; sk_ key se tez."),
    # AI images
    Service("cloudflare", "Cloudflare Workers AI", "images", "Free AI pictures (FLUX) for cartoon scenes and thumbnails.",
            ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"), "https://dash.cloudflare.com/profile/api-tokens", False,
            "Free: 10,000 Neurons a day (resets 00:00 UTC).", _check_cloudflare,
            "Token banate waqt 'Workers AI' template chunein. Account ID dashboard ke right side par hota hai.",
            labels={"CLOUDFLARE_API_TOKEN": "API token", "CLOUDFLARE_ACCOUNT_ID": "Account ID"}),
    Service("google_cse", "Google image search", "images", "Optional: finds web pictures when nothing else has one.",
            ("GOOGLE_IMAGE_API_KEY", "GOOGLE_IMAGE_CX"), "https://programmablesearchengine.google.com/controlpanel/all",
            False, "100 free searches a day; Google closed this API to new users.", _check_google_cse,
            labels={"GOOGLE_IMAGE_API_KEY": "API key", "GOOGLE_IMAGE_CX": "Search engine ID (cx)"}),
    # stock
    Service("pexels", "Pexels", "stock", "Free stock photos and video clips for scenes and thumbnails.",
            ("PEXELS_API_KEY",), "https://www.pexels.com/api/", True,
            "Free: 200 requests an hour, 20,000 a month.", _check_pexels,
            "Stock videos ke liye sab se zaroori. Free key."),
    Service("pixabay", "Pixabay", "stock", "More free stock clips and pictures.",
            ("PIXABAY_API_KEY",), "https://pixabay.com/api/docs/", False,
            "Free: 100 requests a minute.",
            _check_query_key("https://pixabay.com/api/?q=sky&per_page=3&key=", "Pixabay", "PIXABAY_API_KEY"),
            "Login kar ke docs page par apni key nazar aati hai."),
    Service("coverr", "Coverr", "stock", "Free stock video clips.",
            ("COVERR_API_KEY",), "https://coverr.co/developers", False,
            "Free API key (Profile → API).",
            _check_query_key("https://api.coverr.co/videos?query=sky&page_size=1&api_key=", "Coverr", "COVERR_API_KEY")),
    Service("datagov", "Smithsonian (api.data.gov)", "stock", "Public-domain museum footage and pictures.",
            ("DATA_GOV_API_KEY",), "https://api.data.gov/signup/", False,
            "Free: 1,000 requests an hour.",
            _check_query_key("https://api.si.edu/openaccess/api/v1.0/search?q=sky&rows=1&api_key=",
                             "api.data.gov", "DATA_GOV_API_KEY")),
    Service("nps", "US National Park Service", "stock", "Public-domain nature footage (parks, glaciers).",
            ("NPS_API_KEY",), "https://www.nps.gov/subjects/developer/get-started.htm", False,
            "Free: 1,000 requests an hour.",
            _check_query_key("https://developer.nps.gov/api/v1/parks?limit=1", "NPS", "NPS_API_KEY",
                             header="X-Api-Key")),
    # publishing
    Service("youtube", "YouTube upload", "publish", "Uploads every video (one Google login per channel).",
            (), "https://console.cloud.google.com/apis/credentials", True,
            "Free: 10,000 quota units a day per Google Cloud project (≈6 uploads).",
            _check_youtube(False), "Har channel ka login Connections tab se hota hai.", connect_section="youtube"),
    Service("youtube_analytics", "YouTube Analytics", "publish", "Reads views and watch time for the reports.",
            (), "https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com", False,
            "Free.", _check_youtube(True), connect_section="youtube"),
    Service("facebook", "Facebook Pages", "publish", "Cross-posts Reels and photo posts to each channel's Page.",
            (), "https://developers.facebook.com/tools/explorer/", False, "Free.", _check_facebook,
            "Page token Connections tab ke Facebook hisse mein lagta hai.", connect_section="facebook"),
    Service("zernio", "Zernio (TikTok / Instagram)", "publish", "Posts public TikToks and Instagram Reels.",
            (), "https://zernio.com/dashboard/api-keys", False,
            "Free for the first 2 connected accounts, unlimited posts.", _check_zernio,
            "Zernio key har channel ke TikTok hisse mein lagti hai.", connect_section="tiktok"),
    # notify
    Service("telegram", "Telegram", "notify", "Sends upload notices and Video QA Approve / Reject to your phone.",
            ("TELEGRAM_BOT_TOKEN",), "https://t.me/BotFather", False,
            "Free.", _check_telegram,
            "Telegram mein @BotFather kholein, /newbot likhein, jo token mile woh yahan paste karein."),
    # infra
    Service("github", "GitHub", "infra", "Daily runs (GitHub Actions) and 'Send to GitHub'.",
            (), "https://cli.github.com/", True,
            "Free for public repos; 2,000 Action minutes a month on private ones.", _check_github,
            "Is PC par 'gh auth login' chalayein."),
    Service("kaggle", "Kaggle", "infra", "Free GPU for the AIN NEWS anchor lip-sync.",
            ("KAGGLE_API_TOKEN", "KAGGLE_USERNAME"), "https://www.kaggle.com/settings", False,
            "Free: about 30 GPU hours a week.", _check_kaggle,
            "Settings → API → Generate New Token.",
            labels={"KAGGLE_API_TOKEN": "API token", "KAGGLE_USERNAME": "Username"}),
    Service("drive", "Google Drive", "infra", "Optional backup of finished videos.",
            (), "", False, "Free 15 GB.", _check_drive, connect_section="system"),
    # free
    Service("edge_tts", "Microsoft Edge voices (edge-tts)", "free", "The narration voice of every video.",
            check=_check_edge_tts, free_tier="Free, no key."),
    Service("wikimedia", "Wikimedia Commons / Wikipedia", "free", "Openly licensed pictures, film and 'on this day' facts.",
            check=_reachable("https://commons.wikimedia.org/w/api.php?action=query&meta=siteinfo&format=json"),
            free_tier="Free, no key."),
    Service("openverse", "Openverse", "free", "Openly licensed pictures.",
            check=_reachable("https://api.openverse.org/v1/images/?q=sky&page_size=1"), free_tier="Free, no key."),
    Service("nasa_images", "NASA Image Library", "free", "Space footage and pictures.",
            check=_reachable("https://images-api.nasa.gov/search?q=moon&page_size=1"), free_tier="Free, no key."),
    Service("nasa_gibs", "NASA GIBS (satellite maps)", "free", "Satellite imagery for the map videos.",
            check=_reachable("https://gibs.earthdata.nasa.gov/wms/epsg3857/best/wms.cgi", "HEAD"),
            free_tier="Free, no key."),
    Service("news_rss", "News feeds (Google News, BBC, NPR)", "free", "Trending and breaking-news topics.",
            check=_reachable("https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en", "HEAD"),
            free_tier="Free, no key."),
]
BY_ID = {s.id: s for s in SERVICES}

# ------------------------------------------------------------------ cache
_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()


def _run(service: Service) -> dict:
    started = time.time()
    try:
        result = service.check() if service.check else _result("nokey")
    except Exception as exc:  # a check must never break the page
        result = _result("fail", detail=f"Check crashed: {scrub(exc)}")
    result["id"] = service.id
    result["checked_at"] = datetime.now().strftime("%H:%M")
    result["ms"] = int((time.time() - started) * 1000)
    with _CACHE_LOCK:
        _CACHE[service.id] = (time.time(), result)
    return result


def results(force: bool = False, only: list[str] | None = None) -> dict[str, dict]:
    """Every service's result, checked in parallel; cached for CACHE_SECONDS."""
    wanted = [s for s in SERVICES if not only or s.id in only]
    now = time.time()
    with _CACHE_LOCK:
        stale = [s for s in wanted if force or s.id not in _CACHE or now - _CACHE[s.id][0] > CACHE_SECONDS]
    if stale:
        with ThreadPoolExecutor(max_workers=min(16, len(stale))) as pool:
            list(pool.map(_run, stale))
    with _CACHE_LOCK:
        return {s.id: dict(_CACHE[s.id][1]) for s in wanted if s.id in _CACHE}


def forget(service_id: str) -> None:
    with _CACHE_LOCK:
        _CACHE.pop(service_id, None)


def summary(res: dict[str, dict]) -> dict:
    keyed = [s for s in SERVICES if s.needs_key]
    ok = sum(1 for s in keyed if res.get(s.id, {}).get("status") in ("ok", "warn"))
    missing_required = [s.name for s in keyed if s.required and res.get(s.id, {}).get("status") not in ("ok", "warn")]
    return {"connected": ok, "total": len(keyed), "missing_required": missing_required}


def static_view() -> list[dict]:
    """What the page shows before any check has run: no network, masked keys only."""
    groups = []
    for gid, title in GROUPS:
        items = []
        for s in SERVICES:
            if s.group != gid:
                continue
            items.append({
                "id": s.id, "name": s.name, "used_for": s.used_for, "url": s.url, "required": s.required,
                "free_tier": s.free_tier, "help_ur": s.help_ur, "savable": s.savable,
                "connect_section": s.connect_section, "fields": s.masked(), "needs_key": s.needs_key,
            })
        if items:
            groups.append({"id": gid, "title": title, "services": items})
    return groups


_VALID_VALUE = re.compile(r"^[\x21-\x7e]{1,600}$")


def clean_values(service_id: str, form: dict) -> dict[str, str]:
    """The non-empty, safe key values pasted for one service (only its own env names)."""
    service = BY_ID.get(service_id)
    if not service or not service.savable:
        raise ValueError("This service has no key to paste here.")
    out = {}
    for name in service.env:
        val = str(form.get(name) or "").strip()
        if not val:
            continue
        if not _VALID_VALUE.match(val) or val.startswith(("'", '"')) or "#" in val:
            raise ValueError(f"{service.labels.get(name, name)}: paste only the key itself (no spaces, quotes or #).")
        out[name] = val
    if not out:
        raise ValueError("Paste a key first.")
    _remember(*out.values())
    return out

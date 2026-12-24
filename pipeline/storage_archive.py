"""Storage routing — HYBRID PAKKA (Rishabh ki haan, 13 Dec shaam).
Supabase=text/logs, Telegram bot=<50MB reel/song, Drive/MEGA=assets
aur badi/long file, YouTube=sirf asal upload/preview. Papa ka B2 alag.
2 saal wala niyam rahega: purana data saaf, master Telegram/Drive par.

Sahi limit (audit ne 2GB/file bot se kaha tha — woh galat hai):
- Telegram cloud Bot API: upload 50MB, download 20MB.
- 2GB sirf local Bot API server ya khud app se bhejne par.
- Papa ka B2 sirf Papa ka — yahan kabhi nahi.

14 Dec sudhaar (backend e) — pehle archive asal mein chal hi nahi sakta
tha: ye file TG_BOT_TOKEN/TG_ARCHIVE_CHAT_ID maangti thi jabki workflow
TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID deta tha, aur ARCHIVE_ENABLED
workflow mein tha hi nahi. Ab dono naam chalte hain (archive channel
alag ho toh TG_ARCHIVE_CHAT_ID / TELEGRAM_ARCHIVE_CHAT_ID pehle),
50MB+ video ki halki send-copy khud banti hai (master Drive par,
caption mein saaf likha), error mein token redact, aur generation_jobs
done file par archive_file bulata hai (ARCHIVE_ENABLED taale ke peeche).

Hardened: malformed types, secret/token leak, unsafe redirects, non-callable
opener, unbounded reads, HTML-as-success, path traversal/backslash/CRLF,
symlink upload/manifest, predictable temp, corrupt manifest reset, multipart
CRLF injection, subprocess injection. Fail closed with RuntimeError.

Additional hardening (probe-driven):
- Secret-named files (.env, *.pem, *.key, id_rsa, credentials*) blocked.
- Caption scrub: API keys/tokens/passwords redacted; bidi/zero-width/control
  stripped (Devanagari + ZWJ/ZWNJ preserved).
- Opener ok must be exactly True; result.message_id must be int.
- Empty files rejected. Token/chat_id format validated.
- Evil env mapping never crashes; fail-closed status.
- channel/job_id scrubbed/validated before manifest write.
- now bounded 1970–2100; clean RuntimeError on invalid.
- Hardlinked manifest/files refused (nlink > 1).

Batch26 lane B (Mercury ARCHIVE-ENABLE-PATH draft, asal code se verify):
- ARCHIVE_ENABLED band hi hai (workflow mein "false"; yahan true NAHI
  kiya). Enable se pehle jaanch ke liye ARCHIVE_DRY_RUN="true" (exact
  string, ARCHIVE_ENABLED jaisa hi niyam — bool True nahi chalega):
  network zero, manifest write zero, sirf sachha would-status. Dono
  true hon toh bhi dry-run jeet-ta hai (upload nahi) — galti se enable
  ho jaye toh bhi pehle jaanch hi hogi.
- Draft reject: manifest dict{"archived_files":[path]} wala sketch
  (asal manifest list hai, sha256+master_status par idempotent pehle
  se hai); 50MB+ par early "large-file ok" return (asal send-copy +
  ledger tod deta); env bool `is True` jaanch (env value string hoti
  hai). Size-cap/secret/caption-scrub/corrupt-manifest pehle se the.
- Fail sachha: har outcome mein ok/non_blocking; telegram fail par
  telegram-failed ledger mein, READY nahi rukta (caller bhi pakadta
  hai); manifest write fail ho toh upload ka sachha status +
  manifest_error laut-ta hai, jhootha crash/success nahi.
"""
import hashlib
import json
from datetime import datetime, timezone
import collections.abc
import os
import re
import socket
import subprocess
import tempfile
import urllib.request
import urllib.error
import uuid

ROUTES = {
    "text": "Supabase (scripts/prompts/analytics/schedule — 500MB DB free)",
    "video_final": "Private Telegram channel (document mode, zero compression; "
                   "bot se 50MB tak, bada ho toh halki send-copy yahan, "
                   "master Drive/MEGA par)",
    "assets": "Google Drive 15GB (thumbnail/logo/LUT/stem); MEGA backup par "
              "transfer/inactivity limit dhyaan se",
    "code": "GitHub private repo (Rishabh ke naam, hamesha private)",
    "preview": "Private YouTube godam — sirf preview/analysis copy, master nahi",
    "raw": "Laptop par NAHI (Rishabh ka niyam) — raw bada footage alag faisla lagega",
}
BOT_LIMIT = 50 * 1024 * 1024

# --- Hardening: secret filename patterns ---
# Basename par jaanch: .env/.env.local/tmpXXXXXX.env, *.pem/key/p12/pfx,
# id_rsa/id_ed25519..., credentials*, aur naam ke hisse ke roop mein
# creds/secret/token/password/api-key/private-key (creds.json samet —
# apply-lane chauda pattern, 15 Dec). "tokenizer_notes.md" jaisa aam
# shabd nahi pakda jata: hissa alag (separator/start/end) hona chahiye.
_SECRET_FILENAME_RE = re.compile(
    r"(^.*\.env($|\..*)"
    r"|.*\.(pem|key|p12|pfx|keystore|jks)$"
    r"|id_(rsa|ed25519|ecdsa|dsa)(\..*)?"
    r"|credentials?.*"
    r"|\.(netrc|htpasswd|git-credentials)"
    r"|(^|.*[^a-z0-9])(credentials?|creds?|secrets?|tokens?|passwords?|passwd"
    r"|api[_-]?key|access[_-]?key|private[_-]?key)([^a-z0-9]|$).*)",
    re.IGNORECASE
)


def _is_secret_filename(name):
    base = re.split(r"[/\\]", str(name))[-1]
    return bool(_SECRET_FILENAME_RE.match(base))

# --- Hardening: secret value patterns for caption scrubbing ---
_SECRET_VALUE_PATTERNS = [
    (re.compile(r"(?i)(api[_-]?key|access[_-]?token|auth[_-]?token|secret|password|passwd)\s*[:=]\s*\S+"),
     r"\1=<redacted>"),
    (re.compile(r"gsk_[A-Za-z0-9_-]{16,}"), "<redacted>"),
    (re.compile(r"sk-[A-Za-z0-9_-]{16,}"), "<redacted>"),
    (re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), "<redacted>"),
    (re.compile(r"AIza[A-Za-z0-9_-]{20,}"), "<redacted>"),
    (re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b"), "<redacted>"),
]

# --- Hardening: bidi/zero-width/control chars to strip (keep ZWJ U+200D, ZWNJ U+200C) ---
_BIDI_ZERO_WIDTH_RE = re.compile(
    "[\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
    "\u2060\u2061\u2062\u2063\u2064\u2065\u2066\u2067\u2068\u2069"
    "\ufeff]"
)

# --- Hardening: token/chat_id validation ---
_TOKEN_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{20,}$")
_CHAT_ID_RE = re.compile(r"^-?\d{4,}$")

# --- Hardening: secret-like content detection for manifest fields ---
_SECRET_LIKE_RE = re.compile(
    r"(?i)(gsk_[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9_-]{16,}|"
    r"api[_-]?key\s*[:=]\s*\S+|token\s*[:=]\s*\S+|"
    r"password\s*[:=]\s*\S+|BEGIN [A-Z ]*PRIVATE KEY|"
    r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b|xox[baprs]-[A-Za-z0-9-]{10,}|"
    r"AIza[A-Za-z0-9_-]{20,})"
)


def route_for(filename, size_bytes=None):
    if not isinstance(filename, str):
        filename = str(filename)
    if _is_secret_filename(filename):
        return "blocked", "secret file — archive/upload blocked"
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".md", ".json", ".txt", ".sql", ".csv"):
        return "text", ROUTES["text"]
    if isinstance(size_bytes, bool) or not isinstance(size_bytes, int) or size_bytes < 0:
        size_bytes = None
    if ext in (".mp4", ".mov", ".mp3", ".wav"):
        if size_bytes is not None and size_bytes >= BOT_LIMIT:
            return "assets", ("50MB+ file — master Drive/MEGA; Telegram par "
                              "sirf halki send-copy jayegi (bot limit 50MB)")
        return "video_final", ROUTES["video_final"]
    return "assets", ROUTES["assets"]


def _creds(env):
    """(token, chat_id, chat_source) — purane+workflow dono naam.
    Evil env mapping se kabhi crash nahi — (None, None, None) fail-closed."""
    if not isinstance(env, collections.abc.Mapping):
        env = {}
    try:
        token = env.get("TG_BOT_TOKEN") or env.get("TELEGRAM_BOT_TOKEN")
        if token is not None and not isinstance(token, str):
            token = None
        if token:
            token = token.strip()
        for name in ("TG_ARCHIVE_CHAT_ID", "TELEGRAM_ARCHIVE_CHAT_ID",
                     "TELEGRAM_CHAT_ID"):
            val = env.get(name)
            if val is not None and isinstance(val, str) and val.strip():
                return token, val.strip(), name
        return token, None, None
    except Exception:
        return None, None, None


def _env_flag(env, name, _raise=False):
    """Exact 'true' string hi flag kholta hai (bool/1/yes nahi).
    Evil env mapping par fail-closed False, crash kabhi nahi
    (_raise sirf archive_status ke fail-closed note ke liye)."""
    try:
        raw = env.get(name, "")
    except Exception:
        if _raise:
            raise
        return False
    return isinstance(raw, str) and raw.strip().lower() == "true"


def archive_status(env=None):
    if env is None:
        env = os.environ
    if not isinstance(env, collections.abc.Mapping):
        env = {}
    try:
        token, chat, src = _creds(env)
        enabled = _env_flag(env, "ARCHIVE_ENABLED", _raise=True)
        dry_run = _env_flag(env, "ARCHIVE_DRY_RUN", _raise=True)
    except Exception:
        return {"enabled": False, "dry_run": False, "token": False,
                "chat_id": False, "chat_source": None,
                "note": "env read failed — fail closed"}
    return {"enabled": enabled, "dry_run": dry_run,
            "token": bool(token), "chat_id": bool(chat),
            "chat_source": src,
            "note": ("archive taiyaar" if token and chat else
                     "TELEGRAM_BOT_TOKEN + TG_ARCHIVE_CHAT_ID (private "
                     "archive channel) GitHub Secret chahiye")}


def _safe_path(path):
    """Check path is a string, existing regular file, not symlink/hardlink,
    non-empty."""
    if not isinstance(path, str):
        raise RuntimeError("path must be a string")
    if os.path.islink(path):
        raise RuntimeError("symlink not allowed")
    if not os.path.isfile(path):
        raise RuntimeError("not a regular file")
    st = os.stat(path)
    if st.st_nlink > 1:
        raise RuntimeError("hardlink not allowed")
    if st.st_size == 0:
        raise RuntimeError("empty file cannot be archived")
    return os.path.abspath(path)


def _check_no_hardlink(path):
    """Refuse if path exists and is a hardlink (nlink > 1)."""
    try:
        st = os.stat(path)
    except OSError:
        return
    if st.st_nlink > 1:
        raise RuntimeError("hardlink not allowed")


def _redact(text, secrets):
    """Replace any non-empty secret in text with <redacted>."""
    if not isinstance(text, str):
        text = str(text)
    for s in secrets:
        if s and isinstance(s, str) and len(s) > 0:
            text = text.replace(s, "<redacted>")
    return text


def _scrub_caption(caption):
    """Scrub secret patterns from caption."""
    if not isinstance(caption, str):
        caption = str(caption)
    for pattern, repl in _SECRET_VALUE_PATTERNS:
        caption = pattern.sub(repl, caption)
    return caption


def _sanitize_field(value, max_len=1024, allow_crlf=False):
    """Sanitize a multipart field: strip CR/LF, control chars, bidi/zero-width."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = value.strip()
    if not allow_crlf:
        value = re.sub(r"[\r\n\x00-\x1f\x7f]", "", value)
    value = _BIDI_ZERO_WIDTH_RE.sub("", value)
    if max_len and len(value) > max_len:
        value = value[:max_len]
    return value


def _sanitize_filename(name):
    """Sanitize filename for Content-Disposition: only safe chars."""
    if not isinstance(name, str):
        name = str(name)
    name = os.path.basename(name).replace("\\", "/")
    name = _BIDI_ZERO_WIDTH_RE.sub("", name)
    # Keep alnum, dot, dash, underscore, space
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    name = name.strip(". ")
    if not name:
        name = "file"
    return name


def _scrub_manifest_field(value, field_name):
    """Validate and scrub channel/job_id fields. None → None.
    Secret-like content → RuntimeError."""
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)  # numeric job_id legit hai
    if not isinstance(value, str):
        raise RuntimeError(f"{field_name} must be a string")
    value = _sanitize_field(value, max_len=256)
    if _SECRET_LIKE_RE.search(value):
        raise RuntimeError(f"{field_name} contains secret-like content")
    return value


def _is_private_ip(host):
    """Check if host resolves to a private/loopback IP."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return True  # unresolvable => treat as private (fail closed)
    for info in infos:
        ip = info[4][0]
        try:
            ip_int = int(ip.split(".")[0])
        except ValueError:
            return True
        # check IPv4-mapped IPv6 (::ffff:127.0.0.1 etc.)
        if ip.startswith("::ffff:"):
            ip = ip[7:]
        # parse dotted quad
        try:
            parts = [int(x) for x in ip.split(".")]
            if len(parts) != 4:
                return True
            a, b, c, d = parts
        except ValueError:
            return True
        # private ranges
        if a == 10:
            return True
        if a == 172 and 16 <= b <= 31:
            return True
        if a == 192 and b == 168:
            return True
        if a == 127:
            return True
        if a == 0:
            return True
        if a == 169 and b == 254:
            return True
        if a == 100 and 64 <= b <= 127:
            return True
        if a == 198 and (b == 18 or b == 19):
            return True
        if a == 198 and b == 51 and c == 100:
            return True
        if a == 203 and b == 0 and c == 113:
            return True
        if a == 255:
            return True
        # IPv6 loopback/private
        if ip == "::1" or ip == "::":
            return True
    return False


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block redirects to private IPs or non-http(s)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Validate new URL
        try:
            parsed = urllib.parse.urlparse(newurl) if hasattr(urllib, "parse") else None
        except AttributeError:
            import urllib.parse as up
            parsed = up.urlparse(newurl)
        if parsed.scheme not in ("https", "http"):
            raise RuntimeError("redirect to non-http(s)")
        host = parsed.hostname
        if host is None:
            raise RuntimeError("redirect without host")
        if _is_private_ip(host):
            raise RuntimeError("redirect to private IP")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_urlopen(url, data=None, headers=None, timeout=300):
    """urlopen with redirect validation and no userinfo."""
    # Validate URL scheme and host
    try:
        import urllib.parse as up
        parsed = up.urlparse(url)
    except Exception as e:
        raise RuntimeError("invalid URL") from e
    if parsed.scheme not in ("https", "http"):
        raise RuntimeError("URL scheme not allowed")
    if parsed.username or parsed.password:
        raise RuntimeError("userinfo in URL")
    host = parsed.hostname
    if not host:
        raise RuntimeError("URL missing host")
    if _is_private_ip(host):
        raise RuntimeError("URL resolves to private IP")
    # Build opener with safe redirect handler
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with opener.open(req, timeout=timeout) as resp:
        # Check content-type to avoid HTML error pages
        ctype = resp.headers.get("Content-Type", "")
        if "json" not in ctype.lower():
            # Try to read anyway but check for HTML markers
            body = resp.read(1024 * 1024)  # cap 1MB
            text = body.decode("utf-8", errors="replace")
            if "<html" in text.lower() or "<!doctype" in text.lower():
                raise RuntimeError("response is HTML error page")
            try:
                return json.loads(text)
            except Exception:
                raise RuntimeError("response is not JSON")
        return json.loads(resp.read(1024 * 1024))  # cap


def _safe_request(url, data, headers, opener):
    """If opener is callable, use it; else use safe urlopen.
    Fail closed if opener is non-callable."""
    if opener is not None and not callable(opener):
        raise RuntimeError("opener must be callable")
    if opener is not None:
        res = opener(url, data, headers)
        if not isinstance(res, dict):
            raise RuntimeError("opener returned non-dict")
        return res
    # default network
    resp = _safe_urlopen(url, data=data, headers=headers)
    if not isinstance(resp, dict):
        raise RuntimeError("response is not dict")
    return resp


def _send_copy(path):
    """50MB+ video ki 720p halki copy (Telegram ke liye). Master
    chhuta nahi. (tmp_path) ya None."""
    path = _safe_path(path)
    fd, tmp = tempfile.mkstemp(suffix=".mp4", prefix="tg-copy-")
    os.close(fd)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", path,
             "-vf", "scale=-2:min(1280\\,ih)", "-c:v", "libx264",
             "-crf", "28", "-preset", "veryfast", "-c:a", "aac",
             "-b:a", "96k", "-movflags", "+faststart", tmp],
            check=True, capture_output=True, timeout=1800)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
        return None
    try:
        sz = os.path.getsize(tmp)
    except OSError:
        sz = 0
    if sz == 0 or sz > BOT_LIMIT:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
        return None
    return tmp


def telegram_archive(path, caption="", env=None, opener=None):
    """Final MP4/MP3 private channel mein document mode (compression nahi;
    50MB+ par halki send-copy, caption mein saaf). Token/chat env se —
    TG_* ya TELEGRAM_* dono naam. opener(url, body, headers)->dict test
    ke liye. Fail par RuntimeError, token kabhi error mein nahi."""
    token, chat, _src = _creds(env)
    if not token or not chat:
        raise RuntimeError(
            "Telegram archive creds nahi — TELEGRAM_BOT_TOKEN + "
            "TG_ARCHIVE_CHAT_ID (ya TELEGRAM_CHAT_ID) GitHub Secret jaancho")

    # Hardening: validate token and chat_id format before any request
    if not _TOKEN_RE.match(token):
        raise RuntimeError("invalid Telegram bot token format")
    if not _CHAT_ID_RE.match(chat):
        raise RuntimeError("invalid Telegram chat_id format")

    # Path check (includes symlink/hardlink/empty checks)
    path = _safe_path(path)

    # Hardening: reject secret filenames
    if _is_secret_filename(path):
        raise RuntimeError("secret file cannot be uploaded to Telegram")

    # Validate size and possibly make copy
    size = os.path.getsize(path)
    if size > BOT_LIMIT:
        send_path = _send_copy(path)
        if not send_path:
            raise RuntimeError(
                f"{size // 1048576}MB > 50MB bot limit aur "
                "halki send-copy bhi nahi bani — master Drive/MEGA par "
                "haath se daalo")
        is_copy = True
        caption = _scrub_caption(caption + " [halki send-copy; master Drive/MEGA par]")
        caption = _sanitize_field(caption)
    else:
        send_path = path
        is_copy = False
        caption = _scrub_caption(caption)
        caption = _sanitize_field(caption)
    try:
        boundary = uuid.uuid4().hex
        with open(send_path, "rb") as f:
            data = f.read()  # size <= 50MB due to above logic
        body = b""
        # Sanitize chat_id and caption
        safe_chat = _sanitize_field(chat, max_len=64)
        safe_caption = _sanitize_field(caption, max_len=1024, allow_crlf=False)
        # Build multipart manually with CRLF injection protection
        def part(name, value):
            return (f"--{boundary}\r\nContent-Disposition: form-data; "
                    f"name=\"{name}\"\r\n\r\n{value}\r\n").encode("utf-8")
        body += part("chat_id", safe_chat)
        if safe_caption:
            body += part("caption", safe_caption)
        fname = _sanitize_filename(os.path.basename(path))
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"document\"; filename=\"{fname}\"\r\n"
                 "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8")
        body += data
        body += f"\r\n--{boundary}--\r\n".encode("utf-8")
        url = f"https://api.telegram.org/bot{token}/sendDocument"
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        result = _safe_request(url, body, headers, opener)
        # Hardening: ok must be exactly True (not truthy string)
        if result.get("ok") is not True:
            msg = result.get("description", "unknown error")
            raise RuntimeError(f"Telegram API error: {msg}")
        # Hardening: require actual proof — result dict + int message_id
        res_inner = result.get("result")
        if not isinstance(res_inner, dict) or not isinstance(res_inner.get("message_id"), int):
            raise RuntimeError("Telegram response missing valid result.message_id")
    except Exception as e:
        raise RuntimeError(
            "telegram archive fail: "
            + _redact(str(e), [token, chat])[:240]) from None
    finally:
        if is_copy:
            try:
                os.unlink(send_path)
            except OSError:
                pass  # C49:CLEANUP
    if isinstance(result, dict):
        result = dict(result)
        result["send_copy"] = is_copy
    return result


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _now_iso(now=None):
    if now is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(now, datetime):
        dt = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    elif isinstance(now, str):
        try:
            dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
        except ValueError as e:
            raise RuntimeError("invalid now ISO string") from e
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    else:
        raise RuntimeError("now must be datetime or ISO string")
    dt = dt.astimezone(timezone.utc)
    # Hardening: bound to sane range
    if dt.year < 1970 or dt.year > 2100:
        raise RuntimeError("now out of supported range (1970–2100)")
    return dt


def _retention_until(dt):
    try:
        return dt.replace(year=dt.year + 2)
    except ValueError:  # 29 Feb -> 28 Feb do saal baad
        return dt.replace(year=dt.year + 2, day=28)


def _load_manifest(manifest_path):
    """Missing = []; corrupt/non-list = fail closed + quarantine, history
    kabhi overwrite nahi. Hardlink manifest refuse."""
    _check_no_hardlink(manifest_path)
    if not os.path.exists(manifest_path):
        return []
    try:
        with open(manifest_path, encoding="utf-8") as f:
            old = json.load(f)
    except Exception as e:
        _quarantine(manifest_path)
        raise RuntimeError("archive manifest corrupt — history bachane ke "
                           "liye ruk gaya, quarantine copy bani") from e
    if not isinstance(old, list):
        _quarantine(manifest_path)
        raise RuntimeError("archive manifest list nahi hai — ruk gaya")
    return old


def _quarantine(manifest_path):
    try:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        dst = f"{manifest_path}.corrupt-{stamp}"
        with open(manifest_path, "rb") as src, open(dst, "xb") as out:
            out.write(src.read())
    except OSError:
        pass  # C49:BEST-EFFORT-WRITE


def _write_manifest(manifest_path, entries):
    _check_no_hardlink(manifest_path)
    d = os.path.dirname(os.path.abspath(manifest_path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".archive-manifest-", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, manifest_path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass  # C49:CLEANUP
        raise


# Idempotent states: sirf asal Telegram saboot wali entry wahi sha par
# "already archived" bolti hai. route-only/text-supabase/manual-drive-
# pending/telegram-failed upgrade/retry ke liye khule rehte hain —
# ARCHIVE_ENABLED baad mein khule toh purani route-only entry asal
# upload tak jani chahiye (draft ka chauda tuple ye tod deta tha;
# apply-lane jaanch, 15 Dec).
_SUCCESS_MASTER = ("telegram-master", "telegram-send-copy-master-pending")


def retention_plan(manifest_path, now=None):
    """2-saal cleanup CANDIDATES sirf list karta hai — delete kabhi nahi,
    owner approval lazmi. Retention data na ho toh unknown (auto-delete
    kabhi nahi)."""
    if not isinstance(manifest_path, str) or os.path.islink(manifest_path):
        raise RuntimeError("manifest_path string aur non-symlink chahiye")
    entries = _load_manifest(manifest_path)
    cutoff = _now_iso(now)
    due, unknown, active = [], [], 0
    for e in entries:
        until = e.get("retention_until") if isinstance(e, dict) else None
        try:
            until_dt = _now_iso(until) if isinstance(until, str) else None
        except Exception:
            until_dt = None
        if until_dt is None:
            unknown.append(e)
        elif until_dt <= cutoff:
            due.append(e)
        else:
            active += 1
    return {"cleanup_candidates": due, "unknown_retention": unknown,
            "active_count": active, "total": len(entries),
            "deletes_anything": False,
            "note": "owner approval bina kuch delete nahi hoga"}


def archive_file(path, caption="", manifest_path=None, env=None,
                 opener=None, channel=None, job_id=None, now=None):
    """Hybrid storage asal kadam + bharosemand ledger: sha256 identity,
    archived_at/retention_until (2 saal), idempotent (wahi sha dobara
    upload nahi), corrupt manifest fail-closed, atomic manifest write.
    ARCHIVE_ENABLED sirf exact 'true' string se khulta hai."""
    if env is None:
        env = os.environ
    if not isinstance(env, collections.abc.Mapping):
        env = {}
    path = _safe_path(path)
    size = os.path.getsize(path)
    kind, route = route_for(path, size)
    if kind == "blocked":
        raise RuntimeError(f"secret file cannot be archived: {os.path.basename(path)}")
    # Evil env mapping se kabhi crash nahi — fail-closed disabled.
    enabled = _env_flag(env, "ARCHIVE_ENABLED")
    dry_run = _env_flag(env, "ARCHIVE_DRY_RUN")
    # channel/job_id + now jaanch idempotent shortcut se PEHLE —
    # secret field purani entry ke peeche chhup kar pass na ho.
    safe_channel = _scrub_manifest_field(channel, "channel")
    safe_job_id = _scrub_manifest_field(job_id, "job_id")
    dt = _now_iso(now)
    sha = _sha256_file(path)
    entries = []
    if manifest_path:
        if not isinstance(manifest_path, str):
            raise RuntimeError("manifest_path must be a string")
        if os.path.islink(manifest_path):
            raise RuntimeError("manifest_path cannot be a symlink")
        mp_abs = os.path.abspath(manifest_path)
        if (os.sep != "\\" and "\\" in mp_abs) or ".." in mp_abs.split(os.sep):
            raise RuntimeError("manifest path traversal")
        entries = _load_manifest(mp_abs)
        for old in entries:
            if (isinstance(old, dict) and old.get("sha256") == sha
                    and old.get("master_status") in _SUCCESS_MASTER):
                out = dict(old)
                out["status"] = "already archived (wahi sha, dobara upload nahi)"
                out["ok"] = True
                out["non_blocking"] = True
                if dry_run:
                    out["dry_run"] = True
                return out
    entry = {"file": os.path.basename(path), "bytes": size, "kind": kind,
             "route": route, "sha256": sha,
             "archived_at": dt.isoformat(),
             "retention_until": _retention_until(dt).isoformat(),
             "channel": safe_channel,
             "job_id": safe_job_id,
             "master_status": "route-only",
             "status": "route-only (ARCHIVE_ENABLED band)",
             "ok": False, "non_blocking": True}
    if dry_run:
        # Jaanch hi hai: network zero, manifest write zero. Enabled
        # maan kar would-status sachha batao, upload ka daava kabhi
        # nahi. Secret/corrupt-manifest upar pehle hi fail-closed.
        ext = os.path.splitext(path)[1].lower()
        problems = []
        if kind == "video_final" or (kind == "assets" and ext in (".mp4", ".mov")):
            token, chat, _src = _creds(env)
            if not token or not _TOKEN_RE.match(token):
                problems.append("Telegram bot token missing/galat format")
            if not chat or not _CHAT_ID_RE.match(chat):
                problems.append("archive chat_id missing/galat format")
            would = ("telegram-send-copy-master-pending" if size > BOT_LIMIT
                     else "telegram-master")
        elif kind == "text":
            would = "text-supabase"
        else:
            would = "manual-drive-pending"
            problems.append("Drive/MEGA par haath se daalna padega (bot API nahi)")
        entry["master_status"] = "dry-run"
        entry["dry_run"] = True
        entry["would_master_status"] = would
        entry["dry_run_problems"] = problems
        entry["ok"] = not problems
        entry["status"] = (
            "dry-run jaanch (upload NAHI hua, manifest NAHI likha; "
            + ("ARCHIVE_ENABLED band hai" if not enabled
               else "ARCHIVE_ENABLED true par bhi dry-run jeeta")
            + f") — enable par: {would}"
            + (f"; rukawat: {'; '.join(problems)}" if problems else ""))
        return entry
    if enabled:
        ext = os.path.splitext(path)[1].lower()
        if kind == "video_final" or (kind == "assets" and ext in (".mp4", ".mov")):
            try:
                res = telegram_archive(path, caption, env=env, opener=opener)
                if res.get("send_copy"):
                    entry["master_status"] = "telegram-send-copy-master-pending"
                    entry["status"] = "telegram send-copy ho gayi (master Drive/MEGA par)"
                else:
                    entry["master_status"] = "telegram-master"
                    entry["status"] = "telegram-archive ho gaya"
                entry["ok"] = True
                entry["telegram_message_id"] = (res.get("result") or {}).get("message_id")
            except Exception as e:
                # Sachha fail status, READY nahi rukta; ledger mein
                # telegram-failed rahega taaki retry khula rahe.
                entry["master_status"] = "telegram-failed"
                entry["status"] = f"telegram fail: {e}"[:300]
                entry["ok"] = False
        elif kind == "text":
            entry["master_status"] = "text-supabase"
            entry["status"] = "Supabase sync app se hota hai (text/logs)"
            entry["ok"] = True
        else:
            entry["master_status"] = "manual-drive-pending"
            entry["status"] = "Drive/MEGA par haath se daalo (bot API nahi) — master yahi hai"
            entry["ok"] = False
    if manifest_path:
        # route-only purani entry wahi sha par upgrade hoti hai, duplicate nahi
        entries = [e for e in entries
                   if not (isinstance(e, dict) and e.get("sha256") == sha
                           and e.get("master_status") in ("route-only", "telegram-failed", "manual-drive-pending", "text-supabase"))]
        entries.append(entry)
        try:
            _write_manifest(mp_abs, entries)
        except Exception as e:
            # Upload ho chuka ho toh crash bolna jhooth hoga, aur
            # success bolna bhi — ledger fail sachha dikhao. Agli
            # baar wahi sha dobara ja sakta hai, isliye ok=False.
            entry["manifest_error"] = str(e)[:200]
            entry["status"] = (entry["status"]
                               + f" | manifest write fail: {e}")[:300]
            entry["ok"] = False
    return entry

def manifest_verify(manifest_path, base_dir=None, now=None):
    """Restore jaanch (archive_manifest): sha milan / telegram / manual
    baaki / legacy unverifiable + summary. Network zero, delete kabhi
    nahi. Corrupt manifest _load_manifest se fail-closed."""
    if not isinstance(manifest_path, str) or os.path.islink(manifest_path):
        raise RuntimeError("manifest_path string aur non-symlink chahiye")
    entries = _load_manifest(manifest_path)
    try:
        import archive_manifest as _am
    except ImportError:  # package import
        from pipeline import archive_manifest as _am
    return {"entries": _am.verify_manifest(entries, base_dir=base_dir),
            "summary": _am.summary(entries, now=now),
            "retention": retention_plan(manifest_path, now=now)}


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p, "->", route_for(p)[1])
    print(json.dumps(archive_status(), ensure_ascii=False, indent=2))

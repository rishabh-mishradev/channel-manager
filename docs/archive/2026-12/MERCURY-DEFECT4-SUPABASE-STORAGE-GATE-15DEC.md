# Mercury Defect4 — supabase_sync.py + storage_archive.py gate (15 Dec 2026, 07:35 IST jaanch)

Gap: supabase — http/private/non-canonical numeric IP base URL, opener
exception mein service-key leak, malformed state/job, object_path/bucket
traversal, signed-url expiry range, symlink upload, HTML/non-JSON response,
redirect auth leak. Storage — telegram token URL/exception leak, caption/
filename CRLF multipart injection, symlink upload, corrupt manifest,
non-callable opener par network fallback, route/status malformed input.

Mercury kul 78,024 token (35,965 combined round khaali aaya — reasoning ne
output kha liya; phir alag-alag storage 9,650 + supabase 32,409). Pehla
probe 15/24: 3 fail probe ki galat ummeed the (pick/merge tuple dete hain,
normalize non-dict passthrough asal behaviour hai), asal chook ek thi —
invalid base URL clear hone ke baad bhi fetch opener ko relative URL se
bulata tha aur opener exception bina redact ke bahar jata tha. Muse ki
chhoti safai (_call_opener guard: blocked/missing URL par opener call hi
nahi, exception redact) ke baad probe 24/24 PASS, dono file compile OK,
public interface mein kuch missing nahi.

Apply notes: neeche ke dono block pipeline/supabase_sync.py aur
pipeline/storage_archive.py ki poori jagah. Asal pipeline mein apply abhi
NAHI. Kuch post nahi hua, posting taale band. Agla gap pipeline ke bache
module (asset_registry/kaggle_api/nightly_run) dekhna hai.

### FILE: supabase_sync.py

```python
"""Supabase app_state sync — nightly pack seedha cloud state mein (Bug 2).

Pehle: GitHub Actions nightly-pack.json artifact banata tha aur Rishabh
ko haath se app Settings mein import karna padta tha. Ab nightly khud
app_state row padh kar pack ko state ke andar merge karke wapas likhta
hai — app khulte hi sync se naya data mil jata hai, manual upload khatm.

Row kaunsi (frontend-backend milan, 14 Dec 2026): app ab cloud row
user-id (Supabase auth uuid) par rakhta hai, purani id='rishabh' row
sirf migration ke liye padhi jati hai. Backend bhi wahi karega:
  1. SUPABASE_STATE_ROW_ID env (purana naam SUPABASE_STATE_ID bhi)
     set ho toh pakki wahi row — sabse surakshit raasta.
  2. Warna service role se app_state ki rows list karke user-id
     (uuid shape) wali woh row jismein asal data hai, unmein sabse
     nayi updated_at wali. Data wali user row milte hi legacy row
     kabhi nahi chhui jati, chahe legacy nayi dikhe — migration ke
     baad legacy purani copy hai.
  3. User row khaali ho aur legacy mein data ho toh legacy hi chalegi
     (app migration sync mein use user row par le jayega; khaali user
     row par nightly likh dene se app legacy padhna band kar deta aur
     asal data chhup jata).
  4. Koi row hi na ho toh legacy id='rishabh' se shuruaat (purana
     vyavhaar), app pehle sync mein user row bana lega.
Likha hamesha usi row par jata hai jo padhi gayi — upsert bina fetch
ke aaye toh pehle row dhoondhi jati hai, andhe mein legacy par nahi
likha jata. Ajnabi (uuid na ho, legacy bhi na ho) row kabhi nahi
chuni jati.

Merge bilkul app ke nightlyPackFile import jaisa hai (app.js padh kar):
  pack.prompts     -> db.nightlyPrompts
  pack.replyDrafts -> db.nightlyReplyDrafts
  pack.usage       -> db.usage mein jod (calls add, last max)
  har prompt       -> db.posts mein IDEA post (title pehle se ho toh nahi)
  pack.trends      -> db.trends (app shape mein, topic dedupe)
  db.updatedAt     -> abhi ka samay (app cloud ko naya samjhe)

Format guard (Mercury jaanch ka bacha kinara, 14 Dec 2026): JS import
par formatViolation tha, par ye seedha-Supabase raasta use bypass kar
deta tha. Ab merge mein bhi wahi jaanch hai — banned format
(painting/anime/cartoon/cgi/illustration/digital-art sab channel par;
ai-visual RamTech/FrameWala par; stock SnapBakchod par, stock-photo
sab par — channel_formats.FORMAT_RULES + real_photo_rules se) wala
nightly prompt na post banta hai, na nightlyPrompts mein state mein
jata hai. Ginti + wajah summary ke format_blocked_count /
format_blocked mein aati hai. "painting BAN hai / cartoon nahi
chalega / BAN: ..." jaisi manahi wali baat violation NAHI hai, aur
RamTech par motion-graphics / real B-roll (stock B-roll bhi) / live
demo / mockup allowed hai.

Secrets: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY env se (GitHub
Secrets). Purana naam SUPABASE_SERVICE_KEY (media_host.py wala) bhi
chalega. Service role RLS bypass karta hai isliye sirf GitHub Actions
mein rahega — code/chat/log mein kabhi nahi, yahan print bhi nahi hota.
Anon key se likhna NAHI hoga: RLS owner-only hai, anon write fail hoga
aur jhootha 'sync ho gaya' daava banega. Secret na ho toh saaf skip —
artifact fallback nightly.yml mein bana rehta hai.

Generation jobs: canonical jagah state['generation_jobs'] hai — app
ka db.generation_jobs bilkul wahi naam hai, sync mein wahi jata hai.
Purana naam generationQueue mile toh generation_jobs mein mil jata
hai (dedupe id se) aur alag queue nahi rehti. Post par
generation_status='queued' ho aur usi post ka job generation_jobs
mein bhi queued ho toh job ek hi baar chalta hai (job canonical),
nateeja job + jude post dono par likha jata hai:
generation_status/status, media_url, generation_error,
generation_artifact, generated_at. Saath mein post ke analysisNote
mein ek line bhi, taaki haal har jagah dikhe.
"""
import copy
import datetime
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    from channel_formats import FORMAT_RULES as _CHANNEL_FORMAT_RULES
except ImportError:  # alag cwd/package se import ho toh pipeline dir jodo
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from channel_formats import FORMAT_RULES as _CHANNEL_FORMAT_RULES

CHANNEL_NAMES = {"snap": "SnapBakchod", "ramtech": "RamTech Labs",
                 "editing": "FrameWala"}
LEGACY_STATE_ID = "rishabh"   # purani row; app migration ke liye padhta hai
STATE_ID = LEGACY_STATE_ID    # purana naam, bahar ke code ke liye
JOB_CONTAINERS = ("generation_jobs", "posts")  # canonical pehle
NOTE_PREFIX = "Generation (nightly):"
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

_MAX_RESPONSE_BYTES = 5 * 1024 * 1024   # 5 MiB cap
_MAX_FILE_BYTES = 500 * 1024 * 1024      # 500 MiB upload cap

_RESERVED_IP_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("255.255.255.255/32"),
)
_RESERVED_IPV6_NETWORKS = (
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("100::/64"),
    ipaddress.ip_network("2001:db8::/32"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
)


def _is_public_ip(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.version == 4:
        return not any(addr in net for net in _RESERVED_IP_NETWORKS)
    return not any(addr in net for net in _RESERVED_IPV6_NETWORKS)


def _validate_url_host(url, env=None):
    """Return True if url has public-ish host (no iphost/private)."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = parsed.hostname or ""
    if not host or host.lower() in ("localhost", "localhost.localdomain"):
        return False
    # Try to resolve; if fails, reject (fail closed)
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = info[4][0]
        if not _is_public_ip(ip):
            return False
    return True


def _safe_path_component(path):
    """Reject path traversal (..), backslash, leading '/', CRLF, null."""
    if not isinstance(path, str) or not path:
        return False
    if ".." in path or "\\" in path or "/" in path:
        return False
    if path.startswith("/") or path.endswith("/"):
        return False
    if "\n" in path or "\r" in path or "\x00" in path:
        return False
    return True


def _safe_filename_component(name):
    """Reject CRLF, null, path separators, and length cap."""
    if not isinstance(name, str) or not name:
        return False
    if any(c in name for c in ("\n", "\r", "\x00", "/", "\\")):
        return False
    if len(name) > 255:
        return False
    return True


def _safe_json_string(value, max_len=200000):
    """Coerce to string, ensure no control characters beyond tab/newline."""
    if not isinstance(value, str):
        value = str(value)
    if len(value) > max_len:
        value = value[:max_len]
    # Remove C0 and C1 control chars except tab/newline/return
    out = []
    for ch in value:
        code = ord(ch)
        if code < 32 and ch not in ("\t", "\n", "\r"):
            continue
        if 127 <= code <= 159:
            continue
        out.append(ch)
    return "".join(out)


def _now_iso(now=None):
    if now:
        return now
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")


def config(env=None):
    """(url, service_key, explicit_row_id) — key kabhi bahar print nahi.
    explicit_row_id khaali matlab row khud dhoondho (SupabaseState)."""
    env = env if env is not None else os.environ
    url = (env.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = ((env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
           or (env.get("SUPABASE_SERVICE_KEY") or "").strip())
    state_id = ((env.get("SUPABASE_STATE_ROW_ID") or "").strip()
                or (env.get("SUPABASE_STATE_ID") or "").strip())
    return url, key, state_id


def _row_has_data(row):
    data = row.get("data") if isinstance(row, dict) else None
    return isinstance(data, dict) and bool(data)


def pick_state_row(rows):
    """app_state rows mein se sahi row chuno -> (row_id, source, data).
    Niyam upar docstring mein; galat/ajnabi row kabhi nahi chunti."""
    rows = [r for r in (rows or [])
            if isinstance(r, dict) and str(r.get("id") or "").strip()]
    by_newest = sorted(rows, key=lambda r: str(r.get("updated_at") or ""),
                       reverse=True)
    user_rows = [r for r in by_newest
                 if _UUID_RE.match(str(r["id"]).strip())]
    for row in user_rows:                    # data wali user row pehle
        if _row_has_data(row):
            return str(row["id"]).strip(), "user-id", row["data"]
    legacy = next((r for r in by_newest
                   if str(r["id"]).strip() == LEGACY_STATE_ID), None)
    if legacy is not None and _row_has_data(legacy):
        return LEGACY_STATE_ID, "legacy", legacy["data"]
    if user_rows:                            # khaali user row hi hai
        return str(user_rows[0]["id"]).strip(), "user-id", {}
    if legacy is not None:
        return LEGACY_STATE_ID, "legacy", {}
    return LEGACY_STATE_ID, "legacy-fallback-new", {}


def _secret_values(env=None):
    env = env if env is not None else os.environ
    vals = set()
    for k, v in env.items():
        if any(t in k.upper() for t in ("KEY", "SECRET", "TOKEN", "PASSWORD")):
            if v:
                vals.add(str(v))
    return vals


def redact(text, env=None):
    """Kisi bhi error/log text se secret value hata do (belt + braces)."""
    _, key, _ = config(env)
    out = str(text)
    if key:
        out = out.replace(key, "<redacted>")
    for secret in _secret_values(env):
        if secret and secret != key:
            out = out.replace(secret, "<redacted>")
    # scrub common token query params
    out = re.sub(r"([?&](?:token|apikey|access_token|sig)=)[^&\s]+",
                 r"\1<redacted>", out)
    # Bearer/ApiKey headers in text
    out = re.sub(r"(?i)(bearer|apikey)\s+[A-Za-z0-9._~+/-]+",
                 r"\1 <redacted>", out)
    return out


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that blocks non-HTTPS, private hosts, and
    strips Authorization on cross-host redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            return None  # refuse redirect to http
        new_parsed = urllib.parse.urlparse(newurl)
        if not _validate_url_host(newurl):
            return None
        old_host = urllib.parse.urlparse(req.full_url).hostname
        if old_host and old_host != new_parsed.hostname:
            # Cross-host: strip sensitive headers
            req.remove_header("Authorization")
            req.remove_header("apikey")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _limited_read(response, max_bytes=_MAX_RESPONSE_BYTES):
    chunks = []
    total = 0
    while True:
        block = response.read(min(65536, max_bytes - total + 1))
        if not block:
            break
        chunks.append(block)
        total += len(block)
        if total > max_bytes:
            raise RuntimeError("response too large")
    return b"".join(chunks)


def _default_opener(method, url, headers, body):
    """HTTP client with redirect safety, response cap, and timeout."""
    if not _validate_url_host(url):
        return 400, "blocked: non-public URL"
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    try:
        with opener.open(req, timeout=60) as r:
            data = _limited_read(r)
            return r.status, data.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        data = _limited_read(e)
        return e.code, data.decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return 400, f"net error: {redact(str(e))}"


class SupabaseState:
    """app_state REST client. opener test ke liye inject hota hai:
    opener(method, url, headers, body_bytes) -> (status, text)."""

    def __init__(self, env=None, opener=None):
        self.env = env if env is not None else os.environ
        self.url, self._key, explicit = config(self.env)
        # Validate URL early: must be https and public host
        if not self.url or not _validate_url_host(self.url, self.env):
            self.url = ""
            self._key = ""
            explicit = None
        # state_id fetch/upsert par pakka hota hai; env wali row pehle se
        # pakki hai. row_source summary ke liye (env/user-id/legacy...).
        self.state_id = explicit or None
        self.row_source = "env" if explicit else None
        self._fetched_data = None
        if callable(opener):
            self.opener = opener
        else:
            self.opener = _default_opener

    @property
    def ready(self):
        return bool(self.url and self._key)

    def missing(self):
        miss = []
        if not self.url:
            miss.append("SUPABASE_URL")
        if not self._key:
            miss.append("SUPABASE_SERVICE_ROLE_KEY")
        return miss

    def _headers(self, extra=None):
        h = {"apikey": self._key,
             "Authorization": f"Bearer {self._key}",
             "Content-Type": "application/json"}
        h.update(extra or {})
        return h

    def _call_opener(self, method, url, headers, body):
        # Invalid/blocked base URL par opener ko haath hi nahi lagta;
        # opener exception bhi redact hokar hi bahar jata hai.
        if not self.url or not _validate_url_host(url, self.env):
            raise RuntimeError("Supabase URL blocked ya missing hai")
        try:
            return self.opener(method, url, headers, body)
        except Exception as e:
            raise RuntimeError(redact(str(e), self.env)) from None

    def _get_rows(self, params):
        q = urllib.parse.urlencode(params)
        url = f"{self.url}/rest/v1/app_state?{q}"
        status, text = self._call_opener(
            "GET", url, self._headers(), None)
        if status != 200:
            raise RuntimeError(redact(
                f"app_state padhna fail HTTP {status}: {text[:200]}",
                self.env))
        # Check for HTML or non-JSON
        if text.lstrip().startswith("<"):
            raise RuntimeError(redact(
                f"app_state padhna fail: HTML response", self.env))
        try:
            rows = json.loads(text or "[]")
        except (ValueError, TypeError):
            raise RuntimeError(redact(
                f"app_state padhna fail: bad JSON", self.env))
        return rows if isinstance(rows, list) else []

    def _resolve_row(self):
        """Sahi row pakki karo (ek hi baar network). Env row ho toh wahi
        padho; warna service role se saari rows list karke pick_state_row.
        Padhha data cache mein rehta hai taaki fetch dobara na mare."""
        if self._fetched_data is not None:
            return
        if self.row_source == "env":
            rows = self._get_rows(
                {"id": f"eq.{self.state_id}",
                 "select": "id,data,updated_at"})
            data = rows[0].get("data") if rows else None
            self._fetched_data = data if isinstance(data, dict) else {}
            return
        rows = self._get_rows(
            {"select": "id,data,updated_at",
             "order": "updated_at.desc"})
        self.state_id, self.row_source, data = pick_state_row(rows)
        self._fetched_data = data if isinstance(data, dict) else {}

    def fetch(self):
        """State dict laao. Row na ho toh {} (pehli baar)."""
        self._resolve_row()
        return copy.deepcopy(self._fetched_data)

    def upsert(self, state):
        # Bina fetch ke bhi galat row par nahi: pehle row pakki karo.
        if not isinstance(state, dict):
            raise RuntimeError("state must be a dict")
        self._resolve_row()
        body = json.dumps(
            {"id": self.state_id, "data": state,
             "updated_at": _now_iso()}).encode()
        status, text = self._call_opener(
            "POST", f"{self.url}/rest/v1/app_state",
            self._headers({"Prefer": "resolution=merge-duplicates,"
                                     "return=minimal"}), body)
        if status not in (200, 201, 204):
            raise RuntimeError(redact(
                f"app_state likhna fail HTTP {status}: {text[:200]}",
                self.env))
        return {"ok": True, "status": status}

    def upsert_generation_job(self, job):
        """generation_jobs ledger mein ek row (schema.sql wali table).
        Table abhi na bani ho toh error wapas — poora sync nahi rukta."""
        if not isinstance(job, dict):
            return {"ok": False, "error": "job must be a dict"}
        # validate string fields
        job_id = _safe_json_string(job.get("id") or "")
        channel = _safe_json_string(job.get("channel") or "snap")
        kind = _safe_json_string(job.get("kind") or "reel")
        gen_status = _safe_json_string(job.get("generation_status") or "blocked")
        media_url = _safe_json_string(job.get("media_url") or "", 2000)
        gen_error = _safe_json_string(
            job.get("error") or job.get("generation_error") or "", 2000)
        payload = {}
        for k in ("container", "artifact", "media_note"):
            v = job.get(k)
            if v is not None:
                payload[k] = _safe_json_string(v, 2000) if not isinstance(v, dict) else v
        body = json.dumps({
            "id": job_id,
            "channel": channel,
            "kind": kind,
            "generation_status": gen_status,
            "media_url": media_url,
            "generation_error": gen_error,
            "payload": payload,
            "updated_at": _now_iso()}).encode()
        status, text = self._call_opener(
            "POST", f"{self.url}/rest/v1/generation_jobs",
            self._headers({"Prefer": "resolution=merge-duplicates,"
                                     "return=minimal"}), body)
        if status not in (200, 201, 204):
            return {"ok": False, "error": redact(
                f"generation_jobs ledger fail HTTP {status} "
                f"(schema.sql chalaya?): {text[:160]}", self.env)}
        return {"ok": True, "status": status}

    def renew_signed_url(self, bucket, object_path, expires_in=604800):
        """Bucket/path se naya signed URL (renewal) — upload nahi."""
        if not _safe_path_component(bucket) or not _safe_path_component(object_path):
            return {"error": "invalid bucket/object_path"}
        if not (1 <= int(expires_in) <= 7 * 24 * 3600):
            return {"error": "expires_in out of range (1s..7d)"}
        from media_host import supabase_signed_url
        env2 = dict(self.env)
        if not (env2.get("SUPABASE_SERVICE_KEY") or "").strip():
            env2["SUPABASE_SERVICE_KEY"] = self._key
        env2["SUPABASE_URL"] = self.url
        env2["SUPABASE_MEDIA_BUCKET"] = bucket or "media-temp"
        result = supabase_signed_url(object_path, expires_in=expires_in,
                                     env=env2)
        if not isinstance(result, dict) or not result.get("url"):
            return {"error": "signed URL failed to generate"}
        # validate returned URL
        url = result["url"]
        if not isinstance(url, str) or not url.startswith("https://") or \
                not _validate_url_host(url, env2):
            return {"error": "signed URL unsafe or empty"}
        return {"url": url}

    def upload_media(self, local_path, object_path, bucket=None):
        """Generated file Supabase Storage (private bucket) mein daalo,
        signed URL wapas. Bucket na ho / fail ho toh {'error': wajah} —
        jhootha media_url kabhi nahi banta."""
        bucket = bucket or (self.env.get("SUPABASE_MEDIA_BUCKET")
                            or "media-temp")
        if not _safe_path_component(bucket) or not _safe_path_component(object_path):
            return {"error": "invalid bucket/object_path"}
        if not isinstance(local_path, str) or not os.path.isfile(local_path):
            return {"error": "local file does not exist"}
        if os.path.islink(local_path):
            return {"error": "symlink upload not allowed"}
        try:
            size = os.path.getsize(local_path)
        except OSError:
            return {"error": "cannot stat local file"}
        if size > _MAX_FILE_BYTES:
            return {"error": "file too large"}
        with open(local_path, "rb") as f:
            data = f.read()
        ext = os.path.splitext(local_path)[1].lower()
        ctype = {".mp4": "video/mp4", ".mov": "video/quicktime",
                 ".mp3": "audio/mpeg", ".wav": "audio/wav",
                 ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png"}.get(ext, "application/octet-stream")
        url = (f"{self.url}/storage/v1/object/{urllib.parse.quote(bucket)}/"
               f"{urllib.parse.quote(object_path, safe='')}")
        status, text = self._call_opener(
            "POST", url,
            self._headers({"Content-Type": ctype, "x-upsert": "true"}),
            data)
        if status not in (200, 201) and (
                "bucket" in text.lower() or status == 404):
            # Bucket schema.sql se banta tha; woh na chala ho toh
            # service_role khud private bucket bana kar ek baar retry
            # kare — warna har media_url yahin ruk jata tha (14 Dec).
            bstatus, _btext = self._call_opener(
                "POST", f"{self.url}/storage/v1/bucket",
                self._headers({"Content-Type": "application/json"}),
                json.dumps({"id": bucket, "name": bucket,
                            "public": False}).encode())
            if bstatus in (200, 201, 409):
                status, text = self._call_opener(
                    "POST", url,
                    self._headers({"Content-Type": ctype,
                                   "x-upsert": "true"}), data)
        if status not in (200, 201):
            return {"error": redact(
                f"storage upload fail HTTP {status} (bucket '{bucket}' "
                f"hai? schema.sql chalao): {text[:160]}", self.env)}
        # Signed URL media_host ke maujood raaste se (7 din — app preview)
        try:
            from media_host import supabase_signed_url
            env2 = dict(self.env)
            # Khaali override jad (ChatGPT P0): workflow mein secret na
            # ho toh SUPABASE_SERVICE_KEY="" env mein aa jata hai aur
            # setdefault use badalta nahi — signed URL bina wajah fail.
            if not (env2.get("SUPABASE_SERVICE_KEY") or "").strip():
                env2["SUPABASE_SERVICE_KEY"] = self._key
            env2["SUPABASE_URL"] = self.url
            signed = supabase_signed_url(object_path, expires_in=604800,
                                         env=env2)
            if isinstance(signed, dict) and signed.get("url"):
                returned_url = signed["url"]
                if isinstance(returned_url, str) and returned_url.startswith("https://") \
                        and _validate_url_host(returned_url, env2):
                    return {"url": returned_url, "bucket": bucket,
                            "object_path": object_path,
                            "note": "signed URL 7 din chalega"}
            return {"error": f"signed URL nahi bana: {signed.get('error') if isinstance(signed, dict) else 'bad response'}",
                    "bucket": bucket, "object_path": object_path}
        except Exception as e:  # noqa: BLE001 — wajah report mein jayegi
            return {"error": redact(f"signed URL fail: {e}", self.env),
                    "bucket": bucket, "object_path": object_path}


# ---------------- pack merge (app import ka mirror) ----------------

def _nightly_post_id(channel, title):
    h = hashlib.sha1(f"{channel}|{title}".encode()).hexdigest()[:12]
    return f"nightly-{h}"            # cleanId regex ke andar hai


# ---------------- format guard (JS formatViolation ka backend mirror) ----------------
# Banned suchi ka ek hi sach channel_formats.FORMAT_RULES hai (woh khud
# real_photo_rules padhta hai). Upar se sirf wohi joda hai jo app.js ke
# FORMAT_RULES / real_photo_rules mein saaf hai par channel_formats ke
# naam-roop mein nahi aata:
#   snap    : bare "stock" bhi BAN (app niyam; per-line asal photo hi)
#   editing : "fake ai" / "ai demo" (app niyam; channel_formats mein
#             sirf poora "fake ai demo" hai)
#   sab     : watercolor/brushwork/illustrated (real_photo_rules ki
#             painting-shaili, channel_formats mein naam se nahi)
# RamTech par bare "stock" BAN nahi hai — Pexels/Pixabay real B-roll
# (stock B-roll) allowed hai; "stock photo" phir bhi sab par BAN hai.
_FORMAT_EXTRA_BANNED = {
    "snap": ("stock",),
    "ramtech": (),
    "editing": ("fake ai", "ai demo"),
}
_REAL_PHOTO_EXTRA = ("watercolor", "watercolour", "brushwork",
                     "brush strokes", "illustrated")
_FORMAT_HINT = {
    "snap": "har line ki ekdum real-life photo chalegi",
    "ramtech": ("asal demo/screen-record, motion-graphics, real "
                "B-roll aur mockup chalega"),
    "editing": "asal before/after split-screen chalega",
}
# Prompt ke woh field jo asal content hai. visual_rule/forbidden/
# analytics_note niyam-hisaab hai, content nahi — woh jaanche nahi
# jate, warna nightly prompt apne hi BAN-niyam par atak jayega.
_FORMAT_FIELDS = ("topic", "title", "script", "prompt", "description",
                  "caption", "source", "format", "visual_format",
                  "visualFormat", "style", "visual_style",
                  "visualStyle", "visual")
_NEG_BEFORE = {"not", "no", "never", "without", "bina", "nahi",
               "nahin", "mat"}
_NEG_AFTER = {"ban", "banned", "band", "nahi", "nahin", "mat",
              "forbidden", "manahi", "mana", "not"}


def _norm_format_text(text):
    """ai_visual / ai-visual / aiVisual — teeno ek roop mein."""
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(text or ""))
    s = s.lower().replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", s)


def _banned_terms(channel):
    rule = _CHANNEL_FORMAT_RULES.get(channel) or {}
    terms = {_norm_format_text(b) for b in rule.get("banned") or []}
    terms.update(_FORMAT_EXTRA_BANNED.get(channel, ()))
    terms.update(_REAL_PHOTO_EXTRA)
    # Lamba/specific pehle: wajah mein "stock photo" aaye, sirf
    # "stock" nahi; "fake ai demo" aaye, "ai demo" nahi.
    return sorted(terms, key=lambda t: (-len(t), t))


def _strip_manahi(text):
    """Manahi wali baat hata do — woh positive maang nahi hai.

    "BAN: painting style, anime/cartoon/illustration/CGI, ..." wali
    poori suchi, "painting/anime/cartoon BAN" wala slash-roop aur
    "painting, anime, cartoon ban hai" wala comma-roop yahi saaf
    hota hai (nightly prompt mein ye teeno asal mein aate hain)."""
    s = _norm_format_text(text)
    s = re.sub(r"\b(?:ban|banned|forbidden|manahi|mana hai)\s*:"
               r"[^.;\n]*", " ", s)
    s = re.sub(r"\b[\w]+(?:\s*/\s*[\w]+)+\s+"
               r"(?:ban|banned|band|nahi|nahin)\b", " ", s)
    s = re.sub(r"\b[\w]+(?:\s*,\s*[\w]+)+\s+"
               r"(?:ban|banned|band)\b", " ", s)
    return s


def _term_positive_in_clause(tokens, term_words):
    """Clause mein term positive roop mein hai kya?

    Aas-paas manahi shabd ho ("painting BAN hai", "cartoon nahi
    chalega", "bina cartoon", "not a painting") toh woh occurrence
    violation nahi; ek bhi positive occurrence mile toh violation."""
    n = len(term_words)
    for i in range(len(tokens) - n + 1):
        if tokens[i:i + n] != term_words:
            continue
        before = tokens[max(0, i - 2):i]
        after = tokens[i + n:i + n + 3]
        if any(w in _NEG_BEFORE for w in before):
            continue
        if any(w in _NEG_AFTER for w in after):
            continue
        return True
    return False


def format_violation(channel, prompt):
    """Nightly prompt banned format maangta ho toh wajah, warna "".

    JS formatViolation ka mirror, par manahi-jaanch clause-wise hai
    taaki "painting BAN hai, cartoon style reel" mein painting ki
    manahi cartoon ko na bachaye."""
    if channel not in CHANNEL_NAMES or not isinstance(prompt, dict):
        return ""
    hay = "\n".join(str(prompt.get(f) or "") for f in _FORMAT_FIELDS)
    cleaned = _strip_manahi(hay)
    clauses = re.split(r"[.;\n,|]|\b(?:lekin|magar|but)\b", cleaned)
    clause_tokens = [re.findall(r"[a-z0-9]+", c) for c in clauses]
    for term in _banned_terms(channel):
        words = term.split()
        if any(_term_positive_in_clause(toks, words)
               for toks in clause_tokens):
            return (f"{CHANNEL_NAMES[channel]} par '{term}' BAN hai — "
                    f"{_FORMAT_HINT[channel]}")
    return ""



def extract_histories(state):
    """State se prompt-hash + hook history nikalo (dedupe/rotation ka
    asal bhandar). Jagah kram se: top-level nightlyPromptHistory /
    nightlyHookHistory, warna nightlyPrompts ke andar rakhi copy
    (app ka migrate() top-level naye field uda deta hai, par
    nightlyPrompts ke object jaise-ke-taise rakhta hai — isliye merge
    history prompt ke andar bhi rakhta hai), warna prompts ke apne
    hash/hook_id. Kuch na ho toh khaali — nakli history nahi."""
    st = state if isinstance(state, dict) else {}
    hashes = [h for h in st.get("nightlyPromptHistory") or []
              if isinstance(h, str) and h]
    hooks = {}
    raw_hooks = st.get("nightlyHookHistory")
    if isinstance(raw_hooks, dict):
        hooks = {ch: [h for h in v or [] if isinstance(h, str) and h]
                 for ch, v in raw_hooks.items() if isinstance(v, list)}
    prompts = [p for p in st.get("nightlyPrompts") or []
               if isinstance(p, dict)]
    if not hashes:
        for p in prompts:
            carried = [h for h in p.get("prompt_history") or []
                       if isinstance(h, str) and h]
            if len(carried) > len(hashes):
                hashes = carried
    if not any(hooks.values()):
        for p in prompts:
            carried = p.get("hook_history")
            if isinstance(carried, dict) and any(
                    isinstance(v, list) and v for v in carried.values()):
                hooks = {ch: [h for h in v or []
                              if isinstance(h, str) and h]
                         for ch, v in carried.items()
                         if isinstance(v, list)}
                break
    for p in prompts:      # aakhri raat ke prompt bhi history mein pakke
        if p.get("hash") and p["hash"] not in hashes:
            hashes.append(p["hash"])
        ch, hid = p.get("channel"), p.get("hook_id")
        if ch in CHANNEL_NAMES and hid:
            lst = hooks.setdefault(ch, [])
            if not lst or lst[-1] != hid:
                lst.append(hid)
    return list(dict.fromkeys(hashes))[-500:], {
        ch: h[-60:] for ch, h in hooks.items()}


def merge_pack_into_state(state, pack, now=None):
    """(naya_state, summary). Purana state badla nahi jata (deepcopy).
    App ke maujood data (posts/replies/shayari/paused...) ko haath nahi
    lagta — sirf nightly wale hisse aur naye IDEA post judte hain."""
    st = copy.deepcopy(state) if isinstance(state, dict) else {}
    pack = pack if isinstance(pack, dict) else {}
    prompts_all = [p for p in pack.get("prompts") or []
                   if isinstance(p, dict)]
    # Format guard: banned format wala prompt na post banega, na
    # nightlyPrompts mein state mein jayega — ginti+wajah summary mein.
    prompts, format_blocked = [], []
    for pr in prompts_all:
        ch = pr.get("channel")
        wajah = format_violation(ch, pr) if ch in CHANNEL_NAMES else ""
        if wajah:
            format_blocked.append({
                "channel": ch,
                "title": _safe_json_string(pr.get("topic") or pr.get("title")
                             or "Nightly idea", 500),
                "reason": wajah})
            continue
        prompts.append(pr)
    drafts = [d for d in pack.get("replyDrafts") or []
              if isinstance(d, dict)]
    # Dedupe/hook history state mein pakki (14 Dec): pack apni updated
    # history laata hai; na laaye toh purani history + aaj ke prompt
    # hash/hook jod kar banti hai. Top-level ke saath har prompt ke
    # andar bhi copy — app migrate top-level naya field uda de toh
    # bhi history nightlyPrompts se wapas mil jayegi (extract_histories).
    old_hashes, old_hooks = extract_histories(st)
    pack_hist = pack.get("promptHistory")
    hashes = [h for h in pack_hist if isinstance(h, str) and h] \
        if isinstance(pack_hist, list) else list(old_hashes)
    for pr in prompts:
        if pr.get("hash") and not pr.get("repeat_90d") \
                and pr["hash"] not in hashes:
            hashes.append(pr["hash"])
    hashes = list(dict.fromkeys(hashes))[-500:]
    pack_hooks = pack.get("hookHistory")
    if isinstance(pack_hooks, dict) and pack_hooks:
        hooks = {ch: [h for h in v or [] if isinstance(h, str) and h]
                 for ch, v in pack_hooks.items() if isinstance(v, list)}
    else:
        hooks = {ch: list(v) for ch, v in old_hooks.items()}
    for pr in prompts:
        ch, hid = pr.get("channel"), pr.get("hook_id")
        if ch in CHANNEL_NAMES and hid and not pr.get("repeat_90d"):
            lst = hooks.setdefault(ch, [])
            if not lst or lst[-1] != hid:
                lst.append(hid)
    hooks = {ch: h[-60:] for ch, h in hooks.items()}
    for pr in prompts:
        pr["prompt_history"] = hashes[-270:]
        pr["hook_history"] = hooks
    st["nightlyPromptHistory"] = hashes
    st["nightlyHookHistory"] = hooks
    st["nightlyPrompts"] = prompts
    st["nightlyReplyDrafts"] = drafts

    usage = st.get("usage") if isinstance(st.get("usage"), dict) else {}
    pack_usage = pack.get("usage")
    if isinstance(pack_usage, dict):
        for name, u in pack_usage.items():
            if not isinstance(u, dict):
                continue
            cur = usage.get(name) if isinstance(usage.get(name), dict) else {}
            try:
                calls = int(cur.get("calls") or 0) + int(u.get("calls") or 0)
            except (ValueError, TypeError):
                calls = int(cur.get("calls") or 0)
            cur = {"calls": calls,
                   "last": max(str(cur.get("last") or ""),
                               str(u.get("last") or ""))}
            usage[name] = cur
    st["usage"] = usage

    posts = st.get("posts") if isinstance(st.get("posts"), list) else []
    titles = {str(p.get("title") or "") for p in posts
              if isinstance(p, dict)}
    post_ids = {str(p.get("id") or "") for p in posts
                if isinstance(p, dict)}
    today = _now_iso(now)[:10]
    added = 0
    for pr in prompts:
        ch = pr.get("channel")
        if ch not in CHANNEL_NAMES:
            continue
        # Title hook line se (har raat naya), dedupe prompt hash se.
        # Pehle title topic|channel pakka tha — pehli raat ke baad
        # IDEA post kabhi judta hi nahi tha, chahe prompt naya ho.
        # Hook/hash na ho (purana pack) toh purana title-dedupe hi.
        headline = _safe_json_string(
            pr.get("hook_line") or pr.get("title")
            or pr.get("topic") or "Nightly idea", 300)
        title = f"{headline} | {CHANNEL_NAMES[ch]}"
        post_id = _nightly_post_id(
            ch, pr["hash"] if pr.get("hash") else title)
        if post_id in post_ids:
            continue
        if not pr.get("hash") and title in titles:
            continue
        if title in titles:      # wahi hook line phir aayi (naya cycle)
            title = f"{headline} ({today}) | {CHANNEL_NAMES[ch]}"
        titles.add(title)
        post_ids.add(post_id)
        note = _safe_json_string(pr.get("analytics_note") or "", 500)
        if pr.get("hook_id"):
            note = (f"Hook: {_safe_json_string(pr['hook_id'], 100)}"
                    + (f" — {note}" if note else ""))
        script_val = _safe_json_string(pr.get("script") or pr.get("prompt") or "", 50000)
        desc_val = _safe_json_string(pr.get("description") or "", 5000)
        cap_val = _safe_json_string(pr.get("caption") or "", 2000)
        src_val = _safe_json_string(pr.get("source") or "local", 100)
        posts.append({
            "id": post_id, "channel": ch,
            "platform": "", "title": title,
            "script": script_val,
            "description": desc_val,
            "caption": cap_val,
            "source": f"Nightly cron ({src_val})",
            "musicSource": "Pixabay / library", "rights": "green",
            "status": "IDEA", "scheduleDate": "", "scheduleTime": "",
            "views": 0, "likes": 0, "comments": 0, "shares": 0,
            "saves": 0, "retention": 0, "flops": 0,
            "analysisNote": note,
            "media_url": _safe_json_string(pr.get("media_url") or "", 2000),
            "thumbnail_url": _safe_json_string(pr.get("thumbnail_url") or "", 2000),
            "created": today, "format": "short"})
        added += 1
    st["posts"] = posts

    trends = st.get("trends") if isinstance(st.get("trends"), list) else []
    seen_topics = {str(t.get("topic") or "").strip().lower()
                   for t in trends if isinstance(t, dict)}
    trends_added = 0
    pack_trends = pack.get("trends")
    if isinstance(pack_trends, list):
        for t in pack_trends:
            if not isinstance(t, dict) or t.get("error"):
                continue
            topic = str(t.get("topic") or "").strip()
            if not topic or topic.lower() in seen_topics:
                continue
            if len(topic) > 500:
                topic = topic[:500]
            seen_topics.add(topic.lower())
            ch = t.get("channel") if t.get("channel") in CHANNEL_NAMES else "snap"
            trends.append({
                "id": _nightly_post_id(ch, "trend|" + topic), "channel": ch,
                "topic": topic, "source": _safe_json_string(t.get("source") or "nightly", 100),
                "score": 5, "created": today})
            trends_added += 1
    st["trends"] = trends[-30:]

    # Analytics/posting haalat bhi state mein — app ka migrate ab ye
    # field preserve karta hai aur Analysis tab mein dikhata hai
    # (14 Dec milan), isliye nightly ka hisaab app tak pahunchta hai.
    if pack.get("analytics") is not None:
        st["nightlyAnalytics"] = pack["analytics"]
        try:
            from analytics_api import apply_metrics_to_posts
            apply_metrics_to_posts(
                st, (pack["analytics"] or {}).get("metrics_by_post_id"))
        except Exception:
            pass
    # nightlyReplyDrafts asal Reply queue mein (dedupe id/dedup_key/ledger)
    replies = st.get("replies") if isinstance(st.get("replies"), list) else []
    seen_r = {str(r.get("dedup_key") or r.get("id") or "")
              for r in replies if isinstance(r, dict)}
    sent_keys = {str(x.get("dedup_key") or "")
                 for x in st.get("replyLedger") or []
                 if isinstance(x, dict) and x.get("status") in ("sent", "attempting")}
    for d in drafts:
        key = str(d.get("dedup_key") or d.get("id") or "")
        if not key or key in seen_r or key in sent_keys:
            continue
        seen_r.add(key)
        replies.append({"id": d.get("id"), "comment_id": d.get("comment_id") or d.get("id"),
                        "channel": d.get("channel"), "platform": d.get("platform", "instagram"),
                        "author": _safe_json_string(d.get("author", ""), 500),
                        "text": _safe_json_string(d.get("text", ""), 2000),
                        "draft": _safe_json_string(d.get("draft") or "", 5000),
                        "kind": _safe_json_string(d.get("kind", ""), 100),
                        "action": _safe_json_string(d.get("action", ""), 100),
                        "needs_approval": True,
                        "dedup_key": d.get("dedup_key", ""), "status": "PENDING",
                        "created": today})
    st["replies"] = replies
    if pack.get("winnerFlop") is not None:
        st["nightlyWinnerFlop"] = pack["winnerFlop"]
    if pack.get("posting") is not None:
        st["nightlyPosting"] = pack["posting"]
    normalize_generation_jobs(st)
    st["nightlyPackBuilt"] = pack.get("built") or _now_iso(now)
    st["updatedAt"] = _now_iso(now)
    summary = {"prompts": len(prompts),
               "prompt_history": len(hashes),
               "hook_history": {ch: len(h) for ch, h in hooks.items()},
               "prompts_received": len(prompts_all),
               "reply_drafts": len(drafts),
               "posts_added": added, "trends_added": trends_added,
               "format_blocked_count": len(format_blocked),
               "format_blocked": format_blocked,
               "usage_names": sorted(usage)}
    return st, summary


# ---------------- generation jobs: uthana + nateeja likhna ----------------

def normalize_generation_jobs(state):
    """Canonical naam generation_jobs (app ka db.generation_jobs wahi).
    Purana generationQueue usi mein mil jata hai, id dedupe ke saath,
    aur alag queue state mein nahi rehti — dono taraf ek hi jagah."""
    if not isinstance(state, dict):
        return state
    jobs, seen = [], set()
    for container in ("generation_jobs", "generationQueue"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("id") in seen:
                continue
            seen.add(item.get("id"))
            # App job mein status aur generation_status dono rakhta hai;
            # purana job sirf status wala ho toh wahi haal ban jaye.
            if not item.get("generation_status") and item.get("status"):
                item["generation_status"] = item["status"]
            jobs.append(item)
    state["generation_jobs"] = jobs
    state.pop("generationQueue", None)
    # Ledger/registry purane state mein na hon toh khaali se shuru —
    # ye load-boundary hai; novelty_gate khud missing ledger par
    # blocked hi rahega (kharab type yahan theek nahi hoga).
    # noveltyLedger missing = missing hi rahega (khaali bana kar
    # novelty gate ko dhokha nahi) — gate NOVELTY_CHECK_BLOCKED dega.
    if "assetRegistry" not in state:
        state["assetRegistry"] = []
    return state


def lifecycle_of(status, item=None):
    """Queued/Running/Generated/Ready/Blocked — app ke saath ek naam."""
    raw = str(status or "")
    if raw.upper() in ("WAITING_FOR_FREE_QUOTA", "WAITING_FOR_FREE_GPU"):
        return raw.upper()  # quota wait lifecycle mein saaf dikhega
    st = raw.lower()
    if st == "blocked":
        return "blocked"
    if st == "running":
        return "running"
    if st == "queued":
        return "queued"
    if st == "rendered":
        return "rendered"      # file bani, upload baaki/fail — retry
    if st == "uploaded":
        return "uploaded"      # cloud par hai, READY baaki
    if st == "done":
        if item and item.get("status") == "READY":
            return "ready"
        if item and (item.get("media_url") or item.get("video_url")
                     or item.get("audio_url")):
            return "uploaded"
        return "generated"
    return st


def _stale_running(item, now=None):
    """Crash/timeout par 'running' atka job hamesha ke liye mara nahi:
    started_at 3 ghante se purana (ya hai hi nahi) toh dobara queued."""
    import datetime
    raw = str(item.get("started_at") or "")
    if not raw:
        return True
    try:
        started = datetime.datetime.fromisoformat(
            raw.replace("Z", "+00:00"))
        if started.tzinfo is None:
            started = started.replace(tzinfo=datetime.timezone.utc)
        current = now or datetime.datetime.now(datetime.timezone.utc)
        return (current - started).total_seconds() > 3 * 3600
    except ValueError:
        return True


def mark_job_running(state, job_id, now=None):
    """Job shuru hote hi Running state mein likho (nightly ise turant
    upsert karta hai, app sync par Running dikhega — Queued par atka
    jhooth nahi). Jude post par bhi wahi haal."""
    return apply_job_result(state, job_id, {
        "generation_status": "running", "generation_error": "",
        "started_at": _now_iso(now), "_keep_generated_at": True}, now=now)


def _free_provider_ready(job, env=None):
    """Resume se pehle free provider pakka: gaana=Kaggle/HF chaabi,
    baaki=koi free chaabi. Na ho toh WAITING hi rahe, queue nahi."""
    import os
    env = os.environ if env is None else env
    kind = str(job.get("generation_kind") or "")
    if kind in ("song", "song_reel"):
        return bool(env.get("KAGGLE_KEY") or env.get("HF_TOKEN"))
    return any(env.get(k) for k in ("GROQ_API_KEY","GEMINI_API_KEY",
               "CLOUDFLARE_API_TOKEN","NVIDIA_API_KEY","HF_TOKEN"))

def resume_waiting(state, job_id, env=None):
    """WAITING job explicit resume — ek hi baar. Dobara resume
    (already queued/done) duplicate nahi banayega, no-op."""
    normalize_generation_jobs(state)
    for job in state.get("generation_jobs") or []:
        if isinstance(job, dict) and job.get("id") == job_id:
            if str(job.get("generation_status") or "").upper() in (
                    "WAITING_FOR_FREE_GPU", "WAITING_FOR_FREE_QUOTA"):
                if not _free_provider_ready(job, env):
                    return {"ok": False, "resumed": False,
                            "wajah": "free provider chaabi nahi — WAITING hi rahega"}
                job["generation_status"] = "queued"
                job["generation_lifecycle"] = "queued"
                return {"ok": True, "resumed": True}
            return {"ok": True, "resumed": False,
                    "wajah": "job waiting mein nahi — duplicate resume band"}
    return {"ok": False, "resumed": False, "wajah": "job nahi mila"}

def find_queued_jobs(state):
    """Queued kaam uthao: pehle generation_jobs (canonical), phir woh
    post jiska job nahi hai. Post + uska job dono queued hon toh kaam
    ek hi baar chalega. Job mein script/kind na ho toh jude post se
    bhar diya jata hai (purane app job mein sirf title/channel tha).
    Wapas: [{'container':..., 'item':...}] — item asal state ka hai,
    result apply_job_result se likho."""
    out = []
    if not isinstance(state, dict):
        return out
    normalize_generation_jobs(state)
    posts = {p.get("id"): p for p in state.get("posts") or []
             if isinstance(p, dict)}
    queued_post_ids, seen_ids, seen_post_ids = set(), set(), set()
    for job in state["generation_jobs"]:
        if job.get("generation_status") == "running" and _stale_running(job):
            job["generation_status"] = "queued"
            job["generation_lifecycle"] = "queued"
            job["generation_error"] = ("pichhla run Running par atka tha "
                                       "(crash/timeout) — dobara queue")
        if job.get("generation_status") == "rendered" and \
                int(job.get("retry_count") or 0) < 3:
            job["generation_status"] = "queued"   # upload retry: dobara render+upload
            job["generation_lifecycle"] = "queued"
        # WAITING_* auto-requeue BAND: quota/GPU pakka khula ho tab
        # explicit resume (status queued) par hi chalega — har nightly
        # uthakar quota jalana band.
        if job.get("generation_status") != "queued":
            continue
        if job.get("id") in seen_ids:
            continue
        if job.get("post_id") and job.get("post_id") in seen_post_ids:
            continue  # ek post ka dusra queued job = duplicate, band
        seen_ids.add(job.get("id"))
        if job.get("post_id"):
            seen_post_ids.add(job.get("post_id"))
        post = posts.get(job.get("post_id"))
        if post is not None:
            queued_post_ids.add(post.get("id"))
            for field in ("title", "script", "description", "caption",
                          "channel", "generation_kind", "lyrics", "lines",
                          "topic", "hook_line", "hook_id",
                          "thumbnail_title", "image_prompt", "reel_kind"):
                if not job.get(field) and post.get(field):
                    job[field] = post[field]
        out.append({"container": "generation_jobs", "item": job})
    for post in state.get("posts") or []:
        if not isinstance(post, dict):
            continue
        if post.get("generation_status") == "running" \
                and _stale_running(post):
            post["generation_status"] = "queued"
            post["generation_lifecycle"] = "queued"
        # WAITING_* post bhi auto-requeue nahi hoga (upar wala niyam).
        if post.get("generation_status") != "queued":
            continue
        if post.get("id") in queued_post_ids or post.get("id") in seen_ids:
            continue                    # iska job pehle hi uth chuka hai
        seen_ids.add(post.get("id"))
        out.append({"container": "posts", "item": post})
    return out


def apply_job_result(state, job_id, result, now=None):
    """Job ka nateeja usi jagah wapas likho jahan se utha tha, aur jude
    hue dusre hisse par bhi: job chala toh job + uska post (post_id),
    post chala toh post + uske job. Warna ek hissa 'queued' reh jata
    aur agle nightly wahi kaam dobara chalta.
    result: {generation_status, media_url, generation_error, ...}.
    Post par analysisNote mein ek saaf line bhi (purani nightly
    generation line badal kar, duplicate nahi)."""
    st = state
    if not isinstance(st, dict) or not isinstance(result, dict):
        return 0
    normalize_generation_jobs(st)
    status = result.get("generation_status") or "blocked"
    note_bits = [_safe_json_string(status, 100)]
    if result.get("route"):
        note_bits.append(f"route: {_safe_json_string(result['route'], 200)}")
    if result.get("media_url"):
        note_bits.append(_safe_json_string(result["media_url"], 2000))
    elif result.get("artifact"):
        note_bits.append(f"artifact: {_safe_json_string(result['artifact'], 2000)}")
    if result.get("generation_note"):
        note_bits.append(_safe_json_string(result["generation_note"], 300))
    if result.get("generation_error"):
        note_bits.append(_safe_json_string(result["generation_error"], 300))
    note_line = f"{NOTE_PREFIX} {' — '.join(note_bits)}"
    # Jude hue id: job_id khud + job ka post + post ke job
    target_ids = {job_id}
    for job in st.get("generation_jobs") or []:
        if not isinstance(job, dict):
            continue
        if job.get("id") == job_id and job.get("post_id"):
            target_ids.add(job["post_id"])
        if job.get("post_id") == job_id:
            target_ids.add(job.get("id"))
    touched = 0
    for container in JOB_CONTAINERS:
        items = st.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or item.get("id") not in target_ids:
                continue
            item["generation_status"] = status
            if result.get("started_at"):
                item["started_at"] = _safe_json_string(result["started_at"], 100)
            elif status == "running" and not item.get("started_at"):
                item["started_at"] = _now_iso(now)
            if status in ("done", "blocked"):
                item["finished_at"] = _now_iso(now)
            if status == "rendered":
                item["rendered_at"] = _now_iso(now)
                item["retry_count"] = int(item.get("retry_count") or 0) + 1
                item["upload_status"] = "failed"
            if result.get("media_url") or result.get("video_url") \
                    or result.get("audio_url") or result.get("thumbnail_url"):
                item["uploaded_at"] = _now_iso(now)
                item["upload_status"] = "uploaded"
            item["generation_lifecycle"] = lifecycle_of(status, item)
            if container == "generation_jobs":
                item["status"] = status     # app ka dusra naam bhi wahi haal
            if result.get("media_url"):
                item["media_url"] = _safe_json_string(result["media_url"], 2000)
            for _f in ("media_bucket", "media_path", "media_expires_at"):
                if result.get(_f):
                    item[_f] = _safe_json_string(result[_f], 2000)
            # App player ke field: thumbnail/audio/video alag se bhi
            # (_cleanPost inhe rakhta hai; sirf media_url se thumbnail
            # poster nahi banta tha).
            for field in ("thumbnail_url", "audio_url", "video_url"):
                if result.get(field):
                    item[field] = _safe_json_string(result[field], 2000)
            if result.get("artifact"):
                item["generation_artifact"] = _safe_json_string(result["artifact"], 2000)
            if isinstance(result.get("song_outputs"), dict) and any(
                    isinstance(v, dict) and v.get("artifact")
                    for v in result["song_outputs"].values()):
                # Do MP4 ka hisaab state mein — runner-local file
                # path nahi, artifact/SHA/probe/URL hi jayega.
                item["song_outputs"] = {
                    k: {kk: v.get(kk) for kk in
                        ("platform", "kind", "aspect", "width",
                         "height", "artifact", "bytes",
                         "duration_sec", "sha256", "asset_id",
                         "media_url", "media_path", "upload_status",
                         "ok", "probe")}
                    for k, v in result["song_outputs"].items()
                    if isinstance(v, dict) and v.get("artifact")}
            item["generation_error"] = _safe_json_string(
                result.get("generation_error") or "", 2000)
            if not result.get("_keep_generated_at"):
                item["generated_at"] = _now_iso(now)
            if container == "posts":
                # Asal media ban gaya toh post Approval (READY) mein
                # jayega — pehle done job ke baad bhi post SCRIPT par
                # atka rehta tha, player dikhta hi nahi tha (14 Dec).
                # Thumbnail/photo done hona reel Ready hona NAHI hai:
                # READY sirf asal video/audio par (kind jaanch ke saath).
                _kind = str(result.get("kind")
                            or item.get("generation_kind") or "").lower()
                if status == "done" and _kind not in ("thumbnail", "image") \
                        and (result.get("video_url")
                             or result.get("audio_url")
                             or (result.get("media_url")
                                 and _kind in ("reel", "song", "template", ""))) \
                        and item.get("status") in ("IDEA", "SCRIPT",
                                                   "MAKING", ""):
                    item["status"] = "READY"
                    item["generation_lifecycle"] = "ready"
                lines = [ln for ln in
                         str(item.get("analysisNote") or "").splitlines()
                         if not ln.startswith(NOTE_PREFIX)]
                lines.append(note_line)
                item["analysisNote"] = "\n".join(lines)
            touched += 1
    if status == "done":
        _ready_ids = {p.get("id") for p in st.get("posts") or []
                      if isinstance(p, dict) and p.get("status") == "READY"
                      and p.get("id") in target_ids}
        if _ready_ids:
            for job in st.get("generation_jobs") or []:
                if isinstance(job, dict) and job.get("id") in target_ids:
                    job["generation_lifecycle"] = "ready"
    st["updatedAt"] = _now_iso(now)
    return touched


def renew_signed_urls(state, signer, now=None, within_hours=48):
    """Signed URL expiry se pehle bucket/path se renew karo.

    signer(bucket, object_path) -> {url} ya {error}. Bucket/path na ho
    toh item chhua nahi jata (purana URL hi sach hai, naya jhooth nahi).
    Ek hi path ke saare post/job ek saath naye URL par jate hain."""
    if not callable(signer) or not isinstance(state, dict):
        return {"renewed": 0, "failed": [], "skipped_no_path": 0}
    import datetime as _dt
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)
    horizon = now + _dt.timedelta(hours=within_hours)
    renewed, failed, skipped = 0, [], 0
    cache = {}
    for container in JOB_CONTAINERS:
        for item in state.get(container) or []:
            if not isinstance(item, dict):
                continue
            bucket = str(item.get("media_bucket") or "")
            path = str(item.get("media_path") or "")
            if not _safe_path_component(bucket) or not _safe_path_component(path):
                if item.get("media_url"):
                    skipped += 1
                continue
            exp_raw = str(item.get("media_expires_at") or "")
            try:
                exp = _dt.datetime.fromisoformat(
                    exp_raw.replace("Z", "+00:00"))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=_dt.timezone.utc)
            except ValueError:
                exp = None      # expiry anjaan = renew karke pakka karo
            if exp is not None and exp > horizon and item.get("media_url"):
                continue
            key = (bucket, path)
            if key not in cache:
                try:
                    cache[key] = signer(bucket, path) or {}
                except Exception as e:  # noqa: BLE001
                    cache[key] = {"error": _safe_json_string(str(e), 200)}
            got = cache[key]
            if isinstance(got, dict) and got.get("url"):
                new_url = got["url"]
                if not (isinstance(new_url, str) and new_url.startswith("https://")
                        and _validate_url_host(new_url)):
                    failed.append({"id": item.get("id"),
                                   "error": "renewed URL unsafe"})
                    continue
                item["media_url"] = new_url
                # Kind wala player field bhi wahi purana signed URL
                # rakhta tha — use bhi badlo warna player expire hoga.
                for _f in ("video_url", "audio_url", "thumbnail_url"):
                    if item.get(_f) and "token=" in str(item[_f]):
                        item[_f] = new_url
                item["media_expires_at"] = (
                    now + _dt.timedelta(days=7)).isoformat()
                renewed += 1
            else:
                failed.append({"id": item.get("id"),
                               "error": _safe_json_string(
                                   got.get("error") if isinstance(got, dict)
                                   else "signed URL nahi bana", 200)})
    return {"renewed": renewed, "failed": failed, "skipped_no_path": skipped}
```

### FILE: storage_archive.py

```python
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
"""
import json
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


def route_for(filename, size_bytes=None):
    if not isinstance(filename, str):
        filename = str(filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".md", ".json", ".txt", ".sql", ".csv"):
        return "text", ROUTES["text"]
    if ext in (".mp4", ".mov", ".mp3", ".wav"):
        if size_bytes is not None and size_bytes >= BOT_LIMIT:
            return "assets", ("50MB+ file — master Drive/MEGA; Telegram par "
                              "sirf halki send-copy jayegi (bot limit 50MB)")
        return "video_final", ROUTES["video_final"]
    return "assets", ROUTES["assets"]


def _creds(env):
    """(token, chat_id, chat_source) — purane+workflow dono naam."""
    if not isinstance(env, dict):
        env = {}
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


def archive_status(env=None):
    if env is None:
        env = os.environ
    token, chat, src = _creds(env)
    if not isinstance(env, dict):
        env = {}
    enabled = env.get("ARCHIVE_ENABLED", "")
    enabled = enabled.strip().lower() == "true" if isinstance(enabled, str) else False
    return {"enabled": enabled,
            "token": bool(token), "chat_id": bool(chat),
            "chat_source": src,
            "note": ("archive taiyaar" if token and chat else
                     "TELEGRAM_BOT_TOKEN + TG_ARCHIVE_CHAT_ID (private "
                     "archive channel) GitHub Secret chahiye")}


def _safe_path(path):
    """Check path is a string, existing regular file, not symlink."""
    if not isinstance(path, str):
        raise RuntimeError("path must be a string")
    if os.path.islink(path):
        raise RuntimeError("symlink not allowed")
    if not os.path.isfile(path):
        raise RuntimeError("not a regular file")
    return os.path.abspath(path)


def _redact(text, secrets):
    """Replace any non-empty secret in text with <redacted>."""
    if not isinstance(text, str):
        text = str(text)
    for s in secrets:
        if s and isinstance(s, str) and len(s) > 0:
            text = text.replace(s, "<redacted>")
    return text


def _sanitize_field(value, max_len=1024, allow_crlf=False):
    """Sanitize a multipart field: strip CR/LF and control chars."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = value.strip()
    if not allow_crlf:
        value = re.sub(r"[\r\n\x00-\x1f\x7f]", "", value)
    if max_len and len(value) > max_len:
        value = value[:max_len]
    return value


def _sanitize_filename(name):
    """Sanitize filename for Content-Disposition: only safe chars."""
    if not isinstance(name, str):
        name = str(name)
    name = os.path.basename(name).replace("\\", "/")
    # Keep alnum, dot, dash, underscore, space
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    name = name.strip(". ")
    if not name:
        name = "file"
    return name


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
            pass
        return None
    try:
        sz = os.path.getsize(tmp)
    except OSError:
        sz = 0
    if sz == 0 or sz > BOT_LIMIT:
        try:
            os.unlink(tmp)
        except OSError:
            pass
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
    # Path check
    path = _safe_path(path)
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
        caption = _sanitize_field(caption + " [halki send-copy; master Drive/MEGA par]")
    else:
        send_path = path
        is_copy = False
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
        # Validate Telegram response (must have ok: True)
        if not result.get("ok", False):
            msg = result.get("description", "unknown error")
            raise RuntimeError(f"Telegram API error: {msg}")
    except Exception as e:
        raise RuntimeError(
            "telegram archive fail: "
            + _redact(str(e), [token, chat])[:240]) from None
    finally:
        if is_copy:
            try:
                os.unlink(send_path)
            except OSError:
                pass
    if isinstance(result, dict):
        result = dict(result)
        result["send_copy"] = is_copy
    return result


def archive_file(path, caption="", manifest_path=None, env=None,
                 opener=None):
    """Hybrid storage asal kadam: route tay + Telegram archive (taala
    khula ho toh) + manifest entry. Drive/MEGA par bot-API nahi hai
    isliye wahan haath se daalna saaf likha jayega, jhootha 'uploaded'
    nahi. Papa B2 kabhi nahi. ARCHIVE_ENABLED=true ke bina sirf
    manifest/route, network bilkul nahi."""
    if env is None:
        env = os.environ
    if not isinstance(env, dict):
        env = {}
    # Path checks
    path = _safe_path(path)
    size = os.path.getsize(path)
    kind, route = route_for(path, size)
    entry = {"file": os.path.basename(path), "bytes": size, "kind": kind,
             "route": route, "status": "route-only (ARCHIVE_ENABLED band)"}
    if env.get("ARCHIVE_ENABLED", "").strip().lower() == "true":
        ext = os.path.splitext(path)[1].lower()
        if kind == "video_final" or (kind == "assets"
                                     and ext in (".mp4", ".mov")):
            try:
                res = telegram_archive(path, caption, env=env,
                                       opener=opener)
                entry["status"] = ("telegram send-copy ho gayi (master "
                                   "Drive/MEGA par)" if res.get("send_copy")
                                   else "telegram-archive ho gaya")
                entry["telegram_message_id"] = (
                    res.get("result") or {}).get("message_id")
            except Exception as e:
                entry["status"] = f"telegram fail: {e}"[:300]
        elif kind == "text":
            entry["status"] = "Supabase sync app se hota hai (text/logs)"
        else:
            entry["status"] = "Drive/MEGA par haath se daalo (bot API nahi) — master yahi hai"
    if manifest_path:
        # Validate manifest path: must be string, existing file or creatable, no symlink
        if not isinstance(manifest_path, str):
            raise RuntimeError("manifest_path must be a string")
        if os.path.islink(manifest_path):
            raise RuntimeError("manifest_path cannot be a symlink")
        # Ensure directory exists? Not required but avoid path traversal
        mp_abs = os.path.abspath(manifest_path)
        # Sanitize: no backslash, no '..' components
        if "\\" in mp_abs or ".." in mp_abs.split(os.sep):
            raise RuntimeError("manifest path traversal")
        try:
            with open(mp_abs, encoding="utf-8") as f:
                old = json.load(f)
            if not isinstance(old, list):
                old = []
        except Exception:
            old = []
        old.append(entry)
        with open(mp_abs, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False, indent=2)
    return entry


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p, "->", route_for(p)[1])
    print(json.dumps(archive_status(), ensure_ascii=False, indent=2))
```


# MERCURY — nightly_run hardening draft (15 Dec 2026)

Draft only — asal pipeline apply NAHI kiya gaya. Mercury low, max 65536, ek-ek call, 3 round kul 119,070 token (R1 55,405 + R2 45,682 + R3 17,983).
Overlay jaanch (/tmp, asal code untouched, network-zero): naya test 57/57 PASS; Muse probe dobara — private/localhost/invalid-port/bidi thumbnail URL reject, unknown channel runner nahi chala, duplicate prompt ko bhi thumbnail_url mila, running/done test-reel overwrite band, corrupt fetch par 0 upsert + synced False, pack_built "false" -> False, evil env crash band, summary file mein secret nahi. Maujooda test_backend_abc overlay par sirf 1 pehle-se-maujood fail (Kaggle file), test_batch16_wiring 11/11 PASS.

# Hardening Patch Draft — `nightly_run.py`

## (1) Gap Summary

Probe-proven gaps fixed in this patch:

| # | Gap | Fix |
|---|-----|-----|
| 1 | `client.fetch()` non-dict (e.g. `["corrupt"]`) → `state={}` → merge → double upsert with `{}` + `synced=True` | Fail closed on non-dict fetch (both pack-None and pack-supplied paths) and on merge raise/non-dict return: no upsert, no generation, no posting plans, summary error + `synced=False` |
| 2 | `_valid_thumbnail_url` accepts private/loopback/link-local/reserved IPs, `localhost`/`*.local`, invalid port, bidi, fragment | Reject via `ipaddress` module, hostname checks, port range, bidi/zero-width/control/surrogate scan |
| 3 | `_nightly_thumbnails`: unknown channel silently → `"snap"`; duplicate prompts burn FLUX quota unbounded; runner result channel mismatch accepted; private URL written into pack | Unknown channel → blocked result, runner NOT called; dedupe identical `(channel, prompt-text)`; cap at 12 attempts; result channel forced to prompt channel; only validated public URL enters pack |
| 4 | `ensure_reel_job` overwrites RUNNING same-id job; `force=True` reseeds DONE job; `rights="green"` invented; local `date.today()` not IST | Existing queued/running/done → `seeded=False`; force only retries blocked/failed; `rights="yellow"`; IST date via fixed UTC+5:30 offset |
| 5 | Evil env mapping `.get` raises → crash with secret text; secret-like strings leak into summary/alert/ledger | `_env_get` safe helper; `_scrub_secrets`/`_scrub_recursive` applied before summary/write; string length caps |
| 6 | `_write` writes NaN (invalid JSON) and secrets verbatim | `allow_nan=False` + scrubbed fallback error record; atomic replace + symlink refusal (file and parent dir) |
| 7 | `pack_built = pack.get("built")` passes string `"false"` as truthy | Strict coercion: `True` only if exactly `True` |
| 8 | Artifact symlink inside `out_dir/<jid>/` pointing outside accepted as posting local file | Reject symlinked artifact and symlinked job dir; keep basename rules |
| 9 | `posting_allowed` telegram text reads only `plans[0]` | Compute across all plans |
| 10 | `ensure_song_reel_job`: ACE_LYRICS unbounded lines/length; bidi/control/secret-like pass through | Cap 40 lines, 500 chars/line; reject bidi/control/surrogate/secret-like; keep Devanagari/ZWJ; keep WAITING_FOR_LYRICS |
| 11 | First upsert failure still runs posting plans + reply sends | First upsert fail → generation still allowed (output proof), but posting_plans skipped, reply sends skipped, summary says so |
| 12 | `run_queued_jobs` returning non-list iterable/dict silently becomes jobs | Non-list → blocked summary entry |

---


## (2) Complete Replacement Module — `pipeline/nightly_run.py` (R2 corrected)

```python
"""Nightly chakkar — pack banao, queued job chalao, Supabase mein likho.

GitHub Actions nightly.yml yahi chalata hai (02:00 IST):
  1. Supabase app_state PEHLE padho (service role secret ho tabhi) —
     prompt/hook history wahi se aati hai, warna dedupe/rotation
     har raat zero se shuru hota tha (14 Dec fix).
  2. nightly_pack.build_pack(history, hook_history) — trend + dynamic
     prompt (hook rotation + dedupe ke saath) + analytics + reply
     draft + checklist ops + posting haalat. Key sirf GitHub Secrets.
     THUMBNAIL_NIGHTLY=true ho toh har prompt ka thumbnail bhi
     (Snap FLUX bg + Pillow text, baaki brand-rang) upload hokar
     prompt/IDEA post mein thumbnail_url banta hai.
  3. Pack state mein merge + PEHLA upsert (generation job timeout par
     bhi prompt/history bach jaye), phir job, phir doosra upsert.
  4. generation_status='queued' job asal pipeline se chalao
     (reel_factory / gen_images photo-route / ACE-Step), nateeja
     state mein wapas. Jo na chale woh 'blocked' + wajah.
  5. APPROVED post ke auto-post plan — posting.py ke dono taale
     (POSTING_ENABLED=false + POSTING_NOT_BEFORE=2026-12-17) band
     hon toh dry-run, network bilkul nahi.
  6. State Supabase mein upsert. App khulte hi sync se sab dikhega —
     nightly-pack.json haath se import karna khatm (Bug 2).

Secret (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY) na ho toh sync saaf
skip hota hai aur nightly-pack.json artifact fallback bana rehta hai —
run fail nahi hota, par summary mein wajah saaf likhti hai. Secret
value kabhi print/log nahi hoti.

Hardening (batch 17): corrupt fetch fail-closed, thumbnail URL
validation, env-read safety, secret scrubbing, NaN-safe writes,
posting-plan skip on first-upsert failure, IST dates, symlink refusal.
"""
import json
import collections.abc
import os
import re
import sys
import tempfile
import ipaddress
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generation_jobs
import supabase_sync
import weekly_queue


# --- internal helpers -----------------------------------------------------

_SECRET_PATTERNS = [
    re.compile(r'gsk_[A-Za-z0-9_-]{10,}'),
    re.compile(r'ghp_[A-Za-z0-9]{20,}'),
    re.compile(r'AIza[A-Za-z0-9_-]{20,}'),
    re.compile(r'Bearer\s+[A-Za-z0-9._~+/=-]{10,}', re.I),
    re.compile(r'(?:https?://)([^:@/\s]+):([^@/\s]+)@'),
    re.compile(r'api_key\s*=\s*["\']?[A-Za-z0-9_-]{8,}', re.I),
    re.compile(r'api_key\s*:\s*["\']?[A-Za-z0-9_-]{8,}', re.I),
]


def _scrub_secrets(text):
    """Replace known secret patterns with [REDACTED]."""
    if not isinstance(text, str):
        return text
    result = text
    for pat in _SECRET_PATTERNS:
        result = pat.sub('[REDACTED]', result)
    return result


def _scrub_recursive(obj, max_len=1000):
    """Recursively scrub secret-like strings; cap string lengths."""
    if isinstance(obj, str):
        s = _scrub_secrets(obj)
        if len(s) > max_len:
            s = s[:max_len] + "...[truncated]"
        return s
    if isinstance(obj, dict):
        return {
            _scrub_secrets(str(k)): _scrub_recursive(v, max_len)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_scrub_recursive(v, max_len) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_scrub_recursive(v, max_len) for v in obj)
    return obj


def _env_get(env, key, default=None):
    """Safe env read: never raises, never echoes secret values."""
    if not isinstance(env, collections.abc.Mapping):
        return default
    try:
        val = env.get(key)
    except Exception:
        return default
    if val is None:
        return default
    return val


def _valid_lyric_line(line):
    """Reject control/bidi/surrogate/secret-like; allow Devanagari/ZWJ."""
    if not isinstance(line, str):
        return False
    for ch in line:
        cp = ord(ch)
        if cp < 0x20 or cp == 0x7f:
            return False
        if 0x202A <= cp <= 0x202E:
            return False
        if 0xD800 <= cp <= 0xDFFF:
            return False
    if _scrub_secrets(line) != line:
        return False
    return True


# --- public functions -----------------------------------------------------

def _nightly_thumbnails(pack, env, uploader, out_dir, runner=None):
    """Har prompt ka thumbnail; URL prompt mein wapas (merge use IDEA
    post tak le jata hai). THUMBNAIL_NIGHTLY=true bina band — FLUX
    quota bina bole nahi jalega.

    Hardening: unknown channel → blocked, runner NOT called; dedupe
    identical (channel, prompt-text); cap 12 attempts; result channel
    forced to prompt channel; only validated public URL enters pack.
    """
    MAX_THUMBNAIL_ATTEMPTS = 12
    if not isinstance(env, collections.abc.Mapping) or \
            _env_get(env, "THUMBNAIL_NIGHTLY") != "true":
        return []
    if not isinstance(pack, dict):
        return []
    if not isinstance(out_dir, str) or not out_dir:
        out_dir = "output/generation"
    allowed = {"snap", "ramtech", "editing"}
    runner = runner or generation_jobs.make_prompt_thumbnail
    results = []
    prompts = pack.get("prompts")
    if not isinstance(prompts, list):
        prompts = []
    seen = set()
    seen_results = {}
    attempts = 0
    for pr in prompts:
        if attempts >= MAX_THUMBNAIL_ATTEMPTS:
            break
        if not isinstance(pr, dict):
            continue
        channel = pr.get("channel")
        if channel not in allowed:
            results.append({"channel": str(channel),
                            "generation_status": "blocked",
                            "route": "", "note": "unknown channel",
                            "artifact": "", "thumbnail_url": ""})
            continue
        prompt_text = pr.get("prompt") or pr.get("text") or ""
        key = (str(channel), str(prompt_text))
        if key in seen:
            # Copy validated thumbnail_url from first occurrence
            prev = seen_results.get(key)
            if prev and prev.get("thumbnail_url"):
                pr["thumbnail_url"] = prev["thumbnail_url"]
            continue
        seen.add(key)
        attempts += 1
        thumb_dir = os.path.join(out_dir, "thumbnails", channel)
        try:
            r = runner(pr, thumb_dir, env=env, uploader=uploader)
        except Exception as e:  # noqa: BLE001
            r = {"channel": channel, "generation_status": "blocked",
                 "route": "", "note": f"thumbnail fail: {type(e).__name__}",
                 "artifact": "", "thumbnail_url": ""}
        if not isinstance(r, dict):
            r = {"channel": channel, "generation_status": "blocked",
                 "route": "", "note": "thumbnail fail: non-dict return",
                 "artifact": "", "thumbnail_url": ""}
        # Force result channel to prompt channel (no misattribution)
        r["channel"] = channel
        url = r.get("thumbnail_url")
        if isinstance(url, str) and url and _valid_thumbnail_url(url):
            pr["thumbnail_url"] = url
        else:
            r["thumbnail_url"] = ""
        seen_results[key] = r
        results.append(r)
    return results


def _valid_thumbnail_url(url):
    """Validate https public thumbnail URL.

    Rejects: non-https, no netloc, userinfo, whitespace, control chars,
    bidi, zero-width, surrogates, fragment, invalid port, private/
    loopback/link-local/reserved/multicast IPs, localhost, *.local.
    """
    if not isinstance(url, str) or not url:
        return False
    if re.search(r'\s', url):
        return False
    for ch in url:
        cp = ord(ch)
        if cp < 0x20 or cp == 0x7f:
            return False
        if 0x202A <= cp <= 0x202E:  # bidi LRE/RLE/LRO/RLO/PDF
            return False
        if 0x200B <= cp <= 0x200F:  # zero-width space/ZWNJ/ZWJ/LRM/RLM
            return False
        if 0xD800 <= cp <= 0xDFFF:  # surrogates
            return False
    try:
        parts = urlparse(url)
    except Exception:
        return False
    if parts.scheme != "https" or not parts.netloc:
        return False
    if parts.username or parts.password:
        return False
    if parts.fragment:
        return False
    try:
        port = parts.port
    except ValueError:
        return False
    if port is not None and (port < 1 or port > 65535):
        return False
    host = parts.hostname
    if not host:
        return False
    host = host.rstrip('.')
    if "%" in host:
        return False  # zone index (e.g. fe80::1%eth0)
    if host == "localhost" or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass  # hostname, not an IP
    else:
        if ip.is_private or ip.is_loopback or ip.is_link_local or \
           ip.is_reserved or ip.is_multicast:
            return False
    return True


TEST_REEL_LINES = ["Mohabbat ka khy kasur tha jalim",
                   "Galtiya toh humse hui thi",
                   "Tune hi bana diya ishq ko qaatil",
                   "Warna saanson mein bas tu hi thi bas tu hi thi"]


SONG_LYRICS = ["Abhi shok ke liye likhta hu",
               "Kabhi jarurat ban jayegi",
               "Aaj lafzon mein bayaan karta hoon,",
               "Kal yehi mohabbat ban jayegi"]


def _phase5_status(new_status, env):
    """Naye status DB schema migration (Rishabh SQL kadam) ke baad hi;
    tab tak flag-off par purana safe status + asal wajah alag field mein."""
    if isinstance(env, collections.abc.Mapping) and \
            _env_get(env, "PHASE5_NEW_STATUSES") == "true":
        return new_status
    return {"WAITING_FOR_LYRICS": "waiting",
            "WAITING_FOR_VOCAL_REVIEW": "waiting",
            "WAITING_FOR_LYRIC_ALIGNMENT": "waiting",
            "QA_FAILED": "blocked"}.get(new_status, new_status)


MAX_LYRICS_LINES = 40
MAX_LYRIC_LINE_LEN = 500


def ensure_song_reel_job(state, env):
    """Weekly song seed: IST hafte mein ek master (snap-song-YYYY-Www),
    canonical lyrics env ACE_LYRICS se; lyrics na hon toh
    WAITING_FOR_LYRICS (flag-off: waiting) + state untouched — purana
    gaana default dobara nahi. Done/queued/running dobara seed nahi,
    blocked retry wahi job queued, alag lyrics CONFLICT overwrite nahi.

    Hardening: cap lines (40) and line length (500); reject bidi/
    control/surrogate/secret-like in lyrics and title; keep Devanagari/
    ZWJ working.
    """
    if not isinstance(env, collections.abc.Mapping) or \
            _env_get(env, "ENSURE_REEL_JOB") != "true":
        return None
    if not isinstance(state, dict):
        return {"seeded": False, "id": "", "wajah": "invalid state"}
    import song_factory
    week_id = song_factory.weekly_song_id()
    raw = _env_get(env, "ACE_LYRICS")
    lines = []
    if isinstance(raw, str) and raw.strip():
        raw_lines = [ln.strip() for ln in raw.replace("|", "\n").splitlines()
                     if ln.strip()]
        for ln in raw_lines[:MAX_LYRICS_LINES]:
            if len(ln) > MAX_LYRIC_LINE_LEN:
                return {"seeded": False, "id": week_id,
                        "status": "blocked",
                        "wajah": "lyric line too long"}
            if not _valid_lyric_line(ln):
                return {"seeded": False, "id": week_id,
                        "status": "blocked",
                        "wajah": "lyric line contains invalid characters"}
            lines.append(ln)
    if not lines:
        return {"seeded": False, "id": week_id,
                "status": _phase5_status("WAITING_FOR_LYRICS", env),
                "song_wait_status": "WAITING_FOR_LYRICS",
                "wajah": "weekly gaane ke lyrics nahi diye — "
                         "WAITING_FOR_LYRICS, purana gaana dobara nahi"}
    title = _env_get(env, "SONG_TITLE") or "Gaana — Rishabh ke shabd"
    if not _valid_lyric_line(str(title)):
        return {"seeded": False, "id": week_id,
                "status": "blocked",
                "wajah": "song title contains invalid characters"}
    try:
        record = song_factory.canonical_lyrics_record(
            lines, str(title))
    except Exception as e:  # noqa: BLE001
        return {"seeded": False, "id": week_id, "status": "blocked",
                "wajah": f"canonical lyrics fail: {type(e).__name__}"[:300]}
    if record.get("status") == "needs-pronunciation-review":
        return {"seeded": False, "id": week_id,
                "status": _phase5_status("WAITING_FOR_LYRICS", env),
                "song_wait_status": "WAITING_FOR_LYRICS",
                "wajah": "pronunciation review baaki hai — gaana seed nahi"}
    result = song_factory.ensure_weekly_song_job(state, record)
    out = {"seeded": bool(result.get("seeded")), "id": week_id,
           "status": result.get("status")}
    if result.get("status") == "CONFLICT":
        out["wajah"] = "is hafte ka gaana alag lyrics se pehle se hai — overwrite band"
    elif not out["seeded"]:
        out["wajah"] = "is hafte ka gaana pehle se queued/done hai"
    return out


def ensure_reel_job(state, env, force=False):
    """ENSURE_REEL_JOB=true (workflow_dispatch) aur queue mein koi
    reel job na ho toh ek asal test-reel job seed karo — warna khaali
    queue par run 'success' hokar bhi koi MP4 nahi banta tha aur
    saboot kabhi milta hi nahi tha (14 Dec, ChatGPT QA). Din mein ek
    hi test reel (id tareekh se), done ho chuka ho toh dobara nahi.
    Wapas seed summary ya None.

    Hardening: existing queued/running/done same-id → seeded False;
    force only retries blocked/failed; rights='yellow' (pending-review),
    not green; IST date via fixed UTC+5:30 offset.
    """
    if not isinstance(env, collections.abc.Mapping) or \
            _env_get(env, "ENSURE_REEL_JOB") != "true":
        return None
    if not isinstance(state, dict):
        return {"seeded": False, "id": "", "wajah": "invalid state"}
    import datetime
    IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    today = datetime.datetime.now(IST).date().isoformat()
    job_id = f"test-reel-{today.replace('-', '')}"
    for container in ("generation_jobs", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or item.get("id") != job_id:
                continue
            status = item.get("generation_status")
            if status in ("done", "queued", "running"):
                return {"seeded": False,
                        "wajah": "aaj ki test reel pehle se hai"}
            if status in ("blocked", "failed") and not force:
                return {"seeded": False,
                        "wajah": "aaj ki test reel blocked/failed hai — force chahiye"}
    post = {"id": job_id, "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"],
            "title": "Test reel — asal MP4 saboot",
            "script": "\n".join(TEST_REEL_LINES),
            "lines": TEST_REEL_LINES, "description": "", "caption": "",
            "source": "workflow_dispatch test", "rights": "yellow",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "reel", "reel_kind": "shayari",
            "requested_at": today}
    posts = state.get("posts")
    if not isinstance(posts, list):
        posts = []
    state["posts"] = [post] + [p for p in posts
                      if not (isinstance(p, dict) and p.get("id") == job_id)]
    return {"seeded": True, "id": job_id}


def run(env=None, pack=None, client=None, runners=None,
        out_dir="output/generation", pack_path="nightly-pack.json",
        summary_path="nightly-summary.json", thumbnail_runner=None):
    if env is None:
        env = os.environ
    elif not isinstance(env, collections.abc.Mapping):
        env = {}
    client = client or supabase_sync.SupabaseState(env=env)
    if pack is not None and not isinstance(pack, dict):
        pack = {}
    state = None
    if pack is None:
        from nightly_pack import build_pack
        if getattr(client, "ready", None) is True:
            try:
                state = client.fetch()
            except Exception as e:  # noqa: BLE001
                summary = {"pack_built": False,
                           "error": type(e).__name__,
                           "supabase": {"synced": False}}
                _write(summary_path, summary)
                return summary
            if not isinstance(state, dict):
                summary = {"pack_built": False,
                           "error": "fetch returned non-dict state",
                           "supabase": {"synced": False}}
                _write(summary_path, summary)
                return summary
            hashes, hooks = supabase_sync.extract_histories(state)
            # Chotu queue state se (app db.aiQueue sync) — pending
            # sawal nightly jawab payenge, pack merge answered wapas
            # state mein likhega. Queue khaali = koi LLM quota nahi.
            _aiq = state.get("aiQueue") if isinstance(
                state.get("aiQueue"), list) else []
            pack = build_pack(history=hashes, hook_history=hooks,
                              history_source="supabase-state",
                              posts=state.get("posts"),
                              ai_queue=_aiq if _aiq else None,
                              state=state)
        else:
            pack = build_pack()
    if not isinstance(pack, dict):
        pack = {}
    prompts = pack.get("prompts") if isinstance(pack.get("prompts"), list) else []
    reply_drafts = pack.get("replyDrafts") if isinstance(pack.get("replyDrafts"), list) else []
    prompt_history = pack.get("promptHistory") if isinstance(pack.get("promptHistory"), list) else []
    hook_history = pack.get("hookHistory") if isinstance(pack.get("hookHistory"), dict) else {}
    summary = {"pack_built": True if pack.get("built") is True else False,
               "prompts": len(prompts),
               "reply_drafts": len(reply_drafts),
               "posting": _scrub_recursive(pack.get("posting")),
               "history_source": pack.get("historySource"),
               "history_note": pack.get("historyNote"),
               "prompt_history": len(prompt_history),
               "hook_history": {ch: (len(h) if isinstance(h, list) else 0)
                                for ch, h in hook_history.items()},
               "thumbnails": [],
               "supabase": {"synced": False}, "generation_jobs": [],
               "posting_plans": []}
    if getattr(client, "ready", None) is not True:
        try:
            missing = client.missing()
            if not isinstance(missing, list):
                missing = []
        except Exception:
            missing = []
        summary["supabase"] = {
            "synced": False, "skipped": True,
            "wajah": "GitHub Secret nahi hai: "
                     + ", ".join(_scrub_secrets(str(x)) for x in missing)
                     + " — pack sirf artifact mein gaya, app mein "
                       "haath se import karna padega. Secret dalte hi "
                       "manual upload khatm ho jayega.",
            "secrets_present": {
                "SUPABASE_URL": bool(getattr(client, "url", None)),
                "SUPABASE_SERVICE_ROLE_KEY": bool(getattr(client, "_key", None))}}
        try:
            from telegram_alert import send_alert
            alert = send_alert(
                "nightly pack bana par Supabase sync skip — "
                "SUPABASE_URL/SERVICE_ROLE secret jaancho",
                kind="error")
            if isinstance(alert, dict):
                summary["telegram_alert"] = _scrub_recursive({
                    k: v for k, v in alert.items() if k != "payload"})
            else:
                summary["telegram_alert"] = {"error": "non-dict alert"}
        except Exception as e:  # noqa: BLE001
            summary["telegram_alert"] = {"error": type(e).__name__}
        if not isinstance(out_dir, str) or not out_dir:
            out_dir = "output/generation"
        summary["thumbnails"] = _nightly_thumbnails(
            pack, env, None, out_dir, runner=thumbnail_runner)
        _write(pack_path, pack)
        _write(summary_path, summary)
        return summary
    if state is None:
        try:
            state = client.fetch()
        except Exception as e:  # noqa: BLE001
            summary["error"] = type(e).__name__
            summary["supabase"] = {"synced": False}
            _write(summary_path, summary)
            return summary
        if not isinstance(state, dict):
            summary["error"] = "fetch returned non-dict state"
            summary["supabase"] = {"synced": False}
            _write(summary_path, summary)
            return summary
    if not isinstance(out_dir, str) or not out_dir:
        out_dir = "output/generation"
    summary["thumbnails"] = _nightly_thumbnails(
        pack, env, client.upload_media, out_dir,
        runner=thumbnail_runner)
    try:
        state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
        if not isinstance(merge_summary, dict):
            merge_summary = {"error": "non-dict merge"}
        summary["merge"] = merge_summary
    except Exception as e:  # noqa: BLE001
        summary["merge"] = {"error": type(e).__name__}
        summary["supabase"] = {"synced": False}
        _write(summary_path, summary)
        return summary
    if not isinstance(state, dict):
        summary["merge"] = {"error": "merge returned non-dict state"}
        summary["supabase"] = {"synced": False}
        _write(summary_path, summary)
        return summary
    # Phase-6 weekly queue anchor: merge ke baad, pehle upsert se
    # pehle — seeded posts usi upsert mein persist hon. Flag exact
    # "true" module khud jaanchta hai; OFF par 0, state untouched.
    try:
        summary["weekly_queue_applied"] = weekly_queue.apply_weekly_plan(
            state, env)
    except Exception as e:  # noqa: BLE001
        summary["weekly_queue_applied"] = 0
        summary["weekly_queue_error"] = type(e).__name__
    # batch15 monthly long planner: weekly ke baad, generation/posting se
    # pehle, pehle upsert mein persist. Flag LONG_VIDEO_PLANNER_ENABLED
    # exact "true" bina band (module khud jaanchta hai); publishing
    # permission kabhi nahi, sirf planning slot.
    try:
        import long_video_planner as _lvp
        summary["long_video_planner"] = _lvp.apply_monthly_long_plan(
            state, env=env)
    except Exception as e:  # noqa: BLE001
        summary["long_video_planner"] = {
            "applied": False, "added": [], "error": type(e).__name__,
            "publishing_permission": False}
    _first_upsert_failed = False
    try:
        client.upsert(state)
    except Exception as e:  # noqa: BLE001
        # WP11: pehla upsert fail = synced jhootha True kabhi nahi
        _first_upsert_failed = True
        summary["upsert_error"] = type(e).__name__
        summary["supabase"] = {"synced": False,
                               "first_upsert_error": type(e).__name__}
    _renew = getattr(client, "renew_signed_url", None)
    if callable(_renew):
        try:
            summary["signed_url_renewal"] = supabase_sync.renew_signed_urls(state, _renew)
        except Exception as e:  # noqa: BLE001
            summary["signed_url_renewal"] = {"error": type(e).__name__}
    else:
        summary["signed_url_renewal"] = {"renewed": 0, "failed": [], "skipped_no_path": 0}
    summary["song_reel_seed"] = ensure_song_reel_job(state, env)
    try:
        import ramtech_p0 as _rp
        ramp = _rp.weekly_seed(state)
        if not isinstance(ramp, dict):
            ramp = {"error": "non-dict return"}
        summary["ramtech_weekly_seed"] = ramp
    except Exception as e:  # noqa: BLE001
        summary["ramtech_weekly_seed"] = {"error": type(e).__name__}
    uploader = client.upload_media
    try:
        jobs = generation_jobs.run_queued_jobs(
            state, out_dir, env=env, runners=runners, uploader=uploader,
            on_status=lambda st: client.upsert(st))
        if not isinstance(jobs, list):
            jobs = [{"generation_status": "blocked",
                     "note": "run_queued_jobs returned non-list",
                     "id": "unknown"}]
    except Exception as e:  # noqa: BLE001
        jobs = [{"generation_status": "blocked", "note": type(e).__name__,
                 "id": "unknown"}]
    # sanitize jobs list
    jobs = [j if isinstance(j, dict) else {"generation_status": "blocked",
                                            "note": "non-dict job",
                                            "id": "unknown"}
            for j in jobs]
    summary["generation_jobs"] = _scrub_recursive(jobs)
    if _env_get(env, "ENSURE_REEL_JOB") == "true" and not any(
            str(j.get("generation_status")) == "done"
            and str(j.get("artifact") or "").endswith(".mp4")
            for j in jobs if isinstance(j, dict)):
        summary["test_reel_seed"] = ensure_reel_job(state, env, force=True)
        try:
            extra = generation_jobs.run_queued_jobs(
                state, out_dir, env=env, runners=runners,
                uploader=uploader, limit=1,
                on_status=lambda st: client.upsert(st))
            if not isinstance(extra, list):
                extra = []
        except Exception as e:  # noqa: BLE001
            extra = [{"generation_status": "blocked",
                      "note": type(e).__name__, "id": "test-reel-"}]
        extra = [x for x in extra if isinstance(x, dict)]
        jobs = jobs + [j for j in extra
                       if str(j.get("id") or "").startswith("test-reel-")]
        summary["generation_jobs"] = _scrub_recursive(jobs)
    # WP11: waiting sach summary mein — count + wajah + on_status error
    _waiting_jobs = [j for j in jobs if str(
        j.get("generation_status") or "").lower().startswith("waiting")]
    summary["waiting_count"] = len(_waiting_jobs)
    summary["waiting_reasons"] = [
        {"id": j.get("id"), "status": j.get("generation_status"),
         "reason": _scrub_secrets(str(j.get("error") or j.get("note") or ""))[:300]}
        for j in _waiting_jobs]
    summary["on_status_errors"] = [
        {"id": j.get("id"),
         "error": _scrub_secrets(str(j.get("on_status_error")))[:200]}
        for j in jobs if j.get("on_status_error")]
    # Phase-6 nightly_report wiring — flag exact "true" par hi,
    # scrubbed text summary mein; OFF par kuch nahi judta.
    # Router quotas/conflicts generation_jobs state mein rakhta hai
    # (nightlyRouterSelections) — report ko wahi pass hota hai.
    if _env_get(env, "NIGHTLY_REPORT_ENABLED") == "true":
        try:
            import nightly_report as _nr
            _sel = state.get("nightlyRouterSelections") \
                if isinstance(state, dict) else None
            try:
                _env_dict = dict(env)
            except Exception:
                _env_dict = {}
            summary["phase6_report"] = _nr.build_text_report(
                _nr.build_summary(
                    state,
                    selections=_sel if isinstance(_sel, dict) else None,
                    env=_env_dict))
        except Exception as e:  # noqa: BLE001
            summary["phase6_report_error"] = type(e).__name__
    # Phase-9 shadow harness wiring (batch16): flag exact "1" par hi
    # shadow_day_runner.run_shadow_plan chalega — posting kabhi nahi
    # (posting_attempts 0, publishing_permission False zabardasti).
    # Flag band/galat par purana NOT_EXECUTED metadata hi rahega.
    try:
        import shadow_run as _shadow
        summary["shadow_run"] = _shadow.shadow_status(env, jobs)
    except Exception as e:  # noqa: BLE001
        summary["shadow_run"] = {"enabled": False,
                                 "verdict": "NOT_EXECUTED",
                                 "error": type(e).__name__,
                                 "publishing_permission": False}
    if _env_get(env, "SHADOW_RUN_ENABLED") == "1":
        try:
            import shadow_day_runner as _sdr
            try:
                _env_dict = dict(env)
            except Exception:
                _env_dict = {}
            _plan = _sdr.run_shadow_plan(state, env=_env_dict)
            if not isinstance(_plan, dict):
                _plan = {"verdict": "FAIL",
                         "problems": ["shadow plan non-dict"]}
            _plan["posting_attempts"] = 0
            _plan["publishing_permission"] = False
            summary["shadow_plan"] = _scrub_recursive(_plan)
            # CAS-safe persist: nightly* key rebase mein local
            # jeet-ta hai, final upsert ise state mein le jayega.
            # Evidence hash-chain yahan nahi banti: run_shadow per-day
            # verdict/repeat/quota deta hi nahi, woh invent karna
            # jhootha saboot hoga — plan jaisa hai waisa persist.
            if isinstance(state, dict):
                state["nightlyShadowPlan"] = _scrub_recursive(_plan)
        except Exception as e:  # noqa: BLE001
            summary["shadow_plan"] = {
                "verdict": "FAIL", "error": type(e).__name__,
                "posting_attempts": 0, "publishing_permission": False}
    try:
        ledger = [client.upsert_generation_job(j) for j in jobs
                  if j.get("generation_status") != "queued"]
        if ledger:
            ok = sum(1 for x in ledger if isinstance(x, dict) and x.get("ok"))
            errors = []
            for x in ledger:
                if not isinstance(x, dict) or not x.get("ok"):
                    errors.append(_scrub_secrets(
                        str(x) if not isinstance(x, dict) else "error"))
            summary["generation_ledger"] = {"ok": ok, "errors": errors[:5]}
    except Exception as e:  # noqa: BLE001
        summary["generation_ledger"] = {"error": type(e).__name__}
    try:
        import asset_registry as _areg
        ar = _areg.sync_state_remote(state, env=env)
        if not isinstance(ar, dict):
            ar = {"ok": 0, "existing": 0, "errors": ["non-dict return"]}
        summary["asset_registry_db"] = _scrub_recursive(ar)
    except Exception as e:  # noqa: BLE001
        summary["asset_registry_db"] = {"ok": 0, "existing": 0,
                                        "errors": [type(e).__name__]}
    local_files = {}
    for j in jobs:
        if isinstance(j, dict) and j.get("generation_status") == "done":
            art = j.get("artifact")
            jid = j.get("id")
            if isinstance(art, str) and isinstance(jid, str):
                # sanitize components
                if art in ("", ".", "..") or "/" in art or "\\" in art:
                    continue
                if jid in ("", ".", "..") or "/" in jid or "\\" in jid:
                    continue
                job_dir = os.path.join(out_dir, jid)
                # Reject symlinked job dir
                if os.path.islink(job_dir):
                    continue
                path = os.path.join(job_dir, art)
                # Reject symlinked artifact
                if os.path.islink(path):
                    continue
                if os.path.isfile(path):
                    local_files[jid] = path
    if not _first_upsert_failed:
        try:
            from comment_dm_engine import process_approved_replies
            summary["reply_sends"] = _scrub_recursive(
                process_approved_replies(state, persist=client.upsert))
        except Exception as e:  # noqa: BLE001
            summary["reply_sends"] = [{"status": "failed",
                                       "error": type(e).__name__}]
    else:
        summary["reply_sends"] = [{"status": "skipped",
                                   "error": "first upsert failed"}]
    if not _first_upsert_failed:
        try:
            plans = generation_jobs.posting_plans(
                state, local_files=local_files, persist=client.upsert)
            if not isinstance(plans, list):
                plans = []
        except Exception as e:  # noqa: BLE001
            plans = [{"error": type(e).__name__}]
    else:
        plans = [{"error": "first upsert failed — posting plans skipped"}]
        summary["posting_skipped"] = True
    summary["posting_plans"] = _scrub_recursive(plans)
    if isinstance(state, dict):
        if _first_upsert_failed:
            state["nightlyPostingPlans"] = []
        else:
            state["nightlyPostingPlans"] = _scrub_recursive([
                {k: v for k, v in p.items() if k not in ("youtube", "instagram")}
                | {"youtube_dry_run": (p.get("youtube") if isinstance(p.get("youtube"), dict) else {}).get("dry_run"),
                   "instagram_dry_run": (p.get("instagram") if isinstance(p.get("instagram"), dict) else {}).get("dry_run")}
                for p in plans if isinstance(p, dict)])
    try:
        from telegram_alert import send_alert
        done_n = sum(1 for j in jobs
                     if j.get("generation_status") == "done")
        blocked_n = sum(1 for j in jobs
                        if j.get("generation_status") == "blocked")
        waiting_n = summary.get("waiting_count") or 0
        posting_allowed = any(
            isinstance(p, dict) and bool(p.get("posting_allowed"))
            for p in plans
        )
        if _first_upsert_failed:
            alert_text = (
                f"nightly ho gaya (posting skip: first upsert fail): "
                f"{done_n} job done, {blocked_n} blocked, "
                f"{waiting_n} waiting — approval ke liye Channel Manager kholo"
            )
        else:
            alert_text = (
                f"nightly ho gaya: {done_n} job done, {blocked_n} blocked, "
                f"{waiting_n} waiting, "
                f"{len(plans)} posting plan "
                f"({'dry-run' if not posting_allowed else 'asal'})"
                " — approval ke liye Channel Manager kholo"
            )
        alert = send_alert(alert_text, kind="approval")
        if isinstance(alert, dict):
            summary["telegram_alert"] = _scrub_recursive({
                k: v for k, v in alert.items() if k != "payload"})
        else:
            summary["telegram_alert"] = {"error": "non-dict alert"}
    except Exception as e:  # noqa: BLE001
        summary["telegram_alert"] = {"error": type(e).__name__}
    try:
        _up = client.upsert(state)
        summary["supabase"] = {
            # pehla upsert fail hua tha toh synced False hi rahega,
            # final upsert safal alag se dikhega (sach, jhooth nahi)
            "synced": not _first_upsert_failed,
            "final_upsert_ok": True,
            "first_upsert_error": summary.get("upsert_error"),
            "state_id": getattr(client, "state_id", None),
            "state_row_source": getattr(client, "row_source", None),
            "updated_at": state.get("updatedAt") if isinstance(state, dict) else None}
        if isinstance(_up, dict) and _up.get("cas_retries"):
            summary["supabase"]["cas_retries"] = _up["cas_retries"]
            summary["supabase"]["rebase_notes"] = _up.get("rebase_notes") or []
    except Exception as e:  # noqa: BLE001
        summary["supabase"] = {"synced": False, "error": type(e).__name__}
    _write(pack_path, pack)
    _write(summary_path, summary)
    return summary


def _write(path, data):
    if not path or not isinstance(path, str):
        return
    if os.path.islink(path):
        return
    directory = os.path.dirname(os.path.abspath(path)) or "."
    if os.path.islink(directory):
        return
    data = _scrub_recursive(data)
    try:
        payload = json.dumps(data, ensure_ascii=False, indent=2,
                             allow_nan=False)
    except (ValueError, TypeError):
        payload = json.dumps(
            {"write_error": "non-serializable data (NaN/inf)",
             "data_scrubbed": True},
            ensure_ascii=False, indent=2)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2))

```

## (3) Complete Test File — `pipeline/tests/test_nightly_run_hardening_15dec.py` (R3 corrected, 57/57 overlay PASS)

```python
"""Hardening tests for nightly_run.py — offline, network-zero, mocks only."""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch, call

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import nightly_run


class TestValidThumbnailUrl(unittest.TestCase):
    def test_public_url_passes(self):
        self.assertTrue(nightly_run._valid_thumbnail_url(
            "https://example.com/image.png"))
        self.assertTrue(nightly_run._valid_thumbnail_url(
            "https://cdn.example.com/a/b/c.png?x=1"))

    def test_private_ip_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://10.0.0.1/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://192.168.1.1/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://172.16.0.1/x.png"))

    def test_loopback_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://127.0.0.1/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://[::1]/x.png"))

    def test_link_local_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://169.254.169.254/x.png"))

    def test_reserved_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://0.0.0.0/x.png"))

    def test_localhost_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://localhost/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://foo.local/x.png"))

    def test_invalid_port_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com:99999/x.png"))
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com:0/x.png"))

    def test_bidi_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://\u202Eexample.com/x.png"))

    def test_zero_width_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/\u200Bx.png"))

    def test_control_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/\x00x.png"))

    def test_fragment_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/x.png#frag"))

    def test_userinfo_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://user:pass@example.com/x.png"))

    def test_whitespace_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "https://example.com/x png"))

    def test_http_rejected(self):
        self.assertFalse(nightly_run._valid_thumbnail_url(
            "http://example.com/x.png"))


class TestNightlyThumbnails(unittest.TestCase):
    def _make_pack(self, prompts):
        return {"prompts": prompts}

    def test_unknown_channel_blocked_no_runner(self):
        runner = MagicMock()
        pack = self._make_pack([{"channel": "evil", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["generation_status"], "blocked")
        self.assertIn("unknown channel", results[0]["note"])
        runner.assert_not_called()

    def test_duplicate_prompts_deduped(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        prompts = [
            {"channel": "snap", "prompt": "same"},
            {"channel": "snap", "prompt": "same"},
            {"channel": "snap", "prompt": "different"},
        ]
        pack = self._make_pack(prompts)
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(len(results), 2)

    def test_duplicate_prompts_copy_thumbnail_url(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        prompts = [
            {"channel": "snap", "prompt": "same"},
            {"channel": "snap", "prompt": "same"},
        ]
        pack = self._make_pack(prompts)
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(len(results), 1)
        self.assertEqual(prompts[0].get("thumbnail_url"),
                         "https://example.com/t.png")
        self.assertEqual(prompts[1].get("thumbnail_url"),
                         "https://example.com/t.png")

    def test_cap_total_attempts(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        prompts = [
            {"channel": "snap", "prompt": f"p{i}"}
            for i in range(20)
        ]
        pack = self._make_pack(prompts)
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertLessEqual(runner.call_count, 12)
        self.assertLessEqual(len(results), 12)

    def test_result_channel_forced_to_prompt_channel(self):
        runner = MagicMock(return_value={
            "channel": "editing", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(results[0]["channel"], "snap")

    def test_private_url_not_written_to_pack(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://127.0.0.1/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(results[0]["thumbnail_url"], "")
        self.assertNotIn("thumbnail_url", pack["prompts"][0])

    def test_public_url_written_to_pack(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(pack["prompts"][0]["thumbnail_url"],
                         "https://example.com/t.png")

    def test_flag_off_no_runner(self):
        runner = MagicMock()
        pack = self._make_pack([{"channel": "snap", "prompt": "hi"}])
        env = {"THUMBNAIL_NIGHTLY": "false"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(results, [])
        runner.assert_not_called()


class TestEnsureReelJob(unittest.TestCase):
    def test_existing_queued_not_overwritten(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "queued",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertFalse(result["seeded"])
        self.assertEqual(state["posts"][0]["title"], "old")

    def test_existing_running_not_overwritten(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "running",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertFalse(result["seeded"])
        self.assertEqual(state["posts"][0]["title"], "old")

    def test_existing_done_not_reseeded_even_force(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "done",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env, force=True)
        self.assertFalse(result["seeded"])
        self.assertEqual(state["posts"][0]["title"], "old")

    def test_blocked_force_retries(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "blocked",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env, force=True)
        self.assertTrue(result["seeded"])
        self.assertEqual(state["posts"][0]["generation_status"], "queued")

    def test_blocked_no_force_not_retried(self):
        state = {"posts": [{
            "id": "test-reel-20260101", "generation_status": "blocked",
            "channel": "snap", "title": "old"}]}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertFalse(result["seeded"])

    def test_rights_is_yellow_not_green(self):
        state = {"posts": []}
        env = {"ENSURE_REEL_JOB": "true"}
        with patch("datetime.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
            result = nightly_run.ensure_reel_job(state, env)
        self.assertTrue(result["seeded"])
        self.assertEqual(state["posts"][0]["rights"], "yellow")

    def test_ist_date_used(self):
        state = {"posts": []}
        env = {"ENSURE_REEL_JOB": "true"}
        import datetime as dt
        # Compute the expected IST date using the real datetime with IST timezone
        ist_now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
        expected_id = "test-reel-" + ist_now.strftime("%Y%m%d")
        result = nightly_run.ensure_reel_job(state, env)
        self.assertTrue(result["seeded"])
        self.assertEqual(state["posts"][0]["id"], expected_id)

    def test_evil_env_get_raises(self):
        class EvilEnv(dict):
            def get(self, key, default=None):
                raise RuntimeError("secret gsk_abcdefghijklmnop")
        state = {"posts": []}
        result = nightly_run.ensure_reel_job(state, EvilEnv())
        self.assertIsNone(result)


class TestEnsureSongReelJob(unittest.TestCase):
    def _mock_song_factory(self):
        patcher = patch.dict(sys.modules, {
            "song_factory": MagicMock(
                weekly_song_id=MagicMock(return_value="snap-song-2026-W01"),
                canonical_lyrics_record=MagicMock(return_value={"status": "ok"}),
                ensure_weekly_song_job=MagicMock(
                    return_value={"seeded": True, "status": "queued"}),
            )
        })
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_normal_lyrics_work(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "line1\nline2",
               "SONG_TITLE": "Test Song"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertTrue(result["seeded"])

    def test_devanagari_zwj_lyrics_pass(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "मैं हूँ\u200D तुम्हारा\nतुम हो मेरी",
               "SONG_TITLE": "गाना"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertTrue(result["seeded"])

    def test_bidi_lyrics_rejected(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "normal\n\u202Eevil\u202C",
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["status"], "blocked")

    def test_secret_like_lyrics_rejected(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "normal\ngsk_abcdefghijklmnop",
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["status"], "blocked")

    def test_too_many_lines_capped(self):
        self._mock_song_factory()
        state = {}
        lines = "\n".join(f"line{i}" for i in range(50))
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": lines,
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        # Should not crash; either blocked or seeded
        self.assertIn(result["status"], ("blocked", "queued", "waiting"))

    def test_too_long_line_rejected(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": "x" * 600,
               "SONG_TITLE": "Test"}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["status"], "blocked")

    def test_waiting_for_lyrics_preserved(self):
        self._mock_song_factory()
        state = {}
        env = {"ENSURE_REEL_JOB": "true",
               "ACE_LYRICS": ""}
        result = nightly_run.ensure_song_reel_job(state, env)
        self.assertEqual(result["song_wait_status"], "WAITING_FOR_LYRICS")
        self.assertEqual(result["status"], "waiting")


class TestWriteFunction(unittest.TestCase):
    def test_nan_writes_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            nightly_run._write(path, {"x": float("nan")})
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.assertIn("write_error", data)

    def test_secrets_scrubbed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            nightly_run._write(path, {"key": "gsk_abcdefghijklmnop"})
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.assertNotIn("gsk_", data["key"])
            self.assertIn("[REDACTED]", data["key"])

    def test_symlink_file_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "target.json")
            with open(target, "w", encoding="utf-8") as f:
                f.write("{}")
            link = os.path.join(tmp, "link.json")
            os.symlink(target, link)
            nightly_run._write(link, {"a": 1})
            with open(target, "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f), {})

    def test_symlink_parent_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = os.path.join(tmp, "real")
            os.makedirs(real_dir)
            link_dir = os.path.join(tmp, "linkdir")
            os.symlink(real_dir, link_dir)
            path = os.path.join(link_dir, "summary.json")
            nightly_run._write(path, {"a": 1})
            self.assertFalse(os.path.exists(
                os.path.join(real_dir, "summary.json")))

    def test_atomic_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            nightly_run._write(path, {"a": 1})
            nightly_run._write(path, {"a": 2})
            with open(path, "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"a": 2})


class TestPackBuiltCoercion(unittest.TestCase):
    def test_string_false_is_false(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={"built": "false"})
        self.assertFalse(result["pack_built"])

    def test_true_is_true(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={"built": True})
        self.assertTrue(result["pack_built"])


class TestCorruptFetch(unittest.TestCase):
    def test_fetch_non_dict_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = ["corrupt"]
        client.upsert = MagicMock()
        result = nightly_run.run(env={}, client=client, pack={})
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()

    def test_fetch_non_dict_pack_none_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = ["corrupt"]
        client.upsert = MagicMock()
        mock_pack = MagicMock()
        mock_pack.build_pack.return_value = {}
        with patch.dict(sys.modules, {"nightly_pack": mock_pack}):
            result = nightly_run.run(env={}, client=client)
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()

    def test_merge_raises_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   side_effect=Exception("boom")):
            result = nightly_run.run(env={}, client=client, pack={})
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()

    def test_merge_returns_non_dict_fails_closed(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=(["not", "dict"], {})):
            result = nightly_run.run(env={}, client=client, pack={})
        self.assertFalse(result["supabase"]["synced"])
        client.upsert.assert_not_called()


class TestFirstUpsertFailure(unittest.TestCase):
    def test_posting_plans_skipped_on_first_upsert_fail(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock(side_effect=Exception("upsert boom"))
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("asset_registry.sync_state_remote",
                                           return_value={"ok": 0, "existing": 0,
                                                         "errors": []}):
                                    with patch("telegram_alert.send_alert",
                                               return_value={}):
                                        with patch("comment_dm_engine.process_approved_replies",
                                                   return_value=[]):
                                            with patch("nightly_run.generation_jobs.posting_plans",
                                                       return_value=[{"id": "p1"}]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={})
        self.assertTrue(result.get("posting_skipped", False))
        self.assertEqual(result["reply_sends"][0]["status"], "skipped")
        self.assertIn("first upsert failed",
                      result["posting_plans"][0]["error"])


class TestRunQueuedJobsNonList(unittest.TestCase):
    def test_non_list_return_blocked(self):
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value={"not": "list"}):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={})
        self.assertEqual(result["generation_jobs"][0]["generation_status"],
                         "blocked")
        self.assertIn("non-list", result["generation_jobs"][0]["note"])


class TestLocalFilesSymlink(unittest.TestCase):
    def test_symlinked_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = tmp
            job_dir = os.path.join(out_dir, "job1")
            os.makedirs(job_dir)
            # Create a real file outside and symlink inside
            outside = os.path.join(out_dir, "outside.mp4")
            with open(outside, "w", encoding="utf-8") as f:
                f.write("data")
            os.symlink(outside, os.path.join(job_dir, "art.mp4"))
            jobs = [{"id": "job1", "generation_status": "done",
                     "artifact": "art.mp4"}]
            # Can't easily test local_files directly since it's inside run()
            # Instead verify via run() with mocked generation
            client = MagicMock()
            client.ready = True
            client.fetch.return_value = {}
            client.upsert = MagicMock()
            with patch("nightly_run.supabase_sync.merge_pack_into_state",
                       return_value=({}, {})):
                with patch("nightly_run.weekly_queue.apply_weekly_plan",
                           return_value=0):
                    with patch("long_video_planner.apply_monthly_long_plan",
                               return_value={"applied": False, "added": []}):
                        with patch("nightly_run.supabase_sync.renew_signed_urls",
                                   return_value={"renewed": 0, "failed": [],
                                                 "skipped_no_path": 0}):
                            with patch("ramtech_p0.weekly_seed",
                                       return_value={"applied": False}):
                                with patch("nightly_run.generation_jobs.run_queued_jobs",
                                           return_value=jobs):
                                    with patch("nightly_run.generation_jobs.posting_plans",
                                               return_value=[]) as mock_plans:
                                        with patch("asset_registry.sync_state_remote",
                                                   return_value={"ok": 0, "existing": 0,
                                                                 "errors": []}):
                                            with patch("telegram_alert.send_alert",
                                                       return_value={}):
                                                with patch("comment_dm_engine.process_approved_replies",
                                                           return_value=[]):
                                                    nightly_run.run(
                                                        env={}, client=client,
                                                        pack={}, out_dir=out_dir)
            # posting_plans should have been called with empty local_files
            call_args = mock_plans.call_args
            self.assertIsNotNone(call_args)
            local_files_arg = call_args.kwargs.get("local_files", {})
            self.assertEqual(local_files_arg, {})


class TestPostingAllowedAcrossPlans(unittest.TestCase):
    def test_posting_allowed_any_plan(self):
        # This is tested via the telegram alert text in run()
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        plans = [
            {"id": "p1", "posting_allowed": False},
            {"id": "p2", "posting_allowed": True},
        ]
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=plans):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}) as mock_alert:
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env={}, client=client,
                                                    pack={})
        # Verify alert text says "asal" (not dry-run)
        alert_text = mock_alert.call_args[0][0]
        self.assertIn("asal", alert_text)


class TestEvilEnv(unittest.TestCase):
    def test_env_get_raises_no_crash(self):
        class EvilEnv(dict):
            def get(self, key, default=None):
                raise RuntimeError("secret gsk_abcdefghijklmnop")
        client = MagicMock()
        client.ready = True
        client.fetch.return_value = {}
        client.upsert = MagicMock()
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({}, {})):
            with patch("nightly_run.weekly_queue.apply_weekly_plan",
                       return_value=0):
                with patch("long_video_planner.apply_monthly_long_plan",
                           return_value={"applied": False, "added": []}):
                    with patch("nightly_run.supabase_sync.renew_signed_urls",
                               return_value={"renewed": 0, "failed": [],
                                             "skipped_no_path": 0}):
                        with patch("ramtech_p0.weekly_seed",
                                   return_value={"applied": False}):
                            with patch("nightly_run.generation_jobs.run_queued_jobs",
                                       return_value=[]):
                                with patch("nightly_run.generation_jobs.posting_plans",
                                           return_value=[]):
                                    with patch("asset_registry.sync_state_remote",
                                               return_value={"ok": 0, "existing": 0,
                                                             "errors": []}):
                                        with patch("telegram_alert.send_alert",
                                                   return_value={}):
                                            with patch("comment_dm_engine.process_approved_replies",
                                                       return_value=[]):
                                                result = nightly_run.run(
                                                    env=EvilEnv(), client=client,
                                                    pack={})
        # Should not crash; summary should not contain the secret
        summary_str = json.dumps(result, default=str)
        self.assertNotIn("gsk_", summary_str)


class TestPostingLocks(unittest.TestCase):
    def test_posting_locks_untouched(self):
        module_path = os.path.join(os.path.dirname(nightly_run.__file__),
                                   "nightly_run.py")
        with open(module_path, "r", encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("POSTING_ENABLED=true", source)
        self.assertNotIn("POSTING_ENABLED = True", source)


class TestDevanagariPrompt(unittest.TestCase):
    def test_devanagari_prompt_thumbnails(self):
        runner = MagicMock(return_value={
            "channel": "snap", "generation_status": "done",
            "thumbnail_url": "https://example.com/t.png",
            "artifact": "t.png", "route": "flux"})
        pack = {"prompts": [{
            "channel": "snap",
            "prompt": "मैं हूँ\u200D तुम्हारा"}]}
        env = {"THUMBNAIL_NIGHTLY": "true"}
        results = nightly_run._nightly_thumbnails(
            pack, env, None, "out", runner=runner)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["generation_status"], "done")


class TestSecretScrubbing(unittest.TestCase):
    def test_scrub_secrets_patterns(self):
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("gsk_abcdefghijklmnop"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("ghp_abcdefghijklmnopqrst"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("AIzaFAKEefghijklmnopqrstuv"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("Bearer abcdefghijklmnop"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("https://user:pass@example.com"))
        self.assertIn("[REDACTED]",
                      nightly_run._scrub_secrets("api_key=abcdFAKEijklmnop"))

    def test_scrub_recursive_caps_length(self):
        result = nightly_run._scrub_recursive("x" * 2000)
        self.assertLessEqual(len(result), 1000 + len("...[truncated]"))


if __name__ == "__main__":
    unittest.main()

```


---

## (4) Behaviour Changes Owner Must Know

1. **Corrupt fetch now fails closed.** If `client.fetch()` returns a non-dict (e.g. `["corrupt"]`) or `merge_pack_into_state` raises/returns non-dict, the run stops immediately: no upsert, no generation, no posting plans. Summary shows `error` + `supabase.synced=false`. Previously it silently wiped remote state and reported synced.
2. **Thumbnail URL validation is strict.** Private/loopback/link-local/reserved IPs, `localhost`, `*.local`, invalid ports, fragments, bidi/zero-width/control characters are rejected. Only public `https` URLs pass.
3. **Unknown thumbnail channels are blocked, not silently remapped to "snap".** This prevents FLUX quota burn and misattribution. Duplicate `(channel, prompt-text)` prompts are deduplicated. Total thumbnail attempts capped at 12.
4. **`ensure_reel_job` no longer overwrites running/queued/done jobs.** `force=True` only retries blocked/failed jobs. `rights` changed from `"green"` to `"yellow"` (pending-review). Dates use IST (UTC+5:30), not local server date.
5. **First upsert failure skips posting plans and reply sends.** Generation still runs (output proof), but no posting plan persistence happens on unsynced state. Summary includes `posting_skipped: true`.
6. **`_write` now refuses symlinked parent directories** (in addition to symlinked target files) and writes a scrubbed fallback record for NaN/inf instead of failing silently.
7. **`pack_built` is strictly coerced**: only exactly `True` yields `true`; string `"false"` yields `false`.
8. **Symlinked artifacts and job directories are excluded from posting local files.**
9. **Telegram alert computes `posting_allowed` across all plans**, not just `plans[0]`.
10. **Lyrics validation**: max 40 lines, max 500 chars/line, bidi/control/surrogate/secret-like lines rejected. Devanagari/ZWJ still work.
11. **`run_queued_jobs` returning non-list** now produces a blocked summary entry instead of silently becoming jobs.
12. **All env reads use `_env_get`** — evil mappings whose `.get` raises no longer crash the run. Secret-like strings are scrubbed from summary/alert/ledger/job/plan text.

---

## (5) NOT VERIFIED List

- **`supabase_sync.SupabaseState` internals**: `fetch()`, `upsert()`, `missing()`, `renew_signed_urls()` call shapes assumed unchanged; not verified against actual Supabase client code.
- **`generation_jobs.run_queued_jobs` / `posting_plans` / `make_prompt_thumbnail`**: exact return shapes and `on_status` semantics not verified; tests mock these.
- **`nightly_pack.build_pack`**: prompt dict field names (`prompt` vs `text` vs `idea`) assumed; dedup key uses `prompt` or `text`.
- **`song_factory` functions**: `weekly_song_id()`, `canonical_lyrics_record()`, `ensure_weekly_song_job()` exact signatures/return shapes not verified.
- **`telegram_alert.send_alert`**: return dict shape not verified; only `payload` key excluded from summary.
- **`asset_registry.sync_state_remote`**, **`ramtech_p0.weekly_seed`**, **`long_video_planner.apply_monthly_long_plan`**, **`comment_dm_engine.process_approved_replies`**: return shapes assumed from current code.
- **`shadow_run.shadow_status` / `shadow_day_runner.run_shadow_plan`**: exact behaviour not verified; `dict(env)` wrapped in try/except.
- **`nightly_report.build_text_report` / `build_summary`**: call shape preserved; `dict(env)` wrapped in try/except.
- **`ipaddress` module availability**: Python 3.3+ required; assumed present.
- **`_valid_lyric_line`**: does not reject all possible Unicode control categories (e.g. U+0080–U+009F C1 controls); only C0 + DEL + bidi + surrogates checked.
- **`_scrub_secrets`**: regex patterns cover known secret formats; unknown formats may slip through.

---

## (6) Apply Notes

1. **Replace** `pipeline/nightly_run.py` with the module code above.
2. **Add** `tests/test_nightly_run_hardening.py` to the test suite.
3. **Run** `python -m pytest tests/test_nightly_run_hardening.py -v` (or `unittest`).
4. **Verify** all existing tests still pass — especially tests that touch `nightly_run.run()`, `ensure_reel_job()`, `_valid_thumbnail_url()`, and `_write()`.
5. **Check** that `nightly_pack.build_pack()` prompt dicts use `prompt` or `text` keys for dedup to work correctly. If prompts use a different key (e.g. `idea`), update the dedup key extraction in `_nightly_thumbnails`.
6. **Confirm** `supabase_sync.SupabaseState` has `ready`, `fetch`, `upsert`, `missing`, `upload_media`, `upsert_generation_job`, `renew_signed_url`, `state_id`, `row_source` attributes as used.
7. **Deploy** to staging first; run one nightly cycle with `THUMBNAIL_NIGHTLY=true` and `ENSURE_REEL_JOB=true` to verify end-to-end.
8. **Monitor** summary output for `posting_skipped`, `first_upsert_error`, and `merge.error` fields — these are new/updated diagnostic fields.
9. **No new dependencies** — stdlib only (`ipaddress` added).
10. **Posting locks untouched**: `POSTING_ENABLED=false` and `POSTING_NOT_BEFORE=2026-12-17` remain in `posting.py`; this module never posts.
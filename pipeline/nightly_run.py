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
import datetime
import os
import re
import sys
import tempfile
import ipaddress
import time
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
    re.compile(r'sk-[A-Za-z0-9_-]{12,}'),
    re.compile(r'github_pat_[A-Za-z0-9_]{20,}'),
    re.compile(r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b'),
]



def _approved_pm():
    """Approved photo provider/model suchi (gen_images ek sach)."""
    try:
        import gen_images as _gi
        return set(_gi.APPROVED_PROVIDER_MODELS)
    except Exception:
        return {("cloudflare-workers-ai", "flux-2-klein-4b")}

def _proof_list_verified(proof):
    """Gate wali hi kasauti, ek jagah: per-line ready proof,
    approved provider/model, sha256 + prompt_sha256 bandhe."""
    if not isinstance(proof, list) or not proof:
        return False
    for index, item in enumerate(proof):
        if (not isinstance(item, dict)
                or isinstance(item.get("line_id"), bool)
                or item.get("line_id") != index
                or item.get("status") != "ready"
                or (item.get("provider"), item.get("model")) not in (
                    _approved_pm()
                    | {("asal-before-after", "asal-photo")})
                or not re.fullmatch(r"[a-fA-F0-9]{64}",
                                    str(item.get("sha256") or ""))
                or not re.fullmatch(r"[a-fA-F0-9]{64}",
                                    str(item.get("prompt_sha256")
                                        or ""))):
            return False
    return True


def _item_photo_proof_verified(item):
    """State item ka proof: photo_proof, warna manifest/editing
    proof se wahi kasauti (carry/seed ke liye)."""
    if not isinstance(item, dict):
        return False
    for key in ("photo_proof", "photo_manifest",
                "editing_photo_proof"):
        if _proof_list_verified(item.get(key)):
            return True
    return False


def _env_flag(env, key):
    """Ek flag parser (A54): 1/true/yes/on sab jagah ek matlab.
    Pehle seed 'on' nahi manta tha, gate manta tha — pakka fail."""
    return str(_env_get(env, key) or "").strip().lower() in (
        "1", "true", "yes", "on")


def _scrub_secrets(text):
    """Replace known secret patterns with [REDACTED]."""
    if not isinstance(text, str):
        return text
    result = text
    for pat in _SECRET_PATTERNS:
        result = pat.sub('[REDACTED]', result)
    return result


def _err_wajah(e):
    """A59: type-only wajah band — scrubbed message + wajah-code."""
    msg = _scrub_secrets(str(e or ""))[:240]
    return {"error": f"{type(e).__name__}: {msg}" if msg
            else type(e).__name__,
            "reason_code": "EXCEPTION_" + type(e).__name__.upper()}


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


_TRANSIENT_UPSERT_RE = re.compile(
    r"(?:\b(?:408|429|500|502|503|504)\b|timeout|timed out|"
    r"connection reset|connection aborted|temporar(?:y|ily)|"
    r"service unavailable|bad gateway)", re.I)


def _transient_upsert_error(error):
    """Whether a state write may safely be retried.

    SupabaseConflictError already has its own fetch/rebase/CAS loop;
    retrying it here could hide a real concurrent-write conflict.  Other
    validation/auth errors are likewise terminal.  Only short-lived HTTP or
    transport failures get another attempt.
    """
    if isinstance(error, supabase_sync.SupabaseConflictError):
        return False
    return bool(_TRANSIENT_UPSERT_RE.search(str(error or "")))


def _upsert_with_retry(client, state, attempts=3, sleep=time.sleep):
    """Persist state with bounded retry for transient Supabase failures.

    Returns the normal upsert result plus attempt metadata.  On final or
    terminal failure it re-raises the original error, so callers keep their
    fail-closed behaviour and summary reason.
    """
    max_attempts = max(1, min(int(attempts or 1), 3))
    for attempt in range(1, max_attempts + 1):
        try:
            result = client.upsert(state)
            return result, {"attempts": attempt, "retried": attempt - 1}
        except Exception as error:  # noqa: BLE001
            if attempt >= max_attempts or not _transient_upsert_error(error):
                raise
            # Small bounded backoff; no hidden infinite wait in the nightly.
            sleep(min(2 ** (attempt - 1), 2))


def _ramtech_weekly_seed_summary(result):
    """Normalize ramtech_p0.weekly_seed's documented list-of-IDs result."""
    if isinstance(result, dict):
        return result
    if isinstance(result, list) and all(
            isinstance(job_id, str) and job_id.strip()
            for job_id in result):
        return {
            "status": "seeded" if result else "no_new_ideas",
            "seeded_count": len(result),
            "job_ids": result,
        }
    return {"error": "unexpected weekly_seed return",
            "return_type": type(result).__name__}


def _valid_lyric_line(line):
    """Reject control/bidi/surrogate/secret-like; allow Devanagari/ZWJ."""
    if not isinstance(line, str):
        return False
    for ch in line:
        cp = ord(ch)
        if cp < 0x20 or 0x7f <= cp <= 0x9f:  # C0 + DEL + C1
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
    MAX_THUMBNAIL_ATTEMPTS = 3  # audit 19 Dec: proof quota pehle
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
        # Batch22 vs real code: dynamic_prompt_engine result key
        # "prompt" hai; make_prompt_thumbnail topic/hook_line/
        # image_prompt padhta hai.  Blocked prompt (sirf topic/
        # status, prompt khaali) par runner/FLUX quota nahi jalega.
        if pr.get("status") == "blocked" or not (
                pr.get("prompt") or pr.get("image_prompt")
                or pr.get("hook_line") or pr.get("topic")
                or pr.get("text")):
            results.append({"channel": channel,
                            "generation_status": "blocked",
                            "route": "", "note": "prompt blocked/empty",
                            "artifact": "", "thumbnail_url": ""})
            continue
        prompt_text = (pr.get("prompt") or pr.get("image_prompt")
                       or pr.get("hook_line") or pr.get("topic")
                       or pr.get("text") or "")
        key = (str(channel), str(prompt_text))
        if key in seen:
            # Copy validated thumbnail_url from first occurrence
            prev = seen_results.get(key)
            if prev and prev.get("thumbnail_url"):
                pr["thumbnail_url"] = prev["thumbnail_url"]
            continue
        seen.add(key)
        # Run #51: Snap thumbnail ka FLUX bg bhi wahi Cloudflare
        # neurons pool hai -- quota khatm par 12 attempt tak wahi
        # 429 jalana band, saaf waiting note. RamTech/FrameWala
        # brand-rang local hai, woh chalega.
        if channel == "snap" and not str(
                _env_get(env, "AGNES_API_KEY") or "").strip():
            _qw = _cloudflare_quota_wajah(env)
            if _qw:
                r = {"channel": channel,
                     "generation_status": "WAITING_FOR_FREE_QUOTA",
                     "route": "",
                     "note": ("Cloudflare quota khatm -- Snap "
                              "thumbnail FLUX bg roka, reset "
                              + _cf_quota_reset_text()
                              + f". Preflight: {_qw}"),
                     "artifact": "", "thumbnail_url": ""}
                seen_results[key] = r
                results.append(r)
                continue
        attempts += 1
        thumb_dir = os.path.join(out_dir, "thumbnails", channel)
        try:
            r = runner(pr, thumb_dir, env=env, uploader=uploader)
        except Exception as e:  # noqa: BLE001
            r = {"channel": channel, "generation_status": "blocked",
                 "route": "", "note": "thumbnail fail: " + _err_wajah(e)["error"],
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
    # Batch22: integer/hex IP forms (2130706433, 0x7f000001,
    # 0177.0.0.1) ipaddress nahi pakadta.
    if re.fullmatch(r"[0-9]+", host) or re.fullmatch(
            r"0[xX][0-9a-fA-F]+", host):
        return False
    if all(part.isdigit() or re.fullmatch(r"0[xX][0-9a-fA-F]+", part)
           for part in host.split(".")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass  # hostname, not an IP  # C49:PARSE-GUARD
    else:
        if ip.is_private or ip.is_loopback or ip.is_link_local or \
           ip.is_reserved or ip.is_multicast:
            return False
    return True


# Purani di hui shayari istemal ho chuki hai — test-reel seed mein
# dobara NAHI chalegi (16 Dec 13:11). Topic din-wise ghumta hai,
# seen-ledger weekly_queue.used_topic_keys mein hai.


SONG_LYRICS = ["Abhi shok ke liye likhta hu",
               "Kabhi jarurat ban jayegi",
               "Aaj lafzon mein bayaan karta hoon,",
               "Kal yehi mohabbat ban jayegi"]

# Run #61: manual dispatch par LLM lyrics JSON/line format fail ya
# attempt exhausted hone se weekly gaana seed hi nahi hota tha, aur
# proof gate hamesha "song video package not reviewable" deta tha.
# Yeh original Devanagari lines ka fallback bank hai (koi artist copy
# nahi) — hafte ke hisaab se group badalta hai, purani lines avoid.
# Input-pipe (28 Dec): fallback lines pehle 57-59 shabd, line
# 9 shabd tak thi — LLM gate (max 7/line, kul 52) se dheeli,
# rescue gaana hi ghana input lekar mumbling ki taraf jaata
# tha. Ab fallback bhi wahi kasauti: har line <=7, kul <=52.
_WEEKLY_FALLBACK_LYRIC_GROUPS = (
    ("सपनों की राहों पर चलना है",
     "हर मुश्किल से आगे बढ़ना है",
     "दिल में उम्मीद की लौ है",
     "अंधेरे में भी वह रोशन है",
     "गिरकर भी उठना सीखा है",
     "हर ज़ख़्म से जीना सीखा है",
     "आज की मेहनत पहचान बनेगी",
     "सच्चे मन से शान मिलेगी"),
    ("नई सुबह की किरण आई है",
     "मन के अंधेरों में उजाला है",
     "रास्ते कठिन हैं हौसला रखो",
     "चलते रहने से पल मुड़ेगा",
     "हाथ में हुनर आँखों में सपना",
     "अपने कदमों से अपना बनाना है",
     "धीरे धीरे मंज़िल मिलेगी",
     "सब्र रखो मुश्किल पिघलेगी"),
    ("बीते कल को यादों में रहने दो",
     "आज के पल को गले लगाओ",
     "जो मिला उसमें खुशियाँ ढूँढो",
     "जो नहीं मिला मेहनत करो",
     "प्यार से बड़ा रिश्ता नहीं",
     "सच्चा साथ कभी नहीं छूटता",
     "मुस्कुराहट भी एक दुआ है",
     "छोटी खुशी से ज़िंदगी सजती है"),
    ("नदी की धारा सी बहना है",
     "पत्थरों से टकराकर गाना है",
     "आँधी आए दीया ना बुझने दो",
     "भीतर का सूरज ना खोना",
     "हर सुबह नया वादा लाती है",
     "थोड़ी उम्मीद दिल जगाती है",
     "अपने काम से पहचान बनाओ",
     "सच्चाई के रास्ते चलते जाओ"),
)
_WEEKLY_FALLBACK_TITLES = ("नई सुबह की राह", "उम्मीद का सफर",
                           "हौसले की धूप", "अपनी पहचान")


def _weekly_fallback_lyrics(week_id, used_lines):
    """Original Devanagari fallback (week ke hisaab se badalta hai)."""
    import hashlib
    norm = song_factory._norm_lyric_lines if "song_factory" in globals() else None
    if norm is None:
        import song_factory as _sf
        norm = _sf._norm_lyric_lines
    used = {str(x).strip().lower() for x in (used_lines or ())}

    def _unused(lines):
        return [ln for ln in lines if norm([ln])[0] not in used]

    seed = int(hashlib.sha256(str(week_id).encode("utf-8"))
               .hexdigest()[:8], 16)
    groups = list(_WEEKLY_FALLBACK_LYRIC_GROUPS)
    start = seed % len(groups)
    for off in range(len(groups)):
        g = groups[(start + off) % len(groups)]
        cand = _unused(g)
        if len(cand) >= 6:
            return (cand[:6],
                    _WEEKLY_FALLBACK_TITLES[(start + off)
                    % len(_WEEKLY_FALLBACK_TITLES)])
    flat = _unused([ln for g in groups for ln in g])
    if len(flat) >= 6:
        return flat[:6], _WEEKLY_FALLBACK_TITLES[start
                                                % len(_WEEKLY_FALLBACK_TITLES)]
    g = list(groups[start])
    return g[:6], _WEEKLY_FALLBACK_TITLES[start
                                      % len(_WEEKLY_FALLBACK_TITLES)]


def _phase5_status(new_status, env):
    """Naye status DB schema migration (Rishabh SQL kadam) ke baad hi;
    tab tak flag-off par purana safe status + asal wajah alag field mein."""
    if str(_env_get(env, "PHASE5_NEW_STATUSES") or ""
           ).strip().lower() != "false":
        return new_status
    return {"WAITING_FOR_LYRICS": "waiting",
            "WAITING_FOR_VOCAL_REVIEW": "waiting",
            "WAITING_FOR_LYRIC_ALIGNMENT": "waiting",
            "QA_FAILED": "blocked"}.get(new_status, new_status)


MAX_LYRICS_LINES = 40
MAX_LYRIC_LINE_LEN = 500


def _requeue_existing_weekly_song(state, week_id):
    """Current week ka existing adhoora song queued karo (lyrics state se).

    Run #61: dispatch par ACE_LYRICS khaali tha, song QA_FAILED pada tha,
    isliye run_queued_jobs use uthata hi nahi tha aur gate mein song
    row hi nahi aati thi. Purani koshish ke nishan (generation_error /
    retry_count) jaan-bujh kar rakhe jaate hain taaki novelty stale-skip
    uske purane fingerprints ko doosre channels ke liye rok na kare.
    """
    if not isinstance(state, dict) or not isinstance(week_id, str) \
            or not week_id:
        return None
    import song_factory
    entries = []
    seen = set()
    for coll in ("posts", "generation_jobs"):
        items = state.get(coll)
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict) or id(it) in seen:
                continue
            if str(it.get("id") or "") != week_id:
                continue
            seen.add(id(it))
            entries.append(it)
    if not entries:
        return None

    def _ready(it):
        st = str(it.get("generation_status") or "").strip().lower()
        if st not in ("done", "rendered"):
            return False
        return bool(it.get("approval_pending")) or (
            it.get("package_ready") is True
            and it.get("remote_verified") is True)

    if any(_ready(it) for it in entries):
        return {"seeded": False, "id": week_id, "status": "EXISTS",
                "requeued": False}
    statuses = {
        str(it.get("generation_status") or it.get("status") or "")
        .strip().lower() for it in entries}
    if statuses & {"queued", "running"}:
        return {"seeded": False, "id": week_id, "status": "EXISTS",
                "requeued": False}
    if statuses & {"waiting_for_free_quota", "waiting_for_free_gpu"}:
        return {"seeded": False, "id": week_id, "status": "WAITING",
                "requeued": False,
                "wajah": "quota/GPU ka intezaar — auto-resume dekhega"}
    has_lyrics = False
    for it in entries:
        if it.get("lyrics_record"):
            has_lyrics = True
            break
        try:
            if song_factory._existing_lyric_lines(it):
                has_lyrics = True
                break
        except Exception:
            pass  # C49:OPTIONAL-FEATURE
    if not has_lyrics:
        return None
    retryable = {"blocked", "failed", "qa_failed", "waiting",
                 "waiting_for_lyrics",
                 "done", "rendered", "waiting_for_vocal_review",
                 "waiting_for_lyric_alignment"}
    if not (statuses & retryable):
        return None
    retries = 0
    for it in entries:
        raw = it.get("song_manual_retries")
        if isinstance(raw, int) and not isinstance(raw, bool):
            retries = max(retries, raw)
    if retries >= 12:
        return {"seeded": False, "id": week_id,
                "status": "WAITING_FOR_OWNER_REVIEW", "requeued": False,
                "wajah": "weekly song manual retry seema (12) poori"}
    for it in entries:
        it["song_manual_retries"] = retries + 1
        raw_rc = it.get("retry_count")
        rc = raw_rc if isinstance(raw_rc, int) and not \
            isinstance(raw_rc, bool) and raw_rc >= 0 else 0
        it["retry_count"] = rc + 1
        it["generation_status"] = "queued"
        it["generation_lifecycle"] = "queued"
        if str(it.get("status") or "").strip().lower() not in (
                "idea", "script"):
            it["status"] = "MAKING"
        it["song_wait_status"] = ""
        it.pop("approval_pending", None)
        it["package_ready"] = False
        it["remote_verified"] = False
        it["preview_only"] = False
        it["upload_status"] = ""
        for _f in ("media_url", "video_url", "audio_url",
                   "artifact", "generation_artifact", "file",
                   "song_outputs"):
            it.pop(_f, None)
        it["generation_error"] = (
            "weekly song retry: previous attempt Approval-ready nahi thi "
            f"(manual retry {retries + 1}/12)")
    return {"seeded": True, "id": week_id, "status": "EXISTS",
            "requeued": True}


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
    # Run79b: ACE band/route galat ho toh seed se pehle saaf wajah,
    # gaana queued hokar run mein chup-chaap na atke.
    if str(_env_get(env, "ACE_ENABLED") or "").strip().lower() == "false":
        return {"seeded": False, "id": week_id, "status": "blocked",
                "wajah": "ACE_ENABLED=false kill-switch laga hai — gaana band"}
    _route = str(_env_get(env, "ACE_ROUTE") or "kaggle").strip().lower()
    if _route not in ("kaggle", "auto"):
        return {"seeded": False, "id": week_id, "status": "blocked",
                "wajah": f"ACE_ROUTE={_route!r} allowed nahi — sirf kaggle"}
    raw = _env_get(env, "ACE_LYRICS")
    lines = []
    if isinstance(raw, str) and raw.strip():
        raw_lines = [ln.strip() for ln in raw.replace("|", "\n").splitlines()
                     if ln.strip()]
        if len(raw_lines) > MAX_LYRICS_LINES:
            # Batch22: chup-chaap kaatna nahi — gaana adhoora
            # seed hone se blocked saaf behtar hai.
            return {"seeded": False, "id": week_id,
                    "status": "blocked",
                    "wajah": "lyrics lines zyada hain (max 40)"}
        for ln in raw_lines:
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
        try:
            _req = _requeue_existing_weekly_song(state, week_id)
        except Exception:
            _req = None
        if _req is not None:
            return _req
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
            lines, str(title),
            approved_word_map=(state.get("pronunciation_approved")
                               if isinstance(state, dict) else None))
    except Exception as e:  # noqa: BLE001
        return {"seeded": False, "id": week_id, "status": "blocked",
                "wajah": ("canonical lyrics fail: " + _err_wajah(e)["error"])[:300]}
    if record.get("status") == "needs-pronunciation-review":
        return {"seeded": False, "id": week_id,
                "status": _phase5_status("WAITING_FOR_LYRICS", env),
                "song_wait_status": "WAITING_FOR_LYRICS",
                "wajah": "pronunciation review baaki hai — gaana seed "
                         "nahi; anjaan shabd: "
                         + ", ".join(record.get("unknown_words") or [])
                         + " — app mein pronunciation_approved bharo",
                "unknown_words": record.get("unknown_words") or []}
    # Guarantee2-A: ye raasta sirf manual dispatch (ENSURE_REEL_JOB
    # + owner ke ACE_LYRICS) hai — kharab frozen lyrics owner khud
    # badal sakta hai, done/ready gaana phir bhi overwrite nahi.
    result = song_factory.ensure_weekly_song_job(
        state, record, replace_frozen=True)
    # 29 Dec: user-diya gaana 6/36 cap se katega nahi — section plan
    # job par record, taaki bada gaana bhi poora ek generation mein
    # section structure ke saath jaye (stitch nahi, gate wahi).
    # Plan record fail ho toh chup-chaap gayab nahi (except:pass
    # jad thi) — wajah job par record, gaana seed phir bhi chalega
    # kyunki plan sirf structure-record hai, gate nahi.
    try:
        import song_permanent as _sp
        _plan = _sp.lyrics_plan(lines, source="user")
    except Exception as _pe:
        _plan = {"error": "lyrics_plan fail: "
                 f"{type(_pe).__name__}: {_pe}"[:300]}
    for _coll in ("posts", "generation_jobs"):
        for _item in state.get(_coll, []) or []:
            if isinstance(_item, dict) and _item.get("id") == week_id:
                _item["lyrics_plan"] = _plan
    if (not result.get("seeded")
            and result.get("status") == "EXISTS"):
        # Phase5 par WAITING_FOR_VOCAL_REVIEW/QA_FAILED ko
        # ensure_weekly_song_job EXISTS bolta hai; dispatch par
        # adhoora song queued karo taaki proof run mein chale.
        try:
            _rq = _requeue_existing_weekly_song(state, week_id)
        except Exception:
            _rq = None
        if isinstance(_rq, dict) and _rq.get("requeued") is True:
            result = {"seeded": True, "status": "EXISTS",
                      "job": result.get("job")}
    out = {"seeded": bool(result.get("seeded")), "id": week_id,
           "status": result.get("status")}
    if result.get("status") == "CONFLICT":
        out["wajah"] = "is hafte ka gaana alag lyrics se pehle se hai — overwrite band"
    elif not out["seeded"]:
        out["wajah"] = "is hafte ka gaana pehle se queued/done hai"
    return out


SONG_BUFFER_MAX_ATTEMPTS = 3


def ensure_weekly_song_buffer(state, env, moment=None):
    """Create one original song ahead of Saturday and resume bounded waits."""
    if not isinstance(env, collections.abc.Mapping) or \
            _env_get(env, "WEEKLY_QUEUE_ENABLED") != "true":
        return {"seeded": False, "status": "disabled"}
    if not isinstance(state, dict):
        return {"seeded": False, "status": "blocked",
                "wajah": "invalid state"}
    if str(_env_get(env, "ACE_LYRICS") or "").strip():
        return {"seeded": False, "status": "manual lyrics supplied"}

    import song_factory

    if moment is None:
        now = datetime.datetime.now(song_factory.IST)
    elif isinstance(moment, datetime.datetime):
        now = moment
        if now.tzinfo is None:
            now = now.replace(tzinfo=datetime.timezone.utc)
        now = now.astimezone(song_factory.IST)
    elif isinstance(moment, datetime.date):
        now = datetime.datetime.combine(
            moment, datetime.time.min, tzinfo=song_factory.IST)
    else:
        return {"seeded": False, "status": "blocked",
                "wajah": "moment must be a date or datetime"}

    current_id = song_factory.weekly_song_id(now)
    current_week = f"{now.isocalendar()[0]}-W{now.isocalendar()[1]:02d}"

    def _entries(week_id, week_key):
        found = []
        seen = set()
        for container in ("generation_jobs", "posts"):
            items = state.get(container, [])
            if not isinstance(items, list):
                return None
            for item in items:
                if not isinstance(item, dict):
                    continue
                is_song = (item.get("id") == week_id or
                           (item.get("week_key") == week_key
                            and (item.get("kind") == "song_master"
                                 or item.get("reel_kind") == "song"
                                 or item.get("generation_kind") in
                                 ("song_reel", "song_video"))))
                if is_song and id(item) not in seen:
                    found.append(item)
                    seen.add(id(item))
        return found

    def _requeue(entries, week_id):
        statuses = [
            str(item.get("generation_status") or item.get("status") or "")
            .strip().lower() for item in entries
        ]
        wait_statuses = {
            "waiting_for_free_quota", "waiting_for_free_gpu",
            "waiting_for_vocal_review", "waiting_for_lyric_alignment",
        }
        waiting = next((status for status in statuses
                        if status in wait_statuses), "")
        if not waiting:
            return None

        # Run #51 jad: quota/GPU wait infrastructure ka intezaar
        # hai, gaane ki koshish nahi -- har pre-reset run requeue
        # par song_buffer_attempts badh jata tha aur 3 par gaana
        # owner-review mein atak jata, reset se pehle hi. Quota/
        # GPU requeue attempts nahi khayega, exhausted nahi hoga;
        # quota ab bhi khatm ho toh quota-stop use phir WAITING
        # karega saaf wajah ke saath.
        _infra_wait = waiting in ("waiting_for_free_quota",
                                  "waiting_for_free_gpu")
        if waiting in ("waiting_for_vocal_review",
                       "waiting_for_lyric_alignment"):
            attempts = max(
                (item.get("vocal_attempts")
                 if isinstance(item.get("vocal_attempts"), int)
                 and not isinstance(item.get("vocal_attempts"), bool)
                 else 1) for item in entries)
        else:
            attempts = max(
                (item.get("song_buffer_attempts")
                 if isinstance(item.get("song_buffer_attempts"), int)
                 and not isinstance(item.get("song_buffer_attempts"), bool)
                 else 1) for item in entries)
        if _infra_wait:
            _since_raw = [str(item.get("waiting_since") or "")
                          for item in entries
                          if item.get("waiting_since")]
            _too_long = False
            for _raw in _since_raw:
                try:
                    _since = datetime.datetime.fromisoformat(
                        _raw.replace("Z", "+00:00"))
                    if _since.tzinfo is None:
                        _since = _since.replace(
                            tzinfo=datetime.timezone.utc)
                except ValueError:
                    continue
                if (now - _since).total_seconds() > 7 * 86400:
                    _too_long = True
            if _too_long:
                # Guarantee2-C: 7 din quota wait par owner-review
                # hamesha ki bandish thi — quota khulne ke baad bhi
                # gaana kabhi uthta nahi tha. Ab cycle reset karke
                # requeue: quota gate asal haal phir parkhega, khula
                # ho toh gaana chalega, band ho toh WAITING sach
                # wajah ke saath wapas aayega. Umr wajah mein sach.
                for item in entries:
                    item["generation_status"] = "queued"
                    item["status"] = "queued"
                    item["song_wait_status"] = ""
                    item["song_buffer_exhausted"] = False
                    _cyc = item.get("song_buffer_cycles")
                    item["song_buffer_cycles"] = (
                        _cyc + 1 if isinstance(_cyc, int)
                        and not isinstance(_cyc, bool) and _cyc >= 0
                        else 1)
                    item["waiting_since"] = now.astimezone(
                        datetime.timezone.utc).isoformat(
                        timespec="seconds")
                    item["generation_error"] = (
                        "quota/GPU wait 7 din se zyada tha — naya "
                        "cycle, quota gate phir parkhega")
                return {"seeded": False, "id": week_id,
                        "status": "REQUEUED",
                        "attempts": attempts, "cycle_reset": True,
                        "wajah": "quota/GPU wait 7 din se zyada — "
                                 "naya cycle requeue, quota gate "
                                 "asal haal parkhega"}
        # 28 Dec guarantee chunk A takraav: vocal cycle 3 fail par
        # generation_jobs naya cycle shuru karne ko taiyaar tha
        # (vocal_attempts>=3 -> reset), par buffer yahin attempts
        # >=3 par owner-review band kar deta tha — naya cycle kabhi
        # shuru hi nahi hota tha. Vocal/alignment wait par 3 =
        # cycle khatm, owner-review nahi: requeue karke naya cycle
        # shuru karo (attempts reset, cycle ginati sach ke liye).
        _vocal_wait = waiting in ("waiting_for_vocal_review",
                                  "waiting_for_lyric_alignment")
        _cycle_reset = _vocal_wait and attempts >= SONG_BUFFER_MAX_ATTEMPTS
        if not _infra_wait and not _vocal_wait \
                and attempts >= SONG_BUFFER_MAX_ATTEMPTS:
            for item in entries:
                item["song_buffer_exhausted"] = True
                item["generation_error"] = (
                    str(item.get("generation_error") or "")[:220]
                    + " — 3 song attempts reached; owner review required"
                ).strip(" —")
            return {"seeded": False, "id": week_id,
                    "status": "WAITING_FOR_OWNER_REVIEW",
                    "attempts": attempts,
                    "wajah": "3 song attempts reached; owner review required"}

        next_attempt = attempts + 1
        for item in entries:
            item["generation_status"] = "queued"
            item["status"] = "queued"
            item["song_wait_status"] = ""
            if _cycle_reset:
                item["vocal_attempts"] = 0
                _cyc = item.get("song_buffer_cycles")
                item["song_buffer_cycles"] = (
                    _cyc + 1 if isinstance(_cyc, int)
                    and not isinstance(_cyc, bool) and _cyc >= 0
                    else 1)
                item["generation_error"] = (
                    "vocal cycle khatm (3 koshish) — naya cycle "
                    "badli recipe se shuru")
            if not _infra_wait:
                item.pop("waiting_since", None)
            # Infra wait par waiting_since preserve: quota-stop
            # phir WAITING kare toh auto-resume ka reset-boundary
            # hisaab asal samay se chale, har run refresh na ho.
            if waiting not in ("waiting_for_vocal_review",
                               "waiting_for_lyric_alignment",
                               "waiting_for_free_quota",
                               "waiting_for_free_gpu"):
                item["song_buffer_attempts"] = next_attempt
            item["song_buffer_exhausted"] = False
        return {"seeded": False, "id": week_id, "status": "REQUEUED",
                "attempts": (attempts if _infra_wait
                             else 0 if _cycle_reset else next_attempt),
                **({"cycle_reset": True,
                    "wajah": "vocal cycle reset — naya cycle shuru"}
                   if _cycle_reset else {})}


    def _requeue_blocked(entries, week_id):
        """Guarantee2-C: blocked/failed/QA-fail weekly gaana agle
        IST din badli cycle se requeue — pehle owner-review mein
        hamesha atka rehta tha (photo/derivative/upload jad fix
        hone ke baad bhi gaana kabhi nahi uthta tha). Veto
        (rights-red/duplicate/legacy/corrupt/owner) ab bhi rukega;
        usi din dobara nahi (quota-loop band); 3 blocked par cycle
        reset + photo seed salt badla, owner-review nahi."""
        statuses = {
            str(item.get("generation_status")
                or item.get("status") or "").strip().lower()
            for item in entries}
        if not statuses & {"blocked", "failed", "qa_failed"}:
            return None
        _veto_words = ("rights red", "rights_red", "duplicate",
                       "legacy", "corrupt", "owner review",
                       "owner_review", "manual intervention")
        for item in entries:
            _err = str(item.get("generation_error")
                       or item.get("error") or "").lower()
            if (str(item.get("rights") or "").strip().lower()
                    == "red"
                    or any(item.get(f) for f in (
                        "legacy", "duplicate_of", "owner_review",
                        "manual_intervention"))
                    or any(w in _err for w in _veto_words)):
                return {"seeded": False, "id": week_id,
                        "status": "WAITING_FOR_OWNER_REVIEW",
                        "wajah": "weekly song blocked (veto: "
                                 "rights/duplicate/legacy/owner) — "
                                 "existing work preserved"}
        # Usi IST din blocked hua gaana aaj dobara nahi chalega.
        for item in entries:
            for _f in ("finished_at", "generated_at"):
                _raw = str(item.get(_f) or "")
                if not _raw:
                    continue
                try:
                    _dt = datetime.datetime.fromisoformat(
                        _raw.replace("Z", "+00:00"))
                    if _dt.tzinfo is None:
                        _dt = _dt.replace(
                            tzinfo=datetime.timezone.utc)
                except ValueError:
                    continue
                if _dt.astimezone(now.tzinfo).date() == now.date():
                    return {"seeded": False, "id": week_id,
                            "status": "BLOCKED_TODAY",
                            "wajah": "weekly song aaj hi blocked "
                                     "hua — agle din badli cycle "
                                     "se requeue hoga"}
                break
        attempts = max(
            (item.get("song_buffer_attempts")
             if isinstance(item.get("song_buffer_attempts"), int)
             and not isinstance(item.get("song_buffer_attempts"),
                                bool)
             else 1) for item in entries)
        _cycle_reset = attempts >= SONG_BUFFER_MAX_ATTEMPTS
        for item in entries:
            item["generation_status"] = "queued"
            item["status"] = "queued"
            item["song_wait_status"] = ""
            item["song_buffer_exhausted"] = False
            item.pop("waiting_since", None)
            item.pop("approval_pending", None)
            item["package_ready"] = False
            item["remote_verified"] = False
            item["preview_only"] = False
            _rc = item.get("retry_count")
            item["retry_count"] = (
                _rc + 1 if isinstance(_rc, int)
                and not isinstance(_rc, bool) and _rc >= 0 else 1)
            if _cycle_reset:
                _cyc = item.get("song_buffer_cycles")
                _cyc = (_cyc + 1 if isinstance(_cyc, int)
                        and not isinstance(_cyc, bool)
                        and _cyc >= 0 else 1)
                item["song_buffer_cycles"] = _cyc
                item["song_buffer_attempts"] = 1
                item["_photo_seed_salt"] = (
                    str(item.get("_photo_seed_salt") or "")
                    + f"|buffer-cycle-{_cyc}")
                item["generation_error"] = (
                    "blocked cycle khatm (3 koshish) — naya cycle "
                    "badle photo seed se shuru")
            else:
                item["song_buffer_attempts"] = attempts + 1
                item["generation_error"] = (
                    "blocked gaana agle din requeue — jad fix/"
                    "badli koshish se chalega")
        return {"seeded": False, "id": week_id,
                "status": "REQUEUED",
                "attempts": 1 if _cycle_reset else attempts + 1,
                **({"cycle_reset": True} if _cycle_reset else {}),
                "wajah": "blocked weekly song requeue (agle din, "
                         "badli cycle)"}

    # Existing work for this week takes precedence. A completed Saturday
    # song lets Sunday's run fill next week's cloud buffer.
    entries = _entries(current_id, current_week)
    if entries is None:
        return {"seeded": False, "id": current_id, "status": "blocked",
                "wajah": "posts/generation_jobs must be lists"}
    if entries:
        retry = _requeue(entries, current_id)
        if retry:
            return retry
        statuses = {
            str(item.get("generation_status") or item.get("status") or "")
            .strip().lower() for item in entries
        }
        waiting_for_lyrics = bool(statuses & {
            "waiting_for_lyrics", "waiting"})
        if not waiting_for_lyrics and now.weekday() != 6:
            if statuses & {"blocked", "failed", "qa_failed"}:
                _rb = _requeue_blocked(entries, current_id)
                if _rb:
                    return _rb
            return {"seeded": False, "id": current_id, "status": "EXISTS"}
        if waiting_for_lyrics:
            target = now
        else:
            target = now + datetime.timedelta(days=1)
    else:
        target = (now + datetime.timedelta(days=1)
                  if now.weekday() == 6 else now)

    target_week_id = song_factory.weekly_song_id(target)
    target_iso = target.isocalendar()
    target_week = f"{target_iso[0]}-W{target_iso[1]:02d}"
    target_monday = target.date() - datetime.timedelta(days=target.weekday())
    target_date = target_monday.isoformat()

    entries = _entries(target_week_id, target_week)
    if entries is None:
        return {"seeded": False, "id": target_week_id,
                "status": "blocked",
                "wajah": "posts/generation_jobs must be lists"}
    if entries:
        retry = _requeue(entries, target_week_id)
        if retry:
            return retry
        statuses = {
            str(item.get("generation_status") or item.get("status") or "")
            .strip().lower() for item in entries
        }
        if not statuses & {"waiting_for_lyrics", "waiting"}:
            if statuses & {"blocked", "failed", "qa_failed"}:
                _rb = _requeue_blocked(entries, target_week_id)
                if _rb:
                    return _rb
            return {"seeded": False, "id": target_week_id,
                    "status": "EXISTS"}

    attempts_map = state.get("weeklySongBufferAttempts")
    if attempts_map is None:
        attempts_map = {}
        state["weeklySongBufferAttempts"] = attempts_map
    if not isinstance(attempts_map, dict):
        return {"seeded": False, "id": target_week_id,
                "status": "blocked",
                "wajah": "weeklySongBufferAttempts must be a dict"}
    record_attempts = attempts_map.get(target_week_id, 0)
    if not isinstance(record_attempts, int) or isinstance(record_attempts, bool) \
            or record_attempts < 0:
        return {"seeded": False, "id": target_week_id,
                "status": "blocked",
                "wajah": "weekly song attempt counter malformed"}
    # Guarantee2-A/C: purani state mein attempts>=3 pada ho toh bhi
    # owner-review hamesha ki bandish nahi — neeche local original
    # fallback lyrics seed hongi, gaana seed hokar aage badhega.

    # Lyrics freeze (run #87 jad): is hafte ke lyrics pehle se tay
    # hon (asal lines maujood) toh LLM se nayi lyrics bana kar
    # overwrite bilkul band — input badla = score ki tulna bekaar.
    _frozen_items = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        _real = [str(x).strip()
                 for x in song_factory._existing_lyric_lines(item)
                 if isinstance(x, str) and x.strip()
                 and not x.strip().upper().startswith("SEED PENDING")]
        if _real:
            _frozen_items.append((item, _real))
    if _frozen_items:
        _fsha = ""
        for item, _real in _frozen_items:
            item["lyrics_frozen"] = True
            if not isinstance(item.get("lyrics_sha256"), str):
                try:
                    _frec = song_factory.canonical_lyrics_record(
                        _real, str(item.get("title") or "Gaana"))
                    _fsha = str(
                        _frec.get("display_lyrics_sha256") or "")
                except Exception:
                    _fsha = __import__("hashlib").sha256(
                        "\n".join(_real).encode("utf-8")).hexdigest()
                item["lyrics_sha256"] = _fsha
        for item, _real in _frozen_items:
            if str(item.get("generation_status") or "").lower() in (
                    "waiting_for_lyrics", "waiting", ""):
                item["generation_status"] = "queued"
                item["generation_lifecycle"] = "queued"
        return {"seeded": False, "id": target_week_id,
                "status": "queued", "lyrics_frozen": True,
                "lyrics_sha256": _fsha,
                "wajah": "is hafte ke lyrics pehle se tay hain — "
                         "LLM overwrite band"}

    def _failed(reason):
        count = record_attempts + 1
        # Fallback bhi fail ho toh cycle reset — owner-review
        # hamesha ki bandish nahi, LLM agle cycle phir try hoga.
        attempts_map[target_week_id] = (
            0 if count >= SONG_BUFFER_MAX_ATTEMPTS else count)
        return {"seeded": False, "id": target_week_id,
                "status": "RETRY_NEXT_NIGHT",
                "attempts": count,
                "wajah": _scrub_secrets(str(reason))[:240]}

    old_lines = []
    seen_items = set()
    for container in ("generation_jobs", "posts"):
        for item in state.get(container, []):
            if not isinstance(item, dict) or id(item) in seen_items:
                continue
            seen_items.add(id(item))
            if (item.get("kind") == "song_master"
                    or item.get("reel_kind") == "song"
                    or item.get("generation_kind") == "song_reel"):
                if item.get("seed_placeholder") is not True:
                    old_lines.extend(song_factory._existing_lyric_lines(item))
    used_lines = set(song_factory._norm_lyric_lines(old_lines))

    # Permanent ilaaj (28 Dec): 8 line/52 shabd conjunctive gate
    # par p^8 tha — run90 39 shabd par ek line gayab. Ab 6 line,
    # kul <=36 shabd: chhota gaana hi ACE saaf gaata hai
    # (run89 4-line pass saboot hai).
    prompt = (
        "Write an original Hindi song for a new Indian creator channel. "
        "Return ONLY JSON with keys title and lines. title must be a short "
        "original Hindi title. lines must contain exactly 6 distinct lyric "
        "lines in Devanagari, each line only 4 to 6 words (6 to 10 "
        "syllables, singable in one breath), total under 37 words, "
        "no numbering, section labels, quotes, or "
        "English words. Make the lines singable, emotionally coherent, and "
        "new; do not imitate any artist or existing song. Do not reuse any "
        "of these earlier lyric lines: "
        + json.dumps(sorted(used_lines)[:80], ensure_ascii=False)
    )
    _fallback_allowed = (
        _env_get(env, "ENSURE_REEL_JOB") == "true"
        or record_attempts + 1 >= SONG_BUFFER_MAX_ATTEMPTS)
    record = None
    provider = ""
    _llm_error = ""
    try:
        from dynamic_prompt_engine import _llm
        provider, text = _llm(prompt)
        raw = str(text or "").strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw,
                         flags=re.IGNORECASE).strip()
        generated = json.loads(raw)
        title = generated.get("title") if isinstance(generated, dict) else None
        lines = generated.get("lines") if isinstance(generated, dict) else None
        if (not isinstance(title, str) or not title.strip()
                or not isinstance(lines, list) or len(lines) != 6
                or any(not isinstance(line, str) or not line.strip()
                       or len(line) > MAX_LYRIC_LINE_LEN
                       or not any("\u0900" <= char <= "\u097f"
                                  for char in line)
                       or any(("A" <= char <= "Z")
                              or ("a" <= char <= "z") for char in line)
                       # Input-pipe (28 Dec): digit/quote/emoji/
                       # bracket wali line ACE ko bekar input
                       # deti thi — sirf Devanagari + saans-
                       # punctuation chalega, warna retry/fallback.
                       or any(not ("\u0900" <= char <= "\u097f"
                                   or char in " .,!?।-–—")
                              for char in line)
                       # 26 Dec: ghani line ACE saaf nahi ga pata
                       # (run #84: 80 shabd, score 0.34) — har
                       # line max 7 shabd, kul max 52.
                       or len(line.split()) > 7
                       for line in lines)
                or sum(len(line.split()) for line in lines) > 36):
            _llm_error = "LLM lyrics JSON/line format invalid"
        else:
            record_lines = [line.strip() for line in lines]
            normalized = song_factory._norm_lyric_lines(record_lines)
            if len(normalized) != 6 or len(set(normalized)) != 6:
                _llm_error = "generated lyrics repeat within the song"
            elif any(line in used_lines for line in normalized):
                _llm_error = "generated lyrics repeat an existing song line"
            else:
                record = song_factory.canonical_lyrics_record(
                    record_lines, title.strip())
                if record.get("status") != "approved-lyrics":
                    record = None
                    _llm_error = "generated lyrics need pronunciation review"
    except Exception as exc:  # noqa: BLE001
        _llm_error = ("weekly lyrics provider/validation failed: "
                      + type(exc).__name__)
    if record is None:
        # Manual proof dispatch: provider quota/format fail par bhi
        # original Devanagari fallback se gaana seed karo (gate mein
        # song package chahiye). Guarantee2-A: schedule par bhi
        # teesri fail par owner-review band nahi — local original
        # fallback seed hoga, warna LLM provider mara ho toh
        # gaana hafte bhar atka rehta tha jabki fallback code
        # mein maujood tha. Pehli do fail par LLM ko mauka milega
        # (taazi lyrics), fallback sirf aakhiri rescue hai.
        if not _fallback_allowed and \
                record_attempts + 1 < SONG_BUFFER_MAX_ATTEMPTS:
            return _failed(_llm_error or "weekly lyrics fail")
        try:
            fb_lines, fb_title = _weekly_fallback_lyrics(
                target_week_id, used_lines)
            fb_record = song_factory.canonical_lyrics_record(
                fb_lines, fb_title)
            if fb_record.get("status") != "approved-lyrics":
                return _failed(_llm_error or "fallback lyrics review needed")
            record = fb_record
            provider = "local-original-fallback"
        except Exception as exc:  # noqa: BLE001
            return _failed(f"{_llm_error}; fallback fail: "
                           f"{type(exc).__name__}")

    if entries:
        seeded_items = entries
        display = [line["display_text"] for line in record["lines"]]
        for item in seeded_items:
            item.update({
                "title": record["title"], "script": "\n".join(display),
                "lines": display, "lyrics": "\n".join(display),
                "lyrics_record": record, "lyrics_id":
                    record["display_lyrics_sha256"],
                "lyrics_frozen": True,
                "lyrics_sha256": record["display_lyrics_sha256"],
                "generation_kind": "song_reel", "reel_kind": "song",
                "kind": "song_master", "seed_placeholder": False,
                "generation_status": "queued", "status": "queued",
                "song_wait_status": "", "song_buffer": True,
                "song_buffer_attempts": 1, "lyrics_provider": provider,
                "week_key": target_week, "requested_at": target_date,
                "scheduled_weekday": 5,
            })
        result = {"seeded": True, "status": "BUFFERED"}
    else:
        result = song_factory.ensure_weekly_song_job(
            state, record, moment=target)
        if result.get("status") == "CONFLICT":
            return {"seeded": False, "id": target_week_id,
                    "status": "CONFLICT",
                    "wajah": "existing weekly lyrics conflict; not overwritten"}
        seeded_items = _entries(target_week_id, target_week) or []
        for item in seeded_items:
            item.update({
                "kind": "song_master", "week_key": target_week,
                "requested_at": target_date, "scheduled_weekday": 5,
                "song_buffer": True, "song_buffer_attempts": 1,
                "lyrics_provider": provider,
                "lyrics_frozen": True,
                "lyrics_sha256": record["display_lyrics_sha256"],
            })
        result = {"seeded": bool(result.get("seeded")),
                  "status": result.get("status") or "BUFFERED"}
    attempts_map.pop(target_week_id, None)
    return {"seeded": result["seeded"], "id": target_week_id,
            "week_key": target_week, "status": result["status"],
            "provider": provider, "buffer_days_before_saturday":
                max(0, (datetime.date.fromisoformat(target_date)
                        + datetime.timedelta(days=5) - now.date()).days)}


def ensure_reel_job(state, env, force=False, skip_ids=None):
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
    # Fourth-run proof bundle needs all three shorts. Seed all three
    # regardless of the old single ENSURE_REEL_CHANNEL selector, while
    # preserving that selector for manual one-channel test dispatch.
    _proof = _env_flag(env, "GENERATION_PROOF_BUNDLE")
    if _proof:
        ids = []
        seeded_any = False
        for _channel in ("snap", "editing", "ramtech"):
            _one_env = dict(env)
            _one_env["GENERATION_PROOF_BUNDLE"] = "false"
            _one_env["ENSURE_REEL_CHANNEL"] = _channel
            _one = ensure_reel_job(state, _one_env, force=force,
                                   skip_ids=skip_ids)
            if isinstance(_one, dict):
                if _one.get("seeded") is True:
                    seeded_any = True
                if _one.get("id"):
                    ids.append(str(_one["id"]))
        return {
            "seeded": seeded_any,
            "id": ids[0] if len(ids) == 1 else "",
            "ids": ids,
            "seeded_channels": [
                str(p.get("channel")) for p in (state.get("posts") or [])
                if isinstance(p, dict)
                and str(p.get("id") or "") in ids
            ],
        }
    # Batch27: manual seed channel chuna ja sakta hai (FrameWala/
    # RamTech saboot bhi); default snap = purana vyavhaar. Galat
    # channel fail-closed, snap fallback kabhi nahi.
    _ch = str(_env_get(env, "ENSURE_REEL_CHANNEL") or "snap").strip().lower()
    if _ch not in ("snap", "editing", "ramtech"):
        return {"seeded": False, "id": "",
                "wajah": f"ENSURE_REEL_CHANNEL galat: {_ch!r}"}
    import datetime
    IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    today = datetime.datetime.now(IST).date().isoformat()
    job_id = (f"test-reel-{today.replace('-', '')}" if _ch == "snap"
              else f"test-reel-{_ch}-{today.replace('-', '')}")
    # Run #51 jad: jo test-reel is run ke pehle pass mein chal
    # chuki (blocked bhi), use doosre pass mein force re-seed karke
    # poora chakkar dobara chalana samay/quota dugna karta tha.
    if skip_ids and job_id in skip_ids:
        return {"seeded": False, "id": job_id,
                "wajah": "is run mein chal chuki -- doosra pass "
                         "dobara nahi chalega"}

    def _current_week_real_short() -> bool:
        """Is channel ka current-week asal short seed maujood hai?

        Run #63: W52 real jobs hone par bhi teen test-reel seed hokar
        Gemini/photo quota aur hard-cap slots kha gaye.

        Run #66 jad: status/weekday na dekhne se waiting-parked
        (offday), blocked, done ya doosre-din ka seed bhi test-reel
        band kar deta tha — channel bhukha, saboot nahi. Sirf
        queued + aaj ka (ya weekday missing/invalid, jo park bhi
        nahi karta aur aaj chalega) seed hi asal rok hai.
        """
        now_ist = datetime.datetime.now(IST)
        iso = now_ist.isocalendar()
        wk_now = f"{int(iso[0])}-W{int(iso[1]):02d}"
        for coll in ("generation_jobs", "posts"):
            items = state.get(coll)
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                if it.get("seed_placeholder") is not True:
                    continue
                if str(it.get("generation_status") or ""
                       ).strip().lower() != "queued":
                    continue
                _wd = it.get("scheduled_weekday")
                if (isinstance(_wd, int)
                        and not isinstance(_wd, bool)
                        and 0 <= _wd <= 6
                        and _wd != now_ist.weekday()):
                    continue
                iid = str(it.get("id") or "")
                if iid.startswith("test-reel-"):
                    continue
                if str(it.get("channel") or "").strip().lower() != _ch:
                    continue
                ikind = str(it.get("generation_kind")
                            or it.get("kind") or "").strip().lower()
                rkind = str(it.get("reel_kind") or "").strip().lower()
                if (ikind in ("photo_post", "photo-post", "thumbnail",
                              "image", "song", "song_reel", "song_master")
                        or rkind in ("photo_post", "photo-post", "song")):
                    continue
                # Shared week predicate: malformed week_key id ke
                # asal hafte ko nahi dabayega.
                if weekly_queue.week_relation(it, wk_now) == "current":
                    return True
        return False

    if _current_week_real_short():
        return {"seeded": False, "id": "",
                "wajah": ("current-week real weekly short maujood "
                          "hai — test-reel seed band")}
    for container in ("generation_jobs", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or item.get("id") != job_id:
                continue
            status = item.get("generation_status")
            if (str(status or "").strip().lower() in
                    ("done", "rendered")
                    and not _item_photo_proof_verified(item)):
                # Run #83 jad: aaj ki test-reel done hai par photo
                # proof verified nahi — asal mein ready nahi hai.
                # Wahi item dobara queue karo taaki fresh photo +
                # proof bane; purani tareekh ki reel chhui nahi
                # jati (seed sirf aaj ki id dekhta hai).
                item["generation_status"] = "queued"
                item["status"] = "MAKING"
                item.pop("approval_pending", None)
                item.pop("package_ready", None)
                item.pop("remote_verified", None)
                item["seed_placeholder"] = True
                return {"seeded": True, "id": job_id,
                        "wajah": "done par photo_proof verified "
                                 "nahi — dobara queue"}
            if status in ("blocked", "failed"):
                if not force:
                    return {"seeded": False,
                            "wajah": "aaj ki test reel blocked/failed hai — force chahiye"}
                continue
            # done/queued/running ke saath unknown/None status bhi:
            # same-id duplicate seed kabhi nahi (batch22).
            return {"seeded": False, "id": job_id,
                    "wajah": "aaj ki test reel pehle se hai"}
    # Din-wise + seen topic (16 Dec 13:11): test-reel alag saaf
    # rahega (source workflow_dispatch test), par snap par wahi
    # purani di hui shayari har baar nahi chalegi. Aaj ke cadence
    # kind (shayari/comedy) ka naya, seen-se-bacha topic jayega;
    # asal script dynamic engine topic se banayega.
    _today_dt = datetime.datetime.now(IST)
    try:
        _weekday = int(_today_dt.weekday())
        _iso = _today_dt.isocalendar()
        _week_key = f"{int(_iso[0])}-W{int(_iso[1]):02d}"
    except Exception:
        _weekday = 0
        _week_key = "2026-W51"
    if _ch == "snap":
        _snap_kind = "shayari" if _weekday in (0, 2, 4) else "comedy"
        _kind = "shayari" if _snap_kind == "shayari" else "bakchodi"
        try:
            _topic = weekly_queue.pick_seed_topic(
                "snap", _snap_kind, _week_key, _weekday,
                weekly_queue.used_topic_keys(state))
        except Exception:
            _topic = "student life ki chhoti khushi"
    elif _ch == "editing":
        _kind = "editing"
        _topic = "before after editing demo"
    else:
        _kind = "ramtech"
        _topic = "software demo"
    # Run #48 jad: proof seed haath se banta tha, gate ke field
    # (RamTech occupation/service/problem/concept_label, editing
    # format/visual_source) gayab the, isliye RamTech HOLD aur
    # editing bina format ke render tak gaya. Ek hi source:
    # weekly_queue ka seed-builder.
    _seed_extra = {}
    if _ch in ("editing", "ramtech"):
        try:
            # 20 Dec: seed slot sirf weekday tha — ek hi din ke
            # har dispatch par wahi FrameWala format aata tha.
            # Maujooda channel job ki ginti se rotation aage badhao.
            _prior = sum(
                1 for _coll in ("posts", "generation_jobs")
                for _it in (state.get(_coll) or [])
                if isinstance(_it, dict)
                and _it.get("channel") == _ch)
            _seeded_job = weekly_queue._generate_job(
                _ch, "reels", _week_key, today, _weekday + _prior,
                used_keys=weekly_queue.used_topic_keys(state))
            for _k in ("format", "format_label", "visual_source",
                       "occupation", "service", "problem",
                       "concept_label", "concept_only", "topic"):
                if _seeded_job.get(_k) not in (None, ""):
                    _seed_extra[_k] = _seeded_job[_k]
            if _seed_extra.get("topic"):
                _topic = _seed_extra.pop("topic")
        except Exception:
            _seed_extra = {}
    post = {"id": job_id, "channel": _ch, "platform": "",
            "destinations": ["youtube", "instagram"],
            "title": "Test reel — asal MP4 saboot",
            "topic": _topic,
            "script": "",
            "seed_placeholder": True,
            "scheduled_weekday": _weekday,
            "lines": None, "description": "", "caption": "",
            "platform": "youtube",
            "source": "workflow_dispatch test", "rights": "yellow",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "reel", "reel_kind": _kind,
            "requested_at": today, **_seed_extra}
    posts = state.get("posts")
    if not isinstance(posts, list):
        posts = []
    state["posts"] = [post] + [p for p in posts
                      if not (isinstance(p, dict) and p.get("id") == job_id)]
    try:
        weekly_queue.record_used_topics(state, [post], _today_dt)
    except Exception:
        pass  # C49:BEST-EFFORT-SYNC
    return {"seeded": True, "id": job_id}


def _ist_today():
    return datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    ).date().isoformat()


def _usage_ledger(state):
    """State ka roz usage ledger (17 Dec lane A); state mein wapas rakho
    taaki Supabase upsert se kal tak bache. Tarih badli toh reset."""
    import provider_quota as _pq
    ledger = _pq.daily_ledger(state.get("provider_usage_ledger"),
                               _ist_today())
    state["provider_usage_ledger"] = ledger
    return ledger


def _provider_quota_gate(state, env):
    """Quota gate asal (17 Dec lane A): usage ledger + 90/100 niyam.

    Pehle sirf image + env-key tha, usage kabhi record hi nahi hota
    tha. Ab har queued kind (image/song/reel/script/thumbnail/
    photo_post/template) ledger cap se jaancha jata hai:
    - pasandeeda route 100% khatm, doosra bacha -> route switch,
      wajah decision mein (job chalta rahega);
    - sab route 100% -> WAITING_* stop, wajah quota_100 job error
      mein (paid fallback kabhi nahi, posting taale untouched);
    - 90% paar -> warning decision mein (summary tak jayegi).
    Env-key na hone par stop sirf image/script ka purana niyam hai
    (song/thumbnail/reel ke bina-key raaste asal mein hain — unhe
    key par rokna todta tha); cap par stop sab par hai.
    Decisions: image/script hamesha, baaki sirf switch/stop/warning
    par (summary saaf rahe)."""
    decisions = []
    if not isinstance(state, dict):
        return decisions
    try:
        import provider_quota as _pq
    except Exception:
        return decisions
    ledger = _usage_ledger(state)
    # B14: in-run reservation — cap kareeb ho toh saare queued job
    # ek saath cap paar nahi karenge. Reservation sirf is gate
    # pass ke andar hai (persist nahi, asal kharch baad mein
    # ledger mein ginega, double-count nahi).
    _reserved = {}
    _base_usage = {}
    try:
        # A40 {calls:n} roop bhi wahi ginati hai — reservation
        # jodte samay dict+int crash na ho, ginati int mein rakho.
        for _r, _v in dict(ledger.get("usage") or {}).items():
            if isinstance(_v, dict):
                _v = _v.get("calls")
            if isinstance(_v, int) and not isinstance(_v, bool) \
                    and _v >= 0:
                _base_usage[_r] = _v
    except Exception:
        _base_usage = {}
    for container in ("generation_jobs", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("generation_status") != "queued":
                continue
            try:
                kind = generation_jobs.job_kind(item)
            except Exception:
                continue
            # 19 Dec doosri jaanch: song_reel ka job_kind "reel"
            # hai, gate use local cap 40 se jaanchta tha --
            # Kaggle/HF cap 4/din kabhi lagta hi nahi tha.
            _rawk = str(item.get("generation_kind") or "").strip().lower()
            if _rawk in ("song", "song_reel", "song_video",
                         "gaana_video") or str(
                    item.get("reel_kind") or "").strip().lower() == "song":
                kind = "song"
            if _pq.canonical_ledger_kind(kind) is None:
                continue
            _eff_usage = dict(_base_usage)
            for _r, _a in _reserved.items():
                _eff_usage[_r] = _eff_usage.get(_r, 0) + _a
            # 24 Dec jad: corrupt flag gira dene se corrupt ledger
            # fresh usage maan liya jata tha aur gate ready de deta
            # tha (fail-open kharch). Corrupt aage bhejo, gate
            # fail-closed WAITING dega.
            _led = {"usage": _eff_usage, "date": ledger.get("date")}
            if ledger.get("corrupt"):
                _led["corrupt"] = True
            decision = _pq.gate_with_ledger(kind, env, _led)
            wajah = str(decision.get("wajah") or "")
            cap_stop = wajah.startswith("quota_100") \
                or "ledger corrupt" in wajah
            # Guarantee2-C: gaana key hi na ho (Kaggle+HF dono
            # gayab) toh job chal kar blocked hota tha aur buffer
            # owner-review mein atak jata tha. Asal haal intezaar
            # hai — WAITING, attempt nahi jalega.
            if kind == "song" and wajah == "no_route_available":
                cap_stop = True
            key_stop = kind in ("image", "script") \
                and decision.get("status") not in (
                    _pq.READY_STATUS, "not_applicable")
            # Guarantee2-C: gaana/reel photo-dependent hai par gate
            # sirf Kaggle/local cap parkhta tha — photo quota
            # khatm ho toh Kaggle 35 min jalne ke BAAD package
            # photo par rukta tha. Photo route pehle parkho:
            # saare route khatm/keyless = WAITING (Kaggle bacha),
            # bacha route reserve + item par quota_photo_route.
            _photo_decision = None
            _photo_needed = 0
            if not (cap_stop or key_stop) and kind in (
                    "song", "reel") and _photo_dependent(item):
                _lnp = item.get("lines") or item.get("lyrics")
                _photo_needed = (
                    len(_lnp) if isinstance(_lnp, list) and _lnp
                    else 8 if kind == "song" else 6) + 2
                _photo_decision = _pq.gate_with_ledger(
                    "image", env, _led)
                if _photo_decision.get("status") != \
                        _pq.READY_STATUS:
                    cap_stop = True
                    decision = {
                        "status": "WAITING_FOR_FREE_QUOTA",
                        "route": None}
                    wajah = (
                        "photo quota_100/key nahi: saare photo "
                        "route (cloudflare/agnes/pixabay) khatm ya "
                        "keyless — gaana Kaggle jalne se pehle "
                        "WAITING, photo reset par chalega ("
                        + str(_photo_decision.get("wajah") or "")
                        + ")")
            entry = {"id": str(item.get("id") or ""),
                     "container": container, "kind": kind,
                     "status": decision.get("status"),
                     "route": decision.get("route")}
            if decision.get("switched_from"):
                entry["switched_from"] = decision["switched_from"]
                entry["wajah"] = wajah
            if decision.get("warning"):
                entry["warning"] = decision["warning"]
            if cap_stop or key_stop:
                item["generation_status"] = decision["status"]
                # Final jaanch: waiting_since stamp nahi hota tha,
                # auto_resume samay anjaan maan kar kabhi resume
                # nahi karta tha -- job hamesha atki rehti thi.
                if not item.get("waiting_since"):
                    import datetime as _dtw
                    item["waiting_since"] = _dtw.datetime.now(
                        _dtw.timezone.utc).isoformat()
                item["generation_error"] = (
                    "free quota khatm/key nahi — "
                    f"{decision['status']} intezaar, paid route band"
                    + (f" ({wajah})" if wajah else ""))
                entry["wajah"] = wajah or decision.get("wajah")
                decisions.append(entry)
            elif kind in ("image", "script") \
                    or entry.get("switched_from") \
                    or entry.get("warning"):
                decisions.append(entry)
            # Ready job ka anumaanit kharch reserve karo taaki
            # agla job wahi cap dobara na khaye (reel = line photo).
            if not (cap_stop or key_stop) and decision.get("route"):
                _amt = 1
                if kind == "reel" and str(
                        item.get("channel") or "").lower() in (
                        "snap", "editing"):
                    _ln = item.get("lines") or item.get("lyrics")
                    _amt = len(_ln) if isinstance(
                        _ln, list) and _ln else 6
                _reserved[decision["route"]] = (
                    _reserved.get(decision["route"], 0) + _amt)
                entry["reserved_amount"] = _amt
                item["quota_route"] = decision["route"]
                # Guarantee-C: route-switch ka faisla item par —
                # runner quota_switched_from wala route try hi
                # nahi karega (pehle switch sirf summary mein tha).
                if decision.get("switched_from"):
                    item["quota_switched_from"] = \
                        decision["switched_from"]
                else:
                    item.pop("quota_switched_from", None)
                if kind == "song":
                    # Escalation batch = doosra push; cap mein
                    # samaaye tabhi runner ko haan milegi.
                    _cap_r = _pq.route_cap(decision["route"], env)
                    _used_r = _eff_usage.get(decision["route"], 0)
                    item["quota_escalation_allowed"] = bool(
                        _used_r + 2 <= _cap_r)
                    entry["quota_escalation_allowed"] = \
                        item["quota_escalation_allowed"]
                # B14: reel ke andar vision (har line) + script
                # kharch bhi reserve — dusra job cap paar na kare.
                if kind in ("reel", "song"):
                    _ln2 = item.get("lines") or item.get("lyrics")
                    _n2 = len(_ln2) if isinstance(
                        _ln2, list) and _ln2 else 6
                    _reserved["gemini"] = (
                        _reserved.get("gemini", 0) + _n2 + 1)
                    entry["reserved_vision_script"] = _n2 + 1
                    item["quota_reserved_vision_script"] = _n2 + 1
                if _photo_decision and _photo_decision.get("route"):
                    _pr = _photo_decision["route"]
                    _reserved[_pr] = (
                        _reserved.get(_pr, 0) + _photo_needed)
                    entry["quota_photo_route"] = _pr
                    entry["reserved_photo_amount"] = _photo_needed
                    item["quota_photo_route"] = _pr
                    if _photo_decision.get("switched_from"):
                        item["quota_photo_switched_from"] = \
                            _photo_decision["switched_from"]
                    else:
                        item.pop("quota_photo_switched_from", None)
    return decisions


def _cf_quota_reset_text(now=None):
    """Cloudflare roz quota UTC midnight reset hota hai = 5:30 AM
    IST. Agla reset saaf shabdon mein (run #51 report)."""
    import datetime as _dt
    utc = _dt.timezone.utc
    ist = _dt.timezone(_dt.timedelta(hours=5, minutes=30))
    cur = now or _dt.datetime.now(utc)
    if cur.tzinfo is None:
        cur = cur.replace(tzinfo=utc)
    nxt = (cur.astimezone(utc).replace(hour=0, minute=0, second=0,
                                       microsecond=0)
           + _dt.timedelta(days=1))
    return (nxt.astimezone(ist).strftime("%d %b %Y 5:30 AM IST")
            + " (UTC midnight)")


def cf_quota_day(now=None):
    """A43: CF roz quota UTC din par reset (5:30 IST) — ledger IST
    din se alag. 00:30 IST par CF din pichhla UTC din hai."""
    import datetime as _dt
    cur = now or _dt.datetime.now(_dt.timezone.utc)
    if cur.tzinfo is None:
        cur = cur.replace(tzinfo=_dt.timezone.utc)
    return cur.astimezone(_dt.timezone.utc).date().isoformat()


def _cloudflare_quota_wajah(env):
    """Model preflight ki asal khabar: Cloudflare 429 neurons/quota
    khatm ho toh wajah, warna None. Run #51 jad: preflight mein
    CF vision 429 (10,000 neurons/day khatm) saaf tha, par nightly
    generation use padhta hi nahi tha -- FLUX photo bhi wahi pool
    hai, phir bhi har job photo maangne gaya, media bana nahi aur
    wajah summary mein kahin saaf nahi thi."""
    path = _env_get(env, "MODEL_PREFLIGHT_PATH") or os.environ.get(
        "MODEL_PREFLIGHT_PATH") or os.path.join(
            os.getcwd(), "model-preflight.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return None
    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("provider") or "").strip().lower() \
                != "cloudflare":
            continue
        if str(row.get("status") or "").strip().lower() == "alive":
            continue
        wajah = str(row.get("wajah") or "")
        low = wajah.lower()
        if row.get("http") == 429 or "neuron" in low \
                or "quota" in low:
            return _scrub_secrets(
                f"{row.get('model') or 'cloudflare'} "
                f"http {row.get('http') or 429}: {wajah}")[:300]
    return None


def _live_preflight_report(env):
    """Run #81 P0-2: generation se pehle ek saaf sach — kaun sa photo
    route chalega, vision zinda hai ya mara, kaun model missing hai.
    model-preflight.json hi saboot hai; file na ho toh anjaan (block nahi).
    """
    env = env if isinstance(env, collections.abc.Mapping) else {}
    path = _env_get(env, "MODEL_PREFLIGHT_PATH") or os.environ.get(
        "MODEL_PREFLIGHT_PATH")
    if not isinstance(path, str) or not path.strip():
        path = os.path.join(os.getcwd(), "model-preflight.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return {"status": "unknown", "blocked": False,
                "block_reason": "",
                "wajah": "model-preflight saboot nahi mila — "
                         "route haal anjaan",
                "photo_routes": [], "vision_alive": None,
                "vision_alive_routes": [], "dead_models": [],
                "warnings": []}
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        rows = []
    rows = [r for r in rows if isinstance(r, dict)]
    # Guarantee2-C: purani preflight file (pichhle run ki) mara
    # vision dikha kar har run hamesha block kar sakti thi.
    # generated_at 6 ghante se purana = stale sach, unknown —
    # block nahi, wajah saaf. Bina timestamp purana vyavhaar.
    _gen_at = data.get("generated_at") if isinstance(
        data, dict) else None
    if isinstance(_gen_at, str) and _gen_at.strip():
        try:
            _gdt = datetime.datetime.fromisoformat(
                _gen_at.strip().replace("Z", "+00:00"))
            if _gdt.tzinfo is None:
                _gdt = _gdt.replace(
                    tzinfo=datetime.timezone.utc)
            _age_h = (datetime.datetime.now(
                datetime.timezone.utc) - _gdt).total_seconds() / 3600
            if _age_h > 6:
                return {"status": "unknown", "blocked": False,
                        "block_reason": "",
                        "wajah": f"model-preflight stale hai "
                                 f"({_age_h:.0f} ghante purani) — "
                                 "route haal anjaan, purani file "
                                 "par block nahi",
                        "photo_routes": [], "vision_alive": None,
                        "vision_alive_routes": [],
                        "dead_models": [], "warnings": [
                            "preflight stale — taaza preflight "
                            "chalao"],
                        "song_route_ok": None,
                        "asr_route_ok": None}
        except ValueError:
            pass  # C49:PARSE-GUARD
    vision_providers = {"gemini", "zhipu", "nvidia", "openrouter",
                        "cloudflare"}

    def _prov(r):
        return str(r.get("provider") or "").strip().lower()

    def _mod(r):
        return str(r.get("model") or "").strip()

    def _st(r):
        return str(r.get("status") or "").strip().lower()

    def _low(r):
        return (str(r.get("wajah") or "") + " "
                + str(r.get("model") or "")).lower()

    cf_key = bool(str(_env_get(env, "CLOUDFLARE_ACCOUNT_ID")
                      or _env_get(env, "CF_ACCOUNT_ID") or "").strip()
                  and str(_env_get(env, "CLOUDFLARE_API_TOKEN")
                          or _env_get(env, "CF_API_TOKEN") or "").strip())
    agnes_key = bool(str(_env_get(env, "AGNES_API_KEY") or "").strip())
    cf_rows = [r for r in rows if _prov(r) == "cloudflare"
               and ("flux" in _mod(r).lower()
                    or "klein" in _mod(r).lower())]
    agnes_photo_rows = [r for r in rows if _prov(r) == "agnes"
                        and "image" in _mod(r).lower()]
    if any(_st(r) in ("ok", "alive") for r in cf_rows):
        cf_key = True
    if any(_st(r) in ("ok", "alive") for r in agnes_photo_rows):
        agnes_key = True
    quota_wajah = _cloudflare_quota_wajah(env)
    cf_bad = []
    for r in cf_rows:
        if (_st(r) in ("missing", "dead")
                or r.get("http") in (401, 403, 404, 410)):
            cf_bad.append(
                f"{_mod(r)} {_st(r)}"
                + (f" ({str(r.get('wajah') or '')[:120]})"
                   if r.get("wajah") else ""))
        elif _st(r) == "unverified" and "key nahi" in _low(r):
            cf_bad.append(f"{_mod(r)} key nahi")
    if not cf_key and not cf_rows and not quota_wajah:
        cf_bad.append("CLOUDFLARE key nahi")
    if quota_wajah:
        cf_bad.append("quota: " + str(quota_wajah)[:200])
    cf_ok = bool(cf_key and not cf_bad and not quota_wajah)
    agnes_bad = []
    for r in agnes_photo_rows:
        if (_st(r) in ("missing", "dead")
                or r.get("http") in (401, 403, 404, 410)):
            agnes_bad.append(f"{_mod(r)} {_st(r)}")
        elif _st(r) == "unverified" and "key nahi" in _low(r):
            agnes_bad.append(f"{_mod(r)} key nahi")
    if not agnes_key:
        agnes_ok = False
        if not any("key nahi" in x for x in agnes_bad):
            agnes_bad.append("AGNES_API_KEY nahi")
    elif agnes_photo_rows and len(agnes_bad) >= len(agnes_photo_rows):
        agnes_ok = False
    else:
        agnes_ok = True
    photo_routes = []
    if cf_ok:
        photo_routes.append("cloudflare FLUX")
    if agnes_ok:
        photo_routes.append("agnes image")
    _pixabay_key = bool(str(_env_get(env, "PIXABAY_API_KEY") or "").strip())
    if _pixabay_key:
        photo_routes.append("pixabay rescue")
    vision_alive_rows = sorted({
        f"{_prov(r)}:{_mod(r)}" for r in rows
        if _prov(r) in vision_providers and _st(r) == "alive"})
    def _hc(r):
        v = r.get("http")
        if isinstance(v, int) and not isinstance(v, bool):
            return v
        return int(v) if isinstance(v, str) and v.strip().isdigit() else None
    _alive_pm = {(_prov(r), _mod(r)) for r in rows
                 if _st(r) == "alive"}
    dead_models = sorted({
        f"{_prov(r)}:{_mod(r)}" + (f":{_hc(r)}" if _hc(r) else "")
        for r in rows
        if (_st(r) == "missing" or _hc(r) in (401, 403, 404, 410))
        and (_prov(r), _mod(r)) not in _alive_pm})
    vision_flag = (data.get("vision_alive")
                   if isinstance(data, dict) else None)
    if not isinstance(vision_flag, bool):
        vision_flag = None
    vision_alive = (vision_flag if vision_flag is not None
                    else bool(vision_alive_rows))
    warnings = []
    for m in dead_models:
        warnings.append("dead/missing model: " + m)
    if quota_wajah:
        warnings.append("cloudflare quota: " + str(quota_wajah)[:200])
    # Guarantee2-C: preflight sirf photo/vision bolta tha — Kaggle/
    # HF/Groq key gayab hon toh bhi summary "ready" tha aur gaana
    # beech mein marta tha. Song/ASR route sach yahin.
    _kaggle_key = bool(
        str(_env_get(env, "KAGGLE_USERNAME") or "").strip()
        and str(_env_get(env, "KAGGLE_KEY") or "").strip())
    _hf_key = bool(str(_env_get(env, "HF_TOKEN") or "").strip()
                   or str(_env_get(env, "ACE_ANONYMOUS") or "")
                   .strip().lower() == "true")
    song_route_ok = bool(_kaggle_key or _hf_key)
    if not song_route_ok:
        warnings.append(
            "song route band: kaggle key nahi aur HF_TOKEN bhi "
            "nahi — gaana WAITING_FOR_FREE_GPU rahega")
    elif not _kaggle_key:
        warnings.append(
            "kaggle key nahi — gaana sirf HF backup par chalega")
    _groq_key = bool(str(_env_get(env, "GROQ_API_KEY") or "")
                     .strip())
    asr_route_ok = bool(_groq_key)
    if not _groq_key:
        warnings.append(
            "groq key nahi — ASR sirf local whisper par, vocal "
            "jaanch dheemi/WAITING ho sakti hai")
    blocks = []
    if vision_flag is False:
        blocks.append(
            "preflight fail: vision model mara hai — koi live vision "
            "route nahi (model-preflight.json vision_alive=false); "
            "visual review/Approval gate band rahega. Pehle vision "
            "key/model theek karo.")
    if not cf_ok and not agnes_ok and not _pixabay_key:
        blocks.append(
            "preflight fail: koi photo route zinda nahi — Cloudflare: "
            + ("; ".join(cf_bad) or "available nahi")
            + "; Agnes: " + ("; ".join(agnes_bad) or "available nahi")
            + ". Photo ke bina song/snap reel nahi banegi; "
              "draft route band hai.")
    return {"status": "blocked" if blocks else "ready",
            "blocked": bool(blocks),
            "block_reason": "; ".join(blocks),
            "photo_routes": photo_routes,
            "cloudflare_photo_ok": cf_ok,
            "agnes_photo_ok": agnes_ok,
            "vision_alive": vision_alive,
            "vision_alive_routes": vision_alive_rows,
            "dead_models": dead_models,
            "warnings": warnings,
            "song_route_ok": song_route_ok,
            "asr_route_ok": asr_route_ok,
            "quota_wajah": quota_wajah}


def _preflight_block_reason(summary, env):
    """Early stop ka ek kasauti: preflight fail ho toh generation se
    pehle wajah ke saath ruko. CF quota wala case pehle se waiting
    rows banata hai (quota + reset wajah ke saath) — wahan block nahi."""
    if not isinstance(summary, dict):
        return ""
    rep = summary.get("live_preflight")
    if not isinstance(rep, dict) or not rep.get("blocked"):
        return ""
    cq = summary.get("cloudflare_quota")
    if isinstance(cq, dict) and cq.get("waiting"):
        return ""
    return str(rep.get("block_reason") or "preflight fail")


def _photo_dependent(item):
    """Job ko asal FLUX photo chahiye kya. RamTech (local brand),
    template/thumbnail (local raasta) quota par bhi chal sakte
    hain -- unhe rokna galat hoga. Song bhi photo-dependent hai
    (run #51: gaana QA pass hua par per-line FLUX photo bina
    video package reviewable nahi bana aur wajah saaf nahi thi)
    -- quota par WAITING, reset par wahi job uthegi. Asal
    before/after ya taiyaar photo-manifest wali reel chalegi."""
    try:
        kind = generation_jobs.job_kind(item)
    except Exception:
        return False
    if kind in ("image", "photo_post"):
        return True
    _is_song = (
        kind == "song"
        or str(item.get("reel_kind") or "").strip().lower()
        in ("song", "song_reel", "song_master")
        or str(item.get("generation_kind") or "").strip().lower()
        in ("song", "song_reel", "song_video", "gaana_video"))
    if kind != "reel" and not _is_song:
        return False
    channel = str(item.get("channel") or "").strip().lower()
    if channel not in ("snap", "editing", "ramtech"):
        return False
    if "asal" in str(item.get("visual_source") or "").lower():
        return False
    manifest = item.get("photo_manifest")
    if isinstance(manifest, list) and manifest and all(
            isinstance(m, dict) and m.get("status") == "ready"
            for m in manifest):
        return False
    return True


def _apply_cloudflare_quota_stop(state, env):
    """CF quota khatm: photo-dependent queued job WAITING_FOR_
    FREE_QUOTA, saaf wajah + reset samay ke saath. Backup photo
    route quality niyam mein koi nahi hai (17 Dec faisla: photo
    sirf Cloudflare; Pollinations/OVH draft band, Zhipu image
    band) -- isliye draft photo se reel banana nahi, saaf rukna
    aur report karna hi asal fix hai. Faltu chakkar band."""
    wajah = _cloudflare_quota_wajah(env)
    if not wajah or not isinstance(state, dict):
        # A49: preflight file gayab = quota haal anjaan, chup nahi.
        return {"exhausted": False, "waiting": [],
                "preflight_wajah": "model-preflight saboot nahi "
                                   "mila — CF quota haal anjaan"}
    # 19 Dec Rishabh aadesh + Agnes test 10/10 pass: Cloudflare
    # na chale toh Agnes photo backup chalega -- quota stop ab
    # sirf tab jab Agnes key bhi na ho. Job _run_image/generate
    # mein CF fail hokar Agnes par giregi.
    _agnes_ok = bool(
        str(_env_get(env, "AGNES_API_KEY") or "").strip()
        and str(_env_get(env, "AGNES_HEALTH_OK") or "").strip()
        .lower() not in ("false", "0", "no"))
    _pixabay_ok = bool(
        str(_env_get(env, "PIXABAY_API_KEY") or "").strip())
    # Guarantee2-C: backup key hai par roz ledger cap khatm hai
    # toh backup jhooth hai — gaana Kaggle jalakar photo par
    # rukta tha. Cap bacha ho tabhi backup mana jayega.
    try:
        import provider_quota as _pq_cf
        _led_cf = _usage_ledger(state)
        _usage_cf = _led_cf.get("usage") or {}
        def _cap_bacha(_route):
            _u = _usage_cf.get(_route, 0)
            if isinstance(_u, dict):
                _u = _u.get("calls")
            return isinstance(_u, int) and not isinstance(
                _u, bool) and _u < _pq_cf.route_cap(_route, env)
        if _agnes_ok and not _cap_bacha("agnes"):
            _agnes_ok = False
        if _pixabay_ok and not _cap_bacha("pixabay"):
            _pixabay_ok = False
    except Exception:
        pass  # C49:OPTIONAL-FEATURE ledger na padhe toh key-based haal
    if _agnes_ok or _pixabay_ok:
        _backup = "agnes" if _agnes_ok else "pixabay"
        return {"exhausted": True, "waiting": [],
                "backup_route": _backup,
                "note": ("Cloudflare quota khatm, par "
                         + _backup + " photo backup chalu hai -- "
                         "job ruki nahi, photo backup route se "
                         "banegi. Preflight: " + wajah)}
    reset = _cf_quota_reset_text()
    error = (
        "Cloudflare roz quota khatm (10,000 neurons/day) -- FLUX "
        "photo aur Cloudflare vision ek hi pool hai, isliye asal "
        f"photo nahi banegi. Reset: {reset}. Backup photo route "
        "quality niyam mein koi nahi (Pollinations/OVH draft "
        "band, Zhipu image band) -- generation roka gaya, faltu "
        f"chakkar nahi. Preflight: {wajah}")
    waiting = []
    seen = set()
    for container in ("generation_jobs", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("generation_status") != "queued":
                continue
            jid = str(item.get("id") or "")
            if not jid or jid in seen or not _photo_dependent(item):
                continue
            seen.add(jid)
            item["generation_status"] = "WAITING_FOR_FREE_QUOTA"
            item["generation_error"] = error
            # auto_resume_waiting waiting_since bina resume nahi
            # karta (samay anjaan = band) -- stamp pakka, warna
            # quota reset ke baad bhi job atki rahegi.
            if not item.get("waiting_since"):
                import datetime as _dt
                item["waiting_since"] = _dt.datetime.now(
                    _dt.timezone.utc).isoformat(timespec="seconds")
            try:
                _wk = generation_jobs.job_kind(item) or "reel"
            except Exception:
                _wk = "reel"
            if str(item.get("reel_kind") or "").strip().lower() \
                    == "song":
                _wk = "song"
            waiting.append({
                "id": jid,
                "channel": str(item.get("channel") or "").lower(),
                "kind": _wk})
    return {"exhausted": True, "wajah": wajah, "reset": reset,
            "error": error, "waiting": waiting}


def _actual_routes_for_job(job, _pq):
    """Job result se asal provider route ginati {route: amount}.

    Saboot kram: attempts (har try = ek call, fail bhi; sab
    skipped/key-nahi hon toh call hui hi nahi, route-field se
    andha ginna band), attempts na hon toh route/image_route/
    script_route, aur visual_reviews har review = ek call
    (attempts mein gin chuka route dobara nahi)."""
    counts = {}
    attempts = job.get("attempts")
    has_attempts = isinstance(attempts, list) and bool(attempts)
    # Guarantee3-route jad: gaane ke attempts text line (take
    # fail/QA/ghoshna) bhi "kaggle"/"hf fallback" shabd rakhte
    # hain — har line ek call ginne se 1 Kaggle push 4 gina
    # jata tha aur roz cap 4 ek hi gaane mein jhootha khatm
    # ho jata tha (agla gaana quota-wait mein atak sakta tha).
    # Ab kram: (1) job["provider_calls"] structured ginati
    # authoritative; (2) attempts ke provider_call marker;
    # (3) purane job par sakht pattern — sirf asal status/space
    # line. Baaki route (photo/script) purani ginati par.
    _song_routes = ("kaggle", "hf_zerogpu")
    _structured = None
    _pc = job.get("provider_calls")
    if isinstance(_pc, dict):
        _structured = {}
        for _r in _song_routes:
            _n = _pc.get(_r)
            if isinstance(_n, int) and not isinstance(_n, bool) \
                    and _n > 0:
                _structured[_r] = min(_n, 100)
    if _structured is None and has_attempts:
        _markers = {}
        for attempt in attempts:
            if isinstance(attempt, dict) \
                    and attempt.get("provider_call") == 1 \
                    and attempt.get("route") in _song_routes:
                _markers[attempt["route"]] = \
                    _markers.get(attempt["route"], 0) + 1
        if _markers:
            _structured = _markers
    if has_attempts:
        for attempt in attempts:
            if isinstance(attempt, dict) \
                    and attempt.get("provider_call") == 1:
                continue  # structured ginati neeche judegi
            raw = attempt.get("route") if isinstance(attempt, dict) \
                else attempt
            route = _pq.canonical_actual_route(raw)
            if not route:
                continue
            if route in _song_routes:
                if _structured is not None:
                    continue
                # Purana text-only job: sirf asal call line.
                text = raw.strip().lower() \
                    if isinstance(raw, str) else ""
                if route == "kaggle":
                    # "kaggle: <status>" status line hi push hai;
                    # take/QA/ghoshna/quota-switch line nahi.
                    _statuses = (
                        "audio-ready", "error", "waiting",
                        "queued", "running", "complete",
                        "completed", "cancelled", "canceled",
                        "unknown")
                    if not any(text.startswith("kaggle: " + s)
                               for s in _statuses):
                        continue
                else:
                    # "hf fallback <space>: ..." hi asal Space
                    # call hai; retry/ghoshna line nahi.
                    if not (any(text.startswith(
                            "hf fallback " + s + ":")
                            for s in ("openvoicelabs",
                                      "tk-ace-step", "yfc-demo"))
                            or text.startswith("hf fallback: error")):
                        continue
            counts[route] = counts.get(route, 0) + 1
    if _structured:
        for _r, _n in _structured.items():
            counts[_r] = counts.get(_r, 0) + _n
    elif not has_attempts:
        for field in ("route", "image_route", "script_route"):
            route = _pq.canonical_actual_route(job.get(field))
            if route:
                counts[route] = 1
                break
    # 4th trial B1: photo_manifest asal photo call gin-ta hi
    # nahi tha — 4 Agnes photo ledger mein 1 gini jati thi, cap
    # kagaz par tha. Ready manifest entry har ek asal call hai.
    manifest = job.get("photo_manifest")
    if isinstance(manifest, list):
        man_counts = {}
        for entry in manifest:
            if isinstance(entry, dict) and entry.get(
                    "status") == "ready" and not entry.get(
                    "cache_hit"):  # B10 cache-hit kharch nahi
                route = _pq.canonical_actual_route(
                    entry.get("route") or entry.get("provider"))
                if route:
                    man_counts[route] = man_counts.get(route, 0) + 1
        for route, amount in man_counts.items():
            counts[route] = max(counts.get(route, 0), amount)
    reviews = job.get("visual_reviews")
    if isinstance(reviews, list):
        review_counts = {}
        for review in reviews:
            if isinstance(review, dict):
                route = _pq.canonical_actual_route(review.get("route"))
                if route:
                    # B20: retry samet asal HTTP ginati.
                    _hc20 = review.get("http_calls")
                    _n20 = (_hc20 if isinstance(_hc20, int)
                            and not isinstance(_hc20, bool)
                            and _hc20 > 0 else 1)
                    _ops = review.get("vision_opinions")
                    if isinstance(_ops, list) and _ops:
                        _n20 = max(_n20, sum(
                            int(o.get("http_calls") or 1)
                            for o in _ops if isinstance(o, dict)))
                    review_counts[route] = \
                        review_counts.get(route, 0) + _n20
        for route, amount in review_counts.items():
            if has_attempts and route in counts:
                continue  # attempts mein gin chuka
            counts[route] = max(counts.get(route, 0), amount)
    return counts


def _record_external_usage(state, entries, env):
    """A42: preflight / ACE fallback kharch bhi ledger mein —
    pehle ye call ginati se bahar the, cap kagaz par tha.
    entries: [(dedupe_id, route, amount)]"""
    import provider_quota as _pq
    ledger = _usage_ledger(state)
    seen = set(ledger.get("recorded_ids") or [])
    out = []
    for dedupe, route, amount in entries or []:
        if dedupe in seen or not amount:
            continue
        seen.add(dedupe)
        entry = _pq.record_route_usage(
            ledger["usage"], route, env, amount=int(amount))
        entry["id"] = dedupe
        out.append(entry)
    ledger["recorded_ids"] = (
        list(ledger.get("recorded_ids") or [])
        + [d for d, _r, _a in (entries or []) if d in seen])[-2000:]
    return out


def _record_provider_usage(state, jobs, env):
    """Provider usage ledger mein record — asal route se, fail samet.

    17 Dec Copilot finding 3: pehle sirf done/rendered gina jata
    tha aur route kind/env se andaza lagta tha (HF backup success
    Kaggle mein gin gaya, failed attempts zero). Ab:
    - route result/attempts ka asal route hai;
    - blocked/waiting/QA-fail job ki provider call bhi gini jati
      hai (call hui toh kharch hua), skipped/key-nahi nahi;
    - done/rendered par route saboot na ho toh kind ka pasandeeda
      route fallback (local render jaisa kaam);
    - script saboot par script usage, asal script_route ho toh
      wahi, warna gate-chuna route;
    - dedupe job-id+route roz ke recorded_ids se (purani id:kind
      entry bhi pehchani jati hai, rerun par double nahi);
    - corrupt ledger par kuch record nahi, wajah summary mein.
    Wapas summary wala dict: status, 90% warnings, recorded list."""
    import provider_quota as _pq
    ledger = _usage_ledger(state)
    recorded = []
    if ledger.get("corrupt"):
        return {"date": ledger["date"],
                "status": _pq.usage_status(ledger, env),
                "warnings": [{"route": "ledger", "level": "corrupt",
                              "wajah": ledger.get("corrupt_wajah")
                              or "usage ledger corrupt"}],
                "recorded": recorded}
    seen_old = set(ledger["recorded_ids"])
    seen = set(seen_old)
    for job in jobs if isinstance(jobs, list) else []:
        if not isinstance(job, dict):
            continue
        status = str(job.get("generation_status") or "").lower()
        if status in ("queued", "running", ""):
            continue  # call hui hi nahi
        try:
            kind = generation_jobs.job_kind(job)
        except Exception:
            kind = None
        canonical_kind = _pq.canonical_ledger_kind(kind)
        job_id = str(job.get("id") or "")
        # Purani id:kind entry = aaj pehle hi gin chuka hai.
        if canonical_kind and f"{job_id}:{canonical_kind}" in seen_old:
            continue
        counts = _actual_routes_for_job(job, _pq)
        if not counts and status in ("done", "rendered") \
                and canonical_kind:
            counts = {_pq.KIND_LEDGER_ROUTES[canonical_kind][0]: 1}
        for route, amount in sorted(counts.items()):
            # Teesri trial: dedupe job:route roz ka tha, same
            # job ki retry call ledger mein kabhi ginti hi nahi
            # thi, cap 4 lagta hi nahi tha. Run-id + retry se
            # har asal run ginega, ek run ke do pass nahi.
            _run_id = str((env or {}).get("GITHUB_RUN_ID")
                          or "local")
            _rc = job.get("retry_count")
            _rc = _rc if isinstance(_rc, int) \
                and not isinstance(_rc, bool) else 0
            dedupe = f"{job_id}:{route}:{_run_id}:r{_rc}"
            if dedupe in seen:
                continue
            seen.add(dedupe)
            entry = _pq.record_route_usage(
                ledger["usage"], route, env, amount=amount)
            entry["id"] = job_id
            entry["kind"] = canonical_kind
            entry["amount"] = amount
            recorded.append(entry)
        # Script usage: job mein script saboot ho aur script route
        # upar asal route mein gin na chuka ho.
        script = job.get("script")
        if isinstance(script, str) and script.strip() \
                and canonical_kind != "script" \
                and status in ("done", "rendered"):
            # A48: script dedupe bina run-id tha — retry ki asal
            # script call kabhi gini nahi jaati thi.
            _srun = str((env or {}).get("GITHUB_RUN_ID") or "local")
            _src = job.get("retry_count")
            _src = _src if isinstance(_src, int) \
                and not isinstance(_src, bool) else 0
            dedupe = f"{job_id}:script:{_srun}:r{_src}"
            if dedupe not in seen and f"{job_id}:script" not in seen_old:
                seen.add(dedupe)
                script_route = _pq.canonical_actual_route(
                    job.get("script_route"))
                if script_route and script_route in counts:
                    pass  # asal route mein gin chuka
                elif script_route:
                    entry = _pq.record_route_usage(
                        ledger["usage"], script_route, env)
                    entry["id"] = job_id
                    entry["kind"] = "script"
                    recorded.append(entry)
                else:
                    entry = _pq.record_kind_usage(
                        ledger["usage"], "script", env)
                    entry["id"] = job_id
                    recorded.append(entry)
    # A48: sorted[-500:] arbitrary id gira deta tha, 600 ke baad
    # double-count. Kram barkarar + cap 2000.
    _ordered = list(ledger["recorded_ids"])
    for _rid in seen:
        if _rid not in _ordered:
            _ordered.append(_rid)
    ledger["recorded_ids"] = _ordered[-2000:]
    return {"date": ledger["date"],
            "status": _pq.usage_status(ledger["usage"], env),
            "warnings": _pq.quota_warnings(ledger["usage"], env),
            "recorded": recorded}


WAITING_STATUSES = (
    "waiting", "waiting_for_free_quota", "waiting_for_free_gpu",
    "waiting_for_lyrics", "waiting_for_vocal_review",
    "waiting_for_lyric_alignment", "qa_failed")


def _approval_pending_ready(value):
    if value is True:
        return True
    if isinstance(value, dict):
        return (value.get("status") == "pending"
                and value.get("probe_ok") is True
                and value.get("remote_verified") is True
                and value.get("package_ready") is True)
    return False


def _fallback_caption_problem(item):
    """Fallback render hua aur caption saboot nahi (False ya None)
    toh reviewable nahi — sab channel, fail-closed (Prompt4 Fix 2)."""
    if not isinstance(item, dict):
        return ""
    if not str(item.get("render_fallback") or "").strip():
        return ""
    if item.get("render_fallback_captions_ok") is not True:
        return "fallback render: caption gayab"
    return ""


def _ready_reviewable_item(item):
    # A12: ek shared kasauti (supabase_sync.reviewable_item)
    return supabase_sync.reviewable_item(item)


def _item_is_song(item):
    if not isinstance(item, dict):
        return False
    kinds = {str(item.get(k) or "").strip().lower()
             for k in ("kind", "generation_kind", "reel_kind")}
    return bool(kinds & {"song", "song_reel", "song_master",
                         "song_video", "gaana", "gaana_video"}
                or str(item.get("id") or "").startswith("snap-song-")
                or (isinstance(item.get("song_outputs"), dict)
                    and bool(item.get("song_outputs"))))


CARRY_FORWARD_MAX_AGE_DAYS = 7


def _item_is_fresh_for_carry(item, now=None,
                             max_age_days=CARRY_FORWARD_MAX_AGE_DAYS):
    """Carry-forward taazgi jaanch: sirf current week ya pichhle
    max_age_days dinon ke andar bana ready item hi carry ho.
    Date/week na mile toh fail-closed (False). State mutate nahi."""
    if not isinstance(item, dict):
        return False
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    elif isinstance(now, datetime.date) and not isinstance(
            now, datetime.datetime):
        now = datetime.datetime(
            now.year, now.month, now.day, tzinfo=datetime.timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    # Hafta IST se (weekly_song_id bhi IST): UTC now Somvaar
    # 00:00-05:30 IST mein pichhla hafta deta tha aur taaza ready
    # song carry-forward se gir jata tha (28 Dec 2026 jad).
    _ist_now = now.astimezone(
        datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    now_iso = _ist_now.isocalendar()
    now_week = (int(now_iso[0]), int(now_iso[1]))

    # Sirf bane hue waqt wale field — updated_at/target/scheduled
    # tareekh purane item ko taaza dikha sakti hai (Mercury audit).
    # A19: pehla field nahi, SABSE TAAZA tareekh jeetegi — purana
    # created + taaza generated wala asal ready item stale nahi.
    _dts = []
    for field in ("created_at", "requested_at",
                  "generated_at", "uploaded_at"):
        raw = item.get(field)
        if not isinstance(raw, str) or not raw.strip():
            continue
        s = raw.strip()
        try:
            if "T" in s or " " in s:
                dt = datetime.datetime.fromisoformat(
                    s.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=datetime.timezone.utc)
            else:
                d = datetime.date.fromisoformat(s[:10])
                dt = datetime.datetime(
                    d.year, d.month, d.day, tzinfo=datetime.timezone.utc)
            _dts.append(dt)
        except Exception:
            continue
    if _dts:
        age_days = (now - max(_dts)).total_seconds() / 86400.0
        return (-1.0 <= age_days <= float(max_age_days))

    # ID mein ISO week (e.g. snap-song-2026-W52) ya 8-digit date
    _iid = str(item.get("id") or "")
    _mw = re.search(r"(?<![0-9A-Za-z])(\d{4})-W(\d{2})(?![0-9A-Za-z])", _iid)
    if _mw:
        return (int(_mw.group(1)), int(_mw.group(2))) == now_week
    _md = re.search(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)", _iid)
    if _md:
        try:
            d = datetime.date(
                int(_md.group(1)), int(_md.group(2)), int(_md.group(3)))
            dt = datetime.datetime(
                d.year, d.month, d.day, tzinfo=datetime.timezone.utc)
            age_days = (now - dt).total_seconds() / 86400.0
            return (-1.0 <= age_days <= float(max_age_days))
        except ValueError:
            return False
    return False


def _ready_row_from_state(item, note):
    _iid = item.get("id")
    return {
        "id": _iid,
        # A9: channel khaali ho toh snap andaza nahi — khaali hi rahega.
        "channel": item.get("channel") or "",
        "kind": item.get("kind") or ("song" if _item_is_song(item)
                                      else "reel"),
        "generation_kind": item.get("generation_kind")
        or ("song_reel" if _item_is_song(item) else "reel"),
        "reel_kind": item.get("reel_kind")
        or ("song" if _item_is_song(item) else ""),
        "generation_status": str(
            item.get("generation_status") or "done").strip().lower(),
        "approval_pending": True,
        "package_ready": True,
        "remote_verified": True,
        "media_url": item.get("media_url"),
        "audio_url": item.get("audio_url"),
        "artifact": item.get("artifact") or "",
        "song_outputs": item.get("song_outputs"),
        "photo_proof": (item.get("photo_proof")
                        if isinstance(item.get("photo_proof"), list)
                        and item.get("photo_proof")
                        else [{k: e.get(k) for k in (
                            "line_id", "status", "provider", "model",
                            "sha256", "prompt_sha256", "reason_code")}
                            if isinstance(e, dict) else {}
                            for e in (item.get("photo_manifest")
                                      or item.get("editing_photo_proof")
                                      or [])[:64]]
                        if isinstance(item.get("photo_manifest")
                                      or item.get("editing_photo_proof"),
                                      list) else []),
        "visual_reviews": item.get("visual_reviews"),
        "quality": item.get("quality"),
        "probe": item.get("probe"),
        "render_fallback": item.get("render_fallback") or "",
        "render_fallback_captions_ok": item.get(
            "render_fallback_captions_ok"),
        "preview_only": False,
        "carried_forward": True,
        "carried_from_id": str(_iid or ""),
        "note": note,
    }


def _carry_forward_ready_song(jobs, state, now=None):
    """Done weekly song jo already Approval-ready AUR taaza hai, gate summary mein lao.

    Run #75 jad: pehle koi bhi song row (queued/blocked bhi) milte hi
    carry-forward band ho jata tha. Ab sirf tab band jab koi song row
    asal reviewable ho; state ka taaza ready song alag id ke saath carry hota
    hai taaki ek channel/row ki rukawat doosre ready item ko na giraye.
    Purana stale ready song carry nahi hoga (jhootha proof rok).
    """
    if not isinstance(jobs, list) or not isinstance(state, dict):
        return jobs
    if any(isinstance(j, dict) and _item_is_song(j)
           and _channel_of(j) == "snap"
           and _ready_reviewable_item(j) for j in jobs):
        return jobs
    existing_ids = {str(j.get("id") or "") for j in jobs
                    if isinstance(j, dict)}
    for coll in ("generation_jobs", "posts"):
        items = state.get(coll)
        if not isinstance(items, list):
            continue
        for item in items:
            if not _item_is_song(item) or not _ready_reviewable_item(item):
                continue
            # Run #79: song-carry channel-andha tha — doosre channel ka
            # song-jaisa item Snap song slot bhar sakta tha. Song sirf snap.
            if _channel_of(item) != "snap":
                continue
            if not _item_is_fresh_for_carry(item, now=now):
                continue
            if str(item.get("id") or "") in existing_ids:
                continue
            row = _ready_row_from_state(
                item, "ready weekly song state se carry-forward")
            row["kind"] = "song"
            row["generation_kind"] = "song_reel"
            row["reel_kind"] = "song"
            row["channel"] = "snap"
            return list(jobs) + [row]
    return jobs


def _carry_forward_ready_items(jobs, state, now=None, report=None):
    """Har channel ka state-ready AUR taaza item summary mein lao (run #75 jad).

    Ek channel ka blocked/queued row doosre channel ke ready item ko
    summary se nahi girata. Purana stale ready item carry nahi hota.
    Ready item ki state copy bilkul nahi chhui jati — sirf gate/proof
    ke liye row copy hoti hai.
    """
    jobs = _carry_forward_ready_song(jobs, state, now=now)
    if not isinstance(jobs, list) or not isinstance(state, dict):
        return jobs
    existing_ids = {str(j.get("id") or "") for j in jobs
                    if isinstance(j, dict)}
    have_ready = {
        _channel_of(j)  # A21: raw channel nahi, wahi pehchan jo gate ki
        for j in jobs
        if isinstance(j, dict) and _ready_reviewable_item(j)
        and not _item_is_song(j)
        and str(j.get("kind") or "").lower() not in (
            "photo_post", "photo-post", "thumbnail", "image")
    }
    for channel in ("snap", "editing", "ramtech"):
        if channel in have_ready:
            continue
        found = None
        for coll in ("generation_jobs", "posts"):
            items = state.get(coll)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                if _channel_of(item) != channel:
                    continue
                if _item_is_song(item) or not _ready_reviewable_item(item):
                    continue
                if not _item_is_fresh_for_carry(item, now=now):
                    # A20: expire chup-chaap nahi — wajah report mein.
                    if isinstance(report, list):
                        report.append({
                            "id": str(item.get("id") or ""),
                            "channel": channel,
                            "wajah": "carry expire: ready item "
                                     "7 din se purana, summary se hata"})
                    continue
                if not _item_photo_proof_verified(item):
                    # Run #83 jad: proof-less done item carry hokar
                    # gate par hamesha STUCK rehta tha, fresh
                    # generation kabhi hota hi nahi tha. Carry
                    # sirf verified proof wale ko.
                    if isinstance(report, list):
                        report.append({
                            "id": str(item.get("id") or ""),
                            "channel": channel,
                            "wajah": "carry band: photo_proof "
                                     "verified nahi, fresh "
                                     "generation chahiye"})
                    continue
                if str(item.get("kind") or "").lower() in (
                        "photo_post", "photo-post", "thumbnail", "image"):
                    continue
                if str(item.get("id") or "") in existing_ids:
                    continue
                found = item
                break
            if found is not None:
                break
        if found is not None:
            jobs = list(jobs) + [_ready_row_from_state(
                found, f"{channel} ready item state se carry-forward")]
            existing_ids.add(str(found.get("id") or ""))
            have_ready.add(channel)
    return jobs


def _queue_rows_or_blocked(value, pass_label, row_id="unknown"):
    """run_queued_jobs ka return ek hi kasauti se, dono pass mein.

    Jad (24 Dec fresh mock): pass-1 non-list par blocked row banta
    tha par usmein error/generation_error khaali tha (gate kehta
    tha 'wajah job error mein hai'), aur pass-2 non-list/non-dict
    chup-chaap [] ho jata tha — jobs=0, gate 'khaali raat, fail
    nahi' exit 0, asal nakami gayab. Ab dono pass: non-list ya
    non-dict row = blocked row, type samet wajah error mein.
    Asal run_queued_jobs hamesha list deta hai (summary=[]);
    non-list sirf toota contract/mock hai, isliye fail-closed.
    """
    if not isinstance(value, list):
        _wajah = (f"run_queued_jobs returned non-list "
                  f"({pass_label}, type={type(value).__name__})")
        return [{"generation_status": "blocked", "note": _wajah,
                 "error": _wajah, "generation_error": _wajah,
                 "reason_code": "QUEUE_NON_LIST", "id": row_id}]
    rows = []
    for _j in value:
        if isinstance(_j, dict):
            rows.append(_j)
        else:
            _wajah = (f"run_queued_jobs returned non-dict job "
                      f"({pass_label}, type={type(_j).__name__})")
            rows.append({"generation_status": "blocked",
                         "note": _wajah, "error": _wajah,
                         "generation_error": _wajah,
                         "reason_code": "QUEUE_NON_DICT_JOB",
                         "id": row_id})
    return rows


def _merge_pass2_rows(jobs, extra):
    """Pass-2 row merge: same-id par naya row jeete, par pass-1 ki
    blocked wajah na mite.

    Pass-2 mein wahi job dobara seed/queue hokar bina error ke
    row de deta tha aur purani row poori hat jati thi — gate
    wajah mein asal karan (quota/gate fail) gayab, sirf
    'not reviewable' bachta tha. Nayi row ke paas apni wajah ho
    toh wahi chalegi; khaali ho aur purani blocked/waiting wajah
    ho toh woh carry hogi. Done/uploaded nayi row par purani
    wajah nahi chipkegi (kaam ho gaya, purana fail bekaar hai).
    """
    jobs = [j for j in (jobs or []) if isinstance(j, dict)]
    extra = [j for j in (extra or []) if isinstance(j, dict)]
    _old_by_id = {str(j.get("id") or ""): j for j in jobs}
    for _new in extra:
        _old = _old_by_id.get(str(_new.get("id") or ""))
        if not _old or _old is _new:
            continue
        _new_status = str(
            _new.get("generation_status") or "").strip().lower()
        if _new_status in ("done", "uploaded"):
            continue
        _old_status = str(
            _old.get("generation_status") or "").strip().lower()
        if not (_old_status == "blocked"
                or _old_status == "qa_failed"
                or _old_status.startswith("waiting")):
            continue
        _old_wajah = str(_old.get("generation_error")
                         or _old.get("error")
                         or _old.get("note") or "").strip()
        _new_wajah = str(_new.get("generation_error")
                         or _new.get("error")
                         or _new.get("note") or "").strip()
        if _new_status == "queued" and _old_wajah:
            # Run #70 song jad: pass-2 deadline par job wapas queued
            # hua aur uski 'deadline' wajah ne pass-1 blocked wajah
            # daba di — asal karan diagnostics se gayab. Queued row
            # par pass-1 wajah bhi rakho.
            if _new_wajah and _old_wajah not in _new_wajah:
                _merged = (f"pass1: {_old_wajah} | pass2: "
                           f"{_new_wajah}")
                _new["generation_error"] = _merged
                _new["error"] = _merged
            elif not _new_wajah:
                _new["generation_error"] = _old_wajah
                if not _new.get("error"):
                    _new["error"] = _old_wajah
        elif _old_wajah and not _new_wajah:
            _new["generation_error"] = _old_wajah
            if not _new.get("error"):
                _new["error"] = _old_wajah
        if _old.get("ready_blocked_wajah") \
                and not _new.get("ready_blocked_wajah"):
            _new["ready_blocked_wajah"] = _old["ready_blocked_wajah"]
    _extra_by_id = {str(j.get("id") or ""): j for j in extra}
    return [j for j in jobs
            if str(j.get("id") or "") not in _extra_by_id] + extra


def _channel_of(job):
    """Row ka channel: field, warna kind/id se pehchan (RamTech row
    channel khaali hone se gate use dhoondh hi nahi pata tha)."""
    ch = str(job.get("channel") or "").strip().lower()
    if ch in ("snap", "editing", "ramtech"):
        return ch
    kind = str(job.get("kind") or job.get("generation_kind")
               or "").strip().lower()
    jid = str(job.get("id") or "").lower()
    # A18: substring andaza nahi ("snapshot" mein snap ghus jata
    # tha) — id ke token hi pehchan hain. A9: kind=song akela
    # snap ka saboot nahi, channel field lazmi hai gaane ke liye.
    _tokens = set(re.split(r"[^a-z0-9]+", jid)) - {""}
    if kind == "ramtech" or "ramtech" in _tokens:
        return "ramtech"
    if kind == "editing" or "editing" in _tokens \
            or "framewala" in _tokens:
        return "editing"
    if kind in ("shayari", "bakchodi", "comedy") or "snap" in _tokens:
        return "snap"
    return ch


def _gate_verdict_core(summary, event="schedule"):
    """Nightly gate ka ek sach: waiting job = intezaar, fail nahi.

    Pehle ek waiting song (vocal/alignment/quota) poore run ko laal
    kar deta tha, chahe baaki generation aage badhi ho. Ab:
    - koi done job hai -> pass (waiting saath mein chal sakta hai)
    - sirf waiting/queued hai -> pass + warning (agla run chalega)
    - photo-only done hai -> MP4 saboot lazmi nahi
    - blocked hi blocked, kuch done/waiting nahi -> fail
    - summary hi nahi/error -> fail
    Wapas {exit_code, verdict, wajah, mp4_required, song_waiting}.
    """
    if not isinstance(summary, dict) or summary.get("error"):
        return {"exit_code": 1, "verdict": "fail",
                "wajah": "nightly summary/error — asal fail",
                "mp4_required": False, "song_waiting": False,
                "approval_ready": 0, "preview_ready": 0}
    _sb = summary.get("supabase")
    # Pehla upsert fail + final upsert safal: poora state Approval tak
    # pahunch chuka hai, synced=False sirf pehle fail ka sach hai —
    # gate laal karna jhootha false-fail hoga (20 Dec audit).
    if (isinstance(_sb, dict) and _sb.get("synced") is False
            and not _sb.get("final_upsert_ok")):
        # Run #93 jad: wajah mein asal sync error hi nahi tha aur
        # ginati gayab thi — annotation approval_ready=None bolti
        # rahi, asal HTTP/conflict wajah auth-wale log ke peeche
        # chhupi rahi. Ab error (scrubbed) + asal ginati wajah
        # ke saath annotation mein jayegi.
        _errs = []
        for _e in (_sb.get("error"), _sb.get("first_upsert_error"),
                   summary.get("upsert_error")):
            _e = _scrub_secrets(str(_e or "")).strip()
            if _e and _e not in _errs:
                _errs.append(_e[:300])
        _jobs = [j for j in summary.get("generation_jobs") or []
                 if isinstance(j, dict)]
        _ready = len({str(j.get("id") or "") for j in _jobs
                      if _ready_reviewable_item(j)
                      and str(j.get("id") or "")})
        _preview = len({str(j.get("id") or "") for j in _jobs
                        if str(j.get("id") or "")
                        and j.get("preview_only") is True
                        and str(j.get("media_url") or "").startswith(
                            "https://")
                        and not _ready_reviewable_item(j)})
        return {"exit_code": 1, "verdict": "fail",
                "wajah": "Supabase sync fail — Approval tak kuch "
                         "nahi pahuncha"
                         + ("; asal error: " + " | ".join(_errs)
                            if _errs else
                            "; asal error summary mein nahi hai"),
                "mp4_required": False, "song_waiting": False,
                "approval_ready": _ready,
                "preview_ready": _preview}
    # A7: carry exception gate padhta hi nahi tha — ready item
    # summary se gayab aur gate phir bhi pass ho sakta tha.
    _carry_err = summary.get("carry_forward_error") or \
        summary.get("carry_forward_error_pass2")
    if _carry_err:
        return {"exit_code": 1, "verdict": "fail",
                "wajah": "carry-forward error — ready item summary "
                         "tak nahi pahuncha: " + str(_carry_err)[:300],
                "mp4_required": False, "song_waiting": False,
                "approval_ready": 0, "preview_ready": 0}
    jobs = [j for j in summary.get("generation_jobs") or []
            if isinstance(j, dict)]
    # A14: gate summary ke daave ko final state se parkhe — state
    # mein wahi id reviewable na ho toh state jeetega, summary nahi.
    _state_jobs = summary.get("state_jobs")
    if isinstance(_state_jobs, list):
        _state_by_id = {str(x.get("id") or ""): x
                        for x in _state_jobs if isinstance(x, dict)}
        for _j in jobs:
            if _ready_reviewable_item(_j):
                _sj = _state_by_id.get(str(_j.get("id") or ""))
                if _sj is None or not _ready_reviewable_item(_sj):
                    return {"exit_code": 1, "verdict": "fail",
                            "wajah": "state jeeta: summary ready "
                                     "bolta hai par final state mein "
                                     + str(_j.get("id") or "?")
                                     + " reviewable nahi",
                            "mp4_required": False,
                            "song_waiting": False,
                            "approval_ready": 0, "preview_ready": 0}
    for _j in jobs:
        if not str(_j.get("channel") or "").strip():
            _j["channel"] = _channel_of(_j)
    def _st(j):
        return str(j.get("generation_status") or "").strip().lower()
    done = [j for j in jobs if _st(j) in ("done", "rendered")]
    # qa_failed/failed terminal FAIL hain, intezaar nahi — inhe waiting
    # mein na daalo, warna sirf QA-fail song wali raat "waiting,
    # exit 0" pass ho jaati thi (koi done nahi, asal fail). Run #58 jad.
    _failed_st = ("qa_failed", "failed")
    failed = [j for j in jobs if _st(j) in _failed_st]
    waiting = [j for j in jobs
               if j not in failed
               and (_st(j) in WAITING_STATUSES
                    or _st(j).startswith("waiting")
                    or str(j.get("song_wait_status") or "").strip())]
    blocked = [j for j in jobs if _st(j) == "blocked"] + failed
    queued = [j for j in jobs if _st(j) == "queued"]
    mp4_done = [j for j in done
                if str(j.get("artifact") or "").lower().endswith(".mp4")
                or (isinstance(j.get("song_outputs"), dict)
                    and j["song_outputs"].get("long"))]
    song_waiting = any(
        str(j.get("kind") or "") in ("song", "song_reel", "song_master")
        or j.get("song_wait_status") for j in waiting)
    # #41: SUCCESS par Approval khaali — gate wajah mein Approval
    # READY (approval_pending) aur preview-review ginati saaf.
    # Gehri jaanch 22 Dec: dict approval_pending truthy ginne se
    # fail-proof wala item bhi approval_ready mein gin jata tha
    # (annotation READY se zyada). Wahi sakht kasauti jo
    # carry-forward mein hai: True bool, ya dict status=pending
    # + probe_ok/remote_verified/package_ready teeno True.
    def _approval_ready_ok(j):
        _ap = j.get("approval_pending")
        return _ap is True or (
            isinstance(_ap, dict)
            and _ap.get("status") == "pending"
            and _ap.get("probe_ok") is True
            and _ap.get("remote_verified") is True
            and _ap.get("package_ready") is True)
    # Run #81: ek canonical kasauti — approval_ready wahi item ginta
    # hai jo asal Approval mein reviewable hai (supabase_sync.
    # reviewable_item: package_ready + remote_verified + approval +
    # https media). Pehle yahan adhoora _approval_ready_ok + media_url
    # ginta tha aur carry/cleanup se milta nahi tha — run #80 mein
    # approval_ready=3 par koi bhi package_ready nahi tha.
    # Guarantee2-C: duplicate row (carry+pass merge) ek hi package
    # do baar gin deti thi — ginati asal reviewable id se.
    approval_ready = len({
        str(j.get("id") or "") for j in jobs
        if _ready_reviewable_item(j) and str(j.get("id") or "")}) \
        + sum(1 for j in jobs if _ready_reviewable_item(j)
              and not str(j.get("id") or ""))
    # preview_ready sirf preview-only cards — jo approval_ready mein
    # gin gaye woh dobara nahi ginenge (ginati takraye nahi).
    def _preview_ok(j):
        return (True
                and j.get("preview_only") is True
                and str(j.get("media_url") or "").startswith(
                    "https://")
                and not _ready_reviewable_item(j))
    preview_ready = len({
        str(j.get("id") or "") for j in jobs
        if str(j.get("id") or "") and _preview_ok(j)}) + sum(
        1 for j in jobs
        if not str(j.get("id") or "") and _preview_ok(j))
    if summary.get("proof_bundle_required") is True:
        missing = []

        def _verified_photo_proof(job):
            return _proof_list_verified(job.get("photo_proof"))

        def _verified_visual_review_proof(job, photo_proof):
            reviews = job.get("visual_reviews")
            if not isinstance(reviews, list) or len(reviews) != len(photo_proof):
                return False
            by_line = {}
            for review in reviews:
                if not isinstance(review, dict):
                    return False
                line_id = review.get("line_id")
                if (isinstance(line_id, bool)
                        or not isinstance(line_id, int)
                        or line_id < 0
                        or line_id in by_line):
                    return False
                by_line[line_id] = review
            for index in range(len(photo_proof)):
                review = by_line.get(index)
                if not isinstance(review, dict):
                    return False
                if not re.fullmatch(
                        r"[a-fA-F0-9]{64}",
                        str(review.get("image_sha256") or "")):
                    return False
                if (review.get("subject_match") is not True
                        or review.get("photorealistic") is not True
                        or review.get("detail_ok") is not True
                        or review.get("natural_appearance") is not True
                        or review.get("anatomy_ok") is not True
                        or review.get("text_free") is not True
                        or review.get("face_status") not in
                        ("not_present", "uncropped")):
                    return False
            return True

        def _reviewable(job):
            # A12: ek shared kasauti — gate/carry/cleanup alag nahi.
            return _ready_reviewable_item(job)

        _carried_used = []
        _fallback_used = []
        # Run #81 P0-3: har package ka alag verdict — ready item gayab
        # na ho, atka item ready na dikhe; stuck ki asal per-line wajah
        # saaf rahe.
        packages = {}

        def _mark_stuck(pkg, msg):
            missing.append(msg)
            cur = packages.get(pkg)
            if isinstance(cur, dict) and cur.get("status") == "STUCK":
                cur["wajah"] = (str(cur.get("wajah") or "") + "; "
                                + msg)[:1500]
            else:
                packages[pkg] = {"status": "STUCK",
                                 "wajah": str(msg)[:1500]}

        def _photo_gap_details(job):
            proof = job.get("photo_proof")
            if not isinstance(proof, list) or not proof:
                return ["photo_proof missing"]
            gaps = []
            for idx, item in enumerate(proof):
                if not isinstance(item, dict):
                    gaps.append(f"line {idx + 1}: photo_proof malformed")
                    continue
                lid = item.get("line_id")
                ln = (lid + 1 if isinstance(lid, int)
                      and not isinstance(lid, bool) else idx + 1)
                probs = []
                if item.get("status") != "ready":
                    probs.append("status=" + str(
                        item.get("status") or "missing"))
                if item.get("reason_code"):
                    probs.append("reason=" + str(item["reason_code"]))
                if (item.get("provider"), item.get("model")) not in (
                        _approved_pm()
                        | {("asal-before-after", "asal-photo")}):
                    probs.append("provider/model proof missing")
                if not re.fullmatch(
                        r"[a-fA-F0-9]{64}",
                        str(item.get("sha256") or "")):
                    probs.append("sha256 missing")
                if not re.fullmatch(
                        r"[a-fA-F0-9]{64}",
                        str(item.get("prompt_sha256") or "")):
                    probs.append("prompt_sha256 missing")
                if probs:
                    gaps.append(f"line {ln}: " + ", ".join(probs))
            return gaps or ["photo proof incomplete"]

        def _visual_gap_details(job):
            reviews = job.get("visual_reviews")
            proof = job.get("photo_proof")
            n = (len(proof) if isinstance(proof, list) and proof else
                 len(reviews) if isinstance(reviews, list) else 0)
            by_line = {}
            if isinstance(reviews, list):
                for rv in reviews:
                    if (isinstance(rv, dict)
                            and isinstance(rv.get("line_id"), int)
                            and not isinstance(rv.get("line_id"), bool)):
                        by_line[rv["line_id"]] = rv
            gaps = []
            for idx in range(n):
                rv = by_line.get(idx)
                if not isinstance(rv, dict):
                    gaps.append(f"line {idx + 1}: visual review missing")
                    continue
                bad = [f for f in (
                    "subject_match", "photorealistic", "detail_ok",
                    "natural_appearance", "anatomy_ok", "text_free")
                    if rv.get(f) is not True]
                if rv.get("face_status") not in ("not_present",
                                                  "uncropped"):
                    bad.append("face_status=" + str(
                        rv.get("face_status") or "uncertain"))
                if bad:
                    why = str(rv.get("reason") or "").strip()[:160]
                    gaps.append(f"line {idx + 1}: " + ",".join(bad)
                                + (f" ({why})" if why else ""))
            if (not gaps and isinstance(reviews, list)
                    and isinstance(proof, list)
                    and len(reviews) != len(proof)):
                gaps.append(f"visual review count {len(reviews)} != "
                            f"photo count {len(proof)}")
            return gaps or ["visual review proof missing"]

        def _is_song_job(job):
            kind = str(job.get("kind") or "").lower()
            gk = str(job.get("generation_kind") or "").lower()
            rk = str(job.get("reel_kind") or "").lower()
            outputs = job.get("song_outputs")
            return (kind in ("song", "song_reel", "song_master")
                    or gk in ("song", "song_reel", "song_master",
                              "song_video", "gaana_video")
                    or rk == "song"
                    or str(job.get("id") or "").startswith("snap-song-")
                    or str(job.get("route") or "").lower().startswith("ace-")
                    or bool(job.get("song_wait_status"))
                    or (isinstance(outputs, dict)
                        and "long" in outputs))

        _short_kinds = ("reel", "reels", "shayari", "bakchodi",
                        "comedy", "editing", "ramtech", "")
        reels = {}
        for j in done:
            if _is_song_job(j):
                continue
            # photo_post/thumbnail asal short ko na hataye; ek
            # channel par reviewable reel hi jeete (last-wins band).
            _jkind = str(j.get("kind") or "").lower()
            _jgen = str(j.get("generation_kind") or "").lower()
            if _jkind in ("photo_post", "photo-post", "thumbnail",
                          "image") or _jgen in (
                              "photo_post", "photo-post", "thumbnail"):
                continue
            if _jkind not in _short_kinds and _jgen not in (
                    "reel", "reels"):
                continue
            _ch_key = str(j.get("channel") or "").lower()
            _prev = reels.get(_ch_key)
            if _prev is None or (_reviewable(j)
                                 and not _reviewable(_prev)):
                reels[_ch_key] = j
        for channel in ("snap", "editing", "ramtech"):
            reel = reels.get(channel)
            # Prompt4 niyam (23 Dec, Rishabh pakka): sirf PURANA
            # (stale) carried item gate rokega — stale item carry
            # hi nahi hota (_item_is_fresh_for_carry). TAAZA ready
            # carried item current blocked/queued row ke saath bhi
            # ready gina jayega; annotation mein "carried: <id>"
            # ke saath current row ki haalat bhi dikhegi taaki
            # nakami chhupe nahi, par proof jhootha fail bhi na ho.
            _ch_current_bad = any(
                str(j.get("channel") or "").lower() == channel
                and not _is_song_job(j)
                and j.get("carried_forward") is not True
                and str(j.get("generation_status") or "").strip().lower()
                in ("blocked", "failed", "qa_failed", "error", "queued")
                for j in jobs if isinstance(j, dict))
            if reel is not None and _reviewable(reel):
                if reel.get("carried_forward") is True:
                    _carried_used.append(
                        "carried: " + str(reel.get("carried_from_id")
                                          or reel.get("id") or channel)
                        + (" (current row blocked/queued, taaza carried "
                           "ready gina gaya)" if _ch_current_bad else ""))
                if str(reel.get("render_fallback") or "").strip():
                    _fallback_used.append(
                        "fallback: " + str(reel.get("id") or channel))
            if reel is None or not _reviewable(reel):
                _fb_prob = (_fallback_caption_problem(reel)
                            if isinstance(reel, dict) else "")
                if _fb_prob:
                    _mark_stuck(
                        channel,
                        channel + " short not reviewable in Approval ["
                        + _fb_prob + "]")
                    continue
                # Run #50 jad: wajah sirf 'not reviewable' thi, asal
                # karan (quality/awaaz/upload) log mein kahin nahi --
                # har baar andaza lagana padta tha. Ab har short ki
                # status + error wajah mein saath jayegi.
                _why = ""
                _cand = reel
                if _cand is None:
                    # Freebuff-4: gate pehli row (photo_post) dikha
                    # raha tha, asal short job peeche tha.
                    # Run #66 jad: test-reel queued skip row (kind
                    # khaali) candidate bankar asal real row ki
                    # wajah daba deti thi — skip row candidate
                    # kabhi nahi, real row ki wajah dikhegi.
                    def _is_test_skip(j):
                        # Queued test-reel chali hi nahi (core-skip/
                        # limit) — uski scheduling wajah asal fail
                        # nahi hai. Blocked/done test-reel candidate
                        # ban sakti hai.
                        return (
                            str(j.get("id") or "").startswith(
                                "test-reel-")
                            and str(j.get("generation_status") or ""
                                    ).strip().lower() == "queued")
                    _cand = next(
                        (j for j in jobs
                         if not _is_test_skip(j)
                         and str(j.get("channel") or "").lower()
                         == channel
                         and str(j.get("kind") or "").lower()
                         in _short_kinds), None) or next(
                        (j for j in jobs
                         if not _is_test_skip(j)
                         and str(j.get("channel") or "").lower()
                         == channel), None)
                if isinstance(_cand, dict):
                    _why = (" [" + str(
                        _cand.get("generation_status") or "?")
                        + ": " + str(
                            _cand.get("ready_blocked_wajah")
                            or _cand.get("error")
                            or _cand.get("generation_error") or "")[:300]
                        + " | approval_pending="
                        + str(_cand.get("approval_pending"))
                        + " package_ready="
                        + str(_cand.get("package_ready"))
                        + " remote_verified="
                        + str(_cand.get("remote_verified"))
                        + " media_url="
                        + ("hai" if str(_cand.get("media_url")
                                         or "").startswith("https://")
                           else "nahi")
                        + " preview_error="
                        + str(_cand.get("preview_upload_error")
                              or "-")[:200] + "]")
                    if _cand.get("photo_proof"):
                        _why += (" | photo_proof_gaps=" + "; ".join(
                            _photo_gap_details(_cand)))
                    if _cand.get("visual_reviews"):
                        _why += (" | visual_gaps=" + "; ".join(
                            _visual_gap_details(_cand)))
                if not _why:
                    _why = (" [job chala hi nahi: is run mein "
                            + channel + " ki koi row nahi mili; "
                            "seed/carry bhi nahi hua]")
                _mark_stuck(channel, channel
                            + " short not reviewable in Approval"
                            + _why)
                continue
            if (channel == "snap"
                    and not _verified_photo_proof(reel)):
                _mark_stuck(
                    "snap", "Snap short missing verified per-line photo "
                    "proof [" + "; ".join(_photo_gap_details(reel))
                    + "]")
            if (channel == "snap"
                    and not _verified_visual_review_proof(
                        reel, reel.get("photo_proof"))):
                _mark_stuck(
                    "snap", "Snap short missing verified visual review ["
                    + "; ".join(_visual_gap_details(reel)) + "]")
            if channel == "ramtech":
                # A13: RamTech photo proof lazmi — bina proof gate
                # pass ho jata tha.
                if not _verified_photo_proof(reel):
                    _mark_stuck(
                        "ramtech", "ramtech short missing verified "
                        "real-photo proof ["
                        + "; ".join(_photo_gap_details(reel)) + "]")
                elif not _verified_visual_review_proof(
                        reel, reel.get("photo_proof")):
                    _mark_stuck(
                        "ramtech", "ramtech short missing verified "
                        "visual review ["
                        + "; ".join(_visual_gap_details(reel)) + "]")
            if channel == "editing":
                # Run #48 jad: editing bina real-photo proof ke
                # gate pass ho jata tha. Ek asal photo, usi ka
                # proof + visual review lazmi.
                if not _verified_photo_proof(reel):
                    _mark_stuck(
                        "editing", "editing short missing verified "
                        "real-photo proof ["
                        + "; ".join(_photo_gap_details(reel)) + "]")
                elif not _verified_visual_review_proof(
                        reel, reel.get("photo_proof")):
                    _mark_stuck(
                        "editing", "editing short missing verified "
                        "visual review ["
                        + "; ".join(_visual_gap_details(reel)) + "]")

        songs = [j for j in done if _is_song_job(j)]
        song = next((j for j in songs if _reviewable(j)), None)
        if song is None:
            # Run #51: wajah sirf 'not reviewable' thi, asal karan
            # (quota/QA/upload) kahin nahi -- status + error saath.
            _song_cands = [j for j in jobs if _is_song_job(j)]
            def _song_rank(j):
                _stj = str(j.get("generation_status") or "").lower()
                _prio = (0 if _stj.startswith("waiting") else
                         1 if _stj in ("blocked", "failed", "done") else
                         2 if _stj == "queued" else 3)
                return (_prio, )
            _scand = (sorted(_song_cands, key=_song_rank)[0]
                      if _song_cands else None)
            _swhy = ""
            if isinstance(_scand, dict):
                _so = _scand.get("song_outputs")
                _so_haal = ",".join(
                    f"{_k}:"
                    + (str((_so.get(_k) or {}).get("upload_status")
                           or "-")
                       if isinstance(_so, dict) else "-")
                    for _k in ("teaser", "long", "mp3"))
                _swhy = (" [" + str(
                    _scand.get("generation_status") or "?")
                    + ": " + str(
                        _scand.get("ready_blocked_wajah")
                        or _scand.get("error")
                        or _scand.get("generation_error")
                        or "")[:300]
                    + " | approval_pending="
                    + str(_scand.get("approval_pending"))
                    + " package_ready="
                    + str(_scand.get("package_ready"))
                    + " outputs=" + _so_haal
                    + " preview_error="
                    + str(_scand.get("preview_upload_error")
                          or "-")[:200] + "]")
                if _scand.get("photo_proof"):
                    _swhy += (" | photo_proof_gaps=" + "; ".join(
                        _photo_gap_details(_scand)))
                if _scand.get("visual_reviews"):
                    _swhy += (" | visual_gaps=" + "; ".join(
                        _visual_gap_details(_scand)))
            if not _swhy:
                _swhy = " [gaana job chala hi nahi: koi song row nahi]"
            _mark_stuck("song",
                        "song video package not reviewable in Approval"
                        + _swhy)
        else:
            if song.get("carried_forward") is True:
                _carried_used.append(
                    "carried: " + str(song.get("carried_from_id")
                                      or song.get("id") or "song"))
            outputs = song.get("song_outputs")
            for name in ("teaser", "long", "mp3"):
                asset = outputs.get(name) if isinstance(outputs, dict) else None
                if (not isinstance(asset, dict)
                        or asset.get("upload_status") != "uploaded"
                        or asset.get("remote_verified") is not True
                        or not str(asset.get("media_url") or "").startswith(
                            "https://")):
                    _mark_stuck(
                        "song",
                        "song " + name + " missing verified upload")
            if not _verified_photo_proof(song):
                _mark_stuck(
                    "song", "song missing verified per-line photo proof ["
                    + "; ".join(_photo_gap_details(song)) + "]")
            elif not _verified_visual_review_proof(
                    song, song.get("photo_proof")):
                _mark_stuck(
                    "song", "song missing verified visual review ["
                    + "; ".join(_visual_gap_details(song)) + "]")
        # Har package ka ek verdict: jo missing nahi woh READY.
        for _chk in ("snap", "editing", "ramtech"):
            if _chk in packages:
                continue
            _rr = reels.get(_chk)
            if isinstance(_rr, dict) and _reviewable(_rr):
                packages[_chk] = {"status": "READY", "wajah": ""}
            else:
                packages[_chk] = {"status": "STUCK",
                                 "wajah": "short not reviewable"}
        if "song" not in packages:
            packages["song"] = (
                {"status": "READY", "wajah": ""}
                if song is not None else
                {"status": "STUCK",
                 "wajah": "song package not reviewable"})
        _pkg_extra = {
            "packages": packages,
            "ready_packages": [k for k, v in packages.items()
                               if isinstance(v, dict)
                               and v.get("status") == "READY"],
            "stuck_packages": {
                k: str(v.get("wajah") or "")[:1500]
                for k, v in packages.items()
                if isinstance(v, dict) and v.get("status") != "READY"}}
        _notes_extra = _carried_used + _fallback_used
        _notes_tail = (
            " | " + "; ".join(_notes_extra) if _notes_extra else "")
        if missing:
            # Rishabh 25 Dec: sab alag — jo READY hai woh Approval
            # tak, jo atka sirf wahi retry wajah ke saath. Quality
            # kasauti dheeli nahi: atka package ready nahi gina jayega.
            # Kuch bhi ready nahi = fail barkarar (jhootha pass nahi).
            _ready_pkgs = _pkg_extra["ready_packages"]
            if _ready_pkgs and approval_ready > 0:
                return {"exit_code": 0, "verdict": "partial_pass",
                        "wajah": ("partial pass: ready "
                                  + ",".join(_ready_pkgs)
                                  + " Approval tak; atke retry: "
                                  + "; ".join(missing) + _notes_tail),
                        "mp4_required": bool(mp4_done),
                        "song_waiting": song_waiting,
                        "approval_ready": approval_ready,
                        "preview_ready": preview_ready,
                        "retry_packages": _pkg_extra["stuck_packages"],
                        **_pkg_extra}
            return {"exit_code": 1, "verdict": "fail",
                    "wajah": "proof bundle incomplete: " + "; ".join(missing)
                             + _notes_tail,
                    "mp4_required": False, "song_waiting": song_waiting,
                    "approval_ready": approval_ready,
                    "preview_ready": preview_ready,
                    "retry_packages": _pkg_extra["stuck_packages"],
                    **_pkg_extra}
        return {"exit_code": 0, "verdict": "pass",
                "wajah": "four-item proof bundle: three channel shorts + "
                         "verified song teaser/long/MP3 and per-line photos; "
                         "all remotely verified and Approval READY"
                         + _notes_tail,
                "mp4_required": True, "song_waiting": False,
                "approval_ready": approval_ready,
                "preview_ready": preview_ready, **_pkg_extra}
    # 4th trial C5: schedule gate jhootha green deta tha — 1 photo
    # done + 2 channel blocked + Approval READY 0 par bhi pass.
    # Blocked asal fail hai; done par Approval/preview dono khaali
    # matlab media Approval pahuncha hi nahi.
    if blocked:
        return {"exit_code": 1, "verdict": "fail",
                "wajah": (f"{len(blocked)} blocked, {len(done)} done, "
                          f"{len(waiting)} waiting, Approval READY "
                          f"{approval_ready} — blocked job ki asal "
                          "wajah job error mein hai"),
                "mp4_required": bool(mp4_done),
                "song_waiting": song_waiting,
                "approval_ready": approval_ready,
                "preview_ready": preview_ready}
    if done and approval_ready == 0 and preview_ready == 0:
        return {"exit_code": 1, "verdict": "fail",
                "wajah": (f"{len(done)} done par Approval READY 0 aur "
                          "preview-review 0 — media Approval tak "
                          "nahi pahuncha, jhootha pass nahi"),
                "mp4_required": bool(mp4_done),
                "song_waiting": song_waiting,
                "approval_ready": 0, "preview_ready": 0}
    if done:
        _done_ch = {_channel_of(j) for j in done}
        _gayab = [c for c in ("snap", "editing", "ramtech")
                  if c not in _done_ch]
        # Guarantee2-C (Mercury audit): channel gayab / gaana
        # waiting-queued par bhi "pass" aata tha aur wajah
        # annotation mein jaati hi nahi thi — atka package green
        # ke peeche chhup jata tha. Ab partial_pass (exit 0,
        # warning annotation, per-job wajah saath).
        _atke = waiting + queued
        _atke_wajah = "; ".join(
            str(j.get("id") or "?") + " "
            + str(j.get("generation_status") or "?") + ": "
            + str(j.get("ready_blocked_wajah") or j.get("error")
                  or j.get("generation_error") or "")[:220]
            for j in _atke[:6])
        _partial = bool(_gayab or _atke)
        return {"exit_code": 0,
                "verdict": "partial_pass" if _partial else "pass",
                "wajah": (f"{len(done)} done, {len(waiting)} waiting, "
                          f"{len(queued)} queued, "
                          + (f"channel gayab: {','.join(_gayab)}; "
                             if _gayab else "")
                          + (f"atke: {_atke_wajah}; "
                             if _atke_wajah else "")
                          + f"Approval READY "
                          f"{approval_ready}, preview-review "
                          f"{preview_ready} — generation aage "
                          "badhi, waiting agle run mein chalega"),
                "mp4_required": bool(mp4_done),
                "song_waiting": song_waiting,
                "approval_ready": approval_ready,
                "preview_ready": preview_ready}
    if waiting or queued:
        _w_wajah = "; ".join(
            str(j.get("id") or "?") + " "
            + str(j.get("generation_status") or "?") + ": "
            + str(j.get("ready_blocked_wajah") or j.get("error")
                  or j.get("generation_error") or "")[:220]
            for j in (waiting + queued)[:6])
        return {"exit_code": 0, "verdict": "waiting",
                "wajah": (f"koi done nahi, Approval READY 0, par "
                          f"{len(waiting)} waiting/{len(queued)} queued "
                          f"hai, preview-review {preview_ready} — "
                          "intezaar fail nahi, agla run chalega; "
                          + (f"atke: {_w_wajah}" if _w_wajah
                             else "asal wajah har job ke error "
                                  "mein hai")),
                "mp4_required": False, "song_waiting": song_waiting,
                "approval_ready": 0, "preview_ready": preview_ready}
    # Koi job hi nahi: dispatch par saboot maanga gaya tha toh fail,
    # schedule par khaali raat laal nahi.
    if event == "workflow_dispatch":
        return {"exit_code": 1, "verdict": "fail",
                "wajah": "dispatch run mein koi generation job nahi — "
                         "saboot nahi bana",
                "mp4_required": False, "song_waiting": False}
    return {"exit_code": 0, "verdict": "waiting",
            "wajah": "koi job queue nahi thi — khaali raat, fail nahi",
            "mp4_required": False, "song_waiting": False}



# Teen-fix 22 Dec + Guarantee-C 28 Dec: gaana deadline/pre-phase.
# Deadline ghadi run-shuru se 100 min barkarar hai (step-kill
# 110 min). Gaane ka reserve ab asal worst-case hai
# (generation_jobs.song_reserve_minutes: kaggle poll 35 + HF
# fallback 9 + vocal 6 + render 12 = 62 min), matlab minute ~38
# tak shuru lazmi. Non-proof pre-phase (thumbnails, storage
# cleanup, competitors, analytics) ka HARD CAP 8 min hai: gaana
# pending ho aur 8 min paar hon toh har non-proof phase skip —
# pehle 20 min cap par ek phase 19ve minute shuru hokar reserve
# kha jata tha. Weekly/seed/quota/proof raaste barkarar.
_SONG_PREPHASE_SKIP_AFTER_MIN = 8.0


def _song_pending(state, env):
    """Is run mein gaana banna hai kya (seed hoga ya queued hai)."""
    try:
        if (_env_get(env, "ENSURE_REEL_JOB") == "true"
                and str(_env_get(env, "ACE_LYRICS") or "").strip()):
            return True
        if _env_get(env, "WEEKLY_QUEUE_ENABLED") == "true":
            return True
        if isinstance(state, dict):
            for _coll in ("posts", "generation_jobs"):
                _items = state.get(_coll)
                if not isinstance(_items, list):
                    continue
                for _it in _items:
                    if not isinstance(_it, dict):
                        continue
                    _id = str(_it.get("id") or "")
                    _kind = str(_it.get("kind") or "").lower()
                    if not (_id.startswith(("snap-song-", "song-reel-"))
                            or _kind in ("song", "song_reel",
                                         "song_master", "song_video")):
                        continue
                    _st = str(_it.get("generation_status")
                              or _it.get("status") or "").strip().lower()
                    if _st in ("queued", "blocked", "failed",
                               "qa_failed", "waiting",
                               "waiting_for_vocal_review",
                               "waiting_for_lyric_alignment", ""):
                        return True
    except Exception:
        return False
    return False


def _prephase_skip(state, env, started_monotonic, immediate=False):
    """Gaana pending + hard-cap 8 min paar = non-proof skip.

    immediate=True (thumbnails): FLUX quota gaane ki photo ka hai,
    thumbnail pehle jalaye toh gaana photo par rukta tha — song
    pending ho toh thumbnail shuru se skip, cap ka intezaar nahi."""
    try:
        if not _song_pending(state, env):
            return False
        if immediate:
            return True
        _elapsed_min = (time.monotonic() - started_monotonic) / 60.0
        return _elapsed_min > _SONG_PREPHASE_SKIP_AFTER_MIN
    except Exception:
        return False

def run(env=None, pack=None, client=None, runners=None,
        out_dir="output/generation", pack_path="nightly-pack.json",
        summary_path="nightly-summary.json", thumbnail_runner=None):
    if env is None:
        env = os.environ
    elif not isinstance(env, collections.abc.Mapping):
        env = {}
    _run_started = time.monotonic()
    _phase_marks = {}

    def _mark(_name):
        try:
            _phase_marks[_name] = round(
                time.monotonic() - _run_started, 1)
        except Exception:
            pass  # C49:OPTIONAL-FEATURE

    # Final jaanch: deadline ghadi run ke shuru se, pre-phase
    # samet — generation se ginne par step-kill paar ho jata tha.
    try:
        if not _env_get(env, "GENERATION_DEADLINE_EPOCH"):
            _dlm = float(_env_get(
                env, "GENERATION_DEADLINE_MINUTES") or 0)
            if _dlm > 0:
                import time as _tm
                env["GENERATION_DEADLINE_EPOCH"] = str(
                    _tm.time() + _dlm * 60)
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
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
                           **_err_wajah(e),
                           "supabase": {"synced": False}}
                _write(summary_path, summary)
                return summary
            if not isinstance(state, dict):
                summary = {"pack_built": False,
                           "error": "fetch returned non-dict state",
                           "supabase": {"synced": False}}
                _write(summary_path, summary)
                return summary
            supabase_sync.cleanup_stale_approval(state)
            # 26 Dec quality learning: pack se pehle state se ledger
            # (pichhli galtiyan/owner reject/winner) taaki aaj ke prompts
            # pehle se seekhi hui baat lein.
            try:
                import quality_learning as _ql0
                _ql0.update_state(state)
            except Exception:
                pass  # C49:OPTIONAL-FEATURE
            hashes, hooks = supabase_sync.extract_histories(state)
            # Chotu queue state se (app db.aiQueue sync) — pending
            # sawal nightly jawab payenge, pack merge answered wapas
            # state mein likhega. Queue khaali = koi LLM quota nahi.
            _aiq = state.get("aiQueue") if isinstance(
                state.get("aiQueue"), list) else []
            # Guarantee2-C: Chotu jawab LLM quota/samaya gaane se
            # pehle khata tha — gaana pending ho toh queue agle
            # run tak, gaana pehle.
            if _aiq and _song_pending(state, env):
                _aiq = []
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
    _built = pack.get("built")
    # build_pack built=ISO timestamp deta hai; error string ko
    # built sach mat mano (Mercury audit point).
    summary = {"pack_built": _built is True or (
                   isinstance(_built, str) and bool(re.match(
                       r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}",
                       _built.strip()))),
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
    # C39: Meta token warning/refresh sach ek pakke raaste se
    # (meta_token_channels.summary_status) — warning due se 15 din
    # pehle, refresh sirf auto-opt-in par, secret naam hi summary
    # mein, live NOT VERIFIED imaandaari saath. Koi cron nahi hai.
    try:
        import meta_token_channels as _mtc
        for _k, _v in _mtc.summary_status(env).items():
            summary[_k] = _scrub_recursive(_v)
    except Exception as e:  # noqa: BLE001
        summary["meta_token_status"] = {"ok": False,
                                       **_err_wajah(e)}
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
            summary["telegram_alert"] = {**_err_wajah(e)}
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
            summary.update(_err_wajah(e))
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
    _mark("fetch_pack_done_s")
    if _prephase_skip(state, env, _run_started, immediate=True):
        summary["thumbnails"] = []
        summary["prephase_skipped"] = ["thumbnails"]
    else:
        summary["thumbnails"] = _nightly_thumbnails(
            pack, env, client.upload_media, out_dir,
            runner=thumbnail_runner)
    _mark("thumbnails_done_s")
    try:
        state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
        if not isinstance(merge_summary, dict):
            merge_summary = {"error": "non-dict merge"}
        summary["merge"] = merge_summary
    except Exception as e:  # noqa: BLE001
        summary["merge"] = {**_err_wajah(e)}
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
        summary["weekly_queue_error"] = _err_wajah(e)["error"]
    # Package ingest (17 Dec): ChatGPT packages structured roop mein
    # queue mein — PACKAGE_INGEST_ENABLED exact "true" bina band,
    # state untouched. Side kaam hai, proof path par asar nahi.
    try:
        import package_ingest as _pkg
        summary["package_ingest"] = _pkg.apply_package_ingest(
            state, env)
    except Exception as e:  # noqa: BLE001
        summary["package_ingest"] = {"enabled": False,
                                     **_err_wajah(e)}
    # Phase D/E (16 Dec): channel production plan + performance
    # learning. Flag PHASE_DF_ENABLED exact "true" bina band, state
    # untouched. Plan IDEA star par hai, seekh IDEA_ONLY — posting
    # permission kabhi nahi, pehle upsert mein persist hoga.
    try:
        if env is not None and env.get("PHASE_DF_ENABLED") == "true":
            import phase_df as _pdf
            _added = _pdf.apply_production_plan(state)
            _learn = _pdf.apply_performance_learning(state)
            summary["phase_df"] = {
                "enabled": True, "production_added": _added,
                "learning_claims": {
                    ch: _learn["channels"][ch]["claim_allowed"]
                    for ch in _pdf.CHANNELS},
                "publishing_permission": False}
        else:
            summary["phase_df"] = {"enabled": False,
                                   "publishing_permission": False}
    except Exception as e:  # noqa: BLE001
        summary["phase_df"] = {"enabled": False,
                               **_err_wajah(e),
                               "publishing_permission": False}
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
            "applied": False, "added": [], **_err_wajah(e),
            "publishing_permission": False}
    _first_upsert_failed = False
    try:
        _first_upsert, _first_upsert_meta = _upsert_with_retry(client, state)
        summary["first_upsert"] = _first_upsert_meta
    except Exception as e:  # noqa: BLE001
        # WP11: pehla upsert fail = synced jhootha True kabhi nahi
        _first_upsert_failed = True
        summary["upsert_error"] = _err_wajah(e)["error"]
        summary["supabase"] = {"synced": False,
                               "first_upsert_error": _err_wajah(e)["error"]}
    _renew = getattr(client, "renew_signed_url", None)
    if callable(_renew) and _prephase_skip(
            state, env, _run_started):
        summary["signed_url_renewal"] = {
            "skipped": "gaana deadline — non-proof pre-phase skip"}
        summary.setdefault("prephase_skipped", []).append(
            "signed_url_renewal")
    elif callable(_renew):
        try:
            summary["signed_url_renewal"] = supabase_sync.renew_signed_urls(state, _renew)
        except Exception as e:  # noqa: BLE001
            summary["signed_url_renewal"] = {**_err_wajah(e)}
    else:
        summary["signed_url_renewal"] = {"renewed": 0, "failed": [], "skipped_no_path": 0}
    # Storage cleanup (16 Dec): publish ke baad bucket copy + test
    # retention asal delete kare, par sirf STORAGE_CLEANUP_EXECUTE=1
    # par. Bina flag sirf plan summary mein aayega, kuch delete nahi.
    _mark("merge_weekly_done_s")
    if _prephase_skip(state, env, _run_started):
        summary["storage_cleanup"] = {
            "skipped": "gaana deadline — non-proof pre-phase skip"}
        summary.setdefault("prephase_skipped", []).append(
            "storage_cleanup")
    else:
        try:
            import storage_cleanup as _sc
            _execute = _env_get(env, "STORAGE_CLEANUP_EXECUTE") == "1"  # default OFF (audit 17 Dec)
            summary["storage_cleanup"] = _sc.run_cleanup(
                state, getattr(client, "delete_media", None),
                execute=_execute)
        except Exception as e:  # noqa: BLE001
            summary["storage_cleanup"] = {**_err_wajah(e)}
    _mark("storage_cleanup_done_s")
    # Competitor system (16 Dec): har channel apne 10 competitor
    # khud dhunde/badle; owner ko list dene ki zaroorat nahi.
    if _prephase_skip(state, env, _run_started):
        summary["competitors"] = {
            "skipped": "gaana deadline — non-proof pre-phase skip"}
        summary.setdefault("prephase_skipped", []).append(
            "competitors")
    else:
        try:
            import competitor_engine as _ce
            summary["competitors"] = _ce.update_competitors(state, env=env)
        except Exception as e:  # noqa: BLE001
            summary["competitors"] = {**_err_wajah(e)}
    _mark("competitors_done_s")
    # Analytics ingestion + seekhne wala loop (18 Dec, Copilot
    # kami): pehle analytics_api/learning bane the par nightly
    # unhe bulata hi nahi tha. Ab asal data pull hokar posts par
    # lagega aur directives state mein jayenge. Fail ho toh run
    # nahi rukega, wajah summary mein saaf dikhegi. Nakli number
    # kabhi nahi — token na ho toh khaali rows, directives khaali.
    if _prephase_skip(state, env, _run_started):
        summary["analytics"] = {
            "skipped": "gaana deadline — non-proof pre-phase skip",
            "publishing_permission": False}
        summary.setdefault("prephase_skipped", []).append("analytics")
    else:
      try:
        import analytics_api as _ana
        import analytics_learning as _learn
        _pulled = _ana.pull_all_channels(
            days=14, posts=state.get("posts"))
        _applied = _ana.apply_metrics_to_posts(
            state, _pulled.get("metrics_by_post_id") or {})
        # Kul subscriber/views (25 Dec): channel_metrics pehle sirf
        # padha jata tha, likhta koi nahi tha. Naya number mile toh
        # badlo, na mile toh purana bacha — nakli zero kabhi nahi.
        _cm = _ana.own_channel_metrics()
        if _cm:
            _old_cm = state.get("channel_metrics")
            state["channel_metrics"] = {
                **(_old_cm if isinstance(_old_cm, dict) else {}), **_cm}
        _directives = _learn.learning_directives(state.get("posts"))
        state["learningDirectives"] = _directives
        summary["analytics"] = {
            "rows": len(_pulled.get("rows") or []),
            "metrics_applied": _applied,
            "directives": _directives.get("directives") or [],
            "claim_allowed": _directives.get("claim_allowed") is True,
            "publishing_permission": False}
      except Exception as e:  # noqa: BLE001
        summary["analytics"] = {**_err_wajah(e),
                                "publishing_permission": False}
    _mark("analytics_done_s")
    try:
        import quality_learning as _ql_a
        _ql_a_ledger = _ql_a.update_state(state)
        summary["quality_learning_pre_generation"] = _ql_a.summary_view(
            _ql_a_ledger)
    except Exception as e:  # noqa: BLE001
        summary["quality_learning_pre_generation"] = {
            "present": False, **_err_wajah(e)}
    summary["prephase_timings_s"] = dict(_phase_marks)
    try:
        summary["song_reel_seed"] = ensure_song_reel_job(state, env)
    except Exception as e:  # noqa: BLE001
        # Ek seed fail se poora run nahi rukega — jo ban sakta hai bane.
        summary["song_reel_seed"] = {"seeded": False,
                                     **_err_wajah(e)}
    try:
        summary["weekly_song_buffer"] = ensure_weekly_song_buffer(
            state, env)
    except Exception as e:  # noqa: BLE001
        summary["weekly_song_buffer"] = {
            "seeded": False, "status": "blocked",
            "wajah": f"{type(e).__name__}: "
                     f"{_scrub_secrets(str(e))[:180]}"}
    try:
        import ramtech_p0 as _rp
        ramp = _rp.weekly_seed(state)
        summary["ramtech_weekly_seed"] = _ramtech_weekly_seed_summary(ramp)
    except Exception as e:  # noqa: BLE001
        summary["ramtech_weekly_seed"] = {**_err_wajah(e)}
    uploader = client.upload_media
    try:
        summary["auto_resume_waiting"] = supabase_sync.auto_resume_waiting(
            state, env=env)
    except Exception as e:  # noqa: BLE001
        summary["auto_resume_waiting"] = {"resumed": [],
                                          **_err_wajah(e)}
    summary["provider_quota_gate"] = _provider_quota_gate(state, env)
    # Run #50 jad: proof seed tabhi hota tha jab pehle pass mein koi
    # done MP4 na ho -- ek channel ka MP4 ban jaye toh baaki do
    # channel seed hi nahi hote the aur gate hamesha fail. Proof
    # bundle par teeno short seed pehle pass se pehle pakka.
    _seeded_before = False
    _seeded_ids = set()
    if (_env_get(env, "ENSURE_REEL_JOB") == "true"
            and _env_flag(env, "GENERATION_PROOF_BUNDLE")):
        try:
            summary["test_reel_seed"] = ensure_reel_job(
                state, env, force=True)
            _seeded_before = True
            _seeded_ids = {
                str(x) for x in
                (summary["test_reel_seed"].get("ids") or [])
                if x}
        except Exception as e:  # noqa: BLE001
            summary["test_reel_seed"] = {
                "seeded": False, **_err_wajah(e)}
    # Run #51: seed ke BAAD quota rok -- seed hue test-reel bhi
    # gate mein aayein (pehle quota gate seed se pehle chalta tha
    # aur reel kind local route par tha, FLUX quota kabhi rokta
    # hi nahi tha). RamTech/song/local job chalenge.
    # Freebuff-3: proof seed provider gate ke baad bante the,
    # gate dobara chalao taaki seed quota bypass na kare.
    _gate2 = _provider_quota_gate(state, env)
    _seen = {str(d.get("id") or "") for d in
             summary.get("provider_quota_gate") or []
             if isinstance(d, dict)}
    summary["provider_quota_gate"] = (
        list(summary.get("provider_quota_gate") or [])
        + [d for d in _gate2
           if str(d.get("id") or "") not in _seen])
    summary["cloudflare_quota"] = _apply_cloudflare_quota_stop(
        state, env)
    _quota_waiting = summary["cloudflare_quota"].get("waiting") or []
    _quota_waiting_ids = {str(w.get("id") or "")
                          for w in _quota_waiting}
    summary["live_preflight"] = _live_preflight_report(env)
    _pre_block = _preflight_block_reason(summary, env)
    if _pre_block:
        # Run #81 P0-2: preflight fail = 24 minute jalane se pehle ruko,
        # saaf wajah summary + gate annotation mein.
        summary["generation_jobs"] = []
        summary["proof_bundle_required"] = _env_flag(
            env, "GENERATION_PROOF_BUNDLE")
        summary["gate"] = {
            "exit_code": 1, "verdict": "fail", "wajah": _pre_block,
            "mp4_required": False, "song_waiting": False,
            "approval_ready": 0, "preview_ready": 0}
        try:
            _write(summary_path, summary)
        except Exception:
            pass  # C49:BEST-EFFORT-WRITE
        return summary
    _mark("generation_start_s")
    summary["prephase_timings_s"] = dict(_phase_marks)
    try:
        jobs = generation_jobs.run_queued_jobs(
            state, out_dir, env=env, runners=runners, uploader=uploader,
            on_status=lambda st: _upsert_with_retry(client, st)[0])  # A24 retry
        jobs = _queue_rows_or_blocked(jobs, "pass-1")
    except Exception as e:  # noqa: BLE001
        jobs = [{"generation_status": "blocked", "note": _err_wajah(e)["error"],
                 "error": f"{type(e).__name__}: {e}"[:500],
                 "generation_error": f"{type(e).__name__}: {e}"[:500],
                 "id": "unknown"}]
    # Quota-waiting job summary/gate mein saaf dikhe -- warna
    # gate wajah sirf 'not reviewable' bolta aur asal karan
    # (quota + reset) kahin nahi dikhta (run #51).
    _job_ids = {str(j.get("id") or "") for j in jobs}
    for _w in _quota_waiting:
        if str(_w.get("id") or "") not in _job_ids:
            jobs.append({
                "id": _w.get("id"), "channel": _w.get("channel"),
                "kind": _w.get("kind") or "reel",
                "generation_status": "WAITING_FOR_FREE_QUOTA",
                "generation_error":
                    summary["cloudflare_quota"].get("error") or "",
                "error": summary["cloudflare_quota"].get("error")
                or ""})
    try:
        if isinstance(state, dict):
            _carry_report = []
            jobs = _carry_forward_ready_items(
                jobs, state, report=_carry_report)
            if _carry_report:
                summary["carry_expired"] = _carry_report
    except Exception as e:  # noqa: BLE001
        summary["carry_forward_error"] = (_scrub_secrets(
            f"{type(e).__name__}: {e}")[:300])
    summary["generation_jobs"] = _scrub_recursive(jobs)
    summary["provider_usage"] = _record_provider_usage(
        state, jobs, env)
    # Final jaanch: summary sirf aakhir mein likhti thi — step
    # kill par saboot gayab. Generation ke baad ek baar likh do.
    try:
        _write(summary_path, summary)
    except Exception:
        pass  # C49:BEST-EFFORT-WRITE
    _proof_env = _env_flag(env, "GENERATION_PROOF_BUNDLE")
    _done_channels = {
        str(j.get("channel") or "").lower() for j in jobs
        if isinstance(j, dict)
        and str(j.get("generation_status")) == "done"
        and str(j.get("artifact") or "").endswith(".mp4")}
    # Run #51 jad: seed pehle pass se pehle ho gaya tha, phir bhi
    # done-na-hone par blocked test-reel force re-seed hokar poora
    # doosra pass chalta tha -- har reel 3 attempt x 2 pass, step
    # timeout, media artifact khaali. Doosra pass ab sirf tab jab
    # seed ki hui test-reel pehle pass mein chali hi nahi (limit/
    # per-channel seema mein atki), ya seed pehle hua hi nahi tha
    # (purana vyavhaar). Blocked wajah gate mein jayegi, chakkar
    # dobara nahi ghumega.
    # Run #66 jad: queued skip row (limit/test-reel-skip mein atki)
    # "ran" gin li jati thi, isliye doosra pass chalta hi nahi tha
    # aur seeded test-reel kabhi chalti hi nahi thi. Ran = asal
    # chali (queued nahi); skip_ids mein queued row bhi rahegi
    # taaki ensure dobara seed na kare — pass-2 ka run_queued
    # use state se utha kar asal chalayega.
    _ran_ids = {str(j.get("id") or "") for j in jobs
                if isinstance(j, dict)
                and str(j.get("generation_status") or ""
                        ).strip().lower() != "queued"}
    _skip_ids = {str(j.get("id") or "") for j in jobs
                 if isinstance(j, dict)}
    if _seeded_before:
        # Quota-waiting seed bhi 'sambhala gaya' hai -- doosra
        # pass quota par faltu nahi ghumega (run #51).
        _need_second = bool(
            _seeded_ids - _ran_ids - _quota_waiting_ids)
    else:
        _need_second = bool(
            not _done_channels
            or (_proof_env and not {"snap", "editing", "ramtech"}
                <= _done_channels))
    if _env_get(env, "ENSURE_REEL_JOB") == "true" and _need_second:
        try:
            summary["test_reel_seed"] = ensure_reel_job(
                state, env, force=True,
                skip_ids=(_skip_ids | _quota_waiting_ids)
                if _seeded_before else None)
        except Exception as e:  # noqa: BLE001
            summary["test_reel_seed"] = {
                "seeded": False, **_err_wajah(e)}
        # Pass-2 se pehle quota gate phir — naye seed bypass na karein.
        summary["provider_quota_gate_pass2"] = _provider_quota_gate(
            state, env)
        summary["cloudflare_quota_pass2"] = \
            _apply_cloudflare_quota_stop(state, env)
        try:
            _proof_limit = 4 if (
                _env_flag(env, "GENERATION_PROOF_BUNDLE")
            ) else 1
            extra = generation_jobs.run_queued_jobs(
                state, out_dir, env=env, runners=runners,
                uploader=uploader, limit=_proof_limit,
                on_status=lambda st: _upsert_with_retry(client, st)[0])  # A24 retry
            extra = _queue_rows_or_blocked(
                extra, "pass-2", row_id="test-reel-")
        except Exception as e:  # noqa: BLE001
            extra = [{"generation_status": "blocked",
                      "note": _err_wajah(e)["error"],
                      "error": f"{type(e).__name__}: {e}"[:500],
                      "generation_error": f"{type(e).__name__}: {e}"[:500],
                      "id": "test-reel-"}]
        # Freebuff audit 20 Dec: pehle sirf test-reel- id wale
        # pass-2 job summary/gate mein aate the; manual/photo_post/
        # song job doosre pass mein chale toh summary aur gate se
        # gayab ho jate the (state sync ho chuka hota tha). Ab saare
        # pass-2 row merge honge, same-id par naya row jeetega —
        # par pass-1 ki blocked wajah khaali nayi row mein carry
        # hogi, gate se karan nahi mitega (_merge_pass2_rows).
        jobs = _merge_pass2_rows(jobs, extra)
        try:
            if isinstance(state, dict):
                _carry_report = []
            jobs = _carry_forward_ready_items(
                jobs, state, report=_carry_report)
            if _carry_report:
                summary["carry_expired"] = _carry_report
        except Exception as e:  # noqa: BLE001
            summary["carry_forward_error_pass2"] = (_scrub_secrets(
                f"{type(e).__name__}: {e}")[:300])
        summary["generation_jobs"] = _scrub_recursive(jobs)
        summary["provider_usage"] = _record_provider_usage(
            state, jobs, env)
    # Run97 permanent self-heal: verified done job-only items ka READY
    # post state["posts"] mein materialize (Approval/posts kabhi khaali
    # na rahein).
    summary["ready_posts_repaired"] = 0
    try:
        if isinstance(state, dict):
            import supabase_sync as _ss_repair
            summary["ready_posts_repaired"] = \
                _ss_repair.ensure_ready_posts_from_jobs(state)
    except Exception as _rep_e:  # noqa: BLE001
        summary["ready_posts_repair_error"] = (_scrub_secrets(
            f"{type(_rep_e).__name__}: {_rep_e}")[:300])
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
    # 26 Dec quality learning: is run ke jobs + asal analytics rows
    # state mein, final upsert se pehle (app Analysis isi ko padhta hai).
    try:
        import quality_learning as _ql_f
        _ql_rows = None
        _na = state.get("nightlyAnalytics") if isinstance(state, dict) else None
        if isinstance(_na, dict) and isinstance(_na.get("rows"), list):
            _ql_rows = _na["rows"]
        _ql_f_ledger = _ql_f.update_state(
            state, extra_jobs=jobs if isinstance(jobs, list) else None,
            analytics_rows=_ql_rows)
        summary["quality_learning"] = _ql_f.summary_view(_ql_f_ledger)
    except Exception as e:  # noqa: BLE001
        summary["quality_learning"] = {
            "present": False, **_err_wajah(e)}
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
            summary["phase6_report_error"] = _err_wajah(e)["error"]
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
                                 **_err_wajah(e),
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
                "verdict": "FAIL", **_err_wajah(e),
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
        summary["generation_ledger"] = {**_err_wajah(e)}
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
                    # Audit B3: poster post_id se dhoondhta hai.
                    _pid = j.get("post_id")
                    if isinstance(_pid, str) and _pid:
                        local_files[_pid] = path
                        _thumb = j.get("thumbnail_path")
                        if isinstance(_thumb, str) and \
                                os.path.isfile(_thumb):
                            local_files[_pid + ":thumbnail"] = _thumb
    if not _first_upsert_failed:
        try:
            from comment_dm_engine import process_approved_replies
            summary["reply_sends"] = _scrub_recursive(
                process_approved_replies(state, persist=client.upsert))
        except Exception as e:  # noqa: BLE001
            summary["reply_sends"] = [{"status": "failed",
                                       **_err_wajah(e)}]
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
            plans = [{**_err_wajah(e)}]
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
        summary["telegram_alert"] = {**_err_wajah(e)}
    try:
        _up, _final_upsert_meta = _upsert_with_retry(client, state)
        summary["supabase"] = {
            # pehla upsert fail hua tha toh synced False hi rahega,
            # final upsert safal alag se dikhega (sach, jhooth nahi)
            "synced": not _first_upsert_failed,
            "final_upsert_ok": True,
            "first_upsert_error": summary.get("upsert_error"),
            "state_id": getattr(client, "state_id", None),
            "state_row_source": getattr(client, "row_source", None),
            "final_upsert": _final_upsert_meta,
            "updated_at": state.get("updatedAt") if isinstance(state, dict) else None}
        if isinstance(_up, dict) and _up.get("cas_retries"):
            summary["supabase"]["cas_retries"] = _up["cas_retries"]
            summary["supabase"]["rebase_notes"] = _up.get("rebase_notes") or []
    except Exception as e:  # noqa: BLE001
        summary["supabase"] = {"synced": False, **_err_wajah(e)}
    # Wiring visibility (17 Dec): competitors/weekly summary state
    # mein persist hote the par summary log mein weekly wala dikhta
    # hi nahi tha — dono taaza state se log mein bhi aayein.
    if isinstance(state, dict):
        summary["competitors_summary"] = _scrub_recursive(
            state.get("competitors_summary")
            if isinstance(state.get("competitors_summary"), dict)
            else {})
        summary["weekly_queue_summary"] = _scrub_recursive(
            state.get("weeklyQueueSummary")
            if isinstance(state.get("weeklyQueueSummary"), dict)
            else {})
    summary["trend_candidates"] = _scrub_recursive(
        pack.get("trendCandidates")
        if isinstance(pack.get("trendCandidates"), dict) else {})
    summary["proof_bundle_required"] = _env_flag(
        env, "GENERATION_PROOF_BUNDLE")
    # A5/A26: state size + prune summary mein, 4MiB chetaavni.
    try:
        _state_bytes = len(json.dumps(
            state, ensure_ascii=False).encode("utf-8")) \
            if isinstance(state, dict) else 0
    except Exception:
        _state_bytes = -1
    summary["state_bytes"] = _state_bytes
    summary["state_size_warning"] = bool(
        _state_bytes > 4 * 1024 * 1024)
    _prune = getattr(client, "last_prune", None)
    if isinstance(_prune, dict):
        summary["state_prune"] = _prune
    # A27/A28/A47/A36: bina-id, veto-atke, release-fail ginati.
    summary["normalize_report"] = supabase_sync.normalize_report(state)
    _fq = getattr(supabase_sync.find_queued_jobs, "last_report", None)
    if isinstance(_fq, dict):
        summary["queue_report"] = _fq
    if isinstance(state, dict) and state.get(
            "novelty_release_failures"):
        summary["novelty_release_failures"] = state[
            "novelty_release_failures"]
    # A42: preflight call ledger mein (ek baar, run-id dedupe)
    try:
        _pf_path = _env_get(env, "MODEL_PREFLIGHT_PATH") or os.path.join(
            os.getcwd(), "model-preflight.json")
        with open(_pf_path, encoding="utf-8") as _fh:
            _pf = json.load(_fh)
        _pf_rows = _pf.get("results") if isinstance(_pf, dict) else []
        _pf_entries = []
        for _i, _row in enumerate(_pf_rows or []):
            if not (isinstance(_row, dict) and _row.get("provider")):
                continue
            # B17: bina-call row (key nahi/unverified) ledger mein
            # nahi; models-list ek call ek hi baar ginegi.
            _hc = _row.get("http_calls")
            if not (isinstance(_hc, int)
                    and not isinstance(_hc, bool)):
                _hc = 1 if _row.get("http") is not None else 0
            if _hc <= 0:
                continue
            _pf_entries.append((
                f"preflight:{_env_get(env, 'GITHUB_RUN_ID') or 'local'}:{_i}",
                str(_row["provider"]), _hc))
        if _pf_entries:
            summary["preflight_usage"] = _record_external_usage(
                state, _pf_entries, env)
    except Exception:
        pass  # C49:BEST-EFFORT-WRITE
    summary["cf_quota_day_utc"] = cf_quota_day()
    # A14/A15: gate final state + bina-kata (unscrubbed) jobs par;
    # scrub sirf display/log ke liye hai, wajah gate tak poori.
    _gate_summary = dict(summary)
    _gate_summary["generation_jobs"] = jobs
    if isinstance(state, dict):
        _gate_summary["state_jobs"] = [
            {k: it.get(k) for k in (
                "id", "generation_status", "package_ready",
                "remote_verified", "approval_pending", "media_url",
                "render_fallback", "render_fallback_captions_ok")}
            for _coll in ("posts", "generation_jobs")
            for it in (state.get(_coll) or [])
            if isinstance(it, dict)]
    summary["gate"] = gate_verdict(
        _gate_summary,
        event=str(_env_get(env, "GITHUB_EVENT_NAME") or "schedule"))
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
    # NaN/inf ek field mein ho toh poori summary gayab nahi hogi —
    # sirf wahi value null hogi aur ginati data_scrubbed mein dikhegi.
    scrubbed = [0]

    def _finite(obj):
        if isinstance(obj, float):
            if obj != obj or obj in (float("inf"), float("-inf")):
                scrubbed[0] += 1
                return None
            return obj
        if isinstance(obj, dict):
            return {k: _finite(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_finite(v) for v in obj]
        return obj

    data = _finite(data)
    if scrubbed[0] and isinstance(data, dict):
        data = dict(data)
        data["data_scrubbed"] = scrubbed[0]
    try:
        payload = json.dumps(data, ensure_ascii=False, indent=2,
                             allow_nan=False)
    except (ValueError, TypeError):
        # Freebuff F4: ek kharab value poori summary na khaye —
        # per-field saaf karo, baaki summary bache.
        def _safe(v, depth=0):
            if depth > 8:
                return "[gehra]"
            if v is None or isinstance(v, (bool, int, float, str)):
                return v
            if isinstance(v, (bytes, bytearray)):
                return v.decode("utf-8", "replace")[:2000]
            if isinstance(v, dict):
                return {str(k): _safe(x, depth + 1)
                        for k, x in v.items()}
            if isinstance(v, (list, tuple, set, frozenset)):
                return [_safe(x, depth + 1) for x in v]
            return str(v)[:500]
        _clean = _safe(data)
        if isinstance(_clean, dict):
            _clean["data_scrubbed"] = True
        payload = json.dumps(_clean, ensure_ascii=False, indent=2,
                             allow_nan=False, default=str)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _gate_job_counts(summary):
    """Gate ke alag sach: current approval_ready, carry-forward
    approval_ready, current blocked (wajah samet), current queued.
    Purane READY ko current safalta mein nahi ginna."""
    out = {"current_approval_ready": 0,
           "carry_forward_approval_ready": 0,
           "current_blocked": [], "current_queued": []}
    if not isinstance(summary, dict):
        return out
    jobs = [j for j in summary.get("generation_jobs") or []
            if isinstance(j, dict)]
    for j in jobs:
        if _ready_reviewable_item(j):
            if j.get("carried_forward") is True:
                out["carry_forward_approval_ready"] += 1
            else:
                out["current_approval_ready"] += 1
    def _w(j):
        return str(j.get("ready_blocked_wajah") or j.get("error")
                   or j.get("generation_error") or "")[:400]
    for j in jobs:
        if j.get("carried_forward") is True:
            continue
        st = str(j.get("generation_status") or "").strip().lower()
        row = {"id": str(j.get("id") or "?"),
               "channel": str(j.get("channel") or _channel_of(j)),
               "kind": str(j.get("kind") or j.get("generation_kind") or ""),
               "reason_code": str(j.get("reason_code") or ""),
               "wajah": _w(j)}
        if st in ("blocked", "failed", "qa_failed"):
            out["current_blocked"].append(row)
        elif st == "queued":
            out["current_queued"].append(row)
    return out


def gate_verdict(summary, event="schedule"):
    """_gate_verdict_core + alag current/carry-forward ginati.
    Carried-only READY (current approval_ready 0) + current
    blocked/queued par verdict partial_pass (exit 0 keep, warning
    annotation + honest wajah) — purane READY se current safalta
    ka daava nahi."""
    res = _gate_verdict_core(summary, event)
    if not isinstance(res, dict):
        return res
    counts = _gate_job_counts(summary)
    res.update(counts)
    if (res.get("verdict") == "pass"
            and counts["current_approval_ready"] == 0
            and counts["carry_forward_approval_ready"] > 0
            and (counts["current_blocked"] or counts["current_queued"])):
        res["verdict"] = "partial_pass"
        res["wajah"] = (
            "partial pass: current approval_ready=0, "
            "carry_forward_approval_ready="
            + str(counts["carry_forward_approval_ready"])
            + ", current blocked=" + str(len(counts["current_blocked"]))
            + ", current queued=" + str(len(counts["current_queued"]))
            + " — purane READY se current safalta ka daava nahi; "
            + str(res.get("wajah") or ""))
        res["mp4_required"] = False
    return res


def _gate_annotation(gate):
    """Gate wajah GitHub annotation mein — run #57 jad summary/log
    auth ke peeche chhupi rahi, public annotations se wajah dikhe.
    Sirf wajah + ginati, koi URL/secret nahi (scrub pehle)."""
    if not isinstance(gate, dict) or (
            not gate.get("exit_code")
            and gate.get("verdict") not in (
                "partial_pass", "waiting")):
        return ""
    # Run #78: 1500 cap par gaane ki wajah (aakhiri hissa) kat jati
    # thi. Har hissa alag cap, gaana pehle — koi wajah gayab nahi.
    _raw = str(_scrub_recursive(gate.get("wajah") or "",
                                max_len=4000))
    _parts = [x.strip() for x in _raw.split("; ") if x.strip()]
    _parts.sort(key=lambda x: 0 if "song" in x[:40].lower() else 1)
    wajah = "; ".join(x[:520] for x in _parts)[:2800]
    wajah = (wajah.replace("%", "%25").replace("\r", "%0D")
             .replace("\n", "%0A"))
    _lvl = ("::warning title=Nightly partial pass, retry baaki::"
            if gate.get("verdict") == "partial_pass"
            else "::warning title=Nightly waiting, retry baaki::"
            if gate.get("verdict") == "waiting"
            else "::error title=Nightly gate fail::")
    _cnt = (" | approval_ready=" + str(gate.get("approval_ready"))
            + " preview_ready=" + str(gate.get("preview_ready")))
    if "current_approval_ready" in gate:
        _cnt += (" current_approval_ready="
                 + str(gate.get("current_approval_ready"))
                 + " carry_forward_approval_ready="
                 + str(gate.get("carry_forward_approval_ready"))
                 + " current_blocked="
                 + str(len(gate.get("current_blocked") or []))
                 + " current_queued="
                 + str(len(gate.get("current_queued") or [])))
    return _lvl + wajah + _cnt


def _gate_annotations(gate, chunk_limit=850):
    """Run #81 jad: GitHub annotation ~1000 chars par kaat deti hai —
    run #80 mein wajah 'line2: generation fa' par beech shabd kata.
    Ab har hissa alag annotation hai, seema ke andar, beech shabd
    nahi kata; sab hisse + ginati ek saath print hote hain.
    """
    if not isinstance(gate, dict) or (
            not gate.get("exit_code")
            and gate.get("verdict") not in (
                "partial_pass", "waiting")):
        return []
    _raw = str(_scrub_recursive(gate.get("wajah") or "", max_len=12000))
    _parts = [x.strip() for x in _raw.split("; ") if x.strip()]
    _parts.sort(key=lambda x: 0 if "song" in x[:40].lower() else 1)
    _pkgs = gate.get("packages")
    if isinstance(_pkgs, dict) and _pkgs:
        _pbits = []
        for _nm in ("snap", "editing", "ramtech", "song"):
            _pv = _pkgs.get(_nm)
            if not isinstance(_pv, dict):
                continue
            _stt = str(_pv.get("status") or "?")
            _bit = _nm + "=" + _stt
            if _stt != "READY" and _pv.get("wajah"):
                _bit += " (" + str(_pv.get("wajah"))[:220] + ")"
            _pbits.append(_bit)
        if _pbits:
            _parts.append("packages: " + "; ".join(_pbits))
    _counts = (" | approval_ready=" + str(gate.get("approval_ready"))
               + " preview_ready=" + str(gate.get("preview_ready")))
    if "current_approval_ready" in gate:
        _counts += (" current_approval_ready="
                    + str(gate.get("current_approval_ready"))
                    + " carry_forward_approval_ready="
                    + str(gate.get("carry_forward_approval_ready"))
                    + " current_blocked="
                    + str(len(gate.get("current_blocked") or []))
                    + " current_queued="
                    + str(len(gate.get("current_queued") or [])))
    _chunks, _cur = [], ""
    for _p in _parts:
        while len(_p) > chunk_limit:
            _cut = _p.rfind(" ", 0, chunk_limit)
            if _cut <= 0:
                _cut = chunk_limit
            if _cur:
                _chunks.append(_cur)
                _cur = ""
            _chunks.append(_p[:_cut].strip())
            _p = _p[_cut:].strip()
        if not _p:
            continue
        _join = (_cur + "; " + _p) if _cur else _p
        if len(_join) > chunk_limit:
            _chunks.append(_cur)
            _cur = _p
        else:
            _cur = _join
    if _cur:
        _chunks.append(_cur)
    if not _chunks:
        _chunks = [""]
    # aakhri chunk mein ginati (aur bhi lamba na ho toh alag)
    if len(_chunks[-1]) + len(_counts) > 1000:
        _chunks.append(_counts.strip(" |"))
    else:
        _chunks[-1] = _chunks[-1] + _counts
    _prefix = ("::warning title=Nightly partial pass, retry baaki::"
               if gate.get("verdict") == "partial_pass"
               else "::warning title=Nightly waiting, retry baaki::"
               if gate.get("verdict") == "waiting"
               else "::error title=Nightly gate fail::")
    return [_prefix + c.replace("%", "%25").replace("\r", "%0D")
            .replace("\n", "%0A") for c in _chunks]


if __name__ == "__main__":
    result = run()
    _gate = result.get("gate") if isinstance(result, dict) else None
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for _ann in _gate_annotations(_gate):
            print(_ann)
    # Ek non-serializable value print crash karke gate-pass run ko
    # laal na kare (triage D6).
    print(json.dumps(_scrub_recursive(result), ensure_ascii=False,
                     indent=2, default=str))
    raise SystemExit(int((_gate or {}).get("exit_code") or 0))



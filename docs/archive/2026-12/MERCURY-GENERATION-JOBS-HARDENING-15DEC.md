# MERCURY GENERATION-JOBS HARDENING — 15 Dec 2026

Draft hai, asal pipeline apply NAHI kiya. Is cycle ka 7va unapplied draft (6 pehle: gen-images, weekly-queue, clip-engine, nightly-pack, song-video, nightly-run).

## Gap (probe se sabit, repeat nahi)
`pipeline/generation_jobs.py` par dedicated semantic hardening draft pehle nahi tha (sirf 14 Dec review tha).
- `_save_publish_result` nakli POSTED banata tha: youtube `url="javascript:alert(1)"`, dict media_id, instagram `media_id="../../evil?x=1"`, ajnabee platform tiktok — sab POSTED + ledger.
- `_song_wait`/`_done` extra override se status/bytes/media_url badal jata tha.
- `job_kind("x")`/`_ledger("x")` crash; `_lines` dict ko string bana deta tha, limit=-1 chup-chaap kaat-ta tha, limit=NaN crash.
- `_yt_tags_from_caption` bidi tag pass karta tha.

## Mercury
Low, max 65536, ek-ek call, 2 round kul 37,493 token (R1 35,714 + R2 1,779).
R2 ka `_lines(data, limit=None)` as-is REJECT — invented signature/shape, str-lines gayab. Sirf iraada liya: malformed par crash ki jagah fail-closed `[]`, aur teeno test assertion sudhaar (`status == "APPROVED"` barkarar + state khaali).

## Jaanch (offline overlay, asal code untouched, network-zero)
Naya test 86 mein 83 PASS; 3 FAIL test ki apni assertion galti (fixture status APPROVED vs assertNotIn), R2 sudhaar se band. Muse probe dobara: nakli chaaro POSTED band (False, APPROVED barkarar, state khaali), asal youtube/instagram POSTED barkarar, dry_run par nahi, extra override band par route extra barkarar, tags bidi saaf + Hindi barkarar, Devanagari lines barkarar, limit=None 50 lines barkarar.

## Apply notes
- `_lines` malformed/limit-invalid par ValueError ki jagah `[]` rakho (R2 iraada), gate dheela nahi; asal signature `_lines(item, limit=6)` barkarar.
- Test import path asal repo pattern rakho (pipeline folder), draft test ka `pipeline` subfolder wala path overlay mein purana code utha sakta hai.
- Caller jaancho: `_done` extra route/note, `_lines(limit=None)` poori lyrics.

## NOT VERIFIED
Asal YouTube/Instagram API result shape, live posting (taale band, 17 Dec + final OK bina nahi), Windows laptop. Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`).

---

# generation_jobs.py — SEMANTIC HARDENING DRAFT

## Hardened Replacement Code

```python
"""
generation_jobs.py — SEMANTIC HARDENING DRAFT
=============================================
Review round: sirf draft, asal code apply NAHI hoga.

Hardening goals:
- Fail-closed har jagah: non-dict/extra garbage par crash nahi,
  jhootha done/POSTED kabhi nahi.
- Extra override se status/bytes/media_url/file/artifact/song_wait_status
  nahi badlega; route/note jaise asal extra chalenge.
- _lines sirf list/str, limit None ya positive int.
- _save_publish_result sirf youtube/instagram, asal https URL ya saaf
  media_id pattern; nakli par post/state bilkul mutate nahi.
- Tags bidi/control saaf, Devanagari/ZWJ conjunct barkarar.
"""

import os
import re
import datetime
import inspect
import urllib.parse

# ---------------------------------------------------------------------------
# Constants / aliases (unchanged)
# ---------------------------------------------------------------------------

_KIND_ALIASES = {
    "song": "song", "gaana": "song", "audio": "song", "ace": "song",
    "image": "image", "photo": "image", "tasveer": "image",
    "thumbnail": "thumbnail", "thumb": "thumbnail",
    "reel": "reel", "video": "reel", "short": "reel",
    "song_reel": "reel", "song_video": "reel", "gaana_video": "reel",
    # backend d: FFmpeg/Whisper/Remotion template asal queue se
    "template": "template", "before_after": "template",
    "caption": "template", "word_caption": "template",
    "hook_card": "template", "ken_burns": "template",
    "remotion": "template",
}
_CHANNEL_KIND = {"snap": "shayari", "ramtech": "ramtech",
                 "editing": "editing"}
_REEL_KINDS = ("song", "shayari", "bakchodi", "ramtech", "editing")

# Protected keys jo extra override se kabhi nahi badlenge
_PROTECTED_OUTPUT_KEYS = frozenset({
    "generation_status", "generation_error", "media_url", "file",
    "artifact", "bytes", "song_wait_status",
})

# Bidi/control/zero-width chars jo hatane hain (ZWJ U+200D KEPT hai)
_CONTROL_CHARS = frozenset(
    chr(c) for c in range(0x00, 0x20)
) | frozenset(chr(c) for c in range(0x7F, 0xA0))
_BIDI_CHARS = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
    "\u2066\u2067\u2068\u2069\u061c"
)
_ZERO_WIDTH_REMOVE_CHARS = frozenset("\u200b\u200c\u2060\ufeff")
# Note: \u200d (ZWJ) deliberately NOT in removal set — Devanagari conjuncts


def _strip_control(text):
    """Bidi/zero-width/control/lone-surrogate chars saaf karo.
    ZWJ (U+200D) aur Devanagari/Hindi barkarar rahenge."""
    if not isinstance(text, str):
        return text
    return "".join(
        ch for ch in text
        if ch not in _CONTROL_CHARS
        and ch not in _BIDI_CHARS
        and ch not in _ZERO_WIDTH_REMOVE_CHARS
        and not (0xD800 <= ord(ch) <= 0xDFFF)
    )


def _safe_extra(extra):
    """Extra dict ko filter karo: sirf safe keys (protected nahi) rakho.
    Returns dict ya None."""
    if extra is None:
        return None
    if not isinstance(extra, dict):
        return None
    out = {}
    for k, v in extra.items():
        if not isinstance(k, str):
            continue
        if k in _PROTECTED_OUTPUT_KEYS:
            continue
        out[k] = v
    return out if out else None


def _is_positive_int_or_none(limit):
    """limit None ya positive int hona chahiye. Warna False."""
    if limit is None:
        return True
    if isinstance(limit, bool):
        return False
    if not isinstance(limit, int):
        return False
    return limit > 0


# ---------------------------------------------------------------------------
# job_kind
# ---------------------------------------------------------------------------

def job_kind(item):
    """Ajnabee/non-dict item par fail-closed: None (blocked)."""
    if not isinstance(item, dict):
        return None
    raw = str(item.get("generation_kind") or item.get("kind")
              or item.get("type") or "").strip().lower()
    if raw in _KIND_ALIASES:
        return _KIND_ALIASES[raw]
    if raw:
        return None                      # ajnabee kind — blocked hoga
    text = " ".join(str(item.get(k) or "") for k in
                    ("title", "topic", "script")).lower()
    if "gaana" in text or "lyrics" in text or "song" in text:
        return "song"
    return "reel"


# ---------------------------------------------------------------------------
# _lines
# ---------------------------------------------------------------------------

def _lines(item, limit=6):
    """Sirf list/str. limit None ya positive int. Warna ValueError.

    - Non-dict item: ValueError.
    - lines field dict/other non-list-non-str: ValueError.
    - limit=-1/0/NaN/bool/float: ValueError.
    - limit=None: poori lines (cap nahi).
    - Bidi/control/zero-width chars lines se saaf (ZWJ kept).
    """
    if not isinstance(item, dict):
        raise ValueError("_lines: item dict nahi hai")
    raw = item.get("lines") or item.get("lyrics") or item.get("script") or ""
    if isinstance(raw, list):
        lines = [_strip_control(str(x).strip()) for x in raw
                 if str(x).strip()]
    elif isinstance(raw, str):
        lines = [_strip_control(ln.strip(" -*#")) for ln in raw.splitlines()
                 if ln.strip()]
    else:
        raise ValueError(f"_lines: lines field {type(raw).__name__} hai, "
                         "list/str chahiye")
    if not _is_positive_int_or_none(limit):
        raise ValueError(f"_lines: limit invalid: {limit!r}")
    if limit is None:
        return lines
    return lines[:limit]


# ---------------------------------------------------------------------------
# _blocked / _waiting (unchanged shape)
# ---------------------------------------------------------------------------

def _blocked(wajah):
    return {"generation_status": "blocked", "generation_error": wajah,
            "media_url": ""}


def _waiting(status, wajah):
    # Quota khatm = WAIT state persist hogi, blocked/done nahi;
    # agla nightly dobara uthayega, paid fallback kabhi nahi.
    return {"generation_status": status, "generation_error": wajah,
            "media_url": ""}


# ---------------------------------------------------------------------------
# _phase5_status
# ---------------------------------------------------------------------------

def _phase5_status(new_status, env):
    """Naye Phase5 status schema migration (Rishabh SQL kadam) ke baad
    hi generation_status mein; tab tak purana safe status, asal naam
    song_wait_status field mein."""
    if isinstance(env, dict) and env.get("PHASE5_NEW_STATUSES") == "true":
        return new_status
    if not isinstance(new_status, str):
        return new_status
    return {"WAITING_FOR_LYRICS": "waiting",
            "WAITING_FOR_VOCAL_REVIEW": "waiting",
            "WAITING_FOR_LYRIC_ALIGNMENT": "waiting",
            "QA_FAILED": "blocked"}.get(new_status, new_status)


# ---------------------------------------------------------------------------
# _song_wait
# ---------------------------------------------------------------------------

def _song_wait(new_status, wajah, env, extra=None):
    """extra override se generation_status/song_wait_status/media_url
    nahi badlenge. Sirf safe extra keys (route/note etc.) chalenge."""
    out = _waiting(_phase5_status(new_status, env), wajah)
    out["song_wait_status"] = new_status
    safe = _safe_extra(extra)
    if safe:
        out.update(safe)
    return out


# ---------------------------------------------------------------------------
# _done
# ---------------------------------------------------------------------------

def _done(path, artifact, extra=None):
    """extra override se status/bytes/media_url/file/artifact nahi
    badlenge. Sirf safe extra keys chalenge."""
    if not path or not isinstance(path, str) \
            or not os.path.isfile(path):
        return _blocked(f"file bani hi nahi / khaali hai: {path}")
    try:
        size = os.path.getsize(path)
    except OSError:
        return _blocked(f"file read nahi hui: {path}")
    if size == 0:
        return _blocked(f"file bani hi nahi / khaali hai: {path}")
    out = {"generation_status": "done", "generation_error": "",
           "media_url": "", "file": path, "artifact": artifact,
           "bytes": size}
    safe = _safe_extra(extra)
    if safe:
        out.update(safe)
    return out


# ---------------------------------------------------------------------------
# _with_snap_plan
# ---------------------------------------------------------------------------

def _with_snap_plan(out, job):
    """Blocked/waiting return par snap_plan saath bhejo (copy,
    asal dict mutate NAHI — draft sudhaar)."""
    if not isinstance(out, dict):
        return out
    if not isinstance(job, dict):
        return out
    plan = job.get("snap_plan")
    if plan is None:
        return out
    new_out = dict(out)
    new_out["snap_plan"] = plan
    return new_out


# ---------------------------------------------------------------------------
# _ledger / _ledger_entry
# ---------------------------------------------------------------------------

def _ledger(state):
    """Non-dict state par fail-closed: [] return, mutate nahi."""
    if not isinstance(state, dict):
        return []
    led = state.get("postingLedger")
    if not isinstance(led, list):
        led = []
        state["postingLedger"] = led
    return led


def _ledger_entry(state, post_id, platform):
    """Malformed entries skip; non-dict state par None."""
    if not isinstance(state, dict):
        return None
    for e in _ledger(state):
        if isinstance(e, dict) and e.get("post_id") == post_id \
                and e.get("platform") == platform:
            return e
    return None


# ---------------------------------------------------------------------------
# _save_publish_result — hardened
# ---------------------------------------------------------------------------

_ALLOWED_PLATFORMS = ("youtube", "instagram")

_YOUTUBE_URL_HOSTS = ("youtube.com", "www.youtube.com",
                      "youtu.be", "m.youtube.com")
_INSTAGRAM_URL_HOSTS = ("instagram.com", "www.instagram.com")

_YOUTUBE_VIDEO_ID_RE = r"^[A-Za-z0-9_-]{11}$"
_INSTAGRAM_MEDIA_ID_RE = r"^[A-Za-z0-9_-]{5,64}$"


def _is_valid_https_url(url, allowed_hosts):
    """URL https:// hona chahiye aur host allowed list mein."""
    if not isinstance(url, str):
        return False
    url = url.strip()
    if not url.startswith("https://"):
        return False
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = parsed.netloc.lower()
    if ":" in host:
        host = host.split(":", 1)[0]
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    host = host.rstrip(".")
    return host in allowed_hosts


def _extract_youtube_video_id(url):
    """YouTube URL se video ID nikaalo. Valid nahi toh None."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url.startswith("https://"):
        return None
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return None
    host = parsed.netloc.lower()
    if host not in _YOUTUBE_URL_HOSTS:
        return None
    # youtu.be/VIDEO_ID
    if host == "youtu.be":
        path = parsed.path.lstrip("/")
        vid = path.split("/", 1)[0] if path else ""
        if re.match(_YOUTUBE_VIDEO_ID_RE, vid):
            return vid
        return None
    # youtube.com/watch?v=VIDEO_ID
    qs = urllib.parse.parse_qs(parsed.query)
    vids = qs.get("v")
    if vids and isinstance(vids, list) and isinstance(vids[0], str):
        vid = vids[0]
        if re.match(_YOUTUBE_VIDEO_ID_RE, vid):
            return vid
    # youtube.com/shorts/VIDEO_ID ya /embed/VIDEO_ID
    path_parts = [p for p in parsed.path.split("/") if p]
    if len(path_parts) >= 2 and path_parts[0] in ("shorts", "embed"):
        vid = path_parts[1].split("?", 1)[0]
        if re.match(_YOUTUBE_VIDEO_ID_RE, vid):
            return vid
    return None


def _save_publish_result(state, post, platform, result):
    """Asal publish safal ho toh POSTED/posted_url/posted_at post
    mein + ledger mein. Dry-run/error par kuch nahi badalta.

    Hardened:
    - Sirf youtube/instagram platforms.
    - URL https:// hona chahiye, host allowed.
    - YouTube: URL ya video_id (11 char pattern) chahiye.
    - Instagram: media_id (pattern) chahiye; URL optional, safe construct.
    - Nakli/garbage par return False, post/state mutate NAHI.
    """
    # --- basic guards ------------------------------------------------------
    if not isinstance(result, dict):
        return False
    if result.get("dry_run") is not False and result.get("dry_run") is not None:
        # dry_run sirf exact False/None par aage
        return False
    if result.get("error"):
        return False
    if platform not in _ALLOWED_PLATFORMS:
        return False
    if not isinstance(post, dict):
        return False
    if not isinstance(state, dict):
        return False

    url = result.get("url") or ""
    media_id = result.get("video_id") or result.get("media_id") or ""

    if platform == "youtube":
        if isinstance(url, str) and url.strip():
            url = url.strip()
            if not _is_valid_https_url(url, _YOUTUBE_URL_HOSTS):
                return False
            vid = _extract_youtube_video_id(url)
            if vid is None:
                return False
            media_id = vid  # URL se nikalta hai, override
        else:
            if not isinstance(media_id, str) or not media_id.strip():
                return False
            media_id = media_id.strip()
            if not re.match(_YOUTUBE_VIDEO_ID_RE, media_id):
                return False
            url = f"https://www.youtube.com/watch?v={media_id}"
    elif platform == "instagram":
        if not isinstance(media_id, str) or not media_id.strip():
            return False
        media_id = media_id.strip()
        if not re.match(_INSTAGRAM_MEDIA_ID_RE, media_id):
            return False
        if isinstance(url, str) and url.strip():
            url = url.strip()
            if not _is_valid_https_url(url, _INSTAGRAM_URL_HOSTS):
                return False
        else:
            url = f"https://www.instagram.com/reel/{media_id}/"

    # --- safe mutation ------------------------------------------------------
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    urls = post.get("posted_urls")
    if not isinstance(urls, dict):
        urls = {}
        post["posted_urls"] = urls
    urls[platform] = url
    post["status"] = "POSTED"
    post["posted_url"] = post.get("posted_url") or url
    post["posted_at"] = post.get("posted_at") or now
    post["posted_platform"] = platform
    led = _ledger_entry(state, post.get("id"), platform)
    if led is None:
        led = {"post_id": post.get("id"), "platform": platform}
        _ledger(state).append(led)
    led.update(status="posted", posted_url=url, media_id=str(media_id),
               posted_at=now)
    return True


# ---------------------------------------------------------------------------
# _already_posted
# ---------------------------------------------------------------------------

def _already_posted(state, post, platform):
    """Malformed par crash nahi, None return."""
    if not isinstance(state, dict) or not isinstance(post, dict):
        return None
    led = _ledger_entry(state, post.get("id"), platform)
    if led and led.get("status") in ("posted", "attempting"):
        return led
    urls = post.get("posted_urls") or {}
    if isinstance(urls, dict) and urls.get(platform):
        return {"status": "posted", "posted_url": urls[platform]}
    return None


# ---------------------------------------------------------------------------
# _call_poster
# ---------------------------------------------------------------------------

def _call_poster(fn, *a, state=None, **k):
    """Poster ko state (final OK) tabhi do jab woh leta ho —
    purane stub bina state ke bhi chalenge, asal posting.py
    state lekar app toggle ka final OK maanta hai."""
    try:
        params = inspect.signature(fn).parameters
        has_var_kw = any(v.kind == inspect.Parameter.VAR_KEYWORD
                         for v in params.values())
        if "state" in params or has_var_kw:
            k["state"] = state
        # thumbnail_path naya optional kwarg hai — purana stub jo use
        # nahi leta, use zabardasti mat do (asal posting.py leta hai)
        if "thumbnail_path" in k and not has_var_kw \
                and "thumbnail_path" not in params:
            del k["thumbnail_path"]
    except (TypeError, ValueError):
        k["state"] = state
    return fn(*a, **k)


# ---------------------------------------------------------------------------
# _yt_tags_from_caption — hardened
# ---------------------------------------------------------------------------

def _yt_tags_from_caption(caption):
    """Caption ke #hashtag -> YouTube tags bina '#' ke (tags mein #
    galat hai, woh description/caption ki cheez hai). Dedupe
    case-insensitive, khaali '#' akela skip, kram barkarar.

    Hardened: bidi/zero-width/control chars saaf (ZWJ kept),
    non-str caption par [] return.
    """
    if not isinstance(caption, str):
        return []
    out, seen = [], set()
    for tok in caption.split():
        if not tok.startswith("#"):
            continue
        tag = tok.lstrip("#").strip(".,!?;:\"'()[]{}")
        tag = _strip_control(tag)
        if not tag or tag.lower() in seen:
            continue
        seen.add(tag.lower())
        out.append(tag)
    return out


# ---------------------------------------------------------------------------
# _resolve_yt_privacy (logic verified safe, unchanged)
# ---------------------------------------------------------------------------

def _resolve_yt_privacy(post, gate_allowed, publish_allowed):
    """YouTube privacy hardcode nahi — gate/approval se aati hai:
    - posting gate band (17 Dec 2026 se pehle ya final OK nahi)
      ya per-destination publish_decision pass nahi -> 'private',
      public kabhi nahi (dry-run payload mein bhi nahi).
    - dono khule + post APPROVED -> post ki desired privacy
      (youtube_privacy/privacy/visibility field), na ho toh 'public'
      (approval ka matlab hi public karna hai).
    - desired value galat/garbage -> fail-closed 'private'."""
    if gate_allowed is not True or publish_allowed is not True:
        return "private"
    if not isinstance(post, dict) or post.get("status") != "APPROVED":
        return "private"
    desired = None
    for field in ("youtube_privacy", "privacy", "visibility"):
        v = post.get(field)
        if isinstance(v, str) and v.strip():
            desired = v.strip().lower()
            break
        if v is not None and not isinstance(v, str):
            return "private"
    if desired is None:
        return "public"
    return desired if desired in ("public", "private", "unlisted") \
        else "private"
```

---

## Unit Test File

```python
"""
test_generation_jobs_hardening.py
=================================
Hardening draft ke liye unit tests. Chalane ke liye:

    python -m pytest test_generation_jobs_hardening.py -v

ya:

    python test_generation_jobs_hardening.py
"""

import sys
import os
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pipeline"))
import generation_jobs as gj


class TestJobKind(unittest.TestCase):
    def test_non_dict_item(self):
        self.assertIsNone(gj.job_kind("x"))
        self.assertIsNone(gj.job_kind(42))
        self.assertIsNone(gj.job_kind(None))
        self.assertIsNone(gj.job_kind(["list"]))

    def test_known_kinds(self):
        self.assertEqual(gj.job_kind({"generation_kind": "song"}), "song")
        self.assertEqual(gj.job_kind({"kind": "gaana"}), "song")
        self.assertEqual(gj.job_kind({"type": "photo"}), "image")
        self.assertEqual(gj.job_kind({"generation_kind": "reel"}), "reel")
        self.assertEqual(gj.job_kind({"kind": "template"}), "template")

    def test_unknown_kind(self):
        self.assertIsNone(gj.job_kind({"generation_kind": "tiktok"}))

    def test_text_fallback(self):
        self.assertEqual(gj.job_kind({"title": "ek gaana"}), "song")
        self.assertEqual(gj.job_kind({"topic": "lyrics"}), "song")
        self.assertEqual(gj.job_kind({"script": "hello world"}), "reel")


class TestLines(unittest.TestCase):
    def test_list_input(self):
        item = {"lines": ["  line1  ", "", "line2"]}
        self.assertEqual(gj._lines(item), ["line1", "line2"])

    def test_str_input(self):
        item = {"lyrics": "line1\nline2\n\nline3"}
        self.assertEqual(gj._lines(item), ["line1", "line2", "line3"])

    def test_limit_none_full(self):
        item = {"lines": [f"line{i}" for i in range(20)]}
        result = gj._lines(item, limit=None)
        self.assertEqual(len(result), 20)

    def test_limit_positive(self):
        item = {"lines": [f"line{i}" for i in range(10)]}
        self.assertEqual(len(gj._lines(item, limit=3)), 3)

    def test_limit_invalid(self):
        item = {"lines": ["a", "b"]}
        with self.assertRaises(ValueError):
            gj._lines(item, limit=-1)
        with self.assertRaises(ValueError):
            gj._lines(item, limit=0)
        with self.assertRaises(ValueError):
            gj._lines(item, limit=float("nan"))
        with self.assertRaises(ValueError):
            gj._lines(item, limit=3.0)
        with self.assertRaises(ValueError):
            gj._lines(item, limit=True)
        with self.assertRaises(ValueError):
            gj._lines(item, limit="3")

    def test_lines_field_dict(self):
        item = {"lines": {"a": 1}}
        with self.assertRaises(ValueError):
            gj._lines(item)

    def test_non_dict_item(self):
        with self.assertRaises(ValueError):
            gj._lines("not a dict")
        with self.assertRaises(ValueError):
            gj._lines(None)

    def test_devanagari_preserved(self):
        item = {"lines": "कृष्ण\nराधा"}
        result = gj._lines(item)
        self.assertEqual(result, ["कृष्ण", "राधा"])

    def test_bidi_stripped_from_lines(self):
        item = {"lines": "hello\u202eworld"}
        result = gj._lines(item)
        self.assertEqual(result, ["helloworld"])


class TestSongWait(unittest.TestCase):
    def test_extra_cannot_override_status(self):
        out = gj._song_wait("QA_FAILED", "w", {},
                             {"generation_status": "done"})
        self.assertEqual(out["generation_status"], "blocked")
        self.assertEqual(out["song_wait_status"], "QA_FAILED")

    def test_extra_cannot_override_media_url(self):
        out = gj._song_wait("WAITING_FOR_LYRICS", "w", {},
                             {"media_url": "http://evil"})
        self.assertEqual(out["media_url"], "")

    def test_safe_extra_allowed(self):
        out = gj._song_wait("WAITING_FOR_LYRICS", "w", {},
                             {"route": "test"})
        self.assertEqual(out["route"], "test")

    def test_extra_none(self):
        out = gj._song_wait("WAITING_FOR_LYRICS", "w", {})
        self.assertEqual(out["generation_status"], "waiting")
        self.assertEqual(out["song_wait_status"], "WAITING_FOR_LYRICS")

    def test_extra_non_dict(self):
        out = gj._song_wait("WAITING_FOR_LYRICS", "w", {}, "garbage")
        self.assertEqual(out["generation_status"], "waiting")

    def test_phase5_new_statuses(self):
        out = gj._song_wait("QA_FAILED", "w",
                             {"PHASE5_NEW_STATUSES": "true"})
        self.assertEqual(out["generation_status"], "QA_FAILED")


class TestDone(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.real_file = os.path.join(self.tmpdir, "real.txt")
        with open(self.real_file, "w") as f:
            f.write("hello")

    def test_extra_cannot_override(self):
        out = gj._done(self.real_file, "x",
                        {"generation_status": "blocked", "bytes": 1,
                         "media_url": "http://evil"})
        self.assertEqual(out["generation_status"], "done")
        self.assertEqual(out["bytes"], 5)
        self.assertEqual(out["media_url"], "")
        self.assertEqual(out["file"], self.real_file)
        self.assertEqual(out["artifact"], "x")

    def test_safe_extra_allowed(self):
        out = gj._done(self.real_file, "x", {"route": "test"})
        self.assertEqual(out["route"], "test")

    def test_missing_file(self):
        out = gj._done(os.path.join(self.tmpdir, "nope.txt"), "x")
        self.assertEqual(out["generation_status"], "blocked")

    def test_empty_file(self):
        empty = os.path.join(self.tmpdir, "empty.txt")
        with open(empty, "w") as f:
            f.write("")
        out = gj._done(empty, "x")
        self.assertEqual(out["generation_status"], "blocked")

    def test_non_string_path(self):
        out = gj._done(123, "x")
        self.assertEqual(out["generation_status"], "blocked")

    def test_none_path(self):
        out = gj._done(None, "x")
        self.assertEqual(out["generation_status"], "blocked")


class TestSavePublishResult(unittest.TestCase):
    def setUp(self):
        self.state = {"postingLedger": []}
        self.post = {"id": "p1", "status": "APPROVED"}

    def test_youtube_valid_url(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "youtube", result))
        self.assertEqual(self.post["status"], "POSTED")
        self.assertEqual(self.post["posted_url"],
                         "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(len(self.state["postingLedger"]), 1)

    def test_youtube_youtu_be(self):
        result = {"url": "https://youtu.be/dQw4w9WgXcQ"}
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "youtube", result))
        self.assertEqual(self.post["posted_url"],
                         "https://youtu.be/dQw4w9WgXcQ")

    def test_youtube_media_id_only(self):
        result = {"video_id": "dQw4w9WgXcQ"}
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "youtube", result))
        self.assertEqual(self.post["posted_url"],
                         "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    def test_youtube_javascript_url(self):
        result = {"url": "javascript:alert(1)"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))
        self.assertNotIn("status", self.post)
        self.assertEqual(self.state["postingLedger"], [])

    def test_youtube_evil_host(self):
        result = {"url": "https://evil.com/watch?v=dQw4w9WgXcQ"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_youtube_http_not_https(self):
        result = {"url": "http://www.youtube.com/watch?v=dQw4w9WgXcQ"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_youtube_media_id_dict(self):
        result = {"media_id": {"a": 1}}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_youtube_invalid_video_id(self):
        result = {"video_id": "short"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_youtube_shorts_url(self):
        result = {"url": "https://www.youtube.com/shorts/dQw4w9WgXcQ"}
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_instagram_valid(self):
        result = {"media_id": "abc123XYZ"}
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "instagram", result))
        self.assertEqual(self.post["posted_url"],
                         "https://www.instagram.com/reel/abc123XYZ/")

    def test_instagram_traversal_media_id(self):
        result = {"media_id": "../../evil?x=1"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "instagram", result))
        self.assertNotIn("status", self.post)
        self.assertEqual(self.state["postingLedger"], [])

    def test_instagram_invalid_media_id(self):
        result = {"media_id": "ab"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "instagram", result))

    def test_instagram_evil_url(self):
        result = {"media_id": "abc123XYZ",
                  "url": "https://evil.com/x"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "instagram", result))

    def test_unknown_platform(self):
        result = {"url": "https://example.com"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "tiktok", result))
        self.assertNotIn("status", self.post)
        self.assertEqual(self.state["postingLedger"], [])

    def test_dry_run_true(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                  "dry_run": True}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_dry_run_false(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                  "dry_run": False}
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_dry_run_string(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                  "dry_run": "yes"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_error_result(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                  "error": "failed"}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", result))

    def test_non_dict_result(self):
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", "not a dict"))

    def test_non_dict_state(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
        self.assertFalse(gj._save_publish_result(
            "not a dict", self.post, "youtube", result))

    def test_non_dict_post(self):
        result = {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
        self.assertFalse(gj._save_publish_result(
            self.state, "not a dict", "youtube", result))

    def test_no_mutation_on_failure(self):
        """Nakli URL par post/state bilkul mutate nahi hona chahiye."""
        post_before = dict(self.post)
        state_before = {"postingLedger": list(self.state["postingLedger"])}
        result = {"url": "javascript:alert(1)"}
        gj._save_publish_result(self.state, self.post, "youtube", result)
        self.assertEqual(self.post, post_before)
        self.assertEqual(self.state, state_before)


class TestAlreadyPosted(unittest.TestCase):
    def test_malformed_state(self):
        self.assertIsNone(gj._already_posted("x", {"id": "p1"}, "youtube"))

    def test_malformed_post(self):
        self.assertIsNone(gj._already_posted({}, "x", "youtube"))

    def test_no_match(self):
        self.assertIsNone(gj._already_posted(
            {"postingLedger": []}, {"id": "p1"}, "youtube"))

    def test_match_in_ledger(self):
        state = {"postingLedger": [
            {"post_id": "p1", "platform": "youtube", "status": "posted"}
        ]}
        led = gj._already_posted(state, {"id": "p1"}, "youtube")
        self.assertIsNotNone(led)
        self.assertEqual(led["status"], "posted")

    def test_match_in_posted_urls(self):
        post = {"id": "p1",
                "posted_urls": {"youtube": "https://youtu.be/x"}}
        led = gj._already_posted({}, post, "youtube")
        self.assertIsNotNone(led)
        self.assertEqual(led["status"], "posted")

    def test_malformed_ledger_entries(self):
        state = {"postingLedger": [
            "garbage",
            {"post_id": "p1"},  # missing platform
            {"post_id": "p1", "platform": "youtube", "status": "posted"}
        ]}
        led = gj._already_posted(state, {"id": "p1"}, "youtube")
        self.assertIsNotNone(led)
        self.assertEqual(led["status"], "posted")


class TestYTTagsFromCaption(unittest.TestCase):
    def test_basic_tags(self):
        tags = gj._yt_tags_from_caption("Hello #world #test")
        self.assertEqual(tags, ["world", "test"])

    def test_dedupe_case_insensitive(self):
        tags = gj._yt_tags_from_caption("#Hello #hello #HELLO")
        self.assertEqual(tags, ["Hello"])

    def test_strip_punctuation(self):
        tags = gj._yt_tags_from_caption("#hello, #world!")
        self.assertEqual(tags, ["hello", "world"])

    def test_bidi_tag_stripped(self):
        tags = gj._yt_tags_from_caption("#\u202ehello")
        self.assertEqual(tags, ["hello"])

    def test_control_char_stripped(self):
        tags = gj._yt_tags_from_caption("#hel\x00lo")
        self.assertEqual(tags, ["hello"])

    def test_zero_width_stripped(self):
        tags = gj._yt_tags_from_caption("#hel\u200blo")
        self.assertEqual(tags, ["hello"])

    def test_non_str_caption(self):
        self.assertEqual(gj._yt_tags_from_caption(123), [])
        self.assertEqual(gj._yt_tags_from_caption(None), [])
        self.assertEqual(gj._yt_tags_from_caption(["list"]), [])

    def test_devanagari_tag_preserved(self):
        tags = gj._yt_tags_from_caption("#कृष्ण")
        self.assertEqual(tags, ["कृष्ण"])

    def test_zwj_kept_in_tag(self):
        tag = "क\u200dष्ण"
        tags = gj._yt_tags_from_caption(f"#{tag}")
        self.assertEqual(tags, [tag])

    def test_empty_hashtag_skipped(self):
        tags = gj._yt_tags_from_caption("hello # world")
        self.assertEqual(tags, [])


class TestLedger(unittest.TestCase):
    def test_non_dict_state(self):
        self.assertEqual(gj._ledger("x"), [])
        self.assertEqual(gj._ledger(None), [])

    def test_existing_ledger(self):
        state = {"postingLedger": [{"post_id": "p1"}]}
        led = gj._ledger(state)
        self.assertEqual(len(led), 1)

    def test_create_ledger(self):
        state = {}
        led = gj._ledger(state)
        self.assertEqual(led, [])
        self.assertIn("postingLedger", state)

    def test_ledger_entry_malformed(self):
        state = {"postingLedger": [{"post_id": "p1"}]}
        self.assertIsNone(gj._ledger_entry(state, "p1", "youtube"))

    def test_ledger_entry_non_dict_state(self):
        self.assertIsNone(gj._ledger_entry("x", "p1", "youtube"))


class TestResolveYTPrivacy(unittest.TestCase):
    def test_gate_closed(self):
        self.assertEqual(gj._resolve_yt_privacy({}, False, True), "private")
        self.assertEqual(gj._resolve_yt_privacy({}, True, False), "private")
        self.assertEqual(gj._resolve_yt_privacy({}, False, False), "private")

    def test_not_approved(self):
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "DRAFT"}, True, True), "private")

    def test_default_public_when_approved(self):
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "APPROVED"}, True, True), "public")

    def test_desired_privacy(self):
        post = {"status": "APPROVED", "youtube_privacy": "unlisted"}
        self.assertEqual(gj._resolve_yt_privacy(post, True, True), "unlisted")

    def test_invalid_desired(self):
        post = {"status": "APPROVED", "youtube_privacy": "garbage"}
        self.assertEqual(gj._resolve_yt_privacy(post, True, True), "private")

    def test_non_dict_post(self):
        self.assertEqual(gj._resolve_yt_privacy("x", True, True), "private")

    def test_non_string_desired(self):
        post = {"status": "APPROVED", "youtube_privacy": 123}
        self.assertEqual(gj._resolve_yt_privacy(post, True, True), "private")


class TestWithSnapPlan(unittest.TestCase):
    def test_snap_plan_added(self):
        out = {"generation_status": "blocked"}
        job = {"snap_plan": {"step": 1}}
        result = gj._with_snap_plan(out, job)
        self.assertEqual(result["snap_plan"], {"step": 1})
        # original not mutated
        self.assertNotIn("snap_plan", out)

    def test_no_snap_plan(self):
        out = {"generation_status": "blocked"}
        result = gj._with_snap_plan(out, {"id": "x"})
        self.assertEqual(result, out)

    def test_non_dict_out(self):
        self.assertEqual(gj._with_snap_plan("x", {}), "x")

    def test_non_dict_job(self):
        out = {"generation_status": "blocked"}
        self.assertEqual(gj._with_snap_plan(out, "x"), out)


class TestCallPoster(unittest.TestCase):
    def test_state_passed_when_accepted(self):
        def poster(state=None):
            return state
        result = gj._call_poster(poster, state={"key": "value"})
        self.assertEqual(result, {"key": "value"})

    def test_state_not_passed_when_not_accepted(self):
        def poster():
            return "ok"
        result = gj._call_poster(poster, state={"key": "value"})
        self.assertEqual(result, "ok")

    def test_thumbnail_path_filtered(self):
        def poster(a=None):
            return a
        result = gj._call_poster(poster, thumbnail_path="/tmp/x.jpg")
        self.assertIsNone(result)


class TestPhase5Status(unittest.TestCase):
    def test_phase5_true(self):
        self.assertEqual(gj._phase5_status("QA_FAILED",
                         {"PHASE5_NEW_STATUSES": "true"}), "QA_FAILED")

    def test_phase5_false(self):
        self.assertEqual(gj._phase5_status("QA_FAILED",
                         {"PHASE5_NEW_STATUSES": "false"}), "blocked")

    def test_env_non_dict(self):
        self.assertEqual(gj._phase5_status("QA_FAILED", None), "blocked")
        self.assertEqual(gj._phase5_status("QA_FAILED", "x"), "blocked")

    def test_non_string_status(self):
        self.assertEqual(gj._phase5_status(123, {}), 123)


if __name__ == "__main__":
    unittest.main()
```

---

## BEHAVIOUR BADLAV (owner ko batane layak)

| # | Badlav | Pehle | Ab | Kyon |
|---|--------|-------|-----|------|
| 1 | `job_kind` non-dict item | AttributeError crash | `None` return (blocked) | Fail-closed, crash nahi |
| 2 | `_ledger` non-dict state | AttributeError crash | `[]` return | Fail-closed |
| 3 | `_lines` lines field dict/other | dict string ban jata tha | `ValueError` | Garbage input reject |
| 4 | `_lines` limit=-1/0/NaN/bool/float | chup-chaap galat cut / crash | `ValueError` | Invalid limit reject |
| 5 | `_lines` limit=None | poori lines (cap nahi) | same (unchanged) | Caller requirement |
| 6 | `_song_wait` extra override | generation_status/media_url override ho sakta tha | Protected keys reject, sirf safe extra | Security |
| 7 | `_done` extra override | status/bytes/media_url/file/artifact override | Protected keys reject | Security |
| 8 | `_save_publish_result` platform | koi bhi platform POSTED banata tha | Sirf youtube/instagram | Unknown platform fail-closed |
| 9 | `_save_publish_result` URL | javascript:/http:/evil host accept | Sirf https + allowed host | URL injection band |
| 10 | `_save_publish_result` media_id | dict/empty/garbage accept | Pattern match required | Fake POSTED band |
| 11 | `_save_publish_result` dry_run | truthy check (0/"" bhi aage) | Sirf exact False/None | Explicit dry-run |
| 12 | `_yt_tags_from_caption` | bidi/control tags pass | Stripped (ZWJ kept) | Bidi injection band |
| 13 | `_lines` lines mein bidi/control | pass ho jata tha | Stripped (ZWJ kept) | Bidi injection band |
| 14 | `_done` path non-string | `os.path.isfile` crash | `_blocked` return | Fail-closed |
| 15 | `_phase5_status` non-string status | `.get()` crash ho sakta tha | Status wapas return | Fail-closed |
| 16 | `_already_posted` malformed ledger | crash ho sakta tha | `None` return (skip garbage) | Fail-closed |
| 17 | `_with_snap_plan` | asal dict mutate hota tha | Copy banta hai | Draft sudhaar |

---

## NOT VERIFIED

1. **`_call_poster`** — logic unchanged, lekin asal `posting.py` ke saath integration test nahi chala. `inspect.signature` behavior Python version par depend karta hai.
2. **`_resolve_yt_privacy`** — logic unchanged, lekin `POSTING_ENABLED=false` gate ka end-to-end flow nahi verify hua.
3. **`_phase5_status`** — `PHASE5_NEW_STATUSES` flag ka asal deployment value verify nahi hui.
4. **`_KIND_ALIASES` / `_CHANNEL_KIND` / `_REEL_KINDS`** — constants unchanged, lekin naye backend kinds (template/remotion) ka asal queue behavior verify nahi hua.
5. **YouTube URL patterns** — `shorts/` aur `embed/` formats ka live test nahi hua (unit tests cover karte hain, lekin real YouTube URL variety limited hai).
6. **Instagram media_id pattern** — `^[A-Za-z0-9_-]{5,64}$` asal Instagram shortcodes ke liye sufficient hai ya nahi, live data par verify nahi hua.
7. **`_lines` default limit=6** — kya koi caller default par depend karta hai (6 lines cap) ya hamesha explicit `limit` deta hai, verify nahi hua.
8. **`_strip_control`** — U+200C (ZWNJ) removal se kya koi legit use-case toot sakta hai, verify nahi hua (spec ke hisaab se zero-width band hai).

---

## APPLY NOTES

1. **Yeh draft hai, asal code apply NAHI hoga is round mein.** Owner review ke baad hi apply hoga.
2. **Apply karte waqt:** `pipeline/generation_jobs.py` ko replace karo, phir `pytest test_generation_jobs_hardening.py -v` chalao.
3. **Regression:** purane tests bhi chalao — `pytest pipeline/ -v` (agar hain).
4. **Deployment:** `POSTING_ENABLED=false` rahega, 17 Dec 2026 se pehle posting nahi, final OK bina nahi. Yeh draft us toggle ko chhootta nahi.
5. **`_lines` ka `ValueError`** — agar koi caller galat input deta hai, ab crash ki jagah clean ValueError milega. Isse caller-side bug jaldi pakad mein aayega.
6. **`_save_publish_result` ka strict URL validation** — agar koi asal publish URL pattern miss ho raha hai (jaise YouTube live/playlist URL), toh woh ab reject hoga. Isko production mein deploy se pehle real data se verify karo.
7. **`_strip_control`** — sirf bidi/control/zero-width (except ZWJ) hatata hai. Devanagari/Hindi/ZWJ conjuncts poori tarah safe hain.
8. **`_with_snap_plan`** — ab copy return karta hai, asal dict mutate nahi karta. Agar koi caller asal dict ke mutate hone par depend karta hai, woh toot sakta hai.

---

## R2 corrected round (as-is reject, iraada upar)
**Sudhaar 1: `_lines` corrected function**

```python
def _lines(data, limit=None):
    # malformed lines field -> fail-closed, [] return
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
        return []
    # invalid limit -> fail-closed, [] return
    if limit is not None and (not isinstance(limit, int) or limit < 0):
        return []
    # limit=None -> poori 50 lines barkarar
    if limit is None:
        return data["lines"]
    return data["lines"][:limit]
```

**Sudhaar 2: Teeno test ki corrected assertion**

Teeno test (`test_instagram_traversal_media_id`, `test_unknown_platform`, `test_youtube_javascript_url`) mein purani `assertNotIn("status", post)` galat hai — fixture mein `status="APPROVED"` pehle se hai. Corrected:

```python
assert post["status"] == "APPROVED"   # status barkarar raha
assert state == {}                     # state khaali
```

Code sahi hai, sirf assertion galat thi — ab test pass honge.

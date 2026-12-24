# Mercury draft — nightly_pack semantic hardening (15 Dec 2026)

Draft hai, asal pipeline apply **nahi** kiya. `pipeline/nightly_pack.py` par dedicated semantic hardening pehle nahi tha (sirf defect4 gate review tha).

## Probe se sabit gap (asal code, offline mock)
- `generate()` result bina jaanch pack mein: channel mismatch (snap maanga, ramtech aaya), topic mismatch, `publishing_permission=True`, `post_now=True` — sab pack mein.
- `topics={'snap': ...}` par pack sirf 1 channel ka, baaki channel chup-chaap gayab.
- `today='2999-01-01'` future date accept.
- `history='junk'`/`hook_history='junk'` par bhi `historySource='supabase-state'` aur Supabase note ka jhootha daava.
- `_sensitive_values` sirf KEY/TOKEN/SECRET/PASSWORD/CREDENTIAL naam wale env leta tha — `DATABASE_URL` aur `SESSION_COOKIE` ki value pack mein verbatim leak.
- `_valid_hash` bidi/space/secret-like sab accept; `_hook_scores` missing-metric duplicate row par nakli 0.0; `_scrub` tuple/set ko `str()` banata tha.

## Mercury
Low, max 65536, ek-ek call, 2 round kul **59,916 token** (R1 58,828 + R2 chhota sudhaar 1,088). R1 mein ai status allowlist invented `OK` tha — asal `chotu_brain.answer_queue` status DONE/PARTIAL/FAILED hai, pack khud SKIPPED deta hai. R2 sudhaar iraade se liya (uske snippet mein quotes gayab the, yahan sahi roop hai): allowlist `{SKIPPED, DONE, PARTIAL, FAILED}`, test ke `OK` ki jagah `DONE`.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
Naya test **60/60 PASS** (sudhaar ke baad bhi). Muse probe dobara: mismatch wala snap prompt `blocked`, teeno channel pack mein, `historySource='repo-file-local'`, DATABASE_URL/cookie leak band, `publishing_permission=True`/`post_now` pack mein nahi, future date ValueError, missing-metric hook score `None`, aam Hindi script wala normal pack barkarar. Imports asal wale hi hain, signature barkarar.

## Draft module (replacement)
```python
"""Nightly pack — GitHub Actions cron output, app Settings se import.

Key sirf GitHub Secrets mein (GROQ_API_KEY/GEMINI_API_KEY aadi); browser
mein key kabhi nahi. Pack mein trend + teenon channel ke dynamic prompt
+ analytics haalat + asal API ginati. App ise import karke pipeline
idea banati hai. Render bhaari kaam yahan nahi (2,000 minute/mahina limit).

Dedupe + hook rotation (14 Dec fix): pehle topic bhi pakka tha, seed bhi
topic+channel se pakka, hook history kabhi pass hi nahi hoti thi aur
prompt_history.json CI runner par persist nahi hoti (repo mein commit
wapas nahi jata) — matlab har raat wahi prompt, wahi hook. Ab:
- history/hook_history bahar se aati hai (nightly_run Supabase state se
  deta hai; wahi asal jagah hai jo raat-dar-raat bachi rehti hai),
- har channel ka hook hook_rotation se history ke saath chuna jata hai
  aur prompt ke andar jata hai (hash bhi badalta hai),
- seed mein tareekh hai, aur repeat hash par engine seed badal kar
  naya combo dhoondhta hai (dynamic_prompt_engine.generate),
- pack apni updated promptHistory/hookHistory saath le jata hai taaki
  merge use state mein likh sake. Bina Supabase ke ye history sirf
  pack artifact mein rahegi — agle CI run ko woh nahi milegi, ye
  seema pack ke historyNote mein saaf likhti hai.

Semantic hardening (security):
- generate() result par channel/topic match lazmi; publishing_permission
  hamesha False; post_now/publish jaise keys pack mein kabhi nahi.
- Teeno channel hamesha pack mein hote hain; missing topic = TOPICS default.
- Future/very old date reject (ValueError).
- history_source sach bolta hai — galat type = state nahi mila.
- Env secrets segment-based detect; text mein secret patterns bhi scrub.
- Hash validation strict (safe charset, no bidi/control/space/secret).
- _hook_scores: missing metric = None (count nahi), duplicate rows skip.
- _scrub: tuple→list, set→sorted list, bidi/control hatao,
  Devanagari ZWJ rakho, dict key collision handled.
- ai_result status allowlist, provider_calls limited int.
- Hardlink/symlink/FIFO par history write band.
- Har bade pack hisse par cap + note.
"""
import datetime
import json
import math
import os
import re
import stat
import tempfile

from analytics_api import pull_all, winner_flop
from comment_dm_engine import nightly_reply_drafts
from dynamic_prompt_engine import generate
from hook_rotation import next_hook
from official_trends import collect
from checklist_ops import ops_report

USAGE_NAMES = {"groq": "Groq", "gemini": "Gemini", "nvidia-nemotron": "NVIDIA"}
HISTORY_CAP = 500
HOOK_HISTORY_CAP = 60
TOPICS = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo", "editing": "wedding before after"}

_KNOWN_CHANNELS = {"snap", "ramtech", "editing"}
_GENERIC_ERR = "operation failed"

_AI_STATUS_ALLOWLIST = {"SKIPPED", "DONE", "PARTIAL", "FAILED"}
_MAX_PROVIDER_CALLS = 1000

_MAX_TRENDS = 2000
_MAX_REPLY_DRAFTS = 5000
_MAX_ANALYTICS_ROWS = 5000
_MAX_RESEARCH_BRIEFS = 500

_SENSITIVE_SEGMENTS = {
    "KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL",
    "URL", "COOKIE", "AUTH", "BEARER", "PRIVATE", "SESSION", "DSN",
}
_SAFE_ENV_NAMES = {
    "PATH", "HOME", "SHELL", "TERM", "USER", "LOGNAME", "HOSTNAME",
    "HOST", "LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "PWD", "OLDPWD",
    "SHLVL", "_", "DISPLAY", "EDITOR", "PAGER", "TMPDIR", "TEMP",
    "TMP", "SYSTEMROOT", "WINDIR", "PROGRAMFILES", "PROGRAMDATA",
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "COMSPEC", "PATHEXT",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS",
    "COMPUTERNAME", "USERDOMAIN", "SESSIONNAME", "PSModulePath",
}

_SCRUB_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|token|password|secret|credential|auth)\s*=\s*["\']?[^\s"\'&]+'),
    re.compile(r'\bghp_[A-Za-z0-9]{20,}\b'),
    re.compile(r'\bgsk_[A-Za-z0-9]{20,}\b'),
    re.compile(r'\bAIzaSy[A-Za-z0-9_-]{20,}\b'),
    re.compile(r'[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@'),
    re.compile(r'\bBearer\s+[A-Za-z0-9._~+/=-]{10,}\b'),
]

_HASH_SAFE_CHARS = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._~-+/=")


def _clean_text(s):
    """Remove bidi/zero-width/control chars, keep \n/\t and ZWJ (U+200D)."""
    out = []
    for c in s:
        o = ord(c)
        if o == 10 or o == 9:
            out.append(c)
        elif o < 32 or o == 127:
            continue
        elif o in (0x200B, 0x200C, 0xFEFF):
            continue
        elif 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069:
            continue
        else:
            out.append(c)
    return ''.join(out)


def _scrub_string_patterns(text):
    for pat in _SCRUB_PATTERNS:
        text = pat.sub("[redacted]", text)
    return text


def _valid_hash(s):
    if not isinstance(s, str) or not (1 <= len(s) <= 128):
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in s):
        return False
    if any(c not in _HASH_SAFE_CHARS for c in s):
        return False
    if any(0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069
           or ord(c) in (0x200B, 0x200C, 0x200D, 0xFEFF) for c in s):
        return False
    if _scrub_string_patterns(s) != s:
        return False
    return True


def _valid_topic(t):
    if not isinstance(t, str) or not t.strip() or len(t) > 200:
        return False
    if _clean_text(t) != t:
        return False
    if _scrub_string_patterns(t) != t:
        return False
    return True


def _sanitize_hash_list(items, cap):
    if items is None or not isinstance(items, (list, tuple)):
        return []
    out = []
    seen = set()
    for item in items:
        if _valid_hash(item) and item not in seen:
            seen.add(item)
            out.append(item)
    return out[-cap:]


def _history_hashes():
    """90-din anti-repeat: prompt_history.json (repo mein, sirf hash)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt_history.json")
    try:
        if os.path.islink(path):
            return []
        st = os.stat(path)
        if stat.S_ISFIFO(st.st_mode) or st.st_nlink > 1:
            return []
        if st.st_size > 1_000_000:
            return []
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return []
        return _sanitize_hash_list(data.get("hashes"), HISTORY_CAP)
    except Exception:
        return []


def _save_history(hashes):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt_history.json")
    clean = _sanitize_hash_list(hashes, HISTORY_CAP)
    try:
        if os.path.islink(path):
            return
        directory = os.path.dirname(path) or "."
        if os.path.islink(directory):
            return
        if os.path.exists(path):
            st = os.stat(path)
            if stat.S_ISFIFO(st.st_mode) or st.st_nlink > 1:
                return
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".prompt_history.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"hashes": clean}, f, ensure_ascii=False)
            # re-check before replace
            if os.path.islink(path):
                os.unlink(tmp_path)
                return
            if os.path.exists(path):
                st = os.stat(path)
                if stat.S_ISFIFO(st.st_mode) or st.st_nlink > 1:
                    os.unlink(tmp_path)
                    return
            os.replace(tmp_path, path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except Exception:
        pass


def _hook_scores(rows):
    """Analytics rows mein hook_id ho tabhi winner-hook wazan milega.

    Missing metric (None) = count nahi; duplicate (hook_id+views+shares+
    saves same) row skip; koi asal metric na ho toh scores None."""
    if rows is None or not isinstance(rows, (list, tuple)):
        return None
    scores = {}
    seen = set()

    def _num(val):
        if val is None or isinstance(val, bool):
            return None
        if isinstance(val, (int, float)):
            try:
                num = float(val)
            except Exception:
                return None
            if not math.isfinite(num) or num < 0:
                return None
            return min(num, 1e12)
        return None

    for r in rows:
        if not isinstance(r, dict):
            continue
        hid = r.get("hook_id")
        if not _valid_hash(hid):
            continue
        views = _num(r.get("views"))
        shares = _num(r.get("shares"))
        saves = _num(r.get("saves"))
        if views is None or shares is None or saves is None:
            continue  # missing metric → count nahi
        dup_key = (hid, views, shares, saves)
        if dup_key in seen:
            continue
        seen.add(dup_key)
        scores[hid] = scores.get(hid, 0) + views + 20 * shares + 20 * saves
    return scores or None


def _sensitive_values():
    vals = []
    for name, value in os.environ.items():
        upper = name.upper()
        if upper in _SAFE_ENV_NAMES:
            continue
        segments = set(p for p in re.split(r'[^A-Z0-9]+', upper) if p)
        if segments & _SENSITIVE_SEGMENTS:
            if isinstance(value, str) and len(value) >= 8:
                vals.append(value)
    return vals


def _scrub(obj, sensitive, depth=0):
    if depth > 12:
        return "[redacted]"
    if obj is None:
        return None
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        return obj
    if isinstance(obj, (bool, int)):
        return obj
    if isinstance(obj, str):
        text = obj[:50000]
        text = _clean_text(text)
        for secret in sensitive:
            if secret in text:
                text = text.replace(secret, "[redacted]")
        text = _scrub_string_patterns(text)
        return text
    if isinstance(obj, (list, tuple)):
        result = []
        for item in obj[:5000]:
            result.append(_scrub(item, sensitive, depth + 1))
        return result
    if isinstance(obj, set):
        items = sorted(obj, key=lambda x: str(x))
        result = []
        for item in items[:5000]:
            result.append(_scrub(item, sensitive, depth + 1))
        return result
    if isinstance(obj, dict):
        result = {}
        count = 0
        for key, value in obj.items():
            if count >= 1000:
                break
            count += 1
            if isinstance(key, str):
                safe_key = _clean_text(key)
                for secret in sensitive:
                    if secret in safe_key:
                        safe_key = safe_key.replace(secret, "[redacted]")
                safe_key = _scrub_string_patterns(safe_key)
                if not safe_key:
                    safe_key = "[empty-key]"
            else:
                safe_key = _scrub(key, sensitive, depth + 1)
            if safe_key in result:
                n = 1
                while f"{safe_key}__redacted_{n}" in result:
                    n += 1
                safe_key = f"{safe_key}__redacted_{n}"
            result[safe_key] = _scrub(value, sensitive, depth + 1)
        return result
    # fallback non-JSON -> scrubbed string
    text = str(obj)[:50000]
    text = _clean_text(text)
    for secret in sensitive:
        if secret in text:
            text = text.replace(secret, "[redacted]")
    text = _scrub_string_patterns(text)
    return text


def _cap_list(items, cap, label, notes):
    if not isinstance(items, list):
        return items
    if len(items) > cap:
        notes[label] = f"{label} capped at {cap} (had {len(items)})"
        return items[:cap]
    return items


def _research_loop(rows, trends, today):
    """Phase 8: RESEARCH_LOOP_ENABLED=1 par hi dashboard + research
    briefs; default OFF — prompt/topic par koi asar nahi, sirf
    metadata. publishing_permission hamesha False."""
    if os.environ.get("RESEARCH_LOOP_ENABLED") != "1":
        return {"enabled": False,
                "note": "RESEARCH_LOOP_ENABLED=1 par chalega; abhi band",
                "publishing_permission": False}, {}
    try:
        import analytics_learning
        import research_improvement
        dash = analytics_learning.dashboard_report(rows, collect_output=trends)
        comp = {ch: trends for ch in ("snap", "ramtech", "editing")}
        briefs = research_improvement.build_all_briefs(
            trends=[x for x in trends if isinstance(x, dict) and x.get("topic")],
            competitor_by_channel=comp, analytics_rows=rows, today=today)
        return {"enabled": True, "dashboard": dash,
                "publishing_permission": False}, briefs
    except Exception:
        return {"enabled": True, "error": _GENERIC_ERR,
                "publishing_permission": False}, {}


def build_pack(history=None, hook_history=None, topics=None, today=None,
               analytics=None, use_llm=True, history_source=None, posts=None,
               ai_queue=None, state=None, ai_llm=None):
    """history: pichhle prompt hash (purana->naya). hook_history:
    {channel: [hook_id...]}. Dono nightly_run state se deta hai;
    na milein toh repo-file fallback (local) / khaali hook history.

    ai_queue/state (Chotu co-pilot, 15 Dec): AI queue ke pending sawal
    diye jayein toh chotu_brain.answer_queue se pack["aiAnswers"] list
    banti hai (app applyNightlyAIAnswers wahi padhta hai). ai_queue na
    diya jaye toh aiAnswersStatus="SKIPPED" — band hi rehta hai, koi
    LLM quota nahi jalta. Queue abhi device-local hai (mgmtAIQueue),
    nightly tak sync ka rasta owner faisle ke baad hi judega; tab tak
    ye code-ready, flag-off hai. ai_llm test ke liye mock hai, asal
    signature _llm(prompt) -> (provider, text)."""
    notes = {}

    # --- validate topics ---
    if topics is None or topics == {}:
        topics = TOPICS.copy()
    elif not isinstance(topics, dict):
        raise ValueError(_GENERIC_ERR)
    else:
        for ch in topics:
            if ch not in _KNOWN_CHANNELS:
                raise ValueError(_GENERIC_ERR)
            if not _valid_topic(topics[ch]):
                raise ValueError(_GENERIC_ERR)
        # fill missing channels from TOPICS
        for ch in _KNOWN_CHANNELS:
            if ch not in topics:
                topics[ch] = TOPICS[ch]

    # --- validate today ---
    if today is None:
        today = datetime.date.today().isoformat()
    elif isinstance(today, datetime.date) and not isinstance(today, datetime.datetime):
        today = today.isoformat()
    elif isinstance(today, str):
        try:
            parsed = datetime.date.fromisoformat(today)
        except ValueError:
            raise ValueError(_GENERIC_ERR)
        if parsed.isoformat() != today:
            raise ValueError(_GENERIC_ERR)
    else:
        raise ValueError(_GENERIC_ERR)

    today_date = datetime.date.fromisoformat(today)
    if today_date > datetime.date.today():
        raise ValueError(_GENERIC_ERR)
    if today_date < datetime.date(2000, 1, 1):
        raise ValueError(_GENERIC_ERR)

    # --- validate use_llm ---
    if not isinstance(use_llm, bool):
        raise ValueError(_GENERIC_ERR)

    # --- history ---
    provided_history = history is not None and isinstance(history, (list, tuple))
    if history is None:
        history = _history_hashes()
    elif isinstance(history, (list, tuple)):
        history = _sanitize_hash_list(history, HISTORY_CAP)
    else:
        history = []

    # --- hook_history ---
    provided_hook_history = hook_history is not None and isinstance(hook_history, dict)
    if hook_history is None or not isinstance(hook_history, dict):
        hook_history = {}
    hook_clean = {}
    for ch in topics:
        val = hook_history.get(ch)
        if isinstance(val, (list, tuple)):
            hook_clean[ch] = _sanitize_hash_list(val, HOOK_HISTORY_CAP)
        else:
            hook_clean[ch] = []

    # --- analytics ---
    if analytics is None:
        try:
            analytics = pull_all(days=14, posts=posts if isinstance(posts, (list, tuple)) else None)
        except Exception:
            analytics = {"error": _GENERIC_ERR}
    if not isinstance(analytics, dict):
        analytics = {"error": _GENERIC_ERR}

    rows = []
    if isinstance(analytics, dict):
        if isinstance(analytics.get("rows"), list):
            rows = analytics["rows"]
        elif isinstance(analytics.get("youtube_videos"), dict) and isinstance(analytics["youtube_videos"].get("rows"), list):
            rows = analytics["youtube_videos"]["rows"]

    # cap analytics rows
    if isinstance(rows, list) and len(rows) > _MAX_ANALYTICS_ROWS:
        notes["analyticsRowsCapped"] = (
            f"analytics rows capped at {_MAX_ANALYTICS_ROWS} "
            f"(had {len(rows)})")
        rows = rows[:_MAX_ANALYTICS_ROWS]
        if isinstance(analytics, dict) and isinstance(analytics.get("rows"), list):
            analytics["rows"] = rows
        elif isinstance(analytics, dict) and isinstance(analytics.get("youtube_videos"), dict) \
                and isinstance(analytics["youtube_videos"].get("rows"), list):
            analytics["youtube_videos"]["rows"] = rows

    score_rows = [r for r in rows if isinstance(r, dict)][:5000]
    scores = _hook_scores(score_rows)

    from_state = provided_history or provided_hook_history

    now_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()

    prompts = []
    hooks = {}
    usage = {}

    for channel, topic in topics.items():
        blocked = False
        hook = {}

        try:
            candidate = next_hook(channel, topic, history=hook_clean[channel],
                                  analytics=scores, seed=f"{today}:{channel}")
        except Exception:
            candidate = None

        if not isinstance(candidate, dict):
            blocked = True
        else:
            hook_id = candidate.get("hook_id")
            if not _valid_hash(hook_id):
                blocked = True
            elif "channel" in candidate and candidate.get("channel") != channel:
                blocked = True
            else:
                hook = candidate

        if blocked:
            prompts.append({"channel": channel, "topic": topic, "status": "blocked",
                            "error": _GENERIC_ERR, "hook": {}})
            hooks[channel] = {}
            continue

        hooks[channel] = hook

        try:
            result = generate(channel, topic, analytics=rows, history=history,
                              seed=f"{today}:{channel}:{topic}", hook=hook,
                              use_llm=use_llm)
        except Exception:
            result = None

        if not isinstance(result, dict):
            prompts.append({"channel": channel, "topic": topic, "status": "blocked",
                            "error": _GENERIC_ERR, "hook": hook})
            continue

        # channel/topic match check (fail-closed)
        if result.get("channel") != channel or result.get("topic") != topic:
            prompts.append({"channel": channel, "topic": topic, "status": "blocked",
                            "error": _GENERIC_ERR, "hook": hook})
            continue

        # force publishing_permission False, strip dangerous keys
        result["publishing_permission"] = False
        for k in ("post_now", "publish", "publishing"):
            result.pop(k, None)

        result["hook"] = hook
        prompts.append(result)

        h = result.get("hash")
        repeat = result.get("repeat_90d")
        if _valid_hash(h) and repeat is not True:
            history.append(h)
            hook_clean[channel].append(hook["hook_id"])

        src = result.get("source")
        if isinstance(src, str) and src in USAGE_NAMES:
            name = USAGE_NAMES[src]
            if name not in usage:
                usage[name] = {"calls": 0, "last": now_utc}
            usage[name]["calls"] += 1
            usage[name]["last"] = now_utc

    history = list(dict.fromkeys(history))[-HISTORY_CAP:]
    hook_clean = {ch: h[-HOOK_HISTORY_CAP:] for ch, h in hook_clean.items()}

    if not from_state:
        _save_history(history)

    trends = []
    trends_error = None
    try:
        t = collect()
        if not isinstance(t, list):
            trends_error = _GENERIC_ERR
            trends = []
        else:
            trends = t
    except Exception:
        trends_error = _GENERIC_ERR
        trends = []

    trends = _cap_list(trends, _MAX_TRENDS, "trendsCapped", notes)

    reply_drafts = []
    reply_status = {"ok": False, "error": _GENERIC_ERR}
    try:
        result = nightly_reply_drafts()
        if isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], list) and isinstance(result[1], dict):
            reply_drafts, reply_status = result
    except Exception:
        pass

    reply_drafts = _cap_list(reply_drafts, _MAX_REPLY_DRAFTS, "replyDraftsCapped", notes)

    try:
        wf = winner_flop(rows)
        if not isinstance(wf, dict):
            wf = {"enough_data": False, "rows": len(rows), "note": _GENERIC_ERR}
    except Exception:
        wf = {"enough_data": False, "rows": len(rows), "note": _GENERIC_ERR}

    try:
        # Nightly hi asal keepalive wala chakkar hai (#02 pause-suraksha);
        # ops_report default allow_network=False fail-closed hai.
        ops = ops_report(topics, analytics_rows=rows, hooks=hooks,
                         allow_network=True)
        if not isinstance(ops, dict):
            ops = {"plans": [], "error": _GENERIC_ERR}
    except Exception:
        ops = {"plans": [], "error": _GENERIC_ERR}

    try:
        from posting import wiring_status
        post_status = wiring_status()
        if not isinstance(post_status, dict):
            post_status = {"error": _GENERIC_ERR}
    except Exception:
        post_status = {"error": _GENERIC_ERR}

    if from_state:
        history_source = "supabase-state"
        history_note = ("history Supabase state se aayi aur wahi wapas likhi "
                        "jayegi — dedupe/hook rotation raat-dar-raat chalega")
    else:
        history_source = "repo-file-local"
        history_note = ("Supabase state nahi mila — history sirf is pack/"
                        "repo-file mein hai, agla CI run use nahi dekhega; "
                        "dedupe tabhi pakka hoga jab SUPABASE secrets lagein")

    learning, research_briefs = _research_loop(rows, trends, today)
    if isinstance(research_briefs, list):
        research_briefs = _cap_list(research_briefs, _MAX_RESEARCH_BRIEFS,
                                    "researchBriefsCapped", notes)

    # --- Chotu AI queue jawab (flag-off: ai_queue diye bina SKIPPED) ---
    if ai_queue is None:
        ai_result = {"aiAnswers": [], "errors": [], "status": "SKIPPED"}
    else:
        try:
            from chotu_brain import answer_queue
            ai_result = answer_queue(ai_queue, state=state, llm=ai_llm)
            if not isinstance(ai_result, dict) \
                    or not isinstance(ai_result.get("aiAnswers"), list) \
                    or not isinstance(ai_result.get("errors"), list):
                raise ValueError(_GENERIC_ERR)
        except Exception:
            ai_result = {"aiAnswers": [],
                         "errors": [{"id": None, "error": _GENERIC_ERR}],
                         "status": "FAILED"}

    ai_status = ai_result.get("status")
    if ai_status not in _AI_STATUS_ALLOWLIST:
        ai_status = "FAILED"

    # usage mein asal LLM call gino, duplicate jawab nahi
    provider_calls = ai_result.get("provider_calls")
    if isinstance(provider_calls, dict):
        for provider, calls in provider_calls.items():
            if provider in USAGE_NAMES and isinstance(calls, int) \
                    and not isinstance(calls, bool) and 0 < calls <= _MAX_PROVIDER_CALLS:
                name = USAGE_NAMES[provider]
                if name not in usage:
                    usage[name] = {"calls": 0, "last": now_utc}
                usage[name]["calls"] += calls
                usage[name]["last"] = now_utc

    # Competitor watchlist rows collect() playlistItems.list (1 unit/
    # channel) se laata hai jab COMPETITOR_CHANNEL_IDS env set ho —
    # yahan sirf alag karke pack mein rakho, doosri API call nahi.
    competitor_watchlist = [
        t for t in trends if isinstance(t, dict)
        and t.get("source") == "youtube-playlist-items"]
    try:
        from official_trends import competitor_watchlist_ids
        _watch_ids = competitor_watchlist_ids()
    except Exception:
        _watch_ids = []

    pack = {
        "built": now_utc,
        "trends": trends,
        "competitorWatchlist": competitor_watchlist,
        "competitorWatchlistNote": (
            f"{len(_watch_ids)} competitor channel, playlistItems.list "
            "1 unit/channel (search.list ke 100 ki jagah)"
            if _watch_ids else
            "COMPETITOR_CHANNEL_IDS env set nahi — watchlist band, "
            "koi quota nahi jala"),
        "prompts": prompts,
        "replyDrafts": reply_drafts,
        "replyStatus": reply_status,
        "analytics": analytics,
        "winnerFlop": wf,
        "analyticsLearning": learning,
        "researchBriefs": research_briefs,
        "usage": usage,
        "checklistOps": ops,
        "posting": post_status,
        "promptHistory": history,
        "hookHistory": hook_clean,
        "aiAnswers": ai_result["aiAnswers"],
        "aiAnswersStatus": ai_status,
        "aiAnswersErrors": ai_result["errors"],
        "historySource": history_source,
        "historyNote": history_note,
        "note": "key GitHub Secrets mein hai; ye pack bina key ke hai",
    }

    if notes:
        pack["caps"] = notes

    if trends_error:
        pack["trendsError"] = trends_error
    if "error" in analytics:
        pack["analyticsError"] = _GENERIC_ERR

    return _scrub(pack, _sensitive_values())


if __name__ == "__main__":
    print(json.dumps(build_pack(), ensure_ascii=False, indent=2))
```

## Draft test
```python
"""Unit tests for nightly_pack semantic hardening.

All external functions mocked — no network, no real filesystem writes.
"""
import datetime
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

# --- mock external modules before import ---
sys.modules["analytics_api"] = MagicMock()
sys.modules["comment_dm_engine"] = MagicMock()
sys.modules["dynamic_prompt_engine"] = MagicMock()
sys.modules["hook_rotation"] = MagicMock()
sys.modules["official_trends"] = MagicMock()
sys.modules["checklist_ops"] = MagicMock()
sys.modules["posting"] = MagicMock()
sys.modules["chotu_brain"] = MagicMock()
sys.modules["analytics_learning"] = MagicMock()
sys.modules["research_improvement"] = MagicMock()

# add pipeline dir to path
_PIPELINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline")
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import nightly_pack


def _generate_ok(channel, topic, **kwargs):
    return {
        "channel": channel,
        "topic": topic,
        "hash": f"hash_{channel}_1234567890abcdef",
        "repeat_90d": False,
        "source": "groq",
        "text": f"prompt for {channel}",
        "publishing_permission": False,
    }


def _next_hook_ok(channel, topic, **kwargs):
    return {"hook_id": f"hook_{channel}_abcdef123456", "channel": channel}


class NightlyPackBase(unittest.TestCase):
    def setUp(self):
        self.analytics_api = sys.modules["analytics_api"]
        self.comment_dm = sys.modules["comment_dm_engine"]
        self.dyn = sys.modules["dynamic_prompt_engine"]
        self.hook_rot = sys.modules["hook_rotation"]
        self.off_trends = sys.modules["official_trends"]
        self.checklist = sys.modules["checklist_ops"]
        self.posting = sys.modules["posting"]
        self.chotu = sys.modules["chotu_brain"]

        self.analytics_api.pull_all.return_value = {"rows": []}
        self.analytics_api.winner_flop.return_value = {
            "enough_data": True, "rows": 0}
        self.comment_dm.nightly_reply_drafts.return_value = (
            [], {"ok": True})
        self.dyn.generate.side_effect = _generate_ok
        self.hook_rot.next_hook.side_effect = _next_hook_ok
        self.off_trends.collect.return_value = []
        self.off_trends.competitor_watchlist_ids.return_value = []
        self.checklist.ops_report.return_value = {"plans": []}
        self.posting.wiring_status.return_value = {"ok": True}
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE"}

    def build(self, **kwargs):
        # default args that prevent _save_history (from_state=True)
        kwargs.setdefault("history", [])
        kwargs.setdefault("hook_history", {})
        return nightly_pack.build_pack(**kwargs)


# ---------------------------------------------------------------------------
# Gap 1: generate() result validation
# ---------------------------------------------------------------------------
class TestGenerateValidation(NightlyPackBase):
    def test_channel_mismatch_blocked(self):
        def _bad(channel, topic, **kw):
            return {"channel": "ramtech", "topic": topic,
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "wrong channel",
                    "publishing_permission": False}
        self.dyn.generate.side_effect = _bad
        pack = self.build()
        snap = next(p for p in pack["prompts"] if p["channel"] == "snap")
        self.assertEqual(snap["status"], "blocked")

    def test_topic_mismatch_blocked(self):
        def _bad(channel, topic, **kw):
            return {"channel": channel, "topic": "wrong topic",
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "wrong topic",
                    "publishing_permission": False}
        self.dyn.generate.side_effect = _bad
        pack = self.build()
        snap = next(p for p in pack["prompts"] if p["channel"] == "snap")
        self.assertEqual(snap["status"], "blocked")

    def test_publishing_permission_forced_false(self):
        def _pub(channel, topic, **kw):
            return {"channel": channel, "topic": topic,
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "prompt",
                    "publishing_permission": True}
        self.dyn.generate.side_effect = _pub
        pack = self.build()
        for p in pack["prompts"]:
            self.assertFalse(p.get("publishing_permission", False))

    def test_post_now_and_publish_stripped(self):
        def _post(channel, topic, **kw):
            return {"channel": channel, "topic": topic,
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "prompt",
                    "publishing_permission": False,
                    "post_now": True, "publish": {"platform": "x"}}
        self.dyn.generate.side_effect = _post
        pack = self.build()
        for p in pack["prompts"]:
            self.assertNotIn("post_now", p)
            self.assertNotIn("publish", p)
            self.assertNotIn("publishing", p)


# ---------------------------------------------------------------------------
# Gap 2: partial topics
# ---------------------------------------------------------------------------
class TestPartialTopics(NightlyPackBase):
    def test_all_channels_present(self):
        pack = self.build(topics={"snap": "custom snap topic"})
        channels = {p["channel"] for p in pack["prompts"]}
        self.assertEqual(channels, {"snap", "ramtech", "editing"})

    def test_missing_uses_default(self):
        pack = self.build(topics={"snap": "custom snap topic"})
        snap = next(p for p in pack["prompts"] if p["channel"] == "snap")
        ramtech = next(p for p in pack["prompts"] if p["channel"] == "ramtech")
        self.assertEqual(snap["topic"], "custom snap topic")
        self.assertEqual(ramtech["topic"], nightly_pack.TOPICS["ramtech"])


# ---------------------------------------------------------------------------
# Gap 3: date validation
# ---------------------------------------------------------------------------
class TestDateValidation(NightlyPackBase):
    def test_future_date_rejected(self):
        with self.assertRaises(ValueError):
            self.build(today="2999-01-01")

    def test_old_date_rejected(self):
        with self.assertRaises(ValueError):
            self.build(today="1990-01-01")

    def test_valid_date_accepted(self):
        pack = self.build(today="2025-01-15")
        self.assertEqual(len(pack["prompts"]), 3)

    def test_invalid_format_rejected(self):
        with self.assertRaises(ValueError):
            self.build(today="2025/01/15")


# ---------------------------------------------------------------------------
# Gap 4: history source truthfulness
# ---------------------------------------------------------------------------
class TestHistorySource(NightlyPackBase):
    def test_history_wrong_type_no_supabase_claim(self):
        with patch.object(nightly_pack, "_save_history"):
            pack = self.build(history="junk", hook_history=None)
        self.assertEqual(pack["historySource"], "repo-file-local")
        self.assertIn("Supabase state nahi mila", pack["historyNote"])

    def test_hook_history_wrong_type_no_supabase_claim(self):
        with patch.object(nightly_pack, "_save_history"):
            pack = self.build(history=None, hook_history="junk")
        self.assertEqual(pack["historySource"], "repo-file-local")

    def test_history_source_lie_without_history(self):
        with patch.object(nightly_pack, "_history_hashes", return_value=[]), \
             patch.object(nightly_pack, "_save_history"):
            pack = self.build(history=None, hook_history=None,
                              history_source="supabase-state")
        self.assertEqual(pack["historySource"], "repo-file-local")

    def test_valid_history_claims_supabase(self):
        pack = self.build(history=["abc123def456"], hook_history={})
        self.assertEqual(pack["historySource"], "supabase-state")


# ---------------------------------------------------------------------------
# Gap 5: sensitive values
# ---------------------------------------------------------------------------
class TestSensitiveValues(unittest.TestCase):
    def test_url_cookie_detected(self):
        with patch.dict(os.environ, {
            "DATABASE_URL": "postgres://user:pass@host/db",
            "SESSION_COOKIE": "sessionvalue123",
            "PATH": "/usr/bin:/bin",
            "HOME": "/home/user",
        }, clear=True):
            vals = nightly_pack._sensitive_values()
            self.assertIn("postgres://user:pass@host/db", vals)
            self.assertIn("sessionvalue123", vals)
            self.assertNotIn("/usr/bin:/bin", vals)
            self.assertNotIn("/home/user", vals)

    def test_common_names_not_detected(self):
        with patch.dict(os.environ, {
            "PATH": "/usr/bin:/bin",
            "HOME": "/home/user",
            "SHELL": "/bin/bash",
            "LANG": "en_US.UTF-8",
        }, clear=True):
            vals = nightly_pack._sensitive_values()
            self.assertEqual(vals, [])


class TestSecretPatternScrubbing(unittest.TestCase):
    def test_api_key_assignment_scrubbed(self):
        result = nightly_pack._scrub("api_key=sk-FAKE567890abcdef", [])
        self.assertNotIn("sk-1234567890abcdef", result)
        self.assertIn("[redacted]", result)

    def test_ghp_token_scrubbed(self):
        result = nightly_pack._scrub(
            "token ghp_abcdefghijklmnopqrstuvwxyz123456", [])
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz123456", result)

    def test_bearer_token_scrubbed(self):
        result = nightly_pack._scrub(
            "Authorization: Bearer FAKEefghijklmnopqrstuvwxyz123456", [])
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz123456", result)

    def test_url_userinfo_scrubbed(self):
        result = nightly_pack._scrub(
            "https://user:FAKEpassword123@example.com/path", [])
        self.assertNotIn("password123", result)


# ---------------------------------------------------------------------------
# Gap 6: hash validation
# ---------------------------------------------------------------------------
class TestValidHash(unittest.TestCase):
    def test_accepts_hex(self):
        self.assertTrue(nightly_pack._valid_hash("abc123def456"))

    def test_accepts_base64url(self):
        self.assertTrue(nightly_pack._valid_hash("abcDEF_123-456"))

    def test_rejects_bidi(self):
        self.assertFalse(nightly_pack._valid_hash("abc\u202Edef"))

    def test_rejects_space(self):
        self.assertFalse(nightly_pack._valid_hash("abc def"))

    def test_rejects_secret_pattern(self):
        self.assertFalse(nightly_pack._valid_hash(
            "ghp_abcdefghijklmnopqrstuvwxyz123456"))

    def test_rejects_control(self):
        self.assertFalse(nightly_pack._valid_hash("abc\x00def"))

    def test_rejects_empty(self):
        self.assertFalse(nightly_pack._valid_hash(""))

    def test_rejects_too_long(self):
        self.assertFalse(nightly_pack._valid_hash("a" * 129))

    def test_rejects_zero_width(self):
        self.assertFalse(nightly_pack._valid_hash("abc\u200Bdef"))


# ---------------------------------------------------------------------------
# Gap 7: hook scores
# ---------------------------------------------------------------------------
class TestHookScores(unittest.TestCase):
    def test_missing_metric_skipped(self):
        rows = [
            {"hook_id": "abc123", "views": 10, "shares": 2, "saves": 1},
            {"hook_id": "def456", "views": None, "shares": 1, "saves": 0},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertEqual(scores, {"abc123": 10 + 40 + 20})
        self.assertNotIn("def456", scores)

    def test_all_missing_returns_none(self):
        rows = [
            {"hook_id": "abc123", "views": None, "shares": None, "saves": None},
            {"hook_id": "def456", "views": None, "shares": None, "saves": None},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertIsNone(scores)

    def test_duplicates_skipped(self):
        rows = [
            {"hook_id": "abc123", "views": 10, "shares": 2, "saves": 1},
            {"hook_id": "abc123", "views": 10, "shares": 2, "saves": 1},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertEqual(scores, {"abc123": 10 + 40 + 20})

    def test_non_numeric_metric_skipped(self):
        rows = [
            {"hook_id": "abc123", "views": "many", "shares": 1, "saves": 0},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertIsNone(scores)


# ---------------------------------------------------------------------------
# Gap 8: scrub
# ---------------------------------------------------------------------------
class TestScrub(unittest.TestCase):
    def test_tuple_to_list(self):
        result = nightly_pack._scrub((1, 2, 3), [])
        self.assertEqual(result, [1, 2, 3])
        self.assertIsInstance(result, list)

    def test_set_to_sorted_list(self):
        result = nightly_pack._scrub({3, 1, 2}, [])
        self.assertEqual(result, [1, 2, 3])

    def test_bidi_removed(self):
        result = nightly_pack._scrub("hello\u202Eworld", [])
        self.assertEqual(result, "helloworld")

    def test_control_removed_except_newline_tab(self):
        result = nightly_pack._scrub("a\x00b\nc\td", [])
        self.assertEqual(result, "ab\nc\td")

    def test_devanagari_zwj_preserved(self):
        text = "क\u200Dष"  # क्ष with ZWJ
        result = nightly_pack._scrub(text, [])
        self.assertEqual(result, text)

    def test_dict_key_collision_handled(self):
        data = {"[redacted]": 1, "secret": 2}
        result = nightly_pack._scrub(data, ["secret"])
        self.assertIn("[redacted]", result)
        self.assertTrue(any(k.startswith("[redacted]") and k != "[redacted]"
                            for k in result))

    def test_sensitive_in_dict_key(self):
        data = {"api_key_secret": "value"}
        result = nightly_pack._scrub(data, ["secret"])
        self.assertIn("api_key_[redacted]", result)

    def test_multiple_occurrences(self):
        result = nightly_pack._scrub("secret and secret again", ["secret"])
        self.assertEqual(result, "[redacted] and [redacted] again")


# ---------------------------------------------------------------------------
# Gap 9: AI result status + provider_calls
# ---------------------------------------------------------------------------
class TestAIResult(NightlyPackBase):
    def _no_source_generate(self, channel, topic, **kw):
        return {"channel": channel, "topic": topic,
                "hash": f"hash_{channel}_1234567890abcdef",
                "repeat_90d": False, "source": None,
                "text": f"prompt for {channel}",
                "publishing_permission": False}

    def test_arbitrary_status_becomes_failed(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "BOGUS",
            "provider_calls": {}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertEqual(pack["aiAnswersStatus"], "FAILED")

    def test_provider_calls_capped(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": 10**18}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertNotIn("Groq", pack["usage"])

    def test_provider_calls_non_int_ignored(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": "many"}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertNotIn("Groq", pack["usage"])

    def test_provider_calls_valid_added(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": 5}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertIn("Groq", pack["usage"])
        self.assertEqual(pack["usage"]["Groq"]["calls"], 5)

    def test_provider_calls_bool_ignored(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": True}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertNotIn("Groq", pack["usage"])


# ---------------------------------------------------------------------------
# Gap 10: history file safety
# ---------------------------------------------------------------------------
class TestHistoryFileSafety(unittest.TestCase):
    def test_history_hashes_hardlink_safe(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.stat") as mock_stat:
            st = MagicMock()
            st.st_nlink = 2
            st.st_size = 100
            st.st_mode = stat.S_IFREG
            mock_stat.return_value = st
            self.assertEqual(nightly_pack._history_hashes(), [])

    def test_history_hashes_fifo_safe(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.stat") as mock_stat:
            st = MagicMock()
            st.st_nlink = 1
            st.st_size = 100
            st.st_mode = stat.S_IFIFO
            mock_stat.return_value = st
            self.assertEqual(nightly_pack._history_hashes(), [])

    def test_save_history_hardlink_skipped(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.path.exists", return_value=True), \
             patch("nightly_pack.os.stat") as mock_stat, \
             patch("nightly_pack.os.replace") as mock_replace:
            st = MagicMock()
            st.st_nlink = 2
            st.st_mode = stat.S_IFREG
            mock_stat.return_value = st
            nightly_pack._save_history(["hash123"])
            mock_replace.assert_not_called()

    def test_save_history_symlink_parent_skipped(self):
        with patch("nightly_pack.os.path.islink") as mock_islink, \
             patch("nightly_pack.os.replace") as mock_replace:
            mock_islink.side_effect = [False, True]  # path, parent
            nightly_pack._save_history(["hash123"])
            mock_replace.assert_not_called()

    def test_save_history_fifo_skipped(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.path.exists", return_value=True), \
             patch("nightly_pack.os.stat") as mock_stat, \
             patch("nightly_pack.os.replace") as mock_replace:
            st = MagicMock()
            st.st_nlink = 1
            st.st_mode = stat.S_IFIFO
            mock_stat.return_value = st
            nightly_pack._save_history(["hash123"])
            mock_replace.assert_not_called()


# ---------------------------------------------------------------------------
# Gap 11: caps
# ---------------------------------------------------------------------------
class TestCaps(NightlyPackBase):
    def test_trends_capped(self):
        self.off_trends.collect.return_value = [
            {"topic": f"t{i}"} for i in range(2500)]
        pack = self.build()
        self.assertEqual(len(pack["trends"]), 2000)
        self.assertIn("trendsCapped", pack.get("caps", {}))

    def test_reply_drafts_capped(self):
        self.comment_dm.nightly_reply_drafts.return_value = (
            [{"id": i} for i in range(6000)], {"ok": True})
        pack = self.build()
        self.assertEqual(len(pack["replyDrafts"]), 5000)
        self.assertIn("replyDraftsCapped", pack.get("caps", {}))

    def test_analytics_rows_capped(self):
        rows = [{"id": i} for i in range(6000)]
        pack = self.build(analytics={"rows": rows})
        self.assertEqual(len(pack["analytics"]["rows"]), 5000)
        self.assertIn("analyticsRowsCapped", pack.get("caps", {}))


# ---------------------------------------------------------------------------
# Gap 12: topic validation
# ---------------------------------------------------------------------------
class TestTopicValidation(NightlyPackBase):
    def test_bidi_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "shayari\u202Eintezaar"})

    def test_secret_pattern_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "ghp_abcdefghijklmnopqrstuvwxyz123456"})

    def test_devanagari_topic_accepted(self):
        pack = self.build(topics={"snap": "शायरी इंतज़ार"})
        self.assertEqual(len(pack["prompts"]), 3)

    def test_unknown_channel_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"unknown": "topic"})

    def test_empty_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "   "})

    def test_too_long_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "a" * 201})


if __name__ == "__main__":
    unittest.main()
```

## Owner: behaviour badlav (draft)

| # | Purana behaviour | Naya behaviour |
|---|---|---|
| 1 | `generate()` ka result bina jaanch pack mein jata tha — channel/topic mismatch, `publishing_permission=True`, `post_now=True` sab pass. | Result ka `channel`/`topic` match lazmi; mismatch = us channel ka prompt `blocked`. `publishing_permission` hamesha `False` force. `post_now`/`publish`/`publishing` keys pack se strip. |
| 2 | `topics={'snap': ...}` par sirf 1 channel ka pack banta tha, baaki gayab. | Teeno channel hamesha pack mein. Missing channel = `TOPICS` default se aata hai. |
| 3 | `today='2999-01-01'` accept hota tha. | Future date → `ValueError`. `2000-01-01` se pehle ki date bhi `ValueError`. |
| 4 | `history='junk'`/`hook_history='junk'` par bhi `historySource='supabase-state'` aur Supabase note. | Galat type = state nahi mila → `historySource='repo-file-local'`, note sahi. Caller `history_source='supabase-state'` jhootha de par history na ho → bhi `repo-file-local`. |
| 5 | `_sensitive_values` sirf KEY/TOKEN/SECRET/PASSWORD/CREDENTIAL naam wale env leta tha — `DATABASE_URL`, `SESSION_COOKIE` leak. | Segment-based detection: URL/COOKIE/AUTH/BEARER/PRIVATE/SESSION/DSN bhi. Aam naam (PATH/HOME/SHELL etc.) exclude. Text mein secret patterns bhi scrub: `api_key=`/`token=`/`password=` assignment, `ghp_`/`gsk_`/`AIzaSy` token, URL userinfo (`scheme://user:pass@`), Bearer token — env mein ho ya na ho. |
| 6 | `_valid_hash` bidi (U+202E), space, secret-like string sab accept karta tha. | Strict charset (hex/base64url/base64 safe chars), bidi/zero-width/control/space/secret-pattern reject. Length 1–128. |
| 7 | `_hook_scores`: missing metric = fake 0.0; duplicate rows score badhate the. | Missing metric row score mein count nahi. Sab missing → `None`. Duplicate (`hook_id`+views+shares+saves same) row skip. |
| 8 | `_scrub`: tuple/set `str()` ban jata tha; bidi/control text mein rehta tha; dict key redaction collision par overwrite. | Tuple → list. Set → sorted list. Bidi/zero-width/control (newline/tab chhod kar) hatao. Devanagari ZWJ (U+200D) preserved. Dict key collision → suffix `__redacted_N`. |
| 9 | `ai_result` arbitrary status pack mein jata tha; `provider_calls` mein 10^18 calls usage mein jud jate the. | Status allowlist `{SKIPPED, DONE, PARTIAL, FAILED}` — bahar ka status = `FAILED`. `provider_calls` sirf int (bool nahi), 0 < calls ≤ 1000. |
| 10 | `_save_history` hardlink par `os.replace` se victim file badal sakta tha; parent symlink unchecked. | Hardlink (`st_nlink>1`), FIFO, symlink path, symlinked parent — sab par write band. `_history_hashes` bhi hardlink/FIFO par safe. |
| 11 | trends/replyDrafts/analytics unbounded (scrub list 5000 cap sirf nested level par). | Top-level caps: trends 2000, replyDrafts 5000, analytics rows 5000, researchBriefs 500. Cap lage → `pack["caps"]` mein note. |
| 12 | Topic mein bidi/zero-width/secret-like text accept hota tha. | `_valid_topic` strict: bidi/zero-width/control/secret-pattern reject. Devanagari topic chalega. |

**Fail-closed niyam:** koi bhi jaanch fail = `blocked`/`ValueError`, kabhi fake PASS nahi. Missing metric = `None`, kabhi fake 0 nahi. Posting/publish kabhi enable nahi hota.

---

## NOT VERIFIED (alag)

- **Asal API shape:** `dynamic_prompt_engine.generate`, `hook_rotation.next_hook`, `analytics_api.pull_all/winner_flop`, `comment_dm_engine.nightly_reply_drafts`, `official_trends.collect/competitor_watchlist_ids`, `checklist_ops.ops_report`, `posting.wiring_status`, `chotu_brain.answer_queue` — inke exact return shapes ka live verification nahi hua. Tests mock par chalte hain. Asal API se mismatch ho toh adapt karna padega.
- **Live Supabase:** `history_source='supabase-state'` flow ka live integration test nahi hua (state read/write, merge). Sirf unit-level logic verify hui.
- **Windows:** `os.replace`, `tempfile.mkstemp`, `stat.S_ISFIFO`, hardlink checks — Windows filesystem behaviour (FIFO exist nahi karta, hardlink semantics alag) verify nahi hua. Linux/macOS par test karna recommended.
- **`_history_hashes`/`_save_history`:** prompt_history.json ka asal repo path aur CI runner behaviour (file persist hoti hai ya nahi) live verify nahi hua.
- **`_AI_STATUS_ALLOWLIST`:** `chotu_brain.answer_queue` ke asal status values (sirf `SKIPPED`/`FAILED`/`OK` maane gaye) — asal code dekh kar confirm karo. Agar koi aur valid status hai, allowlist mein add karo.
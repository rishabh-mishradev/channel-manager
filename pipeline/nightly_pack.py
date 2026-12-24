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
import inspect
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
from official_trends import collect, rank_trending
from checklist_ops import ops_report

USAGE_NAMES = {"groq": "Groq", "gemini": "Gemini", "nvidia-nemotron": "NVIDIA"}
HISTORY_CAP = 500
HOOK_HISTORY_CAP = 60
TOPICS = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo", "editing": "wedding before after"}


def _rotating_default_topics(today_date, state=None):
    """Default topic roz ghumein, fixed na rahein (16 Dec 13:11).

    Pehle snap ka topic har raat "shayari intezaar" pakka tha —
    wahi vishay, wahi shayari baar-baar. Ab din ke cadence kind
    (shayari/comedy) ke pool se topic chuna jata hai aur state ke
    istemal ho chuke topic (posts/jobs + usedSeedTopics ledger)
    seen maane jate hain. Explicit topics diye hon toh ye nahi
    chalta (owner/test override barkarar)."""
    try:
        import weekly_queue as _wq
        used = _wq.used_topic_keys(state) \
            if isinstance(state, dict) else set()
        iso = today_date.isocalendar()
        week_key = f"{iso[0]}-W{iso[1]:02d}"
        weekday = today_date.weekday()
        # Cadence 13:15: Som/Budh/Shukra shayari, Mangal/Guru/
        # Ravivaar comedy, Shanivaar song long din (short nahi).
        snap_kind = ("shayari" if weekday in (0, 2, 4)
                     else "song_master" if weekday == 5 else "comedy")
        topics = {
            "snap": _wq.pick_seed_topic(
                "snap", snap_kind, week_key, weekday, used),
            "ramtech": _wq.pick_seed_topic(
                "ramtech", "reels", week_key, weekday, used),
            "editing": _wq.pick_seed_topic(
                "editing", "reels", week_key, weekday, used),
        }
        for topic in topics.values():
            if not _valid_topic(topic):
                return TOPICS.copy()
        return topics
    except Exception:
        return TOPICS.copy()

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
    re.compile(r'\bgh[pousr]_[A-Za-z0-9]{4,}\b'),
    re.compile(r'\bgsk_[A-Za-z0-9]{4,}\b'),
    re.compile(r'\bAIza[0-9A-Za-z_-]{4,}\b'),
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
        elif o < 32 or o == 127 or 0xD800 <= o <= 0xDFFF:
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
                if not isinstance(safe_key, (str, int, float, bool)) \
                        and safe_key is not None:
                    safe_key = str(safe_key)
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


def _state_competitor_ids(state):
    """State ke auto-discovered competitor ids (channel-wise) ->
    (ids cap 30, id->channel map). Pehli raat state khaali ho toh
    ([], {}) — nakli id kabhi nahi banti, collect env-watchlist par
    hi chalega."""
    ids, id_channel = [], {}
    comp = state.get("competitors") if isinstance(state, dict) else None
    if not isinstance(comp, dict):
        return ids, id_channel
    for ch in ("snap", "ramtech", "editing"):
        rows = comp.get(ch)
        if not isinstance(rows, list):
            continue
        for row in rows:
            cid = row.get("channel_id") if isinstance(row, dict) else None
            if not isinstance(cid, str) or not cid.strip():
                continue
            cid = cid.strip()
            if cid in id_channel:
                continue
            id_channel[cid] = ch
            ids.append(cid)
            if len(ids) >= 30:
                return ids, id_channel
    return ids, id_channel


def _research_loop(rows, trends, today, competitors=None):
    """Phase 8: dashboard + research briefs default CHALU,
    RESEARCH_LOOP_ENABLED=0 par band (opt-out). Dono module pure
    local hain — network/LLM quota zero, workflow mein pehle se
    =1 tha; exception par error dict, generation kabhi nahi
    rukti. Derived topic isse alag seedha topic->script jata hai.
    publishing_permission hamesha False."""
    if os.environ.get("RESEARCH_LOOP_ENABLED") == "0":
        return {"enabled": False,
                "note": "RESEARCH_LOOP_ENABLED=0 par band hai",
                "publishing_permission": False}, {}
    try:
        import analytics_learning
        import research_improvement
        dash = analytics_learning.dashboard_report(rows, collect_output=trends)
        comp = {}
        for ch in ("snap", "ramtech", "editing"):
            channel_rows = (competitors.get(ch)
                            if isinstance(competitors, dict) else None)
            comp[ch] = ([row for row in channel_rows
                         if isinstance(row, dict)]
                        if isinstance(channel_rows, list) else [])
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
    LLM quota nahi jalta. Production queue Supabase state ke aiQueue
    field se nightly_run pass karta hai; khaali ya unavailable cloud
    queue par jawab ka jhootha daava nahi hota. ai_llm test ke liye
    mock hai, asal signature _llm(prompt) -> (provider, text)."""
    notes = {}

    # --- validate topics ---
    _topics_default = topics is None or topics == {}
    if _topics_default:
        topics = TOPICS.copy()
    elif not isinstance(topics, dict):
        raise ValueError(_GENERIC_ERR)
    else:
        topics = dict(topics)
        for ch in topics:
            if ch not in _KNOWN_CHANNELS:
                raise ValueError(_GENERIC_ERR)
            if not _valid_topic(topics[ch]):
                raise ValueError(_GENERIC_ERR)
            topics[ch] = topics[ch].strip()
        # fill missing channels from TOPICS
        for ch in _KNOWN_CHANNELS:
            if ch not in topics:
                topics[ch] = TOPICS[ch]

    # --- validate today ---
    if today is None:
        # A57: IST tareekh — runner UTC par 00:30 IST pichhla din
        # maanta tha, weekly IST se takraav hota tha.
        today = datetime.datetime.now(
            datetime.timezone(datetime.timedelta(
                hours=5, minutes=30))).date().isoformat()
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
    if today_date > datetime.datetime.now(
            datetime.timezone(datetime.timedelta(
                hours=5, minutes=30))).date():
        raise ValueError(_GENERIC_ERR)
    if today_date < datetime.date(2000, 1, 1):
        raise ValueError(_GENERIC_ERR)

    if _topics_default:
        # Fixed default ki jagah din-wise ghumta, seen-se-bacha topic.
        topics = _rotating_default_topics(today_date, state)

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
        analytics = dict(analytics)
        if isinstance(analytics.get("rows"), list):
            analytics["rows"] = rows
        elif isinstance(analytics.get("youtube_videos"), dict) \
                and isinstance(analytics["youtube_videos"].get("rows"), list):
            analytics["youtube_videos"] = dict(analytics["youtube_videos"])
            analytics["youtube_videos"]["rows"] = rows

    score_rows = [r for r in rows if isinstance(r, dict)][:5000]
    scores = _hook_scores(score_rows)

    from_state = provided_history or provided_hook_history

    now_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # Generation-first (16 Dec): trending PEHLE, prompt baad mein.
    # Wiring fix (17 Dec): topic verbatim trending/competitor title
    # NAHI banta — rank_trending velocity kram mein candidate deta
    # hai aur derived_topic (apna angle) hi topic bankar script tak
    # jata hai. State ke auto-discovered competitor ids collect()
    # ko jate hain (playlistItems 1 unit/channel, cap 30) taaki
    # competitor ki taaza video bhi usi channel ke pool mein aaye.
    # Explicit topics diye hon toh wahi rahenge (test/owner override),
    # par trendCandidates pack mein phir bhi dikhenge.
    _comp_ids, _comp_channel = _state_competitor_ids(state)
    trends = []
    trends_error = None
    try:
        # Purane test stub collect() bina argument ke hote hain —
        # signature jaanch kar ek hi call, double quota kabhi nahi.
        try:
            _params = inspect.signature(collect).parameters
            _takes_ids = "competitor_ids" in _params or any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in _params.values())
        except (TypeError, ValueError):
            _takes_ids = False
            _params = {}
        _takes_cache = "cache" in _params or any(
            p.kind == inspect.Parameter.VAR_KEYWORD
            for p in _params.values())
        _cache = state.setdefault("trends_cache", {}) \
            if isinstance(state, dict) else None
        if _takes_ids and _takes_cache:
            t = collect(competitor_ids=_comp_ids, cache=_cache)
        elif _takes_ids:
            t = collect(competitor_ids=_comp_ids)
        elif _takes_cache:
            t = collect(cache=_cache)
        else:
            t = collect()
        if not isinstance(t, list):
            trends_error = _GENERIC_ERR
            trends = []
        else:
            trends = t
    except Exception:
        trends_error = _GENERIC_ERR
        trends = []
    # Seen topic trending se bhi dobara nahi aayega: used keys
    # rank_trending ko jate hain, chuna hua derived topic bhi
    # used mein judta hai taaki do channel ek hi topic na lein.
    try:
        import weekly_queue as _wq_seen
        _used_keys = _wq_seen.used_topic_keys(state) \
            if isinstance(state, dict) else set()
    except Exception:
        _used_keys = set()
    trend_candidates = {}
    for ch in topics:
        pool = []
        for r in trends:
            if not isinstance(r, dict) or r.get("error"):
                continue
            if r.get("niche_channel") == ch:
                pool.append(r)
            elif r.get("source") == "youtube-playlist-items" \
                    and _comp_channel.get(r.get("channel_id")) == ch:
                row = dict(r)
                row["niche_channel"] = ch
                pool.append(row)
        try:
            ranked = rank_trending(pool, channel=ch,
                                   used_keys=_used_keys,
                                   today=today_date, limit=5)
        except Exception:
            ranked = []
        if not isinstance(ranked, list):
            ranked = []
        trend_candidates[ch] = [c for c in ranked
                                if isinstance(c, dict)][:5]
        if not _topics_default:
            continue
        for cand in trend_candidates[ch]:
            derived = cand.get("derived_topic")
            if isinstance(derived, str) and _valid_topic(derived.strip()):
                topics[ch] = derived.strip()[:200]
                _used_keys.add(" ".join(topics[ch].lower().split()))
                notes[f"trendTopic_{ch}"] = (
                    "derived topic (rank_trending velocity kram, "
                    "title copy nahi)")
                break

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

    # trends upar prompt se pehle collect ho chuke hain (ek hi API
    # chakkar, dobara quota nahi jalega).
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

    _competitors = (state.get("competitors")
                    if isinstance(state, dict) else None)
    learning, research_briefs = _research_loop(
        rows, trends, today, competitors=_competitors)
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
    _watch_total = len(set(_watch_ids) | set(_comp_ids))

    pack = {
        "built": now_utc,
        "trends": trends,
        "competitorWatchlist": competitor_watchlist,
        "competitorWatchlistNote": (
            f"{_watch_total} competitor channel (env "
            f"{len(_watch_ids)} + state auto-discovered "
            f"{len(_comp_ids)}), playlistItems.list 1 unit/channel "
            "(search.list ke 100 ki jagah)"
            if _watch_total else
            "competitor id nahi mila (env/state dono khaali) — "
            "watchlist band, koi quota nahi jala"),
        "trendCandidates": trend_candidates,
        # Wiring visibility (17 Dec): ye summary state mein persist
        # hote the par app/log tak dikhte nahi the — pack se app
        # learning card tak jayenge (scrub neeche hota hai).
        "competitorsSummary": (
            state.get("competitors_summary")
            if isinstance(state, dict)
            and isinstance(state.get("competitors_summary"), dict)
            else {}),
        "weeklyQueueSummary": (
            state.get("weeklyQueueSummary")
            if isinstance(state, dict)
            and isinstance(state.get("weeklyQueueSummary"), dict)
            else {}),
        "prompts": prompts,
        "usedTopics": [dict(channel=ch, topic=topics[ch])
                       for ch in sorted(topics)],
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

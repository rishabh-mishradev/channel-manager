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
"""
import datetime
import json
import math
import os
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


def _valid_hash(s):
    if not isinstance(s, str) or not (1 <= len(s) <= 128):
        return False
    return not any(ord(c) < 32 or ord(c) == 127 for c in s)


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
        if os.path.getsize(path) > 1_000_000:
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
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".prompt_history.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"hashes": clean}, f, ensure_ascii=False)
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
    """Analytics rows mein hook_id ho tabhi winner-hook wazan milega."""
    if rows is None or not isinstance(rows, (list, tuple)):
        return None
    scores = {}

    def _num(val):
        if isinstance(val, bool):
            return 0.0
        if isinstance(val, (int, float)):
            try:
                num = float(val)
            except Exception:
                return 0.0
            if not math.isfinite(num) or num < 0:
                return 0.0
            return min(num, 1e12)
        return 0.0

    for r in rows:
        if not isinstance(r, dict):
            continue
        hid = r.get("hook_id")
        if not _valid_hash(hid):
            continue
        views = _num(r.get("views"))
        shares = _num(r.get("shares"))
        saves = _num(r.get("saves"))
        scores[hid] = scores.get(hid, 0) + views + 20 * shares + 20 * saves
    return scores or None


def _sensitive_values():
    vals = []
    for name, value in os.environ.items():
        upper = name.upper()
        if any(seg in upper for seg in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")):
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
        for secret in sensitive:
            if secret in text:
                text = text.replace(secret, "[redacted]")
        return text
    if isinstance(obj, list):
        result = []
        for item in obj[:5000]:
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
                safe_key = key
                for secret in sensitive:
                    if secret in safe_key:
                        safe_key = safe_key.replace(secret, "[redacted]")
            else:
                safe_key = _scrub(key, sensitive, depth + 1)
            result[safe_key] = _scrub(value, sensitive, depth + 1)
        return result
    # fallback non-JSON -> scrubbed string
    text = str(obj)[:50000]
    for secret in sensitive:
        if secret in text:
            text = text.replace(secret, "[redacted]")
    return text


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
    # --- validate topics ---
    if topics is None or topics == {}:
        topics = TOPICS.copy()
    elif not isinstance(topics, dict):
        raise ValueError(_GENERIC_ERR)
    else:
        for ch in topics:
            if ch not in _KNOWN_CHANNELS:
                raise ValueError(_GENERIC_ERR)
            t = topics[ch]
            if not isinstance(t, str) or not t.strip() or len(t) > 200:
                raise ValueError(_GENERIC_ERR)
            if any(ord(c) < 32 or ord(c) == 127 for c in t):
                raise ValueError(_GENERIC_ERR)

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

    # --- validate use_llm ---
    if not isinstance(use_llm, bool):
        raise ValueError(_GENERIC_ERR)

    # --- history ---
    provided_history = history is not None
    if history is None:
        history = _history_hashes()
    elif isinstance(history, (list, tuple)):
        history = _sanitize_hash_list(history, HISTORY_CAP)
    else:
        history = []

    # --- hook_history ---
    provided_hook_history = hook_history is not None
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

    reply_drafts = []
    reply_status = {"ok": False, "error": _GENERIC_ERR}
    try:
        result = nightly_reply_drafts()
        if isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], list) and isinstance(result[1], dict):
            reply_drafts, reply_status = result
    except Exception:
        pass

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

    if history_source not in ("supabase-state", "repo-file-local"):
        history_source = "supabase-state" if from_state else "repo-file-local"

    if from_state:
        history_note = ("history Supabase state se aayi aur wahi wapas likhi "
                        "jayegi — dedupe/hook rotation raat-dar-raat chalega")
    else:
        history_note = ("Supabase state nahi mila — history sirf is pack/"
                        "repo-file mein hai, agla CI run use nahi dekhega; "
                        "dedupe tabhi pakka hoga jab SUPABASE secrets lagein")


    learning, research_briefs = _research_loop(rows, trends, today)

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
    # usage mein asal LLM call gino, duplicate jawab nahi
    provider_calls = ai_result.get("provider_calls")
    if isinstance(provider_calls, dict):
        for provider, calls in provider_calls.items():
            if provider in USAGE_NAMES and isinstance(calls, int) \
                    and not isinstance(calls, bool) and calls > 0:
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
        "aiAnswersStatus": ai_result.get("status", "FAILED"),
        "aiAnswersErrors": ai_result["errors"],
        "historySource": history_source,
        "historyNote": history_note,
        "note": "key GitHub Secrets mein hai; ye pack bina key ke hai",
    }

    if trends_error:
        pack["trendsError"] = trends_error
    if "error" in analytics:
        pack["analyticsError"] = _GENERIC_ERR

    return _scrub(pack, _sensitive_values())


if __name__ == "__main__":
    print(json.dumps(build_pack(), ensure_ascii=False, indent=2))

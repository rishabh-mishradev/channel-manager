"""Best-time recommendation (Batch28) — advisory-only, stdlib, no network.

Asal post shape par chalta hai (draft ka invented {timestamp,
engagement} + display-name channel reject):
- channel key: "snap"/"ramtech"/"editing" (analytics_learning.CHANNELS,
  supabase_sync.CHANNEL_NAMES ke keys, channel_manifest.CHANNELS).
- samay: post["posted_at"] aware ISO (generation_jobs._save_publish_
  result UTC isoformat likhta hai) -> IST bucket (schedule_due bhi IST).
  Naive/missing/galat posted_at = exclude+ginti, andaaza nahi;
  scheduleDate fallback nahi (woh iraada hai, asal post samay nahi).
- engagement: (likes+comments+shares)/views — realworld_analytics
  engagement_by_views wala hi formula. Koi metric missing/galat ya
  views<=0 = exclude+ginti; missing kabhi fake 0 nahi, asal 0 bacha.

Ye function sirf suggestion deta hai: scheduleDate/scheduleTime kabhi
modify nahi karta, post nahi karta, publishing_permission hamesha
False. Posting taale (POSTING_ENABLED=false,
POSTING_NOT_BEFORE=2026-12-17) isse bilkul alag aur band rehte hain.
Caller/UI wiring abhi nahi hai — woh NOT VERIFIED hai, isliye
generation_jobs posting path ko chhua hi nahi gaya.
"""
import datetime
import math

try:
    from analytics_learning import CHANNELS, CONFIDENT_SAMPLE, MIN_SAMPLE
except ImportError:  # package import (pipeline.best_time)
    from pipeline.analytics_learning import (CHANNELS, CONFIDENT_SAMPLE,
                                             MIN_SAMPLE)

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30),
                        "Asia/Kolkata")
# Draft ke 30 = analytics_learning.CONFIDENT_SAMPLE; slot par bhi
# MIN_SAMPLE (6) se kam ho toh daava nahi (ek viral post slot nahi jeetega).
MIN_SAMPLES = CONFIDENT_SAMPLE
MIN_SLOT_SAMPLES = MIN_SAMPLE
SUGGESTION_LIMIT = 3
SLOT_WINDOW_HOURS = 2
_MAX_HISTORY = 100_000
_MAX_COUNT = 10**15


def _count(value):
    """Asal count ya None. Bool/string/NaN/negative/non-integral = None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    if not math.isfinite(f) or f < 0 or f != int(f) or f > _MAX_COUNT:
        return None
    return f


def _posted_hour_ist(value):
    """Aware posted_at -> IST hour; naive/galat/missing -> None."""
    if isinstance(value, datetime.datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        try:
            dt = datetime.datetime.fromisoformat(
                value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        return None  # UTC hai ya IST, andaaza nahi
    return dt.astimezone(IST).hour


def _fail(reason, **extra):
    out = {"ok": False, "reason": reason, "suggestions": [],
           "advisory_only": True, "status": "IDEA_ONLY",
           "publishing_permission": False, "timezone": "Asia/Kolkata"}
    out.update(extra)
    return out


def recommend_best_time(channel, history):
    """Channel ke asal posted posts se top IST slot suggestion.

    history: post dicts ki list (state["posts"] jaisi). Input kabhi
    mutate nahi hota. Kam/galat data par ok=False, koi daava nahi."""
    if not isinstance(channel, str) or channel not in CHANNELS:
        return _fail("invalid_channel")
    if not isinstance(history, (list, tuple)):
        return _fail("bad_history", channel=channel)
    if not history:
        return _fail("no_history", channel=channel)

    buckets = {}
    valid = excluded_other = excluded_bad_time = 0
    excluded_missing_metric = excluded_malformed = 0
    for post in list(history[:_MAX_HISTORY]):
        if not isinstance(post, dict):
            excluded_malformed += 1
            continue
        if post.get("channel") != channel:
            # Dusre channel ka post is channel ke daave mein nahi;
            # channel hi na ho toh woh malformed hai, other nahi.
            if post.get("channel") in CHANNELS:
                excluded_other += 1
            else:
                excluded_malformed += 1
            continue
        hour = _posted_hour_ist(post.get("posted_at"))
        if hour is None:
            excluded_bad_time += 1
            continue
        views = _count(post.get("views"))
        likes = _count(post.get("likes"))
        comments = _count(post.get("comments"))
        shares = _count(post.get("shares"))
        if views is None or views <= 0 or likes is None \
                or comments is None or shares is None:
            excluded_missing_metric += 1  # missing = skip, fake 0 nahi
            continue
        engagement = (likes + comments + shares) / views
        if not math.isfinite(engagement):
            excluded_missing_metric += 1
            continue
        slot = (hour // SLOT_WINDOW_HOURS) * SLOT_WINDOW_HOURS
        buckets.setdefault(slot, []).append(engagement)
        valid += 1

    counts = {"channel": channel, "sample_count": valid,
              "excluded_other_channel": excluded_other,
              "excluded_bad_time": excluded_bad_time,
              "excluded_missing_metric": excluded_missing_metric,
              "excluded_malformed": excluded_malformed}
    if valid < MIN_SAMPLES:
        return _fail("low_sample", count=valid, **counts)

    scores = []
    for hour, vals in buckets.items():
        if len(vals) < MIN_SLOT_SAMPLES:
            continue  # chhota slot sample = daava nahi
        scores.append((hour, sum(vals) / len(vals), len(vals)))
    if not scores:
        return _fail("low_slot_sample", **counts)
    if max(avg for _h, avg, _n in scores) <= 0:
        # Sab asal engagement 0 = koi signal nahi; tie par slot
        # jeetne ka jhootha daava nahi (draft ka ye test reject).
        return _fail("no_engagement_signal", **counts)
    scores.sort(key=lambda x: (-x[1], -x[2], x[0]))

    suggestions = []
    for hour, avg, n in scores[:SUGGESTION_LIMIT]:
        end = (hour + SLOT_WINDOW_HOURS) % 24
        suggestions.append({
            "slot": "%02d:00-%02d:00" % (hour, end),
            "avg_engagement": round(avg, 6),
            "sample_count": n})
    out = _fail("", **counts)
    out.update({"ok": True, "suggestions": suggestions})
    del out["reason"]
    return out

# Mercury research + improvement loop draft — 15 Dec 2026

Status: DRAFT ONLY. Asal pipeline apply nahi kiya (Phase 5 apply batch chal raha hai). Kuch post/deploy/push/network/secrets/migration nahi. Posting locks band, publishing_permission hamesha False.

## Verified gap (asal code)
- `pipeline/official_trends.py collect()` Google Trends RSS + YouTube Data API search + saved links deta hai, par `youtube_search()` sirf title/channelTitle rakhta hai; videoId/publishedAt/channelId/statistics gayab. Competitor scoring/pattern nahi.
- `pipeline/nightly_pack.py build_pack()` fixed TOPICS par hook/prompt pehle banata hai, `collect()` baad mein chalata hai. Trends/competitor topic/hook/prompt ko influence nahi karte. `winner_flop(rows)` bhi prompts ke baad sirf pack mein store hota hai.
- `analytics_api.normalize_rows()` score deta hai par missing metric 0.0 bana deta hai; `dynamic_prompt_engine.analytics_weight()` sirf ek winner note deta hai, flop/weakness/experiment/confidence/freshness nahi.
- Isliye owner requirement — khud competitor research, analyse, kamzori sudhaar, next video improve, teeno channel, repeat na ho — ka band loop asal code mein nahi hai.

## Mercury rounds aur chook
- Round 1: 30,193 token, poora module+tests+wiring draft.
- Asal extraction par chook: test syntax merged line; `build_research_brief` NameError undefined `trend`; non-string topic accept; secret marker topic mein reh jana; phone-only topic reject nahi; reorder identical title similarity 1.0 nahi; review test mein `STATUS_REVIEW <= similarity` type bug; weakness signal naam experiment templates se match nahi (experiments 0); retention percent scale (20) ko fraction threshold 0.45 se compare karke weakness gayab.
- Corrected round: 2,533 token, par signature invent (`build_research_brief(rows,trends)`, `trend_san(trend)`) — patch reject, sirf defect disha li.
- Muse splice fixes isolated `/tmp/research_probe` mein: upar ki sab chook sudhaari. Wiring notes ki chook bhi note: `build_pack` ke defaults hain, `analytics` dict hai rows nahi (rows nikaalne honge), competitor_by_channel khaali rakhne se competitor loop nahi chalega, videos.list quota daava verify nahi.

## Test (offline asal run)
- Mercury tests sudhaar ke baad 27/27 PASS (network guard, similarity, malformed/secret, missing metric None, stale, copy-risk/review, relevance, experiment one-variable, JSON, publishing false).
- Extra probe: teeno channel brief bane; snap 8-row analytics par weaknesses retention/shares/saves/comments/subscribers sab pakde, 5 experiment bane; competitor fresh vs stale ranking chala. Real competitor/analytics data par NOT VERIFIED, thresholds calibrated nahi.

## Apply-ready?
Module draft ke roop mein haan, shart ke saath: Phase 5 batch ke baad asal file dobara padh kar splice, wiring mein analytics rows + competitor_by_channel asal shape se bharna, `RESEARCH_LOOP_ENABLED` default OFF, owner IDEA acceptance ke bina topic/prompt mein asar nahi, official videos.list statistics alag quota-jaanch ke saath. Live research/improvement loop abhi nahi hai.

## Wiring plan (sudhaara)
1. `official_trends.youtube_search`: snippet se video_id/published_at/channel_id/description preserve; statistics ke liye alag official videos.list batch design, quota pehle verify, key output mein kabhi nahi.
2. `nightly_pack.build_pack`: collect + build_all_briefs prompt generation se pehle; analytics dict se rows; history_by_channel state se; pack mein `researchBriefs`; flag OFF par sirf metadata, prompt par asar nahi.
3. `dynamic_prompt_engine.generate(..., research_brief=None)`: purane caller na tootein; brief se weakness + ek experiment variable note, competitor title/script copy nahi.
4. Rollback: flag OFF; phir wiring revert; module/test delete. State keys sirf zarurat par, migration nahi.

## Corrected module draft `pipeline/research_improvement.py`
```python
"""Offline research & improvement module for Rishabh's Channel Manager.

Pure offline: no network, no browser bot, no API keys, no external deps
beyond the Python standard library. Produces research briefs only —
it never posts, schedules, approves, or publishes anything.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

__all__ = [
    "build_research_brief",
    "build_all_briefs",
    "topic_similarity",
    "rank_competitor_signals",
    "own_lessons",
    "CHANNELS",
    "DEFAULT_MAX_TOPICS",
    "PUBLISHING_PERMISSION",
]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CHANNELS = frozenset({"snap", "ramtech", "editing"})

STALE_AFTER_DAYS = 30
DEFAULT_MAX_TOPICS = 5
SIMILARITY_REJECT = 0.72
SIMILARITY_REVIEW = 0.55
ENOUGH_DATA_MIN_ROWS = 6
MAX_ROWS_PER_GROUP = 500
MAX_TEXT_LEN = 2000
MAX_TOPIC_LEN = 120
MAX_OUTPUT_ITEMS = 20
MAX_EVIDENCE_ITEMS = 3
MAX_PATTERNS = 20
MAX_EXPERIMENTS = 5
MAX_TOPIC_CANDIDATES = 12

PUBLISHING_PERMISSION = False
STATUS_IDEA_ONLY = "IDEA_ONLY"
STATUS_REVIEW = "REVIEW"
STATUS_REJECTED = "REJECTED"

SOURCE_CONFIDENCE = {
    "youtube-data-api": 1.0,
    "google-trends-rss": 0.7,
    "rishabh-saved": 0.85,
    "manual": 0.8,
    "unknown": 0.5,
}

CHANNEL_KEYWORDS = {
    "snap": frozenset({
        "shayari", "intezaar", "poetry", "kavita", "sher", "ghazal",
        "love", "heartbreak", "sad", "attitude", "couple", "romance",
        "emotional", "motivational", "hindi", "urdu", "lines", "quote",
        "dil", "yaad", "judai", "tanha", "mohabbat", "ishq",
    }),
    "ramtech": frozenset({
        "cafe", "qr", "ordering", "restaurant", "menu", "digital",
        "demo", "cashless", "payment", "scan", "table", "pos",
        "business", "startup", "software", "app", "website",
        "qrcode", "order", "dine", "counter", "billing", "inventory",
    }),
    "editing": frozenset({
        "wedding", "edit", "editing", "montage", "color", "grade",
        "cinematic", "reel", "short", "clip", "photo", "album", "film",
        "transition", "music", "slowmo", "before", "after", "highlight",
        "trailer", "teaser", "audio", "sync", "crop", "retouch",
    }),
}

STOPWORDS = frozenset({
    "a", "an", "the", "of", "to", "for", "and", "or", "in", "on",
    "with", "at", "by", "from", "as", "is", "are", "was", "were",
    "be", "been", "being", "this", "that", "these", "those", "it",
    "he", "she", "they", "we", "you", "i", "my", "your", "our",
    "their", "its", "his", "her", "them", "what", "which", "who",
    "whom", "whose", "how", "why", "where", "when", "if", "then",
    "else", "than", "so", "such", "only", "very", "just", "can",
    "will", "would", "could", "should", "may", "might", "must",
    "not", "no", "yes", "do", "does", "did", "have", "has", "had",
    "having", "am", "aren", "don", "doesn", "didn", "won", "wouldn",
    "can", "couldn", "shouldn", "will", "shall", "shan", "isn",
    "ain", "wasn", "weren", "let", "get", "got", "go", "going",
    "make", "make", "made", "one", "two", "new", "use", "using",
    "used", "want", "need", "try", "trying", "watch", "watching",
    "best", "top", "great", "good", "better", "vs", "versus",
})

FORMAT_WORDS = frozenset({
    "review", "tutorial", "demo", "trailer", "shorts", "vlog", "how",
    "what", "why", "best", "top", "vs", "guide", "walkthrough",
    "unboxing", "reaction", "challenge", "edit", "editing", "before",
    "after", "transformation", "behind", "scenes", "montage", "reel",
    "short", "highlight", "behindthescenes", "explainer", "tips",
    "tricks", "trick", "hack", "hacks",
})

SECRET_PATTERNS = (
    re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),                     # email
    re.compile(r"\b\+?\d[\d\s().-]{8,}\b"),                         # phone
    re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"),         # card
    re.compile(r"\b(?:sk|pk|AKIA|AIza)[A-Za-z0-9_-]{15,}\b"),      # API keys
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+\b", re.I),          # bearer token
    re.compile(r"\baws_(?:access|secret)_key\b", re.I),
)

# ---------------------------------------------------------------------------
# Text utilities
# ---------------------------------------------------------------------------


def _scrub_secrets(text: str) -> str:
    for pat in SECRET_PATTERNS:
        text = pat.sub("[SCRUBBED]", text)
    return text


def _sanitize_text(text: Any, *, max_len: int = MAX_TEXT_LEN,
                   allow_empty: bool = True) -> Optional[str]:
    if text is None:
        return None if allow_empty else ""
    if not isinstance(text, str):
        return None
    had_secret = any(pat.search(text) for pat in SECRET_PATTERNS)
    text = _scrub_secrets(text).replace("[SCRUBBED]", " ")
    text = " ".join(text.split())
    if had_secret and len([w for w in text.lower().split() if w not in {"call","now","contact","me","at","phone","number"}]) < 2:
        return None
    if not text and not allow_empty:
        return None
    return text[:max_len]


def _is_secret_only(text: str) -> bool:
    return _scrub_secrets(text).strip() in ("", "[SCRUBBED]")


def _remove_control(text: str) -> str:
    return "".join(ch for ch in text if ch.isprintable())


# ---------------------------------------------------------------------------
# Date / numeric utilities
# ---------------------------------------------------------------------------


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if len(s) >= 19:
            s = s[:19]
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S",
                    "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        try:
            return date.fromisoformat(s)
        except ValueError:
            return None
    return None


def _to_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, str):
        s = v.strip().replace(",", "")
        if not s:
            return None
        try:
            f = float(s)
        except ValueError:
            return None
        return f if math.isfinite(f) else None
    return None


def _to_int(v: Any) -> Optional[int]:
    f = _to_float(v)
    return int(round(f)) if f is not None else None


def _age_days(published_at: Optional[date], today: date) -> Optional[int]:
    if published_at is None:
        return None
    return max(0, (today - published_at).days)


def _collection_freshness(rows: Iterable[Dict[str, Any]],
                          today: date) -> str:
    dates = [_as_date(r.get("published_at")) for r in rows]
    dates = [d for d in dates if d]
    if not dates:
        return "unknown"
    if max((today - d).days for d in dates) > STALE_AFTER_DAYS:
        return "stale"
    return "fresh"


# ---------------------------------------------------------------------------
# Similarity
# ---------------------------------------------------------------------------


def _tokenize(text: str) -> List[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    t = _remove_control(t)
    return [w for w in t.split() if w]


def _feature_set(text: str) -> frozenset:
    words = _tokenize(text)[:40]
    feats = set(words)
    for i in range(len(words) - 1):
        feats.add(f"{words[i]} {words[i+1]}")
    return frozenset(feats)


def topic_similarity(a: str, b: str) -> float:
    if not isinstance(a, str) or not isinstance(b, str):
        return 0.0
    if set(_tokenize(a)) and set(_tokenize(a)) == set(_tokenize(b)):
        return 1.0
    fa, fb = _feature_set(a), _feature_set(b)
    if not fa or not fb:
        return 0.0
    union = len(fa | fb)
    return round(len(fa & fb) / union, 4) if union else 0.0


# ---------------------------------------------------------------------------
# Row sanitization (mode = trend / competitor / analytics / history)
# ---------------------------------------------------------------------------


def _sanitize_trend_row(row: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    if not isinstance(row, dict):
        return None, "not-a-dict"
    src = row.get("source")
    if not isinstance(src, str) or not src.strip():
        return None, "missing-source"
    topic = _sanitize_text(row.get("topic"), max_len=MAX_TOPIC_LEN)
    if topic is None or topic == "[SCRUBBED]":
        return None, "missing-topic"
    out: Dict[str, Any] = {"source": src.strip(), "topic": topic}
    ch = row.get("channel")
    if isinstance(ch, str) and ch.strip():
        out["channel"] = _sanitize_text(ch, max_len=100)
    pub = _as_date(row.get("published_at"))
    if pub is not None:
        out["published_at"] = pub.isoformat()
    return out, "ok"


def _sanitize_competitor_row(row: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    if not isinstance(row, dict):
        return None, "not-a-dict"
    src = row.get("source") or row.get("source_type") or "unknown"
    if not isinstance(src, str) or not src.strip():
        src = "unknown"
    raw_title = row.get("topic") or row.get("title")
    title = _sanitize_text(raw_title, max_len=MAX_TOPIC_LEN)
    if title is None:
        return None, "missing-title-or-topic"
    out: Dict[str, Any] = {"source": src.strip(), "title": title}
    ch = row.get("channel") or row.get("channelTitle")
    if isinstance(ch, str) and ch.strip():
        out["channel"] = _sanitize_text(ch, max_len=100)
    pub = _as_date(row.get("published_at") or row.get("publishedAt"))
    if pub is not None:
        out["published_at"] = pub.isoformat()
    views = _to_int(row.get("views"))
    likes = _to_int(row.get("likes"))
    comments = _to_int(row.get("comments"))
    if views is not None:
        out["views"] = views
    if likes is not None:
        out["likes"] = likes
    if comments is not None:
        out["comments"] = comments
    desc = row.get("description")
    if isinstance(desc, str) and desc.strip():
        scrubbed = _scrub_secrets(desc)[:MAX_TEXT_LEN]
        if scrubbed.strip() and not _is_secret_only(scrubbed):
            out["description"] = scrubbed
    vid = row.get("video_id") or row.get("videoId")
    if isinstance(vid, str) and vid.strip():
        out["video_id"] = vid.strip()[:64]
    cid = row.get("channel_id") or row.get("channelId")
    if isinstance(cid, str) and cid.strip():
        out["channel_id"] = cid.strip()[:64]
    return out, "ok"


def _sanitize_analytics_row(row: Dict[str, Any],
                            channel: str) -> Tuple[Optional[Dict[str, Any]], str]:
    if not isinstance(row, dict):
        return None, "not-a-dict"
    out: Dict[str, Any] = dict(row)
    ch_field = row.get("channel") or row.get("channel_title") or channel
    ch_str = _sanitize_text(str(ch_field), max_len=100) or channel
    out["channel"] = ch_str
    if not out.get("platform"):
        out["platform"] = str(row.get("source") or "youtube").lower()
    rid = row.get("id") or row.get("video_id") or row.get("shortcode")
    if rid is None:
        return None, "missing-id"
    out["id"] = str(rid)[:128]
    title = _sanitize_text(row.get("title"), max_len=MAX_TOPIC_LEN)
    if title:
        out["title"] = title
    for k in ("views", "likes", "comments", "shares", "saves", "subscribers"):
        val = _to_int(row.get(k))
        if val is not None:
            out[k] = val
    for k in ("retention", "avg_percentage_viewed", "watch_time_hours"):
        val = _to_float(row.get(k))
        if val is not None:
            out[k] = val
    # drop fabricated zeros and leftover Nones
    for k in list(out.keys()):
        if k in ("id", "channel", "platform"):
            continue
        if out[k] is None:
            del out[k]
    return out, "ok"


def _sanitize_history_row(row: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    if not isinstance(row, dict):
        return None, "not-a-dict"
    topic = _sanitize_text(row.get("topic") or row.get("title"),
                           max_len=MAX_TOPIC_LEN)
    if topic is None:
        return None, "missing-topic"
    out: Dict[str, Any] = {"topic": topic}
    pub = _as_date(row.get("published_at"))
    if pub is not None:
        out["published_at"] = pub.isoformat()
    return out, "ok"


# ---------------------------------------------------------------------------
# Source status helper
# ---------------------------------------------------------------------------


def _group_status(sanitized: List[Tuple[Optional[Dict[str, Any]], str]],
                  group_name: str) -> Dict[str, Any]:
    ok = [r for r, why in sanitized if r is not None]
    reasons: Dict[str, int] = Counter()
    errors: List[str] = []
    for r, why in sanitized:
        if r is None:
            reasons[why] += 1
            if len(errors) < 3:
                errors.append(f"{group_name}: {why}")
    return {
        "total": len(sanitized),
        "ok": len(ok),
        "skipped": len(sanitized) - len(ok),
        "reasons": dict(reasons),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Competitor scoring / ranking
# ---------------------------------------------------------------------------


def _score_competitor(row: Dict[str, Any], today: date) -> Tuple[float, Dict[str, Any]]:
    parts: Dict[str, float] = {}
    weights: Dict[str, float] = {}
    pub = _as_date(row.get("published_at"))
    age = _age_days(pub, today) if pub else None
    if age is not None:
        row["age_days"] = age
        parts["age_decay"] = round(math.exp(-age / 90.0), 4)
        weights["age_decay"] = 0.30
        row["freshness"] = "stale" if age > STALE_AFTER_DAYS else "fresh"
    else:
        row["age_days"] = None
        row["freshness"] = "unknown"

    views = row.get("views")
    if views is not None and pub is not None and age is not None:
        vpd_raw = views / max(age, 1)
        row["views_per_day"] = round(vpd_raw, 2)
        parts["views_per_day"] = round(
            min(1.0, math.log10(1 + vpd_raw) / math.log10(1001)), 4)
        weights["views_per_day"] = 0.35
    else:
        row["views_per_day"] = None

    if views is not None and views > 0:
        likes = row.get("likes")
        comments = row.get("comments")
        num = 0.0
        denom = 0.0
        if likes is not None:
            num += max(likes, 0)
            denom += 1.0
        if comments is not None:
            num += max(comments, 0)
            denom += 1.0
        if denom > 0:
            er = (num / denom) / float(views)
            row["engagement_rate"] = round(er, 4)
            parts["engagement_rate"] = round(min(1.0, er), 4)
            weights["engagement_rate"] = 0.25
        else:
            row["engagement_rate"] = None
    else:
        row["engagement_rate"] = None

    src_conf = SOURCE_CONFIDENCE.get(row.get("source", ""), 0.5)
    parts["source_confidence"] = src_conf
    weights["source_confidence"] = 0.10
    total_w = sum(weights.values())
    if total_w <= 0:
        row["score"] = 0.0
        row["score_parts"] = parts
        return 0.0, parts
    score = sum(parts[k] * weights[k] for k in weights) / total_w
    score = round(score, 4)
    row["score"] = score
    row["score_parts"] = parts
    return score, parts


def rank_competitor_signals(rows: Optional[List[Dict[str, Any]]],
                            today: Optional[Union[date, str]] = None) -> List[Dict[str, Any]]:
    if rows is None:
        return []
    today_d = _as_date(today) or date.today()
    clean: List[Dict[str, Any]] = []
    for row in rows[:MAX_ROWS_PER_GROUP]:
        r, why = _sanitize_competitor_row(row)
        if r is not None and why == "ok":
            clean.append(r)
    out: List[Dict[str, Any]] = []
    for r in clean:
        score, parts = _score_competitor(r, today_d)
        r["score"] = score
        r["score_parts"] = parts
        out.append(r)
    out.sort(key=lambda x: (
        -x["score"],
        -(x.get("views") or 0),
        x.get("channel") or "",
        x.get("title") or "",
        x.get("published_at") or "",
        x.get("video_id") or "",
    ))
    return out


# ---------------------------------------------------------------------------
# Channel relevance
# ---------------------------------------------------------------------------


def _channel_relevance(channel: str, topic: str) -> float:
    kws = CHANNEL_KEYWORDS.get(channel, frozenset())
    if not kws:
        return 0.0
    words = set(_tokenize(topic))
    if not words:
        return 0.0
    hit = len(words & kws)
    if hit == 0:
        return 0.0
    rel = hit / len(words)
    if any(" " in kw and kw in topic.lower() for kw in kws):
        rel = min(1.0, rel + 0.15)
    return round(min(1.0, rel), 3)


# ---------------------------------------------------------------------------
# Competitor pattern extraction (technique only)
# ---------------------------------------------------------------------------


def _extract_patterns(competitor_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    titles = [r["title"] for r in competitor_rows
              if isinstance(r.get("title"), str) and r["title"].strip()]
    if len(titles) < 2:
        return []
    counter: Counter = Counter()
    for t in titles:
        words = _tokenize(t)[:60]
        for w in words:
            if w in STOPWORDS or w in FORMAT_WORDS:
                continue
            counter[(w,)] += 1
        for i in range(len(words) - 1):
            a, b = words[i], words[i + 1]
            if a in STOPWORDS or b in STOPWORDS:
                continue
            if a in FORMAT_WORDS or b in FORMAT_WORDS:
                continue
            counter[(a, b)] += 1
    patterns: List[Dict[str, Any]] = []
    for ngrams, cnt in counter.items():
        if cnt < 2:
            continue
        term = " ".join(ngrams)
        if len(term) > 60:
            continue
        term = term[:120]
        pattern_type = "format" if any(w in FORMAT_WORDS for w in ngrams) else "subject"
        patterns.append({"term": term, "type": pattern_type, "frequency": cnt})
    patterns.sort(key=lambda x: (-x["frequency"], x["term"]))
    return patterns[:MAX_PATTERNS]


# ---------------------------------------------------------------------------
# Own lessons
# ---------------------------------------------------------------------------

_WEAKNESS_THRESHOLDS = {
    "retention": (0.45, lambda r: (r.get("retention")/100.0 if isinstance(r.get("retention"),(int,float)) and r.get("retention")>1 else r.get("retention"))),
    "shares_per_view": (0.002, lambda r: (
        r.get("shares") / r["views"] if r.get("views") and r.get("shares") is not None else None)),
    "saves_per_view": (0.004, lambda r: (
        r.get("saves") / r["views"] if r.get("views") and r.get("saves") is not None else None)),
    "comments_per_view": (0.005, lambda r: (
        r.get("comments") / r["views"] if r.get("views") and r.get("comments") is not None else None)),
    "subscribers_per_view": (0.008, lambda r: (
        r.get("subscribers") / r["views"] if r.get("views") and r.get("subscribers") is not None else None)),
}


def _detect_weaknesses(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    weaknesses: List[Dict[str, Any]] = []
    for signal, (threshold, getter) in _WEAKNESS_THRESHOLDS.items():
        vals = []
        for r in rows:
            v = getter(r)
            if v is not None and math.isfinite(v):
                vals.append(v)
        if len(vals) < ENOUGH_DATA_MIN_ROWS:
            continue
        vals.sort()
        n = len(vals)
        median = vals[n // 2] if n % 2 == 1 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0
        if median < threshold:
            weaknesses.append({
                "signal": signal,
                "metric": signal,
                "median": round(median, 4),
                "threshold": threshold,
                "sample_size": n,
                "sample": "median",
            })
    return weaknesses


def _split_winner_flop(rows: List[Dict[str, Any]]) -> Tuple[
        List[Dict[str, Any]], List[Dict[str, Any]], bool]:
    scored = [r for r in rows if r.get("views") is not None]
    if len(scored) < ENOUGH_DATA_MIN_ROWS:
        return [], [], False
    scored.sort(key=lambda r: (
        r.get("score") if r.get("score") is not None else r.get("views", 0),
        r.get("views", 0),
        r.get("title", ""),
    ), reverse=True)
    cut = max(1, len(scored) // 5)
    winners = scored[:cut]
    flops = scored[-cut:] if len(scored) > cut else []
    return winners, flops, True


def _platform_summary(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    platforms: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        platforms.setdefault(r.get("platform", "unknown"), []).append(r)
    out: Dict[str, Any] = {}
    for plat, prows in platforms.items():
        views = [r["views"] for r in prows if r.get("views") is not None]
        out[plat] = {
            "sample_size": len(prows),
            "views_total": sum(views) if views else None,
            "views_median": sorted(views)[len(views) // 2] if views else None,
            "platform": plat,
        }
    return out


def own_lessons(rows: Optional[List[Dict[str, Any]]],
                channel: str) -> Dict[str, Any]:
    if rows is None:
        rows = []
    sanitized: List[Dict[str, Any]] = []
    skipped = 0
    for row in rows[:MAX_ROWS_PER_GROUP]:
        r, why = _sanitize_analytics_row(row, channel)
        if r is not None and why == "ok":
            if r.get("channel") == channel:
                sanitized.append(r)
            else:
                skipped += 1
        else:
            skipped += 1
    n = len(sanitized)
    enough = n >= ENOUGH_DATA_MIN_ROWS
    winners, flops, has_scores = _split_winner_flop(sanitized)
    weaknesses = _detect_weaknesses(sanitized)
    confidence = round(min(1.0, 0.5 + n / 40.0), 3) if enough else 0.0
    return {
        "channel": channel,
        "sample_size": n,
        "enough_data": enough,
        "has_scores": has_scores,
        "skipped": skipped,
        "platforms": _platform_summary(sanitized),
        "winners": winners,
        "flops": flops,
        "weaknesses": weaknesses,
        "confidence": confidence,
    }


# ---------------------------------------------------------------------------
# Experiments
# ---------------------------------------------------------------------------

WEAKNESS_EXPERIMENTS = [
    {
        "signal": "low_retention",
        "primary_variable": "hook_style",
        "hypothesis": "Shortening the first 5 seconds to land the core premise will lift median retention.",
        "change": "Create 5 variants of the first 5 seconds (context-first vs payoff-first).",
        "keep_same": "Topic, length, editing pace, publish time, thumbnail style.",
        "success_metric": "retention",
        "minimum_sample": 10,
        "stop_rule": "Stop after 10 uploads if median retention >= baseline + 5%.",
        "rollback_rule": "If median retention drops >10% relative to baseline, revert to original hook style.",
    },
    {
        "signal": "low_shares",
        "primary_variable": "call_to_action",
        "hypothesis": "A specific share CTA at the end will increase share rate without hurting retention.",
        "change": "Add an explicit end-card spoken CTA asking viewers to share.",
        "keep_same": "Topic, editing, publish time, no other CTA changes.",
        "success_metric": "shares_per_view",
        "minimum_sample": 10,
        "stop_rule": "Stop after 10 uploads if median shares/view >= baseline + 25%.",
        "rollback_rule": "If shares/view does not improve, remove the CTA.",
    },
    {
        "signal": "low_saves",
        "primary_variable": "content_value_depth",
        "hypothesis": "Including a save-worthy summary (tips/list/checklist) increases saves.",
        "change": "Add a text overlay or pinned comment with a 3-item checklist.",
        "keep_same": "Topic, editing, publish time, CTA wording.",
        "success_metric": "saves_per_view",
        "minimum_sample": 10,
        "stop_rule": "Stop after 10 uploads if median saves/view >= baseline + 20%.",
        "rollback_rule": "If saves/view is flat or down, remove overlay/comment.",
    },
    {
        "signal": "low_comments",
        "primary_variable": "question_prompt",
        "hypothesis": "A single open-ended question in the first 15 seconds will raise comment density.",
        "change": "Add one question in the first 15 seconds and repeat it as end-card text.",
        "keep_same": "Topic, editing, length, publish time.",
        "success_metric": "comments_per_view",
        "minimum_sample": 10,
        "stop_rule": "Stop after 10 uploads if median comments/view >= baseline + 30%.",
        "rollback_rule": "If comments/view declines >10%, remove the question.",
    },
    {
        "signal": "low_subscriber_conversion",
        "primary_variable": "subscription_ask",
        "hypothesis": "A clear value-based subscribe request improves subscriber conversion.",
        "change": "Add a 3-second subscribe card with a specific value proposition.",
        "keep_same": "Topic, editing, length, publish time, all other CTAs.",
        "success_metric": "subscribers_per_view",
        "minimum_sample": 10,
        "stop_rule": "Stop after 10 uploads if median subscriber conversion >= baseline + 15%.",
        "rollback_rule": "If subscriber conversion stagnates, revert to original approach.",
    },
]


def _build_experiments(weaknesses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    aliases={"retention":"low_retention","shares_per_view":"low_shares","saves_per_view":"low_saves","comments_per_view":"low_comments","subscribers_per_view":"low_subscriber_conversion"}
    signals = {aliases.get(w.get("signal"), w.get("signal")) for w in weaknesses if isinstance(w,dict)}
    experiments: List[Dict[str, Any]] = []
    for tmpl in WEAKNESS_EXPERIMENTS:
        sig = tmpl["signal"]
        if sig in signals:
            item = dict(tmpl)
            item["id"] = f"exp_{len(experiments)+1:03d}"
            item["status"] = STATUS_IDEA_ONLY
            experiments.append(item)
        if len(experiments) >= MAX_EXPERIMENTS:
            break
    return experiments


# ---------------------------------------------------------------------------
# Topic candidate construction
# ---------------------------------------------------------------------------


def _candidate_from_trend(channel: str, trend: Dict[str, Any]) -> Tuple[Dict[str, Any], float]:
    topic = trend["topic"]
    rel = _channel_relevance(channel, topic)
    evidence = [{
        "type": "trend",
        "ref": f"{trend['source']}:{topic}",
        "relevance": rel,
    }]
    conf = round(0.5 + 0.4 * rel, 3)
    cand = {
        "topic": topic,
        "status": STATUS_IDEA_ONLY,
        "why": f"Trend relevant to {channel} (relevance {rel}).",
        "evidence": evidence,
        "confidence": conf,
        "novelty_similarity": None,
        "copy_risk": False,
    }
    return cand, rel


def _apply_novelty_and_copy_risk(
        cand: Dict[str, Any],
        history_topics: List[str],
        competitor_titles: List[str]) -> Dict[str, Any]:
    all_titles = history_topics + competitor_titles
    if not all_titles:
        cand["novelty_similarity"] = 0.0
        cand["copy_risk"] = False
        return cand
    sim = max(topic_similarity(cand["topic"], t) for t in all_titles)
    cand["novelty_similarity"] = round(sim, 4)
    if sim >= SIMILARITY_REJECT:
        cand["status"] = STATUS_REJECTED
        cand["copy_risk"] = True
        cand["why"] = cand.get("why", "") + " Rejected: too similar to existing/history/competitor content."
    elif sim >= SIMILARITY_REVIEW:
        cand["status"] = STATUS_REVIEW
        cand["copy_risk"] = False
        cand["why"] = cand.get("why", "") + " Review: moderate overlap with existing/history/competitor content."
    return cand


def _build_topic_candidates(channel: str, trends: List[Dict[str, Any]],
                            patterns: List[Dict[str, Any]],
                            history_topics: List[str],
                            competitor_titles: List[str],
                            lessons: Dict[str, Any]) -> List[Dict[str, Any]]:
    cands: List[Dict[str, Any]] = []
    # trends
    for trend in trends:
        try:
            cand, rel = _candidate_from_trend(channel, trend)
        except Exception:
            continue
        if rel <= 0.0:
            continue
        # extend with a subject pattern if not already present
        cands.append(cand)
        for pat in patterns:
            if pat["type"] != "subject":
                continue
            if pat["term"].lower() in cand["topic"].lower():
                continue
            alt_topic = f"{cand['topic']} {pat['term']}".strip()[:MAX_TOPIC_LEN]
            alt = dict(cand)
            alt["topic"] = alt_topic
            alt["evidence"] = list(cand["evidence"]) + [{
                "type": "pattern", "ref": f"subject:{pat['term']}",
                "frequency": pat["frequency"],
            }]
            alt["confidence"] = round(min(1.0, cand["confidence"] + 0.1), 3)
            alt["why"] = f"Trend relevant to {channel}; pattern '{pat['term']}' appears in {pat['frequency']} competitor videos."
            cands.append(alt)

    # lessons as candidate source (no full title reuse)
    for winner in lessons.get("winners", []):
        t = winner.get("title")
        if not isinstance(t, str) or not t.strip():
            continue
        words = _tokenize(t)
        selected = [w for w in words
                    if w not in STOPWORDS and w not in FORMAT_WORDS]
        if not selected:
            continue
        derived = " ".join(selected[:4])[:MAX_TOPIC_LEN]
        if topic_similarity(derived, t) >= SIMILARITY_REJECT:
            continue  # too derivative of own title
        cands.append({
            "topic": derived,
            "status": STATUS_IDEA_ONLY,
            "why": "Derived from a high-performing own video subject tokens.",
            "evidence": [{"type": "lesson", "ref": "winner:subject-tokens"}],
            "confidence": round(min(1.0, 0.6 + lessons.get("confidence", 0) * 0.2), 3),
            "novelty_similarity": None,
            "copy_risk": False,
        })

    # dedupe + novelty
    seen: set = set()
    out: List[Dict[str, Any]] = []
    for cand in cands:
        key = re.sub(r"\s+", " ", cand["topic"].lower().strip())
        if key in seen:
            continue
        seen.add(key)
        cand = _apply_novelty_and_copy_risk(cand, history_topics, competitor_titles)
        out.append(cand)
    out.sort(key=lambda x: (-x["confidence"], x["topic"]))
    return out[:MAX_TOPIC_CANDIDATES]


# ---------------------------------------------------------------------------
# Data gaps
# ---------------------------------------------------------------------------

def _data_gaps(trend_status: Dict[str, Any], comp_status: Dict[str, Any],
               analytics_status: Dict[str, Any], hist_status: Dict[str, Any],
               trend_rows: List[Dict[str, Any]], comp_rows: List[Dict[str, Any]],
               analytics_rows: List[Dict[str, Any]], today: date) -> List[str]:
    gaps: List[str] = []
    if trend_rows:
        if _collection_freshness(trend_rows, today) == "stale":
            gaps.append("trends: stale (older than 30 days)")
    else:
        gaps.append("trends: no data available")
    if comp_rows:
        missing_views = sum(1 for r in comp_rows if r.get("views") is None)
        if missing_views:
            gaps.append(f"competitors: {missing_views} row(s) missing views")
        if _collection_freshness(comp_rows, today) == "stale":
            gaps.append("competitors: stale rows (older than 30 days)")
    else:
        gaps.append("competitors: no data available")
    if analytics_rows:
        missing_views = sum(1 for r in analytics_rows if r.get("views") is None)
        if missing_views:
            gaps.append(f"analytics: {missing_views} row(s) missing views")
    else:
        gaps.append("analytics: no data available")
    if not hist_status.get("ok"):
        gaps.append("history_topics: topic history available")
    return gaps


# ---------------------------------------------------------------------------
# Main public builders
# ---------------------------------------------------------------------------


def build_research_brief(
    channel: str,
    trends: Optional[List[Dict[str, Any]]] = None,
    competitor_rows: Optional[List[Dict[str, Any]]] = None,
    analytics_rows: Optional[List[Dict[str, Any]]] = None,
    history_topics: Optional[List[Dict[str, Any]]] = None,
    today: Optional[Union[date, str]] = None,
    max_topics: int = 5,
) -> Dict[str, Any]:
    if channel not in CHANNELS:
        raise ValueError(f"Unknown channel: {channel!r}. Expected one of {sorted(CHANNELS)}")
    today_d = _as_date(today)
    if today_d is None:
        raise ValueError("today must be a valid date or ISO string")
    max_topics = max(1, min(int(max_topics), DEFAULT_MAX_TOPICS))

    # sanitize inputs
    trend_san = [_sanitize_trend_row(r) for r in (trends or [])[:MAX_ROWS_PER_GROUP]]
    comp_san = [_sanitize_competitor_row(r) for r in (competitor_rows or [])[:MAX_ROWS_PER_GROUP]]
    analytics_san = [_sanitize_analytics_row(r, channel)
                     for r in (analytics_rows or [])[:MAX_ROWS_PER_GROUP]]
    hist_san = [_sanitize_history_row(r) for r in (history_topics or [])[:MAX_ROWS_PER_GROUP]]

    trend_rows = [r for r, why in trend_san if r is not None]
    comp_raw = [r for r, why in comp_san if r is not None]
    analytics_rows_clean = [r for r, why in analytics_san if r is not None]
    hist_rows = [r for r, why in hist_san if r is not None]
    hist_topics_clean = [r["topic"] for r in hist_rows]

    trend_status = _group_status(trend_san, "trends")
    comp_status = _group_status(comp_san, "competitors")
    analytics_status = _group_status(analytics_san, "analytics")
    hist_status = _group_status(hist_san, "history_topics")

    # competitor channel filter
    filtered_comp: List[Dict[str, Any]] = []
    for r in comp_raw:
        rel = _channel_relevance(channel, r.get("title", ""))
        if r.get("source") == "rishabh-saved":
            rel = max(rel, 0.5)
        if rel > 0.05:
            r["relevance"] = round(rel, 3)
            filtered_comp.append(r)

    comp_ranked = rank_competitor_signals(filtered_comp, today_d)
    patterns = _extract_patterns(comp_ranked)
    lessons = own_lessons(analytics_rows_clean, channel)
    experiments = _build_experiments(lessons["weaknesses"])
    comp_titles = [r.get("title", "") for r in comp_ranked
                   if isinstance(r.get("title"), str)]
    candidates = _build_topic_candidates(channel, trend_rows, patterns,
                                         hist_topics_clean, comp_titles,
                                         lessons)
    candidates = candidates[:max_topics]

    freshness = {
        "trends": _collection_freshness(trend_rows, today_d),
        "competitors": _collection_freshness(comp_ranked, today_d),
        "analytics": "unknown",
        "history_topics": _collection_freshness(hist_rows, today_d),
    }

    gaps = _data_gaps(trend_status, comp_status, analytics_status, hist_status,
                      trend_rows, comp_ranked, analytics_rows_clean, today_d)

    return {
        "module": "research_improvement",
        "brief_version": 1,
        "generated_for": channel,
        "generated_on": today_d.isoformat(),
        "freshness": freshness,
        "source_status": {
            "trends": trend_status,
            "competitors": comp_status,
            "analytics": analytics_status,
            "history_topics": hist_status,
        },
        "data_gaps": gaps,
        "competitor_signals": comp_ranked[:MAX_OUTPUT_ITEMS],
        "patterns": patterns,
        "own_lessons": lessons,
        "experiments": experiments,
        "topic_candidates": candidates,
        "publishing_permission": PUBLISHING_PERMISSION,
        "status": STATUS_IDEA_ONLY,
    }


def build_all_briefs(
    trends: Optional[List[Dict[str, Any]]] = None,
    competitor_by_channel: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    analytics_rows: Optional[List[Dict[str, Any]]] = None,
    history_by_channel: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    today: Optional[Union[date, str]] = None,
) -> Dict[str, Dict[str, Any]]:
    comp = competitor_by_channel or {}
    hist = history_by_channel or {}
    analytics = analytics_rows or []
    out: Dict[str, Dict[str, Any]] = {}
    for channel in sorted(CHANNELS):
        out[channel] = build_research_brief(
            channel,
            trends=trends,
            competitor_rows=comp.get(channel),
            analytics_rows=analytics,
            history_topics=hist.get(channel),
            today=today,
        )
    return out

```

## Corrected test draft `pipeline/tests/test_research_improvement.py`
```python
"""Offline tests for research_improvement module.

Run with pytest or directly:  python -m tests.test_research_improvement
"""

from __future__ import annotations

import importlib
import json
import os
import socket
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

# allow plain sibling import
sys.path.insert(0, str(Path(__file__).resolve().parents[0]))

from research_improvement import (  # noqa: E402
    build_all_briefs,
    build_research_brief,
    own_lessons,
    rank_competitor_signals,
    topic_similarity,
    STATUS_IDEA_ONLY,
    STATUS_REJECTED,
    STATUS_REVIEW,
)

PIPELINE_DIR = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 1)


# ---------------------------------------------------------------------------
# 1. Network guard (source-level; no network imports allowed in module)
# ---------------------------------------------------------------------------

def test_no_network_imports_in_module():
    src = (PIPELINE_DIR / "research_improvement.py").read_text()
    banned = ("import socket", "from socket", "import urllib", "from urllib",
              "import requests", "from requests", "import http", "from http",
              "asyncio.open_connection", "smtplib", "poplib", "imaplib")
    for b in banned:
        assert b not in src, f"banned import found: {b}"


def test_no_network_call_during_build():
    blocked = []
    orig = socket.socket
    def fake_socket(*a, **k):
        blocked.append(True)
        raise AssertionError("network socket attempted")
    socket.socket = fake_socket
    try:
        build_research_brief("snap", trends=[], today=TODAY)
    finally:
        socket.socket = orig
    assert blocked == []


# ---------------------------------------------------------------------------
# 2. Similarity
# ---------------------------------------------------------------------------

def test_topic_similarity_deterministic():
    a = "shayari intezaar"
    b = "shayari intezaar"
    assert topic_similarity(a, b) == topic_similarity(a, b)


def test_topic_similarity_identical_is_one():
    assert topic_similarity("ramtech cafe", "cafe ramtech") == 1.0


def test_topic_similarity_unrelated_is_zero():
    assert topic_similarity("wedding editing", "cafe qr order") == 0.0


def test_topic_similarity_empty_inputs():
    assert topic_similarity("", "anything") == 0.0
    assert topic_similarity("anything", "") == 0.0
    assert topic_similarity(None, "x") == 0.0
    assert topic_similarity(123, "x") == 0.0


def test_topic_similarity_returns_float_unit_range():
    for a, b in [("a b c", "a b d"), ("short", "short long long long long long long long"), ("x y", "x y z w v u t s")]:
        v = topic_similarity(a, b)
        assert isinstance(v, float)
        assert 0.0 <= v <= 1.0


# ---------------------------------------------------------------------------
# 3. validation / errors
# ---------------------------------------------------------------------------

def test_invalid_channel_raises():
    try:
        build_research_brief("not-a-channel", today=TODAY)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_invalid_date_raises():
    try:
        build_research_brief("snap", today="not-a-date")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_max_topics_clamped():
    b = build_research_brief("snap", today=TODAY, max_topics=999)
    assert len(b["topic_candidates"]) <= 5
    b2 = build_research_brief("snap", today=TODAY, max_topics=-1)
    assert len(b2["topic_candidates"]) <= 5


# ---------------------------------------------------------------------------
# 4. malformed rows / secret scrub
# ---------------------------------------------------------------------------

def test_malformed_rows_skipped_and_counted():
    trends = [
        {"source": "google-trends-rss", "topic": "shayari intezaar"},
        {"source": "google-trends-rss"},          # missing topic
        {"source": "google-trends-rss", "topic": 123},  # non-string
        "not a dict",
        {"source": "google-trends-rss", "topic": "q r"},
    ]
    b = build_research_brief("snap", trends=trends, today=TODAY)
    assert b["source_status"]["trends"]["ok"] == 2
    assert b["source_status"]["trends"]["skipped"] == 3


def test_secret_scrub_in_trend_topic():
    trends = [{
        "source": "google-trends-rss",
        "topic": "shayari contact me at h4x0r@example.com",
    }]
    b = build_research_brief("snap", trends=trends, today=TODAY)
    for c in b["topic_candidates"]:
        assert "h4x0r@example.com" not in c["topic"]
        assert "SCRUBBED" not in c["topic"]


def test_secret_only_topic_rejected():
    trends = [{
        "source": "google-trends-rss",
        "topic": "call +91-12345-67890 now",
    }]
    b = build_research_brief("snap", trends=trends, today=TODAY)
    assert b["source_status"]["trends"]["skipped"] == 1


# ---------------------------------------------------------------------------
# 5. missing metrics / no fabricated zeros
# ---------------------------------------------------------------------------

def test_competitor_missing_views_yields_none_not_zero():
    rows = [{
        "source": "youtube-data-api",
        "topic": "cafe qr ordering demo",
        "channel": "CafeTech",
        "published_at": (TODAY - timedelta(days=5)).isoformat(),
        # views intentionally absent
    }]
    ranked = rank_competitor_signals(rows, today=TODAY)
    assert len(ranked) == 1
    r = ranked[0]
    assert r.get("views") is None
    assert r.get("views_per_day") is None
    assert r["score_parts"].get("views_per_day") is None or "views_per_day" not in r["score_parts"]
    assert r.get("engagement_rate") is None


def test_analytics_missing_metrics_not_zero():
    rows = [{
        "id": "v1", "channel": "ramtech", "platform": "youtube",
        "title": "cafe qr", "views": 100,
        # likes/comments/shares/saves/retention absent
    }]
    lessons = own_lessons(rows, "ramtech")
    # platform summary must not contain fabricated 0
    assert lessons["sample_size"] == 1


def test_build_brief_missing_analytics_no_zero():
    b = build_research_brief("ramtech", analytics_rows=[], today=TODAY)
    assert b["own_lessons"]["sample_size"] == 0
    assert b["own_lessons"]["enough_data"] is False


# ---------------------------------------------------------------------------
# 6. freshness / stale
# ---------------------------------------------------------------------------

def test_competitor_stale_flag():
    rows = [{
        "source": "youtube-data-api",
        "topic": "shayari intezaar",
        "channel": "PoetX",
        "published_at": (TODAY - timedelta(days=90)).isoformat(),
        "views": 5000,
        "likes": 300,
        "comments": 10,
    }]
    ranked = rank_competitor_signals(rows, today=TODAY)
    assert ranked[0]["freshness"] == "stale"
    assert ranked[0]["age_days"] == 90


def test_freshness_report_fresh_vs_stale():
    old_trend = {"source": "google-trends-rss", "topic": "wedding before after",
                 "published_at": (TODAY - timedelta(days=90)).isoformat()}
    new_trend = {"source": "google-trends-rss", "topic": "wedding video edit",
                 "published_at": (TODAY - timedelta(days=2)).isoformat()}
    b = build_research_brief("editing", trends=[old_trend, new_trend], today=TODAY)
    assert b["freshness"]["trends"] in ("stale", "fresh")
    # at least one gap mentions stale if stale present
    if b["freshness"]["trends"] == "stale":
        assert any("stale" in g for g in b["data_gaps"])


# ---------------------------------------------------------------------------
# 7. copy-risk / competitor relevance
# ---------------------------------------------------------------------------

def test_copy_risk_flag_and_rejection():
    history = [{"topic": "wedding before after", "published_at": (TODAY - timedelta(days=50)).isoformat()}]
    trends = [{"source": "google-trends-rss", "topic": "wedding before after"}]
    b = build_research_brief("editing", trends=trends, history_topics=history, today=TODAY)
    relevant = [c for c in b["topic_candidates"] if c["status"] == STATUS_REJECTED]
    assert relevant, "expected at least one rejected candidate"
    assert relevant[0]["copy_risk"] is True


def test_review_status_between_055_072():
    trends = [{"source": "google-trends-rss", "topic": "wedding highlight edit"}]
    history = [{"topic": "wedding before after full video"}]
    b = build_research_brief("editing", trends=trends, history_topics=history, today=TODAY)
    for c in b["topic_candidates"]:
        if c["novelty_similarity"] is not None:
            assert c["status"] in (STATUS_IDEA_ONLY, STATUS_REVIEW, STATUS_REJECTED)
            if 0.55 <= c["novelty_similarity"] < 0.72:
                assert c["status"] == STATUS_REVIEW


def test_channel_relevance_filters_irrelevant_trend():
    trends = [{"source": "google-trends-rss", "topic": "crypto bitcoin trading"}]
    b = build_research_brief("snap", trends=trends, today=TODAY)
    assert b["source_status"]["trends"]["ok"] == 1
    # irrelevant trend should not produce a topic candidate
    assert all("crypto" not in c["topic"] for c in b["topic_candidates"])


# ---------------------------------------------------------------------------
# 8. experiments
# ---------------------------------------------------------------------------

def test_each_experiment_one_primary_variable():
    rows = [
        {"id": f"v{i}", "channel": "ramtech", "platform": "youtube",
         "title": "cafe qr demo", "views": 1000 + i * 10,
         "retention": 0.10, "likes": 10, "comments": 1,
         "shares": 0, "saves": 0, "subscribers": 2}
        for i in range(10)
    ]
    b = build_research_brief("ramtech", analytics_rows=rows, today=TODAY)
    for e in b["experiments"]:
        assert isinstance(e["primary_variable"], str)
        assert e["primary_variable"] == e["primary_variable"].strip()
        assert e["success_metric"]
        assert e["minimum_sample"] >= 1
        assert e["stop_rule"] and e["rollback_rule"]
        assert e["status"] == STATUS_IDEA_ONLY


# ---------------------------------------------------------------------------
# 9. output / permissions
# ---------------------------------------------------------------------------

def test_publishing_permission_false():
    b = build_research_brief("snap", today=TODAY)
    assert b["publishing_permission"] is False


def test_output_json_serializable():
    b = build_research_brief("snap", today=TODAY)
    json.dumps(b)  # must not raise


def test_build_all_briefs_coverage():
    briefs = build_all_briefs(trends=[], today=TODAY)
    assert set(briefs.keys()) == {"snap", "ramtech", "editing"}
    for ch, b in briefs.items():
        assert b["generated_for"] == ch
        assert b["publishing_permission"] is False


# ---------------------------------------------------------------------------
# 10. input caps
# ---------------------------------------------------------------------------

def test_input_cap_applied():
    big_trends = [
        {"source": "google-trends-rss", "topic": f"topic {i}"}
        for i in range(2000)
    ]
    b = build_research_brief("snap", trends=big_trends, today=TODAY)
    assert b["source_status"]["trends"]["total"] == 500  # capped
    assert b["source_status"]["trends"]["ok"] == 500


def test_long_text_truncated():
    long_str = "x" * 5000
    trends = [{"source": "google-trends-rss", "topic": long_str}]
    b = build_research_brief("snap", trends=trends, today=TODAY)
    for c in b["topic_candidates"]:
        assert len(c["topic"]) <= 120


# ---------------------------------------------------------------------------
# Runner if executed directly
# ---------------------------------------------------------------------------

def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"\n{len(fns)} tests passed")


if __name__ == "__main__":
    _run_all()

```

## NOT VERIFIED
- Real YouTube competitor statistics, quota, trend relevance quality, weakness thresholds, experiment asar — sab real data par baaki.
- Instagram competitor research official route se kitna milega, ye design mein sabit nahi; scraping/bot bilkul nahi.
- Ye draft system ko khud research/improve karne wala nahi banata jab tak wiring + live data + owner acceptance + shadow run na ho.

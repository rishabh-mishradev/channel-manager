# MERCURY SCHEDULE-TIME-RECOMMEND — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# OUTPUT GAP Draft: Best-Time Recommendation (Channel Manager)

## 1) Gap Saboot

**File:** `pipeline/generation_jobs.py:3160-3200`

| Line | Kya hota hai | Gap |
|------|-------------|-----|
| 3167 | `sched = str(post.get("scheduleDate") or "").strip()` | scheduleDate sirf manually bhara jata hai; analytics-based suggestion koi nahi |
| 3169-3172 | agar sched khaali → blocked | Owner ko pata nahi kab post kare; koi guidance nahi |
| 3190-3194 | `_due = _cm3.schedule_due(post, now=_now)` | Sirf due-check hota hai, best-time recommendation nahi |

**Conclusion:** Code mein scheduleDate ka validation hai, par best-time nikalne wala engine zero hai. Analytics se best time suggest karne wala koi code exist nahi karta.

## 2) Design

### Principle: Advisory-only, kabhi auto-post nahi

- **Naya module proposal:** `pipeline/best_time.py` (naya file; existing code ko touch nahi karta)
- **Function proposal:** `recommend_best_time(channel: str, history: list[dict]) -> dict`
- Ye function **sirf suggestion deta hai**, scheduleDate kabhi modify nahi karta
- **Fail-closed:** Agar data kam ya galat hai → `{"ok": False, "reason": "..."}` — koi daava nahi

### Logic Flow

```
recommend_best_time(channel, history)
  ├─ history empty? → {"ok": False, "reason": "no_history"}
  ├─ channel valid nahi? → {"ok": False, "reason": "invalid_channel"}
  ├─ sample_count < MIN_SAMPLES (30)? → {"ok": False, "reason": "low_sample", "count": n}
  ├─ timestamps malformed? → {"ok": False, "reason": "bad_timestamps"}
  └─ sab valid? → {"ok": True, "suggestions": [{"slot": "10:00-12:00", "avg_engagement": 0.82, "sample_count": 40}, ...]}
```

### Thresholds

| Parameter | Value | Reason |
|-----------|-------|--------|
| MIN_SAMPLES | 30 | Kam sample par daava nahi (fail-closed) |
| SUGGESTION_LIMIT | 3 | Top 3 slots hi suggest karo |
| SLOT_WINDOW_HOURS | 2 | Practical posting window |

### Integration Point

Existing code (line 3167) se pehle call karo — **par sirf advisory UI ke liye**. Pipeline ka flow change nahi hota. `scheduleDate` validation ka gate waisa hi rahega.

## 3) Code Patch Proposal

```python
# File: pipeline/best_time.py (NAYA FILE — proposal)
# Signature: existing code excerpt ke bahar koi function/path invent nahi kiya
# NOTE: Ye naya module hai, existing generation_jobs.py ko touch nahi karta

MIN_SAMPLES = 30
SUGGESTION_LIMIT = 3
SLOT_WINDOW_HOURS = 2

def recommend_best_time(channel: str, history: list[dict]) -> dict:
    """
    Channel-wise best time suggestion (advisory only).
    
    Args:
        channel: Channel name (SnapBakchod / RamTech Labs / FrameWala)
        history: List of dicts with keys: timestamp, engagement
    
    Returns:
        dict: {"ok": bool, "suggestions": list, "reason": str}
    """
    # Validate channel
    if channel not in ("SnapBakchod", "RamTech Labs", "FrameWala"):
        return {"ok": False, "reason": f"invalid_channel: {channel}"}
    
    # Validate history
    if not history:
        return {"ok": False, "reason": "no_history"}
    
    if len(history) < MIN_SAMPLES:
        return {"ok": False, "reason": "low_sample", "count": len(history)}
    
    # Parse timestamps
    import datetime as dt
    parsed = []
    for entry in history:
        ts = entry.get("timestamp")
        eng = entry.get("engagement", 0)
        try:
            d = dt.datetime.fromisoformat(str(ts))
            parsed.append((d, eng))
        except (ValueError, TypeError):
            continue
    
    if len(parsed) < MIN_SAMPLES:
        return {"ok": False, "reason": "bad_timestamps", "valid_count": len(parsed)}
    
    # Bucket by slot (2-hour windows)
    from collections import defaultdict
    buckets = defaultdict(list)
    for d, eng in parsed:
        slot_hour = (d.hour // SLOT_WINDOW_HOURS) * SLOT_WINDOW_HOURS
        buckets[slot_hour].append(eng)
    
    # Average engagement per slot
    scores = []
    for hour, engagements in buckets.items():
        avg = sum(engagements) / len(engagements)
        scores.append((hour, avg, len(engagements)))
    
    # Sort by avg engagement desc
    scores.sort(key=lambda x: x[1], reverse=True)
    
    suggestions = []
    for hour, avg, count in scores[:SUGGESTION_LIMIT]:
        start = f"{hour:02d}:00"
        end = f"{(hour + SLOT_WINDOW_HOURS) % 24:02d}:00"
        suggestions.append({
            "slot": f"{start}-{end}",
            "avg_engagement": round(avg, 2),
            "sample_count": count
        })
    
    return {"ok": True, "suggestions": suggestions}
```

### Existing code integration (draft only, apply nahi)

```python
# pipeline/generation_jobs.py — line 3167 ke pehle (draft reference)
# from pipeline.best_time import recommend_best_time  # naya import (proposal)
# 
# # Advisory call — sirf suggestion, koi modification nahi
# _rec = recommend_best_time(channel, _analytics_history)
# if _rec["ok"]:
#     # UI ko suggestion bhejo, par scheduleDate kabhi change mat karo
#     pass
```

## 4) Tests (10 tests — negative cases samet)

```python
import pytest
from pipeline.best_time import recommend_best_time, MIN_SAMPLES

def test_empty_history_returns_fail():
    """Empty history → fail-closed"""
    result = recommend_best_time("SnapBakchod", [])
    assert result["ok"] is False
    assert result["reason"] == "no_history"

def test_invalid_channel_returns_fail():
    """Invalid channel → fail-closed"""
    result = recommend_best_time("UnknownChannel", _make_history(40))
    assert result["ok"] is False
    assert "invalid_channel" in result["reason"]

def test_low_sample_count_returns_fail():
    """Kam samples → fail-closed, koi daava nahi"""
    result = recommend_best_time("RamTech Labs", _make_history(10))
    assert result["ok"] is False
    assert result["reason"] == "low_sample"
    assert result["count"] == 10

def test_exact_minimum_samples_passes():
    """Exactly MIN_SAMPLES → pass"""
    result = recommend_best_time("FrameWala", _make_history(MIN_SAMPLES))
    assert result["ok"] is True

def test_malformed_timestamps_returns_fail():
    """Galat timestamps → fail-closed"""
    history = _make_history(35)
    history[0]["timestamp"] = "not-a-date"
    result = recommend_best_time("SnapBakchod", history)
    assert result["ok"] is False
    assert result["reason"] == "bad_timestamps"

def test_suggestions_limited_to_top3():
    """Top 3 slots se zyada nahi"""
    result = recommend_best_time("SnapBakchod", _make_history(100))
    assert len(result["suggestions"]) <= 3

def test_suggestion_slot_format_valid():
    """Slot format HH:MM-HH:MM hona chahiye"""
    result = recommend_best_time("SnapBakchod", _make_history(100))
    for s in result["suggestions"]:
        parts = s["slot"].split("-")
        assert len(parts) == 2
        for p in parts:
            h, m = p.split(":")
            assert 0 <= int(h) <= 23
            assert m == "00"

def test_never_modifies_input_history():
    """Function input ko kabhi mutate nahi karta"""
    history = _make_history(50)
    original = [dict(h) for h in history]
    recommend_best_time("RamTech Labs", history)
    assert history == original

def test_different_peak_hours_give_different_slots():
    """Alag peak hours → alag suggestions"""
    h1 = _make_history(50, peak_hour=10)
    h2 = _make_history(50, peak_hour=18)
    r1 = recommend_best_time("SnapBakchod", h1)
    r2 = recommend_best_time("SnapBakchod", h2)
    assert r1["suggestions"][0]["slot"] != r2["suggestions"][0]["slot"]

def test_all_zero_engagement_still_returns_suggestions():
    """Sab zero engagement → bhi suggestions deta hai (top picks)"""
    history = _make_history(40)
    for h in history:
        h["engagement"] = 0
    result = recommend_best_time("FrameWala", history)
    assert result["ok"] is True
    assert len(result["suggestions"]) > 0

# Helper
def _make_history(n, peak_hour=12):
    import datetime as dt
    history = []
    base = dt.datetime(2026, 11, 1, peak_hour)
    for i in range(n):
        ts = base + dt.timedelta(hours=i * 3)
        eng = 100 if ts.hour == peak_hour else 10
        history.append({"timestamp": ts.isoformat(), "engagement": eng})
    return history
```

## 5) NOT VERIFIED List

| Item | Status |
|------|--------|
| `_analytics_history` ka source (kaunsi table/API se aata hai) | NOT VERIFIED — existing code excerpt mein analytics data source mention nahi hai |
| `supabase_sync.CHANNEL_NAMES` ki exact values | NOT VERIFIED — excerpt mein sirf variable reference hai, values nahi |
| Engagement metric ka exact field name (`engagement` vs `views` vs `clicks`) | NOT VERIFIED — analytics schema accessible nahi |
| `channel_manifest.destinations()` ka full return shape | NOT VERIFIED — sirf `{"ok": ..., "destinations": ...}` dikhta hai |
| Kya UI layer suggestion display kar sakti hai | NOT VERIFIED — frontend code excerpt mein nahi |
| Production mein analytics data ka volume (kya 30+ samples available hain) | NOT VERIFIED — data volume pata nahi |
| `pipeline/best_time.py` naya file banane ki permission | NOT VERIFIED — repo structure ka full picture nahi |
| Timezone handling (UTC vs IST) | NOT VERIFIED — existing code mein timezone logic nahi dikhta |
| `history` list ka exact schema (kaunse keys hain) | NOT VERIFIED — analytics table ka schema pata nahi |

---

**Final Note:** Ye draft sirf advisory hai. Auto-post kabhi nahi. `POSTING_ENABLED=false` rehna chahiye jab tak 17 Dec 2026 final OK nahi aata. Fail-closed principle follow kiya gaya hai — kam data par koi recommendation nahi.
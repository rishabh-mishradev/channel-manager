# Mercury draft — ANALYTICS-THRESHOLD-CALIBRATION — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Analytics winner/flop threshold uncalibrated hain. Asal data se threshold seekhne ka draft: kam data par daava nahi, null metric kabhi 0 nahi, channel alag, dheere badlav.

---

# Channel Manager — Analytics Threshold Calibration Draft

**Channels:** SnapBakchod → `snap`, RamTech Labs → `ramtech`, FrameWala → `editing`  
**Posting:** DISABLED (`POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17`)  
**Scope:** Sirf analytics threshold learning. Secret nahi, card/bill nahi, phone/laptop storage nahi.

---

## 1) Jad ki wajah — saboot ke saath

**Problem:** Winner/flop threshold **uncalibrated** hain — hardcoded numbers use ho rahe hain, kisi asal data se nahi aaye.

**Saboot:**
- `_stats` aur `_safe_mean` exist karte hain lekin **kabhi threshold nikalne ke liye use nahi hote** — sirf define hain
- `MIN_SAMPLE = 6` define hai lekin **koi check nahi** ki sample itna bada hai ya nahi
- `CHANNELS` alag hain lekin threshold sabke liye **same** hai
- `STALE_AFTER_HOURS = 48.0` hai lekin **stale data filter nahi hota**
- `METRIC_DICTIONARY` mein `views` aur `reach` alag note ke saath hain lekin **code mein kabhi alag treat nahi hote**

**Nateeja:** Ek video jo SnapBakchod ke liye winner hai, RamTech Labs ke liye flop ho sakta hai. Galat decisions, galat content strategy.

---

## 2) Code badlav ka saaf sketch

```python
# pipeline/analytics_learning.py (Phase 8 addition)
# Sirf existing helpers use honge: normalize_snapshot, _stats, _safe_mean, _normalize_confidence

def calibrate_channel_thresholds(snapshots, channel):
    """Per-channel winner/flop threshold seekho asal data se."""
    results = {}
    for metric in METRICS:
        values = []
        for snap in snapshots:
            # sirf is channel ke snapshots
            if snap["channel"] != channel:
                continue
            # stale data hatao
            if snap["stale"] or (snap["age_hours"] is not None
                                 and snap["age_hours"] > STALE_AFTER_HOURS):
                continue
            v = snap["metrics"].get(metric)
            if v is None:
                continue  # null metric kabhi 0 nahi
            values.append(v)

        n = len(values)
        if n < MIN_SAMPLE:
            # chhota sample = daava nahi
            results[metric] = {"threshold": None, "confidence": "low", "n": n}
            continue

        stats = _stats(values)
        threshold = stats["median"]  # median as base threshold
        confidence = _normalize_confidence("ok" if n >= 30 else "low")
        results[metric] = {"threshold": threshold, "confidence": confidence, "n": n}

    return results
```

**Key decisions:**
- `normalize_snapshot` se clean data aayega (missing=None, 0 bacha)
- `_stats` se median — overflow-safe mean bhi available hai
- `_normalize_confidence` — sirf `"ok"`/`"low"` allowed
- `MIN_SAMPLE` guard — n < 6 par **koi daava nahi**
- Har channel ka **alag** threshold (`CHANNELS` loop se call hoga)
- `publishing_permission` **hamesha False** — experiment `IDEA_ONLY` hai

---

## 3) Test list

| # | Test | Expected |
|---|------|----------|
| 1 | n < 6 sample | `threshold=None`, `confidence="low"` |
| 2 | Stale snapshot (age > 48h) | excluded from values |
| 3 | Metric=None row | skipped — 0 nahi banta |
| 4 | Asal 0 value | 0 preserve hota hai, skip nahi |
| 5 | `views` vs `reach` | alag metrics, kabhi mix nahi |
| 6 | Do channels ka data | alag thresholds milte hain |
| 7 | Confidence input `"OK"`/`"ok"` | `"ok"` normalize |
| 8 | Confidence invalid (e.g. `"high"`) | `"low"` fallback |
| 9 | Secret pattern in title | `_redact_secrets` se redacted |
| 10 | Non-dict row | `ok=False`, problems list |
| 11 | `_num` with bool | rejected (`"bool number nahi"`) |
| 12 | `_num` count > MAX_COUNT | rejected |
| 13 | Percent > 100 | rejected |
| 14 | `_parse_time` naive datetime | UTC assume |

---

## 4) Behaviour badlav — owner ko batane layak

1. **Thresholds ab dynamic hain** — har channel ka apna winner/flop threshold, asal data se seekha hua. Hardcoded numbers hatenge.
2. **Chhote sample par koi daava nahi** — n < 6 par threshold `None`, confidence `"low"`. Owner ko clear hoga ki data abhi kaafi nahi.
3. **Stale data ignore** — 48 ghante purana data threshold calculation mein count nahi hoga.
4. **Null metric kabhi 0 nahi** — missing values skip hongi, 0 nahi banengi. Ye rule ab enforce hoga.
5. **`publishing_permission` hamesha False** — yeh sirf experiment hai (`IDEA_ONLY`), koi auto-publish nahi hoga.
6. **Views vs reach alag** — kabhi interchange nahi hoga, kyunki `METRIC_DICTIONARY` mein alag definition hai.
7. **Confidence reporting** — har threshold ke saath `"ok"`/`"low"` confidence aayega, taaki owner ko pata chale kitna bharosa karna hai.

---

## 5) NOT VERIFIED — sachha

- Yeh draft **production data par verify nahi hua** — sirf design proposal hai
- **Median-as-threshold** approach statistically validated nahi hai — percentile method (p75/p25) better ho sakta hai, lekin uske liye naye functions chahiye honge
- **Confidence threshold (30)** arbitrary hai — asal data se tune karna hoga
- `calibrate_channel_thresholds` function **abhi exist nahi karta** — yeh proposal hai, code likhna baaki hai
- **Har channel ka minimum viable sample size** unknown hai — `MIN_SAMPLE=6` shayad kaafi na ho
- `normalize_snapshot` ka code provided snippet mein **adhura** hai — poora implementation verify karna hoga

---

**Status:** DRAFT — review pending. Posting disabled rahegi jab tak `POSTING_NOT_BEFORE=2026-12-17` nahi aata.

# MERCURY RETENTION-CURVE-LEARNING — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Draft: Retention Curve Ingest + Drop-Point Decision

**Context:** Posting band hai (`POSTING_ENABLED=false`). Ye sirf draft hai, asal code apply nahi hoga. Fail-closed: missing data = null, kabhi 0 nahi.

---

## 1) Gap Saboot (file:line)

- `pipeline/analytics_learning.py:320-321`:  
  `ret = _stats([m["retention"] for m in ms])` — sirf aggregate percentage leta hai, curve nahi.
- `pipeline/analytics_learning.py:322-323`:  
  `if ret["median"] is not None and ret["median"] < 40:` — trigger sirf median percentage par hai.  
  Fix "pehle 2 second hook majboot, pacing tez" generic hai, koi second-specific data use nahi hota.

**Result:** System ko pata nahi ki log *kis second* par gaye. Isliye hook vs pacing ka faisla data-driven nahi hai.

---

## 2) Design

### Ingest
- `_post_metrics(p)` ke return dict `m` me ek naya key `retention_curve` add karo (list of `(second, retention_percent)`).
- Agar source data me curve nahi hai, `m["retention_curve"] = None` rakho. Kabhi `0` ya `[]` default mat karo.

### Drop-Point Calculation
- Naya helper `_find_drop_point(curve)`:
  - Agar `curve` hai `None` ya empty → return `None`.
  - Pehla point baseline lo. Jahan se retention 30% se zyada gire (relative to previous point), wahi drop-point hai.
  - Agar koi significant drop nahi → return `None`.

### Decision Logic (agla hook/pacing)
- `drop_point_median` = median of all non-`None` drop-points.
- Agar `drop_point_median <= 2` → `retention_hook_low` (hook issue).
- Agar `2 < drop_point_median <= 10` → `retention_pacing_low` (pacing issue).
- Agar `drop_point_median > 10` → `retention_value_block_low` (value block issue).
- Agar `drop_point_median` is `None` (ya to koi valid curve nahi) → koi curve-based weakness add mat karo. Existing percentage-based check (`retention_low`) waisa hi chalta rahega.

### Fail-Closed
- Missing curve → `None` → skip. Gate dheela nahi hota.
- Naya code `_EXPERIMENT` me add karna hoga, lekin ye draft sirf detection logic ka hai; experiment mapping baad me.

---

## 3) Code Patch Proposal (asal signature se)

```python
# pipeline/analytics_learning.py:315-360 (modified)

def _find_drop_point(curve):
    """Return first second where retention drops >30% from previous point."""
    if not curve:  # None ya empty
        return None
    prev = curve[0][1]
    for sec, val in curve[1:]:
        if val < prev * 0.7:  # 30% drop
            return sec
        prev = val
    return None

# ... existing code ...

    ret = _stats([m["retention"] for m in ms])
    if ret["median"] is not None and ret["median"] < 40:
        add("retention_low", ret, "pehle 2 second hook majboot, pacing tez")

    # NEW: Retention curve drop-point logic
    drop_points = []
    for m in ms:
        curve = m.get("retention_curve")  # None agar missing
        dp = _find_drop_point(curve) if curve is not None else None
        if dp is not None:
            drop_points.append(dp)

    if drop_points:
        dp_stats = _stats(drop_points)
        dp_median = dp_stats["median"]
        if dp_median is not None and dp_median <= 2:
            add("retention_hook_low",
                {"n": dp_stats["n"], "drop_point_median": dp_median},
                "sirf pehle 2 second ka hook badlo")
        elif dp_median is not None and dp_median <= 10:
            add("retention_pacing_low",
                {"n": dp_stats["n"], "drop_point_median": dp_median},
                "pacing slow karo, middle me value do")
        elif dp_median is not None:
            add("retention_value_block_low",
                {"n": dp_stats["n"], "drop_point_median": dp_median},
                "sirf ek save-worthy block jodo")
    # Agar drop_points empty hai -> kuch nahi hota (fail-closed)
```

**Note:** `_EXPERIMENT` dict me in naye codes (`retention_hook_low`, etc.) ko add karna hoga, lekin wo is draft ke scope me nahi hai (sirf detection logic).

---

## 4) Tests (kam se kam 8, negative case samet)

| # | Input Curve | Expected Output |
|---|---|---|
| 1 | `[(0,100), (1,60), (2,50)]` | `retention_hook_low` (drop at 1s, <=2) |
| 2 | `[(0,100), (1,95), (5,60)]` | `retention_pacing_low` (drop at 5s, 2<dp<=10) |
| 3 | `[(0,100), (1,98), (15,70)]` | `retention_value_block_low` (drop at 15s, >10) |
| 4 | `None` (missing) | No curve-based weakness. Existing `retention_low` check still runs if median <40. |
| 5 | `[]` (empty) | Same as None, no crash, no weakness added. |
| 6 | `[(0,100), (1,99), (2,98), (3,97)]` | No drop >30%, `dp` None, no curve-based weakness. |
| 7 | `[(0,100), (2,60)]` | `retention_hook_low` (boundary: exactly 2s) |
| 8 | `[(0,100), (10,65)]` | `retention_pacing_low` (boundary: exactly 10s) |
| 9 | Mixed: `[None, [(0,100),(3,50)], [(0,100),(1,40)]]` | Only valid curves considered. Median of [3,1] = 2 → `retention_hook_low`. |
| 10 | `[(0,100), (1,100), (2,100)]` | No drop, `dp` None, no weakness. |

---

## 5) NOT VERIFIED List

- **Source of `retention_curve`:** `_post_metrics(p)` ka exact return schema nahi pata. Ye maan rahe hain ki `p` me curve data hai, lekin extraction logic NOT VERIFIED.
- **Drop threshold (30%):** Ye assumption hai. Asal threshold analytics team se confirm karna hoga.
- **`_stats` behavior on list of ints:** Signature nahi dikhi, lekin existing code me `views` ke liye use hota hai, so likely works. Still, NOT VERIFIED.
- **`_EXPERIMENT` mapping:** Naye codes (`retention_hook_low`, etc.) ko `_EXPERIMENT` dict me add karna hoga. Ye draft sirf detection logic ka hai, mapping NOT VERIFIED.
- **Integration with existing `retention_low`:** Agar dono trigger hote hain (percentage low + curve drop), to dono weaknesses add hongi. Ye desired behavior hai ya nahi, confirm karna hoga.
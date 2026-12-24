# Mercury review — uncovered modules (15 Dec 2026, 01:45 IST jaanch)

Mercury total 17,745 token. Review only — kuch apply/post nahi hua, posting taale band.

## Muse verification (code + callers mein jaancha)
- effect_recipe record_snapshot/category_scores unguarded numeric: sach, par asal caller generation_jobs:867 try/except-pass mein hai aur metrics post dict se aate hain — crash nahi, snapshot chup-chaap khoyega jabki append_history pehle ho chuka hoga (history/snapshot mismatch). Mercury ka High zyada hai.
- framewala_variety pick_next fallback: unique flag imaandaar hai aur STYLES mein effect/song_mood/label/reference pehle se hain, isliye reel_factory crash nahi karega. Mercury se chooka asal nuksan: fallback mein recipe key nahi banti, toh generation_jobs variety.get('recipe') par history append hi nahi karega — wahi combo dobara aa sakta hai.
- human_ratio ratio e['date'] KeyError + _day ValueError: sach, aur checklist_ops:38 caller bina guard ke hai — ek kharab entry poora publish-ready plan gira degi. Yeh is batch ka sabse asal point hai.
- thumbnail_engine render_thumbnail: pipeline mein koi caller nahi (sirf thumbnail_html checklist_ops mein chalta hai) — dead code, severity kam.
- real_photo_rules clean: Mercury se sahmat.

---

## Pipeline Module Review — Real Bugs Only

Modules examined: `effect_recipe.py`, `framewala_variety.py`, `human_ratio.py`, `real_photo_rules.py`, `thumbnail_engine.py`.  
Scope: crashes on malformed/empty input, silent wrong output, state/history mismatch, unguarded numeric parsing, fallback that hides failure.

---

### 1. `pipeline/effect_recipe.py`

**Finding 1 — unguarded numeric parsing in `record_snapshot`**
- **Function:** `record_snapshot(state, recipe, metrics)`
- **Trigger input:** `metrics={"views": "abc"}` → `int("abc")` raises `ValueError`.  
  `metrics=None` → `metrics.get` raises `AttributeError`.  
  Also `metrics={"retention": "fast"}` → `float("fast")` raises `ValueError`.
- **Issue:** The code blindly calls `int(metrics.get(...) or 0)` and `float(...)` without catching `ValueError`/`TypeError` or checking `metrics` is a dict. Any non‑numeric string, `None`, or missing keys will crash the module.
- **Severity:** High — production crash on malformed metric data.

**Finding 2 — unguarded numeric arithmetic in `category_scores`**
- **Function:** `category_scores(snapshots)`
- **Trigger input:** `snapshots=[{"category":"x","views":"abc"}]` → `a[0] += s.get("views",0) + 10 * s.get("shares",0)` attempts `"abc" + 10 * ...` → `TypeError`.  
  Even a string like `"100"` for `views` would cause `int + str` → `TypeError`.
- **Issue:** `s.get("views",0)` and `s.get("shares",0)` are used directly in numeric operations without converting to `int`/`float` or verifying types.
- **Severity:** High — crash if snapshot records have malformed numeric fields.

---

### 2. `pipeline/framewala_variety.py`

**Finding 3 — fallback hides failure in `pick_next`**
- **Function:** `pick_next(history=None, seed="")`
- **Trigger input:** Any call where `effect_recipe.pick_recipe()` raises an exception (e.g., `RuntimeError` when all 10 000 candidate combos are banned, or any unexpected error). The `except Exception:` block catches it and silently substitutes a locally‑computed `combo_key`.
- **Issue:** This fallback masks the underlying problem (e.g., cooldown exhaustion, history corruption) and can produce a duplicate combination even though the module’s contract promises uniqueness. The `unique` flag will be `False`, but the function still returns the pick, defeating the “har reel unique” requirement.
- **Severity:** High — silent wrong output and error masking.

---

### 3. `pipeline/human_ratio.py`

**Finding 4 — unguarded date parsing in `_day`**
- **Function:** `_day(d)`
- **Trigger input:** `d="2025-13-45"` or `d="not-a-date"` → `date.fromisoformat` raises `ValueError`.
- **Issue:** No try/except or validation before parsing. Malformed date strings from input data crash the program.
- **Severity:** Medium — crash on invalid date strings.

**Finding 5 — unguarded dict access in `ratio`**
- **Function:** `ratio(entries, channel, days=14, today=None)`
- **Trigger input:** An entry lacking the `date` key, e.g., `entries=[{"channel":"x","kinds":["face"]}]` → `e["date"]` raises `KeyError`.  
  Or an entry with malformed date (see Finding 4) → `ValueError`.
- **Issue:** The code accesses `e["date"]` directly and passes it to `_day` without checking existence or format.
- **Severity:** High — any incomplete or malformed history record crashes the ratio calculation.

**Finding 6 — unguarded JSON load in `HumanLog.__init__`**
- **Function:** `HumanLog.__init__(self, path)`
- **Trigger input:** `path` points to a file containing invalid JSON (e.g., `not json`). `json.load(f)` raises `JSONDecodeError` and is not caught.
- **Issue:** Corrupted or human‑edited history file will crash instantiation, blocking all subsequent operations.
- **Severity:** Medium — crash on a bad configuration file.

---

### 4. `pipeline/thumbnail_engine.py`

**Finding 7 — crash on `None` title in `render_thumbnail`**
- **Function:** `render_thumbnail(title, channel, out_png, variant="A", bg_image=None)`
- **Trigger input:** `title=None` → `title.split("\n")` raises `AttributeError`.  
  Also `thumbnail_html` would fail earlier with `html.escape(None)` → `TypeError`.
- **Issue:** The function assumes `title` is always a non‑empty string; no guard for `None` or non‑string input.
- **Severity:** Medium — crash if the caller passes `None` or a non‑string title.

**Finding 8 — unguarded image file open in `render_thumbnail`**
- **Function:** `render_thumbnail`
- **Trigger input:** `bg_image="nonexistent.png"` (variant `"C"`) → `Image.open` raises `FileNotFoundError`.
- **Issue:** No handling for missing/inaccessible image files; any bad path crashes the function.
- **Severity:** Medium — crash on an invalid background-image file.

---

### 5. `pipeline/real_photo_rules.py`

**No real bugs found in scope.**  
- Inputs are sanitised with `str(text or "")` and empty scene raises an intentional `ValueError`.  
- Regex and string matching are safe; no unguarded numeric operations, no hidden fallbacks, no state mismatches.  
- Module is **clean** with respect to the listed categories.

---

### Summary of Findings

| # | File | Function | Trigger | Severity |
|---|------|----------|---------|----------|
| 1 | `effect_recipe.py` | `record_snapshot` | `metrics={"views":"abc"}` / `metrics=None` | High |
| 2 | `effect_recipe.py` | `category_scores` | `snapshots=[{"category":"x","views":"abc"}]` | High |
| 3 | `framewala_variety.py` | `pick_next` | Any exception from `effect_recipe.pick_recipe` | High |
| 4 | `human_ratio.py` | `_day` | `d="2025-13-45"` | Medium |
| 5 | `human_ratio.py` | `ratio` | Entry missing `date` key | High |
| 6 | `human_ratio.py` | `HumanLog.__init__` | Invalid JSON file | Medium |
| 7 | `thumbnail_engine.py` | `render_thumbnail` | `title=None` | Medium |
| 8 | `thumbnail_engine.py` | `render_thumbnail` | `bg_image="nonexistent.png"` | Medium |

---

### Additional Notes

- No state/history mismatch bugs were confirmed in any module.
- The fallback in `pick_next` is the only instance of failure‑hiding behaviour.
- `real_photo_rules.py` is the only module without any in‑scope defects.

Review is locked; no changes proposed.
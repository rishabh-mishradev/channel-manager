# Mercury Cycle52 — corrected v12 photo_post DRAFT (16 Dec 2026 ~03:38 IST, progress-check run ne bheja)

> Cycle51 (03:32 IST) ke baad 5-min progress check mein loop atka mila: code app.js 01:04 IST se untouched, drafts apply nahi hue. Is run ne Cycle51 ke Muse-verify flaws + asal repo facts dekar Mercury se v12 karwaya (low reasoning, 1,643 completion token, finish=stop). Draft hai, apply NAHI.
> Muse-verify: A/B sahi aakaar ke hain (absent-everywhere par key nahi judti, notes=[] array, "0".repeat(64)). C mein do chhoti kami: (1) existing is None absent-key aur present-None malformed ko ek karta hai — present-None par bhi nayi list banegi, malformed-skip niyam se alag; "photoPostSeenHashes" not in state jaanch chahiye. (2) novelty non-string (int/list) ho toh re.fullmatch crash karega — isinstance(novelty,str) pehle chahiye. D ke dono UNKNOWN imaandaar hain (photo file path, seen_hashes _run_image tak kaise pahunche) — yahi asal blocker hai, draft-loop se nahi, code padhkar tay hoga. Verdict NOT-READY sahi hai.
> Agla kadam (loop todna): _run_image ka pura flow padhkar photo path + seen_hashes source tay karo, phir A+B+C (upar ki 2 sudhaar ke saath) apply karke test chalao — ek aur corrected draft nahi.

---
## A. `app.js` — `migrate` (~line 443)

Inside the returned object literal, after `postingLedger`:

```js
photoPostSeenHashes: (() => {
  const raw = d.photoPostSeenHashes;
  if (!Array.isArray(raw)) return [];
  const seen = new Set();
  const out = [];
  for (const h of raw) {
    if (typeof h === "string" && /^[0-9a-f]{64}$/.test(h) && !seen.has(h)) {
      seen.add(h);
      out.push(h);
    }
  }
  return out.slice(-1000);
})(),
```

## B. `app.js` — `casRebase` (~line 1698)

Add `photoPostSeenHashes` to the skip list alongside `generation_jobs`/`generationQueue` and `postingLedger`/`publishLedger`.

After the merge loop, before `return result;`:

```js
const sides = [b0, l0, f0];
const hasPhotoSeen = sides.some(s => s && Object.prototype.hasOwnProperty.call(s, "photoPostSeenHashes"));
if (hasPhotoSeen) {
  const seen = new Set();
  const out = [];
  for (const side of sides) {
    const arr = side && side.photoPostSeenHashes;
    if (!Array.isArray(arr)) continue;
    for (const h of arr) {
      if (typeof h === "string" && /^[0-9a-f]{64}$/.test(h) && !seen.has(h)) {
        seen.add(h);
        out.push(h);
      }
    }
  }
  result.photoPostSeenHashes = out.slice(-1000);
}
```

If the key is absent in all three sides, it is not added to `result`.

## C. `pipeline/supabase_sync.py` — `apply_job_result` (~line 1843)

```python
import re

# inside apply_job_result
status = result.get("generation_status") or "blocked"
if status == "done":
    novelty = result.get("novelty_hash")
    if novelty is not None and re.fullmatch(r"[0-9a-f]{64}", novelty):
        existing = state.get("photoPostSeenHashes")
        if existing is None:
            state["photoPostSeenHashes"] = [novelty]
        elif isinstance(existing, list):
            if novelty not in existing:
                existing.append(novelty)
                state["photoPostSeenHashes"] = existing[-1000:]
        # else: malformed (not a list) — skip, never reset, add no keys
```

## D. `pipeline/generation_jobs.py` — `_run_image` (~line 534)

Facts verified:
- `item.get("image_prompt")`, `item.get("prompt")`, `item.get("topic")`, `item.get("title")`, `item.get('id')`, `item.get('channel')`.
- There is **no** `item["photo_path"]` field — do not use it.
- `render_photo_post` returns status `"ok"`/`"rejected"` and `novelty_hash`.
- Sibling import style: `import gen_images`, so use `import channel_formats`.

**UNKNOWN — generated photo file path:** not present in the verified facts. Must be checked in code before wiring (e.g., what `render_photo_post` returns or writes, or what `out_dir` contains).

**UNKNOWN — seen_hashes source:** `state` is not a parameter of `_run_image`. How persisted hashes reach it is not specified. Do not invent a parameter. Any signature change is a **PROPOSAL**, not a fact.

Proposed shape (marked as proposal, not implemented):

```python
# PROPOSAL only — signature change
def _run_image(item, out_dir, env, seen_hashes=None):
    ...
    import channel_formats
    ...
    # UNKNOWN: actual photo file path — must be checked in code
    # UNKNOWN: how seen_hashes is supplied — must be checked in code
```

## E. Tests

### JS

```js
const assert = require("assert");

// migrate
const d = { photoPostSeenHashes: ["0".repeat(64), "0".repeat(64), "g".repeat(64), "A".repeat(64)] };
const migrated = migrate(d);
assert.deepStrictEqual(migrated.photoPostSeenHashes, ["0".repeat(64)]);

// casRebase
const base = { postingLedger: {}, photoPostSeenHashes: ["0".repeat(64)] };
const local = { photoPostSeenHashes: ["1".repeat(64)] };
const fresh = { photoPostSeenHashes: ["2".repeat(64), "0".repeat(64)] };
const result = casRebase(base, local, fresh, []);
assert.deepStrictEqual(result.photoPostSeenHashes, [
  "0".repeat(64),
  "1".repeat(64),
  "2".repeat(64),
]);

// absent everywhere → key not added
const r2 = casRebase({}, {}, {}, []);
assert.strictEqual(Object.prototype.hasOwnProperty.call(r2, "photoPostSeenHashes"), false);
```

### Python

```python
import re

def test_apply_job_result_done_new_key():
    state = {}
    result = {"generation_status": "done", "novelty_hash": "a" * 64}
    apply_job_result(state, "job1", result)
    assert state["photoPostSeenHashes"] == ["a" * 64]

def test_apply_job_result_append_dedupe_cap():
    state = {"photoPostSeenHashes": ["b" * 64]}
    result = {"generation_status": "done", "novelty_hash": "b" * 64}
    apply_job_result(state, "job1", result)
    assert state["photoPostSeenHashes"] == ["b" * 64]

    result2 = {"generation_status": "done", "novelty_hash": "c" * 64}
    apply_job_result(state, "job2", result2)
    assert state["photoPostSeenHashes"] == ["b" * 64, "c" * 64]

def test_apply_job_result_uppercase_rejected():
    state = {}
    result = {"generation_status": "done", "novelty_hash": "A" * 64}
    apply_job_result(state, "job1", result)
    assert "photoPostSeenHashes" not in state

def test_apply_job_result_malformed_skipped():
    state = {"photoPostSeenHashes": "not-a-list"}
    result = {"generation_status": "done", "novelty_hash": "a" * 64}
    apply_job_result(state, "job1", result)
    assert state["photoPostSeenHashes"] == "not-a-list"

def test_apply_job_result_blocked_skipped():
    state = {}
    result = {"generation_status": "blocked", "novelty_hash": "a" * 64}
    apply_job_result(state, "job1", result)
    assert "photoPostSeenHashes" not in state
```

## Verdict

**NOT-READY-for-draft** — `_run_image` has two UNKNOWNs (generated photo file path; how persisted seen-hashes reach the function). These must be resolved in code before wiring; the other three sections are ready.
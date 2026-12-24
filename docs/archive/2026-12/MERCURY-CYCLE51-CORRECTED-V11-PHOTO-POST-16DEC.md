# Mercury Cycle51 — corrected v11 photo_post DRAFT (16 Dec 2026 ~03:31 IST)

> Muse ne Cycle50 ke flaws + asal repo facts (app.js migrate:443/505, casRebase:1698/1738-1741, pipeline/supabase_sync.py apply_job_result:1843/1855 dict result, pipeline/generation_jobs.py _run_image:534/_done:178/_blocked:143 sibling import, pipeline/channel_formats.py render_photo_post:455 status ok/rejected) dekar karwaya. Low reasoning, 2,158 completion token, finish=stop. Draft hai, apply NAHI. Mercury verdict NOT-READY-for-draft (seen_hashes source UNKNOWN) — sahi pakda.
> Muse-verify flaws (apply se pehle): (1) B mein "return {...fresh} mat badlo" kalpit hai — asal casRebase return result; hai, {...fresh} kahin nahi. Union block sahi jagah/aakaar ka hai par teeno taraf khaali hon toh result.photoPostSeenHashes=[] har baar jud jayega (key hamesha present — migrate ke saath theek ho sakta hai, faisla baaki). (2) C mein hex jaanch int(novelty,16) hai — uppercase hex bhi pass hoga, asal regex ^[0-9a-f]{64}$ se mel nahi; state["photoPostSeenHashes"] key absent ho toh seen=None, isinstance list false, append kabhi nahi hoga — pehli baar key banana gayab hai (malformed-skip aur absent-key alag rakhna hoga). (3) D mein item["photo_path"] kalpit field hai (generation_jobs mein photo_path item field ka saboot nahi; channel item.get('channel') asal hai line769/1035), KeyError risk; seen_hashes=None par render chalega par novelty gate sirf output_dir tak simit rahega — persistence loop band nahi hoga. (4) Tests: JS test mein "0"*64 Python syntax hai, JS mein NaN; casRebase(a,b,c,{}) mein notes asal mein array hai (notes.push), {} galat; test8 path pipeline/ prefix cwd-par-nirbhar hai.
> Sahi hisse: migrate d.photoPostSeenHashes + Set dedupe + slice(-1000) + non-list [], casRebase skip+union aakaar, apply dict access + done shart + malformed par reset nahi/kalpit key nahi, sibling import, render ok/rejected + _done extra novelty_hash aakaar, UNKNOWN imaandaari se likha.

---

**A. migrate snippet (app.js, line ~443/505)**

```javascript
// inside migrate(d) return literal, after existing keys like:
//   postingLedger: _objs(d.postingLedger),        // line 505
photoPostSeenHashes: Array.isArray(d.photoPostSeenHashes)
  ? [...new Set(d.photoPostSeenHashes.filter(h => /^[0-9a-f]{64}$/.test(h)))].slice(-1000)
  : [],
```

**B. casRebase snippet (app.js, line ~1698)**

In the loop that builds `result`, add `photoPostSeenHashes` to the skip list (alongside `postingLedger`/`publishLedger`). Then after the loop, in the same block where `mergePostingLedger` is called (~line 1738-1741), add:

```javascript
// union of seen hashes from all three sides
const seenUnion = [...new Set(
  [b0, l0, f0].flatMap(src => Array.isArray(src.photoPostSeenHashes)
    ? src.photoPostSeenHashes.filter(h => /^[0-9a-f]{64}$/.test(h))
    : [])
)].slice(-1000);
result.photoPostSeenHashes = seenUnion;
```

Do not alter the `return {...fresh}` logic.

**C. apply_job_result snippet (pipeline/supabase_sync.py, line ~1843)**

```python
status = result.get("generation_status")
if status == "done":
    novelty = result.get("novelty_hash")
    if novelty and isinstance(novelty, str) and len(novelty) == 64:
        try:
            int(novelty, 16)
        except ValueError:
            novelty = None
        if novelty:
            seen = state.get("photoPostSeenHashes")
            if isinstance(seen, list):
                if novelty not in seen:
                    seen.append(novelty)
                state["photoPostSeenHashes"] = seen[-1000:]
            # else: skip; do not reset, do not add extra keys
```

**D. _run_image photo_post branch (pipeline/generation_jobs.py, line ~534)**

```python
import channel_formats  # sibling import style

# inside _run_image, photo_post branch:
seen_hashes = None  # UNKNOWN: source not specified in facts; do not invent param
result = channel_formats.render_photo_post(
    photo_path=item["photo_path"],
    caption=item.get("caption", ""),
    channel=item["channel"],
    output_dir=out_dir,
    source_prompt=item.get("source_prompt"),
    seen_hashes=seen_hashes,
)
if result["status"] == "ok":
    return _done(
        path=result["output_path"],
        artifact=result["output_path"],
        extra={
            "novelty_hash": result.get("novelty_hash"),
            "contrast_ratio": result.get("contrast_ratio"),
        },
    )
else:  # "rejected"
    return _blocked(result.get("reason", "rejected"))
```

**E. Tests**

1. `test_migrate_photo_seen_hex64_filter` — assert `migrate({photoPostSeenHashes:["abc","0"*64,"xyz"]}).photoPostSeenHashes == ["0"*64]`
2. `test_migrate_photo_seen_nonlist_defaults_empty` — assert `migrate({photoPostSeenHashes:"nope"}).photoPostSeenHashes == []`
3. `test_casRebase_unions_seen_hashes` — assert `casRebase(a,b,c,{})["photoPostSeenHashes"]` contains union of all three sides' hashes, deduped, capped at 1000
4. `test_apply_job_result_appends_novelty` — assert `state["photoPostSeenHashes"]` gains the novelty hash after `apply_job_result(state, "j1", {"generation_status":"done","novelty_hash":"0"*64})`
5. `test_apply_job_result_skips_malformed_seen` — assert state unchanged when `state["photoPostSeenHashes"]` is a string (no reset, no new keys)
6. `test_render_photo_post_ok_shape` — assert `render_photo_post(...)["status"] == "ok"` and `"output_path" in result` (fixture photo chahiye)
7. `test_render_photo_post_rejected_shape` — assert `render_photo_post(...)["status"] == "rejected"` and `result["output_path"] is None` (fixture photo chahiye)
8. `test_generation_jobs_sibling_import` — assert `"import supabase_sync" in open("pipeline/generation_jobs.py").read()` and `"from pipeline import" not in open("pipeline/generation_jobs.py").read()`

**F. Verdict: NOT-READY-for-draft**

Remaining UNKNOWN:
- Source of `seen_hashes` inside `_run_image` (fact D says UNKNOWN — need explicit wiring from job item or state)
- Exact line numbers for insertion points in B (loop skip + union block) — verified by reading actual file
- `_done`/`_blocked` signature details beyond the shapes given (extra key safety confirmed as UNKNOWN)
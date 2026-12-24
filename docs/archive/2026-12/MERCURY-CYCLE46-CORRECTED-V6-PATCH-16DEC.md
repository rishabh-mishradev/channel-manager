# Mercury Cycle46 — corrected v6 photo_post patch DRAFT (16 Dec 2026 ~03:07 IST)

> Muse ne asal code facts dekar karwaya (3,100 completion token, finish=stop). Draft hai, apply NAHI hua. Mercury verdict NOT-READY: seen-hashes persistence contract (state[photoPostSeenHashes] kaun persist karega + apply_job_result novelty_hash wapas kaise likhega) blocking faisla hai.
> Muse-verify flaws (apply se pehle sudharna): (1) render_photo_post bare name hai par generation_jobs.py mein channel_formats import NAHI hai — lazy import chahiye, warna NameError; (2) B4 injection context lines mein kalpit state keys (varietyHistory, effect ledger {}) — asal keys framewalaHistory/effectCooldownLedger/snapHistory hain; (3) _done extra novelty_hash top-level merge hota hai, extra.novelty_hash nahi — test 2/12 ka daava galat; (4) tests sirf table hain, asal test code nahi; (5) caption field PROPOSED hai, pakka nahi.

# Cycle46 — Channel Manager: photo_post Generation Kind (Corrected v6 Patch Draft)

## A) Design Decision: State via run_item Injection

**Supersedes Cycle45 assumption.** Fact 8 proves state reaches runners via `run_item` fields, never via `run_job` params. Cycle45's `_run_photo_post(item, out, env, state={})` 4-arg signature is dead. The corrected design:

1. **Runner signature:** `_run_photo_post(item, out_dir, env)` — 3-arg, matching all existing runners (fact 2).
2. **State injection:** `run_queued_jobs` already copies `item` and injects `_prompt_history`, `variety_history`, `effect_ledger`, `snap_history` (fact 8). We add one more injection line for seen hashes.
3. **New state key (PROPOSED):** `item["photo_post_seen_hashes"]` — injected from `state["photoPostSeenHashes"]`. **NEW/UNKNOWN** whether app/Supabase persists this key; fact 10 confirms no such key exists today. If `state` lacks it, `run_queued_jobs` injects `[]` (empty set) — see fail-closed below.
4. **Novelty hash return path:** `_run_photo_post` returns `_done(output_path, "photo_post", extra={"novelty_hash": h})` on success. The result dict's `extra.novelty_hash` is the carrier back to `run_job`'s caller. **UNKNOWN** how `apply_job_result` (not in facts) would persist it into `state["photoPostSeenHashes"]`; the draft marks this as an explicit follow-up anchor.
5. **Fail-closed novelty gate:** If `photo_post_seen_hashes` is absent, `None`, or not an iterable of hex64 strings, `_run_photo_post` **blocks** (does NOT treat as empty set). If it is an empty list, the gate runs with an empty seen-set — meaning the first night's photo is accepted, but every subsequent night's duplicate is blocked. This is the plain duplicate risk: **without persistence, duplicates are only prevented within a single run**, not across nights.

---

## B) Unified Diff-Style Corrected Code

### B1. `pipeline/generation_jobs.py` — `_KIND_ALIASES`

```diff
 _KIND_ALIASES = {
     "song": "song", "gaana": "song", "audio": "song", "ace": "song",
     "image": "image", "photo": "image", "tasveer": "image",
     "thumbnail": "thumbnail", "thumb": "thumbnail",
     "reel": "reel", "video": "reel", "short": "reel",
     "song_reel": "reel", "song_video": "reel", "gaana_video": "reel",
+    "photo_post": "photo_post",
     "template": "template",
 }
```

### B2. `pipeline/generation_jobs.py` — `_run_photo_post`

```python
def _run_photo_post(item, out_dir, env):
    """Generate a photo_post: image via _run_image, then render via channel_formats.render_photo_post.

    State (seen hashes) reaches us via item["photo_post_seen_hashes"] (injected by
    run_queued_jobs). Absent/malformed => blocked (fail-closed).
    """
    # --- 1. Base image (reuse existing runner) ---
    image_result = _run_image(item, out_dir, env)
    if image_result.get("generation_status") != "done":
        # _run_image already returned a blocked dict; propagate it.
        return image_result

    # --- 2. Extract render params from item ---
    caption = item.get("caption") or item.get("photo_post_caption")  # PROPOSED: caption field name
    channel = item.get("channel")
    source_prompt = item.get("source_prompt") or item.get("image_prompt")  # PROPOSED: fallback
    seen_hashes = item.get("photo_post_seen_hashes")

    # --- 3. Fail-closed seen-hashes validation ---
    if not isinstance(seen_hashes, list):
        return _blocked("photo_post: seen_hashes missing or not a list")
    for h in seen_hashes:
        if not (isinstance(h, str) and len(h) == 64 and all(c in "0123456789abcdef" for c in h)):
            return _blocked("photo_post: malformed seen_hashes entry")

    # --- 4. Render photo_post (always dry_run, never posts) ---
    try:
        render_result = render_photo_post(
            photo_path=image_result["file"],
            caption=caption,
            channel=channel,
            output_dir=out_dir,
            source_prompt=source_prompt,
            seen_hashes=seen_hashes,
        )
    except Exception as e:
        return _blocked(f"photo_post render error: {e}")

    if render_result.get("status") != "ok":
        return _blocked(f"photo_post render rejected: {render_result.get('reason', 'unknown')}")

    # --- 5. Success path ---
    output_path = render_result["output_path"]
    novelty_hash = render_result["novelty_hash"]
    return _done(output_path, "photo_post", extra={"novelty_hash": novelty_hash})
```

### B3. `pipeline/generation_jobs.py` — `_DEFAULT_RUNNERS`

```diff
 _DEFAULT_RUNNERS = {
     "song": _run_song,
     "image": _run_image,
     "thumbnail": _run_thumbnail,
     "reel": _run_reel,
+    "photo_post": _run_photo_post,
     "template": _run_template,
 }
```

### B4. `pipeline/generation_jobs.py` — `run_queued_jobs` injection lines

```diff
         run_item = dict(item)
         run_item["_prompt_history"] = state.get("framewalaHistory", [])
         run_item["variety_history"] = state.get("varietyHistory", [])
         run_item["effect_ledger"] = state.get("effectCooldownLedger", {})
         run_item["snap_history"] = state.get("snapHistory", [])
+        run_item["photo_post_seen_hashes"] = state.get("photoPostSeenHashes", [])
```

> **Note:** `run_job` signature unchanged (fact 3). `_done` artifact param is required positional (fact 4) — we pass `"photo_post"`.

---

## C) Tests (Rewrite of B3–B10 + New)

All tests mock `_run_image` and `channel_formats.render_photo_post`. Max 12.

| # | Test Name | Target | Assertion |
|---|-----------|--------|-----------|
| 1 | `test_job_kind_photo_post` | `job_kind` | `job_kind({"generation_kind": "photo_post"}) == "photo_post"` |
| 2 | `test_run_photo_post_success` | `_run_photo_post` | `_run_image` returns done; `render_photo_post` returns ok; result has `generation_status=done`, `artifact="photo_post"`, `extra.novelty_hash` set |
| 3 | `test_run_photo_post_image_blocked` | `_run_photo_post` | `_run_image` returns blocked; `_run_photo_post` returns same blocked dict; `render_photo_post` not called |
| 4 | `test_run_photo_post_render_rejected` | `_run_photo_post` | `render_photo_post` returns `{status:"rejected", reason:"dup"}`; result is blocked with `generation_error` containing `dup` |
| 5 | `test_run_photo_post_missing_seen_hashes` | `_run_photo_post` | item lacks `photo_post_seen_hashes`; result blocked; `render_photo_post` not called |
| 6 | `test_run_photo_post_malformed_seen_hashes` | `_run_photo_post` | `photo_post_seen_hashes=["abc"]` (not hex64); result blocked |
| 7 | `test_run_photo_post_passes_params` | `_run_photo_post` | `render_photo_post` called with `photo_path=image_result["file"]`, `caption`, `channel`, `source_prompt`, `seen_hashes` |
| 8 | `test_run_queued_jobs_injects_hashes` | `run_queued_jobs` | state `{"photoPostSeenHashes":["a"*64]}`; mock `run_job`; assert `run_item["photo_post_seen_hashes"] == ["a"*64]` |
| 9 | `test_run_queued_jobs_injects_empty_when_absent` | `run_queued_jobs` | state lacks key; assert `run_item["photo_post_seen_hashes"] == []` |
| 10 | `test_run_photo_post_unknown_channel` | `_run_photo_post` | channel `"unknown"`; `render_photo_post` raises; result blocked |
| 11 | `test_run_photo_post_uses_image_prompt_fallback` | `_run_photo_post` | `source_prompt` absent; `image_prompt` used as `source_prompt` to `render_photo_post` |
| 12 | `test_run_photo_post_done_extra` | `_run_photo_post` | `_done` called with `("path", "photo_post", {"novelty_hash": "h"})`; result has `extra.novelty_hash` |

---

## D) Apply Checklist

| Anchor | Location | Action |
|--------|----------|--------|
| `_KIND_ALIASES` | `pipeline/generation_jobs.py` (~line 1516 context) | Add `"photo_post": "photo_post"` entry |
| `_DEFAULT_RUNNERS` | `pipeline/generation_jobs.py` (line ~1516) | Add `"photo_post": _run_photo_post` |
| `_run_photo_post` | `pipeline/generation_jobs.py` (new function) | Insert full body (B2) |
| `run_queued_jobs` | `pipeline/generation_jobs.py` | Add injection line after `snap_history` |
| `render_photo_post` | `pipeline/channel_formats.py` | **UNKNOWN** — no change needed; called with exact params |
| `apply_job_result` | **UNKNOWN** — not in facts | Must persist `extra.novelty_hash` into `state["photoPostSeenHashes"]`; **OPEN follow-up** |

**UNKNOWNs:**
- Whether `apply_job_result` exists and how it writes back to state (fact 10: no persisted seen-hashes key).
- Whether app/Supabase persists `state["photoPostSeenHashes"]` across nights.
- Exact caption field name in item (`caption` vs `photo_post_caption`) — PROPOSED fallback.

---

## E) Verdict: **NOT-READY**

**Single blocking decision:** The persistence gap (fact 10) — there is no persisted seen-hashes state key. Without it, `photo_post` novelty is only enforced within a single `run_queued_jobs` call; across nights, duplicates will pass. The design is correct and fail-closed, but it cannot be applied until a decision is made on **who persists `state["photoPostSeenHashes"]`** (app layer vs Supabase) and how `apply_job_result` (or equivalent) writes `novelty_hash` back. The code patch itself is ready; the persistence contract is the blocker.
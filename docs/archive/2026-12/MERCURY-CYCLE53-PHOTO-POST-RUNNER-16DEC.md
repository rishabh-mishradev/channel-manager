# Mercury Cycle53 — photo-post runner wiring draft (16 Dec 2026 ~03:48 IST)

> 03:45 IST 5-min check: Mercury 03:38 ke baad khaali tha; Cycle52 apply
> (03:42-44) ke baad agla kadam photo-post runner wiring Mercury ko diya.
> 8,194 tokens, finish=stop. Verdict Mercury ka: NOT-READY.
>
> Muse-verify kami (apply se pehle sudhaarni hain):
> 1. Caption kram title->topic->script galat disha hai: script lambi
>    hoti hai, caption mein nahi jani chahiye; pehle item["caption"]
>    jaisi saaf field tay karni hai, title fallback par faisla baaki.
> 2. seen_hashes malformed par fail-open [] Cycle52 ke fail-closed
>    pattern ke khilaf hai — malformed par blocked hona chahiye,
>    sirf absent par [].
> 3. run_job **kwargs saare runners ko seen_hashes bhejega — baaki
>    runners woh kwarg nahi lete, tootenge; sirf photo_post kind ko
>    bhejna hai ya item-copy inject karna hai.
> 4. Channel/caption validation _run_image (mehngi generation) ke
>    BAAD hai — pehle honi chahiye, warna key/credit barbaad.
> 5. Generic blocked wajah ("image_blocked"/"render_rejected") asal
>    generation_error/reason kho deti hai — asal wajah aage badhani hai.
> 6. channel_formats import generation_jobs mein abhi hai hi nahi
>    (grep khaali) — sibling import jodna padega.
> 7. UNKNOWN tay ho gaye asal code se: _done(path, artifact, extra=None)
>    hai, novelty_hash _DONE_PROTECTED_KEYS mein nahi hai isliye extra
>    se result mein jayega; CHANNEL_NAMES={snap, ramtech, editing...}.
> Agla kadam: in 6 sudhaaron ke saath apply + test, ek aur draft nahi.

---

## 1. Faisla: Naya kind `photo_post` jodna sahi hai

Naya kind `photo_post` jodna sahi hai kyunki ye `render_photo_post` ke liye alag runner aur clear separation deta hai. Image+format use karne par `_run_image` mein caption/seen_hashes ke liye branching karni padegi, jo existing image flow ko tod degi. `apply_job_result` ko novelty_hash chahiye jo sirf photo_post mein hai, isliye naya kind zaroori hai.

## 2. Caption source ka fail-closed niyam

- **Kram:** `title` → `topic` → `script` (kyunki `caption` field facts mein nahi hai).
- **Agar koi field exist kare lekin string na ho** → block `"caption_invalid"`.
- **Agar teeno field missing ya empty hain** → block `"caption_missing"`.
- **Title ko caption banana sahi hai** kyunki ye short aur descriptive hota hai, jabki topic/script lambi ho sakti hai. Isliye title pehle check hota hai.

## 3. `_run_photo_post` ka code

```python
def _run_photo_post(item, out_dir, env, seen_hashes=None):
    # Step 1: photo via _run_image
    img_result = _run_image(item, out_dir, env)
    if img_result.get("generation_status") != "done":
        # UNKNOWN: exact reason img_result se lena hai, abhi generic
        return _blocked("image_blocked")
    photo_path = img_result["file"]
    prompt = item.get("image_prompt") or item.get("prompt") or item.get("topic") or item.get("title")

    # Step 2: caption fail-closed
    caption = None
    for field in ["title", "topic", "script"]:
        val = item.get(field)
        if val is None:
            continue
        if not isinstance(val, str):
            return _blocked("caption_invalid")
        if val.strip():
            caption = val.strip()
            break
    if caption is None:
        return _blocked("caption_missing")

    # Step 3: channel validation (facts ke mutabiq doosre runners mein hota hai)
    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked("channel_invalid")

    # Step 4: render_photo_post
    render_result = channel_formats.render_photo_post(
        photo_path=photo_path,
        caption=caption,
        channel=channel,
        output_dir=out_dir,
        source_prompt=prompt,
        seen_hashes=seen_hashes
    )
    if render_result.get("status") != "ok":
        # UNKNOWN: exact reason render_result se lena hai, abhi generic
        return _blocked("render_rejected")

    output_path = render_result["output_path"]
    novelty_hash = render_result["novelty_hash"]
    basename = output_path.rsplit("/", 1)[-1]
    # UNKNOWN: _done ka exact signature, but extra mein novelty_hash zaroor
    return _done(output_path, basename, {"novelty_hash": novelty_hash})
```

## 4. seen_hashes state se runner tak pahunchana

- **Sabse chhota badlaav:** `run_job` mein `**kwargs` add karo, taaki baaki runners ka signature na toote.
- `run_queued_jobs` mein `state.get("photoPostSeenHashes")` extract karo. Agar absent ya malformed (list nahi) ho → **khaali list `[]`** use karo, kyunki state corruption se poora job block karna galat hai. Is case mein duplicate check fail ho sakta hai, jo acceptable hai.
- `run_job` seedha bulaya jaye (state nahi) toh `seen_hashes` default `None` rahega, aur `_run_photo_post` usse `render_photo_post` ko pass karega (jo None handle karega).

```python
def run_job(item, out_dir, env, runners, uploader, **kwargs):
    kind = job_kind(item)
    runner = runners.get(kind)
    if runner is None:
        return _blocked("unknown_kind")
    return runner(item, out_dir, env, **kwargs)

def run_queued_jobs(state, out_dir, env, runners, uploader, limit, on_status):
    seen_hashes = state.get("photoPostSeenHashes")
    if not isinstance(seen_hashes, list):
        seen_hashes = []  # fail-open: malformed/absent -> empty list
    # ... loop items, call:
    # run_job(item, out_dir, env, runners, uploader, seen_hashes=seen_hashes)
```

## 5. Tests ki list (12+)

| # | Test naam | Input | Expected |
|---|-----------|-------|----------|
| 1 | `test_kind_alias_photo_post` | `{"kind": "photo_post"}` | `job_kind` returns `"photo_post"` |
| 2 | `test_kind_alias_photo_post_hyphen` | `{"kind": "photo-post"}` | `job_kind` returns `"photo_post"` |
| 3 | `test_kind_unknown` | `{"kind": "foo"}` | `job_kind` returns `None` (blocked) |
| 4 | `test_caption_missing` | `{"title": "", "topic": "", "script": ""}` | `_blocked("caption_missing")` |
| 5 | `test_caption_invalid_type` | `{"title": ["x"]}` | `_blocked("caption_invalid")` |
| 6 | `test_channel_invalid` | `{"channel": "invalid", "title": "x"}` | `_blocked("channel_invalid")` |
| 7 | `test_image_blocked` | item without photo-quality key | `_blocked("image_blocked")` |
| 8 | `test_render_rejected` | `render_photo_post` returns `{"status": "rejected"}` | `_blocked("render_rejected")` |
| 9 | `test_duplicate_hash` | `seen_hashes` contains novelty_hash | `render_photo_post` returns rejected → `_blocked("render_rejected")` |
| 10 | `test_success_novelty_hash` | valid item + render ok | `_done` called with `extra={"novelty_hash": <64hex>}` |
| 11 | `test_seen_hashes_malformed` | `state["photoPostSeenHashes"] = "bad"` | runner uses `[]` (empty list) |
| 12 | `test_state_absent` | `state` missing key | runner uses `[]` |
| 13 | `test_run_job_direct_no_state` | `run_job` called without state | `seen_hashes` is `None`, no crash |

## 6. Verdict: **NOT-READY**

**Bache UNKNOWN:**
- `_done` aur `_blocked` ka exact signature (sirf naam diya hai, parameters nahi).
- `_run_image` ki asafalta par exact reason string (e.g., `"image_blocked"` vs kuch aur).
- `render_photo_post` ki asafalta par exact reason string (e.g., `"render_rejected"` vs `"duplicate"`).
- `supabase_sync.CHANNEL_NAMES` ka exact content (validation ke liye).
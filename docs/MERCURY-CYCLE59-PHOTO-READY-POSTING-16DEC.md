# Mercury Cycle59 — photo_post READY + posting_plans photo branch (16 Dec 2026 ~04:25 IST)

> Muse-verify: Mercury draft READY-for-apply tha par pseudo-code as-is nahi chalta tha (item/opener posting_plans mein hai hi nahi, post.media_url attribute access galat, destinations loop redesign ledger/publish_decision flow todta). Sudhaar karke apply: (1) supabase_sync.py apply_job_result READY shart mein photo_post juda — pehle photo done par post kabhi READY nahi hota tha (media_url sirf reel/song/template/"" par), thumbnail/image ab bhi READY nahi. (2) generation_jobs.py posting_plans: _is_photo = generation_kind/kind photo_post; YouTube branch blocked wajah ke saath (photo YT nahi jata), yt download skip; Instagram branch poster ig_photo override ya posting.ig_post_photo, gate band dry-run network zero, publish_decision/ledger/_recheck suraksha barkarar, reel raasta untouched. Test pipeline/tests/test_cycle59_photo_ready_posting_16dec.py 9/9 PASS + Cycle58 regression PASS. Live photo post NOT VERIFIED, post/push/deploy nahi, posting 17 Dec + final OK tak band.

Cycle59 Draft — photo_post chain

### (1) READY transition patch
File: `pipeline/supabase_sync.py` → `apply_job_result`, `container=="posts"`

Current condition (approx):
```python
and (
    result.video_url
    or result.audio_url
    or (result.media_url and _kind in ("reel", "song", "template", ""))
)
```

Patch:
```python
and (
    result.video_url
    or result.audio_url
    or (result.media_url and _kind in ("reel", "song", "template", "", "photo_post"))
)
```

Ya explicit:
```python
or (result.media_url and _kind == "photo_post")
```

Baaki shart unchanged:
- `status == "done"`
- `_proof_ok`
- `_kind not in ("thumbnail", "image")`
- `item.status in ("IDEA", "SCRIPT", "MAKING", "")`

Thumbnail/image ab bhi READY nahi honge.

---

### (2) `posting_plans` me photo_post branch

Pseudo-patch:
```python
kind = post.get("kind") or item.get("generation_kind")

for dest in channel_manifest.destinations(post)["destinations"]:
    if kind == "photo_post":
        if dest == "youtube":
            # block: "youtube_photo_not_supported" — koi upload nahi
            continue

        if dest == "instagram":
            ig_fn = poster.get("ig_photo", posting.ig_post_photo)
            res = ig_fn(
                channel=...,
                image_url=post.media_url,
                caption=post.caption or post.title,
                opener=opener,
                today=today,
                state=state,
            )
            # publish_decision / ledger attempting+persist / _recheck approval_valid
            # _is_success: error/dry_run=False; status posted/already-posted ya media_id=True
```

Reel branch ko mat chhedo — wahi rahega.

---

### (3) Tests

- Gate band dry-run: `photo_post` + gate closed → `ig_post_photo` returns `{"ok": True, "dry_run": True, ...}`; assert no network, plan dry_run.
- YT blocked: `photo_post` + youtube destination → no `yt_upload` call, reason logged.
- IG fake poster: `poster={"ig_photo": fake}` → fake called with `image_url`/`caption`; assert `publish_decision`/ledger/`_recheck` flow.
- Reel regression: existing reel tests pass unchanged.
- Thumbnail READY nahi: thumbnail/image job with `media_url` → READY false.

---

### (4) Verdict

**READY-for-apply (code-level).**

Wajah:
- `ig_post_photo` Cycle58 me apply+test ho chuka hai (12/12).
- Patch localized hai: ek condition `supabase_sync.py` me, ek branch `posting_plans` me.
- Tests cover gate band, YT block, fake poster, reel regression, thumbnail exclusion.

Note: live posting 17 Dec + Rishabh final OK tak band hai — sirf code apply/test karo, real post nahi.
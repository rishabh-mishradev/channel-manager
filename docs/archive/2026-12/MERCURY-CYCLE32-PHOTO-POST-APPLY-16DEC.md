# Cycle32 — Photo Post Wiring (Final Draft)

## 1. Confirmed Facts (test/code se)

| Fact | Source |
|---|---|
| `render_photo_post` ka koi production caller nahi | grep — sirf `test_apply_batch28_photo_teaser_15dec.py` mein calls |
| Channel values test mein: `"snap"`, `"snapbakchod"`, `"editing"` | test file — `"snapbakchod"` reject hota hai (invalid channel) |
| `seen_hashes` = caller ke persisted hashes | `channel_formats.py:357` comment |
| `seen_hashes` novelty_hash return se banta hai | test line 69–71 |
| `render_photo_post` hamesha `dry_run=True` | docstring confirmed — posting band, ye gate kabhi dheela nahi |

---

## 2. `_done` / `_run_image` Return Shape

**Status: UNKNOWN — pakka nahi bana sakta.**

Jo facts hain:
- `_run_image` success par `_done(path, os.path.basename(path), {"route": name})` call karta hai (draft se).
- `_done` ka exact return dict structure **kisi test ya code snippet mein nahi dikha** jo humein diya gaya hai.
- Test file (`test_apply_batch28_photo_teaser_15dec.py`) sirf `render_photo_post` ko test karta hai, `_run_image` ko nahi.

**Isliye:** `_done` ka return key UNKNOWN hai. Patch mein **defensive multi-key lookup** use karo (path/file_path/output_path sab check), aur koi bhi nahi mila → blocked. Ye guess nahi, fail-closed hai.

---

## 3. Apply-Ready Final Patch

```python
# generation_jobs.py (ya jahan main flow hai — exact location UNKNOWN)
# ============================================================

def _handle_photo_post_flow(item, out_dir, env, seen_hashes):
    """Photo post generation flow: _run_image → render_photo_post.
    Sirf job_kind(item) == "image" par call hoga.
    Fail-closed: koi bhi step fail → blocked/rejected propagate.
    render_photo_post hamesha dry_run=True — posting band, ye gate kabhi dheela nahi.
    """
    # Gate 0: job_kind check (defensive — caller bhi check karega)
    if job_kind(item) != "image":
        return _blocked(f"job_kind={job_kind(item)} image nahi hai")

    # Step 1: Image generate karo
    img_result = _run_image(item, out_dir, env)
    if img_result.get("status") != "done":
        return img_result  # fail-closed: blocked propagate

    # Step 2: Path nikalo — UNKNOWN key, sab check karo
    photo_path = (img_result.get("path")
                  or img_result.get("file_path")
                  or img_result.get("output_path"))
    if not photo_path:
        return _blocked("_run_image done hua par path nahi mila")

    # Step 3: Caption + channel item se — fail-closed, guess nahi
    caption = item.get("caption")
    channel = item.get("channel")
    if not caption or not isinstance(caption, str):
        return _blocked("caption missing ya galat type")
    if not channel or not isinstance(channel, str):
        return _blocked("channel missing ya galat type")

    # Step 4: source_prompt — wahi prompt jo _run_image ne use kiya
    source_prompt = (item.get("image_prompt") or item.get("prompt")
                     or item.get("topic") or item.get("title") or "")

    # Step 5: Photo post render karo (hamesha dry_run=True)
    return render_photo_post(
        photo_path=photo_path,
        caption=caption,
        channel=channel,
        output_dir=out_dir,
        source_prompt=source_prompt,
        seen_hashes=seen_hashes,
        dry_run=True  # HAMESHA True — posting band
    )


# Main flow integration (exact location UNKNOWN — caller side):
# ============================================================
# kind = job_kind(item)
# if kind == "image":
#     seen_hashes = _load_persisted_hashes()  # UNKNOWN source — DB/cache
#     result = _handle_photo_post_flow(item, out_dir, env, seen_hashes)
# elif kind == "song" or kind == "reel":
#     # existing song/reel flow
# elif kind == "thumbnail":
#     # _flux_bg flow
# elif kind == "template":
#     # template flow
# else:
#     # blocked
```

**Key design decisions:**
- `caption` / `channel` **item fields se** — missing ya galat type → blocked. Guess nahi.
- `seen_hashes` caller se aata hai (persisted source), handler khud load nahi karta — kyunki exact source UNKNOWN hai.
- `dry_run=True` **hardcoded** — ye gate kabhi dheela nahi hoga.
- `_done` ka path key UNKNOWN — multi-key lookup, sab fail → blocked.

---

## 4. Test Cases

```python
# test_photo_post_wiring.py

def test_photo_post_flow_success():
    """_run_image done → render_photo_post called with sahi args, dry_run=True"""
    item = {"id": "abc123", "caption": "Test caption",
            "image_prompt": "sunset", "channel": "snap"}
    out_dir = "/tmp/test_out"
    env = {"CLOUDFLARE_API_TOKEN": "x", "CLOUDFLARE_ACCOUNT_ID": "y"}
    seen_hashes = {"abc123hash"}  # persisted source se

    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/test_out/abc123.jpg"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            mock_render.return_value = {"status": "done",
                                        "path": "/tmp/test_out/abc123_post.jpg"}
            result = _handle_photo_post_flow(item, out_dir, env, seen_hashes)
            mock_render.assert_called_once_with(
                photo_path="/tmp/test_out/abc123.jpg",
                caption="Test caption",
                channel="snap",
                output_dir=out_dir,
                source_prompt="sunset",
                seen_hashes=seen_hashes,
                dry_run=True
            )
            assert result["status"] == "done"


def test_photo_post_flow_duplicate_hash_rejected():
    """Duplicate novelty_hash → render_photo_post rejects (seen_hashes mein already hai)"""
    item = {"id": "abc123", "caption": "Test", "channel": "snap"}
    seen_hashes = {"existing_hash_123"}
    # render_photo_post ko mock karke reject simulate karo
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/x.jpg"}):
        with patch("channel_formats.render_photo_post",
                   return_value={"status": "rejected",
                                 "error": "duplicate novelty hash"}):
            result = _handle_photo_post_flow(item, "/tmp/out", {}, seen_hashes)
            assert result["status"] == "rejected"


def test_photo_post_flow_caption_missing_blocked():
    """Caption missing → blocked, render_photo_post call NAHI"""
    item = {"id": "abc123", "channel": "snap"}  # no caption
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/x.jpg"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            result = _handle_photo_post_flow(item, "/tmp/out", {}, set())
            mock_render.assert_not_called()
            assert result["status"] == "blocked"


def test_photo_post_flow_channel_missing_blocked():
    """Channel missing → blocked, render_photo_post call NAHI"""
    item = {"id": "abc123", "caption": "Test"}  # no channel
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/x.jpg"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            result = _handle_photo_post_flow(item, "/tmp/out", {}, set())
            mock_render.assert_not_called()
            assert result["status"] == "blocked"


def test_photo_post_flow_channel_invalid_blocked():
    """Invalid channel (e.g. 'snapbakchod') → render_photo_post rejects"""
    item = {"id": "abc123", "caption": "Test", "channel": "snapbakchod"}
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/x.jpg"}):
        with patch("channel_formats.render_photo_post",
                   return_value={"status": "rejected",
                                 "error": "invalid channel"}):
            result = _handle_photo_post_flow(item, "/tmp/out", {}, set())
            assert result["status"] == "rejected"


def test_photo_post_flow_dry_run_always_true():
    """dry_run hamesha True — kabhi False nahi ho sakta"""
    item = {"id": "abc123", "caption": "Test", "channel": "snap"}
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/x.jpg"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            mock_render.return_value = {"status": "done"}
            _handle_photo_post_flow(item, "/tmp/out", {}, set())
            call_kwargs = mock_render.call_args.kwargs
            assert call_kwargs["dry_run"] is True


def test_photo_post_flow_blocked_image():
    """_run_image blocked → render_photo_post call NAHI"""
    item = {"id": "abc123", "caption": "Test", "channel": "snap"}
    with patch("generation_jobs._run_image",
               return_value={"status": "blocked",
                             "error": "photo-quality image key nahi hai"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            result = _handle_photo_post_flow(item, "/tmp/out", {}, set())
            mock_render.assert_not_called()
            assert result["status"] == "blocked"


def test_photo_post_flow_missing_path_blocked():
    """_run_image done par path missing → blocked"""
    item = {"id": "abc123", "caption": "Test", "channel": "snap"}
    with patch("generation_jobs._run_image",
               return_value={"status": "done"}):  # no path key
        with patch("channel_formats.render_photo_post") as mock_render:
            result = _handle_photo_post_flow(item, "/tmp/out", {}, set())
            mock_render.assert_not_called()
            assert result["status"] == "blocked"


def test_job_kind_image_mapping():
    """job_kind image/photo/tasveer → 'image'"""
    for raw in ("image", "photo", "tasveer"):
        item = {"generation_kind": raw}
        assert job_kind(item) == "image"


def test_job_kind_unknown_blocked():
    """Ajnabee kind → None (blocked)"""
    item = {"generation_kind": "alien_format"}
    assert job_kind(item) is None
```

---

## 5. UNKNOWN Items (invent nahi kiya)

| Item | Status | Note |
|---|---|---|
| `_done` ka exact return dict structure | **UNKNOWN** | Patch mein multi-key lookup (`path`/`file_path`/`output_path`), sab fail → blocked |
| `_blocked` ka exact return dict structure | **UNKNOWN** | Caller ke existing pattern se consistent maana gaya |
| `_photo_post_rejected` ka exact return dict structure | **UNKNOWN** | Test file mein `{"status": "rejected", "error": ...}` pattern dikhta hai, but pakka nahi |
| Main generation flow function ka naam/location | **UNKNOWN** | Caller-side integration snippet diya hai, exact jagah confirm karo |
| `seen_hashes` ka exact persistence source | **UNKNOWN** | `channel_formats.py:357` comment bolta hai "caller ke persisted hashes" — DB? cache? in-memory? Caller se parameter ke roop mein aata hai |
| `out_dir` ka exact value (per-job? global?) | **UNKNOWN** | Wahi `out_dir` jo `_run_image` ko gaya — caller decide karega |
| `gen_images.ROUTES` / `PHOTO_QUALITY_ROUTES` ka exact content | **UNKNOWN** | `gen_images` module ka code nahi dikha |
| Thumbnail flow (`_flux_bg`) ke baad bhi `render_photo_post` call hota hai? | **UNKNOWN** | Sirf `job_kind=="image"` par wiring ki hai — thumbnail alag flow hai |

---

## 6. Summary

- **Confirmed**: `render_photo_post` ka koi production caller nahi; channel values `"snap"`/`"editing"` valid, `"snapbakchod"` invalid; `seen_hashes` persisted source se; `dry_run=True` hamesha.
- **Patch**: `_handle_photo_post_flow` — `job_kind=="image"` gate, `_run_image` success → multi-key path lookup, caption/channel item se fail-closed, `seen_hashes` caller se, `dry_run=True` hardcoded.
- **Tests**: 10 test cases — success, duplicate hash reject, caption/channel missing blocked, invalid channel rejected, dry-run always true, blocked image, missing path, job_kind mapping.
- **UNKNOWN**: `_done` return structure, main flow location, `seen_hashes` exact source, `out_dir` semantics — sab clearly marked, koi jhootha daava nahi.
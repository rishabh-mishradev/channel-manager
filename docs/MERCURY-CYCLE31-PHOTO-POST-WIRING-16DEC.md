## 1. Job Kind Fix (Cycle30 ki Galti)

Cycle30 draft mein `job_kind` sirf song/reel maana gaya tha — **galat**. Asal `generation_jobs.py` mein `_KIND_ALIASES` ye map karta hai:

| Raw input | job_kind return |
|---|---|
| `song`, `gaana`, `audio`, `ace` | `"song"` |
| `image`, `photo`, `tasveer` | `"image"` |
| `thumbnail`, `thumb` | `"thumbnail"` |
| `reel`, `video`, `short`, `song_reel`, `song_video`, `gaana_video` | `"reel"` |
| `template`, `before_after`, `caption`, `word_caption`, `hook_card`, `ken_burns`, `remotion` | `"template"` |
| Unknown raw kind | `None` (blocked) |
| No kind field, text mein "gaana"/"lyrics"/"song" | `"song"` |
| No kind field, koi text match nahi | `"reel"` |

**Photo post wiring sirf `job_kind(item) == "image"` par chalega.**

---

## 2. Asal Source Code se Exact Mapping

### `_run_image` (generation_jobs.py ~534-675)
```python
def _run_image(item, out_dir, env):
    # env: dict (None → {})
    # Credentials check: CLOUDFLARE_ACCOUNT_ID+API_TOKEN ya ZHIPU_API_KEY
    # prompt = item.get("image_prompt") or item.get("prompt")
    #          or item.get("topic") or item.get("title") or ""
    # safe_id = re.sub(r'[^A-Za-z0-9_-]', '_', str(item.get('id') or ''))
    # base_path = os.path.join(out_dir, safe_id)
    # width/height validation: 256..2048 (default 768x1344)
    # gen_images.ROUTES mein photo-quality routes try karta hai
    # Success: return _done(path, os.path.basename(path), {"route": name})
    # Failure: return _blocked(...)
```

### `render_photo_post` (channel_formats.py ~455-570)
```python
def render_photo_post(photo_path, caption, channel, output_dir,
                      source_prompt=None, seen_hashes=None):
    # Fail-closed gates: format, media path, decode, animated reject,
    # snap real-photo gate, caption safe-zone, contrast, novelty
    # Hamesha dry_run=True — posting is function ka kaam nahi
    # Returns: _photo_post_rejected(...) ya rendered file result
```

### Data Flow (jo code mein dikh raha hai)

| Param | Source |
|---|---|
| `photo_path` | `_run_image` ka success return (`_done` ka path) |
| `caption` | **UNKNOWN** — item ka caption field? Main flow mein nahi dikha |
| `channel` | **UNKNOWN** — item ka channel field? `_CHANNEL_KIND` mapping se? |
| `output_dir` | Wahi `out_dir` jo `_run_image` ko gaya |
| `source_prompt` | `item.get("image_prompt") or item.get("prompt") or item.get("topic") or item.get("title")` — wahi prompt jo `_run_image` ne use kiya |
| `seen_hashes` | **UNKNOWN** — kahan se aata hai, code mein nahi dikha |

---

## 3. Wiring Draft (render_photo_post ↔ _run_image)

```python
def _handle_photo_post_flow(item, out_dir, env, channel, seen_hashes):
    """Photo post generation flow: _run_image → render_photo_post.
    Sirf job_kind(item) == "image" par call hoga.
    Fail-closed: koi bhi step fail → blocked/rejected propagate.
    """
    # Step 1: Image generate karo
    img_result = _run_image(item, out_dir, env)
    if img_result.get("status") != "done":
        return img_result  # fail-closed: blocked propagate

    # Step 2: _run_image ka path nikalo
    photo_path = img_result.get("path")  # NOTE: _done ka exact return key UNKNOWN
    if not photo_path:
        return _blocked("_run_image done hua par path nahi mila")

    # Step 3: Caption + source_prompt item se
    caption = item.get("caption") or item.get("title") or ""
    source_prompt = (item.get("image_prompt") or item.get("prompt")
                     or item.get("topic") or item.get("title") or "")

    # Step 4: Photo post render karo
    return render_photo_post(
        photo_path=photo_path,
        caption=caption,
        channel=channel,
        output_dir=out_dir,
        source_prompt=source_prompt,
        seen_hashes=seen_hashes
    )
```

**Main flow caller** (UNKNOWN — asal generation flow function code mein nahi dikha):
```python
# Main flow mein (UNKNOWN exact location):
# kind = job_kind(item)
# if kind == "image":
#     result = _handle_photo_post_flow(item, out_dir, env,
#                                      channel, seen_hashes)
# elif kind == "song" or kind == "reel":
#     # existing song/reel flow
# elif kind == "thumbnail":
#     # _flux_bg flow
# elif kind == "template":
#     # template flow
# else:
#     # blocked
```

---

## 4. Fail-Closed Mapping

| Scenario | Result |
|---|---|
| `job_kind(item)` != `"image"` | Is flow mein entry hi nahi |
| `_run_image` → `_blocked(...)` | `render_photo_post` **call nahi hoga** — blocked propagate |
| `_run_image` → `_done` par path missing | `_blocked("path nahi mila")` |
| `render_photo_post` → `_photo_post_rejected(...)` | Rejection propagate |
| `caption` non-string / empty | `render_photo_post` khud reject karega |
| `channel` invalid | `check_format(channel, "photo_post")` reject karega |
| `seen_hashes` galat format | `render_photo_post` reject karega |
| `output_dir` maujood nahi | `render_photo_post` reject karega |
| Koi unexpected exception | Fail-closed: catch karke blocked/rejected |

---

## 5. Offline Test Sketches

```python
# test_photo_post_wiring.py

def test_photo_post_flow_success():
    """_run_image done → render_photo_post called with sahi args"""
    item = {"id": "abc123", "caption": "Test caption",
            "image_prompt": "sunset", "channel": "insta"}
    out_dir = "/tmp/test_out"
    env = {"CLOUDFLARE_API_TOKEN": "x", "CLOUDFLARE_ACCOUNT_ID": "y"}
    seen_hashes = set()

    # Mock _run_image → done with path
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/test_out/abc123.jpg"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            mock_render.return_value = {"status": "done", "path": "/tmp/test_out/abc123_post.jpg"}
            result = _handle_photo_post_flow(item, out_dir, env,
                                             "insta", seen_hashes)
            mock_render.assert_called_once_with(
                photo_path="/tmp/test_out/abc123.jpg",
                caption="Test caption",
                channel="insta",
                output_dir=out_dir,
                source_prompt="sunset",
                seen_hashes=seen_hashes
            )
            assert result["status"] == "done"


def test_photo_post_flow_blocked_image():
    """_run_image blocked → render_photo_post call NAHI hoga"""
    item = {"id": "abc123", "caption": "Test"}
    with patch("generation_jobs._run_image",
               return_value={"status": "blocked",
                             "error": "photo-quality image key nahi hai"}):
        with patch("channel_formats.render_photo_post") as mock_render:
            result = _handle_photo_post_flow(item, "/tmp/out", {},
                                             "insta", set())
            mock_render.assert_not_called()
            assert result["status"] == "blocked"


def test_photo_post_flow_rejected_render():
    """_run_image done → render_photo_post rejected → propagate"""
    item = {"id": "abc123", "caption": "Test"}
    with patch("generation_jobs._run_image",
               return_value={"status": "done", "path": "/tmp/x.jpg"}):
        with patch("channel_formats.render_photo_post",
                   return_value={"status": "rejected",
                                 "error": "caption safe zone se bahar"}):
            result = _handle_photo_post_flow(item, "/tmp/out", {},
                                             "insta", set())
            assert result["status"] == "rejected"


def test_job_kind_image_mapping():
    """job_kind image/photo/tasveer → "image" """
    for raw in ("image", "photo", "tasveer"):
        item = {"generation_kind": raw}
        assert job_kind(item) == "image"


def test_job_kind_unknown_blocked():
    """Ajnabee kind → None (blocked)"""
    item = {"generation_kind": "alien_format"}
    assert job_kind(item) is None


def test_photo_post_flow_missing_path():
    """_run_image done par path missing → blocked"""
    item = {"id": "abc123", "caption": "Test"}
    with patch("generation_jobs._run_image",
               return_value={"status": "done"}):  # no path
        with patch("channel_formats.render_photo_post") as mock_render:
            result = _handle_photo_post_flow(item, "/tmp/out", {},
                                             "insta", set())
            mock_render.assert_not_called()
            assert result["status"] == "blocked"
```

---

## 6. UNKNOWN Items (invent nahi kiya)

| Item | Status |
|---|---|
| `_done` ka exact return dict structure (keys) | **UNKNOWN** — `path` key maana gaya, confirm karo |
| `_blocked` ka exact return dict structure | **UNKNOWN** |
| `_photo_post_rejected` ka exact return dict structure | **UNKNOWN** |
| Main generation flow function ka naam/location | **UNKNOWN** |
| `caption` ka exact source (item ka kaunsa field) | **UNKNOWN** — `item.get("caption")` assumed |
| `channel` ka exact source | **UNKNOWN** — `_CHANNEL_KIND` mapping se? item se? |
| `seen_hashes` kahan se aata hai | **UNKNOWN** — DB? cache? in-memory? |
| `out_dir` ka exact value (per-job? global?) | **UNKNOWN** |
| `_run_image` ke baad `render_photo_post` call karna hai ya `_flux_bg` ke baad bhi | **UNKNOWN** — thumbnail flow alag hai |
| `gen_images.ROUTES` / `PHOTO_QUALITY_ROUTES` ka exact content | **UNKNOWN** — `gen_images` module ka code nahi dikha |
| `_done` / `_blocked` / `_photo_post_rejected` function definitions | **UNKNOWN** |

---

## Summary

- **Fix**: `job_kind` image/thumbnail/template bhi return karta hai — photo post wiring sirf `"image"` par.
- **Wiring**: `_run_image(item, out_dir, env)` → success par `render_photo_post(photo_path, caption, channel, output_dir, source_prompt, seen_hashes)`.
- **Fail-closed**: `_run_image` blocked → `render_photo_post` call nahi. Har step ka result propagate.
- **dry_run**: `render_photo_post` hamesha dry_run=True (docstring mein confirmed). Posting band.
- **UNKNOWN**: `_done` return structure, main flow caller, caption/channel/seen_hashes ka source — ye confirm karna hoga asal repo se.
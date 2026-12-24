# Cycle33 Draft — Channel Manager (rishabh-mishradev/channel-manager)

> **Note:** Ye sirf draft hai, apply ka daava nahi. Jo facts code mein sabit hain wahi use hue hain; baaki `UNKNOWN` likha hai.

---

## 1. Cycle32 ki galtiyan (exact keys)

Cycle32 ne `_run_image` return mein galat keys maane. Asal code ye deta hai:

```python
# ASAL CODE (sahi):
_done(path, artifact, extra=None) -> {
    "generation_status": "done",
    "generation_error": "",
    "media_url": "",
    "file": path,
    "artifact": artifact,
    "bytes": size,
    **extra        # jaise {"route": name}
}

_blocked(wajah) -> {
    "generation_status": "blocked",
    "generation_error": wajah,
    "media_url": ""
}

_waiting(status, wajah) -> {
    "generation_status": status,   # quota wait state — done/blocked nahi
    ...
}
```

| Cycle32 (galat) | Asal code (sahi) | Natija |
|---|---|---|
| `"status": "done"` | `"generation_status": "done"` | key hi galat |
| `"path": ...` | `"file": path` | key galat |
| `"file_path": ...` | `"file": path` | key galat |
| `"output_path": ...` | `"file": path` | key galat |
| `"artifact"` missing | `"artifact": artifact` | zaroori key missing |
| `"generation_error"` missing | `"generation_error": ""` | zaroori key missing |
| `"media_url"` missing | `"media_url": ""` | zaroori key missing |
| `"bytes"` missing | `"bytes": size` | zaroori key missing |

**Rule:** `_run_image` success hamesha `_done(path, basename, {"route": name})` return karega — koi aur shape nahi.

---

## 2. render_photo_post wiring (fail-closed shart)

`run_job(item, out_dir, env=None, runners=None, uploader=None)` mein:

```python
kind = job_kind(item)              # image/photo/tasveer -> "image"
runner = runners.get(kind)         # _DEFAULT_RUNNERS se
result = runner(item, out_dir, env)
```

Har image job photo-post nahi hota (thumbnail/bg image bhi `"image"` kind hai). Isliye shart chahiye.

### Option A: caption+channel dono sahi hon

```python
item.get("caption") and item.get("channel") in ("snap", "ramtech", "editing")
```

- **Fayde:** Naya schema nahi chahiye, existing fields use hote hain.
- **Nuksaan:** False positive risk — koi thumbnail job jiske paas caption+channel dono hain, wo galti se photo-post ban jayega. Intent clear nahi hai.
- **Backward compat:** Purane jobs jinke paas dono fields hain, unka behavior badal jayega (render chalega) — ye **breaking change** hai.

### Option B: Explicit flag

```python
item.get("photo_post") is True
```

- **Fayde:** Intent clear — sirf wahi jobs render karenge jinhone explicitly opt-in kiya. False positive zero.
- **Nuksaan:** Naya field chahiye; agar koi flag lagana bhool jaye, render nahi chalega (par ye fail-closed hai — safe side).
- **Backward compat:** Purane image jobs (bina flag) seedha skip karenge — bilkul pehle jaisa behavior. **Pakka compat.**

### Sifarish: Option B + secondary validation

```python
photo_post_condition = (
    item.get("photo_post") is True
    and bool(item.get("caption"))
    and item.get("channel") in ("snap", "ramtech", "editing")
)
```

**Wajah:** Explicit flag intent define karta hai; caption+channel render ke liye zaroori inputs hain (render_photo_post ka signature hi ye maangta hai). Agar flag true hai par caption/channel missing — ye caller ki galti hai, aur fail-closed design mein render nahi chalega (skip, crash nahi). Purane jobs bina flag ke hamesha skip — backward compat intact.

---

## 3. Result merge design

`_run_image` success → `_done(...)` return. Uske baad render:

```python
if result.get("generation_status") == "done" and kind == "image" and photo_post_condition:
    render_result = render_photo_post(
        photo_path=result["file"],
        caption=str(item.get("caption") or ""),
        channel=item.get("channel"),
        output_dir=out_dir,
        source_prompt=item.get("prompt"),   # UNKNOWN: asal source_prompt source
        seen_hashes=seen_hashes,            # caller se aata hai
    )

    if render_result["status"] == "ok":
        # Safe merge: naye keys, protected keys ko chhue bina
        result.update({
            "photo_post_output_path": render_result["output_path"],
            "photo_post_novelty_hash": render_result["novelty_hash"],
            "photo_post_dry_run": render_result["dry_run"],
            "photo_post_caption_lines": render_result["caption_lines"],
            "photo_post_contrast_ratio": render_result["contrast_ratio"],
            "photo_post_dimensions": render_result["dimensions"],
        })
    else:
        # Fail-closed: reject = blocked
        result = _blocked(f"photo_post_rejected: {render_result['reason']} (file: {result['file']})")
```

**Protected keys** (`generation_status`, `generation_error`, `media_url`, `file`, `artifact`, `bytes`) kabhi override nahi hote — photo post ke keys `photo_post_*` prefix se aate hain. Koi collision nahi.

**Render reject hone par:** `generation_status` → `"blocked"`. **Wajah:** Job ka contract photo-post banana tha, aur wo fail hua. `done-with-warning` fail-closed nahi hai — warning ignore ho sakti hai, downstream systems assume kar lenge sab theek hai. Blocked clearly signal karta hai. Image file ka path `generation_error` mein embed hai, isliye recovery possible hai.

**`_waiting` state:** Render bilkul nahi chalega — condition pehle `generation_status == "done"` check karti hai, aur `_waiting` kabhi `"done"` return nahi karta. Ye pakka hai.

---

## 4. seen_hashes persisted source design

Asal code mein koi persisted store **nahi** hai — `UNKNOWN`. `channel_formats.py` line 357 ka comment kehta hai: caller apne persisted hashes de.

Fail-closed design:

| `seen_hashes` value | Behavior | Wajah |
|---|---|---|
| `None` | **Block** with reason `"novelty_store_unavailable"` | Store hi nahi hai → novelty check possible nahi → gate bypass nahi ho sakta |
| `{}` (empty) | **Allow** pehla post | Empty store = koi duplicate nahi → pehla post by definition novel hai |
| `{hash1, hash2, ...}` | Hash store mein hai → **Block** with `"duplicate_novelty"`; nahi hai → **Allow** | Standard novelty gate |

**Novelty_hash kahan save hoga?** `UNKNOWN` — asal code mein koi store sabit nahi. Sifarish: `render_photo_post` apne result mein `novelty_hash` return karta hai; caller (jo bhi render call karta hai) usse apne store mein append kare. Item ko mutate karna galat hai (input data hai). Result ephemeral hai. Journal mechanism code mein nahi hai — isliye `UNKNOWN` likh rahe hain, guess nahi.

---

## 5. Test list (17 tests)

```python
# --- Cycle32 galat keys pakadne wale tests ---

def test_run_image_result_has_generation_status_key():
    result = _run_image(item, out_dir, env)
    assert "generation_status" in result
    assert "status" not in result          # Cycle32 yahan fail hoga

def test_run_image_result_has_file_key_not_path():
    result = _run_image(item, out_dir, env)
    assert "file" in result
    assert "path" not in result            # Cycle32 fail

def test_run_image_result_has_artifact_key():
    result = _run_image(item, out_dir, env)
    assert "artifact" in result

def test_run_image_result_has_bytes_key():
    result = _run_image(item, out_dir, env)
    assert "bytes" in result

def test_run_image_result_has_error_and_media_url_keys():
    result = _run_image(item, out_dir, env)
    assert "generation_error" in result
    assert "media_url" in result

# --- State tests ---

def test_run_image_blocked_when_file_missing():
    result = _run_image(bad_item, out_dir, env)
    assert result["generation_status"] == "blocked"

def test_waiting_state_is_neither_done_nor_blocked():
    result = _waiting("quota_wait", "limit reached")
    assert result["generation_status"] == "quota_wait"
    assert result["generation_status"] != "done"
    assert result["generation_status"] != "blocked"

# --- job_kind aliases ---

def test_job_kind_aliases_map_to_image():
    assert job_kind({"kind": "photo"}) == "image"
    assert job_kind({"kind": "tasveer"}) == "image"

# --- render wiring tests ---

def test_render_not_called_without_photo_post_flag(mocker):
    spy = mocker.spy(channel_formats, "render_photo_post")
    run_job({"kind": "image", "caption": "x", "channel": "snap"}, out_dir)
    spy.assert_not_called()

def test_render_called_with_flag_caption_channel(mocker):
    spy = mocker.spy(channel_formats, "render_photo_post")
    run_job({"kind": "image", "photo_post": True, "caption": "x", "channel": "snap"}, out_dir)
    spy.assert_called_once()

def test_render_reject_sets_blocked(mocker):
    mocker.patch("channel_formats.render_photo_post",
                 return_value={"status": "rejected", "reason": "dup",
                               "output_path": None, "dry_run": True})
    result = run_job({"kind": "image", "photo_post": True,
                      "caption": "x", "channel": "snap"}, out_dir)
    assert result["generation_status"] == "blocked"
    assert "dup" in result["generation_error"]

def test_render_success_merges_photo_post_keys(mocker):
    mocker.patch("channel_formats.render_photo_post",
                 return_value={"status": "ok", "reason": None, "output_path": "/tmp/x.jpg",
                               "dimensions": (1080, 1350), "contrast_ratio": 4.5,
                               "novelty_hash": "ab" * 32, "caption_lines": ["a"],
                               "dry_run": True})
    result = run_job({"kind": "image", "photo_post": True,
                      "caption": "x", "channel": "snap"}, out_dir)
    assert result["photo_post_output_path"] == "/tmp/x.jpg"
    assert result["photo_post_novelty_hash"] == "ab" * 32
    assert result["photo_post_dry_run"] is True

def test_render_success_does_not_override_protected_keys(mocker):
    mocker.patch("channel_formats.render_photo_post",
                 return_value={"status": "ok", "reason": None, "output_path": "/tmp/x.jpg",
                               "dimensions": (1080, 1350), "contrast_ratio": 4.5,
                               "novelty_hash": "ab" * 32, "caption_lines": ["a"],
                               "dry_run": True})
    result = run_job({"kind": "image", "photo_post": True,
                      "caption": "x", "channel": "snap"}, out_dir)
    assert result["generation_status"] == "done"
    assert "file" in result
    assert "artifact" in result
    assert "bytes" in result

def test_render_skipped_in_waiting_state(mocker):
    spy = mocker.spy(channel_formats, "render_photo_post")
    mocker.patch("module._run_image", return_value=_waiting("quota_wait", "limit"))
    run_job({"kind": "image", "photo_post": True,
             "caption": "x", "channel": "snap"}, out_dir)
    spy.assert_not_called()

# --- seen_hashes tests ---

def test_seen_hashes_none_blocks():
    result = render_photo_post("/tmp/p.jpg", "cap", "snap", "/tmp", seen_hashes=None)
    assert result["status"] == "rejected"
    assert "novelty_store_unavailable" in result["reason"]

def test_seen_hashes_empty_allows_first():
    result = render_photo_post("/tmp/p.jpg", "cap", "snap", "/tmp", seen_hashes={})
    assert result["status"] == "ok"

def test_seen_hashes_duplicate_blocks():
    h = "ab" * 32
    result = render_photo_post("/tmp/p.jpg", "cap", "snap", "/tmp", seen_hashes={h})
    assert result["status"] == "rejected"
    assert "duplicate_novelty" in result["reason"]
```

---

## 6. Apply checklist

| Kya | Kahan | Kya badlega |
|---|---|---|
| `photo_post_condition` helper | `run_job` ke paas (naya helper) | `item.get("photo_post") is True` + caption non-empty + channel valid |
| Render call | `run_job` mein, `_run_image` ke baad | Sirf `generation_status == "done"` aur `photo_post_condition` true ho toh |
| Result merge | `run_job` mein render ke baad | `photo_post_*` prefix keys add karo; protected keys mat chhuno |
| Render reject handling | `run_job` mein | `_blocked(f"photo_post_rejected: {reason} (file: {result['file']})")` return karo |
| `seen_hashes` passing | `run_job` caller se | Caller apne persisted hashes de; agar `None` → render khud block karega |
| `channel_formats.py` | Line ~456 | `seen_hashes=None` case handle karo (block with `"novelty_store_unavailable"`) |
| `channel_formats.py` | Line ~357 comment | Comment already bolta hai caller hashes de — code change nahi chahiye |

**Kya bilkul nahi chhuna:**
- `_done` / `_blocked` / `_waiting` signatures aur return keys
- `_DEFAULT_RUNNERS` mapping (`song/image/thumbnail/reel/template`)
- `job_kind` aliases (`photo/tasveer -> image`, baaki pakke)
- `render_photo_post` ka `dry_run=True` behavior (hamesha dry_run, kabhi post nahi)
- `_run_image` ka core flow (sirf render integration add hoga, existing logic nahi badlega)

---

**UNKNOWN list:**
- `source_prompt` ka asal source item mein (item.get("prompt")? kuch aur?) — code mein sabit nahi
- seen_hashes ka persisted store mechanism — code mein exist nahi karta
- `run_job` ki exact line numbers — codebase mein verified nahi
- `photo_post` flag ka schema — naya field hai, abhi code mein nahi
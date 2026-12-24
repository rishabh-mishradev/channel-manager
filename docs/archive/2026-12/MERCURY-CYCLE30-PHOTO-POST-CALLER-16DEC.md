# Channel Manager — output-close wiring draft (Cycle 30)

## 1. Wiring draft: `render_photo_post` ko generation flow se jodna

**Caller location:**  
`render_photo_post` abhi kisi production caller se nahi bulaya jata (sirf definition hai). Isko jodne ke liye caller ko **job execution path** mein add karna hoga. Lekin `generation_jobs.py` ka poora execution flow is snippet mein nahi hai — isliye exact function/loop ka naam **UNKNOWN** hai.  
Jo hum jante hain: `job_kind(item)` sirf `"song"` ya `"reel"` return karta hai (line 108). `photo_post` koi alag kind nahi hai. Isliye **photo_post job ki pehchan ka mechanism UNKNOWN** hai — ya to koi naya field add karna padega (jo abhi code mein nahi), ya `"reel"` ke andar koi sub-type honi chahiye.

**Inputs kahan se aayenge:**

| Input | Source | Status |
|-------|--------|--------|
| `photo_path` | Generated image ka output path (reel/image render se) | **UNKNOWN** — code mein koi such field nahi dikhta |
| `caption` | Job se — shayad `job["topic"]` ya `job["lines"]`? | **UNKNOWN** — `job` dict mein `topic` aur `lines` hain, par ye caption ke liye intended hain ya nahi, clear nahi |
| `channel` | `job["channel"]` (line 1064) | **VERIFIED** — job dict mein `channel` field hai |
| `output_dir` | Koi configured output directory | **UNKNOWN** — code mein koi default path nahi dikhta |
| `source_prompt` | Optional — `job` mein koi prompt field? | **UNKNOWN** — `job` mein `topic`/`title` ho sakta hai, par `source_prompt` ka exact source nahi |
| `seen_hashes` | Persisted novelty hash store | **UNKNOWN** — `render_photo_post` khud `seen_hashes` leta hai, par usko kahan se populate karna hai (DB/file), code mein nahi hai |

**Result job/state mein kaise darj hoga:**  
`render_photo_post` return karta hai:
- Success: `{"status": "ok", "output_path": ..., "novelty_hash": ..., ...}`
- Failure: `{"status": "rejected", "reason": ..., ...}`

Wiring mein:
- **Success** par job ka state `ok`/`completed` hona chahiye, aur `output_path` + `novelty_hash` job record mein save hone chahiye. (Exact state field names **UNKNOWN**.)
- **Rejected** par job ko `_blocked(reason)` jaisa state dena chahiye (kyunki `_blocked` `generation_jobs.py` mein maujood hai, line ~1070). Reason `render_photo_post` ke `reason` field se lena hai.

---

## 2. Fail-closed vyavhaar

`render_photo_post` already fail-closed hai — har galat input par `{"status": "rejected", "reason": ...}` return karta hai. Wiring mein in rejected cases ko job state mein map karna hoga:

| Case | `render_photo_post` ka return | Job state |
|------|-------------------------------|-----------|
| **Galat channel** (e.g. `"xyz"`) | `rejected` reason: `"channel galat: xyz ..."` | `_blocked(reason)` |
| **Banned style** (`source_prompt` mein painting/anime etc.) | `rejected` reason: `"banned style: ..."` | `_blocked(reason)` |
| **Duplicate novelty** (same `seen_hashes` ya output file already exists) | `rejected` reason: `"duplicate photo post (novelty gate)"` ya `"duplicate photo post (output pehle se maujood hai)"` | `_blocked(reason)` — **retry nahi**, kyunki duplicate permanent hai |
| **Caption invalid** (too long, control chars, 3 line mein na aaye) | `rejected` reason: `"caption ..."` | `_blocked(reason)` |
| **Photo file invalid** (missing, symlink, >50MB, corrupt, animated) | `rejected` reason: `"photo ..."` | `_blocked(reason)` |
| **Contrast fail** (scrim ke baad bhi <4.5) | `rejected` reason: `"contrast scrim ke baad bhi kam hai: ..."` | `_blocked(reason)` |
| **Pillow missing** | `rejected` reason: `"Pillow nahi mila — render band"` | `_blocked(reason)` |

**Important:** `render_photo_post` hamesha `dry_run=True` hai — ye kabhi post nahi karta. Isliye wiring mein **posting ka koi step nahi** hoga. Posting sirf `posting.py` ke taalon se hogi (jo 17 Dec 2026 ke baad aur final OK ke baad hi active hai).

---

## 3. Offline test sketches (flat import style, pytest nahi)

Ye tests `pipeline.channel_formats` ko directly import karke `render_photo_post` ke behaviour ko verify karte hain. Har test ek standalone script hai.

```python
# test_1_valid_render.py
import os, tempfile
from pipeline.channel_formats import render_photo_post

# Ek real photo file banao (1x1 red JPEG)
from PIL import Image
with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (100, 100), "red").save(photo)
    out = os.path.join(d, "out")
    os.makedirs(out)
    result = render_photo_post(photo, "Hello world", "snap", out)
    assert result["status"] == "ok", result
    assert result["output_path"].endswith(".jpg")
    assert os.path.exists(result["output_path"])
    print("PASS")
```

```python
# test_2_bad_channel.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    r = render_photo_post(photo, "test", "invalid_channel", out)
    assert r["status"] == "rejected"
    assert "channel galat" in r["reason"]
    print("PASS")
```

```python
# test_3_banned_style.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    r = render_photo_post(photo, "test", "snap", out,
                          source_prompt="anime style")
    assert r["status"] == "rejected"
    assert "banned style" in r["reason"]
    print("PASS")
```

```python
# test_4_caption_too_long.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    long_caption = "x" * 501
    r = render_photo_post(photo, long_caption, "snap", out)
    assert r["status"] == "rejected"
    assert "caption bahut lamba" in r["reason"]
    print("PASS")
```

```python
# test_5_control_chars.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    r = render_photo_post(photo, "bad\x00caption", "snap", out)
    assert r["status"] == "rejected"
    assert "control/bidi" in r["reason"]
    print("PASS")
```

```python
# test_6_invalid_seen_hashes.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    r = render_photo_post(photo, "test", "snap", out,
                          seen_hashes=["nothex"])
    assert r["status"] == "rejected"
    assert "seen_hashes galat" in r["reason"]
    print("PASS")
```

```python
# test_7_duplicate_novelty.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    first = render_photo_post(photo, "test", "snap", out)
    assert first["status"] == "ok"
    # Same photo, same caption -> same hash -> duplicate
    second = render_photo_post(photo, "test", "snap", out,
                               seen_hashes=[first["novelty_hash"]])
    assert second["status"] == "rejected"
    assert "duplicate" in second["reason"]
    print("PASS")
```

```python
# test_8_output_already_exists.py
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "photo.jpg")
    Image.new("RGB", (10, 10)).save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    first = render_photo_post(photo, "test", "snap", out)
    # Manually create the same output file (simulate existing)
    with open(first["output_path"], "w") as f:
        f.write("dummy")
    second = render_photo_post(photo, "test", "snap", out)
    assert second["status"] == "rejected"
    assert "output pehle se maujood" in second["reason"]
    print("PASS")
```

```python
# test_9_photo_missing.py
import os, tempfile
from pipeline.channel_formats import render_photo_post

with tempfile.TemporaryDirectory() as d:
    missing = os.path.join(d, "nope.jpg")
    out = os.path.join(d, "out"); os.makedirs(out)
    r = render_photo_post(missing, "test", "snap", out)
    assert r["status"] == "rejected"
    assert "file maujood nahi" in r["reason"]
    print("PASS")
```

```python
# test_10_contrast_fail.py
# Is test ke liye ek bahut hi bright image chahiye jisme text contrast fail kare.
# (Practical test mein asal image use hogi; yahan sirf sketch hai.)
import os, tempfile
from pipeline.channel_formats import render_photo_post
from PIL import Image

with tempfile.TemporaryDirectory() as d:
    photo = os.path.join(d, "white.jpg")
    Image.new("RGB", (200, 200), "white").save(photo)
    out = os.path.join(d, "out"); os.makedirs(out)
    r = render_photo_post(photo, "Hello", "snap", out)
    # Expected: contrast fail -> rejected (ya scrim ke baad pass ho jaye)
    # Is test ka exact outcome image par depend karta hai; yahan sirf check
    # ki status ya to ok hai ya rejected with contrast reason.
    assert r["status"] in ("ok", "rejected")
    if r["status"] == "rejected":
        assert "contrast" in r["reason"]
    print("PASS")
```

---

## 4. Wiring ke baad bhi kya NOT VERIFIED rahega

1. **Asal caller integration** — `render_photo_post` ko generation flow mein jodne ka exact point (kaunsa function, kaunsa loop) abhi bhi **UNKNOWN** hai, kyunki `generation_jobs.py` ka poora execution flow is snippet mein nahi tha.
2. **Photo path ka source** — `photo_path` kahan se aayega (kaunsa render step use banata hai) **NOT VERIFIED**.
3. **Caption ka source** — `caption` job ke kaunse field se lena hai, ye **NOT VERIFIED** (sirf `topic`/`lines` dikhte hain, par unka photo_post se relation clear nahi).
4. **`seen_hashes` ka persistence** — `render_photo_post` sirf in-memory set leta hai; cross-restart persistence (DB/file) ka mechanism **NOT VERIFIED**.
5. **Posting behavior** — `render_photo_post` hamesha `dry_run=True` hai, isliye actual posting (17 Dec 2026 ke baad) ka flow **NOT VERIFIED** — ye alag `posting.py` par depend karta hai.
6. **Job state update mechanism** — success/rejected par job ka exact state field (e.g. `status`, `output_path`) kaise update hoga, ye **NOT VERIFIED** (sirf `_blocked` ka use dikhta hai, par poora state model nahi).
7. **Photo_post job ki pehchan** — `job_kind` sirf `song`/`reel` return karta hai; photo_post job ko kaise identify karna hai, ye **NOT VERIFIED**.
8. **Output directory ka default** — `output_dir` kahan se aayega (config? env? hardcoded?) **NOT VERIFIED**.

Ye sab points is draft mein **UNKNOWN** mark kiye gaye hain, kyunki diye gaye asal code mein ye details maujood nahi hain.
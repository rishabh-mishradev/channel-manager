# MERCURY VISUAL-REVIEW-PRODUCER — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Mercury Draft: Vision Review Wiring for `_visual_review_gate`

## 1) Gap Proof

| Location | Issue |
|---|---|
| `pipeline/reel_factory.py:3024-3026` | Caller passes `visual_reviews=job.get("visual_reviews")` — this is `None`/empty unless something upstream populates it. Nothing does. |
| `pipeline/reel_factory.py:2385-2402` | `_visual_review_gate` iterates `bg_images`; for each image, `by_line.get(i)` is `None` → `"line {i}: exact-image visual review missing"` appended. |
| Test `test_song_two_mp4` | Fails with `'exact-image visual review missing'` — confirms no producer exists. |

**Root cause:** No code path creates `visual_reviews` entries bound to the exact image SHA256. The gate is strict (fail-closed) but has no input source.

---

## 2) Design

**Flow (proposed):**

```
job (with bgs, lines, kind)
    │
    ▼
[before quality_gate, in reel_factory.py ~line 3020]
    │
    ├─ If job.get("visual_reviews") is None:
    │     for each (img, line) pair:
    │         review = _vision_route_review(img, line, kind)
    │         if review is None → FAIL-CLOSED (gate ok=False)
    │         else append to visual_reviews list
    │     job["visual_reviews"] = visual_reviews
    │
    ▼
quality_gate(..., visual_reviews=job["visual_reviews"], ...)
```

**Vision route contract** (new function, proposed — not in excerpt, so marked NOT VERIFIED for exact impl):

```python
def _vision_route_review(image_path: str, line_text: str, kind: str) -> dict | None:
    """
    Calls vision model. Returns:
    {
        "line_id": int,
        "image_sha256": str,        # MUST equal photo_review_key(img)
        "subject_match": bool,
        "photorealistic": bool,
        "face_status": str,          # "not_present" | "uncropped" | other
        "detail_ok": bool
    }
    Returns None on any vision failure (fail-closed).
    """
```

**Key constraint:** `image_sha256` in the review MUST match `photo_review_key(img)` exactly. The vision route must compute the hash from the same image bytes that `photo_review_key` uses. If the vision route hashes a different file/format, the gate will reject it (`"visual review is for another image"`).

---

## 3) Code Patch Proposal

**Location:** `pipeline/reel_factory.py`, just before the `quality_gate` call (around line 3020).

```python
# --- BEGIN PATCH: vision review wiring (fail-closed) ---
if job.get("visual_reviews") is None:
    # Fail-closed: if we cannot produce reviews for ALL images, gate fails.
    visual_reviews = []
    _vision_failed = False
    for i, img in enumerate(bgs):
        line_text = lines[i] if i < len(lines) and isinstance(lines[i], str) else ""
        review = _vision_route_review(img, line_text, job["kind"])
        if review is None:
            _vision_failed = True
            break
        # Enforce exact-image-hash binding here (defense in depth)
        try:
            expected_hash = photo_review_key(img)
        except (AttributeError, TypeError, ValueError):
            _vision_failed = True
            break
        if review.get("image_sha256") != expected_hash:
            _vision_failed = True
            break
        visual_reviews.append(review)
    if _vision_failed:
        # Do NOT set job["visual_reviews"]; gate will fail with missing-review reasons
        pass
    else:
        job["visual_reviews"] = visual_reviews
# --- END PATCH ---
```

**Note:** This patch uses only `photo_review_key` and `bgs`/`lines`/`job` which are already in scope at that point in the excerpt. `_vision_route_review` is new — see NOT VERIFIED.

---

## 4) Tests (minimum 8)

```python
# tests/test_vision_review_wiring.py
import pytest
from pipeline.reel_factory import _visual_review_gate

# --- Gate-level tests (existing function, verifying behavior) ---

def test_gate_passes_with_all_valid_reviews():
    bgs = ["img1.jpg", "img2.jpg"]
    lines = ["a cat", "a dog"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
        {"line_id": 1, "image_sha256": "hash2", "subject_match": True,
         "photorealistic": True, "face_status": "uncropped", "detail_ok": True},
    ]
    required, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert reasons == []

def test_gate_fails_when_review_missing_for_line():
    bgs = ["img1.jpg", "img2.jpg"]
    lines = ["a cat", "a dog"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("exact-image visual review missing" in r for r in reasons)

def test_gate_fails_when_hash_mismatch():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = [
        {"line_id": 0, "image_sha256": "WRONG_HASH", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("visual review is for another image" in r for r in reasons)

def test_gate_fails_when_subject_match_false():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": False,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("requested subject not visually verified" in r for r in reasons)

def test_gate_fails_when_photorealistic_false():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": False, "face_status": "not_present", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("real-photo appearance not verified" in r for r in reasons)

def test_gate_fails_when_face_status_bad():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "cropped", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("face missing/cropped/uncertain" in r for r in reasons)

def test_gate_fails_when_detail_ok_false():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": False},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("visual detail not verified" in r for r in reasons)

def test_gate_fails_on_count_mismatch():
    bgs = ["img1.jpg", "img2.jpg", "img3.jpg"]
    lines = ["a", "b", "c"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
        {"line_id": 1, "image_sha256": "hash2", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("visual review count does not match image count" in r for r in reasons)

def test_gate_skips_non_dict_reviews():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = ["not-a-dict", {"line_id": 0, "image_sha256": "hash1",
             "subject_match": True, "photorealistic": True,
             "face_status": "not_present", "detail_ok": True}]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert reasons == []  # non-dict skipped, valid one passes

def test_gate_nullifies_duplicate_line_ids():
    bgs = ["img1.jpg"]
    lines = ["a cat"]
    reviews = [
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
        {"line_id": 0, "image_sha256": "hash1", "subject_match": True,
         "photorealistic": True, "face_status": "not_present", "detail_ok": True},
    ]
    _, reasons = _visual_review_gate(bgs, lines, "song", reviews)
    assert any("exact-image visual review missing" in r for r in reasons)

# --- Wiring-level tests (new patch) ---

def test_wiring_populates_visual_reviews_when_none():
    # Mock _vision_route_review to return valid reviews
    # Verify job["visual_reviews"] gets set before quality_gate
    pass  # requires mocking; see NOT VERIFIED

def test_wiring_fails_closed_when_vision_returns_none():
    # Mock _vision_route_review to return None for one image
    # Verify job["visual_reviews"] remains None → gate fails
    pass  # requires mocking; see NOT VERIFIED

def test_wiring_fails_closed_when_hash_mismatch_from_vision():
    # Mock _vision_route_review to return wrong image_sha256
    # Verify job["visual_reviews"] remains None → gate fails
    pass  # requires mocking; see NOT VERIFIED
```

---

## 5) NOT VERIFIED

| Item | Status |
|---|---|
| `_vision_route_review` function | **NOT VERIFIED** — invented for this draft; actual vision API/model/endpoint unknown. |
| `photo_review_key` implementation | **NOT VERIFIED** — exact hashing logic (bytes, file path, normalization) not in excerpt. Must match vision route's hash input. |
| `quality_gate` internals | **NOT VERIFIED** — excerpt shows it calls `_visual_review_gate`, but full signature/behavior not shown. |
| Where `bgs` comes from | **NOT VERIFIED** — assumed to be list of image paths/objects in scope at line 3020. |
| Whether `job` is mutable at that point | **NOT VERIFIED** — patch assumes `job["visual_reviews"]` can be set before `quality_gate` call. |
| Vision route latency/cost budget | **NOT VERIFIED** — no timeout/retry policy defined. |
| `test_song_two_mp4` exact setup | **NOT VERIFIED** — only the failure message is known. |

---

**Final note:** This is a draft only. No code applied. `POSTING_ENABLED=false` until 17 Dec 2026 final OK. Fail-closed maintained — if vision wiring fails, gate fails.
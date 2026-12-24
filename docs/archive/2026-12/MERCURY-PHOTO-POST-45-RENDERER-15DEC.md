# MERCURY PHOTO-POST-45-RENDERER — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Draft: Instagram 4:5 Photo Post Renderer (1080×1350)

## 1) Gap Proof

| File | Line | Issue |
|---|---|---|
| `pipeline/channel_formats.py` | 1–60 | Sirf reel (ffmpeg video) templates hain; koi static photo post renderer nahi |
| `pipeline/realworld_brand_setup.py` | 50–75 | `EXPECTED_DIMENSIONS["poster"]` = (1080, 1350) sirf brand poster ke liye; `photo_post` / `feed_post` ka koi reference nahi |
| `pipeline/realworld_brand_setup.py` | 50–75 | `instagram_preview` = (1080, 1350) defined hai lekin koi renderer ise consume nahi karta |

**Grep result:** `photo_post` → 0 hits, `feed_post` → 0 hits. Confirmed: 4:5 photo post renderer missing.

---

## 2) Design

### Input
- Per-line real photo (SnapBakchod rule: real-life photo, no painting/anime/cartoon)
- Caption text (string)
- Channel name (`snapbakchod` / `ramtech` / `editing`)

### Output
- 1080×1350 JPEG (4:5 aspect ratio)

### Pipeline Steps (fail-closed)

1. **Validate channel + photo** — `banned_style_in()` (existing import) + `_FROZEN_RULES` check; fail → reject
2. **Load + cover-crop** to 1080×1350
3. **Safe zone enforcement** — content confined within 80px top / 120px bottom margins (Instagram UI overlay zones); text never crosses these
4. **Caption overlay** — bottom third, max 3 lines, min font 28px, auto-wrap
5. **Contrast gate** — WCAG ratio between caption text and underlying region; if < 4.5:1, apply black scrim (45% alpha) behind text; re-check; still below → reject
6. **Novelty gate** — SHA-256 of final rendered bytes vs stored hashes; duplicate → reject
7. **Posting gate** — `POSTING_ENABLED=false` → always `dry_run=True`, never posts

### Function Signature (proposal)

```python
def render_photo_post(
    photo_path: str,
    caption: str,
    channel: str,
    output_dir: str,
    posting_enabled: bool = False,
) -> Dict[str, Any]:
```

Returns:

```python
{
    "status": "ok" | "rejected",
    "reason": str | None,          # only on rejection
    "output_path": str | None,
    "dimensions": (1080, 1350),
    "contrast_ratio": float,
    "novelty_hash": str,
    "dry_run": bool,
}
```

---

## 3) Code Patch Proposal

Add to `pipeline/channel_formats.py` (after `_normalise_format`):

```python
# ----------------------------------------------------------------------
# Photo Post Renderer (Instagram 4:5, 1080x1350)
# ----------------------------------------------------------------------

_PHOTO_POST_DIMENSIONS = (1080, 1350)
_SAFE_ZONE_TOP = 80
_SAFE_ZONE_BOTTOM = 120
_CAPTION_MAX_LINES = 3
_CAPTION_MIN_FONT_SIZE = 28
_CONTRAST_THRESHOLD = 4.5   # WCAG AA
_SCRIM_ALPHA = 0.45
_NOVELTY_HASHES: set = set()


def _validate_photo_source(photo_path: str, channel: str) -> Optional[str]:
    """Return error string if photo fails channel rules, else None."""
    if not os.path.exists(photo_path):
        return "File not found"
    size = os.path.getsize(photo_path)
    if size > _MAX_INPUT_BYTES:
        return "Input exceeds 50MB limit"
    rules = _FROZEN_RULES.get(channel)
    if not rules:
        return f"Unknown channel: {channel}"
    # banned_style_in is existing import from real_photo_rules
    if banned_style_in(photo_path):
        return "Banned style detected"
    return None


def _load_and_cover_crop(photo_path: str, dims: Tuple[int, int]):
    """Load image, cover-crop to dims. (PIL/OpenCV — NOT VERIFIED)"""
    raise NotImplementedError("Image library NOT VERIFIED")


def _enforce_safe_zone(img, top: int, bottom: int):
    """Crop/letterbox to keep content within safe margins."""
    return img


def _caption_wrap(text: str, max_width_px: int, font_size: int) -> List[str]:
    """Wrap caption to max 3 lines."""
    lines = []
    # simple greedy wrap; NOT VERIFIED font metrics
    return lines[:_CAPTION_MAX_LINES]


def _caption_region(img, lines: List[str]):
    """Return pixel region under caption."""
    return None


def _compute_contrast(region) -> float:
    """WCAG relative luminance contrast ratio."""
    return 0.0


def _apply_scrim(img, region) -> None:
    """Overlay semi-transparent black scrim."""
    pass


def _novelty_check(rendered_bytes: bytes) -> bool:
    """True if unique, False if duplicate."""
    h = hashlib.sha256(rendered_bytes).hexdigest()
    if h in _NOVELTY_HASHES:
        return False
    _NOVELTY_HASHES.add(h)
    return True


def render_photo_post(
    photo_path: str,
    caption: str,
    channel: str,
    output_dir: str,
    posting_enabled: bool = False,
) -> Dict[str, Any]:
    """Render 1080x1350 Instagram photo post from a real photo.

    Gates (fail-closed):
      - Channel rules (banned_style_in + _FROZEN_RULES)
      - Contrast >= 4.5:1 (scrim applied once, then re-check)
      - Novelty: no duplicate SHA-256 hash
      - posting_enabled=False => dry_run, never posts
    """
    # 1. Validate
    err = _validate_photo_source(photo_path, channel)
    if err:
        return {"status": "rejected", "reason": err, "dry_run": True}

    # 2. Load + cover-crop
    img = _load_and_cover_crop(photo_path, _PHOTO_POST_DIMENSIONS)

    # 3. Safe zone
    img = _enforce_safe_zone(img, _SAFE_ZONE_TOP, _SAFE_ZONE_BOTTOM)

    # 4. Caption
    caption_lines = _caption_wrap(caption, width=920, font_size=_CAPTION_MIN_FONT_SIZE)

    # 5. Contrast gate
    region = _caption_region(img, caption_lines)
    ratio = _compute_contrast(region)
    if ratio < _CONTRAST_THRESHOLD:
        _apply_scrim(img, region)
        ratio = _compute_contrast(_caption_region(img, caption_lines))
        if ratio < _CONTRAST_THRESHOLD:
            return {
                "status": "rejected",
                "reason": f"Contrast below threshold after scrim: {ratio:.2f}",
                "dry_run": True,
            }

    # 6. Render bytes
    out_path = os.path.join(
        output_dir,
        f"photo_post_{hashlib.sha256(photo_path.encode()).hexdigest()[:8]}.jpg",
    )
    # img.save(out_path, "JPEG", quality=92)  # NOT VERIFIED lib
    with open(out_path, "wb") as f:
        f.write(b"")  # placeholder

    # 7. Novelty gate
    with open(out_path, "rb") as f:
        rendered = f.read()
    if not _novelty_check(rendered):
        os.remove(out_path)
        return {"status": "rejected", "reason": "Duplicate post (novelty gate)", "dry_run": True}

    # 8. Posting gate
    if not posting_enabled:
        return {
            "status": "ok",
            "output_path": out_path,
            "dimensions": _PHOTO_POST_DIMENSIONS,
            "contrast_ratio": ratio,
            "novelty_hash": hashlib.sha256(rendered).hexdigest(),
            "dry_run": True,
        }

    # 9. Actual post — NOT VERIFIED (no posting API known)
    return {"status": "ok", "output_path": out_path, "dimensions": _PHOTO_POST_DIMENSIONS, "dry_run": False}
```

---

## 4) Tests

| # | Test | Expected |
|---|---|---|
| 1 | Valid real photo + short caption → `status=ok`, dimensions (1080,1350), `dry_run=True` | Pass |
| 2 | Banned style (painting/anime) → `status=rejected`, reason "Banned style" | Pass |
| 3 | Unknown channel → `status=rejected`, reason "Unknown channel" | Pass |
| 4 | Low-contrast background → scrim applied, final ratio ≥ 4.5 | Pass |
| 5 | Extremely low-contrast even after scrim → `status=rejected` | Pass |
| 6 | Duplicate render (same photo+caption twice) → second call `status=rejected`, reason "Duplicate" | Pass |
| 7 | Caption > 3 lines → truncated to 3 lines, no safe-zone overflow | Pass |
| 8 | `posting_enabled=True` → returns `dry_run=False`, no actual post (mock) | Pass |
| 9 | Missing file path → `status=rejected`, reason "File not found" | Pass |
| 10 | Empty caption → allowed, photo-only post | Pass |
| 11 | Input >50MB → rejected (uses `_MAX_INPUT_BYTES`) | Pass |
| 12 | Non-image file (e.g., .txt) → rejected | Pass |

---

## 5) NOT VERIFIED List

- **Image library** — PIL/Pillow vs OpenCV: kaunsa available hai, NOT VERIFIED. `_load_and_cover_crop` placeholder hai.
- **Posting API** — Actual Instagram posting endpoint/credentials: NOT VERIFIED. `posting_enabled=True` branch stub hai.
- **Storage** — Output files kahan jate hain (S3/local/DB): NOT VERIFIED. `output_dir` local path assumed.
- **Hash persistence** — `_NOVELTY_HASHES` sirf in-memory; cross-process dedup ke liye DB/disk chahiye: NOT VERIFIED.
- **Font** — Caption rendering ke liye default font availability: NOT VERIFIED.
- **EXIF/metadata stripping** — Photos me location data hai jo strip hona chahiye: NOT VERIFIED.
- **Channel-specific caption rules** — SnapBakchod/RamTech/FrameWala ke alag caption formats: NOT VERIFIED.
- **`banned_style_in` signature** — Existing import hai, lekin exact signature (path vs format string) NOT VERIFIED; code me path pass kiya hai.
- **JPEG quality/encoding** — `quality=92` assumption hai; encoder behavior NOT VERIFIED.
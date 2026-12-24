# MERCURY COVER-FRAME-SELECT — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Mercury Draft: Reel Cover Frame Selection + 9:16 Cover Generation

## 1) Gap Saboot

**File:** `pipeline/media_novelty.py`, lines 240–260

| Line | Kya hai | Kya nahi hai |
|---|---|---|
| 242–250 | ffmpeg frame extract → `fingerprint_image_path()` → `hashes` | Sharpness scoring, face detection, text-safe analysis |
| 254–259 | Result dict: `hashes`, `solid`, `duration` | Cover frame selection, 9:16 cover image, scores |

**Conclusion:** ffmpeg frame extraction sirf `media_novelty` fingerprint ke liye hai. Cover frame chunne ka koi code nahi hai. Best cover frame + 9:16 cover image generation completely missing hai.

---

## 2) Design

**Naya function:** `select_cover_frame(path, duration)` — `pipeline/media_novelty.py` mein.

**Flow:**

1. **Frame extraction** — `COVER_FRACTIONS = (0.1, ..., 0.9)` par ffmpeg se 9 frames nikalo (existing pattern reuse).
2. **Solid frame skip** — `fingerprint_image_path()` se `solid=True` wale frames skip (solid color = kharab cover).
3. **Scoring (har frame ke liye):**
   - **Sharpness (weight 0.40):** OpenCV Laplacian variance, normalize `min(var/500, 1.0)`.
   - **Face score (weight 0.35):** OpenCV Haar cascade face detection, `min(count × 0.5, 1.0)`.
   - **Text-safe (weight 0.25):** Heuristic — caption bands (top 15%, bottom 15%) mein Canny edge density. High density = likely text = penalize. `max(0, 1 − max_density × 5)`.
4. **Best frame selection** — weighted total highest. `COVER_MIN_TOTAL = 0.30` se kam = **fail-closed** → blocked.
5. **9:16 crop** — selected frame ko center-crop karke 9:16 aspect ratio mein. Landscape → width crop; portrait → height crop.
6. **Return** — PNG bytes + scores + selected fraction.

**Fail-closed rules:**
- `cv2`/`numpy` import fail → blocked.
- Haar cascade load fail → blocked.
- Koi bhi frame extract/read fail → blocked.
- Saare frames solid → blocked.
- Best total < `COVER_MIN_TOTAL` → blocked.

---

## 3) Code Patch Proposal

```python
# --- Naye constants (media_novelty.py top) ---
COVER_FRACTIONS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
COVER_W_SHARPNESS = 0.40
COVER_W_FACE = 0.35
COVER_W_TEXT_SAFE = 0.25
COVER_MIN_TOTAL = 0.30
COVER_TARGET_RATIO = 9.0 / 16.0


def select_cover_frame(path, duration):
    """Best cover frame chuno aur 9:16 cover image banao.

    Returns:
        dict: {"ok": True, "cover_png": bytes, "selected_frac": float,
               "scores": {...}}
              ya {"ok": False, "wajah": str}
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return _blocked("cv2/numpy unavailable for cover scoring")

    # NOT VERIFIED: Haar cascade path (OpenCV install par depend)
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(cascade_path)
    if face_cascade.empty():
        return _blocked("face cascade load fail")

    best_total = -1.0
    best_info = None

    with tempfile.TemporaryDirectory() as td:
        for i, frac in enumerate(COVER_FRACTIONS):
            frame_path = os.path.join(td, f"cover_{i}.png")
            run(["ffmpeg", "-v", "error", "-ss", str(duration * frac),
                 "-i", path, "-frames:v", "1", "-y", frame_path])
            if not os.path.exists(frame_path):
                return _blocked(f"cover frame extract fail at frac={frac}")

            fp = fingerprint_image_path(frame_path)
            if not fp.get("ok"):
                return _blocked("cover frame jaanch fail: "
                                + fp.get("wajah", ""))
            if fp.get("solid", False):
                continue

            img = cv2.imread(frame_path)
            if img is None:
                return _blocked(f"cover frame read fail at frac={frac}")

            # Sharpness
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            sharpness = min(lap_var / 500.0, 1.0)

            # Face score
            faces = face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
            face_score = min(len(faces) * 0.5, 1.0)

            # Text-safe heuristic
            h_img, w_img = gray.shape
            top_band = gray[0:int(h_img * 0.15), :]
            bottom_band = gray[int(h_img * 0.85):, :]
            edges_top = cv2.Canny(top_band, 100, 200)
            edges_bottom = cv2.Canny(bottom_band, 100, 200)
            density_top = np.count_nonzero(edges_top) / edges_top.size
            density_bottom = np.count_nonzero(edges_bottom) / edges_bottom.size
            text_safe = max(0.0, 1.0 - max(density_top, density_bottom) * 5.0)

            total = (COVER_W_SHARPNESS * sharpness +
                     COVER_W_FACE * face_score +
                     COVER_W_TEXT_SAFE * text_safe)

            if total > best_total:
                best_total = total
                best_info = {
                    "frame_path": frame_path,
                    "frac": frac,
                    "sharpness": sharpness,
                    "face": face_score,
                    "text_safe": text_safe,
                }

        if best_info is None or best_total < COVER_MIN_TOTAL:
            return _blocked("koi acceptable cover frame nahi mila")

        # 9:16 crop
        img = cv2.imread(best_info["frame_path"])
        h_img, w_img = img.shape[:2]
        cur_ratio = w_img / h_img

        if cur_ratio > COVER_TARGET_RATIO:
            new_w = int(h_img * COVER_TARGET_RATIO)
            x_start = (w_img - new_w) // 2
            cropped = img[:, x_start:x_start + new_w]
        else:
            new_h = int(w_img / COVER_TARGET_RATIO)
            y_start = (h_img - new_h) // 2
            cropped = img[y_start:y_start + new_h, :]

        success, encoded = cv2.imencode(".png", cropped)
        if not success:
            return _blocked("cover image encode fail")

        return {
            "ok": True,
            "cover_png": encoded.tobytes(),
            "selected_frac": best_info["frac"],
            "scores": {
                "sharpness": round(best_info["sharpness"], 4),
                "face": round(best_info["face"], 4),
                "text_safe": round(best_info["text_safe"], 4),
                "total": round(best_total, 4),
            },
        }
```

---

## 4) Tests

| # | Test | Expected |
|---|---|---|
| 1 | `test_select_cover_frame_valid_video` — normal video (16:9, faces, sharp) | `ok=True`, `cover_png` non-empty, `scores.total >= 0.30` |
| 2 | `test_select_cover_frame_sharpness_ranking` — blurry vs sharp frame | Sharp frame ka score zyada |
| 3 | `test_select_cover_frame_face_boost` — face wala frame vs bina face | Face wala score zyada |
| 4 | `test_select_cover_frame_text_penalty` — caption text wala frame | `text_safe` kam |
| 5 | `test_select_cover_frame_crop_landscape` — 16:9 input | Output aspect ratio ≈ 9:16 (width cropped) |
| 6 | `test_select_cover_frame_crop_portrait` — 9:16 input | Output aspect ratio ≈ 9:16 (no unnecessary crop) |
| 7 | `test_select_cover_frame_crop_square` — 1:1 input | Output aspect ratio ≈ 9:16 |
| 8 | `test_select_cover_frame_all_solid_blocked` — solid color video | `ok=False`, `wajah` present |
| 9 | `test_select_cover_frame_corrupt_video_blocked` — corrupt file | `ok=False` |
| 10 | `test_select_cover_frame_low_score_blocked` — saare frames blurry + text | `ok=False` (fail-closed) |
| 11 | `test_select_cover_frame_cv2_missing` — `cv2` import fail (mock) | `ok=False`, `wajah` mentions cv2 |
| 12 | `test_select_cover_frame_cascade_load_fail` — cascade empty (mock) | `ok=False`, `wajah` mentions cascade |

---

## 5) NOT VERIFIED List

| Item | Status |
|---|---|
| `_blocked()` ka exact return format | NOT VERIFIED — excerpt mein `return _blocked(...)` dikhta hai, but full signature nahi dikhta |
| `cv2.data.haarcascades` path availability | NOT VERIFIED — OpenCV install par depend |
| Haar cascade `detectMultiScale` params optimality | NOT VERIFIED — tuning chahiye |
| `select_cover_frame` ka pipeline mein integration point | NOT VERIFIED — kaunsi function ise call karegi, dikhta nahi |
| Cover PNG bytes vs file path — pipeline kya expect karti hai | NOT VERIFIED — maine bytes return kiye, caller save karega |
| `COVER_MIN_TOTAL = 0.30` threshold sahi hai ya nahi | NOT VERIFIED — real data par calibrate karna hoga |
| Text-safe heuristic (Canny density) accuracy | NOT VERIFIED — heuristic hai, OCR nahi |
| `fingerprint_image_path` solid flag reliability | NOT VERIFIED — excerpt mein `solid` key dikhta hai, but accuracy verified nahi |
| ffmpeg `-ss` seek accuracy short videos ke liye | NOT VERIFIED — existing code mein same pattern hai, but edge cases test karna hoga |
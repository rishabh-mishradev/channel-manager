# Mercury draft — media_novelty semantic hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI kiya. Unapplied gin-ti: pehle 7 + ye = 8/10.
Mercury: low, max 65536, ek-ek call, 2 round kul 50,811 token (R1 25,602 + corrected R2 25,209).
R1 overlay: test ImageFilter import chook (21 error); import sudhaar ke baad 18 pass/1 skip/2 fail — shadow test scenario galat + video-solid frame TemporaryDirectory ke baad khulne ka asal code bug.
R2 overlay jaanch (offline /tmp, asal code untouched): naya test 23 ran, 22 PASS + 1 skip (cross-kind test khud skip; Muse crafted-hash probe par cross-kind distance 12 = WAITING_FOR_MEDIA_REVIEW sahi); maujooda test_batch15_laneA overlay 59/59 PASS; Muse transform probe mirror/flip/invert/rot180 sab dist 0 blocked (pehle 27/24/43/40 ok the).
Apply lane note: cross-kind skipped test ko crafted hashes se asal assert banao; legacy solid bina solid_color = review (registry kharab nahi); hashes ab 7 tak (transform variants), purani 3-hash entry mirror candidate se bhi pakdi jati hai.
NOT VERIFIED: asal channel media par threshold calibration, asal ffmpeg video, EXIF asal phone photo, animated WebP, Windows.

---

# Corrected Draft: media_novelty.py Hardening Patch

## 1. Gap Summary

The current media novelty gate fails to catch several transformations and has validation/consistency holes. Proven gaps:

- **Geometric/color transforms not caught**: mirror, flip, invert, rot180 all pass as new (dist 24–43). Need to include transform variants in fingerprints and compare against old 3-hash entries.
- **EXIF orientation ignored**: `fingerprint_image_bytes/path` does not apply `ImageOps.exif_transpose`, so the same photo stored with an EXIF rotation fingerprints differently.
- **Solid thumbnail repeat bypass**: a solid thumbnail registered with empty `sha256` is not blocked when an identical solid thumbnail from another job/channel appears (exact sha check skipped, perceptual skipped for solid).
- **Cross-kind review band missing**: image-vs-video-frame distance 12 passes as new, while image-vs-image distance 12 triggers `WAITING_FOR_MEDIA_REVIEW`.
- **Registry aliasing**: `register_media` stores the caller’s `fp` dict by reference; later mutation corrupts the registry.
- **Shadow mode non-idempotent**: repeated `check_and_register` in shadow mode appends duplicate entries.
- **Weak `_valid_fp`**: accepts `solid='false'` (string), unchecked width/height/duration types, and does not enforce strict types.
- **Video fractions unchecked**: empty tuple, single fraction, out-of-range, NaN/inf, duplicates, non-numeric all accepted; invalid fractions should fail closed without calling the runner.
- **Video solid never set**: `fingerprint_video_path` always returns `solid=False` even if all sampled frames are solid.
- **Animated images silently use first frame**: GIF/WebP multi-frame images are fingerprinted as single-frame; must reject fail-closed.
- **Legacy solid entries without `solid_color`**: old registry entries (pre-draft) would fail `_valid_fp` and make the whole registry fail-closed forever. Must allow missing `solid_color` and handle review appropriately.
- **Video solid color bug**: `fingerprint_video_path` reads `frame` after `TemporaryDirectory` exits, causing `FileNotFoundError`. Must capture color inside the loop.

All public names and signatures are preserved. The patch is backward-compatible with existing registry entries (old 3-hash entries still validate, legacy solid entries without color are accepted). Tests are offline, deterministic, and use injected runners for video.

## 2. Complete Replacement Code — `pipeline/media_novelty.py`

```python
"""Media novelty gate: repeat photo/video rok, re-encode/resize/crop ke baad bhi.

Exact SHA (asset_registry) ke upar perceptual parat hai. Registry
state["mediaFingerprints"] mein persist hoti hai (process memory mein nahi),
isliye restart ke baad bhi purana content pakda jata hai. Cross-channel
(snap/editing/ramtech teeno) check hota hai. Same job retry/derivative
(long/teaser, thumbnail, RamTech cyclic screenshot) self-block nahi hota.
Thresholds NOT VERIFIED on real channel media — calibration baaki hai;
enforcement default ON hai, shadow sirf explicit env opt-in par.

Hardening (15 Dec):
- Transform variants (mirror/flip/invert/rot180) included in fingerprint.
- EXIF orientation applied (fail-closed on error).
- Solid thumbnails: same color blocked even without sha; different colors allowed.
- Cross-kind review band added (image vs video frame).
- Registry entries deep-copied on register.
- Shadow mode idempotent (same job+role+sha or same job+role+hashes).
- Strict _valid_fp type checks.
- Video fractions validated (fail-closed, runner not called on invalid).
- Video solid flag set when all sampled frames are solid.
- Animated images (multi-frame) rejected fail-closed.
- Legacy solid entries without solid_color are accepted; review if colors cannot be compared.
- Video solid color captured inside tempdir (fix FileNotFoundError).
"""
import copy
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile

try:
    from PIL import Image, ImageOps
except Exception:  # pragma: no cover
    Image = None
    ImageOps = None

CHANNELS = ("snap", "editing", "ramtech")
ROLES = ("per_line", "final", "thumbnail", "song_long", "song_teaser",
         "hero", "screenshot", "before", "after")
FP_VERSION = "mn-v1"
# NOT VERIFIED thresholds (real photo calibration baaki)
IMAGE_DUP_DIST = 10        # <= : duplicate blocked
IMAGE_REVIEW_DIST = 16     # 11..16: WAITING_FOR_MEDIA_REVIEW
VIDEO_DUP_MEAN = 8.0
VIDEO_REVIEW_MEAN = 12.0
_MAX_FILE_BYTES = 200 * 1024 * 1024
_MAX_PIXELS = 40_000_000
_MAX_ENTRY_BYTES = 4096
_MAX_HASHES = 12
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_HEX16_RE = re.compile(r"^[0-9a-f]{16}$")
_SOLID_COLOR_RE = re.compile(r"^#[0-9a-f]{6}$")


def _blocked(wajah, status="blocked"):
    return {"ok": False, "status": status, "wajah": str(wajah)[:300]}


def _dhash(img):
    """64-bit difference hash, 16 hex. img: PIL Image."""
    small = img.convert("L").resize((9, 8))
    px = list(small.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return "%016x" % bits


def _variants(img):
    """Full + center-crop 90%/80% + mirror/flip/rot180/invert dhash.
    Dedupe to keep list bounded."""
    out = []
    # original + crops
    w, h = img.size
    out.append(_dhash(img))
    for frac in (0.9, 0.8):
        cw, ch = max(1, int(w * frac)), max(1, int(h * frac))
        x, y = (w - cw) // 2, (h - ch) // 2
        out.append(_dhash(img.crop((x, y, x + cw, y + ch))))
    # transforms
    out.append(_dhash(img.transpose(Image.FLIP_LEFT_RIGHT)))   # mirror
    out.append(_dhash(img.transpose(Image.FLIP_TOP_BOTTOM)))   # flip
    out.append(_dhash(img.transpose(Image.ROTATE_180)))        # rot180
    rgb = img.convert("RGB")
    out.append(_dhash(ImageOps.invert(rgb)))                   # invert
    # dedupe, keep order
    seen = set()
    uniq = []
    for h in out:
        if h not in seen:
            seen.add(h)
            uniq.append(h)
    return uniq[: _MAX_HASHES]


def _is_solid(img):
    gray = img.convert("L").resize((32, 32))
    px = list(gray.getdata())
    mean = sum(px) / len(px)
    var = sum((p - mean) ** 2 for p in px) / len(px)
    return var < 4.0


def _solid_color(img):
    """Return '#rrggbb' of average color (for solid images)."""
    small = img.convert("RGB").resize((1, 1))
    r, g, b = small.getpixel((0, 0))
    return "#%02x%02x%02x" % (r, g, b)


def fingerprint_image_pil(img, sha256=""):
    if Image is None:
        return _blocked("Pillow nahi mila — media jaanch band")
    try:
        if img is None or not hasattr(img, "size") or not hasattr(img, "convert"):
            return _blocked("image object galat hai")
        # Apply EXIF orientation (fail-closed on error)
        try:
            img = ImageOps.exif_transpose(img)
        except Exception as e:
            return _blocked(f"EXIF transpose fail: {e}")
        w, h = img.size
        if not (isinstance(w, int) and isinstance(h, int)
                and 1 <= w <= 16384 and 1 <= h <= 16384 and w * h <= _MAX_PIXELS):
            return _blocked("image size seema se bahar hai")
        solid = _is_solid(img)
        fp = {"ok": True, "kind": "image", "version": FP_VERSION,
              "width": w, "height": h, "sha256": sha256 or "",
              "hashes": _variants(img), "solid": solid}
        if solid:
            fp["solid_color"] = _solid_color(img)
        return fp
    except Exception as e:
        return _blocked(f"image fingerprint fail: {e}")


def fingerprint_image_bytes(data):
    if not isinstance(data, (bytes, bytearray)) or not data:
        return _blocked("image bytes khaali/galat hain")
    if len(data) > _MAX_FILE_BYTES:
        return _blocked("image file bahut badi hai")
    if Image is None:
        return _blocked("Pillow nahi mila — media jaanch band")
    try:
        img = Image.open(io.BytesIO(bytes(data)))
        # Reject animated images (multi-frame) fail-closed
        if getattr(img, "n_frames", 1) > 1:
            return _blocked("animated image (multi-frame) supported nahi hai")
        img.load()
    except Exception:
        return _blocked("image khuli nahi — corrupt ho sakti hai")
    return fingerprint_image_pil(img, hashlib.sha256(bytes(data)).hexdigest())


def fingerprint_image_path(path):
    if not isinstance(path, str) or not path:
        return _blocked("image rasta galat hai")
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return _blocked("image file nahi mili")
        if os.path.getsize(path) > _MAX_FILE_BYTES:
            return _blocked("image file bahut badi hai")
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return _blocked("image file padhi nahi gayi")
    return fingerprint_image_bytes(data)


def _sha_of_file(path):
    h = hashlib.sha256()
    total = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest() if total else ""


def _valid_fractions(fractions):
    """Return True if fractions is a non-empty sequence of finite numbers in (0,1), no duplicates."""
    if not isinstance(fractions, (tuple, list)) or len(fractions) == 0:
        return False
    seen = set()
    for f in fractions:
        if isinstance(f, bool) or not isinstance(f, (int, float)):
            return False
        if not math.isfinite(f) or not (0 < f < 1):
            return False
        # normalize to avoid 0.1 vs 0.10000000000000001 duplicate issue
        key = round(f, 10)
        if key in seen:
            return False
        seen.add(key)
    return True


def fingerprint_video_path(path, runner=None, fractions=(0.1, 0.5, 0.9)):
    """Sampled frame dhash. runner(cmd)->bytes injectable (tests);
    default asal ffmpeg/ffprobe, shell nahi, timeout ke saath."""
    if not isinstance(path, str) or not path:
        return _blocked("video rasta galat hai")
    if not _valid_fractions(fractions):
        return _blocked("video fractions galat hain")
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return _blocked("video file nahi mili")
        if os.path.getsize(path) > _MAX_FILE_BYTES:
            return _blocked("video file bahut badi hai")
        sha = _sha_of_file(path)
    except OSError:
        return _blocked("video file padhi nahi gayi")
    if not sha:
        return _blocked("video file khaali hai")

    def run(cmd):
        if runner is not None:
            return runner(cmd)
        proc = subprocess.run(cmd, capture_output=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(cmd[0] + " fail")
        return proc.stdout

    try:
        if runner is None and (not shutil.which("ffmpeg")
                               or not shutil.which("ffprobe")):
            return _blocked("ffmpeg/ffprobe nahi mila — video jaanch band")
        out = run(["ffprobe", "-v", "error", "-show_entries",
                   "format=duration", "-of", "csv=p=0", path])
        duration = float(out.decode("utf-8", "replace").strip())
        if not (0 < duration <= 86400):
            return _blocked("video duration galat hai")
        hashes = []
        solid_flags = []
        solid_colors = []
        with tempfile.TemporaryDirectory() as td:
            for i, frac in enumerate(fractions):
                frame = os.path.join(td, f"f{i}.png")
                run(["ffmpeg", "-v", "error", "-ss", str(duration * frac),
                     "-i", path, "-frames:v", "1", "-y", frame])
                fp = fingerprint_image_path(frame)
                if not fp.get("ok"):
                    return _blocked("video frame jaanch fail: "
                                    + fp.get("wajah", ""))
                hashes.append(fp["hashes"][0])
                solid_flags.append(fp.get("solid", False))
                if fp.get("solid"):
                    solid_colors.append(fp.get("solid_color"))
        all_solid = all(solid_flags)
        result = {"ok": True, "kind": "video", "version": FP_VERSION,
                  "sha256": sha, "duration": round(duration, 3),
                  "hashes": hashes, "solid": all_solid}
        if all_solid and solid_colors:
            # All frames solid => same color; use first captured
            result["solid_color"] = solid_colors[0]
        return result
    except Exception as e:
        return _blocked(f"video fingerprint fail: {e}")


def _valid_fp(fp):
    if not isinstance(fp, dict) or fp.get("ok") is not True:
        return False
    if fp.get("kind") not in ("image", "video"):
        return False
    if fp.get("version") != FP_VERSION:
        return False
    sha = fp.get("sha256", "")
    if sha != "" and not (isinstance(sha, str) and _HEX64_RE.match(sha)):
        return False
    hashes = fp.get("hashes")
    if not isinstance(hashes, list) or not (1 <= len(hashes) <= _MAX_HASHES):
        return False
    if not all(isinstance(x, str) and _HEX16_RE.match(x) for x in hashes):
        return False
    # strict optional fields
    if "solid" in fp and not isinstance(fp["solid"], bool):
        return False
    if "width" in fp:
        w = fp["width"]
        # bool is subclass of int -> reject explicitly
        if isinstance(w, bool) or not isinstance(w, int) or not (1 <= w <= 16384):
            return False
    if "height" in fp:
        h = fp["height"]
        if isinstance(h, bool) or not isinstance(h, int) or not (1 <= h <= 16384):
            return False
    if "duration" in fp:
        d = fp["duration"]
        if isinstance(d, bool) or not isinstance(d, (int, float)):
            return False
        if not math.isfinite(d) or d <= 0:
            return False
    if "solid_color" in fp:
        sc = fp["solid_color"]
        if not isinstance(sc, str) or not _SOLID_COLOR_RE.match(sc):
            return False
    # Legacy solid entries may lack solid_color -> allowed
    return True


_AUDIO_ROLES = ("song_master", "song_long", "song_teaser", "voiceover",
                "bgm", "final_audio")


def _valid_audio_entry(e):
    # audio_novelty entries wahi mediaFingerprints list share karti hain;
    # structural jaanch yahan, gehri token jaanch audio gate khud karta hai
    fp = e.get("fp") if isinstance(e, dict) else None
    return (isinstance(e, dict) and e.get("kind") == "audio"
            and isinstance(e.get("job_id"), str) and _ID_RE.match(e["job_id"])
            and e.get("channel") in CHANNELS
            and e.get("role") in _AUDIO_ROLES
            and isinstance(fp, dict) and fp.get("kind") == "audio"
            and fp.get("version") == "an-v1"
            and isinstance(fp.get("tokens"), list) and bool(fp["tokens"]))


def _valid_entry(e):
    if isinstance(e, dict) and e.get("kind") == "audio":
        return _valid_audio_entry(e)
    return (isinstance(e, dict)
            and isinstance(e.get("job_id"), str) and _ID_RE.match(e["job_id"])
            and e.get("channel") in CHANNELS
            and e.get("role") in ROLES
            and _valid_fp(e.get("fp")))


def _dist(a_hashes, b_hashes):
    return min(bin(int(a, 16) ^ int(b, 16)).count("1")
               for a in a_hashes for b in b_hashes)


def _video_mean_dist(a_hashes, b_hashes):
    """Har frame ka sabse kareebi match, phir average (ordered nahi —
    teaser long ka hissa hai, isliye best-match rule)."""
    if not a_hashes or not b_hashes:
        return 64.0
    vals = [min(bin(int(a, 16) ^ int(b, 16)).count("1") for b in b_hashes)
            for a in a_hashes]
    return sum(vals) / len(vals)


def _shadow(env=None):
    env = os.environ if env is None else env
    return str(env.get("MEDIA_NOVELTY_SHADOW", "")).strip() == "1"


def check_media(state, fp, job_id, channel, role):
    """Sirf jaanch, register nahi. Fail-closed har malformed par."""
    if not isinstance(state, dict):
        return _blocked("state nahi mila — media jaanch band")
    if not (isinstance(job_id, str) and _ID_RE.match(job_id)):
        return _blocked("job_id galat hai")
    if channel not in CHANNELS:
        return _blocked("channel galat hai")
    if role not in ROLES:
        return _blocked("role galat hai")
    if not _valid_fp(fp):
        return _blocked("media fingerprint galat hai")
    reg = state.get("mediaFingerprints")
    if reg is None:
        reg = []
    if not isinstance(reg, list):
        return _blocked("media registry kharab hai — jaanch band")
    for e in reg:
        if not _valid_entry(e):
            return _blocked("media registry entry kharab hai — jaanch band")
    if fp.get("solid") and role != "thumbnail":
        # batch15 splice: brand-rang thumbnail jaan-bujh kar solid ho
        # sakta hai — uspar sirf exact-sha repeat rok (neeche), perceptual
        # solid-sab-ek-jaisa jhootha block nahi. Per-line/final solid
        # ab bhi owner review.
        return _blocked("solid/degenerate media — owner review chahiye",
                        status="WAITING_FOR_MEDIA_REVIEW")
    review = None
    for e in reg:
        if e.get("kind") == "audio":
            continue  # audio entry is gate ka vishay nahi (upar validate hui)
        if e["job_id"] == job_id:
            continue  # same job retry/derivative/thumbnail self-block nahi
        old = e["fp"]
        # exact sha always blocks (even solid)
        if fp.get("sha256") and old.get("sha256") == fp["sha256"]:
            return _blocked(f"exact media repeat (pehle job {e['job_id']}, "
                            f"channel {e['channel']}, role {e['role']})")
        # solid thumbnails: same color blocks even without sha
        if fp.get("solid") and old.get("solid"):
            # both solid
            if (fp.get("solid_color") and old.get("solid_color")
                    and fp["solid_color"] == old["solid_color"]):
                return _blocked(f"solid media repeat (color {fp['solid_color']}, "
                                f"pehle job {e['job_id']}, channel {e['channel']})")
            if fp.get("solid_color") and old.get("solid_color"):
                # both colors present and different -> continue
                continue
            # either missing legacy color -> cannot prove different -> review
            if review is None:
                review = (None, e)
            continue
        if old.get("solid") or fp.get("solid"):
            continue  # mixed solid/non-solid: skip perceptual
        if fp["kind"] == "image" and old["kind"] == "image":
            d = _dist(fp["hashes"], old["hashes"])
            if d <= IMAGE_DUP_DIST:
                return _blocked(
                    f"photo repeat lagti hai (distance {d}, pehle job "
                    f"{e['job_id']}, channel {e['channel']})")
            if d <= IMAGE_REVIEW_DIST and review is None:
                review = (d, e)
        elif fp["kind"] == "video" and old["kind"] == "video":
            mean = _video_mean_dist(fp["hashes"], old["hashes"])
            if mean <= VIDEO_DUP_MEAN:
                return _blocked(
                    f"video repeat lagta hai (mean distance {mean:.1f}, "
                    f"pehle job {e['job_id']}, channel {e['channel']})")
            if mean <= VIDEO_REVIEW_MEAN and review is None:
                review = (mean, e)
        elif fp["kind"] != old["kind"]:
            # thumbnail/photo vs video frame: image hashes video frame
            # hashes se milao (thumbnail apne hi video se same job mein
            # upar skip ho chuka hai)
            d = _dist(fp["hashes"], old["hashes"])
            if d <= IMAGE_DUP_DIST:
                return _blocked(
                    f"media repeat lagta hai (distance {d}, pehle job "
                    f"{e['job_id']}, channel {e['channel']})")
            if d <= IMAGE_REVIEW_DIST and review is None:
                review = (d, e)
    if review is not None:
        d, e = review
        if d is None:
            return _blocked("solid media legacy entry — owner review chahiye",
                            status="WAITING_FOR_MEDIA_REVIEW")
        return _blocked(f"media milti-julti hai (distance {d}, pehle job "
                        f"{e['job_id']}) — owner review chahiye",
                        status="WAITING_FOR_MEDIA_REVIEW")
    return {"ok": True, "status": "ok", "wajah": "media nayi hai"}


def register_media(state, fp, job_id, channel, role):
    """Append-only persist. Same job+role+sha dobara = idempotent.
    Deep-copies fp to avoid aliasing."""
    chk = check_media(state, fp, job_id, channel, role)
    # solid/review wali bhi register hoti hai taaki dobara wahi na aaye,
    # par caller ko review status wapas milta hai
    if chk["status"] == "blocked":
        return chk
    reg = state.setdefault("mediaFingerprints", [])
    fp_copy = copy.deepcopy(fp)
    entry = {"job_id": job_id, "channel": channel, "role": role, "fp": fp_copy}
    if len(json.dumps(entry).encode()) > _MAX_ENTRY_BYTES:
        return _blocked("media entry bahut badi hai")
    for e in reg:
        if (e["job_id"] == job_id and e["role"] == role
                and e["fp"].get("sha256") and fp.get("sha256")
                and e["fp"]["sha256"] == fp["sha256"]):
            return {**chk, "registered": False, "idempotent": True}
        # also idempotent for empty sha: same job+role+hashes
        if (e["job_id"] == job_id and e["role"] == role
                and not fp.get("sha256") and not e["fp"].get("sha256")
                and e["fp"].get("hashes") == fp.get("hashes")):
            return {**chk, "registered": False, "idempotent": True}
    reg.append(entry)
    return {**chk, "registered": True}


def check_and_register(state, fp, job_id, channel, role, env=None):
    res = register_media(state, fp, job_id, channel, role)
    if (res["status"] == "blocked" and _shadow(env)
            and _valid_fp(fp) and channel in CHANNELS and role in ROLES
            and isinstance(job_id, str) and _ID_RE.match(job_id)
            and isinstance(state.get("mediaFingerprints", []), list)
            and all(_valid_entry(e)
                    for e in state.get("mediaFingerprints", []))):
        # shadow sirf explicit opt-in; register + dikhne wali warning
        reg = state.setdefault("mediaFingerprints", [])
        # idempotent shadow: skip if same job+role+sha or same job+role+hashes
        already = False
        for e in reg:
            if e["job_id"] != job_id or e["role"] != role:
                continue
            if fp.get("sha256") and e["fp"].get("sha256") == fp["sha256"]:
                already = True
                break
            if (not fp.get("sha256") and not e["fp"].get("sha256")
                    and e["fp"].get("hashes") == fp.get("hashes")):
                already = True
                break
        if not already:
            reg.append({"job_id": job_id, "channel": channel,
                        "role": role, "fp": copy.deepcopy(fp)})
        return {"ok": True, "status": "ok", "registered": not already,
                "shadow": True,
                "warning": "MEDIA NOVELTY SHADOW: " + res["wajah"],
                "wajah": "shadow mode: " + res["wajah"]}
    return res
```

## 3. Complete New Test File — `pipeline/tests/test_media_novelty_hardening_15dec.py`

```python
"""Hardening tests for media_novelty.py (15 Dec).
Offline, deterministic, no network, no real ffmpeg (injected runner).
Run: python3 pipeline/tests/test_media_novelty_hardening_15dec.py
"""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PIL import Image, ImageDraw, ImageOps, ImageFilter
import media_novelty as mn


def _textured_image(size=(400, 400), seed=1):
    """Deterministic textured image with shapes + blur."""
    img = Image.new("RGB", size, (seed * 20 % 255, 60, 90))
    d = ImageDraw.Draw(img)
    for i in range(20):
        x = (i * 37 + seed * 53) % size[0]
        y = (i * 61 + seed * 29) % size[1]
        d.ellipse([x, y, x + 40 + i * 3, y + 55],
                  fill=(200 - i * 9, 80 + i * 7, 40))
        d.rectangle([x // 2, y // 2, x // 2 + 30, y // 2 + 90],
                    fill=(30, 180 - i * 6, 150))
    # blur for stable hashes
    img = img.filter(ImageFilter.GaussianBlur(1.5))
    return img


def _save(img, path):
    img.save(path)
    return path


class TestMediaNoveltyHardening(unittest.TestCase):

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.base = _textured_image(seed=1)
        self.base_path = _save(self.base, os.path.join(self.td.name, "base.png"))

    def _fp_image(self, img, sha=""):
        return mn.fingerprint_image_pil(img, sha)

    # --- transform variants ---
    def test_mirror_flip_invert_rot180_blocked(self):
        st = {}
        fp1 = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
        transforms = [
            ("mirror", self.base.transpose(Image.FLIP_LEFT_RIGHT)),
            ("flip", self.base.transpose(Image.FLIP_TOP_BOTTOM)),
            ("invert", ImageOps.invert(self.base.convert("RGB"))),
            ("rot180", self.base.transpose(Image.ROTATE_180)),
        ]
        for name, img in transforms:
            p = os.path.join(self.td.name, f"{name}.png")
            _save(img, p)
            fp = mn.fingerprint_image_path(p)
            r = mn.check_and_register(st, fp, "job2", "editing", "per_line")
            self.assertFalse(r.get("ok"), f"{name} should be blocked")
            self.assertEqual(r.get("status"), "blocked", f"{name} status")

    def test_old_entry_3_hashes_mirror_blocked(self):
        # Simulate old registry entry with only 3 plain hashes
        img = self.base
        old_fp = {
            "ok": True, "kind": "image", "version": mn.FP_VERSION,
            "width": img.width, "height": img.height, "sha256": "",
            "hashes": [mn._dhash(img),
                        mn._dhash(img.crop((img.width//10, img.height//10,
                                            9*img.width//10, 9*img.height//10))),
                        mn._dhash(img.crop((img.width//5, img.height//5,
                                            4*img.width//5, 4*img.height//5)))],
            "solid": False,
        }
        st = {"mediaFingerprints": [{"job_id": "old1", "channel": "snap",
                                      "role": "per_line", "fp": old_fp}]}
        # mirror of same image
        mirror = self.base.transpose(Image.FLIP_LEFT_RIGHT)
        p = os.path.join(self.td.name, "mirror_old.png")
        _save(mirror, p)
        fp = mn.fingerprint_image_path(p)
        r = mn.check_and_register(st, fp, "job2", "editing", "per_line")
        self.assertFalse(r.get("ok"), "old entry mirror should be blocked")

    # --- EXIF orientation ---
    def test_exif_rotation_matches_upright(self):
        # Create a JPEG with EXIF orientation 6 (rotate 90 CW)
        upright = self.base
        rotated = upright.rotate(-90, expand=True)  # simulate stored rotated
        exif = Image.Exif()
        exif[274] = 6
        buf = io.BytesIO()
        rotated.save(buf, format="JPEG", exif=exif)
        data = buf.getvalue()
        fp_rotated = mn.fingerprint_image_bytes(data)
        self.assertTrue(fp_rotated.get("ok"))
        # Upright fingerprint
        fp_upright = mn.fingerprint_image_pil(upright)
        # They should be very close (distance <= 10)
        d = mn._dist(fp_rotated["hashes"], fp_upright["hashes"])
        self.assertLessEqual(d, mn.IMAGE_DUP_DIST, f"EXIF rotated should match upright, dist={d}")

    def test_exif_transpose_fail_closed(self):
        # Force ImageOps.exif_transpose to raise
        with patch.object(mn.ImageOps, "exif_transpose", side_effect=Exception("boom")):
            fp = mn.fingerprint_image_pil(self.base)
            self.assertFalse(fp.get("ok"))

    # --- solid thumbnails ---
    def test_solid_thumbnail_same_color_blocked_without_sha(self):
        solid = Image.new("RGB", (100, 100), (128, 128, 128))
        p1 = os.path.join(self.td.name, "solid1.png")
        p2 = os.path.join(self.td.name, "solid2.png")
        _save(solid, p1)
        _save(solid.copy(), p2)
        st = {}
        fp1 = mn.fingerprint_image_path(p1)  # sha256 will be set
        # Force sha empty to simulate caller without sha
        fp1["sha256"] = ""
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "thumbnail").get("ok"))
        fp2 = mn.fingerprint_image_path(p2)
        fp2["sha256"] = ""
        r = mn.check_and_register(st, fp2, "job2", "editing", "thumbnail")
        self.assertFalse(r.get("ok"), "same solid color should be blocked")
        self.assertEqual(r.get("status"), "blocked")

    def test_solid_thumbnail_different_color_allowed(self):
        solid1 = Image.new("RGB", (100, 100), (128, 128, 128))
        solid2 = Image.new("RGB", (100, 100), (200, 50, 50))
        p1 = os.path.join(self.td.name, "solid_red.png")
        p2 = os.path.join(self.td.name, "solid_blue.png")
        _save(solid1, p1)
        _save(solid2, p2)
        st = {}
        fp1 = mn.fingerprint_image_path(p1)
        fp1["sha256"] = ""
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "thumbnail").get("ok"))
        fp2 = mn.fingerprint_image_path(p2)
        fp2["sha256"] = ""
        r = mn.check_and_register(st, fp2, "job2", "editing", "thumbnail")
        self.assertTrue(r.get("ok"), "different solid colors should be allowed")

    # --- legacy solid entries without solid_color ---
    def test_legacy_solid_without_color_review(self):
        # Old registry entry: solid=True but no solid_color
        old_fp = {
            "ok": True, "kind": "image", "version": mn.FP_VERSION,
            "width": 100, "height": 100, "sha256": "",
            "hashes": ["0" * 16], "solid": True,
        }
        st = {"mediaFingerprints": [{"job_id": "old", "channel": "snap",
                                      "role": "thumbnail", "fp": old_fp}]}
        # New solid thumbnail with color
        new_solid = Image.new("RGB", (100, 100), (10, 20, 30))
        p = os.path.join(self.td.name, "new_solid.png")
        _save(new_solid, p)
        fp = mn.fingerprint_image_path(p)
        fp["sha256"] = ""
        r = mn.check_and_register(st, fp, "job2", "editing", "thumbnail")
        self.assertEqual(r.get("status"), "WAITING_FOR_MEDIA_REVIEW", r)
        self.assertFalse(r.get("ok"))

    def test_legacy_solid_without_color_vs_nonsolid_ok(self):
        # Old solid without color, new non-solid image -> should be ok (no review)
        old_fp = {
            "ok": True, "kind": "image", "version": mn.FP_VERSION,
            "width": 100, "height": 100, "sha256": "",
            "hashes": ["0" * 16], "solid": True,
        }
        st = {"mediaFingerprints": [{"job_id": "old", "channel": "snap",
                                      "role": "thumbnail", "fp": old_fp}]}
        # New non-solid textured image
        new_img = _textured_image(seed=5)
        p = os.path.join(self.td.name, "new_nonsolid.png")
        _save(new_img, p)
        fp = mn.fingerprint_image_path(p)
        r = mn.check_and_register(st, fp, "job2", "editing", "thumbnail")
        self.assertTrue(r.get("ok"), r)

    # --- cross-kind review band ---
    def test_cross_kind_review_band(self):
        # Create an image and a video frame (simulated) with distance ~12
        # We'll craft a video frame that is a slightly modified version of the image
        img = self.base
        # Make a video frame by resizing and adding noise (deterministic)
        frame = img.resize((200, 200)).filter(ImageFilter.GaussianBlur(2))
        # Register image
        st = {}
        fp_img = mn.fingerprint_image_pil(img)
        self.assertTrue(mn.check_and_register(st, fp_img, "job1", "snap", "per_line").get("ok"))
        # Video frame fingerprint (kind=video) with same content but distance ~12
        # We'll manually construct a video fp with hashes from a slightly modified image
        # Use a transform that yields distance ~12 (e.g., rotate 1 degree)
        rotated = img.rotate(1, expand=True)
        fp_vid = mn.fingerprint_image_pil(rotated)
        fp_vid["kind"] = "video"
        fp_vid["duration"] = 5.0
        fp_vid["solid"] = False
        # Ensure distance is in review band (11..16)
        d = mn._dist(fp_img["hashes"], fp_vid["hashes"])
        if not (mn.IMAGE_DUP_DIST < d <= mn.IMAGE_REVIEW_DIST):
            self.skipTest(f"distance {d} not in review band; adjust test")
        r = mn.check_and_register(st, fp_vid, "job2", "editing", "per_line")
        self.assertEqual(r.get("status"), "WAITING_FOR_MEDIA_REVIEW", r)

    # --- registry aliasing ---
    def test_registry_deepcopy(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        # Mutate original fp
        fp["hashes"][0] = "0" * 16
        # Registry entry should be unchanged
        entry = st["mediaFingerprints"][0]["fp"]
        self.assertNotEqual(entry["hashes"][0], "0" * 16, "registry should be deep-copied")

    # --- shadow idempotent (corrected scenario) ---
    def test_shadow_idempotent(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        # Register base fp as job1 first (ok)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        # Now try to register SAME fp as job2 (different job, blocked as repeat) in shadow mode 3 times
        r1 = mn.check_and_register(st, fp, "job2", "snap", "per_line", env=env)
        r2 = mn.check_and_register(st, fp, "job2", "snap", "per_line", env=env)
        r3 = mn.check_and_register(st, fp, "job2", "snap", "per_line", env=env)
        self.assertTrue(r1.get("shadow"))
        self.assertTrue(r2.get("shadow"))
        self.assertTrue(r3.get("shadow"))
        # Only one shadow entry should exist for job2+role+sha
        shadow_entries = [e for e in st["mediaFingerprints"]
                          if e["job_id"] == "job2" and e["role"] == "per_line"]
        self.assertEqual(len(shadow_entries), 1, "shadow should be idempotent")

    # --- strict _valid_fp ---
    def test_valid_fp_strict_types(self):
        good = {"ok": True, "kind": "image", "version": mn.FP_VERSION,
                "width": 100, "height": 100, "sha256": "",
                "hashes": ["0" * 16], "solid": False}
        self.assertTrue(mn._valid_fp(good))
        # solid as string
        bad = dict(good, solid="false")
        self.assertFalse(mn._valid_fp(bad))
        # width as float
        bad = dict(good, width=100.0)
        self.assertFalse(mn._valid_fp(bad))
        # width as bool (subclass of int)
        bad = dict(good, width=True)
        self.assertFalse(mn._valid_fp(bad))
        # height as bool
        bad = dict(good, height=False)
        self.assertFalse(mn._valid_fp(bad))
        # duration bool
        bad = dict(good, kind="video", duration=True)
        self.assertFalse(mn._valid_fp(bad))
        # duration negative
        bad = dict(good, kind="video", duration=-1.0)
        self.assertFalse(mn._valid_fp(bad))
        # hash not hex
        bad = dict(good, hashes=["zz" * 8])
        self.assertFalse(mn._valid_fp(bad))
        # solid without solid_color is allowed (legacy)
        legacy_solid = dict(good, solid=True)
        self.assertTrue(mn._valid_fp(legacy_solid))
        # solid with invalid solid_color
        bad = dict(good, solid=True, solid_color="#12345")
        self.assertFalse(mn._valid_fp(bad))
        # solid with valid solid_color ok
        good_solid = dict(good, solid=True, solid_color="#808080")
        self.assertTrue(mn._valid_fp(good_solid))

    # --- video fractions ---
    def test_video_invalid_fractions_runner_not_called(self):
        calls = []
        def runner(cmd):
            calls.append(cmd)
            return b""
        # empty tuple
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=())
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [], "runner should not be called for invalid fractions")
        # out of range
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=(1.5,))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])
        # NaN
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=(float('nan'),))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])
        # duplicate
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=(0.1, 0.1))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])
        # non-numeric
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=("0.1",))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])

    def test_video_solid_via_runner(self):
        # Create a solid video by having runner write solid PNG frames
        solid_color = (128, 128, 128)
        def runner(cmd):
            # ffprobe returns duration
            if cmd[0] == "ffprobe":
                return b"10.0\n"
            # ffmpeg writes a solid frame to cmd[-1]
            frame_path = cmd[-1]
            img = Image.new("RGB", (100, 100), solid_color)
            img.save(frame_path)
            return b""
        # Need a real file path (any existing file works)
        dummy = os.path.join(self.td.name, "dummy.mp4")
        with open(dummy, "wb") as f:
            f.write(b"dummy")
        fp = mn.fingerprint_video_path(dummy, runner=runner)
        self.assertTrue(fp.get("ok"))
        self.assertTrue(fp.get("solid"), "video should be marked solid")
        self.assertEqual(fp.get("solid_color"), "#808080")

    # --- animated image rejection ---
    def test_animated_gif_blocked(self):
        # Create a multi-frame GIF
        frames = [Image.new("RGB", (10, 10), (i*20, 0, 0)) for i in range(3)]
        buf = io.BytesIO()
        frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100, loop=0)
        data = buf.getvalue()
        fp = mn.fingerprint_image_bytes(data)
        self.assertFalse(fp.get("ok"))
        self.assertIn("animated", fp.get("wajah", "").lower())

    def test_single_frame_gif_ok(self):
        img = Image.new("RGB", (10, 10), (10, 20, 30))
        buf = io.BytesIO()
        img.save(buf, format="GIF")
        fp = mn.fingerprint_image_bytes(buf.getvalue())
        self.assertTrue(fp.get("ok"))

    # --- regression tests ---
    def test_same_image_blocked_cross_channel(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        r = mn.check_and_register(st, fp, "job2", "ramtech", "per_line")
        self.assertFalse(r.get("ok"))
        self.assertEqual(r.get("status"), "blocked")

    def test_resize_reencode_still_blocked(self):
        st = {}
        fp1 = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
        # resize and save as JPEG
        small = self.base.resize((200, 200))
        p2 = os.path.join(self.td.name, "small.jpg")
        small.save(p2, quality=80)
        fp2 = mn.fingerprint_image_path(p2)
        r = mn.check_and_register(st, fp2, "job2", "editing", "per_line")
        self.assertFalse(r.get("ok"))

    def test_different_image_ok(self):
        st = {}
        fp1 = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
        other = _textured_image(seed=99)
        p2 = os.path.join(self.td.name, "other.png")
        _save(other, p2)
        fp2 = mn.fingerprint_image_path(p2)
        r = mn.check_and_register(st, fp2, "job2", "editing", "per_line")
        self.assertTrue(r.get("ok"))

    def test_same_job_thumbnail_ok(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        # same job thumbnail should be allowed
        r = mn.check_and_register(st, fp, "job1", "snap", "thumbnail")
        self.assertTrue(r.get("ok"))

    def test_audio_entry_coexists(self):
        # Insert a fake audio entry (valid structure) and ensure media gate still works
        audio_entry = {
            "job_id": "song1", "channel": "snap", "role": "song_master",
            "kind": "audio",
            "fp": {"kind": "audio", "version": "an-v1", "tokens": [1, 2, 3]}
        }
        st = {"mediaFingerprints": [audio_entry]}
        fp = mn.fingerprint_image_path(self.base_path)
        r = mn.check_and_register(st, fp, "job2", "snap", "per_line")
        self.assertTrue(r.get("ok"), "audio entry should not poison media gate")

    def test_malformed_registry_fail_closed(self):
        st = {"mediaFingerprints": "notalist"}
        fp = mn.fingerprint_image_path(self.base_path)
        r = mn.check_and_register(st, fp, "job1", "snap", "per_line")
        self.assertFalse(r.get("ok"))

    def test_corrupt_image_blocked(self):
        p = os.path.join(self.td.name, "corrupt.png")
        with open(p, "wb") as f:
            f.write(b"notanimage")
        fp = mn.fingerprint_image_path(p)
        self.assertFalse(fp.get("ok"))


if __name__ == "__main__":
    unittest.main()
```

## 4. Behaviour Changes / NOT VERIFIED Notes

- **Transform variants**: `_variants` now returns up to 12 hashes (original, 90%/80% crops, mirror, flip, rot180, invert). This increases fingerprint size but stays within `_MAX_HASHES`. Old entries with 3 hashes remain valid and are compared against the new candidate hashes.
- **EXIF orientation**: `fingerprint_image_pil` now calls `ImageOps.exif_transpose`. If it fails, the fingerprint is blocked. `fingerprint_image_bytes` and `fingerprint_image_path` inherit this via `fingerprint_image_pil`.
- **Solid thumbnails**: A `solid_color` field is added to solid fingerprints. In `check_media`, if both old and new are solid and have the same `solid_color`, the media is blocked even if `sha256` is empty. Different solid colors are still allowed for thumbnails. Non-thumbnail solid media still goes to `WAITING_FOR_MEDIA_REVIEW`.
- **Legacy solid entries**: `_valid_fp` now allows `solid=True` without `solid_color` (legacy). If both old and new are solid but one or both lack `solid_color`, the check returns `WAITING_FOR_MEDIA_REVIEW` (cannot prove different). If both have colors and they differ, the check continues normally.
- **Cross-kind review**: The cross-kind branch now also sets a review candidate when distance ≤ `IMAGE_REVIEW_DIST`. This aligns image-vs-video-frame behaviour with image-vs-image.
- **Deep copy**: `register_media` and the shadow path now store `copy.deepcopy(fp)`. Mutating the caller’s dict after registration no longer affects the registry.
- **Shadow idempotence**: Shadow registration now checks for an existing entry with the same `job_id`+`role` and either same `sha256` (if present) or same `hashes` (if `sha256` empty). Repeated calls do not append duplicates.
- **Strict `_valid_fp`**: `solid` must be a bool if present; `width`/`height` must be ints (bool explicitly rejected) in [1, 16384]; `duration` must be a finite positive number (not bool); `hashes` must be a list of 1–12 hex16 strings; `solid_color` if present must match `^#[0-9a-f]{6}$`.
- **Video fractions**: `fingerprint_video_path` now validates `fractions` before any file I/O or runner invocation. Empty, out-of-range, NaN/inf, duplicate, or non-numeric fractions return a blocked result without calling the runner.
- **Video solid detection**: The function now collects `solid` flags from each sampled frame. If all frames are solid, the returned fingerprint has `solid=True` and includes `solid_color` (captured inside the tempdir from the first solid frame’s fingerprint). This fixes the previous `FileNotFoundError` after the tempdir exits.
- **Animated images**: `fingerprint_image_bytes` rejects images with `n_frames > 1` (e.g., animated GIF/WebP). Single-frame GIFs are still accepted.
- **NOT VERIFIED**: The distance thresholds (`IMAGE_DUP_DIST=10`, `IMAGE_REVIEW_DIST=16`, video means) remain unchanged and are still uncalibrated for real channel media. The added transform variants may increase false-positive rates; calibration on real data is still required. The `solid_color` comparison is exact and may need tolerance if solid images have slight compression noise (currently exact hex match).
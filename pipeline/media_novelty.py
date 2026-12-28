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
- Run #60: kabhi done/approval/published na hue purane job ki entry
  stale-skip (novelty_registry kasauti; orphan/import-fail par rok).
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


# --- cover frame selection (Batch28, Mercury COVER-FRAME draft apply) ---
# Draft ke jo hisse asal code se nahi mile, woh REJECT hue:
# - cv2/Haar face score: cv2 na installed hai na requirements-render.txt
#   mein hai; thumbnail_engine khud kehta hai "cv2 uplabdh nahi".
#   Nakli face daava nahi — scoring PIL+numpy (asal deps) se hai,
#   weights dobara baante: sharpness 0.6 + text-safe 0.4.
# - select_cover_frame(path, duration): caller ka diya duration
#   bharosemand nahi; asal pattern fingerprint_video_path jaisa hai —
#   ffprobe se khud duration, runner injectable (tests).
# - Return shape module ke _blocked/{ok,status,wajah} se milaya gaya.
# COVER_MIN_TOTAL asal channel media par calibrate NAHI hua (NOT
# VERIFIED) — threshold draft ka hi hai, gate dheela nahi kiya.
COVER_FRACTIONS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
COVER_W_SHARPNESS = 0.6
COVER_W_TEXT_SAFE = 0.4
COVER_MIN_TOTAL = 0.30
COVER_TARGET_RATIO = 9.0 / 16.0


def _cover_scores(img):
    """(sharpness, text_safe) 0..1, PIL+numpy se. Laplacian variance
    sharpness; upar/neeche caption band mein edge density zyada =
    wahan pehle se text hone ka sanket = text_safe kam (heuristic,
    OCR nahi — NOT VERIFIED asal reel frames par)."""
    import numpy as np
    gray_img = img.convert("L")
    if gray_img.width > 640:
        gray_img = gray_img.resize(
            (640, max(1, round(gray_img.height * 640 / gray_img.width))))
    g = np.asarray(gray_img, dtype=np.float64)
    if g.shape[0] < 3 or g.shape[1] < 3:
        return 0.0, 0.0
    lap = (-4.0 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1]
           + g[1:-1, :-2] + g[1:-1, 2:])
    sharpness = min(float(lap.var()) / 500.0, 1.0)
    gx = np.abs(np.diff(g, axis=1))
    gy = np.abs(np.diff(g, axis=0))
    edge = np.zeros_like(g)
    edge[:, :-1] += gx
    edge[:-1, :] += gy
    h = g.shape[0]
    band = max(1, int(h * 0.15))
    density = max(float((edge[:band] > 32).mean()),
                  float((edge[h - band:] > 32).mean()))
    text_safe = max(0.0, 1.0 - density * 5.0)
    return sharpness, text_safe


def _cover_crop_9_16(img):
    """Center-x, upar-bias-y 9:16 crop (thumbnail_engine ke
    _cover_crop_box wala siddhant: chehra upar hota hai, centre
    crop sir kaat deta hai). Upscale kabhi nahi."""
    w, h = img.size
    if w / h > COVER_TARGET_RATIO:
        new_w, new_h = max(1, int(h * COVER_TARGET_RATIO)), h
        x, y = (w - new_w) // 2, 0
    else:
        new_w, new_h = w, max(1, int(w / COVER_TARGET_RATIO))
        x, y = 0, (h - new_h) // 3
    return img.crop((x, y, x + new_w, y + new_h))


def select_cover_frame(path, runner=None):
    """Video se best cover frame chuno + 9:16 cover PNG banao.
    Fail-closed har kadam par: galat path/symlink/badi file, ffmpeg/
    ffprobe na mile, frame extract/read fail, saare frame solid, ya
    best score COVER_MIN_TOTAL se kam = {ok:False,...} blocked.
    Consumer (posting/IG cover) abhi wired NAHI — NOT VERIFIED."""
    if Image is None:
        return _blocked("Pillow nahi mila — cover jaanch band")
    try:
        import numpy  # noqa: F401  (scoring dep; na mile toh band)
    except Exception:
        return _blocked("numpy nahi mila — cover scoring band")
    if not isinstance(path, str) or not path:
        return _blocked("video rasta galat hai")
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return _blocked("video file nahi mili")
        if os.path.getsize(path) > _MAX_FILE_BYTES:
            return _blocked("video file bahut badi hai")
        if os.path.getsize(path) == 0:
            return _blocked("video file khaali hai")
    except OSError:
        return _blocked("video file padhi nahi gayi")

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
            return _blocked("ffmpeg/ffprobe nahi mila — cover jaanch band")
        out = run(["ffprobe", "-v", "error", "-show_entries",
                   "format=duration", "-of", "csv=p=0", path])
        duration = float(out.decode("utf-8", "replace").strip())
        if not (0 < duration <= 86400):
            return _blocked("video duration galat hai")
        best = None
        solid_skipped = 0
        with tempfile.TemporaryDirectory() as td:
            for i, frac in enumerate(COVER_FRACTIONS):
                frame = os.path.join(td, f"cover_{i}.png")
                run(["ffmpeg", "-v", "error", "-ss", str(duration * frac),
                     "-i", path, "-frames:v", "1", "-y", frame])
                if not os.path.isfile(frame):
                    return _blocked(
                        f"cover frame extract fail at frac={frac}")
                fp = fingerprint_image_path(frame)
                if not fp.get("ok"):
                    return _blocked("cover frame jaanch fail: "
                                    + fp.get("wajah", ""))
                if fp.get("solid"):
                    solid_skipped += 1
                    continue
                with Image.open(frame) as im:
                    im.load()
                    img = im.convert("RGB")
                if img.width < 16 or img.height < 16:
                    return _blocked("cover frame bahut chhota hai")
                sharpness, text_safe = _cover_scores(img)
                total = (COVER_W_SHARPNESS * sharpness
                         + COVER_W_TEXT_SAFE * text_safe)
                if best is None or total > best["total"]:
                    best = {"img": img, "frac": frac,
                            "sharpness": sharpness,
                            "text_safe": text_safe, "total": total}
        if best is None:
            return _blocked("saare cover frame solid hain — cover nahi")
        if best["total"] < COVER_MIN_TOTAL:
            return _blocked(
                f"koi acceptable cover frame nahi mila "
                f"(best {best['total']:.3f} < {COVER_MIN_TOTAL})")
        cover = _cover_crop_9_16(best["img"])
        buf = io.BytesIO()
        cover.save(buf, format="PNG")
        return {"ok": True, "status": "ok",
                "cover_png": buf.getvalue(),
                "width": cover.width, "height": cover.height,
                "selected_frac": best["frac"],
                "solid_skipped": solid_skipped,
                "scores": {"sharpness": round(best["sharpness"], 4),
                           "text_safe": round(best["text_safe"], 4),
                           "total": round(best["total"], 4)}}
    except Exception as e:
        return _blocked(f"cover frame fail: {e}")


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
    # A31: min-of-49 (7 variant x 7) alag photo ko kareeb le aata
    # tha. Block faisla primary-primary distance par; variant-min
    # sirf review band ke liye (_dist_variant).
    return bin(int(a_hashes[0], 16) ^ int(b_hashes[0], 16)).count("1")


def _dist_variant(a_hashes, b_hashes):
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


def _stale_entry_skip(state, entry, cache, job_id=""):
    """A33: ek stale kasauti (novelty_registry.stale_entry_skip).
    Orphan/import-fail = skip nahi, rok barkarar."""
    key = (str(entry.get("job_id") or ""),
           str(entry.get("post_id") or ""))
    if key in cache:
        return cache[key]
    try:
        try:
            from novelty_registry import stale_entry_skip as _ses
        except ImportError:
            from .novelty_registry import stale_entry_skip as _ses
        stale = _ses(state, entry, job_id) is True
    except Exception:
        stale = False
    cache[key] = stale
    return stale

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
    # A32 + Guarantee-B item 5: ek kharab entry sab channel /
    # har gaana band nahi karegi — woh quarantine mein wajah
    # samet, baaki jaanch chalegi, apne channel ki ho tab bhi.
    # Apni (candidate job ki) kharab entry fail-closed rahegi,
    # aur candidate se exact-sha / near-duplicate milti kharab
    # entry bhi quarantine nahi hogi — woh repeat chhupa sakti
    # hai, wahan block barkarar hai.
    _bad = [e for e in reg if not _valid_entry(e)]
    if _bad:
        if any(isinstance(e, dict) and e.get("job_id") == job_id
               for e in _bad):
            return _blocked("apni media registry entry kharab hai")
        for _e in _bad:
            _fp = _e.get("fp") if isinstance(_e, dict) else None
            if not isinstance(_fp, dict):
                continue
            if fp.get("sha256") and _fp.get("sha256") == fp["sha256"]:
                return _blocked(
                    "media registry entry kharab hai par exact sha "
                    "candidate se milta hai — repeat band")
            _hashes = _fp.get("hashes")
            if isinstance(_hashes, list) and _hashes and all(
                    isinstance(x, str) and _HEX16_RE.match(x)
                    for x in _hashes) and not fp.get("solid"):
                try:
                    if _dist(fp["hashes"], _hashes) <= IMAGE_DUP_DIST:
                        return _blocked(
                            "media registry entry kharab hai par "
                            "photo candidate se near-duplicate hai "
                            "— repeat band")
                except Exception:
                    pass  # C49:quarantine-near-dup-probe
        quar = state.get("noveltyQuarantine")
        if not isinstance(quar, list):
            quar = []
        if len(quar) + len(_bad) > 200:
            return _blocked(
                "quarantine bhara hai — owner_clear_quarantine "
                "chalao, media jaanch band")
        quar.extend({"entry": e, "wajah": "media entry malformed"}
                    for e in _bad)
        state["noveltyQuarantine"] = quar
        reg = [e for e in reg if _valid_entry(e)]
        state["mediaFingerprints"] = reg
    if fp.get("solid") and role != "thumbnail":
        # batch15 splice: brand-rang thumbnail jaan-bujh kar solid ho
        # sakta hai — uspar sirf exact-sha repeat rok (neeche), perceptual
        # solid-sab-ek-jaisa jhootha block nahi. Per-line/final solid
        # ab bhi owner review.
        return _blocked("solid/degenerate media — owner review chahiye",
                        status="WAITING_FOR_MEDIA_REVIEW")
    review = None
    _stale_cache = {}
    # A34 window: perceptual aakhiri 60/channel; exact sha poori
    # registry. A35 niyam likha: exact repeat cross-channel block;
    # perceptual near sirf apne channel mein (snap photo ramtech
    # ko nahi rokegi); thumbnail sirf thumbnail/final se takrayega.
    _perc_ids = set()
    try:
        try:
            from novelty_registry import window_entries as _we
        except ImportError:
            from .novelty_registry import window_entries as _we
        _perc_ids = set()
        for _ch in {e.get('channel') for e in reg
                    if isinstance(e, dict)}:
            _perc_ids |= {id(e) for e in _we(reg, _ch)}
    except Exception:
        _perc_ids = {id(e) for e in reg}
    for e in reg:
        if e.get("kind") == "audio":
            continue  # audio entry is gate ka vishay nahi (upar validate hui)
        if e["job_id"] == job_id:
            continue  # same job retry/derivative/thumbnail self-block nahi
        if _stale_entry_skip(state, e, _stale_cache, job_id):
            continue  # kabhi approval na hui koshish rok nahi (upar)
        if str(e["job_id"]).startswith("test-reel-"):
            # Run #57 test-reel asal short rok raha tha, par publish
            # ho chuki test-reel ki copy pass nahi hogi (audit Hole 1):
            # skip sirf jab purana test job done/approved/published/
            # ready na ho aur approval_pending na ho.
            _old_done = False
            for _coll in ("generation_jobs", "posts"):
                for _it in state.get(_coll) or []:
                    if (isinstance(_it, dict)
                            and str(_it.get("id") or "") == e["job_id"]
                            and ({str(_it.get(k) or "").strip().lower()
                                  for k in ("generation_status", "status")}
                                 & {"done", "approved", "published",
                                    "ready"}
                                 or _it.get("approval_pending"))):
                        _old_done = True
            if not _old_done:
                continue
        old = e["fp"]
        # exact sha always blocks (even solid)
        if fp.get("sha256") and old.get("sha256") == fp["sha256"]:
            return _blocked(f"exact media repeat (pehle job {e['job_id']}, "
                            f"channel {e['channel']}, role {e['role']})")
        if id(e) not in _perc_ids:
            continue  # exact upar ho gaya; perceptual window bahar
        if role == "thumbnail" and e.get("role") not in (
                "thumbnail", "final"):
            continue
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
            _vd = _dist_variant(fp["hashes"], old["hashes"])
            if _vd <= 4:
                return _blocked(
                    f"photo repeat lagti hai (variant distance {_vd}, "
                    f"pehle job {e['job_id']}, channel {e['channel']})")
            if d <= IMAGE_REVIEW_DIST and review is None:
                review = (d, e)
            elif review is None and _vd <= IMAGE_DUP_DIST:
                review = (_vd, e)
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
            and isinstance(state, dict)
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

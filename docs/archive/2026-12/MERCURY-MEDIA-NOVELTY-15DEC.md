# Mercury draft — media novelty: photo/video repeat rok (15 Dec 2026)

## Gap (asal code se verify)
- `asset_registry.check/register` sirf EXACT sha repeat rokta hai; re-encode/resize/crop wali wahi photo/video naya sha lekar nikal jati hai.
- `generation_jobs` novelty candidate mein visual/audio sirf TEXT prompt hai, asal media bytes nahi.
- Per-line photos (`reel_factory.backgrounds(job,n_lines,out_dir,lines=None)` -> `(imgs,label)`, imgs = PIL Image list) kahin register/check nahi hoti.
- `thumbnail_sha`/`audio_sha` asset meta mein store hote hain, repeat check kabhi nahi.
- Owner niyam: koi content repeat nahi, photos/videos bhi nahi, teeno channel (snap/editing/ramtech) mein.

## Mercury rounds aur chook
- Round 1 (19,078 token): tests 6 FAIL par runner exit 0 (false pass); alag thumbnail bhi block (probe proof); malformed registry fail-open; DHASH_BITS=72 galat; shadow default ON; invent anchor `_finalize_job`.
- Round 2 corrected (24,149 token): apne tests 15/15 PASS, par API badal diya — registry process-memory `MemoryStore` mein (restart par ud jayegi), state shape invent, threshold distance<=2 itna sakht ki crop (distance 8) nikal gaya, corrupt/missing par raise (fail-closed dict nahi), asal ffmpeg env-gate ke peeche raise.
- Final neeche wala code Mercury dhaanche par Muse splice-sudhaara hai: registry `state["mediaFingerprints"]` mein persist, dhash full+center-crop 90/80 variants, duplicate <=10 / review 11-16, video sampled-frame mean <=8 / review <=12, same-job retry/derivative/thumbnail self-block nahi, solid -> WAITING_FOR_MEDIA_REVIEW, har malformed fail-closed, enforcement default ON (shadow sirf `MEDIA_NOVELTY_SHADOW=1` explicit, register+warning ke saath, invalid fp par shadow bhi nahi).

## Jaanch (offline asal run, /tmp splice)
- `pipeline/tests/test_media_novelty.py` **20/20 PASS**, exit 0; fail par exit 1.
- Asal synthetic photo: resize+JPEG aur crop+JPEG cross-channel blocked; alag thumbnail allowed; wahi thumbnail dusre job par blocked; solid review; corrupt/missing/malformed-registry/bad-channel fail-closed; PIL-object API ok.
- Asal ffmpeg video (testsrc2): re-encode+scale wahi video dusre job par blocked/review; same job teaser allowed.
- Shadow invalid-fp probe: blocked, registry poison nahi hua.

## NOT VERIFIED / calibration
- Thresholds real channel photos/videos par calibrated NAHI hain. Apply ke baad pehle asal per-line photos + purane READY reel frames par distance distribution naapna hoga; tab tak borderline band review mein jata hai, chup-chaap pass nahi.
- Audio perceptual fingerprint is draft mein NAHI hai (exact audio_sha check bhi abhi wiring mein jodna hoga — asset meta wala).
- Rotation/flip/tez crop par dhash bach sakta hai; ye seema saaf hai.

## Integration patch notes (apply nahi hua — Phase 4 batch chal raha hai)
1. Naya `pipeline/media_novelty.py` + test (neeche poora code).
2. `app.js` + `deploy/app.js`: seed/migrate mein `mediaFingerprints:[]` (noveltyEvents ki tarah, dono identical).
3. `supabase_sync._rebase_state`: `mediaFingerprints` union-merge (novelty keys ki tarah), malformed par conflict fail-closed; `postingFinalOk` fresh barkarar.
4. Per-line: `backgrounds()` ke baad har PIL img par `fingerprint_image_pil` + `check_and_register(state,fp,cid,ch,"per_line")`; blocked/review par generation blocked/waiting, reservation release (waiting par rakho — maujooda niyam). RamTech cyclic screenshot same-job allowed hai, cross-job blocked hoga — owner ko apply par batana hai.
5. Final MP4/song long/teaser/thumbnail: `asset_registry.register` se PEHLE `fingerprint_video_path`/`fingerprint_image_path` + check_and_register (role final/song_long/song_teaser/thumbnail); blocked par `generation_status=blocked`, novelty commit nahi.
6. Apply order: module+test -> app seed -> supabase merge -> generation wiring -> poori offline suite -> laptop copy/test/commit -> Rishabh push -> exact-SHA CI. Rollback: wiring revert, module delete; `mediaFingerprints` entries harmless rahengi.

## Poora code — pipeline/media_novelty.py
```python
"""Media novelty gate: repeat photo/video rok, re-encode/resize/crop ke baad bhi.

Exact SHA (asset_registry) ke upar perceptual parat hai. Registry
state["mediaFingerprints"] mein persist hoti hai (process memory mein nahi),
isliye restart ke baad bhi purana content pakda jata hai. Cross-channel
(snap/editing/ramtech teeno) check hota hai. Same job retry/derivative
(long/teaser, thumbnail, RamTech cyclic screenshot) self-block nahi hota.
Thresholds NOT VERIFIED on real channel media — calibration baaki hai;
enforcement default ON hai, shadow sirf explicit env opt-in par.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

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
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_HEX16_RE = re.compile(r"^[0-9a-f]{16}$")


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
    """Full + center-crop 90%/80% dhash — crop karke bachna mushkil."""
    w, h = img.size
    out = [_dhash(img)]
    for frac in (0.9, 0.8):
        cw, ch = max(1, int(w * frac)), max(1, int(h * frac))
        x, y = (w - cw) // 2, (h - ch) // 2
        out.append(_dhash(img.crop((x, y, x + cw, y + ch))))
    return out


def _is_solid(img):
    gray = img.convert("L").resize((32, 32))
    px = list(gray.getdata())
    mean = sum(px) / len(px)
    var = sum((p - mean) ** 2 for p in px) / len(px)
    return var < 4.0


def fingerprint_image_pil(img, sha256=""):
    if Image is None:
        return _blocked("Pillow nahi mila — media jaanch band")
    try:
        if img is None or not hasattr(img, "size") or not hasattr(img, "convert"):
            return _blocked("image object galat hai")
        w, h = img.size
        if not (isinstance(w, int) and isinstance(h, int)
                and 1 <= w <= 16384 and 1 <= h <= 16384 and w * h <= _MAX_PIXELS):
            return _blocked("image size seema se bahar hai")
        return {"ok": True, "kind": "image", "version": FP_VERSION,
                "width": w, "height": h, "sha256": sha256 or "",
                "hashes": _variants(img), "solid": _is_solid(img)}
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


def fingerprint_video_path(path, runner=None, fractions=(0.1, 0.5, 0.9)):
    """Sampled frame dhash. runner(cmd)->bytes injectable (tests);
    default asal ffmpeg/ffprobe, shell nahi, timeout ke saath."""
    if not isinstance(path, str) or not path:
        return _blocked("video rasta galat hai")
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
        return {"ok": True, "kind": "video", "version": FP_VERSION,
                "sha256": sha, "duration": round(duration, 3),
                "hashes": hashes, "solid": False}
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
    if not isinstance(hashes, list) or not (1 <= len(hashes) <= 8):
        return False
    return all(isinstance(x, str) and _HEX16_RE.match(x) for x in hashes)


def _valid_entry(e):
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
    if fp.get("solid"):
        return _blocked("solid/degenerate media — owner review chahiye",
                        status="WAITING_FOR_MEDIA_REVIEW")
    review = None
    for e in reg:
        if e["job_id"] == job_id:
            continue  # same job retry/derivative/thumbnail self-block nahi
        old = e["fp"]
        if fp.get("sha256") and old.get("sha256") == fp["sha256"]:
            return _blocked(f"exact media repeat (pehle job {e['job_id']}, "
                            f"channel {e['channel']}, role {e['role']})")
        if old.get("solid"):
            continue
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
    if review is not None:
        d, e = review
        return _blocked(f"media milti-julti hai (distance {d}, pehle job "
                        f"{e['job_id']}) — owner review chahiye",
                        status="WAITING_FOR_MEDIA_REVIEW")
    return {"ok": True, "status": "ok", "wajah": "media nayi hai"}


def register_media(state, fp, job_id, channel, role):
    """Append-only persist. Same job+role+sha dobara = idempotent."""
    chk = check_media(state, fp, job_id, channel, role)
    # solid/review wali bhi register hoti hai taaki dobara wahi na aaye,
    # par caller ko review status wapas milta hai
    if chk["status"] == "blocked":
        return chk
    reg = state.setdefault("mediaFingerprints", [])
    entry = {"job_id": job_id, "channel": channel, "role": role, "fp": fp}
    if len(json.dumps(entry).encode()) > _MAX_ENTRY_BYTES:
        return _blocked("media entry bahut badi hai")
    for e in reg:
        if (e["job_id"] == job_id and e["role"] == role
                and e["fp"].get("sha256") and fp.get("sha256")
                and e["fp"]["sha256"] == fp["sha256"]):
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
        reg.append({"job_id": job_id, "channel": channel,
                    "role": role, "fp": fp})
        return {"ok": True, "status": "ok", "registered": True,
                "shadow": True,
                "warning": "MEDIA NOVELTY SHADOW: " + res["wajah"],
                "wajah": "shadow mode: " + res["wajah"]}
    return res
```

## Poora test — pipeline/tests/test_media_novelty.py
```python
"""Plain python3: python3 pipeline/tests/test_media_novelty.py"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import media_novelty as mn
from PIL import Image, ImageDraw

FAILS = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra if not cond else "")
    if not cond:
        FAILS.append(name)


def make_photo(path, variant=0):
    im = Image.new("RGB", (540, 960), (20, 40, 90))
    d = ImageDraw.Draw(im)
    if variant == 0:
        d.ellipse([100, 150, 440, 500], fill=(240, 180, 60))
        d.rectangle([60, 600, 480, 760], fill=(180, 40, 60))
        d.polygon([(270, 780), (120, 920), (420, 920)], fill=(40, 200, 160))
    else:
        d.rectangle([0, 0, 270, 960], fill=(240, 240, 240))
        d.ellipse([300, 600, 520, 900], fill=(20, 20, 200))
    im.save(path)
    return im


def main():
    td = tempfile.mkdtemp()
    im = make_photo(os.path.join(td, "orig.png"))
    im.resize((270, 480)).save(os.path.join(td, "small.jpg"), quality=70)
    im.crop((15, 20, 525, 940)).resize((540, 960)).save(
        os.path.join(td, "crop.jpg"), quality=80)
    make_photo(os.path.join(td, "diff.png"), variant=1)
    Image.new("RGB", (540, 960), (128, 128, 128)).save(
        os.path.join(td, "solid.png"))
    with open(os.path.join(td, "bad.png"), "wb") as f:
        f.write(b"not an image")

    fp = mn.fingerprint_image_path(os.path.join(td, "orig.png"))
    check("fingerprint ok", fp.get("ok") is True, str(fp))
    st = {}
    r = mn.check_and_register(st, fp, "job1", "snap", "per_line")
    check("first register ok", r["ok"] and r.get("registered"), str(r))
    check("persisted in state", len(st.get("mediaFingerprints", [])) == 1)
    r = mn.check_and_register(st, fp, "job1", "snap", "per_line")
    check("same job retry idempotent", r["ok"] and r.get("idempotent"), str(r))
    for name, ch in (("small.jpg", "editing"), ("crop.jpg", "ramtech")):
        r = mn.check_and_register(
            st, mn.fingerprint_image_path(os.path.join(td, name)),
            "job2", ch, "per_line")
        check(f"cross-channel repeat blocked {name}",
              r["status"] == "blocked", str(r))
    r = mn.check_and_register(
        st, mn.fingerprint_image_path(os.path.join(td, "diff.png")),
        "job3", "editing", "thumbnail")
    check("different thumbnail allowed", r["ok"], str(r))
    r = mn.check_and_register(
        st, mn.fingerprint_image_path(os.path.join(td, "orig.png")),
        "job4", "ramtech", "thumbnail")
    check("same thumbnail other job blocked", r["status"] == "blocked", str(r))
    r = mn.check_and_register(
        st, mn.fingerprint_image_path(os.path.join(td, "solid.png")),
        "job5", "snap", "per_line")
    check("solid routes review",
          r["status"] == "WAITING_FOR_MEDIA_REVIEW", str(r))
    check("corrupt fail-closed",
          mn.fingerprint_image_path(os.path.join(td, "bad.png"))["status"]
          == "blocked")
    check("missing fail-closed",
          mn.fingerprint_image_path(os.path.join(td, "nope.png"))["status"]
          == "blocked")
    check("malformed registry fail-closed",
          mn.check_media({"mediaFingerprints": ["garbage"]}, fp,
                         "job9", "snap", "per_line")["status"] == "blocked")
    check("bad channel fail-closed",
          mn.check_media({}, fp, "job9", "youtube", "per_line")["status"]
          == "blocked")
    # PIL object API (backgrounds imgs list)
    r = mn.check_and_register({}, mn.fingerprint_image_pil(im),
                              "jobA", "snap", "per_line")
    check("pil api ok", r["ok"], str(r))
    # shadow explicit only
    st2 = {}
    mn.check_and_register(st2, fp, "job1", "snap", "per_line")
    r = mn.check_and_register(st2, fp, "job2", "editing", "per_line",
                              env={"MEDIA_NOVELTY_SHADOW": "1"})
    check("shadow warns+registers", r["ok"] and r.get("warning"), str(r))
    r = mn.check_and_register(st2, fp, "job3", "editing", "per_line", env={})
    check("enforcement default on", r["status"] == "blocked", str(r))

    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        v1 = os.path.join(td, "v1.mp4")
        v2 = os.path.join(td, "v2.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x568:rate=10:duration=3",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", v1],
                       check=True, timeout=60)
        subprocess.run(["ffmpeg", "-v", "error", "-i", v1, "-vf",
                        "scale=160:284", "-c:v", "libx264", "-crf", "30",
                        "-y", v2], check=True, timeout=60)
        fv1 = mn.fingerprint_video_path(v1)
        fv2 = mn.fingerprint_video_path(v2)
        check("video fingerprint ok", fv1.get("ok") and fv2.get("ok"),
              str((fv1, fv2)))
        st3 = {}
        check("video first ok",
              mn.check_and_register(st3, fv1, "vj1", "editing", "final")["ok"])
        r = mn.check_and_register(st3, fv2, "vj2", "snap", "final")
        check("re-encoded video repeat blocked/review",
              r["status"] in ("blocked", "WAITING_FOR_MEDIA_REVIEW"), str(r))
        r = mn.check_and_register(st3, fv2, "vj1", "editing", "song_teaser")
        check("same job teaser allowed", r["ok"], str(r))
    else:
        print("SKIP video (ffmpeg nahi)")

    print(f"\n{len(FAILS)} fail")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
```

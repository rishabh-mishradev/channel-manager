"""Batch28 (BGM+cover lane): Mercury BGM-MOOD-MATCH + COVER-FRAME-SELECT
drafts — asal gap apply, invented (BPM/maj7/duck-envelope/cv2-Haar/
caller duration) reject. Chalao:
python3 pipeline/tests/test_apply_batch28_bgm_cover_15dec.py"""
import hashlib, io, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import media_novelty as mn
import reel_factory as rf
from PIL import Image, ImageFilter

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

def bed_hash(td, name, kind="shayari", **kw):
    p = os.path.join(td, name + ".wav")
    meta = rf.make_music_bed(kind, [2.0, 2.0], p, **kw)
    return hashlib.sha256(open(p, "rb").read()).hexdigest(), meta

with tempfile.TemporaryDirectory() as td:
    # mood=None byte-identical (Batch28 se PEHLE naapa hash)
    h, m = bed_hash(td, "legacy")
    chk("mood=None legacy byte-identical",
        h == "94d11df8f20ba1ac9aba37fe55fc9542a13ab88c7767c155e913aeb0c231590e"
        and "bed_mood" not in m)
    h, m = bed_hash(td, "seeded", seed="batch28-probe")
    chk("mood=None seeded byte-identical",
        h == "2f874383324d788134af6d0d44e8582afbc48997f70d86df6e67b6320b11ba83")

    for mood in ("sad", "comedy", "romantic"):
        h, m = bed_hash(td, mood, mood=mood, seed="s1")
        chk(f"mood={mood} valid+meta", m["bed_mood"] == mood)
    h_none, _ = bed_hash(td, "nomood", seed="s1")
    h_sad, _ = bed_hash(td, "sad2", mood="sad", seed="s1")
    h_sad_b, _ = bed_hash(td, "sad3", mood="sad", seed="s1")
    chk("mood asal mein bed badalta hai", h_sad != h_none)
    chk("mood+seed deterministic", h_sad == h_sad_b)

    for bad in ("angry", 123, True, "", "SAD"):
        try:
            bed_hash(td, "bad", mood=bad); ok = False
        except ValueError:
            ok = True
        chk(f"galat mood {bad!r} ValueError", ok)

    _, m = bed_hash(td, "clamp", kind="bakchodi", mood="sad", gain=5.0)
    chk("sad gain ceiling 0.7 clamp (sirf neeche)",
        m["bed_gain"] == 0.7 and m["mood_gain_clamped"] is True)
    _, m = bed_hash(td, "noclamp", mood="comedy", gain=0.5)
    chk("ceiling ke neeche gain waisa hi",
        m["bed_gain"] == 0.5 and m["mood_gain_clamped"] is False)
    try:
        bed_hash(td, "badgain", mood="sad", gain=-1); ok = False
    except ValueError:
        ok = True
    chk("mood+galat gain ValueError", ok)
    try:
        rf.make_music_bed("song", [], os.path.join(td, "e.wav"),
                          mood="comedy"); ok = False
    except ValueError:
        ok = True
    chk("mood+khaali durations ValueError", ok)

    # third bias asal triad par; romantic maj7 invent NAHI
    chk("sad=bakchodi major->minor third",
        rf._mood_chords("bakchodi", "sad")[0] == (48, 51, 55))
    chk("comedy=shayari minor->major third",
        rf._mood_chords("shayari", "comedy")[0] == (57, 61, 64))
    chk("romantic third waisa hi (maj7 reject)",
        rf._mood_chords("shayari", "romantic") == rf.CHORDS["shayari"])
    chk("BPM/duck daava profile mein nahi",
        "tempo_range" not in rf.MOOD_PROFILES["sad"]
        and "duck_db" not in rf.MOOD_PROFILES["sad"])

    src = open(os.path.join(os.path.dirname(__file__), "..",
                            "reel_factory.py"),
               encoding="utf-8").read()
    chk("render wiring job bed_mood opt-in",
        'mood=job.get("bed_mood")' in src)

# ---------------- cover frame ----------------
def checker(w=320, h=240, sq=16):
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            v = 255 if (x // sq + y // sq) % 2 else 0
            px[x, y] = (v, v, v)
    return img

def gradient(w=320, h=240):
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (x * 255 // w, y * 255 // h, 128)
    return img

sharp, _ = mn._cover_scores(checker())
blur, _ = mn._cover_scores(checker().filter(ImageFilter.GaussianBlur(6)))
chk("sharpness ranking sharp>blur", sharp > blur and sharp > 0.9)

banded = gradient()
px = banded.load()
for y in list(range(0, 36)) + list(range(204, 240)):
    for x in range(320):
        v = 255 if (x // 4) % 2 else 0
        px[x, y] = (v, v, v)
_, ts_clean = mn._cover_scores(gradient())
_, ts_banded = mn._cover_scores(banded)
chk("text-band penalty", ts_banded < ts_clean)

for name, size in (("landscape", (640, 360)), ("portrait", (360, 640)),
                   ("square", (400, 400))):
    c = mn._cover_crop_9_16(Image.new("RGB", size))
    chk(f"9:16 crop {name}", abs(c.width / c.height - 9 / 16) < 0.01
        and c.width <= size[0] and c.height <= size[1])

def make_video(td, name, frames):
    d = os.path.join(td, name + "_frames"); os.makedirs(d)
    for i, fr in enumerate(frames):
        fr.save(os.path.join(d, f"{i:03d}.png"))
    out = os.path.join(td, name + ".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "10",
                    "-i", os.path.join(d, "%03d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", out],
                   check=True, timeout=60)
    return out

with tempfile.TemporaryDirectory() as td:
    vid = make_video(td, "mix", [gradient()] * 20 + [checker()] * 20)
    r = mn.select_cover_frame(vid)
    chk("valid video cover ok", r.get("ok") is True
        and r["cover_png"][:8] == b"\x89PNG\r\n\x1a\n"
        and r["scores"]["total"] >= mn.COVER_MIN_TOTAL)
    chk("sharp aadha chuna gaya", r.get("selected_frac", 0) >= 0.5)
    chk("cover 9:16", abs(r["width"] / r["height"] - 9 / 16) < 0.01)
    img = Image.open(io.BytesIO(r["cover_png"]))
    chk("cover PNG khulta hai", img.size == (r["width"], r["height"]))

    solid = make_video(td, "solid",
                       [Image.new("RGB", (320, 240), (200, 30, 30))] * 20)
    r = mn.select_cover_frame(solid)
    chk("saare solid blocked", r.get("ok") is False and "solid" in r["wajah"])

    corrupt = os.path.join(td, "corrupt.mp4")
    open(corrupt, "wb").write(b"ye video nahi hai" * 100)
    chk("corrupt blocked", mn.select_cover_frame(corrupt).get("ok") is False)
    chk("missing blocked",
        mn.select_cover_frame(os.path.join(td, "nahi.mp4")).get("ok") is False)
    chk("galat path blocked", mn.select_cover_frame(123).get("ok") is False)
    link = os.path.join(td, "link.mp4"); os.symlink(vid, link)
    chk("symlink blocked", mn.select_cover_frame(link).get("ok") is False)

    def bad_runner(cmd):
        raise RuntimeError("ffmpeg fail")
    chk("runner fail blocked",
        mn.select_cover_frame(vid, runner=bad_runner).get("ok") is False)

    old = mn.COVER_MIN_TOTAL
    mn.COVER_MIN_TOTAL = 0.99
    try:
        r = mn.select_cover_frame(vid)
    finally:
        mn.COVER_MIN_TOTAL = old
    chk("min-total gate fail-closed", r.get("ok") is False)

for wf in ("nightly.yml", "checklist-ops.yml"):
    s = open(os.path.join(os.path.dirname(__file__), "..", "..",
                          ".github", "workflows", wf),
             encoding="utf-8").read()
    chk(f"posting taale {wf}", 'POSTING_ENABLED: "false"' in s
        and 'POSTING_NOT_BEFORE: "2026-12-17"' in s)

print(f"\n{len(fails)} FAIL" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)

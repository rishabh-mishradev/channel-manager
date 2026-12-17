"""Batch28 (photo+teaser lane): Mercury PHOTO-POST-45-RENDERER +
TEASER-BEST-SEGMENT drafts asal code se milakar apply. Invented
hisse reject: snapbakchod channel naam, banned_style_in(path),
placeholder JPEG, posting_enabled param, caption truncation,
in-memory novelty, alignment object-roop, score=total (avadhi,
shabd nahi), 1s grid.
Chalao: python3 pipeline/tests/test_apply_batch28_photo_teaser_15dec.py"""
import inspect
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_formats as cf
import song_video as sv
from PIL import Image, ImageDraw

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


tmp = tempfile.mkdtemp(prefix="batch28_")
out = os.path.join(tmp, "out")
os.makedirs(out)


def textured(path, base=(40, 60, 90), size=(900, 1100), seed=3):
    random.seed(seed)
    img = Image.new("RGB", size, base)
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = random.randint(0, size[0]), random.randint(0, size[1])
        r = random.randint(6, 70)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(random.randint(20, 160), random.randint(20, 140),
                        random.randint(30, 180)))
    img.save(path, quality=92)
    return path


photo = textured(os.path.join(tmp, "asal.jpg"))

# --- photo post: asal render ---
r = cf.render_photo_post(
    photo, "College ki asal kahani", "snap", out,
    source_prompt="ordinary Indian student at hostel desk, real life photo")
chk("photo ok 1080x1350 dry_run", r["status"] == "ok"
    and r["dimensions"] == (1080, 1350) and r["dry_run"] is True, str(r))
with Image.open(r["output_path"]) as im:
    chk("output asal JPEG 1080x1350, EXIF nahi", im.format == "JPEG"
        and im.size == (1080, 1350) and not dict(im.getexif()))
chk("contrast >=4.5", r["contrast_ratio"] >= 4.5, str(r["contrast_ratio"]))
chk("caption lines", r["caption_lines"] == ["College ki asal kahani"])
chk("novelty hash hex64", len(r["novelty_hash"]) == 64)

# apna hi pichhla render dobara (upload fail ke baad retry):
# idempotent ok, wahi file/hash, nayi file nahi banti. Asal duplicate
# gate seen_hashes hai — neeche r3 wahi jaanchta hai.
_files_before = sorted(os.listdir(out))
r2 = cf.render_photo_post(photo, "College ki asal kahani", "snap", out)
chk("apna render dobara idempotent ok", r2["status"] == "ok"
    and r2["output_path"] == r["output_path"]
    and r2["novelty_hash"] == r["novelty_hash"]
    and sorted(os.listdir(out)) == _files_before, str(r2))
out2 = os.path.join(tmp, "out2")
os.makedirs(out2)
r3 = cf.render_photo_post(photo, "College ki asal kahani", "snap", out2,
                          seen_hashes=[r["novelty_hash"]])
chk("seen_hashes duplicate reject, file nahi", r3["status"] == "rejected"
    and not os.listdir(out2), str(r3))
chk("seen_hashes galat reject", cf.render_photo_post(
    photo, "x", "snap", out2, seen_hashes=["junk"])["status"] == "rejected")

# --- photo gates fail-closed ---
chk("snapbakchod channel reject (asal naam snap hai)",
    cf.render_photo_post(photo, "x", "snapbakchod", out2)["status"]
    == "rejected")
chk("banned prompt reject", "banned" in cf.render_photo_post(
    photo, "x", "snap", out2,
    source_prompt="anime painting of a boy")["reason"])
solid = os.path.join(tmp, "solid.jpg")
Image.new("RGB", (800, 1000), (200, 30, 30)).save(solid)
chk("snap flat solid real-photo gate reject",
    cf.render_photo_post(solid, "x", "snap", out2)["status"] == "rejected")
chk("missing file reject", cf.render_photo_post(
    os.path.join(tmp, "nahi.jpg"), "x", "snap", out2)["status"] == "rejected")
txt = os.path.join(tmp, "photo.txt")
open(txt, "w").write("ye photo nahi hai")
chk("non-image reject", cf.render_photo_post(
    txt, "x", "editing", out2)["status"] == "rejected")
chk("output_dir galat reject", cf.render_photo_post(
    photo, "x", "snap", os.path.join(tmp, "gayab"))["status"] == "rejected")
big = os.path.join(tmp, "big.jpg")
with open(big, "wb") as f:
    f.truncate(51 * 1024 * 1024)
chk(">50MB reject", cf.render_photo_post(
    big, "x", "editing", out2)["status"] == "rejected")
link = os.path.join(tmp, "link.jpg")
os.symlink(photo, link)
chk("symlink reject", cf.render_photo_post(
    link, "x", "editing", out2)["status"] == "rejected")
long_cap = " ".join(["shabd"] * 80)  # 500-char gate ke andar, 4 line se zyada
rl = cf.render_photo_post(photo, long_cap, "editing", out2)
chk("lamba caption truncate nahi, reject", rl["status"] == "rejected"
    and "4 line" in rl["reason"], str(rl))
white = os.path.join(tmp, "white.jpg")
Image.new("RGB", (800, 1000), (255, 255, 255)).save(white)
rw = cf.render_photo_post(white, "Safed par safed", "editing", out2)
# Nightly #17: badhti scrim se safed photo bhi asal naap par
# contrast >=4.5 pass karegi, reject nahi (gate wahi, jhootha nahi).
chk("safed photo badhti scrim se contrast pass",
    rw["status"] == "ok" and rw["contrast_ratio"] >= 4.5, str(rw))
grey = os.path.join(tmp, "grey.jpg")
Image.new("RGB", (800, 1000), (160, 160, 160)).save(grey)
rg = cf.render_photo_post(grey, "Scrim wala caption", "editing", out2)
chk("scrim se contrast pass", rg["status"] == "ok"
    and rg["contrast_ratio"] >= 4.5, str(rg))
# 18 Dec Rishabh aadesh: khaali caption = saaf photo, patti nahi
_r_clean = cf.render_photo_post(
    textured(os.path.join(tmp, "dusri.jpg"), seed=9), "", "ramtech", out2)
chk("khaali caption saaf photo ok (18 Dec)",
    _r_clean["status"] == "ok" and _r_clean["caption_lines"] == [],
    str(_r_clean))
rh = cf.render_photo_post(textured(os.path.join(tmp, "teesri.jpg"), seed=11),
                          "मोहब्बत की कहानी", "snap", out2)
chk("devanagari caption ok", rh["status"] == "ok", str(rh))
chk("posting_enabled param hai hi nahi (taala bypass band)",
    "posting_enabled" not in inspect.signature(
        cf.render_photo_post).parameters)
for ch in ("snap", "ramtech", "editing"):
    chk(f"check_format {ch} photo_post", cf.check_format(ch, "photo_post"))
try:
    cf.check_format("snap", "painting")
    chk("painting ab bhi BAN", False)
except ValueError:
    chk("painting ab bhi BAN", True)

# --- teaser best segment ---
def alignment(specs):
    lines, alines = [], []
    for text, start, end in specs:
        words = text.split()
        step = (end - start) / len(words)
        lines.append(text)
        alines.append({"display_text": text, "start": start, "end": end,
                       "words": [{"display_word": w,
                                  "start": start + i * step,
                                  "end": start + (i + 1) * step}
                                 for i, w in enumerate(words)]})
    return lines, {"status": "ALIGNED", "lines": alines}


hook = " ".join(["aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh", "ii", "jj"])
lines, al = alignment([
    ("ek do", 0.0, 30.0), ("teen chaar", 30.0, 60.0),
    (hook, 60.0, 75.0), ("kk ll mm nn oo pp qq rr ss tt", 75.0, 90.0),
    ("aakhri line", 90.0, 120.0)])
off, segs, total, words = sv._teaser_segments(lines, al, 120.0, 30.0)
chk("teaser hook offset 60 chuna", off == 60.0, str(off))
chk("teaser segs hook lines", segs == [(2, 15.0), (3, 15.0)]
    and total == 30.0, str(segs))
chk("shabd samay segment-local", words[2][0]["start"] == 0.0,
    str(words.get(2)))

off0, segs0, _, _ = sv._teaser_segments(lines, None, 120.0, 30.0)
chk("alignment bina offset 0 estimated (grid invent nahi)",
    off0 == 0.0 and segs0[0][0] == 0)
lines_u, al_u = alignment([("ek do teen", 0.0, 30.0),
                           ("chaar paanch chhe", 30.0, 60.0),
                           ("saat aath nau", 60.0, 90.0)])
chk("tie par pehla offset", sv._teaser_segments(
    lines_u, al_u, 90.0, 30.0)[0] == 0.0)
lines_s, al_s = alignment([("ek do", 0.0, 10.0),
                           ("teen chaar", 10.0, 20.0)])
chk("window=poora audio offset 0",
    sv._teaser_segments(lines_s, al_s, 20.0, 20.0)[0] == 0.0)
chk("galat alignment -> estimated 0", sv._teaser_segments(
    lines, {"status": "ALIGNED", "lines": []}, 120.0, 30.0)[0] == 0.0)
chk("aligned offset bahar -> None", sv._aligned_segments(
    lines, al, 120.0, 30.0, offset_sec=100.0) is None)
chk("aligned offset galat type -> None", sv._aligned_segments(
    lines, al, 120.0, 30.0, offset_sec="60") is None)
try:
    sv._segments_for(lines, 120.0, 30.0, offset_sec=100.0)
    chk("segments_for offset bahar raise", False)
except ValueError:
    chk("segments_for offset bahar raise", True)
chk("segments_for offset asal", sv._segments_for(
    ["a", "b", "c", "d"], 60.0, 30.0,
    offset_sec=30.0)[0] == [(2, 15.0), (3, 15.0)])
chk("long aligned purana vyavhaar", sv._aligned_segments(
    lines_s, al_s, 20.0, 20.0, strict_all=True)[0] == [(0, 10.0), (1, 10.0)])

import p0_amal
spec = p0_amal.song_outputs()["teaser"]
try:
    sv._render_one("teaser", spec, os.path.join(tmp, "a.mp3"),
                   ["ek do"], [], tmp, "stem", 2.0, "label")
    chk("total<3 ab bhi raise", False)
except ValueError as e:
    chk("total<3 ab bhi raise", "bahut chhota" in str(e), str(e))
try:
    sv._render_one("teaser", spec, os.path.join(tmp, "a.mp3"),
                   lines, [], tmp, "stem", 120.0, "label", alignment=al)
    chk("empty bgs ab bhi raise", False)
except ValueError as e:
    chk("empty bgs ab bhi raise", "backgrounds" in str(e), str(e))

# --- asal teaser render: audio bhi offset se seek ---
audio = os.path.join(tmp, "gaana.mp3")
subprocess.run(
    ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
     "aevalsrc=if(lt(t\\,60)\\,0.3*sin(2*PI*220*t)\\,0.3*sin(2*PI*880*t))"
     ":s=48000:d=120", "-c:a", "libmp3lame", "-b:a", "192k", audio],
    check=True)
bgs = []
for i in range(2):
    p = textured(os.path.join(tmp, f"bg{i}.jpg"), size=(720, 1280),
                 seed=20 + i)
    bgs.append(Image.open(p).convert("RGB"))
rout = os.path.join(tmp, "render")
os.makedirs(rout)
res = sv._render_one("teaser", spec, audio, lines, bgs, rout, "batch28",
                     120.0, "SnapBakchod · Gaana", alignment=al)
chk("asal teaser render offset 60", res["ok"] and res["offset_sec"] == 60.0
    and res["duration_sec"] <= 30.5,
    str({k: res.get(k) for k in ("ok", "offset_sec", "duration_sec")}))
# Seek saboot frequency se: shuru 220Hz, hook (60s+) 880Hz.
# Loudnorm volume barabar kar deta hai, frequency nahi badalta.
wav = os.path.join(tmp, "teaser.wav")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", res["file"],
                "-vn", "-ac", "1", "-ar", "8000", wav], check=True)
import math as _math
import struct as _struct
import wave as _wave
with _wave.open(wav) as wf:
    frames = wf.readframes(wf.getnframes())
samples = _struct.unpack(f"<{len(frames) // 2}h", frames)


def _goertzel(freq):
    w = 2 * _math.pi * freq / 8000
    coeff = 2 * _math.cos(w)
    s1 = s2 = 0.0
    for x in samples[8000:40000]:
        s0 = x + coeff * s1 - s2
        s2, s1 = s1, s0
    return s1 * s1 + s2 * s2 - coeff * s1 * s2


chk("teaser audio hook hisse se (880Hz seek saboot)",
    _goertzel(880) > 10 * _goertzel(220),
    f"880={_goertzel(880):.3g} 220={_goertzel(220):.3g}")

# --- posting taale band ---
root = os.path.join(os.path.dirname(__file__), "..", "..")
for wf in ("nightly.yml", "checklist-ops.yml"):
    body = open(os.path.join(root, ".github/workflows", wf), encoding="utf-8").read()
    chk(f"taale {wf}", 'POSTING_ENABLED: "false"' in body
        and 'POSTING_NOT_BEFORE: "2026-12-17"' in body)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

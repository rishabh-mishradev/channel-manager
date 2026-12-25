"""Gate 6: gaane se DO alag MP4 — full 16:9 + teaser 9:16 <=30s,
dono ffprobe jaanch, alag SHA, queue wiring se dono asset register.
Audio/background test fixture hai (CI offline) — asal gaana ACE se
aata hai, ye test sirf system wiring ka saboot hai."""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import reel_factory as rf
import song_video as sv
from media_probe import probe_media

tmp = tempfile.mkdtemp(prefix="song_two_mp4_")
# 32s test audio (teaser kata hua 30s pakka dikhe)
audio = os.path.join(tmp, "gaana.mp3")
subprocess.run(
    ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
     "-i", "aevalsrc=0.25*sin(2*PI*220*t)+0.2*sin(2*PI*330*t)"
           ":s=48000:d=32",
     "-c:a", "libmp3lame", "-b:a", "192k", audio], check=True)

# Detail wala background fixture (blank gradient gate par rukega)
from PIL import Image, ImageDraw
import random
random.seed(7)
bgs = []
for i in range(2):
    img = Image.new("RGB", (1080, 1920), (30 + i * 40, 24, 60))
    d = ImageDraw.Draw(img)
    for k in range(1400):
        x, y = random.randint(0, 1080), random.randint(0, 1920)
        r = random.randint(8, 90)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(random.randint(40, 210), random.randint(30, 160),
                        random.randint(60, 220)))
    bgs.append(img)

lines = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi"]
import hashlib as _hl_fixture
with open(audio, "rb") as _fh:
    _audio_sha = _hl_fixture.sha256(_fh.read()).hexdigest()
job = {"id": "test-song", "channel": "snap", "kind": "song",
       # jaanch fixture — asal pipeline mein ye flags
       # generation_jobs._verify_song_vocals ki asal jaanch se aate hain
       # (C13: report isi audio ke sha256 se bandha hota hai)
       "voice": True, "vocal_verified": True,
       "lyric_alignment_verified": True,
       "vocal_report": {"status": "VOCAL_OK",
                        "audio_sha256": _audio_sha},
       "alignment": {"status": "ALIGNED", "lines": [],
                     "audio_sha256": _audio_sha},
       # exact-image visual review fixture — asal mein review
       # system/owner jaanch se aata hai, bina iske gate band rahega
       "visual_reviews": [
           {"line_id": i, "image_sha256": rf.photo_review_key(bgs[i]),
            "subject_match": True, "photorealistic": True,
            "face_status": "not_present", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}
           for i in range(len(bgs))]}

# --- segment hisaab: teaser pehle 30s hi, line kata hua
segs, total = sv._segments_for(lines, 60.0, 30.0)
assert segs == [(0, 30.0)] and total == 30.0, segs
segs, total = sv._segments_for(lines * 2, 60.0, 30.0)
assert [i for i, _ in segs] == [0, 1] and total == 30.0, segs

# --- asal render dono
meta = sv.render_song_outputs(
    job, lines, os.path.join(tmp, "out"), audio, bgs=bgs,
    bg_source="generated-line-photo via cloudflare x2")
assert meta["status"] == "preview-ready", meta["reasons"]
long_o, teaser_o = meta["outputs"]["long"], meta["outputs"]["teaser"]
assert (long_o["width"], long_o["height"]) == (1920, 1080)
assert (teaser_o["width"], teaser_o["height"]) == (1080, 1920)
assert long_o["platform"] == "youtube"
assert teaser_o["platform"] == "instagram"
assert long_o["probe"]["ok"] and teaser_o["probe"]["ok"], (
    long_o["probe"], teaser_o["probe"])
assert long_o["probe"]["video_codec"] == "h264"
assert long_o["probe"]["audio_codec"] == "aac"
assert long_o["probe"]["pix_fmt"] == "yuv420p"
assert 30 < long_o["duration_sec"] <= 32.5, long_o["duration_sec"]
assert teaser_o["duration_sec"] <= 30.5, teaser_o["duration_sec"]
assert long_o["sha256"] != teaser_o["sha256"]
assert long_o["probe"]["video_streams"] == 1
assert long_o["probe"]["audio_streams"] == 1
assert teaser_o["probe"]["video_streams"] == 1
assert teaser_o["probe"]["audio_streams"] == 1
assert long_o["bytes"] > 10000 and teaser_o["bytes"] > 10000
print("do-mp4 render+ffprobe PASS",
      f"long {long_o['duration_sec']}s {long_o['bytes']}B",
      f"teaser {teaser_o['duration_sec']}s {teaser_o['bytes']}B")

# --- probe galat size / lamba teaser pakadta hai (fail-closed)
bad = probe_media(long_o["file"], width=1080, height=1920)
assert not bad["ok"] and any("1920x1080" in p or "1080x1920" in p
                             for p in bad["problems"]), bad
bad2 = probe_media(long_o["file"], width=1920, height=1080,
                   max_duration=30.5)
assert not bad2["ok"], bad2
print("probe fail-closed PASS")

# Run #79: asal per-line photo manifest + verified vocal/alignment
# proof ke bina song package approval-ready nahi (khaali manifest PASS
# band). Ye fixture asal render shape ke barabar hai.
from real_photo_rules import REAL_LIFE_STYLE
import hashlib
import gen_images as _gi
_psha = hashlib.sha256(
    _gi.canonical_prompt(REAL_LIFE_STYLE).encode("utf-8")).hexdigest()
_manifest = []
for _i, _img in enumerate(bgs):
    _p = os.path.join(tmp, f"line{_i}.png")
    _img.save(_p)
    _manifest.append({"line_id": _i, "path": _p, "route": "cloudflare",
                      "status": "ready", "prompt": REAL_LIFE_STYLE,
                      "prompt_sha256": _psha})
meta["photo_manifest"] = _manifest

# --- queue wiring: song_reel job -> dono MP4, dono upload, dono asset
# C13: asal _verify_song_vocals report par isi audio ka sha256
# stamp karta hai; fixture bhi waisa hi bandha report dega,
# warna derivative gate sahi rokega (bandha nahi).
import hashlib as _hashlib


def _bound_vocals(audio_path, lines, env, **k):
    with open(audio_path, "rb") as _fh:
        _sha = _hashlib.sha256(_fh.read()).hexdigest()
    return {
        "voice": True, "vocal_verified": True,
        "lyric_alignment_verified": True,
        "vocal_report": {"status": "VOCAL_OK",
                         "audio_sha256": _sha},
        "alignment": {"status": "ALIGNED", "lines": [],
                      "audio_sha256": _sha},
        "reason": ""}


gj._verify_song_vocals = _bound_vocals
gj._run_song = lambda item, out_dir, env: {
    "generation_status": "done", "file": audio, "artifact": "gaana.mp3"}
import song_video as _sv
_sv.render_song_outputs = lambda job_, lines_, out_dir, audio_path, **k: meta
state = {"posts": [{"id": "song-post", "channel": "snap",
                    "generation_kind": "song_reel",
                    "generation_status": "queued", "status": "SCRIPT",
                    "lyrics": "\n".join(lines)}],
         "generation_jobs": [], "noveltyLedger": []}
uploads = []


def uploader(path, object_path):
    uploads.append(object_path)
    # Batch19: asal Supabase upload remote read-back verify karke
    # deta hai; bina remote_verified ke READY proof gate sahi
    # rokta tha (background pehle se textured hai, solid nahi).
    return {"url": f"https://example.test/{object_path}",
            "bucket": "media", "object_path": object_path,
            "remote_verified": True,
            "remote_size": os.path.getsize(path)}


summary = gj.run_queued_jobs(state, os.path.join(tmp, "queue"),
                             env={}, uploader=uploader)
assert summary[0]["generation_status"] == "done", summary
so = summary[0]["song_outputs"]
# MP3 derivative (17 Dec) package ka teesra hissa hai — Approval
# mein MP3 bajna lazmi, isliye summary mein mp3 bhi pakka.
assert set(so) == {"long", "teaser", "mp3"}, so
assert so["mp3"]["media_url"].endswith("-gaana.mp3"), so
assert so["mp3"]["remote_verified"] is True, so
assert so["long"]["sha256"] != so["teaser"]["sha256"]
assert so["long"]["media_url"].endswith("-long.mp4")
assert so["teaser"]["media_url"].endswith("-teaser.mp4")
# Freebuff F7 (20 Dec): done song ko asal frame se auto-thumbnail bhi
# upload hota hai — kul 4 upload, thumbnail saboot summary mein pakka.
assert len(uploads) == 4, uploads  # teaser+long+mp3+thumbnail
assert uploads[3].startswith("thumbnails/") and uploads[3].endswith(".png"), uploads
assert summary[0].get("thumbnail_url", "").startswith("https://"), summary[0]
assert len(summary[0].get("thumbnail_sha256") or "") == 64, summary[0]
assert not summary[0].get("thumbnail_error"), summary[0]
reg = state.get("assetRegistry") or []
types = sorted(e.get("content_type") for e in reg)
# Batch16: injected backgrounds visual asset bankar linkage se
# register hote hain (2 bg = 2 song_visual) — bina-visual BLOCKED
# niyam barkarar, isiliye registry mein visual entry bhi sahi hai.
assert types == ["song_long", "song_master_audio", "song_teaser",
                 "song_visual", "song_visual"], reg
assert all(e.get("audio_sha") for e in reg), reg
post = state["posts"][0]
assert post["status"] == "READY", post
assert post["song_outputs"]["long"]["probe"]["ok"]
assert post["song_outputs"]["teaser"]["duration_sec"] <= 30.5
assert "file" not in post["song_outputs"]["long"]  # local path state mein nahi
assert so["long"]["asset_id"] and so["teaser"]["asset_id"]
assert so["long"]["asset_id"] != so["teaser"]["asset_id"]
print("queue wiring PASS (teaser+long+mp3 upload + asset + READY)")
print("song-two-mp4 PASS")

"""Nightly #18 jad-fix test (16 Dec): vocal wajah, thumbnail fit,
photo seed/caption. Chalao: python pipeline/tests/test_nightly18_fix_16dec.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


# 1) Vocal: transcription error ki asal wajah reason mein aaye,
#    galat gaana pass na ho.
import song_vocal_quality as svq

# asal audio chahiye pitch ke liye — chhota sine+variation wav banao
import math
import struct
import wave

with tempfile.TemporaryDirectory() as td:
    wav = os.path.join(td, "song.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        frames = b""
        for i in range(16000 * 6):
            f = 220 + 110 * math.sin(i / 4000.0)
            frames += struct.pack("<h", int(12000 * math.sin(2 * math.pi * f * i / 16000)))
        w.writeframes(frames)
    r = svq.validate_song_vocals(
        wav, expected_lines=["Abhi shok ke liye likhta hu"],
        transcriber=lambda p: {"error": "Groq Whisper HTTP 429 (quota/key jaancho)"})
    chk("vocal wajah asal error ke saath",
        any("HTTP 429" in x for x in r["reasons"]), str(r["reasons"]))
    chk("transcription fail par pass nahi", r["status"] != "VOCAL_OK")

    # 2) Thumbnail: lamba title teeno channel, font >=44, file bane
    import thumbnail_engine as te
    long_title = ("Ye bahut lamba title hai jo teen line mein aasani se "
                  "nahi aayega aur pehle thumbnail rok deta tha har baar")
    for ch in ("snap", "ramtech", "editing"):
        out = os.path.join(td, f"thumb-{ch}.png")
        try:
            v = te.render_thumbnail(long_title, ch, out)
            chk(f"thumbnail {ch} lamba title", os.path.getsize(out) > 0
                and v["font_size"] >= 44 and len(v["lines"]) <= 4,
                str(v.get("font_size")))
        except Exception as e:
            chk(f"thumbnail {ch} lamba title", False, str(e))

    # 3) Photo caption lamba: caller chhota kare, blocked na ho
    #    (image route mock — asal photo gate yahan nahi)
    import generation_jobs as gj
    orig = gj._run_image
    src = os.path.join(td, "src.jpg")
    from PIL import Image
    img = Image.new("RGB", (900, 1200))
    px = img.load()
    for y in range(1200):
        for x in range(900):
            px[x, y] = (x % 200 + 30, y % 180 + 40, (x + y) % 160 + 50)
    img.save(src, "JPEG")
    import hashlib
    import gen_images
    def _fake_image(item, out_dir, env):
        with open(src, "rb") as fh:
            raw = fh.read()
        prompt = str(item.get("image_prompt") or item.get("prompt")
                     or item.get("topic") or item.get("title") or "")
        proof = {
            "version": 1, "verified": True, "source": "generated",
            "route": "cloudflare", "model": "test-photo-model",
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "source_bytes": len(raw), "source_width": 900,
            "source_height": 1200,
            "prompt_sha256": hashlib.sha256(
                gen_images.scene_prompt(prompt).encode("utf-8")).hexdigest(),
            "seed": 42,
        }
        return {"generation_status": "done", "file": src,
                "route": "cloudflare", "image_route": "cloudflare",
                "image_model": "test-photo-model", "image_route_proof": proof}
    gj._run_image = _fake_image
    import reel_factory as _rf_mock
    _orig_produce_mock = _rf_mock.produce_visual_reviews_detailed
    _rf_mock.produce_visual_reviews_detailed = lambda *a, **k: ([{
        "line_id": 0, "line": a[1][0], "image_sha256": "a" * 64,
        "subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True,
        "route": "gemini", "reason": ""}], "")
    try:
        res = gj._run_photo_post(
            {"id": "dawn1", "channel": "editing",
             "caption": "Subah ki pehli roshni aur " * 12,
             "image_prompt": "dawn over fields, real photo"},
            td, {})
        # 18 Dec: lamba caption label hai, photo par nahi jayega
        chk("photo_post lamba caption label saaf photo done",
            res.get("generation_status") == "done"
            and res.get("caption_lines") == [], str(res)[:200])
    finally:
        gj._run_image = orig
        _rf_mock.produce_visual_reviews_detailed = _orig_produce_mock

print(f"\n{len(fails)} fail")
sys.exit(1 if fails else 0)

"""16 Dec: seed snap reel blocked 'exact-image visual review
missing', media_url khaali. Jad: producer fail chup-chaap None,
dusra vision route (NVIDIA) istemal hi nahi. Ye test mock opener
se (network bilkul nahi) pakka karta hai:
- Gemini fail (HTTP 429) -> NVIDIA Nemotron VL fallback review
- dono key na hon / dono fail -> saaf wajah, gate fail-closed
- review exact image SHA (photo_review_key) se bandha, model
  ka bheja hash/reason-spoof gate nahi kholta
- negative verdict + model wajah gate reasons mein
- generation_jobs: blocked par media_url khaali + wajah
  generation_error mein; done+uploader par media_url banta hai
Chalao: python3 pipeline/tests/test_visual_review_producer_16dec.py"""
import io, json, os, random, sys, tempfile, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
import generation_jobs as gj
from PIL import Image

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

def noise_img(seed):
    r = random.Random(seed)
    img = Image.new("RGB", (270, 480))
    img.putdata([(r.randint(0, 255), r.randint(0, 255),
                  r.randint(0, 255)) for _ in range(270 * 480)])
    return img

bgs = [noise_img(11), noise_img(12)]
lines = ["ek ladka baarish mein bheeg raha hai",
         "ladki khidki ke paas khadi hai"]
GOOD = {"subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "reason": "asal photo, subject saaf dikh raha hai"}

def gemini_resp(verdict):
    return json.dumps({"candidates": [{"content": {"parts": [
        {"text": json.dumps(verdict)}]}}]}).encode()

def nvidia_resp(verdict):
    return json.dumps({"choices": [{"message": {
        "content": "```json\n" + json.dumps(verdict) + "\n```"}}]}).encode()

BOTH = {"GEMINI_API_KEY": "test-gemini", "NVIDIA_API_KEY": "test-nvidia"}

# 1) Gemini HTTP 429 -> NVIDIA fallback, route + SHA bandha
seen = []
def opener_429_then_nvidia(req, timeout):
    seen.append(req.full_url)
    if "generativelanguage" in req.full_url:
        raise urllib.error.HTTPError(
            req.full_url, 429, "quota", {}, io.BytesIO(
                b'{"error": {"message": "quota exceeded"}}'))
    assert "integrate.api.nvidia.com" in req.full_url
    body = json.loads(req.data.decode())
    assert body["model"] == "stepfun-ai/step-5-preview"
    assert body["messages"][0]["content"][0]["image_url"]["url"] \
        .startswith("data:image/jpeg;base64,")
    return nvidia_resp({**GOOD, "image_sha256": "f" * 64})

reviews, wajah = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env=BOTH, opener=opener_429_then_nvidia)
chk("gemini 429 par nvidia fallback review bana",
    isinstance(reviews, list) and len(reviews) == 2 and wajah == "")
chk("fallback route nvidia darj, hash exact pixel se bandha",
    reviews[0]["route"] == "nvidia"
    and reviews[0]["image_sha256"] == rf.photo_review_key(bgs[0])
    and reviews[1]["image_sha256"] == rf.photo_review_key(bgs[1]))
chk("mara hua gemini route dusri line par dobara nahi jala",
    sum("generativelanguage" in u for u in seen) == 2
    and sum("integrate.api.nvidia" in u for u in seen) == 2)
gate = rf.quality_gate(bgs, lines, "shayari",
                       audio_meta={"voice": True,
                                   "voice_line_durations": [2.0, 2.0]},
                       visual_reviews=reviews)
chk("nvidia review se quality_gate pass", gate["ok"])

# 2) Sirf NVIDIA key -> seedha NVIDIA route
reviews2, _ = rf.produce_visual_reviews_detailed(
    bgs[:1], lines[:1], "shayari",
    env={"NVIDIA_API_KEY": "test-nvidia"},
    opener=lambda req, t: nvidia_resp(GOOD))
chk("sirf nvidia key par bhi review banta hai",
    reviews2 is not None and reviews2[0]["route"] == "nvidia")

# 3) Dono key nahi -> saaf wajah, job par error, gate band
job = {"id": "seed-snap", "channel": "snap", "kind": "shayari"}
chk("bina key ensure fail + saaf wajah job mein",
    rf.ensure_visual_reviews(job, bgs, lines, env={},
                             opener=lambda req, t: gemini_resp(GOOD))
    is False
    and "GEMINI_API_KEY env mein nahi" in job["visual_review_error"]
    and "NVIDIA_API_KEY env mein nahi" in job["visual_review_error"]
    and "visual_reviews" not in job)
_, reasons = rf._visual_review_gate(bgs, lines, "shayari", None)
chk("bina review gate ab bhi fail-closed (gate hata nahi)",
    sum("exact-image visual review missing" in x for x in reasons) == 2)

# 4) Dono route fail -> dono ki wajah ek saath
def opener_all_fail(req, timeout):
    if "generativelanguage" in req.full_url:
        raise urllib.error.HTTPError(
            req.full_url, 400, "bad", {}, io.BytesIO(
                b'{"error": {"message": "API key not valid"}}'))
    raise OSError("network band (test)")
reviews3, wajah3 = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env=BOTH, opener=opener_all_fail)
chk("dono fail par reviews None + dono wajah saaf",
    reviews3 is None and "gemini HTTP 400" in wajah3
    and "API key not valid" in wajah3
    and "nvidia network fail" in wajah3
    and "test-gemini" not in wajah3 and "test-nvidia" not in wajah3)

# 5) Negative verdict: gate fail + model ki wajah reason mein
neg, _ = rf.produce_visual_reviews_detailed(
    bgs[:1], lines[:1], "shayari", env=BOTH,
    opener=lambda req, t: gemini_resp(
        {"subject_match": False, "photorealistic": False,
         "face_status": "cropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
         "reason": "painting jaisi tasveer, chehra kata hua"}))
_, reasons = rf._visual_review_gate(bgs[:1], lines[:1], "shayari", neg)
chk("negative verdict gate fail + wajah dikhi",
    any("subject not visually" in x for x in reasons)
    and any("painting jaisi tasveer" in x for x in reasons))

# 6) Malformed verdict dono route par -> parse wajah, review nahi
reviews4, wajah4 = rf.produce_visual_reviews_detailed(
    bgs[:1], lines[:1], "shayari", env=BOTH,
    opener=lambda req, t: (gemini_resp({"subject_match": "yes"})
                           if "generativelanguage" in req.full_url
                           else nvidia_resp({"subject_match": "yes"})))
chk("non-bool verdict reject, parse wajah saaf",
    reviews4 is None and "parse/validate fail" in wajah4)

# 7) generation_jobs raasta: blocked reel -> media_url khaali,
#    wajah generation_error mein; done + uploader -> media_url
with tempfile.TemporaryDirectory() as td:
    mp4 = os.path.join(td, "reel.mp4")
    with open(mp4, "wb") as f:
        f.write(b"\x00" * 4096)
    blocked_meta = {
        "status": "preview-blocked-quality", "file": mp4,
        "quality": {"ok": False, "reasons": [
            "line 0: exact-image visual review missing",
            "visual review producer fail: line 0: gemini HTTP 429; "
            "NVIDIA_API_KEY env mein nahi"]},
        "visual_review_error": "line 0: gemini HTTP 429",
        "visual_reviews": []}
    item = {"id": "test-reel-x", "channel": "snap",
            "generation_kind": "reel", "reel_kind": "shayari",
            "lines": lines, "title": "t"}
    orig_render = rf.render_with_meta
    orig_script = rf.script_lines
    try:
        rf.script_lines = lambda job, history=None, hook=None: (lines, "t")
        rf.render_with_meta = lambda job, ln, out, audio_path=None: \
            blocked_meta
        gj.rf = rf
        res = gj.run_job(item, td, env={},
                         uploader=lambda p, o: {"url": "https://x/y.mp4"})
        # Run #50: blocked par bana MP4 preview upload hoga taaki
        # Approval mein player dikhe, par approval_pending/READY
        # nahi banega -- gate kamzor nahi.
        chk("blocked reel: preview media, approval_pending nahi",
            res["generation_status"] == "blocked"
            and res.get("preview_only") is True
            and res["media_url"].startswith("https://")
            and not res.get("approval_pending"))
        chk("blocked wajah generation_error mein saaf (429 dikha)",
            "gemini HTTP 429" in res["generation_error"]
            and res["visual_review_error"])
    finally:
        rf.render_with_meta = orig_render
        rf.script_lines = orig_script

# done + uploader -> media_url (Approval raasta zinda hai)
with tempfile.TemporaryDirectory() as td:
    mp4 = os.path.join(td, "reel.mp4")
    with open(mp4, "wb") as f:
        f.write(b"\x00" * 4096)
    def fake_runner(item, out_dir, env):
        return {"generation_status": "done", "generation_error": "",
                "media_url": "", "file": mp4, "artifact": "reel.mp4",
                "kind": "reel"}
    import media_probe
    orig_probe = media_probe.probe_media
    media_probe.probe_media = lambda p, **kw: {"ok": True}
    try:
        res = gj.run_job(
            {"id": "test-reel-y", "channel": "snap",
             "generation_kind": "reel"},
            td, env={}, runners={"reel": fake_runner},
            uploader=lambda p, o: {
                "url": "https://example.supabase.co/storage/v1/object/"
                       "sign/media-temp/" + o + "?token=t",
                "bucket": "media-temp", "object_path": o,
                "remote_verified": True,
                "remote_size": os.path.getsize(mp4)})
        chk("done+uploader par media_url + approval_pending banta hai",
            res["generation_status"] == "done"
            and res["media_url"].startswith("https://")
            and res.get("approval_pending", {}).get("status") == "pending")
    finally:
        media_probe.probe_media = orig_probe

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

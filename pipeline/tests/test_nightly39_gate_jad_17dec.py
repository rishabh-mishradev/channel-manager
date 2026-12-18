"""Nightly #39 jad regression (17 Dec): gaana audio-ready + MP4
bane, par gate preview-blocked — (1) ALIGNED alignment mein
missing/jude shabd par producer observed-ginati deta tha, render
gate expected-ginati maangta tha; (2) visual producer all-or-
nothing + stale review attempt-2 mein chipka. Mock chain: alignment
-> segment -> visual review (partial/stale/fallback) -> quality
gate pass. Network bilkul nahi.
Chalao: python3 pipeline/tests/test_nightly39_gate_jad_17dec.py"""
import io, json, os, random, sys, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
import song_video as sv
from song_lyric_alignment import align_reference_lyrics
from PIL import Image

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# --- 1) Alignment: missing + juda shabd, phir bhi ALIGNED aur
#        har expected shabd ki timing, segment banta hai
lines = ["abhi shok ke liye likhta hu",
         "kabhi jarurat ban jayegi"]
obs = [("shok", 2.0, 2.4), ("ke", 2.5, 2.7), ("liye", 2.8, 3.1),
       ("likhta", 3.2, 3.7), ("hu", 3.8, 4.1),
       ("kabhi", 6.0, 6.5), ("jarurat", 6.6, 7.2),
       ("banjayegi", 7.3, 8.2)]
words = [{"word": w, "start": s, "end": e} for w, s, e in obs]
al = align_reference_lyrics(lines, words, 59.0)
chk("missing+jude shabd par alignment ALIGNED",
    al["status"] == "ALIGNED")
chk("har expected shabd ki timing (ginati barabar)",
    [len(l["words"]) for l in al["lines"]]
    == [len(l.split()) for l in lines])
chk("missing shabd matched=False, jhootha saboot nahi",
    al["lines"][0]["words"][0]["matched"] is False
    and al["lines"][0]["words"][1]["matched"] is True)
segs = sv._aligned_segments(lines, al, 59.0, 59.0)
chk("render segment banta hai (gate alignment maanta hai)",
    segs is not None and len(segs[0]) == 2)
chk("ffprobe duration pal-bhar kam ho toh bhi segment",
    sv._aligned_segments(lines, al, 8.0, 8.0) is not None)

# --- 2) Visual: partial bachta hai, stale badalta hai, fallback
def noise_img(seed):
    r = random.Random(seed)
    img = Image.new("RGB", (270, 480))
    img.putdata([(r.randint(0, 255), r.randint(0, 255),
                  r.randint(0, 255)) for _ in range(270 * 480)])
    return img

bgs = [noise_img(21), noise_img(22), noise_img(23), noise_img(24)]
song_lines = ["abhi shok ke liye likhta hu",
              "kabhi jarurat ban jayegi",
              "aaj lafzon mein bayaan karta hoon",
              "kal yehi mohabbat ban jayegi"]
GOOD = {"subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "reason": "asal photo, subject saaf"}
ENV = {"GEMINI_API_KEY": "test-gemini",
       "ZHIPU_API_KEY": "test-zhipu",
       "CLOUDFLARE_ACCOUNT_ID": "test",
       "CLOUDFLARE_API_TOKEN": "test",
       "NVIDIA_API_KEY": "test-nvidia"}

def gemini_resp(v):
    return json.dumps({"candidates": [{"content": {"parts": [
        {"text": json.dumps(v)}]}}]}).encode()

def nvidia_resp(v):
    return json.dumps({"choices": [{"message": {
        "content": json.dumps(v)}}]}).encode()

# Primary aur first fallback marein, Zhipu fallback chal jaye
def opener_third_route(req, timeout):
    body = json.loads(req.data.decode())
    if "generativelanguage" in req.full_url:
        raise urllib.error.HTTPError(
            req.full_url, 429, "quota", {}, io.BytesIO(b"{}"))
    if "api.z.ai" in req.full_url:
        return json.dumps({"choices": [{"message": {
            "content": json.dumps(GOOD)}}]}).encode()
    if "cloudflare" in req.full_url:
        raise urllib.error.HTTPError(
            req.full_url, 503, "down", {}, io.BytesIO(b"{}"))
    if "nvidia" in req.full_url:
        return nvidia_resp(GOOD)
    raise urllib.error.HTTPError(
        req.full_url, 503, "down", {}, io.BytesIO(b"{}"))

job = {"id": "snap-song-test", "channel": "snap", "kind": "song",
       "visual_reviews": [{"line_id": 0, "image_sha256": "0" * 64,
                           "subject_match": True,
                           "photorealistic": True,
                           "face_status": "uncropped",
                           "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}]}
chk("stale review badla + Zhipu fallback route chala",
    rf.ensure_visual_reviews(job, bgs, song_lines, env=ENV,
                             opener=opener_third_route) is True
    and len(job["visual_reviews"]) == 4
    and job["visual_reviews"][0]["image_sha256"]
    == rf.photo_review_key(bgs[0])
    and job["visual_reviews"][0]["route"] == "zhipu-vision")

# Partial: sirf line 0 bane, baaki marein -> partial bache,
# dobara ensure sirf missing try kare (line 0 dobara nahi)
calls = []
def opener_only_first(req, timeout):
    body = req.data.decode()
    calls.append(body)
    if song_lines[0] in body and "generativelanguage" in req.full_url:
        return gemini_resp(GOOD)
    raise OSError("network band (test)")

job2 = {"id": "t2", "channel": "snap", "kind": "song"}
ok1 = rf.ensure_visual_reviews(job2, bgs, song_lines, env=ENV,
                               opener=opener_only_first)
chk("partial review bacha, gate ab bhi fail-closed",
    ok1 is False and len(job2.get("visual_reviews") or []) == 1
    and job2.get("visual_review_error"))
calls.clear()
ok2 = rf.ensure_visual_reviews(
    job2, bgs, song_lines, env=ENV,
    opener=lambda req, t: gemini_resp(GOOD)
    if "generativelanguage" in req.full_url else nvidia_resp(GOOD))
chk("dobara ensure missing bharta hai, poora set taiyaar",
    ok2 is True and len(job2["visual_reviews"]) == 4)

# --- 3) Mock chain gate: alignment + review -> quality pass
gate = rf.quality_gate(
    bgs, song_lines, "song",
    audio_meta={"kind": "ace-step-generated-song", "voice": True,
                "vocal_verified": True,
                "lyric_alignment_verified": segs is not None},
    bg_source="cloudflare flux photo",
    visual_reviews=job2["visual_reviews"])
chk("mock chain quality gate pass (upload raasta khula)",
    gate["ok"] is True)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

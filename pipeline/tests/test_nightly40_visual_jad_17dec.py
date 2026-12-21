"""Nightly #40 jad regression (17 Dec): visual review missing
attempt 1+2, par asal producer wajah (route/HTTP/parse) generation
error mein dab jaati thi — reasons ke aakhir mein + 300 cap.
Saath mein: optional config field par HTTP 400 mile toh route
marne ke bajaye saade body se ek retry. Gate fail-closed barkarar,
nakli review nahi. Network bilkul nahi (mock opener).
Chalao: python3 pipeline/tests/test_nightly40_visual_jad_17dec.py"""
import io, json, os, random, sys, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
from PIL import Image

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

def noise_img(seed):
    r = random.Random(seed)
    img = Image.new("RGB", (135, 240))
    img.putdata([(r.randint(0, 255), r.randint(0, 255),
                  r.randint(0, 255)) for _ in range(135 * 240)])
    return img

bgs = [noise_img(41)]
lines = ["abhi shok ke liye likhta hu"]
ENV = {"GEMINI_API_KEY": "test-gemini", "NVIDIA_API_KEY": "test-nvidia"}
GOOD = {"subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "reason": "real photo, subject saaf"}

def http_err(code, body=b'{"error":"bad field"}'):
    return urllib.error.HTTPError(
        "https://example.invalid", code, "err", None,
        io.BytesIO(body))

# --- 1) Gemini optional config par 400 -> saade body se retry pass
calls = []
def gemini_400_opener(req, timeout):
    body = json.loads(req.data.decode())
    calls.append(body)
    if "thinking_config" in body.get("generation_config", {}):
        raise http_err(400)
    return {"candidates": [{"content": {"parts": [
        {"text": json.dumps(GOOD)}]}}]}

job = {"kind": "song"}
ok = rf.ensure_visual_reviews(job, bgs, lines, env=ENV,
                              opener=gemini_400_opener)
chk("gemini 400 optional-config par saadi retry se review bana",
    ok is True and len(calls) == 2
    and "thinking_config" not in calls[1]["generation_config"]
    and job["visual_reviews"][0]["route"] == "gemini")

# --- 2) NVIDIA chat_template_kwargs par 400 -> retry pass
# (Gemini ko 429 se maro taaki NVIDIA route aaye)
ncalls = []
def nvidia_400_opener(req, timeout):
    url = req.full_url
    body = json.loads(req.data.decode())
    if "generativelanguage" in url:
        raise http_err(429, b'{"error":"quota"}')
    ncalls.append(body)
    if "chat_template_kwargs" in body:
        raise http_err(400)
    return {"choices": [{"message": {
        "content": json.dumps(GOOD)}}]}

job2 = {"kind": "song"}
ok2 = rf.ensure_visual_reviews(job2, bgs, lines, env=ENV,
                               opener=nvidia_400_opener)
chk("nvidia 400 optional-field par saadi retry se review bana",
    ok2 is True and len(ncalls) == 2
    and "chat_template_kwargs" not in ncalls[1]
    and job2["visual_reviews"][0]["route"] == "nvidia")

# --- 3) 429 par retry NAHI (quota guard barkarar)
gcalls = []
def gemini_429_opener(req, timeout):
    if "generativelanguage" in req.full_url:
        gcalls.append(1)
        raise http_err(429, b'{"error":"quota"}')
    return {"choices": [{"message": {
        "content": json.dumps(GOOD)}}]}

job3 = {"kind": "song"}
rf.ensure_visual_reviews(job3, bgs, lines, env=ENV,
                         opener=gemini_429_opener)
chk("429 par gemini retry nahi, fallback chala",
    len(gcalls) == 2
    and job3["visual_reviews"][0]["route"] == "nvidia")

# --- 4) Sab route fail -> wajah saaf, har route ka HTTP dikhe
def all_fail_opener(req, timeout):
    raise http_err(503, b'{"error":"down"}')

job4 = {"kind": "song"}
ok4 = rf.ensure_visual_reviews(job4, bgs, lines, env=ENV,
                               opener=all_fail_opener)
err = job4.get("visual_review_error") or ""
chk("sab fail par wajah mein har route HTTP saaf",
    ok4 is False and "visual_reviews" not in job4
    and err.count("HTTP 503") >= 2 and len(err) <= 600)

# --- 5) generation_jobs: producer wajah reasons mein sabse pehle
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "generation_jobs.py"),
           encoding="utf-8").read()
i_vr = src.find('"visual review producer fail: "')
i_status = src.find('reasons.append(f"status not preview-ready')
chk("producer wajah status se pehle (dabegi nahi)",
    0 < i_vr < i_status)
chk("redact cap 64000 (wajah poori, Copilot audit)",
    "return s[:64000]" in src)

print("FAIL" if fails else "ALL PASS", len(fails))
sys.exit(1 if fails else 0)

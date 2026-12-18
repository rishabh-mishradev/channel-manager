"""Nightly #42 baaki 3 blocked job jad (17 Dec):
1. Reel visual review: gemini HTTP 404 — gemini-2.5-flash
   1 Dec 2026 band (official deprecations), badal
   gemini-3.5-flash-lite; gemini-2.5-flash-lite ko purana
   2.5 usage chahiye, lite route ab gemini-3.8-flash.
   Chotu worker + dynamic prompt mein bhi wahi mara model tha.
2. Fallback wajah dabti thi: 400/600 cap par sirf pehli route
   (gemini 404) dikhti thi, NVIDIA kyun fail hua kabhi nahi.
   Cap 1200 — chaaron route ki wajah ek saath.
3. photo_post legacy signature match: wajah mein matched
   field + purana job/kind saaf; asal duplicate ab bhi
   blocked, apna retry ab bhi pass (gate kamzor nahi).
Chalao: python pipeline/tests/test_nightly42_blocked_jad_17dec.py"""
import io, json, os, random, sys, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
import novelty_registry as nr
from PIL import Image

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
for rel in ("pipeline/vision_models.py",
            "pipeline/dynamic_prompt_engine.py",
            "worker/chotu-worker.js"):
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{rel} mein mara gemini-2.5 model nahi bacha",
        "gemini-2.5-flash" not in src)
    chk(f"{rel} mein zinda gemini-3.5-flash-lite hai",
        "gemini-3.5-flash-lite" in src)
rf_src = open(os.path.join(ROOT, "pipeline/vision_models.py"),
              encoding="utf-8").read()
chk("judge route gemini-4-hydrogen taala rakhe",
    "gemini-4-hydrogen" in rf_src)

def noise_img(seed):
    r = random.Random(seed)
    img = Image.new("RGB", (270, 480))
    img.putdata([(r.randint(0, 255), r.randint(0, 255),
                  r.randint(0, 255)) for _ in range(270 * 480)])
    return img

bgs = [noise_img(21)]
lines = ["ek ladka baarish mein bheeg raha hai"]
GOOD = {"subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "reason": "asal photo"}
BOTH = {"GEMINI_API_KEY": "test-gemini", "NVIDIA_API_KEY": "test-nvidia"}

def gemini_resp(verdict):
    return json.dumps({"candidates": [{"content": {"parts": [
        {"text": json.dumps(verdict)}]}}]}).encode()

# Gemini URL mein naya model jaata hai
seen_urls = []
def opener_capture(req, timeout):
    seen_urls.append(req.full_url)
    return gemini_resp(GOOD)
reviews, wajah = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env=BOTH, opener=opener_capture)
chk("gemini route naya model bulata hai, review bana",
    reviews is not None and wajah == ""
    and any("gemini-3.5-flash-lite:generateContent" in u
            for u in seen_urls))

# Chaaron route fail -> chaaron wajah ek saath, koi kati nahi
def opener_all_404(req, timeout):
    raise urllib.error.HTTPError(
        req.full_url, 404, "not found", {}, io.BytesIO(
            b'{"error": {"message": "model not found for this '
            b'project, please check the model name and try '
            b'again with a supported model identifier"}}'))
reviews2, wajah2 = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env=BOTH, opener=opener_all_404)
chk("chaaron fail: reviews None (gate fail-closed)",
    reviews2 is None)
chk("chaaron vision route ki wajah ek saath dikhi",
    "gemini HTTP 404" in wajah2
    and "zhipu-vision" in wajah2
    and "cloudflare-vision" in wajah2
    and "nvidia HTTP 404" in wajah2)
chk("wajah 400 cap se badi hai phir bhi poori (dabna band)",
    len(wajah2) > 400)
job = {"id": "reel-x", "channel": "snap", "kind": "shayari"}
rf.ensure_visual_reviews(job, bgs, lines, env=BOTH,
                         opener=opener_all_404)
chk("job visual_review_error mein bhi chaaron wajah",
    "nvidia HTTP 404" in job.get("visual_review_error", "")
    and "gemini HTTP 404" in job.get("visual_review_error", ""))

# Legacy signature: asal duplicate blocked + saaf wajah,
# apna retry pass
state = {"noveltyLedger": [], "generation_jobs": [], "posts": []}
script = "abhi shok ke liye likhta hu kabhi jarurat ban jayegi"
r1 = nr.record(state, "snap", job_id="photo-old-1",
               kind="photo_post", script=script,
               hook="shok ke liye likhta hu", post_id="post-old")
chk("pehla photo_post record ok", r1.get("ok") is True)
g_dup = nr.gate(state, "snap", script=script,
                hook="shok ke liye likhta hu", kind="photo_post",
                self_job_id="photo-new-2", self_post_id="post-new")
chk("dusra job wahi script: ab bhi blocked (gate kamzor nahi)",
    g_dup.get("ok") is False and g_dup.get("allowed") is False)
chk("wajah mein field + purana job + kind saaf",
    "legacy signature match" in g_dup.get("wajah", "")
    and "script" in g_dup.get("wajah", "")
    and "photo-old-1" in g_dup.get("wajah", "")
    and "photo_post" in g_dup.get("wajah", ""))
g_self = nr.gate(state, "snap", script=script,
                 hook="shok ke liye likhta hu", kind="photo_post",
                 self_job_id="photo-old-1", self_post_id="post-old")
chk("apna retry self-match se pass (purana niyam barkarar)",
    g_self.get("ok") is True)
g_new = nr.gate(state, "snap",
                script="nayi subah nayi roshni nayi umeed jagi hai",
                hook="nayi subah nayi roshni", kind="photo_post",
                self_job_id="photo-new-3", self_post_id="post-new3")
chk("naya content pass", g_new.get("ok") is True)

print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)


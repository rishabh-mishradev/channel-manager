"""17 Dec 2026 Rishabh faisla: photo sirf Cloudflare banayega;
Zhipu free vision backup (glm-4.6v-flash, api.z.ai) exact-image
review chain mein Gemini/NVIDIA ke baad. Mock opener, network
bilkul nahi. Saboot:
- Zhipu image route/code gaya, quality route sirf cloudflare
- Gemini/NVIDIA key na hon toh Zhipu vision review deta hai
- Zhipu auth fail (401) par wajah poori, dusri line par bekaar
  retry nahi (dead route), gate fail-closed, chain nahi rukti
- Paid model env se bhi kabhi call nahi hota
- Preflight Zhipu ko vision backup bolta hai, photo route nahi
Chalao: python3 pipeline/tests/test_zhipu_vision_backup_17dec.py"""
import io, json, os, random, sys, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images
import model_preflight
import provider_quota as pq
import reel_factory as rf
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

bgs = [noise_img(21), noise_img(22)]
lines = ["ek ladka baarish mein bheeg raha hai",
         "ladki khidki ke paas khadi hai"]
GOOD = {"subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "reason": "asal photo, subject saaf dikh raha hai"}

def zhipu_resp(verdict):
    return json.dumps({"choices": [{"message": {
        "content": json.dumps(verdict)}}]}).encode()

# 1) Photo route sach: Zhipu image gaya, sirf Cloudflare quality
chk("zhipu image fn gaya", not hasattr(gen_images, "zhipu"))
chk("routes mein zhipu nahi",
    "zhipu" not in [n for n, _ in gen_images.ROUTES])
chk("quality route cloudflare+agnes+pixabay backup",
    gen_images.PHOTO_QUALITY_ROUTES
    == {"cloudflare", "agnes", "pixabay"})
_src = open(os.path.join(os.path.dirname(__file__), "..",
                         "gen_images.py"), encoding="utf-8").read()
chk("cogview/bigmodel code gaya",
    "cogview" not in _src.lower() and "bigmodel" not in _src.lower())
chk("quota image cloudflare+agnes+pixabay, zhipu nahi",
    pq.KIND_LEDGER_ROUTES["image"]
    == ("cloudflare_flux", "agnes", "pixabay")
    and pq.quota_gate("image", {"ZHIPU_API_KEY": "k"})["status"]
    == "WAITING_FOR_FREE_QUOTA")

# 2) Gemini/NVIDIA key nahi -> Zhipu vision backup review deta hai
seen = []
def opener_zhipu(req, timeout):
    seen.append((req.full_url, timeout))
    assert req.full_url == \
        "https://api.z.ai/api/paas/v4/chat/completions", req.full_url
    body = json.loads(req.data.decode())
    assert body["model"] == "glm-4.6v-flash", body
    assert body["messages"][0]["content"][0]["image_url"]["url"] \
        .startswith("data:image/jpeg;base64,")
    return zhipu_resp(GOOD)

reviews, wajah = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env={"ZHIPU_API_KEY": "test-zhipu"},
    opener=opener_zhipu)
chk("zhipu vision backup review", reviews is not None
    and len(reviews) == 2
    and all(r["route"] == "zhipu-vision" for r in reviews))
chk("zhipu timeout cap 60", seen and all(t == 60 for _, t in seen))

# 3) Zhipu auth fail: wajah poori, dusri line par retry nahi,
#    gate fail-closed (nakli review kabhi nahi)
calls = {"zhipu": 0}
def opener_401(req, timeout):
    if "api.z.ai" in req.full_url or "open.bigmodel.cn" in req.full_url:
        calls["zhipu"] += 1
        raise urllib.error.HTTPError(
            req.full_url, 401, "unauthorized", {}, io.BytesIO(
                b'{"error":{"message":"invalid api key"}}'))
    raise AssertionError("bina key wala route call hua: "
                         + req.full_url)

reviews2, wajah2 = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env={"ZHIPU_API_KEY": "galat-key"},
    opener=opener_401)
chk("zhipu fail = review None (fail-closed)", reviews2 is None)
chk("zhipu wajah poori dikhi",
    "zhipu-vision HTTP 401" in wajah2
    and "invalid api key" in wajah2)
job = {"kind": "shayari"}
ok = rf.ensure_visual_reviews(
    job, bgs, lines, env={"ZHIPU_API_KEY": "galat-key"},
    opener=opener_401)
chk("ensure fail par bhi chain nahi rukti, wajah job mein",
    ok is False and "visual_reviews" not in job
    and "zhipu-vision HTTP 401" in job.get("visual_review_error", ""))
chk("auth fail par dusra endpoint ek baar, phir dead route "
    "(2 line, kul 4 call: 2 jaanch x 2 endpoint)",
    calls["zhipu"] == 4)

# 4) Paid model env se bhi kabhi call nahi
paid_calls = {"n": 0}
def opener_paid(req, timeout):
    paid_calls["n"] += 1
    return zhipu_resp(GOOD)

reviews3, wajah3 = rf.produce_visual_reviews_detailed(
    bgs[:1], lines[:1], "shayari",
    env={"ZHIPU_API_KEY": "test-zhipu",
         "ZHIPU_VISION_MODEL": "glm-4.6v"},
    opener=opener_paid)
chk("paid model band, call zero",
    reviews3 is None and paid_calls["n"] == 0
    and "paid model band" in wajah3)

# 5) Preflight sach: vision backup, photo route nahi; models-list
#    asal jaanch mock se (network nahi)
_seen_url = []
def _fake_models(url, headers):
    _seen_url.append(url)
    return {"data": [{"id": "glm-4.6v-flash"}]}
_orig_get = model_preflight._get_json
model_preflight._get_json = _fake_models
# 4th trial C2: live probe asal network call karta tha (nakli key
# api.z.ai gayi), prepush flaky/fail. Probe bhi mock.
_orig_probe = model_preflight.live_probe_result
model_preflight.live_probe_result = (
    lambda provider, model, env, opener=None: (True, "mock alive"))
try:
    out = model_preflight.run({"ZHIPU_API_KEY": "test-zhipu"})
finally:
    model_preflight._get_json = _orig_get
    model_preflight.live_probe_result = _orig_probe
z = [r for r in out if r["provider"] == "zhipu"]
# 18 Dec model-health: models-list row ke saath live-call row
# bhi aata hai (har route parkha jata hai) — models-list wala
# row ok hona chahiye, live row alag se verified field rakhta hai.
z_list = [r for r in z if "verified" not in r]
chk("preflight zhipu vision backup models-list ok",
    len(z_list) == 1 and z_list[0]["model"] == "glm-4.6v-flash"
    and z_list[0]["status"] == "ok"
    and _seen_url == ["https://api.z.ai/api/paas/v4/models"]
    and "cogview" not in json.dumps(out).lower())

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

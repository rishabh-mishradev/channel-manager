"""Zhipu vision route retired (1 Jan 2027, run97).

Purana free vision backup model models-list se gayab ho gaya tha aur
har run preflight warning + dead route probe de raha tha. Ab route
chain/preflight se asal mein hata diya gaya hai:
- chain/active routes mein zhipu nahi
- ZHIPU_API_KEY env ho par bhi koi zhipu call nahi hota
- preflight zhipu row/warning nahi deta
- photo route pehle ki tarah sirf Cloudflare/Agnes/Pixabay
Mock only, network bilkul nahi.
Chalao: python3 pipeline/tests/test_zhipu_vision_backup_17dec.py
"""
import io
import json
import os
import random
import sys
import urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images
import model_preflight
import provider_quota as pq
import reel_factory as rf
import vision_models as vm
from PIL import Image

fails = []


def chk(name, cond, *extra):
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
        "face_status": "uncropped", "detail_ok": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True, "reason": "asal photo"}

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

# 2) Zhipu vision route chain/active se asal mein hata
chk("zhipu vision chain mein nahi",
    vm.ZHIPU_VISION_MODEL not in vm.vision_chain_names({}))
chk("zhipu-vision active route nahi",
    "zhipu-vision" not in vm.active_vision_routes({}))

calls = {"n": 0}


def opener_must_not_call(req, timeout):
    calls["n"] += 1
    raise AssertionError("zhipu/koi route bina key call hua: "
                         + req.full_url)


reviews, wajah = rf.produce_visual_reviews_detailed(
    bgs, lines, "shayari", env={"ZHIPU_API_KEY": "test-zhipu"},
    opener=opener_must_not_call)
chk("zhipu key par bhi koi call nahi", calls["n"] == 0)
chk("review None (fail-closed), wajah saaf",
    reviews is None and "vision model mara hai" in wajah)

job = {"kind": "shayari"}
ok = rf.ensure_visual_reviews(
    job, bgs, lines, env={"ZHIPU_API_KEY": "test-zhipu"},
    opener=opener_must_not_call)
chk("ensure fail par bhi chain nahi rukti, wajah job mein",
    ok is False and "visual_reviews" not in job
    and "vision model mara hai" in job.get("visual_review_error", ""))
chk("zhipu paid-model env ka koi asar nahi (call zero)",
    calls["n"] == 0 and "zhipu" not in json.dumps(job).lower())

# 3) Preflight: zhipu models-list row/warning nahi
_seen_url = []


def _fake_models(url, headers):
    _seen_url.append(url)
    return {"data": [{"id": "gemini-3.5-flash-lite"}]}


_orig_get = model_preflight._get_json
_orig_probe = model_preflight.live_probe_result
model_preflight._get_json = _fake_models
model_preflight.live_probe_result = (
    lambda provider, model, env, opener=None: (True, "mock alive"))
try:
    out = model_preflight.run({"ZHIPU_API_KEY": "test-zhipu"})
finally:
    model_preflight._get_json = _orig_get
    model_preflight.live_probe_result = _orig_probe
z = [r for r in out if r.get("provider") == "zhipu"]
chk("preflight mein zhipu row nahi", z == [], z)
chk("zhipu models-list call nahi",
    not any("api.z.ai" in u for u in _seen_url), _seen_url)
chk("preflight output mein cogview/bigmodel nahi",
    "cogview" not in json.dumps(out).lower()
    and "bigmodel" not in json.dumps(out).lower())

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

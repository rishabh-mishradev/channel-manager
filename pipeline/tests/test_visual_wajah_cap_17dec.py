"""Visual wajah cap precise lane (17 Dec): producer wajah 2000
tak banti thi par caller/generation_jobs 400/600 par kaat dete
the, join cap 1200 tha, song gate wajah jodta hi nahi tha —
4 line x 4 route ki wajah kat jaati thi, run andha rehta tha.
Network bilkul nahi (opener mock hai). Chalao:
python3 pipeline/tests/test_visual_wajah_cap_17dec.py"""
import json, os, random, sys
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
    img = Image.new("RGB", (270, 480))
    img.putdata([(r.randint(0, 255), r.randint(0, 255),
                  r.randint(0, 255)) for _ in range(270 * 480)])
    return img

bgs = [noise_img(1), noise_img(2)]
lines = ["ek ladka baarish mein", "dusri line ka scene"]
ENV = {"GEMINI_API_KEY": "test-key-not-real",
       "NVIDIA_API_KEY": "test-key-not-real"}

# Har route lamba malformed verdict de — wajah har line par
# 4 route x ~230 akshar, kul 1200 se upar jaani chahiye.
def opener_garbage(req, timeout):
    junk = "yeh verdict nahi hai " * 20
    if "generativelanguage" in req.full_url:
        return json.dumps({"candidates": [{"content": {"parts": [
            {"text": junk}]}}]}).encode()
    return json.dumps({"choices": [{"message": {
        "content": junk}}]}).encode()

job = {"id": "t", "channel": "snap", "kind": "song"}
ok = rf.ensure_visual_reviews(job, bgs, lines, env=ENV,
                              opener=opener_garbage)
err = job.get("visual_review_error") or ""
chk("producer fail par ensure False (gate fail-closed)", ok is False)
chk("wajah 1200 se lambi bachi (purana join cap kata nahi)",
    len(err) > 1200)
chk("wajah cap ke andar hai", len(err) <= rf.VISUAL_REVIEW_ERROR_MAX)
chk("dono line ki wajah hai (line 1 kata nahi)",
    "line 0:" in err and "line 1:" in err)
chk("chaaron route ki wajah hai",
    all(r in err for r in ("gemini", "nvidia",
                           "nvidia-llama-vision", "gemini-lite")))

# Cap ek hi jagah se: caller/generation_jobs purane 400/600 cap
# par wapas na jayein, song gate wajah jode.
root = os.path.join(os.path.dirname(__file__), "..")
def src(name):
    with open(os.path.join(root, name), encoding="utf-8") as f:
        return f.read()

rf_src, gj_src, sv_src = (src("reel_factory.py"),
                          src("generation_jobs.py"),
                          src("song_video.py"))
chk("shared cap constant 60000 (wajah poori, Copilot audit)",
    rf.VISUAL_REVIEW_ERROR_MAX == 60000
    and "VISUAL_REVIEW_ERROR_MAX = 60000" in rf_src)
chk("reel caller 400 cap gaya",
    "_scrub_secrets(_vr_err)[:400]" not in rf_src
    and "_scrub_secrets(_vr_err)[:VISUAL_REVIEW_ERROR_MAX]" in rf_src)
chk("generation_jobs 600/400 visual cap gaya",
    "_vr_err_early.strip()[:600]" not in gj_src
    and 'str(_vr_err or "")[:600]' not in gj_src
    and "rf.VISUAL_REVIEW_ERROR_MAX" in gj_src)
chk("join cap producer wajah se bada",
    "return s[:64000]" in gj_src and "return s[:1200]" not in gj_src
    and "return s[:2800]" not in gj_src)
chk("song gate producer wajah jodta hai",
    '"visual review producer fail: "' in sv_src
    and "rf.VISUAL_REVIEW_ERROR_MAX" in sv_src)
chk("duplicate wajah skip (meta reasons dobara nahi)",
    'str(x).startswith(' in gj_src
    and '"visual review producer fail:"' in gj_src)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

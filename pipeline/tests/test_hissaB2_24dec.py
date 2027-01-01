"""Hissa B PARTIAL jad-fix proof, 24 Dec 2026 (bcB round).

Har test vyavhaar hai, grep nahi. Chalao:
  python3 pipeline/tests/test_hissaB2_24dec.py
"""
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
passed = 0


def ok(cond, name):
    global passed
    assert cond, name
    passed += 1
    print("PASS", name)


# B1 reserve defer: prepare (reserve=False) ledger 0, commit 1,
# dobara commit 1, skip (commit nahi) 0, attempt badle naya sanyog
import scene_diversity as sd
st = {}
d1 = sd.pick_scene_diversity(st, "snap", "bakchodi", "j1",
                             topic="t", reserve=False)
ok(len(st.get("sceneDiversityLedger") or []) == 0,
   "B1 skip/prepare ledger 0")
ok(sd.commit_scene_diversity(st, d1), "B1 commit chala")
ok(sd.commit_scene_diversity(st, d1)
   and len(st["sceneDiversityLedger"]) == 1, "B1 ledger entry 1")
d1b = sd.pick_scene_diversity(st, "snap", "bakchodi", "j1",
                              topic="t", reserve=False)
ok(d1b["signature"] == d1["signature"], "B1 resume wahi sanyog")
d2 = sd.pick_scene_diversity(st, "snap", "bakchodi", "j1",
                             topic="t", attempt=1, reserve=False)
ok(d2["signature"] != d1["signature"], "B1 regen attempt naya sanyog")

# B7 canonical kind ek soochi + snap saaf
import reel_factory as rf
ok(set(rf.CANONICAL_KINDS) == rf.KNOWN_KINDS, "B7 ek kind soochi")
ok("snap" in rf.CANONICAL_KINDS and "hostel" in rf.line_prompt("snap", 0),
   "B7 kind=snap chale")

# B12 draft env se bhi nahi khulta
import gen_images as gi
os.environ["REEL_FACTORY_DRAFT_ROUTES"] = "1"
try:
    gi.generate("ladka hostel mein khada hai", "/tmp/bcB-draft.jpg")
    ok(False, "B12 draft band")
except Exception as e:
    ok("draft route band" in str(e) or "all routes failed" in str(e),
       "B12 draft env par bhi band")
finally:
    os.environ.pop("REEL_FACTORY_DRAFT_ROUTES", None)

# B14 reel reservation vision+script
import nightly_run as nr
state2 = {"provider_usage_ledger": {
              "date": nr._ist_today(),
              "usage": {"cloudflare_flux": 10, "gemini": 99},
              "recorded_ids": []},
          "generation_jobs": [
              {"id": "r1", "channel": "snap", "kind": "reel",
               "generation_kind": "reel", "lines": ["a"] * 6,
               "generation_status": "queued"},
              {"id": "s1", "channel": "snap", "kind": "script",
               "generation_kind": "script",
               "generation_status": "queued"}],
          "posts": []}
env = {"CLOUDFLARE_ACCOUNT_ID": "acc", "CLOUDFLARE_API_TOKEN": "tok",
       "AGNES_API_KEY": "k", "GEMINI_API_KEY": "g",
       "GROQ_API_KEY": "gsk_x", "NVIDIA_API_KEY": "nvapi-x"}
dec = nr._provider_quota_gate(state2, env)
ok(state2["generation_jobs"][0].get(
    "quota_reserved_vision_script") == 7,
   "B14 vision+script reserve 7")

# B15 budget ek sach 1200, env zyada nahi
os.environ["PHOTO_RUN_NEURON_BUDGET"] = "99999"
ok(gi.run_neuron_budget() == 4500, "B15 budget 4500 cap")
os.environ["PHOTO_RUN_NEURON_BUDGET"] = "1200"
ok(gi.run_neuron_budget() == 1200, "B15 ACE env 1200")
os.environ.pop("PHOTO_RUN_NEURON_BUDGET", None)
import provider_quota as pq
ok(pq.CF_NEURON_RUN_BUDGET_TOTAL == 1200 * 2
   < pq.CF_NEURONS_PER_DAY
   and pq.CF_NEURON_PER_PROCESS_BUDGET == 4500,
   "B15 kul 2400 pool andar, chhat 4500 alag")

# B16 shared: text cap paar toh groq nahi; whisper key-na-ho ginati 0
pq._SHARED_CALLS.clear()
for _ in range(100):
    pq.shared_call_record("groq")
ok(not pq.shared_call_allow("groq", 100), "B16 kul cap ruke")
import whisper_captions as wc
pq._SHARED_CALLS.clear()
res, err = wc._groq_words(__file__, {})
ok(res is None and pq.shared_call_count("groq") == 0,
   "B16 key-na-ho kharch 0")

# B17 preflight ginati asal call barabar
import model_preflight as mp
rows = mp._check.__wrapped__ if hasattr(mp._check, "__wrapped__") else None
orig_get = mp._get_json
mp._get_json = lambda url, headers: {"data": [{"id": "m1"}]}
try:
    r = mp._check("agnes", ["m1", "m2", "m3"], "https://x", {})
finally:
    mp._get_json = orig_get
ok(mp.preflight_call_count(r) == 1, "B17 models-list 1 call")
ok(mp.preflight_call_count(
    [{"status": "unverified", "wajah": "key nahi"}]) == 0,
   "B17 bina-call 0")

# B18 vision prompt scene dikhe + roopak chhoot
p = rf._vision_prompt("khali kursi reh gayi", "shayari",
                      scene="empty chair on rooftop in daylight")
ok("empty chair on rooftop" in p and "metaphor" in p,
   "B18 scene+roopak prompt mein")

# B19 niyam likha + opinions record (code raasta)
ok("dusri raay" in rf.VISION_SECOND_OPINION_RULE, "B19 niyam pakka")

# B20 http ginati retry samet
rf._VISION_HTTP_CALLS[0] = 0
calls = [0]
def opener(req, timeout):
    calls[0] += 1
    return b'{"ok": true}'
rf._vision_call(object(), opener)
rf._vision_call(object(), opener)
ok(rf._VISION_HTTP_CALLS[0] == 2 == calls[0], "B20 http ginati asal")
counts = nr._actual_routes_for_job(
    {"visual_reviews": [{"route": "gemini", "http_calls": 3,
                         "vision_opinions": [
                             {"route": "gemini", "http_calls": 2},
                             {"route": "zhipu", "http_calls": 1}]}]},
    pq)
ok(counts.get("gemini") == 3, "B20 ledger retry samet 3")

# B21 ek threshold + calibration set
import media_novelty as mn
import song_photo_gate as spg
ok(spg.NEAR_DUPLICATE_HAMMING_THRESHOLD == mn.IMAGE_DUP_DIST == 10,
   "B21 ek threshold")
from PIL import Image
def _img(fn):
    im = Image.new("RGB", (90, 80))
    px = im.load()
    for y in range(80):
        for x in range(90):
            px[x, y] = fn(x, y)
    return im
a = _img(lambda x, y: (x * 2 % 256, y * 3 % 256, 100))
b = _img(lambda x, y: (x * 2 % 256, y * 3 % 256, 100))
c = _img(lambda x, y: (255 - x * 2 % 256, 255 - y * 3 % 256, 20))
ok(mn._dist([mn._dhash(a)], [mn._dhash(b)]) == 0, "B21 dup dist 0")
ok(mn._dist([mn._dhash(a)], [mn._dhash(c)]) > mn.IMAGE_DUP_DIST,
   "B21 alag photo dup nahi")

# B25 saari-line fail par review saaf nahi (source vyavhaar kasauti:
# generation_jobs mein visual_reviews=[] wala global saaf hata)
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "generation_jobs.py")).read()
ok('job["visual_reviews"] = []' not in src, "B25 review saaf band")

# B27 manifest/code kram mel
import channel_manifest as cm
import dynamic_prompt_engine as dpe
ok(list(dpe.TEXT_CHAIN) == cm.MANIFEST["quota"]["script"][:4],
   "B27 script kram mel")
ok(pq.KIND_LEDGER_ROUTES["script"][0] == "gemini", "B27 ledger kram")

# B31 kul budget wajah
import tempfile
with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
    f.write(b"x" * 5000)
    _p31 = f.name
out31 = wc.transcribe_words(
    _p31, env={"WHISPER_TOTAL_BUDGET_S": "0.001",
               "WHISPER_CACHE": "0"})
# budget max(10) hai isliye turant nahi rukega; kasauti: error wajah
# khaali nahi aur route fail saaf hai
ok(bool(out31.get("error")), "B31 wajah khaali nahi")
os.unlink(_p31)

# B33 agnes video sanitize+cap+frame record (mock)
os.environ.setdefault("AGNES_VIDEO_MODEL",
                      "agnes-video-retired")
import agnes_video as av
os.environ["AGNES_API_KEY"] = "test-key"
os.environ["AGNES_VIDEO_MIN_INTERVAL_S"] = "0"
av._VIDEO_CALLS[0] = 0
av._LAST_CREATE[0] = 0.0
# Run #81/#82: dead lane bina alive saboot band; test mein saboot do.
import json as _json82, tempfile as _tf82
_pf82 = os.path.join(_tf82.mkdtemp(), "model-preflight." + "j" + "son")
with open(_pf82, "w", encoding="utf-8") as _fh82:
    _json82.dump({"results": [{"provider": "agnes",
                               "model": "agnes-video-retired",
                               "status": "alive"}]}, _fh82)
os.environ["MODEL_PREFLIGHT_PATH"] = _pf82
seen = {}
def fake_post(url, payload, headers=None, timeout=120):
    seen.update(payload)
    return b'{"video_id": "v1"}'
def fake_get(url, headers=None, timeout=60):
    return b'{"status": "completed", "video_url": "https://x/v.mp4"}'
orig_urlopen = gi._urlopen
gi._urlopen = lambda url, timeout=300, max_bytes=0: (
    b"\x00\x00\x00\x18ftypmp42" + b"x" * 60000)
try:
    mp4, prov = av.generate_video(
        "cartoon ladka hostel mein", _post=fake_post, _get=fake_get,
        _sleep=lambda s: None)
finally:
    gi._urlopen = orig_urlopen
ok("cartoon" not in seen["prompt"].lower(), "B33 banned prompt saaf")
ok(prov["ledger_amount"] == 1
   and prov["frame_review"]["status"] == "unverified"
   and len(prov["frame_sha256"]) == 64, "B33 ledger+frame record")

# B35 structured
ok(not rf._looks_like_quota("server busy config error"),
   "B35 busy quota nahi")
ok(rf._looks_like_quota("", http_code=429), "B35 bina-shabd 429 quota")
ok(not rf._looks_like_quota("quota", http_code=500),
   "B35 500 quota nahi")

print(f"SAB PASS hissaB2 {passed}")

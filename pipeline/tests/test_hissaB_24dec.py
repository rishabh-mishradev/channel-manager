"""Hissa B (B1-B35) jad-fix vyavhaar test, 24 Dec 2026."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

passed = 0


def ok(cond, name):
    global passed
    assert cond, name
    passed += 1
    print("PASS", name)


# B1/B3 diversity idempotent + cross-channel
import scene_diversity as sd
state = {}
a = sd.pick_scene_diversity(state, "snap", "bakchodi", "job1", topic="t")
b = sd.pick_scene_diversity(state, "snap", "bakchodi", "job1", topic="t")
ok(a["signature"] == b["signature"], "B1 wahi job wahi sanyog")
ok(len(state["sceneDiversityLedger"]) == 1, "B1 ledger entry 1")
c = sd.pick_scene_diversity(state, "editing", "editing", "job2", topic="t")
ok(c["signature"] != a["signature"], "B3 dusra channel alag sanyog")
state600 = {"sceneDiversityLedger": [
    {"signature": f"snap|loc{i}|c|l|w|p", "job_id": f"old{i}"}
    for i in range(600)]}
d = sd.pick_scene_diversity(state600, "snap", "bakchodi", "new", topic="x")
ok(bool(d["signature"]), "B3 600 purane par naya sanyog")
ok(len(state600["sceneDiversityLedger"]) <= 501, "B3 ledger seema")

# B2 per-line prompt do location/wardrobe nahi
import reel_factory as rf
prompts = [rf.line_prompt("bakchodi", i, f"line {i}", diversity=a)
           for i in range(7)]
ok(all("river steps" not in p for p in prompts), "B2 do location nahi")
ok(len(set(prompts)) == 7, "B2 har line alag")
ok("keep the scene location" in prompts[0], "B2 location lock")

# B5/B6 sanitize + safe context
import gen_images as gi
from real_photo_rules import banned_style_in, sanitize_banned_style
ok("cartoon" not in gi.scene_prompt("cartoon ladka hostel mein").lower()
   or "real-life" in gi.scene_prompt("cartoon ladka"), "B5 scene sanitize")
for phrase in ("usne drawing banayi", "animated ladka",
               "comic timing", "drawing room mein baitha"):
    ok(banned_style_in(phrase) is None, f"B6 safe: {phrase}")
ok(banned_style_in("cartoon style photo banao") is not None,
   "B6 asal cartoon-maang reject")
try:
    gi.cloudflare("cartoon photo", seed=1)
    ok(False, "B5 direct route gate reject")
except Exception as e:
    ok("banned" in str(e).lower(), "B5 direct route gate reject")

# B7 snap kind
ok("hostel" in rf.line_prompt("snap", 0), "B7 kind=snap chale")
ok(rf.quality_gate([], [], "snap")["reasons"], "B7 quality_gate snap pehchane")

# B8/B9/B10/B11/B12 provider
ok([r for r, _ in gi.ROUTES] == ["cloudflare", "agnes", "pixabay"], "B12 route CF+Agnes+Pixabay")
ok(not hasattr(gi, "pollinations") and not hasattr(gi, "ovh"),
   "B12 mare route code gayab")
calls = []
orig_post = gi._post
os.environ["AGNES_API_KEY"] = "test-key-123456"
os.environ["AGNES_PHOTO_MIN_INTERVAL_S"] = "0"
import base64, io, json
from PIL import Image
buf = io.BytesIO()
Image.new("RGB", (736, 1312), (120, 90, 60)).save(buf, "JPEG")
# textured karo taaki flat gate pass ho
img = Image.new("RGB", (736, 1312))
px = img.load()
for y in range(0, 1312, 8):
    for x in range(0, 736, 8):
        c = ((x * 7 + y) % 256, (y * 5 + x) % 256, (x + y) % 256)
        for dy in range(8):
            for dx in range(8):
                px[x + dx, y + dy] = c
buf = io.BytesIO(); img.save(buf, "JPEG", quality=90)
b64 = base64.b64encode(buf.getvalue()).decode()
def fake_post(url, payload, headers=None, timeout=180):
    calls.append(payload)
    return json.dumps({"data": [{"b64_json": b64}]}).encode()
gi._post = fake_post
try:
    gi.agnes("ladka hostel mein", seed=111)
    gi.agnes("ladka hostel mein", seed=222)
finally:
    gi._post = orig_post
ok(calls[0]["prompt"] != calls[1]["prompt"], "B8 agnes seed salt alag payload")
ok("variation 111" in calls[0]["prompt"], "B8 sidecar sach salt gaya")

# B23 caption dialogue
ok(rf.sanitize_caption_lines(["Chalo aaj kuch naya karte hain"])
   == ["Chalo aaj kuch naya karte hain"], "B23 chalo dialogue bacha")
ok(rf.sanitize_caption_lines(["Caption: Chalo aaj kuch naya karte hain"])
   == ["Chalo aaj kuch naya karte hain"], "B23 caption prefix strip")

# B35 busy quota nahi, 429 quota hai
ok(not rf._looks_like_quota("server busy config error"), "B35 busy quota nahi")
ok(rf._looks_like_quota("HTTP 429"), "B35 429 quota")

# B27/B28 manifest + groq chunk
import channel_manifest as cm
ok(cm.MANIFEST["quota"]["script"][0] == "gemini", "B27 script chain gemini pehle")
ok("agnes" in cm.MANIFEST["quota"]["image"], "B27 image chain agnes")
import dynamic_prompt_engine as dpe
ok(dpe.TEXT_CHAIN == ("gemini", "groq", "nvidia", "gemini-hard"),
   "B27 TEXT_CHAIN mel")
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "dynamic_prompt_engine.py"), encoding="utf-8").read()
ok("tukde-jod band" in src, "B28 groq chunk jod band")
ok('os.environ["GEMINI_MODEL"]' not in src, "B27 env global nahi badalta")

# B16 shared groq ginati
import provider_quota as pq
pq._SHARED_CALLS.clear()
pq.shared_call_record("groq"); pq.shared_call_record("groq")
ok(pq.shared_call_count("groq") == 2, "B16 shared ginati")
ok(not pq.shared_call_allow("groq", 2), "B16 cap paar ruke")

# B17 preflight ginati
import model_preflight as mp
ok(mp.preflight_call_count([{"http": 200, "status": "alive"},
                            {"status": "unverified"}]) == 1,
   "B17 preflight call ginati")

# B32 key health unverified + vision env
import key_health as kh
row = [r for r in kh.key_health({"GEMINI_API_KEY": "x" * 20})
       if r["name"] == "GEMINI_API_KEY"][0]
ok(row["verified"] is False and row["sach"] == "present-unverified",
   "B32 key present-unverified saaf")
import vision_models as vm
ok(vm.gemini_review_models({"GEMINI_VISION_MODEL": "v-model",
                            "GEMINI_MODEL": "t-model"})[0] == "v-model",
   "B32 vision env alag")

# B33 agnes video sanitize/cap provenance field code mein
av_src = open(os.path.join(os.path.dirname(__file__), "..",
                           "agnes_video.py")).read()
ok("AGNES_VIDEO_DAILY_CAP" in av_src and "frame_review" in av_src,
   "B33 video cap+frame record")

# B21 threshold ek
import song_photo_gate as spg, media_novelty as mn
ok(spg.NEAR_DUPLICATE_HAMMING_THRESHOLD == mn.IMAGE_DUP_DIST,
   "B21 dup threshold ek")

# B13 textured image gate jawab+wajah
from real_photo_rules import validate_real_photo_image
res = validate_real_photo_image(buf.getvalue(), "ladka")
ok("reason" in res and "metrics" in res, "B13 gate jawab+wajah")

# B24 persist code + nightly fallback problem
import nightly_run as nr
item = {"render_fallback": "simple", "render_fallback_captions_ok": False,
        "generation_status": "done", "package_ready": True,
        "remote_verified": True, "approval_pending": True,
        "media_url": "https://x/y.mp4"}
ok(not nr._ready_reviewable_item(item), "B24 fallback-fail reviewable nahi")

# B14 reservation: cap-1 par 3 job, sirf pehla ready bache
state2 = {"provider_usage_ledger": {
              "date": nr._ist_today(),
              "usage": {"cloudflare_flux": 24, "agnes": 120,
                        "local": 40},
              "recorded_ids": []},
          "generation_jobs": [
              {"id": f"j{i}", "channel": "snap", "kind": "image",
               "generation_status": "queued"} for i in range(3)],
          "posts": []}
env = {"CLOUDFLARE_ACCOUNT_ID": "acc", "CLOUDFLARE_API_TOKEN": "tok",
       "AGNES_API_KEY": "k"}
dec = nr._provider_quota_gate(state2, env)
queued = [j for j in state2["generation_jobs"]
          if j["generation_status"] == "queued"]
ok(len(queued) == 1, f"B14 cap-1 par 1 chale (queued={len(queued)})")

print(f"SAB PASS hissaB {passed}")

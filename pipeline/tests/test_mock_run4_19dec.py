"""4th virtual-run jaanch 19 Dec 2026 — generation rokne wali
kamiyaan fix ke saboot. Network bilkul nahi.
Chalao: python3 pipeline/tests/test_mock_run4_19dec.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images
import nightly_run
import provider_quota as pq
import reel_factory as rf
import supabase_sync
import vision_models

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# A1: 25 line gaana backgrounds cap par nahi marega (mock generate)
_orig_gen = gen_images.generate
def _fake_gen(prompt, path, seed=0, **kw):
    from PIL import Image
    Image.new("RGB", (576, 1024), (120, 90, 60)).save(path)
    import hashlib, json
    data = open(path, "rb").read()
    route = "agnes"
    open(path + ".route", "w").write(route)
    json.dump({"version": 2, "source": "generated",
               "provider": "agnes-ai", "model": "agnes-image-2.5-flash",
               "route": route, "bytes": len(data),
               "sha256": hashlib.sha256(data).hexdigest(),
               "prompt_sha256": hashlib.sha256(
                   gen_images._subject_lock_prompt(
                       prompt).encode()).hexdigest(),
               "width": 576, "height": 1024},
              open(path + ".json", "w"))
    return route
gen_images.generate = _fake_gen
import tempfile
try:
    with tempfile.TemporaryDirectory() as td:
        job = {"id": "song-25", "kind": "song", "channel": "snap"}
        lines = [f"line {i} mohabbat" for i in range(25)]
        imgs, label = rf.backgrounds(job, 25, td, lines)
        chk("A1 25-line gaana backgrounds pass", len(imgs) == 25)
        # A2: cached verify fail + regeneration safal = missing nahi
        job2 = {"id": "song-cache", "kind": "song", "channel": "snap"}
        imgs1, _ = rf.backgrounds(job2, 2, td, lines[:2])
        # sidecar bigaado (sha mismatch)
        import glob, json
        for sc in glob.glob(os.path.join(td, "assets", "*.json")):
            d = json.load(open(sc)); d["sha256"] = "0" * 64
            json.dump(d, open(sc, "w"))
        imgs2, _ = rf.backgrounds(job2, 2, td, lines[:2])
        chk("A2 cached fail + regen safal = photo mili",
            len(imgs2) == 2)
finally:
    gen_images.generate = _orig_gen

# A4: bina-key route cap nahi khayenge, rescue milega
# (active routes mein sab, sirf openrouter key + opener pass)
GOOD = {"subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True, "reason": "asal photo"}
import io, json as _json
class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False
def _opener(req, timeout=None):
    return {"choices": [{"message": {"content": _json.dumps(GOOD)}}]}
from PIL import Image
import random
_r = random.Random(7)
_img = Image.new("RGB", (270, 480))
_img.putdata([(_r.randint(0, 255), _r.randint(0, 255),
               _r.randint(0, 255)) for _ in range(270 * 480)])
try:
    reviews, wajah = rf.produce_visual_reviews_detailed(
        [_img], ["ek ladka"], "shayari",
        env={"OPENROUTER_API_KEY": "test-or"}, opener=_opener)
    chk("A4 bina-key cap nahi khata, openrouter rescue",
        reviews is not None)
except Exception as e:
    chk(f"A4 exception {e}", False)

# A5: resume seema paar = blocked
state = {"generation_jobs": [{
    "id": "j1", "kind": "reel", "channel": "snap",
    "generation_status": "WAITING_FOR_FREE_QUOTA",
    "resume_count": 3,
    "waiting_since": "2026-12-01T00:00:00+00:00"}]}
supabase_sync.auto_resume_waiting(state, env={"AGNES_API_KEY": "x"})
chk("A5 resume seema paar blocked",
    state["generation_jobs"][0]["generation_status"] == "blocked")

# B3: provider_quota agnes_video KeyError nahi
try:
    r = pq.pick_route("agnes_video", {"agnes": True})
    chk("B3 agnes_video pick_route crash nahi", isinstance(r, dict))
except Exception as e:
    chk(f"B3 exception {e}", False)

# C1: vision chain khaali nahi (sirf groq alive)
routes = vision_models.active_vision_routes(
    env={}, preflight_results=[
        {"provider": "groq", "model": "x", "status": "alive"}])
chk("C1 groq-only alive par chain khaali nahi", len(routes) > 0)

# C5: gate jhootha green nahi
g = nightly_run.gate_verdict({"generation_jobs": [
    {"generation_status": "done", "artifact": "a.jpg",
     "approval_pending": False},
    {"generation_status": "blocked"},
    {"generation_status": "blocked"}]}, event="schedule")
chk("C5 blocked+approval0 gate fail", g["exit_code"] == 1)
# 24 Dec A11 sakhti: approval_ready ginati ke liye https
# media_url lazmi hai (bina media Approval READY jhooth tha);
# fixture asal READY item deta hai, gate dheela nahi hua.
g2 = nightly_run.gate_verdict({"generation_jobs": [
    {"generation_status": "done", "artifact": "a.mp4",
     "approval_pending": True, "package_ready": True,
     "remote_verified": True,
     "media_url": "https://cdn.example/a.mp4"}]}, event="schedule")
chk("C5 asal done+approval gate pass", g2["exit_code"] == 0)

# B7: lyrics truncation band
try:
    rf.ace_lyrics_pronunciation(["x" * 681])
    chk("B7 lambi line katauti band", False)
except ValueError:
    chk("B7 lambi line katauti band", True)

# Ledger: photo_manifest ginati
counts = nightly_run._actual_routes_for_job(
    {"photo_manifest": [
        {"status": "ready", "route": "agnes"}] * 4,
     "visual_reviews": [{"route": "zhipu-vision"},
                        {"route": "openrouter-nemotron"}]}, pq)
chk("Ledger manifest 4 photo gini", counts.get("agnes") == 4)
chk("Ledger zhipu alag", counts.get("zhipu") == 1)
chk("Ledger openrouter nvidia mein nahi",
    counts.get("openrouter") == 1 and "nvidia" not in counts)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

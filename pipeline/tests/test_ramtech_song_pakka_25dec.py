# Run #83 pakka ilaaj: RamTech proof-less carry/seed band,
# gaana chorus-repeat escalation band (wahi transcript single
# 0.90 PASS, double 0.50 FAIL tha).
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr
import generation_jobs as gj
from song_vocal_quality import _lyric_match

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

SHA = "a" * 64
proof = [{"line_id": i, "status": "ready",
          "provider": "cloudflare-workers-ai",
          "model": "flux-2-klein-4b", "sha256": SHA,
          "prompt_sha256": SHA} for i in range(4)]
chk("verified proof pass", nr._proof_list_verified(proof))
chk("khaali proof fail", not nr._proof_list_verified([]))
chk("item manifest se verified",
    nr._item_photo_proof_verified({"photo_manifest": proof}))
chk("item proof-less fail",
    not nr._item_photo_proof_verified({"photo_proof": []}))

# Carry: proof-less done ramtech carry nahi hoga
item = {"id": "test-reel-ramtech-20261225", "channel": "ramtech",
        "kind": "reel", "generation_status": "done",
        "package_ready": True, "remote_verified": True,
        "approval_pending": True,
        "media_url": "https://x.example/r.mp4",
        "photo_proof": [],
        "requested_at": __import__(
            "datetime").datetime.now().date().isoformat()}
report = []
jobs = nr._carry_forward_ready_items(
    [], {"posts": [item], "generation_jobs": []}, report=report)
chk("proof-less carry band", jobs == [])
chk("carry wajah report mein",
    any("photo_proof" in str(r.get("wajah")) for r in report))
item2 = dict(item, photo_proof=proof)
jobs2 = nr._carry_forward_ready_items(
    [], {"posts": [item2], "generation_jobs": []})
chk("proof wala carry hoga", len(jobs2) == 1)

# Seed: aaj ki done proof-less test-reel dobara queue
import datetime
today = datetime.datetime.now(
    datetime.timezone(datetime.timedelta(hours=5, minutes=30))
).date().isoformat().replace("-", "")
seed_item = {"id": f"test-reel-ramtech-{today}",
             "channel": "ramtech", "generation_status": "done",
             "photo_proof": []}
state = {"posts": [seed_item], "generation_jobs": []}
env = {"ENSURE_REEL_JOB": "true", "ENSURE_REEL_CHANNEL": "ramtech",
       "GENERATION_PROOF_BUNDLE": "false"}
out = nr.ensure_reel_job(state, env, force=True)
chk("seed proof-less dobara queue",
    out.get("seeded") is True
    and seed_item["generation_status"] == "queued")

# Gaana: escalation chorus band, duration chhoti
imp1 = gj._song_improvement_from_vocal({}, attempt=1)
imp2 = gj._song_improvement_from_vocal({}, attempt=2)
chk("esc chorus band dono",
    imp1["escalation"]["chorus_repeat"] is False
    and imp2["escalation"]["chorus_repeat"] is False)
chk("esc duration single-pass",
    imp1["escalation"]["duration_cap"] <= 35
    and imp2["escalation"]["duration_cap"]
    < imp1["escalation"]["duration_cap"])

# Run #83 asal transcript: single PASS, double FAIL
lines = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon,",
         "Kal yehi mohabbat ban jayegi"]
tr = ("हम्हाम अभी शांक के लिए लिखता हूँ कभी जरूरत बन जाएगी अज "
      "रफ्सों में बयान करता हूँ खल यही मोहबत बन जाएगी अभिशो के")
words = [{"word": w} for w in tr.split()]
chk("run83 transcript single 0.85+",
    _lyric_match(lines, words)["score"] >= 0.85)
chk("run83 transcript double fail (jad saboot)",
    _lyric_match(lines + lines, words)["score"] < 0.60)

print("FAILURES:", fails)
sys.exit(1 if fails else 0)

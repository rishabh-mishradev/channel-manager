"""End-to-end mock (23 Dec): novelty -> photo -> RamTech ek saath,
stale haalat ke saath. Chalao:
PYTHONPATH=pipeline python pipeline/tests/test_e2e_mock_23dec.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import reel_factory as rf  # noqa: E402

PASS = 0
FAIL = []


def check(name, cond):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name)
        print("FAIL", name)


# 1) Novelty: W51 master adhura + derivative ready -> naya gaana khule
state = {"generation_jobs": [
    {"id": "snap-song-2026-W51", "post_id": "p51", "kind": "reel",
     "status": "queued", "media_url": "https://x/old.mp4"},
    {"id": "thumb51", "master_id": "snap-song-2026-W51",
     "kind": "thumbnail", "status": "approved"}],
    "posts": []}
check("e2e-novelty-khula", nreg._old_week_entry_stale(
    state, {"job_id": "snap-song-2026-W51", "post_id": "p51"},
    "snap-song-2026-W52") is True)
# Published phir bhi rukega
state["generation_jobs"][0]["published_url"] = "https://youtube.com/x"
check("e2e-published-ruka", nreg._old_week_entry_stale(
    state, {"job_id": "snap-song-2026-W51", "post_id": "p51"},
    "snap-song-2026-W52") is False)

# 2) Photo: scene saral, prompt chhota, regen escalation
prompt = rf.line_prompt("shayari", 0, "koi lyric line yahan hai")
check("e2e-scene-ek-aadmi", "woman" not in prompt.lower())
check("e2e-prompt-lyric-hai", "koi lyric" in prompt)
check("e2e-prompt-lambai", len(prompt) <= 900)
check("e2e-regen-feedback",
      "hands" in rf._build_regen_feedback_suffix("anatomy hand fail"))
from PIL import Image  # noqa: E402
_key, b64 = rf._vision_thumb(Image.new("RGB", (576, 1024), (120, 90, 60)))
check("e2e-thumb-bada", len(b64) > 1000)

# 3) RamTech: row channel khaali ho toh bhi wajah aaye, kabhi khaali nahi
summary = {"proof_bundle_required": True, "generation_jobs": [
    {"id": "test-reel-ramtech-20261222", "kind": "ramtech",
     "generation_status": "blocked",
     "generation_error": "quota khatm"}]}
verdict = nr.gate_verdict(summary)
check("e2e-ramtech-wajah", "ramtech short not reviewable" in
      verdict["wajah"] and "quota khatm" in verdict["wajah"])
summary2 = {"proof_bundle_required": True, "generation_jobs": []}
v2 = nr.gate_verdict(summary2)
check("e2e-wajah-kabhi-khaali-nahi",
      "job chala hi nahi" in v2["wajah"]
      and "gaana job chala hi nahi" in v2["wajah"])

print(f"{PASS} PASS / {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)

"""Run #78 jad fix: banned prompt, RamTech concept, similarity
review regen, gaana annotation. Sakhti barkarar har jagah."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import nightly_run as nr
import ramtech_p0 as rp
from real_photo_rules import (banned_style_in, ensure_real_photo_prompt,
                              sanitize_banned_style,
                              validate_real_photo_prompt)

ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)

# 1 FrameWala banned shabd prompt banne par saaf, gate sakht
for t in ("FrameWala 2D Animation editing",
          "Photo se cartoon tak ka safar",
          "pencil sketch portrait", "anime painting lesson"):
    o = sanitize_banned_style(t)
    check(f"sanitize saaf: {t[:24]}", banned_style_in(o) is None)
check("safe context bacha",
      "drawing room" in sanitize_banned_style("drawing room sofa"))
try:
    validate_real_photo_prompt("a cartoon scene")
    check("gate ab bhi sakht", False)
except ValueError:
    check("gate ab bhi sakht", True)
check("ensure sanitized chalega",
      "real-life" in ensure_real_photo_prompt(
          sanitize_banned_style("2D animation lesson")))

# 2 RamTech concept field generation par, gate pass, label sach
item = {"id": "ramtech-test-1", "channel": "ramtech",
        "topic": "cafe ke liye QR ordering — problem: rush mein deri"}
gj._ensure_ramtech_concept_fields(item)
check("topic se brief", item["occupation"] == "cafe"
      and item["service"] == "QR ordering"
      and "rush" in item["problem"])
check("label field", item["concept_label"] == "concept demo"
      and item["visual_source"] == "concept_demo")
check("gate concept pass", rp.gate(item).get("ok") is True)
item2 = {"id": "ramtech-test-2", "channel": "ramtech", "topic": ""}
gj._ensure_ramtech_concept_fields(item2)
check("khaali topic rotation brief",
      all(item2[k] for k in ("occupation", "service", "problem"))
      and rp.gate(item2).get("ok") is True)
item3 = {"id": "x", "channel": "ramtech", "screenshot": "/tmp/nope.png"}
gj._ensure_ramtech_concept_fields(item3)
check("asal screenshot haath nahi laga",
      "concept_label" not in item3)
# bina label mockup ab bhi HOLD (sakhti)
check("bina label HOLD barkarar",
      rp.gate({"channel": "ramtech", "topic": "demo"}).get("ok")
      is not True)

# 3 similarity band dheela nahi (code parkh)
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "generation_jobs.py")).read()
check("review-band regen pakka",
      "WAITING_FOR_MEDIA_REVIEW" in src
      and "_regen_limit = max(_regen_limit, _attempt + 2)" in src)
check("owner review preview raasta",
      "media_review_pending" in src and "preview_only" in src)
mn = open(os.path.join(os.path.dirname(__file__), "..",
                       "media_novelty.py")).read()
check("distance band barkarar",
      "IMAGE_DUP_DIST" in mn and "IMAGE_REVIEW_DIST = 16" in mn)

# 4 annotation gaana wajah kate nahi, gaana pehle
long_why = ("proof bundle incomplete: snap short not reviewable "
            + "x" * 600 + "; editing short not reviewable " + "y" * 600
            + "; ramtech short not reviewable " + "z" * 600
            + "; song video package not reviewable [waiting: "
              "lyric match 0.14 wajah]")
ann = nr._gate_annotation({"exit_code": 1, "wajah": long_why,
                           "approval_ready": 0, "preview_ready": 3})
check("gaana wajah annotation mein", "lyric match 0.14" in ann)
check("gaana hissa pehle",
      ann.find("song video") < ann.find("snap short"))
check("ginati saath", "approval_ready=0" in ann)

# 5 design: generation se pehle alag-pan, cross-channel ledger
import scene_diversity as sd
import reel_factory as rf
state = {}
sigs = set()
for i in range(40):
    d = sd.pick_scene_diversity(state, "snap", "shayari",
                                f"job-{i}", "topic")
    sigs.add(d["signature"])
check("40 job 40 alag scene signature", len(sigs) == 40)
check("ledger reserve hua",
      len(state["sceneDiversityLedger"]) == 40)
# purana item signature bhi rokega (cross-channel history)
state2 = {"posts": [{"id": "old", "channel": "editing",
                     "scene_signature": list(sigs)[0]}],
          "sceneDiversityLedger": []}
d2 = sd.pick_scene_diversity(state2, "snap", "shayari", "job-0",
                             "topic")
check("history signature dohra nahi",
      d2["signature"] != list(sigs)[0])
p = rf.line_prompt("shayari", 0, "dil ki baat", diversity=d2)
check("prompt mein diversity setting", "Scene setting" in p)
check("seed salt har signature alag",
      len({sd.pick_scene_diversity({}, "snap", "song", f"s{i}")
           ["seed_salt"] for i in range(10)}) == 10)

print(f"\n{ok}/{ok+fail} PASS")
sys.exit(1 if fail else 0)

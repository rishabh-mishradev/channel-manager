"""18 Dec detail JSON wiring: families/effect/prompt/caption job mein."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import style_profiles as sp  # noqa: E402

FAIL = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAIL.append(name)


for ch, reels in [("snap", 19), ("ramtech", 14), ("editing", 28)]:
    t = sp.pick_template(ch, "2026-W51", 1, topic="test topic")
    check(f"{ch} template", bool(t))
    check(f"{ch} family", bool(t.get("style_family")))
    check(f"{ch} tareeka", bool(t.get("style_family_tareeka")))
    check(f"{ch} prompt_template", bool(t.get("style_prompt_template")))
    check(f"{ch} caption_tareeka", bool(t.get("style_caption_tareeka")))
    check(f"{ch} render_specs", bool(t.get("style_render_specs")))
    check(f"{ch} effect signature", bool(t.get("style_effect_signature")))
    check(f"{ch} cooldown 60", t.get("style_effect_cooldown") == 60)
    check(f"{ch} reels ginati", t.get("style_profile_reels") == reels)

sigs = {sp.pick_template("editing", "2026-W51", i, topic="x")
        ["style_effect_signature"] for i in range(20)}
check("20 slot 20 alag signature", len(sigs) == 20)
fams = {sp.pick_template("snap", "2026-W51", i, topic="x")
        ["style_family"] for i in range(14)}
check("snap family ghumti hai", len(fams) >= 4)

snap_path = os.path.join(os.path.dirname(__file__), "..",
                         "style_profiles", "snapbakchod.json")
raw = open(snap_path, encoding="utf-8").read()
check("snap mein 35K galat number nahi", "35K" not in raw)
data = json.loads(raw)
check("snap updated_18dec2026", "18dec2026" in str(
    data.get("updated_18dec2026", "")).replace(" ", "").lower()
    or bool(data.get("updated_18dec2026")))

print(f"\n{len(FAIL)} FAIL" if FAIL else "\nSAB PASS")
sys.exit(1 if FAIL else 0)

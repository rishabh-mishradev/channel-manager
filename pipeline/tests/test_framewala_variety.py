import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import framewala_variety as fv
from channel_formats import check_format

# saare brief styles maujood
styles = {s["style"] for s in fv.STYLES}
for need in ("animation_2d", "lyric_typography", "pencil_art",
             "portrait_edit", "wedding_cinematic", "haldi_edit",
             "color_grade", "vn_template", "before_after"):
    assert need in styles, need
    assert check_format("editing", need)
# fake demo ab bhi BAN
try:
    check_format("editing", "fake_ai_demo"); raise SystemExit("ban fail")
except ValueError:
    pass
# har combo unique: effect/thumbnail/song/reference alag
for k in ("effect", "thumbnail", "song_mood", "reference"):
    vals = [s[k] for s in fv.STYLES]
    assert len(vals) == len(set(vals)), k
# dedupe: history wala combo repeat nahi, chakkar mein sab alag
hist, seen = [], []
for i in range(len(fv.STYLES)):
    pick = fv.pick_next(hist, seed=f"reel-{i}")
    assert pick["combo_key"] not in seen, pick
    assert pick["unique"]
    seen.append(pick["combo_key"]); hist.append(pick)
# reel_factory wiring: editing job variety lagata hai
import reel_factory
job = {"id": "framewala-test", "channel": "editing", "kind": "editing",
       "lines": None, "topic": "x", "variety_history": hist[:3]}
lines, src = reel_factory.script_lines(job)
assert job["variety"]["style"] in styles and len(lines) >= 3
assert job["variety"]["combo_key"] not in seen[:3]
print("framewala variety PASS", job["variety"]["style"], src)

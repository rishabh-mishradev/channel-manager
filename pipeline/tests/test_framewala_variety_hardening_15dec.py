import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import framewala_variety as fv
import effect_recipe as er

# key-only history: wahi combo repeat nahi
p1 = fv.pick_next([], seed="s1")
p2 = fv.pick_next([p1["combo_key"]], seed="s1")
assert p2["combo_key"] != p1["combo_key"] and p2["unique"] is True

# 60 lagatar pick: combo aur line-set repeat 0
hist, combos, lines = [], set(), set()
for i in range(60):
    p = fv.pick_next(hist, seed="fixed")
    assert p["combo_key"] not in combos, i
    assert tuple(p["lines"]) not in lines, i
    assert p["unique"] is True
    combos.add(p["combo_key"]); lines.add(tuple(p["lines"])); hist.append(p)

# purane history roop crash nahi
assert fv.pick_next(["animation_2d"], seed="t")["style"]
assert fv.pick_next([{"style": "animation_2d", "combo_key": "a" * 16}], seed="t")["style"]

# deterministic
assert fv.pick_next([], seed="x") == fv.pick_next([], seed="x")

# malformed fail-closed
for bad in ([12345], ["nope"], [{"style": "unknown"}],
            [{"style": "animation_2d", "combo_key": "xyz"}],
            [{"style": "animation_2d", "line_variant": 99}]):
    try:
        fv.pick_next(bad); raise SystemExit(f"malformed pass {bad}")
    except ValueError:
        pass

# compat: purana combo_key hash aur variant0 = purani lines
assert fv.combo_key(fv.STYLES[0]) == "6292f0d232ffede6"
for s in fv.STYLES:
    assert len(s["line_variants"]) == 6 and s["line_variants"][0] == s["lines"]

# asal caller history dict roop: generation_jobs sirf recipe ko
# effect_recipe.append_history(state, variety["recipe"]) se store karta
# hai aur state["framewalaHistory"] hi variety_history bankar wapas aata
# hai. Usi roop mein 60 pick: combo + line-set repeat 0, line_variant bacha.
state, combos2, lines2 = {}, set(), set()
for i in range(60):
    hist2 = state.get("framewalaHistory", [])
    assert all(isinstance(h, dict) for h in hist2)
    p = fv.pick_next(hist2, seed=f"job-{i}")
    assert p["combo_key"] not in combos2, i
    assert tuple(p["lines"]) not in lines2, i
    assert p["unique"] is True, i
    entry = er.append_history(state, p["recipe"])
    assert entry["line_variant"] == p["line_variant"]
    assert entry["style"] == p["style"] and entry["combo_key"] == p["combo_key"]
    combos2.add(p["combo_key"]); lines2.add(tuple(p["lines"]))
# purana recipe (line_variant bina) ab bhi store hota hai, key nahi banti
old_state = {}
old_entry = er.append_history(
    old_state, er.pick_recipe([], category="haldi_edit", seed="old"))
assert "line_variant" not in old_entry
assert fv.pick_next(old_state["framewalaHistory"], seed="old")["style"]
# galat line_variant fail-closed
bad_recipe = er.pick_recipe([], category="haldi_edit", seed="bad")
bad_recipe["line_variant"] = 99
try:
    er.append_history({}, bad_recipe); raise SystemExit("bad lv pass")
except ValueError:
    pass
# effect_recipe seedha key-only history: wahi combo repeat nahi
r1 = er.pick_recipe([], category="portrait_edit", seed="s1")
r2 = er.pick_recipe([r1["combo_key"]], category="portrait_edit", seed="s1")
assert r2["combo_key"] != r1["combo_key"] and r2["unique"] is True

# reel_factory fallback: dynamic fail par job["variety"] reuse, dobara pick nahi
import reel_factory, dynamic_prompt_engine
_calls = {"n": 0}
_orig_pick = fv.pick_next
_orig_gen = dynamic_prompt_engine.generate
def _counting_pick(*a, **k):
    _calls["n"] += 1
    return _orig_pick(*a, **k)
def _boom(*a, **k):
    raise RuntimeError("dynamic band (test)")
fv.pick_next = _counting_pick
dynamic_prompt_engine.generate = _boom
try:
    job = {"id": "fallback-reuse", "channel": "editing", "kind": "editing",
           "lines": None, "topic": "x", "variety_history": []}
    lines, src = reel_factory.script_lines(job)
finally:
    fv.pick_next = _orig_pick
    dynamic_prompt_engine.generate = _orig_gen
assert _calls["n"] == 1, _calls
# 21 Dec hook+25s: hook pehle, variety lines beech mein, kul 6
assert lines[0] in reel_factory.HOOK_POOLS["editing"]
assert all(x in lines for x in job["variety"]["lines"])
assert len(lines) == 6
assert src == f"framewala-variety:{job['variety']['style']}"
print("framewala variety hardening PASS")

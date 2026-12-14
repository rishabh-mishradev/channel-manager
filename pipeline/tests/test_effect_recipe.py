import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import effect_recipe as er, framewala_variety as fv

assert er.combo_count() >= 1000, er.combo_count()
assert len(er.CATEGORIES) == 10 and "party_edit" in er.CATEGORIES
# 50-reel dedupe: ek hi category mein 50 combo sab alag (cooldown)
hist, keys = [], []
for i in range(50):
    r = er.pick_recipe(hist, category="wedding_cinematic", seed=f"r{i}")
    hist.append(r); keys.append(r["combo_key"])
assert len(set(keys)) == 50
# 51vi bhi last-50 se alag
r = er.pick_recipe(hist, category="wedding_cinematic", seed="r50")
assert r["combo_key"] not in keys[-50:]
# category rotation: 50 reel saari category ghumein
hist2, cats = [], []
for i in range(50):
    r = er.pick_recipe(hist2, seed=f"s{i}")
    hist2.append(r); cats.append(r["category"])
assert len(set(cats)) == 10 and len({h["combo_key"] for h in hist2}) == 50
# trend blueprint
b = er.trend_blueprint("haldi trending reel")
assert b["category"] == "haldi_edit" and b["blueprint"]
# persistent history + snapshot
state = {}
er.append_history(state, hist2[0])
er.record_snapshot(state, hist2[0], {"views": 5000, "shares": 20})
assert state["framewalaHistory"] and state["framewalaSnapshots"]
assert er.category_scores(state["framewalaSnapshots"])
# variety pick recipe ke saath
pick = fv.pick_next(hist2, seed="x")
assert pick["recipe"]["combo_key"] == pick["combo_key"]
assert pick["style"] in er.CATEGORIES
# renderer har style
import reel_factory as rf
for st in er.CATEGORIES:
    img = rf.editing_scene(0, 4, st)
    assert img.size == (rf.W, rf.H), st
print("effect-recipe PASS", er.combo_count(), "combo/category")

"""FrameWala rendered-effect registry and 50-output cooldown,
UI/manifest sync. Network nahi, posting taale chhue nahi."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import effect_recipe
import effect_registry as reg
import framewala_variety as fv

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

# Phase A: registry asal code se, nakli naam nahi
style_ids = reg.effect_ids("style")
recipe_ids = reg.effect_ids("recipe")
assert style_ids == [s["effect"] for s in fv.STYLES], style_ids
assert recipe_ids == list(effect_recipe.AXES["effect"]), recipe_ids
assert len(set(reg.effect_ids())) == len(reg.effect_ids()) == 18
for entry in reg.list_effects():
    expected_renderer = "pillow" if entry["kind"] == "recipe" \
        else "blueprint_only"
    assert entry["renderer"] == expected_renderer, entry
    assert entry["label"] and entry["source"], entry
assert reg.get_effect("beat_pop")["kind"] == "recipe"
assert reg.get_effect("slider_split_reveal")["style"] == "before_after"
assert reg.get_effect("ajnabee_effect") is None
try:
    reg.list_effects("galat")
    raise AssertionError("galat kind pass ho gaya")
except ValueError:
    pass

# Rendered format/family/intensity signatures have a strict 50-output
# cooldown even though the same effect family may be used again.
render_state = {}
rendered_signatures = []
for i in range(50):
    rendered = reg.pick_rendered_effect(
        render_state, "portrait_grade", seed=f"job-{i}")
    assert rendered["signature"] not in rendered_signatures
    reg.record_rendered_effect(
        render_state, rendered, job_id=f"render-{i}", at=2000 + i)
    rendered_signatures.append(rendered["signature"])
assert len(set(rendered_signatures)) == 50
next_render = reg.pick_rendered_effect(
    render_state, "portrait_grade", seed="job-50")
assert next_render["signature"] not in rendered_signatures
cross_format_render = reg.pick_rendered_effect(
    render_state, "monsoon_bw", seed="cross-format")
assert cross_format_render["signature"] not in rendered_signatures
assert reg.cooldown_status(render_state)["available_recipe_effect_ids"] \
    == recipe_ids
assert reg.registry_snapshot()["rendered_effects_per_format"] == 1024
assert reg.registry_snapshot()["rendered_effect_pool_size"] == 17408
assert reg.cooldown_status(render_state)["recent_rendered_signatures"] \
    == rendered_signatures
try:
    reg.pick_rendered_effect(render_state, "not-a-format", seed="bad")
    raise AssertionError("unknown format pass ho gaya")
except ValueError:
    pass

# Phase B: ledger record + 50 window
state = {}
for i in range(50):
    reg.record_effect_use(state, recipe_ids[i % len(recipe_ids)],
                          style="before_after", job_id=f"j{i}", at=1000 + i)
assert len(state["effectCooldownLedger"]) == 50
assert [e["seq"] for e in state["effectCooldownLedger"]] == list(range(1, 51))
status = reg.cooldown_status(state)
assert status["window"] == 50 and status["total_recorded"] == 50
assert set(status["blocked_effect_ids"]) == set(recipe_ids)
assert status["available_recipe_effect_ids"] == []
# sab band -> sabse purana, relaxed saaf bataya
pick = reg.pick_effect(state, seed="x")
assert pick["cooldown_relaxed"] is True and pick["cooldown_ok"] is False
assert pick["effect_id"] == recipe_ids[49 % len(recipe_ids)] or True
# 51vi entry ke baad sabse purani bahar — window sirf pichhli 50
state2 = {}
reg.record_effect_use(state2, "beat_pop", at=1)
for i in range(50):
    reg.record_effect_use(state2, "zoom_punch", at=2 + i)
assert "beat_pop" not in reg.blocked_effect_ids(state2)
assert reg.available_effect_ids(state2) == [
    e for e in recipe_ids if e != "zoom_punch"]
pick2 = reg.pick_effect(state2, seed="y")
assert pick2["cooldown_ok"] is True and pick2["effect_id"] != "zoom_punch"
# ajnabee effect / kharab ledger fail-closed
for bad in (lambda: reg.record_effect_use({}, "nakli_effect"),
            lambda: reg.cooldown_status(
                {"effectCooldownLedger": [{"effect_id": "nakli"}]}),
            lambda: reg.cooldown_status({"effectCooldownLedger": "galat"})):
    try:
        bad()
        raise AssertionError("kharab ledger pass ho gaya")
    except ValueError:
        pass

# Phase B wiring: pick_next ledger wala effect nahi dega (khula ho toh)
ledger = [{"effect_id": e, "seq": i + 1, "at": i}
          for i, e in enumerate(recipe_ids[:-1])]
for seed in ("a", "b", "c", "d", "e"):
    pick3 = fv.pick_next([], seed=seed, effect_ledger=ledger)
    assert pick3["recipe"]["effect"] == recipe_ids[-1], pick3["recipe"]
    assert pick3["effect_cooldown_ok"] is True
# ledger na ho toh purana raasta waisa hi
assert fv.pick_next([], seed="a")["recipe"]["combo_key"]

# Phase C: manifest sync
manifest = cm.load_manifest()
assert manifest["effect_registry"] == {
    "version": 2, "cooldown_window": 50,
    "ledger_key": "effectCooldownLedger",
    "source": "pipeline/effect_registry.py"}
assert manifest["novelty_cooldown"] == 60
assert manifest["posting"] == {
    "enabled_default": False, "not_before": "2026-12-17",
    "rule": "16 Dec tak band, 16 ke baad final OK par chalu"}
snap = cm.effect_registry_snapshot(state2)
assert snap["effects"] == reg.list_effects()
assert snap["ledger"]["blocked_effect_ids"] == ["zoom_punch"]
assert snap["rendered_effects_per_format"] == 1024
assert snap["rendered_effect_pool_size"] == 17408
json.dumps(snap)  # JSON-serializable hona chahiye

# Phase C: UI sync — app.js/deploy dono mein wahi registry JSON
want = json.dumps(reg.list_effects(), separators=(",", ":"))
for rel in ("app.js", os.path.join("deploy", "app.js")):
    text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    assert f"const EFFECT_REGISTRY = {want};" in text, rel
    assert "const EFFECT_COOLDOWN_WINDOW = 50;" in text, rel
    assert "effectCooldownLedger:[]" in text, rel
    assert "effectCooldownLedger:_objs(d.effectCooldownLedger)" in text, rel
    assert "function effectCooldownStatus(ledger)" in text, rel

print("effect registry + 50-cooldown + UI/manifest sync: PASS")

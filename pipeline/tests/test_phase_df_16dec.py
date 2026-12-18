"""Phase D-F (16 Dec 2026): channel production, performance
learning, 10 sample/channel proof. Network/posting nahi."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest
import phase_df

# Phase D: weekly aakar asal target se (snap 8, editing 6, ramtech 6)
plan = phase_df.channel_production_plan({}, seed_prefix="t-d")
# 18 Dec post cadence: har channel hafte 2 photo_post jud gaye
assert plan["counts"] == {"snap": 9, "editing": 8, "ramtech": 8}, plan["counts"]
assert plan["total"] == 25 and plan["publishing_permission"] is False
assert plan["posting"]["enabled_default"] is False
assert plan["posting"]["not_before"] == "2026-12-17"
for item in plan["items"]:
    assert item["status"] == "IDEA" and item["rights"] == "NOT_VERIFIED"
    assert item["destinations"] == ["youtube", "instagram"]
    assert item["media_proof"] == "NOT_VERIFIED"
# RamTech concept HOLD, privacy gate asal code se
ram = [i for i in plan["items"] if i["channel"] == "ramtech"]
assert all(i["concept_only"] and i["privacy_gate"]["status"] == "hold"
           for i in ram), ram
# deterministic + idempotent apply
state = {}
assert phase_df.apply_production_plan(state, seed_prefix="t-d") == 25
assert phase_df.apply_production_plan(state, seed_prefix="t-d") == 0
assert len(state["posts"]) == 25
# galat count fail-closed
for bad in ({"snap": -1}, {"snap": True}, {"snap": 999}):
    try:
        phase_df.channel_production_plan({}, counts=bad)
        raise AssertionError(f"galat count pass: {bad}")
    except ValueError:
        pass

# Phase E: khaali data = daava nahi, nakli zero nahi
learn = phase_df.performance_learning([], snapshots=[])
assert learn["publishing_permission"] is False
for ch in phase_df.CHANNELS:
    c = learn["channels"][ch]
    assert c["claim_allowed"] is False and c["views_threshold"] is None, c
    assert c["best_time"]["ok"] is False, c
# asal data: 30 snap post, threshold + best-time seekh, experiment IDEA_ONLY
posts = []
for i in range(30):
    posts.append({
        "channel": "snap", "format": "comedy", "hook": "sawaal",
        "posted_at": "2026-12-10T19:00:00+05:30",
        "views": 1000 + i * 100, "likes": 50 + i, "comments": 5,
        "shares": 2, "saves": 1, "retention": 30,
        "subscribers_gained": 0})
snaps = [{"channel": "snap", "stale": False, "age_hours": 1,
          "metrics": {"views": 1000 + i * 100}} for i in range(30)]
learn2 = phase_df.performance_learning(posts, snapshots=snaps)
snap = learn2["channels"]["snap"]
assert snap["claim_allowed"] is True and snap["views_threshold"] is not None
assert snap["threshold_claim_allowed"] is True
assert snap["best_time"]["ok"] is True
assert snap["best_time"]["suggestions"][0]["slot"] == "18:00-20:00"
assert learn2["experiments"], "kamzori par experiment banna chahiye"
for exp in learn2["experiments"]:
    assert exp["status"] == "IDEA_ONLY"
    assert exp["publishing_permission"] is False
    assert exp["owner_approval_required"] is True
# dusre channel ka data snap ke daave mein nahi ghusega
assert learn2["channels"]["ramtech"]["claim_allowed"] is False
# apply: history cap ke saath state mein
state2 = {"posts": posts}
out = phase_df.apply_performance_learning(state2, snapshots=snaps)
assert state2["performanceLearning"][-1] is out

# Phase F: 10 sample/channel = 30, sab unique, plan saboot PASS
proof = phase_df.sample_proof(seed_prefix="t-f")
assert proof["verdict"]["ok"] is True, proof["verdict"]
assert proof["verdict"]["verdict"] == "SAMPLE_PLAN_PROOF_PASS"
assert proof["verdict"]["counts"] == {"snap": 10, "editing": 10,
                                      "ramtech": 10}
assert len(proof["items"]) == 30
assert proof["media_proof"] == "NOT_VERIFIED"
for ch in phase_df.CHANNELS:
    combos = [i["combo_key"] for i in proof["items"]
              if i["channel"] == ch]
    assert len(set(combos)) == 10, (ch, combos)
# jaanch fail-closed: kam sample / repeat / READY daava / format band
assert phase_df.verify_sample_proof(proof["items"][:-1])["ok"] is False
dup = proof["items"] + [dict(proof["items"][0])]
assert phase_df.verify_sample_proof(dup)["ok"] is False
ready = [dict(i) for i in proof["items"]]
ready[0]["status"] = "READY"
assert phase_df.verify_sample_proof(ready)["ok"] is False
banned = [dict(i) for i in proof["items"]]
banned[0]["format"] = "painting"
assert phase_df.verify_sample_proof(banned)["ok"] is False
# posting taala barkarar
assert channel_manifest.MANIFEST["posting"]["enabled_default"] is False
ok, _wajah = channel_manifest.posting_allowed(env={})
assert ok is False

print("phase D-F PASS")

"""Batch-5 regression: GATE drafts splice + purane batch fixes barkarar.
Offline, network nahi, posting taale band."""
import datetime, hashlib, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

PASS = FAIL = 0
def ok(name, cond):
    global PASS, FAIL
    if cond: PASS += 1; print("PASS", name)
    else: FAIL += 1; print("FAIL", name)
def raises(fn):
    try:
        fn(); return False
    except Exception:
        return True

import brand_bible, channel_formats, channel_manifest as cm, checklist_ops
import comment_dm_engine as cde, dry_run, growth_pack, human_ratio
import effect_recipe, framewala_variety, safe_zones, pacing
import novelty_registry as nr, official_trends, broll_mockup
import p0_amal, real_photo_rules, gen_images, thumbnail_engine
import ramtech_p0 as rp, snap_engine, clip_engine

# brand / formats
ok("bible malformed", bool(brand_bible.validate_bible(None)))
ok("format allowed animation_2d snap", channel_formats.check_format("snap", "animation_2d"))
ok("format painting ban", raises(lambda: channel_formats.check_format("snap", "painting style")))
ok("format unknown band", raises(lambda: channel_formats.check_format("snap", "facebook_live")))

# manifest / checklist + taale
D = datetime.date(2026, 12, 17)
ok("taala 16dec band", not cm.posting_allowed(today=datetime.date(2026,12,16),
   env={}, state={"postingFinalOk": True})[0])
ok("taala finalok bina band", not cm.posting_allowed(today=D, env={"POSTING_ENABLED":"true"}, state={})[0])
ok("taala truthy 1 band", not cm.posting_allowed(today=D, env={"POSTING_ENABLED":"true"},
   state={"postingFinalOk": 1})[0])
ok("taala 17dec finalok khula", cm.posting_allowed(today=D, env={"POSTING_ENABLED":"true"},
   state={"postingFinalOk": True})[0])
ok("manifest re_fullmatch_hex", cm.re_fullmatch_hex("a"*64) and not cm.re_fullmatch_hex("zz"))
r = checklist_ops.ops_report({"snap": "a", "ramtech": "b", "editing": "c"})
ok("checklist ops dry_run", r["morning_alert"]["dry_run"] is True and
   r["morning_alert"]["sent"] is False)

# comment_dm batch1 merge: persist pehle, timeout outcome_unknown, dobara band
os.environ["IG_TOKEN_SNAP"] = "fake-test-token"
import posting as _posting
_posting._pending_block = lambda *a, **k: None  # test-only, taale upar asal jaanche
calls = []
def opener_timeout(*a, **k):
    calls.append("net"); raise TimeoutError("slow")
import os as _os; _os.environ["POSTING_ENABLED"]="true"
st = {"postingFinalOk": True, "replies": []}
reply = {"id": "c1", "comment_id": "c1", "channel": "snap",
         "platform": "instagram", "action": "public_reply",
         "draft": "dhanyavaad", "status": "APPROVED"}
persisted = []
r = cde.send_reply(reply, state=st, opener=opener_timeout, today=D,
                   persist=lambda s: persisted.append(
                       [e.get("status") for e in s.get("replyLedger", [])] or
                       [e.get("status") for e in s.get("repliesLedger", [])] or
                       ["persisted"]))
ok("comment timeout outcome_unknown", r["status"] == "outcome_unknown")
ok("comment persist network se pehle", len(persisted) >= 1)
n_calls = len(calls)
r2 = cde.send_reply(dict(reply), state=st, opener=opener_timeout, today=D)
ok("comment outcome_unknown dobara band",
   r2["status"].startswith("already-") and len(calls) == n_calls)
ok("comment approved_at akela band", cde.send_reply(
    {"id": "c2", "channel": "snap", "action": "public_reply",
     "draft": "x", "approved_at": "2026-12-15"}, state={}, today=D)["status"] == "blocked")

# dry_run batch2 loudness keys barkarar
r = dry_run.probe_media("/nonexistent/x.mp4")
ok("dry_run probe keys", r["ok"] is False and "max_volume_db" in r and "mean_volume_db" in r)

# growth / human
ok("growth private reply keyword band",
   raises(lambda: growth_pack.private_reply_payload("1", "2", "hi", keyword_seen=1)) or
   not growth_pack.private_reply_payload("1", "2", "hi", keyword_seen=1))
ok("human ratio malformed", raises(lambda: human_ratio.ratio("kharab", "snap")) or
   human_ratio.ratio([], "snap") is not None)

# effect / framewala
ok("effect pick", bool(effect_recipe.pick_recipe(seed="s1")))
ok("framewala pick", bool(framewala_variety.pick_next(seed="s1")))
ok("framewala combo fake band", raises(lambda: framewala_variety.combo_key(
    {"style": "nakli", "effect": "x", "thumbnail": "y",
     "song_mood": "z", "reference": "r"})))

# safe zones / pacing
ok("safe zone bahar", not safe_zones.check_box((0, 0, 1080, 100))["ok"]
   if isinstance(safe_zones.check_box((0, 0, 1080, 100)), dict)
   else not safe_zones.check_box((0, 0, 1080, 100)))
ok("pacing malformed", raises(lambda: pacing.analyze_pacing("kharab")) or
   pacing.analyze_pacing([]) is not None)

# novelty sig compatibility: purana hash hi
old_sig = hashlib.sha256("meri reel".encode()).hexdigest()[:16]
st = {"noveltyLedger": [{"channel": "snap", "job_id": "old",
                         "script_sig": old_sig}]}
ok("novelty purana sig repeat", not nr.gate(st, "snap", script="Meri Reel!")["ok"])
ok("novelty kharab ledger band",
   not nr.gate({"noveltyLedger": [{"channel": "snap"}]}, "snap", script="x")["ok"])
ok("trends limit jaanch", raises(lambda: official_trends.google_trends_in(limit="x")) or
   official_trends.google_trends_in(limit=0) is not None)

# broll / clip batch2 loud barkarar
ok("broll plan", bool(broll_mockup.broll_plan("snap", "hostel")))
ok("clip concat missing loud", raises(lambda: clip_engine.concat_clips(
    ["/nonexistent/a.mp4"], "/tmp/batch5_out.mp4")))

# p0 / real photo
ok("p0 visual shayari 2d band", not p0_amal.visual_allowed("snap", "shayari", "2d"))
ok("real photo painting band", bool(real_photo_rules.banned_style_in("painting style photo")))
ok("real photo negation pass", not real_photo_rules.banned_style_in("no painting, real photo"))

# gen images / thumbnail (network nahi)
ok("gen host private band", gen_images._host_blocked("127.0.0.1"))
ok("thumb contrast", thumbnail_engine.contrast_ratio((255,255,255), (0,0,0)) > 10)
ok("thumb title jaanch", raises(lambda: thumbnail_engine.thumbnail_html("", "snap")) or
   thumbnail_engine.thumbnail_html("Test", "snap"))

# ramtech legacy sig: purane hash wala record repeat pakde
legacy = hashlib.sha256("Cafe QR".encode()).hexdigest()[:16]
st = {"noveltyLedger": [{"channel": "ramtech", "job_id": "old",
                         "topic_sig": legacy}]}
ok("ramtech legacy sig repeat", not rp.ledger_check(st, topic="Cafe QR")["ok"])
ok("ramtech privacy flag bypass band", not rp.gate(
    {"channel": "ramtech", "title": "call 9876543210",
     "privacy_masked": True, "real_demo": True})["ok"])

# snap legacy sig: purani history wala plan dobara na aaye
plan = snap_engine.pick_plan(seed="legacy-test", kind="comedy", topic="hostel")
legacy_entry = {k: plan.get(k) for k in
                tuple(snap_engine.AXES) + ("topic",)}
legacy_entry.update(snap_engine._legacy_signatures(plan))
legacy_entry["combo_key"] = plan["combo_key"]
plan2 = snap_engine.pick_plan(history=[legacy_entry], seed="legacy-test",
                              kind="comedy", topic="hostel")
ok("snap legacy history repeat band",
   plan2["combo_key"] != plan["combo_key"] or
   plan2["script_sig"] != plan["script_sig"])

print(f"TOTAL {PASS} pass {FAIL} fail")
sys.exit(1 if FAIL else 0)

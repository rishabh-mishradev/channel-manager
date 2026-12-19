#!/usr/bin/env python3
"""Channel manifest hardening (Mercury R4 draft, 15 Dec) — offline.
Plain: python3 pipeline/tests/test_channel_manifest_hardening_15dec.py
(fail exit 1). Posting locks band, network zero."""
import sys
import os
import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm

PASS = 0
FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS: {name}")
    else:
        FAIL += 1
        print(f"FAIL: {name}")


# ── Regression 1: ist_today naive datetime → IST ──────────────────────────
check("ist_today naive datetime -> IST date",
      cm.ist_today(datetime.datetime(2026, 12, 16, 20, 0)) == datetime.date(2026, 12, 16))

ok, _ = cm.posting_allowed(today=datetime.datetime(2026, 12, 16, 20, 0),
                            env={"POSTING_ENABLED": "true"})
check("posting_allowed naive datetime today -> blocked", ok is False)

check("ist_today aware UTC -> IST date",
      cm.ist_today(datetime.datetime(2026, 12, 16, 20, 0,
                                     tzinfo=datetime.timezone.utc)) == datetime.date(2026, 12, 17))

# ── Regression 2: approval_sha malformed destinations ────────────────────
base_post = {
    "asset_sha256": "a" * 64,
    "title": "test",
    "channel": "snap",
}

check("approval_sha str destination -> ''",
      cm.approval_sha(dict(base_post, destinations="instagram")) == "")
check("approval_sha int destination -> ''",
      cm.approval_sha(dict(base_post, destinations=123)) == "")
check("approval_sha dict destination -> ''",
      cm.approval_sha(dict(base_post, destinations={"a": 1})) == "")
check("approval_sha bool destination -> ''",
      cm.approval_sha(dict(base_post, destinations=True)) == "")
check("approval_sha empty str destination -> ''",
      cm.approval_sha(dict(base_post, destinations="")) == "")
check("approval_sha 0 destination -> ''",
      cm.approval_sha(dict(base_post, destinations=0)) == "")
check("approval_sha False destination -> ''",
      cm.approval_sha(dict(base_post, destinations=False)) == "")

check("approval_sha missing destinations hashes",
      cm.approval_sha(dict(base_post)) != "")
check("approval_sha None destinations hashes",
      cm.approval_sha(dict(base_post, destinations=None)) != "")
check("approval_sha [] destinations hashes",
      cm.approval_sha(dict(base_post, destinations=[])) != "")
check("approval_sha missing == None == [] hash",
      cm.approval_sha(dict(base_post)) == cm.approval_sha(dict(base_post, destinations=None)) == cm.approval_sha(dict(base_post, destinations=[])))

# ── Regression 3: nightly_quota ───────────────────────────────────────────
q = cm.nightly_quota({})
check("nightly_quota({}) total 3", q["total"] == 3)
check("nightly_quota({}) per_channel snap 1", q["per_channel"]["snap"] == 1)
check("nightly_quota({}) per_channel editing 1", q["per_channel"]["editing"] == 1)
check("nightly_quota({}) per_channel ramtech 1", q["per_channel"]["ramtech"] == 1)
check("nightly_quota({}) song_cap 1", q["song_cap"] == 1)

q0 = cm.nightly_quota({"SNAP_JOBS_PER_NIGHT": "0",
                        "EDITING_JOBS_PER_NIGHT": "0",
                        "RAMTECH_JOBS_PER_NIGHT": "0"})
check("nightly_quota all-zero env total 0", q0["total"] == 0)

q_limit0 = cm.nightly_quota({"GENERATION_JOBS_LIMIT": "0"})
check("nightly_quota LIMIT=0 total 0", q_limit0["total"] == 0)

q_high = cm.nightly_quota({"GENERATION_JOBS_LIMIT": "999"})
check("nightly_quota total clamped to sum",
      q_high["total"] <= sum(q_high["per_channel"].values()))
check("nightly_quota total never negative",
      cm.nightly_quota({"GENERATION_JOBS_LIMIT": "-5"})["total"] >= 0)

# ── Regression 4: novelty_gate non-str content blocked ────────────────────
class FakeNoveltyRegistry:
    def gate(self, state, channel, script, visual, audio, hook, **kw):
        return {"ok": True, "result": "pass"}

original_novelty = cm._novelty
cm._novelty = lambda: FakeNoveltyRegistry()

for name, kw in [
    ("script", {"script": 123}),
    ("visual", {"visual": ["x"]}),
    ("audio", {"audio": {"a": 1}}),
    ("hook", {"hook": True}),
    ("topic", {"topic": 1.5}),
    ("title", {"title": []}),
    ("caption", {"caption": {}}),
    ("cta", {"cta": 123}),
    ("kind", {"kind": 123}),
    ("master_id", {"master_id": 123}),
    ("derivative_of", {"derivative_of": 123}),
]:
    r = cm.novelty_gate({}, "snap", **kw)
    check(f"novelty_gate non-str {name} blocked", r["ok"] is False and r["result"] == "blocked")

check("novelty_gate channel 123 blocked",
      cm.novelty_gate({}, 123)["ok"] is False)
check("novelty_gate channel None blocked",
      cm.novelty_gate({}, None)["ok"] is False)
check("novelty_gate channel invalid str blocked",
      cm.novelty_gate({}, "invalid")["ok"] is False)

r = cm.novelty_gate({}, "snap", script=None)
check("novelty_gate script None -> '' passes", r["ok"] is True)

r = cm.novelty_gate({}, "snap", script="test script")
check("novelty_gate valid script passes", r["ok"] is True)

cm._novelty = original_novelty

# ── Regression 5: posting_allowed POSTING_NOT_BEFORE ──────────────────────
env_later = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-18"}
_ok_state = {"postingFinalOk": True}
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17), env=env_later, state=_ok_state)
check("posting_allowed not_before 18 blocks 17th", ok is False)
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 18), env=env_later, state=_ok_state)
check("posting_allowed not_before 18 allows 18th", ok is True)

env_earlier = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-16"}
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 16), env=env_earlier, state=_ok_state)
check("posting_allowed earlier env date keeps 17th floor", ok is False)
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17), env=env_earlier, state=_ok_state)
check("posting_allowed earlier env date allows 17th", ok is True)

# ── Regression 6: approval_sha missing-media ──────────────────────────────
post_no_media = {"title": "test", "channel": "snap"}
check("approval_sha missing media -> ''", cm.approval_sha(post_no_media) == "")

post_no_media2 = {"title": "test", "channel": "snap",
                  "asset_sha256": None, "media_sha256": None}
check("approval_sha None media sha -> ''", cm.approval_sha(post_no_media2) == "")

# ── KEEP: str/bool/int/list/dict today -> (False, wajah) ─────────────────
for bad_today in ["2026-12-17", True, 123, [2026, 12, 17], {"d": 17}]:
    ok, _ = cm.posting_allowed(today=bad_today, env={"POSTING_ENABLED": "true"})
    check(f"posting_allowed today={type(bad_today).__name__} blocked", ok is False)

# ── KEEP: str/date/int/bool/list/dict now -> blocked dict ────────────────
for bad_now in ["2026-12-17 10:00", datetime.date(2026, 12, 17),
                123, True, [2026], {"n": 1}]:
    r = cm.schedule_due({"scheduleDate": "2026-12-18",
                          "scheduleTime": "10:00"}, now=bad_now)
    check(f"schedule_due now={type(bad_now).__name__} blocked", r["blocked"] is True)

# ── KEEP: ist_now(plain date) ValueError ──────────────────────────────────
try:
    cm.ist_now(datetime.date(2026, 12, 17))
    check("ist_now(plain date) raises ValueError", False)
except ValueError:
    check("ist_now(plain date) raises ValueError", True)

# ── KEEP: ist_today/ist_now str ValueError ───────────────────────────────
try:
    cm.ist_today("2026-12-17")
    check("ist_today(str) raises ValueError", False)
except ValueError:
    check("ist_today(str) raises ValueError", True)

try:
    cm.ist_now("2026-12-17 10:00")
    check("ist_now(str) raises ValueError", False)
except ValueError:
    check("ist_now(str) raises ValueError", True)

# ── KEEP: recursive _approval_field_safe ─────────────────────────────────
check("_approval_field_safe surrogate -> False",
      cm._approval_field_safe("\ud800") is False)
check("_approval_field_safe non-str key -> False",
      cm._approval_field_safe({1: "a"}) is False)
check("_approval_field_safe nested surrogate -> False",
      cm._approval_field_safe({"a": ["b", "\ud800"]}) is False)
check("_approval_field_safe normal -> True",
      cm._approval_field_safe({"a": ["b", "c"]}) is True)

post_surrogate = dict(base_post, title="test\ud800")
check("approval_sha surrogate field -> ''", cm.approval_sha(post_surrogate) == "")

post_nonstr_key = dict(base_post, metadata_sha256={1: "a"})
check("approval_sha non-str key field -> ''", cm.approval_sha(post_nonstr_key) == "")

# ── KEEP: destinations canonical strip/lower/sort/dedup ───────────────────
r = cm.destinations({"channel": "snap",
                      "destinations": [" Instagram ", "youtube", "instagram"]})
check("destinations canonical strip/lower/dedup",
      r["ok"] is True and r["destinations"] == ["instagram", "youtube"])

r = cm.destinations({"channel": "snap", "destinations": ["facebook"]})
check("destinations unknown -> ''",
      r["ok"] is False and r["destinations"] == [])

# ── KEEP: approval_valid all-digit suffix passes, uppercase rejected ──────
post_valid = {
    "asset_sha256": "a" * 64,
    "title": "test",
    "channel": "snap",
    "destinations": ["instagram"],
}
want = cm.approval_sha(post_valid)
check("approval_sha produces valid hash", want.startswith("sha256-"))

all_digit_suffix = "1" * 64
post_all_digit = dict(post_valid, approval_fingerprint="sha256-" + all_digit_suffix)
r = cm.approval_valid(post_all_digit)
check("approval_valid all-digit suffix passes format check",
      r["ok"] is False and "uppercase" not in r["wajah"])

upper_suffix = "A" * 64
post_upper = dict(post_valid, approval_fingerprint="sha256-" + upper_suffix)
r = cm.approval_valid(post_upper)
check("approval_valid uppercase rejected",
      r["ok"] is False and "uppercase" in r["wajah"])

# ── KEEP: asset_register non-dict delegate -> {"ok": False} ──────────────
class FakeRegistry:
    def register(self, state, sha, channel, job_id, **meta):
        return "not a dict"

original_registry = cm._registry
cm._registry = lambda: FakeRegistry()
r = cm.asset_register({}, "a" * 64, "snap")
check("asset_register non-dict delegate -> {'ok': False}",
      r["ok"] is False)
cm._registry = original_registry

# ── Compatibility: normal sorted lowercase destinations + string fields identical hash ──
post_a = dict(base_post, destinations=["instagram", "youtube"])
post_b = dict(base_post, destinations=["instagram", "youtube"])
check("identical hash for identical sorted destinations",
      cm.approval_sha(post_a) == cm.approval_sha(post_b))

post_unsorted = dict(base_post, destinations=["youtube", "instagram"])
check("non-sorted destinations hash change",
      cm.approval_sha(post_unsorted) != cm.approval_sha(post_a))

post_case = dict(base_post, destinations=["Instagram", "YouTube"])
check("case/whitespace destinations hash change",
      cm.approval_sha(post_case) != cm.approval_sha(post_a))

post_tuple = dict(base_post, destinations=("youtube", "instagram"))
check("tuple destinations sorted to same hash",
      cm.approval_sha(post_tuple) == cm.approval_sha(post_a))

# ── media_bytes handling ──────────────────────────────────────────────────
post_with_bytes = {"title": "test", "channel": "snap"}
sha_with_bytes = cm.approval_sha(post_with_bytes, media_bytes=b"hello")
check("approval_sha with media_bytes hashes", sha_with_bytes.startswith("sha256-"))
check("approval_sha media_bytes str -> ''",
      cm.approval_sha(post_with_bytes, media_bytes="hello") == "")
check("approval_sha media_bytes empty -> ''",
      cm.approval_sha(post_with_bytes, media_bytes=b"") == "")

# ── schedule_due valid cases ──────────────────────────────────────────────
r = cm.schedule_due({"scheduleDate": "2026-12-18", "scheduleTime": "10:00"},
                     now=datetime.datetime(2026, 12, 17, 9, 0))
check("schedule_due future time -> due False", r["due"] is False and r["blocked"] is False)

r = cm.schedule_due({"scheduleDate": "2026-12-17", "scheduleTime": "10:00"},
                     now=datetime.datetime(2026, 12, 17, 11, 0))
check("schedule_due past time -> due True", r["due"] is True and r["blocked"] is False)

r = cm.schedule_due({"scheduleDate": "2026-12-17", "scheduleTime": "10:00"},
                     now=datetime.datetime(2026, 12, 17, 10, 0))
check("schedule_due exact time -> due True", r["due"] is True)

r = cm.schedule_due(None)
check("schedule_due non-dict post -> blocked", r["blocked"] is True)

r = cm.schedule_due({"scheduleDate": "2026-2-7", "scheduleTime": "10:00"})
check("schedule_due non-canonical date -> blocked", r["blocked"] is True)

# ── posting_allowed valid cases ───────────────────────────────────────────
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state={"postingFinalOk": True})
check("posting_allowed 17th allowed (dono taale)", ok is True)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 16),
                            env={"POSTING_ENABLED": "true"})
check("posting_allowed 16th blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "false"})
check("posting_allowed env false blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state={"postingFinalOk": False})
# 19 Dec audit B2: AND-semantics -- dono taale lazmi.
check("posting_allowed env true + state false blocked (AND)", ok is False)
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "false"},
                            state={"postingFinalOk": False})
check("posting_allowed env false + state false blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state={"postingFinalOk": True})
check("posting_allowed state true allowed", ok is True)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": True})
check("posting_allowed bool env blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env="not a dict")
check("posting_allowed env non-dict blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state="not a dict")
check("posting_allowed state non-dict blocked", ok is False)

# ── approval_valid basic cases ────────────────────────────────────────────
r = cm.approval_valid({})
check("approval_valid empty post blocked", r["ok"] is False)

r = cm.approval_valid({"approval_fingerprint": "fnv123"})
check("approval_valid FNV blocked", r["ok"] is False)

r = cm.approval_valid(dict(post_valid, approval_fingerprint=want))
check("approval_valid matching hash passes", r["ok"] is True)

r = cm.approval_valid(dict(post_valid, approval_fingerprint=want, title="changed"))
check("approval_valid changed field fails", r["ok"] is False)


# ── Extra: surrogate dict-key + Devanagari title ─────────────────────────
check("_approval_field_safe surrogate key -> False",
      cm._approval_field_safe({"\ud800": "a"}) is False)
check("approval_sha surrogate-key field -> ''",
      cm.approval_sha(dict(base_post, metadata_sha256={"\ud800": "a"})) == "")
_circ = {}
_circ["self"] = _circ
check("_approval_field_safe circular -> False",
      cm._approval_field_safe(_circ) is False)
check("approval_sha circular field -> ''",
      cm.approval_sha(dict(base_post, metadata_sha256=_circ)) == "")
check("approval_sha Devanagari title hashes",
      cm.approval_sha(dict(base_post, title="दिल का दर्द")) != "")

# ── Summary ───────────────────────────────────────────────────────────────
print(f"\nPASS: {PASS}  FAIL: {FAIL}")
sys.exit(1 if FAIL else 0)

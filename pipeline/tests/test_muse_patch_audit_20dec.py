"""Muse patch audit fixes (20 Dec): retry really runs, fresh content,
clean scripts, Devanagari fallback, song requeue/carry-forward."""
import os
import sys
import tempfile
import datetime as _dt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import reel_factory as rf
import supabase_sync as ss
import song_factory as sf
import nightly_run as nr
import dynamic_prompt_engine as _dpe


def _state(job_id="test-reel-20261220", channel="snap"):
    _ist = _dt.timezone(_dt.timedelta(hours=5, minutes=30))
    _now = _dt.datetime.now(_ist)
    _iso = _now.isocalendar()
    item = {
        "id": job_id, "channel": channel, "platform": "youtube",
        "destinations": ["youtube", "instagram"],
        "title": "Test reel — asal MP4 saboot",
        "topic": "purana topic", "script": "", "seed_placeholder": True,
        "source": "workflow_dispatch test", "rights": "yellow",
        "status": "queued", "generation_status": "queued",
        "generation_kind": "reel", "reel_kind": "shayari",
        "requested_at": _now.date().isoformat(),
        "week_key": f"{_iso[0]}-W{_iso[1]:02d}",
    }
    post = dict(item)
    post["post_id"] = job_id
    return {"posts": [post], "generation_jobs": [dict(item)],
            "mediaFingerprints": []}


# 1. clean script + Devanagari fallback
junk = """Yle lo 30-second ki Hinglish reel script:
Reel Length:** 30 seconds
Topic:** exam
Mood:** funny
[0:00 - 0:05] HOOK
[0:05 - 0:15] Exam kal hai aur syllabus aaj khula hai
[0:15 - 0:25] Notes dost ke paas hain, neend meri gayab hai
[0:25 - 0:30] Result jo bhi ho, bakchodi pakki hai
"""
_orig_gen = _dpe.generate
try:
    _dpe.generate = lambda *a, **k: {"script": junk, "source": "test"}
    lines, src = rf.script_lines(
        {"id": "x", "channel": "snap", "kind": "bakchodi",
         "topic": "exam"}, history=[])
    assert len(lines) >= 3, lines
    assert all("Topic" not in x and "Reel Length" not in x for x in lines)
    assert all(x.strip().upper() not in ("HOOK", "BODY") for x in lines)
finally:
    _dpe.generate = _orig_gen

# Roman shayari LLM rejected. 24 Dec B29 sakhti: pool fallback
# chup-chaap nahi chalega (wahi purani shayari nayi bankar jaati
# thi) — saaf blocked wajah ke saath RuntimeError, wajah job par
# bhi likhi. Purana test Devanagari pool fallback maangta tha.
_orig_gen = _dpe.generate
try:
    _dpe.generate = lambda *a, **k: {
        "script": "mohabbat ki raat hai\n dil ki baat hai\n khamoshi hai\n",
        "source": "test"}
    _job = {"id": "s1", "channel": "snap", "kind": "shayari",
            "topic": "mohabbat"}
    try:
        rf.script_lines(_job, history=[])
        raise AssertionError("Roman shayari blocked honi chahiye thi")
    except RuntimeError as _e:
        assert "Roman shayari" in str(_e), _e
    assert "roman-shayari" in str(
        _job.get("script_fallback_reason") or ""), _job
finally:
    _dpe.generate = _orig_gen


# 2. fresh regen changes topic/script/seeds and clears old lines
it = dict(_state()["generation_jobs"][0])
it["lines"] = ["purani line 1", "purani line 2", "purani line 3"]
it["script"] = "purani script"
assert gj._fresh_regen_item(it, "snap", "reel", 1, {}) is True
assert it["retry_count"] == 1 and it["novelty_variation"] == 1
assert it["topic"] != "purana topic", it["topic"]
assert not it.get("lines") and not it.get("script")
assert it["_force_regen_photo"] is True and it.get("bgm_nonce")


# 3. media novelty block: runner called again with fresh content, then pass
calls = []
_orig_run_job = gj.run_job
_orig_gate = gj._media_audio_novelty_gate
import novelty_integration as ni
_orig_rb = ni.reserve_before_generation
_orig_rel = ni.release_on_failure
_orig_commit = ni.commit_after_generation
import asset_registry as ar
_orig_ar_reg = ar.register
_orig_ar_sha = ar.sha_of_file


def _fake_run(run_item, job_dir, env=None, runners=None, uploader=None):
    calls.append(dict(run_item))
    return {"generation_status": "done", "kind": "reel",
            "channel": run_item.get("channel"),
            "media_url": "https://x.example/v.mp4",
            "package_ready": True, "remote_verified": True,
            "approval_pending": True, "preview_only": False,
            "file": "", "artifact": "v.mp4"}


_gate_calls = {"n": 0}


def _fake_gate(state, result, ch, cid, kind, env=None):
    _gate_calls["n"] += 1
    if _gate_calls["n"] == 1:
        return {"ok": False, "status": "blocked",
                "wajah": "component bgm: duplicate audio sim=0.97"}
    return {"ok": True, "status": "ok"}


try:
    gj.run_job = _fake_run
    gj._media_audio_novelty_gate = _fake_gate
    ni.reserve_before_generation = lambda *a, **k: {
        "ok": True, "reservation_id": "res1"}
    ni.release_on_failure = lambda *a, **k: {"ok": True}
    ni.commit_after_generation = lambda *a, **k: {"ok": True}
    ar.register = lambda *a, **k: {"ok": True, "entry": {}}
    ar.sha_of_file = lambda p: "a" * 64
    st = _state()
    with tempfile.TemporaryDirectory() as td:
        rows = gj.run_queued_jobs(st, td, env={}, uploader=None, limit=5)
    assert len(calls) == 2, calls
    assert calls[0]["topic"] != calls[1]["topic"], calls
    assert calls[1].get("retry_count") == 1
    assert calls[1].get("novelty_variation") == 1
    assert calls[1].get("bgm_nonce")
    assert rows and rows[0]["generation_status"] == "done", rows
finally:
    gj.run_job = _orig_run_job
    gj._media_audio_novelty_gate = _orig_gate
    ni.reserve_before_generation = _orig_rb
    ni.release_on_failure = _orig_rel
    ni.commit_after_generation = _orig_commit
    ar.register = _orig_ar_reg
    ar.sha_of_file = _orig_ar_sha


# 4. always failing media gate is bounded (3 runs) and final is blocked
calls2 = []
try:
    gj.run_job = lambda ri, jd, env=None, runners=None, uploader=None: (
        calls2.append(dict(ri)) or _fake_run(ri, jd))
    gj._media_audio_novelty_gate = lambda *a, **k: {
        "ok": False, "status": "blocked", "wajah": "video repeat"}
    ni.reserve_before_generation = lambda *a, **k: {
        "ok": True, "reservation_id": "res1"}
    ni.release_on_failure = lambda *a, **k: {"ok": True}
    ni.commit_after_generation = lambda *a, **k: {"ok": True}
    ar.register = lambda *a, **k: {"ok": True, "entry": {}}
    ar.sha_of_file = lambda p: "a" * 64
    st = _state()
    with tempfile.TemporaryDirectory() as td:
        rows = gj.run_queued_jobs(st, td, env={}, uploader=None, limit=5)
    assert len(calls2) == 3, len(calls2)
    assert rows and rows[0]["generation_status"] == "queued", rows
    assert "fresh content" in str(rows[0].get("error") or ""), rows
finally:
    gj.run_job = _orig_run_job
    gj._media_audio_novelty_gate = _orig_gate
    ni.reserve_before_generation = _orig_rb
    ni.release_on_failure = _orig_rel
    ni.commit_after_generation = _orig_commit
    ar.register = _orig_ar_reg
    ar.sha_of_file = _orig_ar_sha


# 5. done weekly song without approval-ready requeues; ready song carries
rec = sf.canonical_lyrics_record(
    ["abhi shok ke liye likhta hu", "kabhi jarurat ban jayegi"], "T")
song_id = sf.weekly_song_id()
st = {"posts": [{"id": song_id, "channel": "snap",
                 "generation_status": "done", "status": "done",
                 "lyrics_id": rec["display_lyrics_sha256"],
                 "media_url": "https://x/s.mp4",
                 "generation_kind": "song_reel"}],
      "generation_jobs": [{"id": song_id, "channel": "snap",
                           "generation_status": "done", "status": "done",
                           "lyrics_id": rec["display_lyrics_sha256"],
                           "media_url": "https://x/s.mp4",
                           "generation_kind": "song_reel"}]}
res = sf.ensure_weekly_song_job(st, rec)
assert res.get("seeded") is True, res
assert st["posts"][0]["generation_status"] == "queued"
assert st["generation_jobs"][0]["generation_status"] == "queued"

ready = {"posts": [{"id": song_id, "channel": "snap",
                    "generation_status": "done", "status": "done",
                    "lyrics_id": rec["display_lyrics_sha256"],
                    "generation_kind": "song_reel",
                    "package_ready": True, "remote_verified": True,
                    "approval_pending": True,
                    "media_url": "https://x/s.mp4"}],
         "generation_jobs": []}
rows = nr._carry_forward_ready_song([], ready)
assert len(rows) == 1 and rows[0]["kind"] == "song"
assert rows[0]["approval_pending"] is True

# owner-fixed script weekly source par bhi nahi mitega (Mercury jaanch)
import generation_jobs as _gj
_it = {"id": "own1", "channel": "snap", "source": "weekly",
       "script": "meri asal shayari", "topic": "intezaar"}
assert _gj._fresh_regen_item(_it, "snap", "reel", 1, {}) is True
assert _it["script"] == "meri asal shayari", _it
# title suffix slice crash nahi
_ri = _gj._prepare_run_item(
    {"id": "t1", "channel": "snap", "title": "Hook | SnapBakchod"},
    {}, "reel", "t1", [], {})
print("SAB PASS OWNER")

print("SAB PASS")

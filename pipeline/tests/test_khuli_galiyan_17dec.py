# -*- coding: utf-8 -*-
"""17 Dec khuli galiyan: pronunciation raasta, kaggle wall-clock/
timeout-resume, blocked-apply saaf, signed renewal stale nahi,
WAITING auto-resume, seed caption/destination."""
import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_factory as sf, approval_core as ac, channel_manifest as cm
import supabase_sync as ss, weekly_queue as wq, kaggle_api as ka

def test_pronunciation_raasta():
    # C1: dil ab map mein hai; anjaan shabd zqxwv review raasta parkhta hai
    r = sf.canonical_lyrics_record(["dil ka zqxwv chhupa hai"], "T")
    assert r["status"] == "needs-pronunciation-review"
    assert r["unknown_words"] and r["pronunciation_suggestions"]["zqxwv"]
    approved = {w: sf.roman_suggestion(w) for w in r["unknown_words"]}
    r2 = sf.canonical_lyrics_record(["dil ka zqxwv chhupa hai"], "T",
                                    approved_word_map=approved)
    assert r2["status"] == "approved-lyrics"
    assert "दिल" in r2["lines"][0]["singing_text"]
    try:
        sf.canonical_lyrics_record(["dil"], "T",
                                   approved_word_map={"dil": "dil"})
        raise AssertionError("nakli approval chal gaya")
    except ValueError:
        pass

def test_signed_renewal_stale_nahi():
    base = {"title": "t", "destinations": ["youtube"],
            "media_sha256": "a" * 64,
            "media_url": "https://x/storage/v1/object/sign/b/a.mp4?token=AAA"}
    renewed = dict(base, media_url=base["media_url"].replace("AAA", "BBB"))
    assert ac.approval_fingerprint(base) == ac.approval_fingerprint(renewed)
    assert cm.approval_sha(base) == cm.approval_sha(renewed)
    other = dict(base, media_url=base["media_url"].replace("a.mp4", "b.mp4"))
    assert ac.approval_fingerprint(base) != ac.approval_fingerprint(other)

def test_blocked_apply_saaf():
    st = {"posts": [{"id": "p1", "status": "READY",
                     "media_url": "https://x/a.mp4", "video_url": "https://x/a.mp4",
                     "generation_status": "done", "package_ready": True,
                     "remote_verified": True,
                     "approval_pending": {"status": "pending"}}],
          "generation_jobs": []}
    ss.apply_job_result(st, "p1", {"generation_status": "blocked",
                                   "generation_error": "fail",
                                   "media_url": ""})
    p = st["posts"][0]
    assert p["status"] == "MAKING" and p["media_url"] == ""
    assert p["video_url"] == "" and p["package_ready"] is False
    assert p["remote_verified"] is False and "approval_pending" not in p

def test_waiting_auto_resume():
    now = datetime.datetime(2026, 12, 17, tzinfo=datetime.timezone.utc)
    st = {"generation_jobs": [
        {"id": "j1", "generation_status": "WAITING_FOR_FREE_GPU",
         "generation_kind": "song_reel",
         "waiting_since": "2026-12-16T00:00:00+00:00"},
        {"id": "j2", "generation_status": "WAITING_FOR_LYRICS",
         "waiting_since": "2026-12-16T00:00:00+00:00"},
        {"id": "j3", "generation_status": "WAITING_FOR_FREE_QUOTA",
         "generation_kind": "reel",
         "waiting_since": "2026-12-17T00:00:00+00:00"}],
        "posts": []}
    out = ss.auto_resume_waiting(
        st, env={"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k" * 10}, now=now)
    assert out["resumed"] == ["j1"], out
    assert st["generation_jobs"][0]["generation_status"] == "queued"
    assert st["generation_jobs"][1]["generation_status"] == "WAITING_FOR_LYRICS"

def test_seed_caption_destination():
    for ch, kind in (("snap", "shayari"), ("editing", "reels"),
                     ("ramtech", "reels")):
        j = wq._generate_job(ch, kind, "2026-W51", "2026-12-17", 0)
        assert j["caption"] and j["destinations"] == ["youtube", "instagram"]
        assert j["platform"] == "youtube"
    assert "concept demo" in wq._generate_job(
        "ramtech", "reels", "2026-W51", "2026-12-17", 0)["caption"]

def test_kaggle_wallclock_budget():
    # Status call samay khaye toh bhi budget wall-clock se katega:
    # sleep bilkul na ho, phir bhi waited aage badhega (monotonic).
    src = open(os.path.join(os.path.dirname(__file__), "..",
                            "kaggle_api.py"), encoding="utf-8").read()
    assert src.count("time.monotonic() - _t0") >= 2
    assert "running_timeout" in src

if __name__ == "__main__":
    for _n, _f in sorted(list(globals().items())):
        if _n.startswith("test_"):
            _f(); print("PASS", _n)


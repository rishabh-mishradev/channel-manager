import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
def read(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()
def boom(*a, **k): raise AssertionError("network call hua!")

def test_direct_entry_taale_band():
    # 15 Dec faisla: FrameWala/RamTech PENDING quota block hata —
    # explicit destination par dono platform allowed hain. Par posting
    # taale waisi hi sakht: final OK bina, aur 17 Dec 2026 se pehle,
    # direct entry (yt/ig/resumable/reply) dry-run hi rahegi,
    # network bilkul nahi (boom opener).
    import posting, comment_dm_engine as cde, channel_manifest as cm
    for ch in ("editing", "ramtech"):
        assert cm.destinations({"channel": ch,
                                "destinations": ["youtube"]})["ok"]
        assert cm.destinations({"channel": ch,
                                "destinations": ["instagram"]})["ok"]
        # 'both' maan kar phir bhi nahi — explicit list lazmi
        assert not cm.destinations({"channel": ch,
                                    "platform": "both"})["ok"]
    purana = os.environ.get("POSTING_ENABLED")
    try:
        for enabled, d in (("false", datetime.date(2026, 12, 17)),
                           ("true", datetime.date(2026, 12, 16))):
            os.environ["POSTING_ENABLED"] = enabled
            for ch in ("editing", "ramtech"):
                r = posting.yt_upload(ch, "t", "d", [], opener=boom, today=d)
                assert r["dry_run"] is True, r
                r = posting.ig_post_reel(ch, "https://x/v.mp4", "c",
                                         opener=boom, today=d)
                assert r["dry_run"] is True, r
                r = posting.ig_post_reel_resumable(ch, "/nope.mp4", "c",
                                                   opener=boom, today=d)
                assert r["dry_run"] is True, r
                r = cde.send_reply({"channel": ch, "platform": "instagram",
                                    "status": "APPROVED", "draft": "hi",
                                    "comment_id": "1",
                                    "action": "public_reply"},
                                   state={}, opener=boom, today=d)
                assert r["status"] == "dry-run" and r["dry_run"] is True, r
    finally:
        if purana is None:
            os.environ.pop("POSTING_ENABLED", None)
        else:
            os.environ["POSTING_ENABLED"] = purana

def test_novelty_fallback_band():
    import novelty_registry as nr, supabase_sync, generation_jobs as gj
    st = {}
    assert not nr.record(st, "snap", script="a")["ok"]  # ledger missing
    assert "noveltyLedger" not in st
    st2 = {"posts": [], "generation_jobs": []}
    supabase_sync.normalize_generation_jobs(st2)
    assert "noveltyLedger" not in st2
    # channel khaali job snap nahi banega — blocked
    state = {"noveltyLedger": [], "posts": [], "generation_jobs": [
        {"id": "j1", "generation_status": "queued", "kind": "reel",
         "script": "x", "title": "t"}]}
    out = gj.run_queued_jobs(state, "/tmp/cm-test-out", env={})
    assert out and out[0]["generation_status"] == "blocked", out
    assert "snap fallback" in out[0]["error"], out

def test_waiting_auto_requeue_band_quota_map():
    import supabase_sync
    state = {"noveltyLedger": [], "posts": [
        {"id": "p1", "channel": "snap",
         "generation_status": "WAITING_FOR_FREE_QUOTA"}],
        "generation_jobs": [
        {"id": "j1", "channel": "snap",
         "generation_status": "WAITING_FOR_FREE_GPU"}]}
    assert supabase_sync.find_queued_jobs(state) == []
    assert state["generation_jobs"][0]["generation_status"] == "WAITING_FOR_FREE_GPU"
    assert state["posts"][0]["generation_status"] == "WAITING_FOR_FREE_QUOTA"
    s = read("pipeline/generation_jobs.py")
    # Kaggle remains primary; the authenticated HF backup cannot run when
    # Kaggle is still active, and no direct HF route bypass was introduced.
    song = s.split("def _run_song(", 1)[1].split("\ndef _run_image(", 1)[0]
    assert 'requested_route = str(env.get("ACE_ROUTE") or "kaggle")' in song
    assert 'if requested_route == "auto":' in song
    assert 'requested_route = "kaggle"' in song
    assert 'requested_route in ("official", "fallback")' in song
    assert '"hf_official": False' in song
    assert '"hf_fallback_spaces": False' in song
    assert 'ACE_SUBMITTERS["fallback"]' in song
    assert "fallback_allowed" in song
    assert "kaggle_still_running" in song
    assert 'if quota_wait or (status == "waiting" and not credential_fault)' in song
    assert '"WAITING_FOR_FREE_GPU"' in song
    assert 'HF ZeroGPU route disabled' in song

def test_ci_totals():
    y = read(".github/workflows/tests.yml")
    assert "PIPELINE TOTALS" in y and "JS TOTALS" in y
    assert "GITHUB_STEP_SUMMARY" in y and "if: always()" in y

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)

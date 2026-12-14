import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
def read(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()
def boom(*a, **k): raise AssertionError("network call hua!")

def test_pending_direct_entry_block():
    os.environ["POSTING_ENABLED"] = "true"
    import posting, comment_dm_engine as cde
    d = datetime.date(2026, 12, 17)
    for ch in ("editing", "ramtech"):
        r = posting.yt_upload(ch, "t", "d", [], opener=boom, today=d)
        assert r["status"] == "blocked" and "PENDING" in r["error"], r
        r = posting.ig_post_reel(ch, "https://x/v.mp4", "c", opener=boom, today=d)
        assert r["status"] == "blocked", r
        r = posting.ig_post_reel_resumable(ch, "/nope.mp4", "c", opener=boom, today=d)
        assert r["status"] == "blocked", r
        r = cde.send_reply({"channel": ch, "platform": "instagram",
                            "status": "APPROVED", "draft": "hi",
                            "comment_id": "1"}, state={}, opener=boom, today=d)
        assert r["status"] == "blocked", r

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
    assert 'quota_hit = True' in s
    assert '"WAITING_FOR_FREE_QUOTA" if quota_hit' in s

def test_ci_totals():
    y = read(".github/workflows/tests.yml")
    assert "PIPELINE TOTALS" in y and "JS TOTALS" in y
    assert "GITHUB_STEP_SUMMARY" in y and "if: always()" in y

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)

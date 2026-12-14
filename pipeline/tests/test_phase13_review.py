"""Phase1.3: CI numpy+Hindi, snap 8, pending unconditional,
novelty shared, asset_registry.py, quota lifecycle."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import asset_registry as reg
import channel_manifest as cm
import p0_amal
import snap_engine
import supabase_sync

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

def test_ci_numpy_hindi_font():
    y = open(os.path.join(ROOT, ".github/workflows/tests.yml"), encoding="utf-8").read()
    assert "numpy" in y and "fonts-noto-core" in y

def test_snap_weekly_8():
    assert snap_engine.WEEKLY_REELS == 8
    assert snap_engine.WEEKLY_LONG == 1
    assert snap_engine.weekly_capacity()["reels_per_week"] == 8
    assert cm.weekly_counts() == {"short_masters": 20, "long_song": 1}

def test_pending_unconditional():
    for ch in ("editing", "ramtech"):
        for post in ({"channel": ch, "destinations": ["youtube"]},
                     {"channel": ch, "platform": "youtube"},
                     {"channel": ch, "platform": "both"},
                     {"channel": ch}):
            r = cm.destinations(post)
            assert not r["ok"] and \
                r["status"] == "PENDING_OWNER_DECISION", post
    assert not cm.destinations({"channel": "snap",
                            "platform": "both"})["ok"]

def test_novelty_shared_registry():
    st = {"noveltyLedger": []}
    assert p0_amal.novelty_record(st, "snap", script="a",
                                  hook="h")["ok"]
    # wahi ledger dono raaston par: manifest gate bhi repeat pakde
    assert not cm.novelty_gate(st, "snap", script="a")["ok"]
    assert not p0_amal.novelty_check(st, "snap", hook="h")["ok"]
    assert cm.novelty_gate(st, "ramtech", script="a")["ok"]
    # blocked record ledger mein nahi ghusega
    n = len(st["noveltyLedger"])
    assert not p0_amal.novelty_record(st, "snap", script="a")["ok"]
    assert len(st["noveltyLedger"]) == n

def test_asset_registry_module():
    st = {"assetRegistry": []}
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"asal-file"); path = f.name
    sha = reg.sha_of_file(path)
    assert sha == reg.sha_of_bytes(b"asal-file")
    assert reg.sha_of_file(path + ".nahi") == ""  # URL fallback nahi
    r = reg.register(st, sha, "snap", "job1", content_type="reel")
    assert r["ok"] and r["entry"]["metadata_sha"].startswith("sha256-")
    assert reg.register(st, sha, "snap", "job1")["ok"]
    assert len(st["assetRegistry"]) == 1  # append-only, dobara nahi
    assert not reg.register(st, sha, "ramtech", "job2")["ok"]
    row = reg.db_row(r["entry"])
    assert row["sha256"] == sha and row["channel"] == "snap"
    assert cm.asset_sha(b"asal-file") == sha  # manifest delegate

def test_quota_lifecycle():
    import generation_jobs as gj
    assert gj._quota_error("HTTP 402 Payment Required")
    assert supabase_sync.lifecycle_of("WAITING_FOR_FREE_GPU") == \
        "WAITING_FOR_FREE_GPU"
    st = {"posts": [], "generation_jobs": [
        {"id": "j1", "channel": "snap", "generation_kind": "song",
         "generation_status": "WAITING_FOR_FREE_GPU"}]}
    assert supabase_sync.find_queued_jobs(st) == []  # auto-requeue band
    st["generation_jobs"][0]["generation_status"] = "queued"  # explicit resume
    jobs = supabase_sync.find_queued_jobs(st)
    assert [j["item"]["id"] for j in jobs] == ["j1"]
    src = open(os.path.join(ROOT, "pipeline/generation_jobs.py"), encoding="utf-8").read()
    assert 'WAITING_FOR_FREE_GPU' in src and "_nov_cand" in src
    app = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
    assert "WaitingFreeGPU" in app and "WaitingFreeQuota" in app

if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
    print("phase13 sab pass")

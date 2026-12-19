import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm

def test_posting_override_band():
    d = datetime.date
    # env tareekh peeche karke taala nahi khulega
    env = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-01-01"}
    assert not cm.posting_allowed(d(2026,12,16), env)[0]
    assert cm.posting_allowed(d(2026,12,17), env, state={'postingFinalOk': True})[0]
    # env aage badha sakta hai
    env2 = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2027-01-01"}
    assert not cm.posting_allowed(d(2026,12,20), env2)[0]
    # galat tareekh = band
    assert not cm.posting_allowed(d(2027,1,5),
        {"POSTING_ENABLED":"true","POSTING_NOT_BEFORE":"junk"})[0]

def test_manifest_counts_ek_sach():
    assert cm.weekly_counts() == cm.MANIFEST["weekly"] == \
        {"short_masters": 18, "long_song": 1}
    q = cm.nightly_quota({})
    assert q["per_channel"] == {"snap":1,"editing":1,"ramtech":1}
    assert q["total"] == 3
    import snap_engine
    assert snap_engine.WEEKLY_REELS == 7 and snap_engine.WEEKLY_LONG == 1
    assert snap_engine.nightly_limits({})["total"] == 3
    yml = open(os.path.join(os.path.dirname(__file__),"..","..",
        ".github","workflows","nightly.yml")).read()
    # Copilot 18 Dec: dispatch/Saturday 4 slot, baaki din 3
    assert "GENERATION_PROOF_BUNDLE" in yml
    assert "export GENERATION_JOBS_LIMIT=4" in yml
    assert "export GENERATION_JOBS_LIMIT=3" in yml

def test_novelty_fail_closed():
    st = {}
    r = cm.novelty_gate(st, "snap")  # khaali = blocked, pass nahi
    assert not r["ok"] and r["status"] == "blocked"
    assert not cm.novelty_gate(st, "galat", script="x")["ok"]
    src = open(os.path.join(os.path.dirname(__file__),"..",
        "generation_jobs.py")).read()
    # batch-8: reserve result par strict fail-closed jaanch
    assert '_nov_res.get("ok") is True' in src

def test_asset_registry_sha_cross_channel():
    st = {}
    sha = cm.asset_sha(b"video-bytes")
    assert sha.startswith("sha256-") and len(sha) == 71
    assert cm.asset_register(st, sha, "snap", "job1")["ok"]
    assert cm.asset_register(st, sha, "snap", "job1")["ok"]  # wahi job ok
    r = cm.asset_register(st, sha, "ramtech", "job2")  # dusra channel band
    assert not r["ok"] and "exact asset repeat" in r["wajah"]
    assert cm.asset_register(st, cm.asset_sha(b"alag"), "ramtech", "job2")["ok"]

def test_quota_states_schema_milan():
    assert "WAITING_FOR_FREE_QUOTA" in cm.JOB_STATES
    assert "WAITING_FOR_FREE_GPU" in cm.JOB_STATES
    assert cm.quota_route("song", {"kaggle":False,"hf_zerogpu":False})["status"] \
        == "WAITING_FOR_FREE_GPU"
    stale_hf = cm.quota_route("song", {"kaggle":False,"hf_zerogpu":True})
    assert stale_hf["route"] is None and stale_hf["status"] == "WAITING_FOR_FREE_GPU"
    assert cm.quota_route("image", {"cloudflare_flux":False})["status"] \
        == "WAITING_FOR_FREE_QUOTA"
    schema = open(os.path.join(os.path.dirname(__file__),"..","..","schema.sql"), encoding="utf-8").read()
    assert schema.count("WAITING_FOR_FREE_QUOTA") >= 2
    assert schema.count("WAITING_FOR_FREE_GPU") >= 2

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)

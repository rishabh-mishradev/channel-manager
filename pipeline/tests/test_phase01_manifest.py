import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm

def test_manifest_one_source():
    m = cm.load_manifest()
    assert set(m["channels"]) == {"snap", "editing", "ramtech"}
    assert m["weekly"] == {"short_masters": 18, "long_song": 1}
    assert cm.nightly_quota({})["total"] == 3

def test_posting_rule_16_tak_band_baad_final_ok():
    d = datetime.date
    # final OK nahi = kabhi nahi
    assert not cm.posting_allowed(d(2026,12,20), {})[0]
    # final OK ho tab bhi 16 tak band, 16 ko bhi band
    env = {"POSTING_ENABLED": "true"}
    assert not cm.posting_allowed(d(2026,12,16), env)[0]
    assert cm.posting_allowed(d(2026,12,17), env, state={'postingFinalOk': True})[0]

def test_sha_approval_badlav_bekar():
    p = {"title": "t", "caption": "c", "channel": "snap",
         "platform": "instagram", "media_url": "https://x/v.mp4"}
    p["approval_fingerprint"] = cm.approval_sha(p, b"video-bytes")
    assert cm.approval_valid(p, b"video-bytes")["ok"]
    assert not cm.approval_valid(p, b"badla-bytes")["ok"]
    p2 = dict(p, caption="badla")
    assert not cm.approval_valid(p2, b"video-bytes")["ok"]

def test_novelty_gate_last60():
    st = {"noveltyLedger": []}  # ledger maujood, khaali = jaanch chalegi
    assert cm.novelty_gate(st, "snap", script="naya")["ok"]
    cm.novelty_record(st, "snap", job_id="1", script="naya")
    assert not cm.novelty_gate(st, "snap", script="naya")["ok"]
    assert cm.novelty_gate(st, "ramtech", script="naya")["ok"]  # channel alag
    assert not cm.novelty_gate(st, "snap")["ok"]  # khaali = blocked

def test_quota_router_wait_no_paid():
    assert cm.quota_route("song", {"kaggle": True})["route"] == "kaggle"
    # HF ZeroGPU is exhausted/disabled now; even a stale "available"
    # flag must not route a song there until the manifest is re-enabled.
    hf_stale = cm.quota_route(
        "song", {"kaggle": False, "hf_zerogpu": True})
    assert hf_stale["route"] is None
    assert hf_stale["status"] == "WAITING_FOR_FREE_GPU"
    assert cm.quota_route("song", {"kaggle": False})["route"] is None  # unknown = wait
    r = cm.quota_route("song", {"kaggle": False, "hf_zerogpu": False})
    assert r["status"] == "WAITING_FOR_FREE_GPU" and r["route"] is None

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)

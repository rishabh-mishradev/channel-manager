import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from song_permanent import deterministic_vocal_proof, vocal_report_accepted
from approval_purge import plan_purge

SHA = "a" * 64
GOOD = {"status": "DETERMINISTIC_FALLBACK",
        "route": "deterministic-shayari-song",
        "audio_sha256": SHA,
        "lyric_match": {"score": 1.0, "missing_lines": [],
                        "extra_gate_pass": True}}

def test_good_proof():
    assert deterministic_vocal_proof(GOOD) is True
    assert vocal_report_accepted(GOOD) is True
    assert vocal_report_accepted({"status": "VOCAL_OK"}) is True

def test_half_proof_rejected():
    for bad in [dict(GOOD, route="x"), dict(GOOD, audio_sha256="zz"),
                dict(GOOD, lyric_match={"score": 0.9, "missing_lines": [], "extra_gate_pass": True}),
                dict(GOOD, lyric_match={"score": 1.0, "missing_lines": ["l"], "extra_gate_pass": True}),
                {"status": "WAITING_FOR_VOCAL_REVIEW"}, None, {}]:
        assert deterministic_vocal_proof(bad) is False
        assert vocal_report_accepted(bad) is False

def test_purge_include_ready():
    item = {"id": "x1", "status": "READY", "package_ready": True,
            "remote_verified": True, "approval_pending": True,
            "media_url": "https://h/storage/v1/object/sign/media-temp/generation/x1.mp4",
            "created_at": "2026-12-20T00:00:00Z"}
    state = {"posts": [item], "generation_jobs": []}
    assert plan_purge(state, before="2026-12-30T00:00:00Z")["targets"] == []
    assert len(plan_purge(state, before="2026-12-30T00:00:00Z",
                          include_ready=True)["targets"]) == 1

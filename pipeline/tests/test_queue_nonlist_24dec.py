"""Queue non-list jad-fix (24 Dec 2026, fresh mock se pakda).

Asal run_queued_jobs hamesha list deta hai; non-list sirf toota
contract/mock hai. Pehle pass-1 blocked row mein error khaali tha
aur pass-2 non-list/non-dict chup-chaap [] hokar gate ko
'khaali raat, fail nahi' exit 0 de deta tha — nakami gayab.
Ab dono pass ek hi _queue_rows_or_blocked kasauti se fail-closed.
Network nahi, posting band.
Chalao: PYTHONPATH=pipeline python pipeline/tests/test_queue_nonlist_24dec.py
"""
import os
import sys
import tempfile
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402


def _run_nightly(queue_side_effect, env_extra=None):
    client = MagicMock()
    client.ready = True
    client.fetch.return_value = {}
    client.upsert = MagicMock(return_value={"ok": True})
    env = {"GENERATION_PROOF_BUNDLE": "true"}
    if env_extra:
        env.update(env_extra)
    with tempfile.TemporaryDirectory() as td:
        with patch("nightly_run.supabase_sync.merge_pack_into_state",
                   return_value=({"posts": [], "generation_jobs": []}, {})), \
             patch("nightly_run.weekly_queue.apply_weekly_plan",
                   return_value=0), \
             patch("long_video_planner.apply_monthly_long_plan",
                   return_value={"applied": False, "added": []}), \
             patch("nightly_run.supabase_sync.renew_signed_urls",
                   return_value={"renewed": 0, "failed": [],
                                 "skipped_no_path": 0}), \
             patch("ramtech_p0.weekly_seed",
                   return_value={"applied": False}), \
             patch("nightly_run.generation_jobs.run_queued_jobs",
                   side_effect=queue_side_effect), \
             patch("nightly_run.generation_jobs.posting_plans",
                   return_value=[]), \
             patch("asset_registry.sync_state_remote",
                   return_value={"ok": 0, "existing": 0, "errors": []}), \
             patch("telegram_alert.send_alert", return_value={}), \
             patch("comment_dm_engine.process_approved_replies",
                   return_value=[]), \
             patch("nightly_run.ensure_reel_job",
                   return_value={"seeded": True,
                                 "ids": ["test-reel-20261224"]}):
            return nr.run(env=env, client=client, pack={},
                          out_dir=os.path.join(td, "out"),
                          pack_path=os.path.join(td, "pack.json"),
                          summary_path=os.path.join(td, "summary.json"))


def test_helper_non_list_aur_non_dict():
    rows = nr._queue_rows_or_blocked({"not": "list"}, "pass-1")
    assert len(rows) == 1 and rows[0]["generation_status"] == "blocked"
    assert "run_queued_jobs returned non-list" in rows[0]["note"]
    assert "type=dict" in rows[0]["error"]
    assert rows[0]["generation_error"] == rows[0]["error"]
    assert rows[0]["reason_code"] == "QUEUE_NON_LIST"
    rows = nr._queue_rows_or_blocked(["junk", {"id": "x"}], "pass-2",
                                     row_id="test-reel-")
    assert rows[0]["generation_status"] == "blocked"
    assert "non-dict" in rows[0]["error"] and "type=str" in rows[0]["error"]
    assert rows[1] == {"id": "x"}
    assert nr._queue_rows_or_blocked([], "pass-1") == []


def test_pass1_non_list_blocked_error_samet():
    res = _run_nightly(lambda *a, **k: MagicMock())
    jobs = res["generation_jobs"]
    assert len(jobs) == 1, jobs
    assert jobs[0]["generation_status"] == "blocked"
    assert "non-list" in jobs[0]["error"]
    assert "type=MagicMock" in jobs[0]["error"]
    assert res["gate"]["exit_code"] == 1, res["gate"]
    assert res["gate"]["approval_ready"] == 0


def test_pass2_non_list_jhootha_pass_nahi():
    calls = {"n": 0}

    def _queue(*a, **k):
        calls["n"] += 1
        return [] if calls["n"] == 1 else {"not": "list"}

    res = _run_nightly(_queue, env_extra={
        "ENSURE_REEL_JOB": "true", "GENERATION_PROOF_BUNDLE": "false"})
    assert calls["n"] == 2, calls
    jobs = res["generation_jobs"]
    assert len(jobs) == 1, jobs
    assert jobs[0]["generation_status"] == "blocked"
    assert "pass-2" in jobs[0]["error"] and "non-list" in jobs[0]["error"]
    # Pehle yahi case gate 'waiting/khaali raat' exit 0 deta tha.
    assert res["gate"]["exit_code"] == 1, res["gate"]
    assert res["gate"]["approval_ready"] == 0


def test_pass2_non_dict_row_gayab_nahi():
    calls = {"n": 0}

    def _queue(*a, **k):
        calls["n"] += 1
        return [] if calls["n"] == 1 else ["junk"]

    res = _run_nightly(_queue, env_extra={
        "ENSURE_REEL_JOB": "true", "GENERATION_PROOF_BUNDLE": "false"})
    assert calls["n"] == 2, calls
    jobs = res["generation_jobs"]
    assert len(jobs) == 1 and jobs[0]["generation_status"] == "blocked", jobs
    assert "non-dict" in jobs[0]["error"]
    assert res["gate"]["exit_code"] == 1, res["gate"]


if __name__ == "__main__":
    funcs = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for fn in funcs:
        fn()
        print("PASS", fn.__name__)
    print(f"{len(funcs)}/{len(funcs)} pass")

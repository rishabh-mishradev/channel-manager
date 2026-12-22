"""Run #66 queue jad fix (22 Dec 2026).

1) Parked offday / blocked / done / doosre-din ka seed test-reel
   seed na roke; sirf queued + aaj/missing-weekday seed roke.
2) Doosre channel ka queued core test-reel skip na kare; usi
   channel ka core skip kare.
3) Photo/manual bheed missing-core channel ko bhukha na rakhe
   (hard cap mein core + missing-core test-reel pehle).
4) Pass-2: queued skip row "ran" na gini jaye (doosra pass
   chalega) par skip_ids mein rahe (dobara seed nahi); blocked
   row par doosra pass nahi (purana vyavhaar).
5) Gate candidate test-reel queued skip row na bane, real row
   ki wajah dikhe.
Network bilkul nahi, posting band.
Chalao: PYTHONPATH=pipeline python pipeline/tests/test_queue_jad_run66_22dec.py
"""
import copy
import datetime
import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj  # noqa: E402
import nightly_run as nr  # noqa: E402
import weekly_queue as wq  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW = datetime.datetime.now(IST)
CUR_WEEK = wq._iso_week_key(NOW)
TODAY_WD = NOW.weekday()
OFFDAY_WD = (TODAY_WD + 1) % 7
TODAY_ID = NOW.date().isoformat().replace("-", "")


def _seed(channel="snap", status="queued", weekday=TODAY_WD, **over):
    item = {
        "id": f"{channel}-reels-{CUR_WEEK}-{weekday}",
        "channel": channel, "kind": "reel",
        "generation_kind": "reel", "reel_kind": "shayari",
        "seed_placeholder": True, "week_key": CUR_WEEK,
        "generation_status": status,
        "topic": "student life", "script": "",
    }
    if weekday is not None:
        item["scheduled_weekday"] = weekday
    item.update(over)
    return item


def _test_reel(channel):
    return {
        "id": (f"test-reel-{TODAY_ID}" if channel == "snap"
               else f"test-reel-{channel}-{TODAY_ID}"),
        "channel": channel, "kind": "reel",
        "generation_kind": "reel", "reel_kind": "shayari",
        "seed_placeholder": True, "week_key": CUR_WEEK,
        "generation_status": "queued",
        "scheduled_weekday": TODAY_WD,
        "topic": "test topic", "script": "",
    }


def _run_queue(items, env=None, limit=None):
    state = {"generation_jobs": [dict(x) for x in items],
             "posts": [], "noveltyLedger": []}
    ran = []

    def fake_run_job(item, job_dir, env=None, runners=None,
                     uploader=None):
        ran.append(item["id"])
        return gj._blocked("test stop")

    with patch("generation_jobs.run_job", side_effect=fake_run_job), \
            patch("novelty_integration.reserve_before_generation",
                  return_value={"ok": True, "reservation_id": "t",
                                "lease_version": 1, "candidate": {}}), \
            patch("novelty_integration.release_on_failure"):
        rows = gj.run_queued_jobs(
            state, ".", env=env or {}, limit=limit)
    return ran, rows


# --- 1) parked offday / non-queued / offday seed na roke ---
def test_parked_offday_core_seed_na_roke():
    env = {"ENSURE_REEL_JOB": "true", "ENSURE_REEL_CHANNEL": "snap"}
    roke_nahi = [
        _seed(status="waiting", weekday=OFFDAY_WD),   # parked offday
        _seed(status="waiting", weekday=TODAY_WD),    # parked aaj ka
        _seed(status="blocked", weekday=TODAY_WD),
        _seed(status="done", weekday=TODAY_WD),
        _seed(status="WAITING_FOR_FREE_QUOTA", weekday=TODAY_WD),
        _seed(status="queued", weekday=OFFDAY_WD),    # doosre din ka
    ]
    for seed in roke_nahi:
        state = {"posts": [dict(seed)]}
        out = nr.ensure_reel_job(state, env, force=True)
        assert out["seeded"] is True, (seed, out)
        assert any(str(p.get("id") or "").startswith("test-reel-")
                   for p in state["posts"]), state
    # Asal rok barkarar: queued + aaj, aur queued + weekday missing.
    for seed in (_seed(status="queued", weekday=TODAY_WD),
                 _seed(status="queued", weekday=None)):
        state = {"posts": [dict(seed)]}
        out = nr.ensure_reel_job(state, env, force=True)
        assert out["seeded"] is False, (seed, out)
        assert not any(str(p.get("id") or "").startswith("test-reel-")
                       for p in state["posts"]), state


# --- 2) doosre channel ka core skip na kare ---
def test_doosre_channel_ka_core_skip_na_kare():
    snap_core = _seed("snap")
    editing_test = _test_reel("editing")
    snap_test = _test_reel("snap")
    ran, rows = _run_queue(
        [snap_test, editing_test, snap_core],
        env={"GENERATION_HARD_CAP": "6",
             "SNAP_JOBS_PER_NIGHT": "2",
             "EDITING_JOBS_PER_NIGHT": "1",
             "RAMTECH_JOBS_PER_NIGHT": "1"})
    # Editing ka core nahi hai: snap core use skip nahi karega.
    assert editing_test["id"] in ran, ran
    assert snap_core["id"] in ran, ran
    # Snap ka apna core hai: snap test-reel skip hi rahega.
    assert snap_test["id"] not in ran, ran
    skip = [r for r in rows if r.get("id") == snap_test["id"]]
    assert skip and skip[0]["generation_status"] == "queued", skip
    assert "test-reel skip" in str(skip[0].get("error") or ""), skip


# --- 3) photo/manual bheed missing-core channel ko na bhukha rakhe ---
def test_photo_manual_bheed_missing_core_na_bhukha_rakhe():
    snap_core = _seed("snap")
    editing_test = _test_reel("editing")
    crowd = []
    for i in range(3):
        crowd.append({
            "id": f"snap-photo_post-{CUR_WEEK}-{i}", "channel": "snap",
            "kind": "photo_post", "generation_kind": "photo_post",
            "seed_placeholder": True, "week_key": CUR_WEEK,
            "generation_status": "queued"})
        crowd.append({
            "id": f"manual-reel-{i}", "channel": "snap",
            "kind": "reel", "generation_kind": "reel",
            "generation_status": "queued", "script": "manual script"})
    ran, rows = _run_queue(
        crowd + [editing_test, snap_core],
        env={"GENERATION_HARD_CAP": "2",
             "SNAP_JOBS_PER_NIGHT": "2",
             "EDITING_JOBS_PER_NIGHT": "1"},
        limit=2)
    assert set(ran) == {snap_core["id"], editing_test["id"]}, ran
    assert not any(r.startswith(("manual-", "snap-photo"))
                   for r in ran), ran


# --- 4) pass-2 queued skip row ran na gine, skip_ids mein rahe ---
class _Client:
    ready = True

    def __init__(self):
        self.upserts = []

    def fetch(self):
        return {"posts": [], "generation_jobs": [],
                "noveltyLedger": [], "noveltyEvents": [],
                "noveltyReservations": []}

    def upsert(self, state):
        self.upserts.append(copy.deepcopy(state))
        return {"ok": True}

    def upload_media(self, *a, **k):
        return None

    def upsert_generation_job(self, j):
        return {"ok": True}


def _nightly_with_pass_rows(pass1_status):
    ids = {"snap": f"test-reel-{TODAY_ID}",
           "editing": f"test-reel-editing-{TODAY_ID}",
           "ramtech": f"test-reel-ramtech-{TODAY_ID}"}
    calls = []

    def fake_run_queued(state, out_dir, env=None, runners=None,
                        uploader=None, limit=None, on_status=None):
        calls.append(limit)
        status = pass1_status if len(calls) == 1 else "blocked"
        return [{"id": jid, "channel": ch, "kind": "reel",
                 "generation_status": status,
                 "error": ("current-week real weekly jobs maujood — "
                           "test-reel skip" if status == "queued"
                           else "pass2 asal blocked wajah")}
                for ch, jid in ids.items()]

    with tempfile.TemporaryDirectory() as d:
        with patch.object(nr.generation_jobs, "run_queued_jobs",
                          side_effect=fake_run_queued):
            out = nr.run(
                env={"ENSURE_REEL_JOB": "true",
                     "GENERATION_PROOF_BUNDLE": "true",
                     "MODEL_PREFLIGHT_PATH": os.path.join(
                         d, "preflight-nahi.json")},
                pack={"posts": []}, client=_Client(),
                runners={}, out_dir=d,
                summary_path=os.path.join(d, "s.json"))
    return out, calls, ids


def test_pass2_queued_skip_row_ran_na_gine():
    out, calls, ids = _nightly_with_pass_rows("queued")
    # Queued skip = chali nahi, doosra pass lazmi chalega.
    assert len(calls) == 2, calls
    # skip_ids mein rahi: pass-2 ensure dobara seed nahi karega.
    assert out["test_reel_seed"]["seeded"] is False, \
        out["test_reel_seed"]
    assert set(out["test_reel_seed"].get("ids") or []) == \
        set(ids.values()), out["test_reel_seed"]
    # Final row pass-2 ki asal blocked wajah, queued skip nahi.
    rows = {r["id"]: r for r in out["generation_jobs"]}
    for jid in ids.values():
        assert rows[jid]["generation_status"] == "blocked", rows[jid]
    # Blocked pass-1 par purana vyavhaar: doosra pass nahi.
    _out2, calls2, _ids2 = _nightly_with_pass_rows("blocked")
    assert len(calls2) == 1, calls2


# --- 5) gate candidate skip row chhode, real wajah dikhe ---
def test_gate_candidate_skip_row_chhode():
    summary = {
        "proof_bundle_required": True,
        "generation_jobs": [
            {"id": f"test-reel-{TODAY_ID}", "channel": "snap",
             "kind": None, "generation_status": "queued",
             "error": "current-week real weekly jobs maujood — "
                      "test-reel skip"},
            {"id": f"snap-shayari-{CUR_WEEK}-{TODAY_WD}",
             "channel": "snap", "kind": "reel",
             "generation_status": "blocked",
             "error": "asal photo fail wajah"},
            {"id": f"editing-reels-{CUR_WEEK}-{TODAY_WD}",
             "channel": "editing", "kind": "reel",
             "generation_status": "blocked",
             "error": "editing asal wajah"},
            {"id": f"ramtech-reels-{CUR_WEEK}-{TODAY_WD}",
             "channel": "ramtech", "kind": "reel",
             "generation_status": "blocked",
             "error": "ramtech asal wajah"},
        ],
    }
    gate = nr.gate_verdict(summary, event="workflow_dispatch")
    assert gate["exit_code"] == 1, gate
    assert "asal photo fail wajah" in gate["wajah"], gate
    assert "test-reel skip" not in gate["wajah"], gate
    assert "[blocked: asal photo fail wajah" in gate["wajah"], gate


if __name__ == "__main__":
    funcs = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for fn in funcs:
        fn()
        print("PASS", fn.__name__)
    print(f"{len(funcs)}/{len(funcs)} pass")

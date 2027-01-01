"""Run #65 offline wiring checks (21 Dec 2026).

Covers:
- stale W51 seed backlog parked / not auto-requeued,
- current-week real weekly jobs before test-reel/photo/old backlog,
- proof test-reel seed skipped when current-week real shorts exist,
- transient vision sibling route kept in chain,
- Cloudflare vision prose -> compact JSON-only retry (strict gate same).

Chalao: PYTHONPATH=pipeline python pipeline/tests/test_wiring_run65_21dec.py
"""
import datetime
import json
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj  # noqa: E402
import nightly_run as nr  # noqa: E402
import reel_factory as rf  # noqa: E402
import supabase_sync as ss  # noqa: E402
import vision_models as vm  # noqa: E402
import weekly_queue as wq  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW = datetime.datetime.now(IST)
CUR_WEEK = wq._iso_week_key(NOW)
OLD_WEEK = "2025-W01"


def _current_week_from_utc(now_utc):
    ist = now_utc.astimezone(IST)
    iso = ist.isocalendar()
    return f"{int(iso[0])}-W{int(iso[1]):02d}"


def test_stale_seed_parked_even_without_weekday():
    state = {"posts": [
        {"id": f"snap-comedy-{OLD_WEEK}-5", "channel": "snap",
         "generation_kind": "reel", "seed_placeholder": True,
         "generation_status": "queued"},
        {"id": f"snap-shayari-{CUR_WEEK}-0", "channel": "snap",
         "generation_kind": "reel", "seed_placeholder": True,
         "week_key": CUR_WEEK, "scheduled_weekday": NOW.weekday(),
         "generation_status": "queued"},
    ]}
    wq._park_offday_seed_jobs(state, NOW)
    old, cur = state["posts"]
    assert old["generation_status"] == "waiting", old
    assert old.get("deferred_seed") is True, old
    assert cur["generation_status"] == "queued", cur


def test_blocked_requeue_veto_old_seed_and_test_reel():
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    cur_week = _current_week_from_utc(now_utc)
    old_seed = {
        "id": f"snap-comedy-{OLD_WEEK}-5", "channel": "snap",
        "kind": "reel", "seed_placeholder": True,
        "generation_status": "blocked", "fix_resume_count": 0,
        "generation_error": "quality gate fail",
    }
    test_reel = {
        "id": "test-reel-20261221", "channel": "snap",
        "kind": "reel", "generation_status": "blocked",
        "generation_error": "visual review missing",
    }
    normal_cur = {
        "id": f"snap-shayari-{cur_week}-0", "channel": "snap",
        "kind": "reel", "seed_placeholder": True,
        "week_key": cur_week, "generation_status": "blocked",
        "fix_resume_count": 0,
        "generation_error": "quality gate fail",
    }
    assert ss._maybe_requeue_blocked(old_seed, now=now_utc) is False
    assert old_seed["generation_status"] == "blocked", old_seed
    assert ss._maybe_requeue_blocked(test_reel, now=now_utc) is False
    assert test_reel["generation_status"] == "blocked", test_reel
    # Current-week real job ka normal retry raasta khula rahe.
    assert ss._maybe_requeue_blocked(normal_cur, now=now_utc) is True
    assert normal_cur["generation_status"] == "queued", normal_cur


def test_proof_test_reel_skipped_when_real_weekly_short_exists():
    state = {"posts": [{
        "id": f"snap-shayari-{CUR_WEEK}-0", "channel": "snap",
        "generation_kind": "reel", "reel_kind": "shayari",
        "seed_placeholder": True, "week_key": CUR_WEEK,
        "generation_status": "queued",
    }]}
    out = nr.ensure_reel_job(
        state, {"ENSURE_REEL_JOB": "true", "ENSURE_REEL_CHANNEL": "snap"},
        force=True)
    assert out["seeded"] is False, out
    assert out["id"] == "", out
    assert len(state["posts"]) == 1, state
    assert not any(str(p.get("id") or "").startswith("test-reel-")
                   for p in state["posts"]), state


def test_weekly_core_runs_before_test_photo_and_old_backlog():
    core = [
        {"id": f"snap-song-{CUR_WEEK}", "channel": "snap",
         "kind": "song_master", "generation_kind": "song_reel",
         "reel_kind": "song", "seed_placeholder": True,
         "week_key": CUR_WEEK, "generation_status": "queued",
         "lines": ["ek line"], "script": "ek line"},
        {"id": f"snap-shayari-{CUR_WEEK}-0", "channel": "snap",
         "kind": "shayari", "generation_kind": "reel",
         "reel_kind": "shayari", "seed_placeholder": True,
         "week_key": CUR_WEEK, "generation_status": "queued",
         "scheduled_weekday": NOW.weekday(),
         "topic": "student life", "script": ""},
        {"id": f"editing-reels-{CUR_WEEK}-0", "channel": "editing",
         "kind": "reels", "generation_kind": "reel",
         "reel_kind": "editing", "seed_placeholder": True,
         "week_key": CUR_WEEK, "generation_status": "queued",
         "scheduled_weekday": NOW.weekday(),
         "format": "RANG", "visual_source": "ai_photo_edit_filter",
         "topic": "colour grade before after", "script": ""},
        {"id": f"ramtech-reels-{CUR_WEEK}-0", "channel": "ramtech",
         "kind": "reels", "generation_kind": "reel",
         "reel_kind": "ramtech", "seed_placeholder": True,
         "week_key": CUR_WEEK, "generation_status": "queued",
         "scheduled_weekday": NOW.weekday(),
         "occupation": "cafe owner", "service": "digital menu",
         "problem": "paper menu roz badalta hai",
         "visual_source": "concept_demo",
         "concept_label": "concept demo", "concept_only": True,
         "topic": "cafe menu", "script": ""},
    ]
    extra = [
        {"id": f"snap-comedy-{OLD_WEEK}-5", "channel": "snap",
         "kind": "comedy", "generation_kind": "reel",
         "reel_kind": "bakchodi", "seed_placeholder": True,
         "week_key": OLD_WEEK, "generation_status": "queued"},
        {"id": "test-reel-20261221", "channel": "snap",
         "kind": "reel", "generation_kind": "reel",
         "reel_kind": "shayari", "seed_placeholder": True,
         "week_key": CUR_WEEK, "generation_status": "queued"},
        {"id": f"ramtech-photo_post-{CUR_WEEK}-6",
         "channel": "ramtech", "kind": "photo_post",
         "generation_kind": "photo_post", "seed_placeholder": True,
         "week_key": CUR_WEEK, "generation_status": "queued"},
    ]
    state = {"generation_jobs": [dict(x) for x in extra + core],
             "posts": [], "noveltyLedger": []}
    run_ids = []

    def fake_run_job(item, job_dir, env=None, runners=None, uploader=None):
        run_ids.append(item["id"])
        return gj._blocked("test stop")

    with patch("generation_jobs.run_job", side_effect=fake_run_job), \
            patch("novelty_integration.reserve_before_generation",
                  return_value={"ok": True, "reservation_id": "t",
                                "lease_version": 1, "candidate": {}}), \
            patch("novelty_integration.release_on_failure"):
        rows = gj.run_queued_jobs(
            state, ".", env={"GENERATION_JOBS_LIMIT": "4",
                             "GENERATION_HARD_CAP": "6",
                             "SNAP_JOBS_PER_NIGHT": "2",
                             "EDITING_JOBS_PER_NIGHT": "1",
                             "RAMTECH_JOBS_PER_NIGHT": "1",
                             "ACE_SONGS_PER_NIGHT": "1"})
    core_ids = {x["id"] for x in core}
    assert set(run_ids[:4]) == core_ids, run_ids
    assert not any(r.startswith("test-reel-") for r in run_ids), run_ids
    assert f"snap-comedy-{OLD_WEEK}-5" not in run_ids, run_ids
    old_rows = [r for r in rows if r.get("id") == f"snap-comedy-{OLD_WEEK}-5"]
    assert old_rows and old_rows[0]["generation_status"] == "queued", old_rows


def test_transient_gemini_lite_kept_after_alive_primary():
    models = vm.gemini_review_models({})
    pre = [
        {"provider": "gemini", "model": models[0], "status": "alive"},
        {"provider": "gemini", "model": models[1], "status": "dead",
         "http": 503, "wajah": "503 Service Unavailable high demand"},
        {"provider": "cloudflare",
         "model": vm.CLOUDFLARE_VISION_MODEL_DEFAULT,
         "status": "alive"},
    ]
    routes = vm.active_vision_routes({}, preflight_results=pre)
    # Run97: alive-first — gemini/cloudflare alive pehle, phir
    # transient-dead gemini-lite rescue.
    assert routes[:3] == ["gemini", "cloudflare-vision", "gemini-lite"], routes


def test_cloudflare_prose_retries_with_compact_json_prompt():
    reqs = []
    verdict = {
        "subject_match": True, "photorealistic": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True, "detail_ok": True,
        "face_status": "not_present", "reason": "real photo",
    }

    def opener(req, timeout=None):
        reqs.append(json.loads(req.data.decode()))
        if len(reqs) == 1:
            return {"success": True, "result": {
                "response": "The image is a real-life photo of a bus stop."}}
        return {"success": True, "result": {
            "response": json.dumps(verdict)}}

    got, wajah = rf._cloudflare_vision_review_one(
        "Zm9v", "bus stop", "snap",
        {"CLOUDFLARE_ACCOUNT_ID": "acc",
         "CLOUDFLARE_API_TOKEN": "tok"}, opener)
    assert got is not None and got["photorealistic"] is True, (got, wajah)
    assert len(reqs) == 2, reqs
    second_prompt = reqs[1]["messages"][0]["content"]
    assert "Return ONLY one valid JSON object" in second_prompt, second_prompt
    assert "Subject line" in second_prompt, second_prompt


def test_blocked_requeue_week_ist_boundary():
    # 27 Dec 2026 18:45 UTC = 28 Dec 00:15 IST (Somvaar, 2026-W53).
    # UTC date se hafta W52 banta tha aur W53 job future veto hota tha.
    now_utc = datetime.datetime(2026, 12, 27, 18, 45,
                                tzinfo=datetime.timezone.utc)
    cur = {"id": "snap-shayari-2026-W53-0", "channel": "snap",
           "kind": "reel", "seed_placeholder": True,
           "week_key": "2026-W53", "generation_status": "blocked",
           "fix_resume_count": 0,
           "generation_error": "quality gate fail"}
    old = dict(cur, id="snap-shayari-2026-W52-0",
               week_key="2026-W52")
    assert ss._maybe_requeue_blocked(old, now=now_utc) is False
    assert ss._maybe_requeue_blocked(cur, now=now_utc) is True
    assert cur["generation_status"] == "queued", cur


if __name__ == "__main__":
    funcs = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for fn in funcs:
        fn()
        print("PASS", fn.__name__)
    print(f"{len(funcs)}/{len(funcs)} pass")

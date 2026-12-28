"""Run #68 root fixes (22 Dec 2026), offline only.

1) Old/future week blocked/queued jobs stay parked/skipped/not requeued
   even when seed_placeholder is False (W51 backlog W52 quota na khaye).
2) Old-week active/queued audio/media entry naye candidate (test-reel
   bina week id) ko na roke; published/READY/media snapshot hard block
   waise hi rahe. Gate ka purana strict behaviour nahi badla.
3) Cached line photo ka prompt_sha256 current prompt se match kare;
   mismatch par cache reject (nayi photo) — exact prompt SHA proof.
4) Cloudflare vision ka markdown labeled verdict strict parse ho
   (saare 6 boolean + face_status lazmi; yes/missing reject).

Chalao: PYTHONPATH=pipeline python pipeline/tests/test_run68_root_fixes_22dec.py
"""
import datetime
import hashlib
import json
import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio_novelty as an  # noqa: E402
import generation_jobs as gj  # noqa: E402
import gen_images as gi  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import reel_factory as rf  # noqa: E402
import supabase_sync as ss  # noqa: E402
import weekly_queue as wq  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW_IST = datetime.datetime.now(IST)
NOW_UTC = NOW_IST.astimezone(datetime.timezone.utc)
CUR_WEEK = wq._iso_week_key(NOW_IST)
OLD_WEEK = wq._iso_week_key(NOW_IST - datetime.timedelta(days=7))
TODAY_ISO = NOW_IST.date().isoformat()
TODAY_COMPACT = TODAY_ISO.replace("-", "")
TEST_REEL_ID = f"test-reel-ramtech-{TODAY_COMPACT}"

PASS = 0
FAIL = []


def chk(name, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL.append(name)
        print("FAIL", name, extra)


def _old_job(**over):
    base = {
        "id": f"snap-comedy-{OLD_WEEK}-5", "post_id": "",
        "channel": "snap", "kind": "comedy", "generation_kind": "reel",
        "reel_kind": "bakchodi", "seed_placeholder": False,
        "week_key": OLD_WEEK, "generation_status": "queued",
        "status": "MAKING", "generation_error": "quality gate fail",
        "fix_resume_count": 0,
    }
    base.update(over)
    return base


# 1) Old non-seed blocked job requeue veto
old_blocked = _old_job(generation_status="blocked")
chk("1 old non-seed blocked not requeued",
    ss._maybe_requeue_blocked(old_blocked, now=NOW_UTC) is False,
    old_blocked)
chk("1b old blocked status unchanged",
    old_blocked["generation_status"] == "blocked", old_blocked)
cur_blocked = {
    "id": f"snap-comedy-{CUR_WEEK}-1", "channel": "snap", "kind": "comedy",
    "seed_placeholder": False, "week_key": CUR_WEEK,
    "generation_status": "blocked", "fix_resume_count": 0,
    "generation_error": "quality gate fail",
}
chk("1c current non-seed blocked still requeues",
    ss._maybe_requeue_blocked(cur_blocked, now=NOW_UTC) is True,
    cur_blocked)

# 2) Old/future non-seed queued jobs park (waiting), current untouched
state_park = {
    "posts": [
        _old_job(),
        _old_job(id=f"snap-comedy-{CUR_WEEK}-1", week_key=CUR_WEEK,
                 generation_status="queued"),
        _old_job(id="snap-comedy-2027-W01-1", week_key="2027-W01",
                 generation_status="queued"),
    ]
}
wq._park_offday_seed_jobs(state_park, NOW_IST)
old_p, cur_p, fut_p = state_park["posts"]
chk("2 old non-seed queued parked",
    old_p["generation_status"] == "waiting"
    and old_p.get("deferred_seed") is True, old_p)
chk("2b future non-seed queued parked",
    fut_p["generation_status"] == "waiting"
    and fut_p.get("deferred_seed") is True, fut_p)
chk("2c current non-seed queued untouched",
    cur_p["generation_status"] == "queued", cur_p)

# 3) run_queued_jobs skips old non-seed queued job
old_q = _old_job()
cur_seed = {
    "id": f"snap-shayari-{CUR_WEEK}-0", "channel": "snap",
    "kind": "shayari", "generation_kind": "reel",
    "reel_kind": "shayari", "seed_placeholder": True,
    "week_key": CUR_WEEK, "generation_status": "queued",
    "scheduled_weekday": NOW_IST.weekday(),
    "topic": "student life", "script": "",
}
state_q = {"generation_jobs": [dict(old_q), dict(cur_seed)],
           "posts": [], "noveltyLedger": []}
ran = []


def fake_run_job(item, job_dir, env=None, runners=None, uploader=None):
    ran.append(item["id"])
    return gj._blocked("test stop")


with patch("generation_jobs.run_job", side_effect=fake_run_job), \
        patch("novelty_integration.reserve_before_generation",
              return_value={"ok": True, "reservation_id": "t",
                            "lease_version": 1, "candidate": {}}), \
        patch("novelty_integration.release_on_failure"):
    rows = gj.run_queued_jobs(
        state_q, ".", env={"GENERATION_JOBS_LIMIT": "4",
                           "GENERATION_HARD_CAP": "6",
                           "SNAP_JOBS_PER_NIGHT": "2"})
chk("3 old non-seed queued not run", old_q["id"] not in ran, ran)
chk("3b current seed ran", cur_seed["id"] in ran, ran)
old_rows = [r for r in rows if r.get("id") == old_q["id"]]
chk("3c old skip row queued reason",
    old_rows and old_rows[0]["generation_status"] == "queued"
    and "purana hafta" in str(old_rows[0].get("error") or "")
    + str(old_rows[0].get("note") or ""), old_rows)


# 4) Old-week queued audio entry stale for test-reel candidate
def _audio_fp(n=40):
    toks = [[(i + j * 3) % an.QUANT_LEVELS for j in range(an.NUM_BANDS)]
            for i in range(n)]
    return {"kind": "audio", "version": an.FP_VERSION,
            "duration_sec": round((n - 1) * 0.25 + 0.5, 3),
            "tokens": toks}


def _media_state(old_copy_over=None, old_id=None, candidate_post=True):
    old_id = old_id or f"snap-song-{OLD_WEEK}"
    old_copy = {
        "id": old_id, "post_id": old_id, "channel": "snap",
        "kind": "song_master", "generation_kind": "song_reel",
        "reel_kind": "song", "seed_placeholder": False,
        "generation_status": "queued", "status": "MAKING",
        "song_wait_status": "", "generation_lifecycle": "",
    }
    if old_copy_over:
        old_copy.update(old_copy_over)
    posts = []
    if candidate_post:
        posts.append({
            "id": TEST_REEL_ID, "channel": "ramtech", "kind": "reel",
            "generation_kind": "reel", "reel_kind": "ramtech",
            "seed_placeholder": True, "generation_status": "queued",
            "requested_at": TODAY_ISO,
        })
    return {"generation_jobs": [old_copy], "posts": posts,
            "mediaFingerprints": []}


def _audio_entry(old_id):
    return {"kind": "audio", "job_id": old_id, "post_id": old_id,
            "channel": "snap", "role": "voiceover",
            "fp": _audio_fp()}


old_id = f"snap-song-{OLD_WEEK}"
st_audio = _media_state(old_id=old_id)
st_audio["mediaFingerprints"] = [_audio_entry(old_id)]
chk("4 old-week active audio entry stale for test-reel",
    nreg._old_week_entry_stale(st_audio, _audio_entry(old_id),
                               TEST_REEL_ID) is True)
res = an.check_and_register(st_audio, _audio_fp(), TEST_REEL_ID,
                            "ramtech", "voiceover")
chk("4b old-week active audio does not block", res.get("ok") is True, res)

st_pub = _media_state({"published_url": "https://youtube.example/x"},
                      old_id=old_id)
st_pub["mediaFingerprints"] = [_audio_entry(old_id)]
chk("4c published old audio still hard-block",
    nreg._old_week_entry_stale(st_pub, _audio_entry(old_id),
                               TEST_REEL_ID) is False)
res_pub = an.check_and_register(st_pub, _audio_fp(), TEST_REEL_ID,
                                "ramtech", "voiceover")
chk("4d published old audio still blocks audio gate",
    res_pub.get("ok") is False and "duplicate audio" in str(res_pub), res_pub)

st_media = _media_state({"media_url": "https://x/old.mp4",
                         "preview_only": False}, old_id=old_id)
chk("4e old incomplete media (bina preview) stale -> naya content aage",
    nreg._old_week_entry_stale(st_media, _audio_entry(old_id),
                               TEST_REEL_ID) is True)
st_media_ready = _media_state({
    "media_url": "https://x/old.mp4", "preview_only": False,
    "package_ready": True, "remote_verified": True,
    "approval_pending": True}, old_id=old_id)
chk("4e2 reviewable old media still hard-block",
    nreg._old_week_entry_stale(st_media_ready, _audio_entry(old_id),
                               TEST_REEL_ID) is False)

cur_id = f"snap-song-{CUR_WEEK}"
st_same = _media_state(old_id=cur_id)
chk("4f same-week queued copy still blocks",
    nreg._old_week_entry_stale(st_same, _audio_entry(cur_id),
                               TEST_REEL_ID) is False)


# 5) Cached line-photo prompt SHA mismatch rejected
from PIL import Image  # noqa: E402

PROMPT_A = "A young man sits at a desk with books and coffee in natural light."
PROMPT_B = "A young woman rides a bicycle on a city street in natural light."


def _prompt_sha(prompt):
    # Run #81: sidecar wahi hash likhta hai jo generate() ka canonical
    # prompt (sanitize + subject-lock) deta hai.
    return hashlib.sha256(
        gi.canonical_prompt(prompt).encode("utf-8")).hexdigest()


with tempfile.TemporaryDirectory() as td:
    img_path = os.path.join(td, "line1.jpg")
    Image.new("RGB", (576, 1024), (120, 130, 140)).save(img_path)
    raw = open(img_path, "rb").read()
    sidecar = {
        "version": 2, "route": "cloudflare",
        "model": "flux-2-klein-4b", "provider": "cloudflare-workers-ai",
        "width": 576, "height": 1024,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw), "prompt_sha256": _prompt_sha(PROMPT_A),
        "source": "generated",
    }
    with open(img_path + ".json", "w", encoding="utf-8") as f:
        json.dump(sidecar, f)
    ok_a, why_a = rf._verify_cached_line_photo(
        img_path, "cloudflare", {"cloudflare"}, expected_prompt=PROMPT_A)
    ok_b, why_b = rf._verify_cached_line_photo(
        img_path, "cloudflare", {"cloudflare"}, expected_prompt=PROMPT_B)
    chk("5 cached photo matching prompt passes", ok_a is True, why_a)
    chk("5b cached photo mismatched prompt rejected",
        ok_b is False and why_b == "prompt mismatch", why_b)


# 6) Cloudflare markdown labeled verdict strict parser
GOOD_PROSE = """**Subject Match:** true
**Photorealistic:** true
**Natural Appearance:** true
**Anatomy OK:** true
**Text Free:** true
**Detail OK:** true
**Face Status:** not_present
**Reason:** real photo, clean details.
"""
v = rf._parse_vision_verdict(GOOD_PROSE)
chk("6 markdown labeled verdict parsed",
    isinstance(v, dict) and v["subject_match"] is True
    and v["photorealistic"] is True
    and v["face_status"] == "not_present", v)
missing = GOOD_PROSE.replace("**Text Free:** true\n", "")
chk("6b missing bool field rejected",
    rf._parse_vision_verdict(missing) is None)
yes_v = GOOD_PROSE.replace("**Detail OK:** true", "**Detail OK:** yes")
chk("6c non-bool yes rejected",
    rf._parse_vision_verdict(yes_v) is None)
alias_v = GOOD_PROSE.replace("**Face Status:** not_present",
                              "**Face Status:** not applicable")
v_alias = rf._parse_vision_verdict(alias_v)
chk("6d face not applicable alias normalized",
    isinstance(v_alias, dict)
    and v_alias["face_status"] == "not_present", v_alias)

# 7) Cloudflare 429: rate-limit transient vs quota hard-dead
import urllib.error  # noqa: E402


def _cf_429_case(msg):
    saved_routes = rf.active_vision_routes
    saved_cf = rf._cloudflare_vision_review_one
    rf.active_vision_routes = lambda env=None, **k: [
        "cloudflare-vision"]

    def fake_cf(img_b64, line, kind, env, opener, model=None):
        err = urllib.error.HTTPError(
            "https://cf.example", 429, "too many", {},
            __import__("io").BytesIO(msg.encode()))
        return None, rf._vision_http_wajah("cloudflare-vision", err)

    rf._cloudflare_vision_review_one = fake_cf
    try:
        img = Image.new("RGB", (64, 64), (90, 110, 130))
        dead, hard = set(), set()
        review, _w = rf._vision_review_one_detailed(
            img, "ek line", "snap", {}, None,
            dead_routes=dead, hard_dead_routes=hard)
        return review, dead, hard
    finally:
        rf.active_vision_routes = saved_routes
        rf._cloudflare_vision_review_one = saved_cf


r1, dead1, hard1 = _cf_429_case("Too Many Requests, rate limited")
chk("7 cf rate-limit 429 not hard-dead",
    r1 is None and "cloudflare-vision" in dead1
    and "cloudflare-vision" not in hard1, (dead1, hard1))
r2, dead2, hard2 = _cf_429_case(
    "daily free allocation exceeded, neuron quota exhausted")
chk("7b cf quota 429 hard-dead",
    r2 is None and "cloudflare-vision" in hard2, (dead2, hard2))

print(f"\n{PASS}/{PASS + len(FAIL)} PASS")
if FAIL:
    print("FAILURES:", FAIL)
    sys.exit(1)

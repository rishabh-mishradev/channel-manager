"""Run #61 jad: purana weekly song poison, run61 ke teen block + song missing.

Chalao: PYTHONPATH=pipeline python pipeline/tests/test_run61_poison_song_stale_21dec.py
"""
import datetime
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio_novelty as an  # noqa: E402
import media_novelty as mn  # noqa: E402
import nightly_run as nr  # noqa: E402
import novelty_integration as ni  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import song_factory as sf  # noqa: E402
import generation_jobs as gj  # noqa: E402


def _audio_fp(n=40):
    toks = [[(i + j * 3) % an.QUANT_LEVELS for j in range(an.NUM_BANDS)]
            for i in range(n)]
    return {"kind": "audio", "version": an.FP_VERSION,
            "duration_sec": round((n - 1) * 0.25 + 0.5, 3),
            "tokens": toks}


def _media_fp(sha="a" * 64, h="0000000000000000"):
    return {"ok": True, "kind": "image", "version": mn.FP_VERSION,
            "sha256": sha, "hashes": [h], "solid": False,
            "width": 1080, "height": 1920}


SNAP_SEED = {"id": "test-reel-20261221", "post_id": "test-reel-20261221",
             "channel": "snap", "kind": "reel", "generation_kind": "reel",
             "reel_kind": "shayari", "topic": "naya topic",
             "script": "", "seed_placeholder": True,
             "week_key": "2026-W52", "requested_at": "2026-12-21"}


def _snap_cand():
    cf = ni._candidate_fields(SNAP_SEED, "snap")
    return nreg.candidate(script=cf["script"], visual=cf["visual"],
                          audio=cf["audio"], hook=cf["hook"],
                          topic=cf["topic"], title=cf["title"],
                          caption=cf["caption"], cta=cf["cta"],
                          kind="reel")


def _song_job(**over):
    base = {"id": "snap-song-2026-W51", "post_id": "snap-song-2026-W51",
            "channel": "snap", "kind": "song_master",
            "generation_kind": "song_reel", "reel_kind": "song",
            "generation_status": "queued", "status": "MAKING",
            "generation_error": "weekly song retry: previous attempt incomplete",
            "retry_count": 2}
    base.update(over)
    return base


def _old_state(jobs, posts=None):
    cand = _snap_cand()
    ledger = [{"channel": "snap", "kind": "reel",
               "job_id": "snap-song-2026-W51",
               "post_id": "snap-song-2026-W51",
               "script_sig": cand["script_sig"]}]
    entries = [
        {"job_id": "snap-song-2026-W51", "channel": "snap",
         "role": "per_line", "fp": _media_fp()},
        {"kind": "audio", "job_id": "snap-song-2026-W51",
         "channel": "snap", "role": "voiceover", "fp": _audio_fp()},
    ]
    if posts is None:
        posts = [dict(jobs[0])]
    return {"generation_jobs": [dict(j) for j in jobs],
            "posts": [dict(p) for p in posts],
            "noveltyLedger": ledger, "noveltyEvents": [],
            "mediaFingerprints": entries}


# 1. Run61 snap fresh reserve: purana queued song stale -> pass
st = _old_state([_song_job()])
res = ni.reserve_before_generation(
    st, dict(SNAP_SEED), "snap", SNAP_SEED["id"],
    "2026-12-21T08:00:00+00:00", ttl_seconds=21600)
assert res.get("ok") is True, res

# 2. Editing per_line distance 15 vs purana song -> stale pass
new_editing = _media_fp(sha="b" * 64, h="0000000000007fff")
assert mn.check_media(st, new_editing, "test-reel-editing-1",
                      "editing", "per_line").get("ok") is True

# 3. RamTech voiceover sim 1.000 vs purana song -> stale pass
assert an.check_and_register(st, _audio_fp(), "test-reel-ramtech-1",
                             "ramtech", "voiceover").get("ok") is True

# 4. Sakht rok barkarar: purana song sach mein approved/done ho toh block
ready = _song_job(generation_status="done", status="READY",
                  approval_pending={"status": "pending"},
                  package_ready=True, remote_verified=True,
                  media_url="https://x.example/gaana.mp4")
for k in ("generation_error", "retry_count"):
    ready.pop(k, None)
st_ready = _old_state([ready])
assert ni.reserve_before_generation(
    st_ready, dict(SNAP_SEED), "snap", SNAP_SEED["id"],
    "2026-12-21T08:00:00+00:00", ttl_seconds=21600).get("ok") is not True
assert mn.check_media(st_ready, new_editing, "test-reel-editing-1",
                      "editing", "per_line").get("ok") is not True
assert an.check_and_register(st_ready, _audio_fp(), "test-reel-ramtech-1",
                             "ramtech", "voiceover").get("ok") is not True

# 4b. Run62 asli roop: W51 package verified hai par approval_pending=False
#     (Approval mein nahi gaya), toh naya W52 song aur shorts na rukein.
old_done = _song_job(generation_status="done", status="READY",
                     approval_pending=False, package_ready=True,
                     remote_verified=True,
                     media_url="https://x.example/gaana.mp4")
for k in ("generation_error", "retry_count"):
    old_done.pop(k, None)
_r4b = ni.reserve_before_generation(
    _old_state([old_done]), dict(SNAP_SEED, id="snap-song-2026-W52"),
    "snap", "snap-song-2026-W52", "2026-12-21T08:00:00+00:00",
    ttl_seconds=21600)
assert _r4b.get("ok") is True, _r4b
_r4c = ni.reserve_before_generation(
    _old_state([old_done]), dict(SNAP_SEED), "snap", SNAP_SEED["id"],
    "2026-12-21T08:00:00+00:00", ttl_seconds=21600)
assert _r4c.get("ok") is True, _r4c
assert mn.check_media(_old_state([old_done]), new_editing,
                      "test-reel-editing-1", "editing",
                      "per_line").get("ok") is True
assert an.check_and_register(_old_state([old_done]), _audio_fp(),
                             "test-reel-ramtech-1", "ramtech",
                             "voiceover").get("ok") is True
# 4d. Doosri copy par approval marker missing ho par package poora ho:
#     explicit False wali canonical copy hi jeetti hai (run63 asli jad).
_complete = {k: {"media_url": "https://x/" + k,
                 "upload_status": "uploaded",
                 "remote_verified": True}
             for k in ("teaser", "long", "mp3")}
post_done = {"id": "snap-song-2026-W51",
             "post_id": "snap-song-2026-W51", "channel": "snap",
             "kind": "song_reel", "song_outputs": _complete,
             "package_ready": True, "remote_verified": True}
_r4d = ni.reserve_before_generation(
    _old_state([old_done], posts=[post_done]), dict(SNAP_SEED),
    "snap", SNAP_SEED["id"], "2026-12-21T08:00:00+00:00",
    ttl_seconds=21600)
assert _r4d.get("ok") is True, _r4d

# 5. Existing weekly song blocked/waiting ho aur dispatch lyrics khaali ho:
#    state ke lyrics se requeue + retry nishan (stale skip ke liye).
lines = ["सपनों की राहों पर चलते जाना है", "हर मुश्किल से आगे बढ़ते जाना है",
         "दिल में है उम्मीद की एक छोटी सी लौ", "अंधेरे में भी रोशन होती है वह लौ",
         "गिर कर भी हमने उठना सीखा है", "हर ज़ख़्म से हमने जीना सीखा है",
         "आज की मेहनत कल बनेगी पहचान", "सच्चे मन से पूरी होगी हर शान"]
wid = sf.weekly_song_id()
song = {"id": wid, "post_id": wid, "channel": "snap",
        "kind": "song_master", "generation_kind": "song_reel",
        "reel_kind": "song", "lyrics": "\n".join(lines),
        "lines": lines, "script": "\n".join(lines),
        "generation_status": "blocked", "status": "MAKING",
        "song_wait_status": "QA_FAILED",
        "generation_error": "vocal QA fail", "media_url": "https://x/old.mp4",
        "preview_only": True, "approval_pending": {"status": "pending"}}
st_song = {"posts": [dict(song)], "generation_jobs": [dict(song)]}
rq = nr.ensure_song_reel_job(st_song, {"ENSURE_REEL_JOB": "true"})
assert rq.get("seeded") is True, rq
for item in st_song["posts"] + st_song["generation_jobs"]:
    assert item["generation_status"] == "queued", item
    assert item["generation_error"], item
    assert not item.get("approval_pending"), item
assert nreg._legacy_entry_stale(
    {"generation_jobs": st_song["generation_jobs"],
     "posts": st_song["posts"]},
    {"job_id": wid}) is True

# 6. Manual dispatch: LLM fail + exhausted attempts par bhi fallback lyrics
import dynamic_prompt_engine as dpe  # noqa: E402
_orig_llm = dpe._llm
try:
    def _boom(*a, **k):
        raise RuntimeError("quota down")
    dpe._llm = _boom
    moment = datetime.datetime(
        2026, 12, 21, 13, 0,
        tzinfo=datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    env = {"ENSURE_REEL_JOB": "true", "WEEKLY_QUEUE_ENABLED": "true"}
    st_fb = {"weeklySongBufferAttempts": {sf.weekly_song_id(moment): 3}}
    fb = nr.ensure_weekly_song_buffer(st_fb, env, moment=moment)
    assert fb.get("seeded") is True, fb
    assert len(st_fb["generation_jobs"]) == 1, fb
    job = st_fb["generation_jobs"][0]
    assert job["generation_status"] == "queued"
    # Permanent ilaaj 28 Dec: weekly lyrics 6 line contract
    assert len(job["lines"]) == 6
    assert job.get("lyrics_provider") == "local-original-fallback"
finally:
    dpe._llm = _orig_llm

print("SAB PASS")

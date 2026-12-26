"""Prompt 4 (23 Dec 2026) — Fix 1 (carry-forward freshness) &
Fix 2 (render fallback caption gate) offline regression tests.
"""
import copy
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402
import reel_factory as rf  # noqa: E402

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


NOW = datetime.datetime(2026, 12, 23, 15, 0, tzinfo=datetime.timezone.utc)
_SHA = "a" * 64
_PROV = next(iter(nr._approved_pm()))


def _proof():
    return [{"line_id": 0, "status": "ready", "provider": _PROV[0],
             "model": _PROV[1], "sha256": _SHA, "prompt_sha256": _SHA}]


def _vrev():
    return [{"line_id": 0, "image_sha256": _SHA, "subject_match": True,
             "photorealistic": True, "detail_ok": True,
             "natural_appearance": True, "anatomy_ok": True,
             "text_free": True, "face_status": "not_present"}]


def _ready_item(jid, ch, created_at, **extra):
    d = {
        "id": jid, "channel": ch, "kind": "reel", "generation_kind": "reel",
        "generation_status": "done", "approval_pending": True,
        "package_ready": True, "remote_verified": True,
        "media_url": f"https://example.com/{jid}.mp4",
        "created_at": created_at,
        "photo_proof": _proof(), "visual_reviews": _vrev(),
    }
    d.update(extra)
    return d


def _ready_song(jid, created_at):
    outs = {k: {"upload_status": "uploaded", "remote_verified": True,
                "media_url": f"https://example.com/{jid}-{k}"}
            for k in ("teaser", "long", "mp3")}
    return _ready_item(
        jid, "snap", created_at, kind="song", generation_kind="song_reel",
        reel_kind="song", song_outputs=outs)


def _summary(jobs):
    return {"proof_bundle_required": True, "generation_jobs": jobs}


# ---------- FIX 1: Carry-forward freshness ----------
stale_rt = _ready_item("test-reel-ramtech-20261201", "ramtech",
                       "2026-12-01T10:00:00+00:00")
fresh_rt = _ready_item("test-reel-ramtech-20261222", "ramtech",
                       "2026-12-22T10:00:00+00:00")
snap_ok = _ready_item("snap-now", "snap", "2026-12-23T10:00:00+00:00")
edit_ok = _ready_item("edit-now", "editing", "2026-12-23T10:00:00+00:00")
song_ok = _ready_song("snap-song-2026-W52", "2026-12-23T10:00:00+00:00")

# 1a stale ready item + current fail -> NOT carried, gate fails
st_stale = {"generation_jobs": [stale_rt], "posts": []}
st_stale_copy = copy.deepcopy(st_stale)
jobs_1a = nr._carry_forward_ready_items(
    [snap_ok, edit_ok, song_ok,
     {"id": "rt-fail", "channel": "ramtech", "kind": "reel",
      "generation_status": "blocked", "generation_error": "voice fail"}],
    st_stale, now=NOW)
chk("1a stale ready item NOT carried",
    all(j.get("id") != "test-reel-ramtech-20261201" for j in jobs_1a), jobs_1a)
g_1a = nr.gate_verdict(_summary(jobs_1a))
chk("1a2 gate partial: ramtech STUCK, baaki ready",
    g_1a["verdict"] == "partial_pass"
    and g_1a["packages"]["ramtech"]["status"] == "STUCK"
    and "ramtech" in g_1a["wajah"], g_1a)
chk("1a3 state not mutated", st_stale == st_stale_copy)

# 1b fresh ready item + current queued -> carried, annotation shows "carried: <id>"
st_fresh = {"generation_jobs": [fresh_rt], "posts": []}
st_fresh_copy = copy.deepcopy(st_fresh)
jobs_1b = nr._carry_forward_ready_items(
    [snap_ok, edit_ok, song_ok,
     {"id": "rt-q", "channel": "ramtech", "kind": "reel",
      "generation_status": "queued"}],
    st_fresh, now=NOW)
chk("1b fresh ready item IS carried",
    any(j.get("id") == "test-reel-ramtech-20261222"
        and j.get("carried_forward") is True for j in jobs_1b), jobs_1b)
g_1b = nr.gate_verdict(_summary(jobs_1b))
chk("1b2 gate passes and annotates carried: <id>",
    g_1b["verdict"] == "pass"
    and "carried: test-reel-ramtech-20261222" in g_1b["wajah"], g_1b)
chk("1b3 ready reel test-reel-ramtech-20261222 untouched in state",
    st_fresh == st_fresh_copy)

# 1c fresh carried item + current channel blocked -> ready gina jayega
# (Prompt4 niyam: sirf purana/stale carried gate rokega)
jobs_1c = nr._carry_forward_ready_items(
    [snap_ok, edit_ok, song_ok,
     {"id": "rt-blk", "channel": "ramtech", "kind": "reel",
      "generation_status": "blocked", "generation_error": "render fail"}],
    st_fresh, now=NOW)
g_1c = nr.gate_verdict(_summary(jobs_1c))
chk("1c fresh carried item + blocked row = ready, carried annotation",
    g_1c["verdict"] == "pass"
    and "carried: test-reel-ramtech-20261222" in g_1c["wajah"]
    and "current row blocked/queued" in g_1c["wajah"], g_1c)

# 1d purana item sirf updated_at taaza hone se fresh nahi banta
stale_upd = _ready_item("rt-stale-upd", "ramtech",
                        "2026-12-01T10:00:00+00:00",
                        updated_at="2026-12-23T10:00:00+00:00")
chk("1d updated_at taaza hone se purana item carry nahi",
    nr._item_is_fresh_for_carry(stale_upd, now=NOW) is False)

# ---------- FIX 2: Render fallback caption gate ----------
# 2a caption-dropped fallback -> NOT reviewable with exact wajah
edit_fb_bad = _ready_item(
    "edit-fb-bad", "editing", "2026-12-23T10:00:00+00:00",
    render_fallback="simple concat fallback: filter fail",
    render_fallback_captions_ok=False)
g_2a = nr.gate_verdict(_summary([snap_ok, edit_fb_bad, fresh_rt, song_ok]))
chk("2a caption-dropped fallback rejected with exact wajah",
    g_2a["verdict"] == "partial_pass"
    and g_2a["packages"]["editing"]["status"] == "STUCK"
    and "fallback render: caption gayab" in g_2a["wajah"], g_2a)

# 2b editing fallback with unknown captions_ok (None) -> also fail-closed
edit_fb_none = _ready_item(
    "edit-fb-none", "editing", "2026-12-23T10:00:00+00:00",
    render_fallback="simple concat fallback: filter fail")
g_2b = nr.gate_verdict(_summary([snap_ok, edit_fb_none, fresh_rt, song_ok]))
chk("2b editing fallback without caption proof rejected",
    g_2b["verdict"] == "partial_pass"
    and g_2b["packages"]["editing"]["status"] == "STUCK"
    and "fallback render: caption gayab" in g_2b["wajah"], g_2b)

# 2c caption-preserved fallback -> reviewable WITH fallback mark in annotation
rt_fb_ok = _ready_item(
    "rt-fb-ok", "ramtech", "2026-12-23T10:00:00+00:00",
    render_fallback="simple concat fallback: xfade fail",
    render_fallback_captions_ok=True)
g_2c = nr.gate_verdict(_summary([snap_ok, edit_ok, rt_fb_ok, song_ok]))
chk("2c caption-preserved fallback reviewable with fallback mark",
    g_2c["verdict"] == "pass"
    and "fallback: rt-fb-ok" in g_2c["wajah"], g_2c)

# 2d reel_factory marks _render_simple success too
with open(os.path.join(os.path.dirname(__file__), "..", "reel_factory.py"),
          encoding="utf-8") as fh:
    _rf_src = fh.read()
chk("2d reel_factory sets render_fallback on _render_simple success",
    "simple concat fallback (_render_simple)" in _rf_src
    and '"render_fallback_captions_ok": _render_fallback_captions_ok' in _rf_src)

# 2e ramtech fallback bina caption saboot (None) -> sab channel fail-closed
rt_fb_none = _ready_item(
    "rt-fb-none", "ramtech", "2026-12-23T10:00:00+00:00",
    render_fallback="simple concat fallback: filter fail")
g_2e = nr.gate_verdict(_summary([snap_ok, edit_ok, rt_fb_none, song_ok]))
chk("2e ramtech fallback bina caption saboot rejected",
    g_2e["verdict"] == "partial_pass"
    and g_2e["packages"]["ramtech"]["status"] == "STUCK"
    and "fallback render: caption gayab" in g_2e["wajah"]
    and nr._ready_reviewable_item(rt_fb_none) is False, g_2e)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)

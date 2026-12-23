"""Run #58 blocker 1: Snap legacy signature takkar fresh regen
par bhi — purane job snap-song-2026-W51 (reel) se script takraya.

Jad: stale-skip sirf derivative entry par tha + asal posts copy
status=MAKING par stale kabhi True nahi hota tha + near-duplicate
jaanch mein stale-skip tha hi nahi. Jo gaana kabhi bana/publish
nahi hua, uske lyrics dobara duplicate nahi; done/published/media
wali entry ab bhi poori taakat se rokegi.
Chalao: python3 pipeline/tests/test_run58_legacy_stale_21dec.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj  # noqa: E402
import novelty_integration as ni  # noqa: E402
import novelty_registry as nr  # noqa: E402

LYRICS = "abhi shok ke liye likhta hu kabhi jarurat ban jayegi"
fails = []


def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def _state(old_job, old_post=None):
    cand = nr.candidate(script=LYRICS, hook="gaana", kind="reel")
    return {
        "generation_jobs": [old_job],
        "posts": [old_post] if old_post else [],
        "noveltyLedger": [{
            "channel": "snap", "kind": "reel",
            "job_id": "snap-song-2026-W51",
            "post_id": "snap-song-2026-W51",
            "script_sig": cand["script_sig"],
            "_fp": nr.strip_canon_fp(cand["_fp"]),
        }],
        "noveltyEvents": [], "noveltyReservations": [],
    }


def _gate(state):
    return nr.gate(state, "snap", script=LYRICS, hook="gaana",
                   kind="reel", self_job_id="snap-song-2026-W52",
                   self_post_id="snap-song-2026-W52")


# 1) Asal run58 roop: dono copy blocked, posts status=MAKING,
#    media/approval kahin nahi -> stale, gate pass.
st = _state(
    {"id": "snap-song-2026-W51", "post_id": "snap-song-2026-W51",
     "generation_status": "blocked", "status": "blocked",
     "outputs": ["song_long_yt", "song_teaser_ig"]},
    {"id": "snap-song-2026-W51", "generation_status": "blocked",
     "status": "MAKING"})
chk("1 stale reel entry gate rok nahi", _gate(st).get("ok") is True)

# Run #71: ek copy queued old-week park hai — gate stale-skip.
st_q = _state(
    {"id": "snap-song-2026-W51", "generation_status": "blocked",
     "status": "blocked"},
    {"id": "snap-song-2026-W51", "generation_status": "queued",
     "status": "MAKING"})
chk("1b queued old-week copy gate stale-skip",
    _gate(st_q).get("ok") is True)

# 2) Done/media/READY/package/preview/queued copy -> rok barkarar.
for name, job, post in (
    ("done+media",
     {"id": "snap-song-2026-W51", "generation_status": "done",
      "status": "done", "media_url": "https://x/v.mp4"}, None),
    ("posts READY",
     {"id": "snap-song-2026-W51", "generation_status": "blocked",
      "status": "blocked"},
     {"id": "snap-song-2026-W51", "generation_status": "blocked",
      "status": "READY"}),
    ("reviewable package + media",
     {"id": "snap-song-2026-W51", "generation_status": "blocked",
      "status": "blocked", "media_url": "https://x/v.mp4",
      "package_ready": True, "remote_verified": True,
      "approval_pending": True}, None),
    ("posts copy bina terminal status (post_id se mili)",
     {"id": "snap-song-2026-W51", "post_id": "post-gaana",
      "generation_status": "blocked", "status": "blocked"},
     {"id": "post-gaana"}),
):
    chk("2 rok barkarar: " + name,
        _gate(_state(job, post)).get("ok") is not True)

# Run #75 niyam: purane hafte ka adhura media/package copy stale hai —
# naye content ko nahi rokta (reviewable/done/READY upar hard block hain).
for name, job in (
    ("blocked par media bina preview",
     {"id": "snap-song-2026-W51", "generation_status": "blocked",
      "status": "blocked", "media_url": "https://x/v.mp4"}),
    ("package_ready akela adhura",
     {"id": "snap-song-2026-W51", "generation_status": "blocked",
      "status": "blocked", "package_ready": True}),
):
    chk("2b old-week adhura skip: " + name,
        _gate(_state(job, None)).get("ok") is True)

# 2b) Run #60 stale v2: preview-only aur partial song_outputs
#     adhoori koshish hai (kabhi approval nahi gaya) — ab rok
#     nahi. Poori jaanch test_run60_legacy_stale_21dec.py mein.
for name, job in (
    ("preview_only",
     {"id": "snap-song-2026-W51", "generation_status": "blocked",
      "status": "blocked", "preview_only": True,
      "media_url": "https://x/preview.mp4"}),
    ("partial song_outputs media",
     {"id": "snap-song-2026-W51", "generation_status": "failed",
      "status": "failed",
      "song_outputs": {"long": {"file": "gaana.mp4"}}}),
):
    chk("2b v2 stale pass: " + name,
        _gate(_state(job)).get("ok") is True)

# 3) Near-duplicate doosri jaanch bhi stale entry nahi rokegi;
#    done entry wahan bhi rokegi.
item = {"id": "snap-song-2026-W52", "channel": "snap",
        "kind": "song_master", "generation_kind": "song_reel",
        "reel_kind": "song", "lyrics": LYRICS, "lines": [LYRICS],
        "script": LYRICS, "title": "gaana", "topic": "gaana"}
bag = ni.build_candidate(item, "snap")
chk("3a near-dup stale pass",
    ni.near_duplicate_check(bag, st, "snap").get("allowed") is True)
st_done = _state({"id": "snap-song-2026-W51",
                  "generation_status": "done", "status": "done",
                  "media_url": "https://x/v.mp4"})
chk("3b near-dup done rok",
    ni.near_duplicate_check(bag, st_done, "snap").get("allowed")
    is not True)

# 4) Reserve end-to-end: stale W51 ke baad W52 reserve pass.
st_res = _state(
    {"id": "snap-song-2026-W51", "post_id": "snap-song-2026-W51",
     "generation_status": "blocked", "status": "blocked"},
    {"id": "snap-song-2026-W51", "generation_status": "blocked",
     "status": "MAKING"})
res = ni.reserve_before_generation(
    st_res, dict(item), "snap", "snap-song-2026-W52",
    "2026-12-21T00:00:00+00:00", ttl_seconds=21600)
chk("4 reserve stale ke baad pass", res.get("ok") is True)

# 5) Fresh regen: gaana kind=reel aane par bhi gaana hi rahega,
#    owner lyrics/script nahi mitega, seed gaana shayari nahi
#    banega.
song = {"id": "snap-song-2026-W52", "channel": "snap",
        "generation_kind": "song_reel", "reel_kind": "song",
        "lyrics": LYRICS, "lines": [LYRICS], "script": LYRICS,
        "topic": "gaana", "seed_placeholder": True}
chk("5a song regen True",
    gj._fresh_regen_item(song, "snap", "reel", 1, {}) is True)
chk("5b lyrics barkarar, kind nahi badla",
    song.get("lyrics") == LYRICS and song.get("script") == LYRICS
    and song.get("generation_kind") == "song_reel"
    and song.get("reel_kind") == "song")

print("FAILURES:", len(fails), fails)
sys.exit(1 if fails else 0)

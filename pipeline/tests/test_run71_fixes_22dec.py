"""Run #71 fixes (22 Dec 2026), offline only.

1) Old-week stale/orphan script entry gate + near-duplicate par skip;
   published old-week entry ab bhi block.
2) Rich BGM candidate purani legacy BGM entry se takra kar block nahi;
   same-week legacy BGM ab bhi block.
3) Carry-forward ready song dict approval_pending shape par bhi aata hai;
   bad probe dict nahi aata.
Chalao: PYTHONPATH=pipeline python pipeline/tests/test_run71_fixes_22dec.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio_novelty as an  # noqa: E402
import nightly_run as nr  # noqa: E402
import novelty_registry as nreg  # noqa: E402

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


SCRIPT = "Abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj lafzon mein"


def _state(old_over=None):
    cand = nreg.candidate(script=SCRIPT, kind="reel")
    entry = dict(cand)
    entry.update({"job_id": "snap-song-2026-W51",
                  "post_id": "snap-song-2026-W51",
                  "channel": "snap", "kind": "reel"})
    old = {"id": "snap-song-2026-W51", "post_id": "snap-song-2026-W51",
           "channel": "snap", "kind": "song_master",
           "generation_kind": "song_reel", "reel_kind": "song",
           "generation_status": "queued", "status": "MAKING"}
    if old_over:
        old.update(old_over)
    return {"generation_jobs": [old], "posts": [],
            "noveltyLedger": [entry], "mediaFingerprints": []}


# 1) gate: old-week queued W51 script entry W52 candidate ko na roke
res = nreg.gate(_state(), "snap", script=SCRIPT, kind="reel",
                self_job_id="snap-reels-2026-W52-1")
chk("1 old-week script entry gate skip", res.get("ok") is True, res)

# 1b) published old-week ab bhi block
res = nreg.gate(_state({"published_url": "https://youtube.example/x"}),
                "snap", script=SCRIPT, kind="reel",
                self_job_id="snap-reels-2026-W52-1")
chk("1b published old-week still blocks", res.get("ok") is False, res)


# 2) BGM rich vs legacy
def _fp(bands, levels, n=40):
    toks = [[(i + j * 3) % levels for j in range(bands)]
            for i in range(n)]
    return {"kind": "audio", "version": an.FP_VERSION,
            "duration_sec": round((n - 1) * 0.25 + 0.5, 3),
            "tokens": toks}


def _bgm_state(old_id):
    return {"generation_jobs": [], "posts": [],
            "mediaFingerprints": [
                {"kind": "audio", "job_id": old_id, "channel": "editing",
                 "role": "bgm", "fp": _fp(an.NUM_BANDS, an.QUANT_LEVELS)}]}


rich = _fp(an.NUM_BANDS_V2, an.QUANT_LEVELS_V2)
rich["legacy_tokens"] = _fp(an.NUM_BANDS, an.QUANT_LEVELS)["tokens"]
res = an.check_and_register(_bgm_state("snap-song-2026-W51"), rich,
                            "editing-reels-2026-W52-1", "editing", "bgm")
chk("2 rich bgm vs old-week legacy bgm skip", res.get("ok") is True, res)

res = an.check_and_register(_bgm_state("snap-song-2026-W52"), rich,
                            "editing-reels-2026-W52-1", "editing", "bgm")
chk("2b rich bgm vs same-week legacy bgm still compares",
    res.get("ok") is False, res)


# 3) carry-forward dict shape — hafta IST current (28 Dec 2026 W53
# mein hardcode W52 purana hafta bankar sahi reject hota tha)
import datetime as _dt
_ist = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=5, minutes=30)))
_iso = _ist.isocalendar()
_CUR_WK = f"{int(_iso[0])}-W{int(_iso[1]):02d}"


def _song_state(ap):
    return {"generation_jobs": [{
        "id": f"snap-song-{_CUR_WK}", "channel": "snap",
        "generation_kind": "song_reel", "reel_kind": "song",
        "generation_status": "done", "package_ready": True,
        "remote_verified": True, "approval_pending": ap,
        "media_url": "https://example.com/song.mp4",
        "audio_url": "https://example.com/song.mp3"}], "posts": []}


good = {"status": "pending", "probe_ok": True,
        "remote_verified": True, "package_ready": True}
out = nr._carry_forward_ready_song([], _song_state(good))
chk("3 dict approval_pending carry-forward", len(out) == 1, out)
bad = dict(good, probe_ok=False)
out = nr._carry_forward_ready_song([], _song_state(bad))
chk("3b bad-probe dict no carry-forward", len(out) == 0, out)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)

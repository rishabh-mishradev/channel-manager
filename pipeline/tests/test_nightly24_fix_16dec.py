"""Nightly #24 jad, live haal:
1. Photo bani/upload hui par commit blocked "record returned
   non-ok" — reserve mein self-skip tha, record() ke andar gate
   bina self jaankari chalta tha aur apne hi song record se
   legacy signature match par rok deta tha.
2. Song reserve phir legacy signature — ledger mein pehla
   legacy match derivative (photo) entry tha jiska post_id
   lookup nahi mila, gate wahi break, self entry tak gaya hi nahi.
3. Chotu auth_network_typeerror — redirect "error" compat
   date 2026-12-15 par har fetch TypeError deta hai.
Dusre post ka duplicate ab bhi blocked rehna chahiye."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import novelty_registry as nr
import novelty_integration as ni

LYR = ("Abhi shok ke liye likhta hu Kabhi jarurat ban jayegi "
       "Aaj lafzon mein bayaan karta hoon Kal yehi mohabbat ban jayegi")
NOW = "2026-12-16T12:00:00+00:00"
TITLE = "Gaana — Rishabh ke shabd"


def _state():
    return {"noveltyLedger": [], "noveltyEvents": [],
            "noveltyReservations": [],
            "generation_jobs": [
                {"id": "snap-song-2026-W51", "post_id": "snap-song-2026-W51",
                 "generation_status": "blocked"},
                {"id": "photo-job-1", "post_id": "snap-song-2026-W51",
                 "generation_status": "queued"}],
            "posts": [{"id": "snap-song-2026-W51"}]}


def _item(kind="song_reel", post="snap-song-2026-W51"):
    return {"title": TITLE, "lyrics": LYR, "script": LYR,
            "hook_line": TITLE, "topic": TITLE, "kind": kind,
            "post_id": post, "caption": LYR}


def _kw(kind):
    return {"script": LYR, "visual": "", "audio": "", "hook": TITLE,
            "topic": TITLE, "title": TITLE, "caption": LYR, "cta": "",
            "kind": kind}


def main():
    # Purana song record (uuid creative_id, post_id store nahi tha)
    state = _state()
    r = nr.record(state, "snap", job_id="snap-song-2026-W51",
                  script=LYR, hook=TITLE, topic=TITLE, title=TITLE,
                  caption=LYR, kind="song_reel")
    assert r.get("ok"), r
    state["noveltyLedger"][-1].pop("post_id", None)  # purani entry

    # 1. Photo derivative reserve + commit dono aage jayein
    res = ni.reserve_before_generation(
        state, _item("photo_post"), "snap", "photo-job-1", NOW)
    assert res.get("ok"), res
    commit = ni.commit_after_generation(
        state, res["reservation_id"], res["lease_version"],
        "sha256-" + "a" * 64, NOW, "snap", "photo-job-1",
        res["candidate"], candidate_kwargs=_kw("photo_post"),
        post_id="snap-song-2026-W51")
    assert commit.get("ok"), commit

    # 2. Song retry: ledger mein pehla match photo derivative hai,
    # phir bhi wahi post hai — reserve aage jaye
    res2 = ni.reserve_before_generation(
        state, _item(), "snap", "snap-song-2026-W51", NOW)
    assert res2.get("ok"), res2
    commit2 = ni.commit_after_generation(
        state, res2["reservation_id"], res2["lease_version"],
        "sha256-" + "b" * 64, NOW, "snap", "snap-song-2026-W51",
        res2["candidate"], candidate_kwargs=_kw("song_reel"),
        post_id="snap-song-2026-W51")
    assert commit2.get("ok"), commit2

    # 3. Dusre post ka wahi script ab bhi blocked (reserve + record)
    res3 = ni.reserve_before_generation(
        state, _item(post="post-dusra"), "snap", "job-dusra", NOW)
    assert not res3.get("ok"), res3
    r3 = nr.record(state, "snap", job_id="job-dusra",
                   post_id="post-dusra", script=LYR, hook=TITLE,
                   topic=TITLE, title=TITLE, caption=LYR,
                   kind="song_reel")
    assert not r3.get("ok"), r3

    # 4. Worker redirect manual, error mode kahin nahi
    wsrc = open(os.path.join(os.path.dirname(__file__), "..", "..",
                             "worker", "chotu-worker.js"),
                encoding="utf-8").read()
    assert 'redirect: "error"' not in wsrc
    assert wsrc.count('redirect: "manual"') >= 3
    assert "auth_redirect_" in wsrc

    print("test_nightly24_fix_16dec PASS")


if __name__ == "__main__":
    main()

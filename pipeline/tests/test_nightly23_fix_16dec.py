"""Nightly #23 jad: ledger creative_id random uuid hai, gate
matched_creative_id mein wahi deta tha — same-job retry kabhi
self-match hota hi nahi tha, legacy signature match par blocked.
Test mein wahi asal haal: record() se purana record (uuid
creative_id) + wahi job retry + wahi post ka photo derivative.
Dusre post ka duplicate ab bhi blocked rehna chahiye."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import novelty_registry as nr
import novelty_integration as ni

LYRICS = "Abhi shok ke liye likhta hu Kabhi jarurat ban jayegi"
NOW = "2026-12-16T12:00:00+00:00"


def _state():
    return {"noveltyLedger": [], "noveltyEvents": [],
            "noveltyReservations": [],
            "generation_jobs": [
                {"id": "snap-song-2026-W51", "post_id": "post-gaana",
                 "generation_status": "blocked"}],
            "posts": [{"id": "post-gaana"}]}


def _item(post_id="post-gaana", kind="song_reel"):
    return {"title": "Gaana — Rishabh ke shabd", "lyrics": LYRICS,
            "script": LYRICS, "hook_line": "Gaana", "topic": "gaana",
            "kind": kind, "post_id": post_id}


def main():
    state = _state()
    r = nr.record(state, "snap", job_id="snap-song-2026-W51",
                  script=LYRICS, hook="Gaana", topic="gaana",
                  title="Gaana — Rishabh ke shabd", kind="song_reel")
    assert r.get("ok"), r
    entry = state["noveltyLedger"][-1]
    # Asal live haal: creative_id uuid hai, job_id se alag
    assert entry["creative_id"] != entry["job_id"], entry

    # Wahi job retry aage jaye
    res = ni.reserve_before_generation(
        state, _item(), "snap", "snap-song-2026-W51", NOW)
    assert res.get("ok"), res

    # Wahi post ka photo derivative bhi aage jaye
    res2 = ni.reserve_before_generation(
        state, _item(kind="photo_post"), "snap", "photo-job-1", NOW)
    assert res2.get("ok"), res2

    # Dusre post ka wahi script duplicate ab bhi blocked
    state2 = _state()
    nr.record(state2, "snap", job_id="snap-song-2026-W51",
              script=LYRICS, hook="Gaana", topic="gaana",
              title="Gaana — Rishabh ke shabd", kind="song_reel")
    res3 = ni.reserve_before_generation(
        state2, _item(post_id="post-dusra"), "snap", "job-dusra", NOW)
    assert not res3.get("ok"), res3

    print("test_nightly23_fix_16dec PASS")


if __name__ == "__main__":
    main()

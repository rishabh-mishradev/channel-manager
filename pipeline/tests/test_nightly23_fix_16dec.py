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
import song_factory
import nightly_run
import supabase_sync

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


    # Active same-job reservation retry reconstructs the real candidate
    # (reservation rows intentionally persist fingerprint, not candidate).
    retry_item = _item(post_id="retry-post")
    retry_candidate = ni.build_candidate(retry_item, "snap")
    retry_fp = nr.strip_canon_fp(retry_candidate.get("_fp"))
    retry_state = {
        "noveltyLedger": [], "noveltyEvents": [],
        "noveltyReservations": [{
            "reservation_id": "reservation-retry-1",
            "creative_id": "creative-retry-1",
            "job_id": "retry-job",
            "channel": "snap",
            "status": "RESERVED",
            "created_at": NOW,
            "expires_at": "2026-12-16T18:00:00+00:00",
            "lease_version": 1,
            "candidate_fingerprint": retry_fp,
        }],
        "posts": [], "generation_jobs": [],
    }
    retry = ni.reserve_before_generation(
        retry_state, retry_item, "snap", "retry-job", NOW)
    assert retry.get("ok") and retry.get("already"), retry
    assert isinstance(retry.get("candidate"), dict), retry
    assert retry.get("candidate", {}).get("_fp") == retry_candidate.get("_fp")
    assert retry.get("reservation_id") == "reservation-retry-1"

    changed = dict(retry_item, script=LYRICS + " naya ant")
    changed_retry = ni.reserve_before_generation(
        retry_state, changed, "snap", "retry-job", NOW)
    assert not changed_retry.get("ok"), changed_retry
    assert changed_retry.get("verdict") == "NOVELTY_RESERVED_CONFLICT"

    # Persisted weekly song lyrics outrank fresh workflow ACE_LYRICS.
    # A blocked same-week master is re-queued with its original lyrics.
    week_id = song_factory.weekly_song_id()
    saved_lines = ["रात की हवा में एक नया सवेरा",
                   "खामोशी में दिल ने गीत कहा"]
    saved_record = song_factory.canonical_lyrics_record(
        saved_lines, "रात का सफर")
    saved_id = saved_record["display_lyrics_sha256"]
    original = {
        "id": week_id, "post_id": week_id, "channel": "snap",
        "title": saved_record["title"], "generation_kind": "song_reel",
        "reel_kind": "song", "lyrics_record": saved_record,
        "lyrics_id": saved_id, "lyrics": "\\n".join(saved_lines),
        "lines": list(saved_lines), "script": "\\n".join(saved_lines),
        "generation_status": "blocked", "status": "MAKING",
    }
    song_state = {
        "posts": [dict(original)],
        "generation_jobs": [dict(original)],
    }
    fresh_but_different = "नई धुन के लिए बिल्कुल नए शब्द\\nआज की रात नया गीत"
    seeded = nightly_run.ensure_song_reel_job(
        song_state, {"ENSURE_REEL_JOB": "true",
                     "ACE_LYRICS": fresh_but_different,
                     "SONG_TITLE": "Galat replacement"})
    assert seeded.get("seeded") is True, seeded
    assert seeded.get("id") == week_id, seeded
    for row in song_state["posts"] + song_state["generation_jobs"]:
        assert row["lyrics_id"] == saved_id, row
        assert row["lyrics_record"]["lines"][0]["display_text"] == saved_lines[0]
        assert row["generation_status"] == "queued", row
        assert row["lyrics"] == "\\n".join(saved_lines)

    # Same recovery works for a legacy row that only stored lyric text.
    legacy_state = {
        "posts": [{
            "id": week_id, "title": "रात का सफर", "generation_kind": "song_reel",
            "lyrics": "\\n".join(saved_lines), "generation_status": "blocked",
        }],
        "generation_jobs": [{
            "id": week_id, "post_id": week_id, "title": "रात का सफर",
            "generation_kind": "song_reel", "lyrics": "\\n".join(saved_lines),
            "generation_status": "blocked",
        }],
    }
    legacy_seed = nightly_run.ensure_song_reel_job(
        legacy_state, {"ENSURE_REEL_JOB": "true",
                       "ACE_LYRICS": fresh_but_different})
    assert legacy_seed.get("seeded") is True, legacy_seed
    assert legacy_state["generation_jobs"][0]["lyrics"] == "\\n".join(saved_lines)
    assert isinstance(legacy_state["generation_jobs"][0].get("lyrics_record"), dict)

    # Photo source and rendered lyrics survive persistence and reach READY
    # only when its real remote proof is complete.
    photo_state = {
        "posts": [{"id": "photo-1", "status": "MAKING",
                   "generation_kind": "photo_post"}],
        "generation_jobs": [{"id": "photo-1", "post_id": "photo-1",
                             "generation_kind": "photo_post"}],
    }
    photo_result = {
        "generation_status": "done", "kind": "photo_post",
        "media_url": "https://media.example/photo.jpg",
        "media_sha256": "sha256-" + "a" * 64,
        "media_bytes": 2345, "remote_verified": True,
        "approval_pending": {"status": "pending"},
        "image_route": "cloudflare",
        "photo_caption": "\\n".join(saved_lines),
        "media_note": "photo provider=cloudflare; rendered caption attached",
    }
    supabase_sync.apply_job_result(photo_state, "photo-1", photo_result)
    photo_post = photo_state["posts"][0]
    assert photo_post["status"] == "READY", photo_post
    assert photo_post["image_route"] == "cloudflare", photo_post
    assert photo_post["photo_caption"] == "\\n".join(saved_lines), photo_post
    assert photo_post["media_note"].startswith("photo provider=cloudflare"), photo_post

    # Same photo without SHA/bytes/remote verification must not become READY.
    unproven_state = {
        "posts": [{"id": "photo-2", "status": "MAKING",
                   "generation_kind": "photo_post"}],
        "generation_jobs": [{"id": "photo-2", "post_id": "photo-2",
                             "generation_kind": "photo_post"}],
    }
    supabase_sync.apply_job_result(
        unproven_state, "photo-2", {
            "generation_status": "done", "kind": "photo_post",
            "media_url": "https://media.example/unproven.jpg",
            "image_route": "zhipu", "photo_caption": "unproven",
        })
    assert unproven_state["posts"][0]["status"] != "READY"

    # Browser bundle retains both Approval fields and mirror parity.
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    with open(os.path.join(root, "app.js"), encoding="utf-8") as fh:
        app_js = fh.read()
    with open(os.path.join(root, "deploy", "app.js"), encoding="utf-8") as fh:
        deploy_js = fh.read()
    assert app_js == deploy_js
    assert "Photo caption:" in app_js and "Photo source:" in app_js
    print("same-job resume + weekly lyrics + photo proof PASS")

    print("test_nightly23_fix_16dec PASS")


if __name__ == "__main__":
    main()

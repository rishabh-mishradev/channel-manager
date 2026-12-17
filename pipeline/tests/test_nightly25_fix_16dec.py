"""Nightly #25 jad, live haal:
1. Song generation ke baad commit blocked "record returned non-ok:
   legacy signature match" — ledger mein photo_post derivative entry
   alag post_id se, hook=title/script=lyrics match, self-skip nahi
   laga. Reserve par faisla ho chuka tha, record gate dobara chala.
2. Photo caption par lyrics ki jagah title — app job script khaali,
   lyrics khaali, lines/'|' backend dekhta hi nahi tha.
3. Chotu Groq 120b se jawab aaya par generic — evidence mein
   generation blocked wajah jaati hi nahi thi.
Dusre post ka master duplicate ab bhi blocked rehna chahiye."""
import os
import sys
import tempfile
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import novelty_registry as nr
import novelty_integration as ni
import generation_jobs as gj

LYR_LINES = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
             "Aaj lafzon mein bayaan karta hoon,",
             "Kal yehi mohabbat ban jayegi"]
LYR = "\n".join(LYR_LINES)
NOW = "2026-12-16T12:30:00+00:00"
TITLE = "Gaana — Rishabh ke shabd"


def _kw(kind):
    return {"script": LYR, "visual": "", "audio": "", "hook": TITLE,
            "topic": TITLE, "title": TITLE, "caption": "",
            "cta": "", "kind": kind}



def test_kaggle_primary_hf_backup_diagnostics():
    import kaggle_api
    payload = {
        "lyrics": "[Verse]\\nAbhi shok ke liye likhta hu\\nKabhi jarurat ban jayegi",
        "style": "Hindi sad acoustic ballad",
        "bpm": 84,
        "duration": 60,
        "vocal_language": "hi",
    }
    env = {
        "ACE_ENABLED": "true",
        "ACE_ROUTE": "kaggle",
        "KAGGLE_USERNAME": "testuser",
        "KAGGLE_KEY": "testkey123",
        "HF_TOKEN": "hf_test_backup_token",
    }
    lyric_record = {"status": "approved-lyrics", "lyrics_id": "a" * 64}

    # 17 Dec Rishabh faisla: Kaggle fail par credential-gated HF Spaces
    # backup chalega; official route kabhi nahi, wajah dono ki dikhegi.
    with tempfile.TemporaryDirectory() as td:
        official = Mock(side_effect=AssertionError("HF official called"))
        fallback = Mock(return_value={"status": "error",
                                      "error": "HF Spaces HTTP 500"})
        with patch("song_factory.canonical_lyrics_record",
                   return_value=lyric_record), \
             patch("reel_factory.ace_payload", return_value=payload), \
             patch.object(kaggle_api, "configured", return_value=True), \
             patch.object(kaggle_api, "run_song_job", return_value={
                 "status": "error",
                 "error": "Kaggle API: network error: HTTP Error 403: Forbidden",
             }), \
             patch.dict(gj.ACE_SUBMITTERS, {
                 "official": official, "fallback": fallback,
             }):
            result = gj._run_song(
                {"id": "snap-song-test", "title": TITLE,
                 "lines": LYR_LINES}, td, env)
        assert result["generation_status"] == "blocked", result
        assert "HTTP Error 403" in result["generation_error"], result
        assert result["route"] == "ace-step-kaggle", result
        assert any("HTTP Error 403" in a for a in result["attempts"]), result
        assert official.call_count == 0 and fallback.call_count == 1
        assert "HF Spaces backup" in result["generation_error"], result
        assert os.path.isfile(os.path.join(td, "ace-kaggle-jobs.json"))

    # Legacy auto/unset = Kaggle primary, phir wahi credential-gated backup.
    for safe_env in (
        {"ACE_ENABLED": "true", "HF_TOKEN": "hf_test_backup_token"},
        {"ACE_ENABLED": "true", "ACE_ROUTE": "auto",
         "HF_TOKEN": "hf_test_backup_token"},
    ):
        safe_env.update({"KAGGLE_USERNAME": "testuser",
                         "KAGGLE_KEY": "testkey123"})
        with tempfile.TemporaryDirectory() as td:
            official = Mock(side_effect=AssertionError("HF official called"))
            fallback = Mock(return_value={"status": "error",
                                      "error": "HF Spaces HTTP 500"})
            with patch("song_factory.canonical_lyrics_record",
                       return_value=lyric_record), \
                 patch("reel_factory.ace_payload", return_value=payload), \
                 patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", return_value={
                     "status": "error",
                     "error": "Kaggle API: HTTP Error 403: Forbidden",
                 }), \
                 patch.dict(gj.ACE_SUBMITTERS, {
                     "official": official, "fallback": fallback,
                 }):
                result = gj._run_song(
                    {"id": "snap-song-safe-default", "title": TITLE,
                     "lines": LYR_LINES}, td, safe_env)
            assert result["route"] == "ace-step-kaggle", result
            assert result["generation_status"] == "blocked", result
            assert official.call_count == 0 and fallback.call_count == 1

    # A real quota/queue signal becomes WAITING, not a false failure.
    with tempfile.TemporaryDirectory() as td:
        official = Mock(side_effect=AssertionError("HF official called"))
        fallback = Mock(return_value={"status": "error",
                                      "error": "HF Spaces quota exhausted"})
        with patch("song_factory.canonical_lyrics_record",
                   return_value=lyric_record), \
             patch("reel_factory.ace_payload", return_value=payload), \
             patch.object(kaggle_api, "configured", return_value=True), \
             patch.object(kaggle_api, "run_song_job", return_value={
                 "status": "error",
                 "error": "Kaggle API: HTTP Error 429: quota rate limit",
             }), \
             patch.dict(gj.ACE_SUBMITTERS, {
                 "official": official, "fallback": fallback,
             }):
            result = gj._run_song(
                {"id": "snap-song-test", "title": TITLE,
                 "lines": LYR_LINES}, td, env)
        assert result["generation_status"] == "WAITING_FOR_FREE_GPU", result
        assert "HTTP Error 429" in result["generation_error"], result
        assert official.call_count == 0 and fallback.call_count == 1

    # Missing Kaggle credentials must block with the exact reason; no HF.
    with tempfile.TemporaryDirectory() as td:
        with patch("song_factory.canonical_lyrics_record",
                   return_value=lyric_record), \
             patch("reel_factory.ace_payload", return_value=payload), \
             patch.object(kaggle_api, "configured", return_value=False), \
             patch.object(kaggle_api, "run_song_job",
                          side_effect=AssertionError("Kaggle called")):
            result = gj._run_song(
                {"id": "snap-song-test", "title": TITLE,
                 "lines": LYR_LINES}, td,
                {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle"})
        assert result["generation_status"] == "blocked", result
        assert "KAGGLE_USERNAME/KAGGLE_KEY" in result["generation_error"], result
        assert "HF Spaces backup not configured" in result["generation_error"], result

def main():
    state = {"noveltyLedger": [], "noveltyEvents": [],
             "noveltyReservations": [],
             "generation_jobs": [
                 {"id": "snap-song-2026-W51",
                  "post_id": "snap-song-2026-W51",
                  "generation_status": "queued"},
                 {"id": "mxphoto1", "post_id": "app-gaana-post",
                  "generation_status": "done"}],
             "posts": [{"id": "snap-song-2026-W51"},
                       {"id": "app-gaana-post"}]}

    # Photo derivative entry pehle record ho chuki, alag post_id se
    r = nr.record(state, "snap", job_id="mxphoto1",
                  post_id="app-gaana-post", **_kw("photo_post"))
    assert r.get("ok"), r

    # 1a. Song reserve photo entry par na ruke (derivative master ko
    # block nahi karegi)
    item = {"title": TITLE, "lyrics": LYR, "script": LYR,
            "hook_line": TITLE, "topic": TITLE,
            "generation_kind": "song_reel",
            "kind": "song_master",
            "post_id": "snap-song-2026-W51", "caption": ""}
    res = ni.reserve_before_generation(
        state, item, "snap", "snap-song-2026-W51", NOW)
    assert res.get("ok"), res

    # 1b. Commit record gate dobara na chalaye (reserved faisla)
    commit = ni.commit_after_generation(
        state, res["reservation_id"], res["lease_version"],
        "sha256-" + "c" * 64, NOW, "snap", "snap-song-2026-W51",
        res["candidate"], candidate_kwargs=_kw("reel"),
        post_id="snap-song-2026-W51")
    assert commit.get("ok"), commit

    # 1c. Dusre post ka wahi master ab bhi blocked (reserve+record)
    item2 = dict(item, post_id="post-dusra")
    res2 = ni.reserve_before_generation(
        state, item2, "snap", "job-dusra", NOW)
    assert not res2.get("ok"), res2
    r2 = nr.record(state, "snap", job_id="job-dusra",
                   post_id="post-dusra", **_kw("reel"))
    assert not r2.get("ok"), r2

    # 2. Photo caption lyrics: lines, '|' lyrics, post-script roop
    assert gj._photo_caption_lines(
        {"title": TITLE, "script": "", "lyrics": "",
         "lines": LYR_LINES}) == LYR_LINES
    assert gj._photo_caption_lines(
        {"title": TITLE, "lyrics": " | ".join(LYR_LINES)}) == LYR_LINES
    assert gj._photo_caption_lines(
        {"title": TITLE, "script": LYR,
         "kind": "song_master"}) == LYR_LINES
    assert gj._photo_caption_lines(
        {"title": TITLE, "script": LYR,
         "kind": "photo_post"}) == []
    assert gj._photo_caption_lines(
        {"title": TITLE, "lyrics_record": LYR_LINES}) == LYR_LINES
    assert gj._photo_caption_lines({"title": TITLE}) == []

    # 3. Chotu evidence mein stuck job wajah + worker prompt
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    app = open(os.path.join(root, "app.js"), encoding="utf-8").read()
    assert "stuckJobs" in app and "generation_error" in app
    assert "generationByStatus" in app
    worker = open(os.path.join(root, "worker", "chotu-worker.js"),
                  encoding="utf-8").read()
    assert "stuckJobs" in worker
    assert "generationByStatus" in worker
    assert "generation_error" in worker
    assert "actual job id" in worker

    test_kaggle_primary_hf_backup_diagnostics()
    print("test_nightly25_fix_16dec PASS")


if __name__ == "__main__":
    main()

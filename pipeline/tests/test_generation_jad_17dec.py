"""17 Dec raat generation jad-fix regression tests.

1. Lyric score mazboot ho toh DSP confidence akela gaana na roke;
   galat/khaali gaana phir bhi ruke.
2. MP3 derivative asal bane, probe+sha ke saath.
3. asset_registry PGRST205 = schema_missing, ek baar mein ruk jaye.
4. ASR copy loudnorm/highpass ke saath bane, timing barkarar.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

LINES = ["Abhi shok ke liye likhta hu",
         "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon",
         "Kal yehi mohabbat ban jayegi"]
GOOD = ("abhi shok ke liye likhta hu kabhi jarurat ban jayegi "
        "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
        "ban jayegi").split()
WRONG = "yeh bilkul alag gaana hai jismein kuch aur hi bola gaya hai".split()


def _wav(path, seconds=6):
    # Voiced-jaisi tone: pitch badalti hui sine (pure tone nahi)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"sine=frequency=220:duration={seconds}",
         "-af", "vibrato=f=5:d=0.5,volume=0.5", path],
        check=True, capture_output=True, timeout=60)


def _words(ws):
    return [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35}
            for i, w in enumerate(ws)]


def main():
    import song_vocal_quality as svq
    import generation_jobs as gj
    import asset_registry as ar
    import whisper_captions as wc

    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "gaana.wav")
        _wav(wav)
        report = {"status": "PASS", "rms_dbfs": -18.0, "problems": [],
                  "duration_seconds": 6.0}

        # 1a. Sahi lyrics transcript -> VOCAL_OK chahe DSP
        # confidence 0.75 se kam ho (asal ACE gaana 0.582 tha)
        r = svq.validate_song_vocals(
            wav, expected_lines=LINES, audio_report=dict(report),
            transcriber=lambda p: {"words": _words(GOOD)})
        assert r["lyric_match"]["score"] >= 0.85, r
        assert r["status"] == "VOCAL_OK", r
        print("PASS sahi gaana DSP confidence par nahi ruka",
              round(r["singing_confidence"], 3),
              round(r["lyric_match"]["score"], 2))

        # 1b. Galat gaana phir bhi ruke
        r2 = svq.validate_song_vocals(
            wav, expected_lines=LINES, audio_report=dict(report),
            transcriber=lambda p: {"words": _words(WRONG)})
        assert r2["status"] != "VOCAL_OK", r2
        print("PASS galat gaana ruka", r2["status"])

        # 1c. Khaali transcript ruke
        r3 = svq.validate_song_vocals(
            wav, expected_lines=LINES, audio_report=dict(report),
            transcriber=lambda p: {"words": []})
        assert r3["status"] != "VOCAL_OK", r3
        print("PASS khaali transcript ruka", r3["status"])

        # 2. MP3 derivative asal bane
        mp3 = gj._make_mp3_derivative(wav, td, "snap-song-test")
        assert not mp3.get("error"), mp3
        assert mp3["artifact"].endswith(".mp3")
        assert len(mp3["sha256"]) == 64 and mp3["bytes"] > 0
        assert mp3["duration_sec"] > 0 and mp3["probe"]["ok"]
        print("PASS MP3 derivative", mp3["artifact"], mp3["bytes"])

        # 2b. Missing audio par saaf error, nakli saboot nahi
        bad = gj._make_mp3_derivative(os.path.join(td, "nahi.wav"),
                                      td, "x")
        assert bad.get("error"), bad
        print("PASS MP3 missing audio fail-closed")

        # 4. ASR copy bane (loudnorm/highpass), asal file achhooti
        copy_path, is_temp = wc._halki_copy(wav)
        assert copy_path and is_temp and os.path.getsize(copy_path) > 0
        os.unlink(copy_path)
        print("PASS ASR loudnorm copy bani")

    # 3. asset_registry schema_missing ek baar, pending ginati
    calls = {"n": 0}

    def opener(method, url, headers, body):
        calls["n"] += 1
        return 404, ('{"code":"PGRST205","message":"Could not find '
                     'the table public.asset_registry"}')

    env = {"SUPABASE_URL": "https://example.supabase.co",
           "SUPABASE_SERVICE_ROLE_KEY": "test-key"}
    sha = "sha256-" + "a" * 64
    state = {"assetRegistry": [
        {"asset_id": "asset-" + "a" * 16, "sha": sha,
         "channel": "snap", "job_id": "job-1"},
        {"asset_id": "asset-" + "b" * 16,
         "sha": "sha256-" + "b" * 64,
         "channel": "snap", "job_id": "job-2"}]}
    out = ar.sync_state_remote(state, env=env, opener=opener)
    assert out["status"] == "schema_missing", out
    assert out["pending"] == 2, out
    assert "schema.sql" in out["owner_step"], out
    assert calls["n"] == 1, calls  # 404 dohraya nahi gaya
    print("PASS asset_registry schema_missing ek baar, owner step saaf")

    print("SAB PASS")


if __name__ == "__main__":
    main()

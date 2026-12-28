"""MP3 hole A/B/C fix test (20 Dec 2026)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj  # noqa: E402

SRC = open(os.path.join(os.path.dirname(__file__), "..",
                        "generation_jobs.py"), encoding="utf-8").read()

# A: done package audio_url = naya MP3
assert 'result["audio_url"] = _o["media_url"]' in SRC
# C: dono blocked return MP3 attach karte hain
assert SRC.count('_out["song_outputs"] = {"mp3": _mp3_early}') == 2
# guarantee2-C: deadline WAITING branch bhi audio_file preserved
# rakhta hai — teesri jagah wahi sach hai, ginati 3.
assert SRC.count('_out["audio_file"] = audio_path') == 3

# B: primary WAV upload fail, MP3 preview phir bhi upload
with tempfile.TemporaryDirectory() as tmp:
    wav = os.path.join(tmp, "master.wav")
    mp3 = os.path.join(tmp, "gaana.mp3")
    open(wav, "wb").write(b"RIFF" + b"\0" * 100)
    open(mp3, "wb").write(b"ID3" + b"\0" * 100)
    orig = gj._make_mp3_derivative
    gj._make_mp3_derivative = lambda *a, **k: {"file": mp3}
    try:
        def uploader(path, object_path, bucket=None):
            if path.endswith(".wav"):
                return {"error": "file 50MB bucket limit se badi"}
            return {"url": "https://example.test/" + object_path,
                    "bucket": "media", "object_path": object_path,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(path)}
        result = {"generation_status": "blocked", "file": wav,
                  "audio_file": wav, "generation_error": "vocal wait"}
        out = gj._preview_upload(result, {"id": "song-x"}, "song",
                                 tmp, {}, uploader)
    finally:
        gj._make_mp3_derivative = orig
    assert out["audio_url"].endswith(".mp3"), out
    assert out["preview_only"] is True
    assert out["song_outputs"]["mp3"]["media_url"] == out["audio_url"]

print("SAB PASS")

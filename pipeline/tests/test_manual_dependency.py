import io, json, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm, kaggle_api
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
def read(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()

def _valid_wav(size=20044):
    """Asal fmt/data wala WAV (15 Dec strict jaanch ke baad nakli RIFF
    header audio-ready nahi mana jata). 8kHz mono 8-bit."""
    import struct
    data = size - 44
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 8000, 1, 8)
    return (b"RIFF" + struct.pack("<I", size - 8) + b"WAVE"
            + b"fmt " + struct.pack("<I", 16) + fmt
            + b"data" + struct.pack("<I", data) + b"\x80" * data)

def test_kaggle_notebook_jobs_replaced():
    nb = json.loads(kaggle_api.build_notebook(
        {"id": "t1", "lyrics": "[Verse]\nmera gaana"}))
    srcs = ["".join(c.get("source", [])) for c in nb["cells"]]
    assert any("mera gaana" in s for s in srcs)
    assert any("AUTO-BAND" in s for s in srcs)  # band khud hoga

def test_kaggle_unconfigured_waiting():
    r = kaggle_api.run_song_job({"id": "t"}, "/tmp/x", env={})
    assert r["status"] == "waiting" and "KAGGLE_KEY" in r["error"]

def test_kaggle_extract_audio_ready(tmp_path=None):
    import tempfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("ace_out/manifest.json", json.dumps(
            {"takes": [{"status": "audio-ready"}]}))
        z.writestr("ace_out/take1.wav", _valid_wav())
    out = kaggle_api.extract_audio(buf.getvalue(),
                                   tempfile.mkdtemp())
    assert out["status"] == "audio-ready"
    assert os.path.getsize(out["audio_file"]) > 10000
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("manifest.json", json.dumps(
            {"takes": [{"status": "error"}]}))
    try:
        kaggle_api.extract_audio(bad.getvalue(), tempfile.mkdtemp())
        raise AssertionError("error manifest pass ho gaya")
    except RuntimeError:
        pass

def test_ace_enabled_not_manual_gate():
    s = read("pipeline/generation_jobs.py")
    assert "haath se chalao" not in s
    assert "notebook haath se chalana" not in s
    assert "kaggle_api.run_song_job" in s
    y = read(".github/workflows/nightly.yml")
    assert "KAGGLE_USERNAME" in y and "KAGGLE_KEY" in y

def test_final_ok_app_toggle_date_floor():
    import datetime
    d16, d17 = datetime.date(2026, 12, 16), datetime.date(2026, 12, 17)
    st = {"postingFinalOk": True}
    assert not cm.posting_allowed(today=d16, env={}, state=st)[0]
    assert cm.posting_allowed(today=d17, env={"POSTING_ENABLED":"true"}, state=st)[0]
    assert not cm.posting_allowed(today=d17, env={}, state={})[0]
    assert "togglePostingFinalOk" in read("app.js")
    assert "togglePostingFinalOk" in read("deploy/app.js")

def test_analytics_token_names():
    s = read("pipeline/analytics_api.py")
    assert "_ig_env" in s and "IG_TOKEN_{channel.upper()}" in s
    assert "CSV/manual chalega" not in s
if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)

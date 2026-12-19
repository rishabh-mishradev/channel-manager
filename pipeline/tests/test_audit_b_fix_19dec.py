"""Audit B fix test (19 Dec 2026): vision sach, do taale AND,
local_files/thumbnail, metadata bharna, Chotu origin wajah."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_vision_alive_groq_nahi_ginta():
    src = _read("pipeline/model_preflight.py")
    assert "_vision_providers" in src
    assert '"groq"' not in src.split("_vision_providers = ")[1][:200]


def test_posting_do_taale_and():
    import datetime
    import channel_manifest as cm
    d = datetime.date(2026, 12, 20)
    ok, _ = cm.posting_allowed(today=d, env={"POSTING_ENABLED": "true"},
                               state={"postingFinalOk": False})
    assert ok is False
    ok, _ = cm.posting_allowed(today=d, env={"POSTING_ENABLED": "false"},
                               state={"postingFinalOk": True})
    assert ok is False
    ok, _ = cm.posting_allowed(today=d, env={"POSTING_ENABLED": "true"},
                               state={"postingFinalOk": True})
    assert ok is True


def test_local_files_post_id_thumbnail():
    src = _read("pipeline/nightly_run.py")
    assert 'local_files[_pid] = path' in src
    assert 'local_files[_pid + ":thumbnail"]' in src
    gj = _read("pipeline/generation_jobs.py")
    assert 'post.get("thumbnail_url")' in gj
    assert "growth_pack" in gj and "youtube_pack" in gj


def test_chotu_origin_wajah():
    assert 'error_code: "origin_band"' in _read("worker/chotu-worker.js")
    assert "origin_band" in _read("app.js")
    assert "Smoke test" in _read(
        ".github/workflows/deploy-chotu-worker.yml")


if __name__ == "__main__":
    for _n, _f in sorted(list(globals().items())):
        if _n.startswith("test_") and callable(_f):
            _f()
            print("PASS", _n)
    print("sab pass")

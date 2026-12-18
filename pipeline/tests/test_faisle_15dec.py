"""Current runtime invariants: FrameWala cadence, Kaggle-first song route,
Chotu Worker. Offline assertions; every test is invoked below."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import song_factory

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

def test_framewala_quota():
    assert cm.MANIFEST["channels"]["editing"]["name"] == "FrameWala"
    for ch in ("editing", "ramtech"):
        m = cm.MANIFEST["channels"][ch]
        assert m["distribution"] == "per_platform_separate"
        assert m["weekly"]["reels_per_platform"] == 6
        assert cm.destinations({"channel": ch, "platform": "youtube"})["ok"]
    # 6 Snap shorts + 6 FrameWala + 6 RamTech = 18 short masters.
    # The Instagram song teaser derives from Saturday's long song.
    assert cm.weekly_counts() == {"short_masters": 18, "long_song": 1}
    # posting taala waisa hi band
    assert not cm.posting_allowed("2026-12-15", {"POSTING_ENABLED": "true"})[0]

def test_kaggle_primary_with_configured_hf_backup():
    assert song_factory.SONG_PROVIDER_ORDER == (
        "kaggle", "hf_official", "hf_fallback_spaces")
    assert cm.MANIFEST["quota"]["song"] == ["kaggle"]
    src = open(os.path.join(ROOT, "pipeline/generation_jobs.py"),
               encoding="utf-8").read()
    assert 'or "kaggle").strip().lower()' in src
    assert 'if requested_route == "auto":' in src
    assert 'requested_route = "kaggle"' in src
    assert 'requested_route in ("official", "fallback")' in src
    assert '"hf_official": False' in src
    assert '"hf_fallback_spaces": False' in src
    song = src.split("def _run_song(", 1)[1].split("\ndef _run_image(", 1)[0]
    assert 'ACE_SUBMITTERS["fallback"]' in song
    assert "fallback_allowed" in song and "kaggle_still_running" in song
    # Backup token is explicitly wired; publishing remains disabled.
    nightly = open(os.path.join(ROOT, ".github/workflows/nightly.yml"),
                   encoding="utf-8").read()
    assert 'ACE_ROUTE: "kaggle"' in nightly
    assert "HF_TOKEN: ${{ secrets.HF_TOKEN }}" in nightly
    assert "ACE_MODEL_DATASET_SLUG" in nightly
    manual = open(os.path.join(ROOT, ".github/workflows/ace-song.yml"),
                  encoding="utf-8").read()
    assert 'default: "kaggle"' in manual
    assert 'options: ["kaggle"]' in manual
    assert "HF_TOKEN: ${{ secrets.HF_TOKEN }}" in manual
    assert "fallback-spaces" in manual

def test_chotu_worker():
    w = open(os.path.join(ROOT, "worker/chotu-worker.js"), encoding="utf-8").read()
    assert w.index("Gemini 3.5 Flash-Lite") < w.index("Groq gpt-oss") < w.index("NVIDIA Nemotron")
    assert "verifyOwner" in w and "SUPABASE_URL" in w
    y = open(os.path.join(ROOT, ".github/workflows/deploy-chotu-worker.yml"),
             encoding="utf-8").read()
    assert "wrangler@4 deploy" in y and "secret put" in y
    app = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
    assert "Gemini → Groq → NVIDIA Nemotron" in app
    assert "Authorization" in app


def main():
    test_framewala_quota()
    test_kaggle_primary_with_configured_hf_backup()
    test_chotu_worker()
    print("faisle-15dec: 3/3 PASS")


if __name__ == "__main__":
    main()

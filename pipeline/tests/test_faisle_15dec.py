"""15 Dec faisle: FrameWala, 6/platform alag, Kaggle pehle HF backup,
Chotu Worker. Network bilkul nahi."""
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
    assert cm.weekly_counts() == {"short_masters": 20, "long_song": 1}
    # posting taala waisa hi band
    assert not cm.posting_allowed("2026-12-15", {"POSTING_ENABLED": "true"})[0]

def test_kaggle_pehle_hf_backup():
    assert song_factory.SONG_PROVIDER_ORDER == (
        "kaggle", "hf_official", "hf_fallback_spaces")
    assert cm.MANIFEST["quota"]["song"] == ["kaggle", "hf_zerogpu"]
    src = open(os.path.join(ROOT, "pipeline/generation_jobs.py"),
               encoding="utf-8").read()
    assert src.index("_try_kaggle()") < src.index('order = [n for n in ("official"')

def test_chotu_worker():
    w = open(os.path.join(ROOT, "worker/chotu-worker.js"), encoding="utf-8").read()
    assert w.index("NVIDIA Nemotron") < w.index("Groq gpt-oss") < w.index("Gemini 2.5")
    assert "verifyOwner" in w and "SUPABASE_URL" in w
    y = open(os.path.join(ROOT, ".github/workflows/deploy-chotu-worker.yml"),
             encoding="utf-8").read()
    assert "wrangler@4 deploy" in y and "secret put" in y
    app = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
    assert "NVIDIA Nemotron → Groq → Gemini" in app
    assert "Authorization" in app

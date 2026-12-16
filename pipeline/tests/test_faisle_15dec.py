"""Current runtime invariants: FrameWala cadence, Kaggle-only song route,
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

def test_kaggle_only_until_zero_gpu_reset():
    # Provider preference remains historical metadata only. Runtime
    # hard-disables HF submitters until an explicit owner-approved change.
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
    assert "no HF submitter loop" in src
    # Scheduled and manual workflows cannot spend HF ZeroGPU quota.
    nightly = open(os.path.join(ROOT, ".github/workflows/nightly.yml"),
                   encoding="utf-8").read()
    assert 'ACE_ROUTE: "kaggle"' in nightly
    manual = open(os.path.join(ROOT, ".github/workflows/ace-song.yml"),
                  encoding="utf-8").read()
    assert 'default: "kaggle"' in manual
    assert 'options: ["kaggle"]' in manual
    assert ("HF_TOKEN: " + "${{ secrets.HF_TOKEN }}") not in manual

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


def main():
    test_framewala_quota()
    test_kaggle_only_until_zero_gpu_reset()
    test_chotu_worker()
    print("faisle-15dec: 3/3 PASS")


if __name__ == "__main__":
    main()

"""Run #54 quota bachat test (19 Dec 2026).

Jad: run #53 ne poora din ka Cloudflare quota (10,000 neurons)
kha liya, run #54 dopahar quota par mara -- koi MP4 nahi.
- Photo 768x1344 = 6 tile ~156 neurons; ab 576x1024 = 4 tile
  ~104 neurons (33% bachat, quality route wahi FLUX.2).
- Per-run neuron budget guard (default 4500) cloudflare() ke
  andar -- direct call bhi gina jayega, ek run aadha din quota
  se zyada nahi jalayega, dusra proof run bachega.
- Exact scene repeat cache se, dobara quota nahi.
- ace-song: song job quota WAITING ho toh bhi bana WAV/MP3
  artifact me copy (356 bytes json wali jad dobara nahi).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_neuron_estimate_tile_hisaab():
    assert abs(gen_images.neuron_estimate(768, 1344) - 156.3) < 0.1
    assert abs(gen_images.neuron_estimate(576, 1024) - 104.2) < 0.1
    assert abs(gen_images.neuron_estimate(1024, 576) - 104.2) < 0.1


def test_default_photo_size_chhota():
    import inspect
    sig = inspect.signature(gen_images.cloudflare)
    assert sig.parameters["w"].default == 576
    assert sig.parameters["h"].default == 1024
    assert gen_images._ROUTE_DEFAULTS["cloudflare"] == (576, 1024)
    src = _read("pipeline/generation_jobs.py")
    assert 'validate_dim(item.get("width"), 576' in src
    assert 'validate_dim(item.get("height"), 1024' in src
    assert "w=1024, h=576" in src  # thumbnail bg 4 tile


def test_run_budget_guard():
    gen_images.reset_photo_day_count()
    old = os.environ.get("PHOTO_RUN_NEURON_BUDGET")
    os.environ["PHOTO_RUN_NEURON_BUDGET"] = "500"
    try:
        assert gen_images.run_neuron_budget() == 500
        gen_images._RUN_NEURONS_USED[0] = 450.0
        try:
            gen_images._neuron_budget_check(576, 1024)
            raise AssertionError("budget paar par rukna chahiye tha")
        except RuntimeError as e:
            assert "quota" in str(e).lower()
            assert "WAITING_FOR_FREE_QUOTA" in str(e)
        gen_images._RUN_NEURONS_USED[0] = 0.0
        assert gen_images._neuron_budget_check(576, 1024) > 0
    finally:
        if old is None:
            os.environ.pop("PHOTO_RUN_NEURON_BUDGET", None)
        else:
            os.environ["PHOTO_RUN_NEURON_BUDGET"] = old
        gen_images.reset_photo_day_count()


def test_budget_default_aadha_din():
    old = os.environ.pop("PHOTO_RUN_NEURON_BUDGET", None)
    try:
        # 2 run x 4500 = 9000 < 10000, vision buffer bacha
        assert gen_images.run_neuron_budget() == 4500
        assert gen_images.run_neuron_budget() * 2 < 10000
    finally:
        if old is not None:
            os.environ["PHOTO_RUN_NEURON_BUDGET"] = old


def test_photo_cap_neurons_se_mel():
    old = os.environ.pop("PHOTO_DAY_CAP", None)
    try:
        cap = gen_images.photo_day_cap()
        # cap x per-photo neurons budget ke andar rahe
        assert cap * gen_images.neuron_estimate(576, 1024) <= 4500
    finally:
        if old is not None:
            os.environ["PHOTO_DAY_CAP"] = old


def test_exact_scene_cache():
    src = _read("pipeline/gen_images.py")
    assert "_CF_PROMPT_CACHE" in src
    assert "_cache_key = (prompt, w, h, seed)" in src


def test_ace_quota_haal_me_copy():
    yml = _read(".github/workflows/nightly.yml")
    assert "ace quota haal me copy" in yml
    assert "libmp3lame" in yml
    # WAV artifact ab bhi band (bloat faisla)
    assert "ace-out/**/*.wav" not in yml


if __name__ == "__main__":
    for _name, _fn in sorted(list(globals().items())):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("sab pass")

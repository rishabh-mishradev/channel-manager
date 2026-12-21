"""Run #60 FrameWala visual review missing (21 Dec 2026).

Jad: gemini khaali jawab de raha tha, wajah generic parse-fail
thi, gemini-lite chain mein tha hi nahi, fast parse fail cap kha
kar rescue route tak pahunchne nahi deta tha, mare route har
regen attempt mein phir jalte the, aur producer-fail par bhi
photo 3 baar regen hoti thi (jad vision route tha, photo nahi).

Fix parkh: chain gemini->zhipu->gemini-lite->nvidia->nvidia-glm
->nvidia-nemotron->openrouter-nemotron->openrouter-gemma
->cloudflare; gemini khaali par plain-body retry + saaf
empty/promptFeedback wajah; har parse wajah mein (khaali jawab);
fast (<15s) parse/khaali cap refund; khaali hard-dead,
_visual_dead_routes attempton mein yaad, transient 5xx ko phir
mauka; generation_jobs producer-fail ek retry phir regen band,
negative par 3 regen. Fail-closed barkarar.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj  # noqa: E402
import reel_factory as rf  # noqa: E402
from PIL import Image  # noqa: E402

PASS = {"subject_match": True, "photorealistic": True,
        "detail_ok": True, "natural_appearance": True,
        "anatomy_ok": True, "text_free": True,
        "face_status": "not_present", "reason": "ok"}
ALL_ROUTES = ["gemini", "zhipu-vision", "gemini-lite", "nvidia",
              "nvidia-glm", "nvidia-nemotron",
              "openrouter-nemotron", "openrouter-gemma",
              "cloudflare-vision"]
_ROUTE_FNS = ("_gemini_review_one", "_zhipu_review_one",
              "_nvidia_review_one", "_openrouter_review_one",
              "_cloudflare_vision_review_one")


def _with_fake_routes(verdict_for):
    """verdict_for(route) -> (verdict|None, wajah). Route naam
    fn + model se pehchana jata hai. (calls, restore) wapas."""
    calls = []
    saved = {n: getattr(rf, n) for n in _ROUTE_FNS}
    saved_routes = rf.active_vision_routes
    saved_thumb = rf._vision_thumb

    def make(name):
        def fake(img_b64, line, kind, env, opener, model=None):
            if name == "_gemini_review_one":
                route = "gemini" if model == "gm-main" else "gemini-lite"
            elif name == "_nvidia_review_one":
                route = {"nv1": "nvidia", "nv2": "nvidia-glm",
                         "nv3": "nvidia-nemotron"}[model]
            elif name == "_openrouter_review_one":
                route = ("openrouter-nemotron"
                         if "nemotron" in str(model)
                         else "openrouter-gemma")
            elif name == "_zhipu_review_one":
                route = "zhipu-vision"
            else:
                route = "cloudflare-vision"
            calls.append(route)
            return verdict_for(route)
        return fake

    for n in _ROUTE_FNS:
        setattr(rf, n, make(n))
    rf.active_vision_routes = lambda env=None, **k: list(ALL_ROUTES)
    rf._vision_thumb = lambda img: ("a" * 64, "Zm9v")

    def restore():
        for n, fn in saved.items():
            setattr(rf, n, fn)
        rf.active_vision_routes = saved_routes
        rf._vision_thumb = saved_thumb
    return calls, restore


_ENV = {"GEMINI_MODEL": "gm-main", "GEMINI_LITE_MODEL": "gm-lite",
        "NVIDIA_VISION_MODEL": "nv1",
        "NVIDIA_SECOND_VISION_MODEL": "nv2",
        "NVIDIA_NEMOTRON_VISION_MODEL": "nv3"}


def test_chain_kram_gemini_lite_zhipu_ke_baad():
    # Saare route fast khaali: cap refund + hard-dead se poori
    # chain kram mein chalegi, review phir bhi nahi banega
    # (fail-closed).
    calls, restore = _with_fake_routes(
        lambda r: (None, f"{r} verdict parse/validate fail: "
                         "(khaali jawab)"))
    try:
        review, wajah = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "editing", dict(_ENV), None,
            dead_routes=set(), hard_dead_routes=set())
    finally:
        restore()
    assert calls == ALL_ROUTES, calls
    assert review is None
    assert "(khaali jawab)" in wajah, wajah


def test_fast_parse_refund_rescue_cloudflare_tak():
    def vf(route):
        if route == "cloudflare-vision":
            return dict(PASS), ""
        return None, f"{route} verdict parse/validate fail: bakwaas"
    calls, restore = _with_fake_routes(vf)
    try:
        review, _w = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "editing", dict(_ENV), None,
            dead_routes=set(), hard_dead_routes=set())
    finally:
        restore()
    assert len(calls) == 9, calls
    assert review is not None
    assert review["route"] == "cloudflare-vision", review


def test_slow_parse_cap_refund_nahi():
    # >=15s wala parse fail cap khayega — cap 4 par rukna hai
    # (run51 samay-seema barkarar).
    calls, restore = _with_fake_routes(
        lambda r: (None, f"{r} verdict parse/validate fail: bakwaas"))
    saved_time = rf.time
    tick = [0.0]

    class _FakeTime:
        @staticmethod
        def monotonic():
            tick[0] += 20.0
            return tick[0]
    rf.time = _FakeTime
    try:
        review, wajah = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "editing", dict(_ENV), None,
            dead_routes=set(), hard_dead_routes=set())
    finally:
        rf.time = saved_time
        restore()
    assert len(calls) == 4, calls
    assert review is None and "cap" in wajah, wajah


def _gemini_opener(responses, bodies):
    def opener(req, timeout):
        bodies.append(json.loads(req.data.decode()))
        return responses[min(len(bodies) - 1, len(responses) - 1)]
    return opener


def test_gemini_khaali_plain_body_retry():
    bodies = []
    empty = {"candidates": [{"finishReason": "STOP",
                             "content": {"parts": []}}]}
    good = {"candidates": [{"finishReason": "STOP", "content": {
        "parts": [{"text": json.dumps(PASS)}]}}]}
    verdict, wajah = rf._gemini_review_one(
        "Zm9v", "ek line", "editing",
        {"GEMINI_API_KEY": "test-key"},
        _gemini_opener([empty, good], bodies))
    assert verdict is not None and wajah == "", (verdict, wajah)
    assert len(bodies) == 2, bodies
    # dusri koshish plain body: optional config nahi
    cfg2 = bodies[1]["generation_config"]
    assert "response_mime_type" not in cfg2, cfg2
    assert "thinking_config" not in cfg2, cfg2


def test_gemini_khaali_promptfeedback_wajah_saaf():
    bodies = []
    blocked = {"promptFeedback": {"blockReason": "SAFETY"}}
    verdict, wajah = rf._gemini_review_one(
        "Zm9v", "ek line", "editing",
        {"GEMINI_API_KEY": "test-key"},
        _gemini_opener([blocked, blocked], bodies))
    assert verdict is None
    assert len(bodies) == 2, bodies
    assert "khaali jawab" in wajah, wajah
    assert "empty" in wajah, wajah
    assert "promptFeedback" in wajah and "SAFETY" in wajah, wajah


def test_har_route_parse_wajah_khaali_jawab():
    chat_empty = {"choices": [{"message": {"content": ""}}]}
    env = {"NVIDIA_API_KEY": "k", "ZHIPU_API_KEY": "k",
           "OPENROUTER_API_KEY": "k",
           "CLOUDFLARE_ACCOUNT_ID": "acc",
           "CLOUDFLARE_API_TOKEN": "k"}
    opener = lambda req, timeout: chat_empty  # noqa: E731
    for fn in (rf._nvidia_review_one, rf._zhipu_review_one,
               rf._openrouter_review_one):
        verdict, wajah = fn("Zm9v", "line", "editing", env, opener)
        assert verdict is None, fn
        assert "(khaali jawab)" in wajah, (fn, wajah)
    verdict, wajah = rf._cloudflare_vision_review_one(
        "Zm9v", "line", "editing", env,
        lambda req, timeout: {"success": True,
                              "result": {"response": ""}})
    assert verdict is None
    assert "(khaali jawab)" in wajah, wajah


def test_hard_dead_attempton_mein_yaad_5xx_phir_mauka():
    img = Image.new("RGB", (64, 64), (120, 90, 60))
    job = {"kind": "editing"}
    phase = {"n": 1}

    def vf(route):
        if phase["n"] == 1:
            if route == "gemini":
                return None, "gemini khaali jawab (empty response)"
            return None, f"{route} HTTP 503: down"
        if route == "zhipu-vision":
            return dict(PASS), ""
        return None, f"{route} HTTP 503: down"

    calls, restore = _with_fake_routes(vf)
    try:
        ok = rf.ensure_visual_reviews(
            job, [img], ["ek line"], env=dict(_ENV))
        assert ok is False
        # khaali = hard-dead yaad; 503 transient, yaad nahi
        assert job.get("_visual_dead_routes") == ["gemini"], job
        # regen attempt jaisa reset (generation_jobs yahi karta
        # hai; _visual_dead_routes nahi phenkta)
        job["visual_reviews"] = []
        job["visual_review_error"] = ""
        phase["n"] = 2
        calls.clear()
        ok = rf.ensure_visual_reviews(
            job, [img], ["ek line"], env=dict(_ENV))
    finally:
        restore()
    assert ok is True, job
    # gemini hard-dead skip, zhipu (503 wala) ko phir mauka mila
    assert "gemini" not in calls, calls
    assert calls[0] == "zhipu-vision", calls
    assert job["visual_reviews"][0]["route"] == "zhipu-vision", job


def test_dusri_raay_dusre_provider_se():
    # gemini + gemini-lite dono negative = ek hi provider ki
    # raay; nvidia ki dusri raay phir bhi milegi.
    neg = dict(PASS, subject_match=False, reason="galat")
    def vf(route):
        if route in ("gemini", "gemini-lite"):
            return dict(neg), ""
        if route == "zhipu-vision":
            return None, "ZHIPU_API_KEY env mein nahi"
        return dict(PASS), ""
    calls, restore = _with_fake_routes(vf)
    try:
        review, _w = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "editing", dict(_ENV), None,
            dead_routes=set(), hard_dead_routes=set())
    finally:
        restore()
    assert review is not None and review["subject_match"] is True, review
    assert review["route"] == "nvidia", (calls, review)


def _fake_meta(path, vr_error=""):
    return {"status": "preview-blocked-quality", "file": path,
            "quality": {"ok": False,
                        "reasons": ["line 0: visual review fail"]},
            "visual_reviews": [], "visual_review_error": vr_error,
            "photo_manifest": [], "background_source": "test",
            "duration_sec": 5, "probe": {"ok": True}}


def _run_reel_calls(vr_error):
    calls = []
    with tempfile.TemporaryDirectory() as td:
        mp4 = os.path.join(td, "x.mp4")
        with open(mp4, "wb") as fh:
            fh.write(b"\x00" * 100)
        orig = rf.render_with_meta

        def fake_render(job, lines, out_dir, audio_path=None):
            calls.append(1)
            if vr_error:
                job["visual_review_error"] = vr_error
            return _fake_meta(mp4, vr_error)
        rf.render_with_meta = fake_render
        try:
            item = {"id": "run60-reel", "channel": "editing",
                    "kind": "reel", "reel_kind": "editing",
                    "lines": ["ek line"], "topic": "test"}
            out = gj._run_reel(item, td, {})
        finally:
            rf.render_with_meta = orig
    return calls, out


def test_producer_fail_ek_retry_phir_regen_band():
    calls, out = _run_reel_calls(
        "line 0: gemini khaali jawab (empty response)")
    assert len(calls) == 2, calls
    assert out["generation_status"] == "blocked", out
    assert "regen band" in str(out.get("generation_error") or ""), out


def test_negative_verdict_3_regen():
    calls, out = _run_reel_calls("")
    assert len(calls) == 3, calls
    assert out["generation_status"] == "blocked", out


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_")]
    for n, f in fns:
        f()
        print("PASS", n)

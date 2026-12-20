"""Latest model chain 18 Dec — mock test, live call bilkul nahi."""
import io
import json
import os
import sys
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

import vision_models as vm
import model_preflight as mp

DEAD = ("gemini-2.5-flash", "glm-4v-flash", "nemotron-nano-12b",
        "gemma-3-27b", "qwen2.5-vl", "glm-4.6v-flashx")

# 1. Vision chain kram + mare naam nahi
names = vm.vision_chain_names({})
assert names == [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "glm-4.6v-flash",
    "stepfun-ai/step-5-preview",
    "z-ai/glm-5.3-flash",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
    "@cf/meta/llama-3.2-11b-vision-instruct",
], names
for dead in DEAD:
    assert not any(dead in n for n in names), dead
routes = vm.active_vision_routes({})
assert routes == ["gemini", "gemini-lite", "zhipu-vision", "nvidia",
                  "nvidia-glm", "nvidia-nemotron",
                  "openrouter-nemotron", "openrouter-gemma",
                  "cloudflare-vision"], routes

# 2. OpenRouter cap: 20/min, 50/day
vm.reset_openrouter_budget()
for i in range(20):
    assert vm.openrouter_allow(now=1000.0 + i * 0.1), i
    vm.openrouter_record(now=1000.0 + i * 0.1)
assert not vm.openrouter_allow(now=1002.0), "21vi call minute cap par ruke"
vm.reset_openrouter_budget()
for i in range(50):
    vm.openrouter_record(now=2000.0 + i * 61)
assert not vm.openrouter_allow(now=2000.0 + 50 * 61), "51vi call day cap par ruke"
vm.reset_openrouter_budget()

# 3. Error vyavhaar registry: 402 session band, 404 invalid, 429 backoff
vm.reset_route_registry()
assert vm.mark_route_error("openrouter", "x:free", 402) == "session_disabled"
assert vm.route_blocked("openrouter", "x:free")
assert vm.mark_route_error("gemini", "mara-model", 404) == "invalid_model"
assert vm.route_blocked("gemini", "mara-model")
assert not vm.route_blocked("gemini", "gemini-3.5-flash-lite")
assert vm.mark_route_error("zhipu", "glm-4.6v-flash", 429) == "backoff_retry"
vm.reset_route_registry()

# 4. Preflight: 402 par retry nahi, ek hi call
mp.reset_live_call_budget()
calls = []


def opener_402(req, timeout=None):
    calls.append(req.full_url)
    raise urllib.error.HTTPError(req.full_url, 402, "balance", {},
                                 io.BytesIO(b'{"error":"balance"}'))


assert mp.live_probe_result(
    "openrouter", "nvidia/nemotron-3.5-super-vl:free",
    {"OPENROUTER_API_KEY": "nakli"}, opener=opener_402) is None
assert len(calls) == 1, calls

# 5. Preflight: Zhipu pehla endpoint 429, dusra endpoint safal
mp.reset_live_call_budget()
urls = []
verdict = {"choices": [{"message": {"content": json.dumps({
    "subject_match": True, "photorealistic": True, "detail_ok": True,
    "natural_appearance": True, "anatomy_ok": True,
    "text_free": True, "face_status": "uncropped",
    "reason": "ok"})}}]}


def opener_zhipu(req, timeout=None):
    urls.append(req.full_url)
    if "api.z.ai" in req.full_url:
        raise urllib.error.HTTPError(req.full_url, 429, "balance", {},
                                     io.BytesIO(b'{"error":"1113"}'))
    return json.dumps(verdict).encode()


live = mp.live_probe_result("zhipu", "glm-4.6v-flash",
                            {"ZHIPU_API_KEY": "nakli"},
                            opener=opener_zhipu)
assert live and live["status"] == "alive", live
assert any("open.bigmodel.cn" in u for u in urls), urls

# 6. Text chain: Gemini primary, Groq tukde + hadd
import dynamic_prompt_engine as dpe
assert dpe.TEXT_CHAIN[0] == "gemini"
chunks = dpe.chunk_prompt("shabd " * 20000, max_tokens=7000)
assert len(chunks) > 1
for c in chunks:
    assert dpe.estimate_tokens(c) <= 7000
assert "".join(chunks).replace(" ", "") == ("shabd" * 20000)

# 7. Photo: Schnell fallback naam + din cap, Pollinations quality nahi
import gen_images as gi
assert gi.CF_FALLBACK_MODEL == "flux-1-schnell"
assert "pollinations" not in gi.PHOTO_QUALITY_ROUTES
# Run #54: cap neuron budget se bandha hai (36 x ~104 <= 4500)
assert gi.photo_day_cap() * gi.neuron_estimate(576, 1024) <= gi.run_neuron_budget()
gi.reset_photo_day_count()
for _ in range(gi.photo_day_cap()):
    assert gi.photo_allow()
    gi.photo_record()
assert not gi.photo_allow(), "cap ke baad photo ruke"
gi.reset_photo_day_count()

# 8. Voice: edge-tts pin + Kokoro fallback maujood
req = open(os.path.join(ROOT, "requirements-render.txt"),
           encoding="utf-8").read()
assert "edge-tts>=7.3.1" in req or "edge-tts==7." in req
import reel_factory as rf
assert hasattr(rf, "_kokoro_voice_fallback")

# 9. Whisper din cap
import whisper_captions as wc
assert wc.WHISPER_DAY_CAP == 100

# 10. Worker Chotu: Gemini primary label sahi, purana naam nahi
worker = open(os.path.join(ROOT, "worker", "chotu-worker.js"),
              encoding="utf-8").read()
assert "Gemini 2.5" not in worker
assert worker.index("Gemini 3.5 Flash-Lite") < worker.index(
    "Groq gpt-oss-120b")

# 11. Posting taala
for wf in ("nightly.yml",):
    text = open(os.path.join(ROOT, ".github", "workflows", wf),
                encoding="utf-8").read()
    assert 'POSTING_ENABLED: "false"' in text
    assert 'POSTING_ENABLED: "true"' not in text

print("latest-model-chain 18dec: sab pass")

# 12. Preflight gate: vision mare toh bhi chakkar ruke nahi
# (media bane, Approval gate fail-closed rahe) — main() exit 0
# par wajah saaf, model-preflight.json likha jaye.
import tempfile
_old_cwd = os.getcwd()
with tempfile.TemporaryDirectory() as td:
    os.chdir(td)
    try:
        rc = mp.main()
    finally:
        os.chdir(_old_cwd)
    assert rc == 0, rc
    assert os.path.isfile(os.path.join(td, "model-preflight.json"))

# 13. Gaana jaanch: ACE float WAV (pcm_f32le) asal gaana hai,
# codec allowlist par fail na ho; wajah chhupe nahi.
import subprocess
with tempfile.TemporaryDirectory() as td:
    wav = os.path.join(td, "ace.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=35", "-ac", "2", "-ar",
         "44100", "-c:a", "pcm_f32le", wav], check=True)
    from song_audio_quality import inspect_song_audio
    rep = inspect_song_audio(wav)
    assert rep["ok"] is True, rep
    assert rep["codec"] == "pcm_f32le", rep
print("jad-fix 18dec: sab pass")

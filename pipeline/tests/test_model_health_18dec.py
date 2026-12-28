"""Model health check (18 Dec 2026): naam fetch, har route
asal call, zinda/mara + wajah — run se pehle pata chale."""
import io
import json
import os
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import model_health as mh  # noqa: E402


class _Resp:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode()

    def read(self, n=-1):
        return self._raw


def _opener_factory(lists):
    def opener(req, timeout=None):
        url = req.full_url
        for frag, payload in lists.items():
            if frag in url:
                if isinstance(payload, Exception):
                    raise payload
                return _Resp(payload)
        raise AssertionError("anjaan url " + url)
    return opener


ENV = {"GEMINI_API_KEY": "g", "NVIDIA_API_KEY": "nvapi-x",
       "GROQ_API_KEY": "gr", "OPENROUTER_API_KEY": "or",
       "ZHIPU_API_KEY": "z", "CLOUDFLARE_ACCOUNT_ID": "acc",
       "CLOUDFLARE_API_TOKEN": "tok"}

LISTS = {
    "generativelanguage": {"models": [
        {"name": "models/gemini-3.5-flash-lite"}]},
    "integrate.api.nvidia": {"data": [
        {"id": "stepfun-ai/step-5-preview"},
        {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b"}]},
    "api.groq.com/openai/v1/models": {"data": [
        {"id": "openai/gpt-oss-120b"},
        {"id": "openai/gpt-oss-20b"},
        {"id": "whisper-large-v3-turbo"}]},
    "api.groq.com/openai/v1/chat": {"choices": [
        {"message": {"content": "pong"}}]},
    "openrouter.ai/api/v1/models": {"data": [
        {"id": "nvidia/nemotron-3.5-super-vl:free"}]},
    "api.z.ai": {"data": [{"id": "glm-4.6v-flash"}]},
    "api.cloudflare.com": {"result": [
        {"name": "@cf/meta/llama-3.2-11b-vision-instruct"},
        {"name": "@cf/black-forest-labs/flux-2-klein-4b"}]},
}


class HealthTest(unittest.TestCase):
    def test_list_fetch_naam_ok_missing(self):
        report = mh.health_report(ENV, opener=_opener_factory(LISTS),
                                  probe=lambda p, m, e: None,
                                  live=False)
        by = {(r["provider"], r["model"]): r["list"]
              for r in report["models"]}
        self.assertEqual(
            by[("gemini", "gemini-3.5-flash-lite")], "ok")
        self.assertEqual(by[("gemini", "gemini-3.8-flash")],
                         "missing")
        self.assertEqual(
            by[("nvidia", "stepfun-ai/step-5-preview")], "ok")
        self.assertEqual(by[("nvidia", "z-ai/glm-5.3-flash")],
                         "missing")
        self.assertEqual(
            by[("openrouter",
                "nvidia/nemotron-3.5-super-vl:free")], "ok")
        self.assertEqual(
            by[("cloudflare",
                "@cf/black-forest-labs/flux-2-klein-4b")], "ok")

    def test_key_na_ho_toh_wajah(self):
        names, wajah = mh.fetch_model_names("gemini", {})
        self.assertIsNone(names)
        self.assertIn("GEMINI_API_KEY", wajah)

    def test_list_http_fail_wajah_body(self):
        err = urllib.error.HTTPError(
            "u", 401, "no", {}, io.BytesIO(b'{"error":"bad key"}'))
        names, wajah = mh.fetch_model_names(
            "nvidia", ENV,
            opener=_opener_factory(
                {"integrate.api.nvidia": err}))
        self.assertIsNone(names)
        self.assertIn("401", wajah)
        self.assertIn("bad key", wajah)

    def test_har_route_live_pehle_zinda_par_ruke_nahi(self):
        calls = []

        def probe(provider, model, env):
            calls.append((provider, model))
            if provider == "gemini":
                return {"status": "alive", "http": 200}
            print(f"vision-preflight route={provider} "
                  f"model={model} attempt=1 http=429 "
                  f"status=dead wajah=rate limited")
            return None

        report = mh.health_report(
            ENV, opener=_opener_factory(LISTS), probe=probe)
        # Gemini zinda hone ke baad bhi baaki sab parkhe gaye.
        self.assertEqual(len(calls), len(mh.vision_routes(ENV)))
        self.assertTrue(report["vision_alive"])
        dead = [r for r in report["live"]
                if r["live"] == "dead" and r["provider"] != "groq"]
        self.assertTrue(dead)
        for r in dead:
            self.assertIn("rate limited", r["wajah"])
            self.assertEqual(r["http"], 429)  # run89: http int canonical

    def test_sab_mare_toh_vision_alive_false(self):
        def probe(provider, model, env):
            print(f"vision-preflight route={provider} "
                  f"model={model} attempt=1 http=missing "
                  f"status=dead wajah=key nahi")
            return None

        report = mh.health_report(
            {}, opener=_opener_factory(LISTS), probe=probe)
        self.assertFalse(report["vision_alive"])
        self.assertEqual(report["alive_routes"], [])

    def test_groq_live(self):
        row = mh.groq_live_check(
            ENV, opener=_opener_factory(LISTS))
        self.assertEqual(row["live"], "alive")
        row = mh.groq_live_check({})
        self.assertEqual(row["live"], "dead")
        self.assertIn("GROQ_API_KEY", row["wajah"])

    def test_secret_value_kabhi_nahi(self):
        env = dict(ENV, GEMINI_API_KEY="SECRETVALUE123")
        report = mh.health_report(
            env, opener=_opener_factory(LISTS),
            probe=lambda p, m, e: None)
        self.assertNotIn("SECRETVALUE123", json.dumps(report))


if __name__ == "__main__":
    unittest.main()

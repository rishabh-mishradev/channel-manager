import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
import itertools
import json
import os
import subprocess
import sys
import types
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import dynamic_prompt_engine as dpe


class FakeResponse:
    def __init__(self, data):
        self.data = data if isinstance(data, bytes) else data.encode()
        self._pos = 0

    def read(self, n=-1):
        if n == -1:
            return self.data
        chunk = self.data[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _all_hashes(channel, topic, hook_line=None):
    blocks = dpe.BLOCKS[channel]
    keys = list(blocks.keys())
    b = dpe.BRAND_BIBLE[channel]
    hashes = []
    for values in itertools.product(*[blocks[k] for k in keys]):
        combo = dict(zip(keys, values))
        prompt = dpe._make_prompt(channel, topic, combo, hook_line, b)
        hashes.append(dpe._hash(prompt))
    return hashes


def _install_fake_brand_bible(data):
    """Create a fake brand_bible module in sys.modules."""
    fake_module = types.ModuleType("brand_bible")
    fake_module.load_bible = lambda: data
    sys.modules["brand_bible"] = fake_module


def _remove_fake_brand_bible():
    sys.modules.pop("brand_bible", None)


class TestLocalGenerate(unittest.TestCase):
    def test_local_generate_basic(self):
        out = dpe.local_generate("snap", "mohabbat", seed=1)
        self.assertEqual(out["channel"], "snap")
        self.assertEqual(out["topic"], "mohabbat")
        self.assertIn("Topic: mohabbat", out["prompt"])
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("combo", out)
        self.assertIn("hash", out)
        self.assertIsInstance(out["repeat_90d"], bool)

    def test_channel_case_insensitive(self):
        out = dpe.local_generate("Snap", "mohabbat", seed=1)
        self.assertEqual(out["channel"], "snap")
        out2 = dpe.local_generate("  SNAP  ", "mohabbat", seed=1)
        self.assertEqual(out2["channel"], "snap")

    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            dpe.local_generate("invalid", "topic")

    def test_topic_secret_scrubbed(self):
        out = dpe.local_generate("snap", "mera number 9876543210 hai", seed=1)
        self.assertNotIn("9876543210", out["prompt"])
        self.assertNotIn("9876543210", out["topic"])
        self.assertIn("[REDACTED]", out["prompt"])

    def test_hook_secret_scrubbed(self):
        hook = {"hook_line": "call sk-abc123def456ghi789 now", "hook_id": "1"}
        out = dpe.local_generate("snap", "topic", seed=1, hook=hook)
        self.assertNotIn("sk-abc123def456ghi789", out["prompt"])
        self.assertNotIn("sk-abc123def456ghi789", out.get("hook_line", ""))
        self.assertIn("[REDACTED]", out["prompt"])

    def test_forbidden_list_copy(self):
        out1 = dpe.local_generate("snap", "topic", seed=1)
        out1["forbidden"].append("NEW_FORBIDDEN")
        out2 = dpe.local_generate("snap", "topic", seed=1)
        self.assertNotIn("NEW_FORBIDDEN", out2["forbidden"])
        self.assertNotIn("NEW_FORBIDDEN", dpe.BRAND_BIBLE["snap"]["forbidden"])

    def test_zero_width_char_normalized(self):
        h1 = dpe._hash("cafe\u200B")
        h2 = dpe._hash("cafe")
        self.assertEqual(h1, h2)
        h3 = dpe._hash("cafe\uFEFF")
        self.assertEqual(h3, h2)

    def test_unicode_composed_decomposed(self):
        h1 = dpe._hash("cafe\u0301")
        h2 = dpe._hash("café")
        self.assertEqual(h1, h2)

    def test_bidi_control_normalized(self):
        for ch in "\u202A\u202B\u202C\u202D\u202E\u2066\u2067\u2068\u2069":
            h1 = dpe._hash("test" + ch)
            h2 = dpe._hash("test")
            self.assertEqual(h1, h2)

    def test_history_case_insensitive(self):
        out = dpe.local_generate("snap", "topic", seed=1)
        h = out["hash"].upper()
        out2 = dpe.local_generate("snap", "topic", seed=1, history=[h])
        self.assertTrue(out2["repeat_90d"])

    def test_history_whitespace_trim(self):
        out = dpe.local_generate("snap", "topic", seed=1)
        h = "  " + out["hash"] + "  "
        out2 = dpe.local_generate("snap", "topic", seed=1, history=[h])
        self.assertTrue(out2["repeat_90d"])

    def test_history_cap(self):
        big_history = [f"hash{i}" for i in range(150000)]
        hist = dpe._normalize_history(big_history)
        self.assertLessEqual(len(hist), dpe._MAX_HISTORY)

    def test_blocks_empty(self):
        original = dpe.BLOCKS["snap"]
        dpe.BLOCKS["snap"] = {}
        try:
            with self.assertRaises(ValueError):
                dpe.local_generate("snap", "topic", seed=1)
        finally:
            dpe.BLOCKS["snap"] = original

    def test_blocks_empty_list(self):
        original = dpe.BLOCKS["snap"]
        dpe.BLOCKS["snap"] = {"hook": [], "mood": ["x"], "camera": ["y"]}
        try:
            with self.assertRaises(ValueError):
                dpe.local_generate("snap", "topic", seed=1)
        finally:
            dpe.BLOCKS["snap"] = original


class TestAnalyticsWeight(unittest.TestCase):
    def test_analytics_weight_missing_views(self):
        analytics = [
            {"views": None, "shares": 100, "saves": 100, "title": "no views"},
            {"views": 10, "shares": 1, "saves": 0, "title": "low views"},
        ]
        note = dpe.analytics_weight(analytics)
        self.assertIn("low views", note)
        self.assertNotIn("no views", note)

    def test_analytics_title_secret_scrubbed(self):
        analytics = [
            {"views": 100, "shares": 5, "saves": 2,
             "title": "call 9876543210 nvapi-abc123def456"},
        ]
        note = dpe.analytics_weight(analytics)
        self.assertNotIn("9876543210", note)
        self.assertNotIn("nvapi-abc123def456", note)
        self.assertIn("[REDACTED]", note)

    def test_analytics_cap(self):
        big = [{"views": i, "shares": 0, "saves": 0, "title": f"t{i}"}
               for i in range(150000)]
        ana = dpe._safe_analytics(big)
        self.assertLessEqual(len(ana), dpe._MAX_ANALYTICS)

    def test_metric_string_rejection(self):
        for bad in ["1_000", "nan", "inf", "1e999"]:
            with self.assertRaises(ValueError):
                dpe._metric(bad, "views")

    def test_metric_negative(self):
        self.assertEqual(dpe._metric(-5, "views"), 0.0)

    def test_metric_bool_rejected(self):
        with self.assertRaises(TypeError):
            dpe._metric(True, "views")


class TestBrandBible(unittest.TestCase):
    def setUp(self):
        self._original_module = sys.modules.get("brand_bible")

    def tearDown(self):
        if self._original_module is not None:
            sys.modules["brand_bible"] = self._original_module
        else:
            sys.modules.pop("brand_bible", None)

    def test_fallback_deep_copy(self):
        result = dpe._build_brand_bible()
        result["snap"]["forbidden"].append("NEW")
        self.assertNotIn("NEW", dpe._FALLBACK_BRAND_BIBLE["snap"]["forbidden"])
        result["snap"]["tone"] = "changed"
        self.assertNotEqual("changed", dpe._FALLBACK_BRAND_BIBLE["snap"]["tone"])

    def test_brand_bible_empty_values_rejected(self):
        fake_channels = {
            "bad": {"tone": "", "visual": "x", "cta": "y", "forbidden": []},
            "good": {"tone": "t", "visual": "v", "cta": "c", "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)
        self.assertIn("good", result)

    def test_brand_bible_secret_rejected(self):
        fake_channels = {
            "bad": {"tone": "sk-abc123def456ghi789", "visual": "v",
                    "cta": "c", "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)

    def test_brand_bible_control_chars_rejected(self):
        fake_channels = {
            "bad": {"tone": "t\n", "visual": "v", "cta": "c",
                    "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)

    def test_brand_bible_long_string_rejected(self):
        fake_channels = {
            "bad": {"tone": "x" * 5000, "visual": "v", "cta": "c",
                    "forbidden": ["f"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        self.assertNotIn("bad", result)

    def test_brand_bible_forbidden_copy(self):
        fake_channels = {
            "good": {"tone": "t", "visual": "v", "cta": "c",
                     "forbidden": ["f1", "f2"]},
        }
        _install_fake_brand_bible({"channels": fake_channels})
        result = dpe._build_brand_bible()
        result["good"]["forbidden"].append("NEW")
        self.assertNotIn("NEW", fake_channels["good"]["forbidden"])


class TestGenerate(unittest.TestCase):
    def test_generate_no_llm(self):
        out = dpe.generate("snap", "mohabbat", use_llm=False)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertNotIn("script", out)

    def test_generate_with_llm_success(self):
        _script = ("Exam kal hai, syllabus aaj khula hai\n"
                   "Notes dost ke, neend meri gayab hai\n"
                   "Padhai kam, confidence full hai\n"
                   "Tumhare saath bhi hua hai?")
        with patch.object(dpe, "_llm",
                          return_value=("groq", _script)):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "groq")
        self.assertIn("script", out)
        self.assertEqual(out["script"], _script)

    def test_generate_llm_failure_fallback(self):
        with patch.object(dpe, "_llm",
                          side_effect=RuntimeError("network fail")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("network fail", out["llm_error"])

    def test_generate_empty_llm_script_fallback(self):
        with patch.object(dpe, "_llm", return_value=("groq", "   ")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("script invalid", out["llm_error"])

    def test_generate_forbidden_llm_script_rejected(self):
        with patch.object(dpe, "_llm",
                          return_value=("groq", "painting style use karo")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("forbidden", out["llm_error"])

    def test_generate_long_llm_script_rejected(self):
        long_script = "x" * 30000
        with patch.object(dpe, "_llm", return_value=("groq", long_script)):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("llm_error", out)
        self.assertIn("script invalid", out["llm_error"])

    def test_generate_llm_script_secret_scrubbed(self):
        with patch.object(dpe, "_llm", return_value=("groq",
                          "Exam kal hai, syllabus aaj khula hai\n"
                          "Call karo 9876543210 par abhi\n"
                          "Padhai kam, confidence full hai\n"
                          "Tumhare saath bhi hua hai?")):
            out = dpe.generate("snap", "mohabbat", use_llm=True)
        self.assertNotIn("9876543210", out.get("script", ""))
        self.assertIn("[REDACTED]", out.get("script", ""))

    def test_dedupe_warning_truthful(self):
        hashes = _all_hashes("snap", "topic")
        out = dpe.generate("snap", "topic", history=hashes, use_llm=False,
                           max_attempts=1)
        self.assertTrue(out["repeat_90d"])
        self.assertIn("warning", out)
        self.assertNotIn("saare combo", out["warning"])
        self.assertIn("max_attempts", out["warning"])

    def test_dedupe_repeat_90d_true(self):
        hashes = _all_hashes("snap", "topic")
        out = dpe.generate("snap", "topic", history=hashes, use_llm=False,
                           max_attempts=1)
        self.assertTrue(out["repeat_90d"])

    def test_dedupe_finds_unseen_combo(self):
        hashes = _all_hashes("snap", "topic")[:-1]
        out = dpe.generate("snap", "topic", history=hashes, use_llm=False,
                           max_attempts=2)
        self.assertFalse(out["repeat_90d"])
        self.assertNotIn("warning", out)

    def test_max_attempts_validation(self):
        with self.assertRaises(ValueError):
            dpe.generate("snap", "topic", use_llm=False, max_attempts=0)
        with self.assertRaises(ValueError):
            dpe.generate("snap", "topic", use_llm=False, max_attempts=201)
        with self.assertRaises(TypeError):
            dpe.generate("snap", "topic", use_llm=False, max_attempts="abc")

    def test_use_llm_type_validation(self):
        with self.assertRaises(TypeError):
            dpe.generate("snap", "topic", use_llm="yes")


class TestLLM(unittest.TestCase):
    def test_llm_prompt_validation(self):
        with self.assertRaises(TypeError):
            dpe._llm(123)
        with self.assertRaises(ValueError):
            dpe._llm("   ")
        with self.assertRaises(ValueError):
            dpe._llm("x" * 20001)

    def test_llm_prompt_secret_scrubbed(self):
        captured = {}

        def fake_openai(url, key, model, prompt):
            captured["prompt"] = prompt
            return "script"

        original = dpe._openai_chat
        dpe._openai_chat = fake_openai
        os.environ["GROQ_API_KEY"] = "test-key"
        try:
            dpe._llm("call 9876543210 please")
            self.assertNotIn("9876543210", captured["prompt"])
            self.assertIn("[REDACTED]", captured["prompt"])
        finally:
            dpe._openai_chat = original
            del os.environ["GROQ_API_KEY"]

    def test_llm_fallback_order(self):
        os.environ["GROQ_API_KEY"] = "test-groq"
        os.environ["GEMINI_API_KEY"] = "test-gemini"
        os.environ["NVIDIA_API_KEY"] = "test-nvidia"

        original_openai = dpe._openai_chat
        original_gemini = dpe._gemini_generate

        calls = []

        # 18 Dec kram: Gemini -> Groq -> NVIDIA; Gemini fail, Groq jawab
        def fake_openai(url, key, model, prompt):
            calls.append(("openai", url))
            return "groq script"

        def fake_gemini(prompt, model_override=None):
            calls.append(("gemini",))
            raise RuntimeError("gemini fail")

        dpe._openai_chat = fake_openai
        dpe._gemini_generate = fake_gemini

        try:
            src, text = dpe._llm("test prompt")
            self.assertEqual(src, "groq")
            self.assertEqual(text, "groq script")
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][0], "gemini")
            self.assertIn("groq", calls[1][1])
        finally:
            dpe._openai_chat = original_openai
            dpe._gemini_generate = original_gemini
            del os.environ["GROQ_API_KEY"]
            del os.environ["GEMINI_API_KEY"]
            del os.environ["NVIDIA_API_KEY"]

    def test_llm_fallback_gemini_last(self):
        os.environ["GROQ_API_KEY"] = "test-groq"
        os.environ["GEMINI_API_KEY"] = "test-gemini"
        os.environ["NVIDIA_API_KEY"] = "test-nvidia"

        original_openai = dpe._openai_chat
        original_gemini = dpe._gemini_generate

        calls = []

        def fake_openai(url, key, model, prompt):
            calls.append(("openai", url))
            raise RuntimeError("fail")

        _gem_calls = {"n": 0}
        def fake_gemini(prompt, model_override=None):
            calls.append(("gemini",))
            _gem_calls["n"] += 1
            if _gem_calls["n"] == 1:
                raise RuntimeError("gemini fail")
            return "gemini script"

        dpe._openai_chat = fake_openai
        dpe._gemini_generate = fake_gemini

        try:
            src, text = dpe._llm("test prompt")
            self.assertEqual(src, "gemini-hard")
            self.assertEqual(text, "gemini script")
            self.assertEqual(len(calls), 4)
            self.assertEqual(calls[0][0], "gemini")
            self.assertIn("groq", calls[1][1])
            self.assertIn("nvidia", calls[2][1])
            self.assertEqual(calls[3][0], "gemini")
        finally:
            dpe._openai_chat = original_openai
            dpe._gemini_generate = original_gemini
            del os.environ["GROQ_API_KEY"]
            del os.environ["GEMINI_API_KEY"]
            del os.environ["NVIDIA_API_KEY"]

    def test_llm_no_keys(self):
        for key in ["GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY"]:
            os.environ.pop(key, None)
        with self.assertRaises(RuntimeError):
            dpe._llm("test prompt")

    def test_gemini_multiple_parts(self):
        response_data = json.dumps({
            "candidates": [{
                "content": {
                    "parts": [
                        {"text": "part one"},
                        {"text": ""},
                        {"text": "part two"},
                    ]
                }
            }]
        }).encode()

        os.environ["GEMINI_API_KEY"] = "test-key"
        try:
            with patch.object(dpe, "_urlopen",
                              return_value=FakeResponse(response_data)):
                result = dpe._gemini_generate("test prompt")
            self.assertEqual(result, "part one\npart two")
        finally:
            del os.environ["GEMINI_API_KEY"]

    def test_openai_list_of_parts(self):
        response_data = json.dumps({
            "choices": [{
                "message": {
                    "content": [
                        {"type": "text", "text": "part one"},
                        {"type": "text", "text": "part two"},
                    ]
                }
            }]
        }).encode()

        os.environ["GROQ_API_KEY"] = "test-key"
        try:
            with patch.object(dpe, "_urlopen",
                              return_value=FakeResponse(response_data)):
                result = dpe._openai_chat(
                    "https://api.groq.com/openai/v1/chat/completions",
                    "test-key", "openai/gpt-oss-120b", "test prompt")
            self.assertEqual(result, "part one\npart two")
        finally:
            del os.environ["GROQ_API_KEY"]

    def test_response_1mb_cap(self):
        big_data = b"x" * (1024 * 1024 + 1)
        response = FakeResponse(big_data)
        with self.assertRaises(RuntimeError):
            dpe._read_capped(response)

    def test_model_env_validation(self):
        os.environ["GROQ_MODEL"] = "invalid model!"
        try:
            with self.assertRaises(ValueError):
                dpe._resolve_model("GROQ_MODEL", "openai/gpt-oss-120b",
                                   dpe._OPENAI_LIKE_MODEL_RE, "GROQ_MODEL")
        finally:
            del os.environ["GROQ_MODEL"]

    def test_gemini_model_env_validation(self):
        os.environ["GEMINI_MODEL"] = "bad model!"
        try:
            with self.assertRaises(ValueError):
                dpe._resolve_model("GEMINI_MODEL", "gemini-2.5-flash",
                                   dpe._GEMINI_MODEL_RE, "GEMINI_MODEL")
        finally:
            del os.environ["GEMINI_MODEL"]

    def test_cross_host_redirect_blocked(self):
        handler = dpe._AuthSafeRedirectHandler()
        req = urllib.request.Request("https://api.example.com/v1/chat")
        with self.assertRaises(urllib.error.HTTPError):
            handler.redirect_request(req, None, 302, "Found", {},
                                     "https://evil.com/v1/chat")

    def test_same_host_redirect_allowed(self):
        handler = dpe._AuthSafeRedirectHandler()
        req = urllib.request.Request("https://api.example.com/v1/chat")
        # Should not raise; returns super().redirect_request(...)
        try:
            handler.redirect_request(req, None, 302, "Found", {},
                                     "https://api.example.com/v2/chat")
        except urllib.error.HTTPError:
            self.fail("same-host redirect should not be blocked")


class TestMisc(unittest.TestCase):
    def test_no_install_opener_side_effect(self):
        self.assertIsNot(dpe._OPENER, urllib.request._opener)

    def test_main_no_argv(self):
        module_path = dpe.__file__
        result = subprocess.run(
            [sys.executable, module_path],
            capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr.lower())

    def test_scrub_secrets_various(self):
        test_cases = [
            "sk-abc123def456ghi789",
            "token=abc123def456",
            "Bearer abc123def456",
            "AIzaSyABC123def456ghi789",  # secret-scan:ignore-line
            "ghp_abc123def456ghi789",
            "gsk_abc123def456ghi789",
            "nvapi-abc123def456ghi789",
            "123456789:ABCdefGHIjklMNOpqrSTUvwxYZabcdefghijklmno",  # secret-scan:ignore-line
            "test@example.com",
            "+91-98765-43210",
            "9876543210",
        ]
        for secret in test_cases:
            text = f"my {secret} is here"
            scrubbed = dpe._scrub_secrets(text)
            self.assertNotIn(secret, scrubbed)
            self.assertIn("[REDACTED]", scrubbed)

    def test_hash_canonical(self):
        self.assertEqual(dpe._hash("cafe\u200B"), dpe._hash("cafe"))
        self.assertEqual(dpe._hash("cafe\u0301"), dpe._hash("café"))
        self.assertEqual(dpe._hash("test\u202A"), dpe._hash("test"))

    def test_hash_non_string_raises(self):
        with self.assertRaises(TypeError):
            dpe._hash(123)

    def test_validate_topic_control_chars(self):
        with self.assertRaises(ValueError):
            dpe._validate_topic("bad\x00topic")

    def test_validate_hook_control_chars(self):
        with self.assertRaises(ValueError):
            dpe._validate_hook("bad\x00hook")

    def test_validate_seed_bool(self):
        with self.assertRaises(TypeError):
            dpe._validate_seed(True)


if __name__ == "__main__":
    unittest.main()


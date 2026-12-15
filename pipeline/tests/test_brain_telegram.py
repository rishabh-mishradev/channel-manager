import json, os, sys, unittest
from unittest.mock import patch, MagicMock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dynamic_prompt_engine as dpe
import telegram_alert as ta

def fake_resp(payload):
    m = MagicMock()
    m.read.return_value = json.dumps(payload).encode()
    m.__enter__ = lambda s: m
    m.__exit__ = lambda s, *a: False
    return m

class BrainFallback(unittest.TestCase):
    def setUp(self):
        for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY"):
            os.environ.pop(k, None)

    def test_no_key_raises(self):
        with self.assertRaises(RuntimeError):
            dpe._llm("hi")

    def test_fallback_chain_nvidia_groq_gemini(self):
        # 15 Dec faisla: NVIDIA -> Groq -> Gemini. Pehle do fail,
        # teesra (Gemini) jawab de — kram aur teeno try saboot ke saath.
        os.environ.update(GROQ_API_KEY="x", GEMINI_API_KEY="x",
                          NVIDIA_API_KEY="x")
        calls = []
        def fake_open(req, timeout=60):
            calls.append(req.full_url)
            if "generativelanguage" in req.full_url:
                return fake_resp({"candidates": [{"content": {
                    "parts": [{"text": "gemini jawab"}]}}]})
            raise OSError("down")
        # asal patch point dpe._urlopen hai — urllib.request patch se network nikal jata tha
        with patch.object(dpe, "_urlopen", fake_open):
            src, text = dpe._llm("script likho")
        self.assertEqual(src, "gemini")
        self.assertEqual(text, "gemini jawab")
        self.assertEqual(len(calls), 3)
        self.assertIn("nvidia", calls[0])
        self.assertIn("groq", calls[1])
        self.assertIn("generativelanguage", calls[2])

    def test_groq_first(self):
        os.environ["GROQ_API_KEY"] = "x"
        with patch.object(dpe, "_urlopen",
                          lambda req, timeout=60: fake_resp(
                              {"choices": [{"message": {"content": "groq jawab"}}]})):
            self.assertEqual(dpe._llm("hi"), ("groq", "groq jawab"))

class TelegramDryRun(unittest.TestCase):
    def setUp(self):
        for k in ("TELEGRAM_ALERTS_ENABLED", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
            os.environ.pop(k, None)

    def test_dry_run_no_network(self):
        with patch.object(ta, "_build_opener",
                          side_effect=AssertionError("network nahi hona chahiye")):
            r = ta.send_alert("approval chahiye", "approval")
        self.assertTrue(r["dry_run"])
        self.assertIn("approval chahiye", r["payload"]["text"])

    def test_missing_chat_id_stays_dry(self):
        os.environ.update(TELEGRAM_ALERTS_ENABLED="true", TELEGRAM_BOT_TOKEN="123456789:AAEfake-token_1234567890abcd")
        self.assertTrue(ta.send_alert("x")["dry_run"])

    def test_enabled_sends(self):
        os.environ.update(TELEGRAM_ALERTS_ENABLED="true",
                          TELEGRAM_BOT_TOKEN="123456789:AAEfake-token_1234567890abcd", TELEGRAM_CHAT_ID="123")
        fake_opener = MagicMock()
        fake_opener.open = lambda req, timeout=30: fake_resp({"ok": True})
        with patch.object(ta, "_build_opener", return_value=fake_opener):
            r = ta.send_alert("ho gaya")
        self.assertFalse(r["dry_run"])
        self.assertTrue(r["result"]["ok"])

if __name__ == "__main__":
    unittest.main()

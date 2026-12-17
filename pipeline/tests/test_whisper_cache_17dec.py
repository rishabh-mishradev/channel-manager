"""Whisper transcript cache (17 Dec): ek gaane par dobara transcription
nahi, hash mile toh reuse, wajah log/result mein, kharab cache par
asal transcription fallback, error cache nahi hota."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import whisper_captions as wc  # noqa: E402

ENV = {"GROQ_API_KEY": "testkey123"}


def _audio(td, data=b"fake-audio-bytes"):
    p = os.path.join(td, "gaana.mp3")
    with open(p, "wb") as f:
        f.write(data)
    return p


def _opener_factory(calls, text="hello world"):
    def opener(url, body, headers):
        calls.append(1)
        return {"text": text,
                "words": [{"word": "hello", "start": 0.0, "end": 0.5},
                          {"word": "world", "start": 0.5, "end": 1.0}]}
    return opener


class TestWhisperCache(unittest.TestCase):
    def test_dusri_baar_cache_hit_transcription_nahi(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            r1 = wc.transcribe_words(p, env=dict(ENV),
                                     opener=_opener_factory(calls))
            self.assertEqual(r1["cache"], "miss-stored")
            self.assertTrue(os.path.isdir(os.path.join(td, ".whisper-cache")))
            r2 = wc.transcribe_words(p, env=dict(ENV),
                                     opener=_opener_factory(calls))
            self.assertEqual(r2["cache"], "hit")
            self.assertIn("hash", r2["cache_wajah"])
            self.assertEqual(len(calls), 1)  # dusri baar API nahi chali
            self.assertEqual(r2["words"], r1["words"])
            self.assertEqual(r2["route"], "groq-whisper")

    def test_audio_badle_toh_naya_transcript(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            wc.transcribe_words(p, env=dict(ENV),
                                opener=_opener_factory(calls))
            _audio(td, b"dusra-gaana-alag-bytes")
            r = wc.transcribe_words(p, env=dict(ENV),
                                    opener=_opener_factory(calls))
            self.assertEqual(r["cache"], "miss-stored")
            self.assertEqual(len(calls), 2)

    def test_prompt_badle_toh_cache_nahi_uthata(self):
        # Two-pass: bina-prompt wala transcript prompt-pass mein nahi chalega
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            wc.transcribe_words(p, env=dict(ENV),
                                opener=_opener_factory(calls))
            env2 = dict(ENV, WHISPER_PROMPT="hello world lyrics")
            r = wc.transcribe_words(p, env=env2,
                                    opener=_opener_factory(calls))
            self.assertEqual(r["cache"], "miss-stored")
            self.assertEqual(len(calls), 2)

    def test_kharab_cache_par_fallback_transcription(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            wc.transcribe_words(p, env=dict(ENV),
                                opener=_opener_factory(calls))
            cache_dir = os.path.join(td, ".whisper-cache")
            for name in os.listdir(cache_dir):
                with open(os.path.join(cache_dir, name), "w") as f:
                    f.write("{kharab json")
            r = wc.transcribe_words(p, env=dict(ENV),
                                    opener=_opener_factory(calls))
            self.assertEqual(r["cache"], "miss-stored")
            self.assertIn("kharab", r["cache_wajah"])
            self.assertEqual(len(calls), 2)
            # sudhra cache agli baar hit hoga
            r2 = wc.transcribe_words(p, env=dict(ENV),
                                     opener=_opener_factory(calls))
            self.assertEqual(r2["cache"], "hit")
            self.assertEqual(len(calls), 2)

    def test_jhootha_hash_cache_reject(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            wc.transcribe_words(p, env=dict(ENV),
                                opener=_opener_factory(calls))
            cache_dir = os.path.join(td, ".whisper-cache")
            for name in os.listdir(cache_dir):
                fp = os.path.join(cache_dir, name)
                with open(fp) as fh:
                    data = json.load(fh)
                data["key"] = "0" * 64
                data["words"] = [{"word": "jhooth", "start": 0.0, "end": 0.5}]
                data["text"] = "jhooth"
                with open(fp, "w") as fh:
                    json.dump(data, fh)
            r = wc.transcribe_words(p, env=dict(ENV),
                                    opener=_opener_factory(calls))
            self.assertNotIn("jhooth", [w["word"] for w in r["words"]])
            self.assertEqual(len(calls), 2)

    def test_error_cache_nahi_hota(self):
        with tempfile.TemporaryDirectory() as td:
            p = _audio(td)
            r = wc.transcribe_words(p, env={})  # key nahi -> error
            self.assertIn("error", r)
            calls = []
            r2 = wc.transcribe_words(p, env=dict(ENV),
                                     opener=_opener_factory(calls))
            self.assertEqual(r2["cache"], "miss-stored")
            self.assertEqual(len(calls), 1)

    def test_cache_band_karne_par_har_baar_transcription(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            env = dict(ENV, WHISPER_CACHE="0")
            r1 = wc.transcribe_words(p, env=env,
                                     opener=_opener_factory(calls))
            r2 = wc.transcribe_words(p, env=env,
                                     opener=_opener_factory(calls))
            self.assertEqual(r1["cache"], "off")
            self.assertEqual(r2["cache"], "off")
            self.assertEqual(len(calls), 2)
            self.assertFalse(os.path.exists(os.path.join(td, ".whisper-cache")))

    def test_cache_dir_env_artifact_jagah(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            art = os.path.join(td, "artifact", "whisper")
            env = dict(ENV, WHISPER_CACHE_DIR=art)
            wc.transcribe_words(p, env=env, opener=_opener_factory(calls))
            self.assertTrue(os.listdir(art))
            r = wc.transcribe_words(p, env=env,
                                    opener=_opener_factory(calls))
            self.assertEqual(r["cache"], "hit")
            self.assertEqual(len(calls), 1)


    def test_local_route_ki_key_alag(self):
        with tempfile.TemporaryDirectory() as td:
            p = _audio(td)
            k1 = wc._cache_key(p, dict(ENV))
            k2 = wc._cache_key(p, dict(ENV, WHISPER_LOCAL="1"))
            k3 = wc._cache_key(p, dict(ENV, WHISPER_LANGUAGE="hi"))
            self.assertNotEqual(k1, k2)
            self.assertNotEqual(k1, k3)
            self.assertEqual(k1, wc._cache_key(p, dict(ENV)))

    def test_symlink_cache_dir_reject(self):
        with tempfile.TemporaryDirectory() as td:
            p, calls = _audio(td), []
            asal = os.path.join(td, "asal")
            os.makedirs(asal)
            link = os.path.join(td, "link")
            try:
                os.symlink(asal, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlink banana allowed nahi")
            env = dict(ENV, WHISPER_CACHE_DIR=link)
            r = wc.transcribe_words(p, env=env,
                                    opener=_opener_factory(calls))
            self.assertEqual(r["cache"], "miss-no-store")
            self.assertIn("symlink", r["cache_wajah"])
            self.assertEqual(os.listdir(asal), [])  # wahan kuch nahi likha
            self.assertEqual(len(calls), 1)  # fallback transcription chali


if __name__ == "__main__":
    unittest.main(verbosity=2)

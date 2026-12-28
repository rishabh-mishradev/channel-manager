"""28 Dec 2026 guarantee3 route/quota regression.

Jad 1: ledger attempts text gin kar 1 Kaggle push ko 4 gin
leta tha (roz cap 4) — agla gaana jhoothe quota-wait mein
atak sakta tha. Ab structured provider_calls authoritative.
Jad 2: HF per-Space timeout sirf stream ka tha; fn-index +
join + download budget se bahar the — reserve jhootha tha.
Ab kul budget ek ghadi se bandha hai.
Network zero, posting band untouched.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "ace_kaggle"))

import ace_spaces
import generation_jobs as gj
import nightly_run as nr
import provider_quota as pq


def _counts(job):
    return nr._actual_routes_for_job(job, pq)


class LedgerCounting(unittest.TestCase):
    def test_ek_push_teen_bure_take_ek_gina(self):
        job = {"attempts": [
            "kaggle: audio-ready — ok",
            "kaggle take 2 fail: x",
            "kaggle take 3 fail: y",
            "kaggle take audio QA fail (seed=1): z"]}
        self.assertEqual(_counts(job), {"kaggle": 1})

    def test_ghoshna_line_call_nahi(self):
        job = {"attempts": [
            "kaggle: error — queue timeout",
            "kaggle poll budget khatm — HF backup try hoga",
            "hf fallback openvoicelabs: error — quota",
            "hf fallback audio QA fail — agle Space "
            "(tk-ace-step) par naye seed se retry: x"]}
        self.assertEqual(_counts(job),
                         {"kaggle": 1, "hf_zerogpu": 1})

    def test_quota_switch_push_nahi(self):
        job = {"attempts": [
            "kaggle: quota switch se roka "
            "(hf_zerogpu pasandeeda)",
            "hf fallback openvoicelabs: ok"]}
        self.assertEqual(_counts(job), {"hf_zerogpu": 1})

    def test_koi_call_nahi_zero(self):
        job = {"attempts": [
            "kaggle: credentials missing/invalid",
            "hf fallback: skipped (ACE_ENABLED=true and "
            "HF_TOKEN or ACE_ANONYMOUS=true required)"]}
        self.assertEqual(_counts(job), {})

    def test_structured_ginati_authoritative(self):
        # Ulta case: text zyada chillaye tab bhi structured
        # ginati hi chalegi; asal 2 push 2 hi gine jayenge.
        job = {"provider_calls": {"kaggle": 2, "hf_zerogpu": 3},
               "attempts": ["kaggle: audio-ready",
                            "kaggle take 2 fail: x",
                            "hf fallback openvoicelabs: ok"]}
        self.assertEqual(_counts(job),
                         {"kaggle": 2, "hf_zerogpu": 3})

    def test_structured_zero_text_par_bhari(self):
        job = {"provider_calls": {},
               "attempts": ["kaggle: audio-ready"]}
        self.assertEqual(_counts(job), {})

    def test_marker_ginati(self):
        job = {"attempts": [
            "kaggle: audio-ready",
            {"route": "kaggle", "provider_call": 1},
            "kaggle take 2 fail: x",
            {"route": "hf_zerogpu", "provider_call": 1,
             "space": "openvoicelabs"},
            "hf fallback openvoicelabs: ok"]}
        self.assertEqual(_counts(job),
                         {"kaggle": 1, "hf_zerogpu": 1})

    def test_photo_ginati_unchanged(self):
        # Ulta case: photo route ki purani ginati na toote.
        job = {"attempts": [{"route": "agnes", "try": 1,
                             "ok": False},
                            {"route": "agnes", "try": 2,
                             "ok": True}]}
        self.assertEqual(_counts(job), {"agnes": 2})

    def test_provider_calls_helper(self):
        attempts = ["kaggle: audio-ready",
                    {"route": "kaggle", "provider_call": 1},
                    {"route": "hf_zerogpu", "provider_call": 1},
                    {"route": "hf_zerogpu", "provider_call": 1},
                    {"route": "agnes", "provider_call": 1},
                    {"route": "kaggle", "provider_call": 2}]
        self.assertEqual(
            gj._provider_calls_from_attempts(attempts),
            {"kaggle": 1, "hf_zerogpu": 2})


class AceBudget(unittest.TestCase):
    def test_fn_index_budget_se_bandha(self):
        seen = {}

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"dependencies": []}'

        def fake_open(req, timeout=None):
            seen["timeout"] = timeout
            return _Resp()

        with mock.patch.object(ace_spaces.urllib.request,
                               "urlopen", fake_open):
            ace_spaces._fn_index("https://x.hf.space",
                                 "/generate_song", None,
                                 timeout=5)
        self.assertLessEqual(seen["timeout"], 5)

    def test_download_budget_se_bandha(self):
        seen = {}

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return b""

        def fake_open(req, timeout=None):
            seen["timeout"] = timeout
            return _Resp()

        ace_spaces._download_audio(
            "https://earthaioa-openvoicelabs.hf.space/x.mp3",
            None, opener=fake_open, timeout=7)
        self.assertEqual(seen["timeout"], 7)

    def test_call_space_kul_budget_join_par(self):
        # fn-index budget kha jaye toh join shuru hi na ho.
        with mock.patch.object(ace_spaces, "_fn_index",
                               return_value=None), \
                mock.patch.object(
                    ace_spaces.urllib.request, "urlopen",
                    side_effect=AssertionError("join nahi hona "
                                               "chahiye")):
            with self.assertRaises(RuntimeError):
                ace_spaces.call_space(
                    "openvoicelabs",
                    {"style": "s", "lyrics": "l"},
                    timeout=-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

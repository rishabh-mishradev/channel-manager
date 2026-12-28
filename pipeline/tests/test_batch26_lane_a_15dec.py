"""Batch26 lane A (15 Dec 2026): provider-quota wiring + Kaggle
dataset cache. Network-zero; posting locks untouched.
Run: python -m pytest pipeline/tests/test_batch26_lane_a_15dec.py -q
"""
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import kaggle_api as ka
import nightly_run as nr
import provider_quota as pq


class TestQuotaGate(unittest.TestCase):
    def test_image_no_key_waits(self):
        d = pq.quota_gate("image", {})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_QUOTA")
        self.assertIsNone(d["route"])

    def test_thumbnail_maps_to_image_routes_only(self):
        # 17 Dec: photo sirf Cloudflare; Zhipu key se photo nahi.
        d = pq.quota_gate("thumbnail", {"ZHIPU_API_KEY": "k"})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_QUOTA")
        d = pq.quota_gate("thumbnail", {"CLOUDFLARE_ACCOUNT_ID": "a",
                                        "CLOUDFLARE_API_TOKEN": "t"})
        self.assertEqual(d, {"status": "ready",
                             "route": "cloudflare_flux"})
        d = pq.quota_gate("thumbnail", {})
        self.assertEqual(d["status"], "WAITING_FOR_FREE_QUOTA")

    def test_cloudflare_needs_account_and_token(self):
        self.assertEqual(
            pq.quota_gate("image", {"CLOUDFLARE_API_TOKEN": "t"})["status"],
            "WAITING_FOR_FREE_QUOTA")
        d = pq.quota_gate("image", {"CF_ACCOUNT_ID": "a",
                                    "CF_API_TOKEN": "t"})
        self.assertEqual(d["route"], "cloudflare_flux")

    def test_song_kaggle_and_hf(self):
        self.assertEqual(pq.quota_gate("song", {})["status"],
                         "WAITING_FOR_FREE_GPU")
        self.assertEqual(
            pq.quota_gate("song", {"KAGGLE_USERNAME": "u",
                                   "KAGGLE_KEY": "k"})["route"], "kaggle")
        self.assertEqual(
            pq.quota_gate("gaana", {"ACE_ANONYMOUS": "true"})["route"],
            "hf_zerogpu")

    def test_reel_template_not_applicable(self):
        for kind in ("reel", "template", "ajnabee", None, 123):
            self.assertEqual(pq.quota_gate(kind, {})["status"],
                             "not_applicable")

    def test_availability_strict_bool_no_paid_no_secret(self):
        avail = pq.availability_from_env({"GROQ_API_KEY": "  ",
                                          "GEMINI_API_KEY": "g"})
        self.assertIs(avail["groq"], False)
        self.assertIs(avail["gemini"], True)
        self.assertTrue(all(isinstance(v, bool) for v in avail.values()))
        self.assertFalse(any("paid" in k or "premium" in k for k in avail))
        self.assertNotIn("g", avail.values())

    def test_evil_env_fail_closed(self):
        class Evil:
            def get(self, k):
                raise RuntimeError("boom")
        self.assertTrue(all(v is False
                            for v in pq.availability_from_env(Evil()).values()))
        self.assertEqual(pq.quota_gate("image", None)["status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(pq.quota_gate("image", "x")["status"],
                         "WAITING_FOR_FREE_QUOTA")


class TestNightlyGate(unittest.TestCase):
    def _state(self):
        return {"generation_jobs": [
                    {"id": "img1", "generation_kind": "image",
                     "generation_status": "queued", "channel": "snap"},
                    {"id": "song1", "generation_kind": "song",
                     "generation_status": "queued", "channel": "snap"},
                    {"id": "thumb1", "generation_kind": "thumbnail",
                     "generation_status": "queued", "channel": "ramtech"},
                    {"id": "reel1", "generation_kind": "reel",
                     "generation_status": "queued", "channel": "snap"}],
                "posts": [
                    {"id": "img2", "generation_kind": "photo",
                     "generation_status": "queued", "channel": "snap"}]}

    def test_image_waits_others_untouched(self):
        state = self._state()
        decisions = nr._provider_quota_gate(state, {})
        by_id = {j["id"]: j for j in state["generation_jobs"]}
        self.assertEqual(by_id["img1"]["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertIn("paid route band", by_id["img1"]["generation_error"])
        # Guarantee2-C: key hi na ho toh gaana (Kaggle/HF) aur
        # photo-dependent reel bhi WAITING — beech mein blocked
        # hokar attempt nahi jalega. Thumbnail local raasta queued.
        self.assertEqual(by_id["song1"]["generation_status"],
                         "WAITING_FOR_FREE_GPU")
        self.assertEqual(by_id["reel1"]["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertEqual(by_id["thumb1"]["generation_status"],
                         "queued")
        self.assertEqual(state["posts"][0]["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertEqual({d["id"] for d in decisions},
                         {"img1", "img2", "song1", "reel1"})

    def test_image_ready_stays_queued(self):
        state = self._state()
        decisions = nr._provider_quota_gate(
            state, {"CLOUDFLARE_ACCOUNT_ID": "a",
                    "CLOUDFLARE_API_TOKEN": "t",
                    "KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"})
        self.assertTrue(all(d["status"] == "ready" for d in decisions))
        self.assertTrue(all(
            j["generation_status"] == "queued"
            for j in state["generation_jobs"]))

    def test_non_queued_and_bad_state_untouched(self):
        state = {"generation_jobs": [
            {"id": "i", "generation_kind": "image",
             "generation_status": "done"}]}
        self.assertEqual(nr._provider_quota_gate(state, {}), [])
        self.assertEqual(nr._provider_quota_gate(None, {}), [])
        self.assertEqual(nr._provider_quota_gate({"posts": "x"}, {}), [])


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestKaggleDatasetCache(unittest.TestCase):
    ENV = {"KAGGLE_USERNAME": "rishabh", "KAGGLE_KEY": "key123"}
    JOB = {"id": "take1", "lyrics": "line"}

    def _push_payload(self, env):
        seen = {}

        def opener(req, timeout=None):
            seen["payload"] = json.loads(req.data.decode())
            return _Resp(json.dumps({"id": 1, "version": 2}).encode())

        ka.push_kernel(env, dict(self.JOB), opener=opener)
        return seen["payload"]

    def test_unset_old_path_empty_sources(self):
        payload = self._push_payload(dict(self.ENV))
        self.assertEqual(payload["datasetDataSources"], [])
        self.assertTrue(payload["isPrivate"])
        self.assertTrue(payload["enableGpu"])

    def test_set_slug_wired(self):
        env = dict(self.ENV, ACE_MODEL_DATASET_SLUG="rishabh/ace-model")
        payload = self._push_payload(env)
        self.assertEqual(payload["datasetDataSources"],
                         ["rishabh/ace-model"])

    def test_blank_is_unset(self):
        self.assertEqual(ka.dataset_data_sources(
            {"ACE_MODEL_DATASET_SLUG": "  "}), [])
        self.assertEqual(ka.dataset_data_sources({}), [])
        self.assertEqual(ka.dataset_data_sources(None), [])

    def test_invalid_slug_fail_closed_no_network(self):
        for bad in ("ace-model", "a/b/c", "a b/c", "../x", "a/", "/b",
                    123, ["a/b"]):
            with self.assertRaises(RuntimeError):
                ka.dataset_data_sources({"ACE_MODEL_DATASET_SLUG": bad})
        called = []
        env = dict(self.ENV, ACE_MODEL_DATASET_SLUG="galat")
        with self.assertRaises(RuntimeError):
            ka.push_kernel(env, dict(self.JOB),
                           opener=lambda *a, **k: called.append(1))
        self.assertEqual(called, [])

    def test_auto_band_cell_preserved(self):
        nb = json.loads(ka.build_notebook(dict(self.JOB)))
        text = "\n".join("".join(c.get("source", []))
                         for c in nb["cells"])
        self.assertIn("AUTO-BAND", text)


if __name__ == "__main__":
    unittest.main()

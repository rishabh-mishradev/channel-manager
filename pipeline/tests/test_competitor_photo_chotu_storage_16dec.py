"""16 Dec Rishabh order tests: competitor auto, photo route saboot+
retry, Chotu parameters, storage cleanup default ON safety."""
import datetime
import io
import json
import os
import sys
import urllib.error
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import competitor_engine as ce
import storage_cleanup as sc
import supabase_sync as ss

NOW = datetime.datetime(2026, 12, 16, tzinfo=datetime.timezone.utc)


def cand(cid, subs, views, videos=100):
    return {"channel_id": cid, "title": cid, "subscribers": subs,
            "views": views, "videos": videos,
            "views_per_video": views / max(1, videos),
            "platform": "youtube"}


class CompetitorTest(unittest.TestCase):
    def test_zero_level_band(self):
        lo, hi = ce.level_band(0)
        self.assertEqual((lo, hi), (50, 50000))

    def test_band_grows_with_level(self):
        lo, hi = ce.level_band(100000)
        self.assertGreater(hi, 50000)
        self.assertGreater(lo, 50)

    def test_selects_10_auto(self):
        cands = [cand(f"UC{i}", 1000 * (i + 1), 500000) for i in range(20)]
        out = ce.select_competitors([], cands, 0, 0, now=NOW)
        self.assertEqual(len(out["competitors"]), 10)

    def test_surpassed_dropped_bigger_added(self):
        existing = [cand("UCold", 500, 10000)]
        cands = [cand("UCold", 500, 10000),
                 cand("UCbig", 50000, 9000000)]
        out = ce.select_competitors(existing, cands, 1000, 20000, now=NOW)
        ids = [c["channel_id"] for c in out["competitors"]]
        self.assertNotIn("UCold", ids)
        self.assertIn("UCbig", ids)
        self.assertTrue(any(d["reason"] == "surpassed"
                            for d in out["dropped"]))

    def test_growth_replaces_weak_competitors_in_full_list(self):
        existing = [cand(f"UCsmall{i}", 100, 1000, videos=1000)
                    for i in range(10)]
        growing_level = [
            cand(f"UCgrowth{i}", 50000, 100_000_000, videos=1000)
            for i in range(10)
        ]
        out = ce.select_competitors(
            existing, growing_level, own_subs=10_000, own_views=500,
            now=NOW)
        ids = {c["channel_id"] for c in out["competitors"]}
        self.assertEqual(len(ids), 10)
        self.assertTrue(all(f"UCgrowth{i}" in ids for i in range(10)))
        self.assertFalse(any(f"UCsmall{i}" in ids for i in range(10)))
        self.assertEqual(
            {d["reason"] for d in out["dropped"]}, {"weakest"})

    def test_discover_quota_and_parse(self):
        calls = []

        class Resp:
            def __init__(self, payload):
                self.payload = payload

            def read(self, n=-1):
                return json.dumps(self.payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=None):
            url = req.full_url
            calls.append(url)
            if "/search?" in url:
                return Resp({"items": [
                    {"snippet": {"channelId": "UCa"}},
                    {"snippet": {"channelId": "UCb"}}]})
            return Resp({"items": [
                {"id": "UCa", "snippet": {"title": "A"},
                 "statistics": {"subscriberCount": "5000",
                                "viewCount": "900000",
                                "videoCount": "90"}},
                {"id": "UCb", "snippet": {"title": "B"},
                 "statistics": {"subscriberCount": "800",
                                "viewCount": "40000",
                                "videoCount": "40"}}]})

        cands, quota, err = ce.discover_candidates(
            "snap", env={"YOUTUBE_API_KEY": "x"}, opener=opener)
        self.assertEqual(err, "")
        self.assertEqual(len(cands), 2)
        self.assertEqual(quota, 2 * 100 + 1)  # 2 query + channels.list

    def test_transient_discovery_request_retries_once(self):
        attempts = []

        class Resp:
            def read(self, n=-1):
                return b'{"ok":true}'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(req, timeout=None):
            attempts.append(req.full_url)
            if len(attempts) == 1:
                raise urllib.error.URLError("temporary network issue")
            return Resp()

        with patch.object(ce.time, "sleep") as sleep:
            result = ce._get_json("https://example.test/api", opener=opener)
        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(attempts), 2)
        sleep.assert_called_once_with(ce.RETRY_DELAY_SECONDS)

    def test_discovery_retry_error_is_sanitized(self):
        def opener(req, timeout=None):
            raise urllib.error.URLError(
                "Bearer private-test-value")

        with patch.object(ce.time, "sleep"):
            with self.assertRaises(RuntimeError) as raised:
                ce._get_json("https://example.test/api", opener=opener)
        self.assertEqual(str(raised.exception),
                         "YouTube API network URLError")
        self.assertNotIn("private-test-value", str(raised.exception))

    def test_quota_counts_each_retry_attempt_conservatively(self):
        calls = {"search": 0}

        class Resp:
            def __init__(self, payload):
                self.payload = payload

            def read(self, n=-1):
                return json.dumps(self.payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(req, timeout=None):
            if "/search?" in req.full_url:
                calls["search"] += 1
                if calls["search"] == 1:
                    raise urllib.error.URLError("temporary")
                return Resp({"items": [{"snippet": {"channelId": "UCa"}}]})
            return Resp({"items": [{
                "id": "UCa", "snippet": {"title": "A"},
                "statistics": {"subscriberCount": "5000",
                               "viewCount": "900000",
                               "videoCount": "90"},
            }]})

        with patch.object(ce.time, "sleep"):
            candidates, quota, error = ce.discover_candidates(
                "snap", env={"YOUTUBE_API_KEY": "test-key"}, opener=opener)
        self.assertEqual(error, "")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(calls["search"], 3)
        self.assertEqual(quota, 3 * ce.SEARCH_QUOTA_COST
                         + ce.CHANNELS_QUOTA_COST)

    def test_refresh_failure_preserves_existing_lists(self):
        old = {"snap": [cand("UCsnap", 100, 1000)],
               "ramtech": [cand("UCtech", 200, 2000)],
               "editing": [cand("UCedit", 300, 3000)]}
        state = {"competitors": json.loads(json.dumps(old))}
        with patch.object(
                ce, "discover_candidates",
                side_effect=RuntimeError("provider unavailable")):
            result = ce.update_competitors(state, now=NOW)
        self.assertEqual(state["competitors"], old)
        self.assertEqual(
            {name: data["kept"] for name, data in
             result["channels"].items()},
            {"snap": 1, "ramtech": 1, "editing": 1})
        self.assertTrue(all(data["error"] == "RuntimeError"
                            for data in result["channels"].values()))

    def test_no_key_no_fake(self):
        cands, quota, err = ce.discover_candidates("snap", env={})
        self.assertEqual(cands, [])
        self.assertTrue(err)


class PhotoProvenanceTest(unittest.TestCase):
    def test_route_record_persisted(self):
        state = {"posts": [{"id": "p1", "status": "SCRIPT"}],
                 "generation_jobs": [{"id": "j1", "post_id": "p1"}]}
        ss.apply_job_result(state, "j1", {
            "generation_status": "done", "route": "cloudflare",
            "photo_route": "cloudflare", "photo_model": "flux.2",
            "photo_sha256": "a" * 64, "photo_bytes": 123,
            "photo_width": 1080, "photo_height": 1350,
            "photo_attempts": [{"route": "cloudflare", "try": 1,
                                "ok": False, "error": "timeout"},
                               {"route": "cloudflare", "try": 2,
                                "ok": True}]})
        job = state["generation_jobs"][0]
        self.assertEqual(job["photo_route"], "cloudflare")
        self.assertEqual(job["photo_model"], "flux.2")
        self.assertEqual(len(job["photo_attempts"]), 2)
        self.assertEqual(state["posts"][0]["photo_route"], "cloudflare")


class PhotoRetryTest(unittest.TestCase):
    def test_transient_fail_retry_then_success_with_provenance(self):
        import tempfile
        import gen_images
        import generation_jobs as gj
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (768, 1344), (120, 80, 40)).save(buf, "JPEG")
        data = buf.getvalue() + b"x" * 6000
        calls = {"n": 0}

        def flaky(prompt, w=768, h=1344, seed=42):
            calls["n"] += 1
            if calls["n"] < 3:
                raise RuntimeError("transient timeout")
            return data

        old_routes = gen_images.ROUTES
        gen_images.ROUTES = [("cloudflare", flaky)]
        try:
            with tempfile.TemporaryDirectory() as td:
                out = gj._run_image(
                    {"id": "img1", "image_prompt": "ladka chai"},
                    td, {"CLOUDFLARE_ACCOUNT_ID": "a",
                         "CLOUDFLARE_API_TOKEN": "t",
                         "PHOTO_RETRY_SLEEP_SECONDS": "0"})
        finally:
            gen_images.ROUTES = old_routes
        self.assertEqual(out["generation_status"], "done")
        self.assertEqual(out["photo_route"], "cloudflare")
        self.assertEqual(len(out["photo_attempts"]), 3)
        self.assertTrue(out["photo_sha256"])

    def test_primary_route_exhaustion_falls_back_to_zhipu(self):
        import tempfile
        import gen_images
        import generation_jobs as gj
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (768, 1344), (120, 80, 40)).save(buf, "JPEG")
        data = buf.getvalue() + b"x" * 6000
        calls = {"cloudflare": 0, "zhipu": 0}

        def cloudflare(prompt, w=768, h=1344, seed=42):
            calls["cloudflare"] += 1
            raise RuntimeError("transient provider timeout")

        def zhipu(prompt, w=768, h=1344, seed=42):
            calls["zhipu"] += 1
            return data

        old_routes = gen_images.ROUTES
        old_provenance = gen_images._route_provenance_model
        gen_images.ROUTES = [("cloudflare", cloudflare), ("zhipu", zhipu)]
        gen_images._route_provenance_model = lambda name, fn: "glm-image-test"
        try:
            with tempfile.TemporaryDirectory() as td:
                out = gj._run_image(
                    {"id": "img-fallback", "image_prompt": "chai ki dukaan"},
                    td, {"CLOUDFLARE_ACCOUNT_ID": "a",
                         "CLOUDFLARE_API_TOKEN": "t",
                         "ZHIPU_API_KEY": "test-key",
                         "PHOTO_RETRY_SLEEP_SECONDS": "0"})
        finally:
            gen_images.ROUTES = old_routes
            gen_images._route_provenance_model = old_provenance
        self.assertEqual(out["generation_status"], "done")
        self.assertEqual(calls, {"cloudflare": 3, "zhipu": 1})
        self.assertEqual(out["photo_route"], "zhipu")
        self.assertEqual(out["image_route_proof"]["route"], "zhipu")
        self.assertEqual(len(out["photo_attempts"]), 4)
        self.assertFalse(out["photo_attempts"][0]["ok"])
        self.assertTrue(out["photo_attempts"][-1]["ok"])


class StorageCleanupTest(unittest.TestCase):
    def test_ready_never_deleted_published_deleted(self):
        past = (NOW - datetime.timedelta(days=30)).isoformat()
        state = {"posts": [
            {"id": "ready1", "status": "READY", "media_path": "a.jpg",
             "media_expires_at": past},
            {"id": "pub1", "status": "POSTED", "media_path": "b.jpg",
             "media_expires_at": past}],
            "generation_jobs": []}
        deleted = []
        out = sc.run_cleanup(
            state, lambda b, p: deleted.append(p) or {"ok": True},
            execute=True, now=NOW)
        self.assertEqual(deleted, ["b.jpg"])
        self.assertEqual(out["deleted"], 1)


class ChotuParamsTest(unittest.TestCase):
    def test_worker_params_raised(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        src = open(os.path.join(root, "worker", "chotu-worker.js"),
                   encoding="utf-8").read()
        self.assertIn("MAX_EVIDENCE_TOTAL = 8000", src)
        self.assertIn("PROVIDER_TIMEOUT_MS = 30000", src)
        # mushkil sawal par 3000, aam par 1200 (Chotu advance 17 Dec)
        self.assertIn("maxTokens: hard ? 3000 : 1200", src)

    def test_nightly_cleanup_default_on_competitor_wired(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        src = open(os.path.join(root, "nightly_run.py"),
                   encoding="utf-8").read()
        self.assertIn('STORAGE_CLEANUP_EXECUTE") == "1"', src)  # default OFF (audit 17 Dec)
        self.assertIn("competitor_engine", src)
        self.assertIn("update_competitors", src)


if __name__ == "__main__":
    unittest.main()

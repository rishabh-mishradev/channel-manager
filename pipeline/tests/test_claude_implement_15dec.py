"""Claude audit implementation (15 Dec): remote read-back, approval
pending record, Chotu queue sync merge, storage guard. Offline."""
import json
import hashlib
import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs
import legacy_guard
import media_host
import supabase_sync


def _client(opener, readback=None):
    def wrapped(method, url, headers, body):
        if method == "GET":
            if readback is not None:
                return readback(method, url, headers, body)
            return 200, b"x" * 100
        return opener(method, url, headers, body)

    return supabase_sync.SupabaseState(
        env={"SUPABASE_URL": "https://x.supabase.co",
             "SUPABASE_SERVICE_ROLE_KEY": "k"}, opener=wrapped)


class ReadBack(unittest.TestCase):
    def setUp(self):
        self.orig = media_host.supabase_signed_url
        media_host.supabase_signed_url = lambda *a, **k: {
            "url": "https://x.supabase.co/storage/v1/object/sign/"
                   "media-temp/generation/p1/r.mp4?token=t"}
        self.sleep = patch("supabase_sync.time.sleep")
        self.mock_sleep = self.sleep.start()

    def tearDown(self):
        self.sleep.stop()
        media_host.supabase_signed_url = self.orig

    def _file(self, td, data=b"x" * 100):
        path = os.path.join(td, "r.mp4")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_default_transport_streams_and_hashes_signed_bytes(self):
        body = b"media-bytes" * 20000

        class Response:
            status = 200

            def __init__(self):
                self.stream = io.BytesIO(body)
                self.read_calls = 0

            def read(self, size):
                self.read_calls += 1
                return self.stream.read(size)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        response = Response()

        class Opener:
            def open(self, request, timeout):
                self.request = request
                self.timeout = timeout
                return response

        opener = Opener()
        client = supabase_sync.SupabaseState(
            env={"SUPABASE_URL": "https://x.supabase.co",
                 "SUPABASE_SERVICE_ROLE_KEY": "k"})
        with patch("supabase_sync.urllib.request.build_opener",
                   return_value=opener):
            size, sha, error = client._signed_object_digest(
                "https://x.supabase.co/storage/v1/object/sign/"
                "media-temp/generation/p1/r.mp4?token=t", len(body))
        self.assertEqual((size, sha, error),
                         (len(body), hashlib.sha256(body).hexdigest(), ""))
        self.assertGreater(response.read_calls, 1)
        self.assertEqual(opener.timeout, 60)
        self.assertIsNone(opener.request.get_header("Authorization"))

    def test_default_transport_stops_when_remote_bytes_exceed_expected(self):
        body = b"x" * 101

        class Response:
            status = 200

            def read(self, size):
                return body[:size]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        class Opener:
            def open(self, request, timeout):
                return Response()

        client = supabase_sync.SupabaseState(
            env={"SUPABASE_URL": "https://x.supabase.co",
                 "SUPABASE_SERVICE_ROLE_KEY": "k"})
        with patch("supabase_sync.urllib.request.build_opener",
                   return_value=Opener()):
            size, sha, error = client._signed_object_digest(
                "https://x.supabase.co/storage/v1/object/sign/"
                "media-temp/generation/p1/r.mp4?token=t", 100)
        self.assertEqual(size, 101)
        self.assertIsNone(sha)
        self.assertEqual(error, "remote byte count mismatch")

    def test_readback_size_match_verified(self):
        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"
        with tempfile.TemporaryDirectory() as td:
            out = _client(opener).upload_media(
                self._file(td), "generation/p1/r.mp4")
        self.assertTrue(out["remote_verified"])
        self.assertEqual(out["remote_size"], 100)
        self.assertTrue(out["sha256"].startswith("sha256-"))
        self.assertEqual(out["remote_sha256"], out["sha256"][7:])
        self.assertEqual(out["byte_readback_attempts"], 1)
        self.assertIn("url", out)

    def test_readback_visibility_delay_retries_without_reupload(self):
        calls = {"upload": 0, "list": 0}

        def opener(m, u, h, b):
            if "/object/list/" in u:
                calls["list"] += 1
                if calls["list"] == 1:
                    return 200, "[]"  # object store propagation delay
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            if "/storage/v1/object/" in u:
                calls["upload"] += 1
            return 200, "{}"

        with tempfile.TemporaryDirectory() as td:
            out = _client(opener).upload_media(
                self._file(td), "generation/p1/r.mp4")
        self.assertTrue(out["remote_verified"])
        self.assertEqual(out["readback_attempts"], 2)
        self.assertEqual(calls, {"upload": 1, "list": 2})
        self.mock_sleep.assert_called_once_with(1)

    def test_readback_missing_object_fail_closed(self):
        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, "[]"
            return 200, "{}"
        with tempfile.TemporaryDirectory() as td:
            out = _client(opener).upload_media(
                self._file(td), "generation/p1/r.mp4")
        self.assertIn("error", out)
        self.assertNotIn("url", out)
        self.assertFalse(out["remote_verified"])

    def test_readback_size_mismatch_fail_closed(self):
        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 99}}])
            return 200, "{}"
        with tempfile.TemporaryDirectory() as td:
            out = _client(opener).upload_media(
                self._file(td), "generation/p1/r.mp4")
        self.assertIn("error", out)
        self.assertNotIn("url", out)

    def test_remote_byte_mismatch_retries_then_matches(self):
        reads = {"n": 0}

        def readback(*args):
            reads["n"] += 1
            return 200, b"y" * 100 if reads["n"] == 1 else b"x" * 100

        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"

        with tempfile.TemporaryDirectory() as td:
            out = _client(opener, readback=readback).upload_media(
                self._file(td), "generation/p1/r.mp4")
        self.assertTrue(out["remote_verified"])
        self.assertEqual(out["byte_readback_attempts"], 2)
        self.assertEqual(out["remote_sha256"], out["sha256"][7:])
        self.assertEqual(reads["n"], 2)

    def test_remote_byte_hash_mismatch_fails_closed(self):
        def readback(*args):
            return 200, b"y" * 100

        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"

        with tempfile.TemporaryDirectory() as td:
            out = _client(opener, readback=readback).upload_media(
                self._file(td), "generation/p1/r.mp4")
        self.assertFalse(out["remote_verified"])
        self.assertNotIn("url", out)
        self.assertIn("remote SHA-256 mismatch", out["error"])
        self.assertEqual(out["byte_readback_attempts"], 3)

    def test_signed_url_transient_failure_retries(self):
        calls = {"sign": 0}

        def signed_url(*args, **kwargs):
            calls["sign"] += 1
            if calls["sign"] == 1:
                return {"error": "temporary signing failure"}
            return {"url": "https://x.supabase.co/storage/v1/object/sign/"
                           "media-temp/generation/p1/r.mp4?token=t"}

        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"

        with patch("media_host.supabase_signed_url", side_effect=signed_url):
            with tempfile.TemporaryDirectory() as td:
                out = _client(opener).upload_media(
                    self._file(td), "generation/p1/r.mp4")
        self.assertTrue(out["remote_verified"])
        self.assertEqual(out["signed_url_attempts"], 2)
        self.assertEqual(calls["sign"], 2)
        self.mock_sleep.assert_called_once_with(1)

    def test_signed_url_transport_exception_retries(self):
        calls = {"sign": 0}

        def signed_url(*args, **kwargs):
            calls["sign"] += 1
            if calls["sign"] == 1:
                raise OSError("connection reset")
            return {"url": "https://x.supabase.co/storage/v1/object/sign/"
                           "media-temp/generation/p1/r.mp4?token=t"}

        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"

        with patch("media_host.supabase_signed_url", side_effect=signed_url):
            with tempfile.TemporaryDirectory() as td:
                out = _client(opener).upload_media(
                    self._file(td), "generation/p1/r.mp4")
        self.assertTrue(out["remote_verified"])
        self.assertEqual(out["signed_url_attempts"], 2)
        self.assertEqual(calls["sign"], 2)
        self.mock_sleep.assert_called_once_with(1)

    def test_signed_url_wrong_object_path_retries_then_fails_closed(self):
        calls = {"sign": 0}

        def signed_url(*args, **kwargs):
            calls["sign"] += 1
            return {"url": "https://x.supabase.co/storage/v1/object/sign/"
                           "media-temp/generation/p2/r.mp4?token=t"}

        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"

        with patch("media_host.supabase_signed_url", side_effect=signed_url):
            with tempfile.TemporaryDirectory() as td:
                out = _client(opener).upload_media(
                    self._file(td), "generation/p1/r.mp4")
        self.assertIn("error", out)
        self.assertIn("path differs from uploaded object", out["error"])
        self.assertNotIn("url", out)
        self.assertEqual(out["signed_url_attempts"], 3)
        self.assertEqual(calls["sign"], 3)

    def test_signed_url_empty_token_fails_closed(self):
        def signed_url(*args, **kwargs):
            return {"url": "https://x.supabase.co/storage/v1/object/sign/"
                           "media-temp/generation/p1/r.mp4?token="}

        def opener(m, u, h, b):
            if "/object/list/" in u:
                return 200, json.dumps(
                    [{"name": "r.mp4", "metadata": {"size": 100}}])
            return 200, "{}"

        with patch("media_host.supabase_signed_url", side_effect=signed_url):
            with tempfile.TemporaryDirectory() as td:
                out = _client(opener).upload_media(
                    self._file(td), "generation/p1/r.mp4")
        self.assertIn("error", out)
        self.assertNotIn("url", out)
        self.assertEqual(out["signed_url_attempts"], 3)


class ApprovalPending(unittest.TestCase):
    def test_done_uploaded_creates_pending_record_and_ready(self):
        state = {"posts": [{"id": "p1", "channel": "snap",
                            "status": "MAKING",
                            "generation_status": "queued",
                            "generation_kind": "reel", "rights": "green"}],
                 "generation_jobs": [], "noveltyLedger": []}
        # asal chhoti MP4 probe pass kare aisi file mushkil hai offline;
        # _finish ko seedha jaancho probe bypass ke liye thumbnail kind
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "t.png")
            with open(path, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"x" * 100)
            result = {"generation_status": "done", "file": path,
                      "artifact": "t.png", "rights": "green"}
            out = generation_jobs.run_job(
                dict(state["posts"][0], generation_kind="thumbnail"),
                td, env={}, runners={"thumbnail": lambda i, o, e: result},
                uploader=lambda f, o: {
                    "url": "https://x.supabase.co/storage/v1/object/"
                           "sign/media-temp/" + o + "?token=t",
                    "bucket": "media-temp", "object_path": o,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(path)})
        self.assertEqual(out["generation_status"], "done")
        ap = out["approval_pending"]
        self.assertEqual(ap["status"], "pending")
        self.assertTrue(ap["sha256"].startswith("sha256-"))
        self.assertTrue(ap["remote_verified"])
        self.assertEqual(ap["rights"], "green")
        # state mein persist + thumbnail READY nahi banta
        supabase_sync.apply_job_result(state, "p1", out)
        post = state["posts"][0]
        self.assertEqual(post["approval_pending"]["sha256"], ap["sha256"])
        self.assertTrue(post["remote_verified"])
        self.assertNotEqual(post["status"], "READY")

    def test_remote_mismatch_rendered_not_done(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "t.png")
            with open(path, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"x" * 100)
            result = {"generation_status": "done", "file": path,
                      "artifact": "t.png"}
            out = generation_jobs.run_job(
                {"id": "p1", "channel": "snap",
                 "generation_kind": "thumbnail"},
                td, env={}, runners={"thumbnail": lambda i, o, e: result},
                uploader=lambda f, o: {
                    "url": "https://x.supabase.co/x", "bucket": "b",
                    "object_path": o, "remote_verified": False})
        self.assertEqual(out["generation_status"], "rendered")
        self.assertNotIn("approval_pending", out)


class ChotuQueueSync(unittest.TestCase):
    def test_pack_answers_merge_into_state_queue(self):
        state = {"posts": [], "aiQueue": [
            {"id": "q1", "question": "hook kya ho", "status": "pending"},
            {"id": "q2", "question": "plan batao", "status": "pending"}]}
        pack = {"prompts": [], "replyDrafts": [],
                "aiAnswers": [{"id": "q1", "question": "hook kya ho",
                               "answer": "ye hook", "provider": "Groq"}],
                "aiAnswersStatus": "DONE"}
        st, _summary = supabase_sync.merge_pack_into_state(state, pack)
        q = {x["id"]: x for x in st["aiQueue"]}
        self.assertEqual(q["q1"]["status"], "answered")
        self.assertEqual(q["q1"]["answer"], "ye hook")
        self.assertEqual(q["q2"]["status"], "pending")
        self.assertEqual(st["aiAnswersStatus"], "DONE")


class StorageGuard(unittest.TestCase):
    def test_make_reel_guarded(self):
        self.assertNotIn("make_reel.py", legacy_guard.LEGACY_SCRIPTS)  # dead katauti 24Dec
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin("make_reel.py", env={})
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin(
                "make_reel.py", env={"CM_ALLOW_LEGACY_MAKE": "1"})


if __name__ == "__main__":
    unittest.main()

"""Claude audit implementation (15 Dec): remote read-back, approval
pending record, Chotu queue sync merge, storage guard. Offline."""
import json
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


def _client(opener):
    return supabase_sync.SupabaseState(
        env={"SUPABASE_URL": "https://x.supabase.co",
             "SUPABASE_SERVICE_ROLE_KEY": "k"}, opener=opener)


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
        self.assertIn("make_reel.py", legacy_guard.LEGACY_SCRIPTS)
        with self.assertRaises(RuntimeError):
            legacy_guard.require_legacy_optin("make_reel.py", env={})
        legacy_guard.require_legacy_optin(
            "make_reel.py", env={"CM_ALLOW_LEGACY_MAKE": "1"})


if __name__ == "__main__":
    unittest.main()

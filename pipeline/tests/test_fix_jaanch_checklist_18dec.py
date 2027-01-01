"""18 Dec pre-push checklist reproductions: photo proof, quota, RamTech, D4 queue."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import ramtech_p0
import supabase_sync
import vision_models


class FixJaanchChecklistTests(unittest.TestCase):
    def test_done_reel_persists_photo_manifest_and_visual_review(self):
        state = {"posts": [{
            "id": "song-job",
            "channel": "snap",
            "generation_status": "queued",
            "generation_kind": "reel",
        }], "generation_jobs": []}
        manifest = [{
            "line_id": 0,
            "line": "Ek asli line",
            "status": "ready",
            "provider": "cloudflare-workers-ai",
            "model": "flux-2-klein-4b",
            "sha256": "a" * 64,
            "prompt_sha256": "b" * 64,
        }]
        reviews = [{
            "line_id": 0,
            "image_sha256": "c" * 64,
            "subject_match": True,
            "photorealistic": True,
            "detail_ok": True,
            "face_status": "uncropped",
            "natural_appearance": True,
            "anatomy_ok": True,
            "text_free": True,
            "route": "gemini",
        }]
        supabase_sync.apply_job_result(state, "song-job", {
            "generation_status": "done",
            "generation_kind": "reel",
            "media_url": "https://example.test/song.mp4",
            "photo_manifest": manifest,
            "visual_reviews": reviews,
        })
        post = state["posts"][0]
        self.assertEqual(post["photo_manifest"], manifest)
        self.assertEqual(post["visual_reviews"], reviews)

    def test_ramtech_ledger_skip_never_disappears(self):
        state = {"posts": [], "generation_jobs": [],
                 "noveltyLedger": "malformed"}
        result = ramtech_p0.weekly_seed(
            state, today=datetime.date(2026, 12, 21))
        self.assertIsInstance(result, list)
        rows = (state.get("posts") or []) + (
            state.get("generation_jobs") or [])
        ramtech_rows = [row for row in rows
                        if isinstance(row, dict)
                        and row.get("channel") == "ramtech"]
        self.assertTrue(ramtech_rows)
        self.assertTrue(any(
            row.get("generation_status") in ("hold", "blocked")
            or row.get("status") == "skipped"
            for row in ramtech_rows))

    def test_legacy_blocked_job_not_counted_as_missing(self):
        item = {
            "id": "legacy-photo",
            "channel": "snap",
            "generation_status": "blocked",
            "generation_error": "legacy photo_post signature",
            "generation_kind": "photo_post",
            "legacy_signature": "old",
        }
        state = {"posts": [item], "generation_jobs": []}
        queued = supabase_sync.find_queued_jobs(state)
        self.assertEqual(queued, [])
        self.assertEqual(item["generation_status"], "blocked")
        self.assertIn("legacy", item["generation_error"].lower())

    def test_queue_result_never_silently_removes_job(self):
        state = {"posts": [], "generation_jobs": [{
            "id": "ramtech-slot",
            "slot_id": "ramtech-slot",
            "channel": "ramtech",
            "generation_status": "blocked",
            "generation_error": "slot seed ledger mismatch",
            "generation_kind": "reel",
        }]}
        queued = supabase_sync.find_queued_jobs(state)
        self.assertEqual(queued, [])
        row = state["generation_jobs"][0]
        self.assertEqual(row["generation_status"], "blocked")
        self.assertTrue(row["generation_error"])

    def test_vision_model_names_and_cloudflare_backup_are_declared(self):
        self.assertEqual(
            vision_models.GEMINI_DAILY_REVIEW_MODEL_DEFAULT,
            "gemini-3.5-flash-lite")
        self.assertEqual(
            vision_models.GEMINI_JUDGE_REVIEW_MODEL_DEFAULT,
            "gemini-4-hydrogen")
        self.assertTrue(
            vision_models.CLOUDFLARE_VISION_MODEL_DEFAULT)
        self.assertEqual(
            vision_models.ZHIPU_VISION_MODEL,
            "zhipu-vision-retired")


if __name__ == "__main__":
    unittest.main()

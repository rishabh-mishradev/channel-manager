"""Fourth-run proof fixes: dispatch shorts, song proof, legacy veto, destinations."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import nightly_run
import reel_factory
import supabase_sync
import vision_models


class FourthRunProofTests(unittest.TestCase):
    def test_proof_dispatch_seeds_all_three_channel_shorts(self):
        state = {"posts": [], "generation_jobs": [], "usedSeedTopics": []}
        env = {
            "ENSURE_REEL_JOB": "true",
            "GENERATION_PROOF_BUNDLE": "true",
            "ENSURE_REEL_CHANNEL": "snap",
        }
        result = nightly_run.ensure_reel_job(state, env, force=True)
        ids = {post["channel"]: post["id"]
               for post in state["posts"] if isinstance(post, dict)}
        self.assertTrue(result["seeded"])
        self.assertEqual(set(ids), {"snap", "editing", "ramtech"})
        for channel in ("snap", "editing", "ramtech"):
            post = next(p for p in state["posts"]
                        if p.get("channel") == channel)
            self.assertEqual(post["destinations"],
                             ["youtube", "instagram"])

    def test_song_and_snap_proof_require_visual_reviews(self):
        manifest = [{
            "line_id": 0,
            "status": "ready",
            "provider": "cloudflare-workers-ai",
            "model": "flux-2-klein-4b",
            "sha256": "a" * 64,
            "prompt_sha256": "b" * 64,
        }]
        reviewable = {
            "generation_status": "done",
            "package_ready": True,
            "remote_verified": True,
            "approval_pending": True,
            "media_url": "https://example.test/reel.mp4",
            "photo_proof": manifest,
            "visual_reviews": [{
                "line_id": 0,
                "image_sha256": "c" * 64,
                "subject_match": True,
                "photorealistic": True,
                "detail_ok": True,
                "face_status": "uncropped",
                "natural_appearance": True,
                "anatomy_ok": True,
                "text_free": True,
            }],
        }
        snap = dict(reviewable, channel="snap", kind="reel")
        editing = dict(reviewable, channel="editing", kind="reel")
        ramtech = dict(reviewable, channel="ramtech", kind="reel")
        song = dict(reviewable, channel="snap", kind="reel",
                    song_outputs={
                        name: {
                            "upload_status": "uploaded",
                            "remote_verified": True,
                            "media_url": "https://example.test/" + name,
                        } for name in ("teaser", "long", "mp3")
                    })
        summary = {"proof_bundle_required": True,
                   "generation_jobs": [snap, editing, ramtech, song]}
        verdict = nightly_run.gate_verdict(summary, event="workflow_dispatch")
        self.assertEqual(verdict["exit_code"], 0, verdict)

        snap_missing = dict(snap)
        snap_missing["visual_reviews"] = []
        summary["generation_jobs"] = [
            snap_missing, editing, ramtech, song]
        verdict = nightly_run.gate_verdict(summary, event="workflow_dispatch")
        # Partial-pass niyam (25 Dec): snap atka, baaki ready —
        # run pass, snap retry wajah ke saath.
        self.assertEqual(verdict["exit_code"], 0, verdict)
        self.assertEqual(verdict["packages"]["snap"]["status"],
                         "STUCK")
        self.assertIn("Snap short missing verified visual review",
                      verdict["wajah"])

        song_missing = dict(song)
        song_missing["visual_reviews"] = []
        summary["generation_jobs"] = [snap, editing, ramtech, song_missing]
        verdict = nightly_run.gate_verdict(summary, event="workflow_dispatch")
        self.assertEqual(verdict["exit_code"], 0, verdict)
        self.assertEqual(verdict["packages"]["song"]["status"],
                         "STUCK")
        self.assertIn("song missing verified visual review",
                      verdict["wajah"])

    def test_legacy_blocked_job_is_never_auto_requeued(self):
        item = {
            "generation_status": "blocked",
            "generation_error": "legacy photo_post signature",
            "generation_kind": "photo_post",
            "legacy_signature": "old-2026",
        }
        state = {"posts": [item], "generation_jobs": []}
        queued = supabase_sync.find_queued_jobs(state)
        self.assertEqual(queued, [])
        self.assertEqual(item["generation_status"], "blocked")

    def test_model_preflight_missing_model_is_removed_from_vision_chain(self):
        preflight = [{
            "provider": "nvidia",
            "model": "nvidia/nemotron-nano-12b-v2-vl",
            "status": "missing",
        }, {
            "provider": "zhipu",
            "model": "glm-4.6v-flash",
            "status": "missing",
        }]
        routes = vision_models.active_vision_routes(
            {}, preflight_results=preflight)
        self.assertNotIn("nvidia-llama-vision", routes)
        self.assertNotIn("zhipu-vision", routes)
        self.assertIn("gemini", routes)

    def test_legacy_missing_destination_is_auto_filled(self):
        state = {"posts": [{
            "id": "legacy-test-reel",
            "channel": "snap",
            "generation_status": "queued",
            "generation_kind": "reel",
            "reel_kind": "bakchodi",
        }], "generation_jobs": []}
        queued = supabase_sync.find_queued_jobs(state)
        self.assertEqual(len(queued), 1)
        item = queued[0]["item"]
        self.assertEqual(item["destinations"], ["youtube", "instagram"])
        self.assertEqual(item["platform"], "both")

    def test_preview_and_approval_counts_follow_real_media_shape(self):
        # Run #81: approval_ready canonical reviewable_item se — poora
        # package (package_ready + remote_verified + approval + https).
        # preview_only card alag ginti hai, dono takraye nahi.
        summary = {
            "generation_jobs": [
                {"generation_status": "done", "approval_pending": True,
                 "preview_only": False, "package_ready": True,
                 "remote_verified": True,
                 "media_url": "https://example.test/review.mp4"},
                {"generation_status": "done", "approval_pending": False,
                 "preview_only": True,
                 "media_url": "https://example.test/preview.mp4"},
                {"generation_status": "done", "approval_pending": False,
                 "preview_only": False, "media_url": ""},
            ]
        }
        verdict = nightly_run.gate_verdict(
            summary, event="workflow_dispatch")
        self.assertEqual(verdict["approval_ready"], 1)
        self.assertEqual(verdict["preview_ready"], 1)


if __name__ == "__main__":
    unittest.main()

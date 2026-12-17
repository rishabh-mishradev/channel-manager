"""FrameWala render-job effect selection and result propagation."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj
import reel_factory as rf


class TestRenderedEffectWiring(unittest.TestCase):
    def test_selected_effect_reaches_renderer_and_result(self):
        with tempfile.TemporaryDirectory() as td:
            output = os.path.join(td, "rendered.mp4")
            with open(output, "wb") as stream:
                stream.write(b"test media placeholder")
            observed = {}

            def fake_render(job, lines, out_dir, audio_path=None):
                observed["effect"] = job.get("rendered_effect")
                return {
                    "file": output,
                    "status": "preview-ready",
                    "duration_sec": 4.0,
                    "quality": {"ok": True},
                    "visual_reviews": [],
                    "photo_manifest": [],
                    "component_fingerprints": [],
                    "background_source": "test",
                    "rendered_effect": job.get("rendered_effect"),
                }

            item = {
                "id": "framewala-effect-job",
                "channel": "editing",
                "generation_kind": "reel",
                "reel_kind": "editing",
                "format": "portrait_grade",
                "format_label": "Portrait grade",
                "lines": ["Raw photo", "Edited photo"],
                "effect_ledger": [],
            }
            with patch("reel_factory.render_with_meta",
                       side_effect=fake_render), \
                    patch("media_probe.probe_media",
                          return_value={"ok": True, "duration": 4.0}):
                result = gj._run_reel(item, td, env={})

            self.assertEqual(result["generation_status"], "done")
            self.assertEqual(observed["effect"]["format"], "portrait_grade")
            self.assertTrue(observed["effect"]["signature"].startswith(
                "render:v1:"))
            self.assertEqual(result["rendered_effect"], observed["effect"])

    def test_ffmpeg_renders_selected_transition_with_fixed_caption_position(self):
        from PIL import Image

        rendered = {
            "effect_id": "beat_pop", "format": "portrait_grade",
            "variant": 2,
            "signature": "render:v1:portrait_grade:beat_pop:002",
            "renderer": "pillow",
        }
        job = {
            "id": "framewala-transition-test", "kind": "editing",
            "channel": "editing", "format": "portrait_grade",
            "rendered_effect": rendered,
        }
        backgrounds = [
            Image.new("RGB", (rf.W, rf.H), (120, 40, 30)),
            Image.new("RGB", (rf.W, rf.H), (20, 90, 150)),
        ]

        with tempfile.TemporaryDirectory() as td, \
                patch("reel_factory.backgrounds",
                      return_value=(backgrounds, "test photo")), \
                patch("reel_factory.ensure_visual_reviews"), \
                patch("reel_factory.quality_gate",
                      return_value={"ok": True, "reasons": []}), \
                patch("reel_factory._component_fingerprints",
                      return_value=([], None)):
            meta = rf.render_with_meta(
                job, ["Before", "After"], td, line_seconds=2.0)

        self.assertTrue(meta["probe"]["ok"], meta)
        self.assertEqual(meta["status"], "preview-ready")
        self.assertEqual(meta["rendered_effect"], rendered)

    def test_queued_jobs_persist_distinct_rendered_effects(self):
        with tempfile.TemporaryDirectory() as td:
            def fake_render(job, lines, out_dir, audio_path=None):
                os.makedirs(out_dir, exist_ok=True)
                output = os.path.join(out_dir, "rendered.mp4")
                with open(output, "wb") as stream:
                    stream.write(job["id"].encode("utf-8"))
                return {
                    "file": output,
                    "status": "preview-ready",
                    "duration_sec": 4.0,
                    "quality": {"ok": True},
                    "visual_reviews": [],
                    "photo_manifest": [],
                    "component_fingerprints": [],
                    "rendered_effect": job["rendered_effect"],
                }

            state = {
                "posts": [{
                    "id": f"framewala-ledger-job-{index}",
                    "channel": "editing",
                    "generation_status": "queued",
                    "generation_kind": "reel",
                    "reel_kind": "editing",
                    "format": "portrait_grade",
                    "script": ["Before", "After"],
                } for index in (1, 2)],
                "generation_jobs": [],
                "effectCooldownLedger": [],
                "noveltyLedger": [],
                "assetRegistry": [],
            }

            def upload(path, object_path, bucket=None):
                return {
                    "url": "https://example.test/" + object_path,
                    "bucket": bucket or "media-temp",
                    "object_path": object_path,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(path),
                }

            with patch("reel_factory.render_with_meta",
                       side_effect=fake_render), \
                    patch("media_probe.probe_media",
                          return_value={"ok": True, "duration": 4.0,
                                        "width": 1080, "height": 1920}), \
                    patch("generation_jobs._media_audio_novelty_gate",
                          return_value={"ok": True}), \
                    patch("novelty_integration.reserve_before_generation",
                          return_value={"ok": True,
                                        "reservation_id": "test-reservation",
                                        "lease_version": 1,
                                        "candidate": {}}), \
                    patch("novelty_integration.commit_after_generation",
                          return_value={"ok": True}):
                rows = gj.run_queued_jobs(
                    state, td, env={"POSTING_ENABLED": "false"},
                    runners={"reel": gj._run_reel},
                    uploader=upload, limit=2)

            self.assertEqual(len(rows), 2)
            self.assertTrue(all(
                row["generation_status"] == "done" for row in rows), rows)
            signatures = [
                entry["combo_key"]
                for entry in state["effectCooldownLedger"]
            ]
            self.assertEqual(len(signatures), 2)
            self.assertEqual(len(set(signatures)), 2)
            self.assertTrue(all(sig.startswith("render:v1:portrait_grade:")
                                for sig in signatures))


if __name__ == "__main__":
    unittest.main()

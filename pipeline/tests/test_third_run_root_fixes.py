import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import gen_images
import model_preflight
import reel_factory
import snap_engine
import vision_models
from PIL import Image


class ThirdRunRootFixTests(unittest.TestCase):
    def test_only_flux_2_is_a_photo_generation_route(self):
        image = b"\xff\xd8\xff" + b"x" * gen_images.MIN_IMAGE_BYTES
        attempted = []

        def route(url, data=None, headers=None, timeout=180,
                  max_bytes=gen_images.MAX_JSON_BYTES):
            attempted.append(url)
            if "flux-2-klein-4b" in url:
                raise RuntimeError("model unavailable")
            return json.dumps({
                "result": {"image": __import__("base64").b64encode(
                    image).decode("ascii")}
            }).encode()

        with patch.object(gen_images, "_urlopen", side_effect=route), \
             patch.object(
                 gen_images, "_post",
                 side_effect=lambda url, *args, **kwargs: (
                     attempted.append(url),
                     (_ for _ in ()).throw(RuntimeError("fallback called")))[1]), \
             patch.dict(os.environ, {
                 "CLOUDFLARE_ACCOUNT_ID": "account",
                 "CLOUDFLARE_API_TOKEN": "token"
             }):
            with self.assertRaises(RuntimeError):
                gen_images.cloudflare("ordinary Indian person", 768, 1344, 2)
        # 19 Dec audit: Schnell fallback band (proof reject).
        self.assertEqual(len(attempted), 1)
        self.assertIn("flux-2-klein-4b", attempted[0])

    def test_unverified_legacy_photo_provenance_is_not_backfilled(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.jpg")
            image = Image.new("RGB", (80, 160), "gray")
            image.save(path, format="JPEG")
            with open(path + ".route", "w", encoding="utf-8") as handle:
                handle.write("cloudflare")
            ok, reason = reel_factory._backfill_cached_line_photo(
                path, "cloudflare", {"cloudflare"})
            self.assertFalse(ok)
            self.assertIn("regenerate", reason)
            self.assertFalse(os.path.exists(path + ".json"))

    def test_photo_manifest_requires_exact_cloudflare_model_and_hashes(self):
        line = "Abhi shok ke liye likhta hu"
        prompt = gen_images._subject_lock_prompt(
            "real-life photograph of the exact subject, "
            "same adult Indian person, " + line)
        valid = {
            "line_id": 0, "line": line, "status": "ready",
            "route": "cloudflare",
            "provider": "cloudflare-workers-ai",
            "model": "flux-2-klein-4b",
            "sha256": "a" * 64,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "prompt": prompt,
        }
        self.assertEqual(
            reel_factory._photo_manifest_problems([valid], [line]), [])
        for field, value in (("model", "flux-1-schnell"),
                             ("provider", "unknown"),
                             ("sha256", ""),
                             ("prompt_sha256", "0" * 64)):
            invalid = dict(valid, **{field: value})
            self.assertTrue(
                reel_factory._photo_manifest_problems([invalid], [line]),
                field)

    def test_visual_gate_rejects_bad_anatomy_ai_look_and_on_image_text(self):
        image = Image.new("RGB", (80, 160), "gray")
        key = reel_factory.photo_review_key(image)
        base = {
            "line_id": 0, "image_sha256": key,
            "subject_match": True, "photorealistic": True,
            "face_status": "uncropped", "detail_ok": True,
            "anatomy_ok": True, "natural_appearance": True,
            "text_free": True,
        }
        for field, value in (("anatomy_ok", False),
                             ("natural_appearance", False),
                             ("text_free", False)):
            _, reasons = reel_factory._visual_review_gate(
                [image], ["line"], "song", [dict(base, **{field: value})])
            self.assertTrue(reasons, field)

    def test_review_parser_requires_new_quality_verdict_fields(self):
        verdict = {
            "subject_match": True, "photorealistic": True,
            "face_status": "uncropped", "detail_ok": True,
            "anatomy_ok": True, "natural_appearance": True,
            "text_free": True, "reason": "clear",
        }
        self.assertIsNotNone(
            reel_factory._parse_vision_verdict(json.dumps(verdict)))
        del verdict["anatomy_ok"]
        self.assertIsNone(
            reel_factory._parse_vision_verdict(json.dumps(verdict)))

    def test_vision_models_are_live_chain_defaults(self):
        self.assertEqual(vision_models.NVIDIA_LLAMA_VISION_MODEL_DEFAULT,
                         "nvidia/nemotron-3.5-super-vl-120b-a12b")
        self.assertNotEqual(vision_models.NVIDIA_LLAMA_VISION_MODEL_DEFAULT,
                            "meta/llama-3.2-90b-vision-instruct")
        def fake_models(url, headers):
            return {"data": [
                {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b"},
                {"id": "glm-4.6v-flash"},
            ]}

        with patch.object(model_preflight, "_get_json",
                          side_effect=fake_models):
            wanted = model_preflight.run({
                "NVIDIA_API_KEY": "test",
                "ZHIPU_API_KEY": "test",
            })
        self.assertIn("nvidia/nemotron-3.5-super-vl-120b-a12b",
                      [r["model"] for r in wanted])

    def test_nightly_limit_can_fit_three_channels_plus_song(self):
        limits = snap_engine.nightly_limits({
            "GENERATION_JOBS_LIMIT": "4",
            "SNAP_JOBS_PER_NIGHT": "2",
            "EDITING_JOBS_PER_NIGHT": "1",
            "RAMTECH_JOBS_PER_NIGHT": "1",
        })
        self.assertEqual(limits["total"], 4)
        self.assertEqual(limits["per_channel"],
                         {"snap": 2, "editing": 1, "ramtech": 1})
        with open(os.path.join(os.path.dirname(__file__), "..",
                               "..", ".github", "workflows", "nightly.yml"),
                  encoding="utf-8") as handle:
            workflow = handle.read()
        self.assertIn("local_weekday=$(TZ=Asia/Kolkata date +%u)", workflow)
        self.assertIn("export GENERATION_JOBS_LIMIT=4", workflow)
        self.assertIn("export GENERATION_JOBS_LIMIT=3", workflow)
        self.assertIn("GENERATION_PROOF_BUNDLE", workflow)

    def test_dispatch_proof_gate_requires_all_four_remote_review_assets(self):
        import nightly_run

        reviewable = {
            "generation_status": "done",
            "package_ready": True,
            "remote_verified": True,
            "approval_pending": True,
            "media_url": "https://example.test/reel.mp4",
            "photo_proof": [{
                "line_id": 0,
                "status": "ready", "provider": "cloudflare-workers-ai",
                "model": "flux-2-klein-4b", "sha256": "a" * 64,
                "prompt_sha256": "b" * 64,
            }],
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
        jobs = [
            dict(reviewable, channel="snap", kind="reel"),
            # 18 Dec gate: editing real-photo proof + visual
            # review lazmi hai, isliye proof rakha hai.
            dict(reviewable, channel="editing", kind="reel"),
            # A13 (24 Dec): RamTech photo proof bhi lazmi hai.
            dict(reviewable, channel="ramtech", kind="reel"),
            dict(reviewable, channel="snap", kind="reel",
                 song_outputs={
                     name: {"upload_status": "uploaded",
                            "remote_verified": True,
                            "media_url": "https://example.test/" + name}
                     for name in ("teaser", "long", "mp3")
                 }),
        ]
        summary = {"proof_bundle_required": True, "generation_jobs": jobs}
        verdict = nightly_run.gate_verdict(summary, event="workflow_dispatch")
        self.assertEqual(verdict["exit_code"], 0, verdict)
        self.assertIn("four-item proof bundle", verdict["wajah"])

        summary["generation_jobs"] = jobs[:-1]
        verdict = nightly_run.gate_verdict(summary, event="workflow_dispatch")
        # Partial-pass: gaana STUCK wajah ke saath, baaki ready.
        self.assertEqual(verdict["exit_code"], 0, verdict)
        self.assertEqual(verdict["packages"]["song"]["status"],
                         "STUCK")
        self.assertIn("song video package", verdict["wajah"])

        # Editing bina real-photo proof gate pass nahi hoga.
        no_proof = [dict(j) for j in jobs]
        no_proof[1]["photo_proof"] = []
        summary["generation_jobs"] = no_proof
        verdict = nightly_run.gate_verdict(summary, event="workflow_dispatch")
        self.assertEqual(verdict["exit_code"], 0, verdict)
        self.assertEqual(verdict["packages"]["editing"]["status"],
                         "STUCK")
        self.assertIn("editing short missing verified real-photo proof",
                      verdict["wajah"])

    def test_hindi_song_payload_uses_singing_pronunciation(self):
        import song_factory
        import reel_factory as rf

        record = song_factory.canonical_lyrics_record(
            ["Abhi shok ke liye likhta hu"], "Test song")
        singing = [row["singing_text"] for row in record["lines"]]
        payload = rf.ace_payload(singing, env={})
        self.assertIn("अभी शौक के लिए लिखता हूँ", payload["lyrics"])
        self.assertIn("clear Hindi pronunciation", payload["style"])
        self.assertFalse(payload["chorus_repeat"])


if __name__ == "__main__":
    unittest.main()

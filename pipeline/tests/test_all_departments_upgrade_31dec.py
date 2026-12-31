"""All-departments upgrade tests (31 Dec 2026):
1. song_video: supersampled 30fps smoothstep zoompan + filmic grading.
2. song_video + reel_factory captions: crisp borderw=4 + smoothstep fade.
3. supabase_sync.apply_job_result: job-only done item materializes READY post.
4. Every kind line_prompt passes subject-lock gate + hands-out-of-frame poses.
5. ace_apply.remote_song_proof_ok: carry-forward remote proof pass rule.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import ace_apply as aa
import gen_images as gi
import reel_factory as rf
import song_video as sv
import supabase_sync as ss


class AllDepartmentsUpgradeTest(unittest.TestCase):
    def test_song_motion_vf_uses_30fps_zoompan_and_grading(self):
        vf = sv._song_motion_vf(1080, 1920, 0, 4.0, "drawtext=text=hi")
        self.assertTrue("scale=1620:2880:flags=lanczos" in vf)
        self.assertTrue("zoompan=" in vf)
        self.assertTrue(":s=1080x1920:fps=30" in vf)
        self.assertTrue("drawtext=text=hi" in vf)
        self.assertTrue("eq=saturation=1.10:contrast=1.05" in vf)

    def test_song_and_reel_captions_use_crisp_outline_and_smoothstep(self):
        with tempfile.TemporaryDirectory() as tmp:
            sc = sv._drawtext_chain("yaad aati hai", 3.0, tmp, 1080, 1920)
            self.assertTrue("borderw=4:bordercolor=black@0.85" in sc)
            self.assertTrue("shadowcolor=black@0.92" in sc)
            self.assertTrue("0xFFD166" in sc)
            self.assertTrue("0xFFF8EB" in sc)
            self.assertTrue("*(3-2*(" in sc)

            rc = rf._drawtext_chain({"kind": "shayari"}, "yaad aati hai",
                                    3.0, tmp)
            self.assertTrue("borderw=4:bordercolor=black@0.85" in rc)
            self.assertTrue("shadowcolor=black@0.92" in rc)
            self.assertTrue("0xFFD166" in rc)
            self.assertTrue("0xFFF8EB" in rc)

    def test_every_kind_line_prompt_passes_subject_lock_gate(self):
        # Run96 jad: shayari lock mein "adult" nahi tha — gate har line
        # par "subject lock prompt missing" deta tha aur saare shayari
        # reels blocked ho jate the.
        for kind in ("snap", "song", "shayari", "bakchodi", "ramtech"):
            for idx in range(4):
                prompt = gi.canonical_prompt(
                    rf.line_prompt(kind, idx, "yaad aati hai"))
                low = prompt.lower()
                self.assertTrue(
                    "real-life photograph of the exact subject" in low,
                    kind + " line " + str(idx))
                self.assertTrue("same adult indian" in low,
                                kind + " line " + str(idx))
            gi.validate_real_photo_prompt(prompt)

    def test_line_scenes_keep_hands_out_of_frame(self):
        # Run96 jad: hands-on-face poses visual review mein fuse fingers
        # par block hote the — risky poses hata diye.
        for kind, scenes in rf.LINE_SCENES.items():
            for scene in scenes:
                low = scene.lower()
                self.assertFalse("head in his hands" in low, kind)
                self.assertFalse("hand on his chest" in low, kind)

    def test_remote_song_proof_rule(self):
        proof = {
            "teaser": {"upload_status": "uploaded", "remote_verified": True,
                       "media_url": "https://cdn.example.com/t.mp4"},
            "long": {"upload_status": "uploaded", "remote_verified": True,
                     "media_url": "https://cdn.example.com/l.mp4"},
            "mp3": {"upload_status": "uploaded", "remote_verified": True,
                    "media_url": "https://cdn.example.com/s.mp3"},
        }
        job = {"id": "snap-song-2026-W53", "generation_status": "done",
               "approval_pending": True, "song_outputs": proof}
        self.assertTrue(aa.remote_song_proof_ok(job))
        # local-only / unverified media par pass nahi (gate dheela nahi)
        bad = dict(job, song_outputs=dict(
            proof, mp3={"upload_status": "uploaded",
                        "remote_verified": False,
                        "media_url": "https://cdn.example.com/s.mp3"}))
        self.assertFalse(aa.remote_song_proof_ok(bad))
        self.assertFalse(aa.remote_song_proof_ok(
            dict(job, song_outputs={"teaser": proof["teaser"]})))
        self.assertFalse(aa.remote_song_proof_ok(
            dict(job, approval_pending=None, remote_verified=False)))

    def test_apply_job_result_materializes_ready_post_from_job_only(self):
        sha = "sha256-" + "a" * 64
        st = {
            "posts": [],
            "generation_jobs": [
                {
                    "id": "snap-song-2026-W53",
                    "channel": "snap",
                    "kind": "song",
                    "generation_kind": "song_reel",
                    "topic": "Baarish aur chai",
                    "generation_status": "queued",
                }
            ],
        }
        res = {
            "generation_status": "done",
            "kind": "song_reel",
            "media_url": "https://cdn.example.com/teaser.mp4",
            "video_url": "https://cdn.example.com/long.mp4",
            "audio_url": "https://cdn.example.com/song.mp3",
            "media_sha256": sha,
            "media_bytes": 123456,
            "remote_verified": True,
            "approval_pending": {
                "status": "pending",
                "probe_ok": True,
                "remote_verified": True,
            },
            "song_outputs": {
                "teaser": {
                    "media_url": "https://cdn.example.com/teaser.mp4",
                    "upload_status": "uploaded",
                    "remote_verified": True,
                },
                "long": {
                    "media_url": "https://cdn.example.com/long.mp4",
                    "upload_status": "uploaded",
                    "remote_verified": True,
                },
                "mp3": {
                    "media_url": "https://cdn.example.com/song.mp3",
                    "upload_status": "uploaded",
                    "remote_verified": True,
                },
            },
        }
        touched = ss.apply_job_result(st, "snap-song-2026-W53", res)
        self.assertEqual(touched, 2)
        self.assertEqual(len(st["posts"]), 1)
        post = st["posts"][0]
        self.assertEqual(post["id"], "snap-song-2026-W53")
        self.assertEqual(post["status"], "READY")
        self.assertEqual(post["generation_lifecycle"], "ready")
        self.assertEqual(post["media_url"],
                         "https://cdn.example.com/teaser.mp4")
        self.assertTrue(post["caption"])
        self.assertTrue(post["description"])
        self.assertTrue(post["tags"])


if __name__ == "__main__":
    unittest.main()

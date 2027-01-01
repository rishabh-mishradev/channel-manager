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
import motion_graphics as mg
import provider_quota as pq
import real_photo_rules as rpr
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

    def test_subject_lock_single_source_and_line_prompt_fail_fast(self):
        self.assertEqual(rpr.subject_lock_missing(
            "real-life photograph of the exact subject, same adult Indian man"),
            [])
        missing = rpr.subject_lock_missing("same Indian man only")
        self.assertEqual(len(missing), 2)
        # har kind ka prompt gate ke lock phrases rakhta hai
        for kind in ("snap", "song", "shayari", "bakchodi", "ramtech"):
            p = rf.line_prompt(kind, 0, "yaad aati hai")
            self.assertEqual(rpr.subject_lock_missing(p), [], kind)

    def test_motion_graphics_overlay_chain(self):
        chain = mg.final_overlay_chain(30, 1080, 1920, accent="0xFFD166")
        self.assertTrue("drawbox=" in chain)
        self.assertTrue("min(1,t/30.00)" in chain)
        self.assertTrue("vignette=PI/9" in chain)
        self.assertTrue("fade=t=in:st=0:d=0.15" in chain)
        self.assertEqual(mg.final_overlay_chain(0, 1080, 1920), "")
        self.assertEqual(mg.accent_for("snap"), "0xFFD166")
        self.assertEqual(mg.accent_for("RamTech"), "0x4DA3FF")
        self.assertEqual(mg.accent_for("FrameWala"), "0xB388FF")
        # final video filter mein motion layer judta hai (simple fallback nahi)
        f = rf._final_video_filter(
            1, [], "0:v", "", simple=False, total=12.5,
            accent="0xFFD166")
        self.assertTrue("drawbox=" in f)
        self.assertTrue("[vout]" in f)
        simple_f = rf._final_video_filter(1, [], "0:v", "", simple=True)
        self.assertFalse("drawbox=" in simple_f)

    def test_ready_posts_repair_from_verified_done_jobs(self):
        proof = {
            "teaser": {"upload_status": "uploaded", "remote_verified": True,
                       "media_url": "https://cdn.example.com/t.mp4"},
            "long": {"upload_status": "uploaded", "remote_verified": True,
                     "media_url": "https://cdn.example.com/l.mp4"},
            "mp3": {"upload_status": "uploaded", "remote_verified": True,
                    "media_url": "https://cdn.example.com/s.mp3"},
        }
        st = {"posts": [], "generation_jobs": [
            {"id": "snap-song-2026-W53", "channel": "snap",
             "kind": "song", "generation_kind": "song_reel",
             "reel_kind": "song", "generation_status": "done",
             "approval_pending": True, "remote_verified": True,
             "media_url": "https://cdn.example.com/t.mp4",
             "topic": "Baarish", "song_outputs": proof},
            # proof adhoora -> post nahi banta
            {"id": "snap-reel-unproven", "channel": "snap",
             "kind": "reel", "generation_status": "done",
             "approval_pending": True, "remote_verified": False,
             "media_url": "https://cdn.example.com/x.mp4"},
            {"id": "snap-reel-thumb", "channel": "snap",
             "kind": "thumbnail", "generation_status": "done",
             "approval_pending": True, "remote_verified": True,
             "media_url": "https://cdn.example.com/x.jpg"},
        ]}
        self.assertEqual(ss.ensure_ready_posts_from_jobs(st), 1)
        self.assertEqual(len(st["posts"]), 1)
        post = st["posts"][0]
        self.assertEqual(post["id"], "snap-song-2026-W53")
        self.assertEqual(post["status"], "READY")
        self.assertTrue(post["caption"])
        # dobaara chalane par duplicate nahi
        self.assertEqual(ss.ensure_ready_posts_from_jobs(st), 0)

    def test_scene_director_line_ke_hisaab_se(self):
        import scene_director as sd
        rain = sd.direct("shayari", "baarish mein teri yaad aati hai")
        self.assertTrue(rain and "rain" in rain)
        self.assertTrue("umbrella" in rain)
        chai = sd.direct("song", "chai ki chuski aur teri baatein")
        self.assertTrue(chai and "chai" in chai)
        night = sd.direct("shayari", "raat ki tanhai mein")
        self.assertTrue(night and "night" in night)
        station = sd.direct("song", "station par chhod aaya")
        self.assertTrue(station and "railway platform" in station)
        maa = sd.direct("song", "maa ke haath ka khana")
        self.assertTrue(maa and "mother" in maa)
        self.assertTrue(sd.direct("shayari", "kuch bhi random") is None)
        # line_prompt ab line ke scenario ko use karta hai
        p_rain = rf.line_prompt("shayari", 0, "baarish mein teri yaad")
        self.assertTrue("rain" in p_rain and "umbrella" in p_rain)
        p_plain = rf.line_prompt("shayari", 0, "kuch bhi random")
        self.assertTrue("river steps" in p_plain)
        # hands out of frame par five-finger hands prompt nahi
        self.assertFalse("five-finger" in p_rain.lower())
        self.assertTrue("hands out of frame" in p_rain.lower())
        self.assertEqual(rpr.subject_lock_missing(p_rain), [])
        self.assertTrue(len(p_rain) <= 2000)
        # lambi line (1500 chars) bhi chalegi, prompt seema mein
        p_long = rf.line_prompt("song", 1, "baarish " + "x" * 1500)
        self.assertTrue(len(p_long) <= 2000)

    def test_motion_graphics_title_badge_layers(self):
        import tempfile
        font = rf._caption_font_path("song", "Baarish")
        with tempfile.TemporaryDirectory() as d:
            chain = mg.final_overlay_chain(
                30, 1080, 1920, accent="0xFFD166", title="Baarish wali raat",
                subtitle="SnapBakchod", font=font, text_dir=d, kind="song")
            self.assertTrue("drawtext=" in chain)
            self.assertTrue("mg_title.txt" in chain)
            self.assertTrue("mg_badge.txt" in chain)
            self.assertTrue("noise=alls=4:allf=t" in chain)
            self.assertTrue(os.path.isfile(os.path.join(d, "mg_title.txt")))
            badge_txt = open(os.path.join(d, "mg_badge.txt"),
                             encoding="utf-8").read()
            self.assertEqual(badge_txt, "SnapBakchod")
            # title file mein title hi hai, script/hook nahi
            title_txt = open(os.path.join(d, "mg_title.txt"),
                             encoding="utf-8").read()
            self.assertEqual(title_txt, "Baarish wali raat")

    def test_limits_ab_model_ki_asli_seema_par(self):
        import song_factory as sf
        import song_audio_quality as saq
        import song_video as sv
        import song_lyric_alignment as sla
        self.assertEqual(sf.SONG_MAX_DURATION_SEC, 600)
        self.assertEqual(sv.LONG_MAX_SEC, 600.0)
        self.assertEqual(saq._MAX_DURATION_DEFAULT, 600.0)
        self.assertEqual(sf.MAX_LINES, 2000)
        self.assertEqual(sla._MAX_LINES, 2000)
        self.assertEqual(sv.MAX_BG_COUNT, 2000)
        # ACE payload 600s allowed, 601 reject
        lines = ["dil ki baat" for _ in range(4)]
        p = rf.ace_payload(lines, duration=600, env={})
        self.assertTrue(p["duration"] >= 45)
        with self.assertRaises(ValueError):
            rf.ace_payload(lines, duration=601, env={})

    def test_quota_caps_have_room_for_full_night(self):
        # run96: gemini 190/100 par exhausted, local 39/40 par 4 reels wait
        # workflow env override se (code default tests ke liye wahi)
        env = {"QUOTA_CAP_GEMINI": "400", "QUOTA_CAP_LOCAL": "120",
               "QUOTA_CAP_CLOUDFLARE_FLUX": "40"}
        self.assertEqual(pq.route_cap("gemini", env), 400)
        self.assertEqual(pq.route_cap("local", env), 120)
        self.assertEqual(pq.route_cap("cloudflare_flux", env), 40)
        self.assertEqual(pq.route_cap("gemini", {}),
                         pq.DAILY_CAPS["gemini"])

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


    # ---------- Run97 (1 Jan 2027) behaviour tests ----------
    def test_mp4_probe_remote_proof_only_for_carried(self):
        import media_probe as mpr
        song = {
            "id": "snap-song-carry", "channel": "snap", "kind": "song",
            "generation_status": "done", "carried_forward": True,
            "remote_verified": True, "package_ready": True,
            "approval_pending": True,
            "media_url": "https://cdn.example.com/teaser.mp4",
            "song_outputs": {
                k: {"media_url": f"https://cdn.example.com/{k}",
                    "upload_status": "uploaded", "remote_verified": True}
                for k in ("teaser", "long", "mp3")}}
        reel = {
            "id": "test-reel-carry", "channel": "ramtech", "kind": "reel",
            "generation_status": "done", "carried_forward": True,
            "remote_verified": True, "package_ready": True,
            "approval_pending": True,
            "media_url": "https://cdn.example.com/reel.mp4"}
        ok, why = mpr.probe_remote_or_local(
            {"generation_jobs": [song, reel]})
        self.assertTrue(ok)
        self.assertTrue("carry-forward remote proof" in why)
        # Naya render bina local MP4 fail
        fresh = dict(reel)
        fresh["carried_forward"] = False
        ok2, why2 = mpr.probe_remote_or_local(
            {"generation_jobs": [fresh]})
        self.assertFalse(ok2)
        self.assertTrue("local MP4" in why2)
        # Naya song bina local MP3 fail
        fresh_song = dict(song)
        fresh_song["carried_forward"] = False
        ok3, _ = mpr.probe_remote_or_local(
            {"generation_jobs": [fresh_song]},
            local_mp4=["a.mp4"], local_mp3=[])
        self.assertFalse(ok3)
        ok4, _ = mpr.probe_remote_or_local(
            {"generation_jobs": [fresh_song]},
            local_mp4=["a.mp4"], local_mp3=["a.mp3"])
        self.assertTrue(ok4)
        # Carried par adhoora remote proof fail
        bad = dict(reel)
        bad["remote_verified"] = False
        ok5, _ = mpr.probe_remote_or_local(
            {"generation_jobs": [bad]})
        self.assertFalse(ok5)

    def test_gate_carried_only_partial_and_counts(self):
        import nightly_run as nr

        sha = "a" * 64
        prov = next(iter(nr._approved_pm()))
        proof = [{"line_id": 0, "status": "ready", "provider": prov[0],
                  "model": prov[1], "sha256": sha,
                  "prompt_sha256": sha}]
        vrev = [{"line_id": 0, "image_sha256": sha,
                 "subject_match": True, "photorealistic": True,
                 "detail_ok": True, "natural_appearance": True,
                 "anatomy_ok": True, "text_free": True,
                 "face_status": "not_present"}]

        def ready(jid, ch, kind, carried):
            j = {"id": jid, "channel": ch, "kind": kind,
                 "generation_status": "done", "package_ready": True,
                 "remote_verified": True, "approval_pending": True,
                 "media_url": f"https://cdn.example.com/{jid}.mp4",
                 "photo_proof": proof, "visual_reviews": vrev,
                 "carried_forward": carried}
            if kind == "song":
                j["song_outputs"] = {
                    k: {"media_url": f"https://cdn.example.com/{k}",
                        "upload_status": "uploaded",
                        "remote_verified": True}
                    for k in ("teaser", "long", "mp3")}
            return j

        jobs = [ready("t-snap", "snap", "reel", True),
                ready("t-edit", "editing", "reel", True),
                ready("t-ram", "ramtech", "reel", True),
                ready("snap-song-W53", "snap", "song", True),
                {"id": "ram-reel-new", "channel": "ramtech",
                 "kind": "reel", "generation_status": "blocked",
                 "reason_code": "VISION_DEAD",
                 "generation_error": "vision model mara hai"}]
        g = nr.gate_verdict({"proof_bundle_required": True,
                             "generation_jobs": jobs})
        self.assertEqual(g.get("verdict"), "partial_pass")
        self.assertEqual(g.get("exit_code"), 0)
        self.assertEqual(g.get("current_approval_ready"), 0)
        self.assertEqual(g.get("carry_forward_approval_ready"), 4)
        self.assertEqual(len(g.get("current_blocked") or []), 1)
        b = g["current_blocked"][0]
        self.assertEqual(b.get("id"), "ram-reel-new")
        self.assertEqual(b.get("reason_code"), "VISION_DEAD")
        self.assertTrue("vision model mara" in b.get("wajah", ""))
        self.assertEqual(g.get("current_queued"), [])

    def test_classify_vision_dead_beats_quota_text(self):
        import generation_jobs as gj
        code, wait = gj.classify_reason(
            "visual review producer fail: line 0: vision model mara hai "
            "— koi vision route verdict nahi de paya: gemini HTTP 429 "
            "exceeded your current quota")
        self.assertEqual((code, wait), ("VISION_DEAD", False))

    def test_preflight_cloudflare_openai_envelope_verdict(self):
        import json
        import model_preflight as pf
        verdict = {"subject_match": True, "photorealistic": True,
                   "detail_ok": True, "natural_appearance": True,
                   "anatomy_ok": True, "text_free": True,
                   "face_status": "uncropped", "reason": "ok"}
        payload = {"success": True, "result": {"choices": [
            {"message": {"content": json.dumps(verdict)}}]}}
        pf.reset_live_call_budget()
        live = pf.live_probe_result(
            "cloudflare", pf.CLOUDFLARE_VISION_MODEL_DEFAULT,
            {"CLOUDFLARE_ACCOUNT_ID": "acc",
             "CLOUDFLARE_API_TOKEN": "tok"},
            opener=lambda req, timeout=None: json.dumps(payload).encode())
        self.assertTrue(isinstance(live, dict))
        self.assertEqual(live.get("status"), "alive")



if __name__ == "__main__":
    unittest.main()

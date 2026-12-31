"""Hissa C (24 Dec 2026) vyavhaar test — C1-C52 ke code-fix saboot.
Source-grep nahi, asal vyavhaar: taala todne wala badlav yahan pakda
jayega (C48)."""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


class Pronunciation(unittest.TestCase):
    def test_c1_nayi_lyric_map_se_pass(self):
        import song_factory as sf
        r = sf.canonical_lyrics_record(
            ["aaj dil mein dard hai", "kal phir subah hogi",
             "teri yaadein saath hain", "muskurahat laut aayegi"], "T")
        self.assertEqual(r["status"], "approved-lyrics")
        self.assertEqual(r["unknown_words"], [])
        self.assertGreater(len(sf.WORD_PRONUNCIATION), 200)

    def test_c1_anjaan_shabd_review_sujhav(self):
        import song_factory as sf
        r = sf.canonical_lyrics_record(["dil mein zqxwv hai"], "T")
        self.assertEqual(r["status"], "needs-pronunciation-review")
        self.assertIn("zqxwv", r["unknown_words"])
        # owner approve karte hi pass (C2 backend raasta)
        r2 = sf.canonical_lyrics_record(
            ["dil mein zqxwv hai"], "T",
            approved_word_map={"zqxwv": "ज़क़्सव"})
        self.assertEqual(r2["status"], "approved-lyrics")

    def test_c2_state_map_run_item_mein(self):
        import generation_jobs as gj
        item = {"id": "s1", "channel": "snap"}
        state = {"pronunciation_approved": {"zqxwv": "ज़क़्सव"}}
        run = gj._prepare_run_item(item, state, "song", "s1", [], [])
        self.assertEqual(run["pronunciation_approved"]["zqxwv"], "ज़क़्सव")

    def test_c3_ek_map_ek_cap(self):
        import reel_factory as rf
        import song_factory as sf
        self.assertIs(rf._WORD_PRONUNCIATION, sf.WORD_PRONUNCIATION)
        self.assertIs(rf._PRONUNCIATION, sf.LINE_PRONUNCIATION)
        with self.assertRaises(ValueError):
            rf.ace_lyrics_pronunciation(["x" * 501])
        with self.assertRaises(ValueError):
            rf.ace_lyrics_pronunciation(["y" * 51])

    def test_c4_header_singing_lines(self):
        import generation_jobs as gj
        item = {"lines": ["[Verse]", "aaj dil", "[Chorus]", "kal subah"],
                "singing_lines": ["", "आज दिल", "", "कल सुबह"]}
        self.assertEqual(
            gj._align_singing_lines(item, ["aaj dil", "kal subah"]),
            ["आज दिल", "कल सुबह"])
        item2 = {"singing_lines": ["आज दिल", "कल सुबह"]}
        self.assertEqual(
            gj._align_singing_lines(item2, ["aaj dil", "kal subah"]),
            ["आज दिल", "कल सुबह"])


class LyricGate(unittest.TestCase):
    def test_c6_extra_line_fail_chorus_pass(self):
        from song_vocal_quality import _lyric_match
        lines = ["aaj dil mein dard hai", "kal phir subah hogi"]
        good = [{"word": w} for w in
                "aaj dil mein dard hai kal phir subah hogi".split()]
        self.assertEqual(_lyric_match(lines, good)["score"], 1.0)
        extra = good + [{"word": w} for w in
                        "bilkul alag galat line yahan gayi".split()]
        r = _lyric_match(lines, extra)
        self.assertEqual(r["extra_words"], 6)
        self.assertFalse(r["extra_gate_pass"])  # gate fail = pass nahi
        chorus = [{"word": w} for w in
                  ("aaj dil mein dard hai kal phir subah hogi " * 2).split()]
        rc = _lyric_match(lines * 2, chorus)
        self.assertEqual(rc["score"], 1.0)
        self.assertTrue(rc["extra_gate_pass"])

    def _words(self, spec):
        return [{"word": w, "start": a, "end": b} for w, a, b in spec]

    def test_c7_overlap_tolerance(self):
        from song_lyric_alignment import align_reference_lyrics
        lines = ["aaj dil hai", "kal subah hogi"]
        w = self._words([("aaj", 0, .4), ("dil", .37, .8), ("hai", .8, 1.2),
                         ("kal", 1.5, 1.9), ("subah", 1.9, 2.4),
                         ("hogi", 2.4, 2.8)])
        self.assertEqual(align_reference_lyrics(lines, w, 10)["status"],
                         "ALIGNED")  # 30ms overlap pass
        w[1]["start"] = 0.0  # 400ms overlap
        r = align_reference_lyrics(lines, w, 10)
        self.assertNotEqual(r["status"], "ALIGNED")
        self.assertTrue(any("overlap" in p for p in r["problems"]))

    def test_c8_dheema_gaana_pass_toota_fail(self):
        from song_lyric_alignment import align_reference_lyrics
        line = "aaj dil mein bahut zyada dard hai mere yaar sun le"
        toks = line.split()
        w = self._words([(t, i * 5.0, i * 5.0 + 4.0)
                         for i, t in enumerate(toks)])  # 54s span, dheema
        r = align_reference_lyrics([line], w, 120)
        self.assertEqual(r["status"], "ALIGNED", r["problems"])
        # toota: beech mein 30 ajnabee shabd
        w2 = self._words([(toks[0], 0, .4)]
                         + [(f"x{i}", 1 + i * .1, 1.05 + i * .1)
                            for i in range(30)]
                         + [(t, 5 + i * .5, 5.4 + i * .5)
                            for i, t in enumerate(toks[1:], 1)])
        r2 = align_reference_lyrics([line], w2, 120)
        self.assertNotEqual(r2["status"], "ALIGNED")

    def test_c9_pitch_poora_gaana(self):
        import song_vocal_quality as sv
        self.assertGreaterEqual(sv._ANALYZE_MAX_SEC, 300)

    def test_c11_sung_lines_chorus(self):
        import song_factory as sf
        self.assertEqual(sf.sung_lines(["a", "b"], True),
                         ["a", "b", "a", "b"])
        self.assertEqual(sf.sung_lines(["a", "b"], False), ["a", "b"])


class SeedManifest(unittest.TestCase):
    def test_c15_c16_seed_pakka_hf(self):
        import reel_factory as rf
        p1 = rf.ace_payload(["aaj dil mein dard hai"])
        p2 = rf.ace_payload(["aaj dil mein dard hai"])
        self.assertEqual(p1["seed"], p2["seed"])
        self.assertGreaterEqual(p1["seed"], 0)
        p3 = rf.ace_payload(["kal phir subah hogi"])
        self.assertNotEqual(p1["seed"], p3["seed"])
        data = rf.ace_gradio_data({**p1, "seed": 7702})
        self.assertEqual(data[12], False)
        self.assertEqual(data[13], "7702")

    def test_c16_ace_spaces_seed(self):
        sys.path.insert(0, os.path.join(ROOT, "pipeline", "ace_kaggle"))
        import ace_spaces
        payload = {"style": "s", "lyrics": "l", "seed": 7702}
        self.assertIn(7702, ace_spaces.space_data("tk-ace-step", payload))
        self.assertIn(7702, ace_spaces.space_data("yfc-demo", payload))

    def test_c18_download_allowlist(self):
        sys.path.insert(0, os.path.join(ROOT, "pipeline", "ace_kaggle"))
        import ace_spaces
        seen = {}

        def fake_open(req, timeout=None):
            seen["url"] = req.full_url
            seen["auth"] = req.headers.get("Authorization")
            return io.BytesIO(b"x" * 10)
        with self.assertRaises(RuntimeError):
            ace_spaces._download_audio(
                "https://evil.example.com/a.mp3", "tok", opener=fake_open)
        self.assertNotIn("url", seen)  # token bahar gaya hi nahi
        data = ace_spaces._download_audio(
            "https://x.hf.space/a.mp3", "tok", opener=fake_open)
        self.assertEqual(len(data), 10)
        self.assertEqual(seen["auth"], "Bearer tok")

    def _zip(self, manifest, files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest))
            for name, data in files.items():
                z.writestr(name, data)
        return buf.getvalue()

    def test_c14_purana_audio_naye_lyrics_reject(self):
        import kaggle_api
        import wave as _wave
        _buf = io.BytesIO()
        with _wave.open(_buf, "wb") as _w:
            _w.setnchannels(1); _w.setsampwidth(2); _w.setframerate(16000)
            _w.writeframes(b"\x01\x00" * 16000)
        wav = _buf.getvalue()
        sha = hashlib.sha256("purane lyrics".encode()).hexdigest()
        manifest = {"jobs": [{"id": "j1", "status": "audio-ready",
                              "seed": 5, "lyrics_sha256": sha,
                              "files": [{"file": "j1/a.wav",
                                         "bytes": len(wav),
                                         "sha256": hashlib.sha256(
                                             wav).hexdigest()}]}]}
        zb = self._zip(manifest, {"j1/a.wav": wav})
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                kaggle_api.extract_audio(
                    zb, d, job_id="j1",
                    expected_lyrics_sha256=hashlib.sha256(
                        "naye lyrics".encode()).hexdigest(),
                    expected_seed=5)
            out = kaggle_api.extract_audio(
                zb, d, job_id="j1", expected_lyrics_sha256=sha,
                expected_seed=5)
            self.assertEqual(out["status"], "audio-ready")


class PostingTaala(unittest.TestCase):
    def test_c31_bina_approved_seedha_poster_blocked(self):
        import posting
        r = posting.ig_post_reel(
            "snap", "https://example.com/a.mp4", "cap",
            item={"status": "SCRIPT"})
        self.assertEqual(r.get("status"), "blocked")
        self.assertIn("not_approved", r.get("error", ""))

    def test_c32_dispatcher_reel_taala_band(self):
        import posting
        calls = []
        r = posting.post_approved_item(
            {"kind": "reel", "channel": "snap", "status": "APPROVED",
             "media_url": "https://example.com/a.mp4", "caption": "cap"},
            opener=lambda *a, **k: calls.append(a) or {},
            state={"postingFinalOk": False})
        self.assertTrue(r.get("dry_run"))  # taala band = dry-run
        self.assertEqual(calls, [])       # network 0

    def test_c32_dispatcher_bina_approved_blocked(self):
        import posting
        r = posting.post_approved_item(
            {"kind": "reel", "channel": "snap", "status": "SCRIPT",
             "media_url": "https://example.com/a.mp4", "caption": "c"})
        self.assertIn("not_approved", r.get("error", ""))

    def test_c33_kill_switch_reply_blocked(self):
        import comment_dm_engine as cd
        reply = {"status": "APPROVED", "action": "public_reply",
                 "draft": "dhanyavaad", "channel": "snap",
                 "platform": "instagram", "comment_id": "12345"}
        r = cd.send_reply(dict(reply), state={},
                          env={"PUBLISH_KILL_SWITCH": "on"})
        self.assertEqual(r["status"], "blocked")
        self.assertIn("kill", r["error"].lower())

    def test_c34_c35_token_session_bahar_nahi(self):
        import posting
        self.assertFalse(hasattr(posting, "yt_access_token"))
        self.assertTrue(hasattr(posting, "_yt_access_token"))
        r = posting.yt_upload(
            "snap", "title", "desc", [],
            video_url="https://example.com/a.mp4",
            state={"postingFinalOk": False},
            item={"status": "APPROVED"})
        self.assertNotIn("upload_session", r)

    def test_c36_dry_run_sach(self):
        import approval_core as ac
        post = {"status": "APPROVED", "rights": "green"}
        r = ac.publish_decision(post, ("snap", "instagram"), {}, {})
        self.assertFalse(r["allowed"])
        self.assertTrue(r["dry_run"])


class WorkflowDocs(unittest.TestCase):
    def test_c37_har_workflow_taala_cron_zero(self):
        wf = os.path.join(ROOT, ".github", "workflows")
        files = [f for f in os.listdir(wf) if f.endswith(".yml")]
        self.assertEqual(len(files), 7)
        for f in files:
            txt = open(os.path.join(wf, f), encoding="utf-8").read()
            self.assertIn('POSTING_ENABLED: "false"', txt, f)
            self.assertNotIn("cron:", txt, f)
            self.assertNotIn("schedule:", txt, f)

    def test_c24_notebook_check_ci(self):
        txt = open(os.path.join(
            ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8").read()
        self.assertIn("build_notebook.py --check", txt)

    def test_c38_outbound_soochi_docs_milan(self):
        import telegram_alert as ta
        doc = open(os.path.join(ROOT, "docs", "OUTBOUND-SENDS.md"), encoding="utf-8").read()
        for entry in ta.OUTBOUND_SENDS:
            self.assertIn(entry["name"], doc)
            self.assertIn(entry["module"], doc)

    def test_c42_csp_wildcard_nahi(self):
        for fn in ("index.html", "_headers"):
            txt = open(os.path.join(ROOT, fn), encoding="utf-8").read()
            self.assertNotIn("https: data:", txt, fn)
            self.assertNotIn("*.supabase.co", txt, fn)
            self.assertNotIn("*.workers.dev", txt, fn)

    def test_c43_deploy_sync(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import sync_deploy
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "icons"))
            for rel in sync_deploy.FILES:
                p = os.path.join(d, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "w").write("root " + rel)
            changed = sync_deploy.sync(d)
            self.assertEqual(len(changed), len(sync_deploy.FILES))
            open(os.path.join(d, "app.js"), "w").write("naya")
            self.assertEqual(sync_deploy.sync(d), ["app.js"])
            self.assertEqual(
                open(os.path.join(d, "deploy", "app.js"), encoding="utf-8").read(), "naya")

    def test_c26_ek_duration_seema(self):
        import song_factory as sf
        import song_video as sv
        import song_audio_quality as saq
        import song_media_acceptance as sma
        self.assertEqual(sf.SONG_MAX_DURATION_SEC, 300)
        self.assertEqual(sv.LONG_MAX_SEC, 300)
        self.assertEqual(saq._MAX_DURATION_DEFAULT, 300)
        self.assertTrue(sma._validate_max_duration(650))
        self.assertFalse(sma._validate_max_duration(300))

    def test_c17_official_branch_gayab(self):
        import generation_jobs as gj
        self.assertNotIn("official", gj.ACE_SUBMITTERS)
        self.assertIn("fallback", gj.ACE_SUBMITTERS)


class DerivativeSha(unittest.TestCase):
    def test_c13_c28_sha_milan(self):
        import song_derivative_verify as sdv
        with tempfile.TemporaryDirectory() as d:
            audio = os.path.join(d, "a.wav")
            open(audio, "wb").write(b"RIFF" + b"\x00" * 500)
            other_sha = hashlib.sha256(b"doosra").hexdigest()
            render = {"status": "preview-ready",
                      "audio_sha256": hashlib.sha256(
                          open(audio, "rb").read()).hexdigest(),
                      "audio_duration_sec": 60,
                      "outputs": {"long": {"file": audio},
                                  "teaser": {"file": audio}}}
            r = sdv.verify_song_derivatives(
                render, audio_path=audio, song_master_id="s1",
                alignment={"status": "ALIGNED",
                           "audio_sha256": other_sha},
                photo_report={"status": "PASS"},
                vocal_report={"status": "VOCAL_OK",
                              "audio_sha256": other_sha},
                mp3={"file": audio, "sha256": other_sha,
                     "source_audio_sha256": other_sha})
            probs = " ".join(r["problems"])
            self.assertIn("vocal report sha-milan fail", probs)
            self.assertIn("alignment report sha-milan fail", probs)
            self.assertIn("mp3 source sha-milan fail", probs)


class WhisperRouteC10(unittest.TestCase):
    """C10: compressed copy seedhi, tiny sirf aakhiri raasta,
    aur route summary (vocal_report + compact) mein saaf."""

    def test_c10_halki_copy_seedhi_64_32_16(self):
        import whisper_captions as wc
        calls = []
        orig_run, orig_max = wc.subprocess.run, wc.MAX_BYTES
        wc.MAX_BYTES = 1000

        def fake_run(cmd, **kw):
            br = cmd[cmd.index("-b:a") + 1]
            calls.append(br)
            with open(cmd[-1], "wb") as f:
                f.write(b"x" * (2000 if br == "64k" else 500))
        wc.subprocess.run = fake_run
        try:
            path, is_temp = wc._halki_copy("asal.wav")
            self.assertEqual(calls, ["64k", "32k"])  # 16k tak gaya hi nahi
            self.assertTrue(is_temp and os.path.getsize(path) == 500)
            os.unlink(path)
            calls.clear()
            wc.subprocess.run = lambda cmd, **kw: (
                calls.append(cmd[cmd.index("-b:a") + 1]),
                open(cmd[-1], "wb").write(b"x" * 2000))
            self.assertEqual(wc._halki_copy("asal.wav"), (None, False))
            self.assertEqual(calls, ["64k", "32k", "16k"])
        finally:
            wc.subprocess.run, wc.MAX_BYTES = orig_run, orig_max

    def test_c10_groq_pehle_local_tiny_aakhiri(self):
        import whisper_captions as wc
        orig_g, orig_l = wc._groq_words, wc._local_words
        local_calls = []
        wc._groq_words = lambda p, e, opener=None: (
            {"words": [{"word": "aaj", "start": 0, "end": 1}],
             "text": "aaj", "route": "groq-whisper",
             "model": "whisper-large-v3-turbo"}, None)
        wc._local_words = lambda p, e: local_calls.append(p) or (None, "x")
        try:
            with tempfile.TemporaryDirectory() as d:
                audio = os.path.join(d, "a.wav")
                open(audio, "wb").write(b"RIFF" + b"\x00" * 100)
                env = {"WHISPER_CACHE": "0"}
                r = wc.transcribe_words(audio, env=env)
                self.assertEqual(r["route"], "groq-whisper")
                self.assertEqual(local_calls, [])  # tiny/base chala hi nahi
                # Groq fail tabhi local, aur nishan saaf
                wc._groq_words = lambda p, e, opener=None: (None, "groq fail")
                wc._local_words = lambda p, e: (
                    {"words": [{"word": "aaj", "start": 0, "end": 1}],
                     "text": "aaj", "route": "faster-whisper-local",
                     "model": "tiny", "local_fallback": True,
                     "fallback_model": "tiny"}, None)
                r2 = wc.transcribe_words(audio, env=env)
                self.assertEqual(r2["route"], "faster-whisper-local")
                self.assertTrue(r2["local_fallback"])
                self.assertEqual(r2["fallback_model"], "tiny")
        finally:
            wc._groq_words, wc._local_words = orig_g, orig_l

    def test_c10_route_summary_mein(self):
        import generation_jobs as gj
        import song_vocal_quality as svq
        import whisper_captions as wc
        orig_tr, orig_val = wc.transcribe_words, svq.validate_song_vocals
        wc.transcribe_words = lambda p, env=None: {
            "words": [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4}
                      for i, w in enumerate("aaj dil hai".split())],
            "text": "aaj dil hai", "route": "faster-whisper-local",
            "model": "tiny", "local_fallback": True,
            "fallback_model": "tiny", "cache": "off"}
        svq.validate_song_vocals = lambda path, expected_lines=None, \
            transcriber=None, audio_report=None: (
                transcriber(path),
                {"status": "VOCAL_OK", "reasons": []})[1]
        try:
            with tempfile.TemporaryDirectory() as d:
                audio = os.path.join(d, "a.wav")
                open(audio, "wb").write(b"RIFF" + b"\x00" * 500)
                voc = gj._verify_song_vocals(
                    audio, ["aaj dil hai"], {},
                    audio_report={"duration_seconds": 10})
            # Run #88 ASR imaandaari: local base fallback gate ka
            # saboot nahi — WAITING_FOR_FREE_QUOTA, vocal fail nahi.
            self.assertEqual(voc["status"], "WAITING_FOR_FREE_QUOTA",
                             voc.get("reason"))
            self.assertEqual(voc.get("reason_code"), "QUOTA_WAIT")
            self.assertFalse(voc.get("vocal_verified"))
            vr = voc["vocal_report"]
            self.assertEqual(vr["whisper_route"], "faster-whisper-local")
            self.assertEqual(vr["whisper_model"], "tiny")
            self.assertTrue(vr["whisper_local_fallback"])
            compact = gj._compact_vocal_qa(vr, voc.get("alignment"))
            self.assertEqual(compact["whisper_route"],
                             "faster-whisper-local")
            self.assertEqual(compact["whisper_fallback_model"], "tiny")
            self.assertTrue(compact["whisper_local_fallback"])
        finally:
            wc.transcribe_words, svq.validate_song_vocals = orig_tr, orig_val


class WorkflowTimeoutC22(unittest.TestCase):
    """C22: har workflow ki timeout ginati — step yog job seema
    ke andar, nightly ginati pakki (badle toh test todega)."""

    def test_c22_har_workflow_ginati(self):
        import re
        wf = os.path.join(ROOT, ".github", "workflows")
        files = sorted(f for f in os.listdir(wf) if f.endswith(".yml"))
        self.assertEqual(len(files), 7)
        for f in files:
            txt = open(os.path.join(wf, f), encoding="utf-8").read()
            jobs = [int(m.group(2)) for m in re.finditer(
                r"^( {4})timeout-minutes: (\d+)$", txt, re.M)]
            steps = [int(m.group(2)) for m in re.finditer(
                r"^( {8})timeout-minutes: (\d+)$", txt, re.M)]
            self.assertEqual(len(jobs), 1, f)  # ek job, ek seema
            self.assertLessEqual(sum(steps), jobs[0],
                                 f"{f}: step yog {sum(steps)} > job {jobs[0]}")
            for s in steps:
                self.assertLessEqual(s, jobs[0], f)

    def test_c22_nightly_pakki_ginati(self):
        import re
        txt = open(os.path.join(
            ROOT, ".github", "workflows", "nightly.yml"), encoding="utf-8").read()
        steps = [int(m.group(2)) for m in re.finditer(
            r"^( {8})timeout-minutes: (\d+)$", txt, re.M)]
        # 31 Dec (run96 asli data): 100 min deadline par 3 jobs queued
        # reh gaye the — main step 145, deadline 135, sum 251.
        self.assertEqual(steps, [2, 2, 2, 10, 8, 12, 145, 5, 65])
        self.assertEqual(sum(steps), 251)
        job = int(re.search(r"^ {4}timeout-minutes: (\d+)$",
                            txt, re.M).group(1))
        # Run95: step yog 216, job 220 par aakhiri upload kat
        # sakta tha — job seema 240, margin pakka. 31 Dec: sum 251,
        # job 260 par margin 9 min.
        self.assertEqual(job, 260)
        self.assertGreaterEqual(job - sum(steps), 4)  # artifact margin


class FallbackStateC23(unittest.TestCase):
    """C23: ACE fallback nateeja state mein apply — approval
    sirf upload+verify+sha par, warna preview/waiting wajah."""

    def _done_file(self, d):
        fpath = os.path.join(d, "gaana.mp3")
        open(fpath, "wb").write(b"mp3data")
        return fpath

    def test_c23_done_verified_approval(self):
        import ace_apply
        with tempfile.TemporaryDirectory() as d:
            fpath = self._done_file(d)
            st = {"generation_jobs": [{"id": "snap-song-1",
                                       "channel": "snap"}]}
            out = ace_apply.apply_ace_result(
                st, {"generation_status": "done", "file": fpath,
                     "vocal_verified": True,
                     "lyric_alignment_verified": True,
                     "song_outputs": {"mp3": "gaana.mp3"}},
                uploader=lambda p, o: {
                    "url": "https://cdn.example/gaana.mp3",
                    "remote_verified": True,
                    "remote_size": os.path.getsize(p)})
            self.assertEqual(out["approval_ready"], 1)
            self.assertEqual(len(st["generation_jobs"]), 1)  # duplicate nahi
            job = st["generation_jobs"][0]
            self.assertIs(job["approval_pending"], True)
            self.assertTrue(job["media_sha256"].startswith("sha256-"))

    def test_c23_done_bina_verify_approval_nahi(self):
        import ace_apply
        with tempfile.TemporaryDirectory() as d:
            fpath = self._done_file(d)
            for uploader in (None,
                             lambda p, o: {"url": "https://cdn.example/x.mp3",
                                           "remote_verified": False,
                                           "remote_size": 999}):
                st = {"generation_jobs": []}
                out = ace_apply.apply_ace_result(
                    st, {"generation_status": "done", "file": fpath},
                    uploader=uploader)
                self.assertEqual(out["approval_ready"], 0)
                job = st["generation_jobs"][0]
                self.assertNotIn("approval_pending", job)
                self.assertFalse(job["package_ready"])
                self.assertIn("Approval-ready nahi",
                              job["ready_blocked_wajah"])

    def test_c23_fail_aur_malformed_state(self):
        import ace_apply
        st = {"generation_jobs": [{"id": "snap-song-1",
                                   "approval_pending": True}]}
        out = ace_apply.apply_ace_result(
            st, {"generation_status": "blocked",
                 "generation_error": "kaggle fail"})
        self.assertEqual(out["approval_ready"], 0)
        job = st["generation_jobs"][0]
        self.assertEqual(job["generation_status"], "blocked")
        self.assertNotIn("approval_pending", job)  # purana approval gira
        self.assertFalse(ace_apply.apply_ace_result(
            None, {})["ok"])
        self.assertFalse(ace_apply.apply_ace_result(
            {"generation_jobs": "x"}, {})["ok"])

    def test_c23_workflow_apply_phir_upsert(self):
        txt = open(os.path.join(
            ROOT, ".github", "workflows", "nightly.yml"), encoding="utf-8").read()
        self.assertLess(txt.index("apply_ace_result"),
                        txt.index("_client.upsert(_state)"))
        self.assertIn("if not _applied.get(\"ok\")", txt)
        # summary gayab = fallback generation band (dugna quota nahi)
        self.assertLess(txt.index("not _summ_ok"),
                        txt.index("gj._run_song"))


class EkSachC30(unittest.TestCase):
    """C30: do _phonetic_fold ek, kai _scrub ek canonical,
    caller-0 mare hue naam gayab."""

    def test_c30_ek_phonetic_ek_scrub_def(self):
        import ast
        pipe = os.path.join(ROOT, "pipeline")
        fold_defs, scrub_defs = [], []
        for f in sorted(os.listdir(pipe)):
            if not f.endswith(".py"):
                continue
            tree = ast.parse(open(os.path.join(pipe, f), encoding="utf-8").read())
            for n in tree.body:
                if isinstance(n, ast.FunctionDef):
                    if n.name == "_phonetic_fold":
                        fold_defs.append(f)
                    if n.name == "_scrub":
                        scrub_defs.append(f)
        self.assertEqual(fold_defs, ["song_vocal_quality.py"])
        self.assertEqual(scrub_defs, [])  # sirf secret_scrub.scrub + alias

    def test_c30_alias_identity_aur_profile(self):
        import secret_scrub
        import song_lyric_alignment as sla
        import song_vocal_quality as svq
        self.assertIs(sla._phonetic_fold, svq._phonetic_fold)
        self.assertEqual(sla._phonetic_fold("jayegi"),
                         svq._phonetic_fold("jaaegee"))
        import channel_manifest, checklist_ops, chotu_brain
        import comment_dm_engine, dry_run, media_probe
        import nightly_pack, remotion_render, whisper_captions
        mods = [(channel_manifest, "manifest"),
                (checklist_ops, "checklist"), (chotu_brain, "chotu"),
                (comment_dm_engine, "comment"), (dry_run, "dry_run"),
                (media_probe, "media"), (nightly_pack, "nightly_pack"),
                (remotion_render, "remotion"),
                (whisper_captions, "whisper")]
        for mod, profile in mods:
            self.assertIs(mod._scrub.func, secret_scrub.scrub, profile)
            self.assertEqual(mod._scrub.keywords, {"profile": profile})

    def test_c30_scrub_vyavhaar_barkarar(self):
        import channel_manifest as cm
        import chotu_brain as cb
        import comment_dm_engine as cd
        import dry_run as dr
        import media_probe as mp
        import nightly_pack as npk
        import remotion_render as rr
        import whisper_captions as wc
        self.assertEqual(cm._scrub("token abc"), "<secret-scrubbed>")
        self.assertEqual(cm._scrub("aaj dil hai"), "aaj dil hai")
        self.assertNotIn("hunter2secret",
                         cb._scrub("mera password hunter2secret batao"))
        self.assertNotIn("gsk_abc123", cd._scrub("error gsk_abc123def"))
        self.assertIn("ghp_[SCRUBBED]", dr._scrub("token ghp_abc123"))
        self.assertNotIn("gsk_abc123", mp._scrub("key gsk_abc123def"))
        self.assertEqual(npk._scrub({"k": "secret1"}, ["secret1"]),
                         {"k": "[redacted]"})
        self.assertNotIn("xyz789", rr._scrub("api_key: xyz789 baaki"))
        self.assertEqual(wc._scrub("key abc123 fail", "abc123"),
                         "key [REDACTED] fail")

    def test_c30_caller0_mare_naam_gayab(self):
        pipe = os.path.join(ROOT, "pipeline")
        for dead in ("make_voice_song", "make_lyrics_v8"):
            for f in os.listdir(pipe):
                if f.endswith(".py"):
                    self.assertNotIn(
                        dead, open(os.path.join(pipe, f), encoding="utf-8").read(),
                        f"{dead} ab bhi {f} mein")


class DryRunC36(unittest.TestCase):
    """C36: dry_run sach — khula taala False, band taala True."""

    def _post(self):
        import approval_core as ac
        post = {"id": "p1", "title": "t", "channel": "snap",
                "platform": "instagram", "scheduleDate": "2026-12-20",
                "scheduleTime": "10:00", "rights": "green",
                "asset_sha256": "a" * 64, "destinations": []}
        post["approval_records"] = {"snap:instagram": {
            "approved": True,
            "fingerprint": ac.approval_fingerprint(post)}}
        return post

    def test_c36_khula_taala_dry_run_false(self):
        import approval_core as ac
        from datetime import datetime
        now = datetime(2026, 12, 20, 12, 0, tzinfo=ac.IST)
        r = ac.publish_decision(
            self._post(), ("snap", "instagram"),
            {"postingFinalOk": True, "posts": [], "postingLedger": []},
            {"POSTING_ENABLED": "true"}, now=now)
        self.assertTrue(r["allowed"], r)
        self.assertIs(r["dry_run"], False)

    def test_c36_band_taala_dry_run_true(self):
        import approval_core as ac
        from datetime import datetime
        now = datetime(2026, 12, 20, 12, 0, tzinfo=ac.IST)
        cases = [
            ({"postingFinalOk": False}, {"POSTING_ENABLED": "true"}),
            ({"postingFinalOk": True}, {"POSTING_ENABLED": "false"}),
            ({"postingFinalOk": True},
             {"POSTING_ENABLED": "true", "PUBLISH_KILL_SWITCH": "on"}),
        ]
        for state, env in cases:
            r = ac.publish_decision(self._post(), ("snap", "instagram"),
                                    state, env, now=now)
            self.assertFalse(r["allowed"], (state, env, r))
            self.assertIs(r["dry_run"], True)
        # bina per-destination approval bhi dry-run sach
        post = self._post()
        post["approval_records"] = {}
        r = ac.publish_decision(
            post, ("snap", "instagram"), {"postingFinalOk": True},
            {"POSTING_ENABLED": "true"}, now=now)
        self.assertFalse(r["allowed"])
        self.assertIs(r["dry_run"], True)


class Antim25DecMercury(unittest.TestCase):
    """25 Dec antim jaanch (Mercury) ke 2 asal fix ke saboot."""

    def test_nightly_scrub_sensitive_none_fail_closed(self):
        import secret_scrub
        with self.assertRaises(ValueError):
            secret_scrub.scrub({"a": "x"}, None, profile="nightly_pack")
        with self.assertRaises(ValueError):
            secret_scrub.scrub({"a": "x"}, profile="nightly_pack")
        # khaali list chalegi, pattern scrub phir bhi lagega
        out = secret_scrub.scrub(
            {"a": "token=supersecretvalue"}, [], profile="nightly_pack")
        self.assertEqual(out, {"a": "[redacted]"})
        # asal secret list se kat-ta hai
        out = secret_scrub.scrub(
            {"a": "mera-raz-12345 yahan"}, ["mera-raz-12345"],
            profile="nightly_pack")
        self.assertEqual(out, {"a": "[redacted] yahan"})

    def test_chotu_rules_marker_whitespace_tolerant(self):
        import chotu_brain as cb
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "chotu_rules.js")
            with open(p, "w", encoding="utf-8") as f:
                f.write('export const CHOTU_RULES =\n  {"caps": {"x": 1}}'
                        ' ;\n// CHOTU_RULES_JSON_END\n')
            self.assertEqual(cb._load_rules(p), {"caps": {"x": 1}})
            with open(p, "w", encoding="utf-8") as f:
                f.write("export const KUCH_AUR = {};\n")
            with self.assertRaises(RuntimeError):
                cb._load_rules(p)
            with open(p, "w", encoding="utf-8") as f:
                f.write("export const CHOTU_RULES = {kharab json}"
                        ";\n// CHOTU_RULES_JSON_END\n")
            with self.assertRaises(RuntimeError):
                cb._load_rules(p)
        # asal file ab bhi load hoti hai, channels ek-soochi
        self.assertEqual(cb.RULES["channels"], list(cb.VALID_CHANNELS))


if __name__ == "__main__":
    unittest.main(verbosity=1)

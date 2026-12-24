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
            txt = open(os.path.join(wf, f)).read()
            self.assertIn('POSTING_ENABLED: "false"', txt, f)
            self.assertNotIn("cron:", txt, f)
            self.assertNotIn("schedule:", txt, f)

    def test_c24_notebook_check_ci(self):
        txt = open(os.path.join(
            ROOT, ".github", "workflows", "tests.yml")).read()
        self.assertIn("build_notebook.py --check", txt)

    def test_c38_outbound_soochi_docs_milan(self):
        import telegram_alert as ta
        doc = open(os.path.join(ROOT, "docs", "OUTBOUND-SENDS.md")).read()
        for entry in ta.OUTBOUND_SENDS:
            self.assertIn(entry["name"], doc)
            self.assertIn(entry["module"], doc)

    def test_c42_csp_wildcard_nahi(self):
        for fn in ("index.html", "_headers"):
            txt = open(os.path.join(ROOT, fn)).read()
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
                open(os.path.join(d, "deploy", "app.js")).read(), "naya")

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


if __name__ == "__main__":
    unittest.main(verbosity=1)

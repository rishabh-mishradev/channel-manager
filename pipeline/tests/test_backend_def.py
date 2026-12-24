"""Backend d-f jaanch (14 Dec 2026) — sab stub/dry-run, asal post NAHI:
(d) FFmpeg template asal render (chhoti file), Whisper Groq stub +
    bina key blocked, Remotion dry-run/blocked taala
(e) Telegram alert fail-redact/429, archive env-naam milan + stub,
    ARCHIVE_ENABLED band = network nahi
(f) IG FINISHED poll (finished/error/timeout), resumable stub,
    temp-host posting wiring, 16 Dec taala pakka
"""
import datetime, os, shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import clip_engine as ce
import generation_jobs as gj
import posting
import remotion_render as rr
import storage_archive as sa
import telegram_alert as ta
import whisper_captions as wc

FF = bool(shutil.which("ffmpeg"))
ENV_KEYS = ("POSTING_ENABLED", "POSTING_NOT_BEFORE", "IG_TOKEN_SNAP",
            "IG_UPLOAD_ROUTE", "GROQ_API_KEY", "WHISPER_LOCAL",
            "TELEGRAM_ALERTS_ENABLED", "TELEGRAM_BOT_TOKEN",
            "TELEGRAM_CHAT_ID", "TG_BOT_TOKEN", "TG_ARCHIVE_CHAT_ID",
            "ARCHIVE_ENABLED", "REMOTION_ENABLED")


def boom(*a, **k):
    raise AssertionError("network/render nahi hona chahiye tha")


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        self.td = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.td.cleanup()
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def p(self, name):
        return os.path.join(self.td.name, name)


@unittest.skipUnless(FF, "ffmpeg nahi hai")
class FfmpegTemplates(Base):
    def _png(self, name, color):
        path = self.p(name)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", f"color=c={color}:s=540x960", "-frames:v", "1",
                        path], check=True)
        return path

    def _av(self, name="av.mp4", seconds=2):
        path = self.p(name)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", f"color=c=navy:s=540x960:r=30:d={seconds}",
                        "-f", "lavfi", "-i",
                        f"sine=frequency=440:duration={seconds}",
                        "-c:v", "libx264", "-c:a", "aac", "-shortest", path],
                       check=True)
        return path

    def test_before_after_asal_render(self):
        out = self.p("ba.mp4")
        # bina audio final band (clip hardening): preview=True hi chalega
        r = ce.render_template("before_after", out,
                               raw=self._png("r.png", "gray"),
                               edited=self._png("e.png", "green"),
                               preview=True)
        self.assertEqual(r["qa"]["status"], "waiting")
        self.assertEqual(r["qa"]["final_or_intermediate"], "intermediate")
        self.assertGreater(r["bytes"], 0)
        self.assertEqual((r["probe"]["width"], r["probe"]["height"]),
                         (1080, 1920))
        self.assertAlmostEqual(r["probe"]["duration"], 6.0, delta=0.6)

    def test_hook_card_hindi(self):
        out = self.p("hook.mp4")
        r = ce.render_template("hook_card", out, title="इंतज़ार",
                               subtitle="ek line", seconds=1)
        self.assertGreater(r["bytes"], 0)
        self.assertEqual(r["probe"]["width"], 1080)

    def test_ken_burns_concat_loudnorm(self):
        kb = ce.render_template("ken_burns", self.p("kb.mp4"),
                                image=self._png("k.png", "maroon"),
                                seconds=1)
        self.assertGreater(kb["bytes"], 0)
        av = self._av()
        ln = ce.render_template("loudnorm", self.p("ln.mp4"), video=av)
        self.assertTrue(ln["probe"]["has_audio"])
        cc = ce.render_template("concat", self.p("cc.mp4"),
                                clips=[kb["file"], av])
        self.assertGreater(cc["probe"]["duration"], 2.5)

    def test_loudnorm_bina_awaaz_error(self):
        silent = self.p("silent.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "color=c=black:s=270x480:r=30:d=1",
                        "-c:v", "libx264", silent], check=True)
        with self.assertRaises(ValueError):
            ce.apply_loudnorm(silent, self.p("x.mp4"))

    def test_galat_template(self):
        with self.assertRaises(ValueError):
            ce.render_template("painting_wala", self.p("x.mp4"))

    def test_word_caption_burn(self):
        av = self._av(seconds=2)
        r = wc.caption_video(av, self.p("cap.mp4"), words=[
            {"word": "पहला", "start": 0.1, "end": 0.9},
            {"word": "shabd", "start": 0.8, "end": 1.6}])  # overlap kata
        self.assertNotIn("error", r)
        self.assertEqual(r["words"], 2)
        self.assertGreater(r["bytes"], 0)

    def test_ass_overlap_nahi(self):
        ass = self.p("w.ass")
        ce.word_captions_ass(
            [{"word": "a", "start": 0, "end": 1},
             {"word": "b", "start": 0.5, "end": 1.5}], ass)
        text = open(ass, encoding="utf-8").read()
        self.assertIn("0:00:01.00,0:00:01.50", text)  # b 1.0 se shuru


class Whisper(Base):
    def test_bina_key_blocked_nakli_nahi(self):
        path = self.p("a.mp3")
        open(path, "wb").write(b"x" * 100)
        r = wc.transcribe_words(path, env={})
        self.assertIn("error", r)
        self.assertIn("GROQ_API_KEY", r["error"])

    def test_groq_stub_words(self):
        path = self.p("a.mp3")
        open(path, "wb").write(b"x" * 100)
        seen = {}

        def opener(url, body, headers):
            seen["url"] = url
            seen["auth"] = headers["Authorization"]
            seen["body"] = body
            return {"text": "ek shabd", "words": [
                {"word": "ek", "start": 0.0, "end": 0.5},
                {"word": "shabd", "start": 0.4, "end": 1.0}]}
        r = wc.transcribe_words(path, env={"GROQ_API_KEY": "test-key"},
                                opener=opener)
        self.assertEqual(r["route"], "groq-whisper")
        self.assertEqual([w["word"] for w in r["words"]], ["ek", "shabd"])
        self.assertEqual(r["words"][1]["start"], 0.5)   # overlap kata
        self.assertIn(b"whisper-large-v3-turbo", seen["body"])
        self.assertIn(b"timestamp_granularities[]", seen["body"])

    def test_file_nahi(self):
        self.assertIn("error", wc.transcribe_words("/nope.mp3", env={}))


class Remotion(Base):
    def test_dry_run_taala_band(self):
        r = rr.render("HookCard", {"title": "x"}, self.p("o.mp4"), env={})
        self.assertTrue(r["dry_run"])
        self.assertFalse(os.path.exists(self.p("o.mp4")))

    def test_galat_composition(self):
        with self.assertRaises(ValueError):
            rr.render("Galat", {}, self.p("o.mp4"), env={})

    def test_status_project_hai(self):
        st = rr.status({})
        self.assertTrue(st["project"])
        self.assertIn("HookCard", st["compositions"])


class Telegram(Base):
    def test_alert_fail_token_redact_exception_nahi(self):
        env = {"TELEGRAM_ALERTS_ENABLED": "true",
               "TELEGRAM_BOT_TOKEN": "123456789:AAEfake-token_1234567890abcd",
               "TELEGRAM_CHAT_ID": "123"}

        def opener(url, payload):
            raise OSError(f"fail {url}")
        r = ta.send_alert("x", env=env, opener=opener)
        self.assertFalse(r["dry_run"])
        self.assertNotIn("123456789:AAEfake-token_1234567890abcd", r["error"])

    def test_alert_429_dobara(self):
        import urllib.error
        env = {"TELEGRAM_ALERTS_ENABLED": "true",
               "TELEGRAM_BOT_TOKEN": "123456789:AAEfake-token_1234567890abcd", "TELEGRAM_CHAT_ID": "1"}
        calls = []

        def opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(url, 429, "slow", {}, None)
            return {"ok": True}
        r = ta.send_alert("x", env=env, opener=opener, sleep=lambda s: None)
        self.assertTrue(r["result"]["ok"])
        self.assertEqual(len(calls), 2)

    def test_alert_text_seema(self):
        r = ta.send_alert("x" * 9000, env={})
        self.assertLessEqual(len(r["payload"]["text"]), 4096)

    def test_archive_env_naam_milan(self):
        # workflow wale naam (TELEGRAM_*) se archive creds milne chahiye
        st = sa.archive_status({"TELEGRAM_BOT_TOKEN": "t",
                                "TELEGRAM_CHAT_ID": "9"})
        self.assertTrue(st["token"] and st["chat_id"])
        st2 = sa.archive_status({"TG_BOT_TOKEN": "t",
                                 "TG_ARCHIVE_CHAT_ID": "8",
                                 "TELEGRAM_CHAT_ID": "9"})
        self.assertEqual(st2["chat_source"], "TG_ARCHIVE_CHAT_ID")

    def test_archive_band_network_nahi(self):
        path = self.p("reel.mp4")
        open(path, "wb").write(b"x" * 100)
        e = sa.archive_file(path, env={}, opener=boom)
        self.assertIn("route-only", e["status"])

    def test_archive_stub_bhejta_hai(self):
        path = self.p("reel.mp4")
        open(path, "wb").write(b"x" * 100)
        seen = {}

        def opener(url, body, headers):
            seen["url"] = url
            seen["body"] = body
            return {"ok": True, "result": {"message_id": 42}}
        e = sa.archive_file(
            path, caption="snap test", opener=opener,
            env={"ARCHIVE_ENABLED": "true", "TELEGRAM_BOT_TOKEN": "123456:" + "A"*25,
                 "TG_ARCHIVE_CHAT_ID": "777777"})
        self.assertIn("telegram-archive ho gaya", e["status"])
        self.assertEqual(e["telegram_message_id"], 42)
        self.assertIn(b"777777", seen["body"])


class IgPosting(Base):
    def setUp(self):
        super().setUp()
        os.environ.update(POSTING_ENABLED="true",
                          POSTING_NOT_BEFORE="2026-12-17",
                          IG_TOKEN_SNAP="tok")
        self.today = datetime.date(2026, 12, 17)

    # C31 poster guard: gate khula ho toh per-post APPROVED saboot
    # (item) lazmi hai — bina item asal post band (fail-closed).
    ITEM = {"id": "p1", "channel": "snap", "status": "APPROVED",
            "approved": True}

    def _stub(self, statuses):
        calls = []

        def opener(url, data=None, headers=None, method=None):
            calls.append(url)
            if url.endswith("/media"):
                return {"id": "cont1"}
            if "status_code" in url:
                return {"status_code": statuses.pop(0)
                        if len(statuses) > 1 else statuses[0]}
            if url.endswith("/media_publish"):
                return {"id": "media1"}
            return {}
        return opener, calls

    def test_finished_intezaar_phir_publish(self):
        opener, calls = self._stub(["IN_PROGRESS", "FINISHED"])
        r = posting.ig_post_reel("snap", "https://h/v.mp4", "cap",
                                 opener=opener, today=self.today, state={'postingFinalOk': True},
                                 sleep=lambda s: None, item=self.ITEM)
        self.assertEqual(r["media_id"], "media1")
        self.assertEqual(sum("status_code" in c for c in calls), 2)

    def test_container_error_publish_nahi(self):
        opener, calls = self._stub(["ERROR"])
        r = posting.ig_post_reel("snap", "https://h/v.mp4", "cap",
                                 opener=opener, today=self.today, state={'postingFinalOk': True},
                                 sleep=lambda s: None, item=self.ITEM)
        self.assertIn("error", r)
        self.assertFalse(any("media_publish" in c for c in calls))

    def test_container_timeout_publish_nahi(self):
        opener, calls = self._stub(["IN_PROGRESS"])
        r = posting.ig_post_reel("snap", "https://h/v.mp4", "cap",
                                 opener=opener, today=self.today, state={'postingFinalOk': True},
                                 sleep=lambda s: None, poll_interval=10,
                                 poll_timeout=20, item=self.ITEM)
        self.assertIn("FINISHED nahi hua", r["error"])
        self.assertFalse(any("media_publish" in c for c in calls))

    def test_bina_approval_saboot_post_band_network_nahi(self):
        # Gate khula + finalOk, par item nahi ya APPROVED nahi:
        # poster ke andar hi band, network bilkul nahi (C31).
        for kw in ({}, {"item": {"status": "READY"}}):
            r = posting.ig_post_reel(
                "snap", "https://h/v.mp4", "cap", opener=boom,
                today=self.today, state={"postingFinalOk": True},
                sleep=lambda s: None, **kw)
            self.assertIn("not_approved", r["error"])

    def test_galat_url_gate_khula_network_se_pehle_ruka(self):
        r = posting.ig_post_reel("snap", "https://drive.google.com/x",
                                 "cap", opener=boom, today=self.today, state={"postingFinalOk": True})
        self.assertIn("error", r)

    def test_16dec_se_pehle_dry_network_nahi(self):
        r = posting.ig_post_reel("snap", "https://h/v.mp4", "cap",
                                 opener=boom,
                                 today=datetime.date(2026, 12, 15))
        self.assertTrue(r["dry_run"])

    def test_resumable_stub(self):
        path = self.p("v.mp4")
        open(path, "wb").write(b"x" * 1000)
        seen = {}

        def opener(url, data=None, headers=None, method=None):
            if url.endswith("/media"):
                seen["container"] = data
                return {"id": "cont9", "uri": "https://rupload.example/up"}
            if "status_code" in url:
                return {"status_code": "FINISHED"}
            if url.endswith("/media_publish"):
                return {"id": "media9"}
            return {}

        def transport(method, url, headers, body):
            seen["headers"] = headers
            seen["bytes"] = len(body)
            return 200, {}, b"{}"
        r = posting.ig_post_reel_resumable(
            "snap", path, "cap", opener=opener, transport=transport,
            today=self.today, state={'postingFinalOk': True},
            sleep=lambda s: None, item=self.ITEM)
        self.assertEqual(r["media_id"], "media9")
        self.assertEqual(seen["container"]["upload_type"], "resumable")
        self.assertEqual(seen["headers"]["file_size"], "1000")
        self.assertEqual(seen["bytes"], 1000)


class TempHostWiring(Base):
    def _state(self):
        import channel_manifest as cm
        with open(os.path.join(tempfile.gettempdir(), "x.mp4"), "wb") as fh:
            fh.write(b"video-bytes")
        post = {"id": "p1", "channel": "snap", "platform": "", "destinations": ["youtube", "instagram"], "status": "APPROVED",
                "scheduleDate": "2026-12-17", "scheduleTime": "19:00", "title": "T",
                "caption": "cap #tag", "media_url": "",
                "asset_sha256": cm.asset_sha(b"video-bytes")}
        post["approval_fingerprint"] = cm.approval_sha(post)
        post["approval_records"] = {
            "snap:youtube": {"approved": True,
                             "fingerprint": post["approval_fingerprint"]},
            "snap:instagram": {"approved": True,
                               "fingerprint": post["approval_fingerprint"]}}
        return {"posts": [post], "postingFinalOk": True}

    def test_dry_run_host_upload_nahi(self):
        # taale band (default): host/ig/yt network bilkul nahi
        _st = self._state()
        _st["posts"][0]["scheduleDate"] = "2026-12-15"
        plans = gj.posting_plans(
            _st, local_files={"p1": os.path.join(tempfile.gettempdir(), "x.mp4")},
            today=datetime.datetime(2026, 12, 15, 19, 30),
            poster={"host": boom, "ig": lambda *a, **k: {"dry_run": True},
                    "yt": lambda *a, **k: {"dry_run": True}})
        self.assertEqual(plans[0]["status"], "dry-run")

    def test_gate_khula_temp_host_se_ig(self):
        os.environ.update(POSTING_ENABLED="true",
                          POSTING_NOT_BEFORE="2026-12-17")
        seen = {}

        def host(path):
            seen["host_path"] = path
            return {"url": "https://litter.catbox.moe/abc.mp4",
                    "route": "litterbox", "retention": "72h"}

        def ig(channel, url, caption, today=None):
            seen["ig_url"] = url
            return {"dry_run": False, "media_id": "17900000000000001"}
        plans = gj.posting_plans(
            self._state(), local_files={"p1": os.path.join(tempfile.gettempdir(), "x.mp4")},
            today=datetime.datetime(2026, 12, 17, 19, 30),
            poster={"host": host, "ig": ig,
                    "yt": lambda *a, **k: {"dry_run": False,
                                           "video_id": "dQw4w9WgXcQ"}})
        self.assertEqual(seen["ig_url"],
                         "https://litter.catbox.moe/abc.mp4")
        self.assertEqual(plans[0]["instagram"]["media_id"], "17900000000000001")
        self.assertEqual(plans[0]["instagram_host"]["route"], "litterbox")

    def test_temp_host_fail_ig_blocked_yt_chalta(self):
        os.environ.update(POSTING_ENABLED="true",
                          POSTING_NOT_BEFORE="2026-12-17")

        def host(path):
            raise RuntimeError("litterbox down")
        plans = gj.posting_plans(
            self._state(), local_files={"p1": os.path.join(tempfile.gettempdir(), "x.mp4")},
            today=datetime.datetime(2026, 12, 17, 19, 30),
            poster={"host": host, "ig": boom,
                    "yt": lambda *a, **k: {"dry_run": False,
                                           "video_id": "dQw4w9WgXcQ"}})
        self.assertEqual(plans[0]["instagram"]["status"], "blocked")
        self.assertEqual(plans[0]["youtube"]["video_id"], "dQw4w9WgXcQ")


@unittest.skipUnless(FF, "ffmpeg nahi hai")
class TemplateJob(Base):
    def test_template_kind_queue_se(self):
        img = self.p("i.png")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "color=c=teal:s=540x960", "-frames:v", "1",
                        img], check=True)
        r = gj.run_job({"id": "t1", "kind": "template",
                        "template": "ken_burns", "image": img,
                        "seconds": 1, "channel": "snap"},
                       self.p("job"), env={})
        # A46: plain waiting persist nahi — asal wajah-status
        self.assertEqual(r["generation_status"],
                         "WAITING_FOR_MEDIA_REVIEW")
        self.assertEqual(r["qa"]["final_or_intermediate"],
                         "intermediate")

    def test_template_file_nahi_blocked(self):
        r = gj.run_job({"id": "t2", "kind": "before_after",
                        "raw": "/nope.png", "edited": "/nope2.png"},
                       self.p("job2"), env={})
        self.assertEqual(r["generation_status"], "blocked")
        self.assertIn("runner par nahi mili", r["generation_error"])


if __name__ == "__main__":
    unittest.main(verbosity=1)

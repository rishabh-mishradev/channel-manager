"""14 Dec baaki checklist jaanch — sab stub par, asal network/post NAHI:
1. YT resumable media-bytes (chunk, 308 resume, retry+status-query, 404)
2. Do taale: POSTING_ENABLED=false / POSTING_NOT_BEFORE=2026-12-16,
   dry-run mein opener+transport dono par haath nahi lagta
3. Telegram chat-id tool: parse + token kabhi output/error mein nahi
4. Pixabay na mile (key nahi/429/khaali) toh B-roll fallback pakka
"""
import datetime, io, json, os, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import posting, telegram_chat_id as tg
import broll_mockup as bm
import clip_engine as ce

ENV_KEYS = ("POSTING_ENABLED", "POSTING_NOT_BEFORE", "YT_REFRESH_SNAP",
            "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
            "PIXABAY_API_KEY", "PEXELS_API_KEY", "TELEGRAM_BOT_TOKEN")


def boom(*a, **k):
    raise AssertionError("network call hua — dry-run toota!")


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


class GateDryRun(Base):
    def test_default_dono_taale_band_network_nahi(self):
        r = posting.yt_upload("snap", "T", "d", [], video_path="/nope.mp4",
                              opener=boom, transport=boom)
        self.assertTrue(r["dry_run"])
        self.assertIn("dono lazmi", r["note"])

    def test_enabled_par_16dec_se_pehle_band(self):
        os.environ["POSTING_ENABLED"] = "true"   # NOT_BEFORE default 2026-12-16
        r = posting.yt_upload("snap", "T", "d", [], opener=boom,
                              transport=boom,
                              today=datetime.date(2026, 12, 15), state={"postingFinalOk": True})
        self.assertTrue(r["dry_run"])
        self.assertIn("2026-12-17", r["note"])

    def test_galat_not_before_band(self):
        os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="kal")
        allowed, _ = posting.posting_gate(today=datetime.date(2027, 1, 1))
        self.assertFalse(allowed)


class ResumableUpload(Base):
    def setUp(self):
        super().setUp()
        os.environ.update(POSTING_ENABLED="true",
                          POSTING_NOT_BEFORE="2026-12-17",
                          YT_REFRESH_SNAP="r", GOOGLE_CLIENT_ID="c",
                          GOOGLE_CLIENT_SECRET="s")
        self.today = datetime.date(2026, 12, 17)
        self.td = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.td.name, "reel.mp4")
        with open(self.path, "wb") as f:
            f.write(b"x" * 600_000)

    def tearDown(self):
        self.td.cleanup()
        super().tearDown()

    def opener(self, url, data=None, headers=None, method=None):
        self.assertIn("oauth2", url)
        return {"access_token": "stub-token"}

    def test_poora_upload_chunk_308_video_id(self):
        seen = []

        def transport(method, url, headers, body):
            seen.append((method, headers, len(body or b"")))
            if method == "POST":
                self.assertEqual(headers["X-Upload-Content-Length"], "600000")
                self.assertEqual(headers["X-Upload-Content-Type"], "video/mp4")
                meta = json.loads(body)
                self.assertEqual(meta["status"]["privacyStatus"], "private")
                return 200, {"location": "https://up.example/s1"}, b""
            if headers["Content-Range"] == "bytes 0-262143/600000":
                return 308, {"range": "bytes=0-262143"}, b""
            if headers["Content-Range"] == "bytes 262144-524287/600000":
                return 308, {"range": "bytes=0-524287"}, b""
            self.assertEqual(headers["Content-Range"],
                             "bytes 524288-599999/600000")
            return 201, {}, json.dumps({"id": "vid123"}).encode()

        r = posting.yt_upload("snap", "T", "d", ["a"], video_path=self.path,
                              opener=self.opener, transport=transport,
                              chunk_size=256 * 1024, today=self.today, state={'postingFinalOk': True}, item={'approved': True},
                              sleep=lambda s: None)
        self.assertEqual(r["video_id"], "vid123")
        self.assertEqual(r["url"], "https://youtu.be/vid123")
        self.assertNotIn("upload_session", r)   # URI leak nahi
        self.assertEqual([m for m, _, _ in seen], ["POST", "PUT", "PUT", "PUT"])

    def test_tootne_par_status_query_se_resume(self):
        state = {"puts": 0}

        def transport(method, url, headers, body):
            if method == "POST":
                return 200, {"location": "https://up.example/s2"}, b""
            state["puts"] += 1
            if headers["Content-Range"] == "bytes */600000":
                return 308, {"range": "bytes=0-99999"}, b""   # 100k pahuncha
            if state["puts"] == 1:
                raise OSError("connection toota")
            self.assertTrue(headers["Content-Range"].startswith("bytes 100000-"))
            return 200, {}, json.dumps({"id": "vidResume"}).encode()

        r = posting.yt_upload("snap", "T", "d", [], video_path=self.path,
                              opener=self.opener, transport=transport,
                              chunk_size=256 * 1024, today=self.today, state={'postingFinalOk': True}, item={'approved': True},
                              sleep=lambda s: None)
        self.assertEqual(r["video_id"], "vidResume")

    def test_session_404_aur_file_gayab(self):
        def transport(method, url, headers, body):
            if method == "POST":
                return 200, {"location": "https://up.example/s3"}, b""
            return 404, {}, b"gone"

        r = posting.yt_upload("snap", "T", "d", [], video_path=self.path,
                              opener=self.opener, transport=transport,
                              today=self.today, state={'postingFinalOk': True}, item={'approved': True}, sleep=lambda s: None)
        self.assertIn("session khatm", r["error"])
        r = posting.yt_upload("snap", "T", "d", [],
                              video_path="/gayab.mp4", opener=boom,
                              transport=boom, today=self.today, state={'postingFinalOk': True}, item={'approved': True})
        self.assertIn("nahi mili", r["error"])


class TelegramChatId(Base):
    UPDATES = [
        {"update_id": 1, "message": {"date": 100,
         "chat": {"id": 111, "type": "private", "first_name": "Rishabh"}}},
        {"update_id": 2, "message": {"date": 200,
         "chat": {"id": 111, "type": "private", "first_name": "Rishabh",
                  "username": "rishabh"}}},
        {"update_id": 3, "channel_post": {"date": 150,
         "chat": {"id": -100999, "type": "channel", "title": "Chan"}}},
    ]

    def test_parse_dedup_taaza_pehle(self):
        chats = tg.extract_chats(self.UPDATES)
        self.assertEqual([c["chat_id"] for c in chats], [111, -100999])
        self.assertEqual(chats[0]["username"], "rishabh")

    def test_token_output_error_kahin_nahi(self):
        secret = "123456:AAE-yeh-token-kabhi-print-na-ho"  # secret-scan:ignore-line
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tg.main([], opener=lambda url: {"ok": True,
                                                   "result": self.UPDATES},
                           env={"TELEGRAM_BOT_TOKEN": secret})
        self.assertEqual(code, 0)
        self.assertIn("TELEGRAM_CHAT_ID=111", out.getvalue())
        self.assertNotIn(secret, out.getvalue() + err.getvalue())

        def phata(url):
            raise OSError(f"fail {url}")        # URL mein token hai
        chats, error = tg.fetch_chats(secret, opener=phata)
        self.assertIsNone(chats)
        self.assertNotIn(secret, error)
        self.assertIn("<token-redacted>", error)

    def test_token_na_ho_network_nahi(self):
        chats, error = tg.fetch_chats(None, opener=boom)
        self.assertIsNone(chats)
        self.assertIn("TELEGRAM_BOT_TOKEN", error)


class BrollFallback(Base):
    def test_pixabay_429_fallback_card_pakka(self):
        class Http429(Exception):
            code = 429
        os.environ["PIXABAY_API_KEY"] = "nakli-key-print-na-ho"
        results = ce.broll_search("cafe", opener=lambda req: (_ for _ in ()).throw(Http429()))
        self.assertIn("429", results[0]["error"])
        self.assertNotIn("nakli-key", results[0]["error"])
        with tempfile.TemporaryDirectory() as td:
            r = bm.resolve_broll("ramtech", "Cafe QR billing demo", td,
                                 search_fn=lambda q: results)
            self.assertEqual(r["kind"], "fallback_card")
            self.assertTrue(os.path.getsize(r["path"]) > 1000)
            self.assertTrue(any("429" in w for w in r["wajah"]))

    def test_key_na_ho_mockup_ya_card(self):
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            from PIL import Image
            Image.new("RGB", (400, 800), (30, 60, 90)).save(shot)
            r = bm.resolve_broll("ramtech", "Billing demo", td,
                                 screenshot=shot,
                                 search_fn=lambda q: [{"error": "key nahi"}])
            self.assertEqual(r["kind"], "mockup")
            self.assertTrue(os.path.exists(r["path"]))
            r = bm.resolve_broll("snap", "Hostel ki raat", td,
                                 search_fn=lambda q: (_ for _ in ()).throw(
                                     RuntimeError("down")))
            self.assertEqual(r["kind"], "fallback_card")
            self.assertTrue(os.path.exists(r["path"]))

    def test_clip_mile_toh_wahi_credit_ke_saath(self):
        clip = {"url": "https://cdn.example/c.mp4", "source": "pixabay",
                "credit": "B-roll: koi / Pixabay", "page": "https://p",
                "width": 1080, "height": 1920}
        with tempfile.TemporaryDirectory() as td:
            r = bm.resolve_broll("ramtech", "cafe", td,
                                 search_fn=lambda q: [clip])
            self.assertEqual((r["kind"], r["url"]), ("clip", clip["url"]))
            # history mein wahi clip = dedup, fallback par jayega
            r = bm.resolve_broll("ramtech", "cafe", td,
                                 history=[clip["url"]],
                                 search_fn=lambda q: [clip])
            self.assertEqual(r["kind"], "fallback_card")


if __name__ == "__main__":
    unittest.main()

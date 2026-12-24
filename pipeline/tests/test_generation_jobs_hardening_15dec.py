"""batch22 pair4: MERCURY-GENERATION-JOBS-HARDENING-15DEC apply.
Apply-note sudhaar: _lines malformed/invalid-limit par ValueError
nahi, fail-closed []; nakli publish par status APPROVED barkarar."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj

YT = "dQw4w9WgXcQ"
IG = "17900000000000001"


class TestJobKind(unittest.TestCase):
    def test_non_dict(self):
        for x in ("x", 42, None, ["list"]):
            self.assertIsNone(gj.job_kind(x))

    def test_known_and_unknown(self):
        self.assertEqual(gj.job_kind({"kind": "gaana"}), "song")
        self.assertEqual(gj.job_kind({"type": "photo"}), "image")
        self.assertIsNone(gj.job_kind({"generation_kind": "tiktok"}))
        self.assertEqual(gj.job_kind({"title": "ek gaana"}), "song")
        self.assertEqual(gj.job_kind({"script": "hello"}), "reel")


class TestLines(unittest.TestCase):
    def test_list_and_str(self):
        self.assertEqual(gj._lines({"lines": ["  a  ", "", "b"]}),
                         ["a", "b"])
        self.assertEqual(gj._lines({"lyrics": "a\nb\n\nc"}),
                         ["a", "b", "c"])

    def test_limit_none_full_and_cap(self):
        item = {"lines": [f"line{i}" for i in range(50)]}
        self.assertEqual(len(gj._lines(item, limit=None)), 50)
        self.assertEqual(len(gj._lines(item, limit=3)), 3)
        self.assertEqual(len(gj._lines(item)), 6)

    def test_malformed_fail_closed_empty(self):
        for bad in (-1, 0, float("nan"), 3.0, True, "3"):
            self.assertEqual(gj._lines({"lines": ["a"]}, limit=bad), [])
        self.assertEqual(gj._lines({"lines": {"a": 1}}), [])
        self.assertEqual(gj._lines({"lines": 123}), [])
        self.assertEqual(gj._lines("not a dict"), [])
        self.assertEqual(gj._lines(None), [])
        self.assertEqual(gj._lines({"lines": ["a", {"x": 1}, 5, "b"]}),
                         ["a", "b"])

    def test_devanagari_zwj_barkarar_bidi_saaf(self):
        self.assertEqual(gj._lines({"lines": "कृष्ण\nराधा"}),
                         ["कृष्ण", "राधा"])
        self.assertEqual(gj._lines({"lines": "hello\u202eworld"}),
                         ["helloworld"])
        zwj = "क\u200dष्ण"
        self.assertEqual(gj._lines({"lines": [zwj]}), [zwj])


class TestExtraOverride(unittest.TestCase):
    def test_song_wait_protected_par_file_artifact_chale(self):
        out = gj._song_wait("QA_FAILED", "w", {}, {
            "generation_status": "done", "media_url": "http://evil",
            "song_wait_status": "done", "file": "/tmp/x.mp3",
            "artifact": "x.mp3", "route": "kaggle"})
        self.assertEqual(out["generation_status"], "QA_FAILED")  # A46
        self.assertEqual(out["song_wait_status"], "QA_FAILED")
        self.assertEqual(out["media_url"], "")
        self.assertEqual(out["file"], "/tmp/x.mp3")   # asal QA raasta
        self.assertEqual(out["route"], "kaggle")

    def test_song_wait_non_dict_extra(self):
        out = gj._song_wait("WAITING_FOR_LYRICS", "w", {}, "garbage")
        self.assertEqual(out["generation_status"], "WAITING_FOR_LYRICS")  # A46

    def test_done_protected(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("hello")
            path = f.name
        self.addCleanup(os.unlink, path)
        out = gj._done(path, "x", {"generation_status": "blocked",
                                   "bytes": 1, "media_url": "http://e",
                                   "file": "/evil", "route": "test"})
        self.assertEqual((out["generation_status"], out["bytes"],
                          out["media_url"], out["file"], out["route"]),
                         ("done", 5, "", path, "test"))

    def test_done_bad_path(self):
        for p in (123, None, "", "/nope/nahi.mp4"):
            self.assertEqual(gj._done(p, "x")["generation_status"],
                             "blocked")


class TestSavePublishResult(unittest.TestCase):
    def setUp(self):
        self.state = {"postingLedger": []}
        self.post = {"id": "p1", "status": "APPROVED"}

    def nakli(self, platform, result):
        before_p, before_s = dict(self.post), {"postingLedger": []}
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, platform, result))
        self.assertEqual(self.post, before_p)
        self.assertEqual(self.post["status"], "APPROVED")
        self.assertEqual(self.state, before_s)

    def test_youtube_asal_shapes(self):
        for res in ({"dry_run": False, "video_id": YT,
                     "url": f"https://youtu.be/{YT}"},
                    {"url": f"https://www.youtube.com/watch?v={YT}"},
                    {"url": f"https://www.youtube.com/shorts/{YT}"},
                    {"video_id": YT}):
            self.setUp()
            self.assertTrue(gj._save_publish_result(
                self.state, self.post, "youtube", res), res)
            self.assertEqual(self.post["status"], "POSTED")
            self.assertEqual(len(self.state["postingLedger"]), 1)

    def test_youtube_nakli(self):
        for res in ({"url": "javascript:alert(1)"},
                    {"url": f"https://evil.com/watch?v={YT}"},
                    {"url": f"http://www.youtube.com/watch?v={YT}"},
                    {"url": f"https://youtube.com@evil.com/watch?v={YT}"},
                    {"url": f"https://evil@www.youtube.com/watch?v={YT}"},
                    {"media_id": {"a": 1}}, {"video_id": "short"},
                    {"video_id": YT, "url": "https://youtu.be/AAAAAAAAAAA"},
                    {"url": f"https://youtu.be/{YT}", "dry_run": True},
                    {"url": f"https://youtu.be/{YT}", "dry_run": "yes"},
                    {"url": f"https://youtu.be/{YT}", "error": "x"},
                    {"url": f"https://youtu.be/{YT}", "status": "error"}):
            self.setUp()
            self.nakli("youtube", res)

    def test_instagram_asal_aur_nakli(self):
        self.assertTrue(gj._save_publish_result(
            self.state, self.post, "instagram",
            {"dry_run": False, "media_id": IG}))
        self.assertEqual(self.post["posted_url"],
                         f"https://www.instagram.com/reel/{IG}/")
        for res in ({"media_id": "../../evil?x=1"}, {"media_id": "ab"},
                    {"media_id": IG, "url": "https://evil.com/x"},
                    {"media_id": {"a": 1}}):
            self.setUp()
            self.nakli("instagram", res)

    def test_ajnabee_platform_aur_malformed(self):
        self.nakli("tiktok", {"url": "https://example.com"})
        self.assertFalse(gj._save_publish_result(
            "x", self.post, "youtube", {"video_id": YT}))
        self.assertFalse(gj._save_publish_result(
            self.state, "x", "youtube", {"video_id": YT}))
        self.assertFalse(gj._save_publish_result(
            self.state, self.post, "youtube", "not a dict"))


class TestLedgerTagsPrivacy(unittest.TestCase):
    def test_ledger_malformed(self):
        self.assertEqual(gj._ledger("x"), [])
        self.assertIsNone(gj._ledger_entry("x", "p1", "youtube"))
        self.assertIsNone(gj._already_posted("x", {"id": "p1"}, "youtube"))
        self.assertIsNone(gj._already_posted({}, "x", "youtube"))
        st = {"postingLedger": ["garbage", {"post_id": "p1"},
                                {"post_id": "p1", "platform": "youtube",
                                 "status": "posted"}]}
        self.assertEqual(
            gj._already_posted(st, {"id": "p1"}, "youtube")["status"],
            "posted")

    def test_tags_bidi_saaf_hindi_barkarar(self):
        self.assertEqual(gj._yt_tags_from_caption("#\u202ehello #कृष्ण"),
                         ["hello", "कृष्ण"])
        self.assertEqual(gj._yt_tags_from_caption("#hel\u200blo"),
                         ["hello"])
        self.assertEqual(gj._yt_tags_from_caption(123), [])
        self.assertEqual(gj._yt_tags_from_caption("#Hello #hello"),
                         ["Hello"])

    def test_phase5_aur_privacy_barkarar(self):
        self.assertEqual(gj._phase5_status(123, {}), 123)
        self.assertEqual(gj._phase5_status("QA_FAILED", None), "QA_FAILED")  # A46
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "APPROVED"}, True, True), "public")
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "APPROVED"}, False, True), "private")


if __name__ == "__main__":
    unittest.main()

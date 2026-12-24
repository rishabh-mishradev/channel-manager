"""P0 backend fix (15 Dec) — network-zero, sab stub.

1) official_trends YOUTUBE_API_KEY primary, YT_API_KEY fallback.
2) generation_jobs privacy gate/approval se, tags mein # nahi.
3) posting thumbnails/set dry-run safe + locks.
4) competitor watchlist playlistItems.list 1 unit route.
"""
import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import generation_jobs as gj
import nightly_pack
import official_trends as ot
import posting

ENV_KEYS = ("YOUTUBE_API_KEY", "YT_API_KEY", "COMPETITOR_CHANNEL_IDS",
            "POSTING_ENABLED", "POSTING_NOT_BEFORE", "YT_REFRESH_SNAP",
            "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")


class EnvCase(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class TestApiKey(EnvCase):
    def test_primary_wins_fallback_barkarar(self):
        os.environ["YT_API_KEY"] = "purani"
        self.assertEqual(ot._youtube_api_key(), "purani")
        os.environ["YOUTUBE_API_KEY"] = "  nayi  "
        self.assertEqual(ot._youtube_api_key(), "nayi")
        os.environ["YOUTUBE_API_KEY"] = "   "
        self.assertEqual(ot._youtube_api_key(), "purani")

    def test_search_youtube_api_key_use_karta_hai(self):
        os.environ["YOUTUBE_API_KEY"] = "primarykey"
        urls = []

        def fake_request(url, headers=None):
            urls.append(url)
            return json.dumps({"items": []}).encode()

        with mock.patch.object(ot, "_request", fake_request):
            ot.youtube_search("shayari", with_stats=False)
        self.assertIn("key=primarykey", urls[0])

    def test_key_na_ho_toh_skip(self):
        out = ot.youtube_search("shayari")
        self.assertIn("YOUTUBE_API_KEY", out[0]["error"])

    def test_sanitize_dono_key_redact(self):
        os.environ["YOUTUBE_API_KEY"] = "primarysecret"
        os.environ["YT_API_KEY"] = "fallbacksecret"
        msg = ot._sanitize_error(
            Exception("fail primarysecret aur fallbacksecret"))
        self.assertNotIn("primarysecret", msg)
        self.assertNotIn("fallbacksecret", msg)


PLAYLIST_JSON = {"items": [
    {"snippet": {"title": "Competitor Reel", "channelTitle": "Comp",
                 "channelId": "UCabc123",
                 "videoOwnerChannelTitle": "Comp",
                 "videoOwnerChannelId": "UCabc123",
                 "publishedAt": "2026-12-14T10:00:00Z",
                 "description": "desc",
                 "resourceId": {"videoId": "vid123"}},
     "contentDetails": {"videoId": "vid123",
                        "videoPublishedAt": "2026-12-13T09:00:00Z"}},
    {"snippet": {"title": "Deleted video",
                 "resourceId": {"videoId": "gone1"}},
     "contentDetails": {"videoId": "gone1"}},
    {"snippet": {"title": "Private video",
                 "resourceId": {"videoId": "priv1"}},
     "contentDetails": {"videoId": "priv1"}},
]}


class TestCompetitorWatchlist(EnvCase):
    def test_uploads_playlist_id(self):
        self.assertEqual(ot.uploads_playlist_id("UCabc123"), "UUabc123")
        self.assertIsNone(ot.uploads_playlist_id("abc123"))
        self.assertIsNone(ot.uploads_playlist_id(None))
        self.assertIsNone(ot.uploads_playlist_id("UC bad!"))

    def test_playlist_items_1_unit_route(self):
        os.environ["YOUTUBE_API_KEY"] = "k"
        urls = []

        def fake_request(url, headers=None):
            urls.append(url)
            return json.dumps(PLAYLIST_JSON).encode()

        with mock.patch.object(ot, "_request", fake_request):
            rows = ot.competitor_latest(["UCabc123"], with_stats=False)
        self.assertEqual(len(urls), 1)
        self.assertIn("/youtube/v3/playlistItems", urls[0])
        self.assertIn("playlistId=UUabc123", urls[0])
        self.assertNotIn("/search", urls[0])
        self.assertEqual(len(rows), 1)  # deleted/private skip
        self.assertEqual(rows[0]["video_id"], "vid123")
        self.assertEqual(rows[0]["published_at"], "2026-12-13T09:00:00Z")
        self.assertEqual(rows[0]["quota_cost"], 1)
        self.assertEqual(rows[0]["source"], "youtube-playlist-items")

    def test_galat_channel_error_row_baaki_chalein(self):
        os.environ["YOUTUBE_API_KEY"] = "k"
        with mock.patch.object(
                ot, "_request",
                lambda url, headers=None: json.dumps(
                    PLAYLIST_JSON).encode()):
            rows = ot.competitor_latest(["galat", "UCabc123"],
                                        with_stats=False)
        self.assertTrue(any("error" in r for r in rows))
        self.assertTrue(any(r.get("video_id") == "vid123" for r in rows))

    def test_watchlist_env_parse(self):
        os.environ["COMPETITOR_CHANNEL_IDS"] = "UCa1, galat, UCa1, UCb2"
        self.assertEqual(ot.competitor_watchlist_ids(), ["UCa1", "UCb2"])

    def test_quota_estimate_competitor_sasta(self):
        self.assertEqual(
            ot.quota_estimate(0, competitor_channels=3)["units"], 6)
        self.assertEqual(
            ot.quota_estimate(0, with_stats=False,
                              competitor_channels=3)["units"], 3)
        self.assertEqual(ot.quota_estimate(3)["units"], 303)

    def test_nightly_pack_competitor_field(self):
        row = {"source": "youtube-playlist-items", "title": "Comp Reel",
               "video_id": "vid123", "channel": "Comp"}
        with mock.patch.object(nightly_pack, "collect",
                               lambda: [row]):
            pack = nightly_pack.build_pack(
                history=[], hook_history={}, analytics={"rows": []},
                use_llm=False)
        self.assertEqual(pack["competitorWatchlist"], [row])
        self.assertIn("competitorWatchlistNote", pack)


class TestPrivacyTags(EnvCase):
    def test_tags_hash_hatao(self):
        self.assertEqual(
            gj._yt_tags_from_caption("cap #Shayari #shayari #dard, #"),
            ["Shayari", "dard"])
        self.assertEqual(gj._yt_tags_from_caption(None), [])
        self.assertEqual(gj._yt_tags_from_caption("bina hashtag"), [])

    def test_privacy_matrix(self):
        post = {"status": "APPROVED"}
        # gate band -> kabhi public nahi
        self.assertEqual(gj._resolve_yt_privacy(post, False, False),
                         "private")
        self.assertEqual(gj._resolve_yt_privacy(post, True, False),
                         "private")
        # dono khule + APPROVED -> default public
        self.assertEqual(gj._resolve_yt_privacy(post, True, True),
                         "public")
        # desired privacy maano
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "APPROVED", "youtube_privacy": "unlisted"},
            True, True), "unlisted")
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "APPROVED", "privacy": "private"}, True, True),
            "private")
        # garbage desired / not approved -> fail-closed private
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "APPROVED", "privacy": "sabke-liye"}, True, True),
            "private")
        self.assertEqual(gj._resolve_yt_privacy(
            {"status": "PENDING"}, True, True), "private")

    def _approved_post(self, **extra):
        post = {"id": "p1", "channel": "snap", "platform": "",
                "destinations": ["youtube"], "status": "APPROVED",
                "title": "T", "caption": "cap #shayari #dard",
                "description": "d",
                "media_url": "https://cdn.example/reel.mp4",
                "scheduleDate": "2026-12-17", "scheduleTime": "19:00",
                "asset_sha256": cm.asset_sha(b"x" * 20000)}
        post.update(extra)
        post["approval_fingerprint"] = cm.approval_sha(post)
        post["approval_records"] = {
            "snap:youtube": {"approved": True,
                             "fingerprint": post["approval_fingerprint"]}}
        return post

    def test_posting_plans_gate_band_private_tags_saaf(self):
        captured = {}

        def yt(*a, **k):
            captured.update(k)
            captured["tags"] = a[3]
            return {"dry_run": True}

        state = {"posts": [self._approved_post(
            scheduleDate="2026-12-15")]}
        plans = gj.posting_plans(
            state, today=datetime.datetime(2026, 12, 15, 19, 30),
            poster={"yt": yt})
        self.assertEqual(plans[0]["status"], "dry-run")
        self.assertEqual(captured["privacy"], "private")
        self.assertEqual(captured["tags"], ["shayari", "dard"])

    def test_posting_plans_gate_khula_public(self):
        os.environ["POSTING_ENABLED"] = "true"
        captured = {}

        def yt(*a, **k):
            captured.update(k)
            captured["tags"] = a[3]
            return {"dry_run": False, "video_id": "dQw4w9WgXcQ",
                    "url": "https://youtu.be/dQw4w9WgXcQ"}

        def dl(url):
            fd, path = tempfile.mkstemp(suffix=".mp4")
            os.write(fd, b"x" * 20000)
            os.close(fd)
            return path

        state = {"posts": [self._approved_post()],
                 "postingFinalOk": True}
        plans = gj.posting_plans(
            state, today=datetime.datetime(2026, 12, 17, 19, 30),
            poster={"yt": yt, "download": dl})
        self.assertEqual(plans[0]["status"], "posted")
        self.assertEqual(captured["privacy"], "public")
        self.assertEqual(captured["tags"], ["shayari", "dard"])
        self.assertIn("thumbnail_path", captured)


class TestThumbnail(EnvCase):
    def setUp(self):
        super().setUp()
        fd, self.thumb = tempfile.mkstemp(suffix=".jpg")
        os.write(fd, b"\xff\xd8\xff\xe0fakejpeg")  # asal JPEG magic (batch23)
        os.close(fd)
        fd, self.video = tempfile.mkstemp(suffix=".mp4")
        os.write(fd, b"x" * 5000)
        os.close(fd)

    def tearDown(self):
        os.unlink(self.thumb)
        os.unlink(self.video)
        super().tearDown()

    def boom(self, *a, **k):
        raise AssertionError("dry-run mein network call hua!")

    def test_dry_run_plan_network_zero_public_private(self):
        r = posting.yt_upload(
            "snap", "Title", "desc", ["#shayari"], privacy="public",
            thumbnail_path=self.thumb, opener=self.boom,
            transport=self.boom, today=datetime.date(2026, 12, 15))
        self.assertTrue(r["dry_run"])
        # 17 Dec se pehle public kabhi nahi
        self.assertEqual(r["payload"]["status"]["privacyStatus"],
                         "private")
        self.assertEqual(r["payload"]["snippet"]["tags"], ["shayari"])
        self.assertEqual(r["thumbnail"]["status"], "planned")
        self.assertEqual(r["thumbnail"]["content_type"], "image/jpeg")

    def test_yt_set_thumbnail_gate_band_dry_run(self):
        r = posting.yt_set_thumbnail(
            "snap", "vid123", self.thumb, opener=self.boom,
            transport=self.boom, today=datetime.date(2026, 12, 15))
        self.assertTrue(r["dry_run"])
        self.assertEqual(r["thumbnail"]["status"], "planned")

    def test_thumbnail_plan_galat_file(self):
        self.assertEqual(
            posting._thumbnail_plan("/nahi/hai.jpg")["status"], "error")
        fd, big = tempfile.mkstemp(suffix=".png")
        os.write(fd, b"x" * (posting.MAX_THUMBNAIL_BYTES + 1))
        os.close(fd)
        try:
            self.assertEqual(posting._thumbnail_plan(big)["status"],
                             "error")
        finally:
            os.unlink(big)
        self.assertEqual(
            posting._thumbnail_plan(__file__)["status"], "error")

    def _gate_open_env(self):
        os.environ.update({"POSTING_ENABLED": "true",
                           "YT_REFRESH_SNAP": "x",
                           "GOOGLE_CLIENT_ID": "x",
                           "GOOGLE_CLIENT_SECRET": "x"})

    def test_upload_plus_thumbnail_ok(self):
        self._gate_open_env()
        calls = []

        def opener(url, data=None, headers=None, method=None):
            return {"access_token": "stubtoken"}

        def transport(method, url, headers, body):
            calls.append((method, url, headers, body))
            if "thumbnails/set" in url:
                return 200, {}, b'{"items":[]}'
            if method == "POST":
                return 200, {"location": "https://upload.example/s"}, b""
            return 200, {}, json.dumps({"id": "vid123"}).encode()

        # 24 Dec C31 sakhti: gate khula ho toh per-post approval
        # saboot (item APPROVED) bina asal upload band hai;
        # fixture asal approved item deta hai.
        r = posting.yt_upload(
            "snap", "Title", "desc", ["shayari"], privacy="public",
            video_path=self.video, thumbnail_path=self.thumb,
            opener=opener, transport=transport,
            today=datetime.date(2026, 12, 17),
            state={"postingFinalOk": True},
            item={"id": "p0-1", "channel": "snap",
                  "status": "APPROVED"})
        self.assertEqual(r["video_id"], "vid123")
        self.assertEqual(r["privacy"], "public")
        self.assertEqual(r["thumbnail"]["status"], "ok")
        thumb_calls = [c for c in calls if "thumbnails/set" in c[1]]
        self.assertEqual(len(thumb_calls), 1)
        method, url, headers, body = thumb_calls[0]
        self.assertEqual(method, "POST")
        self.assertIn("videoId=vid123", url)
        self.assertEqual(headers["Content-Type"], "image/jpeg")
        self.assertEqual(headers["Authorization"], "Bearer stubtoken")
        self.assertTrue(body.startswith(b"\xff\xd8"))

    def test_thumbnail_fail_video_phir_bhi_safal(self):
        self._gate_open_env()

        def opener(url, data=None, headers=None, method=None):
            return {"access_token": "stubtoken"}

        def transport(method, url, headers, body):
            if "thumbnails/set" in url:
                return 500, {}, b"server error"
            if method == "POST":
                return 200, {"location": "https://upload.example/s"}, b""
            return 200, {}, json.dumps({"id": "vid123"}).encode()

        r = posting.yt_upload(
            "snap", "Title", "desc", [], video_path=self.video,
            thumbnail_path=self.thumb, opener=opener,
            transport=transport, today=datetime.date(2026, 12, 17),
            state={"postingFinalOk": True},
            item={"id": "p0-2", "channel": "snap",
                  "status": "APPROVED"})
        self.assertEqual(r["video_id"], "vid123")
        self.assertNotIn("error", r)
        self.assertEqual(r["thumbnail"]["status"], "error")
        self.assertIn("500", r["thumbnail"]["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

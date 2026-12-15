import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import official_trends
import unittest
from unittest.mock import patch
import json
import datetime
import os
import tempfile


class TestYouTubeSearch(unittest.TestCase):
    def setUp(self):
        self.old_key = os.environ.get("YT_API_KEY")
        os.environ["YT_API_KEY"] = "test_api_key"

    def tearDown(self):
        if self.old_key is None:
            os.environ.pop("YT_API_KEY", None)
        else:
            os.environ["YT_API_KEY"] = self.old_key

    def _video_item(self, video_id, title="Test", channel="Chan", channel_id="UC123",
                    published_at="2024-01-01T00:00:00Z", description=""):
        return {
            "id": {"videoId": video_id},
            "snippet": {
                "title": title,
                "channelTitle": channel,
                "channelId": channel_id,
                "publishedAt": published_at,
                "description": description
            }
        }

    def test_blank_query_raises(self):
        with self.assertRaises(ValueError):
            official_trends.youtube_search("")
        with self.assertRaises(ValueError):
            official_trends.youtube_search("   ")

    def test_long_query_raises(self):
        with self.assertRaises(ValueError):
            official_trends.youtube_search("x" * 501)

    def test_invalid_limit_raises(self):
        with self.assertRaises(ValueError):
            official_trends.youtube_search("test", limit=0)
        with self.assertRaises(ValueError):
            official_trends.youtube_search("test", limit=True)
        with self.assertRaises(ValueError):
            official_trends.youtube_search("test", limit=10.5)

    def test_missing_api_key_no_network(self):
        os.environ.pop("YT_API_KEY", None)
        with patch.object(official_trends, '_request') as mock_req:
            result = official_trends.youtube_search("test")
            mock_req.assert_not_called()
        self.assertEqual(len(result), 1)
        self.assertIn("error", result[0])
        self.assertEqual(result[0]["source"], "youtube-data-api")

    def test_basic_search_with_stats(self):
        search_items = [self._video_item("abc123")]
        videos_items = [{
            "id": "abc123",
            "statistics": {"viewCount": "100", "likeCount": "10", "commentCount": "5"},
            "contentDetails": {"duration": "PT1M30S"}
        }]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": videos_items}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["video_id"], "abc123")
        self.assertEqual(result[0]["title"], "Test")
        self.assertEqual(result[0]["channel"], "Chan")
        self.assertEqual(result[0]["channel_id"], "UC123")
        self.assertEqual(result[0]["views"], 100)
        self.assertEqual(result[0]["likes"], 10)
        self.assertEqual(result[0]["comments"], 5)
        self.assertEqual(result[0]["duration_seconds"], 90)
        self.assertIsNone(result[0]["stats_error"])

    def test_dedupe_video_id(self):
        search_items = [
            self._video_item("same_id", title="First"),
            self._video_item("same_id", title="Second")
        ]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["title"], "First")

    def test_invalid_channel_id_none(self):
        search_items = [self._video_item("abc123", channel_id="not valid!")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["channel_id"])

    def test_invalid_published_at_none(self):
        search_items = [self._video_item("abc123", published_at="not-a-date")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["published_at"])

    def test_future_published_at_none(self):
        future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30)).isoformat()
        search_items = [self._video_item("abc123", published_at=future)]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["published_at"])

    def test_description_scrubbed(self):
        search_items = [self._video_item("abc123", description="Contact me@example.com or 555-123-4567")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertNotIn("me@example.com", result[0]["description"])
        self.assertNotIn("555-123-4567", result[0]["description"])
        self.assertIn("[REDACTED]", result[0]["description"])

    def test_bidi_cleaned_from_title_channel(self):
        search_items = [self._video_item("abc123", title="Test\u200bVideo", channel="Chan\u202a")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(result[0]["title"], "TestVideo")
        self.assertEqual(result[0]["channel"], "Chan")

    def test_stats_missing_none(self):
        search_items = [self._video_item("abc123")]
        videos_items = [{
            "id": "abc123",
            "statistics": {},
            "contentDetails": {}
        }]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": videos_items}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertIsNone(result[0]["views"])
        self.assertIsNone(result[0]["likes"])
        self.assertIsNone(result[0]["comments"])
        self.assertIsNone(result[0]["duration_seconds"])

    def test_stats_zero_kept(self):
        search_items = [self._video_item("abc123")]
        videos_items = [{
            "id": "abc123",
            "statistics": {"viewCount": "0", "likeCount": "0", "commentCount": "0"},
            "contentDetails": {"duration": "PT0S"}
        }]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": videos_items}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(result[0]["views"], 0)
        self.assertEqual(result[0]["likes"], 0)
        self.assertEqual(result[0]["comments"], 0)
        self.assertEqual(result[0]["duration_seconds"], 0)

    def test_stats_failure_keeps_rows(self):
        search_items = [self._video_item("abc123")]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                raise RuntimeError("network error")
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")

        self.assertEqual(len(result), 1)
        self.assertIsNotNone(result[0]["stats_error"])
        self.assertIsNone(result[0]["views"])
        self.assertEqual(result[0]["video_id"], "abc123")

    def test_malformed_item_raises(self):
        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": [{"not": "a dict item"}]}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            with self.assertRaises(RuntimeError):
                official_trends.youtube_search("test")

    def test_malformed_json_raises(self):
        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return b'not json'
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            with self.assertRaises(RuntimeError):
                official_trends.youtube_search("test")

    def test_missing_snippet_raises(self):
        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": [{"id": {"videoId": "x"}}]}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            with self.assertRaises(RuntimeError):
                official_trends.youtube_search("test")


class TestSavedLinks(unittest.TestCase):
    def test_drops_bad_url_keeps_item(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([{"url": "javascript:alert(1)", "title": "Good title"}], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["title"], "Good title")
            self.assertNotIn("url", result[0])
        finally:
            os.unlink(path)

    def test_drops_bad_published_at_keeps_item(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([{"published_at": "not-a-date", "title": "Good title"}], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["title"], "Good title")
            self.assertNotIn("published_at", result[0])
        finally:
            os.unlink(path)

    def test_keeps_valid_url_and_published_at(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([{
                "url": "https://example.com/video",
                "published_at": "2024-01-01T00:00:00Z",
                "title": "Good"
            }], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["url"], "https://example.com/video")
            self.assertEqual(result[0]["published_at"], "2024-01-01T00:00:00Z")
        finally:
            os.unlink(path)


class TestGoogleTrends(unittest.TestCase):
    def test_blank_and_duplicate_skipped(self):
        rss = b'''<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item><title>   </title></item>
            <item><title>Same</title></item>
            <item><title>Same</title></item>
        </channel></rss>'''
        with patch.object(official_trends, '_request', return_value=rss):
            result = official_trends.google_trends_in(limit=10)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["topic"], "Same")

    def test_blank_only_returns_empty(self):
        rss = b'''<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item><title>   </title></item>
            <item><title></title></item>
        </channel></rss>'''
        with patch.object(official_trends, '_request', return_value=rss):
            result = official_trends.google_trends_in(limit=10)
        self.assertEqual(result, [])


class TestCollect(unittest.TestCase):
    def setUp(self):
        self.old_key = os.environ.get("YT_API_KEY")
        os.environ["YT_API_KEY"] = "test_api_key"

    def tearDown(self):
        if self.old_key is None:
            os.environ.pop("YT_API_KEY", None)
        else:
            os.environ["YT_API_KEY"] = self.old_key

    def test_collect_mocks_both_endpoints(self):
        trends_rss = b'<?xml version="1.0" encoding="UTF-8"?><rss><channel><item><title>Trend</title></item></channel></rss>'
        search_response = {
            "items": [
                {
                    "id": {"videoId": "vid123"},
                    "snippet": {
                        "title": "Test Video",
                        "channelTitle": "Test Channel",
                        "channelId": "UC123",
                        "publishedAt": "2024-01-01T00:00:00Z",
                        "description": ""
                    }
                }
            ]
        }
        videos_response = {"items": []}

        def fake_request(url, headers=None):
            if 'trends.google.com' in url:
                return trends_rss
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps(search_response).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps(videos_response).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            result = official_trends.collect(queries=["test query"])

        sources = [r["source"] for r in result]
        self.assertIn("google-trends-rss", sources)
        self.assertIn("youtube-data-api", sources)

    def test_collect_google_blank_duplicate(self):
        trends_rss = b'''<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item><title>   </title></item>
            <item><title>Same</title></item>
            <item><title>Same</title></item>
        </channel></rss>'''
        search_response = {"items": []}

        def fake_request(url, headers=None):
            if 'trends.google.com' in url:
                return trends_rss
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps(search_response).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            result = official_trends.collect(queries=["test"])

        trends = [r for r in result if r["source"] == "google-trends-rss"]
        self.assertEqual(len(trends), 1)
        self.assertEqual(trends[0]["topic"], "Same")

    def test_collect_blank_query_error_row(self):
        trends_rss = b'<?xml version="1.0" encoding="UTF-8"?><rss><channel></channel></rss>'
        search_response = {"items": []}

        def fake_request(url, headers=None):
            if 'trends.google.com' in url:
                return trends_rss
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps(search_response).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            result = official_trends.collect(queries=[""])

        errors = [r for r in result if "error" in r]
        self.assertTrue(any(r["source"] == "youtube-data-api" for r in errors))



class TestHardeningProbes(unittest.TestCase):
    def setUp(self):
        self.old_key = os.environ.get("YT_API_KEY")
        os.environ["YT_API_KEY"] = "test_api_key"

    def tearDown(self):
        if self.old_key is None:
            os.environ.pop("YT_API_KEY", None)
        else:
            os.environ["YT_API_KEY"] = self.old_key

    def test_saved_links_allowlist_secret_pii_drop_zero_kept(self):
        item = {"title": "token=abc123secret", "topic": "haldi reel",
                "api_key": "abc123secret", "error": "nakli",
                "note": "call 555-123-4567 par", "views": 0,
                "likes": float("nan"), "comments": float("inf"),
                "url": "javascript:alert(1)", "extra_field": "x" * 400}
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump([item], f)
            path = f.name
        try:
            result = official_trends.saved_links(path)
        finally:
            os.unlink(path)
        self.assertEqual(len(result), 1)
        row = result[0]
        self.assertEqual(row["topic"], "haldi reel")
        self.assertEqual(row["views"], 0)  # asal 0 barkarar
        for gone in ("title", "api_key", "error", "likes", "comments",
                     "url", "extra_field"):
            self.assertNotIn(gone, row)
        self.assertNotIn("555-123-4567", row["note"])
        self.assertNotIn("abc123secret", json.dumps(row))

    def test_absurd_duration_count_none_no_crash(self):
        self.assertIsNone(official_trends._parse_duration("P999999999D"))
        self.assertIsNone(official_trends._parse_duration("P" + "9" * 5000 + "D"))
        self.assertIsNone(official_trends._parse_count("9" * 5000))
        self.assertEqual(official_trends._parse_count("0"), 0)
        self.assertEqual(official_trends._parse_duration("PT0S"), 0)
        # seema note: components judte hain, normalize nahi hote
        self.assertEqual(official_trends._parse_duration("PT24H60M60S"), 90060)

    def test_google_bidi_duplicate_one_row(self):
        rss = ('<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
               '<item><title>Same\u202e</title></item>'
               '<item><title>Same</title></item>'
               '</channel></rss>').encode()
        with patch.object(official_trends, '_request', return_value=rss):
            result = official_trends.google_trends_in(limit=10)
        self.assertEqual([r["topic"] for r in result], ["Same"])

    def test_youtube_bad_channel_and_future_date_none(self):
        search_items = [{
            "id": {"videoId": "abc123"},
            "snippet": {"title": "T\u202e", "channelTitle": "C",
                        "channelId": "../../etc",
                        "publishedAt": "2999-99-99T00:00:00Z",
                        "description": "key=abc123secret 555-123-4567"}}]

        def fake_request(url, headers=None):
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": search_items}).encode()
            if 'googleapis.com/youtube/v3/videos' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request):
            result = official_trends.youtube_search("test")
        self.assertIsNone(result[0]["channel_id"])
        self.assertIsNone(result[0]["published_at"])
        self.assertNotIn("\u202e", result[0]["title"])
        self.assertNotIn("abc123secret", result[0]["description"])
        self.assertNotIn("555-123-4567", result[0]["description"])

    def test_collect_duplicate_query_one_search_call(self):
        calls = []

        def fake_request(url, headers=None):
            calls.append(url)
            if 'trends.google.com' in url:
                return b'<?xml version="1.0"?><rss><channel></channel></rss>'
            if 'googleapis.com/youtube/v3/search' in url:
                return json.dumps({"items": []}).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(official_trends, '_request', side_effect=fake_request), \
             patch.object(official_trends, 'saved_links', return_value=[]):
            official_trends.collect(
                queries=["Test Query", " test  query ", "TEST QUERY"])
        searches = [u for u in calls if '/youtube/v3/search' in u]
        self.assertEqual(len(searches), 1)

if __name__ == "__main__":
    unittest.main()

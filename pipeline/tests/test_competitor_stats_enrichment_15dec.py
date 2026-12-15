import os, sys, json, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import official_trends as OT
import analytics_learning as AL

SEARCH = {"items": [
    {"id": {"videoId": "vid1"}, "snippet": {"title": "Shayari One", "channelTitle": "Chan A",
     "channelId": "UC1", "publishedAt": "2026-12-01T00:00:00Z", "description": "d" * 600}},
    {"id": {"videoId": "vid1"}, "snippet": {"title": "Dup", "channelTitle": "Chan A"}},
    {"id": {"videoId": "bad id!"}, "snippet": {"title": "NoStats", "channelTitle": "Chan B"}},
    {"id": {"videoId": "vid2"}, "snippet": {"title": "Zero Likes", "channelTitle": "Chan C"}},
]}
VIDEOS = {"items": [
    {"id": "vid1", "statistics": {"viewCount": "1000", "commentCount": "5"},
     "contentDetails": {"duration": "PT1M30S"}},
    {"id": "vid2", "statistics": {"viewCount": "0", "likeCount": "0", "commentCount": "0"},
     "contentDetails": {"duration": "PT45S"}},
]}

class FakeReq:
    def __init__(self, search=SEARCH, videos=VIDEOS, fail_videos=False):
        self.calls = []; self.search = search; self.videos = videos; self.fail_videos = fail_videos
    def __call__(self, url):
        self.calls.append(url)
        if "/videos?" in url:
            if self.fail_videos: raise RuntimeError("boom key=SECRETVALUE")
            return json.dumps(self.videos).encode()
        return self.search if isinstance(self.search, bytes) else json.dumps(self.search).encode()

class TestCompetitor(unittest.TestCase):
    def setUp(self):
        self.old_key = os.environ.get("YT_API_KEY"); self.old_req = OT._request
        os.environ["YT_API_KEY"] = "dummy"
    def tearDown(self):
        OT._request = self.old_req
        if self.old_key is None: os.environ.pop("YT_API_KEY", None)
        else: os.environ["YT_API_KEY"] = self.old_key

    def test_quota(self):
        self.assertEqual(OT.quota_estimate(0)["units"], 0)
        self.assertEqual(OT.quota_estimate(3)["units"], 303)
        self.assertEqual(OT.quota_estimate(3, with_stats=False)["units"], 300)
        self.assertIn("NOT VERIFIED", OT.quota_estimate(1)["note"])
        for bad in (-1, True, "2"):
            with self.assertRaises(ValueError): OT.quota_estimate(bad)
    def test_parse_helpers(self):
        self.assertIsNone(OT._parse_duration("PT")); self.assertIsNone(OT._parse_duration("x"))
        self.assertIsNone(OT._parse_duration(None)); self.assertEqual(OT._parse_duration("P1DT2H3M4S"), 93784)
        self.assertEqual(OT._parse_count("0"), 0); self.assertIsNone(OT._parse_count(None))
        self.assertIsNone(OT._parse_count(True)); self.assertIsNone(OT._parse_count("-5"))
    def test_whitespace_and_blank_key(self):
        OT._request = FakeReq()
        with self.assertRaises(ValueError): OT.youtube_search("   ")
        os.environ["YT_API_KEY"] = "  "
        fake = FakeReq(); OT._request = fake
        self.assertIn("error", OT.youtube_search("shayari")[0]); self.assertEqual(fake.calls, [])
    def test_enriched_rows(self):
        OT._request = FakeReq()
        rows = OT.youtube_search("shayari")
        self.assertEqual([r["title"] for r in rows], ["Shayari One", "NoStats", "Zero Likes"])  # dup gaya
        r = rows[0]
        self.assertEqual((r["topic"], r["channel_id"], r["video_id"], r["views"], r["comments"], r["duration_seconds"]),
                         ("Shayari One", "UC1", "vid1", 1000, 5, 90))
        self.assertIsNone(r["likes"])  # hidden != 0
        self.assertEqual(len(r["description"]), 500)
        self.assertIsNone(rows[1]["video_id"]); self.assertIsNone(rows[1]["views"])
        self.assertEqual((rows[2]["views"], rows[2]["likes"]), (0, 0))  # asal 0
    def test_stats_fail_rows_bache(self):
        OT._request = FakeReq(fail_videos=True)
        rows = OT.youtube_search("shayari")
        self.assertEqual(len(rows), 3); self.assertTrue(rows[0]["stats_error"])
        self.assertNotIn("SECRETVALUE", rows[0]["stats_error"])
    def test_no_stats_no_second_call(self):
        fake = FakeReq(); OT._request = fake
        OT.youtube_search("shayari", with_stats=False)
        self.assertEqual(len(fake.calls), 1)
    def test_search_bad_shape_raises(self):
        for bad in (b"not json", {"items": {}}, {"items": ["x"]},
                    {"items": [{"id": {}}]},
                    {"items": [{"snippet": {"title": 1, "channelTitle": "c"}}]}):
            OT._request = FakeReq(search=bad)
            with self.assertRaises(RuntimeError): OT.youtube_search("q")
    def test_competitor_inputs(self):
        OT._request = FakeReq()
        inp = AL.competitor_inputs(OT.youtube_search("shayari"))
        self.assertEqual(len(inp), 3)
        self.assertEqual((inp[0]["views"], inp[0]["video_id"], inp[0]["duration_seconds"]), (1000, "vid1", 90))
        self.assertEqual(inp[0]["status"], "IDEA_ONLY"); self.assertFalse(inp[0]["publishing_permission"])
        # topic-only, int title skip, int title + topic fallback, lamba id None, error skip
        out = AL.competitor_inputs([
            {"source": "youtube-data-api", "topic": "Sirf Topic", "channel": "C"},
            {"title": 123}, {"title": 123, "topic": "Fallback"},
            {"title": "Lamba", "video_id": "x" * 200},
            {"error": "skip", "title": "Nahi"}])
        self.assertEqual([o["title"] for o in out], ["Sirf Topic", "Fallback", "Lamba"])
        self.assertIsNone(out[0]["views"]); self.assertIsNone(out[2]["video_id"])

if __name__ == "__main__":
    unittest.main()

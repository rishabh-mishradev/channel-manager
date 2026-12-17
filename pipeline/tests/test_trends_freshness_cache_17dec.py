"""17 Dec lane B saboot: YouTube freshness + trends cache.

Quota jad: competitor discovery roz 3 channel x 2 query x 100 =
600 unit, trends search 3 query x 101 = 303 unit, same-day rerun
par bhi pura dobara. Fix: competitor same-day (IST) freshness
skip + roz 1 query rotation (dusri fallback/agla din), trends
collect TTL cache + fail par purana cache wajah ke saath.
Fixture/mock hi hai, live API nahi.
"""
import copy
import datetime
import json
import os
import sys
import unittest
import urllib.parse
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import competitor_engine as ce
import official_trends as ot

NOW = datetime.datetime(2026, 12, 17, 15, 0,
                        tzinfo=datetime.timezone.utc)  # 20:30 IST


def cand(cid, subs=5000, views=900000, videos=100):
    return {"channel_id": cid, "title": cid, "subscribers": subs,
            "views": views, "videos": videos,
            "views_per_video": views / videos, "platform": "youtube"}


class Resp:
    def __init__(self, payload):
        self.payload = payload

    def read(self, n=-1):
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_opener(calls, fail_queries=()):
    def opener(req, timeout=None):
        url = req.full_url
        calls.append(url)
        if "/search?" in url:
            q = urllib.parse.parse_qs(
                urllib.parse.urlparse(url).query)["q"][0]
            if q in fail_queries:
                raise ConnectionError("jhatka")
            return Resp({"items": [
                {"snippet": {"channelId": "UCpeer"}}]})
        return Resp({"items": [{
            "id": "UCpeer", "snippet": {"title": "Peer"},
            "statistics": {"subscriberCount": "5000",
                           "viewCount": "900000",
                           "videoCount": "100"}}]})
    return opener


class CompetitorFreshnessTest(unittest.TestCase):
    def _fresh_state(self, updated_at, band=(50, 50000)):
        return {
            "competitors": {ch: [cand("UCold_" + ch)]
                            for ch in ce.CHANNELS},
            "competitors_status": {ch: {
                "status": "ok", "count": 1, "band": list(band),
                "updated_at": updated_at} for ch in ce.CHANNELS},
            "competitors_updated_at": updated_at,
            "channel_metrics": {}}

    def test_aaj_ka_data_search_skip_zero_quota(self):
        # Aaj 10:00 IST = 04:30 UTC refresh hua tha.
        state = self._fresh_state("2026-12-17T04:30:00+00:00")
        before = copy.deepcopy(state["competitors"])
        with patch.object(ce, "discover_candidates",
                          side_effect=AssertionError("search chala")):
            summary = ce.update_competitors(state, now=NOW)
        self.assertEqual(summary["quota_units"], 0)
        self.assertEqual(state["competitors"], before)
        for ch in ce.CHANNELS:
            entry = summary["channels"][ch]
            self.assertEqual(entry["status"], "fresh_skip")
            self.assertEqual(entry["quota_units"], 0)
            self.assertIn("fresh", entry["reason"])
            # updated_at aage nahi badha — kal refresh pakka hoga.
            self.assertEqual(entry["updated_at"],
                             "2026-12-17T04:30:00+00:00")
        self.assertEqual(state["competitors_updated_at"],
                         "2026-12-17T04:30:00+00:00")

    def test_kal_ka_data_refresh_hota_hai(self):
        state = self._fresh_state("2026-12-16T04:30:00+00:00")
        calls = []
        summary = ce.update_competitors(
            state, env={"YOUTUBE_API_KEY": "x"},
            opener=make_opener(calls), now=NOW)
        searches = [u for u in calls if "/search?" in u]
        # Rotation: 1 query/channel = 3 search, 303 unit kul.
        self.assertEqual(len(searches), 3)
        self.assertEqual(summary["quota_units"], 303)
        for ch in ce.CHANNELS:
            self.assertEqual(summary["channels"][ch]["status"], "ok")
            self.assertEqual(
                summary["channels"][ch]["quota_units"], 101)

    def test_band_badla_toh_fresh_skip_nahi(self):
        state = self._fresh_state("2026-12-17T04:30:00+00:00",
                                  band=(50, 50000))
        state["channel_metrics"] = {
            ch: {"subscribers": 100000, "views": 0}
            for ch in ce.CHANNELS}
        calls = []
        summary = ce.update_competitors(
            state, env={"YOUTUBE_API_KEY": "x"},
            opener=make_opener(calls), now=NOW)
        self.assertEqual(summary["quota_units"], 303)
        self.assertNotEqual(summary["channels"]["snap"]["status"],
                            "fresh_skip")

    def test_future_stamp_fresh_nahi(self):
        # Aaj IST par future time ka stamp clock/state gadbad hai.
        state = self._fresh_state("2026-12-17T17:00:00+00:00")
        calls = []
        summary = ce.update_competitors(
            state, env={"YOUTUBE_API_KEY": "x"},
            opener=make_opener(calls), now=NOW)
        self.assertEqual(summary["quota_units"], 303)

    def test_status_kept_old_fresh_nahi_maana_jata(self):
        state = self._fresh_state("2026-12-17T04:30:00+00:00")
        for ch in ce.CHANNELS:
            state["competitors_status"][ch]["status"] = "kept_old"
        with patch.object(
                ce, "discover_candidates",
                return_value=([], 0, "YOUTUBE_API_KEY nahi hai")):
            summary = ce.update_competitors(state, env={}, now=NOW)
        self.assertEqual(summary["channels"]["snap"]["status"],
                         "kept_old")
        self.assertIn("YOUTUBE_API_KEY",
                      summary["channels"]["snap"]["error"])


class CompetitorRotationTest(unittest.TestCase):
    def test_rotation_roz_alag_query_ek_search(self):
        seen = []
        for day in (738000, 738001):  # lagataar do din
            calls = []
            cands, quota, err = ce.discover_candidates(
                "snap", env={"YOUTUBE_API_KEY": "x"},
                opener=make_opener(calls), rotate_day=day)
            searches = [u for u in calls if "/search?" in u]
            self.assertEqual(len(searches), 1)
            self.assertEqual(quota, 101)
            self.assertEqual(err, "")
            self.assertEqual(len(cands), 1)
            seen.append(urllib.parse.parse_qs(
                urllib.parse.urlparse(searches[0]).query)["q"][0])
        self.assertEqual(set(seen), set(ce.NICHE_QUERIES["snap"]))

    def test_rotation_primary_fail_dusri_fallback(self):
        primary = ce.NICHE_QUERIES["snap"][738000 % 2]
        calls = []
        with patch.object(ce.time, "sleep"):
            cands, quota, err = ce.discover_candidates(
                "snap", env={"YOUTUBE_API_KEY": "x"},
                opener=make_opener(calls, fail_queries={primary}),
                rotate_day=738000)
        # Primary 2 attempt (retry) + fallback 1 + channels.list 1.
        self.assertEqual(quota, 301)
        self.assertEqual(len(cands), 1)
        self.assertTrue(err)  # wajah note barkarar

    def test_bina_rotation_purana_bartaav_do_query(self):
        calls = []
        cands, quota, err = ce.discover_candidates(
            "snap", env={"YOUTUBE_API_KEY": "x"},
            opener=make_opener(calls))
        self.assertEqual(quota, 201)
        self.assertEqual(len(cands), 1)


class TrendsCacheTest(unittest.TestCase):
    def setUp(self):
        self.google_calls = 0
        self.search_calls = 0

    def _collect(self, cache, now=NOW, ttl=None, fail=False):
        def fake_google(limit=15):
            self.google_calls += 1
            if fail:
                raise RuntimeError("rss down")
            return [{"source": "google-trends-rss",
                     "topic": "Aaj Ka Trend"}]

        def fake_search(q, limit=10, *, with_stats=True):
            self.search_calls += 1
            if fail:
                raise RuntimeError("quota khatm")
            return [{"source": "youtube-data-api",
                     "topic": "Viral Shayari", "title": "Viral Shayari",
                     "views": 1000, "published_at": "2026-12-16"}]

        with patch.object(ot, "google_trends_in", fake_google), \
                patch.object(ot, "youtube_search", fake_search), \
                patch.object(ot, "saved_links", return_value=[]), \
                patch.object(ot, "competitor_watchlist_ids",
                             return_value=[]):
            return ot.collect(queries=("hindi shayari reel",),
                              cache=cache, now=now,
                              ttl_seconds=ttl)

    def test_same_day_rerun_cache_se_search_nahi(self):
        cache = {}
        first = self._collect(cache)
        second = self._collect(
            cache, now=NOW + datetime.timedelta(hours=3))
        self.assertEqual(self.search_calls, 1)
        self.assertEqual(self.google_calls, 1)
        tagged = [r for r in second if r.get("niche_channel")]
        self.assertEqual(len(tagged), 1)
        self.assertEqual(tagged[0]["topic"], "Viral Shayari")
        # Cache JSON-safe hai — state mein persist ho sakta hai.
        json.dumps(cache)
        # Mutation isolation: pehli copy badlo, cache na badle.
        first[1]["topic"] = "BADLA"
        third = self._collect(
            cache, now=NOW + datetime.timedelta(hours=4))
        self.assertEqual(self.search_calls, 1)
        self.assertIn("Viral Shayari",
                      [r.get("topic") for r in third])

    def test_ttl_khatm_par_fresh_fetch(self):
        cache = {}
        self._collect(cache)
        self._collect(cache, now=NOW + datetime.timedelta(hours=21))
        self.assertEqual(self.search_calls, 2)
        self.assertEqual(self.google_calls, 2)

    def test_fail_par_purana_cache_wajah_saath(self):
        cache = {}
        self._collect(cache)
        out = self._collect(
            cache, now=NOW + datetime.timedelta(hours=30), fail=True)
        topics = [r.get("topic") for r in out]
        self.assertIn("Viral Shayari", topics)
        self.assertIn("Aaj Ka Trend", topics)
        markers = [r for r in out
                   if r.get("status") == "stale_cache_fallback"]
        self.assertEqual(len(markers), 2)
        for m in markers:
            self.assertIn("purana cache", m["error"])
            self.assertTrue(m["cache_fetched_at"])

    def test_error_row_par_bhi_stale_fallback(self):
        cache = {}
        self._collect(cache)

        def no_key_search(q, limit=10, *, with_stats=True):
            return [{"source": "youtube-data-api",
                     "error": "YOUTUBE_API_KEY env mein nahi"}]

        with patch.object(ot, "google_trends_in", return_value=[]), \
                patch.object(ot, "youtube_search", no_key_search), \
                patch.object(ot, "saved_links", return_value=[]), \
                patch.object(ot, "competitor_watchlist_ids",
                             return_value=[]):
            out = ot.collect(
                queries=("hindi shayari reel",), cache=cache,
                now=NOW + datetime.timedelta(hours=30))
        self.assertIn("Viral Shayari", [r.get("topic") for r in out])
        marker = [r for r in out
                  if r.get("status") == "stale_cache_fallback"]
        self.assertEqual(len(marker), 1)
        self.assertIn("YOUTUBE_API_KEY", marker[0]["error"])

    def test_cache_na_ho_fail_asal_error_waisa(self):
        out = self._collect({}, fail=True)
        errors = [r for r in out if r.get("error")]
        self.assertEqual(len(errors), 2)
        self.assertFalse(any(
            r.get("status") == "stale_cache_fallback" for r in out))

    def test_bina_cache_purana_bartaav_har_baar_fresh(self):
        # Caller cache/env na de toh cache band — purane test/caller
        # ka bartaav nahi badalta, har collect fresh fetch.
        with patch.dict(os.environ):
            os.environ.pop("TRENDS_CACHE_FILE", None)
            self._collect(None)
            self._collect(None)
        self.assertEqual(self.search_calls, 2)

    def test_ttl_zero_cache_band(self):
        cache = {}
        self._collect(cache, ttl=0)
        self._collect(cache, ttl=0)
        self.assertEqual(self.search_calls, 2)


if __name__ == "__main__":
    unittest.main()

"""Egress jad-fix (1 Jan 2027): behaviour tests (source grep nahi).

Supabase uncached egress 114% ho gaya tha. Yahan nakli opener se
asal vyavhaar pakda jata hai:
- fetch pehle sirf id+updated_at list maangta hai (chhota), phir
  chuni hui row ka data alag se — saari rows ka data ek saath nahi.
- media upload par cache-control header jata hai.
"""
import json
import os
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))
import supabase_sync as ss

ENV = {"SUPABASE_URL": "https://example.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_TEST_do_not_print"}
USER_ROW = "11111111-2222-3333-4444-555555555555"
STATE = {"noveltyLedger": [], "posts": [{"id": "p1", "channel": "snap"}],
         "updatedAt": "2026-12-14T10:00:00Z"}


class EgressJadfixTest(unittest.TestCase):
    def test_fetch_meta_first_phir_single_row_data(self):
        rows = [
            {"id": USER_ROW, "data": STATE,
             "updated_at": "2026-12-14T10:00:00Z"},
            {"id": "rishabh", "data": {"posts": [{"id": "legacy"}]},
             "updated_at": "2026-12-14T23:00:00Z"},
        ]
        seen = []

        def opener(method, url, headers, body):
            seen.append((method, url, body))
            q = dict(urllib.parse.parse_qsl(
                urllib.parse.urlsplit(url).query))
            out = rows
            if q.get("id", "").startswith("eq."):
                out = [r for r in rows if r.get("id") == q["id"][3:]]
            if q.get("select") == "id,updated_at":
                out = [{"id": r["id"], "updated_at": r["updated_at"]}
                       for r in out]
            return 200, json.dumps(out)

        c = ss.SupabaseState(env=dict(ENV), opener=opener)
        fetched = c.fetch()
        first_q = dict(urllib.parse.parse_qsl(
            urllib.parse.urlsplit(seen[0][1]).query))
        self.assertEqual(seen[0][0], "GET")
        self.assertEqual(first_q.get("select"), "id,updated_at")
        # poori rows ka data ek saath nahi maanga gaya
        full_lists = [u for _m, u, _b in seen
                      if dict(urllib.parse.parse_qsl(
                          urllib.parse.urlsplit(u).query)
                      ).get("select") == "id,data,updated_at"]
        self.assertEqual(len(full_lists), 1)
        self.assertEqual(c.state_id, USER_ROW)
        self.assertEqual(fetched["updatedAt"], STATE["updatedAt"])

    def test_upload_cache_control_header(self):
        seen = []

        def opener(method, url, headers, body):
            seen.append((method, url, dict(headers or {})))
            return 201, json.dumps({"Key": "x"})

        c = ss.SupabaseState(env=dict(ENV), opener=opener)
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as fh:
            fh.write(b"\x00" * 2048)
            path = fh.name
        try:
            c.upload_media(path, "snap/obj.mp4")
        finally:
            os.unlink(path)
        # object read-back alag baat hai; yahan upload POST ke header
        # par cache-control pakka dekhna hai (egress cache hit).
        posts = [h for m, _u, h in seen if m == "POST"]
        self.assertTrue(posts)
        headers = {str(k).lower(): v for k, v in posts[0].items()}
        self.assertEqual(headers.get("cache-control"),
                         "max-age=604800")


if __name__ == "__main__":
    unittest.main()

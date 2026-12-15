"""Batch16: metadata_limits wiring posting.py mein.

Limit paar = error + poster zero (opener/transport kabhi nahi),
title silent truncation band, sahi metadata par dry-run barkarar.
Posting taale band, network zero."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import posting


def boom(*a, **k):
    raise AssertionError("poster/network chala — metadata gate fail")


class MetadataPostingTests(unittest.TestCase):
    def test_yt_title_101_blocked_not_truncated(self):
        r = posting.yt_upload("snap", "x" * 101, "desc", ["a"],
                              opener=boom, transport=boom)
        self.assertIn("error", r)
        self.assertTrue(r["dry_run"])
        self.assertTrue(any("100" in p for p in r["problems"]))
        self.assertNotIn("payload", r)

    def test_yt_description_and_tags_limits(self):
        for title, desc, tags in (
                ("ok", "d" * 5001, []),
                ("ok <b>", "d", []),
                ("ok", "d", ["dup", "DUP"]),
                ("ok", "d", ["t" * 600])):
            r = posting.yt_upload("snap", title, desc, tags,
                                  opener=boom, transport=boom)
            self.assertIn("error", r, (title, desc[:5], tags))
            self.assertTrue(r["dry_run"])

    def test_yt_valid_dry_run_payload_clean(self):
        r = posting.yt_upload("snap", "  Sahi title  ", "desc",
                              [" shayari "], opener=boom, transport=boom)
        self.assertTrue(r["dry_run"], r)
        payload = r.get("payload") or {}
        self.assertEqual(payload["snippet"]["title"], "Sahi title")
        self.assertEqual(payload["snippet"]["tags"], ["shayari"])

    def test_ig_caption_limits_poster_zero(self):
        for caption in ("c" * 2201, "", " ".join("#t%d" % i
                                                 for i in range(31)),
                        "#dup #DUP caption"):
            r = posting.ig_post_reel("snap", "https://x.test/v.mp4",
                                     caption, opener=boom)
            self.assertIn("error", r, caption[:30])
            self.assertTrue(r["dry_run"])
        r = posting.ig_post_reel_resumable("snap", "/nope.mp4",
                                           "c" * 2201, opener=boom,
                                           transport=boom)
        self.assertIn("error", r)
        self.assertTrue(r["dry_run"])

    def test_ig_valid_dry_run_barkarar(self):
        r = posting.ig_post_reel("snap", "https://x.test/v.mp4",
                                 "dil se #shayari", opener=boom)
        self.assertTrue(r["dry_run"], r)
        self.assertNotIn("error", r)


if __name__ == "__main__":
    unittest.main()

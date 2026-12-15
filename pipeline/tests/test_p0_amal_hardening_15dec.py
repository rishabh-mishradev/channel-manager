# pipeline/tests/test_p0_amal_hardening_15dec.py
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import p0_amal as p0


class TestValidateSongOutputPairHardening(unittest.TestCase):
    def test_max_sec_string_crash(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = "abc"
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertIsInstance(result, dict)
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_sec" in p for p in result["problems"]))

    def test_max_sec_negative(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = -5
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_max_sec_missing(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        del teaser_meta["max_sec"]
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_sec" in p for p in result["problems"]))

    def test_max_sec_float(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = 30.9
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_max_sec_bool(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = True
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_w_float(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["w"] = 1920.0
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_valid_pair(self):
        result = p0.validate_song_output_pair(p0.song_outputs()["long"], p0.song_outputs()["teaser"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["problems"], [])

    def test_sha_case_insensitive(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["sha256"] = "AB" * 32
        teaser_meta["sha256"] = "ab" * 32
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sha" in p for p in result["problems"]))

    def test_sha_with_spaces(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["sha256"] = "a" * 64
        teaser_meta["sha256"] = "  " + "A" * 64 + "  "
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_sha_invalid_format(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["sha256"] = "nothex"
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sha" in p for p in result["problems"]))

    def test_duration_teaser_too_long(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["duration"] = 300
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration" in p for p in result["problems"]))

    def test_duration_teaser_ok(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["duration"] = 20
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertTrue(result["ok"])

    def test_duration_missing_ok(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        # no duration key; should still pass
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertTrue(result["ok"])

    def test_duration_sec_teaser_too_long(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["duration_sec"] = 31
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])


class TestScheduleOfHardening(unittest.TestCase):
    def test_invalid_time_plus(self):
        with self.assertRaises(ValueError):
            p0.schedule_of({"scheduleDate": "2025-01-01", "scheduleTime": "+9:30"})

    def test_invalid_time_colon_plus(self):
        with self.assertRaises(ValueError):
            p0.schedule_of({"scheduleDate": "2025-01-01", "scheduleTime": "09:+5"})

    def test_valid_time(self):
        result = p0.schedule_of({"scheduleDate": "2025-01-01", "scheduleTime": "09:05"})
        self.assertEqual(result, {"date": "2025-01-01", "time": "09:05"})

    def test_invalid_date_format(self):
        with self.assertRaises(ValueError):
            p0.schedule_of({"scheduleDate": "2025-1-01", "scheduleTime": "10:00"})

    def test_missing_fields(self):
        result = p0.schedule_of({})
        self.assertEqual(result, {"date": "", "time": ""})


class TestVisualAllowedMatrix(unittest.TestCase):
    def test_snap_bakchodi_2d(self):
        self.assertTrue(p0.visual_allowed("snap", "bakchodi", "2d"))

    def test_snap_shayari_2d_false(self):
        self.assertFalse(p0.visual_allowed("snap", "shayari", "2d"))

    def test_snap_shayari_real_photo(self):
        self.assertTrue(p0.visual_allowed("snap", "shayari", "real-photo"))

    def test_snap_song_real_photo(self):
        self.assertTrue(p0.visual_allowed("snap", "song", "real-photo"))

    def test_ramtech_mockup_screen_recording(self):
        self.assertTrue(p0.visual_allowed("ramtech", "mockup", "screen-recording"))

    def test_framewala_thumbnail_mockup(self):
        self.assertTrue(p0.visual_allowed("framewala", "thumbnail", "mockup"))

    def test_ramtech_shayari_real_photo_false(self):
        self.assertFalse(p0.visual_allowed("ramtech", "shayari", "real-photo"))

    def test_framewala_song_real_photo_false(self):
        self.assertFalse(p0.visual_allowed("framewala", "song", "real-photo"))

    def test_unknown_channel_false(self):
        self.assertFalse(p0.visual_allowed("unknown", "shayari", "real-photo"))

    def test_painting_like_false(self):
        self.assertFalse(p0.visual_allowed("snap", "comedy", "painting"))

    def test_reel_video_all_channels(self):
        self.assertTrue(p0.visual_allowed("snap", "reel", "video"))
        self.assertTrue(p0.visual_allowed("ramtech", "reel", "video"))
        self.assertTrue(p0.visual_allowed("framewala", "reel", "video"))

    def test_ramtech_template_video_false(self):
        self.assertFalse(p0.visual_allowed("ramtech", "template", "video"))

    def test_snap_broll_video_false(self):
        self.assertFalse(p0.visual_allowed("snap", "broll", "video"))

    def test_snap_reel_screen_recording_false(self):
        self.assertFalse(p0.visual_allowed("snap", "reel", "screen-recording"))

    def test_framewala_broll_video_true(self):
        self.assertTrue(p0.visual_allowed("framewala", "broll", "video"))

    def test_ramtech_demo_screen_recording_false(self):
        self.assertFalse(p0.visual_allowed("ramtech", "demo", "screen-recording"))


class TestIsolatedRowsAliases(unittest.TestCase):
    def test_snapbakchod_alias(self):
        rows = [{"channel": "snapbakchod", "id": 1}]
        result = p0.isolated_rows(rows, "snap")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["channel"], "snapbakchod")

    def test_ramtechlabs_alias(self):
        rows = [{"channel": "ramtechlabs", "id": 2}]
        result = p0.isolated_rows(rows, "ramtech")
        self.assertEqual(len(result), 1)

    def test_editing_alias(self):
        rows = [{"channel": "editing", "id": 3}]
        result = p0.isolated_rows(rows, "framewala")
        self.assertEqual(len(result), 1)

    def test_unknown_channel_returns_empty(self):
        rows = [{"channel": "snap", "id": 4}]
        result = p0.isolated_rows(rows, "unknown")
        self.assertEqual(result, [])

    def test_requested_alias(self):
        rows = [{"channel": "snap", "id": 5}]
        result = p0.isolated_rows(rows, "snapbakchod")
        self.assertEqual(len(result), 1)


class TestTypeSafety(unittest.TestCase):
    def test_validate_returns_dict_always(self):
        result = p0.validate_song_output_pair("not dict", {})
        self.assertIsInstance(result, dict)
        result = p0.validate_song_output_pair({}, None)
        self.assertIsInstance(result, dict)

    def test_visual_allowed_returns_bool_always(self):
        self.assertIsInstance(p0.visual_allowed(None, "x", "y"), bool)
        self.assertIsInstance(p0.visual_allowed("snap", 123, "2d"), bool)


if __name__ == "__main__":
    unittest.main()

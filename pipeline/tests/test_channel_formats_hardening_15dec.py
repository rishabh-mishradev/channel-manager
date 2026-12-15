import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import channel_formats


def _make_file(path, data=b"test-data"):
    with open(path, "wb") as f:
        f.write(data)


def _make_sparse_file(path, size):
    with open(path, "wb") as f:
        f.truncate(size)


def _fake_run_ok(cmd, timeout=600):
    out_path = cmd[-1]
    with open(out_path, "wb") as f:
        f.write(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2avc1mp41")


class TestCheckFormatAllowed(unittest.TestCase):
    def test_snap_all_allowed_pass(self):
        for fmt in channel_formats.FORMAT_RULES["snap"]["allowed"]:
            with self.subTest(fmt=fmt):
                self.assertTrue(channel_formats.check_format("snap", fmt))

    def test_ramtech_all_allowed_pass(self):
        for fmt in channel_formats.FORMAT_RULES["ramtech"]["allowed"]:
            with self.subTest(fmt=fmt):
                self.assertTrue(channel_formats.check_format("ramtech", fmt))

    def test_editing_all_allowed_pass(self):
        for fmt in channel_formats.FORMAT_RULES["editing"]["allowed"]:
            with self.subTest(fmt=fmt):
                self.assertTrue(channel_formats.check_format("editing", fmt))


class TestCheckFormatBanned(unittest.TestCase):
    def test_snap_painting_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "painting")
        self.assertIn("BAN", str(ctx.exception))

    def test_snap_anime_visual_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "Anime Visual")
        self.assertIn("BAN", str(ctx.exception))

    def test_snap_cartoon_photo_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "cartoon_photo")
        self.assertIn("BAN", str(ctx.exception))

    def test_ramtech_painting_style_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("ramtech", "painting style")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_fake_ai_demo_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "fake_ai_demo")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_ai_visual_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "ai_visual")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_painting_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "painting")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_not_painting_but_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "not painting but anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_painting_free_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "painting free anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_not_painting_but_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "not painting but anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_real_photo_painting_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "real photo painting")
        self.assertIn("BAN", str(ctx.exception))


class TestCheckFormatNegation(unittest.TestCase):
    def test_painting_free_photo_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "painting-free photo")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_non_painting_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "non-painting")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_painting_free_ramtech_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("ramtech", "painting-free")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_non_painting_editing_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "non-painting")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_painting_free_editing_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "painting-free")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))


class TestCheckFormatValidation(unittest.TestCase):
    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("bogus", "photo_realistic")

    def test_non_string_format(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("snap", 123)

    def test_empty_format(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("snap", "   ")

    def test_too_long_format(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("snap", "x" * 201)


class TestEditingBeforeAfter(unittest.TestCase):
    def setUp(self):
        self._orig_run = channel_formats._run
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.before = os.path.join(self.dir, "before.jpg")
        self.after = os.path.join(self.dir, "after.jpg")
        self.out = os.path.join(self.dir, "out.mp4")
        _make_file(self.before, b"before-image-bytes")
        _make_file(self.after, b"after-image-bytes")

    def tearDown(self):
        channel_formats._run = self._orig_run
        self.td.cleanup()

    def test_identical_path_rejected(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.before, self.out)

    def test_identical_content_rejected(self):
        _make_file(self.before, b"same-bytes-here")
        _make_file(self.after, b"same-bytes-here")
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out)

    def test_label_non_bool_rejected(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out, label="yes")

    def test_label_int_rejected(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out, label=123)

    def test_label_bool_ok(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.editing_before_after(self.before, self.after, self.out, label=True)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(8)[4:8], b"ftyp")

    def test_render_success_atomic(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.editing_before_after(self.before, self.after, self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(8)[4:8], b"ftyp")
        leftovers = [f for f in os.listdir(self.dir) if f.startswith(".snap_tmp_")]
        self.assertEqual(leftovers, [])

    def test_render_failure_keeps_old_output(self):
        _make_file(self.out, b"old-good-output")

        def fake_run_fail(cmd, timeout=600):
            raise ValueError("ffmpeg command fail hua")

        channel_formats._run = fake_run_fail
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out)
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(), b"old-good-output")
        leftovers = [f for f in os.listdir(self.dir) if f.startswith(".snap_tmp_")]
        self.assertEqual(leftovers, [])

    def test_render_invalid_mp4_rejected(self):
        def fake_run_bad(cmd, timeout=600):
            out_path = cmd[-1]
            with open(out_path, "wb") as f:
                f.write(b"not-an-mp4-file")

        channel_formats._run = fake_run_bad
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out)
        self.assertFalse(os.path.exists(self.out))
        leftovers = [f for f in os.listdir(self.dir) if f.startswith(".snap_tmp_")]
        self.assertEqual(leftovers, [])

    def test_input_file_size_cap(self):
        big = os.path.join(self.dir, "big.jpg")
        _make_sparse_file(big, 51 * 1024 * 1024)
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(big, self.after, self.out)


class TestRamtechDemoReel(unittest.TestCase):
    def setUp(self):
        self._orig_run = channel_formats._run
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.shot1 = os.path.join(self.dir, "shot1.png")
        self.shot2 = os.path.join(self.dir, "shot2.png")
        self.shot3 = os.path.join(self.dir, "shot3.png")
        self.out = os.path.join(self.dir, "demo.mp4")
        _make_file(self.shot1, b"screenshot-one-content")
        _make_file(self.shot2, b"screenshot-two-content")
        _make_file(self.shot3, b"screenshot-three-content")

    def tearDown(self):
        channel_formats._run = self._orig_run
        self.td.cleanup()

    def test_all_identical_screenshots_rejected(self):
        _make_file(self.shot1, b"same-shot")
        _make_file(self.shot2, b"same-shot")
        _make_file(self.shot3, b"same-shot")
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel([self.shot1, self.shot2, self.shot3], self.out)

    def test_single_screenshot_ok(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.ramtech_demo_reel([self.shot1], self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))

    def test_two_distinct_screenshots_ok(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.ramtech_demo_reel([self.shot1, self.shot2], self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))

    def test_duplicates_but_not_all_ok(self):
        _make_file(self.shot1, b"same-as-one")
        _make_file(self.shot2, b"same-as-one")
        channel_formats._run = _fake_run_ok
        result = channel_formats.ramtech_demo_reel(
            [self.shot1, self.shot2, self.shot3], self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))

    def test_stops_hashing_after_two_distinct(self):
        hashed = []
        orig_sha = channel_formats._file_sha256

        def counting_sha256(path, chunk_size=1024 * 1024):
            hashed.append(path)
            return orig_sha(path, chunk_size)

        channel_formats._file_sha256 = counting_sha256
        try:
            channel_formats._run = _fake_run_ok
            result = channel_formats.ramtech_demo_reel(
                [self.shot1, self.shot2, self.shot3], self.out)
            self.assertEqual(result, self.out)
            self.assertEqual(len(hashed), 2)
            self.assertIn(self.shot1, hashed)
            self.assertIn(self.shot2, hashed)
            self.assertNotIn(self.shot3, hashed)
        finally:
            channel_formats._file_sha256 = orig_sha

    def test_stops_hashing_after_two_distinct_when_first_two_identical(self):
        _make_file(self.shot1, b"same-content")
        _make_file(self.shot2, b"same-content")
        hashed = []
        orig_sha = channel_formats._file_sha256

        def counting_sha256(path, chunk_size=1024 * 1024):
            hashed.append(path)
            return orig_sha(path, chunk_size)

        channel_formats._file_sha256 = counting_sha256
        try:
            channel_formats._run = _fake_run_ok
            result = channel_formats.ramtech_demo_reel(
                [self.shot1, self.shot2, self.shot3], self.out)
            self.assertEqual(result, self.out)
            self.assertEqual(len(hashed), 3)
            self.assertEqual(hashed, [self.shot1, self.shot2, self.shot3])
        finally:
            channel_formats._file_sha256 = orig_sha

    def test_invalid_screenshots_type(self):
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel("not-a-list", self.out)

    def test_empty_screenshots(self):
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel([], self.out)

    def test_too_many_screenshots(self):
        shots = [self.shot1] * 61
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel(shots, self.out)


class TestOutPathAlias(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.before = os.path.join(self.dir, "before.jpg")
        self.after = os.path.join(self.dir, "after.jpg")
        _make_file(self.before, b"before-data")
        _make_file(self.after, b"after-data")

    def tearDown(self):
        self.td.cleanup()

    def test_out_same_as_input(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.before)

    def test_out_hardlink_of_input(self):
        out_link = os.path.join(self.dir, "out_link.mp4")
        os.link(self.before, out_link)
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, out_link)

    def test_out_hardlink_of_input_ramtech(self):
        shot1 = os.path.join(self.dir, "shot1.png")
        shot2 = os.path.join(self.dir, "shot2.png")
        _make_file(shot1, b"shot-one")
        _make_file(shot2, b"shot-two")
        out_link = os.path.join(self.dir, "demo_link.mp4")
        os.link(shot1, out_link)
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel([shot1, shot2], out_link)

    def test_out_same_as_input_direct(self):
        inp = os.path.join(self.dir, "input.mp4")
        _make_file(inp)
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(inp, [inp])

    @unittest.skipUnless(os.name == "nt", "Windows-only case-alias test")
    def test_out_normcase_case_alias_windows(self):
        inp = os.path.join(self.dir, "input.mp4")
        _make_file(inp)
        out_alias = os.path.join(self.dir, "INPUT.MP4")
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(out_alias, [inp])


class TestValidateSeconds(unittest.TestCase):
    def test_seconds_zero(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(0, 600, "seconds")

    def test_seconds_negative(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(-1, 600, "seconds")

    def test_seconds_bool(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(True, 600, "seconds")

    def test_seconds_non_number(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds("6", 600, "seconds")

    def test_seconds_infinity(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(float("inf"), 600, "seconds")

    def test_seconds_too_large(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(601, 600, "seconds")


class TestValidateMediaPath(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name

    def tearDown(self):
        self.td.cleanup()

    def test_nonexistent_path(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(
                os.path.join(self.dir, "missing.jpg"), "test")

    def test_directory_path(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(self.dir, "test")

    def test_empty_path(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path("", "test")

    def test_path_starting_with_dash(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path("-input.jpg", "test")

    def test_size_cap(self):
        big = os.path.join(self.dir, "big.jpg")
        _make_sparse_file(big, 51 * 1024 * 1024)
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(big, "test")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlink not supported")
    def test_symlink_path(self):
        target = os.path.join(self.dir, "target.jpg")
        link = os.path.join(self.dir, "link.jpg")
        _make_file(target)
        os.symlink(target, link)
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(link, "test")


class TestValidateOutPath(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.inp = os.path.join(self.dir, "input.jpg")
        _make_file(self.inp)

    def tearDown(self):
        self.td.cleanup()

    def test_out_not_mp4(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(
                os.path.join(self.dir, "out.txt"), [self.inp])

    def test_out_parent_missing(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(
                os.path.join(self.dir, "missing", "out.mp4"), [self.inp])

    def test_out_empty(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path("", [self.inp])

    def test_out_starts_with_dash(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path("-out.mp4", [self.inp])

    @unittest.skipUnless(hasattr(os, "symlink"), "symlink not supported")
    def test_out_symlink(self):
        target = os.path.join(self.dir, "target.mp4")
        link = os.path.join(self.dir, "link.mp4")
        os.symlink(target, link)
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(link, [self.inp])


if __name__ == "__main__":
    unittest.main()

"""Hardening tests for dry_run.py — offline, subprocess mock, no network."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dry_run


class TestScrub(unittest.TestCase):
    def test_github_tokens(self):
        self.assertIn("ghp_[SCRUBBED]", dry_run._scrub("token ghp_abc123"))
        self.assertIn("gsk_[SCRUBBED]", dry_run._scrub("key gsk_xyz789"))

    def test_google_api_key(self):
        self.assertIn("AIza[SCRUBBED]", dry_run._scrub("key AIza" "SyABCDEFGHIJKLMNOPQRSTUVWX"))

    def test_telegram_bot_token(self):
        self.assertIn("[SCRUBBED]", dry_run._scrub("bot 123456789:ABCdefGHIjklMNOpqrsTUVwxyz"))

    def test_url_userinfo(self):
        self.assertIn("https://[SCRUBBED]:[SCRUBBED]@host", dry_run._scrub("https://user:pass@host/path"))

    def test_api_key_colon(self):
        self.assertIn("api_key: [SCRUBBED]", dry_run._scrub("api_key: xyz123"))

    def test_normal_text_preserved(self):
        s = "मेरा नाम राम है और मैं काम करता हूँ"
        self.assertEqual(dry_run._scrub(s), s)
        self.assertEqual(dry_run._scrub("simple title here"), "simple title here")


class TestParseFraction(unittest.TestCase):
    def test_nan(self):
        self.assertIsNone(dry_run._parse_fraction("nan"))

    def test_inf(self):
        self.assertIsNone(dry_run._parse_fraction("inf"))
        self.assertIsNone(dry_run._parse_fraction("-inf"))

    def test_huge(self):
        self.assertIsNone(dry_run._parse_fraction("1e999"))

    def test_negative(self):
        self.assertIsNone(dry_run._parse_fraction("-30"))

    def test_zero_denominator(self):
        self.assertIsNone(dry_run._parse_fraction("1/0"))

    def test_valid(self):
        self.assertEqual(dry_run._parse_fraction("30/1"), 30.0)
        self.assertEqual(dry_run._parse_fraction("29.97"), 29.97)


class TestProbeMedia(unittest.TestCase):
    @staticmethod
    def _make_video(tmpdir):
        p = os.path.join(tmpdir, "video.mp4")
        with open(p, "wb") as f:
            f.write(b"fake")
        return p

    def test_nonexistent(self):
        r = dry_run.probe_media("/nonexistent/file.mp4")
        self.assertFalse(r["ok"])
        self.assertIn("file not found", r["problems"])
        self.assertIsNone(r["max_volume_db"])
        self.assertIsNone(r["mean_volume_db"])

    def test_malformed_streams(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout='{"streams": "abc", "format": {}}')
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertIn("streams malformed", r["problems"])

    def test_fps_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("fps" in pr for pr in r["problems"]))

    def test_mpeg4_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "mpeg4", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("codec" in pr for pr in r["problems"]))

    def test_audio_channels_invalid(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "mp3", "channels": 8, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("channels" in pr for pr in r["problems"]))

    def test_sample_rate_invalid(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "999999"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("sample_rate" in pr for pr in r["problems"]))

    def test_mean_volume_too_low(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -70.0 dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("mean volume" in pr for pr in r["problems"]))

    def test_silent_fails(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -inf dB\nmean_volume: -inf dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])

    def test_loud_passes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertTrue(r["ok"])

    def test_width_bool_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": True, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("width" in pr for pr in r["problems"]))

    def test_rotation_90_swaps_dims(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                     "avg_frame_rate": "30/1", "side_data_list": [{"rotation": 90}]},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertTrue(r["ok"])


class TestRunDryRun(unittest.TestCase):
    @staticmethod
    def _base_pack(**kw):
        pack = {
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Real Title",
            "media_path": None,
        }
        pack.update(kw)
        return pack

    def test_whitespace_title_fails(self):
        pack = self._base_pack(title="   ")
        r = dry_run.run_dry_run(pack)
        th = next(c for c in r["checks"] if c["check"] == "title/hook")
        self.assertFalse(th["ok"])

    def test_whitespace_hook_fails(self):
        pack = self._base_pack(hook={"hook_line": "   "})
        r = dry_run.run_dry_run(pack)
        th = next(c for c in r["checks"] if c["check"] == "title/hook")
        self.assertFalse(th["ok"])

    def test_whitespace_pinned_comment_fails(self):
        pack = self._base_pack(youtube_pack={
            "pinned_comment": "   ", "description": "desc", "tags": [],
        })
        r = dry_run.run_dry_run(pack)
        yp = next(c for c in r["checks"] if c["check"] == "youtube_pack")
        self.assertFalse(yp["ok"])

    def test_whitespace_description_fails(self):
        pack = self._base_pack(youtube_pack={
            "pinned_comment": "comment", "description": "   ", "tags": [],
        })
        r = dry_run.run_dry_run(pack)
        yp = next(c for c in r["checks"] if c["check"] == "youtube_pack")
        self.assertFalse(yp["ok"])

    def test_guardrail_reasons_int_no_crash(self):
        pack = self._base_pack(guardrail={"ok": False, "reasons": 123})
        r = dry_run.run_dry_run(pack)
        gr = next(c for c in r["checks"] if c["check"] == "cap_kill_approval")
        self.assertFalse(gr["ok"])

    def test_layout_set_no_crash(self):
        pack = self._base_pack(layout={"ok": True, "elements": {1, 2, 3}})
        r = dry_run.run_dry_run(pack)
        self.assertIsInstance(r, dict)

    def test_human_ratio_zero_fails(self):
        pack = self._base_pack(human_ratio={"ok": False, "value": 0})
        r = dry_run.run_dry_run(pack)
        hr = next(c for c in r["checks"] if c["check"] == "human_ratio")
        self.assertFalse(hr["ok"])

    def test_human_ratio_ok_true_passes(self):
        pack = self._base_pack(human_ratio={"ok": True, "value": 0.5})
        r = dry_run.run_dry_run(pack)
        hr = next(c for c in r["checks"] if c["check"] == "human_ratio")
        self.assertTrue(hr["ok"])

    def test_missing_optional_not_checked(self):
        pack = self._base_pack()
        r = dry_run.run_dry_run(pack)
        names = [c["check"] for c in r["checks"]]
        self.assertNotIn("human_ratio", names)
        self.assertNotIn("safe_zones", names)
        self.assertNotIn("cap_kill_approval", names)

    def test_pacing_missing_fails(self):
        pack = self._base_pack()
        r = dry_run.run_dry_run(pack)
        pc = next(c for c in r["checks"] if c["check"] == "pacing")
        self.assertFalse(pc["ok"])
        self.assertIn("NOT VERIFIED", pc["detail"])

    def test_master_pack_compat_mock(self):
        with patch.object(dry_run, "probe_media") as mock_probe:
            mock_probe.return_value = {
                "ok": True, "problems": [],
                "width": 1080, "height": 1920,
                "duration_s": 10.0, "size_mb": 1.5,
                "codec": "h264", "has_audio": True,
                "max_volume_db": -1.0, "mean_volume_db": -20.0,
            }
            pack = {
                "channel": "ramtech",
                "platform": "youtube",
                "title": "Test Title",
                "media_path": "/tmp/fake.mp4",
                "thumbnail_path": "/tmp/fake.png",
                "youtube_pack": {
                    "pinned_comment": "First!",
                    "description": "Test description",
                    "tags": ["test"],
                },
                "pacing": {"ok": True, "score": 85, "warnings": []},
                "layout": {"ok": True, "elements": {}},
                "guardrail": {"ok": True, "reasons": []},
            }
            with patch.object(dry_run, "_check_thumbnail") as mock_thumb:
                mock_thumb.return_value = (True, "/tmp/fake.png (0.1MB)")
                r = dry_run.run_dry_run(pack)
        self.assertTrue(r["ok"])


class TestThumbnail(unittest.TestCase):
    @staticmethod
    def _pack_with_thumb(thumb_path):
        return {
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Test",
            "media_path": None,
            "thumbnail_path": thumb_path,
        }

    def test_text_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.txt")
            with open(p, "w") as f:
                f.write("not an image")
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertFalse(thumb["ok"])

    def test_png_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.png")
            with open(p, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_jpeg_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.jpg")
            with open(p, "wb") as f:
                f.write(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_webp_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.webp")
            with open(p, "wb") as f:
                f.write(b"RIFF" + b"\x00" * 4 + b"WEBP" + b"\x00" * 100)
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_empty_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "empty.png")
            with open(p, "wb") as f:
                f.write(b"")
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertFalse(thumb["ok"])

    def test_symlink_to_image(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "real.png")
            with open(target, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            r = dry_run.run_dry_run(self._pack_with_thumb(link))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_symlink_to_text_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "real.txt")
            with open(target, "w") as f:
                f.write("not an image")
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            r = dry_run.run_dry_run(self._pack_with_thumb(link))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertFalse(thumb["ok"])


class TestInstagramPack(unittest.TestCase):
    @staticmethod
    def _base(**kw):
        pack = {
            "channel": "ramtech",
            "platform": "instagram",
            "title": "Test",
            "media_path": None,
        }
        pack.update(kw)
        return pack

    def test_caption_whitespace_fails(self):
        pack = self._base(instagram_pack={"caption": "   ", "hashtags": ["#test"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_hashtags_empty_string_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": [""]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_hashtags_non_string_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": [123]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_hashtags_no_hash_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": ["test"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_valid_passes(self):
        pack = self._base(instagram_pack={"caption": "hello world", "hashtags": ["#test", "#demo"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertTrue(ig["ok"])


class TestYtPayload(unittest.TestCase):
    def test_description_truncated(self):
        payload = dry_run.yt_private_payload("Title", "x" * 10000, [])
        self.assertLessEqual(len(payload["snippet"]["description"]), 5000)

    def test_tags_filtered(self):
        payload = dry_run.yt_private_payload("Title", "desc", ["", "short", "x" * 200])
        self.assertEqual(payload["snippet"]["tags"], ["short"])

    def test_tags_total_length_capped(self):
        tags = ["a" * 100] * 10
        payload = dry_run.yt_private_payload("Title", "desc", tags)
        total = sum(len(t) for t in payload["snippet"]["tags"])
        self.assertLessEqual(total, 500)

    def test_title_angle_brackets_removed(self):
        payload = dry_run.yt_private_payload("Hello <World>", "desc", [])
        self.assertNotIn("<", payload["snippet"]["title"])
        self.assertNotIn(">", payload["snippet"]["title"])

    def test_privacy_private(self):
        payload = dry_run.yt_private_payload("Title", "desc", [])
        self.assertEqual(payload["status"]["privacyStatus"], "private")


class TestReportMarkdown(unittest.TestCase):
    def test_channel_newline_cleaned(self):
        result = {
            "channel": "ramtech\n# Fake Heading",
            "verdict": "DRY-RUN FAIL",
            "checks": [],
        }
        md = dry_run.report_markdown(result)
        self.assertNotIn("\n# Fake Heading", md)

    def test_ok_string_false_is_not_checkmark(self):
        result = {
            "channel": "ramtech",
            "verdict": "DRY-RUN FAIL",
            "checks": [{"check": "test", "ok": "false", "detail": "x"}],
        }
        md = dry_run.report_markdown(result)
        self.assertIn("❌", md)
        self.assertNotIn("✅", md)

    def test_secret_scrubbed(self):
        result = {
            "channel": "ramtech",
            "verdict": "DRY-RUN FAIL",
            "checks": [{"check": "test", "ok": False, "detail": "ghp_abc123"}],
        }
        md = dry_run.report_markdown(result)
        self.assertIn("ghp_[SCRUBBED]", md)
        self.assertNotIn("ghp_abc123", md)


class TestCLI(unittest.TestCase):
    def test_directory_error_exit2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = os.path.join(tmpdir, "packdir")
            os.makedirs(d)
            err = io.StringIO()
            with redirect_stderr(err):
                rc = dry_run.main([d])
            self.assertEqual(rc, 2)
            self.assertIn("directory", err.getvalue().lower())

    def test_unicode_error_exit2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "pack.json")
            with open(p, "wb") as f:
                f.write(b"\xff\xfe\x00bad")
            err = io.StringIO()
            with redirect_stderr(err):
                rc = dry_run.main([p])
            self.assertEqual(rc, 2)
            self.assertIn("utf-8", err.getvalue().lower())

    def test_json_output_no_nan(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "pack.json")
            with open(p, "w") as f:
                json.dump({
                    "channel": "ramtech",
                    "platform": "youtube",
                    "title": "Test",
                    "media_path": None,
                }, f)
            out = io.StringIO()
            with redirect_stdout(out):
                rc = dry_run.main([p])
            output = out.getvalue()
            data = json.loads(output)
            self.assertNotIn("NaN", output)
            self.assertNotIn("Infinity", output)
            self.assertIn(rc, (0, 1))

    def test_markdown_output(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "pack.json")
            with open(p, "w") as f:
                json.dump({
                    "channel": "ramtech",
                    "platform": "youtube",
                    "title": "Test",
                    "media_path": None,
                }, f)
            out = io.StringIO()
            with redirect_stdout(out):
                rc = dry_run.main([p, "--md"])
            output = out.getvalue()
            self.assertIn("# Dry-run report", output)
            self.assertIn(rc, (0, 1))


if __name__ == "__main__":
    unittest.main()

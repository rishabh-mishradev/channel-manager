"""Offline hardening tests for clip_engine — network-zero, ffmpeg/ffprobe mocked."""
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clip_engine import (
    _scrub_text,
    _single_field,
    _validate_out_path,
    _ensure_no_overwrite,
    word_captions_ass,
    editing_intake,
    broll_search,
    ken_burns_clip,
    apply_loudnorm,
    before_after_reel,
    concat_clips,
    render_template,
    _tpl_caption,
    _tpl_before_after,
    TEMPLATES,
    _BIDI_RE,
    _ZERO_WIDTH_RE,
    _SURROGATE_RE,
)

# Fake broll_mockup module for broll_search tests
_fake_broll = types.ModuleType("broll_mockup")
_fake_broll.pick_pixabay_variant = lambda h: {
    "url": f"https://example.com/pix_{h['id']}.mp4"
}
_fake_broll.pick_pexels_variant = lambda h: {
    "url": f"https://example.com/pex_{h['id']}.mp4"
}


def _make_media_file(suffix=".mp4", content=b"fake-media-data"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(content)
    return path


class TestScrubText(unittest.TestCase):
    def test_gsk_token_redacted(self):
        self.assertNotIn("gsk_", _scrub_text("key gsk_FAKE23def456ghi789jkl012mno345"))
        self.assertIn("REDACTED", _scrub_text("key gsk_FAKE23def456ghi789jkl012mno345"))

    def test_ghp_token_redacted(self):
        tok = "ghp_" + "A" * 36
        self.assertNotIn(tok, _scrub_text(f"token {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"token {tok}"))

    def test_aiza_token_redacted(self):
        tok = "AIza" + "B" * 35
        self.assertNotIn(tok, _scrub_text(f"key={tok}"))
        self.assertIn("REDACTED", _scrub_text(f"key={tok}"))

    def test_telegram_token_redacted(self):
        tok = "123456789:AA" + "C" * 33
        self.assertNotIn(tok, _scrub_text(f"bot {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"bot {tok}"))

    def test_short_gsk_token_redacted(self):
        tok = "gsk_abc123"
        self.assertNotIn(tok, _scrub_text(f"key {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"key {tok}"))

    def test_short_ghp_token_redacted(self):
        tok = "ghp_abc123"
        self.assertNotIn(tok, _scrub_text(f"token {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"token {tok}"))

    def test_short_aiza_token_redacted(self):
        tok = "AIzaSyXYZ"
        self.assertNotIn(tok, _scrub_text(f"key={tok}"))
        self.assertIn("REDACTED", _scrub_text(f"key={tok}"))

    def test_short_telegram_token_redacted(self):
        tok = "123456:ABCdefghij"
        self.assertNotIn(tok, _scrub_text(f"bot {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"bot {tok}"))

    def test_hindi_text_preserved(self):
        s = "नमस्ते दुनिया — सब ठीक है"
        self.assertEqual(_scrub_text(s), s)

    def test_common_secret_patterns_still_redacted(self):
        self.assertIn("REDACTED", _scrub_text("api_key=abcdFAKE34567890"))
        self.assertIn("REDACTED", _scrub_text("Authorization: Bearer FAKEefghijklmnopqrstuvwxyz123456"))
        self.assertIn("REDACTED", _scrub_text("token=0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8"))


class TestSingleField(unittest.TestCase):
    def test_bidi_rejected(self):
        with self.assertRaises(ValueError):
            _single_field("hello\u202eworld", 100)

    def test_zero_width_rejected(self):
        with self.assertRaises(ValueError):
            _single_field("hello\u200bworld", 100)

    def test_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            _single_field("hello\ud800world", 100)

    def test_devanagari_zwj_preserved(self):
        s = "कर्म"
        result = _single_field(s, 100)
        self.assertEqual(result, s)

    def test_normal_hindi_preserved(self):
        s = "नमस्ते दुनिया"
        self.assertEqual(_single_field(s, 100), s)


class TestWordCaptionsAss(unittest.TestCase):
    def test_empty_words_fails(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass([], out)

    def test_all_blank_words_fails(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            words = [{"word": "   ", "start": 0.0, "end": 0.5},
                     {"word": "", "start": 0.5, "end": 1.0}]
            with self.assertRaises(ValueError):
                word_captions_ass(words, out)

    def test_malformed_word_not_dict(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(TypeError):
                word_captions_ass(["hello"], out)

    def test_malformed_word_missing_keys(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(TypeError):
                word_captions_ass([{"word": "x"}], out)

    def test_malformed_word_bad_start_type(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(TypeError):
                word_captions_ass([{"word": "x", "start": "0", "end": 1.0}], out)

    def test_bidi_word_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass(
                    [{"word": "bad\u202eword", "start": 0.0, "end": 0.5}], out)

    def test_zero_width_word_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass(
                    [{"word": "bad\u200bword", "start": 0.0, "end": 0.5}], out)

    def test_surrogate_word_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass(
                    [{"word": "bad\ud800word", "start": 0.0, "end": 0.5}], out)

    def test_devanagari_zwj_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            word = "कर्म"
            word_captions_ass([{"word": word, "start": 0.0, "end": 0.5}], out)
            with open(out, encoding="utf-8") as f:
                content = f.read()
            self.assertIn(word, content)

    def test_overlap_one_line_rule(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            words = [
                {"word": "first", "start": 0.0, "end": 1.0},
                {"word": "second", "start": 0.5, "end": 1.5},
            ]
            word_captions_ass(words, out)
            with open(out, encoding="utf-8") as f:
                content = f.read()
            # second word should be shifted to start at first's end
            self.assertIn("0:00:01.00", content)

    def test_valid_words_ok(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            words = [
                {"word": "hello", "start": 0.0, "end": 0.5},
                {"word": "world", "start": 0.5, "end": 1.0},
            ]
            result = word_captions_ass(words, out)
            self.assertEqual(result, out)
            self.assertTrue(os.path.isfile(out))
            with open(out, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("hello", content)
            self.assertIn("world", content)


class TestEditingIntake(unittest.TestCase):
    def test_text_files_only_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "raw.txt"), "w") as f:
                f.write("raw")
            with open(os.path.join(td, "edited.txt"), "w") as f:
                f.write("edited")
            result = editing_intake(td)
            self.assertFalse(result["ready"])
            self.assertEqual(result["raw"], [])
            self.assertEqual(result["edited"], [])

    def test_same_content_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            data = b"same-content"
            with open(os.path.join(td, "raw.jpg"), "wb") as f:
                f.write(data)
            with open(os.path.join(td, "edited.jpg"), "wb") as f:
                f.write(data)
            result = editing_intake(td)
            self.assertFalse(result["ready"])

    def test_different_content_ready(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "raw.jpg"), "wb") as f:
                f.write(b"raw-image-data")
            with open(os.path.join(td, "edited.jpg"), "wb") as f:
                f.write(b"edited-image-data-different")
            result = editing_intake(td)
            self.assertTrue(result["ready"])
            self.assertEqual(result["raw"], ["raw.jpg"])
            self.assertEqual(result["edited"], ["edited.jpg"])

    def test_empty_file_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "raw.jpg"), "wb") as f:
                f.write(b"")
            with open(os.path.join(td, "edited.jpg"), "wb") as f:
                f.write(b"different-content")
            result = editing_intake(td)
            self.assertFalse(result["ready"])

    def test_return_shape_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            result = editing_intake(td)
            self.assertIn("folder", result)
            self.assertIn("raw", result)
            self.assertIn("edited", result)
            self.assertIn("ready", result)
            self.assertIn("note", result)


class TestBrollSearch(unittest.TestCase):
    def setUp(self):
        self._broll_patch = patch.dict(sys.modules,
                                       {"broll_mockup": _fake_broll})
        self._broll_patch.start()
        self.addCleanup(self._broll_patch.stop)

    def _fake_opener(self, hits_count=20):
        def opener(req):
            if isinstance(req, str):
                # Pixabay
                return {"hits": [
                    {"id": i, "videos": {"medium": {"url": f"https://example.com/pix_{i}.mp4"}}}
                    for i in range(hits_count)
                ]}
            # Pexels
            return {"videos": [
                {"id": i, "video_files": [{"link": f"https://example.com/pex_{i}.mp4"}]}
                for i in range(hits_count)
            ]}
        return opener

    @patch("clip_engine._env_key", side_effect=lambda name: "fake_key" if "API_KEY" in name else None)
    def test_per_page_cap(self, mock_env):
        result = broll_search("test query", per_page=1, opener=self._fake_opener(20))
        self.assertLessEqual(len(result), 1)
        if result and "error" not in result[0]:
            self.assertEqual(len(result), 1)

    @patch("clip_engine._env_key", side_effect=lambda name: "fake_key" if "API_KEY" in name else None)
    def test_duplicate_urls_deduped(self, mock_env):
        def opener(req):
            if isinstance(req, str):
                return {"hits": [
                    {"id": i, "videos": {"medium": {"url": "https://example.com/same.mp4"}}}
                    for i in range(10)
                ]}
            return {"videos": [
                {"id": i, "video_files": [{"link": "https://example.com/same.mp4"}]}
                for i in range(10)
            ]}
        result = broll_search("dup", per_page=5, opener=opener)
        urls = [h.get("url") for h in result if isinstance(h, dict) and "error" not in h]
        self.assertEqual(len(urls), len(set(urls)))

    @patch("clip_engine._env_key", side_effect=lambda name: None)
    def test_no_api_keys_returns_error_dict(self, mock_env):
        result = broll_search("test", per_page=5, opener=self._fake_opener(0))
        self.assertTrue(result)
        self.assertIn("error", result[0])

    def test_invalid_per_page(self):
        with self.assertRaises(ValueError):
            broll_search("test", per_page=0)
        with self.assertRaises(ValueError):
            broll_search("test", per_page=51)


class TestNoOverwrite(unittest.TestCase):
    def test_ken_burns_out_equals_input(self):
        img = _make_media_file(".jpg")
        try:
            with self.assertRaises(ValueError):
                ken_burns_clip(img, img)
        finally:
            os.unlink(img)

    def test_apply_loudnorm_out_equals_input(self):
        video = _make_media_file(".mp4")
        try:
            with self.assertRaises(ValueError):
                apply_loudnorm(video, video)
        finally:
            os.unlink(video)

    def test_before_after_out_equals_raw(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        try:
            with self.assertRaises(ValueError):
                before_after_reel(raw, edited, raw)
        finally:
            os.unlink(raw)
            os.unlink(edited)

    def test_concat_out_equals_clip(self):
        clip1 = _make_media_file(".mp4", b"clip1")
        clip2 = _make_media_file(".mp4", b"clip2")
        try:
            with self.assertRaises(ValueError):
                concat_clips([clip1, clip2], clip1)
        finally:
            os.unlink(clip1)
            os.unlink(clip2)

    def test_validate_out_path_parent_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            target = os.path.join(td, "target")
            os.makedirs(target)
            link = os.path.join(td, "link")
            os.symlink(target, link)
            out = os.path.join(link, "out.mp4")
            with self.assertRaises(ValueError):
                _validate_out_path(out)

    def test_ensure_no_overwrite_same_path(self):
        with self.assertRaises(ValueError):
            _ensure_no_overwrite("/tmp/out.mp4", "/tmp/out.mp4")


class TestTplCaption(unittest.TestCase):
    def test_with_timed_words_dicts(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        words = [{"word": "hello", "start": 0.0, "end": 0.5}]
        try:
            with patch("clip_engine._run") as mock_run:
                result = _tpl_caption(out, video=video, words=words)
                self.assertEqual(result, out)
                mock_run.assert_called_once()
                cmd = mock_run.call_args[0][0]
                # Verify audio preserved (-c:a copy)
                self.assertIn("-c:a", cmd)
                self.assertIn("copy", cmd)
        finally:
            os.unlink(video)

    def test_string_words_rejected(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(TypeError):
                _tpl_caption(out, video=video, words=["hello", "world"])
        finally:
            os.unlink(video)

    def test_empty_words_rejected(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(ValueError):
                _tpl_caption(out, video=video, words=[])
        finally:
            os.unlink(video)

    def test_missing_word_key_rejected(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(ValueError):
                _tpl_caption(out, video=video,
                             words=[{"start": 0.0, "end": 0.5}])
        finally:
            os.unlink(video)

    def test_missing_video_rejected(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with self.assertRaises(ValueError):
            _tpl_caption(out, words=[{"word": "x", "start": 0, "end": 1}])


class TestTplBeforeAfter(unittest.TestCase):
    def test_no_audio_no_preview_fails(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(ValueError):
                _tpl_before_after(out, raw=raw, edited=edited)
        finally:
            os.unlink(raw)
            os.unlink(edited)

    def test_no_audio_with_preview_ok(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with patch("clip_engine.before_after_reel") as mock_bar:
                mock_bar.return_value = out
                result = _tpl_before_after(
                    out, raw=raw, edited=edited, preview=True)
                self.assertEqual(result, out)
                # require_audio should be False for preview
                self.assertFalse(mock_bar.call_args.kwargs["require_audio"])
        finally:
            os.unlink(raw)
            os.unlink(edited)

    def test_with_audio_ok(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        audio = _make_media_file(".mp3", b"audio-data")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with patch("clip_engine.before_after_reel") as mock_bar:
                mock_bar.return_value = out
                result = _tpl_before_after(
                    out, raw=raw, edited=edited, audio_path=audio)
                self.assertEqual(result, out)
                self.assertTrue(mock_bar.call_args.kwargs["require_audio"])
        finally:
            os.unlink(raw)
            os.unlink(edited)
            os.unlink(audio)


class TestRenderTemplateQA(unittest.TestCase):
    def _mock_probe(self, width=1080, height=1920, duration=5.0,
                    has_video=True, has_audio=True):
        return {
            "duration": duration, "width": width, "height": height,
            "has_audio": has_audio, "has_video": has_video,
        }

    def test_ready_with_correct_dimensions_and_duration(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe()), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertEqual(result["qa"]["status"], "ready")
            self.assertEqual(result["qa"]["final_or_intermediate"], "final")

    def test_blocked_wrong_dimensions(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(width=640, height=480)), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertNotEqual(result["qa"]["status"], "ready")

    def test_blocked_zero_duration(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(duration=0.0)), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertNotEqual(result["qa"]["status"], "ready")

    def test_blocked_no_video(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(has_video=False)), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertNotEqual(result["qa"]["status"], "ready")

    def test_before_after_preview_waiting(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(has_audio=False)), \
             patch("clip_engine.TEMPLATES", {
                 "before_after": lambda **kw: kw["out_mp4"],
             }):
            result = render_template(
                "before_after", out,
                raw="raw.jpg", edited="edited.jpg", preview=True)
            self.assertEqual(result["qa"]["status"], "waiting")
            self.assertEqual(result["qa"]["final_or_intermediate"], "intermediate")


class TestTplCaptionViaRenderTemplate(unittest.TestCase):
    def test_render_template_caption_with_timed_words(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        # FIX (ERROR2): _run is mocked, so ffmpeg never executes —
        # pre-create the output file (same pattern as other QA tests)
        with open(out, "wb") as f:
            f.write(b"fake-video")
        words = [{"word": "hello", "start": 0.0, "end": 0.5}]
        try:
            with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
                 patch("clip_engine._run"), \
                 patch("clip_engine.probe", return_value={
                     "duration": 5.0, "width": 1080, "height": 1920,
                     "has_audio": True, "has_video": True,
                 }):
                result = render_template("caption", out, video=video, words=words)
                self.assertEqual(result["qa"]["status"], "ready")
        finally:
            os.unlink(video)


class TestWordTimingTypes(unittest.TestCase):
    def test_string_start_clean_typeerror(self):
        out = os.path.join(tempfile.mkdtemp(), "c.ass")
        with self.assertRaises(TypeError):
            word_captions_ass(
                [{"word": "a", "start": "0", "end": 1},
                 {"word": "b", "start": 1, "end": 2}], out)


if __name__ == "__main__":
    unittest.main()

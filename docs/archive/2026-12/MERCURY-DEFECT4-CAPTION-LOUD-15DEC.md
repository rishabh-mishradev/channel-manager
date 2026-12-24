# Mercury Defect4 — whisper_captions.caption_video silent-output loud-block (15 Dec 2026, 04:30 IST round)

Mercury total 7,528 token (prompt 1,559 + completion 5,969). Draft only — asal pipeline mein apply NAHI hua. Kuch post nahi, posting taale band.

## Bug (code se pakka)
- Silent video + koi audio_path nahi -> ffmpeg `-an`, phir bhi success dict: khamosh captioned video pass.
- Diya gaya audio_path sirf transcription source tha, mux kabhi nahi hota tha; words diye hon toh missing audio_path bhi ignore; silent video + valid audio -> output phir bhi `-an` khamosh.

## Mercury draft ka saar
- Explicit audio_path missing/directory/zero-byte -> `{error}` transcription/ffmpeg se pehle, words diye hon tab bhi.
- Valid audio_path dusra ffmpeg input, `-map 0:v -map 1:a`, loudnorm, aac 160k/48000, `-shortest`, `-an` kahin nahi.
- Bina audio_path: probe raise/non-dict/has_audio falsy -> `{error}`, ffmpeg burn nahi chalta.
- Signature aur `{error}` contract barkarar (caller `_tpl_caption` waisa hi). Chhota deviation: success mein `"audio"` key mein "audio_path" label ki jagah asal path aata hai — caller ko farak nahi, par apply par label karna saaf rahega.

## Jaanch (Muse, asal exec)
- Mercury ke 6 unittest asal patched copy par PASS (silent/missing/empty-string/mux/has-audio/probe-raise).
- Muse extra probe: zero-byte file error, directory error, garbage non-empty audio -> ffmpeg fail `{error}` dict (crash nahi).
- Asal ffmpeg: silent 1080x1920 video + sine audio -> success, output ffprobe mein audio stream pakka (46,587 bytes).

## Draft
Poora Mercury output is round ke prompt ke saath /tmp se liya gaya tha; apply-ready function upar ke niyamo par hai — apply se pehle `"audio"` label wala chhota sudhaar kar lena.
import os
import subprocess
import tempfile


def caption_video(video_path, out_mp4, audio_path=None, words=None,
                  env=None, opener=None):
    """Video par ek-line word caption burn + loudnorm -14 LUFS.
    words na diye hon toh audio_path (ya video ki apni awaaz) Whisper se.
    Nateeja dict; fail par {error} aur aadhi file nahi chhodta."""
    from clip_engine import word_captions_ass, loudnorm_filter, probe

    if not video_path or not os.path.isfile(video_path):
        return {"error": f"video file nahi mili: {video_path}"}

    if audio_path:
        if not os.path.isfile(audio_path) or os.path.getsize(audio_path) == 0:
            return {"error": f"audio file nahi mili: {audio_path}"}

    route = "diye-hue-words"
    if not words:
        tr_source = audio_path or video_path
        tr = transcribe_words(tr_source, env=env, opener=opener)
        if tr.get("error"):
            return tr
        words, route = tr["words"], tr["route"]

    words = _clean_words(words)
    if not words:
        return {"error": "caption ke liye shabd hi nahi mile"}

    if not audio_path:
        try:
            info = probe(video_path)
        except Exception as e:
            return {"error": f"probe fail: {e}"}
        if not isinstance(info, dict) or not info.get("has_audio"):
            return {"error": "video me audio track nahi hai"}

    with tempfile.TemporaryDirectory(prefix="caption-") as td:
        ass = os.path.join(td, "words.ass")
        word_captions_ass(words, ass)
        ass_esc = ass.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

        cmd = ["ffmpeg", "-y", "-v", "error", "-i", video_path]
        if audio_path:
            cmd += ["-i", audio_path]
        cmd += ["-vf", f"subtitles='{ass_esc}'",
                "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                "-pix_fmt", "yuv420p"]
        if audio_path:
            cmd += ["-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000",
                    "-map", "0:v", "-map", "1:a", "-shortest"]
        else:
            cmd += ["-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000"]
        cmd += ["-movflags", "+faststart", out_mp4]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True,
                           timeout=1200)
        except Exception as e:
            detail = getattr(e, "stderr", "") or str(e)
            return {"error": f"caption burn fail: {detail[-240:]}"}

    if not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) == 0:
        return {"error": "caption wali file bani hi nahi"}

    result = {"file": out_mp4, "words": len(words), "route": route,
              "bytes": os.path.getsize(out_mp4)}
    if audio_path:
        result["audio"] = audio_path
    return result


import os
import sys
import tempfile
import unittest
import types

import whisper_captions


LOUDNORM_STR = "loudnorm=I=-14:TP=-1.5:LRA=11"


class FakeClipEngine:
    def __init__(self):
        self.probe_result = {"duration": 1.0, "has_audio": True}
        self.probe_error = None
        self.loudnorm_calls = 0

    def word_captions_ass(self, words, ass_path):
        with open(ass_path, "w") as f:
            f.write("[Script Info]\n")

    def loudnorm_filter(self):
        self.loudnorm_calls += 1
        return LOUDNORM_STR

    def probe(self, path):
        if self.probe_error is not None:
            raise self.probe_error
        return self.probe_result


class FakeSubprocessRun:
    def __init__(self):
        self.calls = []
        self.fail = False
        self.fail_stderr = ""

    def __call__(self, cmd, check=True, capture_output=False, text=False,
                 timeout=None):
        self.calls.append(cmd)
        if self.fail:
            exc = Exception("boom")
            exc.stderr = self.fail_stderr if text else self.fail_stderr.encode()
            raise exc
        out = cmd[-1]
        with open(out, "wb") as f:
            f.write(b"fake mp4")
        class Dummy:
            pass
        return Dummy()


class TestCaptionVideo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.video = os.path.join(self.root, "video.mp4")
        with open(self.video, "wb") as f:
            f.write(b"video data")
        self.audio = os.path.join(self.root, "audio.m4a")
        with open(self.audio, "wb") as f:
            f.write(b"audio data")
        self.out = os.path.join(self.root, "out.mp4")

        self.clip_engine = FakeClipEngine()
        module = types.ModuleType("clip_engine")
        module.word_captions_ass = self.clip_engine.word_captions_ass
        module.loudnorm_filter = self.clip_engine.loudnorm_filter
        module.probe = self.clip_engine.probe
        sys.modules["clip_engine"] = module

        self.orig_subprocess_run = whisper_captions.subprocess.run
        self.fake_run = FakeSubprocessRun()
        whisper_captions.subprocess.run = self.fake_run

        self.orig_transcribe = whisper_captions.transcribe_words
        whisper_captions.transcribe_words = lambda *a, **k: {
            "words": [{"word": "hi", "start": 0, "end": 1}],
            "route": "stub"
        }

        self.words = [{"word": "hi", "start": 0, "end": 1}]

    def tearDown(self):
        whisper_captions.subprocess.run = self.orig_subprocess_run
        whisper_captions.transcribe_words = self.orig_transcribe
        if "clip_engine" in sys.modules:
            del sys.modules["clip_engine"]
        self.tmp.cleanup()

    def test_silent_video_no_audio_path_returns_error_no_ffmpeg(self):
        self.clip_engine.probe_result = {"duration": 1.0, "has_audio": False}
        result = whisper_captions.caption_video(
            self.video, self.out, audio_path=None, words=self.words)
        self.assertIn("error", result)
        self.assertEqual(self.fake_run.calls, [])

    def test_missing_audio_path_with_words_returns_error_no_ffmpeg(self):
        missing = os.path.join(self.root, "missing.m4a")
        result = whisper_captions.caption_video(
            self.video, self.out, audio_path=missing, words=self.words)
        self.assertIn("error", result)
        self.assertEqual(self.fake_run.calls, [])

    def test_empty_audio_path_silent_video_returns_error(self):
        self.clip_engine.probe_result = {"duration": 1.0, "has_audio": False}
        result = whisper_captions.caption_video(
            self.video, self.out, audio_path="", words=self.words)
        self.assertIn("error", result)
        self.assertEqual(self.fake_run.calls, [])

    def test_valid_audio_path_with_words_silent_video_success_mux(self):
        self.clip_engine.probe_result = {"duration": 1.0, "has_audio": False}
        result = whisper_captions.caption_video(
            self.video, self.out, audio_path=self.audio, words=self.words)
        self.assertNotIn("error", result)
        self.assertEqual(result["file"], self.out)
        self.assertEqual(result["audio"], self.audio)

        self.assertEqual(len(self.fake_run.calls), 1)
        cmd = self.fake_run.calls[0]
        self.assertNotIn("-an", cmd)
        self.assertIn(self.video, cmd)
        self.assertIn(self.audio, cmd)
        self.assertIn("-map", cmd)
        self.assertIn("0:v", cmd)
        self.assertIn("1:a", cmd)
        self.assertIn("-shortest", cmd)

    def test_video_has_audio_no_audio_path_success_no_an(self):
        self.clip_engine.probe_result = {"duration": 1.0, "has_audio": True}
        result = whisper_captions.caption_video(
            self.video, self.out, audio_path=None, words=self.words)
        self.assertNotIn("error", result)
        self.assertEqual(len(self.fake_run.calls), 1)
        cmd = self.fake_run.calls[0]
        self.assertNotIn("-an", cmd)
        self.assertIn(self.video, cmd)
        self.assertNotIn(self.audio, cmd)
        self.assertNotIn("-map", cmd)

    def test_probe_raises_returns_error_no_ffmpeg(self):
        self.clip_engine.probe_error = ValueError("boom")
        result = whisper_captions.caption_video(
            self.video, self.out, audio_path=None, words=self.words)
        self.assertIn("error", result)
        self.assertEqual(self.fake_run.calls, [])


if __name__ == "__main__":
    unittest.main()
# Mercury Defect4 concat_clips silent-loss draft (15 Dec 03:55 IST)

- ChatGPT Phase 3 novelty-ledger atka (koi active browser/subagent task nahi, duplicate prompt nahi bheja); VM par 03:50 ke baad koi naya Channel Manager commit/file nahi (sirf ye draft).
- Mercury ko Defect4 ka agla hissa diya — clip_engine.concat_clips silent loss (12,079 token): audio_path diya par file gayab ho toh chup-chaap -an (bina awaaz video), aur missing clip entry chup-chaap drop (chhota video).
- Verify: Mercury ka corrected function asal clip_engine module mein jod kar uske 6/6 plain-assert test asal run mein PASS; Muse ke extra probe bhi PASS — directory audio_path/clip par FileNotFoundError, clips=None par ValueError. Missing audio/clip par _segment/_run bilkul nahi chalta (ffmpeg se pehle raise), audio None/"" par -an barkarar, valid audio par 1:a map aur -an nahi.
- Caller asar code se pakka: sirf before_after_reel (clip_engine:275) aur _tpl_concat (:355) bulate hain — dono ko ab missing audio par FileNotFoundError milega, chup-chaap bina-awaaz video nahi; generation_jobs audio_path concat ko deta hi nahi.
- Kuch apply/post nahi hua, posting taale band.

---
DRAFT — not applied. Mercury ka jawab neeche jaisa aaya:

## 1. Corrected `concat_clips`

```python
def concat_clips(clips, out_mp4, audio_path=None):
    """Hisse jodo (sab pehle vertical normalize) + chaaho toh awaaz
    loudnorm ke saath. Ek clip ho toh bhi normalize hokar niklega."""
    clips = [c for c in clips or [] if c]
    if not clips:
        raise ValueError("jodne ke liye ek bhi clip file nahi mili")
    for c in clips:
        if not os.path.isfile(c):
            raise FileNotFoundError(f"clip file nahi mili: {c}")
    if audio_path and not os.path.isfile(audio_path):
        raise FileNotFoundError(f"audio file nahi mili: {audio_path}")
    with tempfile.TemporaryDirectory(prefix="concat-") as td:
        parts = []
        for i, c in enumerate(clips):
            dur = probe(c)["duration"] or 3.0
            parts.append(_segment(c, os.path.join(td, f"p{i}.mp4"), dur))
        lst = os.path.join(td, "list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for p in parts:
                f.write(f"file '{p}'\n")
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
               "-i", lst]
        if audio_path and os.path.isfile(audio_path):
            cmd += ["-i", audio_path, "-map", "0:v", "-map", "1:a",
                    "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000", "-shortest"]
        else:
            cmd += ["-an"]
        cmd += ["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", out_mp4]
        _run(cmd)
    return out_mp4
```

## 2. Plain-assert tests

```python
import os
import tempfile

import clip_engine


def _snapshot():
    return {
        "_segment": clip_engine._segment,
        "probe": clip_engine.probe,
        "_run": clip_engine._run,
        "loudnorm_filter": clip_engine.loudnorm_filter,
    }


def _restore(snap):
    clip_engine._segment = snap["_segment"]
    clip_engine.probe = snap["probe"]
    clip_engine._run = snap["_run"]
    clip_engine.loudnorm_filter = snap["loudnorm_filter"]


def _make_file(suffix=".mp4"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return path


def _cleanup(paths):
    for p in paths:
        if os.path.exists(p):
            os.unlink(p)


def test_missing_audio_raises_and_no_calls():
    snap = _snapshot()
    clips = [_make_file()]
    calls = {"segment": 0, "run": 0}
    try:
        def fake_segment(src, out, seconds, label=None):
            calls["segment"] += 1
            return out

        def fake_run(cmd):
            calls["run"] += 1

        clip_engine._segment = fake_segment
        clip_engine._run = fake_run
        clip_engine.probe = lambda path: {"duration": 1.0}
        clip_engine.loudnorm_filter = lambda: "loudnorm"

        try:
            clip_engine.concat_clips(clips, "out.mp4", audio_path="/nonexistent/audio.wav")
            assert False, "expected FileNotFoundError"
        except FileNotFoundError as e:
            assert "/nonexistent/audio.wav" in str(e)

        assert calls["segment"] == 0
        assert calls["run"] == 0
    finally:
        _restore(snap)
        _cleanup(clips)


def test_audio_none_or_empty_uses_an():
    snap = _snapshot()
    clips = [_make_file()]
    captured = []
    try:
        def fake_segment(src, out, seconds, label=None):
            return out

        def fake_run(cmd):
            captured.append(list(cmd))

        clip_engine._segment = fake_segment
        clip_engine._run = fake_run
        clip_engine.probe = lambda path: {"duration": 1.0}
        clip_engine.loudnorm_filter = lambda: "loudnorm"

        for audio in (None, ""):
            captured.clear()
            result = clip_engine.concat_clips(clips, "out.mp4", audio_path=audio)
            assert result == "out.mp4"
            assert len(captured) == 1
            assert "-an" in captured[0]
            assert "1:a" not in captured[0]
    finally:
        _restore(snap)
        _cleanup(clips)


def test_valid_audio_maps_and_no_an():
    snap = _snapshot()
    clips = [_make_file()]
    audio = _make_file(".wav")
    captured = []
    try:
        def fake_segment(src, out, seconds, label=None):
            return out

        def fake_run(cmd):
            captured.append(list(cmd))

        clip_engine._segment = fake_segment
        clip_engine._run = fake_run
        clip_engine.probe = lambda path: {"duration": 1.0}
        clip_engine.loudnorm_filter = lambda: "loudnorm"

        result = clip_engine.concat_clips(clips, "out.mp4", audio_path=audio)
        assert result == "out.mp4"
        assert len(captured) == 1
        cmd = captured[0]
        assert "-an" not in cmd
        assert "1:a" in cmd
        assert audio in cmd
    finally:
        _restore(snap)
        _cleanup(clips + [audio])


def test_missing_clip_raises_and_no_calls():
    snap = _snapshot()
    good = _make_file()
    missing = "/nonexistent/clip.mp4"
    calls = {"segment": 0, "run": 0}
    try:
        def fake_segment(src, out, seconds, label=None):
            calls["segment"] += 1
            return out

        def fake_run(cmd):
            calls["run"] += 1

        clip_engine._segment = fake_segment
        clip_engine._run = fake_run
        clip_engine.probe = lambda path: {"duration": 1.0}
        clip_engine.loudnorm_filter = lambda: "loudnorm"

        try:
            clip_engine.concat_clips([good, missing], "out.mp4")
            assert False, "expected FileNotFoundError"
        except FileNotFoundError as e:
            assert missing in str(e)

        assert calls["segment"] == 0
        assert calls["run"] == 0
    finally:
        _restore(snap)
        _cleanup([good])


def test_falsy_clips_ignored():
    snap = _snapshot()
    good = _make_file()
    captured = []
    seg_calls = []
    try:
        def fake_segment(src, out, seconds, label=None):
            seg_calls.append(src)
            return out

        def fake_run(cmd):
            captured.append(list(cmd))

        clip_engine._segment = fake_segment
        clip_engine._run = fake_run
        clip_engine.probe = lambda path: {"duration": 1.0}
        clip_engine.loudnorm_filter = lambda: "loudnorm"

        result = clip_engine.concat_clips([None, "", good], "out.mp4")
        assert result == "out.mp4"
        assert seg_calls == [good]
        assert len(captured) == 1
        assert "-an" in captured[0]
    finally:
        _restore(snap)
        _cleanup([good])


def test_empty_or_all_falsy_clips_value_error():
    snap = _snapshot()
    try:
        def boom(*a, **kw):
            raise AssertionError("should not be called")

        clip_engine._segment = boom
        clip_engine._run = boom
        clip_engine.probe = boom
        clip_engine.loudnorm_filter = boom

        for clips in ([], [None, ""]):
            try:
                clip_engine.concat_clips(clips, "out.mp4")
                assert False, "expected ValueError"
            except ValueError as e:
                assert "nahi mili" in str(e)
    finally:
        _restore(snap)
```

## 3. Caller impact

`before_after_reel` passes `audio_path` straight through, and `_tpl_concat` passes `kw.get("audio_path")`. Previously, if either caller supplied a non-existent audio path, `concat_clips` silently produced `-an` output (video with no audio) — a silent failure. After this patch, both callers will get `FileNotFoundError` instead. If those flows are expected to fall back gracefully when audio is missing, they would need to catch `FileNotFoundError` explicitly; otherwise, no caller changes are necessary — valid audio paths behave exactly as before.
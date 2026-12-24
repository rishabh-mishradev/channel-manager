# Mercury Defect4 media_probe clean replacement — 15 Dec 2026 04:10 IST jaanch

Mercury ko poori replacement file maangi (12,402 token) taaki pichla malformed diff wala masla na rahe. Kuch apply/post nahi hua, posting taale band.

## Muse jaanch (asal run)
- Diff asal media_probe.py se sirf additive hai: _volumedetect helper + dono out dict mein max/mean_volume_db=None shuruaat se + structural pass par hi volumedetect call; koi purani check/message/__main__ nahi badla.
- Mercury ke plain-assert test asal run PASS ('all tests passed'): loud, -40.0 boundary, -91, -inf, ffmpeg missing, mean missing (max barkarar), early-return keys.
- Muse extra probe PASS: probe_media silent (-91) ok=False, structural fail par volumedetect 0 call aur keys None maujood, ffmpeg returncode!=0 par probe_audio fail-closed.
- Ye draft ab apply-ready mana ja sakta hai (poori file badalna); asal pipeline/media_probe.py mein apply abhi nahi hua.

## Mercury draft (jaisa aaya)
# media_probe.py
```python
"""Sakht ffprobe acceptance — MP4 asal hai ya nahi, andaza nahi.

Reel acceptance (ChatGPT P0, 14 Dec): file >10KB, duration 3-180s,
video stream h264 1080x1920 yuv420p, fps 24-60, audio stream aac.
Ek bhi shart fail = ok False + saaf wajah list. ffprobe na ho toh
bhi fail (saboot bina pass nahi)."""
import json
import os
import shutil
import subprocess


def _volumedetect(path):
    """ffmpeg volumedetect se max/mean volume nikaalo.

    Return (problems_list, max_db, mean_db). Fail-closed: koi bhi
    gadbad = problem, volume None rahega. Mean/max alag-alag parse
    hote hain."""
    problems = []
    max_db = None
    mean_db = None
    if not shutil.which("ffmpeg"):
        problems.append("ffmpeg nahi mila — volume saboot nahi")
        return problems, max_db, mean_db
    try:
        proc = subprocess.run(
            ["ffmpeg", "-i", path, "-af", "volumedetect",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=30)
    except Exception as e:  # noqa: BLE001
        problems.append(f"volumedetect fail: {e}")
        return problems, max_db, mean_db
    if proc.returncode != 0:
        problems.append(f"volumedetect fail: ffmpeg exit {proc.returncode}")
        return problems, max_db, mean_db
    stderr = proc.stderr
    if not stderr:
        problems.append("volumedetect stderr khali hai")
        return problems, max_db, mean_db
    max_line = None
    mean_line = None
    for line in stderr.splitlines():
        if "max_volume:" in line:
            max_line = line
        elif "mean_volume:" in line:
            mean_line = line
    if max_line is None:
        problems.append("volumedetect max_volume line nahi mili")
        return problems, max_db, mean_db
    try:
        max_part = max_line.split("max_volume:", 1)[1].split("dB", 1)[0].strip()
        max_db = float(max_part)
    except Exception:
        problems.append("max_volume parse fail")
        return problems, max_db, mean_db
    if mean_line is None:
        problems.append("volumedetect mean_volume line nahi mili")
        return problems, max_db, mean_db
    try:
        mean_part = mean_line.split("mean_volume:", 1)[1].split("dB", 1)[0].strip()
        mean_db = float(mean_part)
    except Exception:
        problems.append("mean_volume parse fail")
        return problems, max_db, mean_db
    if max_db < -40.0:
        problems.append(f"silent: max_volume {max_db} dB")
    return problems, max_db, mean_db


def probe_media(path, width=1080, height=1920, min_duration=3,
                max_duration=180):
    out = {"path": path, "ok": False, "problems": [], "duration": 0,
           "width": 0, "height": 0, "video_codec": "", "audio_codec": "",
           "pix_fmt": "", "fps": 0, "bytes": 0, "video_streams": 0,
           "audio_streams": 0, "max_volume_db": None, "mean_volume_db": None}
    if not path or not os.path.isfile(path):
        out["problems"].append(f"file nahi mili: {path}")
        return out
    out["bytes"] = os.path.getsize(path)
    if out["bytes"] <= 10_000:
        out["problems"].append(f"file bahut chhoti: {out['bytes']} bytes")
    if not shutil.which("ffprobe"):
        out["problems"].append("ffprobe nahi mila — saboot bina pass nahi")
        return out
    try:
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", path], timeout=60)
        data = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        out["problems"].append(f"ffprobe fail: {e}")
        return out
    fmt = data.get("format") or {}
    try:
        out["duration"] = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        out["duration"] = 0
    streams = data.get("streams") or []
    out["video_streams"] = sum(1 for s in streams
                                if s.get("codec_type") == "video")
    out["audio_streams"] = sum(1 for s in streams
                                if s.get("codec_type") == "audio")
    if out["video_streams"] != 1 or out["audio_streams"] != 1:
        out["problems"].append(
            f"stream ginati video={out['video_streams']} "
            f"audio={out['audio_streams']} hai, 1+1 chahiye")
    video = next((s for s in streams if s.get("codec_type") == "video"),
                 None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"),
                 None)
    if not video:
        out["problems"].append("video stream nahi hai")
    else:
        out["width"] = int(video.get("width") or 0)
        out["height"] = int(video.get("height") or 0)
        out["video_codec"] = str(video.get("codec_name") or "")
        out["pix_fmt"] = str(video.get("pix_fmt") or "")
        rate = str(video.get("avg_frame_rate") or "0/1")
        try:
            num, den = rate.split("/")
            out["fps"] = round(float(num) / float(den), 2) if float(den) else 0
        except (ValueError, ZeroDivisionError):
            out["fps"] = 0
        if out["video_codec"] != "h264":
            out["problems"].append(
                f"video codec {out['video_codec']!r} hai, h264 chahiye")
        if (out["width"], out["height"]) != (width, height):
            out["problems"].append(
                f"size {out['width']}x{out['height']} hai, "
                f"{width}x{height} chahiye")
        if out["pix_fmt"] != "yuv420p":
            out["problems"].append(
                f"pix_fmt {out['pix_fmt']!r} hai, yuv420p chahiye (phone-safe)")
        if not (24 <= out["fps"] <= 60):
            out["problems"].append(f"fps {out['fps']} hai, 24-60 chahiye")
    if not audio:
        out["problems"].append("audio stream nahi hai")
    else:
        out["audio_codec"] = str(audio.get("codec_name") or "")
        if out["audio_codec"] != "aac":
            out["problems"].append(
                f"audio codec {out['audio_codec']!r} hai, aac chahiye")
    if not (min_duration <= out["duration"] <= max_duration):
        out["problems"].append(
            f"duration {out['duration']}s hai, "
            f"{min_duration}-{max_duration}s chahiye")
    if not out["problems"]:
        vol_problems, max_db, mean_db = _volumedetect(path)
        out["problems"].extend(vol_problems)
        out["max_volume_db"] = max_db
        out["mean_volume_db"] = mean_db
    out["ok"] = not out["problems"]
    return out


if __name__ == "__main__":
    import sys
    import glob
    paths = sys.argv[1:] or sorted(
        glob.glob("output/generation/**/*.mp4", recursive=True))
    if not paths:
        print("::error::Koi asal MP4 nahi bana — generation fail hai, "
              "summary dekho")
        raise SystemExit(1)
    results = [probe_media(p) for p in paths]
    for r in results:
        print(("PASS " if r["ok"] else "FAIL ") + r["path"],
              f"{r['bytes']} bytes {r['width']}x{r['height']} "
              f"{r['video_codec']}/{r['audio_codec']} {r['duration']}s "
              f"fps={r['fps']} pix={r['pix_fmt']}",
              ("; ".join(r["problems"]) if r["problems"] else ""))
    if not any(r["ok"] for r in results):
        print("::error::Ek bhi MP4 sakht ffprobe acceptance par pass "
              "nahi hua")
        raise SystemExit(1)


def probe_audio(path, min_duration=5, max_duration=600):
    """ACE gaana acceptance: asal audio stream, duration, codec.
    File naam/size par pass nahi — ffprobe saboot chahiye."""
    out = {"path": path, "ok": False, "problems": [], "duration": 0,
           "audio_codec": "", "sample_rate": 0, "bytes": 0,
           "max_volume_db": None, "mean_volume_db": None}
    if not path or not os.path.isfile(path):
        out["problems"].append(f"audio file nahi mili: {path}")
        return out
    out["bytes"] = os.path.getsize(path)
    if out["bytes"] <= 10_000:
        out["problems"].append(f"audio bahut chhota: {out['bytes']} bytes")
    if not shutil.which("ffprobe"):
        out["problems"].append("ffprobe nahi mila — saboot bina pass nahi")
        return out
    try:
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", path], timeout=60)
        data = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        out["problems"].append(f"ffprobe fail: {e}")
        return out
    fmt = data.get("format") or {}
    try:
        out["duration"] = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        out["duration"] = 0
    audio = next((s for s in data.get("streams") or []
                  if s.get("codec_type") == "audio"), None)
    if not audio:
        out["problems"].append("audio stream nahi hai — gaana nahi hai")
    else:
        out["audio_codec"] = str(audio.get("codec_name") or "")
        try:
            out["sample_rate"] = int(audio.get("sample_rate") or 0)
        except (TypeError, ValueError):
            out["sample_rate"] = 0
        if out["audio_codec"] not in ("mp3", "aac", "opus", "vorbis",
                                       "flac", "pcm_s16le"):
            out["problems"].append(
                f"audio codec {out['audio_codec']!r} ajeeb hai")
        if out["sample_rate"] < 16000:
            out["problems"].append(
                f"sample rate {out['sample_rate']} kam hai")
    if not (min_duration <= out["duration"] <= max_duration):
        out["problems"].append(
            f"duration {out['duration']}s hai, "
            f"{min_duration}-{max_duration}s chahiye")
    if not out["problems"]:
        vol_problems, max_db, mean_db = _volumedetect(path)
        out["problems"].extend(vol_problems)
        out["max_volume_db"] = max_db
        out["mean_volume_db"] = mean_db
    out["ok"] = not out["problems"]
    return out
```
# tests
```python
import json
import os
import tempfile

import media_probe

AUDIO_JSON = {
    "format": {"duration": "60"},
    "streams": [
        {"codec_type": "audio", "codec_name": "mp3", "sample_rate": "44100"}
    ],
}

MEDIA_JSON = {
    "format": {"duration": "60"},
    "streams": [
        {"codec_type": "video", "codec_name": "h264", "width": 1080,
         "height": 1920, "pix_fmt": "yuv420p",
         "avg_frame_rate": "30/1"},
        {"codec_type": "audio", "codec_name": "aac", "sample_rate": "44100"}
    ],
}


def make_large_file(size=11000):
    fd, path = tempfile.mkstemp()
    with os.fdopen(fd, "wb") as f:
        f.write(b"x" * size)
    return path


def set_ffmpeg_which(with_ffmpeg=True):
    if with_ffmpeg:
        media_probe.shutil.which = lambda name: (
            "/usr/bin/ffmpeg" if name == "ffmpeg" else "/usr/bin/ffprobe")
    else:
        media_probe.shutil.which = lambda name: (
            None if name == "ffmpeg" else "/usr/bin/ffprobe")


def fake_run_maker(stderr_text, returncode=0):
    def fake_run(cmd, **kwargs):
        assert cmd[0] == "ffmpeg"
        return type("FakeProc", (), {"returncode": returncode,
                                     "stderr": stderr_text})()
    return fake_run


def test_loud_pass_audio():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        AUDIO_JSON).encode()
    stderr = "max_volume: -10.0 dB\nmean_volume: -20.0 dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_audio(path)
    assert r["ok"] is True
    assert r["max_volume_db"] == -10.0
    assert r["mean_volume_db"] == -20.0
    assert r["problems"] == []


def test_boundary_minus40_pass_audio():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        AUDIO_JSON).encode()
    stderr = "max_volume: -40.0 dB\nmean_volume: -50.0 dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_audio(path)
    assert r["ok"] is True
    assert r["max_volume_db"] == -40.0
    assert r["mean_volume_db"] == -50.0


def test_minus91_silent_fail_audio():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        AUDIO_JSON).encode()
    stderr = "max_volume: -91.0 dB\nmean_volume: -95.0 dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_audio(path)
    assert r["ok"] is False
    assert r["max_volume_db"] == -91.0
    assert r["mean_volume_db"] == -95.0
    assert any("silent" in p for p in r["problems"])


def test_minusinf_silent_fail_audio():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        AUDIO_JSON).encode()
    stderr = "max_volume: -inf dB\nmean_volume: -inf dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_audio(path)
    assert r["ok"] is False
    assert r["max_volume_db"] == float("-inf")
    assert r["mean_volume_db"] == float("-inf")
    assert any("silent" in p for p in r["problems"])


def test_ffmpeg_missing_fail_closed_audio():
    path = make_large_file()
    set_ffmpeg_which(False)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        AUDIO_JSON).encode()
    r = media_probe.probe_audio(path)
    assert r["ok"] is False
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert any("ffmpeg" in p for p in r["problems"])


def test_mean_missing_fail_closed_max_kept_audio():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        AUDIO_JSON).encode()
    stderr = "max_volume: -10.0 dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_audio(path)
    assert r["ok"] is False
    assert r["max_volume_db"] == -10.0
    assert r["mean_volume_db"] is None
    assert any("mean_volume" in p for p in r["problems"])


def test_early_return_keys_present():
    r = media_probe.probe_audio("/no/such/file.mp3")
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert r["ok"] is False

    r = media_probe.probe_media("/no/such/file.mp4")
    assert r["max_volume_db"] is None
    assert r["mean_volume_db"] is None
    assert r["ok"] is False


def test_media_loud_pass():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        MEDIA_JSON).encode()
    stderr = "max_volume: -8.0 dB\nmean_volume: -18.0 dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_media(path)
    assert r["ok"] is True
    assert r["max_volume_db"] == -8.0
    assert r["mean_volume_db"] == -18.0
    assert r["problems"] == []


def test_media_silent_fail():
    path = make_large_file()
    set_ffmpeg_which(True)
    media_probe.subprocess.check_output = lambda *a, **k: json.dumps(
        MEDIA_JSON).encode()
    stderr = "max_volume: -80.0 dB\nmean_volume: -85.0 dB\n"
    media_probe.subprocess.run = fake_run_maker(stderr)
    r = media_probe.probe_media(path)
    assert r["ok"] is False
    assert r["max_volume_db"] == -80.0
    assert any("silent" in p for p in r["problems"])


if __name__ == "__main__":
    test_loud_pass_audio()
    test_boundary_minus40_pass_audio()
    test_minus91_silent_fail_audio()
    test_minusinf_silent_fail_audio()
    test_ffmpeg_missing_fail_closed_audio()
    test_mean_missing_fail_closed_max_kept_audio()
    test_early_return_keys_present()
    test_media_loud_pass()
    test_media_silent_fail()
    print("all tests passed")
```

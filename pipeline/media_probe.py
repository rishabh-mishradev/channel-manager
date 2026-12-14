"""Sakht ffprobe acceptance — MP4 asal hai ya nahi, andaza nahi.

Reel acceptance (ChatGPT P0, 14 Dec): file >10KB, duration 3-180s,
video stream h264 1080x1920 yuv420p, fps 24-60, audio stream aac.
Ek bhi shart fail = ok False + saaf wajah list. ffprobe na ho toh
bhi fail (saboot bina pass nahi)."""
import json
import os
import shutil
import subprocess


def probe_media(path, width=1080, height=1920, min_duration=3,
                max_duration=180):
    out = {"path": path, "ok": False, "problems": [], "duration": 0,
           "width": 0, "height": 0, "video_codec": "", "audio_codec": "",
           "pix_fmt": "", "fps": 0, "bytes": 0, "video_streams": 0,
           "audio_streams": 0}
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
           "audio_codec": "", "sample_rate": 0, "bytes": 0}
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
    out["ok"] = not out["problems"]
    return out

# Mercury Draft — media_probe output-proof hardening (15 Dec 2026)

**Status: DRAFT ONLY, asal pipeline apply NAHI kiya.** Batch18 ke baad naye cycle ka **1st unapplied draft** hai. 10 draft ya repeat gap par pehle apply lane chalegi.

## Gap (probe se sabit, untouched, repeat nahi)

Owner ka proof standard: asal MP4 Approval mein chale, asal MP3 baje. `pipeline/media_probe.py` hi READY se pehle media ko asal sabit karne wala gate hai. Monkeypatched `_run_ffprobe`/`_run_volumedetect` probe (baseline valid 1080x1920 h264/aac 15s, ok=True) par ye sab galat ok=True dete the:

- `format_name="remove"` (substring "mov"), `"evilmp4xyz"` (substring "mp4")
- extra stream bina `codec_type` chupchaap ignore
- rotation malformed (`tags rotate="abc"`, side_data `rotation="sideways"`)
- `nb_frames="1"` static slideshow, aur nb_frames missing bhi
- audio channels=8, sample_rate=999999 (probe_media mein upper bound nahi tha)
- audio `start_time=10.0` (10s late audio)
- profile "High 4:4:4 Predictive" level 62 (phone/browser playback risk)
- dono stream duration missing
- max_volume=-1.0 par mean_volume=-70.0 (ek click, baaki khamoshi)

## Mercury rounds

Low, max 65536, ek-ek call, kul **45,352 token** (R1 20,686 + corrected R2 24,666). R1 overlay 18/19 PASS; chook — mean threshold sirf `_run_volumedetect` ke andar tha, seam mock par probe_media click-only pass kar deta tha. Corrected R2 mein probe_media/probe_audio seam ke baad max+mean dobara jaanchte hain, scope regression nahi.

## Jaanch (offline /tmp overlay, asal pipeline untouched)

- Naya test **19/19 PASS** (network-zero, sirf maujooda seams mock).
- Muse probe dobara: baseline ok=True, upar ke saare 13 galat case ok=False saaf wajah ke saath.
- Asal MP4 jaanch (jaanch-render, proof daava nahi): `output/system_v1/snapbakchod_sample.mp4` (16.75s, max -6.3dB, mean -21.1dB) aur `output/batch2/sample2_cinematic_shayari.mp4` (8.29s, max -8.0dB, mean -21.4dB) naye draft par **PASS**. Bina-audio purani reel sahi FAIL.

## Apply-ready

Haan draft ke roop mein — poori file replacement + naya test `test_media_probe_output_proof_15dec.py`, phir poori suite Windows laptop samet. Behaviour badlav owner ko batana hai: nb_frames missing/static MP4 ab fail, mean_volume < -50dB fail (threshold calibration **NOT VERIFIED**), profile allowlist + level <=51, channels 1-2, sample_rate 16000-192000, start_time |start|>1s fail, stream duration missing fail, format exact-token. Kuch asal render jinme nb_frames na ho woh ruk sakte hain — apply lane mein asal generation output par jaanch lazmi.

NOT VERIFIED: mean threshold calibration asal reel/gaane par, nb_frames har asal render route (Remotion/Kaggle song MP4) mein aata hai ya nahi, phone/browser playback. Koi post/deploy/push/network/secrets/migration nahi, posting taale band.

---

## Section A: Hardened `pipeline/media_probe.py`

```python
"""Sakht ffprobe acceptance — MP4 asal hai ya nahi, andaza nahi.

Reel acceptance (ChatGPT P0, 14 Dec): file >10KB, duration 3-180s,
video stream h264 1080x1920 yuv420p, fps 24-60, audio stream aac.
Ek bhi shart fail = ok False + saaf wajah list. ffprobe na ho toh
bhi fail (saboot bina pass nahi)."""
import json
import math
import os
import re
import shutil
import subprocess

_FFPROBE_TIMEOUT = 60
_FFMPEG_TIMEOUT = 120
_MIN_FILE_BYTES = 10_000
_MAX_MEDIA_BYTES = 300 * 1024 * 1024
_MAX_AUDIO_BYTES = 100 * 1024 * 1024
_VOLUMEDETECT_RE = re.compile(
    r"(?:\[Parsed_volumedetect_0 @ 0x[0-9a-fA-F]+\] )?"
    r"(?P<key>max_volume|mean_volume): "
    r"(?P<value>-?(?:inf|nan|[0-9]+(?:\.[0-9]+)?)) dB"
)
_FALLBACK_CODECS = ("mp3", "aac", "opus", "vorbis", "flac", "pcm_s16le")

# Hardened constants
_ALLOWED_FORMAT_TOKENS = {"mp4", "mov", "m4a", "3gp", "3g2", "mj2"}
_ALLOWED_H264_PROFILES = {"baseline", "main", "high", "constrained baseline"}
_MAX_H264_LEVEL = 51  # 5.1
_MIN_MEAN_VOLUME_DB = -50.0  # threshold for mean_volume, NOT VERIFIED


def _is_nonempty_str(path):
    return isinstance(path, str) and bool(path.strip())


def _parse_finite_float(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        return v if math.isfinite(v) else None
    if isinstance(value, str):
        try:
            v = float(value.strip())
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) else None
    return None


def _parse_positive_int(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value <= 0:
        return None
    return value


def _parse_string_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str):
        try:
            v = int(value.strip())
        except (TypeError, ValueError):
            return None
        return v if v > 0 else None
    return None


def _parse_param_finite(value):
    """Param values must be int/float, not bool, finite, and not str."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    v = float(value)
    return v if math.isfinite(v) else None


def _parse_fps(avg, fallback):
    token = avg or fallback or "0/1"
    if not isinstance(token, str):
        return None
    try:
        num_s, den_s = token.split("/", 1)
        num = float(num_s)
        den = float(den_s)
    except (TypeError, ValueError, ArithmeticError):
        return None
    if den == 0 or not (math.isfinite(num) and math.isfinite(den)):
        return None
    fps = num / den
    if fps <= 0:
        return None
    return round(fps, 2)


def _run_ffprobe(path):
    if not shutil.which("ffprobe"):
        return None, ["ffprobe nahi mila — saboot bina pass nahi"]
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", os.path.abspath(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=_FFPROBE_TIMEOUT,
            check=False,
        )
    except Exception:  # noqa: BLE001
        return None, ["ffprobe fail hua (generic)"]
    if proc.returncode != 0:
        return None, ["ffprobe fail hua (generic)"]
    try:
        data = json.loads(proc.stdout.decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001
        return None, ["ffprobe output JSON nahi hai"]
    return data, []


def _parse_probe(data, width, height, min_duration, max_duration):
    problems = []
    duration = 0.0
    video_streams = 0
    audio_streams = 0
    video = None
    audio = None
    width_v = 0
    height_v = 0
    video_codec = ""
    audio_codec = ""
    pix_fmt = ""
    fps = 0.0
    sample_rate = 0

    if not isinstance(data, dict):
        return problems, duration, video_streams, audio_streams, video, \
            audio, width_v, height_v, video_codec, audio_codec, pix_fmt, \
            fps, sample_rate
    fmt = data.get("format")
    if not isinstance(fmt, dict):
        problems.append("ffprobe format malformed")
        fmt = {}
    f_dur = _parse_finite_float(fmt.get("duration") if fmt else None)
    if f_dur is None:
        problems.append("format duration malformed/nan/inf")
    else:
        duration = f_dur
    format_name = fmt.get("format_name") if fmt else None
    if not isinstance(format_name, str):
        problems.append("format_name nahi hai")
    else:
        tokens = [t.strip().lower() for t in format_name.split(",") if t.strip()]
        if not tokens or not all(t in _ALLOWED_FORMAT_TOKENS for t in tokens):
            problems.append(f"format {format_name!r} MP4/MOV family nahi hai")

    streams = data.get("streams")
    if not isinstance(streams, list):
        problems.append("streams list nahi hai")
        streams = []

    for idx, s in enumerate(streams):
        if not isinstance(s, dict):
            problems.append(f"stream {idx} entry malformed")
            continue
        codec_type = s.get("codec_type")
        if codec_type is None:
            problems.append(f"stream {idx} codec_type missing")
            continue
        if codec_type == "video":
            disp = s.get("disposition")
            attached_pic = False
            if isinstance(disp, dict):
                ap = disp.get("attached_pic")
                if ap == 1 or ap == "1":
                    attached_pic = True
            if attached_pic:
                problems.append("attached_pic video stream nahi chahiye")
            else:
                video_streams += 1
                video = s
        elif codec_type == "audio":
            audio_streams += 1
            audio = s
        else:
            problems.append(f"unknown stream type: {codec_type!r}")

    if video is not None:
        w = video.get("width")
        h = video.get("height")
        if isinstance(w, bool) or not isinstance(w, int) or w <= 0:
            problems.append("video width malformed")
        else:
            width_v = w
        if isinstance(h, bool) or not isinstance(h, int) or h <= 0:
            problems.append("video height malformed")
        else:
            height_v = h
        v_codec = video.get("codec_name")
        if not isinstance(v_codec, str) or not v_codec:
            problems.append("video codec missing")
        else:
            video_codec = v_codec
            if video_codec != "h264":
                problems.append(f"video codec {video_codec!r} hai, h264 chahiye")
        pix = video.get("pix_fmt")
        if not isinstance(pix, str) or not pix:
            problems.append("pix_fmt missing")
        else:
            pix_fmt = pix
            if pix_fmt != "yuv420p":
                problems.append(f"pix_fmt {pix_fmt!r} hai, yuv420p chahiye")
        avg_rate = video.get("avg_frame_rate")
        r_rate = video.get("r_frame_rate")
        fps_val = _parse_fps(avg_rate, r_rate)
        if fps_val is None:
            problems.append("fps malformed/nan/inf/zero-denominator")
        else:
            fps = fps_val
            if not (24 <= fps <= 60):
                problems.append(f"fps {fps} hai, 24-60 chahiye")

        # --- New: profile and level ---
        profile = video.get("profile")
        if not isinstance(profile, str) or not profile:
            problems.append("video profile missing")
        else:
            if profile.lower() not in _ALLOWED_H264_PROFILES:
                problems.append(f"video profile {profile!r} allowed nahi hai")
        level = video.get("level")
        if level is None:
            problems.append("video level missing")
        else:
            level_int = _parse_string_int(level)
            if level_int is None:
                problems.append("video level malformed")
            elif level_int > _MAX_H264_LEVEL:
                problems.append(f"video level {level_int} > {_MAX_H264_LEVEL}")

        # --- New: nb_frames ---
        if "nb_frames" in video:
            nb = _parse_string_int(video.get("nb_frames"))
            if nb is None:
                problems.append("nb_frames malformed")
            else:
                if f_dur is not None and f_dur > 0:
                    min_frames = int(f_dur * 12)
                    if nb < min_frames:
                        problems.append(
                            f"nb_frames {nb} kam hai, minimum {min_frames} "
                            f"(duration*12) chahiye")
                # else duration unknown, cannot verify; we still accept if present
        else:
            problems.append("nb_frames missing — static slideshow risk")

        # --- New: start_time ---
        if "start_time" in video:
            st = _parse_finite_float(video.get("start_time"))
            if st is None:
                problems.append("video start_time malformed")
            elif abs(st) > 1.0:
                problems.append(f"video start_time {st} |start| > 1.0s")

        # --- New: stream duration missing ---
        if "duration" not in video:
            problems.append("video stream duration missing")
        else:
            v_dur = _parse_finite_float(video.get("duration"))
            if v_dur is None:
                problems.append("video stream duration malformed")
            elif f_dur is not None and abs(v_dur - f_dur) > 1.5:
                problems.append("video stream vs format duration mismatch >1.5s")

        # --- New: rotation handling ---
        # side_data
        side_rot_raw = None
        side_data_list = video.get("side_data_list")
        if not isinstance(side_data_list, list):
            side_data_list = video.get("side_data")
        if isinstance(side_data_list, list):
            for item in side_data_list:
                if isinstance(item, dict) and item.get("rotation") is not None:
                    side_rot_raw = item.get("rotation")
                    break
        if side_rot_raw is not None:
            parsed_rot = _parse_finite_float(side_rot_raw)
            if parsed_rot is None:
                problems.append("video rotation side_data malformed")
            else:
                # normalize full rotations
                if parsed_rot % 360 != 0:
                    problems.append("video rotation side_data non-zero hai")
        # tags
        tags_rot_raw = None
        tags = video.get("tags")
        if isinstance(tags, dict):
            tags_rot_raw = tags.get("rotate")
        if tags_rot_raw is not None:
            parsed_tags = _parse_finite_float(tags_rot_raw)
            if parsed_tags is None:
                problems.append("video rotation tags malformed")
            else:
                if parsed_tags % 360 != 0:
                    problems.append("video rotation tags non-zero hai")

    if audio is not None:
        a_codec = audio.get("codec_name")
        if not isinstance(a_codec, str) or not a_codec:
            problems.append("audio codec missing")
        else:
            audio_codec = a_codec
            if audio_codec != "aac":
                problems.append(f"audio codec {audio_codec!r} hai, aac chahiye")
        sr = _parse_string_int(audio.get("sample_rate"))
        if sr is None:
            problems.append("audio sample_rate malformed")
        else:
            sample_rate = sr
            if not (16000 <= sr <= 192000):
                problems.append(
                    f"sample rate {sr} hai, 16000-192000 chahiye")
        ch = audio.get("channels")
        if isinstance(ch, bool) or not isinstance(ch, int) or \
                ch not in (1, 2):
            problems.append("audio channels 1 ya 2 chahiye")

        # --- New: start_time ---
        if "start_time" in audio:
            st = _parse_finite_float(audio.get("start_time"))
            if st is None:
                problems.append("audio start_time malformed")
            elif abs(st) > 1.0:
                problems.append(f"audio start_time {st} |start| > 1.0s")

        # --- New: stream duration missing ---
        if "duration" not in audio:
            problems.append("audio stream duration missing")
        else:
            a_dur = _parse_finite_float(audio.get("duration"))
            if a_dur is None:
                problems.append("audio stream duration malformed")
            elif f_dur is not None and abs(a_dur - f_dur) > 2.0:
                problems.append("audio stream vs format duration mismatch >2s")

    if video_streams != 1 or audio_streams != 1:
        problems.append(
            f"stream ginati video={video_streams} "
            f"audio={audio_streams} hai, 1+1 chahiye")

    return problems, duration, video_streams, audio_streams, video, audio, \
        width_v, height_v, video_codec, audio_codec, pix_fmt, fps, sample_rate


def _run_volumedetect(path, problems):
    max_vol = None
    mean_vol = None
    if not shutil.which("ffmpeg"):
        problems.append("ffmpeg nahi mila — loudness check fail")
        return max_vol, mean_vol
    try:
        proc = subprocess.run(
            ["ffmpeg", "-i", os.path.abspath(path), "-af",
             "volumedetect", "-f", "null", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=_FFMPEG_TIMEOUT,
            check=False,
        )
    except Exception:  # noqa: BLE001
        problems.append("ffmpeg loudness fail (generic)")
        return max_vol, mean_vol
    if proc.returncode != 0:
        problems.append("ffmpeg loudness fail (generic)")
        return max_vol, mean_vol
    stderr_text = proc.stderr.decode("utf-8", "replace")
    parsed = {}
    for m in _VOLUMEDETECT_RE.finditer(stderr_text):
        key = m.group("key")
        val_str = m.group("value")
        if val_str == "-inf" and key == "max_volume":
            parsed[key] = float('-inf')
        elif val_str in ("inf", "-inf", "nan"):
            # malformed, treat as missing
            continue
        else:
            try:
                val = float(val_str)
            except ValueError:
                continue
            if math.isfinite(val):
                parsed[key] = val
    if "max_volume" not in parsed:
        problems.append("max_volume missing / malformed")
    else:
        max_vol = parsed["max_volume"]
        if max_vol < -40.0:
            problems.append("loudness bahut kam hai (max_volume < -40dB)")
    if "mean_volume" not in parsed:
        problems.append("mean_volume missing / malformed")
    else:
        mean_vol = parsed["mean_volume"]
        if mean_vol < _MIN_MEAN_VOLUME_DB:
            problems.append(
                f"loudness mean bahut kam hai (mean_volume < "
                f"{_MIN_MEAN_VOLUME_DB:g}dB)")
    return max_vol, mean_vol


def validate_audio_signal(path, min_max_volume_db=-40):
    """WP7: asal volumedetect par loud-signal jaanch.

    _run_volumedetect tuple deta hai; ye wrapper usi par
    {ok, max_volume_db, mean_volume_db, problems} deta hai.
    Silent/missing/malformed sab fail-closed.
    """
    problems = []
    if isinstance(min_max_volume_db, bool) or \
            not isinstance(min_max_volume_db, (int, float)) or \
            not math.isfinite(min_max_volume_db):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["min_max_volume_db galat hai"]}
    if not _is_nonempty_str(path) or os.path.islink(path) or \
            not os.path.isfile(path):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["audio file regular nahi hai"]}
    max_vol, mean_vol = _run_volumedetect(path, problems)
    if max_vol is None or isinstance(max_vol, bool) or \
            not isinstance(max_vol, (int, float)) or \
            max_vol != max_vol or max_vol in (float("inf"), float("-inf")):
        if not problems:
            problems.append("max_volume missing / malformed")
        max_vol = None
    elif max_vol < float(min_max_volume_db):
        msg = f"loudness bahut kam hai (max_volume < {min_max_volume_db:g}dB)"
        if msg not in problems and \
                "loudness bahut kam hai (max_volume < -40dB)" not in problems:
            problems.append(msg)
    if mean_vol is not None and (isinstance(mean_vol, bool) or
            not isinstance(mean_vol, (int, float)) or
            not math.isfinite(mean_vol)):
        problems.append("mean_volume malformed")
        mean_vol = None
    elif mean_vol is not None and mean_vol < _MIN_MEAN_VOLUME_DB:
        msg = (f"loudness mean bahut kam hai (mean_volume < "
               f"{_MIN_MEAN_VOLUME_DB:g}dB)")
        if msg not in problems:
            problems.append(msg)
    return {"ok": not problems, "max_volume_db": max_vol,
            "mean_volume_db": mean_vol, "problems": problems}


def probe_media(path, width=1080, height=1920, min_duration=3,
                max_duration=180):
    out = {"path": path, "ok": False, "problems": [], "duration": 0,
           "width": 0, "height": 0, "video_codec": "", "audio_codec": "",
           "pix_fmt": "", "fps": 0, "bytes": 0, "video_streams": 0,
           "audio_streams": 0, "max_volume_db": None, "mean_volume_db": None}
    if not _is_nonempty_str(path):
        out["problems"].append("path non-empty string nahi hai")
        return out
    if os.path.islink(path):
        out["problems"].append("symlink nahi chahiye")
        return out
    if not os.path.isfile(path) or os.path.isdir(path) or os.path.islink(path):
        out["problems"].append("regular file nahi hai")
        return out
    try:
        size = os.path.getsize(path)
    except Exception:  # noqa: BLE001
        out["problems"].append("file size read fail hua")
        return out
    out["bytes"] = size
    if size <= _MIN_FILE_BYTES:
        out["problems"].append(f"file bahut chhoti: {size} bytes")
    if size > _MAX_MEDIA_BYTES:
        out["problems"].append(f"file bahut badi hai: {size} bytes > 300MB")

    p_width = _parse_positive_int(width)
    p_height = _parse_positive_int(height)
    p_min = _parse_param_finite(min_duration)
    p_max = _parse_param_finite(max_duration)
    param_err = False
    if p_width is None:
        out["problems"].append("width positive int nahi hai")
        param_err = True
    if p_height is None:
        out["problems"].append("height positive int nahi hai")
        param_err = True
    if p_min is None:
        out["problems"].append("min_duration finite number nahi hai")
        param_err = True
    if p_max is None:
        out["problems"].append("max_duration finite number nahi hai")
        param_err = True
    if p_min is not None and p_max is not None and not (0 < p_min <= p_max):
        out["problems"].append("min_duration <= max_duration aur >0 chahiye")
        param_err = True
    if param_err:
        out["ok"] = False
        return out

    data, probe_problems = _run_ffprobe(path)
    if probe_problems:
        out["problems"].extend(probe_problems)
        out["ok"] = False
        return out

    problems, duration, video_streams, audio_streams, video, audio, \
        width_v, height_v, video_codec, audio_codec, pix_fmt, fps, sample_rate = \
        _parse_probe(data, p_width, p_height, p_min, p_max)
    out["duration"] = duration
    out["video_streams"] = video_streams
    out["audio_streams"] = audio_streams
    out["width"] = width_v
    out["height"] = height_v
    out["video_codec"] = video_codec
    out["audio_codec"] = audio_codec
    out["pix_fmt"] = pix_fmt
    out["fps"] = fps
    out["problems"].extend(problems)

    if width_v != p_width or height_v != p_height:
        out["problems"].append(
            f"size {width_v}x{height_v} hai, "
            f"{p_width}x{p_height} chahiye")

    if not (p_min <= duration <= p_max):
        out["problems"].append(
            f"duration {duration}s hai, "
            f"{p_min}-{p_max}s chahiye")

    if not out["problems"]:
        max_vol, mean_vol = _run_volumedetect(path, out["problems"])
        out["max_volume_db"] = max_vol
        out["mean_volume_db"] = mean_vol

        # Re-check thresholds (mocked seams may skip problem appending)
        if isinstance(max_vol, (int, float)) and not isinstance(max_vol, bool) \
                and math.isfinite(max_vol) and max_vol < -40.0:
            msg = "loudness bahut kam hai (max_volume < -40dB)"
            if msg not in out["problems"]:
                out["problems"].append(msg)
        if isinstance(mean_vol, (int, float)) and not isinstance(mean_vol, bool) \
                and math.isfinite(mean_vol) and \
                mean_vol < _MIN_MEAN_VOLUME_DB:
            msg = (f"loudness mean bahut kam hai (mean_volume < "
                   f"{_MIN_MEAN_VOLUME_DB:g}dB)")
            if msg not in out["problems"]:
                out["problems"].append(msg)

    out["ok"] = not out["problems"]
    return out


def probe_audio(path, min_duration=5, max_duration=600):
    out = {"path": path, "ok": False, "problems": [], "duration": 0,
           "audio_codec": "", "sample_rate": 0, "bytes": 0,
           "max_volume_db": None, "mean_volume_db": None}
    if not _is_nonempty_str(path):
        out["problems"].append("path non-empty string nahi hai")
        return out
    if os.path.islink(path):
        out["problems"].append("symlink nahi chahiye")
        return out
    if not os.path.isfile(path) or os.path.isdir(path) or os.path.islink(path):
        out["problems"].append("regular file nahi hai")
        return out
    try:
        size = os.path.getsize(path)
    except Exception:  # noqa: BLE001
        out["problems"].append("file size read fail hua")
        return out
    out["bytes"] = size
    if size <= _MIN_FILE_BYTES:
        out["problems"].append(f"audio bahut chhota: {size} bytes")
    if size > _MAX_AUDIO_BYTES:
        out["problems"].append(f"file bahut badi hai: {size} bytes > 100MB")

    p_min = _parse_param_finite(min_duration)
    p_max = _parse_param_finite(max_duration)
    param_err = False
    if p_min is None:
        out["problems"].append("min_duration finite number nahi hai")
        param_err = True
    if p_max is None:
        out["problems"].append("max_duration finite number nahi hai")
        param_err = True
    if p_min is not None and p_max is not None and not (0 < p_min <= p_max):
        out["problems"].append("min_duration <= max_duration aur >0 chahiye")
        param_err = True
    if param_err:
        out["ok"] = False
        return out

    data, probe_problems = _run_ffprobe(path)
    if probe_problems:
        out["problems"].extend(probe_problems)
        out["ok"] = False
        return out

    if not isinstance(data, dict):
        out["problems"].append("ffprobe JSON dict nahi hai")
        out["ok"] = False
        return out
    fmt = data.get("format")
    if not isinstance(fmt, dict):
        out["problems"].append("ffprobe format malformed")
        fmt = {}
    f_dur = _parse_finite_float(fmt.get("duration") if fmt else None)
    if f_dur is None:
        out["problems"].append("format duration malformed/nan/inf")
        out["duration"] = 0
    else:
        out["duration"] = f_dur
    streams = data.get("streams")
    if not isinstance(streams, list):
        out["problems"].append("streams list nahi hai")
        streams = []

    audio = None
    audio_streams = 0
    video_streams = 0
    attached_pic = False
    for idx, s in enumerate(streams):
        if not isinstance(s, dict):
            out["problems"].append(f"stream {idx} entry malformed")
            continue
        ctype = s.get("codec_type")
        if ctype is None:
            out["problems"].append(f"stream {idx} codec_type missing")
            continue
        if ctype == "audio":
            audio_streams += 1
            if audio is None:
                audio = s
        elif ctype == "video":
            disp = s.get("disposition")
            if isinstance(disp, dict):
                ap = disp.get("attached_pic")
                if ap == 1 or ap == "1":
                    attached_pic = True
                else:
                    video_streams += 1
            else:
                video_streams += 1
        else:
            out["problems"].append(f"unknown stream type: {ctype!r}")

    if video_streams > 0:
        out["problems"].append("video stream nahi hone chahiye")
    if attached_pic:
        out["problems"].append("attached_pic cover art nahi chahiye")
    if audio_streams != 1:
        out["problems"].append(
            f"audio streams {audio_streams} hain, exactly 1 chahiye")
    if audio is None:
        out["problems"].append("audio stream nahi hai — gaana nahi hai")
    else:
        a_codec = audio.get("codec_name")
        if not isinstance(a_codec, str) or not a_codec:
            out["problems"].append("audio codec missing")
        else:
            out["audio_codec"] = a_codec
            if a_codec not in _FALLBACK_CODECS:
                out["problems"].append(f"audio codec {a_codec!r} ajeeb hai")
        sr = _parse_string_int(audio.get("sample_rate"))
        if sr is None:
            out["problems"].append("audio sample_rate malformed")
        else:
            out["sample_rate"] = sr
            if not (16000 <= sr <= 192000):
                out["problems"].append(
                    f"sample rate {sr} hai, 16000-192000 chahiye")
        channels = audio.get("channels")
        if isinstance(channels, bool) or not isinstance(channels, int) or \
                channels not in (1, 2):
            out["problems"].append("channels 1 ya 2 chahiye")
        if "duration" not in audio:
            out["problems"].append("audio stream duration missing")
        else:
            a_dur = _parse_finite_float(audio.get("duration"))
            if a_dur is None:
                out["problems"].append("audio stream duration malformed")
            elif f_dur is not None and abs(a_dur - f_dur) > 2.0:
                out["problems"].append("audio stream vs format duration mismatch >2s")
        if "start_time" in audio:
            st = _parse_finite_float(audio.get("start_time"))
            if st is None:
                out["problems"].append("audio start_time malformed")
            elif abs(st) > 1.0:
                out["problems"].append(f"audio start_time {st} |start| > 1.0s")

    if not (p_min <= out["duration"] <= p_max):
        out["problems"].append(
            f"duration {out['duration']}s hai, "
            f"{p_min}-{p_max}s chahiye")

    if not out["problems"]:
        max_vol, mean_vol = _run_volumedetect(path, out["problems"])
        out["max_volume_db"] = max_vol
        out["mean_volume_db"] = mean_vol

        # Re-check thresholds (mocked seams may skip problem appending)
        if isinstance(max_vol, (int, float)) and not isinstance(max_vol, bool) \
                and math.isfinite(max_vol) and max_vol < -40.0:
            msg = "loudness bahut kam hai (max_volume < -40dB)"
            if msg not in out["problems"]:
                out["problems"].append(msg)
        if isinstance(mean_vol, (int, float)) and not isinstance(mean_vol, bool) \
                and math.isfinite(mean_vol) and \
                mean_vol < _MIN_MEAN_VOLUME_DB:
            msg = (f"loudness mean bahut kam hai (mean_volume < "
                   f"{_MIN_MEAN_VOLUME_DB:g}dB)")
            if msg not in out["problems"]:
                out["problems"].append(msg)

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
```

## Section B: Offline test file `pipeline/tests/test_media_probe_output_proof_15dec.py`

```python
"""Offline tests for hardened media_probe.py.

Mocks only existing seams: _run_ffprobe, _run_volumedetect, shutil.which.
No network, no real ffmpeg/ffprobe required.
"""
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Ensure pipeline module is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from pipeline import media_probe as mp


def _make_base_probe():
    """Return a valid ffprobe JSON dict for a 15s 1080x1920 h264/aac file."""
    return {
        "format": {
            "duration": "15.0",
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        },
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1080,
                "height": 1920,
                "pix_fmt": "yuv420p",
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "profile": "High",
                "level": 40,
                "nb_frames": "450",
                "duration": "15.0",
                "start_time": "0.0",
                "tags": {"rotate": "0"},
                "side_data_list": [],
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
                "duration": "15.0",
                "start_time": "0.0",
            },
        ],
    }


class TestProbeMedia(unittest.TestCase):
    def setUp(self):
        # Create a dummy file path that passes file checks
        self.path = "/tmp/fake_media.mp4"
        self.size = 20000
        patcher = patch("os.path.isfile", return_value=True)
        self.addCleanup(patcher.stop)
        patcher.start()
        patcher2 = patch("os.path.islink", return_value=False)
        self.addCleanup(patcher2.stop)
        patcher2.start()
        patcher3 = patch("os.path.isdir", return_value=False)
        self.addCleanup(patcher3.stop)
        patcher3.start()
        patcher4 = patch("os.path.getsize", return_value=self.size)
        self.addCleanup(patcher4.stop)
        patcher4.start()

    def _run_probe(self, data, vol_result=(0.0, -20.0)):
        with patch.object(mp, "_run_ffprobe", return_value=(data, [])), \
             patch.object(mp, "_run_volumedetect", return_value=vol_result):
            return mp.probe_media(self.path)

    def test_baseline_pass(self):
        data = _make_base_probe()
        result = self._run_probe(data)
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["width"], 1080)
        self.assertEqual(result["height"], 1920)
        self.assertEqual(result["video_codec"], "h264")
        self.assertEqual(result["audio_codec"], "aac")
        self.assertEqual(result["duration"], 15.0)
        self.assertEqual(result["fps"], 30.0)
        self.assertEqual(result["max_volume_db"], 0.0)
        self.assertEqual(result["mean_volume_db"], -20.0)

    def test_format_name_substring_fails(self):
        data = _make_base_probe()
        data["format"]["format_name"] = "evilmp4xyz"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("MP4/MOV family" in p for p in result["problems"]))

    def test_format_name_real_passes(self):
        data = _make_base_probe()
        # Already uses real value; just ensure it passes
        result = self._run_probe(data)
        self.assertTrue(result["ok"], result["problems"])

    def test_codec_type_missing_extra_stream_fails(self):
        data = _make_base_probe()
        data["streams"].append({"codec_name": "unknown"})
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("codec_type missing" in p for p in result["problems"]))

    def test_attached_pic_string_fails(self):
        data = _make_base_probe()
        # Add an extra video stream with attached_pic string "1"
        data["streams"].append({
            "codec_type": "video",
            "disposition": {"attached_pic": "1"},
            "codec_name": "mjpeg",
            "width": 100,
            "height": 100,
            "pix_fmt": "yuvj420p",
            "avg_frame_rate": "0/0",
            "r_frame_rate": "0/0",
            "profile": "Baseline",
            "level": 10,
            "nb_frames": "1",
            "duration": "0.1",
            "start_time": "0.0",
        })
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("attached_pic" in p for p in result["problems"]))

    def test_rotation_malformed_tags_fails(self):
        data = _make_base_probe()
        data["streams"][0]["tags"] = {"rotate": "abc"}
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("rotation tags malformed" in p for p in result["problems"]))

    def test_rotation_malformed_side_data_fails(self):
        data = _make_base_probe()
        data["streams"][0]["side_data_list"] = [{"rotation": "sideways"}]
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("rotation side_data malformed" in p for p in result["problems"]))

    def test_rotation_360_passes(self):
        data = _make_base_probe()
        data["streams"][0]["tags"] = {"rotate": "360"}
        data["streams"][0]["side_data_list"] = [{"rotation": -360}]
        result = self._run_probe(data)
        self.assertTrue(result["ok"], result["problems"])

    def test_nb_frames_one_fails(self):
        data = _make_base_probe()
        data["streams"][0]["nb_frames"] = "1"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("nb_frames" in p for p in result["problems"]))

    def test_nb_frames_missing_fails(self):
        data = _make_base_probe()
        del data["streams"][0]["nb_frames"]
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("nb_frames missing" in p for p in result["problems"]))

    def test_audio_channels_8_fails(self):
        data = _make_base_probe()
        data["streams"][1]["channels"] = 8
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("channels" in p for p in result["problems"]))

    def test_audio_sample_rate_999999_fails(self):
        data = _make_base_probe()
        data["streams"][1]["sample_rate"] = "999999"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sample rate" in p for p in result["problems"]))

    def test_audio_start_time_late_fails(self):
        data = _make_base_probe()
        data["streams"][1]["start_time"] = "10.0"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("start_time" in p for p in result["problems"]))

    def test_profile_high_444_predictive_fails(self):
        data = _make_base_probe()
        data["streams"][0]["profile"] = "High 4:4:4 Predictive"
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("profile" in p for p in result["problems"]))

    def test_level_62_fails(self):
        data = _make_base_probe()
        data["streams"][0]["level"] = 62
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("level" in p for p in result["problems"]))

    def test_stream_durations_missing_fails(self):
        data = _make_base_probe()
        del data["streams"][0]["duration"]
        del data["streams"][1]["duration"]
        result = self._run_probe(data)
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration missing" in p for p in result["problems"]))

    def test_click_only_silence_fails(self):
        data = _make_base_probe()
        # max_volume high but mean very low -> click-only silence
        result = self._run_probe(data, vol_result=(-1.0, -70.0))
        self.assertFalse(result["ok"])
        self.assertTrue(any("mean" in p for p in result["problems"]))


class TestValidateAudioSignal(unittest.TestCase):
    def setUp(self):
        self.path = "/tmp/fake_audio.mp3"
        self.size = 20000
        patcher = patch("os.path.isfile", return_value=True)
        self.addCleanup(patcher.stop)
        patcher.start()
        patcher2 = patch("os.path.islink", return_value=False)
        self.addCleanup(patcher2.stop)
        patcher2.start()
        patcher3 = patch("os.path.isdir", return_value=False)
        self.addCleanup(patcher3.stop)
        patcher3.start()
        patcher4 = patch("os.path.getsize", return_value=self.size)
        self.addCleanup(patcher4.stop)
        patcher4.start()

    def test_normal_signal_passes(self):
        with patch.object(mp, "_run_volumedetect", return_value=(0.0, -20.0)):
            result = mp.validate_audio_signal(self.path)
        self.assertTrue(result["ok"], result["problems"])

    def test_click_only_silence_fails(self):
        with patch.object(mp, "_run_volumedetect", return_value=(-1.0, -70.0)):
            result = mp.validate_audio_signal(self.path)
        self.assertFalse(result["ok"])
        self.assertTrue(any("mean" in p for p in result["problems"]))


if __name__ == "__main__":
    unittest.main()
```

## Section C: Behaviour changes, NOT VERIFIED, apply note

### Behaviour changes (owner ke liye)
1. **format_name** ab exact comma-token match karta hai (substring nahi). `"evilmp4xyz"` fail, `"mov,mp4,m4a,3gp,3g2,mj2"` pass.
2. **codec_type missing** ab har extra stream ke liye problem hai. `attached_pic` string `"1"` bhi pakda jaata hai.
3. **Rotation** ab malformed (non-numeric, nan, inf, bool) ho toh problem hai. `0`, `360`, `-360` jaise poore chakkar pass hain, baaki non-zero fail.
4. **nb_frames** present ho toh parse hota hai aur `duration*12` se kam ho toh fail. Missing ho toh fail (static slideshow risk).
5. **probe_media** ab audio channels `1-2` aur sample_rate `16000-192000` enforce karta hai (probe_audio jaisa).
6. **start_time** dono stream ke liye present ho toh parse hota hai; `|start| > 1.0s` fail, malformed fail.
7. **profile** allowlist (`Baseline`, `Main`, `High`, `Constrained Baseline`) aur `level <= 51` enforce. Missing profile/level = fail.
8. **Stream duration missing** ab problem hai (format duration akela kaafi nahi).
9. **mean_volume** threshold ab max ke saath check hota hai; `mean_volume < -50dB` fail (click-only silence pakda jaata hai). `validate_audio_signal` mein bhi wahi niyam.
10. **probe_media / probe_audio** ab `_run_volumedetect` ke baad `max_volume < -40dB` aur `mean_volume < _MIN_MEAN_VOLUME_DB` dobara check karte hain, taaki mocked/partial seams bhi fail-closed rahen. Duplicate problems nahi jude (pehle se existing message skip hota hai).

### NOT VERIFIED
- **mean_volume threshold** `-50dB` ek provisional value hai; calibration real media samples par nahi ki gayi. Isko production deploy se pehle verify karna hoga.
- **nb_frames minimum** `duration*12` ka rule bhi empirically verify nahi hua; ye static slideshow pakadne ke liye conservative estimate hai.

### Apply note
- Existing test fixtures jo `probe_media` ya `probe_audio` ko real files ke saath call karte hain, unme ab **nb_frames**, **profile**, **level**, **stream duration**, aur **start_time** fields honi chahiye. Agar fixture files mein ye missing hain, to tests fail ho sakte hain.
- `validate_audio_signal` ke tests mein ab `mean_volume` bhi check hoga; agar pehle sirf max_volume check hota tha, to naye tests add karne honge.
- Koi bhi test jo `format_name` substring match par depend karta tha, use update karna hoga exact token match ke liye.
"""Sakht ffprobe acceptance — MP4 asal hai ya nahi, andaza nahi.

Reel acceptance (ChatGPT P0, 14 Dec): file >10KB, duration 3-180s,
video stream h264 1080x1920 yuv420p, fps 24-60, audio stream aac.
Ek bhi shart fail = ok False + saaf wajah list. ffprobe na ho toh
bhi fail (saboot bina pass nahi).

Hardening (15 Dec):
- Secret/bidi/control chars scrub in all external strings before echo.
- fps fallback: avg invalid -> r_frame_rate.
- Audio container allowlist with codec-container compat.
- Hardlink refuse (st_nlink>1).
- Minimal env for subprocess (no secret leak).
- Output caps: ffprobe JSON 4MB, ffmpeg stderr tail cap.
- Streams list cap 16.
- validate_audio_signal file size cap 100MB + param clamp.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys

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
_FALLBACK_CODECS = ("mp3", "aac", "opus", "vorbis", "flac",
                    "pcm_s16le", "pcm_f32le", "pcm_s24le",
                    "pcm_s32le")  # ACE float WAV asal gaana hai

# Hardened constants
_ALLOWED_FORMAT_TOKENS = {"mp4", "mov", "m4a", "3gp", "3g2", "mj2"}
_ALLOWED_H264_PROFILES = {"baseline", "main", "high", "constrained baseline"}
_MAX_H264_LEVEL = 51  # 5.1
_MIN_MEAN_VOLUME_DB = -50.0  # threshold for mean_volume, NOT VERIFIED

# --- Hardening constants ---
_MAX_FFPROBE_STDOUT_BYTES = 4 * 1024 * 1024  # 4MB
_MAX_FFMPEG_STDERR_BYTES = 256 * 1024  # 256KB tail cap
_MAX_STREAMS = 16
_MAX_PROBLEMS = 50
_MIN_MAX_VOLUME_DB_RANGE = (-80.0, 0.0)


_AUDIO_FORMAT_TOKENS = {
    "mp3", "mov", "mp4", "m4a", "3gp", "3g2", "mj2",
    "ogg", "flac", "wav", "aac",  # aac = ADTS raw AAC container
}
_AUDIO_CODEC_CONTAINER_OK = {
    "mp3": {"mp3", "mov", "mp4", "m4a"},
    "aac": {"mov", "mp4", "m4a", "3gp", "3g2", "mj2", "aac"},
    "opus": {"ogg", "mov", "mp4", "m4a"},
    "vorbis": {"ogg"},
    "flac": {"flac", "mov", "mp4", "m4a"},
    "pcm_s16le": {"wav", "mov", "mp4", "m4a"},
    "pcm_f32le": {"wav", "mov", "mp4", "m4a"},
    "pcm_s24le": {"wav", "mov", "mp4", "m4a"},
    "pcm_s32le": {"wav", "mov", "mp4", "m4a"},
}


def _is_nonempty_str(path):
    return isinstance(path, str) and bool(path.strip())


try:  # C30: ek canonical _scrub (secret_scrub)
    from secret_scrub import partial as _scrub_partial, scrub as _scrub_canon
except ImportError:
    from pipeline.secret_scrub import partial as _scrub_partial, scrub as _scrub_canon
_scrub = _scrub_partial(_scrub_canon, profile='media')


def _safe_repr(value):
    """Safe repr for external strings."""
    return repr(_scrub(value))


def _append_problem(problems, msg):
    """Append problem with cap."""
    if len(problems) < _MAX_PROBLEMS:
        problems.append(msg)
    elif len(problems) == _MAX_PROBLEMS:
        problems.append("... aur zyada problems hain")


def _minimal_env():
    """Minimal env for child processes — no secret-bearing vars.

    Whitelist only: PATH, Windows SystemRoot/windir, TEMP/TMP,
    HOME/USERPROFILE. Anything with secret/token/key/password/auth
    in the name is never copied.
    """
    env = {}
    v = os.environ.get("PATH")
    if v:
        env["PATH"] = v
    if sys.platform == "win32":
        for k in ("SystemRoot", "windir", "TEMP", "TMP", "USERPROFILE"):
            v = os.environ.get(k)
            if v:
                env[k] = v
    else:
        for k in ("HOME", "TEMP", "TMP"):
            v = os.environ.get(k)
            if v:
                env[k] = v
    return env


def _run_capped(cmd, timeout, max_stdout, max_stderr):
    """Run subprocess with output caps.

    Returns (returncode, stdout_bytes, stderr_bytes, stdout_capped, stderr_capped).
    returncode is None on timeout. Thread-based readers prevent pipe
    deadlock when output exceeds caps.
    """
    import threading

    # Popen fail (binary gayab aadi) caller ke generic-fail raaste par
    # jayega — timeout se alag pehchan barkarar.
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_minimal_env(),
    )

    stdout_buf = bytearray()
    stderr_buf = bytearray()
    stdout_capped = [False]
    stderr_capped = [False]

    def _read(pipe, buf, capped, max_bytes):
        try:
            while True:
                chunk = pipe.read(65536)
                if not chunk:
                    break
                if len(buf) + len(chunk) > max_bytes:
                    capped[0] = True
                    # Drain remaining to avoid deadlock
                    while pipe.read(65536):
                        pass
                    break
                buf.extend(chunk)
        except Exception:
            pass  # C49:PIPE-DRAIN

    t_out = threading.Thread(
        target=_read, args=(proc.stdout, stdout_buf, stdout_capped, max_stdout))
    t_err = threading.Thread(
        target=_read, args=(proc.stderr, stderr_buf, stderr_capped, max_stderr))
    t_out.daemon = True
    t_err.daemon = True
    t_out.start()
    t_err.start()

    returncode = None
    timed_out = False
    try:
        returncode = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        try:
            proc.wait(timeout=5)
        except Exception:
            pass  # C49:PROCESS-WAIT
    except Exception:
        timed_out = True
        proc.kill()
        try:
            proc.wait(timeout=5)
        except Exception:
            pass  # C49:PROCESS-WAIT

    t_out.join(timeout=10)
    t_err.join(timeout=10)
    for pipe in (proc.stdout, proc.stderr):
        try:
            pipe.close()
        except Exception:
            pass  # C49:CLEANUP

    if timed_out:
        return None, bytes(stdout_buf), bytes(stderr_buf), True, True
    return returncode, bytes(stdout_buf), bytes(stderr_buf), \
        stdout_capped[0], stderr_capped[0]


def _is_hardlink(path):
    """Return True if path is a hardlink (st_nlink > 1).

    Windows st_nlink semantics NOT VERIFIED — may not detect hardlinks.
    """
    try:
        st = os.stat(path)
    except Exception:
        return False
    return st.st_nlink > 1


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
    """Parse fps from avg_frame_rate, falling back to r_frame_rate.

    avg="0/0" (invalid) -> try fallback. Both invalid -> None.
    """
    def _try(token):
        if not isinstance(token, str) or not token:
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

    result = _try(avg)
    if result is not None:
        return result
    return _try(fallback)


def _run_ffprobe(path):
    if not shutil.which("ffprobe"):
        return None, ["ffprobe nahi mila — saboot bina pass nahi"]
    try:
        returncode, stdout_data, stderr_data, stdout_capped, stderr_capped = \
            _run_capped(
                ["ffprobe", "-v", "error", "-show_format", "-show_streams",
                 "-of", "json", os.path.abspath(path)],
                timeout=_FFPROBE_TIMEOUT,
                max_stdout=_MAX_FFPROBE_STDOUT_BYTES,
                max_stderr=_MAX_FFMPEG_STDERR_BYTES,
            )
    except Exception:
        return None, ["ffprobe fail hua (generic)"]
    if returncode is None:
        return None, ["ffprobe timeout hua"]
    if stdout_capped or stderr_capped:
        return None, ["ffprobe output bahut badi hai"]
    if returncode != 0:
        return None, ["ffprobe fail hua (generic)"]
    try:
        data = json.loads(stdout_data.decode("utf-8", "replace"))
    except Exception:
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
            _append_problem(
                problems,
                f"format {_safe_repr(format_name)} MP4/MOV family nahi hai")

    streams = data.get("streams")
    if not isinstance(streams, list):
        problems.append("streams list nahi hai")
        streams = []
    elif len(streams) > _MAX_STREAMS:
        _append_problem(
            problems,
            f"streams {len(streams)} hain, max {_MAX_STREAMS} chahiye")
        streams = streams[:_MAX_STREAMS]

    for idx, s in enumerate(streams):
        if not isinstance(s, dict):
            _append_problem(problems, f"stream {idx} entry malformed")
            continue
        codec_type = s.get("codec_type")
        if codec_type is None:
            _append_problem(problems, f"stream {idx} codec_type missing")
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
            _append_problem(
                problems,
                f"unknown stream type: {_safe_repr(codec_type)}")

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
            video_codec = _scrub(v_codec)
            if video_codec != "h264":
                _append_problem(
                    problems,
                    f"video codec {_safe_repr(video_codec)} hai, h264 chahiye")
        pix = video.get("pix_fmt")
        if not isinstance(pix, str) or not pix:
            problems.append("pix_fmt missing")
        else:
            pix_fmt = _scrub(pix)
            if pix_fmt != "yuv420p":
                _append_problem(
                    problems,
                    f"pix_fmt {_safe_repr(pix_fmt)} hai, yuv420p chahiye")
        avg_rate = video.get("avg_frame_rate")
        r_rate = video.get("r_frame_rate")
        fps_val = _parse_fps(avg_rate, r_rate)
        if fps_val is None:
            problems.append("fps malformed/nan/inf/zero-denominator")
        else:
            fps = fps_val
            if not (24 <= fps <= 60):
                _append_problem(
                    problems, f"fps {fps} hai, 24-60 chahiye")

        profile = video.get("profile")
        if not isinstance(profile, str) or not profile:
            problems.append("video profile missing")
        else:
            profile_clean = _scrub(profile)
            if profile_clean.lower() not in _ALLOWED_H264_PROFILES:
                _append_problem(
                    problems,
                    f"video profile {_safe_repr(profile_clean)} allowed nahi hai")
        level = video.get("level")
        if level is None:
            problems.append("video level missing")
        else:
            level_int = _parse_string_int(level)
            if level_int is None:
                problems.append("video level malformed")
            elif level_int > _MAX_H264_LEVEL:
                _append_problem(
                    problems,
                    f"video level {level_int} > {_MAX_H264_LEVEL}")

        if "nb_frames" in video:
            nb = _parse_string_int(video.get("nb_frames"))
            if nb is None:
                problems.append("nb_frames malformed")
            else:
                if f_dur is not None and f_dur > 0:
                    min_frames = int(f_dur * 12)
                    if nb < min_frames:
                        _append_problem(
                            problems,
                            f"nb_frames {nb} kam hai, minimum {min_frames} "
                            f"(duration*12) chahiye")
        else:
            problems.append("nb_frames missing — static slideshow risk")

        if "start_time" in video:
            st = _parse_finite_float(video.get("start_time"))
            if st is None:
                problems.append("video start_time malformed")
            elif abs(st) > 1.0:
                _append_problem(
                    problems, f"video start_time {st} |start| > 1.0s")

        if "duration" not in video:
            problems.append("video stream duration missing")
        else:
            v_dur = _parse_finite_float(video.get("duration"))
            if v_dur is None:
                problems.append("video stream duration malformed")
            elif f_dur is not None and abs(v_dur - f_dur) > 1.5:
                problems.append("video stream vs format duration mismatch >1.5s")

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
                if parsed_rot % 360 != 0:
                    problems.append("video rotation side_data non-zero hai")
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
            audio_codec = _scrub(a_codec)
            if audio_codec != "aac":
                _append_problem(
                    problems,
                    f"audio codec {_safe_repr(audio_codec)} hai, aac chahiye")
        sr = _parse_string_int(audio.get("sample_rate"))
        if sr is None:
            problems.append("audio sample_rate malformed")
        else:
            sample_rate = sr
            if not (16000 <= sr <= 192000):
                _append_problem(
                    problems,
                    f"sample rate {sr} hai, 16000-192000 chahiye")
        ch = audio.get("channels")
        if isinstance(ch, bool) or not isinstance(ch, int) or \
                ch not in (1, 2):
            problems.append("audio channels 1 ya 2 chahiye")

        if "start_time" in audio:
            st = _parse_finite_float(audio.get("start_time"))
            if st is None:
                problems.append("audio start_time malformed")
            elif abs(st) > 1.0:
                _append_problem(
                    problems, f"audio start_time {st} |start| > 1.0s")

        if "duration" not in audio:
            problems.append("audio stream duration missing")
        else:
            a_dur = _parse_finite_float(audio.get("duration"))
            if a_dur is None:
                problems.append("audio stream duration malformed")
            elif f_dur is not None and abs(a_dur - f_dur) > 2.0:
                problems.append("audio stream vs format duration mismatch >2s")

    if video_streams != 1 or audio_streams != 1:
        _append_problem(
            problems,
            f"stream ginati video={video_streams} "
            f"audio={audio_streams} hai, 1+1 chahiye")

    if len(problems) > _MAX_PROBLEMS:
        problems = problems[:_MAX_PROBLEMS] + ["... aur zyada problems hain"]

    return problems, duration, video_streams, audio_streams, video, audio, \
        width_v, height_v, video_codec, audio_codec, pix_fmt, fps, sample_rate


def _run_volumedetect(path, problems):
    max_vol = None
    mean_vol = None
    if not shutil.which("ffmpeg"):
        problems.append("ffmpeg nahi mila — loudness check fail")
        return max_vol, mean_vol
    try:
        returncode, stdout_data, stderr_data, stdout_capped, stderr_capped = \
            _run_capped(
                ["ffmpeg", "-i", os.path.abspath(path), "-af",
                 "volumedetect", "-f", "null", "-"],
                timeout=_FFMPEG_TIMEOUT,
                max_stdout=1024 * 1024,  # 1MB
                max_stderr=_MAX_FFMPEG_STDERR_BYTES,
            )
    except Exception:
        problems.append("ffmpeg loudness fail (generic)")
        return max_vol, mean_vol
    if returncode is None:
        problems.append("ffmpeg loudness timeout hua")
        return max_vol, mean_vol
    if stderr_capped:
        problems.append("ffmpeg loudness output bahut badi hai")
        return max_vol, mean_vol
    if returncode != 0:
        problems.append("ffmpeg loudness fail (generic)")
        return max_vol, mean_vol
    stderr_text = stderr_data.decode("utf-8", "replace")
    parsed = {}
    for m in _VOLUMEDETECT_RE.finditer(stderr_text):
        key = m.group("key")
        val_str = m.group("value")
        if val_str == "-inf" and key == "max_volume":
            parsed[key] = float('-inf')
        elif val_str in ("inf", "-inf", "nan"):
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
    if not (_MIN_MAX_VOLUME_DB_RANGE[0] <= float(min_max_volume_db) <=
            _MIN_MAX_VOLUME_DB_RANGE[1]):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": [f"min_max_volume_db range "
                             f"{_MIN_MAX_VOLUME_DB_RANGE[0]:g}.."
                             f"{_MIN_MAX_VOLUME_DB_RANGE[1]:g} dB chahiye"]}
    if not _is_nonempty_str(path):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["path non-empty string nahi hai"]}
    if os.path.islink(path):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["symlink nahi chahiye"]}
    if _is_hardlink(path):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["hardlink nahi chahiye"]}
    if not os.path.isfile(path) or os.path.isdir(path):
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["audio file regular nahi hai"]}
    try:
        size = os.path.getsize(path)
    except Exception:
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None,
                "problems": ["file size read fail hua"]}
    if size <= _MIN_FILE_BYTES:
        problems.append(f"audio bahut chhota: {size} bytes")
    if size > _MAX_AUDIO_BYTES:
        problems.append(f"file bahut badi hai: {size} bytes > 100MB")
    if problems:
        return {"ok": False, "max_volume_db": None,
                "mean_volume_db": None, "problems": problems}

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
                max_duration=180, allow_silent=False):
    out = {"path": _scrub(path), "ok": False, "problems": [], "duration": 0,
           "width": 0, "height": 0, "video_codec": "", "audio_codec": "",
           "pix_fmt": "", "fps": 0, "bytes": 0, "video_streams": 0,
           "audio_streams": 0, "max_volume_db": None, "mean_volume_db": None}
    if not _is_nonempty_str(path):
        out["problems"].append("path non-empty string nahi hai")
        return out
    if os.path.islink(path):
        out["problems"].append("symlink nahi chahiye")
        return out
    if _is_hardlink(path):
        out["problems"].append("hardlink nahi chahiye")
        return out
    if not os.path.isfile(path) or os.path.isdir(path) or os.path.islink(path):
        out["problems"].append("regular file nahi hai")
        return out
    try:
        size = os.path.getsize(path)
    except Exception:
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
    out["video_codec"] = _scrub(video_codec)
    out["audio_codec"] = _scrub(audio_codec)
    out["pix_fmt"] = _scrub(pix_fmt)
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

        if not allow_silent and isinstance(max_vol, (int, float)) \
                and not isinstance(max_vol, bool) \
                and math.isfinite(max_vol) and max_vol < -40.0:
            msg = "loudness bahut kam hai (max_volume < -40dB)"
            if msg not in out["problems"]:
                out["problems"].append(msg)
        if not allow_silent and isinstance(mean_vol, (int, float)) \
                and not isinstance(mean_vol, bool) \
                and math.isfinite(mean_vol) and \
                mean_vol < _MIN_MEAN_VOLUME_DB:
            msg = (f"loudness mean bahut kam hai (mean_volume < "
                   f"{_MIN_MEAN_VOLUME_DB:g}dB)")
            if msg not in out["problems"]:
                out["problems"].append(msg)

    if len(out["problems"]) > _MAX_PROBLEMS:
        out["problems"] = out["problems"][:_MAX_PROBLEMS] + \
            ["... aur zyada problems hain"]

    out["ok"] = not out["problems"]
    return out


def probe_audio(path, min_duration=5, max_duration=600):
    out = {"path": _scrub(path), "ok": False, "problems": [], "duration": 0,
           "audio_codec": "", "sample_rate": 0, "bytes": 0,
           "max_volume_db": None, "mean_volume_db": None}
    if not _is_nonempty_str(path):
        out["problems"].append("path non-empty string nahi hai")
        return out
    if os.path.islink(path):
        out["problems"].append("symlink nahi chahiye")
        return out
    if _is_hardlink(path):
        out["problems"].append("hardlink nahi chahiye")
        return out
    if not os.path.isfile(path) or os.path.isdir(path) or os.path.islink(path):
        out["problems"].append("regular file nahi hai")
        return out
    try:
        size = os.path.getsize(path)
    except Exception:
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

    format_name = fmt.get("format_name") if fmt else None
    if not isinstance(format_name, str):
        out["problems"].append("format_name nahi hai")
        format_tokens = []
    else:
        format_tokens = [
            t.strip().lower() for t in format_name.split(",") if t.strip()]
        if not format_tokens or not all(
                t in _AUDIO_FORMAT_TOKENS for t in format_tokens):
            out["problems"].append(
                f"audio format {_safe_repr(format_name)} allowed nahi hai")

    streams = data.get("streams")
    if not isinstance(streams, list):
        out["problems"].append("streams list nahi hai")
        streams = []
    elif len(streams) > _MAX_STREAMS:
        out["problems"].append(
            f"streams {len(streams)} hain, max {_MAX_STREAMS} chahiye")
        streams = streams[:_MAX_STREAMS]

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
            out["problems"].append(f"unknown stream type: {_safe_repr(ctype)}")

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
            out["audio_codec"] = _scrub(a_codec)
            if a_codec not in _FALLBACK_CODECS:
                out["problems"].append(
                    f"audio codec {_safe_repr(a_codec)} ajeeb hai")
            if format_tokens and a_codec in _AUDIO_CODEC_CONTAINER_OK:
                if not any(t in _AUDIO_CODEC_CONTAINER_OK[a_codec]
                           for t in format_tokens):
                    out["problems"].append(
                        f"audio codec {_safe_repr(a_codec)} container "
                        f"{_safe_repr(format_name)} se mel nahi khata")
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
                out["problems"].append(
                    "audio stream vs format duration mismatch >2s")
        if "start_time" in audio:
            st = _parse_finite_float(audio.get("start_time"))
            if st is None:
                out["problems"].append("audio start_time malformed")
            elif abs(st) > 1.0:
                out["problems"].append(
                    f"audio start_time {st} |start| > 1.0s")

    if not (p_min <= out["duration"] <= p_max):
        out["problems"].append(
            f"duration {out['duration']}s hai, "
            f"{p_min}-{p_max}s chahiye")

    if not out["problems"]:
        max_vol, mean_vol = _run_volumedetect(path, out["problems"])
        out["max_volume_db"] = max_vol
        out["mean_volume_db"] = mean_vol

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

    if len(out["problems"]) > _MAX_PROBLEMS:
        out["problems"] = out["problems"][:_MAX_PROBLEMS] + \
            ["... aur zyada problems hain"]

    out["ok"] = not out["problems"]
    return out


def probe_decision(summary, event="schedule"):
    """A17: MP4 probe skip/pass ek niyam, nightly gate se mel.
    "quota" shabd error mein hona skip nahi hai — asal
    WAITING_FOR_FREE_QUOTA status / reason_code QUOTA_WAIT hi
    skip hai, woh bhi done job na ho tab. Wapas (skip, wajah)."""
    if not isinstance(summary, dict):
        return False, "summary nahi — probe fail"
    jobs = [j for j in summary.get("generation_jobs") or []
            if isinstance(j, dict)]
    done = [j for j in jobs if j.get("generation_status")
            in ("done", "rendered")]
    gate = summary.get("gate") or {}
    if done and gate.get("mp4_required"):
        return False, "done MP4 lazmi hai — probe chalega"
    if done:
        return True, "gate: MP4 lazmi nahi (photo-only)"
    quota = [j for j in jobs
             if "WAITING_FOR_FREE_QUOTA" in str(
                 j.get("generation_status") or "")
             or "WAITING_FOR_FREE_QUOTA" in str(
                 j.get("song_wait_status") or "")
             or j.get("reason_code") == "QUOTA_WAIT"]
    if quota:
        return True, "quota wait, done nahi — probe skip"
    if gate.get("verdict") in ("waiting", "pass") and \
            not gate.get("mp4_required"):
        return True, "gate waiting/pass, MP4 lazmi nahi"
    waiting = [j for j in jobs
               if str(j.get("generation_status") or "")
               .lower().startswith("waiting")
               or j.get("song_wait_status")]
    if waiting:
        return True, "job waiting hai — probe skip"
    if event != "workflow_dispatch":
        return True, "schedule, done nahi — probe skip"
    return False, "dispatch par saboot nahi — probe fail"



def _carried_job_remote_mp4_proof_ok(job):
    """Carry-forward done job ka MP4/MP3 remote saboot — fresh
    runner par local file na hone par yahi ek valid proof hai.
    Naye render (carried_forward not True) ke liye local file lazmi.
    Shartein: carried_forward True + remote_verified True +
    package_ready True + approval_pending True (ya dict pending
    probe_ok/remote_verified/package_ready) + https media_url.
    Song par teeno song_outputs (teaser/long/mp3) uploaded +
    remote_verified + https (ace_apply.remote_song_proof_ok)."""
    if not isinstance(job, dict):
        return False
    if job.get("carried_forward") is not True:
        return False
    if job.get("remote_verified") is not True:
        return False
    if job.get("package_ready") is not True:
        return False
    ap = job.get("approval_pending")
    ap_ok = ap is True or (
        isinstance(ap, dict) and ap.get("status") == "pending"
        and ap.get("probe_ok") is True
        and ap.get("remote_verified") is True
        and ap.get("package_ready") is True)
    if not ap_ok:
        return False
    kind = str(job.get("kind") or job.get("reel_kind") or "").lower()
    if (kind in ("song", "song_reel", "song_master")
            or isinstance(job.get("song_outputs"), dict)):
        try:
            from ace_apply import remote_song_proof_ok
        except ImportError:
            from pipeline.ace_apply import remote_song_proof_ok
        if not remote_song_proof_ok(job):
            return False
        url = str(job.get("media_url") or "")
        return (not url) or url.startswith("https://")
    return str(job.get("media_url") or "").startswith("https://")


def probe_remote_or_local(summary, local_mp4=None, local_mp3=None):
    """(ok, wajah) — fresh runner par MP4 probe ka ek sach.
    - local MP4 mile aur (song ho toh) local MP3 mile: pass.
    - local MP4 na mile: har done job ka carry-forward remote
      proof (uploaded+verified https) ho toh pass; naya render
      (carried_forward not True) bina local MP4/MP3 fail.
    - koi done job nahi: fail (workflow wrapper probe_decision
      skip/pass/fail tay karega, jaisa pehle tha)."""
    if not isinstance(summary, dict):
        return False, "summary nahi — MP4 probe fail"
    jobs = [j for j in summary.get("generation_jobs") or []
            if isinstance(j, dict)]
    done = [j for j in jobs if str(j.get("generation_status") or "")
            .strip().lower() in ("done", "rendered")]
    if not done:
        return False, "koi done job nahi — local MP4 probe wrapper tay karega"
    mp4s = [p for p in (local_mp4 or []) if p]
    mp3s = [p for p in (local_mp3 or []) if p]
    bad = []
    for j in done:
        jid = str(j.get("id") or "?")
        carried = j.get("carried_forward") is True
        if carried:
            if not _carried_job_remote_mp4_proof_ok(j):
                bad.append(f"{jid}: carry-forward remote proof adhoora")
            continue
        if not mp4s:
            bad.append(f"{jid}: naya render hai par local MP4 nahi")
            continue
        kind = str(j.get("kind") or j.get("reel_kind") or "").lower()
        if (kind in ("song", "song_reel", "song_master")
                or isinstance(j.get("song_outputs"), dict)) and not mp3s:
            bad.append(f"{jid}: song naya render hai par local MP3 nahi")
    if bad:
        return False, "; ".join(bad)[:1500]
    if mp4s:
        return True, "local MP4 + MP3 proof ok"
    return True, "carry-forward remote proof ok (uploaded+verified https)"


if __name__ == "__main__":
    import glob
    paths = sys.argv[1:] or sorted(
        glob.glob("output/generation/**/*.mp4", recursive=True))
    if not paths:
        # Run #97 jad: fresh runner par carry-forward READY items ka
        # local MP4 nahi hota — uploaded+verified https remote proof
        # hai toh probe pass (warna har run laal hota tha). Naya
        # render (carried_forward not True) ke liye local MP4 (aur
        # song par MP3) lazmi hai.
        _sp = os.environ.get("NIGHTLY_SUMMARY_PATH") or "nightly-summary.json"
        _sum = None
        if os.path.isfile(_sp):
            try:
                with open(_sp, encoding="utf-8") as _fh:
                    _sum = json.load(_fh)
            except Exception:
                _sum = None
        _ok_remote, _why_remote = probe_remote_or_local(_sum)
        if _ok_remote:
            print("MP4 probe OK (" + _why_remote + ")")
            raise SystemExit(0)
        # Run #89 jad (run #87): yahan ::error:: mat do — nightly.yml
        # ka wrapper probe_decision se skip/pass/fail tay karke sahi
        # level warning/error deta hai. Pehle MP4 probe skip hone par
        # bhi jhootha "generation fail" error annotation aa jata tha.
        print("MP4 probe: koi MP4 file nahi mili — gate wrapper "
              "skip/pass/fail tay karega (" + _why_remote + ")")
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

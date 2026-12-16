# Mercury — media-probe hardening draft (15 Dec 2026, naya cycle draft 3/10)

Gap: `pipeline/media_probe.py` par dedicated semantic hardening pehle nahi tha (sirf output-proof draft tha, batch19 mein jud gaya). Asal pipeline apply **nahi** kiya. Ab **3 unapplied draft** hain (2 pehle posting + supabase-sync + ye); 10 wala limit nahi aaya, repeat gap nahi — agla gap jaari reh sakta hai.

## Probe se sabit chook (asal code, offline mock seam)
- Secret/bidi echo: `format_name="gsk_...\u202eevil"` aur secret+bidi `codec_type` problems mein verbatim; codec/profile/pix_fmt bhi bina scrub echo.
- fps fallback toota: `avg_frame_rate="0/0"` + sahi `r_frame_rate="30/1"` par bhi FAIL.
- `probe_audio` container jaanch nahi: `format_name="matroska,webm"` + aac `ok=True` pass.
- Hardlink (`st_nlink>1`) accept — symlink band tha, hardlink bypass khula.
- `_run_ffprobe`/`_run_volumedetect` subprocess bina `env=` — poora parent env (GitHub Secrets sahit) child ko; stdout/stderr PIPE bina cap.
- Streams list bina cap; `validate_audio_signal` mein size cap nahi, absurd `min_max_volume_db` param khula.

## Mercury
low, max 65536, ek call, kul **56,893 token** (prompt 8,646 + completion 48,247, reasoning 31,299), finish=stop, output 65,002 chars. Poora hardened module + poora test file diya, signature barkarar.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Naya test **25/25 PASS** (ek ResourceWarning `_run_capped` test mein unclosed file — apply lane band kare).
- Maujooda `test_media_probe_output_proof_15dec` overlay par **19/19 PASS**.
- Muse probe dobara: base reel pass, format echo `[REDACTED]evil`, fps fallback pass, webm audio fail, asal mp3/wav/ogg/flac/m4a-aac container sab pass, hardlink refuse, Devanagari scrub barkarar.

## Behaviour / apply note
- Bahari string problems/out mein scrub+cap; `out["path"]` bhi scrubbed hai — apply lane jaanche ki koi caller result path se file na kholta ho (spaces collapse ho sakte hain).
- `probe_audio` container allowlist + codec-container mel; asal ACE/Kaggle MP3/WAV pass hona chahiye, exotic combo NOT VERIFIED.
- Subprocess minimal env (PATH/SystemRoot/TEMP/HOME) + output cap (ffprobe 4MB, stderr 256KB) fail-closed; streams cap 16, problems cap 50.
- `validate_audio_signal` 100MB cap + param range [-80,0] dB.

## NOT VERIFIED
Windows `st_nlink`/minimal-env vyavhaar, asal ffprobe/ffmpeg badi metadata par cap, codec-container matrix asal corpus par, threshold calibration. Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

---

## Gap summary

| # | Gap | Root cause | Fix |
|---|-----|-----------|-----|
| 1 | Secret/bidi echo | External strings (`format_name`, `codec_type`, `codec_name`, `pix_fmt`, `profile`, etc.) go verbatim into `problems`/`out` | `_scrub()` — redact secret patterns, strip bidi/zero-width/control chars, cap length 200 |
| 2 | fps fallback broken | `_parse_fps` uses `avg or fallback` — `"0/0"` is truthy so fallback never tried | Try `avg` first, if invalid/zero → try `r_frame_rate`; both invalid → fail |
| 3 | `probe_audio` no container check | `format_name="matroska,webm"` + aac passes | Audio container allowlist (`mp3`, MP4 family, `ogg`, `flac`, `wav`) + codec-container compatibility map |
| 4 | Hardlink bypass | Only `os.path.islink()` checked; `st_nlink>1` accepted | `_is_hardlink()` in `probe_media`, `probe_audio`, `validate_audio_signal` |
| 5 | Subprocess env leak | `subprocess.run` without `env=` → full parent env (GitHub Secrets) leaks to child | `_minimal_env()` whitelist: PATH, SystemRoot/windir, TEMP/TMP, HOME/USERPROFILE |
| 6 | Unbounded output | `stdout=PIPE` / `stderr=PIPE` reads all into memory | `_run_capped()` — thread-based capped reader; ffprobe JSON cap 4MB, ffmpeg stderr cap 256KB; cap exceeded → fail-closed |
| 7 | Streams list unbounded | `for idx, s in enumerate(streams)` iterates all | `_MAX_STREAMS = 16`; more → fail-closed |
| 8 | `validate_audio_signal` no size cap / absurd param | No file size check; `min_max_volume_db=-1000` passes silent audio | 100MB cap (same as `probe_audio`); param range `[-80, 0]` dB enforced |

Additional gaps found while reading code:

| # | Gap | Fix |
|---|-----|-----|
| 9 | `out["path"]` echoes raw path (could contain secret) | `_scrub(path)` in output dict |
| 10 | Problems list unbounded (many streams × many checks) | `_MAX_PROBLEMS = 50` cap |
| 11 | `_run_ffprobe` returns generic "fail hua" on timeout — no distinction | Timeout → specific "timeout hua" message |

---

## Hardened module

```python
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
_FALLBACK_CODECS = ("mp3", "aac", "opus", "vorbis", "flac", "pcm_s16le")

# Hardened constants
_ALLOWED_FORMAT_TOKENS = {"mp4", "mov", "m4a", "3gp", "3g2", "mj2"}
_ALLOWED_H264_PROFILES = {"baseline", "main", "high", "constrained baseline"}
_MAX_H264_LEVEL = 51  # 5.1
_MIN_MEAN_VOLUME_DB = -50.0  # threshold for mean_volume, NOT VERIFIED

# --- Hardening constants ---
_MAX_FFPROBE_STDOUT_BYTES = 4 * 1024 * 1024  # 4MB
_MAX_FFMPEG_STDERR_BYTES = 256 * 1024  # 256KB tail cap
_MAX_STREAMS = 16
_MAX_STR_LEN = 200
_MAX_PROBLEMS = 50
_MIN_MAX_VOLUME_DB_RANGE = (-80.0, 0.0)

_SECRET_PATTERNS = (
    r"gsk_[A-Za-z0-9_\-]{4,}",
    r"ghp_[A-Za-z0-9_\-]{4,}",
    r"AIza[A-Za-z0-9_\-]{4,}",
    r"sk-[A-Za-z0-9_\-]{4,}",
    r"api_key[:=][^\s,;\"']{4,}",
    r"token[:=][^\s,;\"']{4,}",
    r"https?://[^/\s:@]+:[^/\s@]+@",
    r"(?:t\.me|telegram\.org)/[A-Za-z0-9_\-]{4,}",
)
_SECRET_RE = re.compile("|".join(_SECRET_PATTERNS), re.IGNORECASE)
_BIDI_CONTROL_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u061c]"
)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_AUDIO_FORMAT_TOKENS = {
    "mp3", "mov", "mp4", "m4a", "3gp", "3g2", "mj2",
    "ogg", "flac", "wav",
}
_AUDIO_CODEC_CONTAINER_OK = {
    "mp3": {"mp3", "mov", "mp4", "m4a"},
    "aac": {"mov", "mp4", "m4a", "3gp", "3g2", "mj2"},
    "opus": {"ogg", "mov", "mp4", "m4a"},
    "vorbis": {"ogg"},
    "flac": {"flac", "mov", "mp4", "m4a"},
    "pcm_s16le": {"wav", "mov", "mp4", "m4a"},
}


def _is_nonempty_str(path):
    return isinstance(path, str) and bool(path.strip())


def _scrub(value):
    """Scrub external string for safe echo.

    Redacts secret patterns, strips bidi/zero-width/control chars,
    collapses whitespace, caps length at _MAX_STR_LEN.
    Devanagari/Hindi text is preserved.
    """
    if not isinstance(value, str):
        return value
    s = value
    s = _SECRET_RE.sub("[REDACTED]", s)
    s = _BIDI_CONTROL_RE.sub("", s)
    s = _CTRL_RE.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > _MAX_STR_LEN:
        s = s[:_MAX_STR_LEN] + "..."
    return s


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

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_minimal_env(),
        )
    except Exception:
        return None, b"", b"", False, False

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
            pass

    t_out = threading.Thread(
        target=_read, args=(proc.stdout, stdout_buf, stdout_capped, max_stdout))
    t_err = threading.Thread(
        target=_read, args=(proc.stderr, stderr_buf, stderr_capped, max_stderr))
    t_out.daemon = True
    t_err.daemon = True
    t_out.start()
    t_err.start()

    try:
        returncode = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        return None, bytes(stdout_buf), bytes(stderr_buf), True, True
    except Exception:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        return None, bytes(stdout_buf), bytes(stderr_buf), True, True

    t_out.join(timeout=10)
    t_err.join(timeout=10)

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
                max_duration=180):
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


if __name__ == "__main__":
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

---

## Tests

```python
#!/usr/bin/env python3
"""Tests for media_probe hardening (15 Dec).

Offline, network-zero. Mocks _run_ffprobe / _run_volumedetect /
_run_capped / subprocess.Popen at the media_probe module level.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import media_probe


def _valid_reel_data():
    return {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration": "10.0",
        },
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "pix_fmt": "yuv420p",
                "width": 1080,
                "height": 1920,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "profile": "High",
                "level": 40,
                "nb_frames": "300",
                "start_time": "0.0",
                "duration": "10.0",
                "disposition": {"attached_pic": 0},
                "tags": {},
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "10.0",
            },
        ],
    }


def _valid_audio_data():
    return {
        "format": {
            "format_name": "mp3",
            "duration": "60.0",
        },
        "streams": [
            {
                "codec_type": "audio",
                "codec_name": "mp3",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "60.0",
            }
        ],
    }


class TestSecretBidiEcho(unittest.TestCase):
    """Gap 1: secret/bidi strings must not appear verbatim in output."""

    def _make_tmp_file(self, suffix=".mp4"):
        f = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        f.write(b"x" * 20000)
        f.close()
        return f.name

    def test_secret_in_format_name_scrubbed(self):
        secret = "gsk_FAKEabcdef123456"
        bidi = "\u202e"
        data = _valid_reel_data()
        data["format"]["format_name"] = f"mov,mp4,{secret}{bidi}"
        path = self._make_tmp_file()
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_media(path)
            all_text = json.dumps(result)
            self.assertNotIn(secret, all_text)
            self.assertNotIn(bidi, all_text)
            self.assertIn("[REDACTED]", all_text)
        finally:
            os.unlink(path)

    def test_secret_in_codec_type_scrubbed(self):
        secret = "ghp_FAKExyz789012"
        bidi = "\u202e"
        data = _valid_reel_data()
        data["streams"][0]["codec_type"] = f"{secret}{bidi}"
        path = self._make_tmp_file()
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_media(path)
            all_text = json.dumps(result)
            self.assertNotIn(secret, all_text)
            self.assertNotIn(bidi, all_text)
        finally:
            os.unlink(path)

    def test_audio_codec_secret_scrubbed(self):
        secret = "sk-FAKEabcdef123456"
        data = _valid_audio_data()
        data["streams"][0]["codec_name"] = secret
        path = self._make_tmp_file(suffix=".mp3")
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            all_text = json.dumps(result)
            self.assertNotIn(secret, all_text)
        finally:
            os.unlink(path)


class TestFpsFallback(unittest.TestCase):
    """Gap 2: avg_frame_rate=0/0 should fall back to r_frame_rate."""

    def test_avg_zero_falls_back_to_r_rate(self):
        data = _valid_reel_data()
        data["streams"][0]["avg_frame_rate"] = "0/0"
        data["streams"][0]["r_frame_rate"] = "30/1"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_media(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["fps"], 30.0)
        finally:
            os.unlink(path)

    def test_both_invalid_fails(self):
        data = _valid_reel_data()
        data["streams"][0]["avg_frame_rate"] = "0/0"
        data["streams"][0]["r_frame_rate"] = "0/0"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_media(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("fps" in p for p in result["problems"]))
        finally:
            os.unlink(path)


class TestAudioContainerCheck(unittest.TestCase):
    """Gap 3: probe_audio must reject non-allowlist containers."""

    def test_matroska_webm_rejected(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "matroska,webm"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".webm").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("format" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_aac_in_mp3_container_rejected(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "mp3"
        data["streams"][0]["codec_name"] = "aac"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("mel nahi" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_valid_mp3_passes(self):
        data = _valid_audio_data()
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
        finally:
            os.unlink(path)


class TestHardlinkRejected(unittest.TestCase):
    """Gap 4: hardlinks must be refused."""

    @unittest.skipIf(sys.platform == "win32",
                      "hardlink st_nlink NOT VERIFIED on Windows")
    def test_hardlink_rejected_by_probe_media(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as f:
            f.write(b"x" * 20000)
            tmp_path = f.name
        hardlink_path = tmp_path + "_hardlink"
        try:
            os.link(tmp_path, hardlink_path)
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_reel_data(), [])):
                result = media_probe.probe_media(hardlink_path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("hardlink" in p for p in result["problems"]))
        finally:
            os.unlink(tmp_path)
            if os.path.exists(hardlink_path):
                os.unlink(hardlink_path)

    @unittest.skipIf(sys.platform == "win32",
                      "hardlink st_nlink NOT VERIFIED on Windows")
    def test_hardlink_rejected_by_probe_audio(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
            f.write(b"x" * 20000)
            tmp_path = f.name
        hardlink_path = tmp_path + "_hardlink"
        try:
            os.link(tmp_path, hardlink_path)
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_audio_data(), [])):
                result = media_probe.probe_audio(hardlink_path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("hardlink" in p for p in result["problems"]))
        finally:
            os.unlink(tmp_path)
            if os.path.exists(hardlink_path):
                os.unlink(hardlink_path)

    @unittest.skipIf(sys.platform == "win32",
                      "hardlink st_nlink NOT VERIFIED on Windows")
    def test_hardlink_rejected_by_validate_audio_signal(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
            f.write(b"x" * 20000)
            tmp_path = f.name
        hardlink_path = tmp_path + "_hardlink"
        try:
            os.link(tmp_path, hardlink_path)
            result = media_probe.validate_audio_signal(hardlink_path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("hardlink" in p for p in result["problems"]))
        finally:
            os.unlink(tmp_path)
            if os.path.exists(hardlink_path):
                os.unlink(hardlink_path)


class TestSubprocessEnvMinimal(unittest.TestCase):
    """Gap 5: child processes must not inherit secret env vars."""

    def test_ffprobe_env_has_no_secrets(self):
        captured_env = {}

        def fake_popen(cmd, **kwargs):
            captured_env.clear()
            captured_env.update(kwargs.get("env", {}))
            proc = MagicMock()
            proc.stdout = io.BytesIO(b"{}")
            proc.stderr = io.BytesIO(b"")
            proc.wait.return_value = 0
            return proc

        with patch.object(media_probe.subprocess, "Popen",
                          side_effect=fake_popen):
            media_probe._run_ffprobe("/tmp/test.mp4")

        self.assertGreater(len(captured_env), 0)
        for key in captured_env:
            lower = key.lower()
            for bad in ("secret", "token", "password", "credential",
                        "auth", "api", "key"):
                self.assertNotIn(bad, lower, f"env var {key} leaks")

    def test_volumedetect_env_has_no_secrets(self):
        captured_env = {}

        def fake_popen(cmd, **kwargs):
            captured_env.clear()
            captured_env.update(kwargs.get("env", {}))
            proc = MagicMock()
            proc.stdout = io.BytesIO(b"")
            proc.stderr = io.BytesIO(
                b"[Parsed_volumedetect_0 @ 0x1234] max_volume: -20.0 dB\n"
                b"[Parsed_volumedetect_0 @ 0x1234] mean_volume: -25.0 dB\n")
            proc.wait.return_value = 0
            return proc

        with patch.object(media_probe.subprocess, "Popen",
                          side_effect=fake_popen):
            problems = []
            media_probe._run_volumedetect("/tmp/test.mp3", problems)

        self.assertGreater(len(captured_env), 0)
        for key in captured_env:
            lower = key.lower()
            for bad in ("secret", "token", "password", "credential",
                        "auth", "api", "key"):
                self.assertNotIn(bad, lower, f"env var {key} leaks")


class TestOutputCaps(unittest.TestCase):
    """Gap 6: unbounded subprocess output must be capped."""

    def test_run_capped_stdout_cap(self):
        code = "print('x' * 100000)"
        returncode, stdout, stderr, out_capped, err_capped = \
            media_probe._run_capped(
                [sys.executable, "-c", code],
                timeout=10,
                max_stdout=1024,
                max_stderr=1024,
            )
        self.assertTrue(out_capped)
        self.assertLessEqual(len(stdout), 4096)

    def test_ffprobe_output_cap_fails_closed(self):
        with patch.object(media_probe, "_run_capped",
                          return_value=(0, b"x" * 5000000, b"",
                                        True, False)):
            data, problems = media_probe._run_ffprobe("/tmp/test.mp4")
        self.assertIsNone(data)
        self.assertTrue(any("bahut badi" in p for p in problems))

    def test_volumedetect_stderr_cap_fails_closed(self):
        with patch.object(media_probe, "_run_capped",
                          return_value=(0, b"", b"x" * 500000,
                                        False, True)):
            problems = []
            max_vol, mean_vol = media_probe._run_volumedetect(
                "/tmp/test.mp3", problems)
        self.assertIsNone(max_vol)
        self.assertIsNone(mean_vol)
        self.assertTrue(any("bahut badi" in p for p in problems))

    def test_ffprobe_timeout_fails_closed(self):
        with patch.object(media_probe, "_run_capped",
                          return_value=(None, b"", b"", True, True)):
            data, problems = media_probe._run_ffprobe("/tmp/test.mp4")
        self.assertIsNone(data)
        self.assertTrue(any("timeout" in p for p in problems))


class TestStreamsCap(unittest.TestCase):
    """Gap 7: >16 streams must fail closed."""

    def test_many_streams_fail(self):
        data = _valid_reel_data()
        # Add 20 extra audio streams
        for i in range(20):
            data["streams"].append({
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "10.0",
            })
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_media(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("streams" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_many_streams_fail_audio(self):
        data = _valid_audio_data()
        for i in range(20):
            data["streams"].append({
                "codec_type": "audio",
                "codec_name": "mp3",
                "sample_rate": "44100",
                "channels": 2,
                "start_time": "0.0",
                "duration": "60.0",
            })
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                result = media_probe.probe_audio(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("streams" in p for p in result["problems"]))
        finally:
            os.unlink(path)


class TestValidateAudioSignalSizeCap(unittest.TestCase):
    """Gap 8: validate_audio_signal must enforce file size caps."""

    def test_oversize_file_rejected(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe.os.path, "getsize",
                              return_value=200 * 1024 * 1024):
                result = media_probe.validate_audio_signal(path)
            self.assertFalse(result["ok"])
            self.assertTrue(any("badi" in p for p in result["problems"]))
        finally:
            os.unlink(path)

    def test_absurd_param_rejected(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            result = media_probe.validate_audio_signal(path, min_max_volume_db=-1000)
            self.assertFalse(result["ok"])
            self.assertTrue(any("range" in p for p in result["problems"]))
            result2 = media_probe.validate_audio_signal(path, min_max_volume_db=100)
            self.assertFalse(result2["ok"])
        finally:
            os.unlink(path)

    def test_valid_audio_passes(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_volumedetect",
                              return_value=(-20.0, -25.0)):
                result = media_probe.validate_audio_signal(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
        finally:
            os.unlink(path)


class TestValidMediaPasses(unittest.TestCase):
    """Real valid reel must pass."""

    def test_valid_reel_passes(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_reel_data(), [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_media(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["width"], 1080)
            self.assertEqual(result["height"], 1920)
            self.assertEqual(result["video_codec"], "h264")
            self.assertEqual(result["audio_codec"], "aac")
            self.assertEqual(result["fps"], 30.0)
        finally:
            os.unlink(path)


class TestValidAudioPasses(unittest.TestCase):
    """Real valid audio must pass."""

    def test_valid_mp3_passes(self):
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(_valid_audio_data(), [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["audio_codec"], "mp3")
            self.assertEqual(result["sample_rate"], 44100)
        finally:
            os.unlink(path)

    def test_valid_m4a_aac_passes(self):
        data = _valid_audio_data()
        data["format"]["format_name"] = "mov,mp4,m4a,3gp,3g2,mj2"
        data["streams"][0]["codec_name"] = "aac"
        path = tempfile.NamedTemporaryFile(delete=False, suffix=".m4a").name
        with open(path, "wb") as f:
            f.write(b"x" * 20000)
        try:
            with patch.object(media_probe, "_run_ffprobe",
                              return_value=(data, [])):
                with patch.object(media_probe, "_run_volumedetect",
                                  return_value=(-20.0, -25.0)):
                    result = media_probe.probe_audio(path)
            self.assertTrue(result["ok"], f"problems: {result['problems']}")
            self.assertEqual(result["audio_codec"], "aac")
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
```

---

## Behaviour changes / apply notes

| Area | Change | Impact |
|------|--------|--------|
| `_scrub()` (new) | All external strings echoed in `problems`/`out` are scrubbed: secret patterns redacted, bidi/zero-width/control chars removed, length capped at 200, whitespace collapsed | Output no longer leaks secrets or contains invisible control chars. Devanagari/Hindi text preserved |
| `_parse_fps()` | `avg_frame_rate="0/0"` now falls back to `r_frame_rate`. Both invalid → fail | Files with `avg_frame_rate=0/0` but valid `r_frame_rate` now pass (previously failed) |
| `probe_audio()` | Added container allowlist (`mp3`, MP4 family, `ogg`, `flac`, `wav`) + codec-container compatibility map | `matroska,webm` + aac now fails. Real MP3/WAV/m4a-aac pass |
| `_is_hardlink()` (new) | `st_nlink > 1` → refuse in `probe_media`, `probe_audio`, `validate_audio_signal` | Hardlink bypass closed. Windows `st_nlink` semantics NOT VERIFIED |
| `_minimal_env()` (new) | Subprocess children get only PATH, SystemRoot/windir, TEMP/TMP, HOME/USERPROFILE | GitHub Secrets and other parent env vars no longer leak to ffprobe/ffmpeg |
| `_run_capped()` (new) | Thread-based capped reader: ffprobe JSON 4MB, ffmpeg stderr 256KB, stdout 1MB. Cap exceeded → fail-closed. Timeout preserved | No more unbounded memory consumption from malicious metadata |
| `_MAX_STREAMS = 16` | Streams list capped; more → fail-closed | No more parsing thousands of stream entries |
| `validate_audio_signal()` | Added 100MB file size cap + `min_max_volume_db` range check `[-80, 0]` dB | Oversize files and absurd params rejected |
| `_MAX_PROBLEMS = 50` | Problems list capped | Output stays bounded |
| `out["path"]` | Scrubbbed via `_scrub()` | Path strings in output are safe |

**Apply notes:**

- No public function signatures changed. `probe_media`, `probe_audio`, `validate_audio_signal`, `_run_volumedetect`, `_run_ffprobe`, `_parse_probe` all keep exact signatures/return shapes.
- `_run_capped` is new internal helper; `_run_volumedetect` and `_run_ffprobe` now use it instead of `subprocess.run`.
- `_minimal_env` is new internal helper; used by `_run_capped` only.
- The `__main__` block is unchanged.
- No new imports beyond stdlib (`threading` is imported inside `_run_capped`).
- No network calls, no new dependencies.

---

## NOT VERIFIED

| Item | Status |
|------|--------|
| Windows `st_nlink` behavior for hardlinks | NOT VERIFIED — `_is_hardlink` will check `st_nlink > 1` on Windows, but Windows may not populate `st_nlink` correctly. Hardlink detection on Windows may silently fail |
| Codec-container compatibility matrix (`_AUDIO_CODEC_CONTAINER_OK`) | NOT VERIFIED against exhaustive real-world corpus. The map allows common combos (mp3→mp3, aac→MP4 family, opus→ogg, flac→flac, pcm_s16le→wav). Exotic-but-valid combos (e.g., mp3 in MP4, opus in MP4) are allowed; aac in mp3 container is rejected. Real ACE/Kaggle MP3/WAV and m4a/aac files are expected to pass |
| `_MIN_MEAN_VOLUME_DB = -50.0` | NOT VERIFIED — threshold for `mean_volume` is heuristic; real-world loudness distributions may need tuning |
| `_MAX_FFPROBE_STDOUT_BYTES = 4MB` | NOT VERIFIED against all real ffprobe outputs. Legitimate files with huge metadata (many tags, cover art) could exceed 4MB and fail. If this causes false rejections, raise the cap |
| `_MAX_STREAMS = 16` | NOT VERIFIED against all real files. Some legitimate files (e.g., multi-language audio tracks) may have >16 streams. If so, raise the cap |
| `min_max_volume_db` range `[-80, 0]` | NOT VERIFIED against all caller use cases. If a caller legitimately needs a threshold below -80 dB, this range will reject it |
| `_run_capped` thread-based reader | NOT VERIFIED under extreme conditions (e.g., process writing >1GB in <1s). The drain loop runs until pipe closes or process is killed by timeout. On very slow filesystems, thread join may take up to 10s |
| `_minimal_env` whitelist | NOT VERIFIED — some ffprobe/ffmpeg builds may need additional env vars (e.g., `LD_LIBRARY_PATH`, `DYLD_LIBRARY_PATH`, `XDG_CACHE_HOME`) to function correctly. If ffprobe fails in production with "ffprobe fail hua (generic)", check whether an env var is missing |
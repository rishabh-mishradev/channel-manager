"""Channel format niyam + asal reel banane wale template (ffmpeg).

SnapBakchod = har line ki ekdum real-life photo — asal ladka/ladki,
janwar, ped-paudhe, car/bus, subject kuch bhi ho (painting/anime/
cartoon BAN, Rishabh 14 Dec pakka). RamTech = asal software demo.
FrameWala = variety styles (2D/lyric/pencil/portrait/wedding/
haldi/grade/VN/before-after), har reel unique. Fake demo BAN.
"""
import math
import os
import re
import subprocess
import sys
import types
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import banned_style_in

_REAL_BAN = ["painting", "painterly", "anime", "cartoon",
             "illustration", "cgi", "digital_art", "stock_photo"]
FORMAT_RULES = {
    "snap": {"allowed": ["photo_realistic", "real_life_photo", "comedy",
                         "shayari", "song", "ken_burns", "real_photo",
                         "animation_2d", "two_character", "typography",
                         "shayari_photo", "song_video"],
             "banned": _REAL_BAN},
    "ramtech": {"allowed": ["screen_record", "ui_demo", "dashboard", "face",
                            "motion_graphics", "motion_graphics_explainer",
                            "broll_real", "real_broll", "live_demo",
                            "mockup_clip", "mini_mockup"],
                "banned": _REAL_BAN + ["ai_visual", "generic_slideshow"]},
    # FrameWala: sirf before-after bandish khatm (Rishabh brief) —
    # variety styles allowed, fake demo ab bhi BAN.
    "editing": {"allowed": ["before_after", "real_work", "settings_overlay",
                            "flash_cut", "raw_edited", "animation_2d",
                            "lyric_typography", "pencil_art", "portrait_edit",
                            "wedding_cinematic", "haldi_edit", "color_grade",
                            "vn_template"],
                "banned": ["fake_ai_demo", "ai_visual"]},
}

_FROZEN_RULES = types.MappingProxyType({
    ch: types.MappingProxyType({
        "allowed": tuple(rule["allowed"]),
        "banned": tuple(rule["banned"]),
    })
    for ch, rule in FORMAT_RULES.items()
})


def _normalise_format(fmt):
    norm = unicodedata.normalize("NFKC", fmt)
    norm = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", norm)
    norm = norm.lower()
    norm = re.sub(r"[_\-]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _ban_pattern(word):
    clean = re.sub(r"[\W_]+", "", word.lower())
    inner = r"[\s._\-]*".join(re.escape(c) for c in clean)
    return (
        r"(?i)(?<![A-Za-z0-9])"
        r"(?P<neg>(?:not|no|never)\s+)?"
        r"(?P<ban>" + inner + r")"
        r"(?![A-Za-z0-9])"
    )


def _genuine_ban_hit(norm, word):
    pat = re.compile(_ban_pattern(word))
    for m in pat.finditer(norm):
        if m.group("neg") is None:
            return True
    return False


def _negated_ban_hit(norm, word):
    pat = re.compile(_ban_pattern(word))
    for m in pat.finditer(norm):
        if m.group("neg") is not None:
            return True
    return False


def _only_negated_bans(norm, banned_words):
    any_neg = False
    for w in banned_words:
        if _negated_ban_hit(norm, w):
            any_neg = True
        if _genuine_ban_hit(norm, w):
            return False
    return any_neg


def _is_banned_format(norm, banned_words):
    if any(_genuine_ban_hit(norm, w) for w in banned_words):
        return True
    if banned_style_in(norm):
        return not _only_negated_bans(norm, banned_words)
    return False


def check_format(channel, fmt):
    """Exact naam hi nahi — 'painting style', 'Anime Visual',
    'cartoon_photo' jaise roop bhi pakde jayenge."""
    if not isinstance(channel, str) or channel not in _FROZEN_RULES:
        raise ValueError(
            f"channel galat: {channel} (chalega: {', '.join(_FROZEN_RULES)})"
        )

    if not isinstance(fmt, str):
        raise ValueError("format string hona chahiye")
    if not fmt.strip():
        raise ValueError("format khaali hai")
    if len(fmt) > 200:
        raise ValueError("format 200 chars se zyada lamba hai")

    rule = _FROZEN_RULES[channel]
    norm = _normalise_format(fmt)

    # Exact allowed naam (jaise snap comedy ka animation_2d) banned
    # substring jaanch se nahi rukega — allowed list hi sach hai.
    if norm in {_normalise_format(a) for a in rule["allowed"]}:
        return True
    if _is_banned_format(norm, rule["banned"]):
        raise ValueError(
            f"{channel} par '{fmt}' BAN hai — "
            f"chalega sirf: {', '.join(rule['allowed'])}; "
            "har photo ekdum real-life hogi"
        )

    allowed_normalized = {_normalise_format(a) for a in rule["allowed"]}
    if norm not in allowed_normalized:
        raise ValueError(
            f"{channel} par '{fmt}' allowed format nahi hai — "
            f"chalega sirf: {', '.join(rule['allowed'])}"
        )
    return True


def _validate_seconds(value, maximum, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} number hona chahiye")
    if not math.isfinite(value):
        raise ValueError(f"{label} finite hona chahiye")
    if not 0 < value <= maximum:
        raise ValueError(
            f"{label} 0 se bada aur {maximum} se chota/barabar hona chahiye"
        )


def _validate_media_path(path, label):
    if not isinstance(path, str):
        raise ValueError(f"{label} path string hona chahiye")
    if not path.strip():
        raise ValueError(f"{label} path khaali hai")
    if path.startswith("-"):
        raise ValueError(f"{label} path '-' se shuru nahi ho sakta")
    if "\x00" in path or "\n" in path or "\r" in path:
        raise ValueError(f"{label} path invalid hai")
    if os.path.islink(path):
        raise ValueError(f"{label} symlink nahi ho sakta")
    if not os.path.exists(path):
        raise ValueError(f"{label} file maujood nahi hai")
    if not os.path.isfile(path):
        raise ValueError(f"{label} regular file nahi hai")


def _validate_out_path(out, inputs):
    if not isinstance(out, str):
        raise ValueError("out_mp4 string hona chahiye")
    if not out.strip():
        raise ValueError("out_mp4 khaali hai")
    if out.startswith("-"):
        raise ValueError("out_mp4 '-' se shuru nahi ho sakta")
    if "\x00" in out or "\n" in out or "\r" in out:
        raise ValueError("out_mp4 path invalid hai")
    if not out.lower().endswith(".mp4"):
        raise ValueError("out_mp4 ka suffix .mp4 hona chahiye")

    parent = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(parent):
        raise ValueError("output folder maujood nahi hai")
    if os.path.islink(out):
        raise ValueError("out_mp4 symlink nahi ho sakta")

    abs_out = os.path.abspath(out)
    for inp in inputs:
        if abs_out == os.path.abspath(inp):
            raise ValueError("out_mp4 input ke barabar nahi ho sakta")


def _run(cmd, timeout=600):
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True,
                       timeout=timeout)
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired):
        raise ValueError("ffmpeg command fail hua") from None


def editing_before_after(before_img, after_img, out_mp4, seconds=6, label=True):
    """Raw + edited photo -> split-screen reel (1080x1920).
    Slider ki jagah pakka aadha-aadha split + upar label strip."""
    check_format("editing", "before_after")
    _validate_seconds(seconds, 600, "seconds")
    _validate_media_path(before_img, "before_img")
    _validate_media_path(after_img, "after_img")
    _validate_out_path(out_mp4, [before_img, after_img])

    vf = ("[0:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[left];"
          "[1:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[right];"
          "[left][right]hstack=inputs=2,pad=1080:1920:0:160:color=black,format=yuv420p")
    _run(["ffmpeg", "-nostdin", "-y", "-loop", "1", "-t", str(seconds), "-i", before_img,
          "-loop", "1", "-t", str(seconds), "-i", after_img,
          "-filter_complex", vf, "-r", "30", "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4


def ramtech_demo_reel(screenshots, out_mp4, seconds_each=3):
    """Asal software screenshot/screen-record frame -> demo reel.
    Painting yahan kabhi nahi — sirf asal UI."""
    check_format("ramtech", "ui_demo")

    if not isinstance(screenshots, (list, tuple)):
        raise ValueError("screenshots list/tuple hona chahiye")
    if not 1 <= len(screenshots) <= 60:
        raise ValueError("screenshots ki sankhya 1-60 honi chahiye")

    _validate_seconds(seconds_each, 60, "seconds_each")
    for idx, s in enumerate(screenshots):
        _validate_media_path(s, f"screenshot[{idx}]")
    _validate_out_path(out_mp4, list(screenshots))

    inputs, filters = [], []
    for i, s in enumerate(screenshots):
        inputs += ["-loop", "1", "-t", str(seconds_each), "-i", s]
        filters.append(f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                       f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x0b1020,"
                       f"setsar=1,fps=30[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(screenshots)))
    filters.append(f"{concat}concat=n={len(screenshots)}:v=1:a=0,format=yuv420p[out]")

    _run(["ffmpeg", "-nostdin", "-y", *inputs, "-filter_complex", ";".join(filters),
          "-map", "[out]", "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4

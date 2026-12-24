# Mercury Defect-4 gate draft — brand_bible.py + channel_formats.py (15 Dec 2026, 08:00 IST jaanch)

Dono poori file replacement draft. Asal pipeline mein apply abhi NAHI hua.
Probe: Muse ke 102 case asal copy par PASS (asal brand_bible.json clean, validate malformed par crash nahi, required-field type/blank, ratio str/bool/NaN/inf, extra channel, not-real-life/painting-allowed/chalega negation bypass band, load symlink/dir/oversize/bad-UTF8, channel_brand deep-copy, format exact-only + paint-ing/p-a-i-n-t-i-n-g/paint.ing/zero-width/fullwidth evasion BAN, facebook_live/comedyx substring bypass band, FORMAT_RULES tamper-proof + content asal jaisa, ffmpeg seconds/path/dash-input/out-symlink/screenshots-str guard). Asal ffmpeg se dono reel (before-after + ramtech demo) 1s bana kar bhi verify.
Mercury chook: pehla draft asal bible par fail (colors asal mein dict {bg,accent,text} hai, Muse ki spec ne list kaha tha); corrected round ke baad 102/102 PASS. Kul 31,582 token (27,386 + 4,196).
Agla gap: broll_mockup/clip_engine.

## brand_bible.py

```python
"""#12 Brand Bible — alag saaf JSON (brand_bible.json) ka loader/validator.

Ek hi sach teeno channel ke liye; prompt/growth/comment/thumbnail sab
yahi padhen, apni-apni copy na rakhen (duplicate sach = drift).
"""
import copy
import json
import math
import os
import re
import stat

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand_bible.json")
REQUIRED = ("name", "tone", "visual", "cta", "forbidden", "colors", "formats")
CHANNELS = ("snap", "ramtech", "editing")


def _is_nonblank_str(v):
    return isinstance(v, str) and bool(v.strip())


def _is_nonempty_string_list(v):
    return isinstance(v, list) and v and all(_is_nonblank_str(x) for x in v)


def _has_positive_phrase(text, phrase):
    pat = re.compile(
        r"(?i)(?<![\w-])(?P<neg>(?:not|no|never)\s+)?(?P<phrase>"
        + re.escape(phrase) + r")(?![\w-])"
    )
    for m in pat.finditer(text):
        if m.group("neg") is None:
            return True
    return False


def _has_genuine_ban(text, word):
    pat = re.compile(
        r"(?i)(?<![\w-])" + re.escape(word) +
        r"(?![\w-])(?!\s*(?:allowed|chalega)\b)"
    )
    return pat.search(text) is not None


def validate_bible(bible):
    errors = []
    if not isinstance(bible, dict):
        errors.append("bible JSON object nahi hai")
        return errors

    chans = bible.get("channels")
    if not isinstance(chans, dict):
        if chans is not None:
            errors.append("channels object nahi hai")
            return errors
        chans = {}

    for key in chans:
        if key not in CHANNELS:
            errors.append(f"channels mein anjaana channel: {key}")

    for ch in CHANNELS:
        if ch not in chans:
            errors.append(f"{ch} channel gayab")
            continue

        val = chans[ch]
        if not isinstance(val, dict):
            errors.append(f"{ch} channel object nahi hai")
            continue

        for k in REQUIRED:
            if k in ("name", "tone", "visual", "cta"):
                if not _is_nonblank_str(val.get(k)):
                    errors.append(f"{ch}.{k} khaali")
            elif k == "colors":
                c = val.get("colors")
                if (not isinstance(c, dict) or not c or
                        not all(_is_nonblank_str(kk) and _is_nonblank_str(vv)
                                for kk, vv in c.items()) or
                        not all(kk in c and _is_nonblank_str(c[kk])
                                for kk in ("bg", "accent", "text"))):
                    errors.append(f"{ch}.colors khaali")
            else:
                if not _is_nonempty_string_list(val.get(k)):
                    errors.append(f"{ch}.{k} khaali")

        if "human_target_ratio" in val:
            ratio = val["human_target_ratio"]
            if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
                errors.append(f"{ch}.human_target_ratio number hona chahiye")
            elif not math.isfinite(ratio):
                errors.append(f"{ch}.human_target_ratio finite hona chahiye")
            elif not 0 <= ratio <= 1:
                errors.append(f"{ch}.human_target_ratio 0-1 ke bahar")

    snap = chans.get("snap")
    if isinstance(snap, dict):
        snap_parts = []
        if isinstance(snap.get("visual"), str):
            snap_parts.append(snap["visual"])
        forbidden = snap.get("forbidden")
        if isinstance(forbidden, list):
            snap_parts.extend(x for x in forbidden if isinstance(x, str))
        snap_text = " ".join(snap_parts).lower()

        if not _has_positive_phrase(snap_text, "real-life"):
            errors.append("snap real-life photo niyam gayab")
        for banned in ("painting", "anime", "cartoon"):
            if not _has_genuine_ban(snap_text, banned):
                errors.append(f"snap {banned}-BAN niyam gayab")

    ramtech = chans.get("ramtech")
    if isinstance(ramtech, dict):
        ram_parts = []
        if isinstance(ramtech.get("visual"), str):
            ram_parts.append(ramtech["visual"])
        forbidden = ramtech.get("forbidden")
        if isinstance(forbidden, list):
            ram_parts.extend(x for x in forbidden if isinstance(x, str))
        ram_text = " ".join(ram_parts).lower()

        if not _has_genuine_ban(ram_text, "painting"):
            errors.append("ramtech painting-BAN niyam gayab")

    return errors


def load_bible(path=None):
    if path is None:
        path = _PATH

    if not isinstance(path, str) or not path.strip():
        raise ValueError("path galat hai")
    if os.path.islink(path):
        raise ValueError("path symlink nahi ho sakta")
    if not os.path.exists(path):
        raise ValueError("file maujood nahi hai")

    try:
        st = os.stat(path)
    except OSError:
        raise ValueError("file ko padh nahi sake") from None

    if not stat.S_ISREG(st.st_mode):
        raise ValueError("file regular nahi hai")
    if st.st_size > 1024 * 1024:
        raise ValueError("file size 1 MiB se zyada hai")

    try:
        with open(path, "r", encoding="utf-8") as f:
            bible = json.load(f)
    except UnicodeDecodeError:
        raise ValueError("file UTF-8 nahi hai") from None
    except json.JSONDecodeError:
        raise ValueError("JSON galat hai") from None
    except OSError:
        raise ValueError("file padh nahi sake") from None

    if not isinstance(bible, dict):
        raise ValueError("JSON top-level object nahi hai")

    errors = validate_bible(bible)
    if errors:
        raise ValueError("brand_bible.json galat: " + "; ".join(errors))
    return bible


def channel_brand(channel, bible=None):
    if not isinstance(channel, str) or channel not in CHANNELS:
        raise ValueError(
            f"channel galat: {channel} (chalega: {', '.join(CHANNELS)})"
        )

    if bible is not None:
        if not isinstance(bible, dict) or not isinstance(bible.get("channels"), dict):
            raise ValueError("bible galat hai")
    else:
        bible = load_bible()

    if channel not in bible["channels"]:
        raise ValueError(
            f"channel galat: {channel} (chalega: {', '.join(CHANNELS)})"
        )

    return copy.deepcopy(bible["channels"][channel])


if __name__ == "__main__":
    b = load_bible()
    print(json.dumps({k: v["name"] for k, v in b["channels"].items()},
                     ensure_ascii=False, indent=2))
```

## channel_formats.py

```python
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
```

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

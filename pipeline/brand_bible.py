# brand_bible.py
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
import unicodedata

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand_bible.json")
REQUIRED = ("name", "tone", "visual", "cta", "forbidden", "colors", "formats")
# Pehchan fields (30 Dec jad-fix): vishay/andaaz/hook/caption teeno
# channel ke alag — ek jaise hue toh validate fail, pehchan ghulegi nahi.
IDENTITY_FIELDS = ("vishay", "andaaz", "hook_tareeka", "caption_style")
CHANNELS = ("snap", "ramtech", "editing")

# Hard caps
MAX_STRING_LEN = 500
MAX_LIST_LEN = 50
MAX_LIST_ITEM_LEN = 200
MAX_DEPTH = 20

# Secret-like key tokens (whole segments only)
_SECRET_TOKENS = {"api", "key", "token", "password", "secret", "cookie", "credential", "auth"}

# Control / bidi characters (Unicode categories we reject, except ZWJ/ZWNJ)
_BAD_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn"}
_ALLOWED_CF = {0x200C, 0x200D}  # ZWNJ, ZWJ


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


def _check_string_caps(s, path, errors):
    """Validate string length, control chars, bidi."""
    if not isinstance(s, str):
        errors.append(f"{path} string hona chahiye")
        return
    if len(s) > MAX_STRING_LEN:
        errors.append(f"{path} length {MAX_STRING_LEN} se zyada hai")
    for ch in s:
        cat = unicodedata.category(ch)
        if cat in _BAD_CATEGORIES and ord(ch) not in _ALLOWED_CF:
            errors.append(f"{path} mein control/bidi character hai")
            break


def _normalize_token(s):
    return s.strip().lower()


def _check_list_caps(lst, path, errors):
    """Validate list length, item lengths, normalized duplicates."""
    if not isinstance(lst, list):
        errors.append(f"{path} list hona chahiye")
        return
    if len(lst) > MAX_LIST_LEN:
        errors.append(f"{path} mein {MAX_LIST_LEN} se zyada items hain")
    seen = set()
    for i, item in enumerate(lst):
        if not isinstance(item, str):
            errors.append(f"{path}[{i}] string hona chahiye")
            continue
        if len(item) > MAX_LIST_ITEM_LEN:
            errors.append(f"{path}[{i}] length {MAX_LIST_ITEM_LEN} se zyada hai")
        _check_string_caps(item, f"{path}[{i}]", errors)
        norm = _normalize_token(item)
        if norm in seen:
            errors.append(f"{path} mein duplicate item: {item!r}")
        seen.add(norm)


def _is_secret_key(key):
    """Return True if key contains a secret-like token (whole word)."""
    # Split on non-alphanumeric
    parts = re.split(r"[^A-Za-z0-9]+", key)
    for part in parts:
        if not part:
            continue
        # Split camelCase
        subparts = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", part).split()
        for sp in subparts:
            if sp.lower() in _SECRET_TOKENS:
                return True
    return False


def _check_secret_keys(obj, path, errors, depth=0):
    """Recursively reject secret-like keys anywhere."""
    if depth > MAX_DEPTH:
        errors.append(f"{path} recursion depth zyada hai")
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if _is_secret_key(k):
                errors.append(f"{path}.{k} secret-like key hai")
            _check_secret_keys(v, f"{path}.{k}", errors, depth + 1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_secret_keys(v, f"{path}[{i}]", errors, depth + 1)


def _check_hex_color(v, path, errors):
    if not isinstance(v, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
        errors.append(f"{path} #RRGGBB hex hona chahiye")


def _check_daily_cap(d, path, errors):
    if not isinstance(d, dict):
        errors.append(f"{path} dict hona chahiye")
        return
    allowed_platforms = {"instagram", "youtube"}
    # Both platforms must be present
    for p in allowed_platforms:
        if p not in d:
            errors.append(f"{path} mein {p} missing hai")
    for k, v in d.items():
        if k not in allowed_platforms:
            errors.append(f"{path} mein anjaana platform: {k}")
        elif isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 10:
            errors.append(f"{path}.{k} 0-10 ka integer hona chahiye")


def _check_handle(v, path, errors):
    if v is None:
        return
    if not isinstance(v, str) or not re.fullmatch(r"@[A-Za-z0-9._]{1,30}", v):
        errors.append(f"{path} @[A-Za-z0-9._]{{1,30}} hona chahiye")


def _check_comment_keyword(v, path, errors):
    if v is None:
        return
    if not isinstance(v, str) or not re.fullmatch(r"[A-Z0-9_]{1,20}", v):
        errors.append(f"{path} [A-Z0-9_]{{1,20}} hona chahiye")


def _check_global_rules(g, path, errors):
    if not isinstance(g, dict):
        errors.append(f"{path} dict hona chahiye")
        return
    if "no_card_only" in g and g["no_card_only"] is not True:
        errors.append(f"{path}.no_card_only exactly True hona chahiye")
    for key in ("approval_gate", "cadence", "auto_dm"):
        if key in g:
            val = g[key]
            if not _is_nonblank_str(val):
                errors.append(f"{path}.{key} khaali")
            else:
                _check_string_caps(val, f"{path}.{key}", errors)


def _check_version(v, path, errors):
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        errors.append(f"{path} int >=1 hona chahiye")


def _check_updated(v, path, errors):
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        errors.append(f"{path} YYYY-MM-DD format hona chahiye")
        return
    try:
        import datetime
        datetime.date.fromisoformat(v)
    except ValueError:
        errors.append(f"{path} valid date nahi hai")


def _check_note(v, path, errors):
    if not _is_nonblank_str(v):
        errors.append(f"{path} khaali")
    else:
        _check_string_caps(v, path, errors)


def validate_bible(bible):
    errors = []
    if not isinstance(bible, dict):
        errors.append("bible JSON object nahi hai")
        return errors

    _check_secret_keys(bible, "bible", errors)

    chans = bible.get("channels")
    if not isinstance(chans, dict):
        if chans is not None:
            errors.append("channels object nahi hai")
            return errors
        chans = {}

    for key in chans:
        if key not in CHANNELS:
            errors.append(f"channels mein anjaana channel: {key}")

    # Lazy import check_format for cross-validation
    try:
        from channel_formats import check_format
        _check_format_available = True
    except Exception:
        errors.append("check_format import failed (fail closed)")
        _check_format_available = False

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
                else:
                    _check_string_caps(val[k], f"{ch}.{k}", errors)
            elif k == "colors":
                c = val.get("colors")
                if not isinstance(c, dict) or not c:
                    errors.append(f"{ch}.colors khaali")
                else:
                    for kk, vv in c.items():
                        _check_hex_color(vv, f"{ch}.colors.{kk}", errors)
                    if not all(kk in c for kk in ("bg", "accent", "text")):
                        errors.append(f"{ch}.colors mein bg/accent/text zaroori hain")
                    # cap color keys
                    if len(c) > 10:
                        errors.append(f"{ch}.colors mein zyada keys hain")
            else:
                if not _is_nonempty_string_list(val.get(k)):
                    errors.append(f"{ch}.{k} khaali")
                else:
                    _check_list_caps(val[k], f"{ch}.{k}", errors)

        # Pehchan fields: ho toh saaf nonblank + cap ke andar
        for k in IDENTITY_FIELDS:
            if k in val:
                if not _is_nonblank_str(val.get(k)):
                    errors.append(f"{ch}.{k} khaali")
                else:
                    _check_string_caps(val[k], f"{ch}.{k}", errors)

        # Optional fields
        if "human_target_ratio" in val:
            ratio = val["human_target_ratio"]
            if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
                errors.append(f"{ch}.human_target_ratio number hona chahiye")
            elif not math.isfinite(ratio):
                errors.append(f"{ch}.human_target_ratio finite hona chahiye")
            elif not 0 <= ratio <= 1:
                errors.append(f"{ch}.human_target_ratio 0-1 ke bahar")

        if "daily_cap" in val:
            _check_daily_cap(val["daily_cap"], f"{ch}.daily_cap", errors)

        if "handle" in val:
            _check_handle(val["handle"], f"{ch}.handle", errors)

        if "comment_keyword" in val:
            _check_comment_keyword(val["comment_keyword"], f"{ch}.comment_keyword", errors)

        # Cross-check formats via check_format
        if _check_format_available and "formats" in val and isinstance(val["formats"], list):
            for fmt in val["formats"]:
                if isinstance(fmt, str):
                    try:
                        ok = check_format(ch, fmt)
                    except Exception:
                        ok = False
                    if not ok:
                        errors.append(f"{ch}.formats mein banned/unknown format: {fmt}")

    # Global rules
    if "global_rules" in bible:
        _check_global_rules(bible["global_rules"], "global_rules", errors)

    if "version" in bible:
        _check_version(bible["version"], "version", errors)

    if "updated" in bible:
        _check_updated(bible["updated"], "updated", errors)

    if "note" in bible:
        _check_note(bible["note"], "note", errors)

    # Snap real-life and bans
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

    # Ramtech painting ban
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

    # Pehchan ghulna band (30 Dec): tone/visual/pehchan fields teeno
    # channel mein alag hone chahiye — copy-paste pehchan = ek jaise
    # channel, validate yahin rokega. Banned style (cartoon/anime/
    # painting/illustration) kisi channel ki pehchan/visual mein
    # positive roop mein ghus nahi sakta; "kabhi nahi/BAN" wala
    # zikr chalega (negation _has_positive_phrase pehchanta hai,
    # Hindi negation yahan alag se dekha jata hai).
    for field in ("tone", "visual") + IDENTITY_FIELDS:
        seen = {}
        for ch in CHANNELS:
            val = chans.get(ch)
            if not isinstance(val, dict):
                continue
            text = val.get(field)
            if not _is_nonblank_str(text):
                continue
            norm = " ".join(text.lower().split())
            if norm in seen:
                errors.append(
                    f"{ch}.{field} {seen[norm]} jaisa hai — "
                    "channel pehchan ghul rahi hai")
            seen[norm] = ch
    for ch in CHANNELS:
        val = chans.get(ch)
        if not isinstance(val, dict):
            continue
        for field in ("visual",) + IDENTITY_FIELDS:
            text = val.get(field)
            if not _is_nonblank_str(text):
                continue
            low = text.lower()
            for banned in ("cartoon", "anime", "painting",
                           "illustration"):
                if not _has_positive_phrase(low, banned):
                    continue
                # Hindi negation: "<banned> ... kabhi nahi" ya
                # "<banned> BAN/band" asal ban hai, positive nahi.
                if re.search(re.escape(banned) +
                             r"[^.;]{0,40}(kabhi nahi|ban\b|band\b)",
                             low):
                    continue
                errors.append(
                    f"{ch}.{field} mein banned style positive hai: "
                    f"{banned}")

    return errors


def _reject_duplicate_keys(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"duplicate JSON key: {k}")
        d[k] = v
    return d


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
            bible = json.load(f, object_pairs_hook=_reject_duplicate_keys)
    except UnicodeDecodeError:
        raise ValueError("file UTF-8 nahi hai") from None
    except json.JSONDecodeError:
        raise ValueError("JSON galat hai") from None
    except ValueError as e:
        # duplicate key error
        raise ValueError(str(e)) from None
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
        if not isinstance(bible, dict):
            raise ValueError("bible galat hai")
        errors = validate_bible(bible)
        if errors:
            raise ValueError("bible galat: " + "; ".join(errors))
        if not isinstance(bible.get("channels"), dict):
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

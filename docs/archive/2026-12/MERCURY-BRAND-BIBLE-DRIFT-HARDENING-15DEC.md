# Mercury brand-bible + channel-formats drift hardening draft — 15 Dec 2026

**Status: DRAFT, asal pipeline apply NAHI.** Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, asal code par)
- `channel_brand(channel, supplied_bible)` validate_bible bypass karta tha: painting visual + `formats=['painting']` + junk colors (`red;evil`) supplied bible se seedha return.
- Brand formats aur `channel_formats.check_format` mein drift: snap `situation`/`student_life`/`long_video`, ramtech/editing `long_video` bible mein hain par check_format FAIL karta tha — ek hi sach wala daava toota.
- Colors koi bhi nonblank string; name 100k+NUL, forbidden 10000 duplicate, secret-like extra key sab validate `[]`.
- Optional field unvalidated: `daily_cap` (999/bool/unknown platform), `handle`, `comment_keyword`, `global_rules.no_card_only=false`, `version`, `updated` — sab chup pass.
- Duplicate JSON key load mein last-wins chup-chaap.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 13,418 token. Test 25/25 PASS /tmp overlay. Muse probe mein 3 chook: `tokenizer`/`secretary` secret-key jhootha alarm, ZWJ (U+200D) rok (Hindi/emoji ke liye lazmi), `daily_cap` ek platform gayab par pass.
- Corrected round: 15,295 token. Kul 28,713 token. Final test **34/34 PASS**, asal bible `validate == []`, saare brand formats check_format PASS, network-zero probe PASS.
- Overlay maujooda test: master_checklist 18/18, audit_automation 5/5, tab_followup 6/6, snap_engine PASS, framewala_variety PASS, apply_batch5 36/36. real_photo_rules overlay mein 7 mein 1 ERROR sirf /tmp overlay mein app.js path gayab hone se (asal repo mein 8/8 OK) — badlav se sambandh nahi.

## Design
- Supplied bible bhi poora validate, fail-closed; deepcopy barkarar.
- Formats cross-check `check_format` se (lazy import, import fail = error). FORMAT_RULES mein snap `situation`/`student_life`/`long_video`, ramtech/editing `long_video` jode — owner ki asal content soch (situation/student-life shorts, long video har channel) ke mutabiq; ye sirf format gate hai, render nahi khulta.
- Colors `#RRGGBB` hex lazmi, caps (string 500, list 50, item 200), control/bidi rok (ZWJ/ZWNJ allowed), normalized duplicate rok, secret-like key segment-match se rok (`tokenizer` pass, `access_token` fail).
- `daily_cap` dono platform exact-int 0..10, handle/comment_keyword pattern, `global_rules.no_card_only` exactly True, version/updated jaanch, duplicate JSON key reject.
- Editing fake-demo BAN jaanch jodi, asal bible pass.

## Apply-ready
Haan, draft ke roop mein — shart: `brand_bible.py` poori replacement + channel_formats FORMAT_RULES teen allowed-jod + naya test `pipeline/tests/test_brand_bible_hardening.py` + poori suite Windows laptop samet + laptop copy/commit/push/CI. Behaviour badlav owner ko batana hai: supplied bible ab validate hoga, hex color lazmi, caps/duplicate/secret-key par bible rukega, `situation`/`student_life`/`long_video` format gate se pass honge. Live bible badlav NOT VERIFIED (asal file chhui nahi).

## Agla gap
Apply lane (pichle saare draft) ya agla untouched gap (growth_pack/checklist_ops/safe_zones/pacing hardening jaanch).

---

## Draft code — pipeline/brand_bible.py (poori replacement)

```python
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
```

## Draft patch — pipeline/channel_formats.py FORMAT_RULES

```python
# channel_formats_patch.py
# Replace the existing FORMAT_RULES in channel_formats.py with this dict.
# This patch adds the missing allowed formats:
#   snap: situation, student_life, long_video
#   ramtech: long_video
#   editing: long_video
# All other rules remain unchanged.

# (The original file defines _REAL_BAN before FORMAT_RULES, so we assume it exists.)
FORMAT_RULES = {
    "snap": {"allowed": ["photo_realistic", "real_life_photo", "comedy",
                         "shayari", "song", "ken_burns", "real_photo",
                         "animation_2d", "two_character", "typography",
                         "shayari_photo", "song_video",
                         "situation", "student_life", "long_video"],
             "banned": _REAL_BAN},
    "ramtech": {"allowed": ["screen_record", "ui_demo", "dashboard", "face",
                            "motion_graphics", "motion_graphics_explainer",
                            "broll_real", "real_broll", "live_demo",
                            "mockup_clip", "mini_mockup", "long_video"],
                "banned": _REAL_BAN + ["ai_visual", "generic_slideshow"]},
    "editing": {"allowed": ["before_after", "real_work", "settings_overlay",
                            "flash_cut", "raw_edited", "animation_2d",
                            "lyric_typography", "pencil_art", "portrait_edit",
                            "wedding_cinematic", "haldi_edit", "color_grade",
                            "vn_template", "long_video"],
                "banned": ["fake_ai_demo", "ai_visual"]},
}
```

## Draft test — pipeline/tests/test_brand_bible_hardening.py

```python
# test_brand_bible_hardening.py
import copy
import json
import os
import sys
import tempfile
import unittest

# Ensure parent directory (pipeline/) is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import brand_bible
from brand_bible import validate_bible, load_bible, channel_brand, CHANNELS

# Sample valid bible (matches the provided brand_bible.json)
VALID_BIBLE = {
    "channels": {
        "editing": {
            "colors": {"accent": "#ff5d8f", "bg": "#101418", "text": "#ffffff"},
            "comment_keyword": "EDIT",
            "cta": "Comment EDIT",
            "daily_cap": {"instagram": 2, "youtube": 2},
            "forbidden": ["fake AI image par editing demo", "personal photo bina haan", "blank/text-only reel"],
            "formats": ["before_after", "real_work", "settings_overlay", "flash_cut", "long_video"],
            "handle": None,
            "human_target_ratio": 0.3,
            "name": "Editing Channel",
            "tone": "visual proof pehle, baat baad mein",
            "visual": "ASAL before/after split-screen + settings card, fake AI demo BAN"
        },
        "ramtech": {
            "colors": {"accent": "#35d0ba", "bg": "#0b1020", "text": "#ffffff"},
            "comment_keyword": "DEMO",
            "cta": "Comment DEMO",
            "daily_cap": {"instagram": 2, "youtube": 2},
            "forbidden": ["AI painting", "generic slideshow", "nakli number/rate", "nakli client result"],
            "formats": ["ui_demo", "screen_record", "dashboard", "motion_graphics", "broll_real", "long_video"],
            "handle": "@ramtechlabs",
            "human_target_ratio": 0.3,
            "name": "RamTech Labs",
            "tone": "professional, naram samjhane wali Hinglish",
            "visual": "ASAL software demo — screen recording / UI mockup, painting BAN"
        },
        "snap": {
            "colors": {"accent": "#ffb43a", "bg": "#14102e", "text": "#ffffff"},
            "comment_keyword": None,
            "cta": "Follow karo, roz nayi reel",
            "daily_cap": {"instagram": 2, "youtube": 2},
            "forbidden": ["painting style", "wahi photo baar-baar", "sar-sar background", "rough awaaz", "anime visual gaane mein", "lyrics do baar", "personal photo bina haan", "anime visual", "cartoon visual", "illustration", "CGI/digital art"],
            "formats": ["comedy", "situation", "song", "shayari", "student_life", "long_video"],
            "handle": "@snapbakchod",
            "human_target_ratio": 0.3,
            "name": "SnapBakchod",
            "tone": "dil se, naram polite, relatable student-life bakchodi",
            "visual": "har line ki ekdum real-life photo — asal ladka/ladki, janwar, ped-paudhe, car/bus, subject kuch bhi ho; painting/anime/cartoon/illustration/CGI BAN"
        }
    },
    "global_rules": {
        "approval_gate": "publish se pehle Rishabh ki haan, jab tak woh khud auto-posting ki haan na de",
        "auto_dm": "sirf comment ke jawab mein private reply, cold DM kabhi nahi",
        "cadence": "har 2 din video/channel, roz Instagram, 4 long video/mahina/channel",
        "no_card_only": True
    },
    "note": "Teeno channel ka ek hi sach. dynamic_prompt_engine, growth_pack, comment_dm_engine, thumbnail_engine yahi padhte hain. Personal photo bina Rishabh ki haan kabhi nahi.",
    "updated": "2026-12-14",
    "version": 1
}


def make_bible(**overrides):
    b = copy.deepcopy(VALID_BIBLE)
    b.update(overrides)
    return b


class TestValidateBible(unittest.TestCase):
    def test_valid_bible_passes(self):
        self.assertEqual(validate_bible(VALID_BIBLE), [])

    def test_bypass_blocked(self):
        # channel_brand must validate supplied bible
        bad = make_bible()
        del bad["channels"]["snap"]["name"]
        with self.assertRaises(ValueError):
            channel_brand("snap", bad)

    def test_drift_formats_pass_check_format(self):
        # All formats in VALID_BIBLE should pass check_format after patch
        from channel_formats import check_format
        for ch in CHANNELS:
            for fmt in VALID_BIBLE["channels"][ch]["formats"]:
                self.assertTrue(check_format(ch, fmt), f"{ch} {fmt}")

    def test_banned_format_error(self):
        bad = make_bible()
        bad["channels"]["snap"]["formats"] = ["painting"]
        errors = validate_bible(bad)
        self.assertTrue(any("banned/unknown" in e for e in errors))

    def test_hex_colors_required(self):
        bad = make_bible()
        bad["channels"]["snap"]["colors"]["accent"] = "red;evil"
        errors = validate_bible(bad)
        self.assertTrue(any("accent" in e for e in errors))

    def test_caps_string_length(self):
        bad = make_bible()
        bad["channels"]["snap"]["name"] = "x" * 501
        errors = validate_bible(bad)
        self.assertTrue(any("length" in e for e in errors))

    def test_caps_list_length(self):
        bad = make_bible()
        bad["channels"]["snap"]["forbidden"] = ["item"] * 51
        errors = validate_bible(bad)
        self.assertTrue(any("items" in e for e in errors))

    def test_caps_list_item_length(self):
        bad = make_bible()
        bad["channels"]["snap"]["forbidden"] = ["x" * 201]
        errors = validate_bible(bad)
        self.assertTrue(any("length" in e for e in errors))

    def test_control_char_rejected(self):
        bad = make_bible()
        bad["channels"]["snap"]["name"] = "bad\x00name"
        errors = validate_bible(bad)
        self.assertTrue(any("control" in e for e in errors))

    def test_duplicate_normalized_rejected(self):
        bad = make_bible()
        bad["channels"]["snap"]["forbidden"] = ["Painting", "painting"]
        errors = validate_bible(bad)
        self.assertTrue(any("duplicate" in e for e in errors))

    def test_secret_key_rejected(self):
        bad = make_bible()
        bad["channels"]["snap"]["api_key"] = "secret"
        errors = validate_bible(bad)
        self.assertTrue(any("secret-like" in e for e in errors))

    def test_secret_key_allowed_tokenizer(self):
        bad = make_bible()
        bad["channels"]["snap"]["tokenizer"] = "some_value"
        errors = validate_bible(bad)
        self.assertFalse(any("secret-like" in e for e in errors))

    def test_secret_key_allowed_secretary(self):
        bad = make_bible()
        bad["channels"]["snap"]["secretary"] = "some_value"
        errors = validate_bible(bad)
        self.assertFalse(any("secret-like" in e for e in errors))

    def test_secret_key_rejected_access_token(self):
        bad = make_bible()
        bad["channels"]["snap"]["access_token"] = "x"
        errors = validate_bible(bad)
        self.assertTrue(any("secret-like" in e for e in errors))

    def test_secret_key_rejected_auth_token(self):
        bad = make_bible()
        bad["channels"]["snap"]["auth-token"] = "x"
        errors = validate_bible(bad)
        self.assertTrue(any("secret-like" in e for e in errors))

    def test_zero_width_joiners_allowed(self):
        bad = make_bible()
        bad["channels"]["snap"]["name"] = "हिन्दी\u200d🇮🇳"
        errors = validate_bible(bad)
        self.assertFalse(any("control" in e for e in errors))

    def test_bidi_control_rejected(self):
        bad = make_bible()
        bad["channels"]["snap"]["name"] = "bad\u202e"
        errors = validate_bible(bad)
        self.assertTrue(any("control" in e for e in errors))

    def test_bidi_lri_rejected(self):
        bad = make_bible()
        bad["channels"]["snap"]["name"] = "bad\u2066"
        errors = validate_bible(bad)
        self.assertTrue(any("control" in e for e in errors))

    def test_bom_rejected(self):
        bad = make_bible()
        bad["channels"]["snap"]["name"] = "bad\ufeff"
        errors = validate_bible(bad)
        self.assertTrue(any("control" in e for e in errors))

    def test_daily_cap_missing_platform(self):
        bad = make_bible()
        bad["channels"]["snap"]["daily_cap"] = {"instagram": 2}
        errors = validate_bible(bad)
        self.assertTrue(any("youtube" in e for e in errors))

    def test_daily_cap_validation(self):
        bad = make_bible()
        bad["channels"]["snap"]["daily_cap"] = {"instagram": 11, "tiktok": 1}
        errors = validate_bible(bad)
        self.assertTrue(any("daily_cap" in e for e in errors))

    def test_handle_validation(self):
        bad = make_bible()
        bad["channels"]["snap"]["handle"] = "snap"
        errors = validate_bible(bad)
        self.assertTrue(any("handle" in e for e in errors))

    def test_comment_keyword_validation(self):
        bad = make_bible()
        bad["channels"]["snap"]["comment_keyword"] = "edit"
        errors = validate_bible(bad)
        self.assertTrue(any("comment_keyword" in e for e in errors))

    def test_global_rules_validation(self):
        bad = make_bible()
        bad["global_rules"]["no_card_only"] = False
        errors = validate_bible(bad)
        self.assertTrue(any("no_card_only" in e for e in errors))

    def test_version_validation(self):
        bad = make_bible()
        bad["version"] = 0
        errors = validate_bible(bad)
        self.assertTrue(any("version" in e for e in errors))

    def test_updated_validation(self):
        bad = make_bible()
        bad["updated"] = "2026-13-01"
        errors = validate_bible(bad)
        self.assertTrue(any("updated" in e for e in errors))

    def test_note_validation(self):
        bad = make_bible()
        bad["note"] = ""
        errors = validate_bible(bad)
        self.assertTrue(any("note" in e for e in errors))

    def test_malformed_never_raises(self):
        malformed = [None, 42, "string", [], {"channels": None}, {"channels": {}}]
        for m in malformed:
            try:
                result = validate_bible(m)
                self.assertIsInstance(result, list)
            except Exception as e:
                self.fail(f"validate_bible raised {e} for {m!r}")


class TestLoadBible(unittest.TestCase):
    def test_duplicate_json_keys_rejected(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write('{"a":1,"a":2}')
            path = f.name
        try:
            with self.assertRaises(ValueError):
                load_bible(path)
        finally:
            os.unlink(path)

    def test_symlink_rejected(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(VALID_BIBLE, f)
            target = f.name
        link = target + ".link"
        try:
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                load_bible(link)
        finally:
            os.unlink(target)
            if os.path.exists(link):
                os.unlink(link)

    def test_size_limit(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write(" " * (1024 * 1024 + 1))
            path = f.name
        try:
            with self.assertRaises(ValueError):
                load_bible(path)
        finally:
            os.unlink(path)

    def test_utf8_required(self):
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False) as f:
            f.write(b'{"a": "\xff"}')
            path = f.name
        try:
            with self.assertRaises(ValueError):
                load_bible(path)
        finally:
            os.unlink(path)


class TestChannelBrand(unittest.TestCase):
    def test_supplied_bible_must_validate(self):
        bad = make_bible()
        del bad["channels"]["snap"]["visual"]
        with self.assertRaises(ValueError):
            channel_brand("snap", bad)

    def test_valid_supplied_bible_works(self):
        result = channel_brand("snap", VALID_BIBLE)
        self.assertEqual(result["name"], "SnapBakchod")
        self.assertIsNot(result, VALID_BIBLE["channels"]["snap"])  # deepcopy


if __name__ == "__main__":
    unittest.main()
```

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

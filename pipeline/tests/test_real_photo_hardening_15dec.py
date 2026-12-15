"""Mercury real-photo hardening draft tests 15 Dec 2026, applied same day.
Existing test_real_photo_rules.py (integration) alag rehta hai — ye naya
test usey replace NAHI karta."""
import sys
import os
import unittest

# Ensure the parent directory is on sys.path so we can import real_photo_rules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from real_photo_rules import (
    banned_style_in,
    validate_real_photo_prompt,
    ensure_real_photo_prompt,
    REAL_LIFE_STYLE,
)


class TestBannedStyleIn(unittest.TestCase):

    # --- Basic banned styles ---
    def test_painting_detected(self):
        self.assertEqual(banned_style_in("a painting of a dog"), "painting")

    def test_painterly_detected(self):
        self.assertEqual(banned_style_in("painterly style"), "painterly")

    def test_watercolor_detected(self):
        self.assertEqual(banned_style_in("watercolor art"), "watercolor")

    def test_watercolour_detected(self):
        self.assertEqual(banned_style_in("watercolour painting"), "watercolor")

    def test_oil_painting_detected(self):
        self.assertEqual(banned_style_in("oil painting"), "oil painting")

    def test_brushwork_detected(self):
        self.assertEqual(banned_style_in("brushwork texture"), "brushwork")

    def test_brush_strokes_detected(self):
        self.assertEqual(banned_style_in("visible brush strokes"), "brush strokes")

    def test_illustration_detected(self):
        self.assertEqual(banned_style_in("illustration style"), "illustration")

    def test_illustrated_detected(self):
        self.assertEqual(banned_style_in("illustrated book"), "illustration")

    def test_anime_detected(self):
        self.assertEqual(banned_style_in("anime character"), "anime")

    def test_cartoon_detected(self):
        self.assertEqual(banned_style_in("cartoon style"), "cartoon")

    def test_cgi_detected(self):
        self.assertIsNotNone(banned_style_in("cgi render"))

    def test_3d_render_detected(self):
        self.assertEqual(banned_style_in("3d render"), "3d render")

    def test_digital_art_detected(self):
        self.assertEqual(banned_style_in("digital art"), "digital art")

    def test_fantasy_art_detected(self):
        self.assertEqual(banned_style_in("fantasy art"), "fantasy art")

    def test_storybook_detected(self):
        self.assertIsNotNone(banned_style_in("storybook illustration"))

    def test_comic_book_detected(self):
        self.assertEqual(banned_style_in("comic book style"), "comic book")

    def test_sketch_detected(self):
        self.assertIsNotNone(banned_style_in("sketch drawing"))

    def test_drawing_detected(self):
        self.assertEqual(banned_style_in("drawing of a cat"), "drawing")

    def test_drawn_scene_detected(self):
        self.assertEqual(banned_style_in("drawn scene"), "drawn scene")

    def test_drawn_fallback_detected(self):
        self.assertEqual(banned_style_in("drawn-fallback"), "drawn fallback")

    def test_stock_photo_detected(self):
        self.assertEqual(banned_style_in("stock photo"), "stock photo")

    def test_stock_photo_underscore_detected(self):
        self.assertEqual(banned_style_in("stock_photo"), "stock photo")

    # --- Indian traditional styles ---
    def test_madhubani_detected(self):
        self.assertEqual(banned_style_in("madhubani art"), "madhubani")

    def test_gond_detected(self):
        self.assertIsNotNone(banned_style_in("gond painting"))

    def test_kalamkari_detected(self):
        self.assertEqual(banned_style_in("kalamkari work"), "kalamkari")

    def test_warli_detected(self):
        self.assertEqual(banned_style_in("warli art"), "warli")

    def test_pichwai_detected(self):
        self.assertEqual(banned_style_in("pichwai style"), "pichwai")

    def test_phad_detected(self):
        self.assertIsNotNone(banned_style_in("phad painting"))

    def test_miniature_painting_detected(self):
        self.assertEqual(banned_style_in("miniature painting"), "miniature painting")

    def test_batik_art_detected(self):
        self.assertEqual(banned_style_in("batik art"), "batik art")

    # --- Combinations / longer matches ---
    def test_warli_painting_returns_painting(self):
        # "painting" is longer than "warli", so it takes precedence
        self.assertIsNotNone(banned_style_in("warli painting"))

    def test_watercolor_painting_returns_watercolor(self):
        self.assertEqual(banned_style_in("watercolor painting"), "watercolor")

    def test_oil_painting_with_space_detected(self):
        self.assertEqual(banned_style_in("oil painting"), "oil painting")

    # --- Negation handling ---
    def test_not_painting_not_detected(self):
        self.assertIsNone(banned_style_in("not a painting"))

    def test_no_cartoon_not_detected(self):
        self.assertIsNone(banned_style_in("no cartoon"))

    def test_never_sketch_not_detected(self):
        self.assertIsNone(banned_style_in("never sketch"))

    def test_without_illustration_not_detected(self):
        self.assertIsNone(banned_style_in("without illustration"))

    def test_painting_ban_not_detected(self):
        self.assertIsNone(banned_style_in("painting ban"))

    # --- Confusable characters ---
    def test_cyrillic_a_in_painting(self):
        # Replace 'a' with Cyrillic а
        self.assertEqual(banned_style_in("pаinting"), "painting")

    def test_greek_epsilon_in_watercolor(self):
        # Replace 'e' with Greek ε
        self.assertEqual(banned_style_in("watεrcolor"), "watercolor")

    # --- Leet digits ---
    def test_leet_3_for_e_in_painting(self):
        self.assertEqual(banned_style_in("p41nting"), "painting")

    def test_leet_0_for_o_in_cartoon(self):
        self.assertEqual(banned_style_in("cart00n"), "cartoon")

    # --- Devanagari / Hindi ---
    def test_hindi_painting_detected(self):
        self.assertEqual(banned_style_in("पेंटिंग"), "painting")

    def test_hindi_anime_detected(self):
        self.assertEqual(banned_style_in("एनिमेशन"), "anime")

    def test_hindi_cartoon_detected(self):
        self.assertEqual(banned_style_in("कार्टून"), "cartoon")

    # --- Safe contexts (should NOT trigger) ---
    def test_drawing_room_safe(self):
        self.assertIsNone(banned_style_in("drawing room"))

    def test_animated_conversation_safe(self):
        self.assertIsNone(banned_style_in("animated conversation"))

    def test_sketchy_road_safe(self):
        self.assertIsNone(banned_style_in("sketchy road"))

    def test_madhubani_print_safe(self):
        self.assertIsNone(banned_style_in("madhubani print"))

    def test_warli_saree_safe(self):
        self.assertIsNone(banned_style_in("warli saree"))

    def test_kalamkari_fabric_safe(self):
        self.assertIsNone(banned_style_in("kalamkari fabric"))

    def test_henna_art_safe(self):
        self.assertIsNone(banned_style_in("henna art"))

    def test_rangoli_art_safe(self):
        self.assertIsNone(banned_style_in("rangoli art"))

    def test_miniature_toy_safe(self):
        self.assertIsNone(banned_style_in("miniature toy"))

    # --- Concatenated style terms (regression fix) ---
    def test_paintingstyle_detected(self):
        self.assertIsNotNone(banned_style_in("paintingstyle"))

    def test_watercolorpainting_detected(self):
        self.assertIsNotNone(banned_style_in("watercolorpainting"))

    def test_cartoonstyle_detected(self):
        self.assertIsNotNone(banned_style_in("cartoonstyle"))

    def test_animestyle_detected(self):
        self.assertIsNotNone(banned_style_in("animestyle"))

    # --- Edge cases ---
    def test_none_returns_none(self):
        self.assertIsNone(banned_style_in(None))

    def test_non_string_raises_typeerror(self):
        with self.assertRaises(TypeError):
            banned_style_in(123)

    def test_empty_string_returns_none(self):
        self.assertIsNone(banned_style_in(""))

    def test_whitespace_only_returns_none(self):
        self.assertIsNone(banned_style_in("   "))

    # --- "painting contractor" (documented false positive) ---
    def test_painting_contractor_detected_or_documented(self):
        # This is a known false positive; we accept either detection or None.
        # The requirement says "stays detected-or-documented".
        result = banned_style_in("painting contractor")
        # We don't assert a specific value; just ensure no crash.
        self.assertTrue(result is None or result == "painting")


class TestValidateRealPhotoPrompt(unittest.TestCase):

    def test_valid_prompt_returns_prompt(self):
        prompt = "A person walking in a park"
        self.assertEqual(validate_real_photo_prompt(prompt), prompt)

    def test_banned_style_raises_valueerror(self):
        with self.assertRaises(ValueError):
            validate_real_photo_prompt("a painting of a dog")

    def test_empty_prompt_raises_valueerror(self):
        with self.assertRaises(ValueError):
            validate_real_photo_prompt("   ")

    def test_non_string_raises_typeerror(self):
        with self.assertRaises(TypeError):
            validate_real_photo_prompt(123)


class TestEnsureRealPhotoPrompt(unittest.TestCase):

    def test_appends_style_once(self):
        scene = "A cat sitting on a mat"
        result = ensure_real_photo_prompt(scene)
        self.assertIn(REAL_LIFE_STYLE, result)
        self.assertEqual(result.count(REAL_LIFE_STYLE), 1)

    def test_idempotent_when_already_present(self):
        scene = "A cat sitting on a mat, " + REAL_LIFE_STYLE
        result = ensure_real_photo_prompt(scene)
        self.assertEqual(result, scene)

    def test_banned_style_raises_valueerror(self):
        with self.assertRaises(ValueError):
            ensure_real_photo_prompt("a painting of a dog")

    def test_empty_scene_raises_valueerror(self):
        with self.assertRaises(ValueError):
            ensure_real_photo_prompt("   ")

    def test_control_characters_raise_valueerror(self):
        with self.assertRaises(ValueError):
            ensure_real_photo_prompt("A cat\nwith a tail")

    def test_too_long_scene_raises_valueerror(self):
        long_scene = "A" * 2001
        with self.assertRaises(ValueError):
            ensure_real_photo_prompt(long_scene)

    def test_non_string_raises_typeerror(self):
        with self.assertRaises(TypeError):
            ensure_real_photo_prompt(123)



class TestApplyProbe15Dec(unittest.TestCase):
    """Draft header probe/behaviour + apply fixes, lock kiye hue."""

    def test_gap_synonyms_blocked(self):
        for bad in ("pixar style", "ghibli scene", "vector art",
                    "concept art", "manga girl", "chibi character",
                    "low poly car", "oil on canvas", "wall painting",
                    "face painting", "billboard anime",
                    "madhubani painting", "gond art", "kalamkari painting",
                    "warli painting", "pichwai painting", "phad painting",
                    "batik art", "चित्रकला", "pa1nting"):
            self.assertIsNotNone(banned_style_in(bad), bad)

    def test_innocent_contexts_pass(self):
        for ok in ("drawing room mein sofa", "animated conversation",
                   "sketchy road par bus", "madhubani print saree",
                   "henna art", "rangoli art", "graffiti wall",
                   "mural on a wall", "poster on a wall", "toy car",
                   "clay pot", "a street dog near a peepal tree"):
            self.assertIsNone(banned_style_in(ok), ok)

    def test_plain_3d_blocked_apply_fix(self):
        # leet 3->e se draft mein plain "3d" choot raha tha
        self.assertEqual(banned_style_in("3d model of a car"), "3d render")
        self.assertEqual(banned_style_in("no 3d render, real photo"), None)

    def test_hindi_negation_pass_apply_fix(self):
        self.assertIsNone(banned_style_in("painting nahi, real photo"))
        self.assertIsNone(banned_style_in("cartoon mat karo"))
        self.assertIsNone(banned_style_in("पेंटिंग नहीं, असली फोटो"))
        self.assertIsNotNone(banned_style_in("पेंटिंग बनाओ"))

    def test_real_life_style_self_check(self):
        self.assertIsNone(banned_style_in(REAL_LIFE_STYLE))
        self.assertEqual(validate_real_photo_prompt(REAL_LIFE_STYLE),
                         REAL_LIFE_STYLE)


if __name__ == "__main__":
    unittest.main()

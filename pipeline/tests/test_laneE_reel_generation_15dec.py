"""Lane E (15 Dec): BGM seed variation + component novelty +
thumbnail safe-zone + safezones/pacing hardening + Remotion props
contract + metadata limits. Network zero, tempfile, posting band."""
import hashlib
import itertools
import os
import shutil
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import audio_novelty as an
import generation_jobs as gj
import media_novelty as mn
import reel_factory as rf
import remotion_render as rr
import thumbnail_engine
from metadata_limits import (validate_instagram_metadata,
                             validate_youtube_metadata)
from pacing import (analyze_pacing, average_hash, caption_qa,
                    check_image_repetition, hash_similarity)
from safe_zones import check_box, check_layout, render_overlay_png


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _textured(seed=0, size=(270, 480)):
    from PIL import Image
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(size[1]):
        for x in range(size[0]):
            px[x, y] = ((x * 3 + seed * 40) % 256,
                        (y * 5 + x + seed * 17) % 256,
                        ((x ^ y) + seed * 90) % 256)
    return img


class TestBgmSeed(unittest.TestCase):
    def test_legacy_meta_shape_and_deterministic(self):
        with tempfile.TemporaryDirectory() as td:
            p1, p2 = os.path.join(td, "a.wav"), os.path.join(td, "b.wav")
            meta = rf.make_music_bed("song", [2, 2], p1)
            rf.make_music_bed("song", [2, 2], p2)
            self.assertNotIn("bed_seed_hash", meta)
            self.assertNotIn("bed_variation", meta)
            self.assertEqual(_sha(p1), _sha(p2))

    def test_same_seed_identical_diff_seed_differs_no_raw_seed(self):
        with tempfile.TemporaryDirectory() as td:
            paths = [os.path.join(td, f"{i}.wav") for i in range(3)]
            m1 = rf.make_music_bed("shayari", [2, 2], paths[0],
                                   seed="gupt-seed-1")
            rf.make_music_bed("shayari", [2, 2], paths[1],
                              seed="gupt-seed-1")
            rf.make_music_bed("shayari", [2, 2], paths[2],
                              seed="dusra-seed")
            self.assertEqual(_sha(paths[0]), _sha(paths[1]))
            self.assertNotEqual(_sha(paths[0]), _sha(paths[2]))
            self.assertNotIn("gupt-seed-1", str(m1))
            self.assertEqual(len(m1["bed_seed_hash"]), 8)
            self.assertIn(m1["bed_variation"]["family"],
                          [f[0] for f in rf._BED_FAMILIES])

    def test_malformed_seed_fail_closed_unicode_ok(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "x.wav")
            for bad in (True, "", "   ", "x" * 257, "a\x00b", 1.5,
                        ["seed"], {"s": 1}):
                with self.assertRaises((TypeError, ValueError), msg=repr(bad)):
                    rf.make_music_bed("song", [1], p, seed=bad)
            meta = rf.make_music_bed("song", [1], p, seed="दिल-से-🎵")
            self.assertIn("bed_seed_hash", meta)
            rf.make_music_bed("song", [1], p, seed=42)   # int seed ok

    def test_seeded_peak_and_durations_validation(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "x.wav")
            rf.make_music_bed("ramtech", [2, 2], p,
                              gain=rf.BED_GAIN_WITH_VOICE, seed="job-1")
            with wave.open(p) as w:
                frames = w.readframes(w.getnframes())
                self.assertEqual(w.getnchannels(), 2)
            import numpy as np
            peak = np.abs(np.frombuffer(frames, dtype="<i2")).max() / 32767
            self.assertLessEqual(peak, 0.72 * rf.BED_GAIN_WITH_VOICE + 0.01)
            with self.assertRaises((TypeError, ValueError)):
                rf.make_music_bed("song", [], p, seed="s")
            with self.assertRaises((TypeError, ValueError)):
                rf.make_music_bed("song", [-1], p, seed="s")

    def test_similarity_fine_same_bed_repeat_diff_seed_not_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            p_full = os.path.join(td, "full.wav")
            p_quiet = os.path.join(td, "quiet.wav")
            rf.make_music_bed("shayari", [3, 3, 3], p_full, gain=1.0,
                              seed="job-0|snap|shayari|line")
            rf.make_music_bed("shayari", [3, 3, 3], p_quiet, gain=0.25,
                              seed="job-0|snap|shayari|line")
            fp_full = an.fingerprint_audio_path(p_full)
            fp_quiet = an.fingerprint_audio_path(p_quiet)
            self.assertGreaterEqual(
                an.similarity_fine(fp_full, fp_quiet), 0.80)
            for kind in rf.CHORDS:
                fps = []
                for i in range(4):
                    p = os.path.join(td, f"{kind}-{i}.wav")
                    rf.make_music_bed(
                        kind, [3, 3, 3, 3], p,
                        gain=rf.BED_GAIN_WITH_VOICE,
                        seed=f"job-{i}|snap|{kind}|line")
                    fps.append(an.fingerprint_audio_path(p))
                for a, b in itertools.combinations(fps, 2):
                    self.assertLess(an.similarity_fine(a, b), 0.80,
                                    f"{kind} alag seed blocked hoga")

    def test_check_and_register_bgm_fine_voiceover_old(self):
        # fp_b: 4/8 band mein diff 1 -> purani kasauti 1.0, bareek 0
        fp_a = {"kind": "audio", "version": an.FP_VERSION,
                "duration_sec": 4.0, "tokens": [[3] * 8 for _ in range(16)]}
        fp_b = {"kind": "audio", "version": an.FP_VERSION,
                "duration_sec": 4.0,
                "tokens": [[4, 4, 4, 4, 3, 3, 3, 3] for _ in range(16)]}
        self.assertEqual(an.similarity(fp_a, fp_b), 1.0)
        self.assertEqual(an.similarity_fine(fp_a, fp_b), 0.0)
        state = {}
        self.assertTrue(an.check_and_register(
            state, fp_a, "job1", "snap", "bgm", env={})["ok"])
        # wahi BGM dusra job = blocked; same-job chhoot
        self.assertFalse(an.check_and_register(
            state, fp_a, "job2", "snap", "bgm", env={})["ok"])
        self.assertTrue(an.check_and_register(
            state, fp_a, "job1", "snap", "bgm", env={})["ok"])
        # alag-seed jaisa BGM bareek kasauti par blocked nahi
        self.assertTrue(an.check_and_register(
            state, fp_b, "job2", "snap", "bgm", env={})["ok"])
        # voiceover par purani moti kasauti barkarar
        self.assertFalse(an.check_and_register(
            state, fp_b, "job3", "snap", "voiceover", env={})["ok"])


class TestComponentNovelty(unittest.TestCase):
    def test_helper_roles_dedupe_voice_bgm(self):
        with tempfile.TemporaryDirectory() as td:
            bed = os.path.join(td, "bed.wav")
            rf.make_music_bed("editing", [2, 2], bed, seed="job-e")
            import numpy as np
            t = np.arange(44100 * 2) / 44100
            voice = [{"samples": (0.3 * np.sin(2 * np.pi * 220 * t))
                      .astype(np.float32),
                      "duration": 2.0, "peak": 0.3, "spoken": "x"}]
            img = _textured(1)
            comps, err = rf._component_fingerprints(
                {"kind": "ramtech"}, [img, img], "asal screenshot x1",
                voice, bed, td)
            self.assertIsNone(err)
            roles = [c["role"] for c in comps]
            # cyclic same screenshot dedupe: ek hi screenshot component
            self.assertEqual(roles, ["screenshot", "voiceover", "bgm"])
            comps2, err2 = rf._component_fingerprints(
                {"kind": "editing"}, [_textured(2)],
                "asal before/after jodi x1", None, None, td)
            self.assertIsNone(err2)
            self.assertEqual(comps2[0]["role"], "per_line")

    def test_gate_component_blocked_rollback_malformed(self):
        with tempfile.TemporaryDirectory() as td:
            final = os.path.join(td, "final.png")
            _textured(3).save(final)
            comp_fp = mn.fingerprint_image_pil(_textured(4))
            result = {"file": final,
                      "component_fingerprints": [
                          {"fp": comp_fp, "role": "per_line",
                           "source": "bg[0]"}]}
            state = {}
            gate = gj._media_audio_novelty_gate(
                state, result, "snap", "job1", "shayari", env={})
            self.assertTrue(gate["ok"], gate)
            self.assertEqual(gate["checked"], 2)
            reg_len = len(state["mediaFingerprints"])
            # dusra job, wahi component (final alag) = blocked + rollback
            final2 = os.path.join(td, "final2.png")
            _textured(5).save(final2)
            gate2 = gj._media_audio_novelty_gate(
                state, {"file": final2,
                        "component_fingerprints":
                            result["component_fingerprints"]},
                "snap", "job2", "shayari", env={})
            self.assertFalse(gate2["ok"])
            self.assertEqual(gate2["status"], "blocked")
            self.assertEqual(len(state["mediaFingerprints"]), reg_len)
            # malformed component fail-closed + rollback
            gate3 = gj._media_audio_novelty_gate(
                state, {"file": final2,
                        "component_fingerprints": [{"fp": {}, "role": "x"}]},
                "snap", "job3", "shayari", env={})
            self.assertFalse(gate3["ok"])
            self.assertEqual(len(state["mediaFingerprints"]), reg_len)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg nahi")
    def test_render_with_meta_seed_and_components(self):
        orig = rf.backgrounds
        rf.backgrounds = lambda job, n, out, lines=None: (
            [_textured(i + 1, (1080, 1920)) for i in range(n)],
            "asal before/after jodi x2")
        try:
            with tempfile.TemporaryDirectory() as td:
                job = {"id": "laneE-edit", "channel": "editing",
                       "kind": "editing"}
                meta = rf.render_with_meta(
                    job, ["pehli line", "dusri line"], td,
                    line_seconds=1.5)
        finally:
            rf.backgrounds = orig
        self.assertIn("bed_seed_hash", meta["audio"])
        self.assertIn("bed_variation", meta["audio"])
        self.assertEqual(meta["photo_manifest"], [])
        roles = [c["role"] for c in meta["component_fingerprints"]]
        self.assertEqual(roles, ["per_line", "per_line", "bgm"])


class TestThumbnailSafeZone(unittest.TestCase):
    def test_normal_channels_and_variant_b(self):
        with tempfile.TemporaryDirectory() as td:
            for ch in ("snap", "editing", "ramtech"):
                out = os.path.join(td, f"{ch}.png")
                r = thumbnail_engine.render_thumbnail(
                    "Dil se shayari", ch, out)
                self.assertTrue(r["safe_zone"]["ok"], r["safe_zone"])
                self.assertEqual(
                    set(r["safe_zone"]["elements"]),
                    {"title", "badge", "cta"})
                self.assertTrue(os.path.isfile(out))
            r = thumbnail_engine.render_thumbnail(
                "Dil se", "snap", os.path.join(td, "b.png"), variant="B")
            self.assertTrue(r["safe_zone"]["ok"])

    def test_long_name_cta_raise_no_file(self):
        orig = thumbnail_engine.channel_brand
        base = {"colors": {"bg": "#14102e", "accent": "#ffb43a",
                           "text": "#ffffff"},
                "name": "SnapBakchod", "cta": "Follow karo"}
        try:
            with tempfile.TemporaryDirectory() as td:
                for patch in ({"name": "X" * 80},
                              {"cta": "Y " * 80},
                              {"cta": "Follow karo roz nayi reel " * 3}):
                # teesra: CTA duration-badge takraav
                    brand = dict(base, **patch)
                    thumbnail_engine.channel_brand = lambda ch, b=brand: b
                    out = os.path.join(td, "x.png")
                    with self.assertRaises(ValueError, msg=str(patch)[:40]):
                        thumbnail_engine.render_thumbnail(
                            "Dil se", "snap", out)
                    self.assertFalse(os.path.exists(out))
        finally:
            thumbnail_engine.channel_brand = orig


class TestSafeZonesPacing(unittest.TestCase):
    def test_too_small_overlap_names(self):
        self.assertIn("too_small",
                      check_box((60, 240, 10, 10), "9x16")["violations"])
        r = check_layout({"a": (60, 240, 100, 100),
                          "b": (100, 280, 100, 100)})
        self.assertFalse(r["ok"])
        self.assertTrue(r["overlaps"])
        for bad_name in ("\u202Eevil", "   ", "a\u200Bb"):
            with self.assertRaises(ValueError):
                check_layout({bad_name: (60, 240, 100, 100)})

    def test_overlay_aspect_hardlink(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "o.png")
            with self.assertRaises(ValueError):
                render_overlay_png(out, size=(100, 100))
            render_overlay_png(out, size=(1080, 1920))
            os.link(out, os.path.join(td, "link.png"))
            with self.assertRaises(ValueError):
                render_overlay_png(out, size=(1080, 1920))

    def test_pacing_static_variants_gap(self):
        r = analyze_pacing([{"start": 0, "end": 5, "visual": "A"}])
        self.assertFalse(r["ok"])
        r = analyze_pacing([
            {"start": 0, "end": 2, "visual": "Photo A"},
            {"start": 2, "end": 4, "visual": "photo a"},
            {"start": 4, "end": 6, "visual": "photo  a"}], duration=6)
        self.assertEqual(list(r["repeated_visuals"].values()), [3])
        self.assertEqual(r["consecutive_same"], 2)
        r = analyze_pacing([
            {"start": 0, "end": 4, "visual": "A"},
            {"start": 20, "end": 22, "visual": "B"}], duration=22)
        self.assertFalse(r["ok"])
        self.assertGreater(r["gaps_s"], 3.0)
        self.assertLess(r["coverage_ratio"], 0.5)
        r = analyze_pacing([
            {"start": 0, "end": 2, "visual": "A", "words": 4},
            {"start": 2.5, "end": 6, "visual": "B", "words": 6}],
            duration=6)
        self.assertTrue(r["ok"], r)

    def test_average_hash_solid_and_dedupe(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            p1, p2 = os.path.join(td, "r.png"), os.path.join(td, "b.png")
            Image.new("RGB", (10, 10), (255, 0, 0)).save(p1)
            Image.new("RGB", (10, 10), (0, 0, 255)).save(p2)
            self.assertLess(
                hash_similarity(average_hash(p1), average_hash(p2)), 0.92)
            r = check_image_repetition([p1, p1])
            self.assertTrue(r["ok"])
            self.assertEqual(r["near_duplicates"], [])

    def test_caption_qa_sequence_danda_long_word(self):
        words = [{"word": "world", "start": 0, "end": 1},
                 {"word": "junk", "start": 1, "end": 2},
                 {"word": "hello", "start": 2, "end": 3}]
        r = caption_qa(words, 3, expected_text="hello world")
        self.assertLess(r["match_ratio"], 0.8)
        r = caption_qa([{"word": "नमस्ते।", "start": 0, "end": 1}], 1,
                       expected_text="नमस्ते")
        self.assertEqual(r["match_ratio"], 1.0)
        r = caption_qa([{"word": "hello", "start": 0, "end": 5}], 5)
        self.assertTrue(any("lamba" in p for p in r["problems"]))


class TestRemotionProps(unittest.TestCase):
    def test_good_props_dry_run(self):
        for comp, props in (
                ("HookCard", None),
                ("HookCard", {"title": "Sach", "channel": "RamTech",
                              "accent": "#35d0ba"}),
                ("WordCaption", {"words": [
                    {"word": "ek", "start": 0, "end": 0.5},
                    {"word": "do", "start": 0.5, "end": 1}]}),
                ("BeforeAfter", {"beforeSrc": "img/before.jpg",
                                 "afterSrc": "after.PNG"})):
            r = rr.render(comp, props, "/tmp/laneE.mp4", env={})
            self.assertTrue(r.get("dry_run"), (comp, r))

    def test_bad_props_rejected(self):
        bad = [
            ("HookCard", {"channel": 5}),
            ("HookCard", {"title": "x" * 61}),
            ("HookCard", {"accent": "red"}),
            ("HookCard", {"titel": "typo"}),
            ("WordCaption", {"words": [
                {"text": "ek", "start": 0, "end": 1}]}),
            ("WordCaption", {"words": [
                {"word": "a", "start": 0, "end": 1},
                {"word": "b", "start": 0.5, "end": 1.5}]}),
            ("WordCaption", {"words": [
                {"word": "a", "start": float("nan"), "end": 1}]}),
            ("WordCaption", {"words": []}),
            ("BeforeAfter", {}),
            ("BeforeAfter", {"beforeSrc": "https://x.example/a.jpg",
                             "afterSrc": "b.jpg"}),
            ("BeforeAfter", {"beforeSrc": "../secret.jpg",
                             "afterSrc": "b.jpg"}),
            ("BeforeAfter", {"beforeSrc": "a.gif", "afterSrc": "b.jpg"}),
            ("BeforeAfter", {"beforeSrc": "a.jpg", "afterSrc": "b.jpg",
                             "beforeLabel": "x" * 25}),
        ]
        for comp, props in bad:
            with self.assertRaises(ValueError, msg=f"{comp} {props}"):
                rr.render(comp, props, "/tmp/laneE.mp4", env={})


class TestMetadataLimits(unittest.TestCase):
    def test_youtube(self):
        r = validate_youtube_metadata(
            "शायरी दिल से", "पहली line\nदूसरी", ["shayari", "hindi reel"])
        self.assertTrue(r["ok"], r)
        r = validate_youtube_metadata("x" * 101, "", [])
        self.assertFalse(r["ok"])
        self.assertFalse(r["clean"]["title"])  # ok=False par clean khaali (fail-closed, batch20)
        self.assertFalse(validate_youtube_metadata("ok", "d" * 5001, [])["ok"])
        self.assertFalse(validate_youtube_metadata("ok <b>", "d", [])["ok"])
        self.assertTrue(validate_youtube_metadata("ok", None, None)["ok"])
        self.assertFalse(validate_youtube_metadata(
            "ok", "", ["t" * 60] * 20)["ok"])
        self.assertFalse(validate_youtube_metadata(
            "ok", "", ["Reel", "reel"])["ok"])
        r = validate_youtube_metadata("ok", "", ["a\tb", "c\x00d", "  ", "sahi"])
        self.assertFalse(r["ok"])
        self.assertEqual(r["clean"]["tags"], [])  # ok=False par clean khaali (fail-closed, batch20)
        for args in [(True, "", []), ("ok", 5, []), ("ok", "", "tag"),
                     ("ok", "", [1])]:
            self.assertFalse(validate_youtube_metadata(*args)["ok"])

    def test_instagram(self):
        r = validate_instagram_metadata("dil se #shayari #hindi", ["#reels"])
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(r["clean"]["hashtags"]), 3)
        self.assertFalse(validate_instagram_metadata("c" * 2201)["ok"])
        self.assertFalse(validate_instagram_metadata(
            " ".join("#t%d" % i for i in range(31)))["ok"])
        r = validate_instagram_metadata("hi #a #A", ["#b c", "##d", ""])
        self.assertFalse(r["ok"])
        self.assertEqual(r["clean"]["hashtags"], [])  # ok=False par clean khaali (fail-closed, batch20)
        self.assertFalse(validate_instagram_metadata(None)["ok"])
        self.assertFalse(validate_instagram_metadata("hi", "tag")["ok"])


if __name__ == "__main__":
    unittest.main()

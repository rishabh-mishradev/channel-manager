import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_video as sv
from PIL import Image

class T(unittest.TestCase):
    def test_bidi(self):
        with self.assertRaises(ValueError): sv._validate_label_safe("a\u202eb")
    def test_zw(self):
        with self.assertRaises(ValueError): sv._validate_label_safe("a\u200bb")
    def test_surrogate(self):
        with self.assertRaises(ValueError): sv._validate_label_safe("a\ud800b")
    def test_zwj_pass(self):
        self.assertEqual(sv._validate_label_safe("क\u200dष"), "क\u200dष")
    def test_stem_collision(self):
        self.assertNotEqual(sv._safe_stem("a/b"), sv._safe_stem("a_b"))
    def test_ff_path(self):
        p = sv._ff_path("/tmp/x:y,z[0].txt", "/tmp")
        self.assertIn("\\:", p); self.assertIn("\\,", p); self.assertIn("\\[", p)
    def test_long_too_long_early(self):
        spec = {"w":1920,"h":1080,"platform":"youtube","kind":"song_long","aspect":"16:9"}
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                sv._render_one("long", spec, os.path.join(td,"a.wav"), ["a"],
                               [Image.new("RGB",(10,10))], td, "s", 1000, "x")
    def test_layout_overflow(self):
        # Guarantee-B 28 Dec: lambi line crash nahi — font chhota,
        # row badha kar caption zone mein fit hogi.
        boxes, size = sv._word_layout(" ".join(["word"]*40), 1080, 1920)
        self.assertEqual(len(boxes), 40)
        self.assertLess(size, 82)
        self.assertLessEqual(max(b["y"] for b in boxes), 1240 + 240)
    def test_layout_normal(self):
        boxes, size = sv._word_layout("abhi shok ke liye likhta hu", 1080, 1920)
        self.assertEqual(len(boxes), 6)
    def test_manifest_redact(self):
        out = sv._validate_photo_manifest([{"path":"a.jpg","api_key":"gsk_FAKE5678901234567890"}])
        self.assertNotIn("gsk_", str(out))
    def test_manifest_ok(self):
        m=[{"path":"a.jpg","rights":"own"}]
        self.assertEqual(sv._validate_photo_manifest(m), m)
    def test_manifest_malformed(self):
        with self.assertRaises(ValueError): sv._validate_photo_manifest("x")
        with self.assertRaises(ValueError): sv._validate_photo_manifest([123])
    def test_scrub(self):
        s = sv._scrub_reason("gsk_FAKE5678901234567890 AIzaFAKE345678901234567890123456789012 api_key: hunter2value")
        self.assertNotIn("gsk_", s); self.assertNotIn("AIza", s); self.assertNotIn("hunter2value", s)
    def test_unknown_channel(self):
        with tempfile.TemporaryDirectory() as td:
            p=os.path.join(td,"a.wav"); open(p,"wb").write(b"x"*100)
            with self.assertRaises(ValueError):
                sv.render_song_outputs({"id":"j","channel":"nope"}, ["a"], td, p)


class Batch22RealCodeAdaptation(unittest.TestCase):
    """Draft vs asal code: reel_factory manifest path/prompt barkarar."""

    def test_manifest_real_entry_path_and_long_prompt_kept(self):
        entry = {"line_id": 0,
                 "path": "/tmp/out/song-bg-1.jpg",
                 "route": "cloudflare", "status": "ready",
                 "prompt": "ordinary young Indian man " * 30,
                 "line": "Abhi shok ke liye likhta hu"}
        out = sv._validate_photo_manifest([entry])
        self.assertEqual(out[0]["path"], entry["path"])
        self.assertEqual(out[0]["prompt"], entry["prompt"])

    def test_manifest_sensitive_key_redacted_plain_value(self):
        out = sv._validate_photo_manifest(
            [{"path": "a.jpg", "api_key": "hunter2value"}])
        self.assertEqual(out[0]["api_key"], "[REDACTED]")

    def test_manifest_sha256_kept(self):
        sha = "a" * 64
        out = sv._validate_photo_manifest([{"sha256": sha}])
        self.assertEqual(out[0]["sha256"], sha)

    def test_manifest_depth_and_nan_rejected(self):
        deep = {"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}}
        with self.assertRaises(ValueError):
            sv._validate_photo_manifest([deep])
        with self.assertRaises(ValueError):
            sv._validate_photo_manifest([{"x": float("nan")}])

    def test_manifest_bidi_in_prompt_rejected(self):
        with self.assertRaises(ValueError):
            sv._validate_photo_manifest([{"prompt": "a\u202eb"}])

    def test_missing_channel_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "a.wav")
            open(p, "wb").write(b"x" * 100)
            with self.assertRaises(ValueError):
                sv.render_song_outputs({"id": "j"}, ["a"], td, p)

    def test_assets_symlink_refused(self):
        # bgs injected + assets symlink bahar -> ValueError, bahar
        # koi file nahi likhi gayi
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            audio = os.path.join(td, "a.mp3")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "sine=frequency=220:duration=2",
                 "-c:a", "libmp3lame", audio], check=True)
            out = os.path.join(td, "out")
            os.makedirs(out)
            outside = os.path.join(td, "outside")
            os.makedirs(outside)
            os.symlink(outside, os.path.join(out, "assets"))
            with self.assertRaises(ValueError):
                sv.render_song_outputs(
                    {"id": "j", "channel": "snap",
                     "voice": True, "vocal_verified": True,
                     "lyric_alignment_verified": True},
                    ["Abhi shok ke liye likhta hu"], out, audio,
                    bgs=[Image.new("RGB", (64, 64), (10, 20, 30))],
                    bg_source="test")
            self.assertEqual(os.listdir(outside), [])

    def test_video_transitions_are_dissolves(self):
        graph, _total = sv._xfade_filter([2.0, 3.0, 4.0])
        self.assertIn("xfade=transition=dissolve:duration=0.3:offset=1.70", graph)
        self.assertIn("xfade=transition=dissolve:duration=0.3:offset=4.40", graph)
        self.assertNotIn("fadeblack", graph)

    def test_vertical_lyrics_fit_caption_safe_zone(self):
        import reel_factory as rf
        import safe_zones
        from PIL import Image, ImageDraw, ImageFont

        line = "Abhi shok ke liye likhta hu aur dil se gaata hu"
        boxes, size = sv._word_layout(line, 1080, 1920)
        font = ImageFont.truetype(rf.SERIF, size)
        probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        x0, y0, width, height = safe_zones.ZONES_9X16["caption"]
        for box in boxes:
            box_width = int(probe.textlength(box["word"], font=font)) + 2
            box_height = int(size * 1.2)
            self.assertTrue(safe_zones.check_box(
                (box["x"], box["y"], box_width, box_height), "9x16")["ok"])
            self.assertGreaterEqual(box["x"], x0)
            self.assertGreaterEqual(box["y"], y0)
            self.assertLessEqual(box["x"] + box_width, x0 + width)
            self.assertLessEqual(box["y"] + box_height, y0 + height)

    def test_vertical_pill_fits_safe_zone(self):
        import reel_factory as rf
        import safe_zones
        from PIL import ImageDraw, ImageFont

        label = "FrameWala  Gaana"
        sv._pill(Image.new("RGB", (1080, 1920)), label)
        font = ImageFont.truetype(rf.SANS, 40)
        text_width = ImageDraw.Draw(Image.new("RGB", (10, 10))).textlength(
            label, font=font)
        x0, y0, width, height = safe_zones.ZONES_9X16["safe"]
        self.assertTrue(safe_zones.check_box(
            (x0, y0, int(text_width) + 97, 72), "9x16")["ok"])

    def test_vertical_pill_scales_for_non_1080x1920(self):
        # Pill safe-zone origin 1080x1920 ke liye hai; chhote vertical
        # frame (720x1280) par same sx,sy factor se scale hona chahiye —
        # nahi toh pill 1080x1920 origin par hi banti (galat jagah).
        from PIL import Image

        label = "FrameWala  Gaana"
        frame = Image.new("RGB", (720, 1280))
        sv._pill(frame, label)

        # Accent dot (255,140,40) ke saare pixel — centroid = asal jagah.
        sx_all, sy_all = [], []
        px = frame.load()
        for y in range(frame.height):
            for x in range(frame.width):
                r, g, b = px[x, y]
                if abs(r - 255) <= 8 and abs(g - 140) <= 8 and abs(b - 40) <= 8:
                    sx_all.append(x)
                    sy_all.append(y)
        self.assertGreater(len(sx_all), 0, "accent dot nahi mila")
        cx = sum(sx_all) / len(sx_all)
        cy = sum(sy_all) / len(sy_all)
        # Scaled origin: safe (60,240) * (720/1080, 1280/1920) = (40,160);
        # dot centre ~ +38x, +36y se ~ (65,184). Phir bhi 1080x1920 dot
        # (98,276) se bahut door — scaling lagni chahiye.
        self.assertLess(cy, 230, f"dot y={cy:.1f} scaled nahi (unscaled ~276)")
        self.assertGreater(cx, 40, f"dot x={cx:.1f} off")
        self.assertLess(cx, 90, f"dot x={cx:.1f} off")


if __name__ == "__main__":
    unittest.main()

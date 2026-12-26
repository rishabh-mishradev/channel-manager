"""27 Dec: caption asal timing + image quality gate ke test."""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import caption_timing as ct
import image_quality_gate as iqg


def _payload(words):
    return json.dumps({"Metadata": [
        {"Type": "WordBoundary",
         "Data": {"Offset": int(s * 10_000_000),
                  "Duration": int(d * 10_000_000),
                  "text": {"Text": t}}}
        for t, s, d in words]})


class CaptionTimingTest(unittest.TestCase):
    def test_tick_conversion(self):
        out = ct.parse_boundary_payload(
            _payload([("ek", 0.5, 0.25), ("do", 1.0, 0.5)]))
        self.assertEqual(out[0]["start"], 0.5)
        self.assertEqual(out[0]["end"], 0.75)
        self.assertEqual(out[1]["end"], 1.5)

    def test_garbage_payload_khaali(self):
        self.assertEqual(ct.parse_boundary_payload("nahi json"), [])
        self.assertEqual(ct.parse_boundary_payload("{}"), [])

    def test_align_barabar_ginati_asal(self):
        b = ct.parse_boundary_payload(
            _payload([("ek", 0.5, 0.3), ("do", 0.9, 0.4)]))
        timings, src = ct.align_to_line("ek do", b, trim_offset=0.2)
        self.assertEqual(src, "edge-word-boundary")
        self.assertAlmostEqual(timings[0]["start"], 0.3)
        self.assertAlmostEqual(timings[1]["end"], 1.1)

    def test_align_ginati_alag_window_asal(self):
        b = ct.parse_boundary_payload(
            _payload([("ekdo", 0.5, 1.0)]))
        timings, src = ct.align_to_line("ek do teen", b)
        self.assertEqual(src, "edge-window-estimate-split")
        self.assertAlmostEqual(timings[0]["start"], 0.5)
        self.assertAlmostEqual(timings[-1]["end"], 1.5)

    def test_sidecar_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            mp3 = os.path.join(d, "a.mp3")
            with open(mp3 + ".words.json", "w") as f:
                json.dump({"words": [{"text": "ek", "start": 0.1,
                                      "end": 0.4}]}, f)
            self.assertEqual(len(ct.load_sidecar(mp3)), 1)
            self.assertEqual(ct.load_sidecar(
                os.path.join(d, "nahi.mp3")), [])


def _img_bytes(kind):
    from PIL import Image
    import random
    if kind == "blank_white":
        im = Image.new("RGB", (576, 1024), (255, 255, 255))
    elif kind == "blank_black":
        im = Image.new("RGB", (576, 1024), (0, 0, 0))
    elif kind == "photo_like":
        rnd = random.Random(7)
        im = Image.new("RGB", (576, 1024))
        px = im.load()
        for y in range(1024):
            for x in range(576):
                base = 90 + (x * 120 // 576) + (y * 60 // 1024)
                n = rnd.randint(-35, 35)
                px[x, y] = (max(0, min(255, base + n)),
                            max(0, min(255, base - 20 + n)),
                            max(0, min(255, 160 - base // 2 + n)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class ImageGateTest(unittest.TestCase):
    def test_blank_safed_hard(self):
        self.assertEqual(
            iqg.assess_image(_img_bytes("blank_white"))["verdict"],
            "hard")

    def test_blank_kaala_hard(self):
        self.assertEqual(
            iqg.assess_image(_img_bytes("blank_black"))["verdict"],
            "hard")

    def test_photo_jaisi_ok(self):
        r = iqg.assess_image(_img_bytes("photo_like"))
        self.assertEqual(r["verdict"], "ok", r)

    def test_kharab_bytes_hard(self):
        self.assertEqual(iqg.assess_image(b"nahi")["verdict"], "hard")
        self.assertEqual(iqg.assess_image(b"")["verdict"], "hard")


if __name__ == "__main__":
    unittest.main()

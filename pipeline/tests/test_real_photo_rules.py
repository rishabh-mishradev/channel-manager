"""Rishabh pakka 14 Dec: painting bilkul nahi, har photo real-life."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images, reel_factory as rf
from channel_formats import check_format
from real_photo_rules import (banned_style_in, ensure_real_photo_prompt,
                              validate_real_photo_prompt)

SUBJECTS = [
    "young Indian boy and girl standing at a bus stop in the evening",
    "an old Indian man and woman sitting outside their home",
    "a street dog and a cow near a village road",
    "a peepal tree and green plants beside a river",
    "a red car and a city bus on a wet Indian road",
]

class RealPhotoRules(unittest.TestCase):
    def test_har_subject_real_life_photo(self):
        for scene in SUBJECTS:
            p = ensure_real_photo_prompt(scene)
            self.assertIn("real-life photograph of the exact subject", p)
            self.assertNotIn("painting", p.lower())  # banned shabd prompt mein nahi
            self.assertNotIn("anime", p.lower())
            self.assertNotIn("cartoon", p.lower())
            self.assertIn("only the people described", p)
            # style ek hi baar lage, dobara chipke nahi
            self.assertEqual(ensure_real_photo_prompt(p), p)

    def test_banned_style_prompt_reject(self):
        for bad in ("a painting of a couple", "anime girl at a station",
                    "cartoon dog in a park", "watercolor tree by a river",
                    "CGI car on a road", "digital art bus in a city",
                    "illustration of an old woman"):
            with self.assertRaises(ValueError, msg=bad):
                validate_real_photo_prompt(bad)
            with self.assertRaises(ValueError, msg=bad):
                ensure_real_photo_prompt(bad)
        # manahi wali baat positive maang nahi hai
        self.assertIsNone(banned_style_in("real photo, not a painting, "
                                          "painting BAN, no cartoon"))

    def test_generate_hamesha_real_prompt_bhejta_hai(self):
        seen = {}
        def fake_route(prompt, seed=42):
            seen["prompt"] = prompt
            from PIL import Image
            import io, random
            rnd = random.Random(1)
            img = Image.new("RGB", (270, 480))
            img.putdata([(rnd.randrange(256), rnd.randrange(256),
                          rnd.randrange(256))
                         for _ in range(270 * 480)])
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=95)
            return buf.getvalue()
        old = gen_images.ROUTES
        old_known = dict(gen_images._KNOWN_ROUTE_FNS)
        # batch22: generate() sirf known route + asal fn identity chalata
        # hai; test fake ko known table mein bhi register karo.
        gen_images.ROUTES = [("cloudflare", fake_route)]
        gen_images._KNOWN_ROUTE_FNS["cloudflare"] = fake_route
        try:
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, "dog.jpg")
                # caller ne style diya hi nahi — phir bhi real-life lagega
                gen_images.generate("a street dog near a peepal tree", out)
                self.assertIn("real-life photograph", seen["prompt"])
                self.assertTrue(os.path.getsize(out) > 5000)
                # B5 (24 Dec): banned shabd sanitize hokar saaf
                # prompt route tak jayega, crash nahi; banned
                # maang model tak kabhi nahi. Direct route fn
                # gate ab bhi reject karta hai (sakhti wahi).
                seen.clear()
                gen_images.generate("anime dog in a park", out)
                self.assertNotIn("anime", seen["prompt"].lower())
                with self.assertRaises(ValueError):
                    gen_images.cloudflare("anime dog", seed=1)
        finally:
            gen_images.ROUTES = old
            gen_images._KNOWN_ROUTE_FNS.clear()
            gen_images._KNOWN_ROUTE_FNS.update(old_known)

    def test_check_format_roop_bhi_pakde(self):
        self.assertTrue(check_format("snap", "real_life_photo"))
        for ch in ("snap", "ramtech", "editing"):
            for fmt in ("painting", "Painting Style", "anime_visual",
                        "cartoon-photo", "illustration", "CGI render"):
                with self.assertRaises(ValueError, msg=(ch, fmt)):
                    check_format(ch, fmt)

    def test_quality_gate_drawn_painting_source_reject(self):
        from PIL import Image
        imgs = [Image.effect_noise((1080, 1920), 60).convert("RGB")
                for _ in range(4)]
        meta = {"voice": True, "mix_peak": 0.9, "bed_peak_dbfs": -26,
                "voice_line_durations": [2.0, 2.0, 2.0, 2.0]}
        for src in ("per-line photo: drawn-fallback x4",
                    "hero-painting via pollinations",
                    "anime visual x4", "stock photo x4"):
            gate = rf.quality_gate(imgs, rf.SHAYARI, "shayari", meta,
                                   bg_source=src)
            self.assertFalse(gate["ok"], src)
            self.assertTrue(any("asal normal photo nahi" in r
                                for r in gate["reasons"]), src)
        gate = rf.quality_gate(
            imgs, rf.SHAYARI, "shayari", meta,
            bg_source="per-line photo: generated-line-photo via cloudflare x4",
            photo_manifest=[
                {"line_id": i, "line": line, "status": "ready",
                 "route": "cloudflare",
                 "provider": "cloudflare-workers-ai",
                 "model": "flux-2-klein-4b",
                 "sha256": rf.photo_review_key(imgs[i]),
                 "prompt_sha256": __import__("hashlib").sha256(
                     __import__("gen_images")._subject_lock_prompt(
                         rf.line_prompt("shayari", i, line)
                     ).encode("utf-8")).hexdigest(),
                 "prompt": rf.line_prompt("shayari", i, line)}
                for i, line in enumerate(rf.SHAYARI)],
            visual_reviews=[
                {"line_id": i, "image_sha256": rf.photo_review_key(imgs[i]),
                 "subject_match": True, "photorealistic": True,
                 "face_status": "not_present", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}
                for i in range(len(imgs))])
        self.assertTrue(gate["ok"], gate["reasons"])

    def test_line_prompts_real_life(self):
        for kind in ("song", "shayari", "bakchodi"):
            for i in range(4):
                line = f"line-specific moment {kind} {i}"
                p = rf.line_prompt(kind, i, line)
                self.assertIn("real-life photograph", p)
                self.assertIn("fully clothed in modest", p)
                self.assertIn(line, p)
                self.assertIn("same adult Indian", p)
                self.assertIsNone(banned_style_in(p), p)

    def test_app_aur_deploy_mein_painting_allowed_nahi(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        for rel in ("app.js", "deploy/app.js"):
            src = open(os.path.join(root, rel), encoding="utf-8").read()
            self.assertIn("real-life photo", src, rel)
            self.assertNotIn("Painting/AI visual chalega", src, rel)
            for w in ('"painting"', '"anime"', '"cartoon"'):
                self.assertIn(w, src, (rel, w))

if __name__ == "__main__":
    unittest.main()


class DraftRouteGate(unittest.TestCase):
    """14 Dec: Pollinations/OVH/route-unknown painting-jaisi tasveer
    dete hain — unki reel preview-ready nahi hogi."""
    def test_draft_routes_blocked_cloudflare_pass(self):
        import reel_factory as rf
        from PIL import Image
        imgs = [Image.effect_noise((576, 1024), 60).convert("RGB")] * 4
        meta = {"voice": True, "mix_peak": 0.7, "bed_peak_dbfs": -26,
                "voice_line_durations": [2.0, 2.0, 2.0, 2.0]}
        for src in ("per-line photo: generated-line-photo via pollinations x4",
                    "per-line photo: generated-line-photo via ovh-sdxl x4",
                    "per-line photo: cached-line-photo via route-unknown x4"):
            gate = rf.quality_gate(imgs, rf.SHAYARI, "shayari", meta,
                                   bg_source=src)
            self.assertFalse(gate["ok"], src)
        gate = rf.quality_gate(
            imgs, rf.SHAYARI, "shayari", meta,
            bg_source="per-line photo: cached-line-photo via cloudflare x4",
            visual_reviews=[
                {"line_id": i, "image_sha256": rf.photo_review_key(imgs[i]),
                 "subject_match": True, "photorealistic": True,
                 "face_status": "not_present", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}
                for i in range(len(imgs))])
        self.assertTrue(gate["ok"], gate["reasons"])

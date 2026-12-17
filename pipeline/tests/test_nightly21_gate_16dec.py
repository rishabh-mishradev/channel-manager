"""Nightly21: gate wajah log tak, same-job retry aage, photo lyrics."""
import hashlib
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_integration as ni
import generation_jobs as gj

# gate blocked wajah propagate
orig = ni._get_manifest_gate
ni._get_manifest_gate = lambda: (lambda *a, **k: {
    "ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
    "wajah": "legacy signature match", "allowed": False,
    "matched_creative_id": "dusra-job"})
try:
    r = ni.reserve_before_generation(
        {"noveltyReservations": []},
        {"script": "kuch shabd yahan", "title": "T"}, "snap", "job1",
        "2026-12-16T00:00:00Z")
    assert not r["ok"] and "legacy" in str(r["message"]), r
    # same job retry: gate takraav apne record se ho toh aage
    ni._get_manifest_gate = lambda: (lambda *a, **k: {
        "ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
        "wajah": "legacy signature match", "allowed": False,
        "matched_creative_id": "job1"})
    r2 = ni.reserve_before_generation(
        {"noveltyReservations": []},
        {"script": "kuch shabd yahan", "title": "T"}, "snap", "job1",
        "2026-12-16T00:00:00Z")
    assert r2.get("ok") or "legacy" not in str(r2.get("message")), r2
finally:
    ni._get_manifest_gate = orig

# Photo caption lyrics priority; fake renderer writes a real 1080x1350 JPEG,
# so provider/source/final-file provenance remains enforced.
captured = {}
orig_img = gj._run_image
import channel_formats
orig_render = channel_formats.render_photo_post
import gen_images
from PIL import Image, ImageDraw
with tempfile.TemporaryDirectory() as td:
    src = os.path.join(td, "x.jpg")
    im = Image.new("RGB", (900, 1200), (40, 75, 110))
    draw = ImageDraw.Draw(im)
    for y in range(0, 1200, 30):
        draw.line((0, y, 900, y), fill=(80 + y % 120, 110, 140), width=8)
    im.save(src, "JPEG", quality=92)
    def _fake_image(item, out, env):
        raw = open(src, "rb").read()
        prompt = str(item.get("image_prompt") or item.get("prompt")
                     or item.get("topic") or item.get("title") or "")
        proof = {
            "version": 1, "verified": True, "source": "generated",
            "route": "cloudflare", "model": "test-photo-model",
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "source_bytes": len(raw), "source_width": 900,
            "source_height": 1200,
            "prompt_sha256": hashlib.sha256(
                gen_images.scene_prompt(prompt).encode("utf-8")).hexdigest(),
            "seed": 42,
        }
        return {"generation_status": "done", "file": src,
                "route": "cloudflare", "image_route": "cloudflare",
                "image_model": "test-photo-model", "image_route_proof": proof}
    gj._run_image = _fake_image
    def _fake_render(**kw):
        captured.update(kw)
        out = os.path.join(td, "y.jpg")
        canvas = Image.new("RGB", (1080, 1350), (30, 30, 40))
        painter = ImageDraw.Draw(canvas)
        lines = kw["caption"].splitlines()
        for i, line in enumerate(lines):
            painter.text((120, 1050 + i * 55), line, fill=(255, 255, 255))
        canvas.save(out, "JPEG", quality=92)
        raw = open(out, "rb").read()
        return {"status": "ok", "output_path": out,
                "novelty_hash": hashlib.sha256(raw).hexdigest(),
                "dimensions": [1080, 1350], "contrast_ratio": 5.0,
                "caption_lines": lines}
    channel_formats.render_photo_post = _fake_render
    import reel_factory as _rf21
    _orig_produce21 = _rf21.produce_visual_reviews_detailed
    _rf21.produce_visual_reviews_detailed = lambda *a, **k: ([{
        "line_id": 0, "line": a[1][0], "image_sha256": "a" * 64,
        "subject_match": True, "photorealistic": True,
        "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True,
        "route": "gemini", "reason": ""}], "")
    try:
        r = gj._run_photo_post(
            {"channel": "snap", "title": "Gaana reel", "kind": "photo_post",
             "lyrics": "Abhi shok ke liye likhta hu\nKabhi jarurat ban jayegi"},
            td, {})
        assert "Abhi shok" in captured["caption"], captured
        assert r["generation_status"] == "done", r
        assert r.get("image_route") == "cloudflare"
        assert r.get("image_route_proof", {}).get("final_width") == 1080
    finally:
        gj._run_image = orig_img
        channel_formats.render_photo_post = orig_render
        _rf21.produce_visual_reviews_detailed = _orig_produce21
print("nightly21 gate+lyrics PASS")

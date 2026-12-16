"""Nightly21: gate wajah log tak, same-job retry aage, photo lyrics."""
import os, sys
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

# photo caption lyrics priority (render mock se caption pakdo)
captured = {}
orig_img, orig_render = gj._run_image, None
import channel_formats
orig_render = channel_formats.render_photo_post
gj._run_image = lambda item, out, env: {"generation_status": "done", "file": "/tmp/x.jpg", "route": "cloudflare"}
def fake_render(**kw):
    captured.update(kw)
    output_path = os.path.join(tempfile.gettempdir(), "nightly21-photo-proof.jpg")
    from PIL import Image
    Image.new("RGB", (1080, 1350), (45, 55, 75)).save(output_path, "JPEG")
    return {"status": "ok", "output_path": output_path,
            "novelty_hash": "a" * 64, "dimensions": [1080, 1350],
            "contrast_ratio": 5.0}
channel_formats.render_photo_post = fake_render
try:
    r = gj._run_photo_post(
        {"channel": "snap", "title": "Gaana reel", "kind": "photo_post",
         "lyrics": "Abhi shok ke liye likhta hu\nKabhi jarurat ban jayegi"},
        "/tmp", {})
    assert "Abhi shok" in captured["caption"], captured
    assert r["generation_status"] == "done", r
    assert r.get("image_route") == "cloudflare", r
    assert r.get("photo_caption") == "Abhi shok ke liye likhta hu\nKabhi jarurat ban jayegi", r
finally:
    gj._run_image = orig_img
    channel_formats.render_photo_post = orig_render
print("nightly21 gate+lyrics PASS")

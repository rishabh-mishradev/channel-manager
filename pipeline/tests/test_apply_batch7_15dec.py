"""Apply batch 7 (15 Dec): Phase4 WP1-4 + legacy guard/paths.
Offline, zero network."""
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images
import generation_jobs as gj
import ramtech_p0 as rp
import reel_factory as rf

PASS = []


def ok(name, cond):
    assert cond, name
    PASS.append(name)


def main():
    # WP2c line_prompt distinct 24/kind, painting shabd nahi
    from real_photo_rules import banned_style_in
    for kind in ("shayari", "song", "bakchodi"):
        prompts = [rf.line_prompt(kind, i) for i in range(24)]
        ok(f"line_prompt distinct {kind}", len(set(prompts)) == 24)
        ok(f"line_prompt saaf {kind}",
           all(banned_style_in(p) is None for p in prompts))

    # WP2a draft routes default band
    calls = []
    def fake(name):
        def fn(prompt, seed=42):
            calls.append(name)
            raise RuntimeError("route down")
        return fn
    old_routes = gen_images.ROUTES
    old_known = dict(gen_images._KNOWN_ROUTE_FNS)
    gen_images.ROUTES = [("cloudflare", fake("cloudflare")),
                         ("pollinations", fake("pollinations")),
                         ("ovh-sdxl", fake("ovh-sdxl"))]
    # batch22: tamper-identity jaanch — test fake known table mein bhi
    gen_images._KNOWN_ROUTE_FNS.update(dict(gen_images.ROUTES))
    os.environ.pop("REEL_FACTORY_DRAFT_ROUTES", None)
    try:
        with tempfile.TemporaryDirectory() as d:
            try:
                gen_images.generate("a street dog", os.path.join(d, "x.jpg"))
            except RuntimeError:
                pass
    finally:
        gen_images.ROUTES = old_routes
        gen_images._KNOWN_ROUTE_FNS.clear()
        gen_images._KNOWN_ROUTE_FNS.update(old_known)
    ok("draft route call nahi hue", calls == ["cloudflare"])

    # WP2b geometry
    from PIL import Image
    def img_bytes(w, h):
        buf = io.BytesIO()
        Image.effect_noise((w, h), 60).convert("RGB").save(buf, "JPEG")
        return buf.getvalue()
    ok("geometry portrait pass",
       gen_images._check_geometry(img_bytes(576, 1024), 768, 1344))
    try:
        gen_images._check_geometry(img_bytes(1024, 1024), 768, 1344)
        ok("geometry square portrait fail", False)
    except ValueError:
        ok("geometry square portrait fail", True)
    try:
        gen_images._check_geometry(b"not an image", 768, 1344)
        ok("geometry corrupt fail-closed", False)
    except ValueError:
        ok("geometry corrupt fail-closed", True)

    # WP3 quality gate voice dono kind
    imgs = [Image.effect_noise((576, 1024), 60).convert("RGB")] * 4
    meta = {"voice": True, "mix_peak": 0.7, "bed_peak_dbfs": -26,
            "voice_line_durations": [2.0] * 4,
            "voice_offsets": [0.35, 3.0, 6.0, 9.0]}
    for kind, lines in (("shayari", rf.SHAYARI),
                        ("bakchodi", ["Exam kal hai bhai", "Syllabus aaj khula",
                                      "Notes dost ke paas", "Neend meri gayab"])):
        ok(f"quality {kind} voice pass",
           rf.quality_gate(
               imgs, lines, kind, meta,
               bg_source="per-line photo via cloudflare",
               visual_reviews=[
                   {"line_id": i,
                    "image_sha256": rf.photo_review_key(imgs[i]),
                    "subject_match": True, "photorealistic": True,
                    "face_status": "not_present", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
                    "natural_appearance": True, "anatomy_ok": True,
                    "text_free": True}
                   for i in range(len(imgs))])["ok"])
        ok(f"quality {kind} bina voice fail",
           not rf.quality_gate(imgs, lines, kind, {"voice": False})["ok"])
        bad = dict(meta, voice_line_durations=[2.0] * 3)
        ok(f"quality {kind} duration count fail",
           not rf.quality_gate(imgs, lines, kind, bad)["ok"])
    bad_off = dict(meta, voice_offsets=[0.35, 0.35, 6.0, 9.0])
    ok("quality offsets na badhe fail",
       not rf.quality_gate(imgs, rf.SHAYARI, "shayari", bad_off)["ok"])

    # WP4 quality mockup block ramtech/editing
    for kind in ("ramtech", "editing"):
        g = rf.quality_gate(imgs, ["a b", "c d", "e f", "g h"], kind,
                            bg_source="drawn-motion-graphics MOCKUP")
        ok(f"quality {kind} mockup block", not g["ok"])

    # WP4 ramtech gate asal file lazmi
    ok("ramtech flag akela hold",
       rp.gate({"channel": "ramtech", "title": "Cafe",
                "real_demo": True})["status"] == "hold")
    ok("ramtech label akela hold",
       rp.gate({"channel": "ramtech", "title": "Cafe",
                "visual_source": "screenshot"})["status"] == "hold")
    ok("ramtech nakli path hold",
       rp.gate({"channel": "ramtech", "title": "Cafe",
                "screenshot": "/nonexistent/shot.png"})["status"] == "hold")
    _fd, _shot = tempfile.mkstemp(suffix=".png")
    with os.fdopen(_fd, "wb") as _f:
        _f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    ok("ramtech asal file ok",
       rp.gate({"channel": "ramtech", "title": "Cafe",
                "screenshot": _shot})["ok"])
    ok("ramtech 72h blocked",
       rp.gate({"channel": "ramtech", "title": "72 ghante mein live",
                "screenshot": __file__})["status"] == "blocked")

    # WP4 direct ramtech: run78 design — generation par concept
    # field bhar kar gate pass, HOLD par atka nahi (label visual par
    # asal lagta hai). Bina label gate ab bhi HOLD (upar parkha).
    _rt = {"id": "rt1", "channel": "ramtech",
           "reel_kind": "ramtech", "title": "Cafe demo"}
    gj._ensure_ramtech_concept_fields(_rt)
    ok("direct ramtech concept gate pass",
       rp.gate(_rt)["ok"] is True
       and _rt["concept_label"] == "concept demo")

    # WP1 snap history andar, plan result mein (render stub)
    seen = {}
    orig_render = rf.render_with_meta
    orig_probe = None
    import media_probe
    def fake_render(job, lines, out_dir, audio_path=None):
        seen["snap_history"] = job.get("snap_history")
        seen["snap_plan"] = job.get("snap_plan")
        path = os.path.join(out_dir, "reel.mp4")
        os.makedirs(out_dir, exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x" * 100)
        return {"status": "preview-ready", "file": path,
                "background_source": "per-line photo via cloudflare",
                "duration_sec": 10}
    rf.render_with_meta = fake_render
    # _run_reel probe_media local import karta hai — media_probe patch
    orig_probe = media_probe.probe_media
    media_probe.probe_media = lambda f: {"ok": True}
    try:
        with tempfile.TemporaryDirectory() as d:
            hist = [{"combo_key": "purana", "script_sig": "a"}]
            r = gj._run_reel(
                {"id": "snap1", "channel": "snap", "reel_kind": "shayari",
                 "lines": list(rf.SHAYARI), "snap_history": hist,
                 "topic": "mohabbat"}, d, {})
    finally:
        rf.render_with_meta = orig_render
        media_probe.probe_media = orig_probe
    ok("snap history job mein gayi", seen.get("snap_history") == hist)
    ok("snap plan bana", isinstance(seen.get("snap_plan"), dict)
       and bool(seen["snap_plan"].get("combo_key")))
    ok("snap plan result mein", r.get("generation_status") == "done"
       and isinstance(r.get("snap_plan"), dict)
       and r["snap_plan"].get("combo_key"))

    # legacy guard 21 script par, make_reel par nahi
    pipe = os.path.join(os.path.dirname(__file__), "..")
    import legacy_guard
    for name in legacy_guard.LEGACY_SCRIPTS:
        src = open(os.path.join(pipe, name), encoding="utf-8").read()
        ok(f"guard {name}", "require_legacy_optin" in src)
    src = open(os.path.join(pipe, "make_reel.py"), encoding="utf-8").read()
    ok("make_reel guard hai (15 Dec storage niyam)", "require_legacy_optin" in src)
    for name in ("make_snapbakchod_sample.py",
                 "make_snapbakchod_comedy_sample.py",
                 "make_snapbakchod_v2.py", "make_snapbakchod_v3.py"):
        src = open(os.path.join(pipe, name), encoding="utf-8").read()
        ok(f"safe_fetch {name}", "safe_fetch" in src
           and "urlopen" not in src.split("def fetch")[1].split("def ")[0])

    print(f"test_apply_batch7_15dec PASS {len(PASS)}/{len(PASS)}")


if __name__ == "__main__":
    main()

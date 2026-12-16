## Code Block 1: `_run_thumbnail` replacement

```python
def _run_thumbnail(item, out_dir, env):
    """Thumbnail asal mein: title text Pillow se crisp, background
    Snap par FLUX asal photo (variant C), RamTech/Editing par AI bg
    BAN hai isliye asal screenshot (bg_path) ya brand-rang variant.
    FLUX na mile toh A/B variant phir bhi banta hai par route/note
    mein saaf likhta hai ki FLUX nahi chala — jhootha FLUX daava nahi.
    item.require_flux=true ho toh FLUX bina blocked."""
    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")
    title = str(item.get("thumbnail_title") or item.get("hook_line")
                or item.get("title") or item.get("topic") or "").strip()
    # Nightly IDEA title ke peeche channel naam hota hai — thumbnail
    # par woh dohra nahi chahiye.
    suffix = f" | {supabase_sync.CHANNEL_NAMES[channel]}"
    if title.endswith(suffix):
        title = title[:-len(suffix)].strip()
    if not title:
        return _blocked("thumbnail title khaali hai — thumbnail_title/"
                        "hook_line/title do")
    os.makedirs(out_dir, exist_ok=True)

    bg_path, bg_route, bg_note = None, "", ""
    given_bg = item.get("bg_path") or item.get("background_path")
    if given_bg and os.path.isfile(str(given_bg)):
        bg_path, bg_route = str(given_bg), "asal-screenshot"
    elif channel == "snap":
        scene = (item.get("image_prompt") or item.get("topic")
                 or title)
        bg_path, bg_route_or_err = _flux_bg(scene, out_dir, env)
        if bg_path:
            bg_route = f"{bg_route_or_err}-flux"
        else:
            bg_note = bg_route_or_err
    else:
        bg_note = (f"{supabase_sync.CHANNEL_NAMES[channel]} par FLUX/AI "
                   "background niyam se band hai (asal demo/before-after "
                   "chahiye) — bg_path mein asal screenshot do toh "
                   "variant C usi par banega")

    if not bg_path and item.get("require_flux"):
        return _blocked("FLUX thumbnail maanga tha par bg nahi bana: "
                        + bg_note)

    import thumbnail_engine
    variants = thumbnail_engine.ab_variants(title, channel, out_dir,
                                            bg_image=bg_path)
    if not variants:
        return _blocked("thumbnail variant ek bhi nahi bana")

    main = next((v for v in variants if v["variant"] == "C"),
                variants[0])

    route = (f"{bg_route}+thumbnail-engine" if bg_path
             else "pillow-thumbnail-engine (FLUX nahi chala)")
    note = (f"thumbnail {main['variant']} variant, kul "
            f"{len(variants)} A/B/C artifact mein"
            + (f"; {bg_note}" if bg_note else ""))

    # A/B/C sabhi variants ke paths ko relevant extra data ke saath bhejo.
    variants_extra = []
    for v in variants:
        var_extra = {
            "variant": v["variant"],
            "artifact": os.path.basename(v["path"]),
            "bytes": v["bytes"],
            "contrast": v["contrast_text_bg"],
        }
        if v.get("safe_zone"):
            var_extra["safe_zone"] = v["safe_zone"]
        if v.get("font_size"):
            var_extra["font_size"] = v["font_size"]
        if v.get("lines"):
            var_extra["lines"] = v["lines"]
        variants_extra.append(var_extra)

    return _done(main["path"], os.path.basename(main["path"]),
                 {"route": route, "generation_note": note,
                  "thumbnail_variants": variants_extra})
```

## Code Block 2: Unittest file

```python
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import json

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import module under test (adjust to actual module name if needed)
import importlib
gen_jobs = importlib.import_module("generation_jobs")

# Patch helpers imported inside the module if they are imported at module top.
# If helpers are imported ins top, we can monkeypatch module attributes directly.
import supabase_sync
import thumbnail_engine
from PIL import Image

# Minimal stub helpers for tests that don't touch real filesystem.
def fake_blocked(msg):
    return {"generation_status": "blocked", "blocked_reason": msg}

def fake_done(path, artifact, extra):
    return {"generation_status": "done", "artifact": artifact,
            "path": path, **extra}

class TestRunThumbnail(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        # Replace helpers with stubs.
        gen_jobs._blocked = fake_blocked
        gen_jobs._done = fake_done
        # Use stub flux bg that returns None.
        gen_jobs._flux_bg = MagicMock(return_value=(None, "flux err"))
        # Create dummy bg file.
        self.bg_file = os.path.join(self.tempdir, "bg.png")
        image = Image.new("RGB", (100, 100), "blue")
        image.save(self.bg_file)
        # Patch ab_variants to return controlled variants.
        self.mock_variants = [
            {"path": os.path.join(self.tempdir, "a.png"),
             "variant": "A", "size": (1280, 720), "font": "f",
             "font_size": 40, "lines": 2, "contrast_text_bg": 1.2,
             "safe_zone": {"ok": True, "violations": []},
             "bytes": 123, "html": "<p>a</p>"},
            {"path": os.path.join(self.tempdir, "c.png"),
             "variant": "C", "size": (1280, 720), "font": "f",
             "font_size": 50, "lines": 3, "contrast_text_bg": 1.5,
             "safe_zone": {"ok": False, "violations": ["bottom"]},
             "bytes": 456, "html": "<p>c</p>"},
        ]
        self.patcher = patch.object(thumbnail_engine, "ab_variants",
                                    return_value=self.mock_variants)
        self.mock_ab = self.patcher.start()

    def tearDown(self):
        self.patcher.stop()

    def test_channel_invalid(self):
        result = gen_jobs._run_thumbnail({"channel": "xyz"}, self.tempdir, {})
        self.assertEqual(result["generation_status"], "blocked")

    def test_title_missing(self):
        result = gen_jobs._run_thumbnail({"channel": "snap"}, self.tempdir, {})
        self.assertEqual(result["generation_status"], "blocked")

    def test_title_suffix_stripped(self):
        item = {"channel": "snap", "title": "Hi | Snap"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        called_title = self.mock_ab.call_args[0][0]
        self.assertEqual(called_title, "Hi")

    def test_snap_flux_success(self):
        gen_jobs._flux_bg = MagicMock(return_value=(
            os.path.join(self.tempdir, "flux.png"), "snap"))
        item = {"channel": "snap", "title": "Hello"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertEqual(result["generation_status"], "done")
        self.assertIn("snap-flux+thumbnail-engine", result["route"])

    def test_snap_flux_fallback(self):
        # flux returns None -> fallback note.
        item = {"channel": "snap", "title": "Hello"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertEqual(result["generation_status"], "done")
        self.assertIn("FLUX nahi chala", result["route"])
        self.assertIn("flux err", result["generation_note"])

    def test_require_flux_without_bg(self):
        item = {"channel": "snap", "title": "Hello",
                "require_flux": True}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertEqual(result["generation_status"], "blocked")

    def test_ramtech_uses_given_bg(self):
        item = {"channel": "ramtech", "title": "Hello",
                "bg_path": self.bg_file}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertIn("asal-screenshot+thumbnail-engine", result["route"])

    def test_ramtech_no_bg_makes_note(self):
        item = {"channel": "ramtech", "title": "Hello"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertIn("niyam se band", result["generation_note"])

    def test_main_variant_c_default(self):
        item = {"channel": "snap", "title": "Hello"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertEqual(result["artifact"], "c.png")
        variants = result["thumbnail_variants"]
        self.assertEqual(len(variants), 2)
        self.assertEqual(variants[1]["variant"], "C")
        self.assertIn("safe_zone", variants[1])
        self.assertIn("font_size", variants[1])
        self.assertIn("lines", variants[1])

    def test_no_variants_blocked(self):
        self.mock_ab.return_value = []
        item = {"channel": "snap", "title": "Hello"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertEqual(result["generation_status"], "blocked")

    def test_given_bg_not_file_ignored(self):
        item = {"channel": "ramtech", "title": "Hello",
                "bg_path": "/nonexistent/bg.png"}
        result = gen_jobs._run_thumbnail(item, self.tempdir, {})
        self.assertIn("niyam se band", result["generation_note"])

if __name__ == "__main__":
    unittest.main()
```
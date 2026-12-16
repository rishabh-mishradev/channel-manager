# Mercury Defect4 — generation_jobs._run_template acceptance gate (15 Dec 05:40 IST)

Mercury 8,729 token. Naya gap: _run_template bina probe_media acceptance ke _done deta tha (silent/wrong template output pass), jabki _run_reel gate lagata hai. Nuance: ken_burns/hook_card silent-by-design hain, blanket gate unhe galat block karta — isliye audio-expected (loudnorm ya audio_path) par probe_media, silent par duration/has_video sanity.

## Muse jaanch (asal exec)
- Function logic sahi: asal generation_jobs copy mein function badal kar Mercury tests chalaye — 8/8 PASS (loudnorm fail blocked+file/artifact/probe, loudnorm ok done, concat+audio fail blocked, concat bina audio silent done probe_media bina chale, hook_card silent done, has_video False blocked, probe_media raise blocked crash nahi, unknown blocked).
- Chook: test file jaisa aaya waisa FAIL — `from channel_manager import _run_template` galat hai, asal module generation_jobs hai (import sudhaar ke baad hi 8/8). Function mein probe_media non-dict return kare toh probe.get crash (asal probe_media hamesha dict deta hai, isliye chhoti chook), aur silent path par negative duration truthy hokar pass ho jayega.
- Draft lagbhag apply-ready (test import sudhaar ke saath), asal pipeline mein apply abhi nahi. Kuch post nahi hua, posting taale band.

## Mercury draft (jaisa aaya)
Replacement `_run_template` function:

```python
def _run_template(item, out_dir, env):
    """kind=template: clip_engine registry (FFmpeg) / Whisper caption /
    Remotion. Item fields: template (naam), image/raw/edited/video/
    audio_path/clips/screenshots/title/words/composition/props —
    runner-local path hone chahiye (state mein file path tabhi kaam
    karega jab file usi runner par ho; na ho toh blocked + wajah)."""
    import clip_engine
    name = str(item.get("template") or item.get("generation_kind")
               or item.get("kind") or "").strip().lower()
    if name in ("caption", "word_caption"):
        name = "word_caption"
    if name not in clip_engine.TEMPLATES:
        return _blocked(
            f"template {name!r} nahi hai — "
            f"{sorted(clip_engine.TEMPLATES)} mein se do")
    kw = {}
    for field in ("image", "raw", "edited", "video", "audio_path",
                  "clips", "screenshots", "title", "subtitle", "words",
                  "composition", "props", "seconds"):
        if item.get(field) not in (None, ""):
            kw[field] = item[field]
    # file wale field asal mein hain ya nahi — pehle saaf jaanch
    for field in ("image", "raw", "edited", "video"):
        if field in kw and not os.path.isfile(str(kw[field])):
            return _blocked(
                f"template {name}: {field} file runner par nahi mili "
                f"({kw[field]}) — file pehle generation/artifact se "
                "yahan lao, state mein sirf path likhne se file nahi aati")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{item.get('id') or 'template'}.mp4")
    try:
        r = clip_engine.render_template(name, out, **kw)
    except Exception as e:  # noqa: BLE001
        return _blocked(f"template {name} fail: {e}"[:300])

    # Defensive: render_template must return a dict with "file"
    if not isinstance(r, dict) or not r.get("file"):
        return _blocked(f"template {name} returned invalid result")

    bname = os.path.basename(out)

    def blocked_with(wajah, probe):
        blk = _blocked(wajah)
        blk["file"] = r["file"]
        blk["artifact"] = bname
        blk["probe"] = probe
        return blk

    audio_expected = (name == "loudnorm") or bool(kw.get("audio_path"))
    if audio_expected:
        from media_probe import probe_media
        try:
            probe = probe_media(r["file"])
        except Exception as e:  # noqa: BLE001
            return blocked_with(f"template {name} probe fail: {e}"[:300], None)
        if not probe.get("ok"):
            problems = "; ".join(probe.get("problems", []))
            return blocked_with(f"template {name} probe failed: {problems}", probe)
    else:
        # Silent-by-design: sanity-check render result only
        rprobe = r.get("probe") if isinstance(r.get("probe"), dict) else None
        if rprobe is None:
            return blocked_with(f"template {name} probe missing", None)
        duration = rprobe.get("duration", 0)
        has_video = rprobe.get("has_video", False)
        if not (duration and has_video):
            return blocked_with(
                f"template {name} silent render invalid: "
                f"duration={duration}, has_video={has_video}", rprobe)

    duration_sec = None
    if isinstance(r.get("probe"), dict):
        duration_sec = r["probe"].get("duration")
    return _done(r["file"], bname,
                 {"route": f"template:{name}",
                  "duration_sec": duration_sec})
```

Test file:

```python
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

from channel_manager import _run_template


class TestRunTemplate(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        # Fake clip_engine module
        self.clip_engine = MagicMock()
        self.clip_engine.TEMPLATES = [
            "ken_burns", "before_after", "hook_card", "concat",
            "word_caption", "loudnorm", "ramtech_demo", "remotion",
        ]
        sys.modules["clip_engine"] = self.clip_engine

        # Fake media_probe module
        self.media_probe = MagicMock()
        self.probe_media = self.media_probe.probe_media
        sys.modules["media_probe"] = self.media_probe

    def make_out_file(self, item_id, size=128):
        out = os.path.join(self.tmpdir.name, f"{item_id}.mp4")
        with open(out, "wb") as f:
            f.write(b"x" * size)
        return out

    def set_render_ok(self, item_id, probe=None, extra=None):
        out = self.make_out_file(item_id)
        if probe is None:
            probe = {"duration": 10, "has_video": True}
        r = {"file": out, "template": "dummy", "probe": probe}
        if extra:
            r.update(extra)
        self.clip_engine.render_template.return_value = r
        return out

    # 1. loudnorm silent probe_media fail -> blocked with file/artifact/probe
    def test_loudnorm_probe_fail_blocked(self):
        item = {"template": "loudnorm", "id": "t1"}
        out = self.set_render_ok("t1", probe={"duration": 5, "has_video": True})
        fail_probe = {"ok": False, "problems": ["no audio"]}
        self.probe_media.return_value = fail_probe

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("probe", result["generation_error"])
        self.assertEqual(result["file"], out)
        self.assertEqual(result["artifact"], "t1.mp4")
        self.assertEqual(result["probe"], fail_probe)
        self.probe_media.assert_called_once_with(out)

    # 2. loudnorm ok -> done
    def test_loudnorm_ok_done(self):
        item = {"template": "loudnorm", "id": "t2"}
        out = self.set_render_ok("t2")
        self.probe_media.return_value = {
            "ok": True,
            "duration": 10,
            "width": 1080,
            "height": 1920,
            "video_codec": "h264",
            "audio_codec": "aac",
            "pix_fmt": "yuv420p",
            "fps": 30,
            "bytes": 1024,
            "problems": [],
        }

        result = _run_template(item, self.tmpdir.name, None)

        self.assertNotEqual(result["generation_status"], "blocked")
        self.assertEqual(result["file"], out)
        self.assertEqual(result["artifact"], "t2.mp4")
        self.probe_media.assert_called_once_with(out)

    # 3. concat with audio_path fail -> blocked
    def test_concat_audio_path_fail_blocked(self):
        item = {"template": "concat", "id": "t3", "audio_path": "fake.mp3"}
        out = self.set_render_ok("t3")
        fail_probe = {"ok": False, "problems": ["bad codec"]}
        self.probe_media.return_value = fail_probe

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertEqual(result["file"], out)
        self.assertEqual(result["probe"], fail_probe)
        self.probe_media.assert_called_once_with(out)

    # 4. concat without audio_path silent -> done, probe_media NOT called
    def test_concat_no_audio_done(self):
        item = {"template": "concat", "id": "t4"}
        out = self.set_render_ok("t4")

        result = _run_template(item, self.tmpdir.name, None)

        self.assertNotEqual(result["generation_status"], "blocked")
        self.assertEqual(result["file"], out)
        self.probe_media.assert_not_called()

    # 5. hook_card silent -> done
    def test_hook_card_silent_done(self):
        item = {"template": "hook_card", "id": "t5"}
        out = self.set_render_ok("t5")

        result = _run_template(item, self.tmpdir.name, None)

        self.assertNotEqual(result["generation_status"], "blocked")
        self.assertEqual(result["file"], out)
        self.probe_media.assert_not_called()

    # 6. hook_card has_video False -> blocked
    def test_hook_card_no_video_blocked(self):
        item = {"template": "hook_card", "id": "t6"}
        out = self.set_render_ok("t6", probe={"duration": 4, "has_video": False})

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertEqual(result["file"], out)
        self.assertIn("has_video", result["generation_error"])
        self.probe_media.assert_not_called()

    # 7. probe_media raises -> blocked, no crash
    def test_probe_media_raises_blocked(self):
        item = {"template": "loudnorm", "id": "t7"}
        out = self.set_render_ok("t7")
        self.probe_media.side_effect = RuntimeError("boom")

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("probe", result["generation_error"])

    # 8. unknown template -> blocked
    def test_unknown_template_blocked(self):
        item = {"template": "nonexistent", "id": "t8"}

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("nahi hai", result["generation_error"])
        self.clip_engine.render_template.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```
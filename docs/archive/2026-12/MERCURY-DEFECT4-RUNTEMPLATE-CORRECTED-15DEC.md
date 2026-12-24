# Mercury Defect4 — _run_template gate corrected round (15 Dec 05:45 IST)

Mercury 9,715 token. Pichle draft (MERCURY-DEFECT4-RUNTEMPLATE-GATE-15DEC.md) ki 3 chook par corrected round: test import channel_manager->generation_jobs, probe_media non-dict crash, silent negative duration pass. Saath mein strict ok (ok=1/'yes' block), problems non-list/non-string join-crash, duration bool/str/NaN/inf/zero aur has_video sirf exactly True.

## Muse jaanch (asal exec)
- Asal generation_jobs copy mein function badal kar Mercury test file jaisa aaya waisa chalaya (cwd=pipeline copy): 16/16 PASS (pichle 8 case + non-dict probe None/list, ok=1, problems non-string, negative/NaN/string duration, has_video=1).
- Muse extra probe 10/10: ok='yes', problems string, problems gayab, probe string — sab blocked crash nahi; duration True/inf/0, has_video='yes' blocked; valid silent aur valid loudnorm done.
- Dhyaan: function block ke upar `import os` + `import math` hai (math.isfinite ke liye) — apply par module top par math import rakhna hai, os pehle se hai.
- Function + test dono draft apply-ready, asal pipeline mein apply abhi nahi. Kuch post nahi hua, posting taale band.

## Mercury draft (jaisa aaya)
```python
import os
import math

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
        if not isinstance(probe, dict):
            return blocked_with(f"template {name} probe invalid result", probe)
        if probe.get("ok") is not True:
            problems = probe.get("problems")
            if not isinstance(problems, list):
                problems_str = ""
            else:
                problems_str = "; ".join(str(item) for item in problems)
            return blocked_with(f"template {name} probe failed: {problems_str}", probe)
    else:
        # Silent-by-design: sanity-check render result only
        rprobe = r.get("probe") if isinstance(r.get("probe"), dict) else None
        if rprobe is None:
            return blocked_with(f"template {name} probe missing", None)
        duration = rprobe.get("duration", 0)
        has_video = rprobe.get("has_video", False)
        duration_valid = (
            isinstance(duration, (int, float)) and
            not isinstance(duration, bool) and
            math.isfinite(duration) and
            duration > 0
        )
        if not duration_valid or has_video is not True:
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

```python
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

from generation_jobs import _run_template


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

    # 9. loudnorm probe_media returns non-dict (None) -> blocked
    def test_loudnorm_probe_none_blocked(self):
        item = {"template": "loudnorm", "id": "t9"}
        out = self.set_render_ok("t9")
        self.probe_media.return_value = None

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("probe", result["generation_error"])
        self.assertEqual(result["probe"], None)
        self.probe_media.assert_called_once_with(out)

    # 10. loudnorm probe_media returns list -> blocked
    def test_loudnorm_probe_list_blocked(self):
        item = {"template": "loudnorm", "id": "t10"}
        out = self.set_render_ok("t10")
        self.probe_media.return_value = ["not", "a", "dict"]

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("probe", result["generation_error"])
        self.assertEqual(result["probe"], ["not", "a", "dict"])
        self.probe_media.assert_called_once_with(out)

    # 11. probe ok=1 (not exactly True) -> blocked
    def test_loudnorm_probe_ok_one_blocked(self):
        item = {"template": "loudnorm", "id": "t11"}
        out = self.set_render_ok("t11")
        self.probe_media.return_value = {"ok": 1, "problems": []}

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("probe", result["generation_error"])
        self.assertEqual(result["probe"]["ok"], 1)
        self.probe_media.assert_called_once_with(out)

    # 12. problems list contains non-string items -> blocked without crash
    def test_loudnorm_probe_problems_non_string_blocked(self):
        item = {"template": "loudnorm", "id": "t12"}
        out = self.set_render_ok("t12")
        self.probe_media.return_value = {"ok": False, "problems": [123, "abc"]}

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("probe", result["generation_error"])
        self.probe_media.assert_called_once_with(out)

    # 13. silent render duration negative -> blocked
    def test_hook_card_negative_duration_blocked(self):
        item = {"template": "hook_card", "id": "t13"}
        out = self.set_render_ok("t13", probe={"duration": -5, "has_video": True})

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("duration", result["generation_error"])
        self.probe_media.assert_not_called()

    # 14. silent render duration NaN -> blocked
    def test_hook_card_nan_duration_blocked(self):
        item = {"template": "hook_card", "id": "t14"}
        out = self.set_render_ok("t14", probe={"duration": float('nan'), "has_video": True})

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("duration", result["generation_error"])
        self.probe_media.assert_not_called()

    # 15. silent render duration string -> blocked
    def test_hook_card_string_duration_blocked(self):
        item = {"template": "hook_card", "id": "t15"}
        out = self.set_render_ok("t15", probe={"duration": "10", "has_video": True})

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("duration", result["generation_error"])
        self.probe_media.assert_not_called()

    # 16. silent render has_video=1 -> blocked
    def test_hook_card_has_video_one_blocked(self):
        item = {"template": "hook_card", "id": "t16"}
        out = self.set_render_ok("t16", probe={"duration": 10, "has_video": 1})

        result = _run_template(item, self.tmpdir.name, None)

        self.assertEqual(result["generation_status"], "blocked")
        self.assertIn("has_video", result["generation_error"])
        self.probe_media.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```
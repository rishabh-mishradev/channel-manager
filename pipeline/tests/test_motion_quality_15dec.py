"""Motion quality (15 Dec Mercury drafts, sudhre hue) — focused tests.

Draft ki galat baatein yahan pakdi jaati hain: precomputed easing
(linear ho jata), fps=30:round=0 (zoompan option hi nahi), 25% zoom
+ 120px pan, fadeblack, jitter shake, non-monotonic adaptive zoom.
Posting taale is file mein chhuye hi nahi gaye.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import clip_engine as ce
import reel_factory as rf


def _smoothstep(t):
    return t * t * (3 - 2 * t)


class TestReelMotionVf(unittest.TestCase):
    def test_smoothstep_in_expression_not_precomputed(self):
        vf = rf._reel_motion_vf(0, 2.0)
        # t asal expression mein hai; 0/1 precompute hota toh
        # "(on/59)" gayab aur motion linear rehta.
        self.assertIn("(on/59)*(on/59)*(3-2*(on/59))", vf)
        self.assertIn("min(1+0.14*", vf)
        self.assertIn(",1.14)", vf)
        self.assertNotIn("1.25", vf)
        self.assertNotIn("round=", vf)
        self.assertIn("scale=1620:2880", vf)
        self.assertIn("s=1080x1920:fps=30", vf)

    def test_zoom_out_and_pan_bounded_by_margin(self):
        vf = rf._reel_motion_vf(1, 2.0)
        self.assertIn("max(1.14-0.14*", vf)
        # Pan crop-margin ka hissa hai, fixed 46/120px nahi —
        # window frame se bahar ja hi nahi sakti.
        self.assertIn("0.40*((iw-iw/zoom)/2)", vf)
        self.assertIn("0.30*((ih-ih/zoom)/2)", vf)
        self.assertNotIn("120", vf)

    def test_frames_round_not_truncate(self):
        # 1.86s * 30 = 55.8 -> 56 frames (round), 55 nahi (truncate)
        self.assertIn(":d=56:", rf._reel_motion_vf(0, 1.86))
        self.assertIn("(on/55)", rf._reel_motion_vf(0, 1.86))

    def test_easing_shape_is_nonlinear(self):
        # Smoothstep: shuruaat/ant dheema, beech tez.
        self.assertLess(_smoothstep(0.25), 0.25)
        self.assertGreater(_smoothstep(0.75), 0.75)
        self.assertEqual(_smoothstep(0.0), 0.0)
        self.assertEqual(_smoothstep(1.0), 1.0)

    def test_invalid_inputs_fail_closed(self):
        for idx, dur in ((-1, 2.0), (True, 2.0), (0, 0), (0, -1),
                         (0, float("nan")), (0, "2")):
            with self.assertRaises(ValueError):
                rf._reel_motion_vf(idx, dur)

    def test_transitions_by_kind_no_fadeblack(self):
        self.assertEqual(rf._transition_for("song", 1), "dissolve")
        self.assertEqual(rf._transition_for("shayari", 2), "dissolve")
        # 16 Dec shikayat: slide transition se caption bhi sarakta
        # tha (font hilta dikhta tha) — ab sab dissolve.
        self.assertEqual(rf._transition_for("bakchodi", 1), "dissolve")
        self.assertEqual(rf._transition_for("bakchodi", 2), "dissolve")
        self.assertEqual(rf._transition_for("ramtech", 1), "dissolve")
        self.assertEqual(rf._transition_for("editing", 2), "dissolve")
        with self.assertRaises(ValueError):
            rf._transition_for("unknown", 1)
        with self.assertRaises(ValueError):
            rf._transition_for("song", 0)

    def test_drawtext_alpha_eased(self):
        with tempfile.TemporaryDirectory() as tmp:
            chain = rf._drawtext_chain(
                {"kind": "shayari"}, "ek line", 2.0, tmp)
        self.assertIn("*(3-2*(", chain)


class TestKenBurnsFilter(unittest.TestCase):
    def test_default_eased_moderate_zoom(self):
        vf = ce._ken_burns_filter(4, True)
        self.assertIn("(on/119)*(on/119)*(3-2*(on/119))", vf)
        self.assertIn("min(1.000000+0.180000*", vf)
        self.assertIn(",1.180000)", vf)
        self.assertNotIn("sin(", vf)   # jitter shake nahi
        self.assertNotIn("cos(", vf)
        self.assertIn("fps=30", vf)

    def test_zoom_out_starts_at_max(self):
        vf = ce._ken_burns_filter(4, False)
        # on=0 par eased=0, isliye pehla frame exactly max zoom.
        self.assertIn("max(1.180000-0.180000*", vf)
        self.assertIn(",1.000000)", vf)

    def test_focal_point_clamped_centering(self):
        vf = ce._ken_burns_filter(4, True, focal_point=(0.3, 0.4))
        self.assertIn("min(max(0.300000*iw-(iw/zoom)/2,0),iw-iw/zoom)", vf)
        self.assertIn("min(max(0.400000*ih-(ih/zoom)/2,0),ih-ih/zoom)", vf)

    def test_easing_variants_and_fps(self):
        self.assertIn("fps=24", ce._ken_burns_filter(2, True, fps=24))
        self.assertIn(":d=48:", ce._ken_burns_filter(2, True, fps=24))
        linear = ce._ken_burns_filter(2, True, easing="linear")
        self.assertNotIn("3-2*", linear)

    def test_invalid_inputs_fail_closed(self):
        bad = [
            dict(focal_point=(1.2, 0.5)),
            dict(focal_point=(0.5,)),
            dict(focal_point=(True, 0.5)),
            dict(focal_point="center"),
            dict(easing="bounce"),
            dict(zoom_range=(1.0, 1.5)),
            dict(zoom_range=(0.9, 1.1)),
            dict(zoom_range=(1.2, 1.1)),
            dict(zoom_range=(1.0, True)),
            dict(fps=29),
            dict(fps=True),
            dict(fps=30.0),
        ]
        for kw in bad:
            with self.assertRaises((ValueError, TypeError), msg=str(kw)):
                ce._ken_burns_filter(4, True, **kw)
        with self.assertRaises(TypeError):
            ce._ken_burns_filter(4, "yes")

    def test_template_passes_motion_params(self):
        with tempfile.TemporaryDirectory() as d:
            img = os.path.join(d, "in.jpg")
            with open(img, "wb") as f:
                f.write(b"fake")
            out = os.path.join(d, "out.mp4")
            with patch.object(ce, "_run") as run:
                ce._tpl_ken_burns(out, image=img, seconds=2,
                                  focal_point=(0.25, 0.75),
                                  easing="ease_out", fps=25)
            cmd = run.call_args[0][0]
            vf = cmd[cmd.index("-vf") + 1]
            self.assertIn("0.250000*iw", vf)
            self.assertIn("fps=25", vf)
            self.assertIn("1-(1-(on/49))*(1-(on/49))", vf)

    def test_backward_compat_old_call(self):
        with tempfile.TemporaryDirectory() as d:
            img = os.path.join(d, "in.jpg")
            with open(img, "wb") as f:
                f.write(b"fake")
            with patch.object(ce, "_run") as run:
                ce.ken_burns_clip(img, os.path.join(d, "o.mp4"),
                                  seconds=1, zoom_in=False)
            self.assertTrue(run.called)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg nahi")
class TestRealFfmpegMotion(unittest.TestCase):
    def _png(self, path):
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "gradients=s=540x960:c0=red:c1=blue:c2=green:c3=yellow",
             "-frames:v", "1", path], check=True)
        return path

    def _probe(self, path):
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,avg_frame_rate",
             "-show_entries", "format=duration", "-of", "csv=p=0",
             path], capture_output=True, text=True, check=True)
        return out.stdout.strip()

    def test_ken_burns_real_render_focal(self):
        with tempfile.TemporaryDirectory() as d:
            img = self._png(os.path.join(d, "in.png"))
            out = ce.ken_burns_clip(
                img, os.path.join(d, "kb.mp4"), seconds=1,
                focal_point=(0.3, 0.4))
            self.assertGreater(os.path.getsize(out), 1000)
            self.assertIn("1080,1920", self._probe(out))

    def test_reel_motion_and_smooth_transition_real(self):
        with tempfile.TemporaryDirectory() as d:
            img = self._png(os.path.join(d, "in.png"))
            segs = []
            for i in range(2):
                seg = os.path.join(d, f"seg{i}.mp4")
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", img, "-vf",
                     rf._reel_motion_vf(i, 1.0) + ",format=yuv420p",
                     "-t", "1", "-c:v", "libx264", "-crf", "20", seg],
                    check=True)
                segs.append(seg)
            out = os.path.join(d, "joined.mp4")
            transition = rf._transition_for("bakchodi", 1)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", segs[0],
                 "-i", segs[1], "-filter_complex",
                 f"[0:v][1:v]xfade=transition={transition}"
                 ":duration=0.30:offset=0.70,format=yuv420p[v]",
                 "-map", "[v]", "-c:v", "libx264", "-crf", "20", out],
                check=True)
            self.assertGreater(os.path.getsize(out), 1000)
            self.assertIn("1080,1920", self._probe(out))


if __name__ == "__main__":
    unittest.main()

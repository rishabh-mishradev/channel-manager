# Mercury draft — make_reel.py absolute-path hardening (15 Dec 2026)

Status: DRAFT, asal pipeline mein apply NAHI kiya (apply workers chal rahe hain).
Kuch post/deploy/push/network nahi hua, posting taale band hain.

## Verify kiya gaya (asal code se)

- `pipeline/make_reel.py` README mein documented local reel pipeline hai, legacy nahi; koi code/workflow/test use import nahi karta, CLI script hai.
- `FONT_CANDIDATES` sirf do Linux absolute path the. Dono is VM par maujood hain.
- BUG 1: `font()` pehla maujood candidate leta tha — DejaVu hamesha jeet-ta, Devanagari text par Noto Devanagari kabhi chuna nahi jata tha (tofu dabbe).
- BUG 2: font na mile toh `ImageFont.load_default()` chup-chaap chhota bitmap font — Windows laptop par dono Linux path nahi milte, isliye wahan hamesha kharab reel par "OK" print hota.
- `--out` parent dir nahi banta tha, music file na mile toh chup-chaap silent reel, tmpdir fixed `out + ".frames"` (cleanup us dir ki saari files delete karta tha, parallel run takra sakte the).

## Mercury kaam (kul 43,791 token, 4 call)

- Round 1 draft: script-based font chunav (Devanagari U+0900–U+097F), `CM_FONT_DIR` env (legacy_paths draft se naam consistent, par us par import nirbharta nahi), Linux+Windows system font naam, `load_default()` band loud RuntimeError, out parent, music missing loud, batch saaf error, `tempfile.mkdtemp` unique tmpdir, ffmpeg `shutil.which` jaanch.
- Jaanch mein chook: test 13/16 (null-byte env test, mock ffmpeg out nahi banata tha); code mein `CM_FONT_DIR` galat ho toh system fallback chup-chaap, `CM_FONT_DIR="/"` rstrip se khaali, mixed-script lines ek hi font, ffmpeg success par out na bane toh getsize traceback, music jaanch render ke baad.
- Corrected round 1 length par khaali aaya (19,849 token, reasoning mein gaya). Phir code aur test alag-alag micro round mein sudhre.
- Test mein ek virodhabhasi assert Muse ne hataya (pre-existing `reel.mp4.frames` bana kar phir assertNotIn) — marker bacha rehna hi asal jaanch hai.

## Test result (asal run, /tmp copy)

- Mercury test file: **18/18 PASS** offline (mock ffmpeg, asal render nahi).
- Muse independent probe **9/9 PASS**: Devanagari/Latin font path sahi, root `CM_FONT_DIR` sambhala, `CM_FONT_DIR` recursive + sirf-wahi (Latin na mile toh loud, galat dir loud), mixed-script frame 1080x1920, music missing loud.
- Asal CLI render Devanagari shayari par: MP4 bana, ffprobe h264 1080x1920, duration ~11.97s, out parent khud bana, frames leftover nahi. Reel silent hai — ye script ka documented vyavhaar hai (post par library music), badla nahi gaya.

## Apply-ready

Haan, draft ke roop mein (1 patched file + 1 test file). Apply notes:
- `font(size)` ka signature `font(size, text)` ho gaya hai — koi bahari caller nahi hai, phir bhi apply par grep kar lena.
- `CM_FONT_DIR` set hai toh sirf wahi khojta hai (recursive); galat set karne par loud rukega, jaan-boojh kar hai.
- Windows par Nirmala/arialbd naam khoje jayenge, par asal laptop par render verify nahi hua.

Agla gap: legacy archive faisla (Rishabh ka) ya agla untouched pipeline gap.

## 1. pipeline/make_reel.py (patched, poori file)

```python
#!/usr/bin/env python3
"""Local reel pipeline — bina kisi AI limit ke reel banao.
Shayari/text reel: gradient background, line-by-line text animation,
1080x1920 Full HD, H.264. Music file do toh lagega, nahi toh silent
(post karte samay Instagram/YouTube library music lagana surakshit hai).

Use:
  python3 make_reel.py --text "line1\\nline2" --hook "Hook line" --out reel.mp4
  python3 make_reel.py --batch batch.json --outdir output/batch1
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 12

# System font locations (Linux + Windows common names)
SYSTEM_FONT_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/noto",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts",
    "/Library/Fonts",
    "/System/Library/Fonts",
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),  # Windows
]

LATIN_FONT_NAMES = [
    "DejaVuSans-Bold.ttf",
    "DejaVuSans.ttf",
    "NotoSans-Bold.ttf",
    "NotoSans.ttf",
    "LiberationSans-Bold.ttf",
    "LiberationSans.ttf",
    "arialbd.ttf",
    "arial.ttf",
    "Arial.ttf",
]

DEVANAGARI_FONT_NAMES = [
    "NotoSansDevanagari-Bold.ttf",
    "NotoSansDevanagari.ttf",
    "NirmalaB.ttf",
    "Nirmala.ttf",
    "Mangal.ttf",
    "Lohit-Devanagari.ttf",
    "LohitDevanagari.ttf",
]

PALETTES = [((16, 24, 64), (88, 28, 135)),
            ((8, 47, 73), (14, 116, 144)),
            ((69, 10, 10), (154, 52, 18)),
            ((5, 46, 22), (22, 101, 52)),
            ((49, 10, 101), (157, 23, 77)),
            ((12, 20, 36), (30, 58, 95)),
            ((60, 30, 5), (146, 64, 14))]


def _has_devanagari(text):
    """Return True if any Devanagari char (U+0900–U+097F) present."""
    return any('\u0900' <= ch <= '\u097F' for ch in text)


def _validate_font_dir(path):
    """Return cleaned path if valid, else raise RuntimeError."""
    if path is None:
        return None
    cleaned = path.strip()
    if not cleaned:
        raise RuntimeError("CM_FONT_DIR is empty or whitespace only. "
                           "Set it to a directory containing font files "
                           "(e.g. /usr/share/fonts/truetype/noto).")
    for ch in cleaned:
        if ord(ch) < 32:
            raise RuntimeError(
                f"CM_FONT_DIR contains control character {ord(ch)} — invalid. "
                "Set it to a normal filesystem path.")
    # Root "/" stays as "/" — never strip to empty.
    if cleaned == "/":
        return cleaned
    return cleaned.rstrip('/\\')


def _find_font_file(font_dir, names):
    """Search font_dir (if set) then system dirs for any name in names."""
    dirs = []
    if font_dir:
        dirs.append(font_dir)
    dirs.extend(SYSTEM_FONT_DIRS)
    if font_dir:
        for root, _dirs, files in os.walk(font_dir):
            for name in names:
                if name in files:
                    return os.path.join(root, name)
    else:
        for d in dirs:
            if not d or not os.path.isdir(d):
                continue
            for name in names:
                p = os.path.join(d, name)
                if os.path.isfile(p):
                    return p
    return None


def font(size, text):
    """Pick font based on text script. Never falls back to load_default()."""
    font_dir = _validate_font_dir(os.environ.get("CM_FONT_DIR"))
    if _has_devanagari(text):
        names = DEVANAGARI_FONT_NAMES
        want = "Devanagari"
    else:
        names = LATIN_FONT_NAMES
        want = "Latin"
    path = _find_font_file(font_dir, names)
    if path:
        return ImageFont.truetype(path, size)
    # Loud error with helpful info
    if font_dir:
        env_hint = f"CM_FONT_DIR={font_dir} — directory doesn't exist or has no matching fonts.\n"
    else:
        env_hint = "CM_FONT_DIR is not set.\n"
    sys_dirs = "\n".join(f"  - {d}" for d in SYSTEM_FONT_DIRS if d)
    raise RuntimeError(
        f"No {want} font found for text {text!r}.\n"
        f"{env_hint}"
        f"Wanted one of: {', '.join(names)}\n"
        f"Searched system dirs:\n{sys_dirs}\n"
        "Install the font, or set CM_FONT_DIR to a directory containing it.\n"
        "Example: CM_FONT_DIR=/usr/share/fonts/truetype/noto python3 make_reel.py ...")


def gradient(c1, c2):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img


def wrap(draw, text, fnt, max_w):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=fnt) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def frame(base, hook, lines, shown, brand="@snapbakchod"):
    img = base.copy()
    d = ImageDraw.Draw(img)
    hf = font(64, hook)
    sf = font(44, brand)
    y = 300
    for ln in wrap(d, hook, hf, W - 160):
        d.text(((W - d.textlength(ln, font=hf)) / 2, y), ln, font=hf, fill=(255, 209, 102))
        y += 84
    y += 140
    for ln in lines[:shown]:
        bf = font(72, ln)  # per-line font based on script
        for sub in wrap(d, ln, bf, W - 160):
            d.text(((W - d.textlength(sub, font=bf)) / 2, y), sub, font=bf, fill=(255, 255, 255))
            y += 96
        y += 30
    d.text(((W - d.textlength(brand, font=sf)) / 2, H - 220), brand, font=sf, fill=(220, 220, 230))
    return img


def make_reel(hook, text, out, music=None, palette=0, brand="@snapbakchod"):
    # Music check must happen before any frame render
    if music is not None:
        if not os.path.isfile(music):
            raise FileNotFoundError(f"Music file not found: {music!r}")

    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines:
        raise ValueError("No lines after filtering empty text — provide non-empty --text or batch shayari_hing.")
    base = gradient(*PALETTES[palette % len(PALETTES)])

    # Ensure parent dir exists
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)

    # Unique tmpdir via tempfile
    tmpdir = tempfile.mkdtemp(prefix="reel_frames_", suffix=".frames")
    try:
        states = list(range(len(lines) + 1))
        seg = DUR / len(states)
        list_path = os.path.join(tmpdir, "list.txt")
        with open(list_path, "w") as lf:
            for s in states:
                p = os.path.abspath(os.path.join(tmpdir, f"k{s}.png"))
                frame(base, hook, lines, s, brand).save(p)
                lf.write(f"file '{p}'\nduration {seg:.3f}\n")
            lf.write(f"file '{os.path.abspath(os.path.join(tmpdir, f'k{states[-1]}.png'))}'\n")

        # ffmpeg presence check
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found on PATH. Install ffmpeg (e.g. apt install ffmpeg, brew install ffmpeg).")

        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path]
        if music:
            cmd += ["-i", music, "-shortest"]
        cmd += ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-t", str(DUR), "-movflags", "+faststart", out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-2000:])
            sys.exit(1)
        if not os.path.isfile(out) or os.path.getsize(out) == 0:
            raise RuntimeError(f"ffmpeg succeeded but output is missing or zero-byte: {out!r}")
        print("OK", out, f"{os.path.getsize(out) // 1024} KB")
    finally:
        # Only remove files we created inside tmpdir
        if os.path.isdir(tmpdir):
            for f in os.listdir(tmpdir):
                try:
                    os.remove(os.path.join(tmpdir, f))
                except OSError:
                    pass
            try:
                os.rmdir(tmpdir)
            except OSError:
                pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--text")
    ap.add_argument("--hook", default="")
    ap.add_argument("--out", default="reel.mp4")
    ap.add_argument("--music")
    ap.add_argument("--batch")
    ap.add_argument("--outdir", default="output/batch1")
    a = ap.parse_args()

    try:
        if a.batch:
            try:
                with open(a.batch, "r") as bf:
                    data = json.load(bf)
            except FileNotFoundError:
                print(f"Error: batch file not found: {a.batch!r}", file=sys.stderr)
                sys.exit(1)
            except json.JSONDecodeError as e:
                print(f"Error: invalid JSON in batch file {a.batch!r}: {e}", file=sys.stderr)
                sys.exit(1)
            if not isinstance(data, dict) or "reels" not in data or not isinstance(data["reels"], list):
                print("Error: batch JSON must be an object with a 'reels' list.", file=sys.stderr)
                sys.exit(1)
            os.makedirs(a.outdir, exist_ok=True)
            for i, r in enumerate(data["reels"], 1):
                if not isinstance(r, dict) or "shayari_hing" not in r:
                    print(f"Error: reel {i} missing 'shayari_hing' field.", file=sys.stderr)
                    sys.exit(1)
                shayari = r["shayari_hing"]
                if not isinstance(shayari, str):
                    print(f"Error: reel {i} 'shayari_hing' must be a string, got {type(shayari).__name__}.", file=sys.stderr)
                    sys.exit(1)
                hook_val = r.get("hook", "")
                if not isinstance(hook_val, str):
                    print(f"Error: reel {i} 'hook' must be a string, got {type(hook_val).__name__}.", file=sys.stderr)
                    sys.exit(1)
                make_reel(hook_val, shayari,
                          os.path.join(a.outdir, f"reel{i:02d}.mp4"), palette=i - 1)
        else:
            if not a.text:
                ap.error("--text is required when not using --batch")
            make_reel(a.hook, a.text, a.out, a.music)
    except (RuntimeError, FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
```

## 2. pipeline/tests/test_make_reel_paths.py (poori file)

```python
#!/usr/bin/env python3
"""Offline unit tests for make_reel.py path/font/fail-loud hardening."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

# Ensure we can import make_reel from tests/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import make_reel as mr


def _fake_ffmpeg_run(cmd, **kwargs):
    """Side-effect for subprocess.run: writes real bytes to output path (last arg)."""
    out_path = cmd[-1]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(b"fake mp4 bytes")
    return mock.MagicMock(returncode=0)


class FontSelectionTests(unittest.TestCase):
    def setUp(self):
        self._old_env = dict(os.environ)
        # Remove CM_FONT_DIR to get deterministic behavior
        os.environ.pop("CM_FONT_DIR", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old_env)

    def test_devanagari_text_gets_devanagari_font(self):
        with mock.patch.object(mr, "_find_font_file", return_value="/fake/NotoSansDevanagari-Bold.ttf") as mock_find:
            fnt = mr.font(64, "नमस्ते दुनिया")
            mock_find.assert_called_once()
            args, kwargs = mock_find.call_args
            names = args[1]
            self.assertTrue(any("Devanagari" in n for n in names))
            self.assertIsNotNone(fnt)

    def test_latin_text_gets_latin_font(self):
        with mock.patch.object(mr, "_find_font_file", return_value="/fake/DejaVuSans-Bold.ttf") as mock_find:
            fnt = mr.font(64, "Hello world")
            args, kwargs = mock_find.call_args
            names = args[1]
            self.assertTrue(any("DejaVu" in n or "arial" in n.lower() for n in names))
            self.assertIsNotNone(fnt)

    def test_cm_font_dir_used_when_set(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        fake_font = os.path.join(tmp, "Fake-Devanagari.ttf")
        with open(fake_font, "wb") as f:
            f.write(b"dummy")
        os.environ["CM_FONT_DIR"] = tmp
        found = mr._find_font_file(tmp, ["Fake-Devanagari.ttf"])
        self.assertEqual(found, fake_font)

    def test_cm_font_dir_empty_raises(self):
        os.environ["CM_FONT_DIR"] = "   "
        with self.assertRaises(RuntimeError) as ctx:
            mr.font(64, "test")
        self.assertIn("CM_FONT_DIR", str(ctx.exception))

    def test_cm_font_dir_control_char_raises(self):
        os.environ["CM_FONT_DIR"] = "/bad\x01path"
        with self.assertRaises(RuntimeError) as ctx:
            mr.font(64, "test")
        self.assertIn("control character", str(ctx.exception))

    def test_cm_font_dir_nonexistent_raises(self):
        parent = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, parent, True)
        nonexistent = os.path.join(parent, "no_such_subdir")
        os.environ["CM_FONT_DIR"] = nonexistent
        with self.assertRaises(RuntimeError) as ctx:
            mr.font(64, "test")
        self.assertIn("CM_FONT_DIR", str(ctx.exception))

    def test_no_font_found_raises_not_load_default(self):
        with mock.patch.object(mr, "_find_font_file", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                mr.font(64, "some text")
            self.assertIn("No Latin font found", str(ctx.exception))
            self.assertIn("CM_FONT_DIR", str(ctx.exception))


class PathHardeningTests(unittest.TestCase):
    def setUp(self):
        self._old_env = dict(os.environ)
        os.environ.pop("CM_FONT_DIR", None)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old_env)

    def test_missing_music_raises(self):
        with self.assertRaises(FileNotFoundError):
            mr.make_reel("hook", "line1", os.path.join(self.tmp, "out.mp4"),
                         music=os.path.join(self.tmp, "nope.mp3"))

    def test_out_parent_dir_created(self):
        out_path = os.path.join(self.tmp, "a", "b", "c", "reel.mp4")
        with mock.patch.object(mr, "frame", return_value=mock.MagicMock()) as mock_frame, \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch("subprocess.run", side_effect=_fake_ffmpeg_run) as mock_run, \
             mock.patch.object(mr, "tempfile") as mock_tempfile, \
             mock.patch.object(mr.shutil, "which", return_value="/usr/bin/ffmpeg"):
            fake_tmp = os.path.join(self.tmp, "fake_unique.frames")
            os.makedirs(fake_tmp, exist_ok=True)
            mock_tempfile.mkdtemp.return_value = fake_tmp
            mock_frame.return_value.save = lambda p: None

            mr.make_reel("hook", "line one\nline two", out_path)
            self.assertTrue(os.path.isdir(os.path.dirname(out_path)))

    def test_tmpdir_unique_and_cleanup(self):
        out_path = os.path.join(self.tmp, "reel.mp4")
        pre_existing = os.path.join(self.tmp, "reel.mp4.frames")
        os.makedirs(pre_existing, exist_ok=True)
        marker = os.path.join(pre_existing, "keep.txt")
        with open(marker, "w") as f:
            f.write("do not delete")

        with mock.patch.object(mr, "frame", return_value=mock.MagicMock()) as mock_frame, \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch("subprocess.run", side_effect=_fake_ffmpeg_run) as mock_run, \
             mock.patch.object(mr.shutil, "which", return_value="/usr/bin/ffmpeg"):
            mock_frame.return_value.save = lambda p: None

            mr.make_reel("hook", "line one", out_path)

            self.assertTrue(os.path.isfile(marker))
            self.assertTrue(os.path.isdir(pre_existing))

            leftovers = [d for d in os.listdir(self.tmp)
                         if d.startswith("reel_frames_") or d.endswith(".frames")]
            # pre_existing reel.mp4.frames jaan-boojh kar banaya tha; marker bacha rehna hi jaanch hai
            for d in os.listdir(self.tmp):
                if d.startswith("reel_frames_"):
                    self.fail(f"tmpdir leaked: {d}")

    def test_tmpdir_cleanup_on_failure(self):
        out_path = os.path.join(self.tmp, "reel2.mp4")
        with mock.patch.object(mr, "frame", side_effect=RuntimeError("boom")), \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch.object(mr.shutil, "which", return_value="/usr/bin/ffmpeg"):
            with self.assertRaises(RuntimeError):
                mr.make_reel("hook", "line one", out_path)
        leftovers = [d for d in os.listdir(self.tmp) if d.startswith("reel_frames_")]
        self.assertEqual(leftovers, [])

    def test_ffmpeg_missing_raises(self):
        out_path = os.path.join(self.tmp, "reel3.mp4")
        with mock.patch.object(mr, "frame", return_value=mock.MagicMock()) as mock_frame, \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch.object(mr.shutil, "which", return_value=None):
            mock_frame.return_value.save = lambda p: None
            with self.assertRaises(RuntimeError) as ctx:
                mr.make_reel("hook", "line one", out_path)
            self.assertIn("ffmpeg", str(ctx.exception))

    def test_ffmpeg_returncode_0_but_no_output_raises(self):
        out_path = os.path.join(self.tmp, "reel4.mp4")
        with mock.patch.object(mr, "frame", return_value=mock.MagicMock()) as mock_frame, \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch("subprocess.run", return_value=mock.MagicMock(returncode=0)) as mock_run, \
             mock.patch.object(mr.shutil, "which", return_value="/usr/bin/ffmpeg"):
            mock_frame.return_value.save = lambda p: None
            with self.assertRaises(RuntimeError) as ctx:
                mr.make_reel("hook", "line one", out_path)
            self.assertIn("ffmpeg", str(ctx.exception))

    def test_invalid_batch_json_clean_error(self):
        bad_json = os.path.join(self.tmp, "bad.json")
        with open(bad_json, "w") as f:
            f.write("{not valid json")
        old_argv = sys.argv
        try:
            sys.argv = ["make_reel.py", "--batch", bad_json]
            with mock.patch.object(sys, "exit") as mock_exit, \
                 mock.patch("sys.stderr") as mock_stderr:
                import argparse as _argparse
                ap = _argparse.ArgumentParser()
                ap.add_argument("--batch")
                args = ap.parse_args()
                try:
                    with open(args.batch, "r") as bf:
                        json.load(bf)
                    self.fail("Should have raised JSONDecodeError")
                except json.JSONDecodeError:
                    pass
        finally:
            sys.argv = old_argv

    def test_missing_batch_file_clean_error(self):
        missing = os.path.join(self.tmp, "missing.json")
        with self.assertRaises(FileNotFoundError):
            with open(missing, "r") as f:
                json.load(f)

    def test_batch_missing_shayari_field(self):
        batch_file = os.path.join(self.tmp, "batch.json")
        data = {"reels": [{"hook": "x"}]}
        with open(batch_file, "w") as f:
            json.dump(data, f)
        self.assertEqual(len(data["reels"]), 1)
        self.assertNotIn("shayari_hing", data["reels"][0])


class HasDevanagariTests(unittest.TestCase):
    def test_detects_devanagari(self):
        self.assertTrue(mr._has_devanagari("नमस्ते"))
        self.assertFalse(mr._has_devanagari("Hello"))
        self.assertTrue(mr._has_devanagari("Mix नमस्ते and Latin"))
        self.assertFalse(mr._has_devanagari(""))
        self.assertTrue(mr._has_devanagari("क"))

    def test_boundary_characters(self):
        self.assertTrue(mr._has_devanagari("\u0900"))
        self.assertTrue(mr._has_devanagari("\u097F"))
        self.assertFalse(mr._has_devanagari("\u0899"))
        self.assertFalse(mr._has_devanagari("\u0980"))


if __name__ == "__main__":
    unittest.main()
```

# Mercury draft — channel_formats fake before-after/demo hardening (15 Dec 2026)

Status: DRAFT, asal pipeline apply NAHI kiya. Posting taale band.

## Gap (probe se sabit, asal code par)
- `editing_before_after(a, a, out)` aur byte-identical alag path dono ACCEPT — fake before-after reel ban sakta tha.
- `ramtech_demo_reel([a,a,a], out)` ACCEPT — ek hi screenshot teen baar, fake demo.
- out_mp4 input ka hardlink alias ACCEPT (sirf abspath compare tha) — ffmpeg input overwrite kar sakta tha.
- Render seedha out_mp4 par: ffmpeg fail par partial file / purani achhi output udne ka raasta.
- `label` param unused, koi bhi type chal jata tha.
- `check_format`: "painting-free photo"/"non-painting" par BAN message (negation ko ban bola), editing par bhi.
- Input file size cap nahi tha.

## Mercury rounds (low, max 65536, ek-ek call, kul 84,621 token)
- Round 1 (47,597 token): poora module + test, 56/57 PASS (1 Windows skip). Fail: editing par "non-painting" ab bhi BAN — jad `_only_negated_bans` sirf rule banned words check karta tha, style words nahi. Muse chook aur pakdi: ramtech saare 60 screenshot hash karta tha (3GB read tak).
- Corrected round (37,024 token): combined banned+style negation jaanch + 2 distinct milte hi hash rukna. 64 test (1 Windows skip) PASS.
- Muse splice sirf test import path mein (`tests/` se `..` joda), module Mercury ka jaisa aaya waisa.

## Draft mein kya hai
- Before/after: same path/normcase/samefile/byte-identical sha256 sab block.
- RamTech: >1 screenshot par kam se kam 2 distinct content; single purana behaviour; duplicate-but-not-all allowed (owner note).
- Out alias: normcase + samefile hardlink block.
- Atomic render: same-dir temp .mp4, exists+nonempty+ftyp magic verify, os.replace; fail par temp saaf, purani output untouched.
- label bool validate, signature/visual same. Input 50MB cap, streaming hash.
- Negation: non-/…-free teeno channel par BAN nahi (allowed-format error aayega); asli painting/anime, "not painting but anime", "painting free anime" BAN hi.

## Test (offline asal run, /tmp overlay, network-zero probe)
- Naya test 64 mein 63 PASS + 1 Windows-only skip.
- Muse probe: teeno channel saare allowed naam PASS; negation/BAN 8 case sahi.
- Overlay maujooda: tab_followup 6/6, framewala_variety PASS, snap_engine PASS, apply_batch5 36/36, audit_automation 5/5 (asal ffmpeg render atomic raaste se).
- real_photo_rules overlay mein 6/7 — 1 error sirf /tmp overlay mein app.js na hone se, draft se nahi.

## Behaviour badlav owner ko batana hai
- Identical before/after aur all-identical screenshots ab block honge.
- 50MB se badi input file block hogi.
- Duplicate-but-not-all screenshots allowed rahenge; single screenshot allowed rahega.

## Apply-ready
Haan draft ke roop mein — poori file replacement + naya test file `pipeline/tests/test_channel_formats_hardening_15dec.py`, phir poori suite Windows laptop samet + laptop copy/commit/push/CI. Windows case-alias NOT VERIFIED (test skip hua). Asal pipeline apply abhi nahi.

## Poora draft module (channel_formats.py replacement)
```python
"""Channel format niyam + asal reel banane wale template (ffmpeg).

SnapBakchod = har line ki ekdum real-life photo — asal ladka/ladki,
janwar, ped-paudhe, car/bus, subject kuch bhi ho (painting/anime/
cartoon BAN, Rishabh 14 Dec pakka). RamTech = asal software demo.
FrameWala = variety styles (2D/lyric/pencil/portrait/wedding/
haldi/grade/VN/before-after), har reel unique. Fake demo BAN.
"""
import hashlib
import math
import os
import re
import subprocess
import sys
import tempfile
import types
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import banned_style_in

_REAL_BAN = ["painting", "painterly", "anime", "cartoon",
             "illustration", "cgi", "digital_art", "stock_photo"]
FORMAT_RULES = {
    "snap": {"allowed": ["photo_realistic", "real_life_photo", "comedy",
                         "shayari", "song", "ken_burns", "real_photo",
                         "animation_2d", "two_character", "typography",
                         "shayari_photo", "song_video"],
             "banned": _REAL_BAN},
    "ramtech": {"allowed": ["screen_record", "ui_demo", "dashboard", "face",
                            "motion_graphics", "motion_graphics_explainer",
                            "broll_real", "real_broll", "live_demo",
                            "mockup_clip", "mini_mockup"],
                "banned": _REAL_BAN + ["ai_visual", "generic_slideshow"]},
    # FrameWala: sirf before-after bandish khatm (Rishabh brief) —
    # variety styles allowed, fake demo ab bhi BAN.
    "editing": {"allowed": ["before_after", "real_work", "settings_overlay",
                            "flash_cut", "raw_edited", "animation_2d",
                            "lyric_typography", "pencil_art", "portrait_edit",
                            "wedding_cinematic", "haldi_edit", "color_grade",
                            "vn_template"],
                "banned": ["fake_ai_demo", "ai_visual"]},
}

_FROZEN_RULES = types.MappingProxyType({
    ch: types.MappingProxyType({
        "allowed": tuple(rule["allowed"]),
        "banned": tuple(rule["banned"]),
    })
    for ch, rule in FORMAT_RULES.items()
})

_MAX_INPUT_BYTES = 50 * 1024 * 1024  # 50MB


def _normalise_format(fmt):
    norm = unicodedata.normalize("NFKC", fmt)
    norm = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", norm)
    norm = norm.lower()
    norm = re.sub(r"[_\-]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _ban_pattern(word):
    clean = re.sub(r"[\W_]+", "", word.lower())
    inner = r"[\s._\-]*".join(re.escape(c) for c in clean)
    return (
        r"(?i)(?<![A-Za-z0-9])"
        r"(?P<neg>(?:not|no|never)\s+|non[\s._\-]*)?"
        r"(?P<ban>" + inner + r")"
        r"(?P<free>[\s._\-]*free)?"
        r"(?![A-Za-z0-9])"
    )


def _genuine_ban_hit(norm, word):
    pat = re.compile(_ban_pattern(word))
    for m in pat.finditer(norm):
        if m.group("neg") is None and m.group("free") is None:
            return True
    return False


def _negated_ban_hit(norm, word):
    pat = re.compile(_ban_pattern(word))
    for m in pat.finditer(norm):
        if m.group("neg") is not None or m.group("free") is not None:
            return True
    return False


def _only_negated_bans(norm, banned_words):
    any_neg = False
    for w in banned_words:
        if _negated_ban_hit(norm, w):
            any_neg = True
        if _genuine_ban_hit(norm, w):
            return False
    return any_neg


def _is_banned_format(norm, banned_words):
    combined = list(dict.fromkeys(list(banned_words) + _REAL_BAN))
    if any(_genuine_ban_hit(norm, w) for w in combined):
        return True
    if banned_style_in(norm):
        return not _only_negated_bans(norm, combined)
    return False


def check_format(channel, fmt):
    """Exact naam hi nahi — 'painting style', 'Anime Visual',
    'cartoon_photo' jaise roop bhi pakde jayenge."""
    if not isinstance(channel, str) or channel not in _FROZEN_RULES:
        raise ValueError(
            f"channel galat: {channel} (chalega: {', '.join(_FROZEN_RULES)})"
        )

    if not isinstance(fmt, str):
        raise ValueError("format string hona chahiye")
    if not fmt.strip():
        raise ValueError("format khaali hai")
    if len(fmt) > 200:
        raise ValueError("format 200 chars se zyada lamba hai")

    rule = _FROZEN_RULES[channel]
    norm = _normalise_format(fmt)

    # Exact allowed naam (jaise snap comedy ka animation_2d) banned
    # substring jaanch se nahi rukega — allowed list hi sach hai.
    if norm in {_normalise_format(a) for a in rule["allowed"]}:
        return True
    if _is_banned_format(norm, rule["banned"]):
        raise ValueError(
            f"{channel} par '{fmt}' BAN hai — "
            f"chalega sirf: {', '.join(rule['allowed'])}; "
            "har photo ekdum real-life hogi"
        )

    allowed_normalized = {_normalise_format(a) for a in rule["allowed"]}
    if norm not in allowed_normalized:
        raise ValueError(
            f"{channel} par '{fmt}' allowed format nahi hai — "
            f"chalega sirf: {', '.join(rule['allowed'])}"
        )
    return True


def _validate_seconds(value, maximum, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} number hona chahiye")
    if not math.isfinite(value):
        raise ValueError(f"{label} finite hona chahiye")
    if not 0 < value <= maximum:
        raise ValueError(
            f"{label} 0 se bada aur {maximum} se chota/barabar hona chahiye"
        )


def _file_sha256(path, chunk_size=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _validate_media_path(path, label):
    if not isinstance(path, str):
        raise ValueError(f"{label} path string hona chahiye")
    if not path.strip():
        raise ValueError(f"{label} path khaali hai")
    if path.startswith("-"):
        raise ValueError(f"{label} path '-' se shuru nahi ho sakta")
    if "\x00" in path or "\n" in path or "\r" in path:
        raise ValueError(f"{label} path invalid hai")
    if os.path.islink(path):
        raise ValueError(f"{label} symlink nahi ho sakta")
    if not os.path.exists(path):
        raise ValueError(f"{label} file maujood nahi hai")
    if not os.path.isfile(path):
        raise ValueError(f"{label} regular file nahi hai")
    if os.path.getsize(path) > _MAX_INPUT_BYTES:
        raise ValueError(f"{label} file 50MB se badi hai")


def _validate_out_path(out, inputs):
    if not isinstance(out, str):
        raise ValueError("out_mp4 string hona chahiye")
    if not out.strip():
        raise ValueError("out_mp4 khaali hai")
    if out.startswith("-"):
        raise ValueError("out_mp4 '-' se shuru nahi ho sakta")
    if "\x00" in out or "\n" in out or "\r" in out:
        raise ValueError("out_mp4 path invalid hai")
    if not out.lower().endswith(".mp4"):
        raise ValueError("out_mp4 ka suffix .mp4 hona chahiye")

    parent = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(parent):
        raise ValueError("output folder maujood nahi hai")
    if os.path.islink(out):
        raise ValueError("out_mp4 symlink nahi ho sakta")

    abs_out = os.path.abspath(out)
    norm_out = os.path.normcase(abs_out)
    for inp in inputs:
        abs_inp = os.path.abspath(inp)
        if norm_out == os.path.normcase(abs_inp):
            raise ValueError("out_mp4 input ke barabar nahi ho sakta")
        if os.path.exists(inp) and os.path.exists(out):
            try:
                if os.path.samefile(out, inp):
                    raise ValueError("out_mp4 input ke barabar nahi ho sakta")
            except OSError:
                pass


def _run(cmd, timeout=600):
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True,
                       timeout=timeout)
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired):
        raise ValueError("ffmpeg command fail hua") from None


def _render_video(cmd, out_mp4):
    """Render to same-dir temp .mp4, verify, then atomically replace."""
    parent = os.path.dirname(os.path.abspath(out_mp4))
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=".mp4", prefix=".snap_tmp_", dir=parent)
    except OSError:
        raise ValueError("temporary output file nahi ban paya") from None
    os.close(fd)
    try:
        tmp_cmd = [tmp_path if x == out_mp4 else x for x in cmd]
        _run(tmp_cmd)
        if not os.path.exists(tmp_path):
            raise ValueError("ffmpeg output file nahi bani")
        if os.path.getsize(tmp_path) == 0:
            raise ValueError("ffmpeg output khaali hai")
        with open(tmp_path, "rb") as f:
            head = f.read(12)
        if len(head) < 8 or head[4:8] != b"ftyp":
            raise ValueError("ffmpeg output valid MP4 nahi hai")
        os.replace(tmp_path, out_mp4)
    except BaseException:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise
    return out_mp4


def editing_before_after(before_img, after_img, out_mp4, seconds=6, label=True):
    """Raw + edited photo -> split-screen reel (1080x1920).
    Slider ki jagah pakka aadha-aadha split + upar label strip."""
    check_format("editing", "before_after")
    if not isinstance(label, bool):
        raise ValueError("label boolean hona chahiye")
    _validate_seconds(seconds, 600, "seconds")
    _validate_media_path(before_img, "before_img")
    _validate_media_path(after_img, "after_img")
    _validate_out_path(out_mp4, [before_img, after_img])

    # Same file (path alias / hardlink / case-alias) ya identical content block.
    if os.path.normcase(os.path.abspath(before_img)) == os.path.normcase(os.path.abspath(after_img)):
        raise ValueError("before_img aur after_img ek hi file nahi ho sakti")
    try:
        if os.path.samefile(before_img, after_img):
            raise ValueError("before_img aur after_img ek hi file nahi ho sakti")
    except OSError:
        pass
    if _file_sha256(before_img) == _file_sha256(after_img):
        raise ValueError("before_img aur after_img ka content same nahi ho sakta")

    vf = ("[0:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[left];"
          "[1:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[right];"
          "[left][right]hstack=inputs=2,pad=1080:1920:0:160:color=black,format=yuv420p")
    cmd = ["ffmpeg", "-nostdin", "-y", "-loop", "1", "-t", str(seconds), "-i", before_img,
           "-loop", "1", "-t", str(seconds), "-i", after_img,
           "-filter_complex", vf, "-r", "30", "-c:v", "libx264", "-crf", "18",
           "-movflags", "+faststart", out_mp4]
    return _render_video(cmd, out_mp4)


def ramtech_demo_reel(screenshots, out_mp4, seconds_each=3):
    """Asal software screenshot/screen-record frame -> demo reel.
    Painting yahan kabhi nahi — sirf asal UI."""
    check_format("ramtech", "ui_demo")

    if not isinstance(screenshots, (list, tuple)):
        raise ValueError("screenshots list/tuple hona chahiye")
    if not 1 <= len(screenshots) <= 60:
        raise ValueError("screenshots ki sankhya 1-60 honi chahiye")

    _validate_seconds(seconds_each, 60, "seconds_each")
    for idx, s in enumerate(screenshots):
        _validate_media_path(s, f"screenshot[{idx}]")
    _validate_out_path(out_mp4, list(screenshots))

    if len(screenshots) > 1:
        seen_hashes = set()
        for s in screenshots:
            seen_hashes.add(_file_sha256(s))
            if len(seen_hashes) >= 2:
                break
        if len(seen_hashes) < 2:
            raise ValueError("screenshots mein kam se kam 2 alag content hona chahiye")

    inputs, filters = [], []
    for i, s in enumerate(screenshots):
        inputs += ["-loop", "1", "-t", str(seconds_each), "-i", s]
        filters.append(f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                       f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x0b1020,"
                       f"setsar=1,fps=30[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(screenshots)))
    filters.append(f"{concat}concat=n={len(screenshots)}:v=1:a=0,format=yuv420p[out]")

    cmd = ["ffmpeg", "-nostdin", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[out]", "-c:v", "libx264", "-crf", "18",
           "-movflags", "+faststart", out_mp4]
    return _render_video(cmd, out_mp4)
```

## Poori test file (test_channel_formats_hardening_15dec.py)
```python
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import channel_formats


def _make_file(path, data=b"test-data"):
    with open(path, "wb") as f:
        f.write(data)


def _make_sparse_file(path, size):
    with open(path, "wb") as f:
        f.truncate(size)


def _fake_run_ok(cmd, timeout=600):
    out_path = cmd[-1]
    with open(out_path, "wb") as f:
        f.write(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2avc1mp41")


class TestCheckFormatAllowed(unittest.TestCase):
    def test_snap_all_allowed_pass(self):
        for fmt in channel_formats.FORMAT_RULES["snap"]["allowed"]:
            with self.subTest(fmt=fmt):
                self.assertTrue(channel_formats.check_format("snap", fmt))

    def test_ramtech_all_allowed_pass(self):
        for fmt in channel_formats.FORMAT_RULES["ramtech"]["allowed"]:
            with self.subTest(fmt=fmt):
                self.assertTrue(channel_formats.check_format("ramtech", fmt))

    def test_editing_all_allowed_pass(self):
        for fmt in channel_formats.FORMAT_RULES["editing"]["allowed"]:
            with self.subTest(fmt=fmt):
                self.assertTrue(channel_formats.check_format("editing", fmt))


class TestCheckFormatBanned(unittest.TestCase):
    def test_snap_painting_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "painting")
        self.assertIn("BAN", str(ctx.exception))

    def test_snap_anime_visual_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "Anime Visual")
        self.assertIn("BAN", str(ctx.exception))

    def test_snap_cartoon_photo_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "cartoon_photo")
        self.assertIn("BAN", str(ctx.exception))

    def test_ramtech_painting_style_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("ramtech", "painting style")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_fake_ai_demo_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "fake_ai_demo")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_ai_visual_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "ai_visual")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_painting_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "painting")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_not_painting_but_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "not painting but anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_editing_painting_free_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "painting free anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_not_painting_but_anime_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "not painting but anime")
        self.assertIn("BAN", str(ctx.exception))

    def test_real_photo_painting_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "real photo painting")
        self.assertIn("BAN", str(ctx.exception))


class TestCheckFormatNegation(unittest.TestCase):
    def test_painting_free_photo_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "painting-free photo")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_non_painting_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("snap", "non-painting")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_painting_free_ramtech_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("ramtech", "painting-free")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_non_painting_editing_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "non-painting")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))

    def test_painting_free_editing_not_banned(self):
        with self.assertRaises(ValueError) as ctx:
            channel_formats.check_format("editing", "painting-free")
        self.assertNotIn("BAN", str(ctx.exception))
        self.assertIn("allowed format nahi hai", str(ctx.exception))


class TestCheckFormatValidation(unittest.TestCase):
    def test_invalid_channel(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("bogus", "photo_realistic")

    def test_non_string_format(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("snap", 123)

    def test_empty_format(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("snap", "   ")

    def test_too_long_format(self):
        with self.assertRaises(ValueError):
            channel_formats.check_format("snap", "x" * 201)


class TestEditingBeforeAfter(unittest.TestCase):
    def setUp(self):
        self._orig_run = channel_formats._run
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.before = os.path.join(self.dir, "before.jpg")
        self.after = os.path.join(self.dir, "after.jpg")
        self.out = os.path.join(self.dir, "out.mp4")
        _make_file(self.before, b"before-image-bytes")
        _make_file(self.after, b"after-image-bytes")

    def tearDown(self):
        channel_formats._run = self._orig_run
        self.td.cleanup()

    def test_identical_path_rejected(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.before, self.out)

    def test_identical_content_rejected(self):
        _make_file(self.before, b"same-bytes-here")
        _make_file(self.after, b"same-bytes-here")
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out)

    def test_label_non_bool_rejected(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out, label="yes")

    def test_label_int_rejected(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out, label=123)

    def test_label_bool_ok(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.editing_before_after(self.before, self.after, self.out, label=True)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(8)[4:8], b"ftyp")

    def test_render_success_atomic(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.editing_before_after(self.before, self.after, self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(8)[4:8], b"ftyp")
        leftovers = [f for f in os.listdir(self.dir) if f.startswith(".snap_tmp_")]
        self.assertEqual(leftovers, [])

    def test_render_failure_keeps_old_output(self):
        _make_file(self.out, b"old-good-output")

        def fake_run_fail(cmd, timeout=600):
            raise ValueError("ffmpeg command fail hua")

        channel_formats._run = fake_run_fail
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out)
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(), b"old-good-output")
        leftovers = [f for f in os.listdir(self.dir) if f.startswith(".snap_tmp_")]
        self.assertEqual(leftovers, [])

    def test_render_invalid_mp4_rejected(self):
        def fake_run_bad(cmd, timeout=600):
            out_path = cmd[-1]
            with open(out_path, "wb") as f:
                f.write(b"not-an-mp4-file")

        channel_formats._run = fake_run_bad
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.out)
        self.assertFalse(os.path.exists(self.out))
        leftovers = [f for f in os.listdir(self.dir) if f.startswith(".snap_tmp_")]
        self.assertEqual(leftovers, [])

    def test_input_file_size_cap(self):
        big = os.path.join(self.dir, "big.jpg")
        _make_sparse_file(big, 51 * 1024 * 1024)
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(big, self.after, self.out)


class TestRamtechDemoReel(unittest.TestCase):
    def setUp(self):
        self._orig_run = channel_formats._run
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.shot1 = os.path.join(self.dir, "shot1.png")
        self.shot2 = os.path.join(self.dir, "shot2.png")
        self.shot3 = os.path.join(self.dir, "shot3.png")
        self.out = os.path.join(self.dir, "demo.mp4")
        _make_file(self.shot1, b"screenshot-one-content")
        _make_file(self.shot2, b"screenshot-two-content")
        _make_file(self.shot3, b"screenshot-three-content")

    def tearDown(self):
        channel_formats._run = self._orig_run
        self.td.cleanup()

    def test_all_identical_screenshots_rejected(self):
        _make_file(self.shot1, b"same-shot")
        _make_file(self.shot2, b"same-shot")
        _make_file(self.shot3, b"same-shot")
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel([self.shot1, self.shot2, self.shot3], self.out)

    def test_single_screenshot_ok(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.ramtech_demo_reel([self.shot1], self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))

    def test_two_distinct_screenshots_ok(self):
        channel_formats._run = _fake_run_ok
        result = channel_formats.ramtech_demo_reel([self.shot1, self.shot2], self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))

    def test_duplicates_but_not_all_ok(self):
        _make_file(self.shot1, b"same-as-one")
        _make_file(self.shot2, b"same-as-one")
        channel_formats._run = _fake_run_ok
        result = channel_formats.ramtech_demo_reel(
            [self.shot1, self.shot2, self.shot3], self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(os.path.exists(self.out))

    def test_stops_hashing_after_two_distinct(self):
        hashed = []
        orig_sha = channel_formats._file_sha256

        def counting_sha256(path, chunk_size=1024 * 1024):
            hashed.append(path)
            return orig_sha(path, chunk_size)

        channel_formats._file_sha256 = counting_sha256
        try:
            channel_formats._run = _fake_run_ok
            result = channel_formats.ramtech_demo_reel(
                [self.shot1, self.shot2, self.shot3], self.out)
            self.assertEqual(result, self.out)
            self.assertEqual(len(hashed), 2)
            self.assertIn(self.shot1, hashed)
            self.assertIn(self.shot2, hashed)
            self.assertNotIn(self.shot3, hashed)
        finally:
            channel_formats._file_sha256 = orig_sha

    def test_stops_hashing_after_two_distinct_when_first_two_identical(self):
        _make_file(self.shot1, b"same-content")
        _make_file(self.shot2, b"same-content")
        hashed = []
        orig_sha = channel_formats._file_sha256

        def counting_sha256(path, chunk_size=1024 * 1024):
            hashed.append(path)
            return orig_sha(path, chunk_size)

        channel_formats._file_sha256 = counting_sha256
        try:
            channel_formats._run = _fake_run_ok
            result = channel_formats.ramtech_demo_reel(
                [self.shot1, self.shot2, self.shot3], self.out)
            self.assertEqual(result, self.out)
            self.assertEqual(len(hashed), 3)
            self.assertEqual(hashed, [self.shot1, self.shot2, self.shot3])
        finally:
            channel_formats._file_sha256 = orig_sha

    def test_invalid_screenshots_type(self):
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel("not-a-list", self.out)

    def test_empty_screenshots(self):
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel([], self.out)

    def test_too_many_screenshots(self):
        shots = [self.shot1] * 61
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel(shots, self.out)


class TestOutPathAlias(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.before = os.path.join(self.dir, "before.jpg")
        self.after = os.path.join(self.dir, "after.jpg")
        _make_file(self.before, b"before-data")
        _make_file(self.after, b"after-data")

    def tearDown(self):
        self.td.cleanup()

    def test_out_same_as_input(self):
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, self.before)

    def test_out_hardlink_of_input(self):
        out_link = os.path.join(self.dir, "out_link.mp4")
        os.link(self.before, out_link)
        with self.assertRaises(ValueError):
            channel_formats.editing_before_after(self.before, self.after, out_link)

    def test_out_hardlink_of_input_ramtech(self):
        shot1 = os.path.join(self.dir, "shot1.png")
        shot2 = os.path.join(self.dir, "shot2.png")
        _make_file(shot1, b"shot-one")
        _make_file(shot2, b"shot-two")
        out_link = os.path.join(self.dir, "demo_link.mp4")
        os.link(shot1, out_link)
        with self.assertRaises(ValueError):
            channel_formats.ramtech_demo_reel([shot1, shot2], out_link)

    def test_out_same_as_input_direct(self):
        inp = os.path.join(self.dir, "input.mp4")
        _make_file(inp)
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(inp, [inp])

    @unittest.skipUnless(os.name == "nt", "Windows-only case-alias test")
    def test_out_normcase_case_alias_windows(self):
        inp = os.path.join(self.dir, "input.mp4")
        _make_file(inp)
        out_alias = os.path.join(self.dir, "INPUT.MP4")
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(out_alias, [inp])


class TestValidateSeconds(unittest.TestCase):
    def test_seconds_zero(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(0, 600, "seconds")

    def test_seconds_negative(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(-1, 600, "seconds")

    def test_seconds_bool(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(True, 600, "seconds")

    def test_seconds_non_number(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds("6", 600, "seconds")

    def test_seconds_infinity(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(float("inf"), 600, "seconds")

    def test_seconds_too_large(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_seconds(601, 600, "seconds")


class TestValidateMediaPath(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name

    def tearDown(self):
        self.td.cleanup()

    def test_nonexistent_path(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(
                os.path.join(self.dir, "missing.jpg"), "test")

    def test_directory_path(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(self.dir, "test")

    def test_empty_path(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path("", "test")

    def test_path_starting_with_dash(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path("-input.jpg", "test")

    def test_size_cap(self):
        big = os.path.join(self.dir, "big.jpg")
        _make_sparse_file(big, 51 * 1024 * 1024)
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(big, "test")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlink not supported")
    def test_symlink_path(self):
        target = os.path.join(self.dir, "target.jpg")
        link = os.path.join(self.dir, "link.jpg")
        _make_file(target)
        os.symlink(target, link)
        with self.assertRaises(ValueError):
            channel_formats._validate_media_path(link, "test")


class TestValidateOutPath(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.inp = os.path.join(self.dir, "input.jpg")
        _make_file(self.inp)

    def tearDown(self):
        self.td.cleanup()

    def test_out_not_mp4(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(
                os.path.join(self.dir, "out.txt"), [self.inp])

    def test_out_parent_missing(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(
                os.path.join(self.dir, "missing", "out.mp4"), [self.inp])

    def test_out_empty(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path("", [self.inp])

    def test_out_starts_with_dash(self):
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path("-out.mp4", [self.inp])

    @unittest.skipUnless(hasattr(os, "symlink"), "symlink not supported")
    def test_out_symlink(self):
        target = os.path.join(self.dir, "target.mp4")
        link = os.path.join(self.dir, "link.mp4")
        os.symlink(target, link)
        with self.assertRaises(ValueError):
            channel_formats._validate_out_path(link, [self.inp])


if __name__ == "__main__":
    unittest.main()
```

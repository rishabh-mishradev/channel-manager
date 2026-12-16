# Mercury song_photo_gate hardening draft — 15 Dec 2026

**Status: DRAFT, asal pipeline apply NAHI.** Posting taale band, kuch post/deploy/push/network/secrets/migration nahi.

## Gap (probe se sabit, asal code par)
- `validate_song_photos([], [])` -> **PASS** (khaali song, zero photo).
- Near-duplicate mara hua: `_avg_hash` raw 8x8 grayscale bytes, `_hamming` bits <=4 — wahi photo +5% brightness JPEG re-encode par **PASS**. Saath mein har pair par dobara decode (O(n^2)) + dead loop.
- Extreme aspect 512x10000 **PASS**, GIF **PASS**, entry `status="failed"`/`"QUOTA"` **PASS**, `line_id=0.0`/`"0"` **PASS**.
- Shuffled manifest mein occurrences manifest order mein, galat line se paired.
- Symlink flag hota tha par target decode/hash bhi hota tha.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (11,347 token): module saaf, saare gap band; test file gayab.
- Corrected round (7,463 token): test file aaya, 20/22 — `ImageEnhance` import gayab (ERROR), shuffled test identical solid-red images (near-dup HOLD, ummeed PASS galat), pipeline path insert galat (`pipeline/` subdir assume). Muse test-splice 3 sudhaar.

## Final design
- Empty/blank-line HOLD, manifest cap 200, prompt cap 4000.
- Asal 64-bit average-hash (mean threshold), hamming threshold 8, har file ek hi baar hash.
- Aspect height/width 1.0–2.5, max dimension 20000, max pixels 40M (load se pehle size check).
- Sirf JPEG/PNG/WEBP still; animated/multi-frame HOLD.
- Status: absent/None/ready/ok/done theek, `quota` -> WAITING_FOR_FREE_QUOTA, baaki sab HOLD.
- line_id sirf exact int (bool/float/str reject), occurrences line_id order mein.
- Symlink decode/hash nahi; directory/zero-byte/truncated HOLD bina crash.
- Route exact match, supplied sha strict (whitespace HOLD) barkarar.

## Test (offline asal run, /tmp)
- Naya hardening test **22/22 PASS** network-zero (gradient fixtures).
- Maujooda bulk2 TestPhotoGate overlay **4/4 PASS**.
- Muse probe: distinct gradients PASS, quota WAITING, ready PASS, aspect 2.5 boundary PASS.

## Behaviour badlav owner ko batana hai
- Near-duplicate ab dono occurrence flag karega (pehle sirf baad wala duplicate-sha par).
- Aspect >2.5, GIF/animated, status failed/unknown ab HOLD — purana manifest aisa ho toh rukega.
- Threshold 8 / aspect cap calibration asal photos par **NOT VERIFIED**.

## Apply-ready
Haan draft ke roop mein — module replacement + `pipeline/tests/test_song_photo_gate_hardening.py` jodo, poori suite chalao. Caller generation_jobs mein photo manifest absent par PASS-note wala raasta alag hai, ye draft use nahi chhuta.

## Module (full replacement)
```python
# pipeline/song_photo_gate.py
"""Package 10: song photo gate (vertical real-photo posters).

Only routes in gen_images.PHOTO_QUALITY_ROUTES are acceptable.  Everything else
is a HOLD.  This module deliberately never calls a network.
"""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional, Tuple

PHOTO_QUALITY_ROUTES: frozenset[str] = frozenset()
_REAL_PHOTO_CHECK = None

MAX_MANIFEST_LINES = 200
MAX_PROMPT_LENGTH = 4000
MIN_DIMENSION = 512
MAX_ASPECT_RATIO = 2.5
MAX_PIXELS = 40_000_000
MAX_DIMENSION = 20_000
NEAR_DUPLICATE_HAMMING_THRESHOLD = 8
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
OK_STATUSES = {"ready", "ok", "done"}


def _load_routes() -> frozenset[str]:
    global PHOTO_QUALITY_ROUTES
    if PHOTO_QUALITY_ROUTES:
        return PHOTO_QUALITY_ROUTES
    try:
        from gen_images import PHOTO_QUALITY_ROUTES as _R  # type: ignore

        PHOTO_QUALITY_ROUTES = frozenset(_R)
    except Exception:  # noqa: BLE001
        try:
            from gen_images import PHOTO_QUALITY_ROUTES as _R  # type: ignore

            PHOTO_QUALITY_ROUTES = frozenset(_R)
        except Exception:  # noqa: BLE001
            PHOTO_QUALITY_ROUTES = frozenset()
    return PHOTO_QUALITY_ROUTES


def _load_real_photo_check() -> Optional[Tuple[Any, Any]]:
    global _REAL_PHOTO_CHECK
    if _REAL_PHOTO_CHECK is not None:
        return _REAL_PHOTO_CHECK
    try:
        from real_photo_rules import banned_style_in, validate_real_photo_prompt  # type: ignore

        _REAL_PHOTO_CHECK = (banned_style_in, validate_real_photo_prompt)
    except Exception:  # noqa: BLE001
        try:
            from real_photo_rules import banned_style_in, validate_real_photo_prompt  # type: ignore

            _REAL_PHOTO_CHECK = (banned_style_in, validate_real_photo_prompt)
        except Exception:  # noqa: BLE001
            _REAL_PHOTO_CHECK = (None, None)
    return _REAL_PHOTO_CHECK


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _avg_hash(path: str) -> Optional[int]:
    """Return a 64-bit average hash (int) or None on failure."""
    try:
        from PIL import Image  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    try:
        with Image.open(path) as im:
            im = im.convert("L").resize((8, 8), Image.BILINEAR)
            pixels = list(im.getdata())
            mean = sum(pixels) / len(pixels)
            hash_int = 0
            for i, p in enumerate(pixels):
                if p > mean:
                    hash_int |= 1 << i
            return hash_int
    except Exception:  # noqa: BLE001
        return None


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "HOLD",
        "problems": [reason],
        "warnings": [],
        "occurrences": [],
    }


def validate_song_photos(manifest: List[Dict[str, Any]], lines: List[str]) -> Dict[str, Any]:
    allowed_routes = _load_routes()
    if not isinstance(manifest, list):
        return _bad("manifest must be a list")
    if not isinstance(lines, list) or not all(isinstance(l, str) for l in lines):
        return _bad("lines must be a list of strings")
    if len(manifest) > MAX_MANIFEST_LINES or len(lines) > MAX_MANIFEST_LINES:
        return _bad("too many entries")
    if len(manifest) == 0 or len(lines) == 0:
        return _bad("no photos provided")
    if any(not line.strip() for line in lines):
        return _bad("blank line found")
    if len(manifest) != len(lines):
        return _bad("manifest size does not match number of lines")

    # Validate line_ids strictly
    try:
        ids = []
        for m in manifest:
            lid = m.get("line_id")
            if not isinstance(lid, int) or isinstance(lid, bool):
                raise ValueError
            ids.append(lid)
    except Exception:  # noqa: BLE001
        return _bad("line_id must be an integer")
    if len(set(ids)) != len(ids) or set(ids) != set(range(len(ids))):
        return _bad("line_ids must uniquely cover 0..n-1")

    problems: List[str] = []
    warnings: List[str] = []
    occurrences = []
    hashes_seen = {}
    hashes = []
    quota_requested = False

    banned, validator = _load_real_photo_check()

    for entry in manifest:
        lid = entry["line_id"]
        line = lines[lid]
        occ = {"line_id": lid, "ok": True, "problems": []}

        # route
        route = entry.get("route")
        if not isinstance(route, str):
            occ["problems"].append("route missing")
        elif route not in allowed_routes:
            occ["problems"].append(f"route not allowed: {route}")

        # status
        status_val = entry.get("status")
        if status_val is not None:
            if status_val == "quota":
                quota_requested = True
                occ["problems"].append("quota")
            elif status_val not in OK_STATUSES:
                occ["problems"].append(f"invalid status: {status_val}")

        # prompt
        prompt = entry.get("prompt", "")
        if not isinstance(prompt, str) or not prompt.strip():
            occ["problems"].append("prompt missing")
        elif len(prompt) > MAX_PROMPT_LENGTH:
            occ["problems"].append("prompt too long")
        elif banned is None or validator is None:
            occ["problems"].append("real-photo prompt validator unavailable")
        else:
            try:
                if not validator(prompt):
                    occ["problems"].append("prompt failed real-photo validation")
                if banned(prompt):
                    occ["problems"].append("banned style in prompt")
            except Exception:  # noqa: BLE001
                occ["problems"].append("real-photo prompt validator error")

        # path handling
        path = entry.get("path")
        width = height = None
        if not isinstance(path, str) or not os.path.exists(path):
            occ["problems"].append("file missing")
        else:
            if os.path.islink(path):
                occ["problems"].append("symlink not allowed")
            elif os.path.isdir(path):
                occ["problems"].append("path is a directory")
            else:
                try:
                    if os.path.getsize(path) == 0:
                        occ["problems"].append("file is empty")
                except OSError:
                    occ["problems"].append("cannot stat file")

                try:
                    from PIL import Image  # type: ignore
                except Exception:  # noqa: BLE001
                    occ["problems"].append("PIL unavailable")
                    Image = None

                if Image is not None:
                    try:
                        with Image.open(path) as im:
                            width, height = im.size
                            fmt = im.format
                            if fmt not in ALLOWED_IMAGE_FORMATS:
                                occ["problems"].append(f"unsupported image format: {fmt}")
                            n_frames = getattr(im, "n_frames", 1)
                            if n_frames > 1:
                                occ["problems"].append("animated image not allowed")
                            if width * height > MAX_PIXELS:
                                occ["problems"].append("image exceeds pixel limit")
                            if width > MAX_DIMENSION or height > MAX_DIMENSION:
                                occ["problems"].append("image dimension exceeds limit")
                            if width < MIN_DIMENSION or height < MIN_DIMENSION:
                                occ["problems"].append("dimensions below 512x512")
                            if width > height:
                                occ["problems"].append("not portrait/square (song visuals vertical)")
                            if height / width > MAX_ASPECT_RATIO:
                                occ["problems"].append("aspect ratio too tall")
                            occ["width"] = width
                            occ["height"] = height
                            if width * height <= MAX_PIXELS and width <= MAX_DIMENSION and height <= MAX_DIMENSION:
                                im.load()
                    except Exception:  # noqa: BLE001
                        occ["problems"].append("image decode failed")

                # Hash file (skip symlinks/directories)
                if not os.path.islink(path) and not os.path.isdir(path):
                    try:
                        sha = _sha256_file(path)
                    except Exception:  # noqa: BLE001
                        occ["problems"].append("cannot hash file")
                        sha = None
                    occ["sha256"] = sha
                    if sha:
                        hashes.append(sha)
                        if sha in hashes_seen:
                            occ["problems"].append("duplicate photo sha256")
                        hashes_seen[sha] = True
                    supplied = entry.get("sha256")
                    if supplied is not None:
                        if not isinstance(supplied, str):
                            occ["problems"].append("sha256 must be string")
                        elif sha != supplied.lower():
                            occ["problems"].append("sha256 mismatch")

                    # Compute average hash only if image dimensions are sane
                    if (
                        width is not None
                        and height is not None
                        and width * height <= MAX_PIXELS
                        and width <= MAX_DIMENSION
                        and height <= MAX_DIMENSION
                    ):
                        h_avg = _avg_hash(path)
                        if h_avg is not None:
                            occ["avg_hash"] = h_avg

        occ["ok"] = not occ["problems"]
        occurrences.append(occ)

    # Near-duplicate detection using average hashes
    for i in range(len(occurrences)):
        for j in range(i):
            if occurrences[i].get("sha256") and occurrences[i]["sha256"] == occurrences[j].get("sha256"):
                continue
            ha = occurrences[i].get("avg_hash")
            hb = occurrences[j].get("avg_hash")
            if ha is not None and hb is not None and _hamming(ha, hb) <= NEAR_DUPLICATE_HAMMING_THRESHOLD:
                occurrences[i]["problems"].append("near-duplicate photo")
                occurrences[j]["problems"].append("near-duplicate photo")

    # Finalize problems and ok flags
    all_problems = set()
    for occ in occurrences:
        occ["ok"] = not occ["problems"]
        all_problems.update(occ["problems"])

    # Sort by line_id
    occurrences.sort(key=lambda o: o["line_id"])

    if quota_requested:
        status = "WAITING_FOR_FREE_QUOTA"
    elif all_problems:
        status = "HOLD"
    else:
        status = "PASS"

    return {
        "status": status,
        "problems": sorted(all_problems),
        "warnings": warnings,
        "occurrences": occurrences,
    }
```

## Test file
```python
import unittest
import os
import sys
import tempfile
import shutil
import hashlib
from PIL import Image, ImageEnhance

# Ensure pipeline directory is in sys.path
# Assuming test file is in project root, pipeline is a subdirectory
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import song_photo_gate as photo_gate


class TestSongPhotoGate(unittest.TestCase):
    def setUp(self):
        # Save original globals
        self._orig_routes = photo_gate.PHOTO_QUALITY_ROUTES
        self._orig_check = photo_gate._REAL_PHOTO_CHECK
        # Set test values
        photo_gate.PHOTO_QUALITY_ROUTES = frozenset({"cloudflare"})
        photo_gate._REAL_PHOTO_CHECK = (lambda t: False, lambda t: True)
        # Create temp dir
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)

    def tearDown(self):
        # Restore globals
        photo_gate.PHOTO_QUALITY_ROUTES = self._orig_routes
        photo_gate._REAL_PHOTO_CHECK = self._orig_check

    def _make_image(self, filename, size=(600, 800), color=(255, 0, 0), fmt='PNG'):
        """Create a simple solid color image."""
        path = os.path.join(self.tmpdir, filename)
        img = Image.new('RGB', size, color)
        img.save(path, format=fmt)
        return path

    def _make_gradient(self, filename, size=(600, 800), fmt='PNG'):
        """Create a vertical gradient image."""
        path = os.path.join(self.tmpdir, filename)
        img = Image.new('RGB', size)
        px = img.load()
        w, h = size
        for y in range(h):
            for x in range(w):
                # Simple gradient: red channel varies with y
                px[x, y] = (int(255 * y / h), 0, 0)
        img.save(path, format=fmt)
        return path

    def _make_animated_webp(self, filename, size=(600, 800)):
        """Create an animated WEBP image."""
        path = os.path.join(self.tmpdir, filename)
        frames = []
        for i in range(3):
            img = Image.new('RGB', size, (i * 50, 0, 0))
            frames.append(img)
        frames[0].save(path, save_all=True, append_images=frames[1:], format='WEBP', duration=100, loop=0)
        return path

    def _make_gif(self, filename, size=(600, 800)):
        """Create a GIF image (non-animated)."""
        path = os.path.join(self.tmpdir, filename)
        img = Image.new('RGB', size, (0, 255, 0))
        img.save(path, format='GIF')
        return path

    def _make_symlink(self, target, linkname):
        """Create a symlink to target."""
        path = os.path.join(self.tmpdir, linkname)
        os.symlink(target, path)
        return path

    def _make_zero_byte(self, filename):
        path = os.path.join(self.tmpdir, filename)
        open(path, 'w').close()
        return path

    def _make_truncated(self, filename, size=(600, 800)):
        """Create a file that is not a valid image (truncated)."""
        path = os.path.join(self.tmpdir, filename)
        with open(path, 'wb') as f:
            f.write(b'not an image')
        return path

    def _make_directory(self, dirname):
        path = os.path.join(self.tmpdir, dirname)
        os.makedirs(path, exist_ok=True)
        return path

    def _manifest_entry(self, line_id, route='cloudflare', status='ready', prompt='a photo', path=None, sha256=None):
        entry = {
            'line_id': line_id,
            'route': route,
            'status': status,
            'prompt': prompt,
            'path': path,
        }
        if sha256 is not None:
            entry['sha256'] = sha256
        return entry

    def _run_validation(self, manifest, lines):
        return photo_gate.validate_song_photos(manifest, lines)

    # ---------- Tests ----------

    def test_empty_manifest_and_lines_hold(self):
        result = self._run_validation([], [])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('no photos provided', result['problems'])

    def test_blank_line_hold(self):
        path = self._make_image('img.png')
        manifest = [self._manifest_entry(0, path=path)]
        result = self._run_validation(manifest, [''])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('blank line found', result['problems'])

    def test_route_not_allowed_hold(self):
        path = self._make_image('img.png')
        manifest = [self._manifest_entry(0, route='other', path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('route not allowed: other', result['problems'])

    def test_duplicate_sha_hold(self):
        path = self._make_image('img.png')
        sha = hashlib.sha256(open(path, 'rb').read()).hexdigest()
        manifest = [
            self._manifest_entry(0, path=path, sha256=sha),
            self._manifest_entry(1, path=path, sha256=sha),
        ]
        result = self._run_validation(manifest, ['line1', 'line2'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('duplicate photo sha256', result['problems'])

    def test_missing_path_hold(self):
        manifest = [self._manifest_entry(0, path=None)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('file missing', result['problems'])

    def test_banned_prompt_hold(self):
        path = self._make_image('img.png')
        # Override validator to ban all prompts
        photo_gate._REAL_PHOTO_CHECK = (lambda t: True, lambda t: True)
        manifest = [self._manifest_entry(0, path=path, prompt='bad style')]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('banned style in prompt', result['problems'])

    def test_near_duplicate_hold(self):
        # Create gradient image
        grad1 = self._make_gradient('grad1.png')
        # Create near-duplicate: re-encode with +5% brightness
        img = Image.open(grad1)
        # Increase brightness by 5%
        enhancer = ImageEnhance.Brightness(img)
        img2 = enhancer.enhance(1.05)
        grad2 = os.path.join(self.tmpdir, 'grad2.jpg')
        img2.save(grad2, format='JPEG', quality=95)
        manifest = [
            self._manifest_entry(0, path=grad1),
            self._manifest_entry(1, path=grad2),
        ]
        result = self._run_validation(manifest, ['line1', 'line2'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('near-duplicate photo', result['problems'])

    def test_two_distinct_gradients_pass(self):
        grad1 = self._make_gradient('grad1.png')
        # Create a different gradient (e.g., horizontal)
        grad2 = os.path.join(self.tmpdir, 'grad2.png')
        img = Image.new('RGB', (600, 800))
        px = img.load()
        for y in range(800):
            for x in range(600):
                px[x, y] = (0, int(255 * x / 600), 0)
        img.save(grad2, format='PNG')
        manifest = [
            self._manifest_entry(0, path=grad1),
            self._manifest_entry(1, path=grad2),
        ]
        result = self._run_validation(manifest, ['line1', 'line2'])
        self.assertEqual(result['status'], 'PASS')

    def test_extreme_aspect_hold(self):
        path = self._make_image('tall.png', size=(512, 10000))
        manifest = [self._manifest_entry(0, path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('aspect ratio too tall', result['problems'])

    def test_gif_hold(self):
        path = self._make_gif('anim.gif')
        manifest = [self._manifest_entry(0, path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('unsupported image format: GIF', result['problems'])

    def test_animated_webp_hold(self):
        path = self._make_animated_webp('anim.webp')
        manifest = [self._manifest_entry(0, path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('animated image not allowed', result['problems'])

    def test_status_quota_waiting(self):
        path = self._make_image('img.png')
        manifest = [self._manifest_entry(0, status='quota', path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'WAITING_FOR_FREE_QUOTA')

    def test_status_failed_or_quota_hold(self):
        path = self._make_image('img.png')
        for status in ['failed', 'QUOTA']:
            manifest = [self._manifest_entry(0, status=status, path=path)]
            result = self._run_validation(manifest, ['line'])
            self.assertEqual(result['status'], 'HOLD')
            self.assertIn(f'invalid status: {status}', result['problems'])

    def test_status_ready_pass(self):
        path = self._make_image('img.png')
        manifest = [self._manifest_entry(0, status='ready', path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'PASS')

    def test_line_id_invalid_types_hold(self):
        path = self._make_image('img.png')
        for bad_id in [0.0, "0", True]:
            manifest = [self._manifest_entry(bad_id, path=path)]
            result = self._run_validation(manifest, ['line'])
            self.assertEqual(result['status'], 'HOLD')
            self.assertIn('line_id must be an integer', result['problems'])

    def test_shuffled_manifest_sorted_by_line_id(self):
        path1 = self._make_gradient('img1.png')
        path2 = self._make_image('img2.png', color=(0, 0, 255))
        # Create two valid entries
        manifest = [
            self._manifest_entry(1, path=path2),
            self._manifest_entry(0, path=path1),
        ]
        result = self._run_validation(manifest, ['line0', 'line1'])
        self.assertEqual(result['status'], 'PASS')
        # occurrences should be sorted by line_id
        self.assertEqual([occ['line_id'] for occ in result['occurrences']], [0, 1])

    def test_symlink_hold(self):
        target = self._make_image('target.png')
        link = self._make_symlink(target, 'link.png')
        manifest = [self._manifest_entry(0, path=link)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('symlink not allowed', result['problems'])

    def test_truncated_zero_byte_directory_hold_no_crash(self):
        # Truncated file
        trunc = self._make_truncated('trunc.png')
        manifest = [self._manifest_entry(0, path=trunc)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('image decode failed', result['problems'])

        # Zero-byte file
        zero = self._make_zero_byte('zero.png')
        manifest = [self._manifest_entry(0, path=zero)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('file is empty', result['problems'])

        # Directory
        d = self._make_directory('dir')
        manifest = [self._manifest_entry(0, path=d)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('path is a directory', result['problems'])

    def test_prompt_too_long_hold(self):
        path = self._make_image('img.png')
        long_prompt = 'a' * 4001
        manifest = [self._manifest_entry(0, path=path, prompt=long_prompt)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('prompt too long', result['problems'])

    def test_201_entries_hold(self):
        # Create 201 valid entries
        manifest = []
        lines = []
        for i in range(201):
            path = self._make_image(f'img{i}.png')
            manifest.append(self._manifest_entry(i, path=path))
            lines.append(f'line{i}')
        result = self._run_validation(manifest, lines)
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('too many entries', result['problems'])

    def test_supplied_sha_mismatch_hold(self):
        path = self._make_image('img.png')
        actual_sha = hashlib.sha256(open(path, 'rb').read()).hexdigest()
        wrong_sha = '0' * 64
        manifest = [self._manifest_entry(0, path=path, sha256=wrong_sha)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn('sha256 mismatch', result['problems'])

    def test_valid_single_png_pass_with_details(self):
        path = self._make_image('img.png', size=(600, 800))
        sha = hashlib.sha256(open(path, 'rb').read()).hexdigest()
        manifest = [self._manifest_entry(0, path=path)]
        result = self._run_validation(manifest, ['line'])
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(len(result['occurrences']), 1)
        occ = result['occurrences'][0]
        self.assertEqual(occ['width'], 600)
        self.assertEqual(occ['height'], 800)
        self.assertEqual(occ['sha256'], sha)


if __name__ == '__main__':
    unittest.main()
```

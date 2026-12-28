import unittest
import os
import sys
import tempfile
import shutil
import hashlib
from PIL import Image, ImageEnhance

# Ensure pipeline directory is in sys.path
# Test file pipeline/tests/ mein hai; pipeline/ uska parent hai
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
            # Run #81: canonical prompt SHA proof lazmi hai gate mein.
            'prompt_sha256': photo_gate.prompt_sha256(prompt),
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
                px[x, y] = (0, 255 if (x // 150 + y // 150) % 2 else 0, int(255 * x / 600))  # run89 dHash: checker alag scene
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

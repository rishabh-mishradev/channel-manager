```python
def _run_image(item, out_dir, env):
    # Normalize env (None => {})
    env = env or {}

    # Determine which photo-quality services are configured
    has_cf = bool((env.get("CLOUDFLARE_ACCOUNT_ID") or env.get("CF_ACCOUNT_ID"))
                  and (env.get("CLOUDFLARE_API_TOKEN") or env.get("CF_API_TOKEN")))
    has_zhipu = bool(env.get("ZHIPU_API_KEY"))
    if not (has_cf or has_zhipu):
        return _blocked("photo-quality image key nahi hai "
                        "(CLOUDFLARE_API_TOKEN+ACCOUNT_ID ya "
                        "ZHIPU_API_KEY GitHub Secret chahiye) — "
                        "painting-jaisi draft route (Pollinations/OVH) "
                        "niyam se band hai, isliye image nahi bani")

    import gen_images
    import io
    from PIL import Image

    prompt = (item.get("image_prompt") or item.get("prompt")
              or item.get("topic") or item.get("title") or "")
    if not str(prompt).strip():
        return _blocked("image prompt khaali hai — title/topic/prompt do")

    # Sanitize id for safe filename
    raw_id = item.get('id') or ''
    safe_id = re.sub(r'[^A-Za-z0-9_-]', '_', str(raw_id))
    if not safe_id:
        safe_id = 'image'

    os.makedirs(out_dir, exist_ok=True)
    base_path = os.path.join(out_dir, safe_id)

    # Dimension validation helper
    def validate_dim(val, default, dim_name):
        if val is None:
            return default
        if isinstance(val, bool):
            raise ValueError(f"{dim_name} bool nahi ho sakta")
        if isinstance(val, float):
            raise ValueError(f"{dim_name} float nahi ho sakta")
        if isinstance(val, str):
            if not val.strip().isdigit():
                raise ValueError(f"{dim_name} numeric string hona chahiye")
            val = int(val)
        elif isinstance(val, int):
            pass
        else:
            raise ValueError(f"{dim_name} invalid type {type(val).__name__}")
        if val < 256 or val > 2048:
            raise ValueError(f"{dim_name} 256..2048 ke andar hona chahiye")
        return val

    try:
        width = validate_dim(item.get("width"), 768, "width")
        height = validate_dim(item.get("height"), 1344, "height")
    except ValueError as e:
        return _blocked(str(e))

    # Helper to redact secrets from error messages
    def redact(text):
        for v in env.values():
            if isinstance(v, str) and len(v) >= 8:
                text = text.replace(v, '<redacted>')
        return text

    errors = []
    for name, fn in gen_images.ROUTES:
        if name not in gen_images.PHOTO_QUALITY_ROUTES:
            continue
        # Gate by available credentials
        if name == "cloudflare" and not has_cf:
            continue
        if name == "zhipu" and not has_zhipu:
            continue

        try:
            data = fn(gen_images.scene_prompt(str(prompt)),
                      w=width,
                      h=height, seed=42)

            # Validate data type
            if not isinstance(data, (bytes, bytearray)):
                raise RuntimeError(f"bytes nahi aaya ({type(data).__name__})")

            if len(data) < 5000:
                raise RuntimeError(f"image nahi aayi ({len(data)} bytes)")
            if not gen_images._is_image(data):
                raise RuntimeError("image magic bytes match nahi karte")

            # Full decode with PIL
            image = Image.open(io.BytesIO(bytes(data)))
            image.load()  # force full decode
            fmt = image.format
            if fmt not in ("JPEG", "PNG", "WEBP"):
                raise RuntimeError(f"unsupported format: {fmt}")

            w_img, h_img = image.size
            if min(w_img, h_img) < 512:
                raise RuntimeError(f"image chhoti hai ({w_img}x{h_img})")

            # Aspect ratio within 25% of requested
            requested_aspect = width / height
            actual_aspect = w_img / h_img
            if abs(requested_aspect - actual_aspect) / requested_aspect > 0.25:
                raise RuntimeError(
                    f"aspect ratio galat hai (requested {requested_aspect:.2f}, "
                    f"got {actual_aspect:.2f})")

            # Extension from actual format
            ext_map = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
            ext = ext_map[fmt]
            path = base_path + ext

            # Safety: path must stay inside out_dir
            real_out = os.path.realpath(out_dir)
            real_path = os.path.realpath(path)
            assert os.path.commonpath([real_out, real_path]) == real_out, \
                "path out_dir ke bahar hai"

            with open(path, "wb") as f:
                f.write(data)
            return _done(path, os.path.basename(path), {"route": name})

        except Exception as e:  # noqa: BLE001
            msg = redact(f"{name}: {e}")
            if len(msg) > 300:
                msg = msg[:300] + "..."
            errors.append(msg)

    if errors:
        return _blocked("photo route fail: " + " | ".join(errors))
    return _blocked("photo route fail: koi route available nahi")
```

```python
import sys
import os
import tempfile
import unittest
import io
from unittest.mock import patch, MagicMock

from PIL import Image as PILImage

import generation_jobs


def _make_image(width, height, fmt='JPEG'):
    """Generate a real image with minimal noise, -> bytes."""
    # Use random bytes to create a unique image
    data = os.urandom(width * height * 3)
    img = PILImage.frombytes('RGB', (width, height), data)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _magic_is_image(data):
    """Cheap magic-byte check for test stub."""
    if data[:3] == b'\xff\xd8\xff':
        return True
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return True
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return True
    return False


class FakeGenImages:
    def __init__(self, routes=None, photo_routes=None):
        self.ROUTES = routes or []
        self.PHOTO_QUALITY_ROUTES = photo_routes or {'cloudflare', 'zhipu'}
        self._is_image = staticmethod(_magic_is_image)
        self.scene_prompt = staticmethod(lambda s: s)


class TestRunImage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out_dir = self.tmp.name
        self.blocked_calls = []
        self.done_calls = []

        # Patch module globals
        self.patcher_blocked = patch.object(generation_jobs, '_blocked',
                                            side_effect=self._fake_blocked)
        self.patcher_done = patch.object(generation_jobs, '_done',
                                         side_effect=self._fake_done)
        self.patcher_blocked.start()
        self.patcher_done.start()

        # Placeholder for fake gen_images module
        self.fake_gen = FakeGenImages()
        sys.modules['gen_images'] = self.fake_gen

    def tearDown(self):
        self.patcher_blocked.stop()
        self.patcher_done.stop()
        sys.modules.pop('gen_images', None)
        self.tmp.cleanup()

    def _fake_blocked(self, reason):
        self.blocked_calls.append(reason)
        return ('blocked', reason)

    def _fake_done(self, path, artifact, extra):
        self.done_calls.append((path, artifact, extra))
        return ('done', path, artifact, extra)

    def _clear_calls(self):
        self.blocked_calls.clear()
        self.done_calls.clear()

    def _make_route(self, name, data_provider):
        """Create a route entry (name, fn) where fn calls data_provider."""
        def route_fn(prompt, w=None, h=None, seed=None):
            return data_provider(prompt, w, h, seed)
        return (name, route_fn)

    # ---------- Test cases ----------

    def test_happy_portrait_jpeg(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        jpeg_data = _make_image(768, 1344, 'JPEG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: jpeg_data),
            self._make_route('zhipu', lambda p, w, h, s: (_ for _ in ()).throw(AssertionError('should not be called'))),
        ]
        item = {'id': 'img1', 'prompt': 'hello', 'width': 768, 'height': 1344}
        result = generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.done_calls), 1)
        path, artifact, extra = self.done_calls[0]
        self.assertTrue(path.endswith('.jpg'))
        self.assertEqual(artifact, 'img1.jpg')
        self.assertEqual(extra, {'route': 'cloudflare'})
        self.assertTrue(os.path.isfile(path))
        self.assertFalse(self.blocked_calls)

    def test_png_artifact(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        png_data = _make_image(768, 1344, 'PNG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: png_data),
        ]
        item = {'id': 'png1', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.done_calls), 1)
        path, artifact, _ = self.done_calls[0]
        self.assertTrue(path.endswith('.png'))
        self.assertEqual(artifact, 'png1.png')

    def test_id_sanitization(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        jpeg_data = _make_image(768, 1344, 'JPEG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: jpeg_data),
        ]
        item = {'id': '../../evil', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.done_calls), 1)
        path, artifact, _ = self.done_calls[0]
        self.assertEqual(artifact, 'evil.jpg')
        # Ensure file is inside out_dir
        real_out = os.path.realpath(self.out_dir)
        real_path = os.path.realpath(path)
        self.assertEqual(os.path.commonpath([real_out, real_path]), real_out)
        self.assertTrue(os.path.isfile(path))

    def test_invalid_dimensions(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        jpeg_data = _make_image(768, 1344, 'JPEG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: jpeg_data),
        ]
        bad_widths = ['abc', 0, -5, 99999, True, 768.9]
        for w in bad_widths:
            with self.subTest(width=w):
                self._clear_calls()
                item = {'id': 'dim', 'prompt': 'x', 'width': w, 'height': 1344}
                generation_jobs._run_image(item, self.out_dir, env)
                self.assertEqual(len(self.blocked_calls), 1)
                self.assertFalse(self.done_calls)

    def test_only_zhipu_key_skips_cloudflare(self):
        env = {'ZHIPU_API_KEY': 'zkey'}
        cloudflare_called = []
        zhipu_data = _make_image(768, 1344, 'JPEG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: cloudflare_called.append(True) or b''),
            self._make_route('zhipu', lambda p, w, h, s: zhipu_data),
        ]
        item = {'id': 'z', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertFalse(cloudflare_called)
        self.assertEqual(len(self.done_calls), 1)
        self.assertEqual(self.done_calls[0][2], {'route': 'zhipu'})

    def test_pollinations_never_called(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        poll_called = []
        jpeg_data = _make_image(768, 1344, 'JPEG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: jpeg_data),
            self._make_route('pollinations', lambda p, w, h, s: poll_called.append(True) or b''),
        ]
        item = {'id': 'p', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertFalse(poll_called)
        self.assertEqual(len(self.done_calls), 1)

    def test_truncated_jpeg_blocked(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        full_jpeg = _make_image(768, 1344, 'JPEG')
        truncated = full_jpeg[:100]  # only header
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: truncated),
        ]
        item = {'id': 't', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        self.assertIn('photo route fail', self.blocked_calls[0])
        self.assertFalse(self.done_calls)

    def test_landscape_vs_portrait_blocked(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        landscape_jpeg = _make_image(1344, 768, 'JPEG')  # reversed
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: landscape_jpeg),
        ]
        item = {'id': 'l', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        self.assertIn('aspect ratio', self.blocked_calls[0])
        self.assertFalse(self.done_calls)

    def test_small_64x64_blocked(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        small_jpeg = _make_image(64, 64, 'JPEG')
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: small_jpeg),
        ]
        item = {'id': 's', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        self.assertIn('chhoti', self.blocked_calls[0])
        self.assertFalse(self.done_calls)

    def test_data_none_and_str_blocked(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        self.fake_gen.ROUTES = [
            self._make_route('cloudflare', lambda p, w, h, s: None),
            self._make_route('zhipu', lambda p, w, h, s: "some string"),
        ]
        item = {'id': 'x', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        self.assertIn('bytes nahi aaya', self.blocked_calls[0])
        self.assertFalse(self.done_calls)

    def test_secret_redaction_in_errors(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'SUPER_SECRET_TOKEN_123'}
        secret = env['CLOUDFLARE_API_TOKEN']
        def route_fn(prompt, w=None, h=None, seed=None):
            raise RuntimeError(f"failed with {secret} inside")
        self.fake_gen.ROUTES = [('cloudflare', route_fn)]
        item = {'id': 'r', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        msg = self.blocked_calls[0]
        self.assertNotIn(secret, msg)
        self.assertIn('<redacted>', msg)

    def test_env_none_blocked(self):
        env = None
        item = {'id': 'n', 'prompt': 'x', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        self.assertIn('photo-quality', self.blocked_calls[0])
        self.assertFalse(self.done_calls)

    def test_empty_prompt_blocked(self):
        env = {'CLOUDFLARE_ACCOUNT_ID': 'acc', 'CLOUDFLARE_API_TOKEN': 'tok'}
        item = {'id': 'e', 'width': 768, 'height': 1344}
        generation_jobs._run_image(item, self.out_dir, env)

        self.assertEqual(len(self.blocked_calls), 1)
        self.assertIn('khaali', self.blocked_calls[0])
        self.assertFalse(self.done_calls)


if __name__ == '__main__':
    unittest.main()
```
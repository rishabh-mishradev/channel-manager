```python
def _run_thumbnail(item, out_dir, env):
    import os, supabase_sync
    channel = item.get('channel')
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")
    
    # normalize and strip title
    title = str(item.get('thumbnail_title') or item.get('hook_line') or item.get('title') or item.get('topic') or '').strip()
    suffix = f" | {supabase_sync.CHANNEL_NAMES[channel]}"
    if title.endswith(suffix):
        title = title[:-len(suffix)].strip()
    if not title:
        return _blocked("thumbnail title khaali hai — thumbnail_title/hook_line/title do")
    
    bg_path = item.get('bg_path') or item.get('background_path') or None
    bg_route = None
    bg_note = None
    require_flux = item.get('require_flux', False)
    
    if bg_path:
        if not os.path.isfile(bg_path):
            return _blocked(f"bg file missing: {bg_path}")
        try:
            from PIL import Image
            with Image.open(bg_path) as im:
                im.verify()
        except Exception as e:
            return _blocked(f"bg corrupt: {bg_path} - {e}")
        bg_route = "asal-screenshot"
    else:
        if channel == 'snap':
            scene = item.get('image_prompt') or item.get('topic') or title
            try:
                bg_path, route_or_err = _flux_bg(scene, out_dir, env)
            except Exception as e:
                return _blocked(f"flux bg failed: {e}")
            if bg_path:
                bg_route = f"{route_or_err}-flux"
            else:
                bg_note = route_or_err
                if require_flux:
                    return _blocked('FLUX thumbnail maanga tha par bg nahi bana: ' + bg_note)
        else:
            bg_note = f"{supabase_sync.CHANNEL_NAMES[channel]} par FLUX/AI background niyam se band hai (asal demo/before-after chahiye) — bg_path mein asal screenshot do toh variant C usi par banega"
    
    os.makedirs(out_dir, exist_ok=True)
    
    try:
        import thumbnail_engine
        variants = thumbnail_engine.ab_variants(title, channel, out_dir, bg_image=bg_path)
    except Exception as e:
        return _blocked(f"ab_variants: {type(e).__name__}: {e}"[:300])
    
    if not isinstance(variants, list) or not variants:
        return _blocked("empty variants list")
    
    import math
    seen = set()
    clean = []
    from PIL import Image
    for i, var in enumerate(variants):
        if not isinstance(var, dict):
            return _blocked(f"variant {i} not dict")
        v = var.get('variant')
        if v not in ('A','B','C') or v in seen:
            return _blocked(f"variant {v} invalid/dup")
        seen.add(v)
        p = var.get('path')
        if not p or not isinstance(p, str) or not os.path.isfile(p) or os.path.getsize(p) == 0:
            return _blocked(f"{v}: path invalid")
        try:
            with Image.open(p) as im:
                im.verify()
            with Image.open(p) as im:
                if im.format != 'PNG' or im.size != (1280, 720):
                    return _blocked(f"{v}: not 1280x720 PNG")
        except Exception:
            return _blocked(f"{v}: PIL decode fail")
        b = var.get('bytes')
        if isinstance(b, bool) or not isinstance(b, int) or b != os.path.getsize(p):
            return _blocked(f"{v}: bytes mismatch")
        c = var.get('contrast_text_bg')
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not (c >= 3.0 and math.isfinite(c)):
            return _blocked(f"{v}: contrast bad")
        sz = var.get('safe_zone')
        if not isinstance(sz, dict) or sz.get('ok') is not True:
            return _blocked(f"{v}: safe_zone bad")
        clean.append({'variant': v, 'artifact': os.path.basename(p), 'bytes': b, 'contrast': c, '_path': p})
    
    if bg_path and 'C' not in seen:
        return _blocked("bg used but no variant C")
    
    main = 'C' if 'C' in seen else clean[0]['variant']
    main_entry = next(x for x in clean if x['variant'] == main)
    main_full_path = main_entry['_path']
    main_artifact = main_entry['artifact']
    public_variants = [{'variant': x['variant'], 'artifact': x['artifact'], 'bytes': x['bytes'], 'contrast': x['contrast']} for x in clean]
    route = f"{bg_route}+thumbnail-engine" if bg_route else "pillow-thumbnail-engine (FLUX nahi chala)"
    note = f"thumbnail {main} variant, kul {len(clean)} A/B/C artifact mein"
    if bg_note:
        note += "; " + bg_note
    return _done(main_full_path, main_artifact, {'route': route, 'generation_note': note, 'thumbnail_variants': public_variants})
```

```python
import os
import tempfile
import unittest
from unittest.mock import patch

import generation_jobs
import supabase_sync
import thumbnail_engine
from PIL import Image


def make_png(path, size=(1280, 720)):
    Image.new('RGB', size, 'red').save(path, 'PNG')


class TestRunThumbnail(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.out_dir = os.path.join(self.tmpdir.name, 'out')
        os.makedirs(self.out_dir, exist_ok=True)
        self.cwd = os.path.join(self.tmpdir.name, 'cwd')
        os.makedirs(self.cwd, exist_ok=True)
        self.old_cwd = os.getcwd()
        os.chdir(self.cwd)

    def tearDown(self):
        os.chdir(self.old_cwd)

    def build_variants(self, paths):
        variants = []
        for v, p in zip('ABC', paths):
            make_png(p)
            variants.append({
                'variant': v,
                'path': p,
                'bytes': os.path.getsize(p),
                'contrast_text_bg': 4.0,
                'safe_zone': {'ok': True},
            })
        return variants

    def test_happy_path_done_full_path_basename(self):
        bg = os.path.join(self.tmpdir.name, 'bg.png')
        make_png(bg, (100, 100))
        vpaths = [os.path.join(self.out_dir, f'{v}.png') for v in 'ABC']
        variants = self.build_variants(vpaths)

        with patch.object(supabase_sync, 'CHANNEL_NAMES', {'yt': 'YouTube'}), \
             patch.object(thumbnail_engine, 'ab_variants', return_value=variants), \
             patch.object(generation_jobs, '_done') as done_mock, \
             patch.object(generation_jobs, '_blocked') as blocked_mock:
            item = {'channel': 'yt', 'thumbnail_title': 'Hello World', 'bg_path': bg}
            generation_jobs._run_thumbnail(item, self.out_dir, {})

            self.assertFalse(blocked_mock.called)
            self.assertEqual(done_mock.call_count, 1)
            args = done_mock.call_args[0]
            self.assertEqual(args[0], vpaths[2])  # full path for C variant
            self.assertEqual(args[1], 'C.png')     # basename only

            extra = args[2]
            self.assertEqual(extra['route'], 'asal-screenshot+thumbnail-engine')
            self.assertIn('C', extra['generation_note'])
            th = extra['thumbnail_variants']
            self.assertEqual(len(th), 3)
            for entry in th:
                self.assertNotIn('/', entry['artifact'])
                self.assertNotIn('_path', entry)
                self.assertIn('variant', entry)
                self.assertIn('bytes', entry)
                self.assertIn('contrast', entry)

    def test_corrupt_variant_blocked(self):
        bg = os.path.join(self.tmpdir.name, 'bg.png')
        make_png(bg, (100, 100))
        corrupt = os.path.join(self.out_dir, 'A.png')
        with open(corrupt, 'wb') as f:
            f.write(b'this is not a png' * 10)

        variants = [{'variant': 'A', 'path': corrupt}]

        with patch.object(supabase_sync, 'CHANNEL_NAMES', {'yt': 'YouTube'}), \
             patch.object(thumbnail_engine, 'ab_variants', return_value=variants), \
             patch.object(generation_jobs, '_done') as done_mock, \
             patch.object(generation_jobs, '_blocked') as blocked_mock:
            item = {'channel': 'yt', 'thumbnail_title': 'T', 'bg_path': bg}
            generation_jobs._run_thumbnail(item, self.out_dir, {})

            self.assertFalse(done_mock.called)
            self.assertTrue(blocked_mock.called)
            self.assertIn('PIL decode fail', blocked_mock.call_args[0][0])

    def test_contrast_inf_blocked(self):
        bg = os.path.join(self.tmpdir.name, 'bg.png')
        make_png(bg, (100, 100))
        vpath = os.path.join(self.out_dir, 'A.png')
        make_png(vpath)
        variants = [{
            'variant': 'A',
            'path': vpath,
            'bytes': os.path.getsize(vpath),
            'contrast_text_bg': float('inf'),
            'safe_zone': {'ok': True},
        }]

        with patch.object(supabase_sync, 'CHANNEL_NAMES', {'yt': 'YouTube'}), \
             patch.object(thumbnail_engine, 'ab_variants', return_value=variants), \
             patch.object(generation_jobs, '_done') as done_mock, \
             patch.object(generation_jobs, '_blocked') as blocked_mock:
            item = {'channel': 'yt', 'thumbnail_title': 'T', 'bg_path': bg}
            generation_jobs._run_thumbnail(item, self.out_dir, {})

            self.assertFalse(done_mock.called)
            self.assertTrue(blocked_mock.called)
            self.assertIn('contrast bad', blocked_mock.call_args[0][0])

    def test_ramtech_no_bg_no_flux(self):
        vpaths = [os.path.join(self.out_dir, f'{v}.png') for v in 'ABC']
        variants = self.build_variants(vpaths)

        with patch.object(supabase_sync, 'CHANNEL_NAMES', {'ig': 'Instagram'}), \
             patch.object(thumbnail_engine, 'ab_variants', return_value=variants), \
             patch.object(generation_jobs, '_flux_bg') as flux_mock, \
             patch.object(generation_jobs, '_done') as done_mock, \
             patch.object(generation_jobs, '_blocked') as blocked_mock:
            item = {'channel': 'ig', 'thumbnail_title': 'T'}
            generation_jobs._run_thumbnail(item, self.out_dir, {})

            flux_mock.assert_not_called()
            self.assertTrue(done_mock.called)
            self.assertFalse(blocked_mock.called)
            extra = done_mock.call_args[0][2]
            self.assertEqual(extra['route'], 'pillow-thumbnail-engine (FLUX nahi chala)')


if __name__ == '__main__':
    unittest.main()
```
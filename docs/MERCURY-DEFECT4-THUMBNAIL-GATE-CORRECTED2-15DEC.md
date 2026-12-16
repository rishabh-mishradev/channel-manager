```python
def _run_thumbnail(item, out_dir, env):
    import os, supabase_sync
    channel = item.get('channel')
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"unknown channel: {channel}", "thumbnail")
    title = item.get('thumbnail_title') or item.get('hook_line') or item.get('title') or item.get('topic') or ''
    suffix = f" | {supabase_sync.CHANNEL_NAMES[channel]}"
    if title.endswith(suffix):
        title = title[:-len(suffix)].strip()
    if not title:
        return _blocked("empty title", "thumbnail")
    bg_path = item.get('bg_path') or item.get('background_path') or None
    bg_route = None
    bg_note = None
    require_flux = item.get('require_flux', False)
    if bg_path:
        if not os.path.isfile(bg_path):
            return _blocked(f"bg file missing: {bg_path}", "thumbnail")
        try:
            from PIL import Image
            with Image.open(bg_path) as im:
                im.verify()
        except Exception as e:
            return _blocked(f"bg corrupt: {bg_path} - {e}", "thumbnail")
        bg_route = "asal-screenshot"
    else:
        try:
            bg_path, bg_route = _flux_bg(item.get('scene'), out_dir, env)
        except Exception as e:
            return _blocked(f"flux bg failed: {e}", "thumbnail")
        if bg_route:
            bg_route = bg_route if bg_route != "error" else None
        if not bg_path:
            bg_route = None
            bg_note = "FLUX/AI band + asal screenshot"
            if require_flux:
                return _blocked("require_flux but no bg", "thumbnail")
    # bg_path may now be from flux or given
    try:
        import thumbnail_engine
        variants = thumbnail_engine.ab_variants(title, channel, out_dir, bg_image=bg_path)
    except Exception as e:
        return _blocked(f"ab_variants: {type(e).__name__}: {e}"[:300], "thumbnail")
    if not isinstance(variants, list) or not variants:
        return _blocked("empty variants list", "thumbnail")
    seen = set()
    clean = []
    from PIL import Image
    for i, var in enumerate(variants):
        if not isinstance(var, dict):
            return _blocked(f"variant {i} not dict", "thumbnail")
        v = var.get('variant')
        if v not in ('A','B','C') or v in seen:
            return _blocked(f"variant {v} invalid/dup", "thumbnail")
        seen.add(v)
        p = var.get('path')
        if not p or not isinstance(p, str) or not os.path.isfile(p) or os.path.getsize(p) == 0:
            return _blocked(f"{v}: path invalid", "thumbnail")
        try:
            with Image.open(p) as im:
                im.verify()
            with Image.open(p) as im:
                if im.format != 'PNG' or im.size != (1280, 720):
                    return _blocked(f"{v}: not 1280x720 PNG", "thumbnail")
        except Exception:
            return _blocked(f"{v}: PIL decode fail", "thumbnail")
        b = var.get('bytes')
        if isinstance(b, bool) or not isinstance(b, int) or b != os.path.getsize(p):
            return _blocked(f"{v}: bytes mismatch", "thumbnail")
        c = var.get('contrast_text_bg')
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not (c >= 3.0):
            return _blocked(f"{v}: contrast bad", "thumbnail")
        sz = var.get('safe_zone')
        if not isinstance(sz, dict) or sz.get('ok') is not True:
            return _blocked(f"{v}: safe_zone bad", "thumbnail")
        clean.append({'variant': v, 'artifact': p, 'bytes': b, 'contrast': c})
    if bg_path and 'C' not in seen:
        return _blocked("bg used but no variant C", "thumbnail")
    main = 'C' if 'C' in seen else clean[0]['variant']
    main_artifact = next(x['artifact'] for x in clean if x['variant'] == main)
    basename = os.path.basename(main_artifact)
    route = f"{bg_route}+thumbnail-engine" if bg_route else "pillow-thumbnail-engine (FLUX nahi chala)"
    note = f"thumbnail {main} variant, kul {len(clean)} A/B/C artifact mein"
    if bg_note:
        note += "; " + bg_note
    return _done(main_artifact, basename, {'route': route, 'generation_note': note, 'thumbnail_variants': clean})
```
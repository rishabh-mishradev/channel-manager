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
        clean.append({'variant': v, 'artifact': os.path.basename(p), 'bytes': b, 'contrast': c})
    
    if bg_path and 'C' not in seen:
        return _blocked("bg used but no variant C")
    
    main = 'C' if 'C' in seen else clean[0]['variant']
    main_artifact = next(x['artifact'] for x in clean if x['variant'] == main)
    route = f"{bg_route}+thumbnail-engine" if bg_route else "pillow-thumbnail-engine (FLUX nahi chala)"
    note = f"thumbnail {main} variant, kul {len(clean)} A/B/C artifact mein"
    if bg_note:
        note += "; " + bg_note
    return _done(main_artifact, main_artifact, {'route': route, 'generation_note': note, 'thumbnail_variants': clean})
```
```python
def _run_thumbnail(item, out_dir, env):
    """Thumbnail asal mein: title text Pillow se crisp, background
    Snap par FLUX asal photo (variant C), RamTech/Editing par AI bg
    BAN hai isliye asal screenshot (bg_path) ya brand-rang variant.
    FLUX na mile toh A/B variant phir bhi banta hai par route/note
    mein saaf likhta hai ki FLUX nahi chala — jhootha FLUX daava nahi.
    item.require_flux=true ho toh FLUX bina blocked."""
    import math
    from PIL import Image

    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")
    title = str(item.get("thumbnail_title") or item.get("hook_line")
                or item.get("title") or item.get("topic") or "").strip()
    # Nightly IDEA title ke peeche channel naam hota hai — thumbnail
    # par woh dohra nahi chahiye.
    suffix = f" | {supabase_sync.CHANNEL_NAMES[channel]}"
    if title.endswith(suffix):
        title = title[:-len(suffix)].strip()
    if not title:
        return _blocked("thumbnail title khaali hai — thumbnail_title/"
                        "hook_line/title do")
    os.makedirs(out_dir, exist_ok=True)

    bg_path, bg_route, bg_note = None, "", ""
    given_bg = item.get("bg_path") or item.get("background_path")
    if given_bg:
        # GATE 1: bg path must exist and decode (fail-closed).
        bg_str = str(given_bg)
        if not os.path.isfile(bg_str):
            return _blocked(f"given bg path nahi mila: {bg_str!r}")
        try:
            with Image.open(bg_str) as _img:
                _img.verify()
        except Exception as _e:
            return _blocked(f"given bg image decode nahi hui: {bg_str!r} "
                            f"({type(_e).__name__}: {str(_e)[:200]})")
        bg_path = bg_str
        bg_route = "asal-screenshot"
    elif channel == "snap":
        scene = (item.get("image_prompt") or item.get("topic")
                 or title)
        bg_path, bg_route_or_err = _flux_bg(scene, out_dir, env)
        if bg_path:
            bg_route = f"{bg_route_or_err}-flux"
        else:
            bg_note = bg_route_or_err
    else:
        bg_note = (f"{supabase_sync.CHANNEL_NAMES[channel]} par FLUX/AI "
                   "background niyam se band hai (asal demo/before-after "
                   "chahiye) — bg_path mein asal screenshot do toh "
                   "variant C usi par banega")

    if not bg_path and item.get("require_flux"):
        return _blocked("FLUX thumbnail maanga tha par bg nahi bana: "
                        + bg_note)

    import thumbnail_engine
    try:
        variants = thumbnail_engine.ab_variants(title, channel, out_dir,
                                                bg_image=bg_path)
    except Exception as e:
        detail = f"{type(e).__name__}: {e}"[:300]
        return _blocked(f"ab_variants fail: {detail}")

    # GATE 3: strict variants validation before _done.
    if not isinstance(variants, list):
        return _blocked("thumbnail variant list nahi hai (type galt)")
    if len(variants) == 0:
        return _blocked("thumbnail variant ek bhi nahi bana (khaali list)")

    seen = set()
    validated = []
    for i, v in enumerate(variants):
        label = f"index{i}"
        if not isinstance(v, dict):
            return _blocked(f"variant {label} invalid: entry dict nahi hai")
        vr = v.get("variant")
        if isinstance(vr, str) and vr in ("A", "B", "C"):
            label = vr
        if not isinstance(vr, str) or vr not in ("A", "B", "C"):
            return _blocked(f"variant {label} invalid: variant A/B/C hona chahiye")
        if vr in seen:
            return _blocked(f"variant {vr} invalid: duplicate variant")
        seen.add(vr)

        p = v.get("path")
        if not isinstance(p, (str, os.PathLike)) or not os.path.isfile(p):
            return _blocked(f"variant {vr} invalid: path file nahi hai")
        if os.path.getsize(p) <= 0:
            return _blocked(f"variant {vr} invalid: path khaali file hai")
        try:
            with Image.open(p) as img:
                img.verify()
            with Image.open(p) as img2:
                fmt = img2.format
                w, h = img2.size
        except Exception as e:
            return _blocked(f"variant {vr} invalid: PNG decode fail — "
                            f"{type(e).__name__}: {str(e)[:150]}")
        if fmt != "PNG" or (w, h) != (1280, 720):
            return _blocked(f"variant {vr} invalid: PNG {w}x{h} chahiye "
                            "tha 1280x720")
        b = v.get("bytes")
        real_size = os.path.getsize(p)
        if isinstance(b, bool) or not isinstance(b, int) or b != real_size:
            return _blocked(f"variant {vr} invalid: bytes file size se match "
                            "nahi karta")
        c = v.get("contrast_text_bg")
        if isinstance(c, bool) or not isinstance(c, (int, float)):
            return _blocked(f"variant {vr} invalid: contrast number hona "
                            "chahiye")
        try:
            finite = math.isfinite(c)
        except Exception:
            finite = False
        if not finite or c < 3.0:
            return _blocked(f"variant {vr} invalid: contrast >= 3.0 aur "
                            "finite chahiye")
        sz = v.get("safe_zone")
        if not isinstance(sz, dict) or sz.get("ok") is not True:
            return _blocked(f"variant {vr} invalid: safe_zone.ok=True "
                            "chahiye")
        validated.append(v)

   
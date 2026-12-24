# Mercury Defect4 — make_prompt_thumbnail + _flux_bg gate (15 Dec 2026, 06:15 IST jaanch)

Gap (asal code generation_jobs.py:303-336, 401-435): _flux_bg env/prompt/seed bina jaanch, route error bina redact (token leak), str/None data, PNG/WebP bhi thumb-bg.jpg, portrait/tiny/truncated image bg pass, non-atomic write, out_dir gayab toh fail. make_prompt_thumbnail prompt non-dict crash, _run_thumbnail raise unredacted, uploader non-dict crash, url blind accept (javascript/http/non-str), up error unredacted.

Mercury kul 3 call, 30,282 token: pehli koshish length-khaali (17,951 token, output 0), function-only round 7,744 token — asal copy splice probe 13/18 (khaali prompt par FLUX call, truncated JPEG pass, env-list crash, result non-dict crash). Corrected round 4,587 token — wahi probe 18/18 PASS (happy jpg, PNG .png, portrait->zhipu, secret redact, khaali/None prompt bina call blocked, truncated reject, uploader None/str, js/http url reject, https accept, error secret redact).

Draft apply-ready hai, asal pipeline mein apply abhi nahi hua. Kuch post nahi hua, posting taale band.

## Corrected functions (Mercury, verbatim)

```python
def _flux_bg(prompt, out_dir, env, seed=42):
    """1280x720 asal-photo background, sirf photo-quality route
    (Cloudflare FLUX / Zhipu). Painting draft route yahan bhi band.
    Wapas (path, route) ya (None, wajah)."""
    # Validate and normalize inputs
    if not isinstance(env, dict):
        env = {}

    # Empty/blank/None or non-string prompt -> no route call
    if prompt is None or not isinstance(prompt, str) or not prompt.strip():
        return None, "prompt empty or invalid"

    # seed must be a non-bool int
    if isinstance(seed, bool) or not isinstance(seed, int):
        seed = 42

    # Redaction helper
    def redact_text(text):
        s = supabase_sync.redact(str(text), env)
        for k, v in env.items():
            if isinstance(v, str) and len(v) >= 8:
                s = s.replace(v, "[REDACTED]")
        return s

    has_cf = bool((env.get("CLOUDFLARE_ACCOUNT_ID")
                   or env.get("CF_ACCOUNT_ID"))
                  and (env.get("CLOUDFLARE_API_TOKEN")
                       or env.get("CF_API_TOKEN")))
    has_zhipu = bool(env.get("ZHIPU_API_KEY"))
    if not (has_cf or has_zhipu):
        return None, ("FLUX key nahi hai (CLOUDFLARE_API_TOKEN+"
                      "ACCOUNT_ID ya ZHIPU_API_KEY GitHub Secret)")

    import gen_images
    errors = []

    def detect_ext(data):
        if data.startswith(b'\xff\xd8\xff'):
            return 'jpg'
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'png'
        if len(data) > 12 and data.startswith(b'RIFF') and data[8:12] == b'WEBP':
            return 'webp'
        return None

    for name, fn in gen_images.ROUTES:
        if name not in gen_images.PHOTO_QUALITY_ROUTES:
            continue
        if name == "cloudflare" and not has_cf:
            continue
        if name == "zhipu" and not has_zhipu:
            continue
        try:
            data = fn(gen_images.scene_prompt(prompt),
                      w=1280, h=720, seed=seed)
            if not isinstance(data, (bytes, bytearray)):
                raise RuntimeError(f"image data type unexpected: {type(data).__name__}")
            if len(data) < 5000:
                raise RuntimeError(f"image too small ({len(data)} bytes)")
            if not gen_images._is_image(bytes(data)):
                raise RuntimeError("not a valid image magic")

            ext = detect_ext(bytes(data))
            if not ext:
                raise RuntimeError("unknown image format")

            from io import BytesIO
            from PIL import Image
            try:
                img = Image.open(BytesIO(bytes(data)))
                # Force full decode to catch truncated/corrupt data
                img.load()
                w, h = img.size
                if w <= h or w < 640 or h < 360:
                    raise RuntimeError(f"dimensions {w}x{h} not landscape bg")
                aspect = w / h
                ideal = 16 / 9
                if abs(aspect - ideal) / ideal > 0.1:
                    raise RuntimeError(f"aspect ratio {aspect:.3f} not ~16:9")
            except Exception as e:
                raise RuntimeError(f"image decode/dimension failed: {e}")

            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, f"thumb-bg.{ext}")
            tmp_path = path + ".tmp"
            with open(tmp_path, "wb") as f:
                f.write(bytes(data))
            os.replace(tmp_path, path)
            return path, name
        except Exception as e:  # noqa: BLE001
            errors.append(redact_text(f"{name}: {e}"))

    return None, "FLUX route fail: " + " | ".join(errors)


def make_prompt_thumbnail(prompt, out_dir, env=None, uploader=None):
    """Nightly prompt ke liye thumbnail (queue job ke bina bhi asal
    wiring): wahi _run_thumbnail, phir uploader mile toh signed URL.
    Wapas {thumbnail_url, route, note, artifact} — URL na bane toh
    khaali + wajah, jhootha URL nahi."""
    # Normalize env: None -> os.environ, non-dict -> {}
    if env is None:
        env = os.environ
    elif not isinstance(env, dict):
        env = {}

    # Local redaction (env now guaranteed dict)
    def redact_text(text):
        s = supabase_sync.redact(str(text), env)
        for k, v in env.items():
            if isinstance(v, str) and len(v) >= 8:
                s = s.replace(v, "[REDACTED]")
        return s

    if not isinstance(prompt, dict):
        reason = "prompt is not a dict"
        return {
            "channel": "",
            "generation_status": "blocked",
            "route": "",
            "note": reason,
            "artifact": "",
            "thumbnail_url": ""
        }

    item = {
        "id": f"nightly-thumb-{prompt.get('channel') or 'snap'}",
        "channel": prompt.get("channel"),
        "thumbnail_title": prompt.get("hook_line") or prompt.get("topic") or "",
        "topic": prompt.get("topic") or "",
        "image_prompt": prompt.get("image_prompt") or prompt.get("topic") or ""
    }
    channel = item["channel"] if isinstance(item["channel"], str) else ''

    try:
        result = _run_thumbnail(item, out_dir, env)
    except Exception as e:  # noqa: BLE001
        return {
            "channel": channel,
            "generation_status": "blocked",
            "route": "",
            "note": redact_text(f"_run_thumbnail failed: {e}"),
            "artifact": "",
            "thumbnail_url": ""
        }

    # Validate _run_thumbnail result
    if not isinstance(result, dict) or "generation_status" not in result:
        note = "_run_thumbnail returned invalid result"
        if not isinstance(result, dict):
            note += f" (type {type(result).__name__})"
        else:
            note += " (missing generation_status)"
        return {
            "channel": channel,
            "generation_status": "blocked",
            "route": "",
            "note": redact_text(note),
            "artifact": "",
            "thumbnail_url": ""
        }

    out = {
        "channel": channel,
        "generation_status": result["generation_status"],
        "route": result.get("route") or "",
        "note": result.get("generation_note") or result.get("generation_error") or "",
        "artifact": result.get("artifact") or "",
        "thumbnail_url": ""
    }
    if out["note"]:
        out["note"] = redact_text(out["note"])

    if result["generation_status"] == "done" and uploader and result.get("file"):
        object_path = f"thumbnails/{channel}/{os.path.basename(result['file'])}"
        try:
            up = uploader(result["file"], object_path)
        except Exception as e:  # noqa: BLE001
            up = {"error": redact_text(str(e))}

        if not isinstance(up, dict):
            out["note"] += f"; uploader returned non-dict: {type(up).__name__}"
        else:
            url = up.get("url")
            if isinstance(url, str) and url.strip().startswith("https://"):
                out["thumbnail_url"] = url.strip()
            else:
                err = up.get("error") or "URL missing/invalid"
                out["note"] += f"; URL nahi bana ({redact_text(err)}) — file artifact mein hai"

    return out
```

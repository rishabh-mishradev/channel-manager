# Mercury Defect4 dry_run probe_media corrected-2 (15 Dec 05:10 IST)

Mercury 4,238 token. Sirf corrected function manga gaya, pichle corrected draft ki 3 chook par.

## Muse jaanch (asal exec, mock ffprobe/ffmpeg, 11/11 PASS)
- path=None/''/123: crash nahi, fail-closed, max/mean keys None.
- size ab os.path.getsize se: format.size gayab ho tab bhi 301MB sparse file >300MB par block, ffmpeg nahi chala.
- Har return mein max_volume_db/mean_volume_db keys (early/structural/ffmpeg-fail samet).
- Barkarar: asal prefixed line parse, loud pass, -91/-inf fail, exact -40.0 pass, mean missing fail-closed, structural fail par ffmpeg nahi.
- Draft apply-ready hai, asal pipeline mein apply abhi nahi. Kuch post nahi hua, posting taale band.

```python
def probe_media(path):
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return {"ok": False, "problems": ["file not found"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    # ffprobe structural properties
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=15,
        )
        if r.returncode != 0:
            return {"ok": False, "problems": ["ffprobe failed"], "has_audio": False,
                    "max_volume_db": None, "mean_volume_db": None}
        info = json.loads(r.stdout)
    except Exception:
        return {"ok": False, "problems": ["ffprobe failed"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = info.get("format", {})

    try:
        duration_s = float(fmt.get("duration", 0) or 0)
    except (ValueError, TypeError):
        duration_s = 0

    try:
        size_bytes = os.path.getsize(path)
    except Exception:
        return {"ok": False, "problems": ["file size unavailable"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}
    size_mb = size_bytes / (1024 * 1024)

    width = video.get("width") if video else None
    height = video.get("height") if video else None
    codec = video.get("codec_name") if video else None
    has_audio = audio is not None

    problems = []
    if not video:
        problems.append("no video stream")
    else:
        if width != 1080 or height != 1920:
            problems.append(f"wrong resolution {width}x{height}, expected 1080x1920")
        if not (3 <= duration_s <= 900):
            problems.append(f"duration {duration_s:.2f}s outside 3-900s")
        if size_mb > 300:
            problems.append(f"size {size_mb:.1f}MB exceeds 300MB")
    if not has_audio:
        problems.append("no audio track")

    if problems:
        return {
            "ok": False, "problems": problems,
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": None, "mean_volume_db": None,
        }

    # Run volumedetect
    pattern_max = re.compile(r"max_volume:\s*(-inf|-?\d+(?:\.\d+)?)\s*dB")
    pattern_mean = re.compile(r"mean_volume:\s*(-inf|-?\d+(?:\.\d+)?)\s*dB")

    try:
        r = subprocess.run(
            ["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode != 0:
            return {
                "ok": False, "problems": ["ffmpeg failed"],
                "width": width, "height": height,
                "duration_s": duration_s, "size_mb": round(size_mb, 2),
                "codec": codec, "has_audio": has_audio,
                "max_volume_db": None, "mean_volume_db": None,
            }
        stderr = r.stderr
    except Exception:
        return {
            "ok": False, "problems": ["ffmpeg failed"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": None, "mean_volume_db": None,
        }

    max_volume = None
    mean_volume = None
    for line in stderr.splitlines():
        m = pattern_max.search(line)
        if m:
            val = m.group(1)
            max_volume = float("-inf") if val == "-inf" else float(val)
        m = pattern_mean.search(line)
        if m:
            val = m.group(1)
            mean_volume = float("-inf") if val == "-inf" else float(val)

    if max_volume is None or mean_volume is None:
        return {
            "ok": False, "problems": ["volumedetect output missing"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": max_volume, "mean_volume_db": mean_volume,
        }

    if max_volume < -40.0:
        return {
            "ok": False,
            "problems": [f"audio too quiet: max volume {max_volume} dB < -40 dB"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": max_volume, "mean_volume_db": mean_volume,
        }

    return {
        "ok": True, "problems": [],
        "width": width, "height": height,
        "duration_s": duration_s, "size_mb": round(size_mb, 2),
        "codec": codec, "has_audio": has_audio,
        "max_volume_db": max_volume, "mean_volume_db": mean_volume,
    }
```

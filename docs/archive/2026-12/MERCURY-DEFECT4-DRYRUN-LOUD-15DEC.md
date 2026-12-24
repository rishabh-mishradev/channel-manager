# Mercury Defect4 dry_run silent-audio draft (15 Dec 05:00 IST)

Pehli koshish (function+tests, 16,540 token) length-khaali; dusri sirf-function (3,539 token). Kul 20,079 token.

## Muse jaanch (asal exec, mock ffprobe/ffmpeg)
- Bare 'max_volume: -3.0 dB' format: loud pass, -91/-inf silent fail, exact -40.0 pass, wrong-size/no-audio par ffmpeg call nahi, missing file par max/mean keys None — sab sahi.
- CHOOk: asal ffmpeg stderr line '[Parsed_volumedetect_0 @ 0x..] max_volume: -3.0 dB' hoti hai; Mercury startswith('max_volume:') use karta hai, isliye asal loud video bhi 'max_volume line missing' se FAIL hoga. Fail-closed disha hai par draft jaisa hai waisa apply-ready NAHI — regex search chahiye (media_probe draft jaisa).
- Early-return dicts mein width/height/duration keys nahi (asal code mein bhi nahi the; run_dry_run .get use karta hai, isliye tootta nahi).

```python
def probe_media(path):
    def _early(problems):
        return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}

    if not path or not os.path.exists(path):
        return _early([f"media file nahi mili: {path}"])
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", "-show_format", path],
            capture_output=True, text=True, timeout=60)
        d = json.loads(out.stdout or "{}")
    except Exception as e:
        return _early([f"ffprobe fail: {e}"])

    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = float((d.get("format") or {}).get("duration") or 0)
    size_mb = os.path.getsize(path) / 1048576
    problems = []
    if (v.get("width"), v.get("height")) != (1080, 1920):
        problems.append(f"size {v.get('width')}x{v.get('height')} hai, reel 1080x1920 chahiye")
    if not (3 <= dur <= 900):
        problems.append(f"duration {dur:.1f}s — IG reel 3s-15min")
    if size_mb > 300:
        problems.append(f"{size_mb:.0f}MB > 300MB Meta seema")
    if a is None:
        problems.append("audio track nahi hai")

    max_volume_db = None
    mean_volume_db = None

    if not problems:
        try:
            res = subprocess.run(
                ["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True, text=True, timeout=120)
        except FileNotFoundError:
            problems.append("ffmpeg not available for silence check")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}
        except subprocess.TimeoutExpired:
            problems.append("silence check timed out")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}
        except Exception as e:
            problems.append(f"silence check failed: {e}")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}

        if res.returncode != 0:
            problems.append(f"ffmpeg silence check errored (rc={res.returncode})")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}
        if res.stderr is None:
            problems.append("no stderr from silence check")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}

        for line in res.stderr.splitlines():
            line = line.strip()
            if line.startswith("max_volume:"):
                value_str = line[len("max_volume:"):].replace("dB", "").strip()
                try:
                    max_volume_db = float(value_str)
                except ValueError:
                    problems.append("could not parse max_volume from silence check")
                    return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}
            elif line.startswith("mean_volume:"):
                value_str = line[len("mean_volume:"):].replace("dB", "").strip()
                try:
                    mean_volume_db = float(value_str)
                except ValueError:
                    problems.append("could not parse mean_volume from silence check")
                    return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}

        if max_volume_db is None:
            problems.append("max_volume line missing from silence check")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}
        if mean_volume_db is None:
            problems.append("mean_volume line missing from silence check")
            return {"ok": False, "problems": problems, "max_volume_db": None, "mean_volume_db": None}

        if max_volume_db < -40.0:
            problems.append(f"silent audio detected (max volume {max_volume_db:.1f} dB)")

    return {"ok": not problems, "problems": problems, "width": v.get("width"),
            "height": v.get("height"), "duration_s": round(dur, 2),
            "size_mb": round(size_mb, 2), "codec": v.get("codec_name"),
            "has_audio": a is not None,
            "max_volume_db": max_volume_db, "mean_volume_db": mean_volume_db}
```
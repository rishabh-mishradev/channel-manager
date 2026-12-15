#!/usr/bin/env python3
"""Local reel pipeline — bina kisi AI limit ke reel banao.
Shayari/text reel: gradient background, line-by-line text animation,
1080x1920 Full HD, H.264. Music file do toh lagega, nahi toh silent
(post karte samay Instagram/YouTube library music lagana surakshit hai).

Use:
  python3 make_reel.py --text "line1\\nline2" --hook "Hook line" --out reel.mp4
  python3 make_reel.py --batch batch.json --outdir output/batch1
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 12

# System font locations (Linux + Windows common names)
SYSTEM_FONT_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/noto",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts",
    "/Library/Fonts",
    "/System/Library/Fonts",
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),  # Windows
]

LATIN_FONT_NAMES = [
    "DejaVuSans-Bold.ttf",
    "DejaVuSans.ttf",
    "NotoSans-Bold.ttf",
    "NotoSans.ttf",
    "LiberationSans-Bold.ttf",
    "LiberationSans.ttf",
    "arialbd.ttf",
    "arial.ttf",
    "Arial.ttf",
]

DEVANAGARI_FONT_NAMES = [
    "NotoSansDevanagari-Bold.ttf",
    "NotoSansDevanagari.ttf",
    "NirmalaB.ttf",
    "Nirmala.ttf",
    "Mangal.ttf",
    "Lohit-Devanagari.ttf",
    "LohitDevanagari.ttf",
]

PALETTES = [((16, 24, 64), (88, 28, 135)),
            ((8, 47, 73), (14, 116, 144)),
            ((69, 10, 10), (154, 52, 18)),
            ((5, 46, 22), (22, 101, 52)),
            ((49, 10, 101), (157, 23, 77)),
            ((12, 20, 36), (30, 58, 95)),
            ((60, 30, 5), (146, 64, 14))]


def _has_devanagari(text):
    """Return True if any Devanagari char (U+0900–U+097F) present."""
    return any('\u0900' <= ch <= '\u097F' for ch in text)


def _validate_font_dir(path):
    """Return cleaned path if valid, else raise RuntimeError."""
    if path is None:
        return None
    cleaned = path.strip()
    if not cleaned:
        raise RuntimeError("CM_FONT_DIR is empty or whitespace only. "
                           "Set it to a directory containing font files "
                           "(e.g. /usr/share/fonts/truetype/noto).")
    for ch in cleaned:
        if ord(ch) < 32:
            raise RuntimeError(
                f"CM_FONT_DIR contains control character {ord(ch)} — invalid. "
                "Set it to a normal filesystem path.")
    # Root "/" stays as "/" — never strip to empty.
    if cleaned == "/":
        return cleaned
    return cleaned.rstrip('/\\')


def _find_font_file(font_dir, names):
    """Search font_dir (if set) then system dirs for any name in names."""
    dirs = []
    if font_dir:
        dirs.append(font_dir)
    dirs.extend(SYSTEM_FONT_DIRS)
    if font_dir:
        for root, _dirs, files in os.walk(font_dir):
            for name in names:
                if name in files:
                    return os.path.join(root, name)
    else:
        for d in dirs:
            if not d or not os.path.isdir(d):
                continue
            for name in names:
                p = os.path.join(d, name)
                if os.path.isfile(p):
                    return p
    return None


def font(size, text):
    """Pick font based on text script. Never falls back to load_default()."""
    font_dir = _validate_font_dir(os.environ.get("CM_FONT_DIR"))
    if _has_devanagari(text):
        names = DEVANAGARI_FONT_NAMES
        want = "Devanagari"
    else:
        names = LATIN_FONT_NAMES
        want = "Latin"
    path = _find_font_file(font_dir, names)
    if path:
        return ImageFont.truetype(path, size)
    # Loud error with helpful info
    if font_dir:
        env_hint = f"CM_FONT_DIR={font_dir} — directory doesn't exist or has no matching fonts.\n"
    else:
        env_hint = "CM_FONT_DIR is not set.\n"
    sys_dirs = "\n".join(f"  - {d}" for d in SYSTEM_FONT_DIRS if d)
    raise RuntimeError(
        f"No {want} font found for text {text!r}.\n"
        f"{env_hint}"
        f"Wanted one of: {', '.join(names)}\n"
        f"Searched system dirs:\n{sys_dirs}\n"
        "Install the font, or set CM_FONT_DIR to a directory containing it.\n"
        "Example: CM_FONT_DIR=/usr/share/fonts/truetype/noto python3 make_reel.py ...")


def gradient(c1, c2):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img


def wrap(draw, text, fnt, max_w):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=fnt) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def frame(base, hook, lines, shown, brand="@snapbakchod"):
    img = base.copy()
    d = ImageDraw.Draw(img)
    hf = font(64, hook)
    sf = font(44, brand)
    y = 300
    for ln in wrap(d, hook, hf, W - 160):
        d.text(((W - d.textlength(ln, font=hf)) / 2, y), ln, font=hf, fill=(255, 209, 102))
        y += 84
    y += 140
    for ln in lines[:shown]:
        bf = font(72, ln)  # per-line font based on script
        for sub in wrap(d, ln, bf, W - 160):
            d.text(((W - d.textlength(sub, font=bf)) / 2, y), sub, font=bf, fill=(255, 255, 255))
            y += 96
        y += 30
    d.text(((W - d.textlength(brand, font=sf)) / 2, H - 220), brand, font=sf, fill=(220, 220, 230))
    return img


def make_reel(hook, text, out, music=None, palette=0, brand="@snapbakchod"):
    # Music check must happen before any frame render
    if music is not None:
        if not os.path.isfile(music):
            raise FileNotFoundError(f"Music file not found: {music!r}")

    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines:
        raise ValueError("No lines after filtering empty text — provide non-empty --text or batch shayari_hing.")
    base = gradient(*PALETTES[palette % len(PALETTES)])

    # Ensure parent dir exists
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)

    # Unique tmpdir via tempfile
    tmpdir = tempfile.mkdtemp(prefix="reel_frames_", suffix=".frames")
    try:
        states = list(range(len(lines) + 1))
        seg = DUR / len(states)
        list_path = os.path.join(tmpdir, "list.txt")
        with open(list_path, "w") as lf:
            for s in states:
                p = os.path.abspath(os.path.join(tmpdir, f"k{s}.png"))
                frame(base, hook, lines, s, brand).save(p)
                lf.write(f"file '{p}'\nduration {seg:.3f}\n")
            lf.write(f"file '{os.path.abspath(os.path.join(tmpdir, f'k{states[-1]}.png'))}'\n")

        # ffmpeg presence check
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found on PATH. Install ffmpeg (e.g. apt install ffmpeg, brew install ffmpeg).")

        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path]
        if music:
            cmd += ["-i", music, "-shortest"]
        cmd += ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-t", str(DUR), "-movflags", "+faststart", out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-2000:])
            sys.exit(1)
        if not os.path.isfile(out) or os.path.getsize(out) == 0:
            raise RuntimeError(f"ffmpeg succeeded but output is missing or zero-byte: {out!r}")
        print("OK", out, f"{os.path.getsize(out) // 1024} KB")
    finally:
        # Only remove files we created inside tmpdir
        if os.path.isdir(tmpdir):
            for f in os.listdir(tmpdir):
                try:
                    os.remove(os.path.join(tmpdir, f))
                except OSError:
                    pass
            try:
                os.rmdir(tmpdir)
            except OSError:
                pass


if __name__ == "__main__":
    # Storage niyam (Rishabh 15 Dec, Claude audit): laptop/phone par
    # render/output nahi — asal render GitHub runner par hota hai.
    # Ye purani local script sirf jaan-bujh kar opt-in par chalegi.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from legacy_guard import require_legacy_optin
    require_legacy_optin("make_reel.py")
    ap = argparse.ArgumentParser()
    ap.add_argument("--text")
    ap.add_argument("--hook", default="")
    ap.add_argument("--out", default="reel.mp4")
    ap.add_argument("--music")
    ap.add_argument("--batch")
    ap.add_argument("--outdir", default="output/batch1")
    a = ap.parse_args()

    try:
        if a.batch:
            try:
                with open(a.batch, "r") as bf:
                    data = json.load(bf)
            except FileNotFoundError:
                print(f"Error: batch file not found: {a.batch!r}", file=sys.stderr)
                sys.exit(1)
            except json.JSONDecodeError as e:
                print(f"Error: invalid JSON in batch file {a.batch!r}: {e}", file=sys.stderr)
                sys.exit(1)
            if not isinstance(data, dict) or "reels" not in data or not isinstance(data["reels"], list):
                print("Error: batch JSON must be an object with a 'reels' list.", file=sys.stderr)
                sys.exit(1)
            os.makedirs(a.outdir, exist_ok=True)
            for i, r in enumerate(data["reels"], 1):
                if not isinstance(r, dict) or "shayari_hing" not in r:
                    print(f"Error: reel {i} missing 'shayari_hing' field.", file=sys.stderr)
                    sys.exit(1)
                shayari = r["shayari_hing"]
                if not isinstance(shayari, str):
                    print(f"Error: reel {i} 'shayari_hing' must be a string, got {type(shayari).__name__}.", file=sys.stderr)
                    sys.exit(1)
                hook_val = r.get("hook", "")
                if not isinstance(hook_val, str):
                    print(f"Error: reel {i} 'hook' must be a string, got {type(hook_val).__name__}.", file=sys.stderr)
                    sys.exit(1)
                make_reel(hook_val, shayari,
                          os.path.join(a.outdir, f"reel{i:02d}.mp4"), palette=i - 1)
        else:
            if not a.text:
                ap.error("--text is required when not using --batch")
            make_reel(a.hook, a.text, a.out, a.music)
    except (RuntimeError, FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

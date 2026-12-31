"""Motion-graphics overlays (31 Dec 2026, 1 Jan 2027 upgrade).

Har short reel aur song video ke final output par ek jaisa motion
layer: opening accent wipe, light sweep, introduction title card,
channel badge, bottom progress bar, halka vignette, film grain aur
0.35s fade-in. Channel ke hisaab se accent rang badalta hai.

Expressions sirf ffmpeg ke standard drawbox/drawtext/vignette/noise/
fade use karti hain (real ffmpeg render se verify). Text drawtext ke
textfile se jata hai (escaping/unicode safe).
"""
import os
import re
import tempfile

ACCENTS = {
    "snap": "0xFFD166",
    "snapbakchod": "0xFFD166",
    "ramtech": "0x4DA3FF",
    "ramtechlabs": "0x4DA3FF",
    "editing": "0xB388FF",
    "framewala": "0xB388FF",
}

_CHANNEL_NAMES = {
    "snap": "SnapBakchod",
    "ramtech": "RamTech",
    "editing": "FrameWala",
}
_WS_RE = re.compile(r"\s+")


def accent_for(channel):
    """Channel/naam se accent rang; anjaan par default gold."""
    key = str(channel or "").strip().lower()
    for name, color in ACCENTS.items():
        if name in key:
            return color
    return "0xFFD166"


def channel_name(channel):
    key = str(channel or "").strip().lower()
    for name, label in _CHANNEL_NAMES.items():
        if name in key:
            return label
    return _WS_RE.sub(" ", str(channel or "").strip())[:24]


def clean_text(text, limit=64):
    """Title/badge ke liye saaf ek line text (control chars hatao)."""
    s = str(text or "")
    s = "".join(ch for ch in s if ord(ch) >= 32 and ord(ch) != 127)
    s = _WS_RE.sub(" ", s).strip()
    return s[:limit].strip()


def _ff_path(path):
    p = str(path).replace("\\", "/")
    return p.replace(":", "\\:")


def _write_text(text_dir, name, text):
    os.makedirs(text_dir, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=text_dir, suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    out = os.path.join(text_dir, name)
    os.replace(tmp, out)
    return out


def final_overlay_chain(total, w, h, accent=None, title=None, subtitle=None,
                        font=None, text_dir=None, kind=None):
    """Final video stream ke liye motion-graphics filter chain.

    total: video ki kul lambai second mein (progress bar isi se badhta
    hai). Invalid/zero par khaali string — caller chain skip kar de.
    title/subtitle/font/text_dir mile toh intro title card aur channel
    badge bhi judte hain (font ke bina sirf shapes rehte hain).
    """
    if isinstance(total, bool) or not isinstance(total, (int, float)) \
            or total <= 0:
        return ""
    t_total = max(float(total), 0.5)
    col = accent or "0xFFD166"
    parts = [
        # Opening kinetic wipe: upar patli accent line 0.6s mein
        # kheench kar aati hai, phir hat jati hai.
        (f"drawbox=x=0:y=0:w='iw*min(1,t/0.6)':h=8:"
         f"color={col}@0.95:t=fill:enable='lt(t,0.6)'"),
        # Diagonal light sweep: pehle 1.6s mein ek halki roshni ki
        # patti daayein sarakti hai.
        (f"drawbox=x='-iw*0.30+t*iw*1.1':y=0:w='iw*0.12':h=ih:"
         "color=0xFFFFFF@0.10:t=fill:enable='lt(t,1.6)'"),
        # Bottom progress bar: poori video mein badhta hai.
        (f"drawbox=x=0:y=ih-10:w='iw*min(1,t/{t_total:.2f})':h=10:"
         f"color={col}@0.85:t=fill"),
    ]
    # Intro title card + persistent channel badge.
    _title = clean_text(title or "", 64)
    _sub = clean_text(subtitle or "", 24)
    if _title and font and text_dir and os.path.isfile(str(font)):
        tf_title = _write_text(text_dir, "mg_title.txt", _title)
        portrait = h >= w
        if portrait:
            title_fs = max(30, int(w * 0.070))
            badge_fs = max(22, int(w * 0.038))
            pad = max(24, int(w * 0.040))
            edge = 8
        else:
            title_fs = max(28, int(h * 0.070))
            badge_fs = max(20, int(h * 0.042))
            pad = max(20, int(h * 0.045))
            edge = 6
        # Title card sabse upar (safe-zone/pill ke upar), badge top-right.
        title_y = int(h * 0.040)
        bg = f"drawtext=fontfile='{_ff_path(font)}'" \
             f":textfile='{_ff_path(tf_title)}'" \
             f":fontsize={title_fs}:fontcolor=white" \
             f":box=1:boxcolor=black@0.58:boxborderw={edge + 8}" \
             f":borderw={max(2, edge // 2)}:bordercolor=black@0.9" \
             f":x=(w-tw)/2:y={title_y}" \
             f":enable='between(t,0.2,{max(2.7, min(3.2, t_total)):.2f})'" \
             f":alpha='if(lt(t,0.45),max(0,(t-0.2)/0.25)," \
             f"if(gt(t,{max(2.2, min(2.7, t_total) - 0.5):.2f})," \
             f"max(0,({max(2.7, min(3.2, t_total)):.2f}-t)/0.5),1))'"
        parts.append(bg)
        if _sub:
            tf_badge = _write_text(text_dir, "mg_badge.txt", _sub)
            parts.append(
                f"drawtext=fontfile='{_ff_path(font)}'"
                f":textfile='{_ff_path(tf_badge)}'"
                f":fontsize={badge_fs}:fontcolor={col}"
                f":box=1:boxcolor=black@0.50:boxborderw=12"
                f":x=w-tw-{pad}:y={pad}:enable='gte(t,0.45)'"
                f":alpha='min(1,max(0,(t-0.45)/0.35))'")
    parts.extend([
        # Filmic vignette (kinare halke gehre) + fine film grain +
        # opening fade.
        "vignette=PI/9",
        "noise=alls=4:allf=t",
        "fade=t=in:st=0:d=0.15",
    ])
    return ",".join(parts)

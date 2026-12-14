"""Channel format niyam + asal reel banane wale template (ffmpeg).

SnapBakchod = har line ki ekdum real-life photo — asal ladka/ladki,
janwar, ped-paudhe, car/bus, subject kuch bhi ho (painting/anime/
cartoon BAN, Rishabh 14 Dec pakka). RamTech = asal software demo.
FrameWala = variety styles (2D/lyric/pencil/portrait/wedding/
haldi/grade/VN/before-after), har reel unique. Fake demo BAN.
"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import banned_style_in

_REAL_BAN = ["painting", "painterly", "anime", "cartoon",
             "illustration", "cgi", "digital_art", "stock_photo"]
FORMAT_RULES = {
    "snap": {"allowed": ["photo_realistic", "real_life_photo", "comedy",
                         "shayari", "song", "ken_burns", "real_photo",
                         "animation_2d", "two_character", "typography",
                         "shayari_photo", "song_video"],
             "banned": _REAL_BAN},
    "ramtech": {"allowed": ["screen_record", "ui_demo", "dashboard", "face",
                            "motion_graphics", "motion_graphics_explainer",
                            "broll_real", "real_broll", "live_demo",
                            "mockup_clip", "mini_mockup"],
                "banned": _REAL_BAN + ["ai_visual", "generic_slideshow"]},
    # FrameWala: sirf before-after bandish khatm (Rishabh brief) —
    # variety styles allowed, fake demo ab bhi BAN.
    "editing": {"allowed": ["before_after", "real_work", "settings_overlay",
                            "flash_cut", "raw_edited", "animation_2d",
                            "lyric_typography", "pencil_art", "portrait_edit",
                            "wedding_cinematic", "haldi_edit", "color_grade",
                            "vn_template"],
                "banned": ["fake_ai_demo", "ai_visual"]},
}

def check_format(channel, fmt):
    """Exact naam hi nahi — 'painting style', 'Anime Visual',
    'cartoon_photo' jaise roop bhi pakde jayenge."""
    rule = FORMAT_RULES[channel]
    norm = str(fmt or "").strip().lower().replace("_", " ").replace("-", " ")
    if norm in [b.replace("_", " ") for b in rule["banned"]] \
            or banned_style_in(norm) \
            or any(b.replace("_", " ") in norm for b in rule["banned"]):
        raise ValueError(f"{channel} par '{fmt}' BAN hai — "
                         f"chalega sirf: {', '.join(rule['allowed'])}; "
                         "har photo ekdum real-life hogi")
    allowed = [a.replace("_", " ") for a in rule["allowed"]]
    if norm not in allowed and not any(a in norm for a in allowed):
        raise ValueError(f"{channel} par '{fmt}' allowed format nahi hai — "
                         f"chalega sirf: {', '.join(rule['allowed'])}")
    return True

def _run(cmd):
    subprocess.run(cmd, check=True, capture_output=True, text=True)

def editing_before_after(before_img, after_img, out_mp4, seconds=6, label=True):
    """Raw + edited photo -> split-screen reel (1080x1920).
    Slider ki jagah pakka aadha-aadha split + upar label strip."""
    check_format("editing", "before_after")
    vf = ("[0:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[left];"
          "[1:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[right];"
          "[left][right]hstack=inputs=2,pad=1080:1920:0:160:color=black,format=yuv420p")
    _run(["ffmpeg", "-y", "-loop", "1", "-t", str(seconds), "-i", before_img,
          "-loop", "1", "-t", str(seconds), "-i", after_img,
          "-filter_complex", vf, "-r", "30", "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4

def ramtech_demo_reel(screenshots, out_mp4, seconds_each=3):
    """Asal software screenshot/screen-record frame -> demo reel.
    Painting yahan kabhi nahi — sirf asal UI."""
    check_format("ramtech", "ui_demo")
    if not screenshots:
        raise ValueError("asal screenshot chahiye, khaali demo nahi banega")
    inputs, filters = [], []
    for i, s in enumerate(screenshots):
        inputs += ["-loop", "1", "-t", str(seconds_each), "-i", s]
        filters.append(f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                       f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x0b1020,"
                       f"setsar=1,fps=30[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(screenshots)))
    filters.append(f"{concat}concat=n={len(screenshots)}:v=1:a=0,format=yuv420p[out]")
    _run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
          "-map", "[out]", "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4

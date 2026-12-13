"""Channel format niyam + asal reel banane wale template (ffmpeg).

Painting sirf SnapBakchod. RamTech = asal software demo.
Editing = asal before/after split-screen. Fake demo dono par BAN.
"""
import os, subprocess

FORMAT_RULES = {
    "snap": {"allowed": ["painting", "ai_visual", "comedy", "shayari", "song", "ken_burns", "wan_clip"],
             "banned": []},
    "ramtech": {"allowed": ["screen_record", "ui_demo", "dashboard", "face", "motion_graphics", "broll_real", "mini_mockup"],
                "banned": ["painting", "ai_visual", "generic_slideshow"]},
    "editing": {"allowed": ["before_after", "real_work", "settings_overlay", "flash_cut", "raw_edited"],
                "banned": ["fake_ai_demo", "ai_visual"]},
}

def check_format(channel, fmt):
    rule = FORMAT_RULES[channel]
    if fmt in rule["banned"]:
        raise ValueError(f"{channel} par '{fmt}' BAN hai — "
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

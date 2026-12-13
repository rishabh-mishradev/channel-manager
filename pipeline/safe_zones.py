"""#25 Safe-zone lock template — caption/hook/CTA kabhi UI ke neeche na dabe.

1080x1920 reel ke liye pakke zone (IG Reels + YT Shorts dono ka
conservative overlap): upar profile/search strip, neeche caption +
progress bar, daahine like/comment/share rail. Element box is module
se validate ho tabhi render/publish aage badhe — niyam yaad par nahi,
code par lock.
"""
# (x, y, w, h) 1080x1920 par
ZONES_9X16 = {
    "canvas": (0, 0, 1080, 1920),
    "top_ui": (0, 0, 1080, 220),          # profile / search / camera
    "right_rail": (920, 900, 160, 760),   # like/comment/share/save
    "bottom_ui": (0, 1560, 1080, 360),    # caption, audio strip, progress
    "safe": (60, 240, 820, 1280),         # asal kaam ki jagah
    "caption": (60, 1240, 820, 240),      # ek-line word caption yahan
    "hook_title": (60, 280, 820, 300),
    "cta": (60, 1040, 820, 160),
}
# YT long thumbnail 1280x720: neeche-daahine duration badge
ZONES_THUMB = {
    "canvas": (0, 0, 1280, 720),
    "duration_badge": (1080, 620, 200, 100),
    "safe": (40, 40, 1200, 640),
    "title": (40, 120, 760, 480),
}
FORBIDDEN_9X16 = ("top_ui", "right_rail", "bottom_ui")

def _overlap(a, b):
    ax, ay, aw, ah = a; bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah

def check_box(box, kind="9x16"):
    """box=(x,y,w,h) -> {ok, violations:[zone...]}"""
    if kind == "thumb":
        bad = ["duration_badge"] if _overlap(box, ZONES_THUMB["duration_badge"]) else []
        return {"ok": not bad, "violations": bad}
    bad = [z for z in FORBIDDEN_9X16 if _overlap(box, ZONES_9X16[z])]
    return {"ok": not bad, "violations": bad}

def check_layout(elements, kind="9x16"):
    """elements: {naam: box}. Saare pass tabhi ok."""
    results = {name: check_box(box, kind) for name, box in elements.items()}
    return {"ok": all(r["ok"] for r in results.values()), "elements": results}

def caption_ass_margins():
    """ASS caption ke liye MarginV/MarginL/MarginR (clip_engine ke saath).
    Caption zone ka neeche kinara bottom_ui se upar pakka."""
    x, y, w, h = ZONES_9X16["caption"]
    return {"margin_l": x, "margin_r": 1080 - (x + w),
            "margin_v": 1920 - (y + h), "fontsize": 72, "alignment": 2}

def ffmpeg_safe_overlay_filter():
    """Preview par laal patti dikhane ka drawbox filter (jaanch ke liye,
    final render mein nahi)."""
    parts = []
    for z in FORBIDDEN_9X16:
        x, y, w, h = ZONES_9X16[z]
        parts.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=red@0.35:t=fill")
    x, y, w, h = ZONES_9X16["safe"]
    parts.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=green@0.9:t=6")
    return ",".join(parts)

def render_overlay_png(out_path, size=(1080, 1920)):
    """Safe-zone lock template PNG — kisi bhi frame par chipka kar dekho."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    sx, sy = size[0] / 1080, size[1] / 1920
    for z in FORBIDDEN_9X16:
        x, y, w, h = ZONES_9X16[z]
        d.rectangle([x*sx, y*sy, (x+w)*sx, (y+h)*sy], fill=(255, 0, 0, 90))
        d.text((x*sx + 12, y*sy + 12), z, fill=(255, 255, 255, 255))
    x, y, w, h = ZONES_9X16["safe"]
    d.rectangle([x*sx, y*sy, (x+w)*sx, (y+h)*sy], outline=(0, 255, 120, 255), width=6)
    d.text((x*sx + 12, y*sy + 12), "SAFE", fill=(0, 255, 120, 255))
    img.save(out_path)
    return out_path

"""21 Dec Approval jaanch fix: hook, 25s, square caption,
meta safai, FrameWala split/label."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf  # noqa: E402

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# meta safai
clean = rf.clean_script_lines(
    "Length:** 30 seconds\nShot 1:** dost aata hai\nHOOK\n"
    "0:03 Exam kal hai, syllabus aaj khula hai\n"
    "Script & caption: kuch bhi\nVisual prompt: ladka hasta hai\n"
    "Notes dost ke, neend meri gayab hai")
check("meta lines gayab", clean == [
    "Exam kal hai, syllabus aaj khula hai",
    "Notes dost ke, neend meri gayab hai"])

# hook har kind, 6 line
for kind in ("bakchodi", "ramtech", "editing", "shayari"):
    job = {"kind": kind, "id": f"t-{kind}", "channel": "snap"}
    lines = rf.ensure_hook_and_beats(["Asal line ek"], job)
    check(f"{kind} hook pehli line",
          lines[0] in rf.HOOK_POOLS[kind] and job["hook_text"] == lines[0])
    check(f"{kind} 6 line", len(lines) == 6)

# owner lines nahi badalti
job = {"kind": "shayari", "id": "own", "channel": "snap"}
lines, src = rf.script_lines(
    {"kind": "shayari", "channel": "snap", "id": "own",
     "lines": ["मेरी अपनी लाइन", "दूसरी लाइन"]})
check("owner lines jyon ki tyon",
      lines == ["मेरी अपनी लाइन", "दूसरी लाइन"] and src == "rishabh-ke-shabd")

# duration 25s, gaana nahi khichta
d = rf.stretch_durations([3.0] * 6, "bakchodi")
check("kul ~25s", abs(sum(d) - 0.30 * 5 - 25.0) < 0.1)
check("gaana stretch nahi",
      rf.stretch_durations([3.0] * 4, "song") == [3.0] * 4)
check("segment cap 7s",
      all(x <= 7.0 for x in rf.stretch_durations([2.8] * 4, "ramtech")))

# Devanagari font
check("devanagari font chuna",
      rf._caption_font_path("shayari", "मोहब्बत") == rf.DEVANAGARI)
check("roman font sans/serif",
      rf._caption_font_path("bakchodi", "hello") == rf.SANS)
fc = rf.font_check()
check("font_check devanagari asal", fc["devanagari"]["ok"] is True)

# FrameWala: split farak + label saaf, dohra BEFORE/AFTER nahi
from PIL import Image  # noqa: E402
before = Image.new("RGB", (rf.W, rf.H), (200, 180, 60))
after = Image.new("RGB", (rf.W, rf.H), (40, 80, 200))
img = rf._framewala_template(before, after, "thali_white_balance",
                             2, 6, "malformed-format")
left = img.getpixel((80, 900))
right = img.getpixel((rf.W - 80, 900))
check("split baayein before daayein after alag",
      abs(left[0] - right[0]) > 40)
img0 = rf._framewala_template(before, after, "thali_white_balance",
                              0, 6, "thali_white_balance")
img5 = rf._framewala_template(before, after, "thali_white_balance",
                              5, 6, "thali_white_balance")
kx0 = int(140 + ((rf.W - 140) - 140) * 0.82)
check("p aage badhta hai wapas nahi",
      img0.getpixel((kx0, 1180)) == (255, 255, 255)
      and img5.getpixel((kx0, 1180)) != (255, 255, 255))

# hook banner overlay banta hai
job = {"kind": "bakchodi", "channel": "snap", "hook_text": "Ruko zara"}
ov = rf._overlay_pill(Image.new("RGBA", (rf.W, rf.H), (0, 0, 0, 0)),
                      job, 0, 6)
check("hook banner pixel", ov.getpixel((rf.W // 2, 380))[3] > 0)

print(f"\n{len(fails)} FAIL" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)

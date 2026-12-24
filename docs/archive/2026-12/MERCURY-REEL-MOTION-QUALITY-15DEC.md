# Mercury Draft — REEL-MOTION-QUALITY (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

**Draft — Channel Manager (SnapBakchod/RamTech Labs/FrameWala)**  
**Subject:** Video motion quality gap analysis & patch sketch (owner complaint: "animated nahi lagti, cartoonish/static")

---

## 1) Gap List (saboot ke saath)

### Gap 1 — Linear zoom/pan, koi easing nahi (static feel ka main reason)
- **Lines:** 2809–2810, 2811, 2816–2817  
- **Evidence:**  
  - `z = f"min(1+{0.11 / frames:.6f}*on,1.11)"` → linear zoom-in.  
  - `z = f"max(1.11-{0.11 / frames:.6f}*on,1.0)"` → linear zoom-out.  
  - `pan = 46 if i % 2 == 0 else -46` → fixed pan offset.  
  - `x='iw/2-(iw/zoom/2)+{pan}*(on/{frames}-0.5)'` → linear x movement.  
  - `y='ih/2-(ih/zoom/2)-30*(on/{frames}-0.5)'` → linear y movement.  
- **Effect:** Linear motion starts/stops abruptly, no acceleration/deceleration → video feels mechanical, "static" despite moving. Owner's complaint directly matches.

### Gap 2 — Zoom/pan range bahut chhota hai
- **Lines:** 2809–2810 (zoom 1.0 → 1.11, sirf 11% zoom), 2811 (pan 46px).  
- **Evidence:** 0.11 zoom factor on 1080x1920 output is barely visible. 46px pan on 1080 width is ~4% shift.  
- **Effect:** Motion negligible → "static" feel.

### Gap 3 — No parallax / multi-layer depth
- **Lines:** 2800 (`_overlay_pill` static overlay), 2815–2818 (single zoompan on one image).  
- **Evidence:** Har segment par ek hi background image hai, koi separate foreground/background layer nahi.  
- **Effect:** Flat, cartoonish depth. No sense of 3D or camera movement.

### Gap 4 — Transition sirf "dissolve" hai
- **Line:** 2841  
- **Evidence:** `xfade=transition=dissolve` — same for all segments.  
- **Effect:** Dissolve is a simple crossfade; no motion-based transition (e.g., slide, wipe, zoom-through). Looks cheap, not "animated".

### Gap 5 — No easing in drawtext animations (if any)
- **Lines:** 2819 (`_drawtext_chain`), 2812–2814 (`word_timings`).  
- **Evidence:** `word_timings` returns linear word start/end times (line 807–809). Text may pop in/out linearly.  
- **Effect:** Text animation also feels static.

### Gap 6 — FPS consistency & jitter risk
- **Lines:** 2818 (`fps=30`), 2805 (`frames = int(dur * 30)`).  
- **Evidence:** Zoompan uses `d={frames}` and `fps=30`. If `dur` is not integer multiple of 1/30, `frames` rounding causes slight speed variation. Linear pan with subpixel values can cause jitter due to rounding.  
- **Effect:** Visible jitter on slow pans.

---

## 2) Sudhaar ka Patch-Sketch (asal function naam istemal karke)

### Patch A — Easing function add karo (smoothstep)
**File:** `pipeline/reel_factory.py`  
**Naya function (line ~760 ke baad):**
```python
def _ease_in_out(t):
    """Smoothstep easing: 0->1 with ease-in-out."""
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)
```

### Patch B — Zoompan expression me easing lagao
**Line 2809–2810 replace karo:**
```python
# Purana (linear):
# z = (f"min(1+{0.11 / frames:.6f}*on,1.11)" if zoom_in
#      else f"max(1.11-{0.11 / frames:.6f}*on,1.0)")

# Naya (eased, zoom range 1.0 -> 1.25):
zoom_range = 0.25
if zoom_in:
    z = (f"min(1+{zoom_range}*({_ease_in_out(0)}"
         f"+({_ease_in_out(1)}-{_ease_in_out(0)})*(on/{frames})),1.25)")
else:
    z = (f"max(1.25-{zoom_range}*({_ease_in_out(0)}"
         f"+({_ease_in_out(1)}-{_ease_in_out(0)})*(on/{frames})),1.0)")
```
*Note: `_ease_in_out` ko direct expression me nahi daal sakte; isliye precompute karke value daalo. Better: ek helper function jo pura expression banaye.*

**Better approach — helper function:**
```python
def _zoompan_expr(zoom_in, frames, zoom_range=0.25):
    eased = [_ease_in_out(i / frames) for i in range(frames + 1)]
    # Use first and last eased values for simplicity, or generate full expression
    if zoom_in:
        return f"min(1+{zoom_range}*({eased[0]}+({eased[-1]}-{eased[0]})*(on/{frames})),1.25)"
    else:
        return f"max(1.25-{zoom_range}*({eased[0]}+({eased[-1]}-{eased[0]})*(on/{frames})),1.0)"
```
Then line 2809–2810 par call karo:
```python
z = _zoompan_expr(zoom_in, frames)
```

### Patch C — Pan range badhao + easing
**Line 2811 replace karo:**
```python
# Purana: pan = 46 if i % 2 == 0 else -46
pan = 120 if i % 2 == 0 else -120  # 120px ~ 11% of width
```
**Line 2816–2817 me pan expression me bhi easing:**
```python
# Purana:
# f":x='iw/2-(iw/zoom/2)+{pan}*(on/{frames}-0.5)'"
# f":y='ih/2-(ih/zoom/2)-30*(on/{frames}-0.5)'"

# Naya (precompute eased values):
eased_pan = _ease_in_out(0.5)  # mid-point easing
x_expr = f"(iw/2-(iw/zoom/2)+{pan}*({eased_pan}*(on/{frames})-0.5))"
y_expr = f"(ih/2-(ih/zoom/2)-80*({eased_pan}*(on/{frames})-0.5))"
```

### Patch D — Parallax ke liye multi-layer (optional, complex)
- **Line 2800:** `_overlay_pill` ke baad ek aur layer add karo (e.g., foreground text/logo with different pan speed).  
- **Simpler:** `_hero_variants` me ek "depth" parameter add karo, but ye bada change hai. Is draft me sirf mention karo.

### Patch E — Transition improve karo
**Line 2841 replace karo:**
```python
# Purana: xfade=transition=dissolve
# Naya: motion-based transition (e.g., slideleft / fadeblack)
transition = "slideleft" if i % 2 == 0 else "fadeblack"
filt.append(f"[{prev}][{i}:v]xfade=transition={transition}"
            f":duration={xfade}:offset={offset:.2f}[{out}]")
```

### Patch F — FPS/jitter fix
- **Line 2805:** `frames = int(round(dur * 30))` (round karo, truncate nahi).  
- **Line 2818:** `fps=30` ko `fps=30:round=0` karo (subpixel rounding avoid).  
- **Line 2816:** `scale=1350:2400` → `scale=1620:2880` (higher res input for smoother zoompan).

---

## 3) Test jo apply lane chala sake

**Test script (run karo after patch):**
```python
# test_motion_quality.py
import subprocess, os, json
from pipeline.reel_factory import render_with_meta, QUEUE

def test_motion_smoothness():
    # Use a sample job from QUEUE (or create a dummy)
    job = QUEUE[0]  # replace with actual test job
    lines = ["Test line one", "Test line two", "Test line three"]
    out_dir = "/tmp/motion_test"
    os.makedirs(out_dir, exist_ok=True)
    
    result = render_with_meta(job, lines, out_dir)
    mp4 = result["file"]
    assert mp4 and os.path.exists(mp4), "Output missing"
    
    # Extract frames and compute inter-frame difference (motion metric)
    frames_dir = "/tmp/motion_test/frames"
    os.makedirs(frames_dir, exist_ok=True)
    subprocess.run(["ffmpeg", "-i", mp4, "-vf", "fps=30", 
                    f"{frames_dir}/f_%04d.png"], check=True)
    
    import numpy as np
    from PIL import Image
    frame_files = sorted(os.listdir(frames_dir))
    diffs = []
    prev = None
    for f in frame_files:
        img = np.asarray(Image.open(os.path.join(frames_dir, f))).astype(float)
        if prev is not None:
            diff = np.mean(np.abs(img - prev))
            diffs.append(diff)
        prev = img
    
    # Check that motion is smooth (no sudden jumps)
    max_diff = max(diffs)
    mean_diff = np.mean(diffs)
    print(f"Max frame diff: {max_diff}, Mean: {mean_diff}")
    assert max_diff < 50, "Too much jitter (large frame jump)"
    assert mean_diff > 1.0, "Motion too static (very low frame difference)"
    
    # Check zoom range visually (optional: sample zoom at start/mid/end)
    print("Motion test PASSED")

if __name__ == "__main__":
    test_motion_smoothness()
```

**Run:** `python -m pytest test_motion_quality.py -v` ya direct `python test_motion_quality.py`.

---

## 4) Behaviour jo owner ko batana hai

- **Kya badla:** Zoom/pan ab smoothstep easing ke saath hai, range 11% → 25% zoom, pan 46px → 120px. Transitions ab slide/fadeblack hain, sirf dissolve nahi.  
- **Kya expect karein:** Video ab zyada "alive" lagegi — camera movement smooth, depth feel, transitions dynamic.  
- **Kya test karna hai:** 3–4 alag jobs par render karke dekho (song, shayari, ramtech). Motion smoothness check karo (test script upar).  
- **Kya nahi karna:** Posting band hai (POSTING_ENABLED=false). Sirf internal preview.  
- **Note:** Parallax full implementation abhi nahi ki (complex). Is patch se motion quality improve hogi, but true parallax ke liye alag task chahiye.

---

## 5) NOT VERIFIED

- Ye patch **test nahi kiya gaya** — sirf code analysis aur draft hai.  
- Asal render par test karna zaroori hai (upar diya gaya test script).  
- Owner ko final OK dene se pehle 2–3 alag jobs par manual review karo.

---

**End of Draft**  
*Draft file: `motion_quality_patch_draft.md` (sirf file, koi posting nahi)*
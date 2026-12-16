# Mercury Draft — THUMBNAIL-VISUAL-QUALITY (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT — Thumbnail Engine Visual Quality Review
**Channel Manager: SnapBakchod/RamTech Labs/FrameWala**
**Status: NOT VERIFIED | POSTING_ENABLED=false | Final naam: FrameWala**

---

## 1) Gap List with Evidence

### Gap 1: Variant C mein face crop nahi hai
- **Line 362-365**: `img = _load_bg(bg_image)` ke baad sirf geometric resize + center crop hota hai
- **Line 364**: `x, y = (img.width - 1280) // 2, (img.height - 720) // 2` — pure center crop, face awareness zero
- Face off-center ho toh cut ho jata hai. Thumbnail mein face sabse important visual element hai.

### Gap 2: Cartoonish background gate missing
- **Lines 215-260** (`_load_bg`): Sirf file size, format, animation, EXIF check hota hai
- **Line 242**: `if im.format not in _ALLOWED_BG_FORMATS` — format check only, style/content check nahi
- Cartoon/painting/illustration background bina kisi rok-tok ke pass ho jata hai

### Gap 3: Subject relevance validation nahi
- `render_thumbnail` (line 338) bg_image accept karta hai bina kisi content analysis ke
- Title/channel se unrelated image bhi generate ho jati hai
- **Evidence**: Line 346-347 sirf variant restriction check karta hai, content relevance nahi

### Gap 4: Badge safe-zone box bug — CRITICAL
- **Line 426**: `badge_box = (60, 56, badge_w, 60)` — ye (x1, y1, x2, y2) format mein hai
- Asal badge: **Lines 404-406**: `d.rounded_rectangle([60, 56, 60 + badge_w, 116], ...)` — badge 56→116 tak hai (60px tall)
- Box sirf 4px tall hai (56→60). Safe-zone check galat results dega, false violations ya missed violations dono possible hain.

### Gap 5: CTA safe-zone box inverted — CRITICAL
- **Line 428**: `cta_box = (62, 620, max(1, cta_w), 50)` — y2=50 jo y1=620 se chhota hai
- Box inverted hai. Safe-zone check CTA ke liye completely useless hai.

### Gap 6: Title auto-fit fail hard
- **Lines 382-400**: Font size 104 se 8 ke step mein ghatta hai
- **Lines 395-400**: `if size <= 44: break` then `raise ValueError("title does not fit...")`
- Long titles completely fail ho jate hain, render hi nahi hota. 44px se chhote font ka koi fallback nahi.

### Gap 7: Black stroke hardcoded
- **Line 411**: `stroke_width=2, stroke_fill=(0, 0, 0)` — hamesha black stroke
- Dark background par black stroke readability kharab karta hai, contrast check ke bawajood

### Gap 8: A/B/C variants ka asal farak nahi
- **Lines 146-182** (`_compute_colors`): A aur B sirf bg/accent swap karte hain
- **Lines 358-369**: C image add karta hai lekin same layout structure
- A/B testing ke liye variants zyada distinct hone chahiye — layout, text position, badge position mein bhi difference hona chahiye

### Gap 9: Variant C strip width hardcoded
- **Line 366**: `strip = Image.new("RGB", (860, 720), bg)` — 860px strip, image ke liye sirf 420px
- Content ke hisaab se adaptive nahi, narrow image crop hota hai

### Gap 10: No visual QA/preview mechanism
- **Lines 443-449**: Return dict mein metadata hai but visual verification ka koi mechanism nahi
- Generated thumbnail ko dekhe bina deploy karne ka risk

---

## 2) Patch Sketch

### Fix Gap 4: Badge box
```python
# Line 426 replace karo:
badge_box = (60, 56, 60 + badge_w, 116)
```

### Fix Gap 5: CTA box
```python
# Line 428 replace karo:
cta_font = ImageFont.truetype(fp, 42)
cta_bbox = d.textbbox((62, 620), b["cta"], font=cta_font)
cta_box = (62, 620, cta_bbox[2], cta_bbox[3])
```

### Fix Gap 6: Graceful degradation
```python
# Lines 395-400 replace karo:
if size <= 44:
    # Last resort: break_long_words=True
    font = ImageFont.truetype(fp, 44)
    candidate = textwrap.wrap(title, width=max(8, int(1500 / 44)),
                               break_long_words=True)
    widest = max((d.textlength(l, font=font) for l in candidate), default=0)
    if len(candidate) <= 3 and widest <= 740:
        lines = candidate
        break
    raise ValueError("title does not fit in 3 lines at 44px")
```

### Fix Gap 7: Adaptive stroke
```python
# Line 411 replace karo:
stroke_color = (255, 255, 255) if contrast_ratio(text_c, bg) < 3 else (0, 0, 0)
d.text((62, y), line, font=font, fill=text_c,
       stroke_width=2, stroke_fill=stroke_color)
```

### Fix Gap 1 & 9: Face-biased crop
```python
# Lines 364-365 replace karo:
# Upper-third bias: faces usually upper area mein hote hain
x = (img.width - 1280) // 2
y = max(0, (img.height - 720) // 3)
img = img.crop((x, y, x + 1280, y + 720))
```

### Fix Gap 2: Cartoon gate (in `_load_bg`)
```python
# Line 248 ke baad add karo:
# Heuristic: unique colors kam hain toh cartoon/illustration ho sakta hai
colors = im2.convert("RGB").getcolors(maxcolors=1000000)
if colors is not None and len(colors) < 800:
    raise ValueError("bg_image appears to be cartoon/illustration")
```

### Fix Gap 8: Distinct variants
```python
# render_thumbnail mein variant-specific layout:
if variant == "B":
    # Text right-aligned karo, badge bottom-right
    # Layout shift se A/B ka asal farak dikhega
    pass
elif variant == "C":
    # Image ko full-width karo, strip ki jagah gradient overlay
    pass
```

---

## 3) Tests

```python
# test_thumbnail_visual_quality.py

def test_badge_box_covers_badge():
    """Badge safe-zone box must cover actual badge area."""
    r = render_thumbnail("Test", "ch", "/tmp/t.png", "A")
    box = r["safe_zone"]["elements"]["badge"]["box"]
    assert box[1] <= 56 and box[3] >= 116, f"Badge box {box} doesn't cover badge"

def test_cta_box_valid():
    """CTA box must be non-inverted."""
    r = render_thumbnail("Test", "ch", "/tmp/t.png", "A")
    box = r["safe_zone"]["elements"]["cta"]["box"]
    assert box[1] < box[3], f"CTA box inverted: {box}"

def test_long_title_renders():
    """300-char title should render, not fail."""
    r = render_thumbnail("X" * 300, "ch", "/tmp/t.png", "A")
    assert r["font_size"] >= 44

def test_cartoon_rejected():
    """Flat-color cartoon background should be rejected."""
    from PIL import Image
    Image.new("RGB", (2000, 1200), (255, 0, 0)).save("/tmp/cartoon.png")
    try:
        render_thumbnail("T", "ch", "/tmp/t.png", "C", "/tmp/cartoon.png")
        assert False, "Cartoon should be rejected"
    except ValueError:
        pass

def test_face_bias_crop():
    """Variant C crop should bias upward."""
    # 2000x1200 image banao, verify crop y < center
    # Implementation detail — mock ya real image chahiye
```

---

## 4) Behaviour to Tell Owner

1. **Critical bug**: Badge aur CTA safe-zone boxes galat hain (lines 426, 428). Ye safe-zone check ko unreliable banata hai. Fix zaroori hai.
2. **Variant C face crop nahi karta** — center crop se faces cut ho sakte hain. Face detection ya upper-third bias chahiye.
3. **Cartoon background gate missing** — cartoon/illustration backgrounds pass ho rahe hain. Style detection chahiye.
4. **Long titles fail ho jate hain** — 44px se chhote font par graceful degradation chahiye.
5. **A/B/C variants ka asal farak nahi** — A aur B sirf colors swap karte hain. Zyada distinct layouts chahiye for meaningful testing.
6. **Black stroke dark background par problem** — stroke color adaptive hona chahiye.
7. **Variant C strip 860px hardcoded hai** — image ke liye sirf 420px bachta hai. Adaptive width chahiye.

---

## 5) NOT VERIFIED

Ye draft abhi verified nahi hai. Code review aur actual testing ke baad hi final mana jayega. POSTING_ENABLED=false — kuch post nahi hoga. Phone/laptop par storage nahi. Final naam: FrameWala.
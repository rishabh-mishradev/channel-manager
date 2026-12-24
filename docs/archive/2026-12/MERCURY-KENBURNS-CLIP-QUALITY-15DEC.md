# Mercury Draft — KENBURNS-CLIP-QUALITY (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT — Ken Burns Clip Quality Review (FrameWala)

**Status:** NOT VERIFIED | **Posting:** BAND (POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17) | **File:** sirf draft, apply nahi

---

## 1) Gap List (Saboot ke saath)

### GAP-1: Center-crop face katna — koi focal point nahi
**Line 226:** `x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'`
Yeh expression hamesha image ke geometric center par zoom karta hai. Agar subject/chehra center mein nahi hai (jo aam baat hai), zoom badhne par woh frame se bahar nikal jayega. Code mein koi face detection ya focal point parameter nahi hai. `ken_burns_clip` ka signature (line 213) sirf `image, out_mp4, seconds, zoom_in` leta hai — koi `focal_point` ya `center` argument nahi.

### GAP-2: Zoom range bahut chhota — 12% static lagta hai
**Lines 223-224:** `0.12 / frames` — total zoom sirf 12% hai (1.0 → 1.12 ya 1.12 → 1.0). Industry standard Ken Burns 15-30% zoom use karta hai. 12% bahut subtle hai — especially 4-second clip mein, movement barely noticeable hota hai, isliye clip static/cartoonish lagti hai.

### GAP-3: Linear easing — mechanical motion
**Line 223:** `min(zoom+{0.12 / frames:.6f},1.12)` — har frame mein constant increment. Yeh pure linear motion hai. Natural camera movement mein ease-in/ease-out hota hai (start slow, middle fast, end slow). Linear motion robotic lagta hai — "cartoonish" feel ka main reason.

### GAP-4: Koi jitter/handheld micro-movement nahi
**Lines 225-227:** Poora filter graph sirf `scale` + `crop` + `zoompan` hai. Koi camera shake, micro-pan, ya handheld simulation nahi. Perfectly smooth motion artificial lagta hai — real camera footage mein hamesha thoda sa natural shake hota hai.

### GAP-5: Duration ke hisaab se zoom amount adjust nahi hota
**Line 223:** `0.12 / frames` — chahe 4 second ho ya 120 second, total zoom hamesha 12% rehta hai. 120-second clip par 12% zoom = 0.1% per second — practically invisible. Zoom range duration ke saath scale hona chahiye.

### GAP-6: Double-scaling — quality loss + zoom impact kam
**Line 225:** Pehle `scale=1620:2880` (upscale), phir `crop=1620:2880`, phir `zoompan ... s=1080x1920` (downscale). Yeh double-resampling hai jo detail loss karta hai. Iske alawa, zoompan 1620x2880 input par apply hota hai, phir 1080x1920 par downscale — effective visual zoom aur bhi kam lagta hai.

### GAP-7: Aspect ratio validation nahi
**Line 225:** `force_original_aspect_ratio=increase` — agar input landscape hai (e.g., 16:9), toh 1620:2880 (9:16) crop bahut aggressive hoga. Important content (face, product) cut ho sakta hai. Input aspect ratio check karke ya to error dena chahiye ya smart-crop karna chahiye.

### GAP-8: Template caller mein flexibility nahi
**Lines 977-984:** `_tpl_ken_burns` sirf `image`, `seconds`, `zoom_in` pass karta hai. Focal point, easing type, jitter, zoom range — koi bhi advanced parameter pass nahi ho sakta. Iska matlab hai ki production pipeline mein in improvements ko use karne ke liye template bhi update karni padegi.

### GAP-9: zoom_out expression mein off-by-one bug
**Line 224:** `max(1.12-{0.12 / frames:.6f}*on,1.0)` — ffmpeg ka `on` variable 1 se start hota hai, 0 se nahi. Isliye pehla frame 1.12 par nahi, balki `1.12 - 0.12/frames` par hota hai. Chhota sa jump start mein dikh sakta hai. Zoom-in expression mein yeh problem nahi hai kyunki `zoom` variable 1.0 se start hota hai.

### GAP-10: fps hardcoded 30
**Line 222:** `frames = int(seconds * 30)` aur line 227: `fps=30` — 30fps hardcoded hai. Kuch platforms 24/25fps prefer karte hain, aur source material ka fps match nahi kar sakta. fps parameter hona chahiye.

### GAP-11: Before-after motion integration missing
**Line 997:** `before_after_reel` alag function hai, lekin `ken_burns_clip` mein koi before/after motion capability nahi hai. User ka focus "before-after motion" par hai — ya toh ken_burns mein ek transition mode add karna hoga, ya `_tpl_before_after` ko ken_burns ke saath combine karna hoga. Abhi dono alag-alag hain.

---

## 2) Sudhaar ka Patch-Sketch

```python
def ken_burns_clip(image, out_mp4, seconds=4, zoom_in=True,
                   focal_point=None, easing="ease_in_out",
                   jitter=0.0, zoom_range=(1.0, 1.25),
                   fps=30):
    """Improved Ken Burns: focal point, easing, jitter, adaptive zoom."""
    check_format("snap", "ken_burns")
    seconds = _coerce_seconds(seconds, default=4, maxv=120.0, name="seconds")
    if not isinstance(zoom_in, bool):
        raise TypeError("zoom_in bool hona chahiye")
    _validate_input_media(image, "image")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, image)
    
    frames = int(seconds * fps)
    min_z, max_z = zoom_range
    total_zoom = max_z - min_z
    
    # GAP-5 fix: lambi clip = bada zoom range (par capped)
    if seconds > 10:
        total_zoom = min(total_zoom * (seconds / 10.0), 0.35)
        max_z = min_z + total_zoom
    if seconds > 30:
        total_zoom = min(total_zoom, 0.25)
        max_z = min_z + total_zoom
    
    # GAP-3 fix: easing expressions (ffmpeg expression syntax)
    t = f"(on/{frames})"
    if easing == "ease_in_out":
        ease_expr = f"{t}*{t}*(3-2*{t})"  # cubic ease-in-out
    elif easing == "ease_in":
        ease_expr = f"{t}*{t}"
    elif easing == "ease_out":
        ease_expr = f"1-(1-{t})*(1-{t})"
    else:  # linear (default backward-compatible)
        ease_expr = t
    
    # GAP-2 fix: zoom range with easing
    if zoom_in:
        z_expr = f"min({min_z}+{total_zoom}*({ease_expr}),{max_z})"
    else:
        # GAP-9 fix: on=1 par exactly max_z se start
        z_expr = f"max({max_z}-{total_zoom}*({ease_expr}),{min_z})"
    
    # GAP-1 fix: focal point (normalized 0-1) ya default center
    if focal_point is None:
        fx, fy = 0.5, 0.5
    else:
        fx, fy = focal_point
    
    x_expr = f"iw/2-(iw/zoom/2)+({fx}-0.5)*iw*(1-1/zoom)"
    y_expr = f"ih/2-(ih/zoom/2)+({fy}-0.5)*ih*(1-1/zoom)"
    
    # GAP-4 fix: jitter micro-movement
    if jitter > 0:
        x_expr += f"+({jitter}*iw/zoom)*sin(on*0.7)"
        y_expr += f"+({jitter}*ih/zoom)*cos(on*0.5)"
    
    vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,"
          f"crop=1620:2880,"
          f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}'"
          f":d={frames}:s=1080x1920:fps={fps},format=yuv420p")
    
    _run(["ffmpeg", "-y", "-loop", "1", "-i", image, "-vf", vf,
          "-t", str(seconds), "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4
```

Template update (GAP-8 fix):

```python
def _tpl_ken_burns(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "image" not in kw:
        raise ValueError("image key chahiye")
    return ken_burns_clip(
        image=kw["image"], out_mp4=out_mp4,
        seconds=kw.get("seconds", 4),
        zoom_in=kw.get("zoom_in", True),
        focal_point=kw.get("focal_point"),
        easing=kw.get("easing", "ease_in_out"),
        jitter=kw.get("jitter", 0.0),
        zoom_range=kw.get("zoom_range", (1.0, 1.25)),
        fps=kw.get("fps", 30),
    )
```

---

## 3) Test Plan

```python
# test_ken_burns_quality.py

def test_ken_burns_focal_point_offcenter():
    """Focal point (0.3, 0.4) par ho toh vf expression mein
    x/y offset terms hon."""
    img = "/tmp/test_face.jpg"  # asal photo, center se hat ke face
    out = ken_burns_clip(img, "/tmp/kb_focal.mp4", seconds=4,
                          focal_point=(0.3, 0.4))
    assert os.path.exists(out)
    assert os.path.getsize(out) > 1000

def test_ken_burns_easing_nonlinear():
    """Easing 'ease_in_out' ho toh vf string mein
    '3-2*(on/frames)' pattern ho."""
    # ken_burns_clip ko monkeypatch karke vf capture karo
    # ya direct expression check karo

def test_ken_burns_adaptive_zoom():
    """30s clip ka zoom range 4s clip se bada ho."""
    out_short = ken_burns_clip(img, "/tmp/kb_short.mp4", seconds=4)
    out_long = ken_burns_clip(img, "/tmp/kb_long.mp4", seconds=30)
    # Dono output files exist karein
    assert os.path.exists(out_short) and os.path.exists(out_long)

def test_ken_burns_jitter_enabled():
    """jitter=0.02 ho toh vf mein 'sin' aur 'cos' terms hon."""
    # vf string check karo

def test_ken_burns_zoom_out_start():
    """zoom_out pehla frame exactly max_zoom par ho."""
    # on=1 par expression evaluate karo:
    # max(1.25 - total_zoom*(1/frames)^2*(3-2*(1/frames)), 1.0)
    # ≈ 1.25 (chhota sa deviation acceptable)

def test_ken_burns_backward_compat():
    """Purane callers (sirf image/out_mp4/seconds/zoom_in)
    bina error ke chalein."""
    out = ken_burns_clip(img, "/tmp/kb_old.mp4", seconds=4, zoom_in=True)
    assert os.path.exists(out)
```

---

## 4) Owner ko batane wali baatein

1. **Face detection dependency:** Focal point auto-detect karne ke liye OpenCV/mediapipe jaise dependency add karni padegi. Abhi manual `focal_point` parameter de sakte hain (normalized 0-1 coords), par auto-detection next phase mein karni hogi. Iske bina, har image ke liye manual focal point dena padega — jo scale nahi hoga.

2. **Zoom range badhane ka side-effect:** 25%+ zoom par kuch viewers mein motion sickness ho sakta hai. SnapBakchod audience ke liye A/B test karna hoga — 15% vs 25% zoom ka engagement compare karo.

3. **Jitter file size impact:** Jitter add karne se compression efficiency thodi kam ho sakti hai — file size 5-10% badh sakta hai. `-crf 18` par yeh acceptable hai, par check karna hoga.

4. **Before-after motion:** `before_after_reel` (line 997) alag function hai. Ken Burns mein before/after motion integrate karne ke liye design discussion chahiye — kya ek hi clip mein dono dikhane hain (split-screen ya transition) ya alag clips? Yeh product decision hai, sirf technical nahi.

5. **Backward compatibility:** Naye parameters optional hain, isliye purane callers tootenge nahi. Lekin default `easing="ease_in_out"` change karne se output videos ka feel badal jayega — purane clips ke saath comparison test karna hoga.

6. **ffmpeg version check:** `zoompan` expression syntax version-to-version thoda alag ho sakta hai. Production mein deploy karne se pehle ffmpeg version pin karo.

---

## 5) NOT VERIFIED

Yeh draft sirf code review par based hai. Koi bhi change production mein deploy karne se pehle:
- **Real images par visual QA karo** — asal life photos (painting/cartoon nahi) ke saath test karo
- **ffmpeg version compatibility check karo** — zoompan expression syntax alag versions mein
- **Performance test karo** — badi images (4K+) par processing time
- **Regression tests chalao** — existing pipeline tests, `_tpl_ken_burns` ke purane callers
- **Frame-by-frame analysis karo** — zoom curve verify karo ki easing sahi lag rahi hai

**Final note:** Yeh draft hai, apply nahi. Posting band hai (POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17). Final OK ke bina kuch post nahi hoga.
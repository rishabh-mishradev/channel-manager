# Mercury Draft — SONG-VIDEO-MOTION (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT — Song Video Visual Quality Review
**Channel Manager:** SnapBakchod / RamTech Labs / FrameWala  
**File:** `pipeline/song_video.py` (lines 650–900)  
**Status:** NOT VERIFIED — sirf draft, koi posting nahi  

---

## 1) Gap List (Saboot ke saath)

### Gap 1: Fadeblack transition → Black Dip (Line 743)
**Saboot:** Line 743:  
```python
parts.append(f"[{prev}][{i}:v]xfade=transition=fadeblack"
```
`fadeblack` transition dono segments ke beech poora black frame dikhata hai. Isse har segment boundary par ek dark flash/dip aata hai — especially jab lyrics segments chhote hain (teaser), tab ye bahut frequent hota hai.  
**Copilot drift:** Copilot laptop par ye `dissolve` mein change ho chuka hai, par VM code abhi bhi `fadeblack` use kar raha hai. Dono environments sync nahi hain.

---

### Gap 2: Sirf Horizontal Pan, Koi Vertical/Zoom Motion Nahi (Lines 709–711)
**Saboot:**  
- Line 709–710: `pan = ("(iw-ow)*t/{d}" if n % 2 == 0 else "(iw-ow)*(1-t/{d})")` — sirf x-axis expression.  
- Line 711: `y='(ih-oh)/2'` — y coordinate hardcoded center par hai.  
Static photo par sirf left-right pan hota hai. Image 1.1x resize hoti hai (line 679–680), par 10% extra space sirf horizontal pan ke liye use hota hai. Long format videos (LONG_MAX_SEC tak) mein ye monotonous lagta hai — koi zoom (Ken Burns), vertical movement, ya varied motion path nahi.

---

### Gap 3: Lyric Sync/Pace — Alignment Data Use Nahi Hota (Line 712, 851)
**Saboot:**  
- Line 851: `render_song_outputs(job, lines, out_dir, audio_path, bgs=None, bg_source="", vocal_report=None, alignment=None)` — `alignment` aur `vocal_report` parameters available hain.  
- Line 712: `_drawtext_chain(lines[idx], dur, tmp, w, h)` — sirf `lines[idx]` aur `dur` pass hote hain. `alignment` ya `vocal_report` is segment loop mein kahin use nahi hote.  
Iska matlab: lyric text ka timing audio ke saath sync nahi hai. Text bas segment duration ke liye dikhta hai, chahe audio mein word-level timing alag ho. `alignment` data (jo shayad word timestamps rakhta hai) use nahi ho raha.

---

### Gap 4: Text Safe Zone Handling Missing (Line 712)
**Saboot:** Line 712: `_drawtext_chain(lines[idx], dur, tmp, w, h)` — `w` aur `h` pass hote hain, par koi safe zone margin (jaise 5% edges) calculate ya pass nahi hota.  
Code mein kahin bhi `margin`, `safe`, `padding` ka koi calculation nahi hai. Different platforms ke alag-alag safe zones hote hain (YouTube 5%, Instagram Reels 15% bottom). Bina margin ke, text edges se cut ho sakta hai ya platform UI elements (like Instagram's caption bar) ke neeche chhup sakta hai.

---

### Gap 5: Segment Duration vs XFADE Validation Missing (Line 729)
**Saboot:** Line 729:  
```python
total = round(sum(durations) - XFADE * (len(durations) - 1), 3)
```
Ye formula assume karta hai ki har `durations[i] > XFADE`. Agar koi segment duration XFADE se chhoti hai, toh `total` negative ya galat ho sakta hai, aur xfade filter (line 741) mein `offset` calculation bhi galat ho jayega. Koi validation nahi hai ki `durations[i] > XFADE` sab segments ke liye.

---

### Gap 6: Pan Speed Extreme Cases (Line 709)
**Saboot:** Line 709: `pan = ("(iw-ow)*t/{d}" if n % 2 == 0 else "(iw-ow)*(1-t/{d})")`  
Agar `dur` bahut chhota hai (e.g., 1–2 seconds), toh pan speed bahut fast ho jayegi — `(iw-ow)/dur` pixels per second. Isse motion blur jaise visual artifacts ho sakte hain. Koi minimum duration check nahi hai pan ke liye.

---

## 2) Patch Sketch

### Patch 1: fadeblack → dissolve (Line 743)
```python
# Line 743: fadeblack ko dissolve se replace karo
parts.append(f"[{prev}][{i}:v]xfade=transition=dissolve"
             f":duration={XFADE}:offset={offset:.2f}[{out}]")
```
**Note:** Copilot par ye already kaam kar chuka hai — bas VM code mein sync karo.

---

### Patch 2: Vertical Pan Add Karo (Lines 709–711)
```python
# Lines 709–711: y-axis par bhi motion add karo
pan = ("(iw-ow)*t/{d}" if n % 2 == 0 else "(iw-ow)*(1-t/{d})")
pan_y = ("(ih-oh)*t/{d}" if n % 2 == 0 else "(ih-oh)*(1-t/{d})")
vf = (f"crop={w}:{h}:x='{pan.format(d=dur)}':y='{pan_y.format(d=dur)}',"
      + _drawtext_chain(lines[idx], dur, tmp, w, h)
      + ",unsharp=5:5:0.55:5:5:0.0,"
        "eq=saturation=1.06:contrast=1.02,format=yuv420p")
```
**Enhancement (optional):** Zoom effect ke liye `zoompan` filter add karo:
```python
# Zoompan add karo (Ken Burns effect)
zoom = (f"zoompan=z='min(zoom+0.0015,1.15)':d={int(dur*24)}"
        f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":s={w}x{h}:fps=24")
# Isse crop filter se pehle apply karo
```

---

### Patch 3: Lyric Timing Sync — Alignment Data Use Karo (Line 712)
```python
# Line 712 ke pehle: alignment data check karo
if alignment and isinstance(alignment, dict):
    # alignment mein shayad per-line start/end timestamps hain
    line_start = alignment.get(idx, {}).get("start", 0.0)
    line_end = alignment.get(idx, {}).get("end", dur)
    # _drawtext_chain ko timing params pass karo
    text_timing = f"enable='between(t,{line_start},{line_end})'"
else:
    text_timing = ""
# _drawtext_chain call mein text_timing include karo
```

---

### Patch 4: Safe Zone Margin (Line 712)
```python
# _drawtext_chain call se pehle safe zone calculate karo
safe_x = int(w * 0.05)   # 5% left/right margin
safe_y = int(h * 0.05)   # 5% top/bottom margin
# _drawtext_chain ko safe_x, safe_y pass karo
# (function signature update karni hogi)
```

---

### Patch 5: Segment Duration Validation (Line 729 ke pehle)
```python
# Line 729 se pehle check karo
for i, d in enumerate(durations):
    if d <= XFADE:
        raise ValueError(
            f"segment {i} duration {d}s must exceed XFADE {XFADE}s")
```

---

## 3) Tests

```python
# test_song_video_visual.py

def test_no_fadeblack_in_filter():
    """Verify generated filter graph mein fadeblack nahi hai."""
    # render_song_outputs ko mock inputs ke saath call karo
    # output file par ffprobe chalao
    # ya internal filter string capture karo
    # Assert: "fadeblack" not in filt_string

def test_pan_has_vertical_component():
    """Verify crop filter mein y expression dynamic hai."""
    # Filter string check karo
    # Assert: "y='(ih-oh)/2'" hardcoded nahi hai

def test_segment_duration_exceeds_xfade():
    """Verify sab segment durations XFADE se badi hain."""
    # Edge case: chhoti duration ke segments
    # Assert: ValueError raise hota hai

def test_text_safe_zone_applied():
    """Verify text margins applied hain."""
    # _drawtext_chain call check karo
    # Assert: safe_x, safe_y parameters pass hue hain

def test_alignment_data_used():
    """Verify alignment data lyric timing mein use hota hai."""
    # alignment dict pass karo
    # Assert: text enable timing alignment se aata hai
```

---

## 4) Owner ko Batane Wali Baatein

1. **Copilot vs VM code drift:** Copilot laptop par `dissolve` transition already kaam kar raha hai, par VM code mein abhi bhi `fadeblack` hai. Ye version control issue hai — dono environments ko sync karna hoga. Production deploy se pehle fix zaroori hai.

2. **Fadeblack dip:** Har segment ke beech video black hoti hai, jo viewer experience kharab karti hai. Teaser format (chhote segments) mein ye aur bhi noticeable hai kyunki transitions zyada frequent hote hain.

3. **Static photo motion:** Sirf horizontal pan hai, koi zoom ya vertical motion nahi. Long format videos mein ye monotonous lagta hai. Vertical pan add karna simple fix hai; zoom (Ken Burns) enhancement ke liye alag se evaluate karna hoga.

4. **Lyric sync:** `alignment` aur `vocal_report` data available hai, par is code section mein use nahi ho raha. Lyric text ka timing audio ke saath sync nahi hai. Ye quality gate mein fail ho sakta hai agar lyric sync expected hai.

5. **Safe zone:** Different platforms (YouTube, Instagram, etc.) ke alag-alag safe zones hote hain. Abhi koi margin handling nahi hai — text edges se cut ho sakta hai.

6. **Segment duration validation:** Agar koi segment XFADE se chhota hai, toh total duration calculation galat ho sakti hai aur xfade filter fail ho sakta hai. Pehle se validation add karna chahiye.

---

## 5) NOT VERIFIED

- Ye draft code review par based hai, actual runtime testing nahi hua.
- `_drawtext_chain` ka implementation is code section mein nahi tha — uske andar ke changes speculative hain.
- `XFADE`, `TEASER_MAX_SEC`, `LONG_MAX_SEC`, `TEASER_PROBE_MAX_SEC` constants ki values is code section mein define nahi thin.
- ffmpeg version aur `xfade=transition=dissolve` ki compatibility test nahi hui.
- `alignment` dict ka exact structure pata nahi — patch 3 mein assumed structure use hua hai.
- `zoompan` filter ka performance impact (especially long videos) test nahi hua.
- Ye draft kisi bhi platform par post nahi hua hai. POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17.

---

**End of Draft** — Review ke baad update karna hoga.
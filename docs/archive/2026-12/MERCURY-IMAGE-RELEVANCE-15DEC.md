# Mercury Draft — IMAGE-RELEVANCE (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT — Channel Manager (SnapBakchod/RamTech Labs/FrameWala)

**File:** `pipeline/gen_images.py`  
**Focus:** Owner shikayat — generated photo ka mangi gayi cheez se relation nahi tha, quality bekaar.  
**Scope:** Sirf semantic relevance / subject-lock / character-consistency / anti-cartoon-painting prompt / per-line scene mapping ke gap. Security-SSRF-geometry hardening repeat nahi.  
**Status:** NOT VERIFIED — draft hai, apply nahi hoga. Posting band (`POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17`).

---

## 1) GAP LIST — Saboot ke saath

### GAP-1: `validate_real_photo_prompt` imported hai lekin kabhi call nahi hota

**Saboot (line numbers):**
- Line 24-28: `from real_photo_rules import (REAL_LIFE_STYLE, ensure_real_photo_prompt, validate_real_photo_prompt)`
- Line 668: `prompt = ensure_real_photo_prompt(prompt)` — sirf `ensure_real_photo_prompt` call hota hai.
- Poora code scan karne par `validate_real_photo_prompt` ka koi call nahi milta. Ye function dead import hai.

**Kya hua:** `ensure_real_photo_prompt` prompt mein keywords add karta hoga, lekin final prompt ko `validate_real_photo_prompt` se check nahi kiya jaata. Agar ensure function kuch miss kare (e.g., "anime style" jaise terms remove na kare), to woh prompt seedha model ko chala jaata hai. Anti-cartoon-painting enforcement ka second layer missing hai.

---

### GAP-2: Subject-lock mechanism bilkul nahi hai

**Saboot (line numbers):**
- Line 460-461: `def cloudflare(prompt, w=768, h=1344, seed=42):` — prompt seedha use hota hai.
- Line 474-477: `_multipart_form([("prompt", prompt), ("width", str(w)), ...])` — raw prompt bheja jaata hai.
- Line 500-501: `payload = {"prompt": prompt, "steps": 8, "seed": seed, ...}` — fallback mein bhi raw prompt.
- Line 524: `{"model": "cogview-3-flash", "prompt": prompt, "size": f"{w}x{h}"}` — zhipu bhi raw.
- Line 546-547: `{"model": "stable-diffusion-xl-base-v10", "prompt": prompt, ...}` — ovh bhi raw.
- Line 576-577: `url = "https://image.pollinations.ai/prompt/" + quote + ...` — pollinations bhi raw.

**Kya hua:** Koi bhi route prompt se primary subject extract karke enforce nahi karta. Agar user bole "ek laal cycle jo sadak par khadi hai", to model kuch bhi generate kar sakta hai — gaadi, imarat, ya kuch aur. Subject-lock ke liye koi mechanism nahi: na subject extraction, na post-generation verification, na prompt reinforcement.

---

### GAP-3: Per-line scene mapping bilkul nahi hai

**Saboot (line numbers):**
- Line 668: `prompt = ensure_real_photo_prompt(prompt)` — pura prompt ek string hai.
- Line 711: `data = fn(prompt, seed=seed)` — pura prompt ek saath route ko jaata hai.
- Line 474-477, 500-501, 524, 546-547, 576-577: Har route mein pura prompt ek block mein bheja jaata hai.

**Kya hua:** Agar user multi-scene prompt de (e.g., `"Scene 1: ek ladki bagiche mein\nScene 2: wahi ladki samundar kinare"`), to koi splitting nahi hoti. Model ya to scenes merge kar deta hai, ya ek ignore kar deta hai. Per-line scene mapping ka koi code nahi hai — na split, na individual generation, na merge.

---

### GAP-4: Negative prompt (anti-cartoon-painting) kisi route mein nahi hai

**Saboot (line numbers):**
- Line 500-501: `payload = {"prompt": prompt, "steps": 8, "seed": seed, "width": w, "height": h}` — cloudflare fallback mein `negative_prompt` field nahi.
- Line 524: `{"model": "cogview-3-flash", "prompt": prompt, "size": f"{w}x{h}"}` — zhipu mein nahi.
- Line 546-547: `{"model": "stable-diffusion-xl-base-v10", "prompt": prompt, "n": 1, "size": "1024x1536"}` — ovh mein nahi.
- Line 576-577: `url = "https://image.pollinations.ai/prompt/" + quote + ...` — pollinations URL mein negative prompt parameter nahi.

**Kya hua:** `ensure_real_photo_prompt` positive keywords add karta hoga (jaise "photorealistic, 8k"), lekin negative prompt support kisi route mein nahi hai. Models like SDXL (ovh) aur FLUX cartoon/painting style mein generate kar sakte hain agar negative prompt na ho. "Cartoon, anime, illustration, painting, 3D render" jaise negative terms kisi bhi payload mein nahi hain.

---

### GAP-5: Post-generation semantic verification nahi hai

**Saboot (line numbers):**
- Line 712: `_check_image(data)` — sirf format aur size check.
- Line 713-714: `dw, dh = _ROUTE_DEFAULTS.get(name, (768, 1344)); _check_geometry(data, dw, dh)` — sirf dimensions/aspect ratio check.
- Line 748-750: `_replace_with_backup(out_path, data, backups)` — image seedha save ho jaati hai.

**Kya hua:** Generation ke baad koi check nahi ki image mein requested subject hai ya nahi. Na CLIP-based similarity, na caption comparison, na koi semantic verification. Agar model galat subject generate kare (e.g., cycle ki jagah gaadi), to bhi image save ho jaati hai aur user ko mil jaati hai. Ye hi owner ki main shikayat hai — "generated photo ka mangi gayi cheez se relation nahi tha."

---

### GAP-6: Visual quality assessment nahi hai

**Saboot (line numbers):**
- Line 225-231: `_check_image(data)` — sirf size aur format check.
- Line 421-457: `_check_geometry(data, w, h)` — sirf dimensions/aspect ratio check.
- Line 748: `_replace_with_backup(out_path, data, backups)` — image seedha save.

**Kya hua:** Koi blur detection nahi, koi artifact detection nahi, koi aesthetic scoring nahi. Ek blurry, noisy, ya distorted image bhi pass ho jaati hai agar uski dimensions sahi hon. "Quality bekaar" ki shikayat ka ye ek major reason hai.

---

### GAP-7: Character-consistency mechanism nahi hai

**Saboot (line numbers):**
- Line 648: `def generate(prompt, out_path, seed=42):` — har call independent hai.
- Line 711: `data = fn(prompt, seed=seed)` — seed pass hota hai, lekin koi reference image nahi, koi character descriptor persistence nahi.
- Line 732-744: Sidecar JSON mein `seed`, `model`, `route` save hota hai, lekin character identity ka koi field nahi.

**Kya hua:** Agar user same character ki multiple images chahta hai (e.g., "wahi ladki alag pose mein"), to koi mechanism nahi hai jo character ki appearance ko consistent rakhe. Har generation naye random appearance de sakti hai. Koi reference image support nahi, koi character embedding nahi, koi cross-generation consistency check nahi.

---

### GAP-8: Route-specific prompt adaptation nahi hai

**Saboot (line numbers):**
- Line 711: `data = fn(prompt, seed=seed)` — same prompt har route ko jaata hai.
- Line 460-514: cloudflare (FLUX) — FLUX ko detailed natural language prompt pasand hai.
- Line 517-538: zhipu (CogView) — CogView ko structured prompt chahiye.
- Line 541-568: ovh (SDXL) — SDXL ko comma-separated tags pasand hain.
- Line 571-605: pollinations (flux) — URL-encoded prompt.

**Kya hua:** Ek hi prompt string har model ko bheji jaati hai. FLUX ke liye optimized prompt SDXL par bekaar kaam kar sakta hai, aur SDXL ke liye optimized prompt FLUX par. Isse quality degrade hoti hai. Har route ke liye alag prompt transformation chahiye.

---

### GAP-9: Semantic failure par retry nahi hai

**Saboot (line numbers):**
- Line 579-605: pollinations ka retry logic sirf HTTP errors handle karta hai (`urllib.error.HTTPError`, line 595). Semantic failure (galat subject) par retry nahi.
- Line 751-752: `except Exception as exc: _rollback_backups(backups); errors.append(...)` — koi bhi exception par route skip, lekin semantic failure detect hi nahi hota.

**Kya hua:** Agar pehla route galat subject generate kare, to woh image save ho jaati hai. Koi retry nahi with different seed, enhanced prompt, ya different route. User ko galat image mil jaati hai.

---

### GAP-10: `ensure_real_photo_prompt` ka result validate nahi hota

**Saboot (line numbers):**
- Line 668: `prompt = ensure_real_photo_prompt(prompt)` — result `prompt` mein assign hota hai.
- Line 669: `_reject_control(prompt)` — sirf control characters check hote hain.
- Line 27: `validate_real_photo_prompt` imported hai lekin kabhi call nahi hota.

**Kya hua:** `ensure_real_photo_prompt` ke baad `validate_real_photo_prompt` call karke confirm nahi kiya jaata ki final prompt real-photo rules comply karta hai. Agar ensure function kuch miss kare, to cartoon-painting style prompt model tak pahunch jaata hai.

---

## 2) SUDHAAR KA PATCH-SKETCH

### Patch 2.1: GAP-1 aur GAP-10 fix — validation call add karo

`generate()` function mein, line 668 ke baad:

```python
# Line 668 ke baad insert karo:
    prompt = ensure_real_photo_prompt(prompt)
    # NEW: validate final prompt
    validate_real_photo_prompt(prompt)  # GAP-1/GAP-10 fix
    _reject_control(prompt)
```

### Patch 2.2: GAP-2 fix — subject extraction helper

`generate()` function se pehle naya helper function:

```python
def _extract_subject(prompt):
    """Primary subject noun phrase extract karo for subject-lock."""
    import re as _re
    # Style modifiers hatao
    cleaned = _re.sub(
        r'(?i)(photorealistic|realistic|photo|cinematic|8k|4k|'
        r'high quality|detailed|sharp focus|ultra|masterpiece|'
        r'professional|award-winning)',
        '', prompt
    )
    # 'of' ke baad ka part subject ho sakta hai
    of_match = _re.search(r'(?i)\bof\b\s+(.+)', cleaned)
    if of_match:
        candidate = of_match.group(1).strip()
        if len(candidate.split()) <= 8:
            return candidate
    # Nahi to pehle 4-6 words
    words = cleaned.strip().split()
    if not words:
        return prompt
    return ' '.join(words[:6])
```

### Patch 2.3: GAP-4 fix — negative prompt builder

```python
def _build_negative_prompt():
    """Standard anti-cartoon-painting negative prompt."""
    return (
        "cartoon, anime, illustration, painting, drawing, sketch, "
        "3D render, CGI, low poly, vector art, comic, manga, "
        "watercolor, oil painting, digital art, clipart, logo, "
        "text, watermark, signature, frame, border, blurry, "
        "low quality, deformed, distorted, ugly, bad anatomy"
    )
```

### Patch 2.4: GAP-3 fix — per-line scene splitting

```python
def _split_scenes(prompt):
    """Prompt ko lines/scenes mein split karo."""
    lines = [l.strip() for l in prompt.split('\n') if l.strip()]
    if len(lines) <= 1:
        return [prompt]
    # 'Scene N:' pattern detect karo
    import re as _re
    scene_pattern = _re.compile(r'(?i)^(scene\s*\d+\s*[:.\-]|scene\s*[:.\-])')
    scenes = []
    current = []
    for line in lines:
        if scene_pattern.match(line):
            if current:
                scenes.append(' '.join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        scenes.append(' '.join(current))
    return scenes or [prompt]
```

### Patch 2.5: GAP-5 fix — semantic verification

```python
def _verify_semantic_relevance(image_data, subject):
    """CLIP-based semantic check — image mein subject hai ya nahi."""
    try:
        from transformers import CLIPModel, CLIPProcessor
        import torch as _torch
        
        # Module-level cache
        global _clip_model, _clip_processor
        if '_clip_model' not in globals():
            _clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
            _clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
        
        import io as _io
        from PIL import Image as _PILImage
        
        image = _PILImage.open(_io.BytesIO(image_data)).convert("RGB")
        inputs = _clip_processor(
            text=[subject],
            images=image,
            return_tensors="pt",
            padding=True
        )
        with _torch.no_grad():
            outputs = _clip_model(**inputs)
            similarity = outputs.logits_per_image.item()
        
        # Threshold: 0.25 se kam = galat subject
        return similarity >= 0.25
    except ImportError:
        # CLIP available nahi to skip (fail-open)
        return True
    except Exception:
        return True
```

### Patch 2.6: GAP-6 fix — quality check

```python
def _check_visual_quality(image_data):
    """Blur/artifact detection — simple variance-based."""
    try:
        import io as _io
        from PIL import Image as _PILImage, ImageFilter as _PILFilter
        import numpy as _np
        
        image = _PILImage.open(_io.BytesIO(image_data)).convert("L")
        # Laplacian variance — low variance = blurry
        arr = _np.array(image, dtype=_np.float32)
        # Simple edge detection via numpy
        grad_x = _np.diff(arr, axis=1)
        grad_y = _np.diff(arr, axis=0)
        variance = float(_np.mean(grad_x**2) + _np.mean(grad_y**2))
        
        # Threshold: 20.0 se kam = bahut blurry
        return variance >= 20.0
    except Exception:
        return True  # fail-open
```

### Patch 2.7: GAP-7 fix — character-consistency seed derivation

```python
def _derive_character_seed(prompt, base_seed):
    """Character-consistent seed derive karo."""
    import hashlib as _hl
    # Prompt se character identifier nikaalo
    import re as _re
    char_match = _re.search(
        r'(?i)(?:character|person|woman|man|girl|boy|ladki|ladka|'
        r'aurat|aadmi)\s+([a-z]+)',
        prompt
    )
    if char_match:
        char_id = char_match.group(1).lower()
        h = _hl.sha256(char_id.encode('utf-8')).hexdigest()
        return int(h[:8], 16) % (2**31 - 1)
    return base_seed
```

### Patch 2.8: GAP-8 fix — route-specific prompt adaptation

```python
def _adapt_prompt_for_route(prompt, route_name):
    """Har route ke liye prompt format adjust karo."""
    if route_name == "ovh-sdxl":
        # SDXL: comma-separated tags better kaam karte hain
        import re as _re
        # Natural language ko tag-style mein convert karo
        tags = _re.sub(r'(?i)(\ba\b|\ban\b|\bthe\b)', '', prompt)
        tags = tags.replace(' ', ', ')
        return tags
    if route_name == "zhipu":
        # CogView: structured prompt better
        return f"Professional photograph: {prompt}"
    if route_name == "cloudflare":
        # FLUX: detailed natural language
        return f"{prompt}, photorealistic, 8k, sharp focus, natural lighting"
    if route_name == "pollinations":
        return prompt
    return prompt
```

### Patch 2.9: GAP-9 fix — semantic retry

`generate()` function ke route loop mein, line 711 ke baad:

```python
        try:
            # GAP-8 fix: route-specific prompt
            route_prompt = _adapt_prompt_for_route(prompt, name)
            
            # GAP-7 fix: character-consistent seed
            route_seed = _derive_character_seed(prompt, seed)
            
            data = fn(route_prompt, seed=route_seed)
            _check_image(data)
            dw, dh = _ROUTE_DEFAULTS.get(name, (768, 1344))
            _check_geometry(data, dw, dh)
            
            # GAP-5 fix: semantic verification
            subject = _extract_subject(prompt)
            if not _verify_semantic_relevance(data, subject):
                raise ValueError(f"{name}: semantic relevance check failed")
            
            # GAP-6 fix: quality check
            if not _check_visual_quality(data):
                raise ValueError(f"{name}: visual quality check failed")
            
            # ... baaki save logic same ...
```

### Patch 2.10: GAP-3 fix — scene-wise generation

`generate()` function mein, route loop se pehle:

```python
    # GAP-3 fix: per-line scene mapping
    scenes = _split_scenes(prompt)
    if len(scenes) > 1:
        # Har scene alag generate karo
        scene_images = []
        for scene_idx, scene in enumerate(scenes):
            scene_seed = (seed + scene_idx) % (2**31 - 1)
            scene_data = None
            for entry in route_entries:
                # ... same route logic, but scene prompt ke saath ...
                try:
                    name, fn = entry
                    route_prompt = _adapt_prompt_for_route(scene, name)
                    scene_data = fn(route_prompt, seed=scene_seed)
                    _check_image(scene_data)
                    dw, dh = _ROUTE_DEFAULTS.get(name, (768, 1344))
                    _check_geometry(scene_data, dw, dh)
                    subject = _extract_subject(scene)
                    if not _verify_semantic_relevance(scene_data, subject):
                        continue
                    if not _check_visual_quality(scene_data):
                        continue
                    break
                except Exception:
                    continue
            if scene_data is None:
                raise RuntimeError("all routes failed for scene")
            scene_images.append(scene_data)
        
        # Scenes ko vertically/stack karo ya alag save karo
        # Simple approach: pehla scene save karo, baaki sidecar mein
        data = scene_images[0]
        # ... save logic ...
```

---

## 3) TEST — apply lane chala sake

```python
# tests/test_semantic_gaps.py
"""GAP-1 se GAP-10 ke liye tests."""

import os
import sys
import tempfile
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline.gen_images import (
    generate,
    _extract_subject,
    _build_negative_prompt,
    _split_scenes,
    _verify_semantic_relevance,
    _check_visual_quality,
    _adapt_prompt_for_route,
    _derive_character_seed,
)


def test_gap1_validate_called():
    """GAP-1: validate_real_photo_prompt call hona chahiye."""
    from pipeline import gen_images
    with patch.object(gen_images, 'validate_real_photo_prompt') as mock_validate:
        with patch.object(gen_images, 'ensure_real_photo_prompt', return_value="test prompt"):
            with patch.object(gen_images, '_check_safe_path', return_value=True):
                with patch.object(gen_images, 'ROUTES', []):
                    with patch.object(gen_images, '_rollback_backups'):
                        try:
                            gen_images.generate("test prompt", "/tmp/test.png")
                        except Exception:
                            pass
                        mock_validate.assert_called_once()


def test_gap2_subject_extraction():
    """GAP-2: subject extraction sahi kaam kare."""
    assert _extract_subject("a red bicycle on a street") == "a red bicycle on a street"
    assert _extract_subject("portrait of a woman with blue eyes") == "a woman with blue eyes"
    assert _extract_subject("a cat sitting on a sofa") == "a cat sitting on a sofa"


def test_gap3_scene_split():
    """GAP-3: per-line scene splitting."""
    scenes = _split_scenes("Scene 1: a cat\nScene 2: a dog")
    assert len(scenes) == 2
    assert "cat" in scenes[0]
    assert "dog" in scenes[1]
    
    # Single line
    scenes = _split_scenes("a cat")
    assert len(scenes) == 1


def test_gap4_negative_prompt():
    """GAP-4: negative prompt mein anti-cartoon terms."""
    neg = _build_negative_prompt()
    assert "cartoon" in neg.lower()
    assert "anime" in neg.lower()
    assert "painting" in neg.lower()
    assert "3D render" in neg.lower()


def test_gap5_semantic_verification():
    """GAP-5: galat subject reject hona chahiye."""
    # Mock CLIP low similarity return kare
    with patch('pipeline.gen_images._verify_semantic_relevance', return_value=False):
        # generate() ko raise karna chahiye
        pass  # Integration test mein verify karo


def test_gap6_quality_check():
    """GAP-6: blurry image reject honi chahiye."""
    # Solid color image (blurry) — low variance
    import io
    from PIL import Image
    img = Image.new('RGB', (100, 100), color='gray')
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    assert not _check_visual_quality(buf.getvalue())
    
    # Noise image — high variance
    import numpy as np
    arr = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    img2 = Image.fromarray(arr)
    buf2 = io.BytesIO()
    img2.save(buf2, format='PNG')
    assert _check_visual_quality(buf2.getvalue())


def test_gap7_character_seed():
    """GAP-7: same character = same seed."""
    s1 = _derive_character_seed("a woman with red hair", 42)
    s2 = _derive_character_seed("a woman with red hair", 99)
    assert s1 == s2  # Same character, different base seed
    
    s3 = _derive_character_seed("a man with red hair", 42)
    assert s1 != s3  # Different character


def test_gap8_route_adaptation():
    """GAP-8: route-specific prompt adaptation."""
    prompt = "a red bicycle on a street"
    sdxl = _adapt_prompt_for_route(prompt, "ovh-sdxl")
    assert "bicycle" in sdxl
    assert "," in sdxl  # Tag-style
    
    flux = _adapt_prompt_for_route(prompt, "cloudflare")
    assert "photorealistic" in flux
    assert "8k" in flux


def test_gap9_semantic_retry():
    """GAP-9: semantic failure par retry."""
    # Integration test: pehla route galat subject de, doosra sahi
    # generate() ko doosre route ka result return karna chahiye
    pass


def test_gap10_validate_after_ensure():
    """GAP-10: ensure ke baad validate call."""
    from pipeline import gen_images
    with patch.object(gen_images, 'ensure_real_photo_prompt', return_value="test") as mock_ensure:
        with patch.object(gen_images, 'validate_real_photo_prompt') as mock_validate:
            with patch.object(gen_images, '_check_safe_path', return_value=True):
                with patch.object(gen_images, 'ROUTES', []):
                    with patch.object(gen_images, '_rollback_backups'):
                        try:
                            gen_images.generate("test", "/tmp/test.png")
                        except Exception:
                            pass
                        mock_ensure.assert_called_once()
                        mock_validate.assert_called_once()
```

**Run karne ka tarika:**
```bash
cd /path/to/project
python -m pytest tests/test_semantic_gaps.py -v
```

---

## 4) BEHAVIOUR JO OWNER KO BATANA HAI

1. **Abhi koi subject-lock nahi hai** — har route ko raw prompt jaata hai bina primary subject extract kiye. Isliye kabhi-kabhi galat subject generate ho jaata hai (owner ki main shikayat).

2. **Negative prompt support nahi hai** — kisi bhi route mein "cartoon, anime, painting, 3D render" jaise negative terms nahi bheje jaate. Isliye cartoon/painting style aa sakti hai.

3. **Post-generation koi semantic check nahi** — image generate hone ke baad check nahi hota ki usme requested subject hai ya nahi. Jo bhi image aayi, seedha save ho gayi.

4. **Quality check nahi hai** — blurry, noisy, ya distorted images bhi accept ho jaati hain agar unki dimensions sahi hon.

5. **Multi-scene prompts ek saath bheje jaate hain** — per-line scene mapping nahi hai. Agar user 2 scenes ka prompt de, to model unhe merge kar sakta hai ya ek ignore kar sakta hai.

6. **Character-consistency ka koi mechanism nahi** — same character ki multiple images generate karne par appearance alag-alag aati hai. Koi reference image support nahi, koi consistent seed derivation nahi.

7. **Har route ko same prompt jaata hai** — FLUX, CogView, SDXL, aur flux sabko ek hi format ka prompt milta hai. In models ke optimal prompt formats alag hain, isliye quality degrade hoti hai.

8. **Semantic failure par retry nahi hai** — agar pehla route galat subject generate kare, to woh image save ho jaati hai. Koi retry nahi with different seed ya enhanced prompt.

---

## 5) NOT VERIFIED

Ye draft **NOT VERIFIED** hai. Apply nahi hua hai. Patch-sketch conceptual hain — implementation aur testing zaroori hai. Neeche diye gaye points verify karne hain:

- `validate_real_photo_prompt` ka actual behaviour `real_photo_rules.py` mein check karna hai.
- `_verify_semantic_relevance` mein CLIP model ka load time aur memory impact verify karna hai.
- `_check_visual_quality` ka threshold (20.0) real images par tune karna hai.
- `_split_scenes` ka scene pattern detection edge cases (e.g., "Scene 10:", "SCENE -") ke liye test karna hai.
- `_derive_character_seed` ka regex character detection ke liye test karna hai.
- Har route ke API response format mein negative prompt support hai ya nahi confirm karna hai (e.g., zhipu ka API `negative_prompt` accept karta hai ya nahi).
- `_adapt_prompt_for_route` ka SDXL tag conversion quality par effect measure karna hai.

**Posting status:** `POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17`. Final OK bina kuch post nahi hoga.

**Secret values:** Koi secret value is draft mein nahi hai, na likhi gayi hai, na maangi gayi hai. Phone/laptop par storage nahi hua.

**FrameWala final naam hai** — is draft mein FrameWala ka naam use hua hai.

---

*Draft end. Apply nahi hua. NOT VERIFIED.*
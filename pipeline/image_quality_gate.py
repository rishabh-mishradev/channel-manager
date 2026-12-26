"""Image quality gate — free, PIL/numpy, AND-logic (27 Dec 2026).

Jad: real_photo_rules sirf flat-colour cartoon pakadta tha. Dhundhli,
kaali/safed jali, ya bilkul khaali photo gate paar karke reel mein
jaati thi — third-quality image ka ek kaaran yahi tha.

Mercury jaanch (26 Dec raat) ka niyam: ek metric akela reject nahi
karega (bokeh portrait blur mein, high-key photo exposure mein jhootha
reject degi). Hard reject sirf tab jab kai metric ek saath fail hon
ya photo vyavhaarik roop se khaali ho. Borderline par soft flag —
sidecar mein record, quota jala kar regenerate nahi. Hard fail par
caller ek regenerate badle seed se karta hai, phir agla route.
"""
import io
import math

# Conservative seemayein: asal photo inke paas bhi nahi aati.
_HARD_CLIP_FRACTION = 0.92     # 92% pixel kaale ya safed = khaali/jali
_HARD_STD = 4.0                # lagbhag ek-rang
_HARD_BLUR_VAR = 3.0           # Laplacian variance, bahut dhundhla
_SOFT_BLUR_VAR = 25.0
_SOFT_STD = 18.0
_SOFT_CLIP_FRACTION = 0.55


def assess_image(data):
    """Image bytes -> {verdict: ok|soft|hard, reasons, metrics}.

    Decode fail = hard (kharab file reel mein kabhi nahi).
    """
    if isinstance(data, bool) or not isinstance(
            data, (bytes, bytearray)) or not data:
        return {"verdict": "hard", "reasons": ["image bytes khaali"],
                "metrics": {}}
    try:
        import numpy as np
        from PIL import Image
        with Image.open(io.BytesIO(bytes(data))) as im:
            im.load()
            gray = np.asarray(
                im.convert("L").resize((270, 480)), dtype=float)
    except Exception:
        return {"verdict": "hard", "reasons": ["image decode fail"],
                "metrics": {}}
    if gray.size == 0 or not np.all(np.isfinite(gray)):
        return {"verdict": "hard", "reasons": ["image pixels gadbad"],
                "metrics": {}}
    mean = float(gray.mean())
    std = float(gray.std())
    clip_dark = float((gray <= 8).mean())
    clip_bright = float((gray >= 247).mean())
    clip = clip_dark + clip_bright
    # Laplacian variance (blur naap): padosi farak ka doosra derivative.
    lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1]
           + gray[1:-1, :-2] + gray[1:-1, 2:])
    blur_var = float(lap.var()) if lap.size else 0.0
    detail = float((np.abs(np.diff(gray, axis=1)).mean()
                    + np.abs(np.diff(gray, axis=0)).mean()) / 2)
    metrics = {
        "mean": round(mean, 2), "std": round(std, 2),
        "clip_fraction": round(clip, 4),
        "clip_dark": round(clip_dark, 4),
        "clip_bright": round(clip_bright, 4),
        "blur_variance": round(blur_var, 2),
        "detail": round(detail, 3),
    }
    hard_reasons = []
    # AND-logic: khaali/jali photo hi hard reject hogi.
    if clip >= _HARD_CLIP_FRACTION and std < 25.0:
        hard_reasons.append(
            f"photo khaali/jali hai (clip {clip:.2f}, std {std:.1f})")
    if std < _HARD_STD and blur_var < _HARD_BLUR_VAR:
        hard_reasons.append(
            f"photo ek-rang/dhundhli hai (std {std:.1f}, "
            f"blur-var {blur_var:.1f})")
    # AND-logic (Mercury review): raat wala scene mean kam par std
    # asal hota hai — akela mean hard reject nahi karega.
    if (mean < 6.0 or mean > 249.0) and std < 12.0:
        hard_reasons.append(f"photo lagbhag {'kaali' if mean < 6 else 'safed'} hai (mean {mean:.1f}, std {std:.1f})")
    if hard_reasons:
        return {"verdict": "hard", "reasons": hard_reasons,
                "metrics": metrics}
    soft_reasons = []
    if blur_var < _SOFT_BLUR_VAR and std < _SOFT_STD:
        soft_reasons.append(
            f"photo naram/dhundhli lagti hai (blur-var {blur_var:.1f})")
    if clip >= _SOFT_CLIP_FRACTION:
        soft_reasons.append(
            f"photo mein jala/kala hissa zyada hai (clip {clip:.2f})")
    if soft_reasons:
        return {"verdict": "soft", "reasons": soft_reasons,
                "metrics": metrics}
    return {"verdict": "ok", "reasons": [], "metrics": metrics}

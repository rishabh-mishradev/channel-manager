"""#22 Visual pacing / anti-repetition naap — 'lagta hai dheema hai' nahi,
number se faisla.

Shot list [{start,end,visual,words}] par naap:
- cuts/10s, avg shot, sabse lamba static hold
- pehle 3 second mein visual badla ya nahi (hook pakad)
- ek hi visual/hash kitni baar, lagataar do shot kitne milte-julte
- caption shabdon ki raftaar (shabd/second)
Tasveeron ke liye average-hash similarity (Pillow) — wahi photo
baar-baar wali galti pakadne ke liye.
"""
import hashlib
import math
import os
import re
from PIL import Image

_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}
_MAX_FILE_BYTES = 50 * 1024 * 1024
_MAX_PIXELS = 40_000_000
_VISUAL_SAFE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _path_str(p):
    if not isinstance(p, (str, os.PathLike)):
        raise ValueError("rasta galat hai")
    s = os.fspath(p)
    if not s:
        raise ValueError("rasta khaali nahi ho sakta")
    return s


def average_hash(image_path, size=8):
    """Image ka average hash (uint bits)."""
    if isinstance(size, bool) or not isinstance(size, int) or not (2 <= size <= 64):
        raise ValueError("size integer 2..64 hona chahiye")
    s = _path_str(image_path)
    if os.path.islink(s):
        raise ValueError("image symlink nahi ho sakti")
    if not os.path.isfile(s):
        raise ValueError("image file exist nahi karti")
    if os.path.getsize(s) > _MAX_FILE_BYTES:
        raise ValueError("image size 50MB se zyada hai")

    img = None
    try:
        try:
            img = Image.open(s)
            if img.format not in _ALLOWED_FORMATS:
                raise ValueError("image format supported nahi hai")
            w, h = img.size
            if w * h > _MAX_PIXELS:
                raise ValueError("image pixels zyada hain")
            img.seek(0)
            img = img.convert("L").resize((size, size))
            px = list(img.getdata())
            avg = sum(px) / len(px)
            bits = 0
            for p in px:
                bits = (bits << 1) | (1 if p >= avg else 0)
            return bits
        except ValueError:
            raise
        except Exception:
            raise ValueError("image read/process nahi hui") from None
    finally:
        if img is not None:
            img.close()


def hash_similarity(a, b, size=8):
    """1.0 = bilkul ek jaisi, 0 = poori alag."""
    if isinstance(size, bool) or not isinstance(size, int) or not (2 <= size <= 64):
        raise ValueError("size integer 2..64 hona chahiye")
    max_val = 1 << (size * size)
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, int) or not isinstance(b, int):
        raise ValueError("hash integers hone chahiye")
    if not (0 <= a < max_val and 0 <= b < max_val):
        raise ValueError("hash range se bahar hai")
    diff = bin(a ^ b).count("1")
    return 1 - diff / (size * size)


def analyze_pacing(shots, duration=None):
    """shots: [{start,end,visual,words?}] -> score 0-100 + warnings."""
    if not isinstance(shots, (list, tuple)):
        raise ValueError("shots list/tuple hona chahiye")
    if len(shots) == 0:
        return {"ok": False, "score": 0, "warnings": ["shot list khaali hai"]}
    if len(shots) > 10000:
        raise ValueError("shots 10000 se zyada nahi ho sakte")

    for s in shots:
        if not isinstance(s, dict):
            raise ValueError("har shot dict hona chahiye")
        if "start" not in s or "end" not in s:
            raise ValueError("shot mein start/end zaroori hai")
        start, end = s["start"], s["end"]
        if not _is_finite_number(start) or not _is_finite_number(end):
            raise ValueError("start/end finite numbers hone chahiye")
        if start < 0:
            raise ValueError("start negative nahi ho sakta")
        if end <= start:
            raise ValueError("end start se bada hona chahiye")
        if end > 86400:
            raise ValueError("end 86400 se bada nahi ho sakta")
        if "words" in s:
            w = s["words"]
            if isinstance(w, bool) or not isinstance(w, int) or not (0 <= w <= 100000):
                raise ValueError("words integer 0..100000 hona chahiye")
        if "visual" in s:
            v = s["visual"]
            if not isinstance(v, str):
                raise ValueError("visual string hona chahiye")
            if len(v) > 200 or any(ord(c) < 32 for c in v):
                raise ValueError("visual string galat hai")

    sorted_shots = sorted(shots, key=lambda s: s["start"])
    for i in range(1, len(sorted_shots)):
        if sorted_shots[i]["start"] < sorted_shots[i - 1]["end"]:
            raise ValueError("shots overlap nahi kar sakte")

    max_end = max(s["end"] for s in sorted_shots)
    if duration is not None:
        if not _is_finite_number(duration) or duration <= 0:
            raise ValueError("duration positive finite number hona chahiye")
        if duration < max_end:
            raise ValueError("duration max end se kam nahi ho sakta")
        if duration > 86400:
            raise ValueError("duration 86400 se bada nahi ho sakta")
        dur = duration
    else:
        dur = max_end

    lengths = [max(0.0, s["end"] - s["start"]) for s in sorted_shots]
    cuts_per_10s = (len(sorted_shots) - 1) / dur * 10 if dur else 0
    max_hold = max(lengths)
    hook_change = any(s["start"] <= 3 < s["end"] or (0 < s["start"] <= 3)
                      for s in sorted_shots[1:]) or len(sorted_shots) > 1 and sorted_shots[1]["start"] <= 3
    visuals = [str(s.get("visual", "")) for s in sorted_shots]

    raw_counts = {}
    for v in visuals:
        if v:
            raw_counts[v] = raw_counts.get(v, 0) + 1
    repeats = {}
    for v, cnt in raw_counts.items():
        if cnt > 1:
            key = hashlib.sha256(v.encode()).hexdigest()[:12]
            repeats[key] = cnt

    consecutive_same = sum(1 for a, b in zip(visuals, visuals[1:]) if a and a == b)
    words = sum(s.get("words", 0) for s in sorted_shots)
    wps = words / dur if dur else 0
    warnings, score = [], 100

    if max_hold > 6:
        warnings.append(f"ek shot {max_hold:.1f}s ruka hai (>6s) — cut/zoom badlo")
        score -= 20
    if cuts_per_10s < 1.5 and dur > 15:
        warnings.append(f"pacing dheema: {cuts_per_10s:.1f} cut/10s (target >=1.5)")
        score -= 15
    if not hook_change:
        warnings.append("pehle 3 second mein visual nahi badla — hook kamzor")
        score -= 20
    if repeats:
        warnings.append(f"wahi visual repeat: {len(repeats)} visual — naya andaaz lao")
        score -= 15 * len(repeats)
    if consecutive_same:
        warnings.append(f"{consecutive_same} baar lagataar ek hi visual")
        score -= 10 * consecutive_same
    if wps > 3.2:
        warnings.append(f"caption tez: {wps:.1f} shabd/s — padhna mushkil")
        score -= 10
    if 0 < wps < 1.2 and dur > 15:
        warnings.append(f"caption dheema: {wps:.1f} shabd/s")
        score -= 5

    score = max(0, score)
    return {"ok": score >= 70 and not repeats, "score": score,
            "duration": dur, "shots": len(sorted_shots),
            "cuts_per_10s": round(cuts_per_10s, 2),
            "avg_shot_s": round(sum(lengths) / len(lengths), 2),
            "max_hold_s": round(max_hold, 2), "hook_change_3s": bool(hook_change),
            "repeated_visuals": repeats, "consecutive_same": consecutive_same,
            "words_per_s": round(wps, 2), "warnings": warnings}


def check_image_repetition(image_paths, threshold=0.92):
    """Tasveer jodiyon mein zyada milti-julti (wahi photo) pakdo."""
    if not isinstance(image_paths, (list, tuple)):
        raise ValueError("image_paths list/tuple hona chahiye")
    if len(image_paths) > 500:
        raise ValueError("image_paths 500 se zyada nahi ho sakte")
    if isinstance(threshold, bool) or not _is_finite_number(threshold) or not (0 <= threshold <= 1):
        raise ValueError("threshold finite number 0..1 hona chahiye")

    hashes = [(p, average_hash(p)) for p in image_paths]
    pairs = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            sim = hash_similarity(hashes[i][1], hashes[j][1])
            if sim >= threshold:
                pairs.append({"a": hashes[i][0], "b": hashes[j][0],
                              "similarity": round(sim, 3)})
    return {"ok": not pairs, "near_duplicates": pairs}


def caption_qa(words, duration, expected_text=None):
    """Caption word timing QA (WP6).

    words: [{word,start,end}] (word/text key dono chalega).
    duration: video/audio seconds. expected_text mile toh shabd
    multiset milan >=0.8 lazmi. Sparse caption fail NAHI; tez
    >3.2 shabd/second, overlap, video-bahar samay fail hai.
    Wapas {ok, problems, words, words_per_second, match_ratio}.
    """
    from collections import Counter
    problems = []
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) \
            or not math.isfinite(duration) or duration <= 0:
        return {"ok": False, "problems": ["duration galat hai"],
                "words": 0, "words_per_second": 0.0, "match_ratio": None}
    if not isinstance(words, (list, tuple)) or not words:
        return {"ok": False, "problems": ["caption shabd khaali hain"],
                "words": 0, "words_per_second": 0.0, "match_ratio": None}
    if len(words) > 20000:
        return {"ok": False, "problems": ["caption shabd bahut zyada"],
                "words": len(words), "words_per_second": 0.0,
                "match_ratio": None}
    prev_end = None
    texts = []
    for i, w in enumerate(words):
        if not isinstance(w, dict):
            problems.append(f"word {i}: dict nahi hai")
            continue
        text = w.get("word", w.get("text"))
        if not isinstance(text, str) or not text.strip():
            problems.append(f"word {i}: text khaali hai")
            text = ""
        texts.append(text.strip().lower())
        start, end = w.get("start"), w.get("end")
        if not _is_finite_number(start) or not _is_finite_number(end):
            problems.append(f"word {i}: start/end number nahi hai")
            continue
        if start < 0 or end <= start:
            problems.append(f"word {i}: samay ulta hai")
        if end > duration + 0.05:
            problems.append(f"word {i}: video duration se bahar hai")
        if prev_end is not None and start < prev_end - 1e-9:
            problems.append(f"word {i}: pichhle shabd se overlap hai")
        prev_end = max(prev_end or 0.0, float(end))
    wps = len(words) / float(duration)
    if wps > 3.2:
        problems.append(f"caption bahut tez hai ({wps:.2f} shabd/second)")
    match_ratio = None
    if expected_text is not None:
        if not isinstance(expected_text, str) or not expected_text.strip():
            problems.append("expected_text khaali hai")
            match_ratio = 0.0
        else:
            expected = [t.strip(".,!?;:|()[]{}\"'").lower()
                        for t in expected_text.split()]
            expected = [t for t in expected if t]
            got = [t.strip(".,!?;:|()[]{}\"'") for t in texts if t]
            if not expected:
                problems.append("expected_text mein shabd nahi hain")
                match_ratio = 0.0
            else:
                common = sum((Counter(expected) & Counter(got)).values())
                match_ratio = common / len(expected)
                if match_ratio < 0.8:
                    problems.append(
                        f"caption shabd-milan kam hai ({match_ratio:.2f} < 0.80)")
    return {"ok": not problems, "problems": problems,
            "words": len(words), "words_per_second": round(wps, 3),
            "match_ratio": match_ratio}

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
import difflib
from collections import Counter
from PIL import Image, ImageOps

_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}
_MAX_FILE_BYTES = 50 * 1024 * 1024
_MAX_PIXELS = 40_000_000
_VISUAL_SAFE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

# Zero-width characters to strip from visual/word tokens
_ZERO_WIDTH_CHARS = set(chr(c) for c in range(0x200B, 0x200D + 1))
_ZERO_WIDTH_CHARS.add("\uFEFF")
_ZERO_WIDTH_CHARS.add("\u2060")
_ZERO_WIDTH_CHARS.add("\u00AD")

# Bidi control characters (reject)
_BIDI_CONTROL_CHARS = set(
    "\u200E\u200F\u202A\u202B\u202C\u202D\u202E\u2066\u2067\u2068\u2069\u061C"
)

# Secret patterns for redaction
_SECRET_RE = re.compile(
    r"(ghp_[A-Za-z0-9]+|gsk_[A-Za-z0-9]+|AIza[A-Za-z0-9_-]+|"
    r"api_key\s*[:=]\s*[A-Za-z0-9_-]+)",
    re.I,
)


def _is_finite_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _path_str(p):
    if not isinstance(p, (str, os.PathLike)):
        raise ValueError("rasta galat hai")
    s = os.fspath(p)
    if not s:
        raise ValueError("rasta khaali nahi ho sakta")
    return s


def _redact_secrets(s):
    """Replace known secret patterns with [REDACTED]."""
    return _SECRET_RE.sub("[REDACTED]", s)


def _validate_text_token(text):
    """Return list of problems for a text token (visual or word).

    Rejects bidi controls, lone surrogates, and zero-width characters
    except ZWJ/ZWNJ properly used between Devanagari letters
    (conjuncts) — safe_zones ke naam-niyam se ek jaisa.
    """
    problems = []
    for i, ch in enumerate(text):
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            problems.append("lone surrogate")
            break
        if ch in _BIDI_CONTROL_CHARS:
            problems.append("bidi control character")
            break
        if ch in ("\u200C", "\u200D"):
            prev = text[i - 1] if i > 0 else ""
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if not (prev and nxt and "\u0900" <= prev <= "\u097F"
                    and "\u0900" <= nxt <= "\u097F"):
                problems.append("ZWJ/ZWNJ galat jagah")
                break
        elif ch in _ZERO_WIDTH_CHARS:
            problems.append("zero-width character")
            break
    return problems


def _canonical_visual(v):
    """Canonical visual: strip, casefold, collapse spaces, remove zero-width."""
    if not isinstance(v, str):
        return ""
    v = ''.join(ch for ch in v if ch not in _ZERO_WIDTH_CHARS)
    v = v.strip().casefold()
    v = re.sub(r'\s+', ' ', v)
    return v


def average_hash(image_path, size=8):
    """Image ka average hash (uint bits).

    Hash format: size>=4 ke liye pehle size*size-16 bits pixel >= avg se,
    last 16 bits mean bucket (bucket<<8|bucket). Chhote size (2/3) purana
    tareeka. EXIF orientation apply hota hai.
    """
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
            # Apply EXIF orientation
            img = ImageOps.exif_transpose(img)
            img = img.convert("L").resize((size, size))
            px = list(img.getdata())
            avg = sum(px) / len(px)

            if size >= 4:
                # Reserve last 16 bits for mean bucket (repeated twice)
                pixel_bits = size * size - 16
                bits = 0
                for p in px[:pixel_bits]:
                    bits = (bits << 1) | (1 if p >= avg else 0)
                mean_bucket = int(avg) & 0xFF
                bits = (bits << 16) | (mean_bucket << 8) | mean_bucket
            elif size * size >= 8:
                # size == 3: old 8-bit mean bucket
                pixel_bits = size * size - 8
                bits = 0
                for p in px[:pixel_bits]:
                    bits = (bits << 1) | (1 if p >= avg else 0)
                mean_bucket = int(avg) & 0xFF
                bits = (bits << 8) | mean_bucket
            else:
                # size == 2: no mean bucket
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

    missing_visual = []
    for idx, s in enumerate(shots):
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
        if "visual" not in s:
            missing_visual.append(idx)
        else:
            v = s["visual"]
            if not isinstance(v, str):
                raise ValueError("visual string hona chahiye")
            if len(v) > 200 or any(ord(c) < 32 for c in v):
                raise ValueError("visual string galat hai")
            # Reject bidi, zero-width (except valid ZWJ/ZWNJ), lone surrogates
            if _validate_text_token(v):
                raise ValueError("visual string mein galat characters hain")
            # Empty after canonicalization (zero-width/whitespace only)
            if _canonical_visual(v) == "":
                missing_visual.append(idx)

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
    # Canonical visuals for repeat/consecutive detection
    canon_visuals = [_canonical_visual(v) for v in visuals]

    raw_counts = {}
    for v in canon_visuals:
        if v:
            raw_counts[v] = raw_counts.get(v, 0) + 1
    repeats = {}
    for v, cnt in raw_counts.items():
        if cnt > 1:
            key = hashlib.sha256(v.encode()).hexdigest()[:12]
            repeats[key] = cnt

    consecutive_same = sum(1 for a, b in zip(canon_visuals, canon_visuals[1:]) if a and a == b)
    words = sum(s.get("words", 0) for s in sorted_shots)
    wps = words / dur if dur else 0
    warnings, score = [], 100

    # Timeline gaps
    gaps = []
    if sorted_shots:
        gaps.append(sorted_shots[0]["start"])  # leading gap
    for i in range(1, len(sorted_shots)):
        gaps.append(sorted_shots[i]["start"] - sorted_shots[i - 1]["end"])
    gaps.append(dur - max_end)  # trailing gap
    max_gap = max(gaps) if gaps else 0.0
    if max_gap > 1.0:
        warnings.append(f"timeline gap {max_gap:.1f}s hai (>1s) — continuity check karo")
        score -= 10
        if max_gap > 3.0:
            # ok will be False due to this
            pass

    # Missing words on long shots
    for s in sorted_shots:
        shot_len = s["end"] - s["start"]
        if shot_len > 4 and s.get("words", 0) == 0:
            warnings.append("caption gayab: ek shot 4s se lamba hai bina words ke")
            score -= 10
            break

    # Entire video without captions when duration > 3s
    if words == 0 and dur > 3:
        warnings.append("puri video mein caption shabd nahi hain")
        score -= 20

    # Missing visual on any shot — har shot par asal visual lazmi
    if missing_visual:
        idxs = ", ".join(str(i) for i in missing_visual)
        warnings.append(f"visual khaali hai: shot {idxs}")
        score -= 20 * len(missing_visual)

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
    # ok logic: score>=70, no repeats, no gap>3s, hook_change mandatory,
    # no missing visual, and captions present if duration>3s
    ok = (score >= 70 and not repeats and max_gap <= 3.0 and hook_change
          and not missing_visual and not (words == 0 and dur > 3))
    return {"ok": ok, "score": score,
            "duration": dur, "shots": len(sorted_shots),
            "cuts_per_10s": round(cuts_per_10s, 2),
            "avg_shot_s": round(sum(lengths) / len(lengths), 2),
            "max_hold_s": round(max_hold, 2), "hook_change_3s": bool(hook_change),
            "repeated_visuals": repeats, "consecutive_same": consecutive_same,
            "words_per_s": round(wps, 2), "warnings": warnings,
            "gaps_s": round(max_gap, 2),
            "coverage_ratio": round(sum(lengths) / dur, 3) if dur else 0.0}


def check_image_repetition(image_paths, threshold=0.92):
    """Tasveer jodiyon mein zyada milti-julta (wahi photo) pakdo."""
    if not isinstance(image_paths, (list, tuple)):
        raise ValueError("image_paths list/tuple hona chahiye")
    if len(image_paths) > 500:
        raise ValueError("image_paths 500 se zyada nahi ho sakte")
    if isinstance(threshold, bool) or not _is_finite_number(threshold) or not (0 <= threshold <= 1):
        raise ValueError("threshold finite number 0..1 hona chahiye")

    # Dedupe identical resolved paths
    unique_paths = []
    seen = set()
    for p in image_paths:
        resolved = os.path.abspath(_path_str(p))
        if resolved not in seen:
            seen.add(resolved)
            unique_paths.append(p)

    hashes = [(p, average_hash(p)) for p in unique_paths]
    pairs = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            sim = hash_similarity(hashes[i][1], hashes[j][1])
            if sim >= threshold:
                pairs.append({"a": hashes[i][0], "b": hashes[j][0],
                              "similarity": round(sim, 3)})
    return {"ok": not pairs, "near_duplicates": pairs}


def _normalize_token(t):
    """Strip punctuation (incl danda), zero-width, lower."""
    t = ''.join(ch for ch in t if ch not in _ZERO_WIDTH_CHARS)
    t = t.strip().lower()
    t = t.strip(".,!?;:|()[]{}\"'।॥。")
    return t


def caption_qa(words, duration, expected_text=None):
    """Caption word timing QA (WP6).

    words: [{word,start,end}] (word/text key dono chalega).
    duration: video/audio seconds. expected_text mile toh shabd
    sequence milan >=0.8 lazmi. Sparse caption fail NAHI; tez
    >3.2 shabd/second, overlap, video-bahar samay fail hai.
    Wapas {ok, problems, words, words_per_second, match_ratio}.
    """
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
    if expected_text is not None and (not isinstance(expected_text, str) or len(expected_text) > 20000):
        problems.append("expected_text length 20000 se zyada hai")
        expected_text = None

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
        if len(text) > 200:
            problems.append(f"word {i}: text length 200 se zyada hai")
            text = text[:200]
        # Validate text for bidi/zero-width/surrogate (naam echo nahi)
        text_probs = _validate_text_token(text)
        if text_probs:
            problems.append(_redact_secrets(f"word {i}: {text_probs[0]}"))
        texts.append(_normalize_token(text))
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
        # Single word duration > 4s
        if end - start > 4.0:
            problems.append(f"word {i}: ek shabd 4s se lamba hai")
        # Single word duration too short (< 0.08s)
        if end - start < 0.08:
            problems.append(f"word {i}: duration bahut chhoti hai (<0.08s)")
        prev_end = max(prev_end or 0.0, float(end))
    wps = len(words) / float(duration)
    if wps > 3.2:
        problems.append(f"caption bahut tez hai ({wps:.2f} shabd/second)")
    match_ratio = None
    if expected_text is not None:
        if not expected_text.strip():
            problems.append("expected_text khaali hai")
            match_ratio = 0.0
        else:
            expected_tokens = [_normalize_token(t) for t in expected_text.split()]
            expected_tokens = [t for t in expected_tokens if t]
            got_tokens = [t for t in texts if t]
            if not expected_tokens:
                problems.append("expected_text mein shabd nahi hain")
                match_ratio = 0.0
            else:
                matcher = difflib.SequenceMatcher(None, expected_tokens, got_tokens)
                match_ratio = matcher.ratio()
                if match_ratio < 0.8:
                    problems.append(
                        f"caption shabd-milan kam hai ({match_ratio:.2f} < 0.80)")
    return {"ok": not problems, "problems": problems,
            "words": len(words), "words_per_second": round(wps, 3),
            "match_ratio": match_ratio}

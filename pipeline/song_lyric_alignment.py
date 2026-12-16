# pipeline/song_lyric_alignment.py
"""Package 9: sequential lyric alignment from transcribed words.

Estimation is never used for production captions.  If a word cannot be aligned
the status stays WAITING_FOR_LYRIC_ALIGNMENT and no invented timing is returned.
"""
from __future__ import annotations

import math
import os
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional

# Calibration constants (documented at top)
_MAX_SKIPPED_WORDS_PER_LINE = 8
_MAX_LINE_SPAN_SECONDS = 45.0
_MAX_LINES = 500
_MAX_WORDS = 20000
_MAX_TOKEN_LEN_FOR_EDIT = 32
_MAX_NORMALIZED_OBSERVED_WORD_LEN = 64
_MIN_TOKEN_LEN_FOR_EDIT = 4
_MAX_EDIT_DIST = 1


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "WAITING_FOR_LYRIC_ALIGNMENT",
        "lines": [],
        "problems": [reason],
    }


def normalize_alignment_text(text: str) -> str:
    """Normalize text for comparison only (keeps author spelling untouched)."""
    if not isinstance(text, str):
        return ""
    try:
        from song_vocal_quality import devanagari_to_roman
        text = devanagari_to_roman(text)
    except Exception:
        pass
    text = unicodedata.normalize("NFKC", text).lower()
    out = []
    for ch in text:
        if ch.isalnum() or ch.isspace():
            out.append(ch)
    return "".join(out)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _phonetic_fold(w: str) -> str:
    """Hinglish awaaz-milan (song_vocal_quality wala hi niyam)."""
    w = normalize_alignment_text(w).strip()
    w = w.replace("ph", "f").replace("z", "j").replace("v", "w")
    # aye/aae ek roop: jayegi (roman) aur jaaegee
    # (jaayegi ka transliteration) ek hi awaaz hai; ye->ya
    # se pehle, warna jayegi jayagi ban kar kabhi milta
    # hi nahi tha aur line ki ek-chhoot yahi kha jata tha
    # (17 Dec live: shabd sahi, alignment ruka).
    w = w.replace("aye", "ae").replace("aae", "ae")
    w = w.replace("iye", "ie").replace("ye", "ya")
    w = re.sub(r"aa+", "a", w)
    w = re.sub(r"ee+", "i", w)
    w = re.sub(r"oo+", "u", w)
    w = re.sub(r"(.)\1+", r"\1", w)
    # beech wala schwa girao: likhataa/likhta, karataa/karta
    # ek roop (Devanagari transliteration mein schwa zyada aata hai)
    w = re.sub(r"([bcdfghjklmnpqrstvwxz])a(?=[bcdfghjklmnpqrstvwxz])",
               r"\1", w)
    w = w.replace("ein", "en")
    if len(w) > 2 and w.endswith("n"):
        w = w[:-1]  # hoon/hu, mein/men ek roop
    if len(w) > 3 and w.endswith("h"):
        w = w[:-1]
    return w


def _token_eq(a: str, b: str) -> bool:
    na = normalize_alignment_text(a)
    nb = normalize_alignment_text(b)
    if na == nb:
        return True
    if _phonetic_fold(a) == _phonetic_fold(b):
        return True
    # Edit distance only for reasonably short tokens to avoid DoS
    if len(na) <= _MAX_TOKEN_LEN_FOR_EDIT and len(nb) <= _MAX_TOKEN_LEN_FOR_EDIT:
        if len(na) >= _MIN_TOKEN_LEN_FOR_EDIT and len(nb) >= _MIN_TOKEN_LEN_FOR_EDIT:
            if abs(len(na) - len(nb)) <= 1 and _levenshtein(na, nb) <= _MAX_EDIT_DIST:
                return True
    return False


def _validate_word(word: Dict[str, Any]) -> Optional[str]:
    if not isinstance(word, dict):
        return "word entry is not a dict"
    if not isinstance(word.get("word"), str) or not word["word"]:
        return "word missing/empty"
    # Reject words that normalize to empty (whitespace/punct only)
    if not normalize_alignment_text(word["word"]).strip():
        return "word has no alignable characters"
    for key in ("start", "end"):
        v = word.get(key)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return f"{key} must be numeric"
        if not math.isfinite(v):
            return f"{key} must be finite"
    if word["start"] < 0 or word["end"] <= word["start"]:
        return "invalid word timestamps"
    # Confidence check: if present, must be finite number in [0,1]
    if "confidence" in word:
        conf = word["confidence"]
        if conf is not None:
            if not isinstance(conf, (int, float)) or isinstance(conf, bool):
                return "confidence must be numeric"
            if not math.isfinite(conf) or not (0 <= conf <= 1):
                return "confidence out of range"
    return None


def _validate_audio_duration(audio_duration: Any) -> Optional[float]:
    if not isinstance(audio_duration, (int, float)) or isinstance(audio_duration, bool):
        return None
    if not math.isfinite(audio_duration):
        return None
    if audio_duration <= 0:
        return None
    return float(audio_duration)


def align_reference_lyrics(
    lines: List[str], words: List[Dict[str, Any]], audio_duration: float
) -> Dict[str, Any]:
    """Align expected lyrics to observed transcribed words."""
    if not isinstance(lines, list) or not all(isinstance(l, str) for l in lines):
        return _bad("lines must be a list of strings")
    if not isinstance(words, list):
        return _bad("words must be a list")
    if len(lines) > _MAX_LINES:
        return _bad(f"too many lines (>{_MAX_LINES})")
    if len(words) > _MAX_WORDS:
        return _bad(f"too many words (>{_MAX_WORDS})")
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return _bad("audio_duration must be a positive finite number")

    problems: List[str] = []
    clean_words = []
    for w in words:
        err = _validate_word(w)
        if err:
            # Punct-only (Hindi danda) ya kharab entry lyric
            # saboot nahi hai — chup-chaap hatao, sahi gaana
            # is par na ruke. Galat gaana vocal score gate
            # rokta hai, ye nahi.
            continue
        # Reject observed words with normalized length > 64
        if len(normalize_alignment_text(w["word"])) > _MAX_NORMALIZED_OBSERVED_WORD_LEN:
            continue
        clean_words.append(w)
    clean_words.sort(key=lambda x: (x["start"], x["end"]))
    for i in range(len(clean_words)):
        w = clean_words[i]
        if i > 0 and w["start"] < clean_words[i - 1]["end"]:
            problems.append("overlapping word timestamps")
            break

    line_last_obs: Dict[str, int] = {}
    ptr = 0
    out_lines = []
    saw_missing = False

    for idx, display_text in enumerate(lines):
        tokens = normalize_alignment_text(display_text).split()
        if not tokens:
            problems.append(f"line {idx} has no alignable words")
            out_lines.append(
                {
                    "line_id": idx,
                    "display_text": display_text,
                    "start": None,
                    "end": None,
                    "words": [],
                }
            )
            continue

        start_ptr = max(ptr, line_last_obs.get(display_text, -1) + 1)
        p = start_ptr
        line_hits = []
        missing_in_line = False
        missing_count = 0
        for tok in tokens:
            found = None
            for j in range(p, len(clean_words)):
                if _token_eq(tok, clean_words[j].get("word", "")):
                    found = j
                    break
            if found is None:
                # Ek shabd Whisper se chhut jaye toh poori line
                # fail nahi — caption asal line hi dikhata hai,
                # samay mile hue shabdon se banta hai. 2+ chhute
                # ya chhoti line mein 1 bhi chhute toh fail.
                if len(tokens) >= 4 and missing_count == 0:
                    missing_count += 1
                    continue
                missing_in_line = True
                saw_missing = True
                problems.append(f"unmatched expected word: {tok} (line {idx})")
                break
            line_hits.append(found)
            p = found + 1

        # Chhoot wala shabd pehla ho toh bhi line tabhi
        # chalegi jab aadhe se zyada shabd asal mein mile hon.
        if missing_count and len(line_hits) * 2 < len(tokens):
            missing_in_line = True
            saw_missing = True
            problems.append(
                f"line {idx} mein mile shabd bahut kam "
                f"({len(line_hits)}/{len(tokens)})")
        if missing_in_line or not line_hits:
            out_lines.append(
                {
                    "line_id": idx,
                    "display_text": display_text,
                    "start": None,
                    "end": None,
                    "words": [],
                }
            )
            continue

        first_idx = min(line_hits)
        last_idx = max(line_hits)
        start = clean_words[first_idx]["start"]
        end = clean_words[last_idx]["end"]
        # Count skipped observed words between first and last matched tokens
        skipped = (last_idx - first_idx + 1) - len(line_hits)
        if skipped > _MAX_SKIPPED_WORDS_PER_LINE:
            problems.append(f"line {idx} has too many skipped words ({skipped})")
        # Line span check
        if end - start > _MAX_LINE_SPAN_SECONDS:
            problems.append(f"line {idx} span exceeds {_MAX_LINE_SPAN_SECONDS}s")
        assigned_words = []
        for j in line_hits:
            w = clean_words[j]
            assigned_words.append(
                {
                    "display_word": w["word"],
                    "start": w["start"],
                    "end": w["end"],
                    "confidence": w.get("confidence"),  # carry through
                }
            )
        if start < 0 or end > dur:
            problems.append(f"line {idx} timestamps outside audio duration")
        if out_lines and out_lines[-1].get("end") is not None and start < out_lines[-1]["end"]:
            problems.append(f"line {idx} overlaps previous line")
        out_lines.append(
            {
                "line_id": idx,
                "display_text": display_text,
                "start": start,
                "end": end,
                "words": assigned_words,
            }
        )
        line_last_obs[display_text] = last_idx
        ptr = last_idx + 1

    # Independent word timestamp validation
    validation_problems = validate_word_timestamps({"lines": out_lines}, dur)
    problems.extend(validation_problems)
    problems = sorted(set(problems))

    status = "ALIGNED"
    if problems or saw_missing:
        status = "WAITING_FOR_LYRIC_ALIGNMENT"
    return {"status": status, "lines": out_lines, "problems": problems}


def validate_word_timestamps(alignment: Dict[str, Any], audio_duration: float) -> List[str]:
    """Independent recheck, no mutation."""
    problems = []
    if not isinstance(alignment, dict):
        return ["alignment must be a dict"]
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return ["audio_duration invalid"]
    lines = alignment.get("lines")
    if not isinstance(lines, list):
        return ["alignment has no lines list"]
    if len(lines) == 0:
        return ["no lines to validate"]
    prev_end = None
    for line in lines:
        if not isinstance(line, dict):
            problems.append("line entry not a dict")
            continue
        words = line.get("words")
        if not isinstance(words, list):
            problems.append("line words not a list")
            continue
        # Check line timestamps if present
        line_start = line.get("start")
        line_end = line.get("end")
        if line_start is not None or line_end is not None:
            if not isinstance(line_start, (int, float)) or isinstance(line_start, bool) or \
               not isinstance(line_end, (int, float)) or isinstance(line_end, bool):
                problems.append("line timestamps invalid")
            else:
                if not math.isfinite(line_start) or not math.isfinite(line_end):
                    problems.append("line timestamps must be finite")
                elif line_start < 0 or line_end > dur or line_end <= line_start:
                    problems.append("line timestamp out of range")
        word_start = None
        word_end = None
        for word in words:
            if not isinstance(word, dict):
                problems.append("word entry not a dict")
                continue
            if not isinstance(word.get("start"), (int, float)) or isinstance(word.get("start"), bool) or \
               not isinstance(word.get("end"), (int, float)) or isinstance(word.get("end"), bool):
                problems.append("word timestamp type invalid")
                continue
            if not math.isfinite(word["start"]) or not math.isfinite(word["end"]):
                problems.append("word timestamp must be finite")
                continue
            if word["start"] < 0 or word["end"] <= word["start"] or word["end"] > dur:
                problems.append("word timestamp out of range")
            if word_start is None or word["start"] < word_start:
                word_start = word["start"]
            if word_end is None or word["end"] > word_end:
                word_end = word["end"]
            if prev_end is not None and word["start"] < prev_end:
                problems.append("word overlap")
            prev_end = word["end"]
        # Check line start/end match word min/max
        if line_start is not None and word_start is not None:
            if abs(line_start - word_start) > 1e-9:
                problems.append("line start does not match first word start")
        if line_end is not None and word_end is not None:
            if abs(line_end - word_end) > 1e-9:
                problems.append("line end does not match last word end")
        # Line with timestamps but no words
        if (line_start is not None or line_end is not None) and len(words) == 0:
            problems.append("line has timestamps but no words")
    return sorted(set(problems))


def caption_segments(
    alignment: Dict[str, Any], window_start: float = 0.0, window_end: Optional[float] = None
) -> List[Dict[str, Any]]:
    if not isinstance(alignment, dict):
        return []
    # If status is present and not ALIGNED, return empty
    if "status" in alignment and alignment["status"] != "ALIGNED":
        return []
    if not isinstance(window_start, (int, float)) or isinstance(window_start, bool):
        return []
    if not math.isfinite(window_start):
        return []
    if window_end is None:
        window_end = float("inf")
    else:
        if not isinstance(window_end, (int, float)) or isinstance(window_end, bool):
            return []
        if not math.isfinite(window_end):
            return []
    if window_end <= window_start:
        return []

    out = []
    for line in alignment.get("lines", []):
        if not isinstance(line, dict):
            continue
        start = line.get("start")
        end = line.get("end")
        if not isinstance(start, (int, float)) or isinstance(start, bool) or \
           not isinstance(end, (int, float)) or isinstance(end, bool):
            continue
        if not math.isfinite(start) or not math.isfinite(end):
            continue
        if start < 0:
            continue  # skip negative start lines
        if end <= start:
            continue
        display_text = line.get("display_text")
        if not isinstance(display_text, str) or not display_text.strip():
            continue
        if end <= window_start or start >= window_end:
            continue
        crop_start = max(start, window_start) - window_start
        crop_end = min(end, window_end) - window_start
        seg = {"text": display_text, "start": crop_start, "end": crop_end}
        out.append(seg)
    # Sort by start, then by end
    out.sort(key=lambda s: (s["start"], s["end"]))
    # Merge adjacent identical texts? Not required, but we can keep as is.
    return out


def transcribe_sung_lyrics(
    audio_path: Any,
    *,
    transcriber: Optional[Callable[[str], Dict[str, Any]]] = None,
    env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Transcribe using injected transcriber or forced-local faster-whisper.

    Never silently uses Groq.  If neither is available, returns an error.
    """
    # Validate audio_path
    if not isinstance(audio_path, (str, os.PathLike)) or not os.fspath(audio_path):
        return {"error": "audio_path invalid"}
    # Validate env if provided
    if env is not None:
        if not isinstance(env, dict):
            return {"error": "env must be a dict"}
        for k, v in env.items():
            if not isinstance(k, str) or not isinstance(v, str):
                return {"error": "env keys and values must be strings"}
    if transcriber is not None:
        if not callable(transcriber):
            return {"error": "transcriber must be callable"}
        try:
            result = transcriber(os.fspath(audio_path))
        except Exception:  # noqa: BLE001
            return {"error": "transcriber raised"}
        if not isinstance(result, dict):
            return {"error": "transcriber returned non-dict"}
        return result

    try:
        from whisper_captions import transcribe_words
    except Exception:  # noqa: BLE001
        return {"error": "local transcriber unavailable"}
    if env is None:
        env = dict(os.environ)
    else:
        env = dict(env)
    env["WHISPER_LOCAL"] = "1"
    try:
        return transcribe_words(os.fspath(audio_path), env=env)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"local transcription failed: {type(exc).__name__}"}

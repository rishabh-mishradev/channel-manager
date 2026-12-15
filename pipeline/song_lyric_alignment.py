# pipeline/song_lyric_alignment.py
"""Package 9: sequential lyric alignment from transcribed words.

Estimation is never used for production captions.  If a word cannot be aligned
the status stays WAITING_FOR_LYRIC_ALIGNMENT and no invented timing is returned.
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional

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


def _token_eq(a: str, b: str) -> bool:
    na = normalize_alignment_text(a)
    nb = normalize_alignment_text(b)
    if na == nb:
        return True
    if len(na) >= _MIN_TOKEN_LEN_FOR_EDIT and len(nb) >= _MIN_TOKEN_LEN_FOR_EDIT:
        if abs(len(na) - len(nb)) <= 1 and _levenshtein(na, nb) <= _MAX_EDIT_DIST:
            return True
    return False


def _validate_word(word: Dict[str, Any]) -> Optional[str]:
    if not isinstance(word, dict):
        return "word entry is not a dict"
    if not isinstance(word.get("word"), str) or not word["word"]:
        return "word missing/empty"
    for key in ("start", "end"):
        v = word.get(key)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return f"{key} must be numeric"
    if word["start"] < 0 or word["end"] <= word["start"]:
        return "invalid word timestamps"
    return None


def _validate_audio_duration(audio_duration: Any) -> Optional[float]:
    if not isinstance(audio_duration, (int, float)) or isinstance(audio_duration, bool):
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
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return _bad("audio_duration must be a positive number")

    problems: List[str] = []
    clean_words = []
    for w in words:
        err = _validate_word(w)
        if err:
            problems.append(err)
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
        for tok in tokens:
            found = None
            for j in range(p, len(clean_words)):
                if _token_eq(tok, clean_words[j].get("word", "")):
                    found = j
                    break
            if found is None:
                missing_in_line = True
                saw_missing = True
                problems.append(f"unmatched expected word: {tok} (line {idx})")
                break
            line_hits.append(found)
            p = found + 1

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
        assigned_words = []
        for j in line_hits:
            w = clean_words[j]
            assigned_words.append(
                {
                    "display_word": w["word"],
                    "start": w["start"],
                    "end": w["end"],
                    "confidence": None,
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
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return ["audio_duration invalid"]
    lines = alignment.get("lines")
    if not isinstance(lines, list):
        return ["alignment has no lines list"]
    prev_end = None
    for line in lines:
        if not isinstance(line, dict):
            problems.append("line entry not a dict")
            continue
        words = line.get("words")
        if not isinstance(words, list):
            problems.append("line words not a list")
            continue
        word_start = None
        word_end = None
        for word in words:
            if not isinstance(word, dict):
                problems.append("word entry not a dict")
                continue
            if not isinstance(word.get("start"), (int, float)) or not isinstance(word.get("end"), (int, float)):
                problems.append("word timestamp type invalid")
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
        if line.get("start") is not None:
            if not isinstance(line.get("start"), (int, float)) or not isinstance(line.get("end"), (int, float)):
                problems.append("line timestamps invalid")
            elif line["start"] < 0 or line["end"] > dur or line["end"] <= line["start"]:
                problems.append("line timestamp out of range")
    return sorted(set(problems))


def caption_segments(
    alignment: Dict[str, Any], window_start: float = 0.0, window_end: Optional[float] = None
) -> List[Dict[str, Any]]:
    if not isinstance(alignment, dict):
        return []
    if not isinstance(window_start, (int, float)) or isinstance(window_start, bool):
        return []
    if window_end is None:
        window_end = float("inf")
    if not isinstance(window_end, (int, float)) or isinstance(window_end, bool):
        return []
    if window_end <= window_start:
        return []

    out = []
    for line in alignment.get("lines", []):
        if not isinstance(line, dict):
            continue
        start = line.get("start")
        end = line.get("end")
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            continue
        if end <= window_start or start >= window_end:
            continue
        crop_start = max(start, window_start) - window_start
        crop_end = min(end, window_end) - window_start
        seg = {"text": line.get("display_text", ""), "start": crop_start, "end": crop_end}
        if out and out[-1]["text"] == seg["text"] and abs(out[-1]["end"] - seg["start"]) < 1e-6:
            out[-1]["end"] = max(out[-1]["end"], seg["end"])
        else:
            out.append(seg)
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


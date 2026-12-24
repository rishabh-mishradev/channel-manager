# Mercury draft — song_lyric_alignment hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI. Posting taale band, kuch post/deploy/push nahi.

## Gap (probe se sabit, asal code)
- `align([],[],60)` -> ALIGNED (vacuous); NaN word start -> ALIGNED; NaN/inf duration -> ALIGNED.
- Line "hello world" 50 junk observed word ke paar (0-1 se 52-53) -> ALIGNED, span 53s.
- `validate_word_timestamps("x",60)` AttributeError crash; bool/NaN timestamp aur line 0-50 vs word 10-11 mismatch -> problems [].
- `caption_segments` WAITING status par bhi segment, NaN window -> NaN segment, bool start=1.0, inf end -> inf segment.
- `transcribe_sung_lyrics(env="nope")` ValueError crash; int path par misleading "transcriber raised".
- 5000-char token Levenshtein ~10s DoS. Confidence kabhi validate/carry nahi hota tha.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 14,855 token kul. Apne test 44/45, Muse probe 21/22 — whitespace-only word hole bacha (normalize spaces rakhta hai, `"   "` truthy).
- Corrected round: 69,514 token, finish=length, output 0 char — REJECT/empty, koi code nahi mila.
- Muse splice: ek-line fix `normalize_alignment_text(word["word"]).strip()` /tmp prototype mein.

## Test (offline, /tmp prototype, network-zero socket guard test file mein)
- Mercury test file: 45/45 PASS (splice ke baad).
- Bulk2 overlay `TestLyricAlignment`: 5/5 PASS (exact, repeated chorus, missing, caption crop, validate).
- Muse probe: empty/NaN/inf/ws/punct/extra50/validate/caption/env/int-path/lev-fast/confidence/fuzz sab PASS splice ke baad.

## Behaviour badlav / calibration (owner ko batana)
- Skipped observed word per line >8 ya line span >45s -> WAITING (intro/interlude between lines allowed). Threshold calibration asal gaane par NOT VERIFIED.
- Empty lines ab WAITING (pehle ALIGNED) — generation_jobs caller pehle se ALIGNED-na-hone par wait karta hai.
- caption_segments status present aur ALIGNED na ho toh [] (caller pehle se gate karta hai).
- Caps: lines<=500, words<=20000, edit-distance sirf token<=32 char, observed normalized token>64 problem.

## Apply-ready
Haan draft ke roop mein: neeche wala module `pipeline/song_lyric_alignment.py` se splice + test file `pipeline/tests/` mein + poori suite. Asal gaana/Whisper timing NOT VERIFIED.

## Module (splice samet)
```python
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
            problems.append(err)
            continue
        # Reject observed words with normalized length > 64
        if len(normalize_alignment_text(w["word"])) > _MAX_NORMALIZED_OBSERVED_WORD_LEN:
            problems.append("observed word too long")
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
```

## Test file
```python
# pipeline/tests/test_song_lyric_alignment_hardening_15dec.py
import os
import sys
import unittest
import socket

# Prevent any network access during tests
def _block_network(*args, **kwargs):
    raise OSError("network access disabled in tests")
socket.socket = _block_network

# Ensure we can import the module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import song_lyric_alignment as align


class TestHardening(unittest.TestCase):

    # ---------- Hole 1: empty lines ----------
    def test_empty_lines_returns_waiting(self):
        result = align.align_reference_lyrics([], [], 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("no lines", " ".join(result["problems"]))

    def test_all_blank_lines_waiting(self):
        result = align.align_reference_lyrics(["   ", "!!!"], [], 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("no alignable words" in p for p in result["problems"]))

    # ---------- Hole 2: non-finite timestamps/duration ----------
    def test_nan_word_start_problem(self):
        words = [{"word": "hello", "start": float("nan"), "end": 1.0}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("start must be finite", " ".join(result["problems"]))

    def test_inf_audio_duration_problem(self):
        result = align.align_reference_lyrics(["hello"], [], float("inf"))
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("audio_duration", " ".join(result["problems"]))

    def test_bool_audio_duration_problem(self):
        result = align.align_reference_lyrics(["hello"], [], True)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("audio_duration", " ".join(result["problems"]))

    def test_bool_word_timestamp_problem(self):
        words = [{"word": "hello", "start": True, "end": 1.0}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("start must be numeric", " ".join(result["problems"]))

    # ---------- Hole 3: whitespace/punct-only observed words ----------
    def test_whitespace_only_observed_word_problem(self):
        words = [{"word": "   ", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("no alignable characters", " ".join(result["problems"]))

    def test_punct_only_observed_word_problem(self):
        words = [{"word": "!!!", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("no alignable characters", " ".join(result["problems"]))

    # ---------- Hole 4: extra words between matches ----------
    def test_extra_words_between_matches_problem(self):
        words = [{"word": "hello", "start": 0, "end": 1}]
        for i in range(50):
            words.append({"word": f"junk{i}", "start": 1+i*0.1, "end": 1.1+i*0.1})
        words.append({"word": "world", "start": 52, "end": 53})
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("too many skipped words" in p for p in result["problems"]))

    def test_line_span_too_long_problem(self):
        words = [
            {"word": "hello", "start": 0, "end": 1},
            {"word": "world", "start": 50, "end": 51},
        ]
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("span exceeds" in p for p in result["problems"]))

    # ---------- Hole 5: validate_word_timestamps robustness ----------
    def test_validate_word_timestamps_non_dict(self):
        problems = align.validate_word_timestamps("x", 60)
        self.assertEqual(problems, ["alignment must be a dict"])

    def test_validate_word_timestamps_nan_timestamp(self):
        alignment = {"lines": [{"start": 0, "end": 1, "words": [
            {"start": float("nan"), "end": 1}
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertIn("word timestamp must be finite", problems)

    def test_validate_word_timestamps_line_start_end_mismatch(self):
        alignment = {"lines": [{"start": 0, "end": 50, "words": [
            {"start": 10, "end": 11}
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertTrue(any("line start" in p for p in problems))
        self.assertTrue(any("line end" in p for p in problems))

    def test_validate_word_timestamps_line_with_no_words(self):
        alignment = {"lines": [{"start": 0, "end": 10, "words": []}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertIn("line has timestamps but no words", problems)

    def test_validate_word_timestamps_words_out_of_order(self):
        alignment = {"lines": [{"start": 0, "end": 20, "words": [
            {"start": 5, "end": 6},
            {"start": 1, "end": 2},
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertIn("word overlap", problems)

    def test_validate_word_timestamps_empty_lines(self):
        alignment = {"lines": []}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertEqual(problems, ["no lines to validate"])

    # ---------- Hole 6: caption_segments fixes ----------
    def test_caption_segments_status_waiting_returns_empty(self):
        alignment = {"status": "WAITING_FOR_LYRIC_ALIGNMENT", "lines": [
            {"start": 0, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_nan_window_start_returns_empty(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment, window_start=float("nan")), [])

    def test_caption_segments_bool_line_start_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": True, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_inf_line_end_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": float("inf"), "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_negative_start_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": -1, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_blank_display_text_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": 1, "display_text": "   "}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_end_le_start_skipped(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 1, "end": 1, "display_text": "hello"}
        ]}
        self.assertEqual(align.caption_segments(alignment), [])

    def test_caption_segments_sorted_by_start(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 2, "end": 3, "display_text": "second"},
            {"start": 0, "end": 1, "display_text": "first"},
        ]}
        segs = align.caption_segments(alignment)
        self.assertEqual([s["start"] for s in segs], [0.0, 2.0])

    # ---------- Hole 7: transcribe_sung_lyrics validation ----------
    def test_transcribe_env_non_dict_error(self):
        result = align.transcribe_sung_lyrics("audio.mp3", env="nope")
        self.assertIn("error", result)
        self.assertEqual(result["error"], "env must be a dict")

    def test_transcribe_env_key_non_str_error(self):
        result = align.transcribe_sung_lyrics("audio.mp3", env={1: "x"})
        self.assertIn("error", result)
        self.assertEqual(result["error"], "env keys and values must be strings")

    def test_transcribe_env_value_non_str_error(self):
        result = align.transcribe_sung_lyrics("audio.mp3", env={"A": 1})
        self.assertIn("error", result)
        self.assertEqual(result["error"], "env keys and values must be strings")

    def test_transcribe_audio_path_invalid_error(self):
        result = align.transcribe_sung_lyrics(123)
        self.assertIn("error", result)
        self.assertEqual(result["error"], "audio_path invalid")

    def test_transcribe_audio_path_int_with_transcriber_error(self):
        def fake_transcriber(path):
            self.fail("transcriber should not be called")
        result = align.transcribe_sung_lyrics(123, transcriber=fake_transcriber)
        self.assertEqual(result["error"], "audio_path invalid")

    def test_transcribe_transcriber_exception_error(self):
        def bad_transcriber(path):
            raise RuntimeError("boom")
        result = align.transcribe_sung_lyrics("audio.mp3", transcriber=bad_transcriber)
        self.assertEqual(result["error"], "transcriber raised")

    # ---------- Hole 8: DoS caps ----------
    def test_levenshtein_dos_cap_long_tokens_exact_match(self):
        # Two long tokens that differ by one char should NOT match via edit distance
        a = "x" * 100 + "a"
        b = "x" * 100 + "b"
        self.assertFalse(align._token_eq(a, b))
        # Exact match still works
        self.assertTrue(align._token_eq(a, a))

    def test_lines_count_cap(self):
        lines = ["line"] * 501
        result = align.align_reference_lyrics(lines, [], 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("too many lines", " ".join(result["problems"]))

    def test_words_count_cap(self):
        words = [{"word": "w", "start": i, "end": i+1} for i in range(20001)]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("too many words", " ".join(result["problems"]))

    def test_observed_word_normalized_length_cap(self):
        words = [{"word": "x" * 100, "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("observed word too long", " ".join(result["problems"]))

    # ---------- Hole 9: confidence validation and carry ----------
    def test_confidence_invalid_problem(self):
        words = [{"word": "hello", "start": 0, "end": 1, "confidence": 1.5}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("confidence out of range", " ".join(result["problems"]))

    def test_confidence_valid_carried(self):
        words = [{"word": "hello", "start": 0, "end": 1, "confidence": 0.9}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")
        self.assertEqual(result["lines"][0]["words"][0]["confidence"], 0.9)

    # ---------- Preserved good behavior ----------
    def test_preserved_exact_alignment(self):
        words = [
            {"word": "hello", "start": 0, "end": 1},
            {"word": "world", "start": 1, "end": 2},
        ]
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")
        self.assertEqual(result["lines"][0]["start"], 0)
        self.assertEqual(result["lines"][0]["end"], 2)

    def test_preserved_repeated_chorus(self):
        words = [
            {"word": "la", "start": 0, "end": 1},
            {"word": "la", "start": 1, "end": 2},
            {"word": "la", "start": 2, "end": 3},
            {"word": "la", "start": 3, "end": 4},
        ]
        result = align.align_reference_lyrics(["la la", "la la"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")
        self.assertEqual(len(result["lines"]), 2)
        self.assertEqual(result["lines"][1]["start"], 2)

    def test_preserved_missing_word(self):
        words = [{"word": "hello", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello world"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(any("unmatched" in p for p in result["problems"]))

    def test_preserved_caption_crop(self):
        alignment = {"status": "ALIGNED", "lines": [
            {"start": 0, "end": 3, "display_text": "hello"},
            {"start": 3, "end": 6, "display_text": "world"},
        ]}
        segs = align.caption_segments(alignment, window_start=1.5, window_end=4.5)
        self.assertEqual(len(segs), 2)
        self.assertGreaterEqual(segs[0]["start"], 0)
        self.assertLessEqual(segs[-1]["end"], 3)

    def test_preserved_validate_bad_word(self):
        alignment = {"lines": [{"start": 0, "end": 1, "words": [
            {"start": 1, "end": 0}
        ]}]}
        problems = align.validate_word_timestamps(alignment, 60)
        self.assertTrue(any("out of range" in p for p in problems))

    def test_preserved_edit_distance_1_match(self):
        words = [{"word": "helo", "start": 0, "end": 1}]
        result = align.align_reference_lyrics(["hello"], words, 60)
        self.assertEqual(result["status"], "ALIGNED")

    def test_preserved_overlapping_words(self):
        words = [
            {"word": "a", "start": 0, "end": 2},
            {"word": "b", "start": 1, "end": 3},
        ]
        result = align.align_reference_lyrics(["a b"], words, 60)
        self.assertEqual(result["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertIn("overlapping word timestamps", " ".join(result["problems"]))

    def test_preserved_deterministic_sorted_problems(self):
        words = [
            {"word": "b", "start": 0, "end": 1},
            {"word": "a", "start": 1, "end": 2},
        ]
        result1 = align.align_reference_lyrics(["a b"], words, 60)
        result2 = align.align_reference_lyrics(["a b"], words, 60)
        self.assertEqual(result1["problems"], result2["problems"])
        self.assertEqual(result1["problems"], sorted(result1["problems"]))

    def test_preserved_no_mutation(self):
        lines = ["hello world"]
        words = [
            {"word": "hello", "start": 0, "end": 1},
            {"word": "world", "start": 1, "end": 2},
        ]
        lines_copy = lines.copy()
        words_copy = [w.copy() for w in words]
        align.align_reference_lyrics(lines, words, 60)
        self.assertEqual(lines, lines_copy)
        self.assertEqual(words, words_copy)


if __name__ == "__main__":
    unittest.main()
```

# MERCURY REEL-FACTORY HARDENING — 15 Dec 2026 (draft, apply nahi)

## Gap (probe se sabit, repeat nahi)
`pipeline/reel_factory.py` par sirf review draft tha, dedicated semantic hardening nahi.
- `quality_gate([], [], 'editing')` -> ok=True (khaali reel pass)
- blank line `'   '` -> ok=True, words_timed=0
- `boxes_in_safe_zone([])` True; negative w/h box True
- `word_timings('a b', 3.0, voice_start=2.5, voice_dur=10)` -> shabd 12.5s par khatm, duration se bahar accepted
- bidi U+202E line ok=True; secret-like line ok=True, reasons mein line verbatim echo ka khatra
- shayari `mix_peak=-999, bed_peak_dbfs=-9999` (khamosh/absurd) ok=True

## Mercury
low, max 65536, ek-ek call, 2 round kul 16,510 token. R1 overlay 15/15 PASS par Muse probe ne chook pakdi: asal caller `bed_peak_dbfs` deta hi nahi, default -99 nayi range [-60,-24] mein fail — har asal shayari reel fail hoti. R2 corrected **as-is reject** (invented `QualityGateError`, galat key `mix_peak_dbfs`, galat signature) — sirf iraada liya: bed_peak missing = not measured, range jaanch skip; present ho toh [-60,-24] lazmi. Neeche ke code mein woh sudhaar shamil hai.

## Jaanch (offline /tmp overlay, asal code untouched)
Naya test 15/15 PASS. Muse probe dobara: empty/blank/negbox/empty-boxes False, voice-window raise, bidi False, secret False bina leak, absurd peaks False, missing bed_peak True, Hindi shayari True.

## Behaviour (apply par)
Khaali reel/blank line kabhi preview-ready nahi; box asal positive size lazmi; voice window duration ke andar lazmi (**apply lane caller jaanche**: render loop `word_timings(line, dur, VOICE_LEAD, voice_parts[i]['duration'])` — dur chhota hua toh ab raise hoga, gate dheela na kare, dur hisaab sudhaare); bidi/zero-width/surrogate/secret line fail bina echo; mix_peak [0,0.97], bed_peak present ho toh [-60,-24].

## NOT VERIFIED
Asal render par asar, Windows laptop, live kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

## Replacement code (quality_gate / boxes_in_safe_zone / word_timings + helpers)
```python
# ============================================================
# Replacement code for pipeline/reel_factory.py (hardening)
# ============================================================

import math
import re

# ---------- helpers ----------
def _has_dangerous_chars(text):
    """Return True if text contains bidi controls, zero-width (except ZWJ),
    lone surrogates, or control characters."""
    for ch in text:
        o = ord(ch)
        if o == 0x200D:          # ZWJ allowed
            continue
        if 0x200B <= o <= 0x200F:  # zero-width space, ZWNJ, LRM, RLM, etc.
            return True
        if 0x202A <= o <= 0x202E:  # bidi controls
            return True
        if 0x2066 <= o <= 0x2069:  # bidi isolates
            return True
        if 0xD800 <= o <= 0xDFFF:  # lone surrogates
            return True
        if o < 0x20 or (0x7F <= o <= 0x9F):  # control chars
            return True
    return False

def _looks_like_secret(text):
    """Heuristic for secret-like content (never echo the actual secret)."""
    if re.search(r'(?i)(api[_-]?key|secret|token|password|passwd)\s*[=:]', text):
        return True
    if re.search(r'\b(sk-[A-Za-z0-9]{10,}|gsk_[A-Za-z0-9]{10,})\b', text):
        return True
    return False

def _safe_line_repr(line):
    """Return a safe representation for reasons, redacting secrets."""
    if _looks_like_secret(line):
        return "[redacted]"
    return repr(line)

# ---------- boxes_in_safe_zone ----------
def boxes_in_safe_zone(boxes):
    if not isinstance(boxes, list) or len(boxes) == 0:
        return False
    for b in boxes:
        if not isinstance(b, dict):
            return False
        try:
            x = b['x']; y = b['y']; w = b['w']; h = b['h']
        except KeyError:
            return False
        # numeric, finite, not bool
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
               not math.isfinite(v) for v in (x, y, w, h)):
            return False
        if w <= 0 or h <= 0:
            return False
        if x < SAFE['x0'] or y < SAFE['y0'] or \
           x + w > SAFE['x1'] or y + h > SAFE['y1']:
            return False
    return True

# ---------- word_timings ----------
def word_timings(line, duration, voice_start=None, voice_dur=None):
    if not isinstance(line, str):
        raise TypeError("line must be a string")
    text = line.strip()
    if not text:
        return []

    dur = _strict_float(duration, "duration", low=0.0)
    if dur <= 0:
        raise ValueError("duration must be positive")

    words = text.split()[:80]
    if not words:
        return []

    if (voice_start is None) != (voice_dur is None):
        raise ValueError("voice_start and voice_dur must be provided together")

    if voice_start is not None:
        vs = _strict_float(voice_start, "voice_start", low=0.0)
        vd = _strict_float(voice_dur, "voice_dur", low=0.0,
                            exclude_zero=True)
        # Fail-closed: voice window must fit within duration
        if vs + vd > dur:
            raise ValueError("voice_start + voice_dur exceeds duration")
        weights = [min(2, len(word)) for word in words]
        total_w = sum(weights)
        out, acc = [], 0
        for word, weight in zip(words, weights):
            start = vs + vd * acc / total_w
            acc += weight
            end = vs + vd * acc / total_w
            out.append({
                "word": word,
                "start": round(start, 3),
                "end": round(end, 3),
            })
        return out

    step = (dur * 0.72) / len(words)
    out = []
    for i, word in enumerate(words):
        start = 0.25 + i * step
        end = dur if i + 1 == len(words) else 0.25 + (i + 1) * step
        out.append({
            "word": word,
            "start": round(start, 3),
            "end": round(end, 3),
        })
    return out

# ---------- quality_gate ----------
def quality_gate(bg_images, lines, kind, audio_meta=None,
                 bg_source=None):
    """'preview-ready' tabhi jab background asal visual ho (blank nahi),
    har line ka word-timing ho, text safe zone mein fit ho — aur
    shayari mein asal awaaz ho (sirf music-bed = adhuri reel)."""
    reasons, details = [], []

    # Strict type/length checks -----------------------------------------
    if not isinstance(bg_images, list) or not isinstance(lines, list):
        reasons.append("bg_images and lines must be lists")
        return {"ok": False, "reasons": reasons,
                "bg_detail": details, "words_timed": 0}
    if len(bg_images) != len(lines):
        reasons.append(f"bg_images count {len(bg_images)} != lines count {len(lines)}")

    # Fail-closed: empty inputs
    if len(bg_images) == 0 or len(lines) == 0:
        reasons.append("empty bg_images or lines")

    # Validate kind
    if kind not in ("song", "shayari", "bakchodi", "editing", "ramtech"):
        reasons.append(f"invalid kind: {kind!r}")

    # bg_source handling: strict fail-closed ----------------------------
    # Snap: draft-route/painting band. RamTech/editing: mockup/drawn
    # bg_source preview-ready nahi (WP4).
    if bg_source is not None:
        if not isinstance(bg_source, str):
            reasons.append("bg_source must be string or None")
        elif kind in ("ramtech", "editing"):
            low = bg_source.lower()
            if any(k in low for k in ("mockup", "drawn", "concept")):
                reasons.append(
                    f"background mockup/drawn hai ({bg_source}) — "
                    "asal screenshot/before-after bina preview-ready nahi")
        elif kind in ("song", "shayari", "bakchodi"):
            bad = banned_style_in(bg_source)
            low = bg_source.lower()
            draft = any(k in low for k in (
                "pollinations", "ovh", "route-unknown", "hero-photo",
                "borrowed", "drawn"))
            if bad or draft:
                reasons.append(
                    f"background asal normal photo nahi ({bg_source}) — "
                    "ye draft route ki painting-jaisi tasveer hai; "
                    "Cloudflare/Zhipu se asal photo generate hone par hi "
                    "preview-ready milega")

    # Image detail checks -------------------------------------------------
    for i, img in enumerate(bg_images):
        d = image_detail(img)
        details.append(round(d, 2))
        if not math.isfinite(d):
            reasons.append(f"line {i}: detail non-finite")
        elif d < DETAIL_MIN:
            reasons.append(f"line {i}: background blank/gradient "
                           f"(detail {d:.2f} < {DETAIL_MIN})")

    # Word timing and safe-zone checks ------------------------------------
    words = 0
    for line in lines:
        if not isinstance(line, str):
            reasons.append(f"line not str: {line!r}")
            continue
        stripped = line.strip()
        if not stripped:
            reasons.append("blank line")
            continue
        # Dangerous characters (bidi, control, zero-width except ZWJ, lone surrogates)
        if _has_dangerous_chars(stripped):
            reasons.append(f"line contains bidi/control/zero-width characters: {_safe_line_repr(line)}")
            continue
        # Secret-like content (never echo the secret)
        if _looks_like_secret(stripped):
            reasons.append(f"line contains secret-like content: {_safe_line_repr(line)}")
            continue
        timings = word_timings(line, line_duration(line))
        words += len(timings)
        if len(timings) != len(line.split()):
            reasons.append(f"word-timing adhura: {_safe_line_repr(line)}")
        for t in timings:
            if not isinstance(t, dict) or "start" not in t or "end" not in t:
                reasons.append(f"malformed timing in {_safe_line_repr(line)}")
                continue
            try:
                s = float(t["start"]); e = float(t["end"])
            except (TypeError, ValueError):
                reasons.append(f"non-numeric timing in {_safe_line_repr(line)}")
                continue
            if not math.isfinite(s) or not math.isfinite(e) or s >= e:
                reasons.append(f"word-timing ulta: {_safe_line_repr(line)}")
        if not boxes_in_safe_zone(layout_boxes(line, kind)):
            reasons.append(f"text safe zone se bahar: {_safe_line_repr(line)}")

    # WP7: gaane mein voice + vocal_verified + lyric alignment
    # teeno asal jaanch se True lazmi — daava kabhi nahi
    if kind == "song":
        if not isinstance(audio_meta, dict):
            reasons.append("song mein audio_meta missing")
        else:
            if audio_meta.get("voice") is not True:
                reasons.append("song mein awaaz ka saboot nahi")
            if audio_meta.get("vocal_verified") is not True:
                reasons.append(
                    "song vocal_verified nahi hai — asal sung jaanch "
                    "bina preview-ready nahi")
            if audio_meta.get("lyric_alignment_verified") is not True:
                reasons.append(
                    "song lyric_alignment_verified nahi hai — asal "
                    "timing jaanch bina preview-ready nahi")

    # Audio metadata strictness -------------------------------------------
    # WP3: awaaz shayari + bakchodi dono mein lazmi
    if kind in ("shayari", "bakchodi"):
        if not isinstance(audio_meta, dict):
            reasons.append(f"{kind} mein audio_meta missing")
        else:
            voice = audio_meta.get("voice")
            if voice is not True:
                reasons.append(f"{kind} mein awaaz nahi (sirf music-bed) — "
                               "adhuri reel, preview-ready nahi")
            else:
                durs = audio_meta.get("voice_line_durations")
                if not isinstance(durs, list) or len(durs) != len(lines):
                    reasons.append(
                        "voice_line_durations count lines se nahi milta")
                elif any(isinstance(d, bool) or
                         not isinstance(d, (int, float)) or
                         not math.isfinite(d) or d <= 0 for d in durs):
                    reasons.append("voice_line_durations galat hai")
                offs = audio_meta.get("voice_offsets")
                if offs is not None:
                    if not isinstance(offs, list) or \
                            len(offs) != len(lines) or \
                            any(isinstance(o, bool) or
                                not isinstance(o, (int, float)) or
                                not math.isfinite(o) or o < 0
                                for o in offs) or \
                            any(offs[i] >= offs[i + 1]
                                for i in range(len(offs) - 1)):
                        reasons.append("voice_offsets badhte hue nahi hain")
                mix_peak = audio_meta.get("mix_peak", 0)
                bed_peak = audio_meta.get("bed_peak_dbfs")  # None = not measured, skip range check
                # mix_peak must be in [0, 0.97]
                if isinstance(mix_peak, bool) or \
                        not isinstance(mix_peak, (int, float)) or \
                        not math.isfinite(mix_peak):
                    reasons.append("mix_peak non-finite")
                elif mix_peak < 0 or mix_peak > 0.97:
                    reasons.append(f"audio peak out of range: {mix_peak}")
                # bed_peak_dbfs must be in [-60, -24]
                if bed_peak is not None and (isinstance(bed_peak, bool) or \
                        not isinstance(bed_peak, (int, float)) or \
                        not math.isfinite(bed_peak)):
                    reasons.append("bed_peak_dbfs non-finite")
                elif bed_peak is not None and (bed_peak < -60 or bed_peak > -24):
                    reasons.append(f"music-bed level out of range: {bed_peak}dBFS")

    return {"ok": not reasons, "reasons": reasons,
            "bg_detail": details, "words_timed": words}
```

## Test file: pipeline/tests/test_reel_factory_hardening_15dec.py
```python
# ============================================================
# pipeline/tests/test_reel_factory_hardening_15dec.py
# ============================================================
import sys
import os
import unittest
import math
from unittest.mock import patch

# Ensure pipeline dir is on path (same as other tests)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image
import numpy as np

import reel_factory as rf


def make_detailed_image():
    """Create a random noise image that passes image_detail threshold."""
    rng = np.random.default_rng(42)
    arr = rng.integers(0, 256, (480, 720, 3), dtype=np.uint8)
    img = Image.fromarray(arr)
    return img


class TestHardening(unittest.TestCase):

    def setUp(self):
        self.img = make_detailed_image()
        # Patch layout_boxes to always return a safe box (avoid font issues)
        patcher = patch.object(rf, 'layout_boxes', return_value=[
            {'x': 100, 'y': 300, 'w': 200, 'h': 50}
        ])
        self.addCleanup(patcher.stop)
        patcher.start()

    # --- Gap 1: empty inputs ---
    def test_empty_inputs_fail(self):
        result = rf.quality_gate([], [], 'editing')
        self.assertFalse(result['ok'])
        self.assertIn('empty bg_images or lines', result['reasons'])

    # --- Gap 2: blank line ---
    def test_blank_line_fails(self):
        result = rf.quality_gate([self.img], ['   '], 'editing')
        self.assertFalse(result['ok'])
        self.assertIn('blank line', result['reasons'])
        self.assertEqual(result['words_timed'], 0)

    # --- Gap 3: boxes_in_safe_zone ---
    def test_boxes_empty_false(self):
        self.assertFalse(rf.boxes_in_safe_zone([]))

    def test_boxes_negative_size_false(self):
        boxes = [{'x': 200, 'y': 300, 'w': -100, 'h': -100}]
        self.assertFalse(rf.boxes_in_safe_zone(boxes))

    def test_boxes_nan_false(self):
        boxes = [{'x': float('nan'), 'y': 300, 'w': 100, 'h': 100}]
        self.assertFalse(rf.boxes_in_safe_zone(boxes))

    def test_boxes_valid_true(self):
        boxes = [{'x': 100, 'y': 300, 'w': 200, 'h': 50}]
        self.assertTrue(rf.boxes_in_safe_zone(boxes))

    # --- Gap 4: voice window beyond duration ---
    def test_word_timings_voice_beyond_duration_raises(self):
        with self.assertRaises(ValueError):
            rf.word_timings('a b', 3.0, voice_start=2.5, voice_dur=10)

    def test_word_timings_voice_within_duration_ok(self):
        out = rf.word_timings('a b', 5.0, voice_start=1.0, voice_dur=3.0)
        self.assertEqual(len(out), 2)
        self.assertLessEqual(out[-1]['end'], 5.0)

    # --- Gap 5: bidi / secret lines ---
    def test_bidi_line_fails(self):
        line = 'hello\u202Eworld'
        result = rf.quality_gate([self.img], [line], 'editing')
        self.assertFalse(result['ok'])
        self.assertTrue(any('bidi' in r for r in result['reasons']))

    def test_secret_line_fails_and_redacted(self):
        line = 'api_key=gsk_FAKEef1234567890'
        result = rf.quality_gate([self.img], [line], 'editing')
        self.assertFalse(result['ok'])
        # Reason must not contain the secret itself
        self.assertFalse(any('gsk_' in r for r in result['reasons']))
        self.assertTrue(any('secret-like' in r for r in result['reasons']))

    # --- Gap 6: absurd audio peaks ---
    def test_absurd_audio_peaks_fail(self):
        audio_meta = {
            'voice': True,
            'voice_line_durations': [2.0],
            'voice_offsets': [0.0],
            'mix_peak': -999,
            'bed_peak_dbfs': -9999,
        }
        result = rf.quality_gate([self.img], ['test line'], 'shayari', audio_meta=audio_meta)
        self.assertFalse(result['ok'])
        self.assertTrue(any('out of range' in r for r in result['reasons']))

    # --- Normal passing cases ---
    def test_normal_editing_passes(self):
        result = rf.quality_gate([self.img], ['ek normal line'], 'editing')
        self.assertTrue(result['ok'])

    def test_devanagari_zwj_passes(self):
        line = 'कर्म\u200Dण्येवाधिकारस्ते'
        result = rf.quality_gate([self.img], [line], 'editing')
        self.assertTrue(result['ok'])

    def test_normal_shayari_passes(self):
        audio_meta = {
            'voice': True,
            'voice_line_durations': [2.0],
            'voice_offsets': [0.0],
            'mix_peak': 0.5,
            'bed_peak_dbfs': -40,
        }
        result = rf.quality_gate([self.img], ['dil ki baat'], 'shayari', audio_meta=audio_meta)
        self.assertTrue(result['ok'])

    def test_normal_song_passes(self):
        audio_meta = {
            'voice': True,
            'vocal_verified': True,
            'lyric_alignment_verified': True,
        }
        result = rf.quality_gate([self.img], ['gaana line'], 'song', audio_meta=audio_meta)
        self.assertTrue(result['ok'])


if __name__ == '__main__':
    unittest.main()
```

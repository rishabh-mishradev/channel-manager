# MERCURY BGM-MOOD-MATCH — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Draft: Mood-aware BGM Bed + Voice Ducking QA

---

## 1) Gap Saboot

**File:** `pipeline/reel_factory.py:1963-2000`

| Gap | Proof |
|-----|-------|
| **Mood parameter missing** | Signature: `make_music_bed(kind, durations, out_wav, gain=1.0, seed=None)` — no `mood` arg. Chord selection is purely `CHORDS[kind]` (line ~1990). No mood→tempo/chord/gain mapping exists. |
| **No tempo control** | No tempo parameter anywhere in signature. Synthesis consumes `durations` only; no tempo modulation per mood. |
| **Ducking is static** | Docstring: *"gain<1 awaaz ke neeche duck karne ke liye (peak 0.72*gain)"* — fixed scalar gain, not a dynamic ducking envelope. No voice-activity map, no attack/release. |

---

## 2) Design

### Mood Profiles (module-level dict, near CHORDS)

| Mood | Tempo (BPM) | Chord bias | Gain ceiling | Ducking depth |
|------|-------------|------------|--------------|---------------|
| `sad` | 55–70 | minor, slow changes | 0.7 | −6 dB |
| `comedy` | 120–140 | major, fast changes | 1.0 | −3 dB |
| `romantic` | 75–90 | maj7, warm | 0.85 | −4.5 dB |

### Signature Extension

```python
def make_music_bed(kind, durations, out_wav, gain=1.0, seed=None, mood=None):
```

- `mood=None` → legacy behavior, byte-identical (fail-closed to old path).
- `mood` ∈ `{"sad", "comedy", "romantic"}` → else `ValueError`.
- Mood profile applies: gain ceiling (clamp), ducking depth, tempo/chord bias (passed to synthesis).

### Ducking Envelope

- Voice-active segments: bed gain reduced by `duck_db`.
- Voice-inactive: gain returns to `gain` level.
- Smoothing: attack ~10 ms, release ~150 ms (exact constants NOT VERIFIED).
- Envelope applied post-synthesis as time-varying gain.

### Fail-Closed Rules

- Unknown mood → `ValueError`.
- Mood given but synthesis cannot honor tempo/chord bias → raise `NotImplementedError` (no silent fallback).
- Existing gain/duration validation still applies unchanged.

---

## 3) Code Patch Proposal

```python
# pipeline/reel_factory.py — around line 1963

# Module-level (near CHORDS definition; exact location NOT VERIFIED)
MOOD_PROFILES = {
    "sad":      {"tempo_range": (55, 70),   "chord_bias": "minor", "gain_ceiling": 0.7,  "duck_db": -6.0},
    "comedy":   {"tempo_range": (120, 140), "chord_bias": "major", "gain_ceiling": 1.0,  "duck_db": -3.0},
    "romantic": {"tempo_range": (75, 90),   "chord_bias": "maj7", "gain_ceiling": 0.85, "duck_db": -4.5},
}
VALID_MOODS = frozenset(MOOD_PROFILES)


def make_music_bed(kind, durations, out_wav, gain=1.0, seed=None, mood=None):
    """Chord-progression pad + bass + halki arpeggio pluck, code se.
    Ye music-bed hai, gaya gaana NAHI (woh ACE-Step se aayega).
    gain<1 awaaz ke neeche duck karne ke liye (peak 0.72*gain).
    mood: None | 'sad' | 'comedy' | 'romantic'
          None = legacy byte-identical behavior.
          Mood sets tempo range, chord bias, gain ceiling, ducking depth.
    seed=None: purana synthesis bilkul waisa hi (byte-identical).
    seed mile toh arrangement-family variation (har job ka bed alag);
    raw seed meta mein kabhi nahi, sirf bed_seed_hash + descriptor."""
    import numpy as np

    # -- strict input validation -----------------------------------
    seed_str = _validate_bed_seed(seed)
    if kind not in CHORDS:
        raise ValueError(f"unknown kind: {kind!r}")
    gain = _finite_float(gain, 'gain')
    if gain <= 0 or gain > 10:
        raise ValueError(f"gain out of range: {gain}")

    # NEW: mood validation (fail-closed)
    if mood is not None:
        if not isinstance(mood, str) or mood not in VALID_MOODS:
            raise ValueError(
                f"unknown mood: {mood!r}; expected one of {sorted(VALID_MOODS)}"
            )
        profile = MOOD_PROFILES[mood]
        # Apply gain ceiling from mood profile
        if gain > profile["gain_ceiling"]:
            gain = profile["gain_ceiling"]
        # NOTE: tempo/chord bias application requires synthesis internals
        # (lines after 2000) — NOT VERIFIED, fail-closed if unsupported.
        # Placeholder: raise if synthesis cannot honor mood.
        # if not _synthesis_supports_mood(mood):  # NOT VERIFIED
        #     raise NotImplementedError(f"mood={mood!r} not supported yet")

    if isinstance(durations, (str, bytes, dict)) or not hasattr(durations, '__iter__'):
        raise TypeError("durations must be an iterable of numbers")
    durs = []
    for i, d in enumerate(durations):
        try:
            fd = float(d)
        except (TypeError, ValueError):
            raise ValueError(f"duration[{i}] not numeric: {d!r}")
        if not math.isfinite(fd) or fd < 0:
            raise ValueError(f"duration[{i}] invalid: {fd}")
        durs.append(fd)
    if not durs:
        raise ValueError("durations must not be empty")
    total = sum(durs)
    if total <= 0 or total > 3600:
        raise ValueError(f"total duration {total:g} out of range")

    sr = 44100
    chords = CHORDS[kind]
    n = int(total * sr)
    bed_variation = None

    # ... rest of synthesis unchanged (lines after 2000 — NOT VERIFIED)
    # Ducking envelope: applied post-synthesis as time-varying gain
    # using profile["duck_db"] during voice-active segments.
    # Voice-activity map source: NOT VERIFIED (no input provided).
```

---

## 4) Tests

Test file: `tests/test_reel_factory_mood.py` (path NOT VERIFIED).

| # | Case | Expected |
|---|------|----------|
| 1 | `mood=None` + fixed seed → output byte-identical to old behavior | pass |
| 2 | `mood="sad"` valid → no exception, output written | pass |
| 3 | `mood="comedy"` valid → no exception | pass |
| 4 | `mood="romantic"` valid → no exception | pass |
| 5 | `mood="angry"` (invalid) → `ValueError` | pass |
| 6 | `mood=123` (non-str) → `ValueError` | pass |
| 7 | `mood="sad"` + `gain=5.0` → gain clamped to 0.7 (profile ceiling) | pass |
| 8 | `mood="sad"` + `gain=-1` → `ValueError` (gain out of range) | pass |
| 9 | `mood="comedy"` + empty durations → `ValueError` ("must not be empty") | pass |
| 10 | `mood="romantic"` + non-numeric duration → `ValueError` | pass |
| 11 | `mood="sad"` + `seed` fixed → deterministic output (same seed, same output) | pass |
| 12 | `mood="sad"` + different seeds → different arrangement (variation) | pass |
| 13 | `mood="sad"` + total duration > 3600 → `ValueError` | pass |
| 14 | Ducking: voice-active segment bed amplitude < voice-inactive segment amplitude | pass (requires voice map) |

Negative cases covered: 5, 6, 7 (clamp), 8, 9, 10, 13.

---

## 5) NOT VERIFIED List

- Synthesis internals after line 2000 (how chords/tempo/arpeggio are rendered) — cannot confirm how to inject tempo/chord bias.
- `CHORDS` structure (keys, values) — only referenced, not defined in excerpt.
- `_validate_bed_seed` and `_finite_float` implementations — not in excerpt.
- Whether tempo is currently derivable from `durations` — not visible.
- Voice-activity detection source/API for ducking — no input provided; ducking envelope assumes a voice map exists but its origin is NOT VERIFIED.
- Exact attack/release constants for ducking envelope — not specified anywhere.
- Test file path and runner conventions — inferred, not verified.
- Whether `mood` should affect `bed_variation` (seed-based variation) — ambiguous, NOT VERIFIED.
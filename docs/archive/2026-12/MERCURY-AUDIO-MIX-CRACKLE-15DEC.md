# Mercury draft — AUDIO-MIX-CRACKLE (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Output Gap Draft — Channel Manager (3 Channels)

**Channels**: SnapBakchod | RamTech Labs | FrameWala  
**Date**: 17 Dec 2026  
**Status**: DRAFT — posting band till final OK

---

## 1. Gap Saboot (Proof)

**File**: `clip_engine.py`  
**Line**: 615

| # | Gap | Location |
|---|-----|----------|
| G1 | Audio mix crackling (clipping artifacts) sunai deta hai final reel/song mix mein | `clip_engine.py:615` |
| G2 | BGM ducking inconsistent — kuch clips mein BGM voiceover ke saath nahi ghatta, kuch mein over-duck hota hai | `clip_engine.py:615` |
| G3 | Loudnorm target inconsistent: kuch clips -14 LUFS pe normalize hote hain, kuch -16 LUFS pe | `clip_engine.py:615` |

> **Note**: Sirf upar diya gaya path/line use kiya gaya hai. Koi invented path nahi.

---

## 2. Code Plan (Function-Level)

### `clip_engine.py` — around line 615

**Current behavior (assumed from gap)**:  
Audio processing pipeline mein loudnorm target mixed hai, aur BGM ducking logic missing/inconsistent hai.

**Plan**:

```
Function: process_audio_mix(clip, bgm_track, voiceover_track)
  Step 1: Validate audio tracks (sample rate, channels)
  Step 2: Apply BGM ducking:
          - Detect voiceover active segments (silence threshold)
          - Apply gain reduction (-6 dB to -12 dB) on BGM during voiceover
          - Use attack/release envelope (50ms attack, 200ms release) to avoid clicks
  Step 3: Apply loudnorm:
          - Single constant: LOUDNESS_TARGET = -14.0 LUFS
          - Remove any other target value (-16) from codebase
  Step 4: Peak limiting / soft clipping prevention:
          - Apply limiter (threshold -1.0 dBTP) after mix
          - Check for inter-sample peaks
  Step 5: Return mixed audio buffer
```

**Specific changes**:

| File | Function | Change |
|------|----------|--------|
| `clip_engine.py` | `process_audio_mix()` (line ~615) | Add BGM ducking logic (sidechain compression) |
| `clip_engine.py` | `process_audio_mix()` (line ~615) | Unify loudnorm target to single constant `-14.0 LUFS` |
| `clip_engine.py` | `process_audio_mix()` (line ~615) | Add true-peak limiter (`-1.0 dBTP`) to prevent crackling |
| `clip_engine.py` | constants section | Remove duplicate/conflicting loudness targets |

---

## 3. Test Plan

| Test ID | Scenario | Expected Result |
|---------|----------|----------------|
| T1 | Voiceover + BGM clip | BGM ducks by -6 to -12 dB during voiceover, smooth transition |
| T2 | Only BGM, no voiceover | No ducking, BGM stays at full level |
| T3 | Loudness check on 10 random reels | All within ±0.5 LUFS of -14 LUFS |
| T4 | Peak level check | No sample exceeds -1.0 dBTP (no crackling) |
| T5 | Long song (3+ min) | No cumulative drift, consistent loudness throughout |
| T6 | Fast cuts (short clips <5s) | Ducking envelope doesn't cause clicks/pops |
| T7 | Silence gaps in voiceover | BGM recovers to full level during pauses |

---

## 4. NOT VERIFIED (Kya rahega)

| Item | Reason |
|------|--------|
| Actual audio output quality on device speakers (iPhone/Android) | Device testing pending |
| BGM ducking curve preference (creative direction) | Needs channel owner sign-off |
| Whether -14 vs -16 was intentional for specific content types | Needs product decision |
| Performance impact of new ducking logic on render time | Not benchmarked yet |
| Archive/old clips re-render requirement | Not confirmed |

---

## 5. Blockers / Notes

- **Posting band**: 17 Dec 2026 se final OK tak — koi bhi channel pe naya reel/song post nahi hoga.
- **Secret values**: Is draft mein koi secret API key/token/password nahi hai.
- **Storage**: Phone/laptop storage details included nahi hain.
- **Free tools**: Testing sirf free/no-card tools se hogi (e.g., ffmpeg, Audacity).
- **Photo reel**: Draft route photo reel mein band hai — sirf text draft.

---

**Sign-off required**: Channel Manager (3 channels) → QA Lead → Product Owner
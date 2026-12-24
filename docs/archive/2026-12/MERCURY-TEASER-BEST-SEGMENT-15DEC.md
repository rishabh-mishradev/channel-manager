# MERCURY TEASER-BEST-SEGMENT — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# OUTPUT GAP Fix Draft — Song Teaser Best 30s Segment Selection

**Project:** Tum Channel Manager (SnapBakchod, RamTech Labs, FrameWala)  
**Status:** DRAFT ONLY — no code applied. POSTING_ENABLED=false. Final OK before 17 Dec 2026.  
**Gate:** Fail-closed. Any search failure falls back to legacy offset=0 behavior.

---

## 1) Gap Proof

**File:** `pipeline/song_video.py`  
**Lines:** 828–830  

```python
window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
          else audio_dur)
aligned = _aligned_segments(lines, alignment, audio_dur, window,
                            strict_all=(spec_key == "long"))
```

**Problem:** `window` is only a duration. No `offset` is computed or passed. `_aligned_segments` and `_segments_for` implicitly start at `t=0`. Therefore teasers always use the **first 30s** of the song, ignoring later hooks/choruses. The requirement is to select the **best 30s window** based on alignment + energy, without cutting lyric lines.

---

## 2) Design

For `spec_key == "teaser"` only:

1. **Candidate offsets:** Generate offsets that align with the start of lyric lines (from `alignment` data) to avoid mid-line cuts. If no alignment data exists, fall back to a 1s grid search.
2. **Scoring:** For each candidate offset, call `_aligned_segments` (with proposed `offset` param). Score = `total` (word count in window) as a proxy for density/energy. If hook/chorus metadata is available in `alignment`, boost score accordingly (NOT VERIFIED — see list).
3. **Selection:** Pick the offset with the highest score. If all calls fail, default to `offset=0` (legacy behavior).
4. **Fail-closed:** Wrap the search in try/except. Any exception → fall back to `offset=0`. The existing `total < 3` and `bgs` checks remain unchanged and will still raise.
5. **Signature change:** Propose adding `offset=0.0` to `_aligned_segments` and `_segments_for`. Internal implementation of these functions is NOT VERIFIED.

---

## 3) Code Patch Proposal

Replace lines 828–845 with:

```python
    if spec_key == "long" and audio_dur > LONG_MAX_SEC:
        raise ValueError("audio duration exceeds maximum for long video")

    window = (min(TEASER_MAX_SEC, audio_dur) if spec_key == "teaser"
              else audio_dur)
    offset = 0.0

    if spec_key == "teaser":
        # --- Best-offset search (fail-closed) ---
        best_offset = 0.0
        best_score = -1.0
        candidate_offsets = [0.0]

        # 1. Prefer alignment line starts (avoid cutting lines)
        if alignment is not None:
            for line in getattr(alignment, 'lines', []):
                line_start = getattr(line, 'start', 0.0)
                if line_start + window <= audio_dur:
                    candidate_offsets.append(line_start)

        # 2. Fallback: 1s grid search
        if len(candidate_offsets) == 1:
            off = 0.0
            while off + window <= audio_dur:
                candidate_offsets.append(off)
                off += 1.0

        # 3. Score each candidate
        for cand_offset in candidate_offsets:
            try:
                aligned = _aligned_segments(lines, alignment, audio_dur, window,
                                            strict_all=False, offset=cand_offset)
            except Exception:
                continue  # fail-closed: skip bad candidates
            if aligned is not None:
                segs, total, seg_words = aligned
                # Score proxy: word count (energy NOT VERIFIED)
                # TODO: replace with real RMS energy if audio hook available
                score = total
                if score > best_score:
                    best_score = score
                    best_offset = cand_offset

        offset = best_offset

        # 4. Re-run with best offset to get final segments
        aligned = _aligned_segments(lines, alignment, audio_dur, window,
                                    strict_all=False, offset=offset)
        if aligned is not None:
            segs, total, seg_words = aligned
        else:
            segs, total = _segments_for(lines, audio_dur, window,
                                        strict_all=False, offset=offset)
            seg_words = {}
    else:
        # Legacy path (long / other) — unchanged
        aligned = _aligned_segments(lines, alignment, audio_dur, window,
                                    strict_all=(spec_key == "long"))
        if aligned is not None:
            segs, total, seg_words = aligned
        else:
            segs, total = _segments_for(lines, audio_dur, window,
                                        strict_all=(spec_key == "long"))
            seg_words = {}

    if not segs or total < 3:
        raise ValueError(f"{spec_key}: gaana bahut chhota "
                         f"({audio_dur}s) — MP4 nahi banega")

    if not isinstance(bgs, list) or not bgs:
        raise ValueError("backgrounds list empty")
    if not isinstance(label, str) or not label:
    # ... rest of existing code unchanged ...
```

**Note:** This patch requires adding `offset=0.0` to the signatures of `_aligned_segments` and `_segments_for`. The call sites are updated accordingly. Implementation of those functions is **NOT VERIFIED**.

---

## 4) Tests (min 8)

| # | Test Name | Input / Condition | Expected Result |
|---|-----------|-------------------|-----------------|
| 1 | `test_teaser_selects_hook_offset` | Audio 120s, hook line at 60s, alignment provided | Offset ≈ 60s, segments include hook line |
| 2 | `test_teaser_no_alignment_grid_fallback` | Audio 120s, alignment=None | Grid search runs, picks highest word-count window |
| 3 | `test_teaser_short_audio` | Audio 20s (< 30s) | window=20s, offset=0, no search needed |
| 4 | `test_teaser_offset_snaps_to_line_start` | Alignment line starts at 10.5s, 11.0s | Offset must be 10.5 or 11.0, never mid-line |
| 5 | `test_teaser_all_candidates_fail_fallback_zero` | `_aligned_segments` raises for all offsets | Falls back to offset=0, proceeds with legacy path |
| 6 | `test_teaser_total_lt_3_still_raises` | Audio 5s, total words < 3 | Raises `ValueError` (unchanged behavior) |
| 7 | `test_long_video_offset_unchanged` | spec_key="long", audio 200s | offset=0, no search, strict_all=True |
| 8 | `test_teaser_empty_bgs_raises` | Valid offset found, but `bgs=[]` | Raises `ValueError("backgrounds list empty")` |
| 9 | `test_teaser_no_line_cut` | Verify returned `segs` boundaries align with line timestamps | No lyric line is split across segment boundary |
| 10 | `test_teaser_search_performance` | Audio 600s, grid step 1s | Search completes < 2s (no exponential blowup) |

---

## 5) NOT VERIFIED List

- **Signature of `_aligned_segments` / `_segments_for`** — I propose adding `offset=0.0`, but the actual internal implementation (how offset is applied to audio slicing) is not in the excerpt and **NOT VERIFIED**.
- **Energy calculation** — I use `total` (word count) as a density proxy. Real audio RMS energy computation is **NOT VERIFIED** and not implemented.
- **Structure of `alignment` object** — Assumed it has `.lines` with `.start` attributes. If not, the code will skip to grid fallback (safe), but the exact schema is **NOT VERIFIED**.
- **Hook/chorus metadata** — Assumed `alignment` may contain hook flags. If absent, scoring relies purely on word density. Existence of such metadata is **NOT VERIFIED**.
- **`TEASER_MAX_SEC` value** — Assumed 30s per problem statement. Actual constant value **NOT VERIFIED**.
- **Behavior of `_aligned_segments` with non-zero offset** — Whether it correctly handles offset without breaking alignment is **NOT VERIFIED** (needs source inspection).
- **Audio duration units** — Assumed seconds (float). Consistency with `audio_dur` type **NOT VERIFIED**.

---

**End of draft.** No code applied. Gate remains closed.
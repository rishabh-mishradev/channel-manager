# Mercury draft — SNAP-COMEDY-E2E (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# 📋 Channel Manager Gap Draft

**Scope:** SnapBakchod · RamTech Labs · FrameWala  
**Status:** DRAFT — NOT VERIFIED  
**Posting:** ⛔ BAND 17 Dec 2026 tak (final OK tak)  
**Constraints:** No secret values | No phone/laptop storage | Free/no-card only | Draft route photo reel BAND  

---

## 🔴 Gap #1: SnapBakchod — script→voice→reel End-to-End Path Gap

### 1. Gap Saboot

| Item | Proof |
|------|-------|
| animation_2d banned | `channel_formats.py:131` — SnapBakchod ke liye `animation_2d` format explicitly banned hai |
| script→voice→reel path gap | Snap comedy target = **4/week**, par end-to-end pipeline me intermediate stages (script→voice→reel) incomplete hain. Ye workflow-level gap hai — single file:line nahi, kyunki pipeline orchestration ka issue hai |

**Note:** Invented file:line use nahi kiya. Sirf diya hua `channel_formats.py:131` reference hai.

---

### 2. Asal Code Plan (function-level)

**A. Format ban enforcement — `channel_formats.py` ke around:**

```python
# channel_formats.py:131 ke ban ko runtime pe enforce karo
def validate_channel_format(channel_id: str, fmt: str) -> bool:
    """Return False agar format channel ke liye banned hai."""
    BANNED_FORMATS = {
        "snapbakchod": {"animation_2d"},
        # future banned entries yahan add karo
    }
    return fmt not in BANNED_FORMATS.get(channel_id, set())
```

**B. Pipeline orchestrator — naya function (Snap ke liye):**

```python
def run_snap_pipeline(script_id: str) -> ReelOutput:
    """script → voice → reel end-to-end chain."""
    # Stage 1: script → voice (TTS)
    voice_asset = tts_generate(script_id)
    if voice_asset is None:
        raise PipelineError("TTS failed — script→voice gap")

    # Stage 2: voice → reel (animation_2d KE BINA)
    reel = assemble_reel(
        voice_asset,
        template="static_image",   # animation_2d banned hai
        channel_id="snapbakchod"
    )
    return reel
```

**C. Weekly count guard:**

```python
def ensure_weekly_output(channel_id: str, target: int = 4) -> int:
    """Verify ki target count output generate hua."""
    produced = count_reels_this_week(channel_id)
    if produced < target:
        log_gap(channel_id, produced, target)
    return produced
```

---

### 3. Test Plan

| # | Test | Expected |
|---|------|----------|
| 1 | `validate_channel_format("snapbakchod", "animation_2d")` | `False` (banned) |
| 2 | `validate_channel_format("snapbakchod", "static_image")` | `True` |
| 3 | Full pipeline: 4 comedy scripts → `run_snap_pipeline()` | 4 reels output, zero error |
| 4 | `ensure_weekly_output("snapbakchod", 4)` | returns ≥ 4 |
| 5 | Output reels me `animation_2d` reference scan | 0 occurrences |

---

### 4. NOT VERIFIED

- ❌ Voice quality (human evaluation pending — posting band hai)
- ❌ Reel engagement metrics (posting band 17 Dec 2026 tak)
- ❌ Production latency of new pipeline (load test nahi hua)
- ❌ RamTech Labs / FrameWala ke liye koi change verify nahi hua — sirf Snap gap covered hai
- ❌ `channel_formats.py:131` ke aas-paas ke aur format bans ka full impact

---

## 🟡 Gap #2: RamTech Labs

- **Saboot:** Koi specific gap is scope me nahi diya gaya.
- **Status:** N/A — investigation pending. Is draft me koi invented file:line nahi.
- **NOT VERIFIED:** Poora channel — koi change propose nahi hua.

---

## 🟡 Gap #3: FrameWala

- **Saboot:** Koi specific gap is scope me nahi diya gaya.
- **Status:** N/A — investigation pending.
- **NOT VERIFIED:** Poora channel — koi change propose nahi hua.

---

## ⚠️ Constraints Checklist

- [x] Posting band 17 Dec 2026 tak (final OK tak)
- [x] No secret values is draft me
- [x] No phone/laptop storage referenced
- [x] Free/no-card only (paid tools/cards use nahi)
- [x] Draft route photo reel BAND (photo reel route is draft me nahi)

---

**Draft end.** Approval pending — final OK ke baad hi posting resume hogi.
# Mercury draft — VOCAL-ALIGNMENT-WIRING (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Channel Manager Draft — Gap Report

**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Posting Status:** BAND (17 Dec 2026 tak, final OK ke baad hi resume)  
**Draft Route:** Photo reel mein BAND — sirf text/carousel allowed  

---

## 1) Gap Saboot

**File:** `generation_jobs.py` — lines **233–297**  
**File:** `song_video.py` — line **1149**

**Problem:**  
Song pipeline mein `vocal_verified` aur `lyric_alignment_verified` gates maujood hain, **lekin** inhe `True` karne wala actual Whisper/Groq alignment wiring **kahin nahi hai**.  

- `generation_jobs.py:233-297` mein gates check hote hain, par koi code path inhe set nahi karta.  
- `song_video.py:1149` par output gate `preview-blocked-quality` par atka hai kyunki dono gates `False` hain.

**Result:** Har song job `preview-blocked-quality` par fail ho rahi hai. Ye koi flaky issue nahi — ye **deterministic block** hai.

---

## 2) Asal Code Mein Kya Jodna Hai (Function-Level Plan)

### A. `generation_jobs.py` — Alignment Wiring

**Naya function:** `run_alignment_pipeline(job_id, audio_path, lyric_path)`  
- Whisper (ya Groq) API call karke **word-level timestamps** nikalo  
- Lyrics ke saath **alignment score** calculate karo  
- Score > threshold (e.g. 0.8) → `vocal_verified = True`, `lyric_alignment_verified = True`  
- Score ≤ threshold → dono `False` rahenge, par **reason** log karo (alignment_score, confidence)

**Modify:** `generation_jobs.py:233-297` ke andar  
- Gate check **se pehle** `run_alignment_pipeline()` call karo  
- Pipeline fail ho to **retry logic** (max 2 retries, exponential backoff)  
- Har attempt ka result DB mein store karo (audit trail)

### B. `song_video.py` — Gate Unblock

**Modify:** `song_video.py:1149`  
- `preview-blocked-quality` check ko **defer** karo jab tak alignment pipeline complete na ho  
- Naya status: `alignment_pending` → `alignment_done` → `preview_ready`  
- Agar alignment fail ho → `preview-blocked-quality` **reason ke saath** (alignment_score < threshold)

### C. Config/Constants

- Naya env/config: `ALIGNMENT_THRESHOLD` (default 0.8)  
- `ALIGNMENT_MAX_RETRIES` (default 2)  
- `ALIGNMENT_TIMEOUT_MS` (default 30_000)

---

## 3) Test Plan

| # | Test Case | Expected Result |
|---|-----------|----------------|
| 1 | Clean vocal + matching lyrics | `vocal_verified=True`, `lyric_alignment_verified=True`, preview unblocked |
| 2 | Off-key vocal + mismatched lyrics | Dono gates `False`, `preview-blocked-quality` reason ke saath |
| 3 | Whisper API timeout | Retry 2x, phir bhi fail → job marked `alignment_failed` |
| 4 | Empty lyric file | Early exit, clear error message |
| 5 | Audio < 5 sec | Validation fail, no API call |
| 6 | Regression: existing completed jobs | Unaffected (gates already set) |
| 7 | Load test: 50 concurrent jobs | No deadlock, no rate-limit crash |

**Manual check:** 3 real songs (1 clean, 1 off-key, 1 instrumental) end-to-end run karo.

---

## 4) NOT VERIFIED (Kya Rahega)

- **Groq vs Whisper accuracy comparison** — dono ke scores alag ho sakte hain, threshold tuning production data ke baad karni hai  
- **Multi-language alignment** — sirf Hindi/English tested, baaki languages untested  
- **Live API cost impact** — per-job cost estimate hai, par actual billing cycle ke baad hi confirm hoga  
- **Edge case: background noise high** — alignment score low aayega, par kya ye false-negative hai ye verified nahi  
- **Long songs (>5 min)** — chunking logic abhi design-level hai, implementation ke baad test hoga

---

## Final Note

Ye gap **blocking** hai — production mein koi bhi naya song generate nahi ho raha.  
Fix ke baad **final OK** milega, tabhi posting resume hogi.

**Draft route:** Photo reel mein BAND. Sirf text post ya carousel (max 5 slides).  
**No secret values, no storage details, free/no-card only.**
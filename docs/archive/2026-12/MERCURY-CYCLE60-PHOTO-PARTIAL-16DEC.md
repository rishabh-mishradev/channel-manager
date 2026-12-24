# Mercury Cycle60 — photo_post youtube not-applicable (16 Dec 2026 ~04:35 IST)

> Muse-verify: asal bug posting_plans mein tha — photo ke liye youtube by-design blocked hai, par publish_decision/attempting-ledger/failure-count mein youtube gina jata tha, isliye IG success par bhi entry status "partial" + youtube ledger failed banta tha. Mercury draft (2,371 completion token, finish=stop, READY-for-apply) ek-loop sketch tha; sudhaar karke apply: generation_jobs.py mein _effective_plats (photo par youtube bahar) teeno _plat loop + final ledger loop + _platform_results mein; entry["youtube"] blocked wajah barkarar, reel/song untouched. Test pipeline/tests/test_cycle60_photo_partial_16dec.py 9/9 PASS + Cycle59/58 regression PASS. Live photo post NOT VERIFIED, post/push/deploy nahi, posting 17 Dec + final OK tak band.

**Cycle60 Patch Sketch (posting_plans)**

**1. Exact Patch (single point of change):**
Loop se pehle `_effective_plats` filter karo:
```python
# Cycle60: photo_post ke liye youtube ko publish loop se bahar rakho (not-applicable)
_effective_plats = plats
if _is_photo:
    _effective_plats = [p for p in plats if p != "youtube"]
```
Fir loop `for plat in plats:` ko `for plat in _effective_plats:` mein badlo.  
**Wajah:** Ye inner loop logic ko touch nahi karta, reel/song flow untouched rehta hai (kyunki unke liye `_is_photo` False hai), aur `entry["youtube"]` ka blocked note dict mein bana rehta hai (dry-run display ke liye).

**2. Entry Status Niyam (existing logic + filter se automatically milta hai):**
- Photo + IG success + youtube filtered out → koi failure nahi → `_is_success` True → status **"posted"**.
- Photo + IG fail → `_is_success` False → status **"attempted"**.
- Gate band → existing dry-run branch pehle check hota hai → status **"dry-run"** (youtube blocked note dict mein maujood).

**3. Test List (fake poster):**
- Gate khula, photo, IG success → status `posted`, ledger mein `youtube` entry NAHI bani, youtube poster call count `0`.
- Gate khula, photo, IG fail → status `attempted`.
- Gate khula, reel, youtube fail → status `partial`/`attempted` (purana behavior, kyunki filter sirf `_is_photo` par lagta hai).
- Gate band, photo → status `dry-run` aur `entry["youtube"]["status"] == "blocked"`.

**4. Verdict:** **READY-for-apply**.  
Risk: Minimal — sirf photo_post ke liye youtube loop se bahar hota hai; reel/song aur dry-run behavior bilkul unchanged.

# Mercury Cycle136 — media_bytes bool/negative malformed (16 Dec 2026, 11:00 IST run)

## Pichhle 5 min (10:55–11:00 IST)
- **Mercury+Muse:** Cycle135 isi window mein band hua — supabase_sync.py
  10:57 IST, test 10:57 IST, doc 10:58 IST (lyrics_record.lines
  malformed, 20/20 PASS, regression 101–135 PASS). Uske baad lane
  khaali — is run ne Cycle136 chalaya (neeche).
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit verify
  pending), koi active browser/subagent nahi, duplicate nahi bheja.
  Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec 18:13 UTC
  COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai, seedha
  route nahi.
- **Muse (alag se):** upar wala Mercury cycle chalana, bug
  reproduce, fix lagana, test/regression — iske alawa koi alag
  kaam window mein nahi dikha.

## Bug (python saboot)
`apply_job_result` mein `media_bytes=True/False/-5` (malformed
runner JSON) `isinstance(int)` pass karke purani sahi value (777)
overwrite kar deta tha. Writer hamesha `os.path.getsize()` (>=0)
ya 0 likhta hai, isliye bool/negative hamesha malformed hai.
1.5/'99' pehle se ignore hote the.

## Mercury audit
877 completion token (low reasoning), **APPROVE**. 0 valid size
hai, rokna nahi; negative ko 0 banana data fabricate karega —
ignore karke purani value bachana fail-soft sahi; bool ke liye
strict int check.

## Fix (pipeline/supabase_sync.py)
Sirf asal int>=0 (bool nahi) likha jayega; malformed par purani
value aur baaki done-result waisa hi. Valid 0/positive
byte-for-byte waisa hi.

## Test
`pipeline/tests/test_cycle136_media_bytes_malformed_16dec.py`
36/36 PASS. Cycle101–136 regression PASS (36 file).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
Baaki purana: laptop copy/commit/push Rishabh ke saath batch mein.

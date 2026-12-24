# Mercury Cycle134 — effectCooldownLedger seq/at malformed (16 Dec 2026, 10:50 IST run)

## Pichhle 5 min (10:45–10:50 IST)
- **Mercury+Muse:** Cycle133 isi window mein band hua — supabase_sync.py
  10:47 IST, test 10:47 IST, doc 10:49 IST (postingLedger status
  unhashable, 15/15 PASS, regression 101–133 PASS). Uske baad lane
  khaali — is run ne Cycle134 chalaya (neeche).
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
`_rebase_state` ka effectCooldownLedger union-merge sirf dict-entry
jaanchta tha. `seq="a"`/`{"x":1}` ya `at="b"` wali entry woh jaanch
pass karke `_union.sort(key=seq/at)` mein raw TypeError deti thi —
block ka designed fail-closed `SupabaseConflictError` (malformed
ledger par merge roko, warna band effect dobara chalega) ki jagah
poora CAS rebase crash. Writer (`record_effect_use`) hamesha
seq int>=1, at int epoch likhta hai.

## Mercury audit
1,937 completion token (low reasoning), **APPROVE-WITH-TWEAKS**
(jawab length par kata, fail-closed wala hissa saaf APPROVE).
Coerce-to-0 reject: malformed entry chup-chaap reorder/truncate
hoti aur fail-closed design toot-ta.

## Fix (pipeline/supabase_sync.py)
Validation mein seq/at jaanch jodi: seq None ya int>=0 (bool
nahi), at None ya finite int/float (bool/NaN/inf nahi); warna wahi
`SupabaseConflictError` fail-closed. Asal entry ka union/dedupe/
seq-kram/cap byte-for-byte waisa hi.

## Test
`pipeline/tests/test_cycle134_cooldown_seq_at_malformed_16dec.py`
19/19 PASS. Cycle101–134 regression PASS (Cycle100 ka Node
`_cleanCounter` fail purana hai, is fix se sambandh nahi).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
Baaki purana: laptop copy/commit/push Rishabh ke saath batch mein.

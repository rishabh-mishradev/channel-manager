# Mercury Cycle133 — postingLedger status unhashable crash (16 Dec 2026, 10:45 IST run)

## Pichhle 5 min (10:40–10:45 IST)
- **Mercury+Muse:** Cycle132 isi window mein band hua — supabase_sync.py
  10:42 IST, test 10:43 IST, doc 10:44 IST (channel unhashable,
  18/18 PASS, regression 101–132 PASS). Uske baad lane khaali —
  is run ne Cycle133 chalaya (neeche).
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit verify
  pending), koi active browser/subagent nahi, duplicate nahi bheja.
  Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhri nishaan 15 Dec 18:13 UTC
  COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai, seedha
  route nahi.
- **Muse (alag se):** upar wala Mercury cycle chalana, bug
  reproduce, fix lagana, test/regression — iske alawa koi alag
  kaam window mein nahi dikha.

## Bug (python saboot)
`merge_posting_ledger([{"post_id":"p1","platform":"youtube",
"status":["posted"]}])` TypeError (unhashable list) deta tha —
`st not in _LEDGER_RANK` dict membership hai. Dict status par bhi
wahi. Yeh function CAS rebase mein postingLedger union-merge karta
hai, crash matlab poora rebase/state-sync gir gaya. Platform tuple
membership hai, woh pehle se safe tha.

## Mercury audit
1,430 completion token (low reasoning), **APPROVE**. Skip vs
fail-closed par bhi skip sahi mana: malformed status entry ke paas
koi usable rank nahi, aur fail-closed wahi crash-wali haalat
wapas layega jo fix kar rahe hain.

## Fix (pipeline/supabase_sync.py)
Ledger guard mein `not isinstance(st, str) or` joda — malformed
status entry skip, bilkul malformed post_id jaisa. Asal string
status ka vyavhaar byte-for-byte waisa hi, rank order barkarar.

## Test
`pipeline/tests/test_cycle133_ledger_status_unhashable_16dec.py`
15/15 PASS. Cycle101–133 regression PASS (Cycle100 ka Node
`_cleanCounter` fail purana hai, is fix se sambandh nahi).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
Baaki purana: laptop copy/commit/push Rishabh ke saath batch mein.

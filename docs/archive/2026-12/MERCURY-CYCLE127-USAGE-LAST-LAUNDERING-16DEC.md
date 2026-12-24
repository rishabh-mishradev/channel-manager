# Mercury Cycle127 — usage last laundering (16 Dec 2026, 10:15 IST run)

## Pichhle 5 min (10:10–10:15 IST)
- **Mercury+Muse:** Cycle126 10:14 IST band (post title/id
  laundering, 12/12 PASS). Lane khaali — is run ne Cycle127 chalaya.
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit
  verify pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec
  18:13 UTC COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai.
- **Muse (alag se):** upar wala Mercury cycle chalana, fix
  lagana, test/regression — iske alawa koi alag kaam nahi.

## Bug (python saboot)
Usage `last` dono jagah `max(str(...), str(...))` se merge hota tha
(`_merge_usage` + pack usage):
- `last=["2026-12-17T10:00:00Z"]` literal `"['2026-12-17...']"`
  bankar asal ISO date ko max mein harata, store ho jata tha
- `last=999999999` → `"999999999"`, `last=True` → `"True"` store
- pack usage mein `calls=True` 1 gina jata tha (`_merge_usage`
  mein bool calls pehle se 0 tha); garbage existing calls par
  except-branch dobara `int()` karke crash bhi kar sakta tha

## Mercury audit
1,180 completion token, **APPROVE** — helper dono merge path par,
fallback bhi asal-string gate ke andar, bool calls 0, negative clamp.

## Fix (pipeline/supabase_sync.py)
`_usage_last(*values)`: sirf asal non-empty stripped string ka max,
warna `""`. Dono jagah wahi. Pack calls: bool=0, garbage=0
(crash band), total `max(0, ...)`. Normal ISO string barkarar.

## Test
`pipeline/tests/test_cycle127_usage_last_laundering_16dec.py`
13/13 PASS. Cycle101–127 regression PASS (Cycle100 pehle se
toota hai, is badlaav se sambandhit nahi).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

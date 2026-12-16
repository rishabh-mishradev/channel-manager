# Mercury Cycle128 — job/post id unhashable crash (16 Dec 2026, 10:20 IST run)

## Pichhle 5 min (10:15–10:20 IST)
- **Mercury+Muse:** Cycle127 10:18 IST band (usage `last`
  laundering, 13/13 PASS). Lane khaali — is run ne Cycle128 chalaya.
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit
  verify pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec
  18:13 UTC COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai.
- **Muse (alag se):** upar wala Mercury cycle chalana, fix
  lagana, test/regression — iske alawa koi alag kaam nahi.

## Bug (python saboot)
Job/post `id` set/dict key mein seedha jata tha:
- `id=["a"]` ya `{"x":1}` par `normalize_generation_jobs`,
  `find_queued_jobs`, `apply_job_result`, `resume_waiting`
  sab `TypeError: unhashable` crash
- bina-id wale do job mein dusra None-dedupe se gayab
- `id=1` aur `id=True` takra kar dusra dab jata tha
- job ka `post_id=["p"]` bhi crash karta tha

## Mercury audit
2,130 completion token, **APPROVE** — caveat: bina-id job chalaya
toh result state mein wapas lag hi nahi sakta, orphan/retry-loop
ka khatra. Isi liye Muse ne ek jagah sakhti rakhi: malformed-id
item state mein bacha rahega, par `find_queued_jobs` use kaam ke
roop mein nahi uthayega (Cycle124 fail-closed line; har nightly
dobara chal kar quota jalne se bachaav).

## Fix (pipeline/supabase_sync.py)
`_job_id(v)`: sirf non-empty string asal id (Cycle123 niyam),
baaki `""`. Normalize dedupe sirf asal id par; find_queued ke
posts index/seen/link sirf asal id par, malformed queued job/post
kaam nahi banta par state mein rehta hai; apply mein malformed
`job_id` par 0 return (kuch nahi chhuta), linked id sirf asal
string. Normal string-id flow barkarar (dup job dedupe, ek post
ka dusra queued job skip, job+post dono par result).

## Test
`pipeline/tests/test_cycle128_job_id_unhashable_16dec.py`
8/8 PASS. Cycle101–127 regression PASS (27 file).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

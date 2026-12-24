# Mercury Cycle129 — resume_waiting malformed id (16 Dec 2026, 10:25 IST run)

## Pichhle 5 min (10:20–10:25 IST)
- **Mercury+Muse:** Cycle128 10:24 IST band (job/post id unhashable,
  8/8 PASS). Lane khaali — is run ne Cycle129 chalaya.
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit
  verify pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec
  18:13 UTC COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai.
- **Muse (alag se):** upar wala Mercury cycle chalana, fix
  lagana, test/regression — iske alawa koi alag kaam nahi.

## Bug (python saboot)
`resume_waiting` Cycle128 ke baad bacha hua id-raasta tha:
- `state=None`/list par `AttributeError` crash
- job `id=["a"]` + `job_id=["a"]` resume hokar `queued` orphan —
  `find_queued_jobs` use kabhi uthayega nahi, phir bhi `ok: True`
- job `id=1` + `job_id=True` (bool/int equality) galat job resume

## Mercury audit
1,744 completion token, **APPROVE**. Ek caveat galat nikli:
Mercury ne `wajah` key ko typo samjha — asal schema mein wahi key
hai (baaki return bhi wahi use karte hain), isliye barkarar rakhi.

## Fix (pipeline/supabase_sync.py)
Shuru mein guard: state dict na ho ya `_job_id(job_id)` khaali ho
toh `ok/resumed False` + wajah, state bilkul nahi chhuta. Loop mein
tulna `_job_id(job.get("id")) == job_id`. WAITING/provider/
duplicate-resume/not-found raaste barkarar.

## Test
`pipeline/tests/test_cycle129_resume_malformed_id_16dec.py`
9/9 PASS. Cycle101–129 regression PASS (29 file). Cycle100 ka
Node failure purana hai, is fix se alag (pichhle run bhi 101 se
regression chalate the).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

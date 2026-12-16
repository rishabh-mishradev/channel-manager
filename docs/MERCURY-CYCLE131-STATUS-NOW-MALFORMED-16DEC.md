# Mercury Cycle131 — status/now malformed (16 Dec 2026, 10:35 IST run)

## Pichhle 5 min (10:30–10:35 IST)
- **Mercury+Muse:** Cycle130 10:33 IST band (renew_signed_urls
  malformed, 14/14 PASS, regression 101–130 PASS). Lane khaali —
  is run ne Cycle131 chalaya (neeche).
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit verify
  pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec 18:13 UTC
  COPILOT-CONTINUE-15DEC.md), laptop par Rishabh chalata hai.
- **Muse (alag se):** upar wala Mercury cycle chalana, bug
  reproduce, fix lagana, test/regression — iske alawa koi alag
  kaam window mein nahi dikha.

## Bug (python saboot)
`apply_job_result` mein:
- `generation_status=["done"]`/123/dict/True → verbatim store,
  lifecycle `"['done']"`/`"123"`, finished_at nahi, post kabhi
  READY nahi, find_queued kabhi uthayega nahi — job hamesha
  atka/invisible.
- `generation_status="DONE"` → lifecycle "generated" par
  `status=="done"` jaanch fail, finished_at/READY kabhi nahi.
- `now=12345`/list/`"kal-parso"`/datetime object → `_now_iso`
  verbatim wapas, finished_at/generated_at/updatedAt kharab;
  datetime par state JSON serialisation crash, merge_pack ka
  `_now_iso(now)[:10]` int par crash.

## Mercury audit
2,924 completion token (low reasoning), **APPROVE-WITH-TWEAKS**.
Tweak apnayi: naive ISO string par `Z` judta hai (date-only poori
ISO banti hai). Logger-warning wali salah note ki — module mein
logger hai hi nahi, is chhote fix ke liye naya logging setup nahi
joda.

## Fix (pipeline/supabase_sync.py)
- `_now_iso`: datetime → UTC ISO `Z`; sahi ISO string waisi hi
  (simulated clock barkarar); baaki sab (int/list/dict/bool/
  garbage) → asal abhi ka UTC.
- Status: non-string/khaali → `blocked` (missing wala purana
  default); jaane-pehchane canonical case mein (WAITING_* upper,
  queued/running/rendered/uploaded/done/blocked lower); ajnabi
  string (`hold`/`not_queued`) aage ki compat ke liye waisi hi.

## Test
`pipeline/tests/test_cycle131_status_now_malformed_16dec.py`
20/20 PASS. Cycle101–131 regression PASS (31 file; Cycle100 Node
failure purana, alag).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

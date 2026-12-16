# Mercury Cycle135 — lyrics_record.lines malformed (16 Dec 2026, 10:55 IST run)

## Pichhle 5 min (10:50–10:55 IST)
- **Mercury+Muse:** Cycle134 isi window mein band hua — supabase_sync.py
  10:52 IST, test 10:52 IST, doc 10:53 IST (effectCooldownLedger
  seq/at malformed, 19/19 PASS, regression 101–134 PASS). Uske baad
  lane khaali — is run ne Cycle135 chalaya (neeche).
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
`apply_job_result` mein `lyrics_record.lines=123/True/1.5`
(malformed runner JSON) `for r in _lr.get("lines") or []` mein
raw TypeError deta tha — woh bhi item ka status/media mutate
hone ke baad, updatedAt/return se pehle. Nateeja adhoora record,
retry par dobara render aur quota kharch ka khatra.

## Mercury audit
682 completion token (low reasoning), **APPROVE**. Fail-soft sahi:
metadata par done-result rokna finished render ko atkayega,
poora lyrics_record girana lyrics_id/title khoyega; khaali lines
beech ka sahi raasta. media_bytes bool/negative alag cycle mein.

## Fix (pipeline/supabase_sync.py)
Sirf asal list iterate hogi (`isinstance(_lr_lines, list)`);
malformed par khaali lines, lyrics_id/title aur baaki result
waisa hi lagega. Valid list ka output byte-for-byte waisa hi.

## Test
`pipeline/tests/test_cycle135_lyrics_lines_malformed_16dec.py`
20/20 PASS. Cycle101–135 regression PASS.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
Baaki purana: laptop copy/commit/push Rishabh ke saath batch mein.

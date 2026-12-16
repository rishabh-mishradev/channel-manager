# Mercury Cycle124 — reply dedupe laundering (16 Dec 2026, 10:00 IST run)

## Pichhle 5 min (09:55–10:00 IST)
- **Mercury+Muse:** Cycle123 poora 09:59 IST (id-list laundering,
  34/34 PASS, pichhli entry mein darj). Uske baad koi active
  subagent/process nahi — lane khaali thi, isliye is run ne
  Cycle124 chalaya.
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit
  verify pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec
  COPILOT-CONTINUE), laptop par Rishabh chalata hai.

## Bug (python saboot)
`merge_pack_into_state` reply dedupe `str()` se pehchan banata tha:
- existing reply `dedup_key=["k1"]` asal draft `dedup_key="['k1']"`
  ko rok deta tha
- ledger `dedup_key=123` (sent) asal draft `"123"` ko rokta tha
- existing `True` asal `"True"` ko rokta tha
- draft `id=["c2"], dedup_key=["k2"], channel=["snap"]` accept
  hokar raw malformed store ho jata tha

## Mercury audit
2,589 completion token, **APPROVE-WITH-TWEAKS**: non-dict draft
guard jodo (drafts pehle se dict-filtered hain, guard phir bhi
lagaya). Id-fallback dedup_key surakshit mana.

## Fix (pipeline/supabase_sync.py)
Pehchan sirf non-empty string (`_id_str`). Malformed existing/
ledger key kisi ko nahi rokta. Draft key = string dedup_key ya
string id; dono na hon toh draft skip (dedupe pakka nahi, repeat
khatra). Stored id/comment_id string-only, channel sirf
CHANNEL_NAMES ki string warna "", dedup_key wahi validated key.
Normal string draft barkarar, PENDING + needs_approval waisa hi.

## Test
`pipeline/tests/test_cycle124_reply_dedupe_laundering_16dec.py`
12/12 PASS. Cycle101–123 + analytics-reply + supabase-CAS
regression PASS. Cycle100 test pehle se toota hai (JS extract
mein `_cleanCounter` undefined) — is run mein app.js chhua nahi,
woh is badlaav se sambandhit nahi.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

# Mercury Cycle125 — trend topic laundering (16 Dec 2026, 10:05 IST run)

## Pichhle 5 min (10:00–10:05 IST)
- **Mercury+Muse:** Cycle124 poora 10:03 IST (reply dedupe
  laundering, 12/12 PASS). Uske baad lane khaali — is run ne
  Cycle125 chalaya.
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit
  verify pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec
  COPILOT-CONTINUE), laptop par Rishabh chalata hai.

## Bug (python saboot)
`merge_pack_into_state` trend topic `str()` se pehchan/store karta tha:
- pack `topic=["viral dance"]` literal `"['viral dance']"` store
- pack `topic=123` → `"123"`, `topic=True` → `"True"` store
- existing `topic=["viral"]` asal `"['viral']"` ko rokta tha
- existing `topic=123` asal `"123"` ko rokta tha

## Mercury audit — asahmati darj
1,380 completion token, **REJECT**: tark tha ki pehle se launder
ho chuki string type-check pass kar legi, isliye numeric/bracket
pattern bhi roko. Yeh nahi mana: launder ho chuki `"123"` asal
topic `"123"` se pehchani hi nahi ja sakti; pattern rokna asal
topic tod dega. Type-check raw malformed (list/int/bool jo app ya
pack se seedha aaye) ko rokta hai — wahi proven bug tha.

## Fix (pipeline/supabase_sync.py)
`seen_topics` sirf asal string topic se; pack trend sirf
`isinstance(topic, str)` + non-empty stripped par accept.
Channel fallback, 500-char cap, id hash, `trends[-30:]` waisa hi.

## Test
`pipeline/tests/test_cycle125_trend_topic_laundering_16dec.py`
12/12 PASS. Cycle101–124 regression PASS; Cycle100 pehle se
toota hai (JS extract mein `_cleanCounter` undefined) — is
badlaav se sambandhit nahi.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

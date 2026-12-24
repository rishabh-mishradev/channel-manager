# Mercury Cycle126 — post title/text laundering (16 Dec 2026, 10:10 IST run)

## Pichhle 5 min (10:05–10:10 IST)
- **Mercury+Muse:** Cycle125 poora 10:07 IST (trend topic
  laundering, 12/12 PASS). Uske baad lane khaali — is run ne
  Cycle126 chalaya.
- **ChatGPT:** kuch nahi; teeno Think lane ~02:40 IST se
  cloud-browser sign-in par atki (Package 16/18 + RamTech kit
  verify pending), duplicate nahi bheja. Rishabh login chahiye.
- **Copilot:** koi naya output nahi (aakhiri nishaan 15 Dec
  18:13 UTC COPILOT-CONTINUE), laptop par Rishabh chalata hai.
- **Muse (alag se):** upar wala Mercury cycle chalana, fix
  lagana, test/regression — iske alawa koi alag kaam nahi.

## Bug (python saboot)
`merge_pack_into_state` posts hissa `str()` se pehchan/text banata tha:
- existing `title=["Hook | SnapBakchod"]` literal bankar asal post
  ko rok/rename karta tha; `id=123`/`True` → `"123"`/`"True"`
- `hook_line=["viral"]` dikhne wala title `"['viral'] | SnapBakchod"`
  ban jata tha; script/description/caption/source/media_url/
  thumbnail_url/analytics_note/hook_id bhi waisa hi launder hote the
- malformed `hash=["abc"]` prompt history mein jaakar
  `dict.fromkeys` par **crash** karta tha (test mein pakda gaya)

## Mercury audit
1,369 completion token, **APPROVE-WITH-TWEAKS**: cap kram, hash
fallback mein saaf headline hi use ho (pehle se waisa hi tha),
default headline ka dedupe saaf rakho (wahi title-dedupe lagta hai).

## Fix (pipeline/supabase_sync.py)
`titles`/`post_ids` sirf asal non-empty string se. `_str_field`
helper: pehla asal non-empty string field (control/bidi saaf),
malformed par agla fallback/default — headline chain
(hook_line→title→topic→"Nightly idea"), note, hook_id,
script/prompt, description, caption, source, media/thumbnail.
Hash/hook_id history aur post-id mein sirf asal string.
Normal string pack barkarar.

## Test
`pipeline/tests/test_cycle126_post_title_laundering_16dec.py`
12/12 PASS. Cycle101–125 regression PASS (Cycle100 pehle se
toota hai, is badlaav se sambandhit nahi).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

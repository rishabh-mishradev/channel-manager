# Mercury Cycle132 — channel unhashable crash (16 Dec 2026, 10:40 IST run)

## Pichhle 5 min (10:35–10:40 IST)
- **Mercury+Muse:** Cycle131 10:39 IST band (status/now malformed,
  20/20 PASS, regression 101–131 PASS; doc 10:39 IST). Uske baad lane
  khaali — is run ne Cycle132 chalaya (neeche).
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
Nightly pack prompt/trend ka `channel={"x":1}` ya `["snap"]` ho toh
`ch in CHANNEL_NAMES` TypeError (unhashable) deta tha aur poora
`merge_pack_into_state` gir jata tha — na post, na history, na usage
sync. Teen prompt jagah (format-guard, hook-history, post-creation)
+ trend channel jagah + `format_violation`/`_banned_terms` seedha
crash karte the.

## Mercury audit
1,929 completion token (low reasoning), **APPROVE-WITH-TWEAKS**.
Tweak apnayi: grep se saari channel jagah jaanchi — trend wali
chauthi crash jagah mili aur fix hui; reply-draft channel pehle se
isinstance-guarded tha. Logger-warning wali salah note ki — module
mein logger hai hi nahi, is chhote fix ke liye naya setup nahi joda.
Malformed prompt nightlyPrompts mein barkarar (unknown-string jaisa),
Mercury ne bhi yahi sahi mana.

## Fix (pipeline/supabase_sync.py)
- `_known_channel(ch)`: sirf asal string + CHANNEL_NAMES mein ho
  tabhi True.
- 7 jagah: `_banned_terms` (2), `format_violation`, merge_pack ke
  format-guard/hook-history/post/trend chaar site.
- Asal channel ka vyavhaar byte-for-byte waisa hi; unknown/malformed
  par post/hook nahi, trend snap fallback (purana), crash nahi.

## Test
`pipeline/tests/test_cycle132_channel_unhashable_16dec.py`
18/18 PASS. Cycle101–132 regression PASS (32 file).

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
Baaki purana: laptop copy/commit/push Rishabh ke saath batch mein.

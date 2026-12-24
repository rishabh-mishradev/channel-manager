# Mercury Cycle93 — _cleanPost field laundering (16 Dec 2026, 07:20 IST run)

## Bug (node reproduce)
Cycle91/92 ne SHA/destinations/approval_records laundering band kiya,
par `_cleanPost` fingerprint-bound baaki field ab bhi String()/case/
default se launder karta tha — malformed stored data asal approved
value ban jata tha, fingerprint genuine approval se mil jata tha:
- title/script/caption/description/source/musicSource/generation_kind
  `["Hello"]` jaisi array -> asal string
- media_url/thumbnail_url `[url]` -> url (safeMediaUrl ka String())
- channel `["snap"]`/`"SNAP"`/`"evil"` -> `"snap"` default
- rights `["green"]`/`"GREEN"` -> `"green"`; format `["long"]`/
  `"LONG"` -> `"short"`; scheduleDate/Time array -> asal tareekh/samaya
- status `["APPROVED"]`/`"approved"` -> `"APPROVED"` stage
- posted_url/posted_at array -> nakli POSTED saboot

## Mercury audit
5945 completion token; text/media/channel **critical**, rights/format
high, schedule medium, status low. Muse sudhaar: Mercury ka
CHANNELS mein `__invalid__` jodna UI mein chautha channel ghusa deta
(Object.entries(CHANNELS) har jagah), isliye channel sentinel +
unguarded `CHANNELS[p.channel].name` wali 9 jagah guard
(`"channel tay nahi"`); rights malformed par sentinel ki jagah
`"red"` (dikhai de, approve band, fingerprint mismatch); status
malformed par `"IDEA"`.

## Fix (app.js + deploy/app.js identical)
- `_cleanFpStr`: text field sirf asal string; absent/null/khaali par
  legacy fallback; baaki BOM+NUL sentinel (fingerprint "").
- `_cleanMediaUrlField`: media/video/audio/thumbnail URL waisa hi;
  sentinel dobara clean par bhi sentinel (idempotent).
- `_cleanChannelField`: exact channel key hi; absent/null/khaali par
  `"snap"`; baaki sentinel. `_cleanRightsField`: exact
  green/yellow/red; absent par yellow; baaki red.
  `_cleanFormatField`: exact long/short; absent par short; baaki
  sentinel. `_cleanStatusField`: exact stage hi, baaki IDEA.
- Schedule: non-string/whitespace/galat present value `""` nahi,
  sentinel (bina-schedule approval se nahi milega).
- posted_url/posted_at sirf asal string.
- Normal all-string valid post byte-identical, fingerprint barkarar.

## Test
`pipeline/tests/test_cycle93_clean_field_laundering_16dec.py` —
ALL PASS (dono copy, 45-45 case). Cycle91/92 harness extract mein
naye helper jode. Cycle80–92 regression PASS, node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

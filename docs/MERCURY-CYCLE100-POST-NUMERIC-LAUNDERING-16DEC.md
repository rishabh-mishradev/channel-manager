# Mercury Cycle100 — post numeric laundering (16 Dec 2026, 07:55 IST run)

## Bug (node reproduce, asal _cleanPost vyavhaar)
Cycle99 aiQueue band hua, par _cleanPost mein numeric `+x.field||0`
aur bache String() laundering bache the:
- views=[5000] → 5000, likes="999" → 999, flops=[3] → 3,
  retention=[80] → 80, revenue=[12345] → 12345,
  media_bytes=["999999"] → 999999, human_file_size=[777] → 777,
  subscribers=true → 1
- asar: verdict() views>=1000 par "Winner", flops>=3 par format-band
  salah, nakli revenue/analysis, media/human size nakli pehchan
- analysisNote=["nakli note"], created=["2020-01-01"] (nakli
  age/stuck hisaab), avg_view_duration=["9:59"],
  human_file_name=["asal.mp4"], human_file_type=["video/mp4"]
  String() se asal ban jate the

## Mercury audit
2963 completion token, high severity, verdict
**READY-WITH-CONDITIONS**: asal writers (CSV import, prompt,
backend python) hamesha number likhte hain, isliye numeric string
bhi malformed → 0; negative finite as-is, NaN/Infinity → 0.
Muse sudhaar: Mercury ka created malformed par today() sujhav nahi
liya — _ageDays sentinel par surakshit null deta hai aur sentinel
kharab saboot bachata hai (replies/trends created jaisa pattern);
today() sirf absent par.

## Fix (app.js + deploy/app.js identical)
- naya `_cleanNum`: sirf asal finite number, baaki sab 0 — saare
  numeric post field (views/likes/comments/shares/saves/retention/
  flops/watch_time_hours/avg_percentage_viewed/impressions/ctr/
  subscribers/subscribers_lost/revenue/media_bytes/human_file_size/
  human_file_last_modified)
- analysisNote/avg_view_duration/human_file_name/type
  `_cleanFpStr` (malformed sentinel, slice barkarar),
  created `_cleanFpStr(x.created, today())`
- normal post byte-identical, absent par purane default

## Test
`pipeline/tests/test_cycle100_post_numeric_laundering_16dec.py` —
ALL PASS (dono copy 5-5 + identical). Cycle90–99 regression PASS
(91–99 harness mein _cleanNum grab joda), node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane ~02:40 IST se cloud-browser sign-in par atki (Package
16/18 + RamTech kit verify pending, duplicate nahi); Copilot aakhiri
nishaan 15 Dec COPILOT-CONTINUE doc, laptop par Rishabh chalata hai.

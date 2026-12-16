# Mercury Cycle112 — cloudCfg laundering (16 Dec 2026, 09:00 IST run)

## Bug (grep saboot)
`cloudCfg` mein `String(s.url||"")` laundering tha: storage se
`url=["https://evil.example"]` asal URL ban jata tha, `url={}` →
"[object Object]", `url=123` → "123" — teeno default ko bypass karke
cloud/login call todte ya ghumate the. `url="http://…"` writer
(settings form) ki https shart ko bypass karta tha — login POST
wahi ja sakta tha. `anon=["key"]`/`{}` bhi launder hote the.
Writer hamesha trimmed string likhta hai, url khaali ya https.

## Mercury audit
3,503 completion token, **APPROVE-WITH-TWEAKS**: strict string type,
plain-object guard, https regex, per-field default fallback surakshit.
Tweak liya: regex case-insensitive (`/^https:\/\//i`).

## Fix (app.js + deploy/app.js identical)
Sirf plain-object `s`; url/anon sirf asal string (trim), url sirf
https par chalega, warna DEFAULT_CLOUD. Normal data jaisa tha waisa.

## Test
`pipeline/tests/test_cycle112_cloudcfg_laundering_16dec.py` — ALL PASS
33/33 (dono copy + identical; asal cloudCfg node mein: normal, khaali,
array/object/number url, http url, array/object anon, array/string-form
s, whitespace+uppercase HTTPS). Cycle101–111 regression ALL PASS,
node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga; is run mein koi browser window/active subagent nahi, aakhiri
activity 02:40 IST); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC
COPILOT-CONTINUE doc, laptop par Rishabh chalata hai — is run mein
koi naya Copilot output nahi.

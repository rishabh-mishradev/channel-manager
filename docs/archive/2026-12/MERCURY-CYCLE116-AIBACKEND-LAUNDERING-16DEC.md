# Mercury Cycle116 — aiBackendCfg laundering (16 Dec 2026, 09:20 IST run)

## Pichhle 5 min (09:15–09:20 IST)
Mercury+Muse Cycle115 (authCfg laundering) 09:15 run se 09:18:37 IST band
hua; uske baad koi worker active nahi tha (active subagent khaali).
ChatGPT: kuch nahi — 4 baje ke baad package-band aadesh + cloud-browser
sign-in par Package 16/18 + RamTech kit verify pending, duplicate nahi
bheja, aakhiri activity 02:40 IST. Copilot: koi naya output nahi (aakhiri
15 Dec 18:13 UTC COPILOT-CONTINUE doc), laptop par Rishabh chalata hai,
seedha route nahi. Isliye is run ne Cycle116 chalaya.

## Bug (node saboot)
`aiBackendCfg` stored JSON jaisa hai waisa lautata tha aur
`validBackendUrl` bina typeof jaanch `new URL(u)` karta tha:
stored `{"url":["https://evil.example/hook"]}` par array coercion se
validBackendUrl TRUE, UI "backend juda hai" dikhata tha, aur
`aiRouterAsk` ka `fetch(cfg.url)` usi pate par sawal + evidence saar
(login ho toh Bearer header ke saath) bhej deta tha. Writer (form submit,
ekmatra) hamesha `{url:trimmedString}` likhta hai, khaali string = band.

## Mercury audit
2,072 completion token, **APPROVE**: readers (ansAIRouter, aiRouterAsk,
renderAIBackendState, briefing) string-ya-khaali url se surakshit hain,
writer shape se mel khata hai, laundering nahi bacha. Optional tweak
(validBackendUrl ke andar trim) nahi liya — writer aur aiBackendCfg
dono pehle se trim karte hain.

## Fix (app.js + deploy/app.js identical)
Plain object hi chalega; url sirf asal string (trim karke), warna "";
ajnabi key bahar. `validBackendUrl` bhi non-string/whitespace par false.
Normal `{url:"https://…"}` / localhost http / `{url:""}` jaisa tha waisa.

## Test
`pipeline/tests/test_cycle116_aibackend_laundering_16dec.py` — ALL PASS
37/37 (dono copy + identical; asal aiBackendCfg+validBackendUrl node
mein: normal https/localhost, khaali, array/nested-array/object/number/
bool url, whitespace, trim, http-bahari, ajnabi key, top-level
array/string/number, kharab JSON, kuch stored nahi).
Cycle101–115 regression ALL PASS, node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

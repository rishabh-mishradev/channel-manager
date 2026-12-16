# Mercury Cycle113 — queue top-level laundering (16 Dec 2026, 09:05 IST run)

## Bug (node saboot)
`sanitizeQueue` mein plan Cycle110 mein strict ho gaya tha, par
top-level bacha tha: `text=["asal kaam"]` → "asal kaam" (filter bhi
`String(x.text||"")` se pass), `text=123` → "123",
`text={toString:()=>"nakli"}` → "nakli"; `when=["aaj"]`,
`kind=["feature"]`, `doneWhen` object se asal string; `ts=["123"]`
→ 123, `ts=true` → 1, `ts=-5`/`Infinity` jaisa tha waisa (Infinity
JSON mein null ban jata hai). Writer hamesha asal string text/when/
doneWhen, kind="feature", ts=Date.now() ya absent likhta hai.

## Mercury audit
2,583 completion token, **APPROVE-WITH-TWEAKS**: sirf asal string,
normal data barkarar. Tweaks liye: array-form item bhi bahar,
ts sirf integer 0..MAX_SAFE_INTEGER. kind allowlist nahi (forward
compat, Mercury ki salah). cleanId pehle se strict (Cycle94) —
Mercury ka sawal jaanch kar pakka kiya.

## Fix (app.js + deploy/app.js identical)
text sirf non-empty asal string (trim nahi, normal jaisa tha waisa),
when sirf string warna "", kind/doneWhen sirf non-empty string,
ts sirf integer 0..MAX_SAFE_INTEGER warna 0, array-form item bahar.

## Test
`pipeline/tests/test_cycle113_queue_laundering_16dec.py` — ALL PASS
27/27 (dono copy + identical; asal sanitizeQueue node mein: normal,
text array/number/toString/khaali, array-form item, when/kind/
doneWhen launder, ts array/string/true/negative/Infinity/fraction,
status). Cycle101–112 regression ALL PASS, node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga; is run mein koi active subagent/browser lane nahi, aakhiri
activity 02:40 IST); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC
COPILOT-CONTINUE doc, laptop par Rishabh chalata hai — is run mein
koi naya Copilot output nahi.

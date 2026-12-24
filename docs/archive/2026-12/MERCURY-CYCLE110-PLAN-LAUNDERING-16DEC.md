# Mercury Cycle110 — queue plan laundering (16 Dec 2026, 08:50 IST run)

## Bug (grep saboot)
`sanitizeQueue` mein plan spread tha (`{...x.plan,...}`) — import/sync
se aayi ajnabi key hamesha localStorage mein zinda rehti thi,
array-form plan `typeof []==="object"` se pass, `kaise="string"`
planFullText ka `.map` crash karta tha, `screen=["Pipeline"]` aur
`test=[123,null]` String()/map(String) se asal value ban jate the,
`name={}` "[object Object]" chhapta tha. Sirf screen/priority/test
normalize hote the, baaki 8 field bina jaanch.

## Mercury audit
2,567 completion token, **APPROVE-WITH-TWEAKS**: allowlist writer ke
saare 11 field cover karta hai, field-cleaning poora plan girane se
behtar, "" par reader surakshit. Tweak (shared constant/console.warn/
20–95 clamp) nahi liye — writer door hai, warn har load shor karega,
clamp badalna maujooda vyavhaar badlega; comment mein allowlist-sync
chetavni likhi hai.

## Fix (app.js + deploy/app.js identical)
Sirf plain-object plan (array reject); writer kram mein 11 field
allowlist (name, kyun, screen, channel, kaise, suraksha, test,
mehnat, priority, priorityLabel, raw); string field sirf asal string
warna ""; kaise/test sirf string tatva; priority clamp 0–100
barkarar. Normal plan jaisa tha waisa.

## Test
`pipeline/tests/test_cycle110_plan_laundering_16dec.py` — ALL PASS
19/19 (dono copy + identical; asal sanitizeQueue node mein: normal,
ajnabi key, array plan, kaise string, screen array, test tatva,
name object, priority clamp). Cycle101–109 regression ALL PASS,
node --check OK.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga; is run mein koi browser window khuli nahi thi, koi active
subagent nahi); Copilot ka aakhiri nishaan 15 Dec 18:13 UTC
COPILOT-CONTINUE doc, laptop par Rishabh chalata hai — is run mein
koi naya Copilot output nahi.

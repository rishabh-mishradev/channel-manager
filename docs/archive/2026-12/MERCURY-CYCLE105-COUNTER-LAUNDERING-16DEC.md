# Mercury Cycle105 — crash/retry counter laundering (16 Dec 2026, 08:25 IST run)

## Bug (grep saboot)
`migrate()` generation_jobs aur `_cleanPost()` dono
`crash_requeue_count`/`retry_count` raw pass karte the
(`===undefined?0:` ke alawa koi jaanch nahi) — `"0"`, `["0"]`,
`true`, `-5`, `1.5`, `null` migrate se zinda sync ho jate the.
Backend `pipeline/supabase_sync.py` fail-closed hai:
`_safe_counter` — None=0, asal int>=0 wahi, corrupt=cap 3
(`MAX_STALE_REQUEUE`, job blocked, fresh retry nahi).
JS mein corrupt ko 0 karna laundering hota: blocked job fresh
retry pa jata, backend ka fail-closed toot jata.

## Mercury audit
2130 completion token, medium-high severity, **Approve**:
helper python parity rakhta hai, bool handling sahi, post-level
counter par bhi surakshit (zyada se zyada cosmetic 3), float 2.0
divergence serialization par khatm (`JSON.stringify(2.0)="2"`).

## Fix (app.js + deploy/app.js identical)
`_cleanCounter(v)`: null/undefined → 0 (python None legacy),
asal int>=0 wahi (byte-identical, 99 jaisa bada bhi — cap se
upar backend block karega), baaki sab → 3. Chaaro jagah:
post crash/retry + job crash/retry.

## Test
`pipeline/tests/test_cycle105_counter_laundering_16dec.py` —
ALL PASS (dono copy 5-5 + identical). Cycle101/102/103/104
regression PASS, node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane cloud-browser sign-in par atki (Package 16/18 + RamTech
kit verify pending, duplicate nahi bheja — login Rishabh ke bina nahi
hoga); Copilot ka aakhiri nishaan 15 Dec COPILOT-CONTINUE doc, laptop
par Rishabh chalata hai — is run mein koi naya Copilot output nahi.

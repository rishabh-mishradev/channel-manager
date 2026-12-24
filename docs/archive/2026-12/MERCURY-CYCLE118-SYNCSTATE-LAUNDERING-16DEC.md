# Mercury Cycle118 — syncState laundering (16 Dec 2026, 09:30 IST run)

## Pichhle 5 min (09:25–09:30 IST)
Mercury+Muse Cycle117 (schedule-undo laundering) 09:25 run se
09:29:54 IST (doc mtime) band hua; uske baad koi worker active nahi
tha (active subagent khaali). ChatGPT: kuch nahi — 4 baje ke baad
package-band aadesh + cloud-browser sign-in par Package 16/18 +
RamTech kit verify pending, duplicate nahi bheja, aakhiri activity
02:40 IST. Copilot: koi naya output nahi (aakhiri 15 Dec 18:13 UTC
COPILOT-CONTINUE doc), laptop par Rishabh chalata hai, seedha route
nahi. Isliye is run ne Cycle118 chalaya.

## Bug (node saboot)
Health check `mgmtSyncState` raw parse karta tha:
- `{ok:"false",msg:"sync fail 403"}` / `{ok:["false"]}` — ok truthy,
  sync-fail health mein chhup jata tha.
- Stored `"x"` / `[]` / `123` — `!syncState.ok` true, jhoothi
  sync-fail dikkat khaali msg/when ke saath.
- `{ok:false,msg:{evil:1},when:{evil:1}}` — "[object Object]"
  dikkat text mein; `msg:["a","b"]` — "a,b" laundering.
Writer (setSyncState, ekmatra) hamesha boolean ok + string msg +
ISO when likhta hai; saare caller boolean literal dete hain.

## Mercury audit
2,913 completion token, **APPROVE**: koi asal writer record nahi
girega, non-boolean ok par null (haal pata nahi) sahi hai — "false"
ko coerce karna jhoothi dikkat ya chhupa fail dono de sakta hai,
reader surakshit (msg/when hamesha string).

## Fix (app.js + deploy/app.js identical)
Naya `loadSyncState` setSyncState ke paas: plain object + boolean ok
zaroori, warna null; msg/when sirf string warna khaali; ajnabi key
bahar. Health reader raw parse ki jagah `loadSyncState()` use karta
hai. Writer chhua nahi.

## Test
`pipeline/tests/test_cycle118_syncstate_laundering_16dec.py` — ALL
PASS 41/41 (dono copy + identical; asal function node mein: normal
fail/ok record, ok string/array/number/gayab, stored string/array/
number, msg/when object/array, ajnabi key, kharab JSON, dikkat sirf
asal ok=false par). Cycle101–117 regression ALL PASS, node --check
OK. (Cycle100 test pehle se toota hai — is change se sambandh nahi.)

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

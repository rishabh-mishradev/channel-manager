# Mercury Cycle120 — mgmtSyncBaseline/mgmtSyncBase laundering (16 Dec 2026, 09:40 IST run)

## Pichhle 5 min (09:35–09:40 IST)
Mercury+Muse Cycle119 (mgmtLastBackup laundering) 09:35 run se
09:38 IST (doc mtime) band hua; uske baad koi worker active nahi
tha. ChatGPT: kuch nahi — 4 baje ke baad package-band aadesh +
cloud-browser sign-in par Package 16/18 + RamTech kit verify
pending, duplicate nahi bheja, aakhiri activity 02:40 IST. Copilot:
koi naya output nahi (aakhiri 15 Dec 18:13 UTC COPILOT-CONTINUE
doc), laptop par Rishabh chalata hai, seedha route nahi. Isliye is
run ne Cycle120 chalaya.

## Bug (node saboot)
`syncOnce` `mgmtSyncBaseline` aur `mgmtSyncBase` raw parse karta
tha:
- Stored `{"rowId":"<rowId>","token":"t1","data":[]}` —
  `baseValid=true` (array bhi object hai). Dono taraf badla ho toh
  cloud adopt ruk jata, khaali base se three-way rebase hota, har
  alag key "dono badle" gin kar local jeet-ta, cloud edits dab
  jate (sirf note). Sahi raasta (base nahi) latest-wins + backup
  tha.
- `token:123` bhi baseValid pass kar jata tha.
- Baseline `"x"`/123/[]/junk tareekh — truthy kharaab record,
  dono-badle ginata tha (safe disha, par jhootha takraav).
Writer (ekmatra): `setBaseline` {local,cloud} ISO/"" aur
`setBaseSnap` {rowId, token string, data plain object}.

## Mercury audit
1,205 completion token, **APPROVE**: array/non-string token band,
baseline saaf, asal writer record (khaali string samet) nahi
girta, null par maujooda safe raaste.

## Fix (app.js + deploy/app.js identical)
Naye `loadSyncBaseline` (plain object, local/cloud string,
`_cleanUpdatedAt` se saaf, junk tareekh par null) aur
`loadSyncBase` (plain object, rowId non-empty string, token
string, data plain non-array object); kharaab record null —
baseline null = dono badle, base null = latest-wins + backup.
Writer chhua nahi.

## Test
`pipeline/tests/test_cycle120_syncbaseline_base_laundering_16dec.py`
— ALL PASS 53/53 (dono copy + identical; asal function node mein:
asal/khaali/offset-normalize record bacha, data=[] / bhara array /
token number / rowId khaali-number / data string-gayab / junk
tareekh / number-null field / array / string / gayab sab null).
Cycle101–119 regression ALL PASS, node --check OK. (Cycle100 test
pehle se toota hai — is change se sambandh nahi.)

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.

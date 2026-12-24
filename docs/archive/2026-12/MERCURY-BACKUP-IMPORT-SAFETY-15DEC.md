# Mercury backup-import safety draft (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya (Phase 8 apply batch chal raha hai).

## Gap (asal code se verify)
app.js importFile handler: bina confirm ke db badal deta tha, file size seema nahi,
imported postingFinalOk=true chup-chaap Final OK ON kar deta tha, APPROVED post +
approval_status/fingerprint/approval_records aur APPROVED/SENT/DONE replies purani
file se zinda ho jate the, _queue/_aiQueue/_flags bina shape jaanch save hote the,
maujooda data ki copy kahin nahi banti thi, save() updatedAt naya karke purane
backup ko sync mein cloud se aage kar sakta tha.

## Mercury rounds
- Round 1 (low, 24,697 token): dhaancha sahi. Chook: DRAFT status (STAGES mein
  nahi), approval_status/records/fingerprint nahi giraya, backup mein invent
  _queue global, saveQueue migrate se pehle (atomicity jhoothi), confirm
  validation se pehle, replies posted_url invent.
- Corrected round (low, 10,048 token): REJECT — loadDB/saveDB/importPost invent,
  poora API badal diya.
- Final patch Mercury dhaanche par Muse splice, asal anchor par.

## Final patch (app.js + deploy/app.js dono mein purana importFile handler badle)
- 10MB cap fail-closed, sanitize pehle, summary confirm, mgmtPreImportBackup
  (db+loadQueue+loadAIQueue+loadFlags) na bane toh import band.
- postingFinalOk import par hamesha false.
- Bina posted_url(http/https)+posted_at saboot ke APPROVED/POSTED -> READY,
  approval_status/fingerprint/records/approved_at saaf.
- Replies APPROVED/SENT/DONE -> PENDING. Queue array-of-objects, flags plain
  object, __proto__/constructor/prototype key drop. migrate pehle, apply baad
  mein. Input reset har raaste par.

Patch code: /tmp/importprobe/patch.js wala block (sanitizeImport + naya handler).
Apply samay asal app.js dobara padh kar splice, deploy/app.js dohrao, JS suite +
browser Settings import jaanch. Owner ko batana: import ke baad Final OK aur
approval dobara deni hogi — ye jaan-boojh kar hai.

## Test
/tmp splice probe 9/9 PASS (badi file, cancel, FinalOK+approval gira+backup,
posted saboot bacha, nakli posted_url gira, kharab queue par db same, replies
PENDING, proto drop, kharab JSON). Browser asal import NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein, shart upar wali. Kuch post/deploy/push/network nahi,
posting taale band.

# Mercury backup-export integrity draft (15 Dec 2026)

Asal pipeline apply NAHI kiya (Phase 9 apply batch chal raha hai). Posting taale band, kuch post/deploy/push/network/secrets nahi.

## Gap (asal code se verify)
- `app.js` export handler (~line 1416) backup JSON mein version/exported_at/checksum kuch nahi deta tha — aadhi/corrupt file import par pehchani nahi jati, purana backup naya samajh kar restore ho sakta tha.
- `mgmtLastBackup` click ke turant baad likh jata tha aur toast "Backup download ho gaya" — download cancel/fail par bhi 7-din chetaavni band, jhootha bharosa.
- `revokeObjectURL` poori `app.js` mein 0 baar — blob URL leak.
- Stringify fail (circular) par uncaught crash, koi toast nahi.
- Import safety draft pehle ban chuka hai (MERCURY-BACKUP-IMPORT-SAFETY-15DEC.md); ye draft sirf export side hai, import handler nahi chhua.

## Mercury rounds (low, max 65536, ek samay ek call)
- Round 1: 6,407 token, jawab aaya. Canonical sorted-key JSON + checksum + legacy pehchan sahi; apne test 13/13 PASS.
- Probe (asal `sha256Hex` extract karke) chook pakdi: `verifyBackupExport([])` legacy ok:true; `posts:"abc"` count 3; null queue crash; circular verify stack-overflow throw; `_export:"yes"` par 9 problems; mgmtLastBackup ka jhootha "safal download" daava.
- Corrected round: 20,529 token, REJECT — scope-regression: signature badal diya (flags/nowIso gayab), browser code mein `require('crypto')`, invent file `backup-export.js`/`handler.js`, `_export:'backup'` shape tod diya.
- Final neeche Muse splice hai (Mercury round 1 ke dhaanche par, probe chook sudhaari) — jhootha Mercury-credit nahi.

## Final patch (app.js + deploy/app.js dono, export handler ki jagah)
```javascript
/* Backup export integrity — _export metadata + checksum.
   mgmtLastBackup ka matlab "export file bani" hai, "download pakka
   complete hua" NAHI — browser download-complete ka saboot deta hi
   nahi. Toast isiliye sachha rakha hai. */
function _canonicalJson(value,seen){
 seen=seen||new Set();
 if(value===null||value===undefined)return "null";
 if(typeof value!=="object")return JSON.stringify(value);
 if(seen.has(value))throw new Error("circular data — backup nahi ban sakta");
 seen.add(value);
 let out;
 if(Array.isArray(value))out="["+value.map(v=>_canonicalJson(v,seen)).join(",")+"]";
 else out="{"+Object.keys(value).sort().map(k=>JSON.stringify(k)+":"+_canonicalJson(value[k],seen)).join(",")+"}";
 seen.delete(value);
 return out;
}
const _arrCount=v=>Array.isArray(v)?v.length:0;
function buildBackupExport(db,queue,aiQueue,flags,nowIso){
 if(!db||typeof db!=="object"||Array.isArray(db))throw new Error("db object chahiye");
 const q=Array.isArray(queue)?queue:[], aq=Array.isArray(aiQueue)?aiQueue:[];
 const payload={...db,_queue:q,_aiQueue:aq,_flags:(flags&&typeof flags==="object"&&!Array.isArray(flags))?flags:{}};
 const sha=sha256Hex(_canonicalJson(payload));
 return {_export:{app:"channel-manager",version:1,exported_at:String(nowIso||""),
  counts:{posts:_arrCount(db.posts),replies:_arrCount(db.replies),shayari:_arrCount(db.shayari),
   queue:q.length,aiQueue:aq.length},sha256:sha},...payload};
}
function verifyBackupExport(obj){
 try{
  if(!obj||typeof obj!=="object"||Array.isArray(obj))
   return {ok:false,problems:["backup object nahi hai"],legacy:false};
  if(!("_export" in obj))return {ok:true,problems:[],legacy:true};
  const exp=obj._export;
  if(!exp||typeof exp!=="object"||Array.isArray(exp))
   return {ok:false,problems:["_export shape galat hai"],legacy:false};
  const problems=[];
  if(exp.app!=="channel-manager")problems.push("app naam galat hai");
  if(exp.version!==1)problems.push("version samarthit nahi hai");
  if(typeof exp.exported_at!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/.test(exp.exported_at))
   problems.push("exported_at format galat hai");
  const payload={...obj}; delete payload._export;
  let sha=null;
  try{ sha=sha256Hex(_canonicalJson(payload)); }
  catch{ problems.push("data circular/corrupt hai"); }
  if(sha!==null&&sha!==exp.sha256)problems.push("checksum mismatch — file badli/kharab hai");
  const counts=(exp.counts&&typeof exp.counts==="object")?exp.counts:{};
  const actual={posts:_arrCount(payload.posts),replies:_arrCount(payload.replies),
   shayari:_arrCount(payload.shayari),queue:_arrCount(payload._queue),aiQueue:_arrCount(payload._aiQueue)};
  for(const k of Object.keys(actual))if(counts[k]!==actual[k])problems.push(k+" count mismatch");
  return {ok:problems.length===0,problems,legacy:false};
 }catch{ return {ok:false,problems:["backup jaanch fail"],legacy:false}; }
}
document.getElementById("exportBtn").addEventListener("click",()=>{
 try{
  const nowIso=new Date().toISOString();
  const exportObj=buildBackupExport(db,loadQueue(),loadAIQueue(),loadFlags(),nowIso);
  const check=verifyBackupExport(exportObj);
  if(!check.ok)throw new Error(check.problems.join(", "));
  const jsonStr=JSON.stringify(exportObj,null,2);
  JSON.parse(jsonStr);
  const url=URL.createObjectURL(new Blob([jsonStr],{type:"application/json"}));
  const a=document.createElement("a");
  a.href=url; a.download="channel-manager-backup-"+today()+".json"; a.click();
  setTimeout(()=>URL.revokeObjectURL(url),10000);
  try{ localStorage.setItem("mgmtLastBackup",nowIso); }catch{}
  toast("Backup file ban gayi — download hua ya nahi, jaanch lo");
 }catch(err){ toast("Backup nahi bana: "+String(err&&err.message||err)); }
});
```

Note: `postingFinalOk` export mein jaisa hai waisa rehta hai — import par use band karna import-safety draft ka kaam hai. Purane backup (bina `_export`) legacy pehchane jayenge, import tootein nahi. Koi secret/token export mein nahi joda gaya.

## Test (offline, asal sha256Hex ke saath)
```javascript
// Offline probe — asal sha256Hex app.js se extract karke joda jata hai.
let pass=0,fail=0;
const ok=(c,m)=>{ if(c){pass++;console.log("PASS",m);}else{fail++;console.log("FAIL",m);} };
const now="2026-12-15T07:30:00.000Z";
const db={posts:[{id:1,title:"शायरी reel"}],replies:[],shayari:[{id:2}],postingFinalOk:true};
const e1=buildBackupExport(db,["a"],[1,2],{kill:false},now);
const e2=buildBackupExport(db,["a"],[1,2],{kill:false},now);
ok(e1._export.sha256===e2._export.sha256,"checksum stable");
ok(verifyBackupExport(JSON.parse(JSON.stringify(e1))).ok,"round-trip verify ok");
const t=JSON.parse(JSON.stringify(e1)); t.posts[0].title="badla";
ok(!verifyBackupExport(t).ok,"tamper pakda");
ok(e1._export.counts.posts===1&&e1._export.counts.queue===1&&e1._export.counts.aiQueue===2,"counts sahi");
ok(verifyBackupExport(buildBackupExport({},[],[],{},now)).ok,"khaali db ok");
ok(verifyBackupExport({posts:[],_queue:[]}).legacy===true,"legacy pehchana");
ok(verifyBackupExport([]).ok===false,"array legacy nahi");
ok(buildBackupExport({posts:"abc"},[],[],{},now)._export.counts.posts===0,"string posts count 0");
ok(buildBackupExport({},null,null,null,now)._export.counts.queue===0,"null queue crash nahi");
const circ={_export:{app:"channel-manager",version:1,exported_at:now,counts:{},sha256:"x"}}; circ.self=circ;
ok(verifyBackupExport(circ).ok===false,"circular verify throw nahi");
ok(verifyBackupExport({_export:"yes",posts:[]}).problems.length===1,"_export string ek saaf problem");
let threw=false; try{ buildBackupExport(null,[],[],{},now); }catch{ threw=true; }
ok(threw,"null db saaf throw");
const circDb={posts:[]}; circDb.self=circDb;
threw=false; try{ buildBackupExport(circDb,[],[],{},now); }catch{ threw=true; }
ok(threw,"circular db saaf throw");
ok(e1.postingFinalOk===true,"postingFinalOk jaisa hai waisa");
console.log(pass+" pass, "+fail+" fail");
process.exit(fail?1:0);
```
Chalaya gaya: `node --check` OK, probe **14/14 PASS** (checksum stable, round-trip, tamper, counts, khaali db, legacy, array/string/null/circular/_export-shape probe case, postingFinalOk barkarar). Browser mein asal download NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein, shart: Phase 9 batch ke baad asal `app.js` dobara padh kar splice + `deploy/app.js` dohrana + JS suite + browser Settings export jaanch. Import-safety draft ke saath lage toh import par `verifyBackupExport` bulana hoga (legacy allow, checksum mismatch par confirm/block — faisla apply lane ka).

## Agla gap
Phase 9 apply ke baad media/audio novelty + SEV/MED-LOW + novelty-UI + Phase 8 dashboard + backup import/export apply lane, ya agla untouched gap.

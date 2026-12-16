# Mercury Phase 7 Bulk2 — Approval player, per-destination UI, caller wiring, ledger merge (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya (Phase 5 apply batch chal raha hai). Kuch post/upload/schedule/deploy/push/network/secrets nahi hua, posting taale band.

## Saar / sach
- Bulk1 padha: approval_core draft, per-destination shape `post.approval_records {"snap:youtube":{approved:true,fingerprint}}`, publishLedger dict, caller wiring/player/merge baaki.
- Asal code verify: app.js == deploy/app.js identical. Player pehle se hai (`mediaPlayerHTML` video YA audio, `songPackageHTML` long+teaser dono player+SHA+size+duration+lyrics), par video+audio dono ek saath nahi, onerror wajah nahi. Approval ek hi button hai, per-destination nahi. `_cleanPost` whitelist mein `approval_records` nahi (migrate mein udega), seed/migrate mein `postingLedger` nahi. `casRebase`/`_rebase_state` mein ledger merge nahi — dono taraf badle toh ek taraf ka attempting/outcome_unknown ud sakta hai. Nightly `generation_jobs.posting_plans(state,local_files=...)` chalata hai, `publish_decision` kahin call nahi hota.
- **Ledger faisla (Mercury round1 sahi):** asal ledger `state.postingLedger` LIST hai `[{post_id,platform,status,attempted_at,posted_url,media_id}]` (`_ledger/_ledger_entry/_already_posted`). Bulk1 `publishLedger` dict dusra store NAHI banega — woh sirf `duplicate_check` ke liye postingLedger se bana dict view hoga. Legacy dedup key `channel:platform:sha256-...` mein post_id hai hi nahi, usse entry banana jhooth hoga; aisi key merge mein nahi jayegi, note padega.
- Mercury round1 (26,181 token) chook: destinationsForPost mein channel=platform, `getPostForApproval/savePost`/server form route invent, `song_outputs.package` invent (asal long/teaser seedha), esc dobara define, `_cleanPost` key-loop (asal object literal), publish_decision tuple (asal dict), `state.postingLedger` attr, local_files bytes (asal path), posting_plans poora badal diya, legacy key split se post_id invent, test mein `pipeline.` import.
- Mercury corrected round (20,051 token) REJECT: Python ko JS bana diya (`generation_jobs.js`, `nightly.js`), approval_records array shape karke bulk1 shape tod diya, `_cleanPost/seed/migrate/casRebase` poora invent, publish_decision mein invent license gate. Sirf ledger faisla rakha.
- Final code Muse splice hai, /tmp isolated probe mein jaancha.

## Jaanch (offline, asal run, network guard ke saath)
- JS probe **8/8 PASS**: cleanApprovalRecords (strict approved, sha256- fingerprint, galat key gira), postDestinations (dedupe, platform fallback, both=band), per-destination isolation, stale fingerprint, ledger merge attempting na ude + posted jeete, player video+audio dono + onerror + esc.
- Python probe **6/6 PASS** socket guard network-zero: ledger merge rank, publishLedger view key `channel:platform:fp`, gate band par poster zero, persist fail par poster zero.
- Browser mein asal MP4/MP3 chalna NOT VERIFIED. Asal upload/reconciliation NOT VERIFIED, 17 Dec 2026 IST + Rishabh final OK se pehle hoga bhi nahi.

## Apply-ready hai ya nahi — shart ke saath haan, draft ke roop mein
- Apply batch mein app.js + deploy/app.js dono mein ek jaisa patch, JS suite + browser Approval tab jaanch lazmi.
- `publish_decision` dry_run hamesha True hai (bulk1) — wiring ke baad bhi asal posting nahi khulegi; dry-run payload pehle jaisa chalna chahiye, gate sirf allowed raaste par poster se pehle lage.
- Purani ek `approval_fingerprint` se per-destination record khud NAHI banana — owner ne per-destination haan nahi di, jhoothi approval hogi. Purane APPROVED post ko dobara per-destination approve karna padega, apply par owner ko batana hoga.
- Sab destination approve hon tabhi status APPROVED; ek reject = sirf wahi band, post READY rahe.

## Patch 1 — app.js + deploy/app.js: shape (anchor `_cleanPost`, `seed()`, `migrate(d)`)
```js
function cleanApprovalRecords(v){ if(!v||typeof v!=="object"||Array.isArray(v))return {};
 const out={}; for(const [k,r] of Object.entries(v)){
  if(!/^[a-z]+:(youtube|instagram)$/.test(k))continue;
  if(!r||typeof r!=="object"||Array.isArray(r))continue;
  if(r.approved!==true&&r.approved!==false)continue;
  const fp=String(r.fingerprint||""); if(!/^sha256-[0-9a-f]{64}$/.test(fp))continue;
  out[k]={approved:r.approved,fingerprint:fp,
   approved_at:String(r.approved_at||""),rejected_at:String(r.rejected_at||"")}; }
 return out; }
```
`_cleanPost` literal mein ek field: `approval_records:cleanApprovalRecords(x.approval_records),`
`seed()` mein `postingLedger:[],` aur `migrate(d)` mein `postingLedger:_objs(d.postingLedger),` (novelty wala pattern). `publishLedger` store nahi hoga.

## Patch 2 — player (anchor `mediaPlayerHTML`, `songPackageHTML`)
Video aur audio dono hon toh dono player (asal mein video jeet jata tha), har player par `onerror` se saaf wajah, SHA dikhao. `safeMediaUrl`/`esc`/poster barkarar. Song package long/teaser label + onerror, baaki barkarar.
```js
function mediaPlayerHTML(p){ const m=postMedia(p); let h="";
 const err=(el,msg)=>`onerror="this.nextElementSibling.textContent='${msg}'"`;
 if(m.video) h+=`<div class="media-preview"><video controls preload="metadata" playsinline src="${esc(m.video)}"${m.thumb?` poster="${esc(m.thumb)}"`:""} ${err("video","Video load nahi hua — net ya file jaancho")}></video><div class="meta"><a href="${esc(m.video)}" target="_blank" rel="noopener">Video kholo / download</a></div></div>`;
 if(m.audio) h+=`<div class="media-preview">${m.thumb&&!m.video?`<img class="media-thumb" src="${esc(m.thumb)}" alt="Thumbnail preview">`:""}<audio controls preload="metadata" src="${esc(m.audio)}" ${err("audio","Audio load nahi hua — net ya file jaancho")}></audio><div class="meta"><a href="${esc(m.audio)}" target="_blank" rel="noopener">Gaana kholo / download</a></div></div>`;
 if(h) return h+(p.asset_sha256?`<div class="meta">SHA: ${esc(p.asset_sha256)}</div>`:"");
 if(m.thumb) return `<div class="media-preview"><img class="media-thumb" src="${esc(m.thumb)}" alt="Thumbnail preview"></div>`;
 if(m.generic) return `<div class="media-preview"><a href="${esc(m.generic)}" target="_blank" rel="noopener">Media kholo (preview nahi ban paya)</a></div>`;
 return `<div class="media-empty">Media abhi nahi aaya — video/audio/thumbnail backend se aane par yahi dikhega. Bina dekhe approve karna hai toh warning par haan karna hoga.</div>`; }
```

## Patch 3 — per-destination approve/reject (anchor `renderApproval`, `approvePost`, `markApproved`)
```js
function postDestinations(p){ const ds=Array.isArray(p.destinations)?p.destinations.filter(d=>["youtube","instagram"].includes(d)):[];
 const out=[...new Set(ds)]; if(out.length)return out;
 return ["youtube","instagram"].includes(p.platform)?[p.platform]:[]; }
function refreshApprovalStatus(p){ const fp=approvalFingerprint(p);
 const recs=p.approval_records||{};
 const all=postDestinations(p).length&&postDestinations(p).every(pl=>{
  const r=recs[p.channel+":"+pl]; return r&&r.approved===true&&r.fingerprint===fp; });
 if(all&&fp){ p.status="APPROVED"; p.approval_status="approved";
  p.approval_fingerprint=fp; p.approved_at=new Date().toISOString();
  p.posting_status="pending_backend"; return true; }
 p.status="READY"; p.approval_status=""; return false; }
window.approveDestination=(id,platform)=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 if(p.rights==="red"){toast("Rights red hai, post band hai");return;}
 if(!postDestinations(p).includes(platform)){toast("Destination galat hai");return;}
 const fp=approvalFingerprint(p);
 if(!hasMedia(p)||!fp||!songPackageReady(p)){toast("Approval band — media ka exact SHA nahi hai. Pehle media aane do, bina dekhe approve nahi hoga.");return;}
 p.approval_records=p.approval_records||{};
 p.approval_records[p.channel+":"+platform]={approved:true,fingerprint:fp,
  approved_at:new Date().toISOString(),rejected_at:""};
 refreshApprovalStatus(p); save(); renderAll();
 toast(platform+" approved — post abhi nahi hua, posting backend karega"); };
window.rejectDestination=(id,platform)=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 if(!postDestinations(p).includes(platform)){toast("Destination galat hai");return;}
 p.approval_records=p.approval_records||{};
 p.approval_records[p.channel+":"+platform]={approved:false,
  fingerprint:approvalFingerprint(p)||"",approved_at:"",
  rejected_at:new Date().toISOString()};
 refreshApprovalStatus(p); save(); renderAll();
 toast(platform+" roka gaya — dusra destination jaisa tha waisa hai"); };
```
`renderApproval` mein ek Approve ki jagah har destination ki row: platform naam, haal (approved/rejected/stale — record fingerprint asal fingerprint se na mile toh stale), Approve/Reject button `onclick="approveDestination('${p.id}','youtube')"`, rights red/media na ho toh Approve disabled. Badlo/Roko barkarar.

## Patch 4 — ledger merge app (anchor `casRebase`)
```js
const LEDGER_RANK={blocked:0,failed:1,attempting:2,outcome_unknown:3,posted:4};
function mergePostingLedger(...lists){ const m=new Map();
 for(const list of lists) for(const e of Array.isArray(list)?list:[]){
  if(!e||typeof e!=="object"||!e.post_id||!["youtube","instagram"].includes(e.platform))continue;
  if(!(e.status in LEDGER_RANK))continue;
  const k=e.post_id+"\0"+e.platform, cur=m.get(k);
  if(!cur||LEDGER_RANK[e.status]>LEDGER_RANK[cur.status]||
     (LEDGER_RANK[e.status]===LEDGER_RANK[cur.status]&&!cur.posted_url&&e.posted_url))m.set(k,{...e}); }
 return [...m.values()]; }
```
`casRebase` key loop mein `postingLedger`/`publishLedger` skip karo, generation_jobs merge ke baad:
```js
result.postingLedger=mergePostingLedger(b0.postingLedger,l0.postingLedger,f0.postingLedger);
```
`publishLedger` result mein kabhi nahi. Legacy dedup key mile toh notes mein ginati, entry nahi banegi.

## Patch 5 — ledger merge backend (anchor `supabase_sync._rebase_state`)
```python
_LEDGER_RANK = {"blocked": 0, "failed": 1, "attempting": 2,
                "outcome_unknown": 3, "posted": 4}
def merge_posting_ledger(*lists):
    m = {}
    for lst in lists:
        for e in lst if isinstance(lst, list) else []:
            if not isinstance(e, dict):
                continue
            pid, plat, st = e.get("post_id"), e.get("platform"), e.get("status")
            if not pid or plat not in ("youtube", "instagram") or st not in _LEDGER_RANK:
                continue
            k = (pid, plat); cur = m.get(k)
            if cur is None or _LEDGER_RANK[st] > _LEDGER_RANK[cur["status"]] or (
                    _LEDGER_RANK[st] == _LEDGER_RANK[cur["status"]]
                    and not cur.get("posted_url") and e.get("posted_url")):
                m[k] = dict(e)
    return list(m.values())
```
`_rebase_state` key loop mein `postingLedger`/`publishLedger` skip, ant mein `result["postingLedger"] = merge_posting_ledger(base.get("postingLedger"), local.get("postingLedger"), fresh.get("postingLedger"))`, legacy publishLedger key ginati notes mein. `postingFinalOk` fresh niyam barkarar.

## Patch 6 — caller wiring (anchor `generation_jobs.posting_plans`, `nightly_run`)
- Signature: `def posting_plans(state, local_files=None, today=None, poster=None, persist=None):`
- Nightly ek line: `plans = generation_jobs.posting_plans(state, local_files=local_files, persist=client.upsert)`
- `allowed` True raaste par har platform poster call se pehle:
```python
from approval_core import publish_decision
_dec = publish_decision(post, {"channel": channel, "platform": _plat},
                        state, os.environ, now=_now_dt)
if not _dec.get("allowed"):
    entry[_plat] = {"status": "blocked",
                    "error": "publish_decision: " + str(_dec.get("wajah"))}
    continue  # poster call zero
```
  `duplicate_check` ko `publishLedger` dict view do jo `postingLedger` list se banta hai (key `channel:platform:fingerprint`), store sirf list.
- Attempting ledger append ke turant baad `persist(state)`; persist fail ho toh us platform ka poster mat chalao, entry blocked wajah ke saath (attempting entry barkarar, duplicate rok). Outcome ledger update (`_save_publish_result`/failed) ke baad phir `persist(state)`, fail ho toh entry mein `persist_error` saaf.
- Dry-run (`allowed` False) pehle jaisa: dry-run payload, network zero, ledger attempting nahi.

## Apply order / rollback
1. approval_core (bulk1) pipeline mein. 2. supabase merge. 3. generation_jobs gate+persist, nightly ek line. 4. app.js+deploy/app.js shape/player/UI/casRebase ek saath. 5. Offline tests + JS suite + browser Approval jaanch.
Rollback: wiring pehle revert, phir app patch, ledger data barkarar (postingLedger purana hi hai, approval_records naya field purane code mein migrate par udega — rollback se pehle backup).

## Bacha / NOT VERIFIED
- Browser asal MP4/MP3, asal upload, reconciliation saboot: NOT VERIFIED.
- Comment/DM approval UI, schedule stale seema (owner faisla), Phase 7 acceptance: baaki.
- Agla hissa: bulk1+2 apply batch (Phase 5 apply ke baad), phir laptop test + push + exact-SHA CI.

[PHASE7 BULK2 DRAFT COMPLETE]

# Mercury draft — Novelty dashboard app UI (15 Dec 2026)

Gap: Phase 3 novelty backend jud gaya (`pipeline/novelty_dashboard.py report(state)`), app.js seed/migrate mein `noveltyLedger/noveltyEvents/noveltyReservations` hain, par app mein novelty dashboard UI section nahi tha (apply-batch 8 report mein bacha likha tha). Ye draft usi ka hai. Asal pipeline/app apply NAHI kiya (Phase 4 apply batch chal raha hai).

## Mercury rounds aur chook
- Round 1 (8,616 token): coverage sirf `_fp` wali entry ginata tha (Python har entry ginata hai, legacy bhi), reason_code case-sensitive, `CHANNELS[channel]` prototype chook (`constructor` par crash), test mein `.call({db})` aur render-na-hone-wale reason par XSS assert — dono fail hote.
- Round 2 corrected (17,003 token): POORA REJECT — whatsapp/email channel, sqlite, `NoveltyDashboard` class, `getLedgerEntries` sab invent.
- Round 3 (8,649 token): asal channel par aaya par chook bachi — `window.db` (app ka `db` let-global hai, window par nahi), reason equality match (Python substring: `EXACT_DUPLICATE`/`NEAR_DUPLICATE` chhoot jaate), missing/null reason `'None'` bankar cleared nahi ginata, inline `style="width:"` + invent `.bar` class, test 4 mein ulta assert (unknown 2 phir 0), test 5 XSS assert render-na-hone-wali cheez par.
- Final code neeche Muse splice hai, upar ki sab chook sudhaari hui.

## Corrected code (app.js + deploy/app.js dono identical)
`renderPipeline` se pehle ye do function, aur asal line
`document.getElementById("pipelineBoard").innerHTML = backendStatusCard() +`
ko `... backendStatusCard() + noveltyDashboardCard() +` karo.

```js
function noveltyStats(state){
 const src=(state&&typeof state==="object"&&!Array.isArray(state))?state:{};
 const arr=k=>Array.isArray(src[k])?src[k]:[];
 const empty=()=>({last60_coverage:0,active_reservations:0,exact_blocked:0,near_held:0,cleared:0,generation_failures:0,expired_reservations:0,cas_conflicts:0,legacy_unverified:0,recheck_required:0});
 const out={}; Object.keys(CHANNELS).forEach(k=>out[k]=empty()); out.unknown=empty();
 const known=ch=>typeof ch==="string"&&Object.prototype.hasOwnProperty.call(CHANNELS,ch)?ch:"unknown";
 const plain=e=>!!e&&typeof e==="object"&&!Array.isArray(e);
 const rcOf=v=>{ if(v===null||v===undefined) return ""; try{return String(v).toUpperCase();}catch{return "";} };
 arr("noveltyLedger").forEach(e=>{ if(!plain(e))return; const s=out[known(e.channel)];
  if(s.last60_coverage<60)s.last60_coverage++;
  if(!(plain(e._fp)))s.legacy_unverified++; });
 arr("noveltyEvents").forEach(e=>{ if(!plain(e))return; const s=out[known(e.channel)]; const rc=rcOf(e.reason_code);
  if(e.event_type==="NOVELTY_CHECKED"){ if(rc.includes("EXACT"))s.exact_blocked++; else if(rc.includes("NEAR"))s.near_held++; else if(rc===""||rc.includes("CLEAR"))s.cleared++; }
  else if(e.event_type==="NOVELTY_RESERVED"){ if(rc.includes("NEAR"))s.near_held++; }
  else if(e.event_type==="GENERATION_FAILED")s.generation_failures++;
  else if(e.event_type==="RESERVATION_EXPIRED")s.expired_reservations++;
  if(rc.includes("CAS")||rc.includes("CONFLICT"))s.cas_conflicts++;
  if(rc.includes("RECHECK"))s.recheck_required++; });
 arr("noveltyReservations").forEach(r=>{ if(!plain(r))return;
  if(r.status==="RESERVED"||r.status==="GENERATING")out[known(r.channel)].active_reservations++; });
 return out;
}
function noveltyDashboardCard(state=db){
 const st=noveltyStats(state);
 const any=Object.values(st).some(s=>Object.values(s).some(n=>n>0));
 if(!any)return `<div class="card"><h3>Novelty — repeat jaanch</h3><div class="meta">Abhi novelty data nahi hai — pehli generation ke baad yahan haal dikhega.</div></div>`;
 const warn=(n,label,cls)=>n>0?` <span class="tag ${cls}">${label}: ${n}</span>`:"";
 const rows=Object.keys(CHANNELS).map(k=>{ const s=st[k];
  return `<div class="meta"><b>${esc(CHANNELS[k].name)}</b> — coverage ${s.last60_coverage}/60 • active ${s.active_reservations} • exact ${s.exact_blocked} • near ${s.near_held} • clear ${s.cleared}${warn(s.generation_failures,"fail","red")}${warn(s.expired_reservations,"expired","yellow")}${warn(s.cas_conflicts,"CAS","red")}${warn(s.recheck_required,"recheck","yellow")}${warn(s.legacy_unverified,"legacy","yellow")}</div>`; }).join("");
 const u=st.unknown; const uAny=Object.values(u).some(n=>n>0);
 return `<div class="card"><h3>Novelty — repeat jaanch</h3>${rows}${uAny?`<div class="meta"><span class="tag red">Unknown channel data: coverage ${u.last60_coverage}, exact ${u.exact_blocked}, near ${u.near_held}</span></div>`:""}</div>`;
}
```

## Jaanch (offline, asal run)
- /tmp probe 8/8 PASS: khaali haal, substring+case+missing-reason ginati, cap 60, malformed/prototype/unknown, non-array field, channel-naam XSS escape, onclick/inline-style nahi + unknown warning, default `db` param.
- Wahi fixture Python `novelty_dashboard.report()` par chalaya — JS aur Python ginati ekdum mili (coverage 2, legacy 1, exact 1, near 2, cleared 2, fail 1, expired 1, CAS 1, recheck 1, active 2).
- Asal app.js ki /tmp copy par splice + renderPipeline patch karke `node --check` SYNTAX_OK. Asal file chhui nahi.

## Apply-ready?
Haan draft ke roop mein, shart: Phase 4 batch ke baad asal app.js dobara padh kar splice (file parallel badal rahi hai), deploy/app.js dohrao, JS suite chalao, browser mein Pipeline tab dekho. Read-only card hai — override/posting button nahi, posting taale band. NOT VERIFIED: browser load, asal nightly data par dikhawat.

Agla gap: Phase 4 apply ke baad iska + SEV/MED-LOW draft ka apply lane, ya agla untouched gap.

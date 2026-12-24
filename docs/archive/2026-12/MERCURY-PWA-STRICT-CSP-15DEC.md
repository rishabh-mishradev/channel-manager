# Mercury strict CSP draft — inline script/onclick/style refactor (15 Dec 2026)

Gap: docs/MERCURY-PWA-HASHPIN-CSP-S1-15DEC.md ki imaandaar kami — CSP mein 'unsafe-inline' tha. Exact inventory (asal code, 15 Dec): index.html mein 2 inline script (head beforeinstallprompt+SW register, body-end more-sheet delegation), 0 inline handler, 0 style attr; app.js generated HTML mein 28 onclick, 15 style= attr, 0 doosre on* handler, 0 eval/new Function, javascript: sirf comment mein. Root/deploy mirror byte-identical. Refactor bada nahi nikla — poora draft splice par verify hua, asal pipeline apply NAHI kiya.

Mercury kul 28,800 + 10,958 + 13,448 = 53,206 token, 3 round. Chook pakdi: round1 CSP meta adhoora (sirf script/style), delegation prototype-unsafe (data-action="constructor" inherited function), MutationObserver progress, test meta-regex single-quote par toot-ta; round2 handler poora invent (skipCurrent/stepJob/channel-card — kuch exist nahi karta) reject; round3 'channel snap' typo + togglePause channel allowlist gayab + meta regex phir galat. Muse splice par sudhaara: meta=header minus frame-ancestors, null-prototype map + hasOwnProperty, channel allowlist snap/ramtech/editing, syncProgressBars renderDashboard ke ant mein, test regex content="([^"]*)".

## Muse verification (/tmp splice copy, asal pipeline apply NAHI)
- 28/28 onclick -> data-action (24 action), 15/15 style= -> classes/data-pct, 2/2 inline script -> boot.js. Splice mein onclick= 0, style= 0, inline script 0.
- tests/strict-csp.test.js splice par 7/7 PASS; asal current code par 0/7 FAIL (pin sach mein pakadta hai).
- Delegation behaviour probe PASS: constructor/toString action ignore, galat channel/step-delta/generate-kind ignore, sahi togglePause/stepPost(-1)/generateForPost(reel)/seoToPipeline(snap) chale.
- Poori JS suite splice par PASS: app-cas 10/10, auth-refresh 6, chotu 24, generate-lifecycle 6/6, mercury-bughunt 18, quality100 110/110, tab-qa 28/28 (check3 ka mgmt-v18 assert v19 karne par — apply mein woh ek line badalni hai).
- IMAANDAAR KAMI: asal browser mein strict CSP ke saath page load test nahi hua (offline vm/static jaanch hai); purana cached index strict header ke neeche inline script block karega, isliye apply order do kadam ka hai (neeche). Hash-pin draft (pichhla) lage toh gen-cache-version PRECACHE_FILES mein boot.js jodna hai aur sw.js usi roop mein milega — dono draft ek saath apply karte samay mgmt-v19 wala bump hash-pin se supersede hoga.

## Apply order (do kadam, old-cache suraksha)
1. Pehle refactor deploy karo PURANE CSP ke saath: boot.js + index (meta bina) + app.js + styles.css + sw.js mgmt-v19 + mirrors + tab-qa v19 assert. SW update se naya index cache mein aayega.
2. Phir strict CSP flip karo: _headers strict line + index meta + mirrors. Ulta order purane cached index ke inline script block kar dega.
Ek hi deploy mein dono karna ho toh _headers no-cache index + SW bump par bharosa hai, par do-kadam hi safe hai.

## 1. boot.js (new, root+deploy mirror; index head mein inline script ki jagah <script src="boot.js"></script>, body-end inline script hatao)
```js
/* boot.js — head mein load, strict-CSP safe bootstrap (inline script ki jagah) */
window.__installPrompt=null;
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();window.__installPrompt=e;var b=document.getElementById('installBtn');if(b)b.hidden=false;});
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(function(){});}
document.addEventListener('DOMContentLoaded',function(){
 document.addEventListener('click',function(e){
  var s=document.getElementById('moreSheet'); if(!s)return;
  if(e.target.closest&&e.target.closest('#moreBtn')){s.hidden=!s.hidden;return;}
  if(e.target.closest&&e.target.closest('#moreClose')){s.hidden=true;return;}
  if(e.target===s){s.hidden=true;return;}
  if(e.target.closest&&e.target.closest('.more-grid [data-tab]')){s.hidden=true;}
 });
});
```
app.js bottom par SW register + beforeinstallprompt duplicate hai — register idempotent hai, doosra listener wahi __installPrompt set karta hai, harmless. boot.js early listener pakka rakhta hai.

## 2. Strict CSP
_headers exact line:
```
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https: data: blob:; media-src 'self' https: blob:; connect-src 'self' https://*.supabase.co; font-src 'self' data:; worker-src 'self'; manifest-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'
```
index.html meta (head mein, stylesheet/boot se pehle):
```html
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https: data: blob:; media-src 'self' https: blob:; connect-src 'self' https://*.supabase.co; font-src 'self' data:; worker-src 'self'; manifest-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'">
```
sw.js: const CACHE="mgmt-v19"; aur FILES mein "app.js" ke baad "boot.js" jodo.

## 3. app.js — 28 onclick -> data-action
Har button: type="button" joda, id esc() se attribute mein (purane onclick mein p.id bina esc tha — ye sudhaar bhi hai). Mapping: togglePause data-id=esc(k); resumeWaitingJob data-id=esc(j.id); togglePostingFinalOk; sync (purana document.getElementById('syncBtn').click()); stepPost data-id=esc(p.id) data-arg=-1/1; generateForPost data-arg=reel/song_reel/thumbnail; copyPostPack/delPost/approvePost data-id=esc(p.id) (approve par disabled barkarar); movePost data-arg=SCRIPT/IDEA; autoDraft/copyReply/editReply/approveReply/doneReply data-id=esc(r.id); fillMetrics/markFlop/markWinner data-id=esc(p.id); trendToPipeline/delTrend data-id=esc(t.id); useShayari/delShayari data-id=esc(s.id); copySeo; seoToPipeline data-arg=esc(ch).
Delegation handler (window.seoToPipeline assignment ke baad, Tabs section se pehle):
```js
/* Delegated action dispatch — inline onclick ki jagah, prototype-safe allowlist */
const ACTION_HANDLERS = Object.assign(Object.create(null), {
  togglePause: (el) => { const k=el.getAttribute('data-id'); if(['snap','ramtech','editing'].includes(k)) window.togglePause(k); },
  resumeWaitingJob: (el) => { const id=el.getAttribute('data-id'); if(id) resumeWaitingJob(id); },
  togglePostingFinalOk: () => togglePostingFinalOk(),
  sync: () => { const b=document.getElementById('syncBtn'); if(b) b.click(); },
  stepPost: (el) => { const id=el.getAttribute('data-id'); const d=Number(el.getAttribute('data-arg')); if(id&&(d===-1||d===1)) window.stepPost(id,d); },
  generateForPost: (el) => { const id=el.getAttribute('data-id'); const kind=el.getAttribute('data-arg'); if(id&&['reel','song_reel','thumbnail'].includes(kind)) window.generateForPost(id,kind); },
  copyPostPack: (el) => { const id=el.getAttribute('data-id'); if(id) window.copyPostPack(id); },
  delPost: (el) => { const id=el.getAttribute('data-id'); if(id) window.delPost(id); },
  approvePost: (el) => { const id=el.getAttribute('data-id'); if(id) window.approvePost(id); },
  movePost: (el) => { const id=el.getAttribute('data-id'); const stage=el.getAttribute('data-arg'); if(id&&['SCRIPT','IDEA'].includes(stage)) window.movePost(id,stage); },
  autoDraft: (el) => { const id=el.getAttribute('data-id'); if(id) window.autoDraft(id); },
  copyReply: (el) => { const id=el.getAttribute('data-id'); if(id) window.copyReply(id); },
  editReply: (el) => { const id=el.getAttribute('data-id'); if(id) window.editReply(id); },
  approveReply: (el) => { const id=el.getAttribute('data-id'); if(id) window.approveReply(id); },
  doneReply: (el) => { const id=el.getAttribute('data-id'); if(id) window.doneReply(id); },
  fillMetrics: (el) => { const id=el.getAttribute('data-id'); if(id) window.fillMetrics(id); },
  markFlop: (el) => { const id=el.getAttribute('data-id'); if(id) window.markFlop(id); },
  markWinner: (el) => { const id=el.getAttribute('data-id'); if(id) window.markWinner(id); },
  trendToPipeline: (el) => { const id=el.getAttribute('data-id'); if(id) window.trendToPipeline(id); },
  delTrend: (el) => { const id=el.getAttribute('data-id'); if(id) window.delTrend(id); },
  useShayari: (el) => { const id=el.getAttribute('data-id'); if(id) window.useShayari(id); },
  delShayari: (el) => { const id=el.getAttribute('data-id'); if(id) window.delShayari(id); },
  copySeo: () => window.copySeo(),
  seoToPipeline: (el) => { const ch=el.getAttribute('data-arg'); if(['snap','ramtech','editing'].includes(ch)) window.seoToPipeline(ch); }
});
document.addEventListener('click', function(e){
  const el = e.target && e.target.closest ? e.target.closest('[data-action]') : null;
  if(!el) return;
  const action = el.getAttribute('data-action');
  if(!action || !Object.prototype.hasOwnProperty.call(ACTION_HANDLERS, action)) return;
  ACTION_HANDLERS[action](el);
});
```

## 4. app.js — 15 style= -> classes
styles.css ant mein jodo:
```css
.mt-6{margin-top:6px}
.mt-8{margin-top:8px}
.mt-10{margin-top:10px}
.pre-line{white-space:pre-line}
.text-red{color:var(--red)}
.overflow-x-auto{overflow-x:auto}
.progress i{width:0}
```
Replacements: progress width -> <div class="progress" data-pct="${pct}"><i></i></div> + syncProgressBars() renderDashboard mein channelCards ke baad (CSSOM style-src se block nahi hota); margin-top 6/8/10 -> mt-6/mt-8/mt-10; white-space:pre-line -> pre-line; color:var(--red) -> text-red; overflow-x:auto -> overflow-x-auto.
```js
function syncProgressBars(){ document.querySelectorAll('#channelCards .progress[data-pct]').forEach(function(bar){ var raw=Number(bar.getAttribute('data-pct')); var pct=Number.isFinite(raw)?Math.min(100,Math.max(0,raw)):0; var inner=bar.querySelector(':scope > i'); if(inner)inner.style.width=pct+'%'; }); }
```

## 5. tests/strict-csp.test.js (new)
```js
"use strict";
/* Strict CSP jaanch — inline script/onclick/style band, delegation allowlist.
   Chalao: node tests/strict-csp.test.js */
const fs=require("fs"),path=require("path"),assert=require("assert");
const ROOT=path.resolve(__dirname,".."),DEPLOY=path.join(ROOT,"deploy");
const read=f=>fs.readFileSync(path.join(ROOT,f),"utf8");
let pass=0,fail=0;
const t=(name,fn)=>{try{fn();console.log("PASS "+name);pass++;}catch(e){console.log("FAIL "+name+": "+e.message);fail++;}};
const index=read("index.html"),app=read("app.js"),headers=read("_headers"),sw=read("sw.js");
const headerCsp=(headers.match(/Content-Security-Policy:\s*([^\n]+)/)||[])[1].trim();
const metaCsp=(index.match(/<meta http-equiv="Content-Security-Policy" content="([^"]*)">/)||[])[1];
const dirs=s=>s.split(";").map(x=>x.trim()).filter(Boolean);
t("meta CSP = header minus frame-ancestors",()=>{assert(metaCsp,"meta missing");assert.deepStrictEqual(dirs(metaCsp),dirs(headerCsp).filter(d=>!d.startsWith("frame-ancestors")));});
t("script-src/style-src strict, unsafe band",()=>{assert(!/unsafe-inline|unsafe-eval/.test(headerCsp+metaCsp));assert(dirs(headerCsp).includes("script-src 'self'"));assert(dirs(headerCsp).includes("style-src 'self'"));});
t("index: inline script/handler/style zero, boot relative",()=>{assert(!/<script(?![^>]*src=)[^>]*>/i.test(index));assert(!/\son[a-z]+\s*=\s*"/i.test(index));assert(!/\sstyle\s*=\s*"/i.test(index));assert(index.includes('<script src="boot.js"></script>'));});
t("app: onclick/style attr/eval zero (comment false-positive nahi)",()=>{assert(!/\son[a-z]+\s*=\s*"/i.test(app),"inline handler");assert(!/\sstyle\s*=\s*"/i.test(app),"style attr");assert(!/\beval\s*\(|new Function\s*\(/.test(app));});
t("sw mgmt-v19 + boot precache",()=>{assert(sw.includes('const CACHE="mgmt-v19";'));assert(sw.includes('"boot.js"'));});
t("mirrors byte-identical",()=>{for(const f of["index.html","app.js","_headers","sw.js","boot.js","styles.css"])assert(fs.readFileSync(path.join(ROOT,f)).equals(fs.readFileSync(path.join(DEPLOY,f))),f);});
t("ACTION_HANDLERS keys == data-action dono taraf",()=>{
 const block=app.match(/ACTION_HANDLERS = Object\.assign\(Object\.create\(null\), \{([\s\S]*?)\n\}\);/);
 assert(block,"map missing");
 const keys=[...block[1].matchAll(/^  (\w+):/gm)].map(m=>m[1]);
 const used=[...new Set([...app.matchAll(/data-action="([^"]+)"/g)].map(m=>m[1]))];
 assert.strictEqual(keys.length,24,"keys "+keys.length);
 assert.deepStrictEqual([...keys].sort(),[...used].sort());
});
console.log(`strict-csp.test: ${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
```

Posting taale band, kuch post/deploy/push/network/secrets nahi hua. Agla gap: do-kadam apply + asal browser strict-CSP load jaanch (deploy ke baad), phir hash-pin draft ke saath mila kar PRECACHE mein boot.js.

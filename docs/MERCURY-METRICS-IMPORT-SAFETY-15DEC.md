# Mercury draft — metrics import numeric/file safety (15 Dec 2026)

Draft only — asal pipeline apply NAHI kiya (batch15 apply chal raha hai). Posting taale band, kuch post/deploy/push/network nahi hua.

## Gap (asal code par verify)
- `_metricNum('-5')` = -5, negative views purana number overwrite karta tha; `0x10`=16, `1e9` bhi chalta tha.
- `1.2K` / `3M` / `1.5 lakh` null ho jaate the.
- retention/avg_percentage_viewed/ctr 150% save ho jaata tha.
- JSON `{"posts":123}` par importMetrics crash (rows not iterable), `{"posts":"x"}` akshar ghumta tha.
- File size seema nahi thi; avg_view_duration bina jaanch kitna bhi lamba save hota tha.
- Duplicate CSV header (title,views,title) par dusra pehle ko overwrite karta tha.

## Mercury rounds (low, ek samay par ek call, max 65536)
- Round 1: 11,002 token. Dhaancha sahi, chook: `window.fillMetrics` adhoora kata (note/status/save gayab), duration regex 1:99 maan leta tha, test file mein paste-placeholder tha.
- Corrected round: 20,025 token, REJECT scope-regression — naya API invent (`_parseDuration`, COUNT_FIELDS alag dhaancha), `45%` retention tod diya, asal naam/signature nahi rakhe.
- Final neeche wala code Mercury round-1 dhaanche par Muse splice hai, jhootha Mercury-done nahi. fillMetrics chhua nahi jayega.

## Sudhra code (app.js parseCSV se importMetrics tak splice, deploy/app.js dohrana)
```javascript
function parseCSV(text){
 const src=String(text||"").replace(/^\uFEFF/,"");
 const firstLine=src.split(/\r\n|\r|\n/,1)[0]||"";
 const delim=(firstLine.split("\t").length>firstLine.split(",").length)?"\t"
  :(firstLine.split(";").length>firstLine.split(",").length)?";":",";
 const rows=[]; let row=[],field="",inQ=false;
 for(let i=0;i<src.length;i++){ const ch=src[i];
  if(inQ){ if(ch==='"'){ if(src[i+1]==='"'){ field+='"'; i++; } else inQ=false; }
   else field+=ch; }
  else if(ch==='"'&&field==="") inQ=true;
  else if(ch===delim){ row.push(field); field=""; }
  else if(ch==="\r"||ch==="\n"){ if(ch==="\r"&&src[i+1]==="\n") i++;
   row.push(field); field=""; if(row.some(v=>String(v).trim()!=="")) rows.push(row); row=[]; }
  else field+=ch; }
 row.push(field); if(row.some(v=>String(v).trim()!=="")) rows.push(row);
 if(rows.length<2) return [];
 const head=rows[0].map(h=>String(h).trim());
 return rows.slice(1).map(vals=>{ const o={}; head.forEach((h,i)=>{ if(!(h in o)) o[h]=vals[i]!==undefined?vals[i]:""; }); return o; });
}
/* YouTube Studio asal header + purane chhote header, dono ek map se */
const CSV_HEADER_MAP={
 "video title":"title","title":"title","video":"title","content":"title","video name":"title",
 "views":"views","likes":"likes","comments":"comments","shares":"shares","saves":"saves",
 "watch time (hours)":"watch_time_hours","watch time hours":"watch_time_hours","watch_time_hours":"watch_time_hours",
 "average percentage viewed (%)":"avg_percentage_viewed","average percentage viewed":"avg_percentage_viewed",
 "avg percentage viewed (%)":"avg_percentage_viewed","retention":"retention","avg_percentage_viewed":"avg_percentage_viewed",
 "average view duration":"avg_view_duration","avg_view_duration":"avg_view_duration",
 "impressions":"impressions","impressions click-through rate (%)":"ctr",
 "impressions click-through rate":"ctr","click-through rate (%)":"ctr","ctr":"ctr","ctr (%)":"ctr",
 "subscribers":"subscribers","subscribers gained":"subscribers","subscribers lost":"subscribers_lost",
 "estimated revenue (usd)":"revenue","your estimated revenue (usd)":"revenue",
 "estimated revenue":"revenue","revenue":"revenue","revenue (usd)":"revenue",
 "video publish time":"publish_time","publish time":"publish_time","date":"publish_time",
 "channel":"channel","channel name":"channel","platform":"platform"};
function mapMetricsRow(row){ const out={};
 for(const [k,v] of Object.entries(row||{})){
  const key=CSV_HEADER_MAP[String(k).trim().toLowerCase().replace(/^\uFEFF/,"")]
   ||(/revenue/.test(String(k).toLowerCase())?"revenue":null);
  if(key&&out[key]===undefined) out[key]=v; }
 return out; }
const _metricNum=v=>{ if(v===undefined||v===null||typeof v==="boolean") return null;
 const s=String(v).trim().replace(/[,\s%₹$]/g,"");
 if(s===""||s==="-") return null;
 const m=/^(\d+(?:\.\d+)?)(k|m|b|lakh|crore)?$/i.exec(s); if(!m) return null;
 let n=parseFloat(m[1]); const suf=(m[2]||"").toLowerCase();
 if(suf==="k")n*=1e3; else if(suf==="m")n*=1e6; else if(suf==="b")n*=1e9;
 else if(suf==="lakh")n*=1e5; else if(suf==="crore")n*=1e7;
 return Number.isFinite(n)?n:null; };
const _METRIC_PERCENT=new Set(["retention","avg_percentage_viewed","ctr"]);
const _METRIC_COUNT=new Set(["views","likes","comments","shares","saves","impressions","subscribers","subscribers_lost"]);
const _metricDuration=v=>{ const s=String(v||"").trim();
 if(/^\d+$/.test(s)) return s;
 if(/^\d{1,3}:[0-5]\d$/.test(s)||/^\d+:[0-5]\d:[0-5]\d$/.test(s)) return s;
 return ""; };
/* MED-10 (dono draft milan): channel naam/code, platform aur publish date se
   disambiguate; duplicate title bina saboot ambiguous skip, pehla match
   chup-chaap nahi; ek post ek import mein ek hi baar (seen). */
function _metricChannel(v){ const s=String(v||"").trim().toLowerCase(); if(!s) return "";
 if(Object.prototype.hasOwnProperty.call(CHANNELS,s)) return s;
 for(const [k,c] of Object.entries(CHANNELS)) if(c.name.toLowerCase()===s) return k;
 const flat=s.replace(/[^a-z]/g,"");
 if(flat.startsWith("snapbakchod")||flat==="bakchod"||flat==="snap") return "snap";
 if(flat.startsWith("ramtech")) return "ramtech";
 if(flat.startsWith("framewala")||flat==="editing"||flat==="edit") return "editing";
 return ""; }
function _metricPlatform(v){ const s=String(v||"").trim().toLowerCase();
 if(["youtube","yt"].includes(s)) return "youtube";
 if(["instagram","insta","ig"].includes(s)) return "instagram";
 return ""; }
function _metricDate(v){ const s=String(v||"").trim(); if(!s) return "";
 const iso=_cleanScheduleDate(s.slice(0,10)); if(iso) return iso;
 const months={jan:1,feb:2,mar:3,apr:4,may:5,jun:6,jul:7,aug:8,sep:9,sept:9,oct:10,nov:11,dec:12};
 let m=/^(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})$/.exec(s);
 if(m&&months[m[2].slice(0,4).toLowerCase()]||m&&months[m[2].slice(0,3).toLowerCase()])
  return _cleanScheduleDate(m[3]+"-"+String(months[m[2].slice(0,4).toLowerCase()]||months[m[2].slice(0,3).toLowerCase()]).padStart(2,"0")+"-"+String(m[1]).padStart(2,"0"));
 m=/^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$/.exec(s);
 if(m&&(months[m[1].slice(0,4).toLowerCase()]||months[m[1].slice(0,3).toLowerCase()]))
  return _cleanScheduleDate(m[3]+"-"+String(months[m[1].slice(0,4).toLowerCase()]||months[m[1].slice(0,3).toLowerCase()]).padStart(2,"0")+"-"+String(m[2]).padStart(2,"0"));
 return ""; }
window.importMetrics=async file=>{ if(!file||file.size>5*1024*1024){ toast("File 5MB se badi hai ya mili nahi — chhota CSV/JSON chuno"); return; }
 const text=await file.text(); let rows=[];
 try{ const d=JSON.parse(text);
  rows=Array.isArray(d)?d:(d&&typeof d==="object"&&Array.isArray(d.posts)?d.posts:[]); }
 catch{ rows=parseCSV(text); }
 if(!rows.length){ toast("File mein koi data nahi mila — sahi CSV/JSON file chuno"); return; }
 let hit=0,ambiguous=0; const seen=new Set();
 for(const raw of rows){ const row=mapMetricsRow(raw);
 const t=String(row.title||"").trim().toLowerCase(); if(!t||t==="total") continue;
 const strip=x=>String(x||"").trim().toLowerCase().replace(/\s*\|[^|]*$/,"");
 let cand=db.posts.filter(x=>x.title.trim().toLowerCase()===t||strip(x.title)===strip(t));
 const ch=_metricChannel(row.channel);
 if(ch) cand=cand.filter(x=>x.channel===ch);
 const pl=_metricPlatform(row.platform);
 if(pl) cand=cand.filter(x=>x.platform===pl);
 const dt=_metricDate(row.publish_time);
 if(dt) cand=cand.filter(x=>_metricDate(x.posted_at||x.scheduleDate||x.created)===dt);
 cand=cand.filter(x=>!seen.has(x.id));
 if(cand.length!==1){ if(cand.length>1) ambiguous++; continue; }
 const p=cand[0]; seen.add(p.id);
 for(const k of ["views","likes","comments","shares","saves","retention","avg_percentage_viewed","watch_time_hours",
   "impressions","ctr","subscribers","subscribers_lost","revenue"]){
  const n=_metricNum(row[k]); if(n===null) continue;
  if(_METRIC_PERCENT.has(k)&&n>100) continue;
  if(_METRIC_COUNT.has(k)&&!Number.isInteger(n)) continue;
  p[k]=n; }
 const _dur=_metricDuration(row.avg_view_duration); if(_dur) p.avg_view_duration=_dur;
 if(p.status==="POSTED") p.status="ANALYSED"; hit++; }
 save(); renderAll(); toast((hit?hit+" post ke number import ho gaye":"Koi title match nahi hua — CSV mein 'Video title' (ya title) column rakho")
  +(ambiguous?"; "+ambiguous+" duplicate title ambiguous skip hue — channel/date column jodo":"")); };
```

## Niyam saaf
- Sirf saaf non-negative decimal; K/M/B/lakh/crore suffix; `.5K` reject; percent field 0-100; count field integer hi (10.5 views reject, round nahi), watch_time_hours/revenue decimal chalega.
- Revenue negative bhi reject hai — refund wala negative revenue kabhi aaye toh owner faisla lagega, abhi surakshit disha.
- 5MB se badi file `file.text()` se pehle reject; kharab JSON shape par toast, crash nahi, purana data untouched.
- Duration sirf second-number / M:SS / H:MM:SS (minute-second 00-59).
- MED-10 barkarar: channel/platform/date disambiguate, ambiguous ginati, ek post ek import, total skip. Missing null, nakli zero nahi.

## Test (offline, asal run)
/tmp copy splice, node --check SYNTAX_OK, probe **22/22 PASS** (negative/hex/exponent/bool reject, K/lakh/crore, 45%, comma, duplicate header, percent150/duration1:99/decimal-count purana barkarar, decimal hours ok, JSON shape toast, 5MB reject, ambiguous, suffix+seen, status ANALYSED).

Probe file:
```javascript
const assert=require('assert');const fs=require('fs');
global.window={};
global.CHANNELS={snap:{name:'SnapBakchod'},ramtech:{name:'RamTech Labs'},editing:{name:'FrameWala'}};
global._cleanScheduleDate=s=>{const m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(s||'');if(!m)return'';const d=new Date(s+'T00:00:00Z');return isNaN(d)?'':s;};
let toastMsg='';global.toast=m=>toastMsg=m;global.save=()=>{};global.renderAll=()=>{};
global.db={posts:[]};
eval(fs.readFileSync('/tmp/metrics_probe/spliced.js','utf8'));
const fake=(text,size)=>({size:size!==undefined?size:Buffer.byteLength(text),text:async()=>text});
(async()=>{
 let n=0;const t=(name,fn)=>{fn();n++;};
 t('neg',()=>assert.strictEqual(_metricNum('-5'),null));
 t('hex',()=>assert.strictEqual(_metricNum('0x10'),null));
 t('exp',()=>assert.strictEqual(_metricNum('1e9'),null));
 t('k',()=>assert.strictEqual(_metricNum('1.2K'),1200));
 t('lakh',()=>assert.strictEqual(_metricNum('1.5 lakh'),150000));
 t('crore',()=>assert.strictEqual(_metricNum('2 crore'),20000000));
 t('pct',()=>assert.strictEqual(_metricNum('45%'),45));
 t('comma',()=>assert.strictEqual(_metricNum('1,200'),1200));
 t('bool',()=>assert.strictEqual(_metricNum(true),null));
 t('dot5k',()=>assert.strictEqual(_metricNum('.5K'),null));
 t('dupheader',()=>assert.strictEqual(parseCSV('title,views,title\nA,10,B')[0].title,'A'));
 const reset=()=>{db.posts=[{id:1,title:'Video A',channel:'snap',platform:'youtube',posted_at:'2026-01-01',status:'POSTED',views:7,retention:10,avg_view_duration:'0:30'}];toastMsg='';};
 reset();await window.importMetrics(fake('title,views,retention,avg_view_duration\nVideo A,-5,150,1:99'));
 t('neg-keep',()=>assert.strictEqual(db.posts[0].views,7));
 t('pct150-keep',()=>assert.strictEqual(db.posts[0].retention,10));
 t('dur199-keep',()=>assert.strictEqual(db.posts[0].avg_view_duration,'0:30'));
 reset();await window.importMetrics(fake('title,views,watch_time_hours\nVideo A,10.5,2.5'));
 t('decimal-count-reject',()=>assert.strictEqual(db.posts[0].views,7));
 t('decimal-hours-ok',()=>assert.strictEqual(db.posts[0].watch_time_hours,2.5));
 reset();await window.importMetrics(fake('{"posts":123}'));
 t('json-shape-toast',()=>assert.ok(toastMsg.includes('koi data nahi')));
 t('json-shape-keep',()=>assert.strictEqual(db.posts[0].views,7));
 reset();await window.importMetrics(fake('x',6*1024*1024));
 t('big-reject',()=>assert.ok(toastMsg.includes('5MB')));
 reset();db.posts.push({id:2,title:'Video A',channel:'snap',platform:'youtube',posted_at:'2026-01-01',status:'POSTED',views:0});
 await window.importMetrics(fake('title,views\nVideo A,100'));
 t('ambiguous',()=>assert.ok(toastMsg.includes('ambiguous')));
 reset();await window.importMetrics(fake('title,views\nVideo A,1.2K\nVideo A,9999'));
 t('suffix+seen',()=>assert.strictEqual(db.posts[0].views,1200));
 t('status',()=>assert.strictEqual(db.posts[0].status,'ANALYSED'));
 console.log('PROBE PASS',n);
})().catch(e=>{console.error(e);process.exit(1)});
```

## Apply-ready
Haan draft ke roop mein, shart: batch15 ke baad asal app.js dobara padh kar splice + deploy/app.js dohrana + JS suite + browser metrics-file jaanch. Browser asal file import NOT VERIFIED.

"use strict";
/* Channel Manager v2 — sirf 3 YouTube channel + 3 Instagram page.
 RamTech/Papa leads ka data yahan NAHI hai, unke dashboard alag hain.
 Kaam: har channel ke liye alag content, schedule, title/description/caption,
 comment/DM reply draft, post ke baad har cheez ka analysis aur sudhaar.
 Offline-first, phone + laptop. Data device par, cloud sync Supabase se taiyaar. */

const CHANNELS = {
 snap: { name:"SnapBakchod", icon:"", yt:"@snapbakchod", insta:"SnapBakchod page",
 content:"Personal space: shayari (system), random bakchodi/comedy-situation (channel wale andaaz), har hafte 1 gaana (Rishabh ki voice), apni video Rishabh khud dalega",
 ytCadence:"Har din ek short (hafte mein 7: 3 shayari + 4 bakchodi) + Ravivaar ko short ke saath song long video bhi", instaCadence:"7 din post + hafte mein 1-2 reel (YouTube wali ya Insta-special alag)", target:11, longTarget:4, longCadence:"Mahine mein 4 long video (monetize ke liye)" },
 ramtech: { name:"RamTech Labs", icon:"", yt:"RamTech Labs channel", insta:"RamTech Labs page",
 content:"Professional: website/app/QR-ordering/booking/billing/CRM/lab software, NFC review card, SEO — Tab ki site ke asal project demo (cafe, guest house, lab, Bagga Pay, B2B)",
 ytCadence:"Hafte mein total 6 video, har din ek, Ravivaar chhutti", instaCadence:"Wahi 6 video Instagram par bhi", target:10, longTarget:4, longCadence:"Mahine mein 4 long video (monetize ke liye)" },
 editing: { name:"FrameWala", icon:"", yt:"FrameWala", insta:"@framewala.editing",
 content:"Wedding/portrait editing, pehle-baad, natural portrait, editing software jankari, photo-related reel — bade creator analyse karke apne tarike se, alag-alag shot",
 ytCadence:"Hafte mein total 6 video, har din ek, Ravivaar chhutti", instaCadence:"Wahi 6 video Instagram par bhi", target:7, longTarget:4, longCadence:"Mahine mein 4 long video (monetize ke liye)" },
};
/* PAKKA HISAAB (Rishabh, 13 Dec 2026) — system ka roz/hafte ka kaam.
 SnapBakchod: shayari har 2 din = hafte mein 3 (system banayega, dalega);
 jis din shayari nahi us din random bakchodi (channel par maujood andaaz:
 relatable comedy/situation shorts, Snapchat-filter wali masti, student-life);
 Rishabh ki apni video woh khud dalega, system apna kaam lagatar karega;
 gaana har hafte 1 — Rishabh hafte mein kisi bhi din lyrics voice mein dega,
 system complete song video + title/description/tags sab formality karke
 upload taiyaar karega (uska kaam sirf gaakar voice dena);
 Instagram: 7 din post + hafte mein 1-2 reel (YouTube wali ya Insta-special).
 FrameWala: YouTube+Insta reel/post, alag shot, bade creator analyse karke
 apne tarike se, portrait natural, software jankari, photo reel dono jagah.
 RamTech: hafte mein kam se kam 5 reel YouTube + 5 reel Insta separately,
 professional work, Tab ki site ke asal services/project par.
 Sab channel: roz analysis, bade creator analyse, agli reel/post manage,
 title/tags/description/caption/Insta formality — sab system karega. */
const WEEKLY_HISAAB = {
 snap: { short:7, shayari:3, bakchodi:4, gaanaLong:1, cadence:"har din ek short, Ravivaar short + song long" },
 ramtech: { video:6, cadence:"har din ek, Ravivaar chhutti" },
 editing: { video:6, cadence:"har din ek, Ravivaar chhutti" },
 sabChannel: ["Roz analysis (views/retention/share/save/comment)","Bade creator analyse — hook/style seekh kar apne tarike se","Agli reel/post ka plan + schedule","Title, tags, description, caption, hashtag — sab formality system"],
};
/* Long video pipeline — shorts subscriber laayenge, monetize long video se hoga.
 Har channel mahine mein 4 long video (3 channel = 12) + 4 khaas/maha video
 (gaana, bada demo, bada sample) = kul 16 long video mahine mein. */
const LONG_PLAN = {
 perChannelMonthly: 4, specialMonthly: 4, totalMonthly: 16,
 steps: ["Topic (trend + channel ke hisaab se)","Script (hook, beech ka pakad, aakhir ka mod)",
 "Banana (shoot/screen-record/stock + awaaz)","Editing (cut, caption, music, chapter)",
 "Thumbnail (bada chehra/shabd, 3 option)","Title + description + tags SEO",
 "Schedule + pin comment","Analysis: retention graph dekh kar agli script sudhaar"],
 topics: {
 snap: ["Student life ki asal kahani (comedy + sach)","Apna naya gaana — poora video","Shayari mehfil — 10 shayari ek saath","Hostel/comedy situation lambi kahani"],
 ramtech: ["Website banane ka poora demo (shuru se live)","Client ka kaam — pehle/baad case study","AI se business ka kaam aasan — asal example","Rate/package samjhaya — client ke sawal jawab"],
 editing: ["Wedding film — poora sample","Photo edit pehle-baad — poora process","Reel editing sikhaya — step by step","Portrait shoot + edit — poora kaam"],
 },
};
/* Real-life niyam (Rishabh 14 Dec pakka): har photo ekdum asal —
 ladka/ladki, janwar, ped-paudhe, car/bus kuch bhi ho.
 Painting/anime/cartoon/illustration/CGI sab BAN. RamTech = asal demo,
 FrameWala = asal before/after. */
const FORMAT_RULES = {
 snap: {rule:"Har line ki ekdum real-life photo — asal insaan/janwar/ped-paudhe/car/bus, painting/anime/cartoon BAN", banned:["painting","anime","cartoon","illustration","cgi","stock"], allowed:["real-life photo","asal photo","live shoot"]},
 ramtech: {rule:"Asal demo/screen-record, motion-graphics explainer, Pexels/Pixabay real B-roll, live demo aur mockup clip chalega — painting/anime/cartoon phir bhi BAN", banned:["painting","anime","cartoon","illustration","cgi","ai visual"], allowed:["motion-graphics explainer","motion graphics explainer","pexels real b-roll","pixabay real b-roll","real b-roll","live demo","mockup clip","screen-record","screen record"]},
 editing: {rule:"Asal before/after split-screen hi chalega — fake AI demo BAN", banned:["fake ai","ai demo","painting","anime","cartoon","illustration","cgi"], allowed:["before/after","split-screen","asal kaam"]},
};
/* FrameWala effect registry — recipe effects render in the Pillow
 pipeline; style ideas without an implementation remain blueprint-only. */
const EFFECT_COOLDOWN_WINDOW = 50;
const EFFECT_REGISTRY = [{"id":"frame_by_frame_pop","label":"Frame By Frame Pop","kind":"style","style":"animation_2d","source":"framewala_variety","renderer":"blueprint_only"},{"id":"kinetic_word_pop","label":"Kinetic Word Pop","kind":"style","style":"lyric_typography","source":"framewala_variety","renderer":"blueprint_only"},{"id":"sketch_stroke_reveal","label":"Sketch Stroke Reveal","kind":"style","style":"pencil_art","source":"framewala_variety","renderer":"blueprint_only"},{"id":"glow_skin_tone_grade","label":"Glow Skin Tone Grade","kind":"style","style":"portrait_edit","source":"framewala_variety","renderer":"blueprint_only"},{"id":"slow_motion_film_grain","label":"Slow Motion Film Grain","kind":"style","style":"wedding_cinematic","source":"framewala_variety","renderer":"blueprint_only"},{"id":"yellow_splash_beat_cut","label":"Yellow Splash Beat Cut","kind":"style","style":"haldi_edit","source":"framewala_variety","renderer":"blueprint_only"},{"id":"lut_swipe_grade","label":"Lut Swipe Grade","kind":"style","style":"color_grade","source":"framewala_variety","renderer":"blueprint_only"},{"id":"template_beat_sync","label":"Template Beat Sync","kind":"style","style":"vn_template","source":"framewala_variety","renderer":"blueprint_only"},{"id":"confetti_beat_burst","label":"Confetti Beat Burst","kind":"style","style":"party_edit","source":"framewala_variety","renderer":"blueprint_only"},{"id":"slider_split_reveal","label":"Slider Split Reveal","kind":"style","style":"before_after","source":"framewala_variety","renderer":"blueprint_only"},{"id":"beat_pop","label":"Beat Pop","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"zoom_punch","label":"Zoom Punch","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"glitch_cut","label":"Glitch Cut","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"smooth_slide","label":"Smooth Slide","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"spin_reveal","label":"Spin Reveal","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"mask_wipe","label":"Mask Wipe","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"flash_cut","label":"Flash Cut","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"},{"id":"slow_push","label":"Slow Push","kind":"recipe","style":null,"source":"effect_recipe","renderer":"pillow"}];
function effectCooldownStatus(ledger){
 const rows=Array.isArray(ledger)?ledger.filter(e=>e&&typeof e==="object"):[];
 /* Cycle101: effect_id=["beat_pop"] String() laundering band —
    malformed par sentinel (blocked mein dikhe, asal id nahi banega). */
 const recent=rows.slice(-EFFECT_COOLDOWN_WINDOW).map(e=>typeof e.effect_id==="string"?e.effect_id:(e.effect_id==null||e.effect_id===""?"":"\ufeff\0malformed-field"));
 const blocked=[...new Set(recent)].sort();
 const recentRendered=rows.slice(-EFFECT_COOLDOWN_WINDOW).map(e=>e&&typeof e.combo_key==="string"?e.combo_key:"").filter(k=>k.startsWith("render:v1:"));
 const available=EFFECT_REGISTRY.filter(e=>e.kind==="recipe"&&(recentRendered.length||!blocked.includes(e.id))).map(e=>e.id);
 return {window:EFFECT_COOLDOWN_WINDOW,total_recorded:rows.length,
  recent_effect_ids:recent,blocked_effect_ids:blocked,
  recent_rendered_signatures:recentRendered,rendered_effects_per_format:1024,
  rendered_effect_pool_size:17408,
  available_recipe_effect_ids:available}; }
const PLATFORM_HI = { youtube:"YouTube", instagram:"Instagram", both:"YouTube + Instagram" };
const STAGES = ["IDEA","SCRIPT","MAKING","READY","APPROVED","POSTED","ANALYSED","IMPROVE"];
const STAGE_HI = {IDEA:"Idea",SCRIPT:"Script",MAKING:"Ban rahi",READY:"Ready",APPROVED:"Approved",POSTED:"Posted",ANALYSED:"Analysis",IMPROVE:"Sudhaar"};
/* Text route asal code (dynamic_prompt_engine._llm) se mila hua:
 Gemini -> Groq -> NVIDIA Nemotron. GLM/OpenRouter ka asal route/key
 nahi hai, isliye naam bhi nahi dikhega — route bane toh naam judega. */
const AI_ROUTING = [
 ["Har channel ke liye content/trend dhoondhna","Gemini","Groq","NVIDIA Nemotron"],
 ["Script / hook likhna","Gemini","Groq","NVIDIA Nemotron"],
 ["Title + description","Gemini","Groq","NVIDIA Nemotron"],
 ["Caption + hashtag","Gemini","Groq","NVIDIA Nemotron"],
 ["Comment/DM reply draft","Gemini","Groq","NVIDIA Nemotron"],
 ["Analysis review + sudhaar salah","Gemini","Groq","NVIDIA Nemotron"],
 ["Image / thumbnail","Cloudflare FLUX.2","Agnes","—"],
 ["AI video hero shot","Agnes video","—","—"],
 ["Shayari Hinglish saaf karna","Gemini","Groq","NVIDIA Nemotron"],
];

const uid = () =>Date.now().toString(36) + Math.random().toString(36).slice(2,8);
const _dstr=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
const today = () => _dstr(new Date());
const plusDays = n => { const d=new Date(); d.setDate(d.getDate()+n); return _dstr(d); };
const esc = s =>String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
/* B3: bahar se aayi har id isi jaanch se guzregi — onclick/data- mein injection nahi */
/* Cycle94: id/bucket/path sirf asal string — ["p1"]/["bkt"]/["a/v.mp4"]
   String() se asal pehchan/media ban jata tha (identity laundering).
   Malformed id par fresh uid (purana vyavhaar), bucket/path par "". */
const isCleanId = id =>typeof id==="string"&&/^[A-Za-z0-9_-]{1,64}$/.test(id);
const cleanId = id =>isCleanId(id)?id:uid();
const cleanBucket = b =>(typeof b==="string"&&/^[A-Za-z0-9_-]{1,64}$/.test(b))?b:"";
const cleanObjectPath = s =>(typeof s==="string"&&/^[A-Za-z0-9_\/-]{1,240}\.[A-Za-z0-9]{2,5}$/.test(s)&&!s.includes("..")&&!s.startsWith("/"))?s:"";
/* B17: "false"/"0"/0 used nahi hai */
const truthyUsed = v =>v===true||v===1||(typeof v==="string"&&["true","1","yes"].includes(v.trim().toLowerCase()));
/* Cycle98: used ka malformed saboot unused NAHI — used=["true"]/{}/"used"
   truthyUsed se false ban kar istemaal-shuda shayari dobara chal sakti
   thi (anti-repeat tootta tha). Pehchana hua true/false hi chalega;
   absent/null/"" legacy unused, baaki present malformed par true
   (fail-closed, saboot bacha rahega, dobara istemaal nahi). */
const _cleanUsedField = v =>{ if(v==null||v==="")return false;
 if(v===true||v===1)return true;
 if(v===false||v===0)return false;
 if(typeof v==="string"){ const s=v.trim().toLowerCase();
  if(["true","1","yes"].includes(s))return true;
  if(["false","0","no"].includes(s))return false; }
 return true; };
/* Cycle98: trend score sirf asal number/numeric string — ["9"]/true
   +v se 9/1 ban jata tha; malformed par purana default 5, clamp 1-10. */
const _cleanTrendScore = v =>{ const n=(typeof v==="number"||(typeof v==="string"&&v.trim()!==""))?+v:NaN;
 return Math.max(1,Math.min(10,Number.isFinite(n)&&n?n:5)); };
/* B9: quota bhara ho toh throw nahi, toast + UI chalta rahe */
function safeSet(key,value){ try{ localStorage.setItem(key,value); return true; }
 catch{ try{ toast("Storage bhara hai — Settings se backup export karke purana data saaf karo"); }catch{} return false; } }
/* LOW-15: sync-path likhai fail ho toh toast-spam nahi, par bool + warn saaf */
function safeSetSilent(key,value){ try{ localStorage.setItem(key,value); return true; }
 catch(e){ try{ console.warn("storage likhai fail:",key,e&&e.message); }catch{} return false; } }
/* LOW-14 (dono draft milan): 3 slot rotation — backup2->backup3, backup->backup2,
   naya->backup; khaali slot remove ("" nahi). Quota fail par sabse purana
   gira kar retry, phir false — sync kabhi rukta nahi. Ring-key alag se nahi:
   slot+ring dono rakhne se poori db ki 6 copy quota dabati. */
function rotateBackup(side,data){
 const entry=JSON.stringify({at:new Date().toISOString(),side,data});
 const get=k=>{ try{ return localStorage.getItem(k); }catch{ return null; } };
 const put=(k,v)=>{ try{ if(v===null||v===undefined) localStorage.removeItem(k);
   else localStorage.setItem(k,v); return true; }catch{ return false; } };
 const b1=get("mgmtSyncBackup"), b2=get("mgmtSyncBackup2");
 put("mgmtSyncBackup3",b2); put("mgmtSyncBackup2",b1);
 if(put("mgmtSyncBackup",entry)) return true;
 put("mgmtSyncBackup3",null);
 if(put("mgmtSyncBackup",entry)) return true;
 put("mgmtSyncBackup2",null);
 return put("mgmtSyncBackup",entry); }
const pushSyncBackup=rotateBackup;
/* LOW-16 (dono draft milan): double-submit guard — inFlight par dusra submit
   ruke, submit button disable, async settle par release, sync par 600ms
   release (usi tick double-click bhi ruke). dataset na ho toh crash nahi. */
function withSubmitGuard(formId,handler){
 const form=document.getElementById(formId);
 if(!form||!form.addEventListener) return;
 form.addEventListener("submit",e=>{
  try{ if(form.dataset&&form.dataset.submitting==="1"){ e.preventDefault(); return; }
   if(form.dataset) form.dataset.submitting="1"; }catch{}
  let btn=null;
  try{ btn=form.querySelector?form.querySelector('[type="submit"]'):null;
   if(btn) btn.disabled=true; }catch{}
  let finished=false;
  const finish=()=>{ if(finished) return; finished=true;
   try{ if(form.dataset) delete form.dataset.submitting; }catch{}
   try{ if(btn) btn.disabled=false; }catch{} };
  try{ const r=handler(e);
   if(r&&typeof r.then==="function") r.then(finish,finish);
   else setTimeout(finish,600);
  }catch(err){ setTimeout(finish,600); throw err; }
 }); }

function seed(){
 return {
 posts:[
 {id:uid(),channel:"snap",platform:"",title:"Shayari reel — intezaar",script:"Hook: 'Tum aaye nahi…'",description:"",caption:"",source:"Apni shayari",musicSource:"Pixabay beat + apni awaaz",rights:"green",status:"READY",scheduleDate:today(),scheduleTime:"",views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 {id:uid(),channel:"snap",platform:"youtube",title:"Tirchi Tirchi (purana gaana)",script:"Lyrics apne, gaana Suno free",description:"",caption:"",source:"Apna gaana",musicSource:"Suno free",rights:"red",status:"IDEA",scheduleDate:"",scheduleTime:"",views:57,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 {id:uid(),channel:"ramtech",platform:"",title:"Website demo — pehli jhalak",script:"Screen recording + awaaz",description:"",caption:"",source:"Apna kaam",musicSource:"Pixabay",rights:"green",status:"SCRIPT",scheduleDate:plusDays(1),scheduleTime:"",views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 {id:uid(),channel:"editing",platform:"",title:"Wedding reel sample (naya cut)",script:"Purane kaam ka portfolio cut, library music",description:"",caption:"",source:"Purana kaam",musicSource:"Pixabay",rights:"green",status:"MAKING",scheduleDate:plusDays(1),scheduleTime:"20:00",views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 {id:uid(),channel:"snap",platform:"youtube",format:"long",title:"LONG: Student life ki asal kahani",script:"8-12 min, comedy + sach, face presence",description:"",caption:"",source:"Apni kahani",musicSource:"Pixabay / library",rights:"green",status:"IDEA",scheduleDate:"",scheduleTime:"",views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 {id:uid(),channel:"ramtech",platform:"youtube",format:"long",title:"LONG: Website banane ka poora demo",script:"10-15 min screen-record + awaaz, chapter ke saath",description:"",caption:"",source:"Apna kaam",musicSource:"Pixabay",rights:"green",status:"IDEA",scheduleDate:"",scheduleTime:"",views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 {id:uid(),channel:"editing",platform:"youtube",format:"long",title:"LONG: Wedding film poora sample",script:"5-10 min asal kaam, pehle-baad",description:"",caption:"",source:"Purana kaam",musicSource:"Library music",rights:"green",status:"IDEA",scheduleDate:"",scheduleTime:"",views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,analysisNote:"",created:today()},
 ],
 replies:[], trends:[], generation_jobs:[], noveltyLedger:[], noveltyEvents:[], noveltyReservations:[], assetRegistry:[], rightsJournal:[], mediaFingerprints:[], effectCooldownLedger:[],
 nightlyPrompts:[], nightlyReplyDrafts:[], replyLedger:[], postingLedger:[], nightlyAnalytics:null,
 nightlyWinnerFlop:null, nightlyPosting:null, nightlyPackBuilt:"", nightlyPostingPlans:[],
 nightlyAnalyticsLearning:null, nightlyResearchBriefs:{}, aiQueue:[], aiAnswersStatus:"",
 shayari:[{id:uid(),dev:"",hing:"(Apni pehli shayari yahan jodo)",mood:"romantic",used:false,date:today()}],
 paused:{}, usage:{},
 };
}

/* Purana v1 data mile toh leads/papaLeads hata kar sirf channel data rakho */
/* Generated photo ka route/source/final-file proof strict shape mein preserve hoga. */
function cleanImageRouteProof(v){
 if(!v||typeof v!=="object"||Array.isArray(v))return null;
 const hex=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
 const pos=x=>Number.isSafeInteger(x)&&x>0;
 if(v.version!==1||v.verified!==true||v.source!=="generated"||
  !["cloudflare","agnes","zhipu"].includes(v.route)||
  typeof v.model!=="string"||!v.model.trim()||
  !hex(v.source_sha256)||!hex(v.prompt_sha256)||!hex(v.final_sha256)||
  !hex(v.caption_lines_sha256)||
  !pos(v.source_bytes)||!pos(v.source_width)||v.source_width<512||
  !pos(v.source_height)||v.source_height<512||
  !pos(v.final_bytes)||v.final_width!==1080||v.final_height!==1350||
  !Number.isSafeInteger(v.caption_line_count)||v.caption_line_count<0||
  v.caption_line_count>4||!Number.isSafeInteger(v.seed)||v.seed<0||
  typeof v.created_at!=="string"||!v.created_at.trim())return null;
 return {version:1,verified:true,source:"generated",route:v.route,
  model:v.model.slice(0,160),source_sha256:v.source_sha256,
  source_bytes:v.source_bytes,source_width:v.source_width,
  source_height:v.source_height,prompt_sha256:v.prompt_sha256,seed:v.seed,
  final_sha256:v.final_sha256,final_bytes:v.final_bytes,
  final_width:v.final_width,final_height:v.final_height,
  caption_line_count:v.caption_line_count,
  caption_lines_sha256:v.caption_lines_sha256,created_at:v.created_at};
}
function cleanPhotoCaptionLines(v){
 if(!Array.isArray(v)||v.length<1||v.length>4)return [];
 const out=[];
 for(const line of v){
  if(typeof line!=="string")return [];
  const clean=line.trim(); if(!clean||clean.length>500)return [];
  out.push(clean);
 }
 return out;
}
function cleanApprovalRecords(v){ if(!v||typeof v!=="object"||Array.isArray(v))return {};
 const out={}; for(const [k,r] of Object.entries(v)){
  if(!/^[a-z]+:(youtube|instagram)$/.test(k))continue;
  if(!r||typeof r!=="object"||Array.isArray(r))continue;
  if(r.approved!==true&&r.approved!==false)continue;
  /* Cycle92: fingerprint=[fp] String() se asal approved record ban
     jata tha (Cycle91 wala laundering approval_records mein bacha tha)
     — sirf asal string fp chalega. Khali fp sirf rejected record ka
     (rejectDestination waisa likhta hai; pehle woh bhi ud jata tha,
     "roka gaya" ki jagah "approval baaki" dikhta tha). Timestamp
     non-string ho toh "" (array String() laundering nahi). */
  if(typeof r.fingerprint!=="string")continue;
  const fp=r.fingerprint;
  if(fp? !/^sha256-[0-9a-f]{64}$/.test(fp) : r.approved!==false)continue;
  out[k]={approved:r.approved,fingerprint:fp,
   player_checked:r.player_checked===true,
   approved_at:typeof r.approved_at==="string"?r.approved_at:"",
   rejected_at:typeof r.rejected_at==="string"?r.rejected_at:""}; }
 return out; }
/* Cycle93: fingerprint-bound field ka String()/case/default laundering
   band — title=["Hello"], media_url=[url], channel=["snap"]/"SNAP"/
   "evil", rights=["green"], format=["long"], scheduleDate=["2026-12-20"]
   clean hokar asal approved value ban jate the aur fingerprint genuine
   approval se mil jata tha (Cycle87/91/92 ke baad bacha hua raasta);
   status=["APPROVED"]/"approved" stage bhi launder hota tha.
   Mercury audit: text/media/channel critical, rights/format high.
   Muse sudhaar: Mercury ka CHANNELS mein __invalid__ jodna UI mein
   chautha channel ghusa deta, isliye channel sentinel + unguarded
   (CHANNELS[p.channel]||{}).name||"channel tay nahi" wali jagah guard; rights malformed par
   sentinel ki jagah "red" (dikhai de, approve band, fingerprint
   mismatch); status malformed par "IDEA" (safe stage).
   Absent/null/"" par purane legacy fallback barkarar; normal
   all-string valid post byte-identical. */
function _cleanFpStr(v,fallback){ if(v==null||v==="")return fallback||"";
 return typeof v==="string"?v:"\ufeff\0malformed-field"; }
function _cleanMediaUrlField(v){ if(v==null||v==="")return "";
 if(typeof v!=="string"||v.includes("\0"))return "\ufeff\0malformed-media-url";
 return safeMediaUrl(v); }
function _cleanChannelField(v){ if(v==null||v==="")return "snap";
 return (typeof v==="string"&&CHANNELS[v])?v:"\ufeff\0malformed-channel"; }
function _cleanRightsField(v){ if(v==null||v==="")return "yellow";
 return ["green","yellow","red"].includes(v)?v:"red"; }
function _cleanFormatField(v){ if(v==null||v==="")return "short";
 return (v==="long"||v==="short")?v:"\ufeff\0malformed-format"; }
function _cleanStatusField(v){ return STAGES.includes(v)?v:"IDEA"; }
/* Cycle94: platform=["youtube"]/"evil" "" ban kar bina-platform wale
   approval se mil jata tha — absent/null/"" hi "", exact
   youtube/instagram/both hi chalega, baaki sentinel (fingerprint
   fail-closed, postDestinations koi destination nahi dega). */
function _cleanPlatformField(v){ if(v==null||v==="")return "";
 return ["youtube","instagram","both"].includes(v)?v:"\ufeff\0malformed-platform"; }
/* Cycle97: reply platform alag — "both" reply ke liye valid nahi,
   absent par legacy "youtube", malformed/evil par sentinel
   (chup-chaap youtube nahi). */
function _cleanReplyPlatformField(v){ if(v==null||v==="")return "youtube";
 return ["youtube","instagram"].includes(v)?v:"\ufeff\0malformed-platform"; }
/* Cycle103: paused raw pass-through tha — {snap:"false"}/{snap:["false"]}
   truthiness se channel ruka dikhata tha, ajnabi key/array form bhi
   zinda rehte the, health repair !! se "false" ko true bana deta tha.
   Mercury audit Medium APPROVE-WITH-TWEAKS: sirf asal channel +
   strict true bache (postingFinalOk jaisa), false/absent ek barabar
   (saare consumer truthiness, toggle !paused[k]). Muse sudhaar:
   migrate mein console.warn nahi (har boot shor), health repair
   fixed[] mein batayega. */
function _cleanPaused(v){ if(!v||typeof v!=="object"||Array.isArray(v))return {};
 const out={}; for(const k of Object.keys(CHANNELS)) if(v[k]===true) out[k]=true;
 return out; }
/* Cycle104: updatedAt raw pass-through tha — ["2999-..."] array sync
   jeet jata tha (cloudAt>localAt coercion, casRebase String() compare),
   Date.parse(array) se CAS token saal 2999 ka banta tha, aur status
   ka db.updatedAt.slice().replace() crash karta tha; 29990101/true
   bhi crash, "zzz" garbage string har ISO se badi. Mercury audit
   High APPROVE-WITH-TWEAKS: sirf asal ISO string bache, baaki ""
   (maujooda no-time haalat, cloudBinaSamay sambhalta hai), aur
   offset wala samay toISOString se normalize — warna +05:00 wali
   purani ghadi string-compare mein nayi Z ghadi ko hara deti.
   Asal lekhak: app millis+Z, python seconds+Z — dono barkarar
   (seconds wala .000Z banega, wahi pal). Bhavishya ki asal ISO
   ghadi (clock skew) jaan-bujh kar clamp nahi. */
function _cleanUpdatedAt(v){ if(typeof v!=="string")return "";
 if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:?\d{2})$/.test(v))return "";
 const p=Date.parse(v); return Number.isFinite(p)?new Date(p).toISOString():""; }
/* Cycle106: usage raw pass-through tha — array form countUse ke named
   prop JSON mein uda deta tha, calls=["999"]/"999"/true countUse ++ se
   asal ginati ban jate the, last=["..."]/123 quota screen crash karta
   tha (slice array, replace undefined), last="zzz" har max-merge
   jeet jata tha; casMergeUsage Number() se wahi laundering karta tha.
   Mercury audit APPROVE-WITH-TWEAKS: malformed entry drop (zero wala
   nakli entry asal local ginati ko delta se kaat sakta hai), calls
   sirf asal int>=0 (string "999" bhi 0 — python _merge_usage int()
   se 999 padhta hai, ye jaan-boojh kar sakht divergence hai, asal
   lekhak hamesha number likhte hain), last sirf asal ISO
   (_cleanUpdatedAt, +00:00 -> Z wahi pal; epoch kabhi likha nahi
   gaya). Normal {calls,last-millis-Z} entry byte-identical. */
function _cleanUsageCalls(v){ return (typeof v==="number"&&Number.isInteger(v)&&v>=0)?v:0; }
function _cleanUsage(v){ if(!v||typeof v!=="object"||Array.isArray(v))return {};
 const out={};
 for(const [name,info] of Object.entries(v)){
  if(name==="__proto__"||name==="constructor"||name==="prototype")continue;
  if(!info||typeof info!=="object"||Array.isArray(info))continue;
  out[name]={...info,calls:_cleanUsageCalls(info.calls),last:_cleanUpdatedAt(info.last)}; }
 return out; }
/* SEV-1: schedule sirf asal tareekh/samaya — 2026-02-31 (JS rollover) bhi reject.
   Cycle93: non-string/whitespace/galat present value "" nahi, sentinel
   ("" ban kar bina-schedule wale approval se mil sakta tha). */
function _cleanScheduleDate(v){ if(v==null||v==="")return "";
 if(typeof v!=="string")return "\ufeff\0malformed-schedule-date";
 const m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(v); if(!m) return "\ufeff\0malformed-schedule-date";
 const d=new Date(Date.UTC(+m[1],+m[2]-1,+m[3]));
 return (d.getUTCFullYear()===+m[1]&&d.getUTCMonth()===+m[2]-1&&d.getUTCDate()===+m[3])?v:"\ufeff\0malformed-schedule-date"; }
function _cleanScheduleTime(v){ if(v==null||v==="")return "";
 if(typeof v!=="string")return "\ufeff\0malformed-schedule-time";
 return /^([01]\d|2[0-3]):[0-5]\d$/.test(v)?v:"\ufeff\0malformed-schedule-time"; }
/* Cycle91: SHA field ka String() laundering band — migrate/_cleanPost
   asset_sha256=[],0,[SHA] ko absent/valid bana kar Cycle90 fail-closed
   ko bypass kar deta tha (normal fingerprint ban jata tha), aur
   approval_fingerprint=[fp]/audio_sha256=[SHA] bhi string ban jate the.
   Ab: undefined/null/"" hi absent; string as-is; baaki non-string par
   BOM+NUL sentinel — mediaShaHex use malformed (registry fallback bhi
   nahi), approvalFieldStr NUL par fail-closed, approvalStale mismatch.
   Normal all-string post byte-identical. */
function _cleanShaField(v){ if(v==null||v==="")return "";
 return typeof v==="string"?v:"\ufeff\0malformed-sha"; }
/* Cycle92: destinations filter-laundering band — ["youtube",123,null]
   ya "youtube" (non-array) clean hokar ["youtube"] ban jata tha aur
   Cycle83/89 ka fail-closed fingerprint normal ho jata tha; purana
   approval bhi wapas zinda ho sakta tha. Ab malformed present
   destinations par NUL sentinel (approvalFingerprint "" dega,
   postDestinations use filter karke koi destination nahi dega).
   Absent/null/khaali = pehle jaisa [] (platform fallback barkarar);
   sirf youtube/instagram wali asal list byte-identical. */
function _cleanDestinations(v){ if(v==null)return [];
 if(!Array.isArray(v))return ["\ufeff\0malformed-destination"];
 for(let i=0;i<v.length;i++){ if(!(i in v)||!["youtube","instagram"].includes(v[i]))
  return ["\ufeff\0malformed-destination"]; }
 return v.slice(); }
/* Cycle95: generation_jobs migrate ka String() laundering band —
   title=["Hello"], generation_kind=["photo_post"],
   generation_status=["ready"], media_url=[url] clean hokar asal ban
   jate the; postMedia job media ko approvalFingerprint mein bandhta
   hai aur mediaShaHex job 'ready' ko lifecycleOk maanta hai, isliye
   malformed job laundered media + nakli ready de sakta tha.
   channel="evil" chup-chaap "snap" aur channel=["ramtech"] array hi
   reh jata tha (CHANNELS[["ramtech"]] truthy). Mercury audit READY:
   lines malformed par sentinel list ([] se alag, kharab saboot bache),
   generation_kind/status fallback sirf primary absent/null/"" par —
   malformed primary par fallback nahi, sentinel. Normal all-string
   job byte-identical. */
function _cleanJobLines(v){ if(v==null)return [];
 if(!Array.isArray(v))return ["\ufeff\0malformed-lines"];
 for(let i=0;i<v.length;i++){ if(!(i in v)||typeof v[i]!=="string")
  return ["\ufeff\0malformed-lines"]; }
 return v.slice(); }
const _fpFallback=(primary,fallback)=>
 (primary==null||primary==="")?fallback:primary;
/* Cycle99: aiQueue String() laundering band — question=["sawal"],
   answer=["nakli jawab"], provider=["Groq"]/{} migrate +
   sanitizeAIQueue dono jagah asal answered entry ban jate the;
   nakli "answered" loadAIQueue merge mein asal pending sawal ko
   daba deta tha, nightly jawab deta hi nahi. Mercury audit high
   severity READY-WITH-CONDITIONS: malformed question sentinel nahi,
   drop (sentinel sawal nightly ko asal pending ban kar jata);
   answered sirf asal non-empty string answer ke saath, warna
   pending (nightly asal jawab dega); provider malformed par omit;
   when malformed par sentinel upstream nahi, "" (absent jaisa);
   drop/demote par console.warn saboot. Normal entry byte-identical. */
function _cleanAIQueue(q){
 if(!Array.isArray(q)) return [];
 const out=[];
 for(const x of q){
  if(!x||typeof x!=="object"||Array.isArray(x)) continue;
  if(typeof x.question!=="string"||!x.question.trim()){
   if(x.question!=null&&x.question!=="") try{ console.warn("aiQueue: malformed question drop kiya",x.id); }catch{}
   continue; }
  const answer=(typeof x.answer==="string"&&x.answer)?x.answer:null;
  const answered=x.status==="answered"&&!!answer;
  if(x.status==="answered"&&!answered) try{ console.warn("aiQueue: bina asal answer wala answered pending kiya",x.id); }catch{}
  out.push({id:cleanId(x.id),question:x.question,
   status:answered?"answered":"pending",
   when:typeof x.when==="string"?x.when:"",
   ...(answer?{answer}:{}),
   ...((typeof x.provider==="string"&&x.provider)?{provider:x.provider}:{})}); }
 return out; }
/* Cycle100: _cleanPost numeric + bache String() laundering band —
   views=[5000]/likes="999"/flops=[3]/revenue=[12345] +x coercion se
   asal number ban kar verdict Winner, 3-flop format-band aur nakli
   revenue/analysis dete the; subscribers=true->1, media_bytes=
   ["999999"], human_file_size=[777] bhi. analysisNote/created/
   avg_view_duration/human_file_name/type String() se ["..."] asal
   ban jate the (created purani tareekh = nakli age/stuck hisaab,
   human file nakli pehchan). Mercury audit high severity,
   READY-WITH-CONDITIONS: asal writers (CSV/prompt/python) hamesha
   number likhte hain, isliye numeric string bhi malformed -> 0;
   negative finite as-is (purana vyavhaar, subscribers_lost/revenue
   jaise field), NaN/Infinity -> 0. Muse sudhaar: Mercury ka created
   malformed par today() sujhav nahi liya — _ageDays sentinel par
   surakshit null deta hai, aur sentinel kharab saboot bachata hai
   (replies/trends created jaisa hi pattern); today() sirf absent par.
   Normal post byte-identical. */
/* Cycle105: crash/retry counter raw pass-through band — "0"/["0"]/
   true/-5/1.5/null migrate se zinda sync ho jate the. Backend
   (supabase_sync _safe_counter) fail-closed hai: None=0, asal
   int>=0 wahi, corrupt=cap 3 (blocked, fresh retry nahi). JS mein
   corrupt ko 0 karna laundering hota — blocked job fresh retry
   pa jata. Isliye yahi parity: null/undefined 0, valid int wahi,
   baaki sab 3. Mercury audit approve, medium-high. */
function _cleanCounter(v){ if(v==null)return 0;
 return (typeof v==="number"&&Number.isInteger(v)&&v>=0)?v:3; }
function _cleanNum(v){ return (typeof v==="number"&&Number.isFinite(v))?v:0; }
/* Cycle96: post-level status/timestamp String() laundering band —
   generation_status=["ready"]/generation_lifecycle=["ready"] asal
   "ready" ban kar genLifecycle Ready + mediaShaHex lifecycleOk
   (assetRegistry SHA fallback) de sakta tha; approval_status=
   ["approved"], posting_status, approved_at=[timestamp] nakli
   approval/posting saboot ban jate the; source_type=["human_upload"]
   isHumanPost launder karta tha. Mercury audit high severity,
   READY sharton ke saath (media_urls hai hi nahi, assetRegistry
   _objs se aata hai String() nahi, sentinel pehle se backend sync
   mein ja raha hai). Ab _cleanFpStr: absent/null/"" par "",
   asal string as-is, malformed par sentinel. Normal post
   byte-identical. */
function _cleanPost(x){
 if(!x||typeof x!=="object") return null;
 /* tags safai yahin inline — _cleanPost akela eval hone par bhi
    koi bahari helper nirbharta nahi (cycle91-96/100 test). */
 const _tags=Array.isArray(x.tags)?x.tags.filter(t=>typeof t==="string"&&t.trim()).map(t=>t.trim().slice(0,80)).slice(0,30)
  :(typeof x.tags==="string"&&x.tags.trim()?x.tags.split(/[ ,]+/).filter(Boolean).slice(0,30):[]);
 return {id:cleanId(x.id),channel:_cleanChannelField(x.channel),platform:_cleanPlatformField(x.platform),
 title:_cleanFpStr(x.title,"Bina title"),script:_cleanFpStr(x.script),description:_cleanFpStr(x.description),caption:_cleanFpStr(x.caption),
 tags:_tags,thumbnail_error:_cleanFpStr(x.thumbnail_error),
 source:_cleanFpStr(x.source),musicSource:_cleanFpStr(x.musicSource),rights:_cleanRightsField(x.rights),
 status:_cleanStatusField(x.status),scheduleDate:_cleanScheduleDate(x.scheduleDate),scheduleTime:_cleanScheduleTime(x.scheduleTime),
 views:_cleanNum(x.views),likes:_cleanNum(x.likes),comments:_cleanNum(x.comments),shares:_cleanNum(x.shares),saves:_cleanNum(x.saves),retention:_cleanNum(x.retention),
 flops:_cleanNum(x.flops),analysisNote:_cleanFpStr(x.analysisNote),created:_cleanFpStr(x.created,today()),format:_cleanFormatField(x.format),
 /* Backend se aaye field migrate mein udne nahi chahiye — media player, generation
    queue, approval aur asal posting ka saboot yahi hai. */
 media_url:_cleanMediaUrlField(x.media_url),video_url:_cleanMediaUrlField(x.video_url),audio_url:_cleanMediaUrlField(x.audio_url),
 media_bucket:cleanBucket(x.media_bucket),media_path:cleanObjectPath(x.media_path),media_expires_at:_cleanFpStr(x.media_expires_at),
 thumbnail_url:_cleanMediaUrlField(x.thumbnail_url),generation_status:_cleanFpStr(x.generation_status),
 generation_error:_cleanFpStr(x.generation_error),generation_artifact:_cleanFpStr(x.generation_artifact),
 generation_kind:_cleanFpStr(x.generation_kind),generation_lifecycle:_cleanFpStr(x.generation_lifecycle),
 image_route:_cleanFpStr(x.image_route),image_model:_cleanFpStr(x.image_model),
 image_route_proof:(typeof cleanImageRouteProof === "function" ?
  cleanImageRouteProof(x.image_route_proof) : null),
 photo_caption_lines:(typeof cleanPhotoCaptionLines === "function" ?
  cleanPhotoCaptionLines(x.photo_caption_lines) : []),
 /* Cycle94: fingerprint-bound field migrate mein udte the — asset_id/
    metadata_sha256/thumbnail_sha256/kind/youtube_privacy/privacy/
    visibility/thumbnail_path approvalFingerprint + python twins dono
    bandhte hain, par _cleanPost copy hi nahi karta tha: private wala
    post bina-privacy wale approval se mil jata tha. Ab asal string
    barkarar (thumbnail_path raw, cleanObjectPath normalization python
    parity todta), non-string sentinel; absent par "" (purana
    fingerprint byte-identical). */
 asset_id:_cleanFpStr(x.asset_id),metadata_sha256:_cleanShaField(x.metadata_sha256),
 thumbnail_sha256:_cleanShaField(x.thumbnail_sha256),kind:_cleanFpStr(x.kind),
 youtube_privacy:_cleanFpStr(x.youtube_privacy),privacy:_cleanFpStr(x.privacy),
 visibility:_cleanFpStr(x.visibility),thumbnail_path:_cleanFpStr(x.thumbnail_path),
 started_at:_cleanFpStr(x.started_at),finished_at:_cleanFpStr(x.finished_at),
 generated_at:_cleanFpStr(x.generated_at),
 requested_at:_cleanFpStr(x.requested_at),approved_at:_cleanFpStr(x.approved_at),
 approval_status:_cleanFpStr(x.approval_status),posting_status:_cleanFpStr(x.posting_status),
 approval_fingerprint:_cleanShaField(x.approval_fingerprint),asset_sha256:_cleanShaField(x.asset_sha256),
 player_checked:x.player_checked===true,
 crash_requeue_count:_cleanCounter(x.crash_requeue_count),
 retry_count:_cleanCounter(x.retry_count),
 approval_records:cleanApprovalRecords(x.approval_records),
 destinations:_cleanDestinations(x.destinations),
 /* Cycle93: posted saboot bhi launder nahi — [url]/[timestamp] se
    nakli POSTED nahi banega, sirf asal string chalega. */
 posted_url:typeof x.posted_url==="string"?safeMediaUrl(x.posted_url):"",posted_at:typeof x.posted_at==="string"?x.posted_at:"",
 watch_time_hours:_cleanNum(x.watch_time_hours),avg_percentage_viewed:_cleanNum(x.avg_percentage_viewed),
 avg_view_duration:_cleanFpStr(x.avg_view_duration),impressions:_cleanNum(x.impressions),ctr:_cleanNum(x.ctr),
 subscribers:_cleanNum(x.subscribers),subscribers_lost:_cleanNum(x.subscribers_lost),revenue:_cleanNum(x.revenue),
 /* Cycle108: song nested-object array-form laundering band —
    song_outputs/song_package/lyrics_record/vocal_report/alignment/
    audio_report par !Array.isArray chhoota tha (approval_pending par
    pehle se tha), typeof []==="object" se array pass, named prop
    JSON sync mein ud jate the. Mercury audit APPROVE (1151 token):
    asal lekhak plain dict hi likhta hai, fallback null (absent/
    string wala hi), reader null pehle se jhelta hai. Normal dict
    byte-identical. */
 song_outputs:(x.song_outputs&&typeof x.song_outputs==="object"&&!Array.isArray(x.song_outputs))?x.song_outputs:null,
 song_package:(x.song_package&&typeof x.song_package==="object"&&!Array.isArray(x.song_package))?x.song_package:null,
 lyrics_record:(x.lyrics_record&&typeof x.lyrics_record==="object"&&!Array.isArray(x.lyrics_record))?x.lyrics_record:null,
 vocal_report:(x.vocal_report&&typeof x.vocal_report==="object"&&!Array.isArray(x.vocal_report))?x.vocal_report:null,
 alignment:(x.alignment&&typeof x.alignment==="object"&&!Array.isArray(x.alignment))?x.alignment:null,
 audio_report:(x.audio_report&&typeof x.audio_report==="object"&&!Array.isArray(x.audio_report))?x.audio_report:null,
 song_wait_status:_cleanFpStr(x.song_wait_status),audio_sha256:_cleanShaField(x.audio_sha256),
 media_sha256:_cleanShaField(x.media_sha256),media_bytes:_cleanNum(x.media_bytes),remote_verified:x.remote_verified===true,
 approval_pending:(x.approval_pending&&typeof x.approval_pending==="object"&&!Array.isArray(x.approval_pending))?x.approval_pending:null,
 /* 20 Dec approval-render audit: backend ke tags/package_ready/
    photo_proof/visual_reviews migrate mein gir jate the — Approval
    mein Tags hamesha khaali, aur app save/push par cloud se bhi
    ud jate the (posting tags + proof saboot). Ab barkarar:
    tags sirf asal string list, proof sirf plain-object list. */
 package_ready:x.package_ready===true,
 photo_proof:Array.isArray(x.photo_proof)?x.photo_proof.filter(e=>e&&typeof e==="object"&&!Array.isArray(e)).slice(0,64):[],
 visual_reviews:Array.isArray(x.visual_reviews)?x.visual_reviews.filter(e=>e&&typeof e==="object"&&!Array.isArray(e)).slice(0,64):[],
 preview_only:x.preview_only===true,ready_blocked_wajah:_cleanFpStr(x.ready_blocked_wajah),
 /* Human apni video: file khud sync nahi hoti (blob URL mar jata hai),
    sirf pehchan + SHA bachta hai — preview session ka hai. */
 human_presence:x.human_presence===true,
 source_type:_cleanFpStr(x.source_type),
 human_file_name:_cleanFpStr(x.human_file_name).slice(0,180),
 human_file_type:_cleanFpStr(x.human_file_type).slice(0,80),
 human_file_size:_cleanNum(x.human_file_size),
 human_file_last_modified:_cleanNum(x.human_file_last_modified)};
}
/* Media URL sirf http(s)/relative/blob — javascript: jaisi cheez player mein nahi jayegi */
/* Cycle101: media_url=["https://.../x.mp4"]/{toString} String() se
   asal media ban jata tha (runtime reader laundering) — sirf asal
   string hi URL hai, baaki "". */
function safeMediaUrl(u){ if(typeof u!=="string") return "";
 const v=u.trim();
 if(/[\s\u0000-\u001f"'<>\\]/.test(v)) return "";
 return (/^https:\/\//i.test(v)||/^blob:/i.test(v)||/^\/(?!\/)/.test(v)||/^[\w.-]+\/[\w./-]*$/.test(v))?v:""; }
function postMedia(p){ if(!p) return {};
 /* Post par media_url na aaya ho par jude job par ho (sync aadha) toh
    player wahi chalaye — Approval khaali dikhana jhooth hoga.
    Gehri jaanch 17 Dec: song_outputs ke long/teaser/mp3 bhi media
    hain — MP3-only preview pehle hasMedia mein dikhta hi nahi tha. */
 const jobs=(typeof db!=="undefined"&&Array.isArray(db.generation_jobs))
  ?db.generation_jobs.filter(j=>j.post_id===p.id):[];
 const jm=k=>{ for(let i=jobs.length-1;i>=0;i--){ const v=safeMediaUrl(jobs[i][k]); if(v) return v; } return ""; };
 const soUrl=(o,k)=>{ const so=o&&o.song_outputs;
  return so&&so[k]?safeMediaUrl(so[k].media_url):""; };
 const jmSo=k=>{ for(let i=jobs.length-1;i>=0;i--){ const v=soUrl(jobs[i],k); if(v) return v; } return ""; };
 const media=safeMediaUrl(p.media_url)||jm("media_url");
 const video=safeMediaUrl(p.video_url)||jm("video_url")
  ||soUrl(p,"long")||jmSo("long")||soUrl(p,"teaser")||jmSo("teaser");
 const audio=safeMediaUrl(p.audio_url)||jm("audio_url")
  ||soUrl(p,"mp3")||jmSo("mp3");
 return {video:video||(/\.(mp4|webm|mov)(\?|#|$)/i.test(media)?media:""),
  audio:audio||(/\.(mp3|m4a|ogg|wav)(\?|#|$)/i.test(media)?media:""),
  thumb:safeMediaUrl(p.thumbnail_url)||jm("thumbnail_url"),
  generic:(!video&&!audio)?media:""}; }
/* Human video preview sirf is session ka blob hai — db/sync mein kabhi
   nahi jayega (dusre device par mara hua link jhooth hoga), aur
   approval fingerprint mein bhi nahi (blob har session badalta hai,
   SHA hi asal pehchan hai). */
const _humanPreview=new Map();
const humanPreviewUrl=p=>_humanPreview.get(p&&p.id)||"";
const isHumanPost=p=>!!p&&(p.human_presence===true||p.source_type==="human_upload");
function hasMedia(p){ if(humanPreviewUrl(p)) return true;
 const m=postMedia(p); return !!(m.video||m.audio||m.thumb||m.generic); }
const HUMAN_VIDEO_MAX_BYTES=512*1024*1024;
function validateHumanVideoFile(file){
 if(!file||!file.name) return {ok:false,error:"Video file chuno — .mp4 ya .mov"};
 const name=String(file.name);
 if(!/\.(mp4|mov)$/i.test(name)) return {ok:false,error:"Sirf .mp4 / .mov video chalegi — ye file nahi chali: "+name};
 const type=String(file.type||"").toLowerCase();
 if(type&&!["video/mp4","video/quicktime","application/octet-stream"].includes(type))
  return {ok:false,error:"File ka type video nahi lagta ("+type+") — .mp4 / .mov chuno"};
 const size=+file.size||0;
 if(size<=0) return {ok:false,error:"File khaali hai — asal video chuno"};
 if(size>HUMAN_VIDEO_MAX_BYTES) return {ok:false,error:"File 512 MB se badi hai — chhoti copy chuno, preview/SHA yahi device par banta hai"};
 return {ok:true,error:""}; }
async function humanFileSha256(file){
 try{ const subtle=globalThis.crypto&&globalThis.crypto.subtle;
  if(!subtle||!file||typeof file.arrayBuffer!=="function") return "";
  const buf=await file.arrayBuffer();
  const digest=await subtle.digest("SHA-256",buf);
  return [...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
 }catch{ return ""; } }
function humanFileSizeText(n){ const v=+n||0; if(!v)return "";
 if(v<1024)return v+" B"; if(v<1024*1024)return (v/1024).toFixed(1)+" KB";
 if(v<1024*1024*1024)return (v/1024/1024).toFixed(1)+" MB";
 return (v/1024/1024/1024).toFixed(2)+" GB"; }
function humanTag(p){ return isHumanPost(p)
 ? `<span class="tag human-tag">Human presence — apni video</span>`:""; }
function humanMetaHTML(p){ if(!isHumanPost(p)) return "";
 const hasPreview=!!humanPreviewUrl(p);
 return `<div class="meta human-meta">${humanTag(p)}`
  +(p.human_file_name?` File: <b>${esc(p.human_file_name)}</b>`:"")
  +(p.human_file_size?` • ${esc(humanFileSizeText(p.human_file_size))}`:"")
  +`<br>${hasPreview?"Preview is session mein chal raha hai.":"Preview ke liye wahi file phir chuno — file server par upload nahi hui thi, isliye reload ke baad preview khud nahi aata."}`
  +(p.asset_sha256||p.media_sha256?"":`<br>SHA nahi bana hai — approve band rahega, surakshit (HTTPS) page par file phir chuno.`)
  +` Posting isse nahi hogi.</div>`
  +(hasPreview?"":`<div class="actions"><label class="btn ghost small file">Wahi file phir chuno<input type="file" accept=".mp4,.mov,video/mp4,video/quicktime" hidden data-human-file="${esc(p.id)}"></label></div>`); }
/* Apni video Pipeline -> Approval (READY). Koi server upload, koi
   posting nahi: blob preview + naam/size/SHA hi record hai. */
async function addHumanVideoPost(fields,file){
 const v=validateHumanVideoFile(file);
 if(!v.ok){ toast(v.error); return null; }
 if(!fields||fields.humanPresence!==true){
  toast("Human presence wala tick lazmi hai — apni video, khud dikh rahe ho, tabhi aage badhega"); return null; }
 const platform=["youtube","instagram","both"].includes(fields.platform)?fields.platform:"";
 if(!platform){ toast("Platform saaf chuno — YouTube, Instagram ya dono; bina chune entry nahi banegi"); return null; }
 const sha=await humanFileSha256(file);
 const post=addPipelineItem({channel:fields.channel,platform,
  destinations:platform==="both"?["youtube","instagram"]:[platform],
  title:String(fields.title||"").trim()||String(file.name).replace(/\.(mp4|mov)$/i,""),
  script:"",description:fields.description||"",caption:fields.caption||"",
  source:"Apni human video (khud chuni)",musicSource:fields.musicSource||"",
  rights:["green","yellow","red"].includes(fields.rights)?fields.rights:"yellow",
  status:"READY",scheduleDate:fields.scheduleDate||"",scheduleTime:fields.scheduleTime||"",
  human_presence:true,source_type:"human_upload",
  human_file_name:String(file.name).slice(0,180),
  human_file_type:String(file.type||""),human_file_size:+file.size||0,
  human_file_last_modified:+file.lastModified||0,
  media_url:"",video_url:"",audio_url:"",thumbnail_url:"",
  asset_sha256:sha,media_sha256:sha,media_bytes:+file.size||0});
 if(!post) return null;
 try{ _humanPreview.set(post.id,URL.createObjectURL(file)); }catch{}
 save(); renderAll();
 toast(sha?"Apni video Approval mein READY hai — preview dekho, approve tumse, post yahan se nahi hoga"
  :"Apni video Approval mein hai, par is browser mein SHA nahi bana — approve band rahega, surakshit (HTTPS) page se phir chuno");
 return post; }
window.addHumanVideoPost=addHumanVideoPost;
/* Reload ke baad wahi file phir jodna: SHA mila toh hi preview,
   dusri file chup-chaap purani ki jagah nahi legi. */
async function attachHumanVideoFile(postId,file){
 const p=(db.posts||[]).find(x=>x.id===postId);
 if(!p||!isHumanPost(p)){ toast("Human video entry nahi mili"); return null; }
 const v=validateHumanVideoFile(file);
 if(!v.ok){ toast(v.error); return null; }
 const sha=await humanFileSha256(file);
 /* Cycle101: asset_sha256=[sha] String() se asal pehchan ban jata
    tha — present malformed par sentinel (dusri file reject,
    kharab saboot mitega nahi), absent par media_sha256 chain. */
 const _rawSha=(p.asset_sha256!=null&&p.asset_sha256!=="")?p.asset_sha256:p.media_sha256;
 const stored=(typeof _rawSha==="string"?_rawSha.toLowerCase().replace(/^sha256-/,""):(_rawSha==null||_rawSha===""?"":"\ufeff\0malformed-field"));
 if(stored&&sha&&stored!==sha){
  toast("Ye dusri file hai — SHA purani file se nahi mila, preview nahi juda. Wahi file chuno jo pehle chuni thi"); return null; }
 if(stored&&!sha){ toast("Is browser mein SHA jaanch nahi hui — preview nahi juda"); return null; }
 if(!stored&&sha){ p.asset_sha256=sha; p.media_sha256=sha; }
 p.human_file_name=String(file.name).slice(0,180);
 p.human_file_type=String(file.type||""); p.human_file_size=+file.size||0;
 p.human_file_last_modified=+file.lastModified||0; p.media_bytes=+file.size||0;
 const old=_humanPreview.get(p.id);
 try{ _humanPreview.set(p.id,URL.createObjectURL(file)); }catch{}
 if(old&&old!==_humanPreview.get(p.id)){ try{ URL.revokeObjectURL(old); }catch{} }
 save(); renderAll(); toast("Preview jud gaya — ab video dekh kar approve kar sakte ho, post yahan se nahi hoga");
 return p; }
window.attachHumanVideoFile=attachHumanVideoFile;
/* Generation lifecycle — ek hi sach har jagah: Queued -> Running ->
   Rendered (file bani, upload baaki) -> Uploaded (cloud par) ->
   Ready (Approval player) / Blocked (wajah).
   Backend status queued/running/done/blocked rakhta hai; done+media
   aur post READY ho toh Ready, done par media/READY na ho toh Generated. */
function genLifecycle(x,post){
 /* Cycle101: generation_status=["done"]/lifecycle=["ready"] String()
    se nakli Ready ban jata tha — sirf asal string; malformed skip
    karke agla asal status (Mercury tweak), sab malformed toh "". */
 const _firstStr=(...fs)=>{ for(const f of fs){ if(typeof f==="string"&&f.trim()!=="") return f.trim().toLowerCase(); } return ""; };
 const st=_firstStr(x&&x.song_wait_status,x&&x.generation_status,x&&x.status);
 const lc=_firstStr(x&&x.generation_lifecycle);
 if(st==="waiting_for_free_gpu"||lc==="waiting_for_free_gpu") return "WaitingFreeGPU";
 if(st==="waiting_for_free_quota"||lc==="waiting_for_free_quota") return "WaitingFreeQuota";
 if(st==="waiting_for_lyrics"||lc==="waiting_for_lyrics") return "WaitingForLyrics";
 if(st==="waiting_for_vocal_review"||lc==="waiting_for_vocal_review") return "WaitingForVocalReview";
 if(st==="waiting_for_lyric_alignment"||lc==="waiting_for_lyric_alignment") return "WaitingForLyricAlignment";
 if(st==="waiting"||lc==="waiting") return "Waiting";
 if(st==="hold"||lc==="hold") return "Hold";
 if(st==="qa_failed"||lc==="qa_failed"||st==="quality_failed"||lc==="quality_failed") return "QAFailed";
 if(st==="blocked"||lc==="blocked") return "Blocked";
 if(st==="rendered"||lc==="rendered") return "Rendered";
 if(st==="uploaded"||lc==="uploaded") return "Uploaded";
 if(st==="running"||lc==="running") return "Running";
 if(st==="queued"||lc==="queued") return "Queued";
 if(st==="done"||lc==="generated"||lc==="ready"){
   /* Cycle101: media_url=[url] truthy hone se hasMedia nakli true
      hota tha — safeMediaUrl se asal string URL hi saboot hai. */
   const hasMedia=[x&&x.media_url,x&&x.video_url,x&&x.audio_url,x&&x.thumbnail_url,post&&post.media_url,post&&post.video_url,post&&post.audio_url,post&&post.thumbnail_url].some(u=>safeMediaUrl(u));
   if(!hasMedia) return "QAFailed";
   if(lc==="ready"||(post&&post.status==="READY")) return "Ready";
   return "Generated"; }
 return lc?lc[0].toUpperCase()+lc.slice(1):""; }
function jobForPost(post,kind){
 const jobs=Array.isArray(db.generation_jobs)?db.generation_jobs:[];
 const mine=jobs.filter(j=>j.post_id===post.id&&(!kind||j.generation_kind===kind));
 return mine[mine.length-1]||null; }
/* Player asal mein chala ho tabhi approval par player_checked strict
   true likhega (batch16) — fingerprint se bandha, media badla toh
   purana play saboot nahi chalega. Sirf is session ka play gina
   jata hai; bina chalaye approve = player_checked false. */
const _playerPlayed=new Map();
function playerCheckedFor(p,fp){ return !!p&&!!fp&&_playerPlayed.get(p.id)===fp; }
/* Batch27: signed URL expiry guzar chuki ho toh play saboot nahi
   gina jayega — purana/expired link asal playback ka saboot nahi. */
function mediaUrlExpired(u){
 /* Cycle101: non-string src par play saboot nahi — expired maan
    kar fail-closed (null src par bhi notePlayerPlayed nahi). */
 if(typeof u!=="string"||!u) return true;
 try{ const q=new URL(u,location.href).searchParams;
  for(const k of ["Expires","expires","exp","expiry"]){
   const v=q.get(k); if(v===null) continue;
   const n=Number(v); if(Number.isFinite(n)&&n>0)
    return (n>1e12?n:n*1000)<=Date.now();
   const d=Date.parse(v); if(Number.isFinite(d)) return d<=Date.now();
  }
  /* Teesri trial: Supabase signed URL expiry JWT token ke
     andar hoti hai, query exp mein nahi -- parse karo. */
  const tok=q.get("token");
  if(tok){ const parts=tok.split(".");
   if(parts.length===3){ try{
    const payload=JSON.parse(atob(parts[1].replace(/-/g,"+").replace(/_/g,"/")));
    if(Number.isFinite(payload.exp)) return payload.exp*1000<=Date.now();
   }catch{} } }
 }catch{}
 return false; }
function notePlayerPlayed(id){ const p=(db.posts||[]).find(x=>x.id===id); if(!p)return;
 const fp=approvalFingerprint(p); if(fp)_playerPlayed.set(p.id,fp); }
/* Approval tab ka player — media ho toh asal preview, na ho toh saaf khaali haal */
function mediaPlayerHTML(p){ const hp=humanPreviewUrl(p);
 if(hp) return `<div class="media-preview"><video controls preload="metadata" playsinline data-player-post="${esc(p.id||"")}" src="${esc(hp)}" data-media-error="Video load nahi hua — file phir chuno"></video><div class="meta">Apni human video — preview sirf is session mein hai, file kahin upload/post nahi hui.</div></div>`
  +(p.asset_sha256?`<div class="meta">SHA: ${esc(p.asset_sha256)}</div>`:"");
 const m=postMedia(p); let h="";
 if(m.video) h+=`<div class="media-preview"><video controls preload="metadata" playsinline data-player-post="${esc(p.id||"")}" src="${esc(m.video)}"${m.thumb?` poster="${esc(m.thumb)}"`:""} data-media-error="Video load nahi hua — net ya file jaancho"></video><div class="meta"><a href="${esc(m.video)}" target="_blank" rel="noopener">Video kholo / download</a></div></div>`;
 if(m.audio) h+=`<div class="media-preview">${m.thumb&&!m.video?`<img class="media-thumb" src="${esc(m.thumb)}" alt="Thumbnail preview">`:""}<audio controls preload="metadata" data-player-post="${esc(p.id||"")}" src="${esc(m.audio)}" data-media-error="Audio load nahi hua — net ya file jaancho"></audio><div class="meta"><a href="${esc(m.audio)}" target="_blank" rel="noopener">Gaana kholo / download</a></div></div>`;
 if(h) return h+(p.asset_sha256?`<div class="meta">SHA: ${esc(p.asset_sha256)}</div>`:"");
 if(m.thumb) return `<div class="media-preview"><img class="media-thumb" src="${esc(m.thumb)}" alt="Thumbnail preview"></div>`;
 if(m.generic&&/\.(jpe?g|png|webp|gif)(\?|#|$)/i.test(m.generic)) return `<div class="media-preview"><img class="media-thumb" data-player-post="${esc(p.id||"")}" src="${esc(m.generic)}" alt="Photo preview"><div class="meta"><a href="${esc(m.generic)}" target="_blank" rel="noopener">Photo kholo / download</a></div></div>`+(p.asset_sha256?`<div class="meta">SHA: ${esc(p.asset_sha256)}</div>`:"");
 if(m.generic) return `<div class="media-preview"><a href="${esc(m.generic)}" target="_blank" rel="noopener">Media kholo (preview nahi ban paya)</a></div>`;
 if(isHumanPost(p)) return `<div class="media-empty">Apni video ka preview is session mein nahi hai — wahi .mp4/.mov file phir chuno, preview yahi chalega. Bina dekhe approve band hai.</div>`;
 return `<div class="media-empty">${emptyArt("media")}<span>Media abhi nahi aaya — aate hi yahi dikhega.</span></div>`; }

/* ---------- Format guard: HAR pipeline push isi ek darwaze se ---------- */
/* "painting BAN hai / no painting / bina cartoon" jaisi manahi wali baat
   violation nahi hai — warna nightly prompt khud apne niyam par atak jayega. */
function formatViolation(channel,item){
 const rules=FORMAT_RULES[channel]; if(!rules) return "channel galat hai ("+channel+")";
 const hay=[item&&item.title,item&&item.script,item&&item.source,item&&item.description,item&&item.caption]
  .map(x=>String(x||"")).join(" \n ").toLowerCase();
 for(const w of rules.banned){ let i=hay.indexOf(w);
  while(i>=0){ const around=hay.slice(Math.max(0,i-32),i+w.length+32);
   if(!/(\bban\b|banned|nahi|\bno\b|without|bina|\bmat\b|never|not allowed)/.test(around))
    return CHANNELS[channel].name+" par '"+w+"' BAN hai — "+rules.rule;
   i=hay.indexOf(w,i+w.length); } }
 return "";
}
/* Central guarded push. Blocked ho toh null + saaf wajah (toast), pipeline mein nahi jayega. */
function addPipelineItem(item,opts){ opts=opts||{};
 const reason=formatViolation(item&&item.channel,item||{});
 if(reason){ if(opts.toast!==false) toast("Roka gaya: "+reason); return null; }
 const post={id:uid(),platform:"",description:"",caption:"",source:"",musicSource:"Pixabay / library",
  rights:"green",status:"IDEA",scheduleDate:"",scheduleTime:"",views:0,likes:0,comments:0,shares:0,
  saves:0,retention:0,flops:0,analysisNote:"",created:today(),...item};
 if(!Array.isArray(post.destinations)||!post.destinations.length)
  post.destinations=post.platform==="both"?["youtube","instagram"]
   :["youtube","instagram"].includes(post.platform)?[post.platform]:[];
 post.id=cleanId(post.id);
 post.scheduleDate=_cleanScheduleDate(post.scheduleDate); post.scheduleTime=_cleanScheduleTime(post.scheduleTime);
 db.posts.push(post); return post; }
const guardedPush=addPipelineItem;
const _objs=a=>Array.isArray(a)?a.filter(x=>x&&typeof x==="object"):[];
function migrate(d){
 if(!d || typeof d!=="object") return seed();
 const raw = Array.isArray(d.posts) ? d.posts
 : Array.isArray(d.reels) ? d.reels.map(r=>({platform:"",description:"",source:"",scheduleDate:"",scheduleTime:"",
 likes:0,comments:0,shares:0,saves:0,retention:0,analysisNote:"",...r})) : [];
 return { posts:raw.map(_cleanPost).filter(Boolean),
 /* Cycle97: replies migrate String() laundering band — channel=
    ["ramtech"] array hi reh jata tha, "evil" chup-chaap "snap",
    platform evil/["instagram"] chup-chaap "youtube",
    comment_id=["c1"]/dedup_key=["key"] asal ban kar replyLedger
    dedupe match launder karte the, approved_at/sent_at=[timestamp]
    nakli approval/sent saboot bante the. Mercury audit high
    severity READY-WITH-CONDITIONS: sentinel dedup_key ledger se
    match nahi karega (fail-closed, sahi), status SENT/APPROVED
    PENDING reset nahi (dobara bhejna zyada khatarnak), sentinel
    channel par renderReplies/ansPending guard. Normal reply
    byte-identical, absent par purane default. */
 replies:_objs(d.replies).map(r=>({id:cleanId(r.id),
  comment_id:_cleanFpStr(_fpFallback(r.comment_id,cleanId(r.id))),
  channel:_cleanChannelField(r.channel),
  platform:_cleanReplyPlatformField(r.platform),author:_cleanFpStr(r.author),text:_cleanFpStr(r.text),
  draft:_cleanFpStr(r.draft),kind:_cleanFpStr(r.kind),action:_cleanFpStr(r.action),
  needs_approval:r.needs_approval!==false,dedup_key:_cleanFpStr(r.dedup_key),
  status:["DONE","SENT","APPROVED"].includes(r.status)?r.status:"PENDING",
  approved_at:_cleanFpStr(r.approved_at),sent_at:_cleanFpStr(r.sent_at),
  reply_error:_cleanFpStr(r.reply_error),created:_cleanFpStr(r.created,today())})),
 replyLedger:_objs(d.replyLedger||d.reply_ledger),
 /* Cycle98: trends+shayari migrate String() laundering band — trend
    channel=["ramtech"] array hi reh jata tha, "evil" chup-chaap "snap"
    (galat channel par rights-green idea), topic/source/created array
    asal ban jate the; shayari dev/hing/mood/date array asal text aur
    used=["true"] unused ban kar anti-repeat tootta tha. Mercury audit
    high severity READY-WITH-CONDITIONS: malformed text par bhi
    used=true (sentinel script wala garbage post bhi nahi), score
    strict, health-check loop _cleanUsedField se, sentinel channel
    trend render/stats filter se bahar (fail-closed) + health mein
    dikhega. Normal trend/shayari byte-identical, absent par default. */
 trends:_objs(d.trends).map(t=>({id:cleanId(t.id),channel:_cleanChannelField(t.channel),
  topic:_cleanFpStr(t.topic),source:_cleanFpStr(t.source),score:_cleanTrendScore(t.score),created:_cleanFpStr(t.created,today())})),
 shayari:_objs(d.shayari).map(x=>({id:cleanId(x.id),dev:_cleanFpStr(x.dev),hing:_cleanFpStr(x.hing),
  mood:_cleanFpStr(x.mood),
  used:_cleanUsedField(x.used)||[x.dev,x.hing,x.mood].some(v=>v!=null&&v!==""&&typeof v!=="string"),
  date:_cleanFpStr(x.date,today())})),
 paused:_cleanPaused(d.paused), usage:_cleanUsage(d.usage),
 nightlyPrompts:_objs(d.nightlyPrompts), nightlyReplyDrafts:_objs(d.nightlyReplyDrafts),
 /* Backend ke nightly hisaab migrate mein udne nahi chahiye — Analysis
    tab nightlyAnalytics dikhata hai, baaki bhi saath rehte hain. */
 /* Cycle107: nightlyAnalytics/WinnerFlop/Posting array-form
    laundering band — typeof []==="object" se array pass ho jata tha
    (baaki sibling nightlyAnalyticsLearning/ResearchBriefs par
    !Array.isArray pehle se tha, ye teen chhoote the), named prop
    JSON sync mein ud jate the. Pack import bhi koi bhi truthy
    (string/array/number) le leta tha. Mercury audit APPROVE-WITH-
    TWEAKS (2584 token): asal lekhak plain dict likhta hai, fallback
    null (seed null, card !a jaanchta hai), import par malformed
    aaye toh purana asal data barkarar (null se overwrite nahi),
    reader card par bhi Array guard. Normal dict byte-identical. */
 nightlyAnalytics:(d.nightlyAnalytics&&typeof d.nightlyAnalytics==="object"&&!Array.isArray(d.nightlyAnalytics))?d.nightlyAnalytics:null,
 learningDirectives:(d.learningDirectives&&typeof d.learningDirectives==="object"&&!Array.isArray(d.learningDirectives))?d.learningDirectives:null,
 nightlyWinnerFlop:(d.nightlyWinnerFlop&&typeof d.nightlyWinnerFlop==="object"&&!Array.isArray(d.nightlyWinnerFlop))?d.nightlyWinnerFlop:null,
 nightlyPosting:(d.nightlyPosting&&typeof d.nightlyPosting==="object"&&!Array.isArray(d.nightlyPosting))?d.nightlyPosting:null,
 nightlyPackBuilt:_cleanFpStr(d.nightlyPackBuilt),
 nightlyPostingPlans:_objs(d.nightlyPostingPlans),
 nightlyAnalyticsLearning:(d.nightlyAnalyticsLearning&&typeof d.nightlyAnalyticsLearning==="object"&&!Array.isArray(d.nightlyAnalyticsLearning))?d.nightlyAnalyticsLearning:null,
 nightlyResearchBriefs:(d.nightlyResearchBriefs&&typeof d.nightlyResearchBriefs==="object"&&!Array.isArray(d.nightlyResearchBriefs))?d.nightlyResearchBriefs:{},
 nightlyShadowPlan:(d.nightlyShadowPlan&&typeof d.nightlyShadowPlan==="object"&&!Array.isArray(d.nightlyShadowPlan))?d.nightlyShadowPlan:null,
 nightlyRouterSelections:(d.nightlyRouterSelections&&typeof d.nightlyRouterSelections==="object"&&!Array.isArray(d.nightlyRouterSelections))?d.nightlyRouterSelections:null,
 /* Canonical naam generation_jobs hai (backend wahi padhta/likhta hai);
    purana generationQueue mile toh usi mein mil jata hai, id dedupe. */
 generation_jobs:(()=>{ const seen=new Set(),out=[];
  for(const j of [..._objs(d.generation_jobs),..._objs(d.generationQueue)]){
   const id=cleanId(j.id); if(seen.has(id)) continue; seen.add(id);
   const st=_cleanFpStr(_fpFallback(j.generation_status,j.status));
   out.push({id,post_id:j.post_id?cleanId(j.post_id):"",
    channel:_cleanChannelField(j.channel),title:_cleanFpStr(j.title),
    script:_cleanFpStr(j.script),description:_cleanFpStr(j.description),
    caption:_cleanFpStr(j.caption),
    tags:(Array.isArray(j.tags)?j.tags.filter(t=>typeof t==="string"&&t.trim()).map(t=>t.trim().slice(0,80)).slice(0,30)
     :(typeof j.tags==="string"&&j.tags.trim()?j.tags.split(/[ ,]+/).filter(Boolean).slice(0,30):[])),
    thumbnail_error:_cleanFpStr(j.thumbnail_error),
    generation_kind:_cleanFpStr(_fpFallback(j.generation_kind,j.kind)),
    status:st,generation_status:st,requested_at:_cleanFpStr(j.requested_at),
    source:_cleanFpStr(j.source),media_url:_cleanMediaUrlField(j.media_url),
    media_bucket:cleanBucket(j.media_bucket),media_path:cleanObjectPath(j.media_path),media_expires_at:_cleanFpStr(j.media_expires_at),
    video_url:_cleanMediaUrlField(j.video_url),audio_url:_cleanMediaUrlField(j.audio_url),
    thumbnail_url:_cleanMediaUrlField(j.thumbnail_url),lyrics:_cleanFpStr(j.lyrics),
    lines:_cleanJobLines(j.lines),
    reel_kind:_cleanFpStr(j.reel_kind),thumbnail_title:_cleanFpStr(j.thumbnail_title),
    image_prompt:_cleanFpStr(j.image_prompt),topic:_cleanFpStr(j.topic),
    image_route:_cleanFpStr(j.image_route),image_model:_cleanFpStr(j.image_model),
    image_route_proof:(typeof cleanImageRouteProof === "function" ?
      cleanImageRouteProof(j.image_route_proof) : null),
    photo_caption_lines:(typeof cleanPhotoCaptionLines === "function" ?
      cleanPhotoCaptionLines(j.photo_caption_lines) : []),
    generation_lifecycle:_cleanFpStr(j.generation_lifecycle),
    started_at:_cleanFpStr(j.started_at),finished_at:_cleanFpStr(j.finished_at),
    route:_cleanFpStr(j.route),generation_note:_cleanFpStr(j.generation_note),
    generation_error:_cleanFpStr(j.generation_error),
    generation_artifact:_cleanFpStr(j.generation_artifact),
    crash_requeue_count:_cleanCounter(j.crash_requeue_count),
    retry_count:_cleanCounter(j.retry_count),
    generated_at:_cleanFpStr(j.generated_at),
    /* Gehri jaanch 17 Dec: preview saboot migrate mein na ude —
       pehle app save karte hi preview_only/song_outputs gir jate
       the, Approval card gayab ho jata tha. */
    preview_only:j.preview_only===true,
    ready_blocked_wajah:_cleanFpStr(j.ready_blocked_wajah),
    song_outputs:(j.song_outputs&&typeof j.song_outputs==="object"&&!Array.isArray(j.song_outputs))?j.song_outputs:null,
    song_package:(j.song_package&&typeof j.song_package==="object"&&!Array.isArray(j.song_package))?j.song_package:null,
    approval_pending:(j.approval_pending&&typeof j.approval_pending==="object"&&!Array.isArray(j.approval_pending))?j.approval_pending:null,
    vocal_report:(j.vocal_report&&typeof j.vocal_report==="object"&&!Array.isArray(j.vocal_report))?j.vocal_report:null,
    alignment:(j.alignment&&typeof j.alignment==="object"&&!Array.isArray(j.alignment))?j.alignment:null,
    lyrics_record:(j.lyrics_record&&typeof j.lyrics_record==="object"&&!Array.isArray(j.lyrics_record))?j.lyrics_record:null,
    audio_report:(j.audio_report&&typeof j.audio_report==="object"&&!Array.isArray(j.audio_report))?j.audio_report:null,
    song_wait_status:_cleanFpStr(j.song_wait_status),
    package_ready:j.package_ready===true,remote_verified:j.remote_verified===true,
    media_sha256:_cleanShaField(j.media_sha256),asset_sha256:_cleanShaField(j.asset_sha256),
    media_bytes:_cleanNum(j.media_bytes),
    photo_proof:Array.isArray(j.photo_proof)?j.photo_proof.filter(e=>e&&typeof e==="object"&&!Array.isArray(e)).slice(0,64):[],
    visual_reviews:Array.isArray(j.visual_reviews)?j.visual_reviews.filter(e=>e&&typeof e==="object"&&!Array.isArray(e)).slice(0,64):[],
    /* C2/C12: pronunciation + vocal attempt haal migrate mein
       na ude — warna app save karte hi approval/attempt gayab. */
    unknown_words:Array.isArray(j.unknown_words)?j.unknown_words.filter(w=>typeof w==="string"&&/^[A-Za-z]{1,60}$/.test(w)).slice(0,40):[],
    pronunciation_suggestions:(j.pronunciation_suggestions&&typeof j.pronunciation_suggestions==="object"&&!Array.isArray(j.pronunciation_suggestions))?j.pronunciation_suggestions:{},
    pronunciation_approved:(j.pronunciation_approved&&typeof j.pronunciation_approved==="object"&&!Array.isArray(j.pronunciation_approved))?j.pronunciation_approved:{},
    vocal_attempts:_cleanCounter(j.vocal_attempts),
    vocal_attempts_total:_cleanCounter(j.vocal_attempts_total),
    vocal_attempts_lyrics_sha:_cleanShaField(j.vocal_attempts_lyrics_sha),
    song_improvement:(j.song_improvement&&typeof j.song_improvement==="object"&&!Array.isArray(j.song_improvement))?j.song_improvement:null,
    resume_count:_cleanCounter(j.resume_count),
    fix_resume_count:_cleanCounter(j.fix_resume_count),
    fix_resumed_on:_cleanFpStr(j.fix_resumed_on),
    waiting_since:_cleanFpStr(j.waiting_since)}); }
  return out; })(),
 noveltyLedger:_objs(d.noveltyLedger), noveltyEvents:_objs(d.noveltyEvents), noveltyReservations:_objs(d.noveltyReservations), assetRegistry:_objs(d.assetRegistry), rightsJournal:_objs(d.rightsJournal),
 mediaFingerprints:_objs(d.mediaFingerprints),
 effectCooldownLedger:_objs(d.effectCooldownLedger),
 postingLedger:_objs(d.postingLedger),
 /* Backend keys app save par na udein (17 Dec wiring): trends cache,
    competitor pool/fresh-skip, quota ledger — warna quota dobara
    jalega aur cap ginati shuru se hogi. */
 trends_cache:(d.trends_cache&&typeof d.trends_cache==="object"&&!Array.isArray(d.trends_cache))?d.trends_cache:{},
 competitors:(d.competitors&&typeof d.competitors==="object"&&!Array.isArray(d.competitors))?d.competitors:{},
 competitors_status:(d.competitors_status&&typeof d.competitors_status==="object"&&!Array.isArray(d.competitors_status))?d.competitors_status:{},
 competitors_summary:(d.competitors_summary&&typeof d.competitors_summary==="object"&&!Array.isArray(d.competitors_summary))?d.competitors_summary:null,
 provider_usage_ledger:(d.provider_usage_ledger&&typeof d.provider_usage_ledger==="object"&&!Array.isArray(d.provider_usage_ledger))?d.provider_usage_ledger:null,
 /* Photo-post novelty hashes (Cycle52 apply, 16 Dec): sirf
    64-hex lowercase, dedupe, cap 1000 — galat entry chup-chaap
    saaf, baaki ledger jaisa hi migrate vyavhaar. */
 photoPostSeenHashes:(()=>{ const seen=new Set(),out=[];
  for(const h of Array.isArray(d.photoPostSeenHashes)?d.photoPostSeenHashes:[]){
   if(typeof h==="string"&&/^[0-9a-f]{64}$/.test(h)&&!seen.has(h)){
    seen.add(h); out.push(h); } }
  return out.slice(-1000); })(),
 /* Owner ka Final OK migrate mein udna nahi chahiye (15 Dec CAS jaanch
    mein mila) — sirf sakht true bache, truthy 1/"true" nahi. */
 /* Chotu memory (17 Dec): bounded 50, har entry saaf text 300
    akshar tak — secret jaisi cheez migrate mein bhi nahi bachegi. */
 chotuMemory:(Array.isArray(d.chotuMemory)?d.chotuMemory:[])
  .map(m=>typeof m==="string"?m:(m&&typeof m.text==="string"?m.text:""))
  .map(t=>t.replace(/\s+/g," ").trim().slice(0,300))
  .filter(t=>t&&!/(api[_-]?key|secret|password|token)\s*[:=]/i.test(t))
  .slice(-50),
 aiQueue:_cleanAIQueue(d.aiQueue).slice(0,50),
 aiAnswersStatus:_cleanFpStr(d.aiAnswersStatus),
 postingFinalOk:d.postingFinalOk===true,
 /* C2: owner-approved pronunciation map migrate/sync mein bache. */
 pronunciation_approved:(()=>{ const out={};
  const src=(d.pronunciation_approved&&typeof d.pronunciation_approved==="object"&&!Array.isArray(d.pronunciation_approved))?d.pronunciation_approved:{};
  for(const [k,v] of Object.entries(src).slice(0,500)){
   if(/^[A-Za-z]{1,60}$/.test(k)&&typeof v==="string"&&/[\u0900-\u097F]/.test(v)&&!/[A-Za-z]/.test(v)&&v.length<=60)
    out[k.toLowerCase()]=v.trim(); }
  return out; })(),
 updatedAt:_cleanUpdatedAt(d.updatedAt) };
}
let db;
const _rawBoot=(()=>{ try{ return localStorage.getItem("mgmtAppV1"); }catch{ return null; } })();
try { db = migrate(JSON.parse(_rawBoot));
 /* saaf kiya data wapas rakho, par updatedAt mat badhao — sync mein cloud ka naya data na ude */
 if(_rawBoot&&JSON.stringify(db)!==_rawBoot){ try{ localStorage.setItem("mgmtAppV1",JSON.stringify(db)); }catch{} } }
catch { /* SEV-4: kharab data seed se dabane se pehle quarantine — purani
   quarantine overwrite nahi, recovery ka raasta bacha rahe */
 if(_rawBoot){ try{ if(!localStorage.getItem("mgmtCorruptBackup"))
   localStorage.setItem("mgmtCorruptBackup",_rawBoot); }catch{}
  try{ console.warn("mgmtAppV1 kharab tha — raw copy mgmtCorruptBackup mein surakshit, seed se shuru"); }catch{} }
 db = seed(); }
localStorage.removeItem("mgmtAIKeys"); /* purani browser AI key saaf — ab sirf GitHub Secrets */
const save = () => { db.updatedAt=new Date().toISOString(); try{ localStorage.setItem("mgmtAppV1",JSON.stringify(db)); }catch{ toast("Storage bhara hai — Settings se backup export karke purana data saaf karo"); } };

function toast(msg){ const t=document.getElementById("toast"); if(!t)return; t.textContent=msg;
 t.dataset.kind=/fail|band hai|nahi hoga|error|roka|expire|galat|kharab/i.test(String(msg))?"bad":
  /ho gaya|approved|copy ho|save|chalu ho/i.test(String(msg))?"ok":"info";
 t.classList.add("show"); clearTimeout(t._hideT); t._hideT=setTimeout(()=>t.classList.remove("show"),3200); }
/* ---------- v2 art helpers: har cheez ke saath chhoti image (SVG) ---------- */
const CH_LOGO={
 snap:'<svg class="ch-logo snap" viewBox="0 0 40 40" aria-hidden="true"><rect x="2" y="2" width="36" height="36" rx="11" fill="#c2334f"/><circle cx="15" cy="17" r="2.4" fill="#fff"/><circle cx="25" cy="17" r="2.4" fill="#fff"/><path d="M13 24q7 6 14 0" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><path d="M20 4l-4-2.4v4.8zM20 4l4-2.4v4.8z" fill="#f08aa0"/></svg>',
 ramtech:'<svg class="ch-logo ramtech" viewBox="0 0 40 40" aria-hidden="true"><rect x="2" y="2" width="36" height="36" rx="11" fill="#17679e"/><path d="M13 14l7 6-7 6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="M22 27h7" stroke="#9fd4f5" stroke-width="3" stroke-linecap="round"/></svg>',
 editing:'<svg class="ch-logo editing" viewBox="0 0 40 40" aria-hidden="true"><rect x="2" y="2" width="36" height="36" rx="11" fill="#8f5c06"/><path d="M11 16V11h5M24 11h5v5M29 24v5h-5M16 29h-5v-5" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><circle cx="20" cy="20" r="4" fill="none" stroke="#ffe1a8" stroke-width="2.6"/></svg>'};
const CH_ART={
 snap:'<svg class="ch-art" viewBox="0 0 96 64" aria-hidden="true"><circle cx="30" cy="30" r="21" fill="#f9e6ea"/><circle cx="23" cy="27" r="3" fill="#c2334f"/><circle cx="37" cy="27" r="3" fill="#c2334f"/><path d="M20 37q10 9 20 0" fill="none" stroke="#c2334f" stroke-width="3.4" stroke-linecap="round"/><path d="M62 14l2.4 6 6 2.4-6 2.4L62 31l-2.4-6.2-6-2.4 6-2.4z" fill="#e8930c"/><path d="M76 38c-3-4.6-10.6-1.6-9.2 3.8.8 4.6 6 6.8 9.2 9.8 3.2-3 8.4-5.2 9.2-9.8C86.6 36.4 79 33.4 76 38z" fill="#e0526e"/></svg>',
 ramtech:'<svg class="ch-art" viewBox="0 0 96 64" aria-hidden="true"><rect x="10" y="10" width="52" height="40" rx="8" fill="#1e2c38"/><path d="M20 22l9 8-9 8" fill="none" stroke="#7cc4e8" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M34 40h14" stroke="#e8930c" stroke-width="3.6" stroke-linecap="round"/><circle cx="78" cy="20" r="4" fill="#17679e"/><circle cx="86" cy="38" r="4" fill="#e0526e"/><circle cx="72" cy="50" r="4" fill="#e8930c"/><path d="M78 24l6 10M82 40l-6 7M74 47l-12-8" stroke="#b9c9d4" stroke-width="2.2"/></svg>',
 editing:'<svg class="ch-art" viewBox="0 0 96 64" aria-hidden="true"><rect x="8" y="12" width="38" height="40" rx="7" fill="#f5ecd9"/><circle cx="27" cy="26" r="6" fill="#e8930c"/><path d="M12 48l11-13 8 8 6-6 5 11z" fill="#8f5c06"/><rect x="50" y="12" width="38" height="40" rx="7" fill="#8f5c06"/><circle cx="69" cy="26" r="6" fill="#ffe1a8"/><path d="M54 48l11-13 8 8 6-6 5 11z" fill="#fff7f0"/><path d="M44 30h8M49 26l4 4-4 4" fill="none" stroke="#c2334f" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'};
const channelLogo=k=>CH_LOGO[k]||CH_LOGO.snap;
const channelArt=k=>CH_ART[k]||CH_ART.snap;
function emptyArt(kind){
 const face='<circle cx="46" cy="34" r="17" fill="#ffe3b3" stroke="#b45309" stroke-width="2.4"/><ellipse cx="40" cy="32" rx="2.6" ry="3.6" fill="#1f2937"/><ellipse cx="52" cy="32" rx="2.6" ry="3.6" fill="#1f2937"/><ellipse cx="35" cy="39" rx="4" ry="2.6" fill="#e0526e" opacity=".55"/><ellipse cx="57" cy="39" rx="4" ry="2.6" fill="#e0526e" opacity=".55"/><path d="M41 41q5 4 10 0" fill="none" stroke="#92400e" stroke-width="2.4" stroke-linecap="round"/>';
 const art={
  approval:'<rect x="14" y="12" width="30" height="42" rx="6" fill="#f9e6ea"/><path d="M22 30l5 5 9-10" fill="none" stroke="#c2334f" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>',
  schedule:'<rect x="10" y="14" width="34" height="36" rx="7" fill="#f5ecd9"/><path d="M10 26h34M20 10v8M34 10v8" stroke="#8f5c06" stroke-width="3" stroke-linecap="round"/><path d="M66 16a9 9 0 1 0 6 15 11 11 0 0 1-6-15z" fill="#e8930c"/>',
  pipeline:'<path d="M12 14h32l-12 15v13l-8 5V29z" fill="#e3edf5" stroke="#17679e" stroke-width="2.6" stroke-linejoin="round"/><path d="M70 52q0-12 9-16-1 11-9 16zM70 52q0-10-8-13 0 9 8 13z" fill="#4cc38a"/>',
  reply:'<path d="M10 16h36v24H24L12 50V40h-2z" fill="#e3edf5" stroke="#17679e" stroke-width="2.6" stroke-linejoin="round"/><path d="M19 26h18M19 33h12" stroke="#17679e" stroke-width="3" stroke-linecap="round"/>',
  analysis:'<path d="M14 54V34M28 54V22M42 54V40" stroke="#c2334f" stroke-width="7" stroke-linecap="round"/><path d="M10 30l16-10 12 7 16-14" fill="none" stroke="#e8930c" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>',
  media:'<rect x="10" y="14" width="40" height="34" rx="8" fill="#2b3f4c"/><path d="M26 24l14 7-14 7z" fill="#fff"/>',
  generic:'<circle cx="28" cy="34" r="19" fill="#f5e3db"/><path d="M28 22l3 7.4 8 .8-6 5.4 1.8 7.8L28 39.2 21.2 43.4 23 35.6l-6-5.4 8-.8z" fill="#e8930c"/>'};
 return '<svg class="empty-art" viewBox="0 0 92 64" aria-hidden="true">'+(art[kind]||art.generic)+face+'</svg>';}
/* Sparkline: channel ke asal post views ka trend (data na ho toh seedhi rekha, jhooth nahi) */
function sparkline(k){
 const vals=db.posts.filter(p=>p.channel===k).slice(-12).map(p=>Number(p.views)||0);
 const pts=vals.length>=2?vals:[0,0];
 const max=Math.max(...pts,1), W=120, H=34;
 const xy=pts.map((v,i)=>[Math.round(i*(W-8)/(pts.length-1))+4,Math.round(H-4-(v/max)*(H-10))]);
 const line=xy.map(p=>p.join(",")).join(" ");
 return '<svg class="spark" viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" aria-hidden="true">'+
  '<polygon class="spark-fill" points="4,'+H+' '+line+' '+(W-4)+','+H+'"/>'+
  '<polyline points="'+line+'"/><circle cx="'+xy[xy.length-1][0]+'" cy="'+xy[xy.length-1][1]+'" r="3.2"/></svg>';}
/* Confetti: approve jaise asal pal par, 24 tukde, reduced-motion par band */
function celebrate(){
 try{
  if(reducedMotion()||document.body.classList.contains("ff-no-anim"))return;
  const box=document.getElementById("confetti"); if(!box)return;
  const rang=["#e0526e","#1f8fd1","#e8930c","#4cc38a","#c15f3c"];
  for(let i=0;i<24;i++){ const s=document.createElement("i");
   s.style.left=(18+Math.random()*64)+"vw"; s.style.top="-20px";
   s.style.background=rang[i%rang.length];
   s.style.setProperty("--dx",Math.round((Math.random()-.5)*260)+"px");
   s.style.setProperty("--rot",Math.round(360+Math.random()*540)+"deg");
   s.style.animationDelay=(Math.random()*.25)+"s";
   box.appendChild(s); setTimeout(()=>s.remove(),2100); }
 }catch{} }

function rightsTag(r){
 return r==="green" ? `<span class="tag green">Rights saaf</span>`
 : r==="yellow" ? `<span class="tag yellow">Rights jaanch baaki</span>`
 : `<span class="tag red">Rights red — monetize nahi</span>`;
}
/* Khaali platform par "• •" double bullet banta tha — sirf bhare
   hisse bullet se jodo, khaali hissa bullet ke saath nahi. */
const metaHead = p => [CHANNELS[p.channel]?(CHANNELS[p.channel]||{}).name||"channel tay nahi":"",
 PLATFORM_HI[p.platform]||"",
 p.scheduleDate?esc(p.scheduleDate)+(p.scheduleTime?" "+esc(p.scheduleTime):""):""]
 .filter(Boolean).join(" • ");
const postLine = p => `<b>${esc(p.title)}</b> — ${metaHead(p)} • ${STAGE_HI[p.status]}`;

/* ---------- Dashboard ---------- */
/* Strict CSP: progress width inline style ki jagah data-pct + CSSOM (style-src se block nahi) */
function syncProgressBars(){ document.querySelectorAll('#channelCards .progress[data-pct]').forEach(function(bar){ var raw=Number(bar.getAttribute('data-pct')); var pct=Number.isFinite(raw)?Math.min(100,Math.max(0,raw)):0; var inner=bar.querySelector(':scope > i'); if(inner)inner.style.width=pct+'%'; }); }
function renderDashboard(){
 const ready = db.posts.filter(p=>(p.status==="READY"&&hasMedia(p))||isPreviewReview(p)).length+previewJobs().length;
 const dueToday = db.posts.filter(p=>!db.paused[p.channel] && p.scheduleDate===today() && !["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length;
 const replyPending = db.replies.filter(r=>r.status==="PENDING").length;
 const analysisDue = db.posts.filter(p=>p.status==="POSTED").length;
 document.getElementById("todayLine").innerHTML =
 `<b>Aaj:</b> ${dueToday} post · ${ready} approval · ${replyPending} reply · ${analysisDue} analysis baaki`;
 try{ document.title=(ready>0?"("+ready+") ":"")+"Channel Manager"; }catch{}
 /* Samay ke hisaab se salaam + din-ring (asal ginati se) */
 const hr=new Date().getHours();
 const salaam=hr<5?"Shubh raatri":hr<12?"Suprabhat":hr<17?"Namaste":hr<21?"Shubh sandhya":"Shubh raatri";
 const ht=document.getElementById("heroTitle"); if(ht) ht.innerHTML=salaam+", Rishabh. <span class=\"grey\">Aaj ka kaam taiyaar hai.</span>";
 const hs=document.getElementById("heroSub");
 if(hs) hs.textContent=new Date().toLocaleDateString("hi-IN",{weekday:"long",day:"numeric",month:"long"})+" · "+(ready>0?ready+" approval tumhara intezaar kar raha hai":"aaj ka kaam saaf hai");
 const ring=document.getElementById("heroRing");
 if(ring){ const kul=dueToday+ready+replyPending+analysisDue;
  const done=db.posts.filter(p=>p.scheduleDate===today()&&["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length;
  const pct=kul+done>0?Math.round(done/(kul+done)*100):100;
  const C=2*Math.PI*44;
  ring.innerHTML='<svg viewBox="0 0 104 104"><defs><linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e0526e"/><stop offset=".55" stop-color="#1f8fd1"/><stop offset="1" stop-color="#e8930c"/></linearGradient></defs>'+
   '<circle class="ring-bg" cx="52" cy="52" r="44"/><circle class="ring-fg" cx="52" cy="52" r="44" stroke-dasharray="'+C.toFixed(1)+'" stroke-dashoffset="'+(C*(1-pct/100)).toFixed(1)+'"/></svg>'+
   '<div class="ring-num"><span>'+pct+'%</span><span class="ring-lbl">aaj ka safar</span></div>'; }
 document.getElementById("approvalCount").textContent = ready || "";
 document.getElementById("replyCount").textContent = replyPending || "";
 const navA=document.getElementById("approvalCountNav"); if(navA) navA.textContent=ready||"";
 const navR=document.getElementById("replyCountNav"); if(navR) navR.textContent=replyPending||"";
 /* Hero summary — kholte hi samajh aaye */
 const heroStats=document.getElementById("heroStats");
 if(heroStats){
 const statIc={
  schedule:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
  approval:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/></svg>',
  replies:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/></svg>',
  analysis:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/></svg>'};
 const stat=(n,lbl,go,tab)=>`<button type="button" class="stat" data-goto="${tab}"><span class="stat-ic">${statIc[tab]||""}</span><span class="num" data-count="${n}">${n}</span><span class="lbl">${lbl}</span><span class="go">${go} →</span></button>`;
 heroStats.innerHTML =
 stat(dueToday,"Aaj ke post","Calendar dekho","schedule")+
 stat(ready,"Approval ready","Approval kholo","approval")+
 stat(replyPending,"Reply baaki","Reply kholo","replies")+
 stat(analysisDue,"Analysis baaki","Analysis kholo","analysis");
 }
 const pipeBar=document.getElementById("pipeBar");
 if(pipeBar){const kul2=dueToday+ready+replyPending+analysisDue;
  pipeBar.style.width=(kul2>0?Math.round(ready/kul2*100):0)+"%";
  const ph=document.getElementById("pipeHint");
  if(ph)ph.textContent=ready>0?ready+" item Approval mein tumhara intezaar kar raha hai — post sirf final OK par.":"Media Approval mein aayega, post sirf tumhare final OK par.";}
 const heroCh=document.getElementById("heroChannels");
 if(heroCh) heroCh.innerHTML = Object.entries(CHANNELS).map(([k,c])=>{
 const inPipe=db.posts.filter(p=>p.channel===k && !["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length;
 return `<button type="button" class="hero-chip" data-goto="channels">${channelLogo(k)}${c.name} · ${inPipe} pipeline mein${db.paused[k]?" · ruka":""}</button>`;
 }).join("");
 document.getElementById("channelCards").innerHTML = Object.entries(CHANNELS).map(([k,c])=>{
 const posted = db.posts.filter(p=>p.channel===k && ["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length;
 const inPipe = db.posts.filter(p=>p.channel===k && !["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length;
 const views = db.posts.filter(p=>p.channel===k).reduce((s,p)=>s+(p.views||0),0);
 const pct = Math.min(100, Math.round(posted/c.target*100));
 const next = db.posts.filter(p=>p.channel===k && p.scheduleDate && !["POSTED","ANALYSED","IMPROVE"].includes(p.status))
 .sort((a,b)=>(a.scheduleDate+a.scheduleTime).localeCompare(b.scheduleDate+b.scheduleTime))[0];
 return `<div class="card ch-card ch-${k}" data-goto="channels" role="button" tabindex="0" aria-label="${c.name} ka poora haal dekho"><div class="ch-head">${channelLogo(k).replace('class="ch-logo','class="ch-logo big')}<h2>${c.name}</h2>${channelArt(k)}</div>
 <div class="meta">${c.yt} · ${c.insta}</div>
 <div class="ch-nums">
 <div><b><span data-count="${posted}">${posted}</span>/${c.target}</b><span>Posted / lakshya</span></div>
 <div><b data-count="${inPipe}">${inPipe}</b><span>Pipeline mein</span></div>
 <div><b data-count="${views}">${views.toLocaleString("en-IN")}</b><span>Kul views</span></div>
 </div>
 <div class="progress" data-pct="${pct}"><i></i></div>
 <div class="meta">${db.paused[k]?"Channel ruka hua hai":next?"Agla: <b>"+esc(next.title)+"</b> · "+esc(next.scheduleDate):"Agla post tay nahi"}</div>${sparkline(k)}</div>`;
 }).join("");
 syncProgressBars();
 const due = db.posts.filter(p=>p.scheduleDate && p.scheduleDate<=plusDays(1) && !["POSTED","ANALYSED","IMPROVE"].includes(p.status))
 .sort((a,b)=>(a.scheduleDate+a.scheduleTime).localeCompare(b.scheduleDate+b.scheduleTime));
 document.getElementById("duePosts").innerHTML = due.length
 ? due.map(p=>`<div class="meta">• ${postLine(p)}</div>`).join("")
 : `<div class="meta">${emptyArt("schedule")}Aaj/kal kuch schedule nahi.</div>`;
 const flops = db.posts.filter(p=>p.flops>=3);
 const winners = db.posts.filter(p=>p.status==="ANALYSED" && p.views>=1000);
 document.getElementById("loopBox").innerHTML =
 `<div class="meta">3 baar flop = format band. Winner par 3 naye angle.<br>` +
 `Band layak: <b>${flops.length}</b> · Winner: <b>${winners.length}</b></div>`;
}

/* ---------- Channels (alag-alag) ---------- */
function renderChannels(){
 document.getElementById("channelDetail").innerHTML = Object.entries(CHANNELS).map(([k,c])=>{
 const mine = db.posts.filter(p=>p.channel===k);
 const byStage = STAGES.map(st=>`${STAGE_HI[st]}: ${mine.filter(p=>p.status===st).length}`).join(" • ");
 const next = mine.filter(p=>p.scheduleDate && !["POSTED","ANALYSED","IMPROVE"].includes(p.status))
 .sort((a,b)=>(a.scheduleDate+a.scheduleTime).localeCompare(b.scheduleDate+b.scheduleTime))[0];
 const views = mine.reduce((s,p)=>s+(p.views||0),0);
 const replies = db.replies.filter(r=>r.channel===k && r.status==="PENDING").length;
 return `<div class="card ch-card ch-${k}"><div class="ch-head">${channelLogo(k).replace('class="ch-logo','class="ch-logo big')}<h2>${c.name}</h2>${channelArt(k)}</div>
 <div class="meta"><b>YouTube</b> ${c.yt} — ${c.ytCadence}<br><b>Instagram</b> ${c.insta} — ${c.instaCadence}<br>
 ${c.content}<br><b>Niyam:</b> ${FORMAT_RULES[k].rule}<br>
 Lakshya hafte mein ${c.target} · Views ${views.toLocaleString("en-IN")} · Reply baaki ${replies}<br>
 ${byStage}<br>Agla: ${db.paused[k]?"channel ruka hai":next?postLine(next):"tay nahi"}</div>${sparkline(k)}
 <div class="actions"><button class="btn ghost small" type="button" data-action="togglePause" data-id="${esc(k)}">${db.paused[k]?"Channel phir chalu karo":"Channel roko"}</button></div></div>`;
 }).join("");
}

window.togglePause=k=>{ if(!CHANNELS[k])return; db.paused[k]=!db.paused[k]; save(); renderAll();
 toast(db.paused[k]?CHANNELS[k].name+" ruk gaya — schedule par post nahi jayega":CHANNELS[k].name+" phir chalu ho gaya"); };

/* ---------- Calendar (25 Dec v2) ----------
   Cadence asal code se: pipeline/weekly_queue.py _CADENCE_DAYS
   (weekday 0=Somvaar). Snap shayari Som/Budh/Shukra, comedy
   Mangal/Guru/Ravi, song Shanivaar (+IG short), photo_post
   Mangal/Shukra; RamTech+FrameWala reel Som-Shani (6-6),
   photo_post RamTech Som/Guru, FrameWala Budh/Shani (2-2).
   Haal asal posts/jobs se; na mile toh saaf "data nahi". */
const CADENCE_SLOTS=[
 {channel:"snap",kind:"shayari",label:"Shayari short",days:[0,2,4]},
 {channel:"snap",kind:"comedy",label:"Comedy short",days:[1,3,6]},
 {channel:"snap",kind:"song_master",label:"Gaana long + IG short",days:[5]},
 {channel:"snap",kind:"photo_post",label:"Photo post",days:[1,4]},
 {channel:"ramtech",kind:"reels",label:"Reel",days:[0,1,2,3,4,5]},
 {channel:"ramtech",kind:"photo_post",label:"Photo post",days:[0,3]},
 {channel:"editing",kind:"reels",label:"Reel",days:[0,1,2,3,4,5]},
 {channel:"editing",kind:"photo_post",label:"Photo post",days:[2,5]}];
const CAL_DAY_HI=["Somvaar","Mangalvaar","Budhvaar","Guruvaar","Shukravaar","Shanivaar","Ravivaar"];
function calSlotState(post,job,dinISO,aajISO){
 /* Ek slot ka asal haal. post/job na mile: aane wala din=plan,
    aaj=banega, beet gaya=data nahi (jhootha "ban gaya" kabhi nahi). */
 if(post){
  if(post.posted_url||post.posted_at||["POSTED","ANALYSED","IMPROVE"].includes(post.status))
   return {state:"posted",label:"Posted"};
  if(post.status==="APPROVED") return {state:"created",label:"Created · not uploaded"};
  if(post.status==="READY") return {state:"approval",label:"Approval baaki"};
  if(post.status==="MAKING") return {state:"making",label:"Ban raha hai"};
  return {state:"plan",label:dinISO===aajISO?"Aaj banega":"Banega"};
 }
 if(job){
  const st=String(job.generation_status||job.status||"").toLowerCase();
  if(["done","rendered","generated","uploaded"].includes(st))
   return {state:"created",label:"Created · not uploaded"};
  if(["queued","running","waiting"].includes(st)||st.startsWith("waiting"))
   return {state:"making",label:"Ban raha hai"};
  if(["failed","blocked","error"].includes(st))
   return {state:"nodata",label:"Ruka hai — data jaancho"};
 }
 if(dinISO>aajISO) return {state:"plan",label:"Banega"};
 if(dinISO===aajISO) return {state:"plan",label:"Aaj banega"};
 return {state:"nodata",label:"Data nahi"};
}
function calendarWeek(aajISO,posts,jobs){
 /* Somvaar se Ravivaar, aaj wala hafta. Pure — test isi ko parkhta hai. */
 const base=new Date(aajISO+"T00:00:00");
 const wd=(base.getDay()+6)%7; /* Somvaar=0 */
 const som=new Date(base); som.setDate(base.getDate()-wd);
 const usedPost=new Set(), usedJob=new Set();
 const din=[];
 for(let i=0;i<7;i++){
  const d=new Date(som); d.setDate(som.getDate()+i);
  const iso=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
  const slots=CADENCE_SLOTS.filter(s=>s.days.includes(i)).map(s=>{
   const post=(posts||[]).find(p=>p&&!usedPost.has(p.id)&&p.channel===s.channel&&p.scheduleDate===iso);
   if(post)usedPost.add(post.id);
   const job=!post?(jobs||[]).find(j=>j&&!usedJob.has(j.id)&&j.channel===s.channel&&
     String(j.requested_at||j.scheduleDate||"").slice(0,10)===iso):null;
   if(job)usedJob.add(job.id);
   const haal=calSlotState(post,job,iso,aajISO);
   return {channel:s.channel,kind:s.kind,label:s.label,state:haal.state,
     stateLabel:haal.label,title:post?String(post.title||""):""};
  });
  din.push({iso,day:CAL_DAY_HI[i],date:d.getDate(),isToday:iso===aajISO,slots});
 }
 return din;
}
function renderSchedule(){
 const hafta=calendarWeek(today(),db.posts,Array.isArray(db.generation_jobs)?db.generation_jobs:[]);
 const aaj=hafta.find(d=>d.isToday);
 const aajStrip=aaj?`<div class="card cal-today"><div class="ch-head"><span class="sec-ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg></span><h2>Aaj — ${aaj.day}</h2></div>`+
  aaj.slots.map(s=>`<div class="cal-slot ch-${s.channel}"><span class="cal-dot st-${s.state}"></span>${channelLogo(s.channel)}<span class="cal-slot-main"><b>${CHANNELS[s.channel].name}</b> · ${s.label}${s.title?`<small>${esc(s.title)}</small>`:""}</span><span class="cal-chip st-${s.state}">${s.stateLabel}</span></div>`).join("")+
  `</div>`:"";
 document.getElementById("scheduleList").innerHTML=aajStrip+
  `<div class="cal-grid">`+hafta.map(d=>
   `<div class="cal-day${d.isToday?" today":""}"><div class="cal-day-head"><span>${d.day.slice(0,3)}</span><b>${d.date}</b>${d.isToday?'<span class="cal-aaj">Aaj</span>':""}</div>`+
   (d.slots.length?d.slots.map(s=>
     `<div class="cal-slot ch-${s.channel}" title="${esc(CHANNELS[s.channel].name)} · ${esc(s.label)}${s.title?" · "+esc(s.title):""}"><span class="cal-dot st-${s.state}"></span><span class="cal-slot-main"><b>${CHANNELS[s.channel].name}</b><small>${s.label}</small></span><span class="cal-chip st-${s.state}">${s.stateLabel}</span></div>`).join("")
    :`<div class="cal-empty">Chhutti</div>`)+
   `</div>`).join("")+`</div>`;
}
/* Status bar upar: sync haal, quota ginati, posting taala, aaj ka kaam.
   Quota ki asal limit app ke paas nahi — sirf asal call ginati,
   data na ho toh "data nahi" (nakli bar kabhi nahi). */
function renderStatusBar(){
 const bar=document.getElementById("statusBar"); if(!bar)return;
 const ready=db.posts.filter(p=>(p.status==="READY"&&hasMedia(p))||isPreviewReview(p)).length+previewJobs().length;
 const replyPending=db.replies.filter(r=>r.status==="PENDING").length;
 const dueToday=db.posts.filter(p=>!db.paused[p.channel]&&p.scheduleDate===today()&&!["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length;
 const usage=db.usage&&typeof db.usage==="object"?db.usage:null;
 const calls=usage?Object.values(usage).reduce((s,u)=>s+(Number(u&&u.calls)||0),0):null;
 const st=loadSyncState();
 const syncTxt=typeof navigator!=="undefined"&&navigator.onLine===false?"Offline":
  window.__syncing?"Sync ho raha hai":st?(st.ok?"Sync ho gaya":"Sync ruka"):"Sync haal data nahi";
 const syncCls=st&&st.ok&&navigator.onLine!==false?"ok":(st&&!st.ok)||navigator.onLine===false?"bad":"";
 bar.innerHTML=
  `<span class="sb-item ${syncCls}"><i class="sb-dot"></i>${syncTxt}</span>`+
  `<span class="sb-item">Quota: ${calls===null?"data nahi":calls+" call"}</span>`+
  `<span class="sb-item lock">${db.postingFinalOk===true?"Final OK ON · posting band":"Posting band · 2 taale"}</span>`+
  `<button type="button" class="sb-item sb-go" data-goto="approval">Approval ${ready}</button>`+
  `<button type="button" class="sb-item sb-go" data-goto="replies">Reply ${replyPending}</button>`+
  `<button type="button" class="sb-item sb-go" data-goto="schedule">Aaj ${dueToday} post</button>`;
}

/* ---------- Pipeline ---------- */
function backendStatusCard(){
 const jobs=Array.isArray(db.generation_jobs)?db.generation_jobs:[];
 const postById={}; (db.posts||[]).forEach(p=>postById[p.id]=p);
 const lc=j=>genLifecycle(j,postById[j.post_id]);
 const n=name=>jobs.filter(j=>lc(j)===name).length;
 const readyPosts=(db.posts||[]).filter(p=>p.status==="READY"&&hasMedia(p)).length;
 const jobLines=jobs.slice(-10).reverse().map(j=>{
  const when=j.finished_at||j.started_at||j.requested_at||"";
  return `<div class="meta">• ${esc(j.title||j.id)} (${esc(j.generation_kind||"reel")}) — <b>${esc(lc(j)||"—")}</b>${when?" • "+esc(String(when).slice(0,16).replace("T"," ")):""}${j.generation_error?" — "+esc(j.generation_error):""}${j.media_url?` — <a href="${esc(safeMediaUrl(j.media_url))}" target="_blank" rel="noopener">media kholo</a>`:""}${j.generation_artifact?" — artifact: "+esc(j.generation_artifact):""}${["WaitingFreeGPU","WaitingFreeQuota"].includes(lc(j))?` <button class="btn small" type="button" data-action="resumeWaitingJob" data-id="${esc(j.id)}">Resume karo</button>`:""}</div>`; }).join("");
 return `<div class="card"><h3>Backend pipeline status</h3>
 <p class="meta">Generation lifecycle: <b>${n("Queued")} Queued</b> • <b>${n("Running")} Running</b> • <b>${n("Rendered")} Rendered</b> • <b>${n("Uploaded")} Uploaded</b> • <b>${readyPosts} Ready</b> (Approval player) • ${n("Blocked")} Blocked. Har post par <b>Reel / Gaana / Thumbnail banao</b> dabao — asal job queue (generation_jobs) mein jayega, sync se Supabase, nightly/backend (GitHub Actions) banayega. Browser khud generation nahi karta, isliye Queued matlab abhi bana nahi hai.</p>${jobLines}
 <p class="meta">Posting do taale: <b>app Final OK ${db.postingFinalOk===true?"ON":"OFF"}</b> + <b>workflow POSTING_ENABLED</b> — dono khule tabhi post hoga, approve se akela post nahi hota, POSTED sirf backend posted_url par.</p>
 <div class="actions"><button class="btn small" type="button" data-action="togglePostingFinalOk">${db.postingFinalOk===true?"Final OK band karo":"Final OK do"}</button></div>
 <div class="actions"><button class="btn small" type="button" data-action="sync">Sync karo</button>
 <a class="btn ghost small" target="_blank" rel="noopener" href="https://github.com/rishabh-mishradev/channel-manager/actions/workflows/nightly.yml">GitHub par abhi chalao (Run workflow)</a></div>
 <p class="meta">GitHub token browser mein kabhi nahi rakha — isliye trigger wahi ek click hai, baaki sab khud.</p></div>`;
}
/* Asal Generate button ka ek hi raasta: post se job queue mein.
   Duplicate active job (Queued/Running, wahi post+kind) dobara nahi
   banega. Gaane ke liye lyrics script se, na ho toh prompt — khaali
   lyrics par job queue mein jhootha nahi jayega. */
/* Final OK toggle — Rishabh ka apna faisla app se; GitHub secret
   haath se badalna khatm. Tareekh ka hard floor backend mein hai,
   ye toggle 17 Dec 2026 IST se pehle posting nahi khol sakta. */
/* Final jaanch 19 Dec: approve/Final OK/reject sirf localStorage
   mein rehte the, cloud sync kabhi chalta hi nahi tha — app band
   kar do toh backend ko pata hi nahi. Owner action ke baad sync. */
function _syncAfterOwnerAction(){
 try{ if(typeof authCfg==="function"&&authCfg()&&authCfg().access_token
   &&typeof syncNow==="function") syncNow(); }catch{} }
function togglePostingFinalOk(){
 const on=db.postingFinalOk!==true;
 /* LOW-12: ON 17 Dec 2026 IST se pehle refuse (IST tareekh, UTC nahi); OFF hamesha */
 if(on){ let istToday=""; try{ istToday=new Intl.DateTimeFormat("en-CA",
   {timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date()); }catch{}
  if(!istToday||istToday<"2026-12-17"){ toast("Final OK abhi nahi — posting 17 Dec 2026 IST se pehle band hai"); return; } }
 if(on && !confirm("Final OK dein? Ye pehla taala hai — dusra taala workflow POSTING_ENABLED bhi khulne par hi approved post post honge.")) return;
 db.postingFinalOk=on; save(); renderAll(); _syncAfterOwnerAction();
 toast(on?"Final OK ON — dusra taala POSTING_ENABLED khulne par hi posting hogi":"Final OK OFF — posting band");
}
/* Waiting job explicit resume — owner dabaye tabhi queue, khud nahi.
   Dobara dabana no-op, duplicate job nahi. */
function resumeWaitingJob(jobId){
 const job=(db.generation_jobs||[]).find(j=>j.id===jobId);
 if(!job){ toast("Job nahi mila"); return null; }
 if(!["WaitingFreeGPU","WaitingFreeQuota"].includes(genLifecycle(job))){
   toast("Ye job waiting mein nahi — duplicate resume band"); return job; }
 job.generation_status="queued"; job.status="queued";
 job.generation_lifecycle="queued"; job.generation_error="";
 const post=(db.posts||[]).find(x=>x.id===job.post_id);
 if(post){ post.generation_status="queued"; post.generation_lifecycle="queued"; }
 save(); renderAll();
 try{ if(typeof authCfg==="function"&&authCfg()&&authCfg().access_token
   &&typeof syncNow==="function") syncNow(); }catch{}
 toast("Resume ho gaya — backend agle run mein uthayega");
 return job; }
window.resumeWaitingJob=resumeWaitingJob;
/* C2: pronunciation approval UI — anjaan shabd + sujhav dikhao,
   Rishabh Devanagari pakka karke approve kare, map state mein
   save+sync, waiting gaana dobara queue. Bina owner-haan guess nahi. */
function pronunciationCard(){
 const approved=(db.pronunciation_approved&&typeof db.pronunciation_approved==="object")?db.pronunciation_approved:{};
 const seen=new Map();
 for(const j of [...(db.generation_jobs||[]),...(db.posts||[])]){
  for(const w of (Array.isArray(j.unknown_words)?j.unknown_words:[])){
   if(typeof w!=="string"||approved[w.toLowerCase()]) continue;
   const sug=(j.pronunciation_suggestions||{})[w]||"";
   if(!seen.has(w)) seen.set(w,sug); } }
 if(!seen.size) return "";
 const rows=[...seen.entries()].slice(0,40).map(([w,sug])=>
  `<div class="meta"><b>${esc(w)}</b> — Devanagari: <input id="pron-${esc(w)}" value="${esc(sug)}" size="14" aria-label="${esc(w)} ka Devanagari"> <button class="btn small" type="button" data-action="approvePronunciation" data-id="${esc(w)}">Approve karo</button></div>`).join("");
 return `<div class="card"><h3>Gaane ke shabd — pronunciation approve karo</h3>
 <p class="meta">Ye shabd map mein nahi hain, isliye gaana ruka hai. Sujhav jaanch kar sahi Devanagari approve karo — agla run wahi map use karega.</p>${rows}</div>`; }
function approvePronunciation(word){
 const w=String(word||"").toLowerCase();
 if(!/^[a-z]{1,60}$/.test(w)){ toast("Shabd galat hai"); return null; }
 const input=document.getElementById("pron-"+w);
 const deva=input?String(input.value||"").trim():"";
 if(!/[\u0900-\u097F]/.test(deva)||/[A-Za-z]/.test(deva)||deva.length>60){
  toast("Devanagari mein sahi roop bharo"); return null; }
 if(!db.pronunciation_approved||typeof db.pronunciation_approved!=="object") db.pronunciation_approved={};
 db.pronunciation_approved[w]=deva;
 for(const j of [...(db.generation_jobs||[]),...(db.posts||[])]){
  if(Array.isArray(j.unknown_words)&&j.unknown_words.includes(w)){
   j.pronunciation_approved=Object.assign({},j.pronunciation_approved||{}, {[w]:deva});
   if(j.song_wait_status==="WAITING_FOR_LYRICS"||j.generation_status==="WAITING_FOR_LYRICS"){
    j.generation_status="queued"; j.status="queued"; j.song_wait_status=""; } } }
 save(); renderAll(); _syncAfterOwnerAction();
 toast(w+" = "+deva+" approve ho gaya — agla run wahi map use karega");
 return deva; }
window.approvePronunciation=approvePronunciation;
function queueGeneration(postId,kind,opts){ opts=opts||{};
 kind=["reel","song","song_reel","thumbnail","image","photo_post"].includes(kind)?kind:"reel";
 const post=(db.posts||[]).find(p=>p.id===postId); if(!post) return null;
 const reason=formatViolation(post.channel,post);
 if(reason){ toast("Roka gaya: "+reason); return null; }
 /* Photo Post: only explicit lyrics fields are accepted as lyrics.
    An ordinary reel script is narration, never an image caption. */
 let lyrics=String(opts.lyrics||post.lyrics||"").trim();
 const _songKindValues=[post.kind,post.generation_kind,post.reel_kind,post.type]
  .map(x=>String(x||"").trim().toLowerCase());
 const _isSongPost=_songKindValues.some(x=>
  ["song","song_reel","song_master","song_video","gaana"].includes(x));
 if(kind==="photo_post"&&!lyrics){
  const _record=post.lyrics_record&&Array.isArray(post.lyrics_record.lines)
   ?post.lyrics_record.lines.map(x=>typeof x==="string"?x:
      (x&&typeof x==="object"?(x.display_text||x.text||""):""))
      .filter(Boolean).join("\n"):"";
  const _storedLines=Array.isArray(post.lines)?post.lines
   .filter(x=>typeof x==="string"&&x.trim()):[];
  if(_record.trim()) lyrics=_record.trim().replace(/\|/g,"\n");
  else if(_storedLines.length) lyrics=_storedLines.join("\n");
  else if(_isSongPost){
   const _s=String(post.script||"").trim();
   if(_s&&!/^Generation queue mein hai/.test(_s))
    lyrics=_s.replace(/\|/g,"\n");
  }
 }
 /* 18 Dec Rishabh aadesh: photo par title/caption patti nahi —
    lyrics hon toh wahi line, warna saaf photo. Caption/title
    lazmi nahi hai. */
 if(kind==="photo_post"&&lyrics.length>500){
  toast("Photo Post roka gaya: lyrics bahut lambe hain (>500)"); return null; }
 db.generation_jobs=Array.isArray(db.generation_jobs)?db.generation_jobs:[];
 /* MED-11: Uploaded/Generated/Ready terminal — duplicate job nahi; naya sirf
    opts.regenerate===true par, woh bhi sirf terminal ke liye (QAFailed/Blocked
    terminal nahi, dobara banana allowed hai) */
 const _mine=db.generation_jobs.filter(j=>j.post_id===post.id&&j.generation_kind===kind);
 const active=_mine.find(j=>["Queued","Running","Rendered","WaitingFreeGPU","WaitingFreeQuota","WaitingForLyrics","WaitingForVocalReview","WaitingForLyricAlignment"].includes(genLifecycle(j,post)))
  ||(opts.regenerate===true?null:_mine.find(j=>["Uploaded","Generated","Ready"].includes(genLifecycle(j,post))));
 if(active){ toast("Ye kaam pehle se "+genLifecycle(active,post)+" hai — duplicate job nahi banaya"); return active; }

 /* Duplicate blocked dedup (16 Dec): Blocked/QAFailed active nahi tha,
    isliye dobara queue har baar naya blocked job banata tha. Ab sabse
    naya blocked job hi reuse/reset hoga, purane duplicate blocked
    hatenge, purana error last_error mein bachega (Mercury audit). */
 const _blocked=_mine.filter(j=>["Blocked","QAFailed"].includes(genLifecycle(j,post)));
 if(_blocked.length){
  const job=_blocked[_blocked.length-1];
  const _drop=new Set(_blocked.slice(0,-1).map(j=>j.id));
  if(_drop.size) db.generation_jobs=db.generation_jobs.filter(j=>!_drop.has(j.id));
  job.last_error=job.generation_error||job.last_error||"";
  job.generation_status="queued"; job.status="queued";
  job.generation_lifecycle="queued"; job.generation_error="";
  job.requested_at=new Date().toISOString();
  if(opts.lyrics) { job.lyrics=String(opts.lyrics).trim();
   job.lines=job.lyrics.split(/\n/).map(x=>x.trim()).filter(Boolean); }
  post.generation_status="queued"; post.generation_lifecycle="queued";
  post.generation_kind=kind; post.requested_at=job.requested_at;
  post.generation_error="";
  if(["IDEA","SCRIPT","READY"].includes(post.status)) post.status="MAKING";
  save(); renderAll();
  try{ if(typeof authCfg==="function"&&authCfg()&&authCfg().access_token
    &&typeof syncNow==="function") syncNow(); }catch{}
  toast("Blocked job hi dobara queue mein gaya - duplicate job nahi banaya");
  return job; }
 if((kind==="song"||kind==="song_reel")&&!lyrics){
   const script=String(post.script||"").trim();
   if(script.split(/\n/).filter(Boolean).length>=2) lyrics=script;
   else if(opts.prompt!==false&&typeof prompt==="function"){
     lyrics=String(prompt("Gaane ke lyrics likho (har line alag) — bina lyrics gaana nahi banega:","")||"").trim(); }
   if(!lyrics){ toast("Lyrics bina gaana queue mein nahi gaya — pehle script/lyrics likho"); return null; } }
 const requested_at=new Date().toISOString();
 const job={id:uid(),post_id:post.id,channel:post.channel,title:post.title,
  script:kind==="photo_post"?"":(/^Generation queue mein hai/.test(post.script||"")?"":(post.script||"")),
  description:post.description||"",caption:post.caption||"",
  generation_kind:kind,status:"queued",generation_status:"queued",
  generation_lifecycle:"queued",requested_at,started_at:"",finished_at:"",
  source:opts.source||"Generate button",lyrics,
  lines:lyrics?lyrics.split(/\n/).map(x=>x.trim()).filter(Boolean):[],
  reel_kind:(kind==="song"||kind==="song_reel")?"song":(kind==="photo_post"?"":(post.reel_kind||"")),
  thumbnail_title:post.title,image_prompt:kind==="photo_post"?(post.image_prompt||post.topic||post.title):(post.script||post.title),topic:post.topic||post.title,
  media_url:"",video_url:"",audio_url:"",thumbnail_url:"",
  generation_error:"",generation_artifact:"",generated_at:""};
 db.generation_jobs.push(job);
 post.generation_status="queued"; post.generation_lifecycle="queued";
 post.generation_kind=kind; post.requested_at=requested_at; post.generation_error="";
 /* Dobara generate = phir Ban rahi; Approved/Posted ko haath nahi */
 if(["IDEA","SCRIPT","READY"].includes(post.status)) post.status="MAKING";
 save(); renderAll();
 /* Login ho toh queue turant cloud — warna local mein surakshit,
    sync hote hi backend uthayega. Toast mein dono sach alag. */
 let syncNote="sync hote hi backend uthayega";
 try{ if(typeof authCfg==="function"&&authCfg()&&authCfg().access_token
   &&typeof syncNow==="function"){ syncNow(); syncNote="cloud sync bhej diya, backend uthayega"; } }catch{}
 toast({reel:"Reel",song:"Gaana",song_reel:"Gaana video",thumbnail:"Thumbnail",image:"Photo",photo_post:"Photo Post"}[kind]
  +" queue mein gaya (generation_status: queued) — generation abhi shuru nahi hua, abhi bana nahi hai, "+syncNote+" (nightly/backend 02:00 IST ya GitHub Run workflow)");
 return job; }
window.queueGeneration=queueGeneration;
window.generateForPost=(id,kind)=>queueGeneration(id,kind);
function noveltyStats(state){
 const src=(state&&typeof state==="object"&&!Array.isArray(state))?state:{};
 const arr=k=>Array.isArray(src[k])?src[k]:[];
 const empty=()=>({last60_coverage:0,active_reservations:0,exact_blocked:0,near_held:0,cleared:0,generation_failures:0,expired_reservations:0,cas_conflicts:0,legacy_unverified:0,recheck_required:0});
 const out={}; Object.keys(CHANNELS).forEach(k=>out[k]=empty()); out.unknown=empty();
 const known=ch=>typeof ch==="string"&&Object.prototype.hasOwnProperty.call(CHANNELS,ch)?ch:"unknown";
 const plain=e=>!!e&&typeof e==="object"&&!Array.isArray(e);
 /* Cycle101: reason_code=["EXACT"] String() laundering band —
    malformed par sentinel, taaki cleared bhi na gina jaye. */
 const rcOf=v=>{ if(v===null||v===undefined||v==="") return ""; return typeof v==="string"?v.toUpperCase():"\ufeff\0MALFORMED-FIELD"; };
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
function renderPipeline(){
 document.getElementById("pipelineBoard").innerHTML = backendStatusCard() + pronunciationCard() + noveltyDashboardCard() + `<div class="slider-head"><div><h2>Stage slider</h2><p class="hint">Idea se Sudhaar tak.</p></div></div><div class="kanban" id="kanbanBoard">` + STAGES.map(st=>{
 const items = db.posts.filter(p=>p.status===st);
 return `<div class="stage-col"><h3>${STAGE_HI[st]} <span class="count">${items.length}</span></h3>` +
 (items.length ? items.map(p=>`
 <div class="item ch-${p.channel}"><div class="appr-head">${channelLogo(p.channel)}<h3>${esc(p.title)}</h3></div>
 <div class="meta">${metaHead(p)}<br>
 Script: ${esc(p.script||"—")}<br>Views: ${p.views||0} • Flop: ${p.flops||0}/3${p.generation_status?`<br>Generation: ${esc(genLifecycle(p,p)||p.generation_status)} (${esc(p.generation_status)})${p.requested_at?" • manga: "+esc(String(p.requested_at).slice(0,16).replace("T"," ")):""}${p.generation_error?" — "+esc(p.generation_error):""}${p.media_url?` — <a href="${esc(safeMediaUrl(p.media_url))}" target="_blank" rel="noopener">media kholo</a>`:""}${p.generation_status==="queued"?" (nightly/backend job uthayega)":""}`:""}${p.approved_at?`<br>Approved: ${esc(String(p.approved_at).slice(0,16).replace("T"," "))} — posting backend karega`:""}${p.posted_url?`<br>Posted: <a href="${esc(p.posted_url)}" target="_blank" rel="noopener">${esc(p.posted_url)}</a>${p.posted_at?" • "+esc(String(p.posted_at).slice(0,16).replace("T"," ")):""}`:""}</div>
 ${humanMetaHTML(p)}${isHumanPost(p)?mediaPlayerHTML(p):""}
 <div class="mt-6">${rightsTag(p.rights)}</div>
 <div class="actions">
 ${STAGES.indexOf(st)>0?`<button class="btn ghost small" type="button" data-action="stepPost" data-id="${esc(p.id)}" data-arg="-1">Peeche</button>`:""}
 ${STAGES.indexOf(st)<STAGES.length-1?`<button class="btn small" type="button" data-action="stepPost" data-id="${esc(p.id)}" data-arg="1">Aage</button>`:""}
 <button class="btn small" type="button" data-action="generateForPost" data-id="${esc(p.id)}" data-arg="reel">Reel banao</button>
 <button class="btn small" type="button" data-action="generateForPost" data-id="${esc(p.id)}" data-arg="song_reel">Gaana video banao</button>
 <button class="btn ghost small" type="button" data-action="generateForPost" data-id="${esc(p.id)}" data-arg="thumbnail">Thumbnail banao</button>
 <button class="btn ghost small" type="button" data-action="generateForPost" data-id="${esc(p.id)}" data-arg="photo_post">Photo Post banao</button>
 <button class="btn ghost small" type="button" data-action="copyPostPack" data-id="${esc(p.id)}">Title+Desc+Caption copy</button>
 <button class="btn danger small" type="button" data-action="delPost" data-id="${esc(p.id)}" aria-label="Delete karo">Delete</button>
 </div></div>`).join("") : `<div class="stage-empty">${emptyArt("pipeline")}Khaali hai</div>`) + `</div>`;
 }).join("") + `</div>`;
}
window.stepPost=(id,d)=>{ const p=db.posts.find(x=>x.id===id); if(!p)return; const i=STAGES.indexOf(p.status)+d;
 if(i<0||i>=STAGES.length){toast("Isse aage/peeche stage nahi hai");return;}
 if(STAGES[i]==="APPROVED" && p.rights==="red"){toast("Rights red — approve nahi hoga");return;}
 if(STAGES[i]==="APPROVED" && !approvalFingerprint(p)){toast("Media ka exact SHA nahi hai — bina media dekhe approval band hai. Pehle generation se media aane do.");return;}
 if(STAGES[i]==="POSTED" && !(p.posted_url||p.posted_at)){toast("POSTED haath se nahi hoga — sirf backend confirmation (posted_url/posted_at) aane par hoga. Abhi ye approved/queue mein hi rahega.");return;}
 if(STAGES[i]==="APPROVED" && !markApproved(p)){toast("Approval band — media/SHA nahi hai");return;}
 p.status=STAGES[i]; save(); renderAll(); };
window.delPost=id=>{ const p=db.posts.find(x=>x.id===id); if(!p)return; if(!confirm('Pakka? "'+p.title+'"delete kar dein?'))return; const hp=_humanPreview.get(id); if(hp){ try{ URL.revokeObjectURL(hp); }catch{} _humanPreview.delete(id); } db.posts=db.posts.filter(x=>x.id!==id); save(); renderAll(); toast('Delete ho gaya'); };
window.copyPostPack=async id=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 const txt=`TITLE: ${p.title}\n\nDESCRIPTION:\n${p.description||""}\n\nCAPTION:\n${p.caption||""}`;
 try{ await navigator.clipboard.writeText(txt); toast("Title+Description+Caption copy ho gaya — post karte samay chipka do"); }
 catch{ prompt("Copy kar lo:",txt); } };
withSubmitGuard("postForm",e=>{
 e.preventDefault(); const f=new FormData(e.target);
 const added=addPipelineItem({channel:f.get("channel"),platform:f.get("platform"),title:f.get("title"),script:f.get("script"),
 description:f.get("description"),caption:f.get("caption"),source:f.get("source"),musicSource:f.get("musicSource"),
 rights:f.get("rights"),status:"IDEA",scheduleDate:f.get("scheduleDate")||"",scheduleTime:f.get("scheduleTime")||""});
 if(!added) return; /* wajah toast mein aa gayi */
 save(); renderAll(); e.target.reset(); toast("Content pipeline mein aa gaya");
});
/* Human video form: file chunte hi preview, submit par Approval
   entry. Server upload/posting yahan bilkul nahi hai. */
let _humanFormPreviewUrl="";
const _humanFileInput=document.getElementById("humanVideoFile");
if(_humanFileInput&&_humanFileInput.addEventListener)
 _humanFileInput.addEventListener("change",()=>{
  const box=document.getElementById("humanVideoPreview");
  const file=_humanFileInput.files&&_humanFileInput.files[0];
  if(_humanFormPreviewUrl){ try{ URL.revokeObjectURL(_humanFormPreviewUrl); }catch{} _humanFormPreviewUrl=""; }
  if(!box) return;
  if(!file){ box.innerHTML=""; return; }
  const v=validateHumanVideoFile(file);
  if(!v.ok){ box.innerHTML=`<div class="media-empty">${esc(v.error)}</div>`; return; }
  try{ _humanFormPreviewUrl=URL.createObjectURL(file); }catch{}
  box.innerHTML=_humanFormPreviewUrl
   ? `<video controls preload="metadata" playsinline src="${esc(_humanFormPreviewUrl)}"></video><div class="meta">${esc(file.name)} • ${esc(humanFileSizeText(file.size))} — preview sirf yahi chal raha hai, file kahin upload nahi hui.</div>`
   : `<div class="media-empty">Preview nahi ban paya — file phir chuno.</div>`;
 });
withSubmitGuard("humanVideoForm",async e=>{
 e.preventDefault(); const f=new FormData(e.target);
 const input=document.getElementById("humanVideoFile");
 const file=input&&input.files&&input.files[0];
 const added=await addHumanVideoPost({channel:f.get("channel"),platform:f.get("platform"),
  title:f.get("title"),description:f.get("description"),caption:f.get("caption"),
  rights:f.get("rights"),scheduleDate:f.get("scheduleDate")||"",
  scheduleTime:f.get("scheduleTime")||"",
  humanPresence:f.get("humanPresence")==="on"||f.get("humanPresence")===true},file);
 if(!added) return;
 if(_humanFormPreviewUrl){ try{ URL.revokeObjectURL(_humanFormPreviewUrl); }catch{} _humanFormPreviewUrl=""; }
 const box=document.getElementById("humanVideoPreview"); if(box) box.innerHTML="";
 e.target.reset(); goTab("approval");
});
/* Pipeline/Approval card se wahi file phir jodna (reload ke baad) */
document.addEventListener("change",e=>{
 const t=e.target;
 const id=t&&t.dataset&&t.dataset.humanFile;
 if(!id) return;
 const file=t.files&&t.files[0];
 if(file) attachHumanVideoFile(id,file);
});

/* ---------- Approval ---------- */
function songPackageReady(p){
 const so=p&&p.song_outputs; if(!so||typeof so!=="object") return true;
 const L=so.long,T=so.teaser,M=so.mp3;
 if(!L&&!T) return true;
 return !!(L&&T&&M&&safeMediaUrl(L.media_url)&&safeMediaUrl(T.media_url)
  &&safeMediaUrl(M.media_url)
  &&L.sha256&&T.sha256&&M.sha256&&L.sha256!==T.sha256&&p.rights!=="red"); }
function songPackageHTML(p){
 const so=p&&p.song_outputs; if(!so||(!so.long&&!so.teaser&&!so.mp3)) return "";
 const card=(label,o)=>o?`<div class="item"><h3>${esc(label)}</h3>
  ${safeMediaUrl(o.media_url)?`<div class="media-preview"><video controls preload="metadata" playsinline data-player-post="${esc(p.id||"")}" src="${esc(safeMediaUrl(o.media_url))}" data-media-error="Video load nahi hua — net ya file jaancho"></video><div class="meta"></div></div>`:`<div class="media-empty">Media abhi nahi aaya</div>`}
  <div class="meta">SHA: ${esc(o.sha256||"—")}<br>Size: ${esc(o.width||"")}x${esc(o.height||"")} • ${esc(o.duration_sec||"")}s</div></div>`:"";
 const lr=p.lyrics_record||{}; const lines=Array.isArray(lr.lines)?lr.lines:[];
 const rep=(label,r)=>r?`${esc(label)}: <b>${esc(r.status||"—")}</b> `:"";
 return `<div class="card"><h3>Gaana package</h3>
  <div class="meta">${rep("Audio",p.audio_report)}${rep("Vocal",p.vocal_report)}${rep("Alignment",p.alignment)}</div>
  ${lines.length?`<div class="meta">Lyrics:<br>${lines.map(r=>esc(r.display_text||"")).join("<br>")}<br>Pronunciation:<br>${lines.map(r=>esc(r.singing_text||"")).join("<br>")}</div>`:""}
  ${card("Long — YouTube",so.long)}${card("Teaser — Instagram",so.teaser)}
  ${so.mp3?`<div class="item"><h3>Gaana MP3</h3>${safeMediaUrl(so.mp3.media_url)?`<audio controls preload="metadata" data-player-post="${esc(p.id||"")}" src="${esc(safeMediaUrl(so.mp3.media_url))}"></audio>`:`<div class="media-empty">MP3 abhi nahi aaya</div>`}<div class="meta">SHA: ${esc(so.mp3.sha256||"—")} • ${esc(so.mp3.duration_sec||"")}s</div></div>`:""}
  ${songPackageReady(p)?"":`<div class="meta text-red">Approve band — Long + Teaser + MP3 teeno READY + alag SHA + rights ok lazmi hai.</div>`}
 </div>`; }
function postDestinations(p){ const ds=Array.isArray(p.destinations)?p.destinations.filter(d=>["youtube","instagram"].includes(d)):[];
 const out=[...new Set(ds)]; if(out.length)return out;
 if(p.platform==="both") return ["youtube","instagram"];
 return ["youtube","instagram"].includes(p.platform)?[p.platform]:[]; }
function destinationRowsHTML(p){ const fp=approvalFingerprint(p); const recs=p.approval_records||{};
 const dests=postDestinations(p);
 if(!dests.length) return `<div class="meta text-red">Destination tay nahi hai — pehle YouTube/Instagram chuno, bina destination approval nahi hoga.</div>`;
 return dests.map(pl=>{ const r=recs[p.channel+":"+pl];
  const haal=!r?"approval baaki":r.approved!==true?"roka gaya":r.fingerprint!==fp?"stale — media badla, dobara approve karo":"approved";
  return `<div class="meta">${esc(pl)}: <b>${esc(haal)}</b>
   <button class="btn small" ${p.rights==="red"?"disabled":""} type="button" data-action="approveDestination" data-id="${esc(p.id)}" data-arg="${esc(pl)}">Approve ${esc(pl)}</button>
   <button class="btn danger small" type="button" data-action="rejectDestination" data-id="${esc(p.id)}" data-arg="${esc(pl)}">Roko ${esc(pl)}</button></div>`; }).join(""); }
function isGeneratedPhotoPost(p){
 return !!p&&(p.generation_kind==="photo_post"||p.generation_kind==="photo-post"||
              p.kind==="photo_post"||p.kind==="photo-post");
}
function imageRouteProofReady(p){
 if(!isGeneratedPhotoPost(p))return true;
 const proof=cleanImageRouteProof(p.image_route_proof);
 const media=mediaShaHex(p);
 const lines=cleanPhotoCaptionLines(p.photo_caption_lines);
 let linesSha="";
 try{linesSha=sha256Hex(JSON.stringify(lines));}catch(e){return false;}
 return !!proof&&p.image_route===proof.route&&p.image_model===proof.model&&
  !!media&&media===proof.final_sha256&&
  Number.isSafeInteger(p.media_bytes)&&p.media_bytes===proof.final_bytes&&
  lines.length===proof.caption_line_count&&
  linesSha===proof.caption_lines_sha256;
}
function imageRouteProofHTML(p){
 if(!isGeneratedPhotoPost(p))return "";
 if(!imageRouteProofReady(p))
  return "<div class=\"meta text-red\">Photo provider proof missing/mismatch — Approval blocked; Cloudflare/Agnes source + final SHA chahiye.</div>";
 const q=cleanImageRouteProof(p.image_route_proof);
 return "<div class=\"meta\">Photo provider: <b>"+esc(q.route)+"</b> · Model: "+esc(q.model)+
  "<br>Source SHA-256: "+esc(q.source_sha256)+" · "+q.source_width+"×"+q.source_height+" · "+q.source_bytes+
  " bytes<br>Final lyric-photo SHA-256: "+esc(q.final_sha256)+" · "+q.final_width+"×"+q.final_height+
  " · "+q.final_bytes+" bytes · "+q.caption_line_count+" caption/lyric lines</div>";
}
function photoLyricsHTML(p){
 if(!isGeneratedPhotoPost(p))return "";
 const proof=cleanImageRouteProof(p.image_route_proof);
 const lines=cleanPhotoCaptionLines(p.photo_caption_lines);
 let linesSha="";
 try{linesSha=sha256Hex(JSON.stringify(lines));}catch(e){}
 if(!proof||lines.length!==proof.caption_line_count||
    linesSha!==proof.caption_lines_sha256)
  return '<div class="meta text-red">Photo lyric proof missing/mismatch — Approval blocked.</div>';
 if(!lines.length)return '<div class="meta">Saaf photo — koi caption patti nahi.</div>';
 return '<div class="meta">Image mein lyrics:<br>'+lines.map(esc).join("<br>")+"</div>";
}
function refreshApprovalStatus(p){ const fp=approvalFingerprint(p);
 const recs=p.approval_records||{}; const dests=postDestinations(p);
 if(!imageRouteProofReady(p)){p.status="READY";p.approval_status="";return false;}
 const all=dests.length&&dests.every(pl=>{ const r=recs[p.channel+":"+pl];
  return r&&r.approved===true&&r.fingerprint===fp; });
 if(all&&fp){ p.status="APPROVED"; p.approval_status="approved";
  p.approval_fingerprint=fp; p.approved_at=new Date().toISOString();
  p.player_checked=playerCheckedFor(p,fp);
  p.posting_status="pending_backend"; return true; }
 p.status="READY"; p.approval_status=""; return false; }
window.approveDestination=(id,platform)=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 if(p.preview_only===true){toast("Preview review hai — jaanch baaki, approve band hai");return;}
 if(p.rights==="red"){toast("Rights red hai, post band hai");return;}
 if(!imageRouteProofReady(p)){toast("Photo Approval blocked — Cloudflare/Agnes source aur final-file proof incomplete hai.");return;}
 if(isHumanPost(p)&&!humanPreviewUrl(p)){toast("Apni video ka preview is session mein nahi hai — wahi file phir chuno, dekh kar hi approve hoga");return;}
 if(!postDestinations(p).includes(platform)){toast("Destination galat hai");return;}
 const fp=approvalFingerprint(p);
 if(!hasMedia(p)||!fp||!songPackageReady(p)){toast("Approval band — media ka exact SHA nahi hai. Pehle media aane do, bina dekhe approve nahi hoga.");return;}
 p.approval_records=p.approval_records||{};
 p.approval_records[p.channel+":"+platform]={approved:true,fingerprint:fp,
  player_checked:playerCheckedFor(p,fp),
  approved_at:new Date().toISOString(),rejected_at:""};
 refreshApprovalStatus(p); save(); renderAll(); _syncAfterOwnerAction(); celebrate();
 if(window.__chotuBuddy) window.__chotuBuddy.set("clap",1900);
 toast(platform+" approved — post abhi nahi hua, posting backend karega"); };
window.rejectDestination=(id,platform)=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 if(!postDestinations(p).includes(platform)){toast("Destination galat hai");return;}
 p.approval_records=p.approval_records||{};
 p.approval_records[p.channel+":"+platform]={approved:false,
  fingerprint:approvalFingerprint(p)||"",approved_at:"",
  rejected_at:new Date().toISOString()};
 refreshApprovalStatus(p); save(); renderAll(); _syncAfterOwnerAction();
 toast(platform+" roka gaya — dusra destination jaisa tha waisa hai"); };
function isPreviewReview(p){ return !!p&&p.preview_only===true&&p.status!=="READY"&&hasMedia(p); }
/* Gehri jaanch 17 Dec: preview job post se juda na ho toh Approval
   mein kabhi dikhta hi nahi tha (list sirf posts dekhti thi).
   Aisa job alag preview card banega — approve band, sirf sun/dekh. */
function previewJobs(){ const shown=new Set((db.posts||[])
  .filter(p=>p.status==="READY"||isPreviewReview(p)).map(p=>p.id));
 return (db.generation_jobs||[]).filter(j=>j&&j.preview_only===true
  &&hasMedia(j)&&!(j.post_id&&shown.has(j.post_id))); }
function previewJobCardsHTML(){ return previewJobs().map(j=>`<div class="item"><h3>${esc(j.title||j.id)}</h3>
 <div class="meta text-red">Preview review — ye job kisi post se juda nahi hai, jaanch baaki hai, approve band hai.${j.generation_error?" — "+esc(j.generation_error):""}</div>
 ${mediaPlayerHTML(j)}${songPackageHTML(j)}</div>`).join(""); }
function renderApproval(){
 const list = db.posts.filter(p=>p.status==="READY"||isPreviewReview(p));
 document.getElementById("approvalList").innerHTML = (list.length||previewJobs().length) ? list.map(p=>`
 <div class="item ch-${p.channel}"><div class="appr-head">${channelLogo(p.channel)}<h3>${esc(p.title)}</h3></div>
 <div class="meta">${metaHead(p)}<br>
 Script: ${esc(p.script||"—")}<br>Description: ${esc(p.description||"—")}<br>Caption: ${esc(p.caption||"—")}<br>Tags: ${esc(Array.isArray(p.tags)?p.tags.join(", "):(p.tags||"—"))}<br>${p.thumbnail_error?`Thumbnail error: ${esc(p.thumbnail_error)}<br>`:""}Music: ${esc(p.musicSource||"—")}${p.generation_status?`<br>Generation: <b>${esc(genLifecycle(p,p)||p.generation_status)}</b>${p.generation_error?" — "+esc(p.generation_error):""}`:""}</div>
 ${isPreviewReview(p)?`<div class="meta text-red">Preview review — gaana/video jaanch baaki hai (${esc(p.song_wait_status||p.generation_status||"waiting")}), approve band hai. Sun/dekh kar wajah samjho, agla run sudhaarega.</div>`:""}
 ${humanMetaHTML(p)}
 ${mediaPlayerHTML(p)}
 ${imageRouteProofHTML(p)}
 ${photoLyricsHTML(p)}
 ${songPackageHTML(p)}
 <div class="mt-8">${rightsTag(p.rights)}</div>
 <div class="meta">Approve = sirf haan — posting backend karega, post yahan se nahi hoga.</div>
 ${p.rights==="red"?`<div class="meta text-red">Ye post nahi hogi — pehle music/media badlo.</div>`:""}
 ${destinationRowsHTML(p)}
 <div class="actions">
 <button class="btn ghost small" type="button" data-action="copyPostPack" data-id="${esc(p.id)}">Caption copy</button>
 <button class="btn ghost small" type="button" data-action="movePost" data-id="${esc(p.id)}" data-arg="SCRIPT">Badlo</button>
 <button class="btn danger small" type="button" data-action="movePost" data-id="${esc(p.id)}" data-arg="IDEA">Roko</button>
 </div></div>`).join("")+previewJobCardsHTML()
 : `<div class="card meta">${emptyArt("approval")}Sab clear — approval ke liye kuch nahi hai.</div>`;
}
/* Approve = sirf haan. Status APPROVED (approval_status:'approved') + approved_at;
   asal posting backend karega, POSTED sirf backend ke posted_url/posted_at par. */
/* SHA-256 (sync, chhota) — approval fingerprint backend se ek jaisa.
   FNV band hai (Phase 1.2): bina media/exact SHA approval nahi. */
function sha256Hex(str){
 const K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
 let H=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
 const utf8=unescape(encodeURIComponent(str));
 const bytes=new Uint8Array(utf8.length);
 for(let i=0;i<utf8.length;i++)bytes[i]=utf8.charCodeAt(i);
 const bitLen=bytes.length*8;
 const total=((bytes.length+9+63)>>6)<<6; const buf=new Uint8Array(total);
 buf.set(bytes); buf[bytes.length]=0x80;
 const dv=new DataView(buf.buffer); dv.setUint32(total-4,bitLen>>>0);
 dv.setUint32(total-8,Math.floor(bitLen/4294967296));
 const rr=(x,n)=>(x>>>n)|(x<<(32-n));
 for(let off=0;off<total;off+=64){ const w=new Uint32Array(64);
  for(let i=0;i<16;i++)w[i]=dv.getUint32(off+i*4);
  for(let i=16;i<64;i++){const s0=rr(w[i-15],7)^rr(w[i-15],18)^(w[i-15]>>>3);
   const s1=rr(w[i-2],17)^rr(w[i-2],19)^(w[i-2]>>>10);
   w[i]=(w[i-16]+s0+w[i-7]+s1)>>>0;}
  let[a,b,c,d,e,f,g,h]=H;
  for(let i=0;i<64;i++){const S1=rr(e,6)^rr(e,11)^rr(e,25);
   const ch=(e&f)^(~e&g); const t1=(h+S1+ch+K[i]+w[i])>>>0;
   const S0=rr(a,2)^rr(a,13)^rr(a,22); const mj=(a&b)^(a&c)^(b&c);
   const t2=(S0+mj)>>>0; h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0;}
  H=[(H[0]+a)>>>0,(H[1]+b)>>>0,(H[2]+c)>>>0,(H[3]+d)>>>0,
     (H[4]+e)>>>0,(H[5]+f)>>>0,(H[6]+g)>>>0,(H[7]+h)>>>0]; }
 return H.map(x=>x.toString(16).padStart(8,"0")).join(""); }
function mediaShaHex(p){
 /* Cycle84: sirf sha256- prefix, colon wala fail-closed (python twins) */
 /* Cycle90: String() coercion band — [],0,false,"   ","sha256-  ",
    [SHA] pehle absent/valid maan kar hash ban jata tha, python twins
    fail-closed "" dete the. Ab: undefined/null/"" hi absent; baaki
    non-string, whitespace/prefix-only, BOM wala malformed -> null.
    Trim python strip jaisa (\x1c-\x1f,\x85 bhi; BOM python nahi
    kaat-ta, isliye reject). Malformed par registry fallback bhi nahi. */
 const _trim=s=>s.replace(/^[\s\x1c-\x1f\x85]+|[\s\x1c-\x1f\x85]+$/g,"");
 const norm=v=>{ if(v==null||v==="")return "";
  if(typeof v!=="string"||v.includes("\ufeff"))return null;
  const s=_trim(_trim(v).toLowerCase().replace(/^sha256-/,""));
  return s===""?null:s; };
 /* Cycle82: dono SHA maujood hon toh barabar+valid zaroori, warna
    fail-closed "" (registry fallback se bhi nahi) — backend twin. */
 const _a=norm(p.asset_sha256),_m=norm(p.media_sha256);
 if(_a===null||_m===null)return ""; /* Cycle90 malformed SHA */
 if(_a&&_m){ return (_a===_m&&/^[0-9a-f]{64}$/.test(_a))?_a:""; }
 const raw=_a||_m;
 if(/^[0-9a-f]{64}$/.test(raw))return raw;
 /* MED-7: registry fallback purane media se na bandhe — post par media url ho
    toh sirf url-match par; url na ho toh sirf Ready/Uploaded/Rendered
    lifecycle par job/post id se; warna "" (approval band) */
 const reg=Array.isArray(db.assetRegistry)?db.assetRegistry:[];
 const jobs=(typeof db!=="undefined"&&Array.isArray(db.generation_jobs))
  ?db.generation_jobs.filter(j=>j.post_id===p.id):[];
 const jobIds=new Set(jobs.map(j=>j.id));
 const resolved=postMedia(p);
 const urls=new Set([p.media_url,p.video_url,p.audio_url,p.thumbnail_url,
  resolved.video,resolved.audio,resolved.thumb,resolved.generic]
  .map(u=>safeMediaUrl(u)).filter(Boolean));
 const lifecycle=genLifecycle(p,p);
 const rawLc=[p.generation_lifecycle,p.generation_status,
  ...jobs.flatMap(j=>[j.generation_lifecycle,j.generation_status])]
  .map(v=>typeof v==="string"?v.toLowerCase():""); /* Cycle101: ["ready"] laundering band */
 const lifecycleOk=["Ready","Uploaded","Rendered"].includes(lifecycle)
  ||rawLc.some(v=>["ready","uploaded","rendered"].includes(v));
 const hit=[...reg].reverse().find(e=>{
  if(!e||typeof e!=="object") return false;
  if(!/^[0-9a-f]{64}$/.test(norm(e.sha||e.sha256))) return false;
  const idMatch=e.post_id===p.id||e.job_id===p.id||jobIds.has(e.job_id)
   ||(p.asset_id&&e.asset_id===p.asset_id);
  if(!idMatch) return false;
  if(urls.size){ const eu=[e.url,e.media_url,e.media_ref,e.video_url,e.audio_url]
    .map(u=>safeMediaUrl(u)).filter(Boolean);
   return eu.some(u=>urls.has(u)); }
  return lifecycleOk; });
 return hit?norm(hit.sha||hit.sha256):""; }
/* Cycle87: JS field canonicalization python twins jaisi — pehle
   String(v||"") se title=123/"123", ["a"]/"a", null/0/false/""/NaN
   sab ek fingerprint dete the, {x:1} "[object Object]" hash hota tha,
   "null"/"123" ambiguous string hash ho jati thi (python fail-closed).
   Ab: string raw (NUL/ambiguous-canonical-JSON/lone-surrogate par
   fail-closed), non-string canonical JSON sorted-keys, NaN/Inf/
   circular/depth>32/non-plain/nested-undefined fail-closed.
   Asymmetry jaan-boojh kar: undefined (missing, _cleanPost kuch field
   drop karta hai) -> "" legacy, python missing -> "null"; normal
   all-string post ka fingerprint bilkul barkarar. -0 aur 0 ek hi
   ("0", JS semantics), duplicate key last-wins (JS object). */
function _approvalCanon(v,depth,seen){
 if(depth>32)return null;
 if(v===null||typeof v==="boolean")return JSON.stringify(v);
 if(typeof v==="number")return Number.isFinite(v)?JSON.stringify(v):null;
 if(typeof v==="string"){ try{encodeURIComponent(v);}catch(e){return null;}
  return JSON.stringify(v); }
 if(Array.isArray(v)){ if(seen.has(v))return null; seen.add(v);
  const parts=[];
  for(let i=0;i<v.length;i++){ if(!(i in v)){seen.delete(v);return null;}
   const c=_approvalCanon(v[i],depth+1,seen);
   if(c===null){seen.delete(v);return null;} parts.push(c); }
  seen.delete(v); return "["+parts.join(",")+"]"; }
 if(typeof v==="object"){ const proto=Object.getPrototypeOf(v);
  if(proto!==Object.prototype&&proto!==null)return null;
  if(seen.has(v))return null; seen.add(v);
  const parts=[];
  for(const k of Object.keys(v).sort()){
   try{encodeURIComponent(k);}catch(e){seen.delete(v);return null;}
   const c=_approvalCanon(v[k],depth+1,seen);
   if(c===null){seen.delete(v);return null;}
   parts.push(JSON.stringify(k)+":"+c); }
  seen.delete(v); return "{"+parts.join(",")+"}"; }
 return null; }
function approvalFieldStr(v){
 if(v===undefined)return "";
 if(typeof v==="string"){
  if(v.includes("\0"))return null;
  try{encodeURIComponent(v);}catch(e){return null;}
  try{ const parsed=JSON.parse(v);
   if(typeof parsed!=="string"&&_approvalCanon(parsed,0,new Set())===v)
    return null; }catch(e){}
  return v; }
 return _approvalCanon(v,0,new Set()); }
function _fpUrl(v){ return (typeof v==="string"&&v.includes("/object/sign/"))?v.split("?")[0].split("#")[0]:v; }
function approvalFingerprint(p){ const media=mediaShaHex(p); if(!media)return "";
 /* Cycle83: destinations list-of-str na ho toh fail-closed "" (python twins) */
 /* Cycle89: lone-surrogate/sparse-hole destination bhi fail-closed —
    pehle .some hole skip karta tha aur surrogate JSON.stringify
    escape se hash ban jata tha, python twins "" dete the. */
 if(p.destinations!=null){ if(!Array.isArray(p.destinations))return "";
  for(let i=0;i<p.destinations.length;i++){ const d=p.destinations[i];
   if(!(i in p.destinations)||typeof d!=="string"||d.includes("\0"))return "";
   try{encodeURIComponent(d);}catch(e){return "";} } }
 /* SEV-2: fingerprint asal dikhai dene wale (resolved) media se bandha hai —
    job se aaya video/audio/thumb/generic bhi shaamil. Formula badla hai:
    purane approval_fingerprint stale dikhenge, ye jaan-boojh kar hai. */
 const resolved=postMedia(p);
 const fields=[p.title,p.script,p.caption,p.description,_fpUrl(p.media_url),_fpUrl(p.video_url),_fpUrl(p.audio_url),p.channel,p.platform,p.scheduleDate,p.scheduleTime,p.asset_id,p.metadata_sha256,p.rights,p.source,p.musicSource,_fpUrl(p.thumbnail_url),p.thumbnail_sha256,p.audio_sha256,p.format,p.generation_kind,p.reel_kind,p.kind,p.youtube_privacy,p.privacy,p.visibility,p.thumbnail_path,_fpUrl(resolved.video),_fpUrl(resolved.audio),_fpUrl(resolved.thumb),_fpUrl(resolved.generic)];
 const strs=fields.map(approvalFieldStr);
 if(strs.some(s=>s===null))return "";
 /* Cycle85: lone surrogate par encodeURIComponent URIError deta tha — crash nahi, fail-closed "" (python twins) */
 try{ return "sha256-"+sha256Hex(strs.map(s=>s+"\0").join("")+JSON.stringify(p.destinations||[])+"\0"+media); }catch(e){ return ""; } }
/* SEV-3: approval ke baad content/media badla toh stale saaf dikhe */
function approvalStale(p){ const raw=p&&p.approval_fingerprint;
 /* Cycle91: [fp]/0 jaisa non-string stored String() se fp ke barabar
    nahi hoga — malformed stored hamesha stale. */
 if(raw!=null&&raw!==""&&typeof raw!=="string")return true;
 const stored=raw||"";
 if(!stored) return false;
 return approvalFingerprint(p)!==stored; }
function markApproved(p){ if(p&&p.preview_only===true)return false; const fp=approvalFingerprint(p);
 if(!imageRouteProofReady(p))return false;
 if(isHumanPost(p)&&!humanPreviewUrl(p))return false;
 if(!hasMedia(p)||!fp||!songPackageReady(p))return false;
 /* SEV-3/MED-8: pehle wala fingerprint badla ho toh chup-chaap re-approve nahi */
 if(p.approval_fingerprint&&p.approval_fingerprint!==fp)return false;
 p.approval_records=p.approval_records||{};
 for(const pl of postDestinations(p))
  p.approval_records[p.channel+":"+pl]={approved:true,fingerprint:fp,
   player_checked:playerCheckedFor(p,fp),
   approved_at:new Date().toISOString(),rejected_at:""};
 p.status="APPROVED"; p.approval_status="approved"; p.approval_fingerprint=fp;
 p.player_checked=playerCheckedFor(p,fp);
 p.approved_at=new Date().toISOString(); p.posting_status="pending_backend"; return true; }
window.approvePost=id=>{ const p=db.posts.find(x=>x.id===id); if(!p)return; if(p.rights==="red"){toast("Rights red hai, post band hai");return;}
 if(!markApproved(p)){toast("Approval band — media ka exact SHA nahi hai. Pehle media aane do, bina dekhe approve nahi hoga.");return;}
 save(); renderAll(); celebrate();
 if(window.__chotuBuddy) window.__chotuBuddy.set("clap",1900);
 toast("Approved ho gaya ("+p.approved_at.slice(0,16).replace("T"," ")+") — post abhi nahi hua, posting backend karega. POSTED backend confirmation par hi hoga"); };
window.movePost=(id,st)=>{ const p=db.posts.find(x=>x.id===id); if(!p||!STAGES.includes(st))return;
 if(st==="APPROVED"&&p.rights==="red"){toast("Rights red — approve nahi hoga");return;}
 if(st==="POSTED"&&!(p.posted_url||p.posted_at)){toast("POSTED haath se nahi hoga — sirf backend confirmation (posted_url/posted_at) par hoga");return;}
 if(st==="APPROVED"&&!markApproved(p)){toast("Approval band — media ka exact SHA nahi hai");return;}
 else if(st!=="APPROVED") p.status=st;
 save(); renderAll(); toast("Content "+STAGE_HI[st]+" mein gaya"); };

/* ---------- Replies ---------- */
function renderReplies(){
 /* nightlyReplyDrafts bhi Reply UI mein — dedupe id/dedup_key/text, ledger sent chhodo */
 const seen=new Set(db.replies.map(r=>r.dedup_key||r.id));
 const sentKeys=new Set((db.replyLedger||[]).filter(x=>["sent","attempting"].includes(x.status)).map(x=>x.dedup_key));
 for(const d of db.nightlyReplyDrafts||[]){
  const key=d.dedup_key||d.id;
  if(!key||seen.has(key)||sentKeys.has(key)) continue;
  if(db.replies.some(r=>r.text===d.text&&r.channel===d.channel)) continue;
  seen.add(key);
  db.replies.push({id:d.id,comment_id:d.comment_id||d.id,channel:d.channel,platform:d.platform||"instagram",
   author:d.author||"",text:d.text||"",draft:d.draft||"",kind:d.kind||"",action:d.action||"",
   needs_approval:true,dedup_key:d.dedup_key||"",status:"PENDING",created:today()}); }
 const list = db.replies.filter(r=>["PENDING","APPROVED"].includes(r.status));
 document.getElementById("replyList").innerHTML = list.length ? list.map(r=>`
 <div class="item"><h3>${esc(r.author||"Koi")} — ${(CHANNELS[r.channel]||{}).name||"channel tay nahi"} ${PLATFORM_HI[r.platform]||""}</h3>
 <div class="meta">“${esc(r.text)}”<br>Jawab draft: ${esc(r.draft||"— draft baaki hai")}</div>
 <div class="actions">
 <button class="btn small" type="button" data-action="autoDraft" data-id="${esc(r.id)}">Draft banao</button>
 <button class="btn ghost small" type="button" data-action="copyReply" data-id="${esc(r.id)}">Jawab copy karo</button>
 <button class="btn ghost small" type="button" data-action="editReply" data-id="${esc(r.id)}">Draft badlo</button>
 ${r.status==="APPROVED"?`<span class="tag green">Approved — backend bhejega</span>`
  :`<button class="btn small" type="button" data-action="approveReply" data-id="${esc(r.id)}">Approve — bhejo</button>`}
 <button class="btn danger small" type="button" data-action="doneReply" data-id="${esc(r.id)}">Ho gaya</button>
 </div></div>`).join("")
 : `<div class="card meta">${emptyArt("reply")}Reply queue khaali hai.</div>`;
}
window.copyReply=async id=>{ const r=db.replies.find(x=>x.id===id); if(!r)return;
 if(!r.draft){toast("Pehle draft likho");return;}
 try{ await navigator.clipboard.writeText(r.draft); toast("Jawab copy ho gaya"); }catch{ prompt("Copy kar lo:",r.draft); } };
window.editReply=id=>{ const r=db.replies.find(x=>x.id===id); if(!r)return; const v=prompt("Jawab ka draft:",r.draft||"");
 if(v!==null){ r.draft=v; save(); renderAll(); } };
window.approveReply=id=>{ const r=db.replies.find(x=>x.id===id); if(!r)return;
 if(!r.draft){toast("Pehle draft likho");return;}
 if((db.replyLedger||[]).some(x=>x.dedup_key&&x.dedup_key===r.dedup_key&&["sent","attempting"].includes(x.status))){
  toast("Ye jawab pehle ja chuka hai — duplicate nahi jayega"); return; }
 r.status="APPROVED"; r.approved_at=new Date().toISOString(); save(); renderAll();
 toast("Approved — bhejna backend karega, SENT confirmation par hi hoga"); };
window.doneReply=id=>{ const r=db.replies.find(x=>x.id===id); if(!r)return; r.status="DONE"; save(); renderAll(); };
withSubmitGuard("replyForm",e=>{
 e.preventDefault(); const f=new FormData(e.target);
 if(isSpamComment(f.get("text"))){ toast("Spam lagta hai — reply queue mein nahi dala, delete/report karo"); return; }
 db.replies.unshift({id:uid(),channel:f.get("channel"),platform:f.get("platform"),author:f.get("author"),
 text:f.get("text"),draft:f.get("draft")||draftFor(f.get("text"),f.get("channel")),status:"PENDING",created:today()});
 save(); renderAll(); e.target.reset(); toast("Reply queue mein aa gaya");
});

/* ---------- Analysis ---------- */
function verdict(p){
 if(p.views>=1000) return "Winner — isi format par 3 naye angle banao";
 if(p.retention && p.retention<40) return "Pehle 3 second kamzor — hook badlo, shuruaat tez karo";
 if(p.shares+p.saves >= Math.max(10,p.views*0.02)) return "Share/save achha hai — aisi hi kaam ki baat aur banao";
 if(p.views>0 && p.views<200) return "Reach kam — title/thumbnail/caption jaancho, samay badal kar dekho";
 return "Number bharo, phir salah milegi";
}
/* Phase 8 learning card — read-only. Backend pack ke analyticsLearning +
   researchBriefs dikhata hai; approve/post button kabhi nahi, missing
   metric par "data nahi" (nakli zero nahi), views/reach alag. */
const _learnObj = v => (v && typeof v === "object" && !Array.isArray(v)) ? v : null;
const _learnNum = v => (typeof v === "number" && Number.isFinite(v)) ? v : null;
const _learnNumText = v => { const n = _learnNum(v); return n === null ? "data nahi" : esc(n); };
const _learnMedian = g => _learnNumText(_learnObj(g) ? g.median : null);
function _learnCapped(list, render) {
  const rows = (Array.isArray(list) ? list : []).filter(x => _learnObj(x));
  let h = rows.slice(0, 5).map(render).join("");
  if (rows.length > 5) h += `<div class="meta">… aur ${rows.length - 5} aur</div>`;
  return h;
}
function learningGroupHTML(title, groups) {
  const g = _learnObj(groups); if (!g) return "";
  const keys = Object.keys(g).filter(k => k !== "__proto__" && k !== "constructor" && _learnObj(g[k]));
  if (!keys.length) return "";
  let h = `<div class="meta"><b>${esc(title)}</b></div>`;
  h += keys.slice(0, 5).map(k => {
    const e = g[k];
    return `<div class="meta">${esc(k)}: posts ${_learnNumText(e.posts)} • confidence ${esc(e.confidence || "data nahi")} • views median ${_learnMedian(e.views)} • reach median ${_learnMedian(e.reach)}</div>`;
  }).join("");
  if (keys.length > 5) h += `<div class="meta">… aur ${keys.length - 5} aur</div>`;
  return h;
}
function learningDashboardHTML(dash) {
  const d = _learnObj(dash); if (!d) return `<div class="meta">Dashboard data abhi nahi aaya.</div>`;
  let h = `<div class="meta">Total posts: ${_learnNumText(d.total_posts)} • Snapshots: ${_learnNumText(d.stale_snapshots)} stale / ${_learnNumText(d.snapshots)} kul</div>`;
  h += learningGroupHTML("Channel", d.channels);
  h += learningGroupHTML("Format", d.formats);
  h += learningGroupHTML("Hook", d.hooks);
  const weak = _learnCapped(d.weaknesses, w =>
    `<div class="meta">Kami: <b>${esc(w.code || "data nahi")}</b> • confidence ${esc(w.confidence || "data nahi")} • sudhaar: ${esc(w.suggested_fix || "data nahi")} • IDEA_ONLY</div>`);
  if (weak) h += `<div class="meta"><b>Kamiyan</b></div>` + weak;
  const exp = _learnCapped(d.experiments, e =>
    `<div class="meta">Experiment: ${esc(e.variable || "data nahi")} — ${esc(e.change || "data nahi")} • IDEA_ONLY • owner approval + novelty check lazmi</div>`);
  if (exp) h += `<div class="meta"><b>Agli video sudhaar</b></div>` + exp;
  const comp = _learnCapped(d.competitor_inputs, c =>
    `<div class="meta">Competitor: ${esc(c.title || "data nahi")} (${esc(c.source || "data nahi")}) • views ${_learnNumText(c.views)}${c.technique_only === true ? " • sirf technique seekho" : ""}${typeof c.copy_risk === "string" && c.copy_risk ? " • " + esc(c.copy_risk) : ""}</div>`);
  if (comp) h += `<div class="meta"><b>Competitor research</b></div>` + comp;
  if (typeof d.note === "string" && d.note) h += `<div class="meta">${esc(d.note)}</div>`;
  return h;
}
function learningBriefHTML(channel, brief) {
  const b = _learnObj(brief); if (!b) return "";
  const name = (CHANNELS[channel] && CHANNELS[channel].name) || channel;
  let h = `<div class="meta"><b>${esc(name)} research</b>${b.generated_on ? " • " + esc(b.generated_on) : ""}</div>`;
  const gaps = (Array.isArray(b.data_gaps) ? b.data_gaps : []).filter(x => typeof x === "string" && x);
  if (gaps.length) h += `<div class="meta">Data gaps: ${gaps.slice(0, 5).map(esc).join(", ")}${gaps.length > 5 ? ` … aur ${gaps.length - 5} aur` : ""}</div>`;
  const ol = _learnObj(b.own_lessons);
  if (ol) {
    h += `<div class="meta">Apna data: sample ${_learnNumText(ol.sample_size)} • enough data: ${ol.enough_data === true ? "haan" : ol.enough_data === false ? "nahi — daava nahi" : "data nahi"}</div>`;
    const weak = _learnCapped(ol.weaknesses, w =>
      `<div class="meta">Kami: ${esc(w.signal || w.code || "data nahi")} • median ${_learnNumText(w.median)} • sample ${_learnNumText(w.sample_size)}</div>`);
    if (weak) h += weak;
  }
  const exp = _learnCapped(b.experiments, e =>
    `<div class="meta">Experiment: ${esc(e.primary_variable || e.variable || "data nahi")} — ${esc(e.change || "data nahi")} • IDEA_ONLY</div>`);
  if (exp) h += exp;
  const cand = _learnCapped(b.topic_candidates, t =>
    `<div class="meta">Topic idea: <b>${esc(t.topic || "data nahi")}</b> • ${esc(t.why || "")} • confidence ${_learnNumText(t.confidence)}${t.copy_risk === true ? " • copy risk — mat copy karo" : ""} • IDEA_ONLY</div>`);
  if (cand) h += cand;
  return h;
}
function learningCard(state) {
  const s = _learnObj(state) || _learnObj(typeof db !== "undefined" ? db : null);
  if (!s) return "";
  const al = _learnObj(s.nightlyAnalyticsLearning);
  const rb = _learnObj(s.nightlyResearchBriefs);
  const briefKeys = rb ? ["snap", "ramtech", "editing"].filter(k => _learnObj(rb[k])) : [];
  /* Wiring visibility (17 Dec): competitors_summary +
     weeklyQueueSummary state/pack se read-only — approve/post
     button kabhi nahi, missing number par "data nahi". */
  const cs = _learnObj(s.competitors_summary) || _learnObj(s.nightlyCompetitorsSummary);
  const wq = _learnObj(s.weeklyQueueSummary) || _learnObj(s.nightlyWeeklyQueueSummary);
  if (!al && !briefKeys.length && !cs && !wq) return "";
  let h = `<div class="card"><h3>Seekh aur sudhaar (backend)</h3>`;
  if (al) {
    if (al.enabled === false) h += `<div class="meta">${esc(al.note || "Research loop abhi band hai.")}</div>`;
    else if (typeof al.error === "string" && al.error) h += `<div class="meta">Learning data nahi aaya: ${esc(al.error)}</div>`;
    else if (al.enabled === true) h += learningDashboardHTML(al.dashboard);
    else h += `<div class="meta">Learning data abhi nahi aaya.</div>`;
  }
  h += briefKeys.map(k => learningBriefHTML(k, rb[k])).join("");
  if (cs) {
    h += `<div class="meta"><b>Competitor haal</b>${cs.updated_at ? " \u00b7 " + esc(cs.updated_at) : ""} \u00b7 quota ${_learnNumText(cs.quota_units)} unit</div>`;
    const chans = _learnObj(cs.channels) || {};
    h += ["snap", "ramtech", "editing"].filter(k => _learnObj(chans[k])).map(k => {
      const e = chans[k];
      const name = (CHANNELS[k] && CHANNELS[k].name) || k;
      return `<div class="meta">${esc(name)}: competitor ${_learnNumText(e.count)} \u00b7 haal ${esc(e.status || "data nahi")} \u00b7 naye ${_learnNumText(e.added)} \u00b7 quota ${_learnNumText(e.quota_units)} unit${e.error ? " \u00b7 " + esc(e.error) : ""}</div>`;
    }).join("");
  }
  if (wq) {
    const slots = (Array.isArray(wq.today_slots) ? wq.today_slots : []).filter(x => typeof x === "string" && x);
    h += `<div class="meta"><b>Weekly queue</b>${wq.date_ist ? " \u00b7 " + esc(wq.date_ist) : ""}${wq.weekday ? " " + esc(wq.weekday) : ""} \u00b7 aaj ${slots.length ? esc(slots.join(", ")) : "data nahi"} \u00b7 kul ${_learnNumText(wq.today_total_videos)} video</div>`;
    const week = _learnObj(wq.week) || {};
    h += Object.keys(week).filter(k => k !== "__proto__" && k !== "constructor" && _learnObj(week[k])).slice(0, 8).map(k =>
      `<div class="meta">${esc(k)}: hafte ka target ${_learnNumText(week[k].target)} \u00b7 maujood ${_learnNumText(week[k].existing)}</div>`).join("");
  }
  h += `<div class="meta">Ye sirf idea hai — posting isse kabhi nahi khulti.</div></div>`;
  return h;
}
function nightlyAnalyticsCard(){
 const a=db.nightlyAnalytics; if(!a||typeof a!=="object"||Array.isArray(a)) return "";
 const part=(label,v)=>{ if(!v||typeof v!=="object") return "";
  if(v.error) return `<div class="meta">${esc(label)}: ${esc(v.error)}</div>`;
  const rows=Array.isArray(v.rows)?v.rows.length:null;
  return `<div class="meta">${esc(label)}: ${rows!==null?rows+" row aaya":"data aaya"}${v.source?" ("+esc(v.source)+")":""}</div>`; };
 const wf=db.nightlyWinnerFlop;
 const wfLine=(wf&&typeof wf==="object"&&!Array.isArray(wf))?(wf.enough_data
  ?`<div class="meta">Winner/flop: ${esc(wf.note||"winner par 3 angle, flop format 14 din band")}</div>`
  :`<div class="meta">Winner/flop: ${esc(wf.note||"abhi data kam hai")}</div>`):"";
 return `<div class="card"><h3>Nightly analytics (backend)</h3>
 <div class="meta">${Array.isArray(a.range)?"Range: "+esc(a.range.join(" se "))+"<br>":""}${db.nightlyPackBuilt?"Pack bana: "+esc(String(db.nightlyPackBuilt).slice(0,16).replace("T"," ")):""}</div>
 ${a.channels?Object.entries(a.channels).map(([ch,v])=>part(ch+" YouTube",v.youtube)+part(ch+" Instagram",v.instagram)).join("")
  :part("YouTube daily",a.youtube_daily)+part("YouTube videos",a.youtube_videos)+part("Instagram",a.instagram_limit||a.instagram_media)}${wfLine}</div>`;
}
function renderAnalysis(){
 const list = db.posts.filter(p=>["POSTED","ANALYSED","IMPROVE"].includes(p.status));
 document.getElementById("analysisList").innerHTML = nightlyAnalyticsCard() + learningCard() + (list.length ? list.map(p=>`
 <div class="item"><h3>${esc(p.title)}</h3>
 <div class="meta">${metaHead(p)} • ${STAGE_HI[p.status]}<br>
 Views ${p.views||0} • Like ${p.likes||0} • Comment ${p.comments||0} • Share ${p.shares||0} • Save ${p.saves||0} • Retention ${p.retention||0}% • Flop ${p.flops||0}/3${p.watch_time_hours?` • Watch time ${p.watch_time_hours} ghante`:""}${p.avg_percentage_viewed?` • Avg % viewed ${p.avg_percentage_viewed}%`:""}${p.impressions?` • Impressions ${p.impressions}`:""}${p.ctr?` • CTR ${p.ctr}%`:""}${p.subscribers?` • Subscribers ${p.subscribers}`:""}${p.revenue?` • Revenue ${p.revenue}`:""}${p.posted_url?`<br>Posted: <a href="${esc(p.posted_url)}" target="_blank" rel="noopener">${esc(p.posted_url)}</a>`:""}<br>
 <b>${verdict(p)}</b>${p.analysisNote?`<br>Note: ${esc(p.analysisNote)}`:""}</div>
 <div class="actions">
 <button class="btn small" type="button" data-action="fillMetrics" data-id="${esc(p.id)}">Number bharo</button>
 <button class="btn ghost small" type="button" data-action="markFlop" data-id="${esc(p.id)}">Flop</button>
 <button class="btn ghost small" type="button" data-action="markWinner" data-id="${esc(p.id)}">Winner — 3 naye angle</button>
 </div></div>`).join("")
 : `<div class="card meta">${emptyArt("analysis")}Abhi koi posted content nahi hai.</div>`);
}
/* Asal CSV parser — quoted comma, "" escaped quote, CRLF, BOM, quoted newline.
   YouTube Studio export aise hi aata hai; seedha split(",") title tod deta tha. */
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
/* Metrics numeric safety (15 Dec draft): sirf saaf non-negative decimal,
   K/M/B/lakh/crore suffix; negative/hex/exponent/bool/.5K reject — kharab
   number purane sahi number ko overwrite nahi karega. Revenue negative bhi
   reject (refund wala case aaye toh owner faisla lagega). */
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
 const iso=_cleanScheduleDate(s.slice(0,10)); if(/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso;
 const months={jan:1,feb:2,mar:3,apr:4,may:5,jun:6,jul:7,aug:8,sep:9,sept:9,oct:10,nov:11,dec:12};
 let m=/^(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})$/.exec(s);
 if(m&&months[m[2].slice(0,4).toLowerCase()]||m&&months[m[2].slice(0,3).toLowerCase()])
  return _cleanScheduleDate(m[3]+"-"+String(months[m[2].slice(0,4).toLowerCase()]||months[m[2].slice(0,3).toLowerCase()]).padStart(2,"0")+"-"+String(m[1]).padStart(2,"0"));
 m=/^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$/.exec(s);
 if(m&&(months[m[1].slice(0,4).toLowerCase()]||months[m[1].slice(0,3).toLowerCase()]))
  return _cleanScheduleDate(m[3]+"-"+String(months[m[1].slice(0,4).toLowerCase()]||months[m[1].slice(0,3).toLowerCase()]).padStart(2,"0")+"-"+String(m[2]).padStart(2,"0"));
 return ""; }
window.importMetrics=async file=>{ if(!file||file.size>5*1024*1024){ toast("File 5MB se badi hai ya mili nahi — chhota CSV/JSON chuno"); return; }
 let text;
 try{ text=await file.text(); }
 catch{ toast("File padh nahi payi — dobara chuno, data nahi badla"); return; }
 let rows=[];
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
 const p=cand[0]; let applied=0;
 for(const k of ["views","likes","comments","shares","saves","retention","avg_percentage_viewed","watch_time_hours",
   "impressions","ctr","subscribers","subscribers_lost","revenue"]){
  const n=_metricNum(row[k]); if(n===null) continue;
  if(_METRIC_PERCENT.has(k)&&n>100) continue;
  if(_METRIC_COUNT.has(k)&&!Number.isInteger(n)) continue;
  p[k]=n; applied++; }
 const _dur=_metricDuration(row.avg_view_duration); if(_dur){ p.avg_view_duration=_dur; applied++; }
 /* Ek bhi sahi number na lage toh hit/ANALYSED/seen nahi — baad wali
    sahi row usi post par lag sakti hai, toast jhootha nahi bolega. */
 if(!applied) continue;
 seen.add(p.id);
 if(p.status==="POSTED") p.status="ANALYSED"; hit++; }
 save(); renderAll(); toast((hit?hit+" post ke number import ho gaye":"Koi title match nahi hua — CSV mein 'Video title' (ya title) column rakho")
  +(ambiguous?"; "+ambiguous+" duplicate title ambiguous skip hue — channel/date column jodo":"")); };
window.fillMetrics=id=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 const ask=(label,key)=>{ const v=prompt(label+" (abhi: "+(p[key]||0)+")",p[key]||0); if(v!==null){ const n=Number(String(v).replace(/[,\s]/g,"")); if(Number.isFinite(n)&&n>=0)p[key]=n; } };
 ask("Views","views"); ask("Likes","likes"); ask("Comments","comments"); ask("Shares","shares"); ask("Saves","saves"); ask("Pehle 3 second retention %","retention");
 const note=prompt("Analysis note — kya seekha, agli baar kya sudharna hai?",p.analysisNote||"");
 if(note!==null)p.analysisNote=note;
 if(p.status==="POSTED")p.status="ANALYSED";
 save(); renderAll(); toast("Analysis save ho gaya"); };
window.markFlop=id=>{ const p=db.posts.find(x=>x.id===id); if(!p)return; p.flops=(p.flops||0)+1; p.status="IMPROVE"; save(); renderAll();
 toast(p.flops>=3?" 3 flop — ye format band":"Flop note ho gaya, sudhaar mein gayi"); };
window.markWinner=id=>{ const p=db.posts.find(x=>x.id===id); if(!p)return;
 let made=0,blocked=0;
 for(let i=1;i<=3;i++){ const a=addPipelineItem({channel:p.channel,platform:p.platform,format:p.format==="long"?"long":"short",title:p.title+" — naya angle "+i,
 script:"Winner format, naya hook",source:"Winner se",musicSource:p.musicSource,rights:p.rights,status:"IDEA"},{toast:false});
  if(a)made++; else blocked++; }
 save(); renderAll();
 toast(blocked?("Winner ke "+made+" angle bane, "+blocked+" format guard ne roke — "+formatViolation(p.channel,p))
  :"Winner par 3 naye angle ban gaye ("+(p.format==="long"?"long":"short")+" format waisa hi)"+(p.rights==="red"?" — dhyaan: rights red hai, angle bhi red rahenge, approve nahi honge":"")); };


/* ---------- AI: browser mein key KABHI nahi (Tab follow-up 13 Dec) ----------
 Groq/Gemini key sirf GitHub Secrets mein rehti hai; raat ko GitHub Actions
 cron dynamic prompt/SEO/reply draft bana kar nightly-pack.json deta hai,
 woh pack Settings se import hota hai. Browser mein sirf template backup
 chalta hai aur app saaf bolti hai — link kholne wala key nahi le sakta. */
/* Cycle109: usage=[] par named prop JSON.stringify mein ud jate the
   (ginati har save par gayab) — health check mein paused jaisa
   !Array guard chhoota tha; countUse bhi khud theek kare. */
function countUse(name){ if(!db.usage||typeof db.usage!=="object"||Array.isArray(db.usage))db.usage={}; const u=db.usage[name]||{calls:0,last:""};
 u.calls++; u.last=new Date().toISOString(); db.usage[name]=u; save(); }
const AI_NOTE="AI draft raat ke GitHub cron se aayega (key GitHub Secrets mein hai, browser mein nahi)";

/* ---------- Reply auto-draft: AI pehle, template sirf backup ---------- */
/* Reply spam/draft hardening (15 Dec draft): link ke chhupe roop
   (hxxp/t.me/wa.me/bit.ly), zero-width/spaced/leet free-follower, phone
   number aur double-paisa vaade spam hain. Akele crypto/profit/telegram/
   whatsapp shabd spam NAHI. SEEMA: phone number wala asal graahak comment
   bhi rukega (form + autoDraft dono) — number public comment mein
   surakshit nahi, jaan-boojh kar; owner ko bataya gaya hai. */
const REPLY_TEMPLATES = [
 {k:["price","rate","kitna","charge","cost","daam"], d:"Dhanyavaad bhai! Rate kaam ke hisaab se hota hai — aap apni zaroorat bata do, main sahi daam aur samay dono saaf bata dunga. 50% advance par kaam shuru hota hai.", skipOnSnap:true},
 {k:["book","booking","shaadi","wedding","date"], d:"Bahut badhai ho! Date aur jagah bata do, main availability jaanch kar turant bata deta hoon. Booking 50% advance se pakki hoti hai.", skipOnSnap:true},
 {k:["bakwaas","bekar","faltu","hate","ghatiya"], d:"Bhai, baat sun li. Kya khaas pasand nahi aaya woh bata do, agli video mein sudhaar pakka milega. "},
 {k:["collab","saath","promote","shoutout"], d:"Dhanyavaad! Collab ke liye apna page/channel aur idea bhej do, dekh kar jawab deta hoon."},
 {k:["mast","badhiya","super","wah","kya baat","nice","good","awesome","❤","👍"], d:"Dil se dhanyavaad bhai! Aisi hi reel roz aayegi, page ko follow kar lo taaki miss na ho."},
];
/* Shabd-seema ke saath match — "facebook" mein "book", "ashaadi" mein "shaadi" nahi chalega */
function _kwHit(t,k){
 const escRe=k.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
 return new RegExp("(?<![\\p{L}\\p{N}])"+escRe+"(?![\\p{L}\\p{N}])","u").test(t);
}
function _spamSquash(text){
 return String(text||"").toLowerCase()
  .replace(/[\u200B-\u200D\uFEFF\u00AD]/g,"")
  .replace(/0/g,"o").replace(/1/g,"i").replace(/3/g,"e").replace(/4/g,"a").replace(/5/g,"s").replace(/7/g,"t")
  .replace(/[^a-z]/g,"");
}
function isSpamComment(text){
 const raw=String(text||"");
 /* Phone jaanch asal digits par alag (squash digits ko akshar bana deta);
    lambe ID/order number ke beech ka hissa phone nahi mana jayega. */
 if(/(?<!\d)(?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)/.test(raw)) return true;
 const t=raw.toLowerCase().replace(/[\u200B-\u200D\uFEFF\u00AD]/g,"");
 if(/(?:https?:\/\/|hxxps?:\/\/|www\.|t\.me\/|wa\.me\/|bit\.ly\/|tinyurl\.com)/.test(t)) return true;
 const sq=_spamSquash(raw);
 const phrases=["freefollower","freesubscriber","freelike","buyfollower","getfollower","increasefollower","telegramparaao","telegrampeaao","whatsappparaao","whatsapppeaao","doublepaisa","guaranteedreturn","earnmoneyfast","passiveincome"];
 return phrases.some(p=>sq.includes(p));
}
function draftFor(text,channel){
 if(isSpamComment(text)) return "";
 const t=String(text||"").toLowerCase();
 for(const tpl of REPLY_TEMPLATES){
  /* SnapBakchod personal channel hai — wahan rate/50% advance ya booking
     vaada-draft kabhi nahi, generic jawab milega. */
  if(channel==="snap"&&tpl.skipOnSnap) continue;
  if(tpl.k.some(k=>_kwHit(t,k))) return tpl.d;
 }
 return "Dhanyavaad bhai comment ke liye! Baat note kar li hai, agli reel mein jawab milega.";
}
window.autoDraft=async id=>{ const r=db.replies.find(x=>x.id===id); if(!r)return;
 const tpl=draftFor(r.text,r.channel);
 if(!tpl){ toast("Spam lagta hai — jawab mat do, delete/report karo"); return; }
 const nightly=(db.nightlyReplyDrafts||[]).find(d=>d.id===r.id||d.text===r.text);
 if(nightly&&nightly.draft){ r.draft=nightly.draft; save(); renderAll();
 toast("Raat ke AI pack se draft laga — jaanch kar bhejo"); return; }
 r.draft=tpl; save(); renderAll();
 toast("Template draft laga — "+AI_NOTE); };

/* ---------- Trend Analysis ---------- */
function renderTrends(){
 const list=[...(db.trends||[])].filter(t=>CHANNELS[t.channel]).sort((a,b)=>(b.score||0)-(a.score||0));
 document.getElementById("trendList").innerHTML = list.length ? list.map(t=>`
 <div class="item"><h3>${esc(t.topic)}</h3>
 <div class="meta">${CHANNELS[t.channel].name} • Score ${t.score}/10 ${t.score>=8?"garam":t.score>=5?"theek":"thanda"}<br>
 Kahan dekha: ${esc(t.source||"—")} • Note: ${esc(t.created||"")}</div>
 <div class="actions">
 <button class="btn small" type="button" data-action="trendToPipeline" data-id="${esc(t.id)}">Pipeline mein idea banao</button>
 <button class="btn danger small" type="button" data-action="delTrend" data-id="${esc(t.id)}" aria-label="Delete karo">Delete</button>
 </div></div>`).join("")
 : `<div class="card meta">Trend khaali hai. Hafte mein ek baar teenon channel ke aas-paas ki reel dekho aur yahan note karo.</div>`;
}
window.trendToPipeline=id=>{ const t=db.trends.find(x=>x.id===id); if(!t)return;
 const added=addPipelineItem({channel:t.channel,platform:"",title:t.topic,script:"Trend par apna andaaz — hook pehle 3 second mein",
 source:"Trend: "+(t.source||""),rights:"green",status:"IDEA"});
 if(!added) return; /* format guard ki wajah toast mein */
 save(); renderAll(); toast("Trend pipeline mein idea ban gaya"); };
window.delTrend=id=>{ if(!db.trends.some(x=>x.id===id))return; if(!confirm('Pakka? Ye trend delete kar dein?'))return; db.trends=db.trends.filter(x=>x.id!==id); save(); renderAll(); };
withSubmitGuard("trendForm",e=>{ e.preventDefault(); const f=new FormData(e.target);
 db.trends.unshift({id:uid(),channel:f.get("channel"),topic:f.get("topic"),source:f.get("source"),
 score:Math.max(1,Math.min(10,Number(f.get("score"))||1)),created:today()});
 save(); renderAll(); e.target.reset(); toast("Trend note ho gaya"); });

/* ---------- Shayari ---------- */
function renderShayari(){
 const q=(document.getElementById("shayariFilter").value||"").toLowerCase();
 const list=db.shayari.filter(s=>!q||(s.mood||"").toLowerCase().includes(q));
 document.getElementById("shayariList").innerHTML=list.length?list.map(s=>`
 <div class="item"><div class="pre-line">${esc(s.dev||s.hing)}</div>
 ${s.dev&&s.hing?`<div class="meta pre-line">${esc(s.hing)}</div>`:""}
 <div class="meta">Mood: ${esc(s.mood||"—")} • Likhi: ${esc(s.date)} • ${s.used?"Istemaal ho gayi":"Unused"}</div>
 <div class="actions">
 ${s.used?"":`<button class="btn small" type="button" data-action="useShayari" data-id="${esc(s.id)}">Reel banao</button>`}
 <button class="btn danger small" type="button" data-action="delShayari" data-id="${esc(s.id)}" aria-label="Delete karo">Delete</button>
 </div></div>`).join("")
 :`<div class="card meta">Is mood ki shayari nahi mili.</div>`;
}
window.useShayari=id=>{ const s=db.shayari.find(x=>x.id===id); if(!s)return;
 const added=addPipelineItem({channel:"snap",platform:"",title:"Shayari reel — "+(s.mood||"nayi"),script:(s.hing||s.dev||"").slice(0,120),
 source:"Apni shayari",musicSource:"Pixabay beat + apni awaaz",rights:"green",status:"SCRIPT"});
 if(!added) return;
 s.used=true;
 save(); renderAll(); toast("Shayari se reel pipeline mein ban gayi"); };
window.delShayari=id=>{ if(!db.shayari.some(x=>x.id===id))return; if(!confirm('Pakka? Ye shayari delete kar dein?'))return; db.shayari=db.shayari.filter(x=>x.id!==id); save(); renderAll(); };
withSubmitGuard("shayariForm",e=>{ e.preventDefault(); const f=new FormData(e.target);
 db.shayari.unshift({id:uid(),dev:f.get("dev"),hing:f.get("hing"),mood:f.get("mood"),used:false,date:today()});
 save(); renderAll(); e.target.reset(); toast("Shayari bank mein rakhi gayi"); });
document.getElementById("shayariFilter").addEventListener("input",renderShayari);

/* ---------- AI Routing ---------- */
function renderAI(){
 document.getElementById("aiTable").innerHTML=`<div class="card overflow-x-auto"><table>
 <tr><th>Kaam</th><th>Pehla AI</th><th>Backup 1</th><th>Backup 2</th></tr>
 ${AI_ROUTING.map(r=>`<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td><td>${r[3]}</td></tr>`).join("")}</table></div>`;
 const routerBox=document.getElementById("aiRouterBox");
 if(routerBox) routerBox.innerHTML=`<div class="meta pre-line">${esc(ansAIRouter())}</div>`;
 const usage=db.usage||{}; const names=["Groq","Gemini","NVIDIA","Cloudflare","Pollinations"];
 document.getElementById("quotaBox").innerHTML=
 `<div class="meta">Ye <b>asal ginati</b> hai — sirf asli API call par badhti hai. Nakli quota bar hata diya gaya hai (audit 13 Dec).</div>`+
 names.map(n=>{ const u=usage[n]||{calls:0,last:""};
 return `<div class="meta">${n}: ${u.calls} call${u.last?" • aakhri "+u.last.slice(0,16).replace("T"," "):" • abhi ek bhi nahi"}</div>`; }).join("");
}

/* ---------- Settings / Sync / Backup ---------- */
/* Cloud default juda hai (publishable key public client key hai, suraksha login+RLS se hai).
   Settings mein apni setting save ho toh woh chalegi, warna ye default. */
const DEFAULT_CLOUD={url:"https://liwfvgotjqzpjeuttdhg.supabase.co",anon:"sb_publishable_ebIl1aSl2UW9MBJJGbsSDg_6-u7pyXb"};
/* Cycle112: String-laundering band — url=["https://evil"] ya {} ya 123
   default ko bypass karke cloud/login wahan bhej deta tha, http wala
   url writer ki https shart todta tha. Sirf asal string + https hi
   chalega, warna default. Writer hamesha trimmed string likhta hai. */
const cloudCfg=()=>{ let s={}; try{const p=JSON.parse(localStorage.getItem("mgmtCloud"));
 if(p&&typeof p==="object"&&!Array.isArray(p)) s=p;}catch{}
 const url=typeof s.url==="string"?s.url.trim():"";
 const anon=typeof s.anon==="string"?s.anon.trim():"";
 return {url:/^https:\/\//i.test(url)?url:DEFAULT_CLOUD.url, anon:anon||DEFAULT_CLOUD.anon}; };
const SYNC_WARN="Phone-laptop ek hi data: jo device par sabse naya kaam hoga wahi dono par dikhega. "+
 "App khulte hi aur net aate hi sync khud ho jata hai. Dono taraf ek saath badlaav ho jaye toh dono ka kaam jod kar rakha jata hai (CAS rebase) aur purani copy is device par backup mein surakshit reh jati hai — kuch nahi udega.";
/* Cycle115: authCfg String-laundering band — access_token=["token"]
   "Bearer token" ban jata tha, expiresAt="9999999999999" string
   coercion se refresh hamesha rukta tha, user_id=["evil"] cloud row
   ban jata tha, {} token par "login hai" dikhta tha. Writer (saveAuth)
   hamesha plain object + string token/email/user_id + number expiresAt
   likhta hai; wahi shape chalega, baaki khaali/0. Mercury audit
   APPROVE-WITH-TWEAKS (3592 token): expiresAt upar ki hadd (2100)
   li, trim nahi (writer token trim nahi karta); null-wala sujhav
   nahi liya — saare reader pehle se null sambhalte hain
   (authCfg()||{} / authCfg()&&...), logged-out matlab null hi rahe. */
const authCfg=()=>{ try{ const p=JSON.parse(localStorage.getItem("mgmtAuth"));
 if(!p||typeof p!=="object"||Array.isArray(p)) return null;
 const s=v=>typeof v==="string"&&v.trim()?v:"";
 const exp=typeof p.expiresAt==="number"&&Number.isFinite(p.expiresAt)
  &&p.expiresAt>0&&p.expiresAt<4102444800000?p.expiresAt:0;
 return {access_token:s(p.access_token),refresh_token:s(p.refresh_token),
  expiresAt:exp,email:s(p.email),user_id:s(p.user_id)};
 }catch{return null} };
/* Cloud row id user-id based hai (pehle hardcoded "rishabh" tha).
   User id login jawab (user.id) se, na mile toh JWT ke sub se; dono
   na milein toh "" — C40 owner-only schema mein legacy row par
   likhai/padhai login wale ko milti hi nahi, isliye sync dobara
   login maangega, legacy par andha likhne nahi jayega. Legacy row
   sirf migration-read ke liye hai (purana schema live ho tab data
   user row par aa jaye; owner-only ke baad woh read khaali aayegi). */
const LEGACY_CLOUD_ROW="rishabh";
/* Cycle121: jwtSub laundering band — sub=["evil-row"] cloud row
   "evil-row" ban jata tha, sub={} par "[object Object]", sub="  "
   par khaali row, aur payload khud JSON string ho toh .sub
   String.prototype.sub function bankar row mein ghus jata tha.
   Asal Supabase sub hamesha saaf UUID string hai; wahi chalega
   (trim karke), baaki "" = legacy row wala safe raasta.
   Mercury audit APPROVE-WITH-TWEAKS (1500 token): trim liya. */
function jwtSub(tok){ try{ const part=String(tok||"").split(".")[1]||"";
  const b64=part.replace(/-/g,"+").replace(/_/g,"/");
  const json=atob(b64+"=".repeat((4-b64.length%4)%4)); /* JWT mein padding nahi hoti, atob ko chahiye */
  const p=JSON.parse(json);
  if(!p||typeof p!=="object"||Array.isArray(p)) return "";
  return typeof p.sub==="string"?p.sub.trim():""; }catch{ return ""; } }
function cloudRowId(){ const a=authCfg()||{};
 return String(a.user_id||jwtSub(a.access_token)||""); }
/* Login-expire jad (14 Dec): Supabase refresh_token EK hi baar chalta hai (rotation).
   Ek saath kai sync/refresh (login-sync + online event + manual) wahi purana
   refresh_token dobara bhej dein toh server use chori samajh kar poora session
   band kar deta hai — isiliye login baar-baar expire lagta tha. Ilaaj:
   refresh single-flight (ek samay ek hi), sync bhi single-flight, dusri tab ne
   renew kar diya ho toh wahi taaza token uthao, 401 par ek baar force-refresh
   karke retry, aur logout sirf is device ka (scope=local, warna sab device band). */
let refreshPromise=null, syncPromise=null, refreshTimer=null, lastAuthError="", forceRefresh=false;
/* Logout ke baad purana in-flight sync/refresh local data/login wapas na
   bana de — logout par generation badhta hai, purana kaam chup-chaap rukta hai. */
let sessionGen=0;
function saveAuth(d,email){ const old=authCfg()||{};
 const expAt=Number(d.expires_at)?Number(d.expires_at)*1000
  :Date.now()+((Number(d.expires_in)||3600)*1000);
 const _saved=safeSet("mgmtAuth",JSON.stringify({
  access_token:d.access_token,
  refresh_token:d.refresh_token||old.refresh_token||"",
  expiresAt:expAt,
  email:email||(d.user&&d.user.email)||old.email||"",
  user_id:(d.user&&d.user.id)||old.user_id||jwtSub(d.access_token)||"" }));
 lastAuthError=""; scheduleRefresh(); return _saved; }
function scheduleRefresh(){ try{ clearTimeout(refreshTimer); }catch{}
 const a=authCfg(); if(!a||!a.refresh_token||!a.expiresAt) return;
 const wait=Math.max(5000,Math.min(a.expiresAt-Date.now()-5*60000,2147483647));
 refreshTimer=setTimeout(()=>{ refreshAuth(); },wait); }
async function authPost(path,body){ const c=cloudCfg();
 return fetch(c.url.replace(/\/$/,"")+"/auth/v1/"+path,{method:"POST",
  headers:{apikey:c.anon,"Content-Type":"application/json"},body:JSON.stringify(body)}); }
function refreshAuth(force){ if(refreshPromise) return refreshPromise;
 refreshPromise=(async()=>{ const a=authCfg(); if(!a||!a.refresh_token) return null;
  const myRefresh=a.refresh_token;
  const stillMine=()=>{ const cur=authCfg(); return !!cur&&cur.refresh_token===myRefresh; };
  /* Dusri tab/window ne renew kar diya ho toh purana refresh_token mat bhejo */
  if(!force&&!forceRefresh&&a.expiresAt&&a.expiresAt>Date.now()+60000) return a.access_token;
  try{ const r=await authPost("token?grant_type=refresh_token",{refresh_token:a.refresh_token});
   if(!r.ok){ if(r.status===400||r.status===401){
     /* Refresh token asal mein mar gaya — purana login saaf karo, saaf bolo.
        Logout/naya login beech mein ho gaya ho toh uska login mat chhuo. */
     if(!stillMine()) return null;
     try{ localStorage.removeItem("mgmtAuth"); }catch{}
     lastAuthError="expired"; renderCloud();
    } else lastAuthError="server";
    return null; }
   const d=await r.json().catch(()=>({}));
   if(!d.access_token){ lastAuthError="server"; return null; }
   if(!stillMine()) return null; /* logout ho chuka — login wapas mat banao */
   saveAuth(d,a.email); renderCloud(); return d.access_token;
  }catch{ lastAuthError="net"; return null; }
 })().finally(()=>{ refreshPromise=null; });
 return refreshPromise; }
/* Sync ke liye taaza token: expire hone wala ho toh refresh_token se renew.
   force=true matlab server ne 401 diya, expiry jo bhi likhi ho renew karo. */
async function ensureToken(force){ const a=authCfg(); if(!a||!a.access_token) return null;
 if(!force&&a.expiresAt&&a.expiresAt>Date.now()+60000) return a.access_token;
 if(force){ const b=authCfg();
  /* Force ke beech dusri tab ne naya token de diya ho toh wahi chalao */
  if(b&&b.access_token!==a.access_token&&b.expiresAt>Date.now()+60000) return b.access_token;
  /* LOW-13: stored expiresAt:0 kabhi nahi likhte — refresh fail ho toh purana
     auth barkarar; force sirf flag/parameter se */
  forceRefresh=true;
  try{ return (await refreshAuth(true))||null; } finally{ forceRefresh=false; } }
 return (await refreshAuth())||null; }
scheduleRefresh();
try{ addEventListener("storage",e=>{ if(e.key==="mgmtAuth"){ scheduleRefresh(); renderCloud(); } });
 document.addEventListener("visibilitychange",()=>{ if(!document.hidden) scheduleRefresh(); });
}catch{}
function renderCloud(){ const c=cloudCfg(), a=authCfg();
 document.getElementById("cloudState").textContent=`Cloud juda hai: ${c.url}. `+SYNC_WARN;
 const ls=document.getElementById("loginState");
 if(ls) ls.textContent=(a&&a.access_token)
  ?`Login hai${a.email?" ("+a.email+")":""}${a.expiresAt&&a.expiresAt<=Date.now()?" — token renew hoga, dobara login ki zaroorat nahi":""} — Sync dabane par phone-laptop ek hi data dekhenge.`
  :(lastAuthError==="expired"
   ?"Login expire ho gaya hai — upar email+password se dobara Cloud login karo, data device par surakshit hai."
   :"Login nahi hai — upar email+password se Cloud login karo, tabhi sync chalega.");
 const lo=document.getElementById("cloudLogoutBtn"); if(lo) lo.hidden=!(a&&a.access_token); }
function renderAIKeys(){ const el=document.getElementById("aiKeyState");
 if(el) el.textContent="AI key browser mein nahi hai — GitHub Secrets mein hai, raat ko cron chalega. "+
 ((db.nightlyPrompts||[]).length?`Nightly pack import hai: ${db.nightlyPrompts.length} prompt.`:"Nightly pack abhi import nahi hua."); }
document.getElementById("nightlyPackFile").addEventListener("change",async e=>{
 const f=e.target.files[0]; if(!f)return;
 try{ const pack=JSON.parse(await f.text());
 db.nightlyPrompts=pack.prompts||[]; db.nightlyReplyDrafts=pack.replyDrafts||[];
 if(pack.analytics&&typeof pack.analytics==="object"&&!Array.isArray(pack.analytics)) db.nightlyAnalytics=pack.analytics;
 if(pack.winnerFlop&&typeof pack.winnerFlop==="object"&&!Array.isArray(pack.winnerFlop)) db.nightlyWinnerFlop=pack.winnerFlop;
 if(pack.posting&&typeof pack.posting==="object"&&!Array.isArray(pack.posting)) db.nightlyPosting=pack.posting;
 if(pack.analyticsLearning&&typeof pack.analyticsLearning==="object"&&!Array.isArray(pack.analyticsLearning)&&typeof pack.analyticsLearning.enabled==="boolean") db.nightlyAnalyticsLearning=pack.analyticsLearning;
 if(pack.researchBriefs&&typeof pack.researchBriefs==="object"&&!Array.isArray(pack.researchBriefs)&&Object.keys(pack.researchBriefs).every(k=>["snap","ramtech","editing"].includes(k)&&pack.researchBriefs[k]&&typeof pack.researchBriefs[k]==="object"&&!Array.isArray(pack.researchBriefs[k]))) db.nightlyResearchBriefs=pack.researchBriefs;
 if(pack.competitorsSummary&&typeof pack.competitorsSummary==="object"&&!Array.isArray(pack.competitorsSummary)) db.nightlyCompetitorsSummary=pack.competitorsSummary;
 if(pack.weeklyQueueSummary&&typeof pack.weeklyQueueSummary==="object"&&!Array.isArray(pack.weeklyQueueSummary)) db.nightlyWeeklyQueueSummary=pack.weeklyQueueSummary;
 if(pack.built) db.nightlyPackBuilt=pack.built;
 const aiHit=applyNightlyAIAnswers(pack);
 if(pack.usage){ db.usage=db.usage||{}; for(const [n,u] of Object.entries(pack.usage)){ const cur=db.usage[n]||{calls:0,last:""}; cur.calls=(cur.calls||0)+(u.calls||0); if(u.last&&u.last>cur.last)cur.last=u.last; db.usage[n]=cur; } }
 let nightlyAdded=0,nightlyBlocked=0; const blockedWhy=[];
 for(const pr of db.nightlyPrompts) if(CHANNELS[pr.channel]&&!db.posts.some(x=>x.title===(pr.topic||"Nightly idea")+" | "+CHANNELS[pr.channel].name)){
  const item={channel:pr.channel,platform:"",title:(pr.topic||"Nightly idea")+" | "+CHANNELS[pr.channel].name,
  script:pr.script||pr.prompt||"",description:pr.description||"",caption:pr.caption||"",
  source:"Nightly cron ("+(pr.source||"local")+")",rights:"green",status:"IDEA",
  analysisNote:pr.analytics_note||"",
  media_url:pr.media_url||"",video_url:pr.video_url||"",audio_url:pr.audio_url||"",thumbnail_url:pr.thumbnail_url||""};
  if(addPipelineItem(item,{toast:false})) nightlyAdded++;
  else { nightlyBlocked++; const w=formatViolation(pr.channel,item); if(w&&!blockedWhy.includes(w)) blockedWhy.push(w); } }
 save(); renderAll();
 toast("Nightly pack import ho gaya — "+nightlyAdded+" idea pipeline mein"
  +(nightlyBlocked?", "+nightlyBlocked+" format guard ne roke ("+blockedWhy.join("; ")+")":"")
  +(aiHit?", "+aiHit+" AI jawab aa gaya — Chotu se puchho":"")); }
 catch{ toast("Nightly pack file sahi nahi hai"); } });
document.getElementById("metricsFile").addEventListener("change",e=>{ if(e.target.files[0]) importMetrics(e.target.files[0]); });
withSubmitGuard("cloudForm",e=>{ e.preventDefault(); const f=new FormData(e.target);
 const url=String(f.get("url")||"").trim(), anon=String(f.get("anon")||"").trim();
 if(url&&!/^https:\/\//.test(url)){ toast("Supabase URL https se shuru hona chahiye"); return; }
 try{ const payload=JSON.parse(atob(anon.split(".")[1]||"")); if(payload.role==="service_role"){ toast("RUKO — ye service_role key hai, ye kabhi mat daalo. Sirf anon key chalegi"); return; } }catch{}
 localStorage.setItem("mgmtCloud",JSON.stringify({url,anon}));
 renderCloud(); toast("Cloud setting save ho gayi"); });
withSubmitGuard("cloudLoginForm",async e=>{ e.preventDefault();
 const f=new FormData(e.target);
 const email=String(f.get("email")||"").trim(), password=String(f.get("password")||"");
 if(!email||!password){ toast("Email aur password dono bharo"); return; }
 toast("Cloud login ho raha hai…");
 try{ const r=await authPost("token?grant_type=password",{email,password});
  const d=await r.json().catch(()=>({}));
  if(!r.ok||!d.access_token){ toast("Login nahi hua ("+r.status+") — email/password jaanch lo, data device par surakshit hai"); return; }
  saveAuth(d,email); e.target.reset(); renderCloud();
  toast("Cloud login ho gaya — ab sync pakka chalega"); syncNow();
 }catch{ toast("Net nahi hai — login baad mein hoga, kaam offline jaari hai"); } });
document.getElementById("cloudLogoutBtn").addEventListener("click",async()=>{
 if(!confirm("Logout karne par is device ka local cached data aur app cache saaf ho jayega.\nJo kaam cloud par sync nahi hua hai woh ud sakta hai — pehle Sync/Backup pakka kar lo.\nPhir bhi logout karein?"))return;
 sessionGen++; /* in-flight sync/refresh ab local data wapas nahi banayega */
 try{ clearTimeout(refreshTimer); }catch{}
 const a=authCfg(), c=cloudCfg();
 try{ if(a&&a.access_token) await fetch(c.url.replace(/\/$/,"")+"/auth/v1/logout?scope=local",{method:"POST",
  headers:{apikey:c.anon,Authorization:"Bearer "+a.access_token}}); }catch{}
 /* Local cached data saaf — cloud setting (URL/anon) aur feature setting rehti hai,
    asal channel data/queue/backup-copy is device se hat jata hai. */
 for(const k of ["mgmtAuth","mgmtAppV1","mgmtSyncBaseline","mgmtSyncBase","mgmtSyncBackup","mgmtSyncBackup2","mgmtSyncBackup3","mgmtSyncBackupRing","mgmtCorruptBackup","mgmtPreImportBackup","mgmtSyncState",
   "mgmtScheduleUndo","mgmtWorkQueue","mgmtAIQueue","mgmtHealthSnapshot","mgmtLastBackup","mgmtAIKeys"])
  try{ localStorage.removeItem(k); }catch{}
 try{ if(window.caches&&caches.keys){ const ks=await caches.keys();
  await Promise.all(ks.map(k=>caches.delete(k))); } }catch{}
 db=seed(); /* purana data screen par bhi nahi rahega; save nahi karte, warna cache phir ban jayega */
 /* Chotu chat + form mein bacha purana data bhi screen se saaf */
 try{ const cm=document.getElementById("chatMsgs"); if(cm) cm.innerHTML="";
  const ci=document.getElementById("chatInput"); if(ci) ci.value="";
  const lf=document.getElementById("cloudLoginForm"); if(lf&&lf.reset) lf.reset();
  chatWelcomed=false; }catch{}
 try{ renderAll(); }catch{ renderCloud(); }
 toast("Logout ho gaya — is device ka local data aur app cache saaf hai. Dobara login par cloud se data wapas aayega"); });

/* ---------- App-side CAS (15 Dec 2026, Defect 6 bachi kami) ----------
   Pehle app blind upsert (merge-duplicates POST) karta tha: GET ke baad
   nightly cloud par kuch likh de toh app use kuchal deta tha. Ab nightly
   wala hi sachcha CAS hai, bina schema migration ke: PATCH
   app_state?id=eq.<row>&updated_at=eq.<padha-token> Postgres mein ek
   atomic UPDATE ... WHERE hai. Zero row = doosra writer; tab pinned row
   dobara padh kar three-way rebase (base = pichhle sync ka snapshot,
   local = is device ka db, fresh = cloud ka taaza data) aur bounded
   retry. Andha overwrite kabhi nahi. RLS own-row update deta hai,
   isliye user-id row par ye chalta hai; legacy row par likhna pehle
   bhi band tha. */
const casClone=v=>v===undefined?undefined:JSON.parse(JSON.stringify(v));
function casEq(a,b){ if(a===b) return true;
 if(!a||!b||typeof a!=="object"||typeof b!=="object") return false;
 if(Array.isArray(a)!==Array.isArray(b)) return false;
 const ka=Object.keys(a),kb=Object.keys(b); if(ka.length!==kb.length) return false;
 return ka.every(k=>Object.prototype.hasOwnProperty.call(b,k)&&casEq(a[k],b[k])); }
const casIsIdList=v=>Array.isArray(v)&&v.every(i=>i&&typeof i==="object"&&i.id!==undefined&&i.id!==null);
/* Nightly ke likhe field: takkar par cloud (fresh) jeete, warna
   generation ka haal purana pad jayega. Baaki field owner ke hain:
   is device ka badlaav jeete. Dono haal mein note banta hai aur
   purani local copy backup mein jaati hai — chup-chaap kuch nahi udta. */
const CAS_NIGHTLY_FIELDS=new Set(["generation_status","generation_lifecycle",
 "generation_note","generation_error","generation_artifact","generated_at",
 "started_at","finished_at","route","media_url","media_bucket","media_path",
 "media_expires_at","video_url","audio_url","thumbnail_url","posted_url"]);
function casMergeUsage(base,local,fresh){
 const plain=v=>(v&&typeof v==="object"&&!Array.isArray(v))?v:{};
 const b=plain(base),l=plain(local),out=_cleanUsage(casClone(plain(fresh)));
 for(const [name,info] of Object.entries(l)){
  if(name==="__proto__"||name==="constructor"||name==="prototype")continue;
  if(!info||typeof info!=="object"||Array.isArray(info))continue;
  const bi=plain(b[name]),cur=out[name]||{};
  const delta=_cleanUsageCalls(info.calls)-_cleanUsageCalls(bi.calls);
  const cl=_cleanUpdatedAt(cur.last),il=_cleanUpdatedAt(info.last);
  out[name]={...cur,calls:Math.max(0,_cleanUsageCalls(cur.calls)+delta),
   last:cl>il?cl:il}; }
 return out; }
/* Cycle123: id String() laundering band — fresh id=["p1"] asal
   local p1 mein merge hokar nightly field ghusa deta tha, id=123
   "123" se, do object id "[object Object]" se takrate the (Python
   _merge_id_list mein 123/"123", True/"True"). Asal id hamesha
   non-empty string (uid/cleanId). Malformed id = no-id item:
   jaisa hai waisa bacha, na merge, na kisi ko dabaye, na dabe;
   delete bhi sirf asal string id par (malformed delete no-op).
   casIsIdList gate waisa hi — ek malformed id par poori list
   whole-key local-wins par nahi girti. Mercury APPROVE-WITH-TWEAKS. */
const casValidIdItem=i=>!!i&&typeof i==="object"&&!Array.isArray(i)&&typeof i.id==="string"&&i.id!=="";
function casMergeIdList(base,local,fresh,notes,key){
 const idx=items=>{ const m=new Map();
  for(const i of items||[]) if(casValidIdItem(i)) m.set(i.id,i);
  return m; };
 const baseBy=idx(base),localBy=idx(local),freshBy=idx(fresh),result=[];
 for(const item of fresh||[]){
  if(!casValidIdItem(item)){ result.push(casClone(item)); continue; }
  const iid=item.id;
  if(!localBy.has(iid)){
   if(baseBy.has(iid)&&casEq(item,baseBy.get(iid))) continue; /* local ne hataya, fresh ne chhua nahi */
   if(baseBy.has(iid)) notes.push(key+"["+iid+"] delete-vs-edit: cloud rakha");
   result.push(casClone(item)); continue; }
  const b=baseBy.get(iid)||{},loc=localBy.get(iid),fre=item,merged={};
  for(const field of new Set([...Object.keys(b),...Object.keys(loc),...Object.keys(fre)])){
   if(casEq(loc[field],b[field])){ if(field in fre) merged[field]=casClone(fre[field]); }
   else if(casEq(fre[field],b[field])||casEq(loc[field],fre[field])){
    if(field in loc) merged[field]=casClone(loc[field]); }
   else if(CAS_NIGHTLY_FIELDS.has(field)||field.startsWith("nightly")){
    if(field in fre) merged[field]=casClone(fre[field]);
    notes.push(key+"["+iid+"]."+field+" takkar: cloud (nightly) rakha"); }
   else { if(field in loc) merged[field]=casClone(loc[field]);
    notes.push(key+"["+iid+"]."+field+" takkar: is device ka rakha"); } }
  result.push(merged); }
 for(const item of local||[]){
  if(!casValidIdItem(item)){
   if(!(base||[]).some(x=>casEq(x,item))) result.push(casClone(item)); continue; }
  const iid=item.id;
  if(freshBy.has(iid)) continue;
  if(baseBy.has(iid)&&casEq(item,baseBy.get(iid))) continue; /* cloud ne hataya, local ne chhua nahi */
  if(baseBy.has(iid)) notes.push(key+"["+iid+"] delete-vs-edit: is device ka rakha");
  result.push(casClone(item)); }
 return result; }
const LEDGER_RANK={blocked:0,failed:1,attempting:2,outcome_unknown:3,posted:4};
/* Cycle122: mergePostingLedger laundering band — post_id=["p1"] +
   status=["posted"] asal posted entry bankar asal failed ko hara
   deta tha, post_id=123 chal jata tha, status="toString"/
   "constructor" prototype se `in` pass karke entry ban jata tha,
   posted_url=["https://x"] tie-break jeet jata tha. Python backend
   (merge_posting_ledger) pehle se sakht hai; JS usi ka aaina:
   post_id sirf non-empty string (trim), status LEDGER_RANK ki apni
   property, nakli posted_url "" (entry bachi — duplicate guard
   kamzor nahi), missing/khaali url jaisa hai waisa. Mercury audit
   APPROVE-WITH-TWEAKS (692 token): hasOwnProperty .call se. */
function mergePostingLedger(...lists){ const m=new Map();
 for(const list of lists) for(const e of Array.isArray(list)?list:[]){
  if(!e||typeof e!=="object"||Array.isArray(e))continue;
  if(typeof e.post_id!=="string"||!e.post_id.trim())continue;
  if(!["youtube","instagram"].includes(e.platform))continue;
  if(typeof e.status!=="string"||!Object.prototype.hasOwnProperty.call(LEDGER_RANK,e.status))continue;
  const entry={...e,post_id:e.post_id.trim()};
  const url=entry.posted_url;
  if(url!==undefined&&url!==null&&!(typeof url==="string"&&!url.trim()))
   entry.posted_url=(typeof url==="string"&&/^https:\/\//i.test(url.trim()))?url.trim():"";
  const k=entry.post_id+"\0"+entry.platform, cur=m.get(k);
  if(!cur||LEDGER_RANK[entry.status]>LEDGER_RANK[cur.status]||
     (LEDGER_RANK[entry.status]===LEDGER_RANK[cur.status]&&!cur.posted_url&&entry.posted_url))m.set(k,entry); }
 return [...m.values()]; }
function casRebase(base,local,fresh,notes){
 const b0=base&&typeof base==="object"?base:{};
 const l0=local&&typeof local==="object"?local:{};
 const f0=fresh&&typeof fresh==="object"?fresh:{};
 const result={};
 for(const key of new Set([...Object.keys(b0),...Object.keys(l0),...Object.keys(f0)])){
  if(key==="generation_jobs"||key==="generationQueue") continue; /* neeche ek saath */
  if(key==="postingLedger"||key==="publishLedger") continue; /* neeche union-merge */
  if(key==="photoPostSeenHashes") continue; /* neeche union-merge */
  const b=b0[key],loc=l0[key],fre=f0[key];
  if(key==="postingFinalOk"){
   /* Owner wala hamesha: is device par toggle badla ho toh wahi,
      warna cloud wala (dusre device ka owner toggle / nightly ne
      barkarar rakha hua) — nightly ise kabhi kholta nahi. */
   if(!casEq(loc,b)){ if(key in l0) result[key]=casClone(loc); }
   else if(key in f0) result[key]=casClone(fre);
   continue; }
  if(key==="updatedAt"){ const cl=_cleanUpdatedAt(loc),cf=_cleanUpdatedAt(fre);
   result[key]=cl>cf?cl:cf; continue; }
  if(casEq(loc,b)){ if(key in f0) result[key]=casClone(fre); continue; }
  if(casEq(fre,b)||casEq(loc,fre)){ if(key in l0) result[key]=casClone(loc); continue; }
  /* dono taraf badla, alag-alag */
  if(key==="usage") result[key]=casMergeUsage(b,loc,fre);
  else if(casIsIdList(b||[])&&casIsIdList(loc||[])&&casIsIdList(fre||[]))
   result[key]=casMergeIdList(b,loc,fre,notes,key);
  else if(key.startsWith("nightly")){
   if(key in f0) result[key]=casClone(fre);
   notes.push(key+" takkar: cloud (nightly) rakha"); }
  else { if(key in l0) result[key]=casClone(loc);
   notes.push(key+" takkar: is device ka rakha"); } }
 /* Canonical naam generation_jobs hai — purani generationQueue usi
    mein fold, id dedupe, queue alag se nahi rehti (nightly wala hi
    niyam). Teeno taraf ke jobs+queue ek hi id-list merge mein jayein,
    warna ek taraf ki queue ud sakti hai. */
 const jobSide=s=>{ const seen=new Set(),out=[];
  for(const c of ["generation_jobs","generationQueue"])
   for(const j of Array.isArray(s[c])?s[c]:[]){
    if(!j||typeof j!=="object"||j.id===undefined) continue;
    /* Cycle123: dedupe sirf asal string id par — malformed id wala
       job bacha rahe par asal job ko block na kare. */
    if(casValidIdItem(j)){ if(seen.has(j.id)) continue; seen.add(j.id); }
    out.push(j); }
  return out; };
 if(["generation_jobs","generationQueue"].some(k=>k in b0||k in l0||k in f0))
  result.generation_jobs=casMergeIdList(jobSide(b0),jobSide(l0),jobSide(f0),notes,"generation_jobs");
 if(["postingLedger","publishLedger"].some(k=>k in b0||k in l0||k in f0)){
  const legacy=[b0,l0,f0].reduce((n,src)=>n+(src.publishLedger&&typeof src.publishLedger==="object"?Object.keys(src.publishLedger).length:0),0);
  if(legacy) notes.push("publishLedger legacy "+legacy+" key — entry nahi bani, postingLedger hi sach");
  result.postingLedger=mergePostingLedger(b0.postingLedger,l0.postingLedger,f0.postingLedger); }
 /* Photo-post hashes union: kisi taraf ka hash CAS takkar mein khoye
    nahi, warna wahi photo dobara novelty pass kar jayegi. Teeno
    taraf absent ho toh key judti hi nahi. */
 if(["photoPostSeenHashes"].some(k=>k in b0||k in l0||k in f0)){
  const seen=new Set(),out=[];
  for(const side of [b0,l0,f0]){
   for(const h of Array.isArray(side.photoPostSeenHashes)?side.photoPostSeenHashes:[]){
    if(typeof h==="string"&&/^[0-9a-f]{64}$/.test(h)&&!seen.has(h)){
     seen.add(h); out.push(h); } } }
  result.photoPostSeenHashes=out.slice(-1000); }
 return result; }
/* Naya token padhe token se sakht aage: ek hi millisecond ki do
   likhaiyon ka token takraye nahi, warna CAS filter purani row par
   bhi match kar jata. Nightly microsecond token likhta hai, ye
   millisecond token usse alag hi rahega. */
function casNextToken(prev){ const p=Date.parse(prev||"");
 const ms=Math.max(Date.now(),Number.isNaN(p)?0:p+1);
 return new Date(ms).toISOString(); }
/* Sync 400 ki jad (16 Dec 2026): Postgres jsonb \u0000 aur akela
   (lone) surrogate dono reject karta hai — PostgREST 400 deta hai aur
   har sync wahi atakta hai, queue backend tak jaati hi nahi. Dono
   asal data mein ghus sakte hain: (1) malformed-field sentinel
   ("\ufeff\0malformed-...") migrate se db mein baith jata hai aur
   khud ko har boot par dobara bana leta hai; (2) emoji wala title/
   script slice() se kat-te waqt surrogate jodi toot jati hai.
   Ilaaj sirf wire par hai: bhejne se pehle \0 aur akela surrogate
   U+FFFD se badlo, sahi emoji jodi jaisi hai waisi. Local db ka
   sentinel barkarar rehta hai (approval fail-closed waisa hi), aur
   cloud copy ka � wala malformed field bhi asal approval se kabhi
   nahi milega — pull par migrate use phir sentinel bana dega. */
const _cleanSyncStr=s=>{ let out="";
 for(let i=0;i<s.length;i++){ const c=s.charCodeAt(i);
  if(c===0){ out+="\ufffd"; continue; }
  if(c>=0xD800&&c<=0xDBFF){ const n=s.charCodeAt(i+1);
   if(n>=0xDC00&&n<=0xDFFF){ out+=s[i]+s[i+1]; i++; }
   else out+="\ufffd";
   continue; }
  if(c>=0xDC00&&c<=0xDFFF){ out+="\ufffd"; continue; }
  out+=s[i]; }
 return out; };
function sanitizeSyncPayload(v){
 if(typeof v==="string")return _cleanSyncStr(v);
 if(Array.isArray(v))return v.map(sanitizeSyncPayload);
 if(v&&typeof v==="object"){ const out={};
  for(const [k,val] of Object.entries(v)) out[_cleanSyncStr(k)]=sanitizeSyncPayload(val);
  return out; }
 return v; }
/* 400/4xx par server ka asal jawab chhupao mat — PostgREST body
   ({code,message,details,hint}) toast + sync-state + console mein
   dikhe, warna jad kabhi dikhti hi nahi. Body na mile toh "". */
async function syncErrorDetail(res){
 try{ if(!res||typeof res.text!=="function")return "";
  const raw=await res.text(); if(!raw)return "";
  let msg=raw;
  try{ const j=JSON.parse(raw);
   msg=[j.code,j.message,j.details,j.hint].filter(x=>typeof x==="string"&&x).join(" — ")||raw;
  }catch{}
  msg=String(msg).replace(/\s+/g," ").trim().slice(0,240);
  if(msg)console.error("[sync] server "+res.status+": "+msg);
  return msg;
 }catch{ return ""; } }
/* Cycle120: mgmtSyncBaseline/mgmtSyncBase raw parse hote the —
   data=[] (array bhi object hai) baseValid=true de deta tha, cloud
   adopt ruk kar khaali base se rebase hota, cloud edits dab jate;
   token=123 bhi chal jata tha. Writer hamesha {local,cloud} ISO/""
   aur {rowId,token string,data plain object} likhta hai. Mercury
   audit APPROVE (1205 token): kharaab record null = maujooda safe
   raasta (baseline null -> dono badle; base null -> latest-wins +
   backup), asal record nahi girta. */
function loadSyncBaseline(){
 try{ const b=JSON.parse(localStorage.getItem("mgmtSyncBaseline"));
  if(!b||typeof b!=="object"||Array.isArray(b))return null;
  if(typeof b.local!=="string"||typeof b.cloud!=="string")return null;
  const local=_cleanUpdatedAt(b.local),cloud=_cleanUpdatedAt(b.cloud);
  if((b.local&&!local)||(b.cloud&&!cloud))return null;
  return {local,cloud};
 }catch{ return null; } }
function loadSyncBase(){
 try{ const s=JSON.parse(localStorage.getItem("mgmtSyncBase"));
  if(!s||typeof s!=="object"||Array.isArray(s))return null;
  if(typeof s.rowId!=="string"||!s.rowId)return null;
  if(typeof s.token!=="string")return null;
  if(!s.data||typeof s.data!=="object"||Array.isArray(s.data))return null;
  return {rowId:s.rowId,token:s.token,data:s.data};
 }catch{ return null; } }
function syncNow(){ if(syncPromise) return syncPromise;
 try{ window.__syncing=true; window.__lastSyncTry=Date.now(); renderSyncPill();
  if(window.__chotuBuddy) window.__chotuBuddy.set("laptop",0); }catch{}
 syncPromise=syncOnce().finally(()=>{ syncPromise=null;
  try{ window.__syncing=false; renderSyncPill(); }catch{} }); return syncPromise; }
async function syncOnce(){
 const gen=sessionGen;
 const c=cloudCfg();
 let token=await ensureToken();
 if(gen!==sessionGen) return; /* beech mein logout — kuch wapas mat banao */
 if(!token){ setSyncState(false,lastAuthError==="expired"?"login expire":"login nahi hai");
  toast(lastAuthError==="expired"
   ?"Login expire ho gaya hai — Settings mein dobara Cloud login karo, data device par surakshit hai, kuch nahi uda"
   :lastAuthError==="net"||lastAuthError==="server"
   ?"Login renew nahi ho paya (net/server) — thodi der mein Sync dobara dabao, dobara login ki zaroorat nahi. Data device par surakshit hai"
   :"Pehle Settings mein Cloud login karo — bina login sync nahi hoga, data device par surakshit hai, kuch nahi uda"); return; }
 const base=c.url.replace(/\/$/,"")+"/rest/v1/app_state";
 let head={apikey:c.anon,Authorization:"Bearer "+token,"Content-Type":"application/json"};
 /* 401 aaye toh ek baar force-refresh karke wahi request dobara — expire par atko mat */
 const restFetch=async(url,opts)=>{ opts=opts||{};
  let r=await fetch(url,{...opts,headers:{...head,...(opts.headers||{})}});
  if(r.status===401){ const t2=await ensureToken(true);
   if(t2){ token=t2; head={...head,Authorization:"Bearer "+t2};
    r=await fetch(url,{...opts,headers:{...head,...(opts.headers||{})}}); } }
  return r; };
 const baseline=loadSyncBaseline();
 const setBaseline=(local,cloud)=>safeSetSilent("mgmtSyncBaseline",JSON.stringify({local:local||"",cloud:cloud||""}));
 /* Pichhle sync ka cloud snapshot = three-way rebase ka base. Storage
    bhara ho toh purana base rehta hai — purana ancestor bhi sahi merge
    deta hai, sirf zyada field takraav mein aate hain. */
 const baseSnap=loadSyncBase();
 const setBaseSnap=(rowId,token,data)=>safeSetSilent("mgmtSyncBase",
  JSON.stringify({rowId,token:token||"",data}));
 const backupLocal=side=>rotateBackup(side,db);
 try{
 const rowId=cloudRowId();
 if(!rowId){ setSyncState(false,"user-id nahi mila");
  toast("Cloud login mein user-id nahi mila — Settings mein dobara Cloud login karo, data device par surakshit hai, kuch nahi uda"); return; }
 const got=await restFetch(base+"?id=eq."+encodeURIComponent(rowId)+"&select=data,updated_at",{});
 if(!got.ok){ const detail=await syncErrorDetail(got);
  setSyncState(false,"sync fail "+got.status+(detail?" — "+detail:""));
  toast((got.status===401
   ?"Sync fail (401) — login expire ho gaya hai, Settings mein dobara Cloud login karo. Data device par surakshit hai, kuch nahi uda"
   :got.status===403
   ?"Sync server ne roka (403) — login theek hai, permission jaancho. Data device par surakshit hai, kuch nahi uda"
   :"Sync fail ("+got.status+") — server taraf dikkat hai, thodi der mein dobara try karo. Data device par surakshit hai, kuch nahi uda")
   +(detail?" Server bola: "+detail:"")); return; }
 let rows=await got.json().catch(()=>null);
 if(gen!==sessionGen) return;
 if(!Array.isArray(rows)){ setSyncState(false,"sync fail — server jawab kharab");
  toast("Sync fail — server ka jawab samajh nahi aaya, likhai roki gayi. Data device par surakshit hai, kuch nahi uda"); return; }
 /* User-id row pin karo: CAS likhai isi row par, isi token ke saath
    hogi. Row khaali ho tab bhi token wahi hai jo PATCH filter mein
    jayega. Token bina row mile toh likhai roko — andha overwrite nahi. */
 const userRow=rows.length?rows[0]:null;
 if(userRow&&typeof userRow.updated_at!=="string"){ setSyncState(false,"sync fail — row token nahi");
  toast("Sync fail — cloud row ka token nahi mila, likhai roki gayi. Data device par surakshit hai, kuch nahi uda"); return; }
 /* Migration: user-id wali row khaali ho aur purani "rishabh" row mein data ho
    toh wahi data padho; neeche push user-id row par hoga, purani row backup
    ki tarah chhui nahi jayegi — sync tootta nahi, data bhi nahi udta. */
 let fromLegacy=false;
 const rowKhaali=r=>!r||!r.data||typeof r.data!=="object"||!Object.keys(r.data).length;
 if((!rows.length||rowKhaali(rows[0]))&&rowId!==LEGACY_CLOUD_ROW){
  try{ const legacy=await restFetch(base+"?id=eq."+encodeURIComponent(LEGACY_CLOUD_ROW)+"&select=data,updated_at",{});
   if(legacy.ok){ const lr=await legacy.json().catch(()=>null);
    if(Array.isArray(lr)&&lr.length&&!rowKhaali(lr[0])){ rows=lr; fromLegacy=true; } } }catch{} }
 if(gen!==sessionGen) return;
 const cloudData=rows.length&&!rowKhaali(rows[0])?rows[0].data:null;
 const cloudAt=_cleanUpdatedAt(cloudData&&cloudData.updatedAt);
 let localAt=_cleanUpdatedAt(db.updatedAt);
 /* Cloud data hai par updatedAt nahi aur local bhi khaali/seed hai toh
    cloud hi asal hai — seed push karke use dabana nahi hai. */
 const cloudBinaSamay=!!cloudData&&!cloudAt&&!localAt;
 const localChanged=!baseline||baseline.local!==localAt;
 const cloudChanged=!baseline||baseline.cloud!==cloudAt;
 const baseValid=!!(baseSnap&&baseSnap.rowId===rowId&&baseSnap.data&&typeof baseSnap.data==="object");
 const bothChanged=!!(cloudData&&localChanged&&cloudChanged&&cloudAt!==localAt);
 if(cloudData&&(cloudAt>localAt||cloudBinaSamay||
    (!localChanged&&cloudChanged&&cloudAt>=localAt&&!fromLegacy))){
  if(bothChanged&&!baseValid){
   /* Base snapshot nahi hai (pehla CAS sync) — purana latest-wins,
      haari copy backup mein. Base bante hi aage se rebase hoga. */
   rotateBackup("is device ki purani copy",db);
   db=migrate(cloudData); safeSet("mgmtAppV1",JSON.stringify(db)); renderAll();
   if(!fromLegacy){ setBaseline(db.updatedAt,cloudAt);
    setBaseSnap(rowId,userRow.updated_at,cloudData);
    setSyncState(true,"cloud se naya data"); toast("Latest kaam aa gaya — phone-laptop ek hi data hai"); return; }
   localAt=db.updatedAt||cloudAt;
  } else if(!bothChanged){
   db=migrate(cloudData); safeSet("mgmtAppV1",JSON.stringify(db)); renderAll();
   if(!fromLegacy){ setBaseline(db.updatedAt,cloudAt);
    setBaseSnap(rowId,userRow.updated_at,cloudData);
    setSyncState(true,"cloud se naya data"); toast("Latest kaam aa gaya — phone-laptop ek hi data hai"); return; }
   /* Legacy se aaya data isi sync mein user-id row par bhi likho —
      warna user row banti hi nahi aur backend ko legacy par hi
      rehna padta. Neeche wala CAS push wahi karega. */
   localAt=db.updatedAt||cloudAt;
  }
  /* bothChanged + baseValid: cloud adopt karke local kaam nahi
     dabana — neeche rebase karke dono jod kar push hoga. */
 }
 if(gen!==sessionGen) return;
 /* Push data tay karo. Base snapshot ho aur cloud usse aage badha ho
    toh three-way rebase; warna local db, par cloud ke woh key jo app
    nahi jaanta (nightly ke naye key) neeche bache rahein — migrate ki
    whitelist se woh udte the, ab nahi. */
 const notes=[]; let pushData;
 if(cloudData&&!fromLegacy&&baseValid&&baseSnap.token!==userRow.updated_at){
  if(bothChanged) backupLocal("takraav se pehle is device ki copy");
  pushData=casRebase(baseSnap.data,db,cloudData,notes);
 } else if(cloudData){
  pushData=casRebase({...casClone(cloudData),...casClone(db)},
   {...casClone(cloudData),...casClone(db)},
   {...casClone(cloudData),...casClone(db)},notes);
 } else pushData=casClone(db);
 const mergedBadla=!casEq(pushData,db);
 pushData.updatedAt=(mergedBadla||cloudAt>localAt)
  ?casNextToken(localAt>cloudAt?localAt:cloudAt)
  :(localAt||new Date().toISOString());
 const localAtStart=db.updatedAt||"";
 /* Sachcha CAS loop: row ho toh PATCH token filter ke saath, row na
    ho toh insert-if-absent. Zero row = doosra writer (nightly/dusra
    device) beech mein likh gaya — pinned row dobara padho, rebase
    karo, zyada se zyada 3 retry. Persistent takraav par likhai
    rukti hai, andha overwrite kabhi nahi. */
 let token=userRow?userRow.updated_at:null, exists=!!userRow;
 let baseData=cloudData&&!fromLegacy?cloudData:(baseValid?baseSnap.data:null);
 let retries=0,failStatus=0,failDetail="",conflict=false,pushedToken=null,malformed=false;
 while(true){
  pushedToken=casNextToken(token);
  /* Wire payload sanitize har koshish par — rebase ke baad fresh
     cloud data se bhi \0/akela surrogate wapas aa sakta hai. */
  const wireData=sanitizeSyncPayload(pushData);
  const res=exists
   ?await restFetch(base+"?id=eq."+encodeURIComponent(rowId)+
     "&updated_at=eq."+encodeURIComponent(token),
     {method:"PATCH",headers:{Prefer:"return=representation"},
      body:JSON.stringify({data:wireData,updated_at:pushedToken})})
   :await restFetch(base,{method:"POST",
     headers:{Prefer:"resolution=ignore-duplicates,return=representation"},
     body:JSON.stringify({id:rowId,data:wireData,updated_at:pushedToken})});
  if(gen!==sessionGen) return; /* logout ke baad baseline/toast wapas nahi */
  if(!res.ok){ failStatus=res.status; failDetail=await syncErrorDetail(res); break; }
  const wrote=await res.json().catch(()=>null);
  if(gen!==sessionGen) return;
  if(!Array.isArray(wrote)){ malformed=true; break; }
  if(wrote.length){ pushedToken=(wrote[0]&&wrote[0].updated_at)||pushedToken; break; }
  retries++;
  if(retries>3){ conflict=true; break; }
  const again=await restFetch(base+"?id=eq."+encodeURIComponent(rowId)+
   "&select=data,updated_at",{});
  if(gen!==sessionGen) return;
  if(!again.ok){ failStatus=again.status; failDetail=await syncErrorDetail(again); break; }
  const freshRows=await again.json().catch(()=>null);
  if(gen!==sessionGen) return;
  if(!Array.isArray(freshRows)){ malformed=true; break; }
  if(!freshRows.length){ conflict=true; break; } /* pinned row gayab — chup-chaap dobara nahi banayi */
  const fresh=freshRows[0];
  if(!fresh.data||typeof fresh.data!=="object"||typeof fresh.updated_at!=="string"){
   malformed=true; break; }
  backupLocal("takraav se pehle is device ki copy");
  pushData=casRebase(baseData||{},pushData,fresh.data,notes);
  pushData.updatedAt=casNextToken(pushData.updatedAt);
  baseData=fresh.data; token=fresh.updated_at; exists=true;
 }
 if(gen!==sessionGen) return;
 if(failStatus||conflict||malformed){
  setSyncState(false,conflict?"sync takraav":malformed?"sync fail — server jawab kharab"
   :"sync fail "+failStatus+(failDetail?" — "+failDetail:""));
  toast((conflict
   ?"Sync takraav — cloud par koi aur likh raha hai, likhai rok di gayi taaki kuch kuchla na jaye. Data device par surakshit hai, thodi der mein Sync dobara dabao"
   :malformed
   ?"Sync fail — server ka jawab samajh nahi aaya, likhai roki gayi. Data device par surakshit hai, kuch nahi uda"
   :failStatus===401
   ?"Sync fail (401) — login expire ho gaya hai, Settings mein dobara Cloud login karo. Data device par surakshit hai, kuch nahi uda"
   :failStatus===403
   ?"Sync server ne roka (403) — login theek hai, permission jaancho. Data device par surakshit hai, kuch nahi uda"
   :"Sync fail ("+failStatus+") — server taraf dikkat hai, thodi der mein dobara try karo. Data device par surakshit hai, kuch nahi uda")
   +(failDetail?" Server bola: "+failDetail:""));
  return; }
 /* Safal CAS. Sync ke beech user ne kuch badla ho toh uska kaam
    mat dabao — baseline aise rakho ki agla sync use push kare. */
 const beechBadla=(db.updatedAt||"")!==localAtStart;
 if(!beechBadla&&!casEq(pushData,db)){
  db=migrate(pushData); db.updatedAt=pushData.updatedAt;
  safeSet("mgmtAppV1",JSON.stringify(db)); renderAll(); }
 setBaseline(beechBadla?localAtStart:pushData.updatedAt,pushData.updatedAt);
 setBaseSnap(rowId,pushedToken,pushData);
 setSyncState(true,"sync ho gaya");
 toast("Sync ho gaya — latest kaam cloud par hai, dusre device par khulte hi dikhega"+
  (notes.length?" Takraav ke "+notes.length+" hisse jod kar rakhe gaye, purani copy backup mein hai.":""));
 }catch{ setSyncState(false,"net nahi hai"); toast("Net nahi hai — kaam offline jaari hai, sync baad mein hoga"); }
}
document.getElementById("syncBtn").addEventListener("click",syncNow);
/* App khulte hi latest laao — laptop par kaam, phone kholo toh wahi dikhe */
try{ if(authCfg()&&authCfg().access_token) setTimeout(()=>syncNow(),800);
 document.addEventListener("visibilitychange",()=>{ if(!document.hidden&&authCfg()&&authCfg().access_token) syncNow(); });
}catch{}

/* Backup export integrity (15 Dec draft) — _export metadata + checksum.
   mgmtLastBackup ka matlab "export file bani" hai, "download pakka
   complete hua" NAHI — browser download-complete ka saboot deta hi
   nahi. Toast isiliye sachha rakha hai. postingFinalOk export mein
   jaisa hai waisa rehta hai; import par band karna sanitizeImport ka
   kaam hai. Koi secret/token export mein nahi joda gaya. */
function _canonicalJson(value,seen){
 seen=seen||new Set();
 if(value===null||value===undefined||typeof value==="function"||typeof value==="symbol")return "null";
 if(typeof value!=="object")return JSON.stringify(value);
 if(value instanceof Date){ const ms=value.getTime();
  return Number.isFinite(ms)?JSON.stringify(value.toISOString()):"null"; }
 if(seen.has(value))throw new Error("circular data — backup nahi ban sakta");
 seen.add(value);
 let out;
 if(Array.isArray(value))out="["+value.map(v=>_canonicalJson(v,seen)).join(",")+"]";
 else out="{"+Object.keys(value)
  .filter(k=>value[k]!==undefined&&typeof value[k]!=="function"&&typeof value[k]!=="symbol")
  .sort().map(k=>JSON.stringify(k)+":"+_canonicalJson(value[k],seen)).join(",")+"}";
 seen.delete(value);
 return out;
}
const _arrCount=v=>Array.isArray(v)?v.length:0;
function buildBackupExport(db,queue,aiQueue,flags,nowIso){
 if(!db||typeof db!=="object"||Array.isArray(db))throw new Error("db object chahiye");
 const q=Array.isArray(queue)?queue:[], aq=Array.isArray(aiQueue)?aiQueue:[];
 const payload={...db,_queue:q,_aiQueue:aq,_flags:(flags&&typeof flags==="object"&&!Array.isArray(flags))?flags:{}};
 delete payload._export; /* purana/stale _export naye metadata ko na dabaye */
 const sha=sha256Hex(_canonicalJson(payload));
 return {...payload,_export:{app:"channel-manager",version:1,exported_at:String(nowIso||""),
  counts:{posts:_arrCount(db.posts),replies:_arrCount(db.replies),shayari:_arrCount(db.shayari),
   queue:q.length,aiQueue:aq.length},sha256:sha}};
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
  if(typeof exp.exported_at!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/.test(exp.exported_at)||isNaN(Date.parse(exp.exported_at)))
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
/* Backup-import safety: 10MB cap, sanitize pehle, confirm, pre-import
   copy na bane toh import band, Final OK/approval purani file se zinda nahi */
const IMPORT_MAX_BYTES=10*1024*1024;
function _isArrOfObjs(v){return Array.isArray(v)&&v.every(x=>x&&typeof x==="object"&&!Array.isArray(x));}
function _dropProto(v){ if(Array.isArray(v))return v.map(_dropProto);
 if(v&&typeof v==="object"){const o={};for(const k of Object.keys(v)){if(k==="__proto__"||k==="constructor"||k==="prototype")continue;o[k]=_dropProto(v[k]);}return o;} return v;}
function sanitizeImport(d){
 if(!d||typeof d!=="object"||Array.isArray(d)||(!Array.isArray(d.posts)&&!Array.isArray(d.reels))) throw new Error("bad");
 const clean=_dropProto(JSON.parse(JSON.stringify(d)));
 clean.postingFinalOk=false;
 const fixPost=p=>{ if(!p||typeof p!=="object")return p;
  /* Cycle102: posted_at=["2026-..."]/2026 Date.parse coercion se proof
     ban jata tha — purani approval import mein zinda, phir migrate
     posted_at="" karke saboot mita deta tha. Mercury audit HIGH
     APPROVE-WITH-TWEAKS; Muse sudhaar: https shart barkarar
     (safeMediaUrl akela blob/relative bhi deta), status exact STAGES
     string (ANALYSED asal posted history na ude, ["APPROVED"]/
     "approved" laundering band), fingerprint/records proof mein nahi
     (bina-fingerprint asal POSTED history barkarar; malformed ko
     migrate sentinel/{} karke fail-closed karta hai). */
  const proof=typeof p.posted_url==="string"&&/^https:\/\//.test(p.posted_url)
   &&safeMediaUrl(p.posted_url)===p.posted_url
   &&typeof p.posted_at==="string"&&p.posted_at.trim()!==""
   &&!isNaN(Date.parse(p.posted_at))
   &&typeof p.status==="string"&&STAGES.includes(p.status);
  if(!proof){ if(String(p.status||"").toUpperCase()==="APPROVED"||String(p.status||"").toUpperCase()==="POSTED")p.status="READY";
   p.approval_status="";p.approval_fingerprint="";p.approval_records={};p.approved_at="";p.player_checked=false; }
  return p; };
 if(Array.isArray(clean.posts))clean.posts=clean.posts.map(fixPost);
 if(Array.isArray(clean.reels))clean.reels=clean.reels.map(fixPost);
 if(Array.isArray(clean.replies))clean.replies=clean.replies.map(r=>
  (r&&typeof r==="object"&&["APPROVED","SENT","DONE"].includes(r.status))?{...r,status:"PENDING",approved_at:"",sent_at:""}:r);
 if(clean._queue!==undefined&&!_isArrOfObjs(clean._queue))throw new Error("bad queue");
 if(clean._aiQueue!==undefined&&!_isArrOfObjs(clean._aiQueue))throw new Error("bad aiQueue");
 if(clean._flags!==undefined&&(!clean._flags||typeof clean._flags!=="object"||Array.isArray(clean._flags)))throw new Error("bad flags");
 return clean;
}
document.getElementById("importFile").addEventListener("change",async e=>{
 const f=e.target.files[0]; const reset=()=>{try{e.target.value="";}catch{}};
 if(!f)return;
 try{
  if(typeof f.size!=="number"||f.size>IMPORT_MAX_BYTES){toast("File 10MB se badi hai — import rok diya");reset();return;}
  const parsed=JSON.parse(await f.text());
  const integrity=verifyBackupExport(parsed);
  const clean=sanitizeImport(parsed);
  const n=(clean.posts||clean.reels||[]).length;
  const integrityNote=integrity.legacy?"\nPurana backup hai (checksum nahi) — jaanch kar haan karo.":integrity.ok?"\nChecksum sahi hai, export "+parsed._export.exported_at+".":"\nCHETAUNI: checksum jaanch fail ("+integrity.problems.join(", ")+") — file badli/kharab ho sakti hai.";
  if(!confirm("Backup import: "+n+" post, file ka updatedAt "+(clean.updatedAt||"pata nahi")+"."+integrityNote+"\nMaujooda data ki copy pehle surakshit hogi, Final OK band ho jayega, purani approval nahi chalegi.\nPakka import karein?")){toast("Import cancel kar diya");reset();return;}
  try{ localStorage.setItem("mgmtPreImportBackup",JSON.stringify({db,_queue:loadQueue(),_aiQueue:loadAIQueue(),_flags:loadFlags(),at:new Date().toISOString()})); }
  catch{ toast("Pehle ki copy surakshit nahi ho payi — import rok diya");reset();return; }
  const newDb=migrate(clean);
  if(Array.isArray(clean._queue))saveQueue(clean._queue);
  if(Array.isArray(clean._aiQueue))saveAIQueue(clean._aiQueue);
  if(clean._flags)saveFlags(clean._flags);
  db=newDb; save(); renderAll();
  toast("Data import ho gaya — Final OK band hai, approval dobara deni hogi");
 }catch{ toast("File sahi nahi hai — data nahi badla"); }
 reset();
});
document.getElementById("resetBtn").addEventListener("click",()=>{
 if(confirm("Demo data reset kar dein? Asal data export karke rakha hai na?")){ db=seed(); save(); renderAll(); } });


/* ---------- Generation + SEO pack ---------- */
const SEO={
 snap:{tags:"#comedy #situation #studentlife #shayari #gaana #snapbakchod #reels #shorts",desc:"SnapBakchod — comedy, situation, gaana aur shayari, sab apne andaaz mein. Roz nayi reel — follow karo."},
 ramtech:{tags:"#ramtechlabs #website #smallbusiness #webdesign #india #reels #shorts",desc:"RamTech Labs — dukaan/business ke liye website aur system. Demo chahiye toh comment karo DEMO."},
 editing:{tags:"#videoediting #weddingreel #beforeafter #reels #shorts #editing",desc:"Raw photo/video se aisi reel. FrameWala booking ke liye comment karo EDIT."}};
withSubmitGuard("seoForm",async e=>{ e.preventDefault(); const f=new FormData(e.target);
 const ch=f.get("channel"), topic=f.get("topic").trim(), c=CHANNELS[ch], pack=SEO[ch];
 /* Nightly pack mein is channel ka asal dynamic title/desc/caption ho toh wahi,
    warna neeche wala hardcoded template — aur label mein saaf draft likha hai. */
 const nightlyDyn=(db.nightlyPrompts||[]).find(x=>x.channel===ch&&(x.title||x.description||x.caption));
 const title=(nightlyDyn&&nightlyDyn.title)||(topic+" | "+c.name);
 const desc=(nightlyDyn&&nightlyDyn.description)||(topic+"\n\n"+pack.desc+"\n\n"+pack.tags);
 const caption=(nightlyDyn&&nightlyDyn.caption)||(topic+"\n"+pack.tags);
 document.getElementById("seoOut").innerHTML=`<div class="card"><h3>SEO Pack — ${c.name} ${nightlyDyn?"(nightly dynamic data)":"(template draft)"}</h3>
 <p class="meta">${nightlyDyn?"Ye title/description/caption raat ke nightly AI pack se aaya hai — jaanch kar use karo.":"Ye hardcoded template draft hai, AI nahi — topic ke saath taiyaar line jod kar banaya hai. Asal behtar SEO nightly AI pack se aayega."}</p>
 <p class="meta"><b>YouTube Title:</b> ${esc(title)}</p>
 <p class="meta pre-line"><b>Description:</b>\n${esc(desc)}</p>
 <p class="meta pre-line"><b>Instagram Caption:</b>\n${esc(caption)}</p>
 <div class="actions"><button class="btn small" type="button" data-action="copySeo">Poora pack copy</button>
 <button class="btn small" type="button" data-action="seoToPipeline" data-arg="${esc(ch)}">Pipeline mein daalo</button></div></div>`;
 window._seo={ch,title,desc,caption};
 const nightly=(db.nightlyPrompts||[]).find(x=>x.channel===ch);
 if(nightly) document.getElementById("seoOut").innerHTML+=
 `<div class="card"><h3>Raat ke cron ka dynamic prompt</h3><p class="meta pre-line">${esc(nightly.script||nightly.prompt||"")}</p></div>`;
 toast(nightlyDyn?"Nightly dynamic SEO pack dikhaya — jaanch kar pipeline mein daalo":"Template draft taiyaar hai (AI nahi) — behtar SEO nightly AI pack se aayega"); });
window.copySeo=async()=>{ const p=window._seo; if(!p)return;
 const txt="TITLE: "+p.title+"\n\nDESCRIPTION:\n"+p.desc+"\n\nCAPTION:\n"+p.caption;
 try{ await navigator.clipboard.writeText(txt); toast("SEO pack copy ho gaya"); }catch{ prompt("Copy kar lo:",txt); } };
window.seoToPipeline=ch=>{ const p=window._seo; if(!p)return;
 const requested_at=new Date().toISOString();
 const added=addPipelineItem({channel:ch,platform:"",title:p.title,
  script:"Generation queue mein hai — nightly/backend job reel banayega, abhi bani nahi hai",
  description:p.desc,caption:p.caption,source:"Generation + SEO (template draft)",
  rights:"green",status:"SCRIPT",generation_status:"queued",requested_at});
 if(!added) return; /* format guard ki wajah toast mein */
 /* Backend isi queue ko app_state se uthayega — browser khud generation nahi karta */
 queueGeneration(added.id,"reel",{source:"Generation + SEO",prompt:false}); };


/* Delegated action dispatch — inline onclick/onerror ki jagah (strict CSP),
   prototype-safe allowlist; galat id/arg ignore, vyavhaar purana wala hi. */
const ACTION_HANDLERS = Object.assign(Object.create(null), {
  togglePause: (el) => { const k=el.getAttribute('data-id'); if(['snap','ramtech','editing'].includes(k)) window.togglePause(k); },
  resumeWaitingJob: (el) => { const id=el.getAttribute('data-id'); if(id) resumeWaitingJob(id); },
  togglePostingFinalOk: () => togglePostingFinalOk(),
  approvePronunciation: (el) => { const id=el.getAttribute('data-id'); if(id) approvePronunciation(id); },
  sync: () => { const b=document.getElementById('syncBtn'); if(b) b.click(); },
  stepPost: (el) => { const id=el.getAttribute('data-id'); const d=Number(el.getAttribute('data-arg')); if(id&&(d===-1||d===1)) window.stepPost(id,d); },
  generateForPost: (el) => { const id=el.getAttribute('data-id'); const kind=el.getAttribute('data-arg'); if(id&&['reel','song_reel','thumbnail','photo_post'].includes(kind)) window.generateForPost(id,kind); },
  copyPostPack: (el) => { const id=el.getAttribute('data-id'); if(id) window.copyPostPack(id); },
  delPost: (el) => { const id=el.getAttribute('data-id'); if(id) window.delPost(id); },
  approveDestination: (el) => { const id=el.getAttribute('data-id'); const pl=el.getAttribute('data-arg'); if(id&&['youtube','instagram'].includes(pl)) window.approveDestination(id,pl); },
  rejectDestination: (el) => { const id=el.getAttribute('data-id'); const pl=el.getAttribute('data-arg'); if(id&&['youtube','instagram'].includes(pl)) window.rejectDestination(id,pl); },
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
  if(!el || el.disabled) return;
  const action = el.getAttribute('data-action');
  if(!action || !Object.prototype.hasOwnProperty.call(ACTION_HANDLERS, action)) return;
  ACTION_HANDLERS[action](el);
});
/* Player chala = saboot: play capture phase mein pakdo (bubble nahi karta) */
/* Photo img play nahi deta -- load hi 'dekha' saboot hai */
document.addEventListener('load', function(e){
  const el=e.target;
  if(!el||!el.getAttribute||el.tagName!=='IMG')return;
  const id=el.getAttribute('data-player-post');
  if(id)notePlayerPlayed(id);
}, true);
document.addEventListener('play', function(e){
  const el=e.target;
  if(!el||!el.getAttribute)return;
  const id=el.getAttribute('data-player-post');
  if(id&&!mediaUrlExpired(el.currentSrc||el.getAttribute('src')))notePlayerPlayed(id);
}, true);
/* Media error bubble nahi karta — capture phase mein purana onerror wala sandesh */
document.addEventListener('error', function(e){
  const el = e.target;
  if(!el || !el.getAttribute) return;
  const msg = el.getAttribute('data-media-error');
  if(msg && el.nextElementSibling) el.nextElementSibling.textContent = msg;
}, true);

/* ---------- Tabs / Net / Boot ---------- */
function goTab(name){
 document.querySelectorAll("[data-tab]").forEach(x=>{const on=x.dataset.tab===name;x.classList.toggle("active",on);
  /* Batch24: ARIA state class ke saath sync — stale aria-selected/current nahi */
  if(x.getAttribute&&x.getAttribute("role")==="tab"){x.setAttribute("aria-selected",on?"true":"false");x.tabIndex=on?0:-1;}
  else if(x.closest&&x.closest(".bottom-nav,.rail")){if(on)x.setAttribute("aria-current","page");else x.removeAttribute("aria-current");}});
 document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x.id==="tab-"+name));
 const activeBtn=document.querySelector('.tabs button[data-tab="'+name+'"]');
 if(activeBtn) activeBtn.scrollIntoView({behavior:reducedMotion()?"auto":"smooth",block:"nearest",inline:"center"});
 window.scrollTo({top:0,behavior:reducedMotion()?"auto":"smooth"});
 staggerIn(document.getElementById("tab-"+name));
 try{ if(window.__chotuBuddy) window.__chotuBuddy.nudge(); }catch{}
}
document.addEventListener("click",e=>{
 const b=e.target.closest("[data-tab]");
 if(b){ goTab(b.dataset.tab); return; }
 const g=e.target.closest("[data-goto]");
 if(g) goTab(g.dataset.goto);
});
document.addEventListener("keydown",e=>{
 if(e.key==="Enter" && e.target.matches && e.target.matches("[data-goto]")) goTab(e.target.dataset.goto);
 /* Tablist keyboard pattern: teer/Home/End se tab badlo, focus saath chale */
 const cur=e.target.closest&&e.target.closest('.tabs [role="tab"]');
 if(cur&&["ArrowRight","ArrowLeft","Home","End"].includes(e.key)){
  const tabs=[...document.querySelectorAll('.tabs [role="tab"]')].filter(x=>x.offsetParent!==null);
  if(!tabs.length)return; e.preventDefault();
  let i=tabs.indexOf(cur);
  i=e.key==="Home"?0:e.key==="End"?tabs.length-1:(i+(e.key==="ArrowRight"?1:-1)+tabs.length)%tabs.length;
  goTab(tabs[i].dataset.tab); tabs[i].focus();
 }
});
function net(){ renderSyncPill(); }
addEventListener("online",()=>{net();syncNow();}); addEventListener("offline",net);

function renderAll(){ renderDashboard(); renderChannels(); renderSchedule(); renderPipeline(); renderApproval(); renderReplies(); renderAnalysis(); renderTrends(); renderShayari(); renderAI(); renderCloud(); renderAIKeys(); try{renderStatusBar();}catch{} enhanceUI();
 /* B13/B14: badge, queue, feature box aur slider har render ke baad taaza — purana nahi rahega */
 try{ applyFeatureFlags(); renderFeatures(); renderAIBackendState(); renderQueue(); wireSlider();
  const sl=document.getElementById("sideLock");
  if(sl) sl.textContent=db.postingFinalOk===true
   ?"Final OK ON · dusra taala band, posting nahi"
   :"Posting band · 2 taale"; }catch{} }

/* ============================================================
 UI v4 — animation, slider, count-up, ripple, chatbot
 Sirf presentation + naye UI feature. Data logic upar waisa hi.
 ============================================================ */
const reducedMotion = () =>matchMedia("(prefers-reduced-motion: reduce)").matches;

/* Card entrance stagger — jo tab dikh raha hai uske card ek-ek karke aayein */
function staggerIn(scope){
 if(!scope || reducedMotion()) return;
 scope.querySelectorAll(".card,.item,.stage-col,.stat").forEach((el,i)=>{
 el.classList.remove("rise"); void el.offsetWidth;
 el.style.setProperty("--i", Math.min(i,14));
 el.classList.add("rise");
 });
}

/* Number count-up dashboard par */
function countUp(scope){
 (scope||document).querySelectorAll("[data-count]").forEach(el=>{
 const target = Number(el.dataset.count)||0;
 if(reducedMotion() || target===0){ el.textContent = target.toLocaleString("en-IN"); return; }
 const t0 = performance.now(), dur = 900;
 const tick = t => {
 const k = Math.min(1,(t-t0)/dur), ease = 1-Math.pow(1-k,3);
 el.textContent = Math.round(target*ease).toLocaleString("en-IN");
 if(k<1) requestAnimationFrame(tick);
 };
 requestAnimationFrame(tick);
 });
}

/* Channel slider — arrow / dot / swipe (scroll-snap) / click */
let sliderWired = false;
function _sliderEls(){ return {track:document.getElementById("channelCards"),dotsBox:document.getElementById("channelDots"),
 prev:document.getElementById("chPrev"),next:document.getElementById("chNext")}; }
function _sliderStep(){ const {track}=_sliderEls(); if(!track) return 1;
 const card=track.children&&track.children[0];
 const w=card?card.getBoundingClientRect().width:0;
 return w>0?w+14:(track.clientWidth||1); }
function _sliderCurrent(){ const {track}=_sliderEls(); if(!track) return 0;
 const n=track.children?track.children.length:0;
 return Math.max(0,Math.min(Math.max(0,n-1),Math.round((track.scrollLeft||0)/_sliderStep()))); }
function _sliderPaint(){ const {track,dotsBox,prev,next}=_sliderEls(); if(!track||!dotsBox) return;
 const i=_sliderCurrent(), n=track.children?track.children.length:0;
 [...dotsBox.children].forEach((d,j)=>d.classList.toggle("on",j===i));
 if(prev) prev.disabled=i===0;
 if(next) next.disabled=i>=n-1; }
function _sliderGo(i){ const {track}=_sliderEls(); if(!track) return;
 track.scrollTo({left:i*_sliderStep(),behavior:reducedMotion()?"auto":"smooth"}); }
function wireSlider(){
 const {track,dotsBox,prev,next}=_sliderEls();
 if(!track||!dotsBox) return;
 const cards=[...track.children];
 dotsBox.innerHTML=cards.map((_,i)=>`<button type="button" aria-label="Channel ${i+1} par jao" data-slide="${i}"></button>`).join("");
 [...dotsBox.children].forEach((d,i)=>d.addEventListener("click",()=>_sliderGo(i)));
 if(!sliderWired){
  sliderWired=true;
  if(prev) prev.addEventListener("click",()=>_sliderGo(_sliderCurrent()-1));
  if(next) next.addEventListener("click",()=>_sliderGo(_sliderCurrent()+1));
  let raf;
  track.addEventListener("scroll",()=>{ cancelAnimationFrame(raf); raf=requestAnimationFrame(_sliderPaint); },{passive:true});
 }
 _sliderPaint();
}

let _enhancedOnce=false;
function enhanceUI(){ if(_enhancedOnce){return;} _enhancedOnce=true;
 applyFeatureFlags(); renderFeatures(); renderAIBackendState();
 wireSlider();
 countUp(document.getElementById("tab-dashboard"));
 staggerIn(document.querySelector(".tab.active"));
 renderQueue();
}

/* Button ripple / press feel */
document.addEventListener("pointerdown",e=>{
 const b = e.target.closest(".btn,.tabs button,.stat,.hero-chip,.chat-chips button");
 if(!b || reducedMotion()) return;
 const r = b.getBoundingClientRect(), d = Math.max(r.width,r.height);
 const rip = document.createElement("span");
 rip.className = "ripple";
 rip.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX-r.left}px;top:${e.clientY-r.top}px`;
 b.appendChild(rip); setTimeout(()=>rip.remove(),600);
});

/* ============================================================
 Chatbot — Chotu, Channel Sahayak
 Jhootha AI daava NAHI: jawab app ke asal data (db) se aata hai.
 Hinglish intent gehra hai, pichhla channel/sawal session mein
 yaad rehta hai, data dekh kar khud salah deta hai. Bada kaam/
 change localStorage workQueue mein lagta hai — duplicate rok,
 ho gaya mark, status ke saath.
 ============================================================ */
const QUEUE_KEY = "mgmtWorkQueue";
/* B3: import/sync se aayi queue bhi saaf hokar hi save/load hogi — id, plan, status sab jaancha hua */
function sanitizeQueue(q){
 if(!Array.isArray(q)) return [];
 /* Cycle113: queue top-level String()/Number() laundering band —
    text=["kaam"]/123/{toString} asal kaam, when/kind/doneWhen array/
    object se asal, ts=["123"]/true/-5/Infinity launder hote the
    (plan Cycle110 mein band hua tha, top-level bacha tha). Mercury
    audit APPROVE-WITH-TWEAKS (2583 token): sirf asal string text
    (khaali nahi, trim nahi — normal jaisa tha waisa), when sirf
    string, kind/doneWhen sirf non-empty string, ts sirf integer
    0..MAX_SAFE_INTEGER, array-form item bahar. cleanId pehle se
    strict hai (Cycle94). */
 return q.filter(x=>x&&typeof x==="object"&&!Array.isArray(x)&&typeof x.text==="string"&&x.text.trim()).map(x=>{
  const item={id:cleanId(x.id),text:x.text,status:x.status==="done"?"done":"pending",
   when:typeof x.when==="string"?x.when:"",
   ts:(typeof x.ts==="number"&&Number.isInteger(x.ts)&&x.ts>=0&&x.ts<=Number.MAX_SAFE_INTEGER)?x.ts:0};
  if(typeof x.kind==="string"&&x.kind) item.kind=x.kind;
  if(typeof x.doneWhen==="string"&&x.doneWhen) item.doneWhen=x.doneWhen;
  /* Cycle110: plan spread tha — import/sync ki ajnabi key hamesha
     localStorage mein zinda, array-form plan pass, kaise="string"
     planFullText ka .map crash karta tha, screen=["Pipeline"]/
     test=[123] String() se asal ban jate the. Mercury audit
     APPROVE-WITH-TWEAKS (2567 token): sirf plain-object plan,
     writer wale 11 field allowlist (naya field jude toh yahan bhi
     jodo), string field sirf asal string, kaise/test sirf string
     tatva. Normal plan jaisa tha waisa. */
  if(x.plan&&typeof x.plan==="object"&&!Array.isArray(x.plan)){
   const ps=v=>typeof v==="string"?v:"";
   const pa=v=>Array.isArray(v)?v.filter(s=>typeof s==="string"):[];
   item.plan={name:ps(x.plan.name),kyun:ps(x.plan.kyun),
    screen:ps(x.plan.screen),channel:ps(x.plan.channel),
    kaise:pa(x.plan.kaise),suraksha:ps(x.plan.suraksha),
    test:pa(x.plan.test),mehnat:ps(x.plan.mehnat),
    priority:Math.max(0,Math.min(100,Number(x.plan.priority)||0)),
    priorityLabel:ps(x.plan.priorityLabel),raw:ps(x.plan.raw)}; }
  return item;
 });
}
const loadQueue = () => { try{ return sanitizeQueue(JSON.parse(localStorage.getItem(QUEUE_KEY))); }catch{ return []; } };
const saveQueue = q =>safeSet(QUEUE_KEY, JSON.stringify(sanitizeQueue(q)));
const normText = s =>String(s||"").toLowerCase().replace(/[^\p{L}\p{N} ]/gu," ").replace(/\s+/g," ").trim();
const chatCtx = { channel:null, intent:null }; /* session mein pichhla channel/sawal yaad */

function queuePending(){ return loadQueue().filter(x=>x.status!=="done"); }
function renderQueue(){
 const box = document.getElementById("queueBox");
 const badge = document.getElementById("chatFabBadge");
 const fab = document.getElementById("chatFab");
 const q = loadQueue();
 const pending = q.filter(x=>x.status!=="done");
 const done = q.filter(x=>x.status==="done");
 /* Badge = approval + reply + queue pending. Approval/reply atka ho toh Chotu dhyaan kheenchega. */
 const ready = db.posts.filter(p=>(p.status==="READY"&&hasMedia(p))||isPreviewReview(p)).length+previewJobs().length;
 const replyP = db.replies.filter(r=>r.status==="PENDING").length;
 const total = ready + replyP + pending.length;
 if(badge) badge.textContent = total || "";
 if(fab){
 fab.classList.toggle("has-alert", ready+replyP>0&&isFeatureOn("alert_badge"));
 try{ if(window.__chotuBuddy) window.__chotuBuddy.alert(ready+replyP>0&&isFeatureOn("alert_badge")); }catch{}
 fab.title = total ? `${total} cheez dhyaan maangti hai — approval ${ready}, reply ${replyP}, queue ${pending.length}` : "Chotu Sahayak — sab saaf hai";
 }
 if(!box) return;
 const row = item => `<div class="queue-item${item.status==="done"?" done":""}"><span class="q-text">${esc(item.text)}${item.plan?`<br><span class="meta">Plan: ${esc(item.plan.screen)} • Priority ${Number(item.plan.priority)||0}/100 • Test ${Array.isArray(item.plan.test)?item.plan.test.length:0} jaanch</span>`:""}<br><span class="meta">${esc(item.when||"")}</span></span>` +
 `<span class="q-status${item.status==="done"?" done":""}">${item.status==="done"?"Ho gaya":"Queue mein"}</span>` +
 (item.status==="done"
 ? `<button type="button" class="q-btn" data-reopen-queue="${esc(item.id)}" title="Phir queue mein daalo">Phir daalo</button>`
 : `<button type="button" class="q-btn" data-done-queue="${esc(item.id)}" title="Ho gaya mark karo">Ho gaya</button>`) +
 `<button type="button" class="q-btn q-del" data-del-queue="${esc(item.id)}" aria-label="Queue se hatao">Hatao</button></div>`;
 box.innerHTML = `<h4>Kaam ki queue — ${pending.length} baaki${done.length?`, ${done.length} ho gaya`:""}</h4>` + (q.length
 ? [...pending, ...done].map(row).join("")
 : `<div class="queue-empty">Queue khaali hai. Koi kaam ya change likho — jaise “RamTech ki reel ka title badlo” — yahan lag jayega. Duplicate main khud rok dunga.</div>`);
}
document.addEventListener("click",e=>{
 const doneBtn = e.target.closest("[data-done-queue]");
 const reopenBtn = e.target.closest("[data-reopen-queue]");
 const del = e.target.closest("[data-del-queue]");
 if(!doneBtn && !reopenBtn && !del) return;
 let q = loadQueue();
 if(doneBtn){ const it=q.find(x=>x.id===doneBtn.dataset.doneQueue); if(it){ it.status="done"; it.doneWhen=new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"}); } toast("Kaam ho gaya mark ho gaya"); }
 if(reopenBtn){ const it=q.find(x=>x.id===reopenBtn.dataset.reopenQueue); if(it) it.status="pending"; toast("Kaam phir queue mein aa gaya"); }
 if(del){ q=q.filter(x=>x.id!==del.dataset.delQueue); toast("Kaam queue se hat gaya"); }
 saveQueue(q); renderQueue();
});

function setMood(mood){
 const panel=document.getElementById("chatPanel"), fab=document.getElementById("chatFab");
 [panel,fab].forEach(el=>{ if(el){ el.classList.toggle("is-thinking",mood==="thinking"); el.classList.toggle("is-happy",mood==="happy"); } });
 if(mood==="happy") setTimeout(()=>setMood(""),1700);
 try{ if(window.__chotuBuddy){
  if(mood==="thinking") window.__chotuBuddy.set("think",0);
  else if(mood==="happy") window.__chotuBuddy.set("happy",1500);
  else window.__chotuBuddy.release("think"); } }catch{}
}
function chatAdd(text, who){
 const box = document.getElementById("chatMsgs");
 const div = document.createElement("div");
 div.className = "msg " + who;
 div.textContent = text;
 box.appendChild(div);
 box.scrollTop = box.scrollHeight;
 return div;
}
/* Chotu ki awaaz — browser speechSynthesis hi (phone/laptop storage zero,
 koi local LLM/model download nahi). Hindi voice mile toh wahi, warna
 hi-IN lang ke saath browser ki apni voice. Lamba jawab likha poora
 aayega, awaaz mein pehle 600 akshar. Toggle chat ke upar + feature
 flag "chotu_voice" (kill switch par awaaz bhi band). */
function speakReply(text){
 try{
 if(!isFeatureOn("chotu_voice")) return false;
 const synth=window.speechSynthesis;
 if(!synth||typeof SpeechSynthesisUtterance==="undefined") return false;
 const clean=String(text||"").replace(/[*_#>`•]/g," ").replace(/\s+/g," ").trim().slice(0,600);
 if(!clean) return false;
 synth.cancel();
 const voices=synth.getVoices?synth.getVoices():[];
 const v=voices.find(x=>/^hi([-_]|$)/i.test(x.lang||""))
  ||voices.find(x=>/hindi/i.test(x.name||""))
  ||voices.find(x=>/^en[-_]IN/i.test(x.lang||""));
 /* Chromium >220 akshar ek utterance mein beech se chup ho jata hai, isliye sentence chunking */
 const rawParts=clean.length<=220?[clean]:(clean.match(/[^.!?।]+[.!?।]?/g)||[clean]);
 const chunks=[];
 for(const part of rawParts){
  const p=part.trim(); if(!p) continue;
  if(chunks.length&&(chunks[chunks.length-1].length+1+p.length)<=220) chunks[chunks.length-1]+=" "+p;
  else{ /* bina viram lamba hissa kate nahi - shabd seema par 220 ke tukde */
   let rest=p;
   while(rest.length>220){
    let cut=rest.lastIndexOf(" ",220); if(cut<80) cut=220;
    chunks.push(rest.slice(0,cut).trim()); rest=rest.slice(cut).trim();
   }
   if(rest) chunks.push(rest);
  }
 }
 for(const chunk of (chunks.length?chunks:[clean])){
  const u=new SpeechSynthesisUtterance(chunk);
  u.lang="hi-IN"; u.rate=0.98; u.pitch=1.05;
  if(v) u.voice=v;
  synth.speak(u);
 }
 return true;
 }catch{ return false; }
}
try{ if(typeof window!=="undefined"&&window.speechSynthesis&&window.speechSynthesis.getVoices){ window.speechSynthesis.getVoices(); if(typeof window.speechSynthesis.addEventListener==="function") window.speechSynthesis.addEventListener("voiceschanged",()=>window.speechSynthesis.getVoices()); } }catch{}
function stopSpeaking(){ try{ if(window.speechSynthesis) window.speechSynthesis.cancel(); }catch{} }
function chatReply(text){
 const box = document.getElementById("chatMsgs");
 setMood("thinking");
 const typing = document.createElement("div");
 typing.className = "msg bot typing"; typing.innerHTML = "<i></i><i></i><i></i>";
 box.appendChild(typing); box.scrollTop = box.scrollHeight;
 setTimeout(()=>{ typing.remove(); chatAdd(text,"bot"); speakReply(text); setMood("happy"); }, reducedMotion()?60:550);
}

/* --- Asal data ke hisaab (koi number hawa se nahi) --- */
const plainLine = p => `• ${p.title} — ${(CHANNELS[p.channel]||{}).name||"channel tay nahi"}${p.scheduleDate?` • ${p.scheduleDate} ${p.scheduleTime||""}`:" • tareekh nahi"} • ${STAGE_HI[p.status]}${p.rights==="red"?" • rights red":p.rights==="yellow"?" • rights jaanch baaki":""}`;
const ACTIVE = p => !["POSTED","ANALYSED","IMPROVE"].includes(p.status);
const bySchedule = (a,b)=>(a.scheduleDate+(a.scheduleTime||"")).localeCompare(b.scheduleDate+(b.scheduleTime||""));
const stagePosts = st =>db.posts.filter(p=>p.status===st);
const DIN = ["Ravivaar","Somvaar","Mangalvaar","Budhvaar","Guruvaar","Shukravaar","Shanivaar"];
const dateLabel = dstr => { const d=new Date(dstr+"T00:00:00"); return isNaN(d)?dstr:`${DIN[d.getDay()]} ${d.getDate()}/${d.getMonth()+1}`; };
function nextPost(k){
 return db.posts.filter(p=>(!k||p.channel===k) && p.scheduleDate && ACTIVE(p) && p.scheduleDate>=today() && !db.paused[p.channel]).sort(bySchedule)[0]||null;
}
function stats(){
 const ready=stagePosts("READY"), replyP=db.replies.filter(r=>r.status==="PENDING");
 return {
 ready, replyP,
 dueToday: db.posts.filter(p=>p.scheduleDate===today()&&ACTIVE(p)&&!db.paused[p.channel]),
 dueTomorrow: db.posts.filter(p=>p.scheduleDate===plusDays(1)&&ACTIVE(p)&&!db.paused[p.channel]),
 analysisDue: stagePosts("POSTED"),
 posted: db.posts.filter(p=>!ACTIVE(p)),
 winners: db.posts.filter(p=>p.status==="ANALYSED"&&p.views>=1000),
 flops: db.posts.filter(p=>p.flops>=3),
 unscheduled: db.posts.filter(p=>ACTIVE(p)&&!p.scheduleDate),
 red: db.posts.filter(p=>p.rights==="red"&&ACTIVE(p)),
 yellow: db.posts.filter(p=>p.rights==="yellow"&&ACTIVE(p)),
 paused: Object.keys(CHANNELS).filter(k=>db.paused[k]),
 shayariUnused: db.shayari.filter(s=>!s.used),
 trends: [...(db.trends||[])].filter(t=>CHANNELS[t.channel]).sort((a,b)=>(b.score||0)-(a.score||0)),
 queue: queuePending(),
 totalViews: db.posts.reduce((s,p)=>s+(p.views||0),0),
 };
}
/* Chotu ki khud ki salah — data score (0-100) ke hisaab se, sabse tez pehle.
 Har salah ke saath "kyun"bhi hai: score kis asal data se aaya, andaza nahi. */
let lastHealthProblems=[];
function adviceScored(){
 const s=stats(), out=[];
 const add=(score,text,why)=>out.push({score:Math.min(100,score),text,why});
 const readyToday=s.ready.filter(p=>p.scheduleDate===today());
 const readyPast=s.ready.filter(p=>p.scheduleDate&&p.scheduleDate<today());
 if(lastHealthProblems.length) add(96,`Gadbad jaanch mein ${lastHealthProblems.length} dikkat baaki hai — ${lastHealthProblems[0].replace(/^\s+/,"")} “Health check” bolo, surakshit wali main khud theek kar dunga.`,
 `health jaanch mein ${lastHealthProblems.length} dikkat mili, isliye score upar hai`);
 if(readyPast.length) add(100,`${readyPast.length} reel ki tareekh nikal gayi aur approval abhi atka hai: ${readyPast.map(p=>p.title).join(", ")}. Pehle haan/na karo, phir nayi tareekh do.`,
 `tareekh nikal chuki hai, isliye sabse upar (100)`);
 else if(readyToday.length) add(100,`Aaj schedule wali ${readyToday.length} reel approval par atki hai: ${readyToday.map(p=>p.title).join(", ")}. Pehle inhe haan/na karo, warna aaj ka post fislega.`,
 `aaj ka post isi par atka hai, isliye sabse upar (100)`);
 else if(s.ready.length) add(90,`${s.ready.length} reel approval ke liye ready khadi hai (${s.ready.map(p=>p.title).join(", ")}). Approval tab mein 1 minute lagega.`,
 `${s.ready.length} reel ready hai, sirf tumhari haan baaki hai`);
 const readyAdhura=s.ready.concat(stagePosts("APPROVED")).filter(p=>!p.description||!p.caption);
 if(readyAdhura.length) add(88,`${readyAdhura.length} ready/approved reel ka description ya caption khaali hai (${readyAdhura.map(p=>p.title).join(", ")}). Generation + SEO tab se ek click mein bharo, warna post ke samay rukega.`,
 `post ke paas wali reel adhuri hai, isliye score 88`);
 const approvedRisky=stagePosts("APPROVED").filter(p=>p.rights!=="green");
 if(approvedRisky.length) add(92,`${approvedRisky.length} approved reel ke rights saaf nahi hain (${approvedRisky.map(p=>`${p.title} — ${p.rights}`).join(", ")}). Post se pehle rights pakka karo, red wali post nahi hogi.`,
 `approved hokar bhi rights atke hain, isliye score 92`);
 if(!s.dueToday.length) add(85,`Aaj ek bhi post schedule par nahi hai. Pipeline se ek reel ko aaj ki tareekh do — roz ka post hi channel badhata hai.`,
 `aaj ka schedule khaali hai, isliye score 85`);
 if(s.red.length) add(80,`${s.red.length} content rights red hai (${s.red.map(p=>p.title).join(", ")}) — ye monetize nahi hoga, music/media badlo ya hatao.`,
 `${s.red.length} content monetize nahi ho sakta, isliye score 80`);
 for(const [k,c] of Object.entries(CHANNELS)){
 if(!db.paused[k]&&!db.posts.some(p=>p.channel===k&&ACTIVE(p)))
 add(84,`${c.name} ki pipeline bilkul khaali hai — ek bhi active content nahi. Ek idea aaj daalo, warna ye channel ruk jayega.`,
 `${c.name} mein active content 0 hai, isliye score 84`);
 }
 const draftReady=s.replyP.filter(r=>r.draft).length;
 if(s.replyP.length) add(draftReady?74:70,` ${s.replyP.length} comment/DM ka reply baaki hai${draftReady?`, ${draftReady} ka draft taiyaar hai — sirf jaanch kar bhejna hai`:""}. Bhejna tumhari haan se hoga, jaldi jawab se log judte hain.`,
 draftReady?`draft taiyaar pada hai, sirf haan baaki hai`:`${s.replyP.length} reply intezaar mein hai`);
 if(s.analysisDue.length) add(65,`${s.analysisDue.length} post ka analysis baaki hai (${s.analysisDue.map(p=>p.title).join(", ")}). Number bharo, tabhi agli reel sudhregi.`,
 `analysis bina agli reel andhere mein banti hai, isliye score 65`);
 const puranaQueue=s.queue.filter(x=>x.ts&&Date.now()-x.ts>3*864e5);
 if(puranaQueue.length) add(66,`Queue ka ${puranaQueue.length} kaam 3 din se zyada se atka hai. Sabse purana: “${puranaQueue[puranaQueue.length-1].text}”. Ho gaya hai toh mark karo, nahi toh ye pehle niptao.`,
 `kaam 3 din se atka hai, isliye score 66`);
 if(s.flops.length) add(60,`${s.flops.length} format 3 baar flop ho chuka (${s.flops.map(p=>p.title).join(", ")}) — niyam pakka hai, ye format band karo.`,
 `3 flop ka niyam pakka hai, isliye score 60`);
 const khaaliDin=Array.from({length:7},(_,i)=>plusDays(i)).filter(d=>!db.posts.some(p=>p.scheduleDate===d&&ACTIVE(p))).length;
 if(khaaliDin>=4) add(58,`Agle 7 din mein ${khaaliDin} din bilkul khaali hai. Pipeline wali reel ko tareekh do — khaali din channel ko peeche karta hai.`,
 `7 mein se ${khaaliDin} din khaali hai, isliye score 58`);
 const kamRetention=db.posts.filter(p=>p.views>=500&&p.retention>0&&p.retention<35);
 if(kamRetention.length) add(57,`${kamRetention.length} post par views aaye par retention kam raha (${kamRetention.map(p=>`${p.title} — ${p.retention}%`).join(", ")}). Agli baar pehle 3 second ka hook tez karo, log wahi se rukte hain.`,
 `views hain par log ruk nahi rahe, isliye score 57`);
 if(s.winners.length) add(55,`Winner mila hai: ${s.winners.map(p=>`${p.title} (${(p.views||0).toLocaleString("en-IN")} views)`).join(", ")}. Isi par 3 naye angle banao, Analysis tab mein button hai.`,
 `winner par naya angle sabse sasta growth hai, isliye score 55`);
 if(!s.dueTomorrow.length) add(50,`Kal ke liye kuch schedule nahi hai. Aaj hi kal ki reel pipeline mein tareekh ke saath daal do.`,
 `kal khaali hai, aaj taiyaari ka din hai`);
 const hot=s.trends.find(t=>t.score>=8);
 if(hot) add(45,`Garam trend pada hai: ${hot.topic} (score ${hot.score}/10, ${CHANNELS[hot.channel].name}). Trend tab se seedha pipeline idea banao.`,
 `trend score ${hot.score}/10 hai, thanda hone se pehle kaam ka hai`);
 const longKhaali=Object.keys(CHANNELS).filter(k=>!db.posts.some(p=>p.channel===k&&p.format==="long"&&ACTIVE(p)));
 if(longKhaali.length) add(44,`${longKhaali.map(k=>CHANNELS[k].name).join(", ")} ke liye pipeline mein ek bhi long video nahi hai. Mahine ke 4 long ka lakshya hai — ek topic aaj chuno.`,
 `long video monetize ki jad hai aur pipeline khaali hai`);
 if(s.shayariUnused.length<3) add(40,`Shayari bank mein sirf ${s.shayariUnused.length} unused shayari bachi hai — hafte ki 3 shayari ke liye bank bharna padega.`,
 `bank mein ${s.shayariUnused.length} hi bachi hai, hafte ko 3 chahiye`);
 const approvedNoDate=stagePosts("APPROVED").filter(p=>!p.scheduleDate);
 if(approvedNoDate.length) add(38,`${approvedNoDate.length} approved reel bina tareekh ke padi hai (${approvedNoDate.map(p=>p.title).join(", ")}). Tareekh do, post pakka karo.`,
 `approved hokar bina tareekh padi hai`);
 const aiPending=loadAIQueue().filter(x=>x.status!=="answered").length;
 if(aiPending&&!validBackendUrl(aiBackendCfg().url)) add(36,`AI queue mein ${aiPending} mushkil sawal jawab ke intezaar mein hai. Backend abhi juda nahi, isliye jawab raat ke nightly pack se aayega — pack import karte hi main suna dunga.`,
 `backend juda nahi hai, jawab pack par atka hai — ye sach chhupaya nahi`);
 if(s.paused.length) add(35,`${s.paused.map(k=>CHANNELS[k].name).join(", ")} ruka hua hai — jaanboojh kar roka hai toh theek, warna chalu karo.`,
 `channel ruka hai, wajah pakki kar lo`);
 if(s.queue.length&&!puranaQueue.length) add(30,`Queue mein ${s.queue.length} kaam baaki hai. Sabse purana: “${s.queue[s.queue.length-1].text}”.`,
 `queue mein ${s.queue.length} kaam pada hai`);
 const takraav=findConflicts();
 if(takraav.length) add(Math.max(70,takraav[0].score),`Schedule takraav: ${takraav[0].text}. “Takraav batao” bolo, poori list dunga.`,
 `takraav data mein saaf dikh raha hai, isliye score upar hai`);
 const atka=findStuck().filter(x=>x.score>=80);
 if(atka.length) add(82,`Atka kaam: ${atka[0].text}. “Atka kaam dhoondho” bolo, sab ek saath dunga.`,
 `${atka.length} kaam tez atka hai, isliye score 82`);
 const dupSim=findDuplicates();
 if(dupSim.length) add(64,`Anti-repeat chetaavni: ${dupSim[0].text}. Ek ka angle badlo, naya andaaz hi chalega.`,
 `do title ${dupSim[0].score}% ek jaise hain, isliye score 64`);
 const bk=backupState();
 if(bk.age===null||bk.age>=7) add(bk.age!==null&&bk.age>=30?78:62,
  bk.age===null?`Backup ka koi record nahi hai — Settings se JSON export karke 3 jagah rakho, data gaya toh wapas nahi aayega.`
  :`Backup ${bk.age} din purana hai — Settings se naya export karke 3 jagah rakho.`,
  bk.age===null?`backup kabhi record nahi hua, isliye chetaavni`:`backup ${bk.age} din purana hai`);
 if(s.unscheduled.length>=4) add(25,`${s.unscheduled.length} content bina tareekh ke pipeline mein pada hai — tareekh bina post nahi hota.`,
 `${s.unscheduled.length} content bina tareekh ke hai`);
 return out.sort((a,b)=>b.score-a.score);
}
function adviceItems(){ return adviceScored().map(x=>x.text); }
/* Apna dimaag, plus point — jo asal mein achha chal raha hai, wahi ek line.
 Kuch achha na ho toh khaali, jhoothi taareef nahi. */
function plusPoint(){
 const s=stats();
 if(s.winners.length){ const w=[...s.winners].sort((a,b)=>b.views-a.views)[0];
 return `Plus point: “${w.title}” winner hai (${(w.views||0).toLocaleString("en-IN")} views) — isi andaaz ko aage badhao.`; }
 const hot=s.trends.find(t=>t.score>=8);
 if(hot) return `Plus point: garam trend haath mein hai — ${hot.topic} (${hot.score}/10, ${CHANNELS[hot.channel].name}).`;
 const aage=Object.entries(CHANNELS).map(([k,c])=>({name:c.name,views:db.posts.filter(p=>p.channel===k).reduce((a,p)=>a+(p.views||0),0)}))
 .sort((a,b)=>b.views-a.views)[0];
 if(aage&&aage.views>0) return `Plus point: ${aage.name} views mein sabse aage hai (${aage.views.toLocaleString("en-IN")} views).`;
 const green=db.posts.filter(p=>p.rights==="green"&&ACTIVE(p)).length;
 if(green) return `Plus point: pipeline ke ${green} content ke rights saaf hain — monetize ka rasta khula hai.`;
 if(s.shayariUnused.length>=3) return `Plus point: shayari bank mein ${s.shayariUnused.length} unused hai — hafte ki 3 pakki.`;
 return "";
}
function ansBriefing(){
 const s=stats(), next=nextPost(), adv=adviceItems();
 let out=healthSummaryLine()+` ${dateLabel(today())} ki briefing, seedhi baat:\n`;
 out+= s.dueToday.length?`Aaj ${s.dueToday.length} post: ${s.dueToday.map(p=>`${p.title} (${p.scheduleTime||""})`).join(" • ")}\n`
 :`Aaj kuch schedule nahi hai — ye sabse badi kami hai.\n`;
 out+=`Approval baaki: ${s.ready.length}${s.ready.length?" ("+s.ready.map(p=>p.title).join(", ")+")":""}\n`;
 out+=`Reply baaki: ${s.replyP.length} • Analysis baaki: ${s.analysisDue.length} • Queue baaki: ${s.queue.length}\n`;
 out+= next?`Agla post: ${next.title} — ${dateLabel(next.scheduleDate)} ${next.scheduleTime||""} (${(CHANNELS[next.channel]||{}).name||"channel tay nahi"})\n`:`Agla post schedule khaali hai.\n`;
 out+=`Pipeline: ${Object.entries(CHANNELS).map(([k,c])=>`${db.posts.filter(p=>p.channel===k&&ACTIVE(p)).length}`).join(" • ")} • Kul views ${(s.totalViews).toLocaleString("en-IN")}\n`;
 if(s.trends.length) out+=`Top trend: ${s.trends[0].topic} (${s.trends[0].score}/10)\n`;
 out+= adv.length?`\nSabse zaroori abhi: ${adv[0]}`:`\nSab saaf hai — koi kaam atka nahi. Nayi reel ki taiyaari karo.`;
 const plus=plusPoint(); if(plus) out+=`\n${plus}`;
 return out;
}
function ansPriority(){
 const adv=adviceScored();
 if(!adv.length) return "Data saaf hai — approval, reply, analysis, queue, sab nipta hua hai. Ab kaam sirf naya content banana hai. Pipeline mein naya idea daalo.";
 const plus=plusPoint();
 return `Sabse zaroori kaam pehle (score = data se tez, 100 sabse upar):\n\n`+
 adv.slice(0,5).map((a,i)=>`${i+1}. [${a.score}] ${a.text}`).join("\n\n")+
 (adv.length>5?`\n\n…aur ${adv.length-5} chhoti baat aur hai, “aur batao” bolo toh woh bhi dunga.`:"")+
 (plus?`\n\n${plus}`:"");
}
/* Aaj ka plan — score wale top 3 kaam, agla post, plus point. Chhota, kaam ka. */
function ansDayPlan(){
 const adv=adviceScored(), next=nextPost(), plus=plusPoint(), s=stats();
 const takraav=findConflicts(), atka=findStuck();
 let out=`Aaj ka plan, Chotu ne data dekh kar khud banaya — seedha kaam:\n`;
 out+=`Pehle (abhi): ${s.ready.length?`${s.ready.length} approval niptao — “approval ek ek karke chalao” bolo, main ek-ek karke dunga`:"approval saaf hai"}${s.replyP.length?` • ${s.replyP.length} reply ka draft jaancho (bhejna tumhari haan se)`:" • reply saaf hai"}\n`;
 const banRahi=stagePosts("MAKING").length+stagePosts("SCRIPT").length;
 out+=`Din mein: ${banRahi?`${banRahi} reel Script/Ban rahi par hai — ek ko aaj Ready tak lao`:"pipeline mein banne wali reel nahi hai — ek naya idea daalo"}${atka.length?` • atka kaam ${atka.length} hai, sabse tez: ${atka[0].text}`:""}\n`;
 out+= s.dueToday.length?`Shaam: aaj ka post ${s.dueToday.sort(bySchedule).map(p=>`“${p.title}” ${p.scheduleTime||""}`).join(" • ")} — post se pehle title/hook jaanch lo (“title sudharo” bolo).\n`
  :`Shaam: aaj kuch schedule nahi hai — “khaali din bharo” bolo, main jagah bana dunga (haan ke baad lagega).\n`;
 out+=`Raat: ${s.analysisDue.length?`${s.analysisDue.length} post ka analysis bharo`:"analysis saaf hai"} • kal ke liye ${s.dueTomorrow.length?s.dueTomorrow.length+" post taiyaar hai":"kuch schedule nahi — aaj hi tareekh do"}.`;
 if(takraav.length) out+=`\nTakraav chetaavni: ${takraav[0].text}`;
 const bk=backupState();
 if(bk.age===null||bk.age>=7) out+=`\nBackup yaad: ${bk.age===null?"record nahi hai":bk.age+" din purana hai"} — Settings se export kar lo.`;
 out+= next?`\n\nAgla post: ${next.title} — ${dateLabel(next.scheduleDate)} ${next.scheduleTime||""} (${(CHANNELS[next.channel]||{}).name||"channel tay nahi"}, ${STAGE_HI[next.status]}).`
  :`\n\nAgla post schedule khaali hai — pehle ek reel ko tareekh do.`;
 if(adv.length) out+=`\nSabse zaroori [${adv[0].score}]: ${adv[0].text}`;
 if(plus) out+=`\n${plus}`;
 return out;
}
/* "Kyun pehle?" — score ki asal wajah, data se */
function ansWhyFirst(){
 const adv=adviceScored();
 if(!adv.length) return `Kuch atka hi nahi hai, isliye pehle wala kaam hai hi nahi. Data saaf hai.`;
 const top=adv[0];
 return `Sabse pehle ye isliye (score ${top.score}/100): ${top.text}\nWajah: ${top.why}.`+
 (adv[1]?`\nUske baad [${adv[1].score}] ${adv[1].text}`:"");
}
function ansToday(){
 const s=stats();
 let out=s.dueToday.length?`Aaj (${dateLabel(today())}) schedule par ${s.dueToday.length} post hai:\n`+s.dueToday.sort(bySchedule).map(plainLine).join("\n")
 :`Aaj kuch schedule nahi hai. Roz ka post rukna nahi chahiye — pipeline se ek reel ko aaj ki tareekh do.`;
 out+= s.dueTomorrow.length?`\n\nKal ${s.dueTomorrow.length} post hai:\n`+s.dueTomorrow.sort(bySchedule).map(plainLine).join("\n")
 :`\n\nKal bhi kuch schedule nahi hai — aaj hi kal ki taiyaari kar lo.`;
 if(s.ready.length) out+=`\n\nApproval ke liye ${s.ready.length} ready hai: ${s.ready.map(p=>p.title).join(", ")}.`;
 return out;
}
function ansTomorrow(){
 const s=stats();
 let out=s.dueTomorrow.length?`Kal (${dateLabel(plusDays(1))}) schedule par ${s.dueTomorrow.length} post hai:\n`+s.dueTomorrow.sort(bySchedule).map(plainLine).join("\n")
 :`Kal (${dateLabel(plusDays(1))}) kuch schedule nahi hai — aaj hi kal ki taiyaari kar lo, roz ka post rukna nahi chahiye.`;
 out+= s.dueToday.length?`\n\nAaj ${s.dueToday.length} post hai:\n`+s.dueToday.sort(bySchedule).map(plainLine).join("\n")
 :`\n\nAaj bhi kuch schedule nahi hai.`;
 if(s.ready.length) out+=`\n\nApproval ke liye ${s.ready.length} ready hai: ${s.ready.map(p=>p.title).join(", ")}.`;
 return out;
}
function ansNext(k){
 const p=nextPost(k);
 if(!p) return `${k?CHANNELS[k].name+" ka agla post":"Agla post"} schedule khaali hai. Pipeline mein content ko tareekh do, tab main pakka samay bata paunga — andaze se jhooth nahi bolta.`;
 const when=new Date(p.scheduleDate+"T"+(p.scheduleTime||"")+":00");
 const hrs=Math.round((when-new Date())/36e5);
 const bacha=hrs<0?`samay nikal chuka hai, post/approval jaancho`:hrs<1?`1 ghante se kam bacha hai`:hrs<48?`lagbhag ${hrs} ghante bache hain`:`lagbhag ${Math.round(hrs/24)} din bache hain`;
 return `Agla post: ${p.title} (${(CHANNELS[p.channel]||{}).name||"channel tay nahi"})\n${dateLabel(p.scheduleDate)} ${p.scheduleTime||""} • ${STAGE_HI[p.status]} • ${bacha}.`+
 (p.status!=="APPROVED"&&p.status!=="READY"?`\nYe abhi ${STAGE_HI[p.status]} stage par hai — samay par ready karna padega.`:"");
}
function ansApproval(){
 const ready=stagePosts("READY");
 if(!ready.length) return "Approval inbox khaali hai. Pipeline mein jo content READY stage tak pahunchega, woh yahan naam ke saath dikhega.";
 return `${ready.length} reel approval ke liye ready hai:\n`+ready.map(plainLine).join("\n")+
 `\n\nApproval tab kholo — Approve / Badlo / Roko wahi hai. Rights red wali main khud rok dunga, woh post nahi hogi.`;
}
function ansStageList(st){
 const list=stagePosts(st);
 return list.length?`${STAGE_HI[st]} stage mein ${list.length} content hai:\n`+list.map(plainLine).join("\n")
 :`${STAGE_HI[st]} stage khaali hai — is stage mein abhi kuch nahi.`;
}
function ansSchedule(k){
 const days=Array.from({length:7},(_,i)=>plusDays(i));
 const lines=days.map(d=>{
 const items=db.posts.filter(p=>p.scheduleDate===d&&(!k||p.channel===k)).sort(bySchedule);
 return `${d===today()?"Aaj":dateLabel(d)}: `+(items.length?items.map(p=>`${p.scheduleTime||""} ${p.title} (${STAGE_HI[p.status]})`).join(" • "):"kuch schedule nahi");
 });
 const khaali=days.filter(d=>!db.posts.some(p=>p.scheduleDate===d&&(!k||p.channel===k))).length;
 return `Agle 7 din${k?" — "+CHANNELS[k].name:""}:\n`+lines.join("\n")+
 (khaali?`\n\n${khaali} din bilkul khaali hai. Har Instagram par daily reel ka lakshya hai, khaali din bharna padega.`:"\n\nSaaton din bhare hue hain.");
}
function ansChannelDeep(k){
 const c=CHANNELS[k], mine=db.posts.filter(p=>p.channel===k);
 const posted=mine.filter(p=>!ACTIVE(p)), views=mine.reduce((s,p)=>s+(p.views||0),0);
 const ready=mine.filter(p=>p.status==="READY"), replyP=db.replies.filter(r=>r.channel===k&&r.status==="PENDING").length;
 const next=nextPost(k), best=[...mine].filter(p=>p.views>0).sort((a,b)=>b.views-a.views)[0];
 const long=mine.filter(p=>p.format==="long"), trends=stats().trends.filter(t=>t.channel===k);
 const stages=STAGES.map(st=>`${STAGE_HI[st]} ${mine.filter(p=>p.status===st).length}`).join(" • ");
 return `${c.name}${db.paused[k]?" (ruka hua hai)":""} — poora haal:\n`+
 `Posted ${posted.length}/${c.target} lakshya • Pipeline mein ${mine.filter(ACTIVE).length} • Kul views ${views.toLocaleString("en-IN")}${posted.length?` • Ausat views/post ${Math.round(views/posted.length).toLocaleString("en-IN")}`:""}\n`+
 `Stage: ${stages}\n`+
 `Approval baaki: ${ready.length}${ready.length?" ("+ready.map(p=>p.title).join(", ")+")":""} • Reply baaki: ${replyP}\n`+
 (next?`Agla post: ${next.title} — ${dateLabel(next.scheduleDate)} ${next.scheduleTime||""}\n`:`Agla post schedule khaali hai \n`)+
 (best?`Sabse zyada views: ${best.title} (${best.views.toLocaleString("en-IN")})\n`:"")+
 `Long video pipeline mein: ${long.length} (lakshya mahine mein ${c.longTarget})\n`+
 (trends.length?`Is channel ka top trend: ${trends[0].topic} (${trends[0].score}/10)\n`:"")+
 `YouTube: ${c.ytCadence}\nInstagram: ${c.instaCadence}\nFormat niyam: ${FORMAT_RULES[k].rule}`;
}
function ansChannels(){
 return Object.entries(CHANNELS).map(([k,c])=>{
 const mine=db.posts.filter(p=>p.channel===k), posted=mine.filter(p=>!ACTIVE(p)).length;
 const views=mine.reduce((s,p)=>s+(p.views||0),0), next=nextPost(k);
 return `${c.name}${db.paused[k]?"ruka":""}: posted ${posted}/${c.target}, pipeline ${mine.filter(ACTIVE).length}, views ${views.toLocaleString("en-IN")}, approval ${mine.filter(p=>p.status==="READY").length}`+
 (next?`, agla “${next.title}” ${dateLabel(next.scheduleDate)} ${next.scheduleTime||""}`:", agla post khaali ");
 }).join("\n")+`\n\nKisi ek ka poora haal chahiye toh naam bolo — jaise “RamTech ka haal”.`;
}
function ansCompare(){
 const rows=Object.entries(CHANNELS).map(([k,c])=>{
 const mine=db.posts.filter(p=>p.channel===k);
 return {name:c.name,icon:c.icon,views:mine.reduce((s,p)=>s+(p.views||0),0),
 posted:mine.filter(p=>!ACTIVE(p)).length,pipe:mine.filter(ACTIVE).length};
 }).sort((a,b)=>b.views-a.views||b.posted-a.posted);
 return `Teenon ki daud (views ke hisaab se):\n`+rows.map((r,i)=>`${i+1}. ${r.icon} ${r.name} — ${r.views.toLocaleString("en-IN")} views, posted ${r.posted}, pipeline ${r.pipe}`).join("\n")+
 `\n\nSaaf baat: views abhi shuruaati hain, asli jeet roz post + analysis se aayegi.`;
}
function ansPipeline(){
 const counts=STAGES.map(st=>`${STAGE_HI[st]}: ${stagePosts(st).length}`).join("\n");
 return `Pipeline ka haal — kul ${db.posts.length} content:\n${counts}\n\n`+
 `Rasta: Idea Script Ban rahi Ready Approved Posted Analysis Sudhaar.\n`+
 `Ready hote hi Approval tab mein aata hai, tumhari haan bina post nahi. Kisi stage ki list chahiye toh bolo — jaise “ban rahi wali kaunsi hai?”`;
}
function ansAnalysis(){
 const s=stats(), withViews=db.posts.filter(p=>p.views>0).sort((a,b)=>b.views-a.views);
 const tot=k=>db.posts.reduce((sum,p)=>sum+(p[k]||0),0);
 const ret=db.posts.filter(p=>p.retention>0);
 let out=`Analysis ka hisaab:\nPosted/analysed: ${s.posted.length} • Analysis baaki: ${s.analysisDue.length} • Winner (1000+ views): ${s.winners.length} • 3-flop format: ${s.flops.length}\n`+
 `Kul views ${tot("views").toLocaleString("en-IN")} • Like ${tot("likes").toLocaleString("en-IN")} • Comment ${tot("comments")} • Share ${tot("shares")} • Save ${tot("saves")}`+
 (ret.length?` • Ausat retention ${Math.round(ret.reduce((a,p)=>a+p.retention,0)/ret.length)}%`:" • Retention ka number abhi bhara nahi");
 if(withViews.length) out+=`\n\nSabse upar: ${withViews[0].title} — ${withViews[0].views.toLocaleString("en-IN")} views (${CHANNELS[withViews[0].channel].name})\n${verdict(withViews[0])}`;
 if(withViews.length>1){ const last=withViews[withViews.length-1];
 out+=`\nSabse neeche: ${last.title} — ${last.views.toLocaleString("en-IN")} views\n${verdict(last)}`; }
 if(!s.posted.length) out+=`\n\nSaaf baat: abhi posted content ka analysis data nahi hai${withViews.length?" (upar wala number purane content ka hai)":""}. Post hote hi Analysis tab mein number bharna, main yahi se salah dunga.`;
 return out;
}
function ansShayari(moodQ){
 const moods={}; db.shayari.forEach(s=>{ const m=(s.mood||"bina mood").toLowerCase(); moods[m]=(moods[m]||0)+1; });
 const unused=db.shayari.filter(s=>!s.used);
 let out=`Shayari Bank: kul ${db.shayari.length}, unused ${unused.length}, istemaal ho gayi ${db.shayari.length-unused.length}.\n`+
 `Mood hisaab: ${Object.entries(moods).map(([m,n])=>`${m} ${n}`).join(" • ")||"khaali"}`;
 if(moodQ){ const hit=db.shayari.filter(s=>(s.mood||"").toLowerCase().includes(moodQ));
 out+= hit.length?`\n\n“${moodQ}” mood ki ${hit.length} hai:\n`+hit.slice(0,4).map(s=>`• ${(s.hing||s.dev||"").slice(0,80)}${s.used?" (istemaal ho gayi)":""}`).join("\n")
 :`\n\n“${moodQ}” mood ki ek bhi shayari bank mein nahi hai — Shayari Bank tab se jodo.`; }
 else if(unused.length) out+=`\n\nUnused mein pehli: “${(unused[0].hing||unused[0].dev||"").slice(0,80)}” (${unused[0].mood||"bina mood"})`;
 out+=`\n\nHafte ka hisaab: 3 shayari (har 2 din), beech wale din bakchodi/comedy. ${unused.length<3?"Bank patla hai, nayi shayari jodo.":"Bank theek hai."}`;
 return out;
}
function ansGaana(){
 const songs=db.posts.filter(p=>/gaana|song/i.test(p.title+" "+(p.source||"")));
 return `Gaana hafte mein 1 — ACE-Step se system khud gaya gaana banayega (Tab wala raasta, pipeline mein juda hai): lyrics do, ACE-Step 1.5 Turbo (Hindi, bpm 84) Hugging Face par gaana generate karega, phir system poora song video + title/description/tags taiyaar karega.\n`+
 `Sach ye hai: ACE code pipeline + GitHub workflow mein juda hai, HF token GitHub Secrets mein hai (browser mein nahi), par asal gaya gaana abhi ek bhi nahi bana — anonymous try quota par fail hua tha. Pehla gaana GitHub Actions ke ace-song workflow se banega, phir main yahi bataunga.\n`+
 (songs.length?`Pipeline mein gaane se juda ${songs.length}:\n`+songs.map(plainLine).join("\n"):`Abhi pipeline mein gaana nahi hai.`)+
 `\nSuno free wala gaana rights red hai — monetize nahi hoga, isliye app use approve nahi karta. ACE-Step open-source hai, isliye wahi pakka raasta hai.`;
}
function ansReply(){
 const pending=db.replies.filter(r=>r.status==="PENDING");
 if(!pending.length) return "Reply queue khaali hai Naya comment/DM aaye toh Reply tab mein daalo, draft system banayega, bhejna tumhari haan se hoga.";
 return ` ${pending.length} reply baaki hai:\n`+pending.slice(0,6).map(r=>`• ${r.author||"Koi"} (${(CHANNELS[r.channel]||{}).name||"channel tay nahi"}): “${String(r.text||"").slice(0,70)}”${r.draft?" — draft taiyaar":" — draft baaki"}`).join("\n")+
 `\n\nReply tab mein draft jaanch kar bhejo.`;
}
function ansTrend(k){
 const list=stats().trends.filter(t=>!k||t.channel===k);
 if(!list.length) return `${k?CHANNELS[k].name+" ki trend list":"Trend list"} khaali hai. Hafte mein ek baar aas-paas ki reel dekho, Trend tab mein score ke saath note karo. Bot se reel scroll/scrape BAN hai — ban risk hai, official raasta hi chalega.`;
 return `Garam trend pehle${k?" — "+CHANNELS[k].name:""}:\n`+list.slice(0,6).map(t=>`• ${t.topic} — ${t.score}/10 ${t.score>=8?"garam":t.score>=5?"theek":"thanda"} (${CHANNELS[t.channel].name}${t.source?", "+t.source:""})`).join("\n")+
 `\n\nTrend tab se ek click mein pipeline idea ban jata hai.`;
}
function ansLong(k){
 const mine=db.posts.filter(p=>p.format==="long"&&(!k||p.channel===k));
 return `Long video: har channel mahine mein ${LONG_PLAN.perChannelMonthly} + ${LONG_PLAN.specialMonthly} khaas = kul ${LONG_PLAN.totalMonthly}/mahina. Shorts subscriber laayenge, monetize long se hoga.\n`+
 `Pipeline mein abhi ${mine.length} long video hai${mine.length?":\n"+mine.map(plainLine).join("\n"):" — ek bhi nahi, topic chuno aur idea daalo."}\n\n`+
 Object.entries(LONG_PLAN.topics).filter(([key])=>!k||key===k).map(([key,t])=>`${CHANNELS[key].name} topic: ${t.join(" • ")}`).join("\n")+
 `\n\nBanane ke step: ${LONG_PLAN.steps.join(" ")}`;
}
function ansRights(){
 const s=stats(), green=db.posts.filter(p=>p.rights==="green"&&ACTIVE(p)).length;
 return `Rights hisaab (pipeline mein): saaf ${green} • jaanch baaki ${s.yellow.length} • red ${s.red.length}`+
 (s.red.length?`\n\nRed wali (post nahi hogi):\n`+s.red.map(plainLine).join("\n"):"")+
 (s.yellow.length?`\n\nJaanch baaki:\n`+s.yellow.map(plainLine).join("\n"):"")+
 `\n\nNiyam pakka: red approve nahi hota, chahe kitna bhi achha content ho.`;
}
function ansMissing(){
 const noDate=db.posts.filter(p=>ACTIVE(p)&&!p.scheduleDate);
 const noDesc=db.posts.filter(p=>["READY","APPROVED"].includes(p.status)&&!p.description);
 const noCap=db.posts.filter(p=>["READY","APPROVED"].includes(p.status)&&!p.caption);
 return `Adhura kaam, kuch chhupa nahi:\n• Bina tareekh ke pipeline mein: ${noDate.length}${noDate.length?" ("+noDate.slice(0,5).map(p=>p.title).join(", ")+")":""}\n`+
 `• Ready/Approved par description khaali: ${noDesc.length}${noDesc.length?" ("+noDesc.map(p=>p.title).join(", ")+")":""}\n`+
 `• Ready/Approved par caption khaali: ${noCap.length}${noCap.length?" ("+noCap.map(p=>p.title).join(", ")+")":""}\n\n`+
 `Description/caption Generation + SEO tab se ek click mein ban jata hai.`;
}
function generationBlockedList(){
 const out=[];
 const seen=new Set();
 for(const j of [...(db.generation_jobs||[]),...(db.posts||[])]){
  const st=String(j.generation_status||j.status||"");
  if(!/blocked|waiting/i.test(st)) continue;
  const err=String(j.generation_error||"").trim();
  const key=(j.id||j.title||"")+st+err;
  if(seen.has(key)) continue; seen.add(key);
  out.push({title:j.title||j.id||"job",status:st,error:err||"asal wajah record nahi hai"});
 }
 return out;
}
function ansGeneration(){
 const making=stagePosts("MAKING").length, script=stagePosts("SCRIPT").length;
 const blocked=generationBlockedList();
 const blockedText=blocked.length?`\n\nGeneration atki hai (${blocked.length}):\n`+blocked.slice(0,8).map((x,i)=>`${i+1}. ${x.title} [${x.status}] — asal error: ${x.error}`).join("\n"):"\n\nGeneration mein koi blocked/waiting job nahi hai.";
 return `Generation ka haal: Script stage ${script} • Ban rahi ${making} • Ready ${stagePosts("READY").length}`+blockedText+`\n\n`+
 Object.entries(FORMAT_RULES).map(([k,r])=>`${CHANNELS[k].name}: ${r.rule}`).join("\n")+
 `\n\nTitle + description + caption + hashtag Generation + SEO tab par ek click mein banta hai. Raat ke GitHub cron ka dynamic AI pack Settings se import hota hai — browser mein AI key nahi hai, ye suraksha ke liye pakka hai.`;
}
function ansAI(){
 const usage=db.usage||{};
 return `AI routing — kisi ek AI par dependency nahi, ek band ho toh agla raasta:\n`+
 AI_ROUTING.map(r=>`• ${r[0]}: ${r[1]} ${r[2]} ${r[3]}`).join("\n")+
 `\n\nAsal API ginati: ${["Groq","Gemini","NVIDIA","Cloudflare","Pollinations"].map(n=>`${n} ${(usage[n]||{}).calls||0} call`).join(" • ")}`+
 `\nNightly pack: ${(db.nightlyPrompts||[]).length} prompt import hai. Key GitHub Secrets mein hai, browser mein kabhi nahi — link kholne wala key nahi le sakta.\n\n`+ansAIRouter();
}
function ansSync(){
 const c=cloudCfg();
 return `Sync ka sach:\n• Net: ${navigator.onLine?"Online":"Offline — kaam jaari hai, data device par surakshit"}\n`+
 `• Cloud: juda hai (${c.url}), login: ${(authCfg()||{}).email||"nahi hai — Settings mein Cloud login karo"}. ${SYNC_WARN}\n`+
 `• Data: ${db.posts.length} content, ${db.replies.length} reply, ${db.shayari.length} shayari, ${(db.trends||[]).length} trend is device par hai${db.updatedAt?", aakhri badlaav "+db.updatedAt.slice(0,16).replace("T"," "):""}.\n`+
 `• Backup: Settings se JSON export — 3 jagah rakho: phone, laptop, cloud.`;
}
function ansChecklist(){
 const s=stats(), c=cloudCfg();
 const tick=b=>b?"✓":"✕";
 return `App ki checklist (asal haal se bani hai, alag se koi chhupi list nahi):\n`+
 `${tick(s.dueToday.length>0)} Aaj ka post schedule (${s.dueToday.length})\n`+
 `${tick(s.ready.length===0)} Approval nipta (${s.ready.length} baaki)\n`+
 `${tick(s.replyP.length===0)} Reply nipta (${s.replyP.length} baaki)\n`+
 `${tick(s.analysisDue.length===0)} Analysis nipta (${s.analysisDue.length} baaki)\n`+
 `${tick(s.dueTomorrow.length>0)} Kal ka post taiyaar (${s.dueTomorrow.length})\n`+
 `${tick(s.shayariUnused.length>=3)} Shayari bank bhara (${s.shayariUnused.length} unused)\n`+
 `${tick(!!(authCfg()&&authCfg().access_token))} Cloud sync juda (login ke saath)\n`+
 `${tick((db.nightlyPrompts||[]).length>0)} Nightly AI pack import (${(db.nightlyPrompts||[]).length} prompt)\n`+
 `${tick(s.queue.length===0)} Queue saaf (${s.queue.length} baaki)`;
}
function ansQueueList(){
 const q=loadQueue(), pending=q.filter(x=>x.status!=="done"), done=q.filter(x=>x.status==="done");
 if(!q.length) return "Queue bilkul khaali hai. Koi kaam likh do — jaise “FrameWala ki reel ka thumbnail badlo” — main laga dunga, duplicate khud rok dunga.";
 return `Queue hisaab: ${pending.length} baaki, ${done.length} ho gaya.\n`+
 (pending.length?`\nBaaki:\n`+pending.map((x,i)=>`${i+1}. ${x.text} (${x.when||""})${x.plan?` — plan pakka, priority ${x.plan.priority}/100`:""}`).join("\n"):"")+
 (done.length?`\n\nHo gaya:\n`+done.map(x=>` ${x.text}`).join("\n"):"")+
 `\n\nHo gaya mark karna hai toh neeche list mein “ Ho gaya” dabao, ya bolo “1 number kaam ho gaya”. Saaf baat: bada change main khud nahi karta, ye kaam Muse ke saath hoga — queue mein surakshit rahega.`;
}
function ansHelp(){
 return `Main Chotu hoon, Channel Sahayak. App ke asal data se jawab deta hoon, jo hai wahi bolta hoon, bakwas nahi.\n\n`+
 `Puchh sakte ho:\n• “Briefing do” / “Aaj ka plan” / “Sabse zaroori kaam kya hai?”\n• “Aaj kya post hai?” / “Agla post kab dalega?” / “7 din ka schedule”\n• “Approval kitne, kaunsi reel ready hai?”\n• “RamTech ka haal” (phir “uska agla post?” bhi chalega)\n• “Analysis / views / sabse best reel”\n• “Shayari bank, gaana, trend, long video, rights, AI routing, sync, checklist”\n• “Meri powers” / “Queue ka hisaab” / “Health check” / “Feature list”\n\n`+
 `• Atka kaam dhoondho / Takraav batao / Khaali din bharo / Title sudharo / Duplicate jaancho\n`+
 `• Quota hisaab / Backup kab liya / Approval ek ek karke chalao\n\n`+
 `Kaam ya change seedha likh do — “SnapBakchod ki reel ka title badlo” — queue mein lag jayega. Naya feature bolo toh pakka plan bana kar queue mein laga dunga.`;
}
/* "Meri powers" — saaf list: kya kar sakta hoon, kya nahi, kyun nahi. Kuch chhupa nahi. */
function ansPowers(){
 const backendOn=validBackendUrl(aiBackendCfg().url);
 return `Meri powers, saaf-saaf:\n`+
 `Kar sakta hoon:\n`+
 `• Asal data se turant jawab + khud salah (score 0-100, “kyun pehle?” par wajah, plus point khud jodta hoon).\n`+
 `• Aaj ka plan khud, atka kaam dhoondhna, schedule takraav pakadna, khaali din bharne ka plan (haan ke baad hi lagega, undo ke saath).\n`+
 `• Title/hook jaanch-sudhaar salah, duplicate/anti-repeat chetaavni, quota/limit hisaab, backup yaad.\n`+
 `• Approval ek-ek karke chalana — har reel par tumhari alag haan, rights red main khud rokunga.\n`+
 `• Gadbad pakadna + surakshit khud theek (snapshot, “health rollback”), feature on/off sirf haan ke baad (record+rollback+kill switch).\n`+
 `• Naya feature bolo toh pakka plan bana kar Muse ke liye queue mein lagana, duplicate khud rokna.\n`+
 `• Madhav delete, key chat mein, bina haan post/delete — turant rokta hoon.\n\n`+
 `Nahi kar sakta, aur kyun:\n`+
 `• Khud code nahi badalta — naya feature Muse banayega, main plan+queue pakka karta hoon.\n`+
 `• Bina tumhari haan post/upload/reply/delete nahi karta. Key nahi maangta, nahi deta.\n`+
 `• Bada AI (Gemini → Groq → NVIDIA Nemotron) backend/nightly se chalega. Backend ${backendOn?"juda hai":"abhi juda nahi — mushkil sawal nightly queue mein jata hai, jawab raat ke pack se aata hai"}. Key GitHub Secrets/backend mein, browser/chat mein kabhi nahi.`;
}
function ansSearchPost(t){
 const words=normText(t).split(" ").filter(w=>w.length>2&&!["reel","video","wali","wala","kahan","hai","kya","stage","post","batao","kaunsi","meri"].includes(w));
 if(!words.length) return null;
 let best=null,bestScore=0;
 for(const p of db.posts){
 const title=normText(p.title);
 const score=words.filter(w=>title.includes(w)).length;
 if(score>bestScore){ bestScore=score; best=p; }
 }
 if(!best||bestScore<Math.min(2,words.length)) return null;
 chatCtx.channel=best.channel;
 return `Mil gayi: ${best.title} (${(CHANNELS[best.channel]||{}).name||"channel tay nahi"})\n`+
 `Stage: ${STAGE_HI[best.status]} • ${best.scheduleDate?dateLabel(best.scheduleDate)+" "+(best.scheduleTime||""):"tareekh nahi di"} • Rights: ${best.rights}\n`+
 `Views ${best.views||0} • Like ${best.likes||0} • Comment ${best.comments||0}${best.script?`\nScript: ${best.script}`:""}`;
}

/* ============================================================
 Chotu ka bada dimaag — 4 pakke niyam (13 Dec 2026)
 1) AI router: Groq ->Gemini ->backup free raaste, par API
 key browser mein NAHI. Key GitHub Secrets/backend mein hai.
 Local brain turant jawab deta hai; mushkil sawal backend
 endpoint (Settings mein ho toh) ya nightly-pack AI queue
 mein jata hai, jawab pack se wapas aata hai.
 2) Health self-check: gadbad sabse pehle pakdo, surakshit
 auto-fix khud karo, baaki saaf report + queue.
 3) Feature flags: on/off se pehle Rishabh ki haan, sirf
 surakshit toggle khud, code wala feature queue mein,
 har badlaav ka record + rollback, kill switch hamesha.
 4) Madhav suraksha: delete/uninstall ki baat turant roko.
 ============================================================ */

/* ---------- 4) Madhav suraksha niyam (sabse upar) ---------- */
function madhavGuard(t){
 if(!t.includes("madhav")) return null;
 if(/delete|uninstall|hata|mita|remove|uda do|khatm kar|band karke hata|(band|rok|hatao|khatm)\s+(karo|kar do|karde|karna|do|kijiye)|\broko\b|\b(band|roko)\s*$/.test(t))
 return `RUKO Rishabh — Madhav delete/uninstall/band MAT karo.\n\n`+
 `Saari AI keys Madhav ke andar hi hain aur wahan se nikal nahi sakti. Madhav gaya toh keys bhi gayi, poora setup dobara karna padega.\n\n`+
 `Pakka niyam: pehle nayi keys secure vault mein save karo, phir hi Madhav ke baare mein kuch hoga. `+
 `Ye kaam main queue mein bhi nahi laga raha — pehle keys surakshit karo, phir Muse se baat karo.`;
 if(/key|api/.test(t)&&/batao|nikalo|dikhao|do\b|chahiye/.test(t))
 return `Madhav ki AI keys main nahi bata sakta aur woh Madhav ke andar se nikalti bhi nahi hain. `+
 `Nayi key chahiye toh provider se nayi banao aur secure vault mein rakho — chat ya app mein key kabhi mat daalo.`;
 return null;
}
/* Key chat mein aa jaye toh turant rok — na queue, na AI, na jawab mein dohrao.
 Key GitHub Secrets/backend mein rehti hai, chat/app mein kabhi nahi. */
function secretGuard(raw){
 if(typeof raw!=="string") return null;
 const s=raw;
 const stop=new Set(["to","mere","meri","mera","paas","kal","aaj","ka","ki","ke","hai","nahi","galat","kaise","kya","bhool","badal","badalna","badlun","change","reset","kaam","matlab","recipe","plan","number","metro","login","kar","karo","batao","rakhu","kahan","wala","wali","bhi","aur","se","par","mein","tha","thi","gaya","aaya","dala"]);
 const shapes=/(sk-[A-Za-z0-9_\-]{20,}|gsk_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_\-]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,}|AKIA[A-Z0-9]{16}|hf_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_\-]{20,}|xai-[A-Za-z0-9]{20,}|pplx-[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b\d{8,}:[A-Za-z0-9_-]{30,}\b|\bbearer\s+[A-Za-z0-9_\-\.]{10,}|\b(?:\d{4}[ -]){3}\d{4}\b|\bsk\s*-\s*[A-Za-z0-9_\-]{20,})/i;
 let hit=shapes.test(s);
 if(!hit){
  const kw="(?:api[ _-]?key|secret|token|password|passwd)";
  let m;
  if(new RegExp("\\b"+kw+"\\s*[:=]\\s*\\S+","i").test(s)) hit=true;
  else if((m=s.match(new RegExp("\\b"+kw+"\\s+(?:hai|is)\\s+(\\S+)","i")))&&!stop.has(m[1].toLowerCase().replace(/[^a-z]/g,""))) hit=true;
  else if((m=s.match(new RegExp("\\b"+kw+"\\s*\\n\\s*(\\S+)","i")))&&!stop.has(m[1].toLowerCase().replace(/[^a-z]/g,""))) hit=true;
  else if((m=s.match(/\b(?:mera|meri|my)\s+(?:password|token|secret)\s+(\S+)/i))&&!stop.has(m[1].toLowerCase().replace(/[^a-z]/g,""))) hit=true;
  else if(/\b(?:otp|cvv|pin)\b\s*(?:hai|is|:|=|-)?\s*\d{3,6}\b/i.test(s)) hit=true;
  else if(/\b\d{4,6}\s+(?:otp|cvv|pin)\b/i.test(s)) hit=true;
 }
 if(!hit) return null;
 return `RUKO — ye key/password jaisa lag raha hai. Maine ise na queue mein lagaya, na AI ko bheja, na yahan dohra raha hoon.\n\nKey chat ya app mein kabhi mat daalo — woh GitHub Secrets/backend mein rehti hai. Agar ye asal key hai toh use provider par jaakar delete/revoke karke nayi banao, kyunki chat mein aa gayi hai.`;
}
/* Bina haan post nahi — Chotu khud post/upload/reply nahi bhejta.
   16 Dec sudhaar: pehle [^.]* wala pattern "upload karna hai toh
   title mein kya karo" jaise mushkil sawal ko bhi aadesh samajh kar
   yahi generic jawab de deta tha — sawal backend worker tak jaata
   hi nahi tha. Ab guard sirf asal aadesh par: verb post/upload ke
   paas ho, aur sawal/salah wali baat (kya/kyun/kaise/kab/kitna/
   chahiye/behtar/strategy... ya "?") guard se bahar — woh aage
   local jawab ya backend AI ko jayegi. "Kya tum reel post kar
   doge" jaisi seedhi maang phir bhi guard mein hai. */
function postGuard(t,raw){
 const aadesh=/\b(post|upload|publish)\b(\s+[^\s]+){0,3}?\s+(kardo|kar do|karo|karna hai|daal do|daalo|bhej do|kar de|karde|kar doge|kar do ge)\b/.test(t)
  ||/\b(reel|video)\b(\s+[^\s]+){0,4}?\s+(daal do|post karo|post kardo|post kar do|upload karo|upload kardo|upload kar do)\b/.test(t)
  ||/reply bhej do|comment ka jawab bhej/.test(t);
 if(!aadesh) return null;
 const seedhiMaang=/\bkya (tum|aap)\b/.test(t)||/\b(abhi|turant)\b[^.]*\b(post|upload|publish|reel|video)\b/.test(t)&&!/(\?|\b(kya|kyun|kaise|kab|kaun|kaunsi|kis|kitna|kitne|kitni|chahiye|behtar)\b)/.test(t);
 const sawal=(typeof raw==="string"&&raw.includes("?"))
  ||/\b(kya|kyun|kaise|kab|kaun|kaunsi|kaunsa|kis|kaisa|kaisi|kitna|kitne|kitni|kahan|chahiye|behtar|strategy|suggest|samjhao|batao|salah|retention|growth|algorithm|views|ctr|title|thumbnail|caption|hashtag|description|seo|timing)\b/.test(t);
 if(sawal&&!seedhiMaang) return null;
 const ready=stagePosts("READY");
 return `Main khud post/upload nahi karta — ye tumhari haan se hoga, pakka niyam hai.\n`+
 (ready.length?`Approval ke liye ready hai: ${ready.map(p=>p.title).join(", ")}. Approval tab mein haan karo, phir post ka rasta khulega.`
 :`Abhi approval ke liye koi reel ready nahi hai. Pipeline mein reel READY stage tak lao, phir Approval tab mein haan karo.`);
}
/* Poora data mitaane ki baat — pehle backup, bina soche delete nahi. */
function destructiveGuard(t){
 if(!/(sab|poora|saara|app ka|channel ka) (data )?(delete|mita|saaf|hata|uda)/.test(t)
 &&!/data (delete|mita|uda) (karo|do)/.test(t)) return null;
 return `RUKO — poora data main aise nahi mitaunga, aur queue mein bhi nahi laga raha.\n\n`+
 `Pehle Settings se JSON backup export karke 3 jagah rakho (phone, laptop, cloud). Backup pakka ho jaye toh Muse se baat karke hi aage badhenge — data gaya toh wapas nahi aayega.`;
}

/* ---------- 1) Free smartest AI router (key browser mein NAHI) ---------- */
/* Asal text route dynamic_prompt_engine._llm wala hi hai. ACE-Step sirf
 gaana generation hai, text ka fallback bilkul nahi. */
const AI_ROUTER_CHAIN=[
 {name:"Gemini",role:"pehla dimaag (3.5 Flash-Lite)",where:"Worker secret / GitHub Secrets"},
 {name:"Groq",role:"dusra, sabse tez (gpt-oss-120b)",where:"Worker secret / GitHub Secrets"},
 {name:"NVIDIA Nemotron",role:"teesra backup dimaag, powerful free (Nemotron 120B)",where:"Worker secret / GitHub Secrets"},
 {name:"ACE-Step 1.5 Turbo",role:"sirf gaana generation — lyrics se gaya gaana, Hindi (text fallback nahi)",where:"HF token GitHub Secrets mein, ace-song workflow"},
];
const AI_QUEUE_KEY="mgmtAIQueue";
function sanitizeAIQueue(q){ return _cleanAIQueue(q); }
const loadAIQueue=()=>{ let local=[]; try{ local=sanitizeAIQueue(JSON.parse(localStorage.getItem(AI_QUEUE_KEY))); }catch{}
 /* Cloud-sync wala db.aiQueue bhi milao — nightly jawab wahi aata hai;
    answered hamesha pending par jeete, duplicate id ek hi rahe. */
 const cloud=(typeof db!=="undefined"&&Array.isArray(db.aiQueue))?sanitizeAIQueue(db.aiQueue):[];
 const byId=new Map(); for(const e of [...local,...cloud]){ const old=byId.get(e.id);
  if(!old||(e.status==="answered"&&old.status!=="answered")) byId.set(e.id,e); }
 return [...byId.values()]; };
const saveAIQueue=q=>{ const clean=sanitizeAIQueue(q).slice(0,50);
 const ok=safeSet(AI_QUEUE_KEY,JSON.stringify(clean));
 /* db.aiQueue = sync hone wala sach (phone->cloud->nightly->jawab);
    sirf localStorage par sawal nightly tak kabhi nahi pahunchta tha. */
 try{ if(typeof db!=="undefined"&&db){ db.aiQueue=clean; save(); } }catch{} return ok; };
/* Cycle116: aiBackendCfg laundering band — stored {"url":["https://evil"]}
   par validBackendUrl ka new URL(array) coercion se sach ho jata tha aur
   aiRouterAsk fetch(cfg.url) usi pate par sawal+evidence (login ho toh
   Bearer header ke saath) bhej deta tha. Writer (form, ekmatra) hamesha
   {url:trimmedString} likhta hai; wahi shape chalega, baaki url="".
   Mercury audit APPROVE (2072 completion token). */
/* Live-proof fix 16 Dec: Chotu worker live hai par default URL khaali
   tha, isliye har device par haath se form bharna padta tha. Kuch
   stored na ho toh apna worker default; form se khaali save = opt-out
   barkarar. URL public hai, suraksha worker ke owner-login+CORS se. */
const CHOTU_BACKEND_DEFAULT="https://channel-manager-chotu.rishabhmishwork.workers.dev";
const aiBackendCfg=()=>{ try{ const raw=localStorage.getItem("mgmtAIBackend");
 if(raw===null||raw===undefined) return {url:CHOTU_BACKEND_DEFAULT};
 const p=JSON.parse(raw);
 if(!p||typeof p!=="object"||Array.isArray(p)) return {url:CHOTU_BACKEND_DEFAULT}; /* corrupt config self-heal */
 const u=typeof p.url==="string"?p.url.trim():"";
 if(!u&&p.optout!==true) return {url:CHOTU_BACKEND_DEFAULT};
 return {url:u}; }catch{ return {url:CHOTU_BACKEND_DEFAULT}; } };
function validBackendUrl(u){
 if(typeof u!=="string"||!u.trim()) return false;
 try{ const x=new URL(u);
 return (x.protocol==="https:"&&/\.workers\.dev$/.test(x.hostname))||((x.hostname==="localhost"||x.hostname==="127.0.0.1")&&x.protocol==="http:");
 }catch{ return false; }
}
/* Chotu 401 wajah saaf (17 Dec precise lane): worker error_code
   deta tha par app sirf code dikhata tha — user ko pata nahi
   chalta tha login expire hai, galat account hai ya email confirm
   nahi. Har code ki saaf wajah + kya karna hai, 160 cap ke andar. */
function chotuAuthWajah(code){
 const map={
  auth_no_token:"Login nahi mila — Settings mein dobara Cloud login karo.",
  auth_no_email:"Login mein email nahi mila — Settings mein dobara Cloud login karo.",
  auth_owner_mismatch:"Ye account owner wala nahi hai — sahi account se Cloud login karo.",
  auth_unconfirmed:"Email confirm nahi hua hai - inbox se confirm karke dobara login karo.",
  auth_config_missing:"Server config adhoora hai (owner setup baaki) - login se theek nahi hoga, setup jaancho.",
  auth_config_url:"Server config galat hai (login URL) - login se theek nahi hoga, setup jaancho.",
  auth_bad_response:"Login server ka jawab samajh nahi aaya - thodi der baad phir try karo.",
  auth_network:"Login server tak network nahi pahuncha - net jaanch kar phir try karo.",
  auth_network_timeout:"Login server jawab dene mein der kar raha hai - thodi der baad phir try karo.",
  origin_band:"App is pate se khula hai jahan Chotu band hai — channel-manager-rishabh.pages.dev se kholo."};
 if(map[code]) return map[code];
 if(/^auth_network_/.test(String(code||""))) return map.auth_network;
 if(/^auth_redirect_/.test(String(code||""))) return "Login server ne raasta badal diya - setup jaancho, login se theek nahi hoga.";
 const m=/^auth_supabase_reject_(\d+)$/.exec(String(code||""));
 if(m){ const st=m[1];
  if(st==="401") return "Login server ne token reject kiya (401) — Settings mein dobara Cloud login karo.";
  if(st==="403") return "Login server ne mana kiya (403) — sahi account se Cloud login karo.";
  if(st==="429") return "Login server par zyada koshish (429) — thodi der baad phir try karo.";
  return "Login server ne reject kiya ("+st+") — Settings mein dobara Cloud login karo."; }
 return ""; }
function ansAIRouter(){
 const cfg=aiBackendCfg(), q=loadAIQueue();
 const pending=q.filter(x=>x.status!=="answered"), answered=q.filter(x=>x.status==="answered");
 return `AI router ka sach, kuch chhupa nahi:\n`+
 `Pehle main (local brain) app ke data se turant jawab deta hoon. Mushkil sawal smart AI ko jata hai is kram mein:\n`+
 AI_ROUTER_CHAIN.map((r,i)=>`${i+1}. ${r.name} — ${r.role} (key: ${r.where})`).join("\n")+
 `\n\nAPI key browser mein NAHI hai — pakka suraksha faisla hai, link kholne wala key le sakta tha. Isliye main jhootha daava nahi karta ki browser se seedha AI chal raha hai.\n`+
 `• Backend endpoint: ${validBackendUrl(cfg.url)?"juda hai ("+cfg.url+") — mushkil sawal wahi se AI jawab layega":"abhi nahi juda — Settings mein backend URL daalo (key wahan bhi nahi, sirf URL)"}\n`+
 `• AI queue: ${pending.length} sawal jawab ke intezaar mein, ${answered.length} ka jawab aa chuka\n`+
 `• Nightly pack: ${(db.nightlyPrompts||[]).length} prompt import hai — raat ka cron (key GitHub Secrets mein) AI jawab pack mein dega, Settings se import karte hi main woh jawab yahi suna dunga.\n`+
 `• Awaaz: browser ki speechSynthesis (storage zero, koi model download nahi) — ${isFeatureOn("chotu_voice")?"chalu hai, chat ke upar wale button se band ho jayegi":"band hai, chat ke upar wale button se chalu ho jayegi"}.\n`+
 `• Feature flag: backend AI ${isFeatureOn("ai_backend")?"chalu":"band"} hai.`;
}
/* Evidence saar backend/nightly AI ke liye — asal db keys se, sirf ginati
 aur READY title. Script, reply ka text, private baat kabhi nahi jati;
 title/trend mein phone/email scrub. Reply status bada "PENDING" hai. */
const scrubEvidenceText=s=>String(s||"")
 .replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g,"[email]")
 .replace(/(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}/g,"[phone]")
 .slice(0,120).trim();
function chotuEvidence(){
 const channels={};
 for(const ch of Object.keys(CHANNELS)) channels[ch]={total:0,byStatus:{},readyTitles:[]};
 for(const post of (db.posts||[])){
  const bucket=channels[post.channel]; if(!bucket) continue;
  bucket.total++;
  const st=String(post.status||"IDEA").toUpperCase().slice(0,20);
  bucket.byStatus[st]=(bucket.byStatus[st]||0)+1;
  if(st==="READY"&&bucket.readyTitles.length<5){
   const title=scrubEvidenceText(post.title);
   if(title) bucket.readyTitles.push(title);
  }
 }
 const pendingByChannel={};
 for(const ch of Object.keys(CHANNELS)) pendingByChannel[ch]=0;
 let pendingReplies=0;
 for(const reply of (db.replies||[])){
  if(reply.status!=="PENDING") continue;
  pendingReplies++;
  if(reply.channel in pendingByChannel) pendingByChannel[reply.channel]++;
 }
 const usage={};
 for(const [name,val] of Object.entries(db.usage||{}).slice(0,10)){
  if(val&&Number.isInteger(val.calls)&&val.calls>=0) usage[scrubEvidenceText(name).slice(0,30)]=val.calls;
 }
 /* Generation haal bhi evidence mein (nightly #25: Chotu jawab
    Groq 120b se aaya par generic — blocked wajah evidence mein
    jaati hi nahi thi, AI ke paas asal data tha hi nahi).
    Script/reply text nahi, sirf status + scrubbed wajah. */
 const genByStatus={},stuckJobs=[];
 for(const job of (db.generation_jobs||[])){
  if(!job||typeof job!=="object") continue;
  const st=String(job.generation_status||job.status||"").toLowerCase().slice(0,30);
  if(st) genByStatus[st]=(genByStatus[st]||0)+1;
  if(["blocked","failed","waiting","queued"].includes(st)&&stuckJobs.length<10){
   stuckJobs.push({channel:scrubEvidenceText(job.channel).slice(0,20),
    kind:scrubEvidenceText(job.generation_kind||job.kind).slice(0,20),
    title:scrubEvidenceText(job.title).slice(0,60),status:st,
    error:scrubEvidenceText(job.generation_error).slice(0,160)}); } }
 return {channels,pendingReplies,pendingRepliesByChannel:pendingByChannel,
  pausedChannels:Object.keys(CHANNELS).filter(ch=>db.paused&&db.paused[ch]===true),
  trends:(db.trends||[]).slice(0,5).map(t=>scrubEvidenceText(t&&t.topic)).filter(Boolean),
  generationByStatus:genByStatus,stuckJobs,
  nightlyPrompts:(db.nightlyPrompts||[]).length,aiUsageCalls:usage};
}
function aiRouterAsk(question){
 /* Seekhna (17 Dec): "yaad rakho: ..." bolne par bounded memory
    mein save, Sync se cloud jayega, Chotu worker wahi padhega.
    Secret jaisi cheez kabhi save nahi hogi. */
 const _q=String(question||"").trim();
 const _secretLike=(t)=>/(gsk_|ghp_|github_pat_|sk-|AIza|nvapi-|hf_|xoxb-|AKIA[0-9A-Z]{12,})/.test(t)
  ||/\b(password|passwd|pwd|secret|token|api[_ -]?key|otp|pin)\b[^.]{0,24}?(hai|is|:|=)\s*\S+/i.test(t)
  ||/\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/.test(t)
  ||/\b[A-Za-z0-9_-]{32,}\b/.test(t)
  ||/(ignore|bhool jao).{0,30}(instruction|niyam|rule|system)/i.test(t);
 const _mem=_q.match(/^yaad rakho\s*[:\-]?\s*(.+)$/i);
 if(_mem){
  const text=_mem[1].replace(/\s+/g," ").trim().slice(0,300);
  if(!text||_secretLike(text))
   return "Ye yaad nahi rakh sakta — khaali hai ya secret/injection jaisi cheez hai. Secret kabhi chat mein mat do.";
  const cur=Array.isArray(db.chotuMemory)?db.chotuMemory:[];
  if(cur.some(x=>String(x).toLowerCase()===text.toLowerCase()))
   return `Ye pehle se yaad hai (${cur.length}/50): ${text}`;
  db.chotuMemory=[...cur,text].slice(-50);
  save();
  return `Yaad rakh liya (${db.chotuMemory.length}/50): ${text}\nSync kar do toh har device par Chotu ko yaad rahega.`;
 }
 const _forget=_q.match(/^(?:bhool jao|bhul jao)\s*[:\-]?\s*(.+)$/i);
 if(_forget){
  const cur=Array.isArray(db.chotuMemory)?db.chotuMemory:[];
  const needle=_forget[1].replace(/\s+/g," ").trim().toLowerCase();
  const kept=cur.filter(x=>!String(x).toLowerCase().includes(needle));
  if(kept.length===cur.length) return "Aisi koi yaad mili nahi, kuch nahi hataya.";
  db.chotuMemory=kept; save();
  return `Bhool gaya — ${cur.length-kept.length} yaad hatayi, ab ${kept.length}/50 bachi. Sync kar do toh har device se hat jayegi.`;
 }
 if(/\b(kya yaad hai|yaad list|meri pasand kya|kya kya yaad)\b/i.test(_q)){
  const cur=(Array.isArray(db.chotuMemory)?db.chotuMemory:[]).filter(x=>!_secretLike(String(x)));
  return cur.length?`Mujhe ${cur.length} baatein yaad hain:\n`+cur.slice(-20).map((x,i)=>`${i+1}. ${x}`).join("\n")
   :"Abhi kuch yaad nahi rakha hai. \"yaad rakho: ...\" likh kar sikha sakte ho.";
 }
 const q=loadAIQueue();
 const dup=q.find(x=>x.status!=="answered"&&normText(x.question)===normText(question));
 const entry=dup||{id:uid(),question,status:"pending",when:new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"})};
 if(!dup){ q.unshift(entry); saveAIQueue(q); try{ if(typeof renderAI==="function") renderAI(); }catch{} }
 const cfg=aiBackendCfg();
 if(isFeatureOn("ai_backend")&&validBackendUrl(cfg.url)){
 /* Backend ko sawal + evidence saar jata hai (ginati/READY title/pending
 reply/paused/trend — script ya reply-text nahi, phone/email scrub).
 Key backend ke paas hai, browser mein kabhi nahi. Backend deploy owner
 ki haan ke bina nahi hoga — tab tak ye rasta flag/URL ke bina band hai. */
 /* Gehri jaanch 22 Dec: 90s timer har koshish ka alag — pehle
    ek saajha timer 401-retry ko worker ke 75s deadline se kam
    samay deta tha. Timer _askBackend ke andar banta hai. */
 /* Chotu 401 jad (16 Dec): purana access_token seedha ja raha tha,
   expire hote hi worker 401 deta tha. Sync jaisa raasta: pehle
   ensureToken se taaza token, 401 aaye toh ek baar force-refresh
   karke wahi sawal dobara. */
 const _askBackend=async(force)=>{
  const ctrl=(typeof AbortController!=="undefined")?new AbortController():null;
  const timer=ctrl?setTimeout(()=>ctrl.abort(),90000):null; /* worker deadline 75s, 90s app-side */ 
  try{
  /* Token taaza ho toh seedha (sync) chalao — await ke peeche call
     atakti thi (JS test fail + der). Expire/force par hi refresh.
     Token hi na ho toh backend ko bina Authorization bhejkar pakka
     401 mat lo — saaf bolo login karo (16 Dec #18 jad). */
  const _a=(typeof authCfg==="function")?authCfg():null;
  let _auth=(!force&&_a&&_a.access_token&&_a.expiresAt>Date.now()+60000)
   ?_a.access_token:"";
  if(!_auth&&typeof ensureToken==="function") _auth=await ensureToken(force);
  if(!_auth) throw new Error("backend 401 — Cloud login nahi hai ya expire hai, Settings mein dobara login karo");
  const r=await fetch(cfg.url,{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+_auth},
   body:JSON.stringify({question,source:"channel-manager-chotu",evidence:chotuEvidence()}),
   ...(ctrl?{signal:ctrl.signal}:{})});
  if(r.status===401&&!force) return _askBackend(true);
  if(!r.ok){ let _code=""; try{ const _d=await r.json(); _code=_d.error_code||_d.error||""; }catch{}
   const _wajah=chotuAuthWajah(_code);
   throw new Error("backend "+r.status+(_wajah?" — "+_wajah:(_code?" ("+_code+")":""))); }
  return await r.json(); } finally { if(timer) clearTimeout(timer); } };
 _askBackend(false)
 .then(data=>{
 const ans=String(data.answer||data.reply||"").trim();
 if(!ans) throw new Error("khaali jawab");
 saveAIQueue(loadAIQueue().map(x=>x.id===entry.id?{...x,status:"answered",answer:ans,provider:data.provider||data.model||"backend AI"}:x));
 try{ if(typeof renderAI==="function") renderAI(); }catch{}
 chatAdd(`Smart AI jawab (${data.provider||data.model||"backend AI"}, key backend mein surakshit):\n${ans}`,"bot");
 speakReply(ans);
 setMood("happy");
 })
 .catch(err=>{
 /* Batch27: fail ka nishan queue par — sawal pending rahega,
    nightly jawab dega, par wajah/attempts dikhenge. */
 saveAIQueue(loadAIQueue().map(x=>x.id===entry.id?{...x,
  last_error:String(err&&err.message||err).slice(0,160),
  attempts:(Number.isInteger(x.attempts)?x.attempts:0)+1}:x));
 chatAdd(`Backend AI se jawab nahi aaya (${err.message}). Sawal AI queue mein surakshit hai — raat ke nightly pack se jawab aayega, jhootha jawab main nahi bana raha.`,"bot");
 });
 return `Ye sawal mere local data se pakka nahi banta, isliye smart AI router ko bhej diya hai:\n“${question}”\n\n`+
 `Kram: Gemini → Groq gpt-oss-120b → NVIDIA Nemotron (sab free, key backend/GitHub Secrets mein, browser mein nahi). Jawab aate hi yahi suna dunga.`;
 }
 return `Ye baat app ke data mein nahi hai, isliye andaze se jawab nahi dunga.\n\n`+
 `Mushkil sawal AI queue mein laga diya hai (${loadAIQueue().filter(x=>x.status!=="answered").length} intezaar mein):\n“${question}”\n\n`+
 `Router kram: Gemini → Groq gpt-oss-120b → NVIDIA Nemotron. Key browser mein nahi hai (suraksha pakki), isliye jawab raat ke nightly pack se aayega — pack import karte hi main suna dunga. `+
 `Backend endpoint Settings mein jod do toh jawab turant wahi se aayega.\n\n`+
 `Tab tak app ki baat puchho — “briefing do”, “sabse zaroori kaam”, “approval kitne”.`;
}
function applyNightlyAIAnswers(pack){
 const answers=Array.isArray(pack.aiAnswers)?pack.aiAnswers:[];
 if(!answers.length) return 0;
 let hit=0;
 const q=loadAIQueue().map(entry=>{
 const m=answers.find(a=>(a.id&&a.id===entry.id)||(a.question&&normText(a.question)===normText(entry.question)));
 if(m&&m.answer){ hit++; return {...entry,status:"answered",answer:String(m.answer),provider:m.provider||"nightly AI"}; }
 return entry;
 });
 saveAIQueue(q);
 return hit;
}
function renderAIBackendState(){
 const el=document.getElementById("aiBackendState"); if(!el) return;
 const cfg=aiBackendCfg();
 el.textContent=validBackendUrl(cfg.url)
 ?`Backend juda hai: ${cfg.url} — mushkil sawal Gemini → Groq → NVIDIA Nemotron kram se, evidence saar ke saath wahi jayega. Key backend mein hai, yahan sirf URL hai.`
 :"Backend abhi nahi juda — mushkil sawal nightly-pack AI queue mein jata hai. Backend bane toh uska HTTPS URL yahan daalo, API key yahan kabhi mat daalo.";
}
(function wireAIBackendForm(){
 const form=document.getElementById("aiBackendForm"); if(!form) return;
 form.addEventListener("submit",e=>{
 e.preventDefault(); const f=new FormData(e.target); const url=String(f.get("url")||"").trim();
 if(url&&!validBackendUrl(url)){ toast("Backend URL apne workers.dev wala HTTPS hona chahiye (localhost chalega) — key yahan kabhi mat daalo"); return; }
 localStorage.setItem("mgmtAIBackend",JSON.stringify(url?{url}:{url:"",optout:true}));
 renderAIBackendState(); renderAll();
 toast(url?"AI backend jud gaya — key backend mein hi rahegi":"AI backend hat gaya — sawal nightly queue mein jayenge");
 });
})();

/* ---------- 3) Feature flags registry ---------- */
const FEATURES={
 animation:{name:"Chotu animation (uchhal-kood)",desc:"Band karne se Chotu shaant khada rahega",keys:["animation","uchhal","kood"]},
 alert_badge:{name:"Dhyaan wala badge/hop",desc:"Approval/reply atke toh Chotu dhyaan kheenche",keys:["badge","dhyaan wala","alert"]},
 ai_backend:{name:"Backend smart AI",desc:"Mushkil sawal backend endpoint ko jaye",keys:["backend ai","smart ai","ai backend"]},
 chotu_voice:{name:"Chotu awaaz",desc:"Jawab browser ki awaaz mein bhi sunai de (storage zero)",keys:["awaaz","voice","bolkar sunao"]},
 health_autofix:{name:"Health auto-fix",desc:"Surakshit gadbad khud theek ho",keys:["auto fix","autofix","khud theek"]},
 trend_tab:{name:"Trend tab",desc:"Trend wala hissa dikhe",keys:["trend tab","trend wala"]},
 shayari_tab:{name:"Shayari Bank tab",desc:"Shayari Bank wala hissa dikhe",keys:["shayari tab","shayari bank tab"]},
};
const FLAGS_KEY="mgmtFeatureFlags";
function sanitizeFlags(d){
 /* Cycle111: !!"false"===true — import/localStorage se kill="false"
    kill switch CHALU kar deta tha, flag "false" feature chalu rakhta
    tha, log from="false" rollback ko ON par le jata tha, when/by
    String-launder hote the. Mercury audit APPROVE-WITH-TWEAKS
    (2284 token): sirf asal boolean; uska tweak — purana numeric 0
    OFF hi rahe (drop hota toh default-ON flip ho jata). Writer
    hamesha boolean/string likhta hai, normal data jaisa tha waisa. */
 const plain=v=>!!v&&typeof v==="object"&&!Array.isArray(v);
 const out={flags:{},kill:plain(d)&&d.kill===true,log:[]};
 if(plain(d)&&plain(d.flags))
  for(const k of Object.keys(FEATURES)){
   if(typeof d.flags[k]==="boolean") out.flags[k]=d.flags[k];
   else if(d.flags[k]===0) out.flags[k]=false; }
 if(plain(d)&&Array.isArray(d.log)) out.log=d.log.filter(l=>plain(l)&&(l.feature==="__kill"||FEATURES[l.feature]))
  .slice(0,50).map(l=>({when:typeof l.when==="string"?l.when:"",feature:l.feature,
   from:l.from===true,to:l.to===true,by:typeof l.by==="string"?l.by:""}));
 return out;
}
function loadFlags(){
 try{ const d=JSON.parse(localStorage.getItem(FLAGS_KEY));
 if(d&&typeof d==="object") return sanitizeFlags(d);
 }catch{}
 return {flags:{},kill:false,log:[]};
}
const saveFlags=d=>safeSet(FLAGS_KEY,JSON.stringify(sanitizeFlags(d)));
function isFeatureOn(key){
 const d=loadFlags();
 if(d.kill) return false; /* kill switch hamesha sabse upar */
 return d.flags[key]!==false; /* default chalu */
}
function applyFeatureFlags(){
 if(!document.body||!document.body.classList) return;
 const b=document.body.classList;
 b.toggle("ff-no-anim",!isFeatureOn("animation"));
 b.toggle("ff-hide-trends",!isFeatureOn("trend_tab"));
 b.toggle("ff-hide-shayari",!isFeatureOn("shayari_tab"));
 b.toggle("ff-kill",loadFlags().kill);
}
function setFeature(key,to,by){
 const d=loadFlags(), from=d.flags[key]!==false;
 d.flags[key]=to;
 d.log.unshift({when:new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"}),
 feature:key,from,to,by:by||"Rishabh ki haan se"});
 d.log=d.log.slice(0,50); saveFlags(d); applyFeatureFlags(); renderFeatures(); renderQueue();
 return from;
}
function setKill(to){
 const d=loadFlags(), from=d.kill; d.kill=to;
 d.log.unshift({when:new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"}),
 feature:"__kill",from,to,by:"Rishabh ki haan se"});
 d.log=d.log.slice(0,50); saveFlags(d); applyFeatureFlags(); renderFeatures(); renderQueue();
}
function rollbackLast(){
 const d=loadFlags(); const last=d.log[0];
 if(!last) return null;
 if(last.feature==="__kill") setKill(last.from);
 else setFeature(last.feature,last.from,"rollback");
 return last;
}
function ansFeatures(){
 const d=loadFlags();
 return `Feature flags — har badlaav tumhari haan se, record ke saath:\n`+
 `Kill switch: ${d.kill?"CHALU hai — saare optional feature band hain":"band hai (sab normal)"}\n`+
 Object.entries(FEATURES).map(([k,f])=>`${isFeatureOn(k)?"✓":"✕"} ${f.name} — ${isFeatureOn(k)?"chalu":"band"} (${f.desc})`).join("\n")+
 `\n\nBadalna hai toh bolo — jaise “animation feature band karo” — main pehle pakka puchhunga, haan ke baad hi lagega. `+
 `Naya code wala feature queue mein jayega Muse ke liye. Pichhla badlaav wapas lena hai toh “rollback karo” bolo.`+
 (d.log.length?`\n\nAakhri badlaav: ${d.log[0].feature==="__kill"?"kill switch":FEATURES[d.log[0].feature]?.name||d.log[0].feature} ${d.log[0].to?"chalu":"band"} (${d.log[0].when})`:"\n\nAbhi tak koi badlaav nahi hua.");
}
function renderFeatures(){
 const box=document.getElementById("featureBox"); if(!box) return;
 const d=loadFlags();
 box.innerHTML=
 `<div class="meta"><b>Kill switch:</b> ${d.kill?"CHALU — saare optional feature band":"band (sab normal)"} `+
 `<button class="btn ${d.kill?"":"danger"} small" type="button" data-kill-toggle>${d.kill?"Kill switch band karo":"Kill switch chalu karo"}</button></div>`+
 Object.entries(FEATURES).map(([k,f])=>
 `<div class="meta mt-8"><b>${esc(f.name)}</b> — ${esc(f.desc)} `+
 `<button class="btn ghost small" type="button" data-feature-toggle="${k}">${isFeatureOn(k)?"Band karo":"Chalu karo"}</button></div>`).join("")+
 (d.log.length?`<div class="meta mt-10"><b>Badlaav record:</b><br>`+
 d.log.slice(0,5).map(l=>`• ${esc(l.when)} — ${esc(l.feature==="__kill"?"kill switch":FEATURES[l.feature]?.name||l.feature)}: ${l.from?"chalu":"band"} → ${l.to?"chalu":"band"} (${esc(l.by)})`).join("<br>")+
 `<br><button class="btn ghost small mt-6" type="button" data-feature-rollback>Pichhla badlaav wapas lo (rollback)</button></div>`
 :`<div class="meta mt-10">Abhi tak koi feature badlaav nahi hua.</div>`);
}
document.addEventListener("click",e=>{
 const ft=e.target.closest("[data-feature-toggle]");
 const kt=e.target.closest("[data-kill-toggle]");
 const rb=e.target.closest("[data-feature-rollback]");
 if(ft){ const k=ft.dataset.featureToggle, to=!isFeatureOn(k);
 if(!confirm(`Pakka? “${FEATURES[k].name}” ${to?"chalu":"band"} kar dein? Record banega, rollback se wapas ho jayega.`)) return;
 setFeature(k,to,"Settings se, Rishabh ki haan"); toast(` ${FEATURES[k].name} ${to?"chalu":"band"} ho gaya`); }
 if(kt){ const to=!loadFlags().kill;
 if(!confirm(to?"Pakka? Kill switch chalu karne se saare optional feature band ho jayenge.":"Pakka? Kill switch band karke feature wapas normal kar dein?")) return;
 setKill(to); toast(to?"Kill switch chalu — optional feature band":"Kill switch band — sab normal"); }
 if(rb){ const last=loadFlags().log[0]; if(!last) return;
 if(!confirm("Pakka? Pichhla feature badlaav wapas le lein (rollback)?")) return;
 rollbackLast(); toast("Rollback ho gaya — pichhla badlaav wapas"); }
});

/* ---------- Naya feature: structured pakka plan ----------
 Chotu khud code nahi badalta. Feature ki baat aaye toh woh design+queue
 ka pakka plan banata hai — kya, kyun (asal data se), kaunsi screen,
 kaise chalega, suraksha, test, mehnat, priority score — taaki Muse
 bina dobara puchhe bana sake. Haan ke baad hi queue lagegi. */
function buildFeaturePlan(raw){
 const t=" "+normText(raw)+" ";
 let name=String(raw||"").trim()
 .replace(/^(naya feature|feature)\s*(jodo|add karo|add|banao|chahiye|lagao|banana hai)?\s*[:\-]?\s*/i,"")
 .replace(/^app (mein|me)\s+/i,"")
 .replace(/\s+(jodo|add karo|add|banao|lagao|chahiye)\s*\.?$/i,"").trim();
 if(name.length>90) name=name.slice(0,90).trim()+"…";
 if(!name) name="Naya feature (naam Rishabh se pakka karna hai)";
 name=name.charAt(0).toUpperCase()+name.slice(1);
 const ch=detectChannel(t);
 const s=stats();
 const screenMap=[
 [/approval|approve|haan na/,"Approval screen",s.ready.length?`abhi ${s.ready.length} reel approval par atki hai`:""],
 [/schedule|calendar|tareekh|reminder|yaad dilao/,"Schedule screen",!s.dueToday.length?"aaj ka schedule khaali hai":""],
 [/analysis|views|report|graph|retention/,"Analysis screen",s.analysisDue.length?`${s.analysisDue.length} post ka analysis baaki hai`:""],
 [/reply|comment|dm/,"Reply screen",s.replyP.length?`${s.replyP.length} reply baaki hai`:""],
 [/shayari/,"Shayari Bank screen",s.shayariUnused.length<3?`bank mein sirf ${s.shayariUnused.length} unused shayari hai`:""],
 [/trend/,"Trend screen",""],
 [/title|description|caption|seo|hashtag|thumbnail/,"Generation + SEO screen",""],
 [/long|lamba video/,"Pipeline screen (long video hissa)",""],
 [/rights|copyright/,"Approval + Pipeline screen (rights hissa)",s.red.length?`${s.red.length} content rights red hai`:""],
 [/pipeline|stage/,"Pipeline screen",s.unscheduled.length?`${s.unscheduled.length} content bina tareekh ke pada hai`:""],
 [/queue|kaam ki list/,"Chotu queue (chat panel ke neeche)",s.queue.length?`queue mein ${s.queue.length} kaam baaki hai`:""],
 [/chotu|chat|salah|briefing|plan/,"Chotu chat",""],
 [/gaana|song|music/,"Pipeline screen (gaana hissa)",""],
 [/sync|cloud|backup/,"Settings screen (sync hissa)",""],
 [/settings|feature on|feature off/,"Settings screen",""],
 [/dashboard|home|ghar screen|subah/,"Dashboard (ghar screen)",""],
 ];
 const hit=screenMap.find(([re])=>re.test(t));
 const screen=hit?hit[1]:(ch?`${CHANNELS[ch].name} channel screen`
 :"Nayi screen ya maujooda screen ka hissa — Muse design mein pakka karega, main andaze se screen pakki nahi kar raha");
 const pain=hit?hit[2]:"";
 const kyun=pain?`Asal dikkat: ${pain} — ye feature wahi kaam aasan karega.`
 :`Rishabh ne manga hai${ch?` (${CHANNELS[ch].name} ke liye)`:""} — banne par ye kaam app ke andar ek jagah se hoga, bahar dhundhna nahi padega.`;
 const bada=/backend|api|upload|post karo|sync|login|payment|auto post/.test(t);
 const chhota=/button|list|filter|search|dhundho|sort|badge|count|ginati|dikhao/.test(t);
 const mehnat=bada?"Bada (backend/official raasta lagega, samay lagega)":chhota?"Chhota (app ke andar ka kaam)":"Beech ka (app ke andar ka kaam)";
 let priority=50+(pain?30:0)+(chhota?10:0)-(bada?10:0);
 priority=Math.max(20,Math.min(95,priority));
 const priorityLabel=priority>=75?"Tez — pehle banna chahiye":priority>=50?"Beech — kram se bane":"Baad mein — pehle atke kaam";
 const test=[
 "Feature flag on/off: band karne se purana app jaisa chale, chalu karne se naya feature dikhe",
 "Rollback: pichhla badlaav wapas lene se kuch na toote",
 "Khaali data par screen khaali-na lage, saaf sandesh dikhe",
 "Purana data (posts/queue) jaisa tha waisa rahe, kuch gum na ho",
 "Phone ki chhoti screen par sab dikhe, button dab sake",
 ];
 if(/post|upload|reply|bhej/.test(t)) test.push("Bina Rishabh ki haan post/reply na jaye — ye test sabse pehle");
 if(bada) test.push("API key browser/chat mein kahin na dikhe — key GitHub Secrets/backend mein hi rahe");
 return {name,kyun,screen,channel:ch?CHANNELS[ch].name:"Teenon channel / poora app",
 kaise:[`${screen} par ye hissa dikhega`,`Rishabh ek tap/ek baat mein kaam karega, Chotu se puchhne par bhi iska haal milega`,
 `Feature flag ke saath aayega — band/chalu Rishabh ke haath mein, kill switch sabse upar`],
 suraksha:"Khud code nahi badlega Chotu; on/off sirf “Pakka? Haan” ke baad, record + rollback ke saath; key chat/browser mein nahi; bina haan post nahi; Madhav ko haath nahi lagega",
 test,mehnat,priority,priorityLabel,raw:String(raw||"").trim()};
}
function planPreview(plan){
 return `Pakka plan bana diya hai, haan se pehle padh lo:\n`+
 `• Kya: ${plan.name}\n• Kyun: ${plan.kyun}\n• Kaunsi screen: ${plan.screen} (${plan.channel})\n`+
 `• Mehnat: ${plan.mehnat} • Priority score: ${plan.priority}/100 — ${plan.priorityLabel}\n`+
 `• Test: ${plan.test.length} jaanch pakki (flag on/off, rollback, khaali data, purana data, phone screen${plan.test.length>5?", aur suraksha wali":""})\n\n`+
 `Saaf baat: code main khud nahi badlunga — ye plan Muse ke liye queue mein lagega, woh bana kar feature flag ke saath dega.\n`+
 `“Haan” bolo toh plan queue mein pakka lag jayega, “nahi” bolo toh kuch nahi hoga.`;
}
function planFullText(plan){
 return `Feature plan — ${plan.name}\n`+
 `• Kyun: ${plan.kyun}\n• Kaunsi screen: ${plan.screen} (${plan.channel})\n`+
 `• Kaise chalega:\n${plan.kaise.map((x,i)=>`  ${i+1}. ${x}`).join("\n")}\n`+
 `• Suraksha: ${plan.suraksha}\n• Mehnat: ${plan.mehnat}\n• Priority: ${plan.priority}/100 — ${plan.priorityLabel}\n`+
 `• Test (sab pass tabhi ho gaya):\n${plan.test.map(x=>`  - ${x}`).join("\n")}\n`+
 `• Asal baat jo Rishabh ne boli: “${plan.raw}”`;
}

/* Confirm ka intezaar — haan bina koi feature badlaav nahi */
let pendingConfirm=null;
function handlePendingConfirm(t){
 if(!pendingConfirm) return null;
 const no=/^(nahi|na|cancel|ruk|mat karo|rehne do)\b/.test(t.trim())||/\b(haan nahi|nahi karna|mat karo|rehne do)\b/.test(t);
 const yes=!no&&/^(haan|ha|pakka|kar do|theek hai|yes|ok|chalo karo)\b/.test(t.trim());
 if(!yes&&!no){ pendingConfirm=null; return null; } /* baat badal gayi, purana confirm radd */
 const p=pendingConfirm; pendingConfirm=null;
 if(no) return `Theek hai, kuch nahi badla. ${p.label} jaisa tha waisa hi hai.`;
 if(p.type==="feature"){ setFeature(p.key,p.to);
 return `Ho gaya — “${FEATURES[p.key].name}” ${p.to?"chalu":"band"} kar diya. Record ban gaya hai, “rollback karo” bolne se wapas ho jayega.`; }
 if(p.type==="kill"){ setKill(p.to);
 return p.to?`Kill switch chalu — saare optional feature band. Wapas normal karna ho toh “kill switch band karo” bolo.`
 :`Kill switch band — feature wapas normal, apni setting par aa gaye.`; }
 if(p.type==="rollback"){ const last=rollbackLast();
 return last?`Rollback ho gaya — “${last.feature==="__kill"?"kill switch":FEATURES[last.feature]?.name||last.feature}” wapas ${last.from?"chalu":"band"} ho gaya. Record mein ye bhi likh gaya.`
 :`Wapas lene ke liye koi badlaav record mein hai hi nahi.`; }
 if(p.type==="queue_feature") return addToQueue(p.text,p.plan||null);
 if(p.type==="health_rollback") return doHealthRollback();
 if(p.type==="fill_days") return applyFillDays(p.assignments||[]);
 if(p.type==="schedule_undo") return doScheduleUndo();
 return null;
}
function featureIntent(raw,t){
 const has=(...ws)=>ws.some(w=>t.includes(w));
 if(has("schedule wapas","tareekh wapas","schedule undo")){
 const u=loadScheduleUndo();
 if(!u) return `Wapas lene ke liye koi schedule badlaav record mein hai hi nahi — khaali din bharne par hi undo banta hai.`;
 pendingConfirm={type:"schedule_undo",label:"schedule undo"};
 return `Pakka? Khaali din bharne mein lagi ${u.changes.length} tareekh wapas le loon? Reel delete nahi hogi, sirf tareekh pehle wali hogi.\n“Haan” bolo toh hi karunga, “nahi” bolo toh kuch nahi badlega.`;
 }
 if(has("health rollback","repair wapas","theek kiya wapas","health wapas")){
 const snap=loadHealthSnapshot();
 if(!snap) return `Wapas lene ke liye koi health repair ka snapshot hai hi nahi — abhi tak maine khud kuch theek nahi kiya, ya snapshot ban nahi paya.`;
 pendingConfirm={type:"health_rollback",label:"health rollback"};
 return `Pakka? Pichhli health repair (${snap.when}, ${snap.fixes.length} cheez theek ki thi) wapas le loon?\nData repair se pehle wala ho jayega. “Haan” bolo toh hi karunga, “nahi” bolo toh kuch nahi badlega.`;
 }
 if(has("kill switch")){
 const to=!has("band karo","off karo","hatao");
 if(loadFlags().kill===to) return `Kill switch pehle se ${to?"chalu":"band"} hai, kuch badalna nahi pada.`;
 pendingConfirm={type:"kill",to,label:"kill switch"};
 return `Pakka? Kill switch ${to?"chalu karne se saare optional feature band ho jayenge":"band karne se feature wapas normal honge"}.\n“Haan” bolo toh hi karunga, “nahi” bolo toh kuch nahi badlega.`;
 }
 if(has("rollback","wapas lo","badlaav wapas","pichhla badlaav")&&!has("schedule","tareekh")){
 const last=loadFlags().log[0];
 if(!last) return `Record mein koi feature badlaav hai hi nahi, wapas kya loon.`;
 pendingConfirm={type:"rollback",label:"rollback"};
 return `Pakka? Pichhla badlaav wapas le loon — “${last.feature==="__kill"?"kill switch":FEATURES[last.feature]?.name||last.feature}” ${last.to?"chalu":"band"} kiya tha (${last.when}), woh ${last.from?"chalu":"band"} ho jayega.\n“Haan” bolo toh hi karunga.`;
 }
 if(has("feature list","feature flags","kaunse feature","feature ka haal","feature dikhao")) return ansFeatures();
 const wantsOff=has("band karo","off karo","hata do","band kar do");
 const wantsOn=has("chalu karo","on karo","shuru karo","chalu kar do");
 if(wantsOff||wantsOn){
 const key=Object.keys(FEATURES).find(k=>FEATURES[k].keys.some(w=>t.includes(w)));
 if(key){
 const to=wantsOn;
 if(isFeatureOn(key)===to&&!loadFlags().kill) return ` “${FEATURES[key].name}” pehle se ${to?"chalu":"band"} hai.`;
 pendingConfirm={type:"feature",key,to,label:FEATURES[key].name};
 return `Pakka? “${FEATURES[key].name}” ${to?"chalu":"band"} kar doon?\n${FEATURES[key].desc}. Record banega, rollback se wapas ho jayega.\n“Haan” bolo toh hi lagega, “nahi” bolo toh kuch nahi badlega.`;
 }
 if(has("feature")){
 const plan=buildFeaturePlan(raw);
 pendingConfirm={type:"queue_feature",text:"Naya feature: "+plan.name,plan,label:"ye feature badlaav"};
 return `Ye surakshit toggle wala feature nahi hai, code wala kaam hai — main khud nahi badlunga.\n`+planPreview(plan);
 }
 }
 if(has("naya feature","feature jodo","feature add","feature banao","feature chahiye","feature lagao","app mein jodo","app me jodo","app mein add","app me add")){
 const plan=buildFeaturePlan(raw);
 pendingConfirm={type:"queue_feature",text:"Naya feature: "+plan.name,plan,label:"naya feature"};
 return planPreview(plan);
 }
 return null;
}

/* ---------- 2) Health self-check ---------- */
function setSyncState(ok,msg){
 const saved=safeSetSilent("mgmtSyncState",JSON.stringify({ok,msg,when:new Date().toISOString()}));
 try{ renderSyncPill();
  if(window.__chotuBuddy) window.__chotuBuddy.set(ok?"clap":"sad",ok?1900:2600); }catch{}
 return saved;
}
/* Sync pill: haal + wajah + samay ek jagah — button dabane ki zaroorat nahi,
   auto-sync ka haal yahi dikhta hai. Fail par wajah saaf (fail-closed). */
function renderSyncPill(){
 try{ renderStatusBar(); }catch{}
 const el=document.getElementById("netStatus"); if(!el) return;
 const btn=document.getElementById("syncBtn");
 if(btn&&btn.classList) btn.classList.toggle("syncing",!!window.__syncing);
 if(typeof navigator!=="undefined"&&navigator.onLine===false){
  el.textContent="Offline — kaam jaari"; el.className="pill sync-bad"; return; }
 if(window.__syncing){ el.textContent="Sync ho raha hai…"; el.className="pill"; return; }
 const st=loadSyncState();
 if(st&&st.ok){
  let samay=""; try{ samay=new Date(st.when).toLocaleTimeString("en-IN",{hour:"numeric",minute:"2-digit"}); }catch{}
  el.textContent="Sync ho gaya"+(samay?" · "+samay:""); el.className="pill sync-ok"; return; }
 if(st&&!st.ok){
  el.textContent=("Sync ruka — "+(st.msg||"wajah pata nahi")).slice(0,44);
  el.className="pill sync-bad"; return; }
 el.textContent="Online · auto-sync chalu"; el.className="pill";
}
/* Cycle118: syncState laundering band — stored ok="false"/["false"]
   truthy hokar health mein sync-fail chhupa deta tha, "x"/[]/123 par
   jhoothi sync-fail dikkat aati thi, msg/when object "[object Object]"
   dikhata tha. Writer (setSyncState, ekmatra) hamesha boolean ok +
   string msg + ISO when likhta hai; wahi shape chalega, non-boolean
   ok = haal pata nahi (null), andaze se true/false nahi. Mercury
   audit APPROVE (2913 token). */
function loadSyncState(){
 try{ const s=JSON.parse(localStorage.getItem("mgmtSyncState"));
 if(!s||typeof s!=="object"||Array.isArray(s)||typeof s.ok!=="boolean") return null;
 return {ok:s.ok,msg:typeof s.msg==="string"?s.msg:"",when:typeof s.when==="string"?s.when:""};
 }catch{ return null; }
}
let lastHealthFixes=[];
/* Health repair ka snapshot — repair se pehle wala data, taaki
 "health rollback" (haan ke baad) se wapas liya ja sake. */
const HEALTH_SNAP_KEY="mgmtHealthSnapshot";
function loadHealthSnapshot(){
 /* Cycle114: db=[]/"nakli" truthy hokar pass, fixes=[123,{}] ginati
    badhate, when={} "[object Object]" dikhata, fixes=[] par bhi
    rollback data badal deta tha. Mercury audit APPROVE-WITH-TWEAKS
    (1400 token): plain-object s/db, fixes sirf non-empty asal string
    (kam se kam 1, writer hamesha >=1 likhta hai), when sirf string.
    Muse sudhaar: db mein posts/reels array zaroori (khaali db par
    migrate khaali data dekar rollback se asal data ud jata), ajnabi
    top-level key bahar. Normal snapshot jaisa tha waisa. */
 try{ const s=JSON.parse(localStorage.getItem(HEALTH_SNAP_KEY));
 const plain=v=>!!v&&typeof v==="object"&&!Array.isArray(v);
 if(!plain(s)||!plain(s.db)||(!Array.isArray(s.db.posts)&&!Array.isArray(s.db.reels))) return null;
 const fixes=Array.isArray(s.fixes)?s.fixes.filter(f=>typeof f==="string"&&f.trim()):[];
 if(!fixes.length) return null;
 return {when:(typeof s.when==="string"&&s.when)?s.when:"pata nahi",fixes,db:s.db,
  queue:Array.isArray(s.queue)?s.queue:undefined,
  aiQueue:Array.isArray(s.aiQueue)?s.aiQueue:undefined}; }catch{}
 return null;
}
function doHealthRollback(){
 const snap=loadHealthSnapshot();
 if(!snap) return `Wapas lene ke liye koi health repair ka snapshot hai hi nahi.`;
 const restored=migrate(snap.db);
 /* snapshot ka asal roop rakho — rollback matlab waisa hi data jaisa tha */
 if(Array.isArray(snap.db.posts)) restored.posts.forEach((p,i)=>{ const raw=snap.db.posts[i];
  if(raw&&typeof raw==="object") for(const k of ["views","likes","comments","shares","saves","retention","flops","scheduleDate","scheduleTime"]) if(k in raw) p[k]=raw[k]; });
 restored.nightlyPrompts=Array.isArray(snap.db.nightlyPrompts)?snap.db.nightlyPrompts:[];
 restored.nightlyReplyDrafts=Array.isArray(snap.db.nightlyReplyDrafts)?snap.db.nightlyReplyDrafts:[];
 /* Wapas aaya data kharab ho sakta hai — screen crash na ho isliye sirf
 case-normalize (channel/status/rights ka roop), data ka matlab nahi badlega */
 for(const p of restored.posts||[]){
 if(typeof p.channel==="string"&&CHANNELS[p.channel.toLowerCase()]) p.channel=p.channel.toLowerCase();
 if(typeof p.status==="string"&&STAGES.includes(p.status.toUpperCase())) p.status=p.status.toUpperCase();
 if(typeof p.rights==="string"&&["green","yellow","red"].includes(p.rights.toLowerCase())) p.rights=p.rights.toLowerCase();
 }
 db=restored; save();
 if(Array.isArray(snap.queue)) saveQueue(snap.queue);
 if(Array.isArray(snap.aiQueue)) saveAIQueue(snap.aiQueue);
 try{ localStorage.removeItem(HEALTH_SNAP_KEY); }catch{}
 try{ renderAll(); renderQueue(); }catch{ /* data wapas aa gaya, screen agli jaanch par sambhlegi */ }
 return `Health rollback ho gaya — data ${snap.when} wali repair se pehle wala ho gaya (${snap.fixes.length} repair wapas li gayi).\n`+
 `Gadbad phir dikhe toh “health check” bolo, main phir jaanch kar surakshit wali theek kar dunga.`;
}
function healthCheck(autoFix){
 const fixed=[], problems=[];
 const fix=autoFix&&isFeatureOn("health_autofix");
 let dbChanged=false;
 /* Repair se pehle ka snapshot pakdo — fix hue toh hi save hoga */
 let preState=null;
 if(fix){ try{ preState={db:JSON.parse(JSON.stringify(db)),queue:loadQueue(),aiQueue:loadAIQueue()}; }catch{} }
 /* Data ki buniyaad */
 for(const k of ["posts","replies","trends","shayari"]){
 if(!Array.isArray(db[k])){ if(fix){ db[k]=[]; dbChanged=true; fixed.push(`${k} data kharab tha, khaali list se repair kiya`); }
 else problems.push(` ${k} data kharab hai (list nahi hai)`); }
 }
 if(!db.paused||typeof db.paused!=="object"||Array.isArray(db.paused)){ if(fix){ db.paused={}; dbChanged=true; fixed.push("paused setting repair ki"); } }
 if(!db.usage||typeof db.usage!=="object"||Array.isArray(db.usage)){ if(fix){ db.usage={}; dbChanged=true; fixed.push("usage ginati repair ki"); } }
 if(!Array.isArray(db.nightlyPrompts)){ if(fix){ db.nightlyPrompts=[]; dbChanged=true; fixed.push("nightly pack list repair ki"); } }
 /* Paused mein ajnabi channel / galat value saaf karo (surakshit) */
 if(db.paused&&typeof db.paused==="object") for(const k of Object.keys(db.paused)){
 if(!CHANNELS[k]){ if(fix){ delete db.paused[k]; dbChanged=true; fixed.push(`paused setting se ajnabi channel “${k}” hataya`); } }
 else if(typeof db.paused[k]!=="boolean"&&fix){ db.paused[k]=db.paused[k]===true; dbChanged=true; fixed.push(`paused setting “${k}” ki galat value saaf ki`); }
 }
 /* Har post ki jaanch + surakshit repair */
 const seenIds=new Set();
 for(const p of db.posts||[]){
 if(!p.id||cleanId(p.id)!==p.id||seenIds.has(p.id)){ if(fix){ p.id=uid(); dbChanged=true; fixed.push(`“${p.title||"bina naam"}” ki duplicate/gum/kharab id nayi banayi`); }
 else problems.push(` “${p.title||"bina naam"}” ki id duplicate/gum/kharab hai`); }
 seenIds.add(p.id);
 if(typeof p.title==="string"&&p.title!==p.title.trim()&&fix){ p.title=p.title.trim(); dbChanged=true; }
 if(!p.title||!String(p.title).trim()) problems.push(`Ek content ka naam khaali hai (channel ${p.channel||"?"}, stage ${p.status||"?"}) — naam main andaze se nahi banaunga, Pipeline mein naam do`);
 /* Channel/stage/rights ka case galat ho toh surakshit repair, ajnabi ho toh report */
 if(!CHANNELS[p.channel]&&typeof p.channel==="string"&&CHANNELS[p.channel.toLowerCase()]){
 if(fix){ p.channel=p.channel.toLowerCase(); dbChanged=true; fixed.push(`“${p.title}” ka channel naam sahi kiya (${p.channel})`); }
 }
 if(!CHANNELS[p.channel]) problems.push(` “${p.title||"bina naam"}” ka channel galat hai (${p.channel}) — ye main andaze se nahi badlunga, Muse queue mein jayega`);
 if(!STAGES.includes(p.status)&&typeof p.status==="string"&&STAGES.includes(p.status.toUpperCase())){
 if(fix){ p.status=p.status.toUpperCase(); dbChanged=true; fixed.push(`“${p.title}” ka stage naam sahi kiya (${p.status})`); }
 }
 if(!STAGES.includes(p.status)){ if(fix){ p.status="IDEA"; dbChanged=true; fixed.push(`“${p.title}” ka galat stage IDEA par repair kiya`); }
 else problems.push(` “${p.title}” ka stage galat hai (${p.status})`); }
 if(!["green","yellow","red"].includes(p.rights)&&typeof p.rights==="string"&&["green","yellow","red"].includes(p.rights.toLowerCase())){
 if(fix){ p.rights=p.rights.toLowerCase(); dbChanged=true; fixed.push(`“${p.title}” ke rights naam sahi kiya (${p.rights})`); }
 }
 if(!["green","yellow","red"].includes(p.rights)){ if(fix){ p.rights="yellow"; dbChanged=true; fixed.push(`“${p.title}” ke rights jaanch-baaki (yellow) par rakhe`); }
 else problems.push(` “${p.title}” ke rights galat hain (${p.rights})`); }
 if(p.platform&&!PLATFORM_HI[p.platform]&&!p.platform.includes("\0")&&fix){ p.platform=""; dbChanged=true; fixed.push(`“${p.title}” ka platform dono (YouTube+Instagram) par repair kiya`); }
 for(const n of ["views","likes","comments","shares","saves","retention","flops"]){
 /* Number string mein pada ho ("1200") toh number bana do — data wahi, roop sahi */
 if(typeof p[n]==="string"&&p[n].trim()!==""&&Number.isFinite(Number(p[n]))&&fix){
 p[n]=Number(p[n]); dbChanged=true; fixed.push(`“${p.title}” ka ${n} number roop mein repair kiya (${p[n]})`); }
 if(!Number.isFinite(p[n])||p[n]<0){ if(fix){ p[n]=0; dbChanged=true; fixed.push(`“${p.title}” ka ${n} number repair kiya (0)`); }
 else problems.push(` “${p.title}” ka ${n} number kharab hai`); }
 else if(!Number.isInteger(p[n])&&fix){ p[n]=Math.round(p[n]); dbChanged=true; }
 }
 if(Number.isFinite(p.retention)&&p.retention>100&&fix){ p.retention=100; dbChanged=true; fixed.push(`“${p.title}” ka retention 100% se upar tha, 100 par roka`); }
 if(p.scheduleDate&&!/^\d{4}-\d{2}-\d{2}$/.test(p.scheduleDate)){
 if(fix){ p.scheduleDate=""; dbChanged=true; fixed.push(`“${p.title}” ki kharab tareekh saaf ki`); }
 else problems.push(` “${p.title}” ki tareekh kharab hai (${p.scheduleDate})`); }
 else if(p.scheduleDate){ /* Roop sahi par tareekh asal mein hai hi nahi (31 Feb jaisi) */
 const d=new Date(p.scheduleDate+"T00:00:00");
 const [yy,mm,dd]=p.scheduleDate.split("-").map(Number);
 if(isNaN(d)||d.getFullYear()!==yy||d.getMonth()+1!==mm||d.getDate()!==dd){
 if(fix){ p.scheduleDate=""; dbChanged=true; fixed.push(`“${p.title}” ki na-mumkin tareekh saaf ki`); }
 else problems.push(` “${p.title}” ki tareekh asal mein hai hi nahi (${p.scheduleDate})`); }
 }
 if(p.scheduleTime&&!/^([01]\d|2[0-3]):[0-5]\d$/.test(p.scheduleTime)){
 if(fix){ p.scheduleTime=""; dbChanged=true; fixed.push(`“${p.title}” ka kharab post samay ${p.scheduleTime||"saaf"} kiya`); }
 else problems.push(` “${p.title}” ka post samay kharab hai (${p.scheduleTime})`); }
 if(["READY","APPROVED"].includes(p.status)&&p.rights==="red")
 problems.push(`Rights red wali reel ${STAGE_HI[p.status]} par hai: “${p.title}” — ye post nahi hogi, music/media badlo`);
 }
 /* Ek hi content do baar pada ho toh report — delete main nahi karunga (data ja sakta hai) */
 const seenPost=new Set();
 for(const p of db.posts||[]){
 const key=normText(p.title)+"|"+p.channel+"|"+(p.scheduleDate||"")+"|"+p.status;
 if(p.title&&seenPost.has(key)) problems.push(`Duplicate lag raha hai: “${p.title}” (${CHANNELS[p.channel]?.name||p.channel}) do baar pada hai — jaanch kar ek hatao, main khud delete nahi karunga`);
 seenPost.add(key);
 }
 /* Reply / shayari / trend ki surakshit repair */
 const seenReply=new Set();
 for(const r of db.replies||[]){
 if(!r.id||cleanId(r.id)!==r.id||seenReply.has(r.id)){ if(fix){ r.id=uid(); dbChanged=true; fixed.push("Ek reply ki duplicate/gum/kharab id nayi banayi"); } }
 seenReply.add(r.id);
 if(!CHANNELS[r.channel]) problems.push(`Ek reply ka channel galat hai (${r.channel}) — andaze se nahi badlunga`);
 if(r.status&&!["PENDING","DONE","SENT"].includes(r.status)) problems.push(`Ek reply ka status galat hai (${r.status}) — jaanch karo, main andaze se nahi badlunga`);
 }
 for(const sh of db.shayari||[]){
 if(sh.used!==_cleanUsedField(sh.used)&&fix){ sh.used=_cleanUsedField(sh.used); dbChanged=true; fixed.push("Shayari ka used nishan sahi kiya (\"false\" matlab unused, kharab saboot par used)"); }
 if(cleanId(sh.id)!==sh.id&&fix){ sh.id=cleanId(sh.id); dbChanged=true; fixed.push("Ek shayari ki kharab id nayi banayi"); }
 if(typeof sh.mood==="string"&&sh.mood!==sh.mood.trim().toLowerCase()&&fix){ sh.mood=sh.mood.trim().toLowerCase(); dbChanged=true; }
 }
 const trendSeen=new Map(); let trendChanged=false;
 for(const tr of db.trends||[]){
 if(!CHANNELS[tr.channel]) problems.push(`Ek trend ka channel galat hai (${tr.channel}) — list mein nahi dikhega, andaze se nahi badlunga`);
 if(cleanId(tr.id)!==tr.id&&fix){ tr.id=cleanId(tr.id); trendChanged=true; fixed.push("Ek trend ki kharab id nayi banayi"); }
 if(typeof tr.score==="string"&&Number.isFinite(Number(tr.score))&&fix){ tr.score=Number(tr.score); trendChanged=true; }
 if(Number.isFinite(tr.score)&&(tr.score<0||tr.score>10)&&fix){ tr.score=Math.max(0,Math.min(10,tr.score)); trendChanged=true; fixed.push(`Trend “${tr.topic}” ka score 0-10 ke andar roka (${tr.score})`); }
 const key=normText(tr.topic)+"|"+tr.channel;
 if(trendSeen.has(key)) trendSeen.get(key).push(tr); else trendSeen.set(key,[tr]);
 }
 if(fix){
 const dupTrends=[...trendSeen.values()].filter(g=>g.length>1);
 if(dupTrends.length){
 const keep=new Set([...trendSeen.values()].map(g=>[...g].sort((a,b)=>(b.score||0)-(a.score||0))[0]));
 db.trends=db.trends.filter(tr=>keep.has(tr)); dbChanged=true;
 fixed.push(`Duplicate trend hataye (${dupTrends.length} topic, sabse zyada score wala rakha)`);
 }
 if(trendChanged) dbChanged=true;
 }
 /* Feature flag mein ajnabi naam pada ho toh saaf — kill switch ko haath nahi */
 if(fix){ const fd=loadFlags(); let flagChanged=false;
 for(const k of Object.keys(fd.flags)) if(!FEATURES[k]){ delete fd.flags[k]; flagChanged=true; fixed.push(`Feature setting se ajnabi naam “${k}” hataya`); }
 if(fd.log.length>50){ fd.log=fd.log.slice(0,50); flagChanged=true; }
 if(flagChanged) saveFlags(fd);
 }
 /* Device par data kitna bhara hai — bharne se pehle chetaavni */
 try{
 let bytes=0;
 for(const k of ["mgmtAppV1",QUEUE_KEY,AI_QUEUE_KEY,FLAGS_KEY]) bytes+=(localStorage.getItem(k)||"").length;
 if(bytes>3500000) problems.push(`Device par app data bahut bhar gaya hai (lagbhag ${(bytes/1048576).toFixed(1)} MB) — Settings se backup export karke purana saaf karo, warna naya data save ruk sakta hai`);
 }catch{}
 /* Duplicate queue / AI queue saaf karo */
 const q=loadQueue(), seenQ=new Set(); let qChanged=false;
 const cleanQ=q.filter(x=>{
 if(!x||!x.text){ qChanged=true; return false; }
 if(fix&&!x.id){ x.id=uid(); qChanged=true; fixed.push("Queue ke ek kaam ki gum id nayi banayi"); }
 if(fix&&!["pending","done"].includes(x.status)){ x.status="pending"; qChanged=true; fixed.push(`Queue ka kaam “${x.text}” pending par repair kiya`); }
 if(fix&&!x.ts){ x.ts=Date.now(); qChanged=true; }
 if(x.status!=="done"){ const n=normText(x.text);
 if(seenQ.has(n)){ qChanged=true; fixed.push(`Queue ka duplicate kaam hataya: “${x.text}”`); return false; }
 seenQ.add(n); }
 return true;
 });
 if(qChanged&&fix) saveQueue(cleanQ);
 else if(qChanged) problems.push("Queue mein duplicate/khaali kaam hai");
 const aq=loadAIQueue(), seenA=new Set(); let aChanged=false;
 const cleanA=aq.filter(x=>{
 if(!x||!x.question){ aChanged=true; return false; }
 if(fix&&!x.id){ x.id=uid(); aChanged=true; }
 if(fix&&!["pending","answered"].includes(x.status)){ x.status="pending"; aChanged=true; fixed.push("AI queue ka ek sawal pending par repair kiya"); }
 if(x.status!=="answered"){ const n=normText(x.question);
 if(seenA.has(n)){ aChanged=true; fixed.push("AI queue ka duplicate sawal hataya"); return false; }
 seenA.add(n); }
 return true;
 });
 if(aChanged&&fix) saveAIQueue(cleanA);
 /* Badge sahi karo */
 const badgeEl=document.getElementById("chatFabBadge");
 if(badgeEl&&fix){
 const expected=String(stagePosts("READY").length+db.replies.filter(r=>r.status==="PENDING").length+queuePending().length||"");
 if(String(badgeEl.textContent)!==expected) fixed.push("Badge ki ginati sahi ki");
 renderQueue();
 }
 /* Atki approval + purana schedule */
 for(const p of db.posts||[]){
 if(p.status==="READY"&&p.scheduleDate&&p.scheduleDate<today())
 problems.push(`Approval atki hai: “${p.title}” (${CHANNELS[p.channel]?.name||p.channel}) ki tareekh ${p.scheduleDate} nikal gayi, haan/na abhi baaki hai`);
 else if(ACTIVE(p)&&p.scheduleDate&&p.scheduleDate<today())
 problems.push(`Purana schedule: “${p.title}” ${p.scheduleDate} ko tha, abhi ${STAGE_HI[p.status]||p.status} par hai — nayi tareekh do ya post karo`);
 }
 /* Khaali channel */
 for(const [k,c] of Object.entries(CHANNELS)){
 if(!(db.posts||[]).some(p=>p.channel===k&&ACTIVE(p)))
 problems.push(`Khaali channel: ${c.name} ki pipeline mein ek bhi active content nahi hai`);
 }
 /* Sync haal */
 const cloud=cloudCfg();
 const syncState=loadSyncState();
 if(!(authCfg()&&authCfg().access_token)) problems.push("Cloud login nahi hai — sync nahi chalega, Settings mein Cloud login karo; data device par surakshit hai");
 else if(syncState&&!syncState.ok) problems.push(`Sync fail hua tha (${syncState.msg||"galti"}, ${syncState.when.slice(0,16).replace("T"," ")}) — net jaanch kar Sync dabao, data device par surakshit hai`);
 if(dbChanged&&fix) save();
 if(fixed.length) lastHealthFixes=fixed;
 lastHealthProblems=problems;
 /* Repair hui toh pehle wala snapshot save — rollback ka rasta khula rahe */
 if(fix&&fixed.length&&preState){
 try{ localStorage.setItem(HEALTH_SNAP_KEY,JSON.stringify({
 when:new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"}),
 fixes:fixed,db:preState.db,queue:preState.queue,aiQueue:preState.aiQueue})); }catch{}
 }
 return {fixed,problems,ok:!problems.length};
}
function healthSummaryLine(){
 const h=healthCheck(true);
 if(!h.fixed.length&&!h.problems.length) return `Gadbad jaanch: sab saaf hai, koi dikkat nahi.\n`;
 let out=`Gadbad sabse pehle: `;
 if(h.fixed.length) out+=`${h.fixed.length} cheez maine khud theek kar di (${h.fixed[0]}${h.fixed.length>1?" …":""}). `;
 if(h.problems.length) out+=`${h.problems.length} dikkat baaki hai — ${h.problems[0]}`;
 return out+`\nPoori jaanch ke liye “health check” bolo.\n`;
}
function ansHealth(){
 const h=healthCheck(true);
 let queued=0;
 for(const prob of h.problems.slice(0,5)){
 const text="Gadbad: "+prob.replace(/^[^\p{L}\p{N}]+/u,"");
 if(!loadQueue().some(x=>x.status!=="done"&&normText(x.text)===normText(text))){
 const q=loadQueue(); q.unshift({id:uid(),text,status:"pending",
 when:new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"})});
 saveQueue(q); queued++;
 }
 }
 if(queued) renderQueue();
 let out=`Health check poora — data, duplicate, approval, schedule, sync, channel, badge, sab jaancha.\n`;
 const shownFixes=h.fixed.length?h.fixed:lastHealthFixes;
 out+= shownFixes.length?`\n${h.fixed.length?"Khud theek kar diya":"Pichhli jaanch (briefing/boot) mein khud theek ki gayi"} (${shownFixes.length}):\n`+shownFixes.map(f=>`• ${f}`).join("\n"):"\nKhud theek karne layak kuch nahi mila.";
 out+= h.problems.length?`\n\nBaaki dikkat (${h.problems.length}) — ye main andaze se nahi badlunga:\n`+h.problems.map(p=>`• ${p}`).join("\n")+
 (queued?`\n\n${queued} dikkat queue mein laga di hai taaki bhool na jaye.`:"\n\nYe dikkat pehle se queue mein hai, duplicate nahi lagaya.")
 :`\n\nKoi dikkat baaki nahi — app saaf chal raha hai.`;
 if(!isFeatureOn("health_autofix")) out+=`\n\nHealth auto-fix feature band hai, isliye repair nahi kiya — sirf report di hai.`;
 else if(loadHealthSnapshot()) out+=`\n\nRepair se pehle ka snapshot surakshit hai — wapas lena ho toh “health rollback” bolo, pehle pakka puchhunga.`;
 return out;
}


/* --- Kaam pehchanna aur queue mein lagana --- */
const WORK_WORDS=["banao","bana do","badlo","badal do","change karo","karo","kar do","chahiye","jodo","hatao","delete","likho","bhejo","post karo","upload karo","sudharo","theek karo","fix karo","naya design","colour badlo","color badlo","thumbnail badlo","title badlo","daal do","laga do","bhej do","ready karo","schedule karo"];
const QUESTION_WORDS=["kya","kitne","kitna","kitni","kaise","kab","kahan","batao","haal","status","samjhao","kyun","kaun","kaunsi","salah","briefing","hisaab"];
function addToQueue(text,plan){
 const q=loadQueue();
 const dup=q.find(x=>x.status!=="done"&&normText(x.text)===normText(text));
 if(dup) return `Ye kaam pehle se queue mein hai, duplicate nahi lagaya:\n“${dup.text}” (${dup.when||""})${dup.plan?`\nPlan pakka hai — screen: ${dup.plan.screen}, priority ${dup.plan.priority}/100. “Plan dikhao” bolo toh poora plan dunga.`:""}\n\nQueue mein kul ${queuePending().length} kaam baaki hai.`;
 q.unshift({id:uid(),text,status:"pending",ts:Date.now(),
 ...(plan?{kind:"feature",plan}:{}),
 when:new Date().toLocaleString("en-IN",{day:"numeric",month:"short",hour:"numeric",minute:"2-digit"})});
 saveQueue(q); renderQueue();
 if(plan) return `Feature plan queue mein pakka lag gaya (${queuePending().length} baaki):\n“${plan.name}”\nScreen: ${plan.screen} • Priority ${plan.priority}/100 (${plan.priorityLabel}) • Test ${plan.test.length} jaanch\n\nPoora plan dekhna ho toh “plan dikhao” bolo. Muse is plan se bana kar feature flag ke saath dega — band/chalu tumhare haath mein rahega.`;
 return `Kaam queue mein lag gaya (${queuePending().length} baaki):\n“${text}”\n\nNeeche list mein dikh raha hai, ho jaye toh “ Ho gaya” dabana. Saaf baat — bada change main khud nahi karta, ye Muse ke saath hoga, tab tak yahi surakshit hai.`;
}
/* Queue mein pada feature plan poora dikhao — kuch chhupa nahi */
function ansQueuePlan(raw,t){
 const pending=queuePending().filter(x=>x.plan);
 if(!pending.length) return `Queue mein koi feature plan pada hi nahi hai. Naya feature bolo — jaise “naya feature: approval par reminder jodo” — main pakka plan bana kar dunga.`;
 const m=t.match(/(\d+)\s*(number|no|wala)?/);
 let item=pending[0];
 if(m){ const all=queuePending(); const picked=all[Number(m[1])-1];
 if(picked&&picked.plan) item=picked;
 else if(picked) return ` ${m[1]} number wala kaam feature plan nahi hai: “${picked.text}”. Feature plan ${pending.length} hai, pehla ye raha:\n\n`+planFullText(pending[0].plan); }
 return planFullText(item.plan)+`\n\nYe plan queue mein surakshit hai. Muse banayega, main khud code nahi badlunga.`;
}
/* B5: "ho gaya" tabhi mark hoga jab pakka aadesh ho — sawal par hisaab, mark nahi */
function queueDoneCommand(raw,t){
 if(String(raw||"").includes("?")) return null;
 if(/\b(kya|kitne|kitna|kitni|kaun|kaunsa|kaunsi|baaki hai|baaki hain|bacha hai|bache hain)\b/.test(t)) return null;
 if(!/ho gaya|done kar|complete kar/.test(t)) return null;
 if(/(queue|kaam)[^.]*\b(sab|saare|poori|poora)\b|\b(sab|saare)\b[^.]*\b(queue|kaam)\b|poori queue/.test(t)) return {all:true};
 const numMap={pehla:1,pehle:1,dusra:2,doosra:2,teesra:3,chautha:4,paanchva:5};
 let m=t.match(/(\d+)\s*(number|no|wala|wali)\b/)||t.match(/\b(number|no)\s*(\d+)\b/)||t.match(/(\d+)\s+kaam\s+ho gaya/);
 if(m) return {n:Number(m.slice(1).find(g=>/^\d+$/.test(g||"")))};
 for(const [w,v] of Object.entries(numMap))
  if(new RegExp("\\b"+w+"\\b").test(t)&&/(queue|kaam|wala|wali)/.test(t)) return {n:v};
 if(/^\s*(pehla|pehle)\s+ho gaya\s*$/.test(t)) return {n:1};
 return null;
}
function markQueueDone(raw,t){
 const pending=queuePending();
 if(!pending.length) return "Queue mein baaki kaam hai hi nahi, sab nipta hua hai ";
 const cmd=queueDoneCommand(raw,t);
 if(!cmd) return `Mark nahi kiya — pakka aadesh samajh nahi aaya, sawal par main kaam done nahi karta.\n`+ansQueueList()+
  `\n\nMark karna hai toh saaf bolo: “1 number kaam ho gaya” ya “queue ke sab kaam ho gaya”.`;
 if(cmd.all){
 saveQueue(loadQueue().map(x=>({...x,status:"done"}))); renderQueue();
 return `Queue ke saare ${pending.length} kaam ho gaya mark kar diye.`;
 }
 const n=cmd.n;
 if(!n||n<1||n>pending.length)
 return `Kaunsa wala ho gaya? Number bolo — queue mein ${pending.length} baaki hai:\n`+pending.map((x,i)=>`${i+1}. ${x.text}`).join("\n");
 const target=pending[n-1];
 saveQueue(loadQueue().map(x=>x.id===target.id?{...x,status:"done"}:x)); renderQueue();
 return `Ho gaya mark kar diya:\n“${target.text}”\n\nQueue mein ab ${queuePending().length} kaam baaki hai.`;
}
function detectChannel(t){
 if(/\b(ramtech|ram tech)\b/.test(t)) return "ramtech";
 if(/\b(editing|wedding|portrait)\b/.test(t)) return "editing";
 if(/\b(snap|snapbakchod|bakchod)\b/.test(t)) return "snap";
 return null;
}

/* ============================================================
 Chotu ki nayi powers (13 Dec 2026) — sab asal data par.
 Niyam wahi pakke: bina haan post/delete nahi, key chat mein
 nahi, Madhav ko haath nahi. Jo badlaav hoga woh haan ke baad,
 record/undo ke saath. Salah mein number data se, andaza nahi.
 ============================================================ */
const _ageDays = dstr => { const d=new Date(String(dstr||"")+"T00:00:00");
 return isNaN(d)?null:Math.floor((new Date(today()+"T00:00:00")-d)/864e5); };
const _titleWords = s => normText(s).split(" ").filter(w=>w.length>2 &&
 !["reel","video","long","wali","wala","snapbakchod","ramtech","labs","editing","channel","post"].includes(w));

/* --- Atka kaam dhoondhna: purana stage, bina tareekh, purana reply/queue --- */
function findStuck(){
 const out=[];
 for(const p of db.posts||[]){
  const age=_ageDays(p.created);
  if(p.status==="READY"&&p.scheduleDate&&p.scheduleDate<today())
   out.push({score:100,text:`Approval atki: “${p.title}” (${CHANNELS[p.channel]?.name||p.channel}) ki tareekh ${p.scheduleDate} nikal gayi`,next:"“approval ek ek karke chalao” bolo, main ek-ek karke nipta dunga"});
  else if(ACTIVE(p)&&p.scheduleDate&&p.scheduleDate<today())
   out.push({score:92,text:`Schedule nikal gaya: “${p.title}” ${p.scheduleDate} ko tha, abhi ${STAGE_HI[p.status]||p.status} par hai`,next:"nayi tareekh do ya stage aage badhao"});
  else if(p.status==="APPROVED"&&!p.scheduleDate)
   out.push({score:80,text:`Approved par bina tareekh: “${p.title}”`,next:"tareekh do, post pakka karo"});
  else if(ACTIVE(p)&&age!==null&&age>=3&&["IDEA","SCRIPT","MAKING"].includes(p.status))
   out.push({score:60+Math.min(25,age*3),text:`${age} din se ${STAGE_HI[p.status]} par atki: “${p.title}” (${CHANNELS[p.channel]?.name||p.channel})`,next:age>=7?"ya toh aaj aage badhao, ya idea chhod do — beech mein latkana sabse bura":"aaj ek stage aage badhao"});
  else if(ACTIVE(p)&&!p.scheduleDate&&age!==null&&age>=3)
   out.push({score:55+Math.min(20,age*2),text:`${age} din se bina tareekh pipeline mein: “${p.title}”`,next:"“khaali din bharo” bolo, main khaali din mein jagah bana dunga (haan ke baad lagega)"});
  if(p.status==="POSTED")
   out.push({score:65,text:`Analysis atka: “${p.title}” posted hai, number nahi bhare`,next:"Analysis tab mein views/retention bharo, agli reel wahi se sudhregi"});
 }
 for(const r of db.replies||[]){
  const age=_ageDays(r.created);
  if(r.status==="PENDING"&&age!==null&&age>=2)
   out.push({score:70+Math.min(20,age*3),text:`Reply ${age} din se atka: ${r.author||"Koi"} (${CHANNELS[r.channel]?.name||r.channel})${r.draft?" — draft taiyaar pada hai":" — draft bhi baaki"}`,next:r.draft?"jaanch kar bhejo (bhejna tumhari haan se)":"Reply tab mein draft banao"});
 }
 for(const x of queuePending()){
  if(x.ts&&Date.now()-x.ts>3*864e5)
   out.push({score:66,text:`Queue ka kaam ${Math.floor((Date.now()-x.ts)/864e5)} din se atka: “${x.text}”`,next:"ho gaya hai toh mark karo, nahi toh ye pehle niptao"});
 }
 return out.sort((a,b)=>b.score-a.score);
}
function ansStuck(){
 const stuck=findStuck(), plus=plusPoint();
 if(!stuck.length) return `Atka kaam dhoondha — kuch atka nahi mila. Approval, schedule, reply, queue, analysis sab saaf hai.`+(plus?`\n${plus}`:"");
 return `Atka kaam, sabse tez pehle (${stuck.length} mila):\n`+
  stuck.slice(0,7).map((x,i)=>`${i+1}. [${x.score}] ${x.text}\n   Agla kadam: ${x.next}`).join("\n")+
  (stuck.length>7?`\n…aur ${stuck.length-7} chhota atka kaam aur hai.`:"")+
  (plus?`\n\n${plus}`:"");
}

/* --- Schedule takraav pakadna --- */
function findConflicts(){
 const out=[], act=(db.posts||[]).filter(p=>ACTIVE(p)&&p.scheduleDate);
 const slot={};
 for(const p of act){ const k=p.channel+"|"+p.scheduleDate+"|"+(p.scheduleTime||"");
  (slot[k]=slot[k]||[]).push(p); }
 for(const [k,list] of Object.entries(slot)) if(list.length>1){
  const [ch,date,time]=k.split("|");
  out.push({score:93,text:`Ek hi samay takraav: ${CHANNELS[ch]?.name||ch} par ${dateLabel(date)} ${time} par ${list.length} post hai — ${list.map(p=>`“${p.title}”`).join(", ")}`,
   next:"ek ko dusre samay/din par le jao, warna dono ki reach bategi"}); }
 const perDay={};
 for(const p of act){ const k=p.channel+"|"+p.scheduleDate; (perDay[k]=perDay[k]||[]).push(p); }
 for(const [k,list] of Object.entries(perDay)) if(list.length>2){
  const [ch,date]=k.split("|");
  out.push({score:58,text:`Ek din mein bheed: ${CHANNELS[ch]?.name||ch} par ${dateLabel(date)} ko ${list.length} post hai`,
   next:"kuch agle khaali din par le jao, roz ka kram zyada kaam karta hai"}); }
 for(const p of act){
  if(db.paused[p.channel]&&p.scheduleDate>=today())
   out.push({score:78,text:`Ruke channel par schedule: “${p.title}” (${(CHANNELS[p.channel]||{}).name||"channel tay nahi"} ruka hai, ${dateLabel(p.scheduleDate)} ${p.scheduleTime||""})`,
    next:"channel chalu karo ya tareekh aage badhao"});
  if(["READY","APPROVED"].includes(p.status)&&p.rights==="red")
   out.push({score:90,text:`Rights red par ${STAGE_HI[p.status]}: “${p.title}” — ye post nahi hogi`,
    next:"music/media badlo, main khud approve nahi karunga"});
 }
 const sameTime={};
 for(const p of act.filter(p=>p.scheduleDate>=today())){ const k=p.scheduleDate+"|"+(p.scheduleTime||"");
  (sameTime[k]=sameTime[k]||[]).push(p); }
 for(const [k,list] of Object.entries(sameTime)){
  const chans=new Set(list.map(p=>p.channel));
  if(chans.size>=3){ const [date,time]=k.split("|");
   out.push({score:42,text:`Teenon channel ek samay: ${dateLabel(date)} ${time} par teeno post honge`,
    next:"samay thoda alag-alag rakho, tum ek saath teeno par dhyaan nahi de paoge"}); } }
 return out.sort((a,b)=>b.score-a.score);
}
function ansConflicts(){
 const c=findConflicts();
 const blocked=generationBlockedList();
 const genText=blocked.length?`\n\nGeneration atki hai (${blocked.length}):\n`+blocked.slice(0,8).map((x,i)=>`${i+1}. ${x.title} [${x.status}] — asal error: ${x.error}`).join("\n"):"\n\nGeneration mein koi blocked/waiting job nahi hai.";
 if(!c.length) return `Schedule takraav jaancha — koi takraav nahi. Ek channel par ek samay ek hi post hai, ruke channel par kuch schedule nahi, rights red ready par nahi hai.`+genText;
 return `Takraav mila (${c.length}), sabse tez pehle:\n`+
  c.map((x,i)=>`${i+1}. [${x.score}] ${x.text}\n   Salah: ${x.next}`).join("\n")+
  genText+
  `\n\nMain khud tareekh nahi badlunga bina haan ke — “khaali din bharo” se khaali din ka plan banega, haan ke baad hi lagega.`;
}

/* --- Duplicate / anti-repeat chetaavni (delete khud nahi) --- */
function findDuplicates(){
 const out=[], posts=db.posts||[];
 const words=s=>new Set(normText(s).split(" ").filter(w=>w.length>2));
 const normSha=s=>{const v=String(s||"").trim().toLowerCase().replace(/^sha256-/,"");return /^[0-9a-f]{64}$/.test(v)?v:"";};
 const jac=(A,B)=>{if(A.size<4||B.size<4)return 0;let c=0;for(const w of A)if(B.has(w))c++;return Math.round(c/(A.size+B.size-c)*100);};
 for(let i=0;i<posts.length;i++)for(let j=i+1;j<posts.length;j++){
  const a=posts[i],b=posts[j];
  if(!ACTIVE(a)&&!ACTIVE(b))continue;
  const base={a:a.title,b:b.title,channel:a.channel,channelA:a.channel,channelB:b.channel};
  const wa=new Set(_titleWords(a.title)),wb=new Set(_titleWords(b.title));
  if(wa.size>=2&&wb.size>=2){let c=0;for(const w of wa)if(wb.has(w))c++;
   const sim=Math.round(c/Math.min(wa.size,wb.size)*100);
   if(sim>=60)out.push({...base,score:sim,type:"title",text:`“${a.title}” aur “${b.title}” (${CHANNELS[a.channel]?.name||a.channel} / ${CHANNELS[b.channel]?.name||b.channel}) ${sim}% ek jaise title hain`});}
  const sa=words([a.script,a.caption].filter(Boolean).join(" ")),sb=words([b.script,b.caption].filter(Boolean).join(" "));
  const ssim=jac(sa,sb);
  if(ssim>=60)out.push({...base,score:ssim,type:"script",text:`“${a.title}” aur “${b.title}” ki script/caption ${ssim}% ek jaise hain`});
  for(const [field,label] of [["asset_sha256","media"],["audio_sha256","audio"]]){
   const x=normSha(a[field]),y=normSha(b[field]);
   if(x&&x===y)out.push({...base,score:100,type:label,text:`“${a.title}” aur “${b.title}” mein wahi ${label} file hai (sha ${x.slice(0,12)}…)`});}
 }
 const sh=db.shayari||[];
 for(let i=0;i<sh.length;i++)for(let j=i+1;j<sh.length;j++){
  for(const key of ["hing","dev"]){
   const A=words(sh[i][key]),B=words(sh[j][key]);
   if(A.size<4||B.size<4)continue;
   let c=0;for(const w of A)if(B.has(w))c++;
   const sim=Math.round(c/Math.min(A.size,B.size)*100);
   if(sim>=80){out.push({score:sim,type:"shayari",text:`Shayari bank mein near-duplicate (${key}): “${String(sh[i][key]).slice(0,60)}” aur “${String(sh[j][key]).slice(0,60)}” ${sim}% milte hain`});break;}
  }
 }
 out.sort((x,y)=>y.score-x.score);
 const top=out.slice(0,8); top.total=out.length; return top;
}
function ansDuplicates(){
 const d=findDuplicates();
 if(!d.length)return `Duplicate jaanch mein kuch nahi mila — par seema saaf hai: app sirf title, script/caption, media/audio sha aur shayari text milata hai; photo/video ke asal bytes ki perceptual jaanch backend novelty ka kaam hai, isliye ye "poori saaf" ka saboot nahi hai.`;
 return `Anti-repeat chetaavni (kul ${d.total}${d.total>8?", pehle 8 dikha raha hoon":""}):\n`+
  d.map((x,i)=>`${i+1}. ${x.text}`).join("\n")+
  (d.total>8?`\n…aur ${d.total-8} chetaavni aur hai.`:"")+
  `\n\nSalah: ek ka angle/hook badlo — naya andaaz hi logon ko rokta hai. Delete main khud nahi karunga, woh tumhari haan se hoga.`;
}

/* --- Title / hook sudhaar salah (asal title naap kar) --- */
const HOOK_WORDS=["kaise","kyun","galti","sach","raaz","secret","ruk","pehle","aakhir","kabhi","mat","bina","sirf","asli","khud","free","din","minute","second","tarika","tareeka","seekho","dekho","suno","batao","jawab","sawal","farak","pehle-baad","before","after","demo","live"];
function titleCheck(title,channel,script){
 const t=String(title||"").trim(), low=t.toLowerCase(), words=t.split(/\s+/).filter(Boolean);
 let score=50; const kami=[], achha=[];
 if(words.length>=4&&words.length<=10){ score+=12; achha.push("lambai theek hai"); }
 else if(words.length<4){ score-=12; kami.push(`title bahut chhota hai (${words.length} shabd) — kya milega, ye saaf nahi`); }
 else { score-=10; kami.push(`title lamba hai (${words.length} shabd) — phone par kat jayega, 4-10 shabd rakho`); }
 const hook=HOOK_WORDS.filter(w=>low.includes(w));
 if(hook.length){ score+=14; achha.push(`hook shabd hai (${hook.slice(0,2).join(", ")})`); }
 else { score-=14; kami.push("hook shabd nahi hai — kaise/kyun/galti/sach jaisa shabd shuruaat mein lao"); }
 if(/\d/.test(t)){ score+=10; achha.push("number hai, aankh rukti hai"); }
 else kami.push("number nahi hai — '3 galtiyan', '5 minute' jaisa number click badhata hai");
 if(/[?!]/.test(t)){ score+=6; achha.push("sawal/ zor wala nishan hai"); }
 const caps=words.filter(w=>w.length>3&&w===w.toUpperCase()).length;
 if(caps>=2){ score-=10; kami.push("bahut bade akshar (CAPS) hain — chillata hua lagta hai, ek shabd hi bada rakho"); }
 const dupWord=words.map(w=>w.toLowerCase()).filter((w,i,arr)=>arr.indexOf(w)!==i);
 if(dupWord.length){ score-=8; kami.push(`shabd dohra raha hai (${[...new Set(dupWord)].join(", ")})`); }
 if(channel==="ramtech"&&!/website|app|demo|business|dukaan|qr|booking|billing|crm|seo|software|order/.test(low)){
  score-=10; kami.push("RamTech ka kaam title mein saaf nahi — website/app/demo jaisa shabd jodo"); }
 if(channel==="editing"&&!/edit|wedding|shaadi|photo|portrait|reel|before|after|pehle/.test(low)){
  score-=10; kami.push("FrameWala ka kaam title mein saaf nahi — wedding/photo/edit jaisa shabd jodo"); }
 if(script!==undefined&&script!==null){
  if(/hook/i.test(String(script))){ score+=6; achha.push("script mein hook likha hai"); }
  else { score-=8; kami.push("script mein pehle 3 second ka hook likha nahi hai"); } }
 score=Math.max(0,Math.min(100,score));
 const core=t.replace(/\s*\|\s*.*/,"").replace(/^(long|shayari reel|reel)\s*[:\-—]?\s*/i,"").trim()||t;
 const variants=[`3 galtiyan: ${core}`,`${core} — kyun sab galat karte hain?`];
 return {score,kami,achha,variants};
}
function ansTitleHook(raw){
 const m=String(raw||"").match(/[:\-—]\s*(.+)$/);
 const given=m&&m[1].trim().length>3?m[1].trim():null;
 if(m&&/^(title|hook)$/i.test(m[1].trim()))
  return `Asal title likho, phir jaanchunga — jaise “title sudharo: 3 galtiyan jo sab karte hain”. Sirf “title” shabd ki jaanch nahi hoti.`;
 if(given&&!/title|hook/i.test(given)){
  const c=titleCheck(given,detectChannel(" "+normText(raw)+" "),null);
  return `Title jaanch: “${given}” — score ${c.score}/100\n`+
   (c.achha.length?`Achha: ${c.achha.join(" • ")}\n`:"")+
   (c.kami.length?`Kami: ${c.kami.join(" • ")}\n`:"Kami kuch nahi, title pakka hai.\n")+
   `Sudhra andaaz (chuno, main khud title nahi badlunga):\n1. ${c.variants[0]}\n2. ${c.variants[1]}`;
 }
 const cand=(db.posts||[]).filter(p=>["SCRIPT","MAKING","READY","APPROVED"].includes(p.status));
 if(!cand.length) return `Title jaanch ke liye pipeline mein Script/Ban rahi/Ready wali reel hi nahi hai. Title dekar bhi jaanch sakte ho — “title sudharo: tumhara title”.`;
 const scored=cand.map(p=>({p,c:titleCheck(p.title,p.channel,p.script)})).sort((a,b)=>a.c.score-b.c.score);
 return `Title/hook jaanch — sabse kamzor pehle (${cand.length} reel naapi):\n`+
  scored.slice(0,4).map(({p,c},i)=>`${i+1}. [${c.score}/100] “${p.title}” (${CHANNELS[p.channel]?.name||p.channel})\n   Kami: ${c.kami.join(" • ")||"kuch nahi"}\n   Andaaz: ${c.variants[0]}`).join("\n")+
  `\n\nTitle badalna tumhara faisla hai — main salah dunga, khud nahi badlunga. Ek title dekar jaanchna ho toh “title sudharo: …” likho.`;
}

/* --- Quota / limit hisaab (nakli limit nahi, asal ginati) --- */
function ansQuota(){
 const days7=Array.from({length:7},(_,i)=>plusDays(i));
 const lines=Object.entries(CHANNELS).map(([k,c])=>{
  const sched=db.posts.filter(p=>p.channel===k&&ACTIVE(p)&&days7.includes(p.scheduleDate)&&!db.paused[k]).length;
  const posted=db.posts.filter(p=>p.channel===k&&!ACTIVE(p)).length;
  const long=db.posts.filter(p=>p.channel===k&&p.format==="long").length;
  const kami=Math.max(0,c.target-sched);
  return `${c.name}: agle 7 din schedule ${sched}/${c.target} lakshya${kami?` — ${kami} kam, roz lagbhag ${Math.ceil(kami/7)} aur chahiye`:" — lakshya poora"} • kul posted ${posted} • long video ${long}/${c.longTarget} mahina${db.paused[k]?" • channel RUKA hai":""}`;
 });
 const usage=db.usage||{};
 const aiNames=["Groq","Gemini","NVIDIA","Cloudflare","Pollinations"];
 const aiPending=loadAIQueue().filter(x=>x.status!=="answered").length;
 const s=stats();
 return `Quota/limit hisaab, asal ginati se:\n`+lines.join("\n")+
  `\nShayari bank: ${s.shayariUnused.length} unused (hafte ko 3 chahiye)${s.shayariUnused.length<3?" — bank bharna padega":""}`+
  `\nApproval load: ${s.ready.length} ready • Reply load: ${s.replyP.length} baaki • Queue: ${s.queue.length} kaam`+
  `\nAI ginati: ${aiNames.map(n=>`${n} ${(usage[n]||{}).calls||0} call`).join(" • ")} • AI queue intezaar: ${aiPending} • Nightly prompt: ${(db.nightlyPrompts||[]).length}`+
  `\nSaaf baat: provider ki asal limit app ke paas nahi hai, isliye nakli quota bar nahi dikhaunga — ginati yahi hai, limit provider par jaanchni hogi. Key GitHub Secrets/backend mein hai, yahan kabhi nahi.`;
}

/* --- Backup yaad --- */
/* Cycle119: mgmtLastBackup laundering band — stored "2099-01-01..."
   par age negative hokar "Backup taza hai, fikar nahi" jhooth bolta
   tha, aaj ki tareekh+junk bhi fresh ginata tha, "x" par "null din
   pehle" dikhta tha. Writer (export, ekmatra) hamesha
   new Date().toISOString() likhta hai; wahi exact shape + asal
   calendar date (round-trip) + bhavishya nahi (24 ghante clock-skew
   chhoot — ghadi aage karke backup liya, phir sahi ki, toh asal
   backup jhootha invalid na ho; Mercury audit APPROVE-WITH-TWEAKS
   1857 token) chalega, baaki null = record nahi, chetaavni dikhegi. */
function loadLastBackup(){
 try{ const v=localStorage.getItem("mgmtLastBackup");
  if(typeof v!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(v)) return null;
  const ms=Date.parse(v);
  if(!Number.isFinite(ms)||new Date(ms).toISOString()!==v) return null;
  if(ms>Date.now()+24*60*60*1000) return null;
  return v; }catch{}
 return null;
}
function backupState(){
 const last=loadLastBackup();
 const age=last?_ageDays(String(last).slice(0,10)):null;
 let bytes=0; try{ bytes=(localStorage.getItem("mgmtAppV1")||"").length; }catch{}
 return {last,age,bytes};
}
function ansBackup(){
 const b=backupState(), c=cloudCfg();
 return `Backup ka hisaab:\n`+
  (b.last?`Aakhri backup export: ${String(b.last).slice(0,16).replace("T"," ")} (${b.age===0?"aaj":b.age+" din pehle"})`
   :`Is app se backup export ka koi record nahi hai — ho sakta hai kabhi liya hi na ho.`) +
  `\nData: ${db.posts.length} content, ${db.replies.length} reply, ${db.shayari.length} shayari, queue ${loadQueue().length} kaam — lagbhag ${Math.max(1,Math.round(b.bytes/1024))} KB is device par.`+
  `\nCloud sync: juda hai${(authCfg()&&authCfg().access_token)?" aur login bhi hai":" par login nahi hai — Settings mein Cloud login karo"}`+
  ((b.age===null||b.age>=7)?`\n\nChetaavni: ${b.age===null?"backup ka record nahi":b.age+" din ho gaye"} — Settings se JSON backup export karke 3 jagah rakho (phone, laptop, cloud). Main yaad dila sakta hoon, export tumhare tap se hoga.`
   :`\nBackup taza hai, fikar nahi. Agla yaad main 7 din par dila dunga.`);
}

/* --- Khaali din bharna: plan pehle, haan ke baad hi schedule lagega --- */
function emptyDayPlan(){
 const days=Array.from({length:7},(_,i)=>plusDays(i));
 const khaali=days.filter(d=>!db.posts.some(p=>p.scheduleDate===d&&ACTIVE(p)));
 const stageRank={APPROVED:0,READY:1,MAKING:2,SCRIPT:3,IDEA:4};
 const ummeedvaar=(db.posts||[]).filter(p=>ACTIVE(p)&&!p.scheduleDate&&p.rights!=="red"&&!db.paused[p.channel])
  .sort((a,b)=>(stageRank[a.status]-stageRank[b.status])||String(a.created||"").localeCompare(String(b.created||"")));
 const assignments=khaali.slice(0,ummeedvaar.length).map((date,i)=>({
  id:ummeedvaar[i].id,title:ummeedvaar[i].title,channel:ummeedvaar[i].channel,
  date,time:"",prevDate:ummeedvaar[i].scheduleDate||"",prevTime:ummeedvaar[i].scheduleTime||""}));
 return {khaali,assignments,ummeedvaar};
}
function ansEmptyDays(wantFill){
 const {khaali,assignments,ummeedvaar}=emptyDayPlan();
 if(!khaali.length) return `Agle 7 din mein ek bhi din khaali nahi hai — schedule bhara hua hai, ye plus point hai.`;
 let out=`Agle 7 din mein ${khaali.length} din khaali hai: ${khaali.map(dateLabel).join(", ")}.\n`;
 if(!ummeedvaar.length){
  const hot=stats().trends.find(t=>t.score>=8), unused=stats().shayariUnused;
  out+=`Pipeline mein bina-tareekh wala surakshit content bhi nahi hai (rights red/ruke channel wala main nahi lunga), isliye din khud nahi bhar sakta.\nSalah: `+
   [hot?`garam trend “${hot.topic}” (${hot.score}/10) se idea banao`:null,
    unused.length?`shayari bank ki ${unused.length} unused shayari se reel banao`:null,
    `long video topic chuno (${Object.values(LONG_PLAN.topics).flat()[0]})`].filter(Boolean).join(" • ")+
   `.\nNaya idea pipeline mein daalo, phir “khaali din bharo” bolo — jagah main bana dunga.`;
  return out;
 }
 out+=`Bharne ka plan (bina-tareekh wali reel, ready pehle, rights red bahar):\n`+
  assignments.map(a=>`• ${dateLabel(a.date)} — “${a.title}” (${CHANNELS[a.channel]?.name||a.channel})`).join("\n");
 if(khaali.length>assignments.length)
  out+=`\n${khaali.length-assignments.length} din phir bhi khaali rahega — utna content pipeline mein hai hi nahi, naya idea chahiye.`;
 if(wantFill){
  pendingConfirm={type:"fill_days",assignments,label:"khaali din bharna"};
  out+=`\n\nPakka? “Haan” bolo toh ye ${assignments.length} schedule lag jayega (post nahi hoga, sirf tareekh lagegi). “Nahi” bolo toh kuch nahi badlega. Lagane ke baad “schedule wapas lo” se undo bhi hoga.`;
 } else out+=`\n\nLagana hai toh “khaali din bharo” bolo — pehle pakka puchhunga, haan ke baad hi lagega.`;
 return out;
}
function applyFillDays(assignments){
 const done=[];
 for(const a of assignments){ const p=db.posts.find(x=>x.id===a.id);
  if(p&&ACTIVE(p)&&!p.scheduleDate){ p.scheduleDate=a.date; p.scheduleTime=a.time; done.push(a); } }
 if(done.length){ save();
  try{ localStorage.setItem("mgmtScheduleUndo",JSON.stringify({when:new Date().toISOString(),changes:done})); }catch{}
  try{ renderAll(); }catch{} }
 return done.length
  ?`Ho gaya — ${done.length} khaali din bhar diya:\n`+done.map(a=>`• ${dateLabel(a.date)} — “${a.title}”`).join("\n")+
   `\nPost nahi hua hai, sirf schedule laga hai. Wapas lena ho toh “schedule wapas lo” bolo.`
  :`Kuch nahi laga — woh reel ab pipeline mein us haal mein nahi hai. “Khaali din” bolkar naya plan banao.`;
}
/* Cycle117: schedule-undo laundering band — stored changes bina jaanch
   laut-te the: prevDate object/array seedha post.scheduleDate/Time mein
   ghus jata tha (save ke saath db mein), null entry par doScheduleUndo
   crash hokar record hamesha atka rehta tha, aur junk entry bhi confirm
   ginati mein judti thi. Writer (applyFillDays, ekmatra) hamesha
   {when,changes:[{id,date,prevDate,prevTime}]} string shape likhta hai;
   wahi chalega, malformed entry gir jayegi (blank nahi — asal purani
   tareekh andaze se mitana nahi). Mercury audit APPROVE (2938 token). */
function loadScheduleUndo(){
 try{ const u=JSON.parse(localStorage.getItem("mgmtScheduleUndo"));
  if(!u||typeof u!=="object"||Array.isArray(u)||!Array.isArray(u.changes)) return null;
  const kept=u.changes.filter(a=>a&&typeof a==="object"&&!Array.isArray(a)
   &&typeof a.id==="string"&&a.id
   &&typeof a.date==="string"&&a.date&&_cleanScheduleDate(a.date)===a.date
   &&(a.prevDate===undefined||a.prevDate===""||_cleanScheduleDate(a.prevDate)===a.prevDate)
   &&(a.prevTime===undefined||a.prevTime===""||_cleanScheduleTime(a.prevTime)===a.prevTime));
  if(!kept.length) return null;
  return {when:typeof u.when==="string"?u.when:"",
   changes:kept.map(a=>({id:a.id,date:a.date,prevDate:a.prevDate||"",prevTime:a.prevTime||""}))};
 }catch{}
 return null;
}
function doScheduleUndo(){
 const u=loadScheduleUndo(); if(!u) return `Wapas lene ke liye koi schedule badlaav record mein hai hi nahi.`;
 let n=0;
 for(const a of u.changes){ const p=db.posts.find(x=>x.id===a.id);
  if(p&&p.scheduleDate===a.date){ p.scheduleDate=a.prevDate||""; p.scheduleTime=a.prevTime||""; n++; } }
 save(); try{ localStorage.removeItem("mgmtScheduleUndo"); }catch{}
 try{ renderAll(); }catch{}
 return `Schedule wapas le liya — ${n} reel ki tareekh pehle wali ho gayi. Kuch delete nahi hua.`;
}

/* --- Approval ek-ek karke chalana (har reel par alag haan) --- */
let approvalWalk=null;
function approvalItemText(){
 const ready=stagePosts("READY");
 if(!ready.length){ const done=approvalWalk?approvalWalk.done:0; approvalWalk=null;
  return `Approval walk poori — inbox khaali hai.${done?` Is baar ${done} reel niptayi.`:""} Kuch post nahi hua, approve wali schedule par tumhari haan se jayegi.`; }
 const p=ready[0];
 approvalWalk.currentId=p.id;
 const kami=[!p.description?"description khaali":null,!p.caption?"caption khaali":null,
  !p.scheduleDate?"tareekh nahi":null,p.rights!=="green"?`rights ${p.rights}`:null,
  !hasMedia(p)?"media abhi nahi aaya (bina dekhe haan hogi)":null].filter(Boolean);
 return `Approval ${approvalWalk.done+1} — ek-ek karke, jaldi nahi:\n“${p.title}” (${CHANNELS[p.channel]?.name||p.channel} • ${PLATFORM_HI[p.platform]||""}${p.scheduleDate?` • ${dateLabel(p.scheduleDate)} ${p.scheduleTime||""}`:""})\n`+
  (p.script?`Script: ${String(p.script).slice(0,120)}\n`:"")+
  (kami.length?`Dhyaan: ${kami.join(" • ")}.\n`:`Sab bhara hai — description, caption, tareekh, rights saaf.\n`)+
  (p.rights==="red"?`Rights RED hai — “haan” par bhi main approve nahi karunga. Music/media badlo.\n`:"")+
  `Bolo: “haan” = approve • “na” = roko (Idea mein wapas) • “agla” = chhodo • “band” = walk band. Baaki ${ready.length-1} reel iske baad hai.`;
}
function startApprovalWalk(){
 pendingConfirm=null;
 approvalWalk={done:0,currentId:null,awaitingNoMediaId:null};
 return approvalItemText();
}
function approvalWalkReply(t){
 const s=t.trim();
 const p=db.posts.find(x=>x.id===(approvalWalk&&approvalWalk.currentId))||stagePosts("READY")[0];
 if(/^(band|band karo|ruk jao|khatm|stop)\b/.test(s)){ const done=approvalWalk.done; approvalWalk=null;
  return `Approval walk band kar di. Is baar ${done} reel niptayi, baaki jaisi thi waisi hai. Phir chalana ho toh “approval ek ek karke chalao” bolo.`; }
 if(!p){ approvalWalk=null; return `Approval inbox khaali ho gaya hai, walk band.`; }
 /* B6: walk ke beech reel ka status badal gaya ho toh haan/na uspar nahi lagega */
 if(p.status!=="READY"){
  const bad=p; approvalWalk.currentId=null; approvalWalk.awaitingNoMediaId=null;
  return `RUKO — “${bad.title}” ab Ready nahi hai (abhi ${STAGE_HI[bad.status]||bad.status} par hai), isliye tumhari haan/na uspar nahi lagayi. Kuch approve nahi hua.\n\n`+approvalItemText(); }
 if(/^(haan|ha|approve|approve karo|haan approve|pakka)\b/.test(s)){
  if(p.rights==="red") return `RUKO — “${p.title}” rights red hai, approve nahi hoga chahe haan bolo. “Na” bolkar roko ya “agla” bolkar chhodo.\n\n`+approvalItemText();
  approvalWalk.awaitingNoMediaId=null;
  if(!markApproved(p)) return `RUKO — “${p.title}” ka media/exact SHA abhi nahi aaya hai, bina dekhe approval band hai. Media aane par hi haan chalegi. “Na” = roko • “agla” = chhodo • “band” = walk band.`;
  approvalWalk.done++; save(); try{ renderAll(); }catch{}
  return `Approve ho gaya: “${p.title}” (${p.approved_at.slice(0,16).replace("T"," ")}). Post abhi nahi hua — posting backend karega, POSTED backend confirmation (posted_url/posted_at) par hi hoga.\n\n`+approvalItemText(); }
 if(/^(na|nahi|roko|rok do)\b/.test(s)){
  approvalWalk.awaitingNoMediaId=null;
  p.status="IDEA"; approvalWalk.done++; save(); try{ renderAll(); }catch{}
  return `Rok diya: “${p.title}” Idea mein wapas gayi, delete nahi hui.\n\n`+approvalItemText(); }
 if(/^(agla|agli|chhodo|skip|baad mein)\b/.test(s)){
  if(stagePosts("READY").length<2) return `Chhodne ke liye dusri reel hai hi nahi — sirf yahi ek ready hai. “Haan”, “na” ya “band” bolo.\n\n`+approvalItemText();
  /* Chhodi hui reel ko peeche bhejo taaki agli aaye — data nahi badlega, kram badlega */
  approvalWalk.awaitingNoMediaId=null;
  const idx=db.posts.indexOf(p); db.posts.splice(idx,1); db.posts.push(p);
  return `Chhod diya: “${p.title}” baad ke liye rakhi.\n\n`+approvalItemText(); }
 return null;
}

function isComplexAIQuestion(raw,t){
 const has=(...ws)=>ws.some(w=>t.includes(w));
 const words=t.trim().split(/\s+/).filter(Boolean).length;
 if(has("kis format","kaunsa format","kya hona chahiye","strategy","predict","suggest","behtar rahega","zyada chalega","jyada chalega","retention kaise","growth kaise","algorithm","samjhao","explain","tulna karke","compare karke")) return true;
 /* Jad/proof wala mushkil sawal backend ko — keyword jawab nahi */
 if(words>=7&&has("reservation","photo_post","photo post","nightly","proof","jad","fail kyun","kyun atka","kyun nahi bana","blocked kyun","takraav kyun","sync fail","mp4 probe","ace-step","ace step")) return true;
 return words>=11&&has(" aur "," vs "," ya ")&&(raw.includes("?")||has("kya","kaun","kis","kaise","kyun"));
}

function botAnswer(raw){
 const t=" "+normText(raw)+" ";
 const has=(...ws)=>ws.some(w=>t.includes(w));
 const ch=detectChannel(t);
 const prevChannel=chatCtx.channel, prevIntent=chatCtx.intent;
 if(ch) chatCtx.channel=ch;
 const remember=(intent,ans)=>{ chatCtx.intent=intent; return ans; };

 /* Sabse upar suraksha — key chat mein aaye toh wahi rukegi, kahin nahi jayegi */
 const secret=secretGuard(raw);
 if(secret){ pendingConfirm=null; approvalWalk=null; return remember("suraksha",secret); }
 /* Madhav suraksha — delete ki baat yahi rukegi */
 const guard=madhavGuard(t);
 if(guard){ pendingConfirm=null; approvalWalk=null; return remember("madhav-suraksha",guard); }
 /* Approval walk chal rahi ho toh haan/na/agla wahi niptayega */
 if(approvalWalk){
  const walkAns=approvalWalkReply(t);
  if(walkAns) return remember("approval-walk",walkAns);
  approvalWalk=null; /* dusra sawal = walk band, jawab normal chalega */
 }
 /* Feature badlaav ka confirm — haan bina kuch nahi badlega */
 const pendingAns=handlePendingConfirm(t);
 if(pendingAns) return remember("feature",pendingAns);
 const featAns=featureIntent(raw,t);
 if(featAns) return remember("feature",featAns);
 /* Bina haan post nahi, poora data delete nahi — seedha rok, queue bhi nahi */
 const destr=destructiveGuard(t);
 if(destr) return remember("suraksha",destr);
 /* Sawal wala post/upload zikr guard mein nahi fansta (postGuard
    ke andar sawal-chhoot hai) — mushkil sawal aage
    isComplexAIQuestion se backend AI ko jayega, generic guard
    jawab nahi milega. */
 const postg=postGuard(t,raw);
 if(postg) return remember("suraksha",postg);
 /* Mushkil sawal keyword intent se PEHLE backend ko (16 Dec):
    sawal mein "takraav/atka/gaana" shabd aate hi woh schedule
    wale generic jawab mein fans jata tha, backend tak jaata hi
    nahi tha. Seedhe chhote aadesh complex nahi hote, woh neeche
    keyword raaste se hi chalenge. */
 if(isComplexAIQuestion(raw,t)) return remember("ai",aiRouterAsk(raw.trim()));
 if(has("approval ek ek","ek ek karke approval","approval chalao","approval niptao","ek ek karke chalao"))
 return remember("approval-walk",startApprovalWalk());
 if(has("atka kaam","atka hua","kya atka","atke kaam","stuck"))
 return remember("stuck",ansStuck());
 if(has("takraav","takkar","conflict","ek hi samay do"))
 return remember("conflict",ansConflicts());
 if(has("khaali din bharo","khali din bharo","schedule bharo","din bhar do"))
 return remember("empty-days",ansEmptyDays(true));
 if(has("khaali din","khali din","din khaali"))
 return remember("empty-days",ansEmptyDays(false));
 if(has("duplicate","anti repeat","dohraav","ek jaisi reel","ek jaise title","repeat ho raha"))
 return remember("duplicate",ansDuplicates());
 if(has("title sudharo","title jaancho","hook sudharo","hook jaancho","title kaisa","hook kaisa","title check"))
 return remember("title",ansTitleHook(raw));
 if(has("quota","limit hisaab","limit ka hisaab","lakshya kitna bacha","target hisaab"))
 return remember("quota",ansQuota());
 if(t.trim()==="backup"||has("backup kab","backup yaad","backup ka hisaab","backup liya","backup kya hai","backup status"))
 return remember("backup",ansBackup());
 if(has("snapshot"))
 return remember("backup",`Snapshot matlab surakshit purani copy. Health repair se pehle app khud snapshot rakhta hai — “health rollback” bolo toh pehle pakka puchhunga, phir wahi purana data wapas aayega.\n\n`+ansBackup());
 if(has("meri powers","tumhari powers","powers batao","powers kya","superpower","kya nahi kar sakte","kya kya kar sakte","taakat batao","kitni power"))
 return remember("powers",ansPowers());
 if(has("aaj ka plan","din ka plan","aaj kya karun","kya karun aaj")||t.trim()==="plan banao")
 return remember("plan",ansDayPlan());
 if(has("kyun pehle","kyun sabse pehle","score kyun","wajah batao"))
 return remember("priority",ansWhyFirst());
 if(has("plan dikhao","feature plan","plan batao"))
 return remember("queue",ansQueuePlan(raw,t));
 if(has("health check","gadbad","app jaancho","jaanch karo","sab theek hai kya app","data kharab"))
 return remember("health",ansHealth());
 if(has("ai router","router ka haal","smart ai ka haal","backend ka haal"))
 return remember("ai",ansAIRouter());
 const aiAsk=raw.match(/^(?:ai se puchho|smart ai se puchho|ai ko bhejo)[:\-]?\s*(.+)/i);
 if(aiAsk) return remember("ai",aiRouterAsk(aiAsk[1].trim()));

 /* Queue ke seedhe aadesh pehle */
 if(queueDoneCommand(raw,t))
 return remember("queue",markQueueDone(raw,t));
 if(has("ho gaya")&&has("queue","kaam")&&has("kya","kitne","baaki"))
 return remember("queue",ansQueueList());
 const explicitQueue=raw.match(/queue\s*(mein|me|par)?\s*(daal|laga|add)[^::-]*[::-]\s*(.+)/i)||raw.match(/^kaam[:\-]\s*(.+)/i);
 if(explicitQueue) return remember("queue",addToQueue(explicitQueue[explicitQueue.length-1].trim()));

 /* Kaam/change — sawal nahi, karne wali baat */
 const isQuestion=QUESTION_WORDS.some(w=>t.includes(" "+w))||raw.includes("?");
 if(!isQuestion&&WORK_WORDS.some(w=>t.includes(w)))
 return remember("queue",addToQueue(raw.trim()));

 if(has("namaste","hello","hey","ram ram")||t.trim()==="hi")
 return remember("briefing",`Namaste Rishabh! Main Chotu, teenon channel ka hisaab taiyaar rakhta hoon.\n\n`+ansBriefing());

 /* Post khoj: title ke shabd milein toh wahi post batao, bank nahi */
 if(has("kahan hai","kidhar hai","kahan gayi","kahan gaya","status kya","kis stage")){
  const words=t.split(/\s+/).filter(w=>w.length>3&&!["kahan","kidhar","wali","wala","reel","video","post","status","stage"].includes(w));
  const hit=db.posts.map(x=>({x,n:words.filter(w=>normText(x.title).includes(w)).length})).filter(o=>o.n>=1).sort((a,b)=>b.n-a.n)[0];
  if(hit) return remember("search",`"${hit.x.title}" — ${(CHANNELS[hit.x.channel]||{}).name||"channel tay nahi"}, abhi ${STAGE_HI[hit.x.status]} stage mein hai${hit.x.scheduleDate?`, schedule ${hit.x.scheduleDate} ${hit.x.scheduleTime||""}`:", schedule abhi nahi laga"}. Rights: ${hit.x.rights}.`);
  if(has("reel","video","post")) return remember("search","Is naam ka koi post pipeline mein nahi mila. Title ke sahi shabd bolo, main dhoondh dunga.");
 }
 /* Khaas topic pehle — "gaana kab dalega"gaana hai, agla-post nahi */
 if(/^\s*suno\b/.test(t)&&!has("gaana","gana","song"))
 return remember("help",`Haan bhai, sun raha hoon — bolo, kya kaam hai? “Briefing do” bolo toh teenon channel ka hisaab dunga, kaam likho toh queue mein laga dunga.`);
 if(has("gaana","gana","song")) return remember("gaana",ansGaana());
 if(has("shayari","shayri")){
 const mood=["romantic","sad","funny","attitude","dard","mohabbat"].find(m=>t.includes(m));
 return remember("shayari",ansShayari(mood));
 }
 if(has("uska agla","uski agli","agla post","agli reel","kab dalega","kab dalegi","kab aayega","kab post hoga","next post"))
 return remember("next",ansNext(ch||prevChannel));

 /* Follow-up: pichhle sawal ka channel/context yaad hai */
 const followUp=has("aur batao","aur kya","uska","uski","uske","iske","iski","wahi","phir kya");
 if(followUp&&!ch){
 if(prevChannel&&has("uska","uski","uske","iske","iski","wahi"))
 return remember("channel",ansChannelDeep(prevChannel));
 if(prevIntent==="priority"){ const adv=adviceScored();
 return adv.length>5?`Baaki salah bhi suno:\n\n`+adv.slice(5).map((a,i)=>`${i+6}. [${a.score}] ${a.text}`).join("\n\n"):`Salah ki poori list upar de di hai, usse zyada kuch atka nahi hai.`; }
 if(prevIntent==="briefing") return remember("priority",ansPriority());
 if(prevIntent==="approval") return remember("stage",ansStageList("READY"));
 if(prevIntent==="analysis") return remember("analysis",ansAnalysis());
 if(prevChannel) return remember("channel",ansChannelDeep(prevChannel));
 }
 /* Mushkil / strategic / compound sawal seedha smart AI router ko — shallow keyword mein na fanse */
 if(isComplexAIQuestion(raw,t)) return remember("ai",aiRouterAsk(raw.trim()));
 if(has("queue","kaam ki list","mere kaam")) return remember("queue",ansQueueList());
 if(has("approval","approve","ready kitne","ready hai","kaunsi reel ready","haan baaki")) return remember("approval",ansApproval());
 if(has("ban rahi","making")) return remember("stage",ansStageList("MAKING"));
 if(has("script stage","script mein")) return remember("stage",ansStageList("SCRIPT"));
 if(has("idea stage","idea mein kitne")) return remember("stage",ansStageList("IDEA"));
 if(has("approved kitne","approved wali")) return remember("stage",ansStageList("APPROVED"));
 if(has("kal kya","kal ka post","kal post","kal ka schedule","kal kya hai")) return remember("today",ansTomorrow());
 if(has("aaj kya","aaj ka post","aaj post","aaj kya hai","today")) return remember("today",ansToday());
 if(has("schedule","agle 7","7 din","hafta","kab post")) return remember("schedule",ansSchedule(ch));
 if(has("trend","garam","chal raha hai")) return remember("trend",ansTrend(ch));
 if(has("analysis","views","retention","flop","winner","perform","sabse best","sabse zyada","top reel")) return remember("analysis",ansAnalysis());
 if(has("reply","comment","dm","jawab baaki")) return remember("reply",ansReply());
 if(has("long","lamba video","monetize","monetise")) return remember("long",ansLong(ch));
 if(has("rights","red wali","copyright")) return remember("rights",ansRights());
 if(has("adhura","bina tareekh","khaali kya","missing")) return remember("missing",ansMissing());
 if(has("generation","seo","title kaise","description","caption","hashtag")) return remember("generation",ansGeneration());
 if(has("ai routing","kaunsa ai","quota","api key","nightly")) return remember("ai",ansAI());
 if(has("backup")) return remember("backup",ansBackup());
 if(has("sync","cloud","data kahan")) return remember("sync",ansSync());
 if(has("checklist","status kya","sab theek")) return remember("checklist",ansChecklist());
 if(has("pipeline","stage","kaise chalta","process")) return remember("pipeline",ansPipeline());
 if(has("kaun aage","compare","sabse achha channel","best channel")) return remember("compare",ansCompare());
 if(!ch&&has("briefing","subah ka haal","summary","report do","overview","poora haal"))
 return remember("briefing",ansBriefing());
 if(has("sabse zaroori","kya karna chahiye","salah","dikkat","atka","pending kya","kya bacha","kitna bacha","chetaavni","dhyaan do","problem"))
 return remember("priority",ansPriority());
 if(ch) return remember("channel",ansChannelDeep(ch));
 if(has("channel","teenon","sab ka haal","haal batao","kya haal")) return remember("channels",ansChannels());
 if(has("madad","help","kya kar sakte","kya puchh","tum kaun")) return remember("help",ansHelp());
 if(has("ai jawab","jawab aaya","mushkil sawal ka jawab")){ const ans=loadAIQueue().filter(x=>x.status==="answered");
  return remember("ai",ans.length?ans.map(x=>`Sawal: ${x.question}\nJawab (${x.provider||"AI"}): ${x.answer}`).join("\n\n")
  :"Abhi koi AI jawab nahi aaya hai. Mushkil sawal queue mein hai, nightly pack import karte hi jawab yahan milega — “AI jawab” bolna."); }
 const found=ansSearchPost(raw);
 if(found) return remember("search",found);
 return remember("ai",aiRouterAsk(raw.trim()));
}

/* Chat panel kholna/band karna */
let chatWelcomed = false;
function toggleChat(open){
 const panel = document.getElementById("chatPanel");
 const willOpen = open !== undefined ? open : !panel.classList.contains("open");
 panel.classList.toggle("open", willOpen);
 /* Band panel keyboard/SR se bahar (pehle opacity-0 par bhi tabbable tha);
    aria-modal NAHI — panel modal nahi hai, peeche ka app chalta rehta hai */
 panel.inert=!willOpen;
 panel.setAttribute("aria-hidden",willOpen?"false":"true");
 const fab=document.getElementById("chatFab");
 if(fab)fab.setAttribute("aria-expanded",willOpen?"true":"false");
 if(willOpen){
 renderQueue(); updateChatVoiceBtn(); setMood("happy");
 if(!chatWelcomed){
 chatWelcomed = true;
 const s=stats(), adv=adviceItems();
 chatAdd(`Namaste Rishabh! Main Chotu, uchhal-kood ke taiyaar — par baat sirf kaam ki.\n`+
 `Aaj ${s.dueToday.length} post schedule par, ${s.ready.length} approval baaki, ${s.replyP.length} reply baaki, queue mein ${s.queue.length} kaam.\n`+
 (adv.length?`Sabse zaroori: ${adv[0]}\n`:`Sab saaf hai, kuch atka nahi.\n`)+
 `\n“Briefing do” bolo toh poora hisaab, “aaj ka plan” bolo toh din ka plan khud bana dunga. Kaam likhoge toh queue mein laga dunga.`,"bot");
 }
 setTimeout(()=>document.getElementById("chatInput").focus(), reducedMotion()?0:380);
 }
}
document.getElementById("chatFab").addEventListener("click",()=>toggleChat());
document.getElementById("chatClose").addEventListener("click",()=>toggleChat(false));
/* Awaaz toggle — feature flag chotu_voice, record ke saath, rollback mumkin.
 CSP sakht hai, isliye inline handler nahi, addEventListener hi. */
function updateChatVoiceBtn(){
 const btn=document.getElementById("chatVoiceToggle"); if(!btn) return;
 const on=isFeatureOn("chotu_voice");
 btn.textContent=on?"Awaaz: chalu":"Awaaz: band";
 if(btn.setAttribute){
  btn.setAttribute("aria-pressed",on?"true":"false");
  btn.setAttribute("aria-label",on?"Chotu ki awaaz band karo":"Chotu ki awaaz chalu karo");
 }
}
(function wireChatVoiceToggle(){
 const btn=document.getElementById("chatVoiceToggle"); if(!btn) return;
 updateChatVoiceBtn();
 btn.addEventListener("click",()=>{
  const to=!isFeatureOn("chotu_voice");
  setFeature("chotu_voice",to,"Chat toggle se, Rishabh ki haan");
  if(!to) stopSpeaking();
  updateChatVoiceBtn();
  toast(to?"Chotu ki awaaz chalu ho gayi":"Chotu ki awaaz band ho gayi — likha jawab aata rahega");
 });
})();
document.addEventListener("keydown",e=>{ if(e.key==="Escape") toggleChat(false); });
document.getElementById("chatChips").addEventListener("click",e=>{
 const chip = e.target.closest("[data-q]"); if(!chip) return;
 chatAdd(chip.dataset.q,"me"); chatReply(botAnswer(chip.dataset.q));
});
withSubmitGuard("chatForm",e=>{
 e.preventDefault();
 const input = document.getElementById("chatInput");
 const text = input.value.trim(); if(!text) return;
 input.value = "";
 chatAdd(secretGuard(text)?"••• (key jaisi cheez — chhupa di)":text,"me"); chatReply(botAnswer(text));
});


const _bootHealth=healthCheck(true); if(_bootHealth&&_bootHealth.fixed&&_bootHealth.fixed.length){ try{localStorage.setItem("mgmtAppV1",JSON.stringify(db));}catch{} } applyFeatureFlags();
renderAll(); net();
if("serviceWorker"in navigator) navigator.serviceWorker.register("sw.js").catch(()=>{});

// PWA install — button hamesha dikhega (standalone/installed par chhupega)
let deferredInstall=window.__installPrompt||null;
const _standalone=window.matchMedia&&window.matchMedia("(display-mode: standalone)").matches||window.navigator.standalone===true;
function _showInstallBtn(){const b=document.getElementById("installBtn");if(b)b.hidden=_standalone;}
_showInstallBtn();
window.addEventListener("beforeinstallprompt",e=>{
  e.preventDefault(); deferredInstall=e; window.__installPrompt=e; _showInstallBtn();
});
window.addEventListener("appinstalled",()=>{
  deferredInstall=null; window.__installPrompt=null;
  const b=document.getElementById("installBtn"); if(b) b.hidden=true;
});
document.addEventListener("click",async e=>{
  if(!(e.target && e.target.id==="installBtn"))return;
  const promptEvent=deferredInstall||window.__installPrompt;
  if(promptEvent){
    promptEvent.prompt();
    try{ await promptEvent.userChoice; }catch(_){}
    deferredInstall=null; window.__installPrompt=null;
    return;
  }
  alert("App lagane ke liye:\n\n1) Chrome ke upar-right ⋮ menu dabao\n2) 'Install app' chuno (agar 'Add to Home screen' dikhe toh wahi chuno)\n3) Install dabao — Chotu wala icon home screen par aayega\n\nAgar 'Install app' na dikhe: page ek baar refresh karo, 10-20 second ruko, phir ye button dobara dabao. Purana N wala shortcut pehle delete kar do.");
});


/* Bubble lines — asal ginati se, jhooth nahi. Pure function:
   stats jo hai wahi bolega; zero par woh line hi nahi banegi. */
function chotuUpdateLines(s){
 const lines=[];
 if(s.ready>0) lines.push({text:"Approval mein "+s.ready+" ready "+(s.ready===1?"hai":"hain")+" — dekho ge?",tab:"approval",label:"Approval kholo"});
 if(s.reply>0) lines.push({text:s.reply+" reply baaki "+(s.reply===1?"hai":"hain")+", draft taiyaar kar doon?",tab:"replies",label:"Reply kholo"});
 if(s.due>0) lines.push({text:"Aaj "+s.due+" post schedule par "+(s.due===1?"hai":"hain")+". Calendar dekho ge?",tab:"schedule",label:"Calendar kholo"});
 if(s.offline) lines.push({text:"Net gaya hai — kaam jaari rakho, sync baad mein ho jayega.",tab:"",label:"Theek hai"});
 else if(s.syncOk) lines.push({text:"Sync ho gaya hai, sab taaza hai.",tab:"",label:"Badhaai ho"});
 else if(s.syncBad) lines.push({text:"Sync ruka hai — wajah upar pill mein likhi hai.",tab:"settings",label:"Settings kholo"});
 (s.paused||[]).forEach(n=>lines.push({text:n+" ruka hua hai. Phir chalu karna hai?",tab:"channels",label:"Channels kholo"}));
 if(s.ready===0&&s.reply===0&&s.due===0&&!s.offline)
  lines.push({text:"Sab saaf hai. Aaj ka sabse zaroori kaam poochho ge?",tab:"chat",label:"Chotu se poochho"});
 return lines;
}

/* ============================================================
   Chotu companion v2 (25 Dec) — asal wajood: chalta, khelta,
   phenko toh udta, ghumao toh chakkar, khaali kabhi nahi baithta,
   asal data se update bubble deta hai. Sirf presentation:
   data/logic se koi lena-dena nahi, galti ho toh chup-chaap band.
   Animation transform/opacity hi; physics rAF, rukte hi band.
   ============================================================ */
(function chotuCompanion(){
 try{
 const el=document.getElementById("chotuBuddy");
 if(!el||!el.classList||typeof el.addEventListener!=="function") return;
 const lift=el.querySelector(".buddy-lift");
 const bubble=document.getElementById("buddyBubble");
 const bubbleText=document.getElementById("buddyBubbleText");
 const bubbleGo=document.getElementById("buddyBubbleGo");
 const bubbleClose=document.getElementById("buddyBubbleClose");
 const bubbleOpts=document.getElementById("buddyBubbleOpts");
 const buddyProp=document.getElementById("buddyProp");
 const menu=document.getElementById("chotuMenu");
 const calm=()=>{ try{ return reducedMotion()||document.body.classList.contains("ff-no-anim"); }catch{ return true; } };
 const STATES=["idle","walk","wave","happy","angry","laptop","sleep","think","dance","fall",
  "clap","heart","dizzy","alert","sit","stretch","sad","spin","fly","bounce","climb","hang",
  "phone","chai","camera","rain","namaste","exercise","sitswing","sneeze","curious","nod",
  "hiccup","thinkq"];
 /* v7 ke 34 animation: [key,naam,kab,live-state,prop,bubble line].
    Live state purane 34 hi hain; prop+bubble har ek ko alag pehchan dete hain. */
 const V7_ANIMS=[
  ["breathe","Saans lena","idle mein","idle","◌","Main yahin hoon bhai, shaant saans le raha hoon."],
  ["eyes","Aankhein daudna","padhte samay","curious","◎","Idhar-udhar dekh raha hoon bhai."],
  ["namaste","Namaste","app khulte hi","namaste","☀","Namaste bhai! Aaj ka kaam dekhein?"],
  ["wave","Haath hilana","Chotu ko bulao","wave","⚑","Main yahin hoon bhai!"],
  ["think","Sochna","sawal par","think","?","Soch raha hoon… idea aa raha hai."],
  ["idea","Idea chamka","idea ready","happy","★","Idea aa gaya bhai!"],
  ["work","Laptop typing","generation chale","laptop","⚙","Laptop khul gaya, kaam chal raha hai…"],
  ["ring","Progress ring","generation %","climb","◍","Ban raha hai bhai, ring bhar raha hai…"],
  ["sync","Sync ghumna","sync dabao","spin","↻","Sync kar raha hoon, sab taaza hoga."],
  ["scan","Latak ke scan","analysis par","hang","⌕","Latak ke jhaank raha hoon, dhyaan se…"],
  ["check","Checklist tick","quality check","nod","✓","Ek-ek karke check ho gaya."],
  ["bell","Ghanti — ready","naya item ready","alert","!","Naya item ready hai bhai, dekho ge?"],
  ["stamp","Final OK stamp","final OK mile","clap","✦","Final OK mil gaya! Thappa lag gaya."],
  ["lock","Posting taala","post ki baat ho","angry","⚷","Posting band hai bhai, taala tumhare paas hai."],
  ["cal","Calendar palatna","calendar/plan","phone","▦","Calendar dekh raha hoon, plan pakka."],
  ["play","Preview dekhna","reel preview","sit","▶","Baith ke preview dekh raha hoon, caption dekho."],
  ["chai","Chai aur gaana","gaana ready","chai","☕","Chai ke saath gaana sun raha hoon bhai, kya dhun hai!"],
  ["cam","Photo khinchna","photo ready","camera","◎","Photo ready bhai, flash!"],
  ["chart","Chart badhna","views badhe","bounce","↗","Views badh rahe hain bhai, upar ja raha hai!"],
  ["gauge","Quota gauge","quota check","hiccup","◐","Quota dekh raha hoon bhai, hichki mein sui bata rahi hai."],
  ["warn","Rukawat — chheenk","error/quota kam","sneeze","⚠","Ruko bhai! Chheenk wali rukawat hai, dekhta hoon."],
  ["fail","Fail — baadal","run fail","sad","☁","Ye wala nahi bana bhai, dobara koshish karenge."],
  ["fix","Theek karna","retry/fix chale","exercise","⚙","Theek kar raha hoon bhai, gear kas raha hai."],
  ["sweep","Safai jhaadu","reject/saaf","walk","≋","Jhaadu chala ke saaf kar diya bhai, purana gaya."],
  ["plane","Reply bhejna","reply/share","fly","➤","Bhej diya bhai, jahaz ud gaya!"],
  ["box","Jhoola — save","save/relax","sitswing","▣","Jhoola jhool raha hoon bhai, sab save hai."],
  ["sleep","Neend","raat/lambi idle","sleep","☾","Thodi der so lu bhai? Nazar kaam par hai…"],
  ["wake","Jagna — angdaai","wapas aao","stretch","☀","Jaag gaya bhai! Angdaai le kar kaam shuru karein?"],
  ["heart","Dil bhejna","chhuo/pasand","heart","♥","Dil tumhare liye bhai."],
  ["dance","Milestone dance","milestone","dance","♪","Milestone ho gaya! Thoda dance!"],
  ["listen","Sunna — mic","voice command","thinkq","●","Sun raha hoon bhai, bolo…"],
  ["dizzy","Chakkar","pakad ke ghumao","dizzy","◎","Sir ghoom gaya! Gir jaunga bhai…"],
  ["fall","Girna bounce","drag chhodo","fall","↓","Arre! Gir ke uchhal gaya."],
  ["rain","Baarish mein chalna","patrol/update","rain","→","Baarish mein chal ke update deta hoon."]];
 let state="idle", busyUntil=0, heldState="", x=null, y=0, rot=0, dir=1, walking=false;
 let alertWanted=false, lastTouch=Date.now(), drag=null, tapAt=0, walkTimer=null;
 let phys=null, bubbleTimer=null, bubbleHideT=null, lastBubbleAt=0, lastBubbleText="";
 let nearCooldown=0, activityTimer=null, lastActivity="";
 function bounds(){
  const w=el.offsetWidth||92, vw=(typeof innerWidth==="number"?innerWidth:1024);
  const left=vw>=1024?322:vw>760?100:8;
  return {min:left,max:Math.max(left,vw-w-118)};
 }
 function applyLift(){
  if(lift) lift.style.transform="translateY("+Math.round(y)+"px) rotate("+Math.round(rot)+"deg)";
 }
 function place(nx,animate,ms){
  const b=bounds(); x=Math.max(b.min,Math.min(b.max,nx));
  el.style.transition=animate&&!calm()?("transform "+ms+"ms linear"):"none";
  el.style.transform="translateX("+Math.round(x)+"px)";
 }
 function setState(next,ms){
  if(!STATES.includes(next)) return;
  state=next;
  STATES.forEach(st=>el.classList.toggle("st-"+st,st===next));
  if(ms>0){ busyUntil=Date.now()+ms;
   setTimeout(()=>{ if(state===next&&Date.now()>=busyUntil-30) resume(); },ms+40); }
 }
 function outfit(){
  /* Samay/mausam/tyohaar ke hisaab se poshaak */
  const now=new Date(), m=now.getMonth(), d=now.getDate(), hr=now.getHours();
  el.classList.toggle("wear-santa",m===11&&d>=23&&d<=26);
  el.classList.toggle("wear-tiranga",(m===7&&d===15)||(m===0&&d===26));
  el.classList.toggle("wear-scarf",!el.classList.contains("wear-tiranga")&&
   (m===10||m===11||m===0||m===1)&&(hr<11||hr>=17));
  el.classList.toggle("wear-cap",!el.classList.contains("wear-santa")&&
   m>=3&&m<=5&&hr>=10&&hr<17);
 }
 function resume(){
  if(heldState){ setState(heldState,0); return; }
  if(calm()){ setState("idle",0); return; }
  if(alertWanted){ walking=false; place(x===null?bounds().min+40:x,false,0);
   setState("alert",0); return; }
  nextActivity();
 }
 function walkTo(target,done){
  const b=bounds(); if(x===null)x=b.min+40;
  target=Math.max(b.min,Math.min(b.max,target));
  const dist=Math.abs(target-x);
  if(dist<26){ if(done)done(); return; }
  dir=target>x?1:-1;
  el.classList.toggle("face-left",dir<0);
  setState("walk",0); walking=true;
  place(target,true,Math.round(dist/0.052)); /* ~52px/s jeevant chaal */
  el._walkDone=done||null;
 }
 el.addEventListener("transitionend",e=>{
  if(!walking||(e&&e.propertyName&&e.propertyName!=="transform")) return;
  walking=false;
  const done=el._walkDone; el._walkDone=null;
  if(done&&!drag&&!heldState){ done(); return; }
  if(alertWanted&&!heldState){ setState("alert",0); return; }
  restThen();
 });
 function restThen(){
  const rest=["sit","sitswing","curious","idle","phone"][Math.floor(Math.random()*5)];
  setState(rest,0);
  clearTimeout(walkTimer);
  walkTimer=setTimeout(()=>{ if(!drag&&!heldState&&!phys) nextActivity(); },
   3200+Math.random()*3600);
 }
 /* Khaali kabhi nahi: samay ke hisaab se activity ghumti rahe */
 function pickActivity(){
  const hr=new Date().getHours(), m=new Date().getMonth();
  let pool;
  if(hr>=23||hr<6) pool=["sleep","sitswing","phone","chai"];
  else if(hr<11) pool=["namaste","chai","exercise","walk","curious","camera"];
  else if(hr<17) pool=["phone","exercise","curious","camera","sneeze","hiccup","climb","walk","thinkq"];
  else pool=["chai","sitswing","dance","camera","phone","curious","hang","walk"];
  if(m>=6&&m<=8) pool.push("rain","rain");
  pool=pool.filter(p=>p!==lastActivity);
  return pool[Math.floor(Math.random()*pool.length)];
 }
 function nextActivity(){
  if(calm()||drag||heldState||phys||document.hidden){ setState("idle",0); return; }
  if(alertWanted){ setState("alert",0); return; }
  outfit();
  const act=pickActivity(); lastActivity=act;
  const b=bounds();
  if(act==="walk"){
   walkTo(b.min+Math.random()*Math.max(60,b.max-b.min),restThen); return; }
  if(act==="climb"){
   walkTo(b.max-30,()=>{ setState("climb",0); tweenY(-66,1500,()=>{
     setState("wave",1600); tweenY(0,1300,()=>setState("bounce",700)); }); });
   return; }
  if(act==="hang"){
   const up=-Math.max(140,(typeof innerHeight==="number"?innerHeight:700)-230);
   tweenY(up,900,()=>{ setState("hang",2800);
    setTimeout(()=>{ if(state==="hang") startPhysics(0,60); },2850); });
   setState("fly",0); return; }
  if(act==="sleep"){ setState("sleep",0);
   clearTimeout(activityTimer);
   activityTimer=setTimeout(()=>{ if(state==="sleep"&&!heldState) setState("stretch",1600); },
    26000); return; }
  const dur={namaste:2400,chai:5200,exercise:4600,camera:2600,phone:5600,
   sneeze:1400,hiccup:1700,curious:2600,thinkq:3200,rain:5600,sitswing:5200,dance:3600}[act]||3000;
  setState(act,dur);
  if(act==="thinkq") setTimeout(()=>{ if(state==="thinkq") maybeBubble(true); },700);
 }
 function tweenY(target,ms,done){
  const y0=y, t0=performance.now();
  const step=t=>{ const p=Math.min(1,(t-t0)/ms);
   y=y0+(target-y0)*(p<.5?2*p*p:1-Math.pow(-2*p+2,2)/2); applyLift();
   if(p<1&&!drag) requestAnimationFrame(step); else if(done)done(); };
  requestAnimationFrame(step);
 }
 /* Phenkna physics: gravity 980px/s2, deewar damping .7, farsh .5
    (Mercury ke number parkhe hue). Rukte hi rAF band — lag nahi. */
 function startPhysics(vx,vy){
  if(calm()){ y=0; rot=0; applyLift(); setState("idle",0); return; }
  phys={vx:vx||0,vy:vy||0,last:performance.now(),hits:0};
  setState("fly",0);
  const step=t=>{
   if(!phys) return;
   const dt=Math.min(40,t-phys.last)/1000; phys.last=t;
   phys.vy+=980*dt; phys.vx*=0.995;
   x+=phys.vx*dt; y+=phys.vy*dt;
   rot+=phys.vx*dt*0.55;
   const b=bounds();
   if(x<b.min){ x=b.min; phys.vx=Math.abs(phys.vx)*0.7; phys.hits++; squash(); }
   if(x>b.max){ x=b.max; phys.vx=-Math.abs(phys.vx)*0.7; phys.hits++; squash(); }
   if(y>=0){ y=0;
    if(Math.abs(phys.vy)>240){ phys.vy=-Math.abs(phys.vy)*0.5; phys.vx*=0.8; phys.hits++; squash(); }
    else { land(); return; } }
   place(x,false,0); applyLift();
   requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
  function squash(){ if(state==="fly"){ setState("bounce",420);
   setTimeout(()=>{ if(phys) setState("fly",0); },430); } }
  function land(){
   const hard=phys.hits>=2||Math.abs(phys.vx)>320;
   phys=null; y=0; rot=0; applyLift(); place(x,false,0);
   if(hard){ setState("fall",1550);
    setTimeout(()=>{ if(state==="fall") setState("dizzy",1500); },1520); }
   else setState("bounce",800);
  }
 }
 /* Update bubble: asal data, 50s cooldown, likhte samay chup */
 function bubbleStats(){
  const ready=db.posts.filter(p=>(p.status==="READY"&&hasMedia(p))||isPreviewReview(p)).length+previewJobs().length;
  const st=loadSyncState();
  return {ready,
   reply:db.replies.filter(r=>r.status==="PENDING").length,
   due:db.posts.filter(p=>!db.paused[p.channel]&&p.scheduleDate===today()&&!["POSTED","ANALYSED","IMPROVE"].includes(p.status)).length,
   offline:typeof navigator!=="undefined"&&navigator.onLine===false,
   syncOk:!!(st&&st.ok), syncBad:!!(st&&!st.ok),
   paused:Object.keys(CHANNELS).filter(k=>db.paused[k]).map(k=>CHANNELS[k].name)};
 }
 function showBubble(line){
  if(!bubble||!bubbleText)return;
  if(bubbleOpts){ bubbleOpts.hidden=true; bubbleOpts.innerHTML=""; }
  if(bubbleGo) bubbleGo.hidden=false;
  bubbleText.textContent=line.text;
  if(bubbleGo){ bubbleGo.textContent=line.label||"Dekho";
   bubbleGo.dataset.tab=line.tab||""; }
  bubble.hidden=false; lastBubbleAt=Date.now(); lastBubbleText=line.text;
  clearTimeout(bubbleHideT);
  bubbleHideT=setTimeout(()=>{ bubble.hidden=true; },12000);
 }
 /* v7 chotuAsk: sawal ke saath jawab ke option — click par wohi follow */
 function chotuAsk(text,options){
  if(!bubble||!bubbleText||!bubbleOpts){ showBubble({text:text,tab:"",label:"Theek hai"}); return; }
  bubbleText.textContent=text;
  if(bubbleGo) bubbleGo.hidden=true;
  bubbleOpts.innerHTML="";
  (options||[]).forEach(o=>{
   const b=document.createElement("button"); b.type="button"; b.textContent=o[0];
   b.addEventListener("click",e=>{ e.stopPropagation(); bubble.hidden=true;
    lastBubbleAt=Date.now(); if(o[1]) o[1](); });
   bubbleOpts.appendChild(b); });
  bubbleOpts.hidden=false;
  bubble.hidden=false; lastBubbleAt=Date.now(); lastBubbleText=text;
  clearTimeout(bubbleHideT);
  bubbleHideT=setTimeout(()=>{ bubble.hidden=true; },20000);
 }
 let propTimer=null;
 function showProp(sym){
  if(!buddyProp) return;
  buddyProp.textContent=sym; buddyProp.hidden=false;
  buddyProp.classList.remove("show"); void buddyProp.offsetWidth;
  buddyProp.classList.add("show");
  clearTimeout(propTimer);
  propTimer=setTimeout(()=>{ buddyProp.hidden=true; },2400);
 }
 function playV7(key){
  const a=V7_ANIMS.find(v=>v[0]===key); if(!a) return false;
  lastTouch=Date.now(); heldState=""; walking=false; phys=null;
  y=0; rot=0; applyLift(); place(x===null?bounds().min+40:x,false,0);
  if(!calm()) setState(a[3],2600);
  showProp(a[4]);
  showBubble({text:a[5],tab:"",label:"Theek hai"});
  return true;
 }
 function askApproval(){
  const st=bubbleStats();
  if(st.ready>0) chotuAsk("Approval mein "+st.ready+" ready hain bhai, dekho ge?",
   [["Haan, dikhao",()=>goTab("approval")],
    ["Naya banao",()=>goTab("generate")],
    ["Baad mein",()=>{ setState("happy",1400); }]]);
  else chotuAsk("Abhi koi ready item nahi hai bhai. Kya karun?",
   [["Calendar dekho",()=>goTab("schedule")],
    ["Naya banao",()=>goTab("generate")],
    ["Baad mein",()=>{ setState("happy",1400); }]]);
  setState("thinkq",2600);
 }
 function maybeBubble(force){
  try{
   if(!bubble||drag||heldState||document.hidden) return;
   const ae=document.activeElement;
   if(ae&&/INPUT|TEXTAREA|SELECT/.test(ae.tagName||"")) return;
   const panel=document.getElementById("chatPanel");
   if(panel&&panel.classList.contains("open")) return;
   if(!force&&Date.now()-lastBubbleAt<50000) return;
   const lines=chotuUpdateLines(bubbleStats())
    .filter(l=>l.text!==lastBubbleText);
   if(!lines.length) return;
   const line=lines[Math.floor(Math.random()*lines.length)];
   if(line.tab==="approval") chotuAsk(line.text+" Dekho ge?",
    [["Haan, dikhao",()=>goTab("approval")],
     ["Naya banao",()=>goTab("generate")],
     ["Baad mein",()=>{ setState("happy",1400); }]]);
   else showBubble(line);
  }catch{}
 }
 if(bubbleGo) bubbleGo.addEventListener("click",e=>{
  e.stopPropagation();
  const tab=bubbleGo.dataset.tab;
  if(bubble)bubble.hidden=true;
  if(tab==="chat"){ const fab=document.getElementById("chatFab"); if(fab)fab.click(); }
  else if(tab) goTab(tab);
 });
 if(bubbleClose) bubbleClose.addEventListener("click",e=>{
  e.stopPropagation(); if(bubble)bubble.hidden=true; lastBubbleAt=Date.now(); });
 if(bubble) bubble.addEventListener("pointerdown",e=>e.stopPropagation());
 /* Bahar se state: sync=laptop/clap/sad, chat=think/happy */
 window.__chotuBuddy={
  set(next,ms){
   lastTouch=Date.now();
   if(next==="laptop"||next==="think"){ heldState=next; walking=false; phys=null;
    y=0; rot=0; applyLift(); place(x===null?bounds().min+40:x,false,0); setState(next,0); return; }
   heldState="";
   if(calm()){ setState("idle",0); return; }
   walking=false; phys=null; y=0; rot=0; applyLift();
   place(x===null?bounds().min+40:x,false,0);
   setState(next,ms||1800);
   if(next==="happy") setTimeout(()=>{ if(state==="happy") setState("heart",1500); },650);
  },
  release(which){ if(heldState===which){ heldState=""; resume(); } },
  alert(on){ alertWanted=!!on;
   if(calm()||heldState||drag||phys||Date.now()<busyUntil) return;
   if(on&&state!=="alert"){ walking=false;
    place(x===null?bounds().min+40:x,false,0); setState("alert",0); }
   else if(!on&&state==="alert") resume(); },
  nudge(){ if(calm()||heldState||drag||phys||Date.now()<busyUntil||state==="walk") return;
   setState("wave",2200); },
  say(text,tab,label){ showBubble({text:text,tab:tab||"",label:label||"Dekho"}); },
  ask(text,options){ chotuAsk(text,options); },
  askApproval(){ askApproval(); },
  playV7(key){ return playV7(key); },
  anims:V7_ANIMS.map(a=>({key:a[0],label:a[1],when:a[2]})),
  play(next){ if(STATES.includes(next)&&!calm()) setState(next,3200); }
 };
 /* Chhota menu: long-press / right-click */
 const MENU=[["Nachao","dance","#e0526e"],["Chai piyo","chai","#e8930c"],
  ["Exercise","exercise","#4cc38a"],["Photo pose","camera","#1f8fd1"],
  ["Namaste","namaste","#c15f3c"],["Phone dekho","phone","#17679e"],
  ["Seedhi chadho","climb","#a97c50"],["So jao","sleep","#7c5cd6"]];
 function openMenu(){
  if(!menu)return;
  menu.innerHTML=MENU.map(m=>
   '<button type="button" role="menuitem" data-play="'+m[1]+'"><svg class="dot" viewBox="0 0 10 10" aria-hidden="true"><circle cx="5" cy="5" r="5" fill="'+m[2]+'"/></svg>'+m[0]+"</button>").join("");
  const r=el.getBoundingClientRect();
  menu.hidden=false;
  menu.style.left=Math.max(8,Math.min(innerWidth-210,r.left))+"px";
  menu.style.top=Math.max(8,r.top-menu.offsetHeight-12)+"px";
  menu.querySelectorAll("[data-play]").forEach(b=>b.addEventListener("click",()=>{
   menu.hidden=true; lastTouch=Date.now();
   const act=b.dataset.play;
   if(act==="climb"){ setState("climb",0); tweenY(-66,1500,()=>{
     setState("wave",1600); tweenY(0,1300,()=>setState("bounce",700)); }); }
   else if(act==="sleep") setState("sleep",0);
   else setState(act,act==="dance"?3600:4200);
  }));
 }
 document.addEventListener("pointerdown",e=>{
  if(menu&&!menu.hidden&&!menu.contains(e.target)&&e.target!==el) menu.hidden=true;
 });
 el.addEventListener("contextmenu",e=>{ e.preventDefault(); openMenu(); });
 /* Pakadna / ghumana / phenkna */
 el.addEventListener("pointerdown",e=>{
  lastTouch=Date.now(); phys=null; walking=false;
  const r=el.getBoundingClientRect();
  drag={sx:e.clientX,sy:e.clientY,x0:x===null?bounds().min:x,y0:y,moved:0,
   vx:0,vy:0,lastX:e.clientX,lastY:e.clientY,lastT:Date.now(),angry:false,
   cx:r.left+r.width/2,cy:r.top+r.height/2,
   lastAng:Math.atan2(e.clientY-(r.top+r.height/2),e.clientX-(r.left+r.width/2)),
   spinAcc:0,longT:setTimeout(()=>{ if(drag&&drag.moved<=10) openMenu(); },560)};
  el.classList.add("dragging");
  try{ el.setPointerCapture(e.pointerId); }catch{}
  place(drag.x0,false,0);
 });
 el.addEventListener("pointermove",e=>{
  if(!drag) return;
  const dx=e.clientX-drag.sx, dy=e.clientY-drag.sy;
  drag.moved=Math.max(drag.moved,Math.hypot(dx,dy));
  if(drag.moved>10) clearTimeout(drag.longT);
  const now=Date.now();
  if(now>drag.lastT){ drag.vx=(e.clientX-drag.lastX)/(now-drag.lastT)*1000;
   drag.vy=(e.clientY-drag.lastY)/(now-drag.lastT)*1000; }
  drag.lastX=e.clientX; drag.lastY=e.clientY; drag.lastT=now;
  /* gol ghumana naapo: kendra ke chaaron or kon jodo */
  const ang=Math.atan2(e.clientY-drag.cy,e.clientX-drag.cx);
  let da=ang-drag.lastAng;
  if(da>Math.PI)da-=2*Math.PI; if(da<-Math.PI)da+=2*Math.PI;
  drag.spinAcc+=da; drag.lastAng=ang;
  if(drag.moved>14){
   place(drag.x0+dx,false,0);
   y=Math.max(-(innerHeight*0.62),Math.min(0,drag.y0+dy));
   rot=Math.max(-24,Math.min(24,dx*0.06));
   applyLift();
   if(!drag.angry&&drag.moved>46){ drag.angry=true; setState("angry",0); }
   const fab=document.getElementById("chatFab");
   if(fab){ const fr=fab.getBoundingClientRect();
    fab.classList.toggle("drop-glow",
     e.clientX>fr.left-14&&e.clientX<fr.right+14&&e.clientY>fr.top-14&&e.clientY<fr.bottom+14); }
  }
 });
 function endDrag(e){
  if(!drag) return;
  const d=drag; drag=null; clearTimeout(d.longT);
  el.classList.remove("dragging"); lastTouch=Date.now();
  const fab=document.getElementById("chatFab");
  const onFab=fab&&fab.classList.contains("drop-glow");
  if(fab)fab.classList.remove("drop-glow");
  if(heldState){ y=0; rot=0; applyLift(); setState(heldState,0); return; }
  if(onFab&&d.moved>14){ /* FAB par chhoda: chat khule, dil */
   y=0; rot=0; applyLift(); setState("heart",1600); fab.click(); return; }
  if(d.moved<=14){ /* tap: khush+dil; do tap: nachna */
   y=0; rot=0; applyLift();
   const now=Date.now();
   if(now-tapAt<380){ tapAt=0; setState("dance",3600); }
   else{ tapAt=now; setState("happy",1400);
    setTimeout(()=>{ if(state==="happy") setState("heart",1500); },620); }
   return; }
  if(Math.abs(d.spinAcc)>4.4){ /* ghumaya: sir ghume, chakkar, gire */
   y=0; rot=0; applyLift(); setState("spin",1150);
   setTimeout(()=>{ if(state==="spin") setState("dizzy",1400); },1170);
   setTimeout(()=>{ if(state==="dizzy") setState("fall",1550); },2600);
   setTimeout(()=>{ showBubble({text:"Arre! Chakkar aa gaya…",tab:"",label:"Sorry Chotu"}); },1500);
   return; }
  const speed=Math.hypot(d.vx,d.vy);
  if(speed>260||y<-70){ /* phenka ya uncha chhoda: physics */
   rot=0; startPhysics(Math.max(-900,Math.min(900,d.vx)),
    Math.max(-950,Math.min(500,d.vy))); return; }
  y=0; rot=0; applyLift();
  if(d.angry) setState("angry",1500); else setState("wave",2000);
 }
 el.addEventListener("pointerup",endDrag);
 el.addEventListener("pointercancel",endDrag);
 el.addEventListener("keydown",e=>{
  if(e.key==="Enter"){ lastTouch=Date.now(); setState("happy",1400);
   setTimeout(()=>{ if(state==="happy") setState("heart",1500); },620); }
  if(e.key===" "){ e.preventDefault(); lastTouch=Date.now(); setState("dance",3600); }
 });
 /* Aankhein cursor ko dekhein; paas aaye toh khush */
 let lookQueued=false;
 document.addEventListener("pointermove",e=>{
  if(calm()||lookQueued) return;
  lookQueued=true;
  requestAnimationFrame(()=>{ lookQueued=false;
   try{
    const r=el.getBoundingClientRect();
    const cx=r.left+r.width/2, cy=r.top+r.height/3;
    const dx=e.clientX-cx, dy=e.clientY-cy;
    const dist=Math.hypot(dx,dy)||1;
    el.style.setProperty("--look-x",(dx/dist*3.2).toFixed(1)+"px");
    el.style.setProperty("--look-y",(dy/dist*2.2).toFixed(1)+"px");
    if(dist<140&&!drag&&!heldState&&!phys&&Date.now()>nearCooldown&&
       Date.now()>=busyUntil&&state!=="walk"){
     nearCooldown=Date.now()+26000; setState("happy",1300); }
   }catch{} });
 },{passive:true});
 /* Neend sirf raat ko; din mein jeevan chalta rahe */
 function idleWatch(){
  const t=setTimeout(idleWatch,9000); if(t&&t.unref)t.unref();
  if(calm()||drag||heldState||phys||document.hidden) return;
  const hr=new Date().getHours();
  if((hr>=23||hr<6)&&Date.now()-lastTouch>60000&&state!=="sleep"){
   walking=false; place(x===null?bounds().min:x,false,0); setState("sleep",0); }
  else if(state==="sleep"&&Date.now()-lastTouch<=60000) setState("stretch",1600);
  else if(!walking&&Date.now()>=busyUntil&&state==="idle") nextActivity();
 }
 idleWatch();
 bubbleTimer=setInterval(()=>maybeBubble(false),30000);
 if(bubbleTimer&&bubbleTimer.unref)bubbleTimer.unref();
 setTimeout(()=>maybeBubble(true),18000);
 document.addEventListener("visibilitychange",()=>{
  if(document.hidden){ walking=false; phys=null; y=0; rot=0; applyLift();
   place(x===null?bounds().min:x,false,0); }
  else if(!heldState&&!drag&&Date.now()>=busyUntil) resume(); });
 if(typeof addEventListener==="function") addEventListener("resize",()=>{
  walking=false; phys=null; y=0; rot=0; applyLift();
  place(x===null?bounds().min:x,false,0);
  if(!heldState&&!drag) resume(); });
 /* v7 settings companion: toggle + roop + 34 chip, Settings ke andar hi.
    Pasand localStorage mein; galti par default (chalu, hara) hi rahega. */
 (function companionSettings(){
  try{
   const ROOPS=["leaf","rose","blue","amber"];
   let roop="leaf", on=true;
   try{ const r=localStorage.getItem("mgmtChotuRoop"); if(ROOPS.includes(r)) roop=r;
    on=localStorage.getItem("mgmtChotuOn")!=="0"; }catch{}
   function applyRoop(){
    ROOPS.forEach(r=>el.classList.toggle("roop-"+r,r===roop));
    document.querySelectorAll("#companionRoops [data-roop]").forEach(b=>{
     const sel=b.dataset.roop===roop;
     b.classList.toggle("sel",sel); b.setAttribute("aria-pressed",sel?"true":"false"); });
   }
   function applyOn(){
    el.style.display=on?"":"none";
    const t=document.getElementById("companionToggle");
    if(t){ t.classList.toggle("on",on); t.setAttribute("aria-checked",on?"true":"false"); }
   }
   applyRoop(); applyOn();
   const tog=document.getElementById("companionToggle");
   if(tog) tog.addEventListener("click",()=>{
    on=!on;
    try{ localStorage.setItem("mgmtChotuOn",on?"1":"0"); }catch{}
    applyOn();
    if(on){ setState("happy",1400);
     showBubble({text:"Wapas aa gaya bhai!",tab:"",label:"Theek hai"}); }
   });
   document.querySelectorAll("#companionRoops [data-roop]").forEach(b=>
    b.addEventListener("click",()=>{
     roop=b.dataset.roop;
     try{ localStorage.setItem("mgmtChotuRoop",roop); }catch{}
     applyRoop(); if(on){ setState("spin",1150); showProp("♛"); }
    }));
   const chips=document.getElementById("companionAnims");
   if(chips) V7_ANIMS.forEach((a,i)=>{
    const b=document.createElement("button"); b.type="button"; b.className="chip";
    b.title=a[1]+" — "+a[2];
    b.textContent=a[4]+" "+(i+1)+". "+a[1];
    const sm=document.createElement("small"); sm.textContent=a[2];
    b.appendChild(sm);
    b.addEventListener("click",()=>{ if(!on){ on=true; applyOn(); } playV7(a[0]); });
    chips.appendChild(b);
   });
   let allTimer=null;
   const allBtn=document.getElementById("companionAllBtn");
   if(allBtn) allBtn.addEventListener("click",()=>{
    if(allTimer){ clearInterval(allTimer); allTimer=null;
     allBtn.textContent="Saari 34 ek-ek chalao"; return; }
    if(!on){ on=true; applyOn(); }
    let i=0; playV7(V7_ANIMS[0][0]); i=1;
    allBtn.textContent="Roko — animation chal rahi hain";
    allTimer=setInterval(()=>{
     if(i>=V7_ANIMS.length){ clearInterval(allTimer); allTimer=null;
      allBtn.textContent="Saari 34 ek-ek chalao"; return; }
     playV7(V7_ANIMS[i][0]); i++;
    },1700);
    if(allTimer&&allTimer.unref) allTimer.unref();
   });
   const askBtn=document.getElementById("companionAskBtn");
   if(askBtn) askBtn.addEventListener("click",()=>{ if(!on){ on=true; applyOn(); } askApproval(); });
   const rail=document.getElementById("railChotu");
   if(rail) rail.addEventListener("click",()=>{ if(!on){ on=true; applyOn(); } askApproval(); });
  }catch{}
 })();
 /* Shuruaat: samay ke hisaab se salaam, phir jeevan */
 outfit();
 place(bounds().min+40,false,0); applyLift();
 if(calm()) setState("idle",0);
 else{ const hr=new Date().getHours();
  setState(hr>=5&&hr<11?"namaste":"wave",2400);
  setTimeout(()=>{ if(state==="wave"||state==="namaste") nextActivity(); },2450); }
 }catch{ /* companion sajawat hai — app kabhi isse na ruke */ }
})();


/* Auto-sync ghadi (25 Dec): load/visibility/online par pehle se hota tha;
   ab khuli screen par har 5 minute khud — button/scan ka jhanjhat khatm.
   Fail-closed: band screen, offline ya login na ho toh kuch nahi bhejta;
   wajah pill mein dikhti hai. Single-flight syncNow pehle se hai. */
(function autoSyncClock(){
 try{
  const tick=()=>{
   const t=setTimeout(tick,60000); if(t&&t.unref) t.unref();
   try{
    if(document.hidden) return;
    if(typeof navigator!=="undefined"&&navigator.onLine===false) return;
    const a=authCfg(); if(!a||!a.access_token) return;
    if(Date.now()-(window.__lastSyncTry||0)<5*60000) return;
    syncNow();
   }catch{}
  };
  const t0=setTimeout(tick,60000); if(t0&&t0.unref) t0.unref();
 }catch{}
})();

/* ============================================================
   UI v2 (25 Dec) — theme, command palette, shortcut, offline
   banner, scroll progress. Sirf presentation; data logic wahi.
   ============================================================ */
(function uiV2(){
 try{
 const SECTIONS=[["dashboard","Aaj","din ka haal"],["channels","Channels","teenon channel"],
  ["schedule","Calendar","hafta cadence"],["pipeline","Pipeline","stage board"],
  ["approval","Approval","media dekho, haan/na"],["replies","Reply","draft jawab"],
  ["analysis","Analysis","number aur sudhaar"],["trends","Trend","kya chal raha hai"],
  ["shayari","Shayari","bank"],["generate","Generate","SEO pack"],
  ["ai","AI","routing aur quota"],["settings","Settings","sync aur backup"]];
 /* Sidebar mein shortcut hint (1-9) */
 SECTIONS.slice(0,9).forEach((s,i)=>{
  const b=document.querySelector('.tabs button[data-tab="'+s[0]+'"]');
  if(b&&!b.querySelector(".kbd")){ const k=document.createElement("kbd");
   k.className="kbd"; k.textContent=String(i+1); k.setAttribute("aria-hidden","true");
   b.appendChild(k); } });
 /* Theme toggle */
 const themeBtn=document.getElementById("themeBtn");
 function paintTheme(){
  const dark=document.documentElement.getAttribute("data-theme")==="dark";
  if(themeBtn)themeBtn.setAttribute("aria-pressed",dark?"true":"false");
 }
 paintTheme();
 if(themeBtn)themeBtn.addEventListener("click",()=>{
  const dark=document.documentElement.getAttribute("data-theme")==="dark";
  const next=dark?"light":"dark";
  document.documentElement.setAttribute("data-theme",next);
  try{ localStorage.setItem("mgmtTheme",next); }catch{}
  paintTheme();
  toast(next==="dark"?"Dark mode chalu":"Light mode chalu");
  if(window.__chotuBuddy)window.__chotuBuddy.set(next==="dark"?"sleep":"stretch",1600);
 });
 /* Command palette */
 const palette=document.getElementById("palette");
 const pInput=document.getElementById("paletteInput");
 const pList=document.getElementById("paletteList");
 const ACTIONS=[
  {label:"Sync abhi karo",sub:"cloud se taaza data",run:()=>{try{syncNow();}catch{}}},
  {label:"Dark / light badlo",sub:"theme",run:()=>{if(themeBtn)themeBtn.click();}},
  {label:"Focus mode",sub:"sidebar sikudo (F)",run:()=>toggleFocus()},
  {label:"Chotu se baat karo",sub:"chat kholo",run:()=>{const f=document.getElementById("chatFab");if(f)f.click();}},
  {label:"Chotu ko nachao",sub:"masti",run:()=>{if(window.__chotuBuddy)window.__chotuBuddy.play("dance");}},
  {label:"Chotu chai piye",sub:"masti",run:()=>{if(window.__chotuBuddy)window.__chotuBuddy.play("chai");}}];
 let pItems=[], pSel=0;
 function paletteItems(q){
  q=(q||"").trim().toLowerCase();
  const secs=SECTIONS.map((s,i)=>({label:s[1],sub:s[2],kbd:i<9?String(i+1):"",
    run:()=>goTab(s[0])}));
  return secs.concat(ACTIONS).filter(it=>!q||
   (it.label+" "+it.sub).toLowerCase().includes(q));
 }
 function renderPalette(){
  pItems=paletteItems(pInput?pInput.value:"");
  pSel=Math.max(0,Math.min(pSel,pItems.length-1));
  if(!pList)return;
  pList.innerHTML=pItems.length?pItems.map((it,i)=>
   '<button type="button" role="option" aria-selected="'+(i===pSel)+'" class="palette-item'+
   (i===pSel?" sel":"")+'" data-pi="'+i+'"><span><b>'+esc(it.label)+"</b><small>"+
   esc(it.sub)+"</small></span>"+(it.kbd?'<kbd class="kbd">'+it.kbd+"</kbd>":"")+"</button>").join("")
   :'<div class="palette-empty">'+emptyArt("generic")+"Kuch nahi mila.</div>";
  pList.querySelectorAll("[data-pi]").forEach(b=>b.addEventListener("click",()=>{
   const it=pItems[Number(b.dataset.pi)]; closePalette(); if(it)it.run(); }));
 }
 function openPalette(){
  if(!palette)return;
  palette.hidden=false; pSel=0;
  if(pInput){ pInput.value=""; }
  renderPalette();
  if(pInput)pInput.focus();
 }
 function closePalette(){ if(palette)palette.hidden=true; }
 const segChat=document.getElementById("segChat");
 if(segChat)segChat.addEventListener("click",()=>{const f=document.getElementById("chatFab");if(f)f.click();});
 const v8Form=document.getElementById("v8Composer");
 if(v8Form)v8Form.addEventListener("submit",e=>{e.preventDefault();
  const inp=document.getElementById("v8ComposerInput");
  const txt=(inp&&inp.value||"").trim(); if(inp)inp.value="";
  if(/banao|generation|nayi reel/i.test(txt)){goTab("generate");return;}
  const fab=document.getElementById("chatFab"); if(fab)fab.click();
  if(txt){const ci=document.getElementById("chatInput");
   if(ci){ci.value=txt;const cf=document.getElementById("chatForm");
    if(cf)cf.dispatchEvent(new Event("submit",{cancelable:true}));}}});
 const paletteBtn=document.getElementById("paletteBtn");
 if(paletteBtn)paletteBtn.addEventListener("click",openPalette);
 if(palette)palette.addEventListener("click",e=>{ if(e.target===palette)closePalette(); });
 if(pInput){
  pInput.addEventListener("input",()=>{ pSel=0; renderPalette(); });
  pInput.addEventListener("keydown",e=>{
   if(e.key==="ArrowDown"){ e.preventDefault(); pSel=Math.min(pItems.length-1,pSel+1); renderPalette(); }
   else if(e.key==="ArrowUp"){ e.preventDefault(); pSel=Math.max(0,pSel-1); renderPalette(); }
   else if(e.key==="Enter"){ e.preventDefault(); const it=pItems[pSel];
    closePalette(); if(it)it.run(); }
   else if(e.key==="Escape"){ closePalette(); }
  });
 }
 /* Focus mode */
 function toggleFocus(){
  const on=document.body.classList.toggle("focus-mode");
  toast(on?"Focus mode — F dabao, sidebar wapas":"Sidebar wapas aa gaya");
 }
 /* Keyboard shortcut: 1-9 section, / ya Ctrl+K palette, F focus, ? madad */
 document.addEventListener("keydown",e=>{
  const ae=document.activeElement;
  const typing=ae&&/INPUT|TEXTAREA|SELECT/.test(ae.tagName||"")||(ae&&ae.isContentEditable);
  if((e.ctrlKey||e.metaKey)&&String(e.key).toLowerCase()==="k"){
   e.preventDefault(); openPalette(); return; }
  if(typing||e.ctrlKey||e.metaKey||e.altKey) return;
  if(palette&&!palette.hidden) return;
  if(e.key==="/"){ e.preventDefault(); openPalette(); }
  else if(/^[1-9]$/.test(e.key)){ goTab(SECTIONS[Number(e.key)-1][0]); }
  else if(e.key==="f"||e.key==="F"){ toggleFocus(); }
  else if(e.key==="?"){ toast("Shortcut: 1–9 section · / khojo · F focus · Ctrl+K palette"); }
 });
 /* Offline banner cute Chotu ke saath */
 const banner=document.getElementById("offlineBanner");
 function paintNet(){
  if(banner)banner.hidden=!(typeof navigator!=="undefined"&&navigator.onLine===false);
 }
 paintNet();
 addEventListener("offline",()=>{ paintNet();
  if(window.__chotuBuddy)window.__chotuBuddy.set("rain",4200); });
 addEventListener("online",()=>{ paintNet();
  if(window.__chotuBuddy)window.__chotuBuddy.set("happy",1500); });
 /* Scroll progress patti */
 const prog=document.getElementById("scrollProgress");
 let progQueued=false;
 addEventListener("scroll",()=>{
  if(!prog||progQueued)return; progQueued=true;
  requestAnimationFrame(()=>{ progQueued=false;
   const h=document.documentElement;
   const max=h.scrollHeight-h.clientHeight;
   prog.style.width=(max>0?Math.min(100,h.scrollTop/max*100):0)+"%"; });
 },{passive:true});
 }catch{ /* sajawat hai — app kabhi isse na ruke */ }
})();

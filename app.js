
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
/* Boot guard (25 Dec permanent): nav-state sabse pehle taaki script
   beech mein mare toh bhi Analysis/nav zinda rahe; error aaye toh
   "parkh raha hoon" par atka nahi, wajah srcbar mein dikhe. */
const titles={aaj:'Namaste, Rishabh',approval:'Approval ready',calendar:'Calendar',channels:'Channels',chotu:'Chotu companion',settings:'Settings',generation:'Generation — naya banao',reply:'Reply baaki',analysis:'Analysis'};
let curView='aaj';
window.addEventListener('error',e=>{const t=$('#srcbar-text');
 if(t&&/parkh raha/.test(t.textContent))
  t.textContent='App mein gadbad mili ('+String(e.message||'error').slice(0,90)+') — page dobara kholo, posting band hai, kuch post nahi hua.';});
async function fetchT(url,opts,ms){const c=new AbortController();
 const t=setTimeout(()=>c.abort(),ms||15000);
 try{return await fetch(url,Object.assign({},opts,{signal:c.signal}));}
 catch(e){if(e&&e.name==='AbortError')throw new Error('samay seema (15s) — net/server atka hai');throw e;}
 finally{clearTimeout(t);}}

/* ---------- Chotu SVG (apna mascot, Freebuff-level polish) ---------- */
function chotuSVG(c1='#8fbf6d',c2='#5d8f3e',band='#f6ead2',id=Math.random().toString(36).slice(2,7)){
return `<svg class="chotu-svg" viewBox="0 0 120 120" aria-label="Chotu">
<defs><linearGradient id="bg${id}" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient></defs>
<g class="body-g part">
  <ellipse class="foot-l part" cx="44" cy="108" rx="11" ry="6" fill="${c2}"/>
  <ellipse class="foot-r part" cx="76" cy="108" rx="11" ry="6" fill="${c2}"/>
  <ellipse class="arm-l part" cx="24" cy="72" rx="9" ry="17" fill="${c2}" transform="rotate(14 24 72)"/>
  <ellipse class="arm-r part" cx="96" cy="72" rx="9" ry="17" fill="${c2}" transform="rotate(-14 96 72)"/>
  <rect x="28" y="20" width="64" height="86" rx="24" fill="url(#bg${id})"/>
  <rect x="28" y="20" width="64" height="86" rx="24" fill="none" stroke="rgba(255,255,255,.35)" stroke-width="1.5"/>
  <ellipse cx="60" cy="84" rx="21" ry="17" fill="#fdf6e3" opacity=".92"/>
  <path d="M28 40 Q60 30 92 40 L92 30 Q92 20 82 20 L38 20 Q28 20 28 30 Z" fill="${band}"/>
  <circle cx="92" cy="34" r="5" fill="${band}"/>
  <path d="M95 38 q7 3 6 11 M92 39 q3 7-2 12" stroke="${band}" stroke-width="4" fill="none" stroke-linecap="round"/>
  <g class="sprout part">
    <path d="M60 20 q0-8-2-12" stroke="${c2}" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    <path d="M58 10 q-11-7-16 1 q8 7 16-1z" fill="#7cb35a"/>
    <path d="M59 8 q4-12 14-10 q-1 11-14 10z" fill="#93c873"/>
  </g>
  <g class="eye part"><circle cx="47" cy="56" r="5.2" fill="#22301c"/><circle class="pupil" cx="48.6" cy="54.4" r="1.7" fill="#fff"/></g>
  <g class="eye part"><circle cx="73" cy="56" r="5.2" fill="#22301c"/><circle class="pupil" cx="74.6" cy="54.4" r="1.7" fill="#fff"/></g>
  <ellipse cx="38" cy="66" rx="6" ry="4" fill="#f4a9a0" opacity=".75"/>
  <ellipse cx="82" cy="66" rx="6" ry="4" fill="#f4a9a0" opacity=".75"/>
  <path class="mouth" d="M52 66 Q60 73 68 66" stroke="#22301c" stroke-width="3" fill="none" stroke-linecap="round"/>
  <g class="laptop">
    <rect x="38" y="82" width="44" height="28" rx="4" fill="#3c4038"/>
    <rect x="41.5" y="85.5" width="37" height="21" rx="2.5" fill="#dff0cf"/>
    <path d="M45 91h18M45 96h26M45 101h13" stroke="#6da34d" stroke-width="2.6" stroke-linecap="round"/>
    <rect x="34" y="109" width="52" height="5" rx="2.5" fill="#2c2f2a"/>
  </g>
</g></svg>`}
$('#chotu').innerHTML=chotuSVG();
$('#mode-chotu').innerHTML='<span data-ix="33">'+chotuSVG('#8fbf6d','#5d8f3e','#f6ead2','mode')+'</span>';

/* ---------- data ---------- */
const CH={snap:{name:'SnapBakchod',color:'#d94f6a',grad:'linear-gradient(140deg,#e86a84,#c23a55)',letter:'S'},
ram:{name:'RamTech Labs',color:'#3e7cb1',grad:'linear-gradient(140deg,#5b97c4,#2f648f)',letter:'R'},
frame:{name:'FrameWala',color:'#e8930c',grad:'linear-gradient(140deg,#f2ab3d,#cf7a06)',letter:'F'}};
let items=[]; /* asal data live fetch se aayega; fixed item nahi */
let dataSource='parkh raha hoon'; /* live | login | offline | preview */
const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const gradFor=ch=>ch==='snap'?'linear-gradient(140deg,#f2b8c6,#d94f6a)':ch==='ram'?'linear-gradient(140deg,#a9cbe4,#3e7cb1)':'linear-gradient(140deg,#f6cf8f,#e8930c)';
function normItem(raw){
  if(!raw||typeof raw!=='object')return null;
  const chRaw=String(raw.channel||raw.channel_id||raw.ch||'').toLowerCase();
  const ch=chRaw.includes('ram')?'ram':chRaw.includes('frame')||chRaw.includes('edit')?'frame':'snap';
  const title=raw.title||raw.caption||raw.topic||raw.name; if(!title)return null;
  const st=String(raw.status||raw.state||'').toLowerCase();
  return {ch,kind:raw.kind||raw.type||'Reel',title:String(title),dur:raw.duration||raw.dur||'—',
    status:st||'ready',grad:gradFor(ch),src:'live',media:raw.media_url||raw.url||null,id:raw.id||null};
}
function extractItems(data){
  if(!data||typeof data!=='object')return [];
  const pools=[data.posts,data.items,data.approval,data.queue,data.reels,data.media];
  for(const pool of pools){ if(Array.isArray(pool)&&pool.length){
    const out=pool.map(normItem).filter(Boolean);
    const ready=out.filter(i=>/ready|approval|pending|review/.test(i.status));
    return ready.length?ready:out; } }
  /* channels ke andar posts */
  if(data.channels&&typeof data.channels==='object'){let out=[];
    for(const k in data.channels){const c=data.channels[k];
      if(c&&Array.isArray(c.posts))out=out.concat(c.posts.map(x=>normItem({...x,channel:k})).filter(Boolean));}
    if(out.length)return out;}
  return [];
}
function apprCard(it,i){const c=CH[it.ch];const thumbAttr=it.thumb?' data-thumb="'+esc(it.thumb)+'"':'';const badge=it.songPkg?' · Song Pack':'';return `<article class="card appr">
 <div class="thumb" data-ix="34" data-dv1="${it.grad}"${thumbAttr} data-act="previewItem(${i})" title="Dekho"><span class="kind">${esc(it.kind)}${badge}</span>
 <span class="play"><svg class="ic" viewBox="0 0 24 24" data-ix="35"><path d="M8 5.5v13l11-6.5z"/></svg></span>
 <span class="dur">${esc(it.dur)}</span></div>
 <div class="body"><h3>${esc(it.title)}</h3>
 <div class="meta"><span class="dot" data-ix="36" data-dv1="${c.color}"></span>${c.name}
 <span class="status st-ready" data-ix="9">${it.status==="preview"?"Preview":"Ready"}</span></div>
 <div class="acts"><button class="btn btn-green btn-sm" data-act="approve(${i},this)">Final OK</button>
 <button class="btn btn-white btn-sm" title="Pehle poora dekho-suno" data-act="previewItem(${i})">Dekho</button>
 <button class="btn btn-ghost btn-sm" title="Pasand na aaye toh naya banega, purana post nahi hoga" data-act="regenItem(${i},this)">Dobara</button></div></div></article>`}
function emptyHTML(msg){return `<article class="card emptybox" data-ix="37">
 <h3>Abhi koi ready item nahi dikh raha</h3><p>${msg}</p>
 <div data-ix="38">
 <button class="btn btn-green btn-sm" data-act="fetchLive(true)">Live data parkho</button>
 <button class="btn btn-white btn-sm" data-nav="generation">Naya banao</button></div></article>`}
function renderAppr(){
 const emptyMsg=dataSource==='live'?'Live data mil gaya hai, par approval ke liye ready item abhi nahi hai. Naya banao ya run ke baad sync karo.'
  :dataSource==='login'?'Asal item live app ke login se aayenge. Preview mein jhootha item nahi dikhayenge — live app mein login karke sync karo, ya yahan Generation se preview item bana kar flow parkho.'
  :'Live data abhi nahi mila (net/login). Jhootha fixed data nahi dikhayenge.';
 $('#appr-grid').innerHTML=items.length?items.map(apprCard).join(''):emptyHTML(emptyMsg);
 $('#home-appr').innerHTML=items.length?items.slice(0,3).map(apprCard).join(''):emptyHTML(emptyMsg);
 document.querySelectorAll('[data-thumb]').forEach(el=>{const u=el.getAttribute('data-thumb');if(u){el.style.backgroundImage='url("'+u+'")';el.style.backgroundSize='cover';el.style.backgroundPosition='center';}});
 renderCounts();
}
function renderCounts(){
 const n=items.length;
 const set=(sel,v)=>{const e=$(sel);if(e)e.textContent=v};
 set('#stat-appr',n);set('#side-appr',n);set('#bell-badge',n);set('#m-badge',n);set('#appr-count',n);set('#stat-pipe',n);
 $$('[data-chan-count]').forEach(e=>e.textContent=items.filter(i=>i.ch===e.dataset.chanCount).length);
 document.title='('+(n)+') Channel Manager — Chotu';
 const pr=$('#pipe-ready-txt'); if(pr)pr.textContent=n? n+' item approval tak pahunche hain ('+(dataSource==='live'?'live data':dataSource==='preview'?'preview item':'asal data')+').':'Abhi approval-ready item nahi hai — live sync ya generation se aayega.';
 const pb=$('#pipe-bar'); if(pb)pb.style.width=(n?Math.min(100,40+n*6):8)+'%';
 const ta=$('#thread-ai'); if(ta)ta.innerHTML=n?('Bhai, <b>'+n+' item approval ke liye ready</b> hain. <b>Kuch post nahi hua hai</b>, posting band hai. Tum dekho, pasand aaye toh final OK do, tabhi aage badhega.')
   :'Bhai, abhi <b>koi ready item nahi dikh raha</b> — '+(dataSource==='login'?'live login se asal data aayega.':'live data parkh raha hoon.')+' <b>Kuch post nahi hua hai</b>, posting band hai.';
 const done=2+(dataSource==='live'?1:0);
 set('#gs-count',done+'/4'); const gb=$('#gs-bar'); if(gb)gb.style.width=(done*25)+'%';
 renderChannels(); renderToday(); renderAnalysis();
}

function approve(i,btn){
 const it=items[i]; if(!it)return; confetti(btn);
 items.splice(i,1); renderAppr();
 toast('Final OK mil gaya — posting tumhare kehne par hi hogi');
 if(items.length)chotuAsk('<b>Final OK mil gaya!</b> '+items.length+' item aur baaki hain, agla dekho ge?',
   [['Haan, agla dikhao',()=>go('approval')],['Calendar dekho',()=>go('calendar')],['Baad mein',()=>chotuSay('happy','Theek hai bhai, main nazar rakhta hoon.')]]);
 else chotuSay('happy','<b>Sab approval ho gaya!</b> Posting tumhare kehne par hi hogi.');
}

/* calendar — asal aaj ki tareekh se, fixed nahi */
const DOW=['Ravi','Som','Mangal','Budh','Guru','Shukra','Shani'];
const MON=['January','February','March','April','May','June','July','August','September','October','November','December'];
let selDate=new Date(); selDate.setHours(0,0,0,0);
function weekDates(){const t=new Date();t.setHours(0,0,0,0);
 const mon=new Date(t); mon.setDate(t.getDate()-((t.getDay()+6)%7));
 return Array.from({length:7},(_,i)=>{const d=new Date(mon);d.setDate(mon.getDate()+i);return d})}
/* renderWeek/renderToday v10 live-schedule roop file ke aakhir mein hai */
function pickDayDate(iso){selDate=new Date(iso);selDate.setHours(0,0,0,0);renderWeek();renderToday();
 chotuSay('working',DOW[selDate.getDay()]+' '+selDate.getDate()+' '+MON[selDate.getMonth()]+' ka plan khul gaya bhai.')}

/* channels */
function renderChannels(){
 const el=$('#chan-grid'); if(!el)return;
 el.innerHTML=[['snap','Bakchodi, shayari, gaana'],['ram','Tech problem, seedha hal'],['frame','Editing ka kamaal']]
 .map(([k,tag])=>{const c=CH[k];const mine=items.filter(i=>i.ch===k).length;
  return `<button class="card chan-card" data-act="openChannel('${k}')" title="${c.name} kholo">
  <div class="chan-logo" data-ix="39" data-dv1="${c.grad}">${c.letter}</div>
  <h3>${c.name}</h3><p>${tag}</p>
  <div class="nums"><div><b>${mine}</b><span>approval ready</span></div><div><b>${dataSource==='live'?'Live':'—'}</b><span>data haal</span></div></div>
  <div class="bar" data-ix="42"><i data-ix="43" data-dv1="${mine?Math.min(100,25+mine*15):6}"></i></div>
  <span class="go" data-ix="44">Channel kholo →</span></button>`}).join('');
}
renderChannels();

/* companions */
const comps=[
 ['Chotu','Hype wala, dil ka achha','#8fbf6d','#5d8f3e','#f6ead2'],
 ['Doc Chotu','Hisaab pakka, report saaf','#7fb8a4','#4a8570','#e3f0ea'],
 ['Chef Chotu','Content pakata hai','#a8c686','#73975a','#fdf0dc'],
 ['Neend Chotu','Raat ko kaam, din ko aaram','#9db8d9','#5f7fa8','#e8eff8'],
 ['Rocky Chotu','Gym wala, full energy','#d9a07f','#a86a45','#f8ece2'],
];
const compHTML=comps.map(([n,t,c1,c2,band],i)=>`<div class="card comp ${i===0?'sel':''}" role="button" tabindex="0" title="${n} chuno — bilkul free hai" data-act="pickComp(this,${i})">
 <div class="stage" data-ix="45">${chotuSVG(c1,c2,band,'c'+i)}</div>
 <h3>${n}</h3><p>${t}</p><span class="status st-ready" data-ix="46">Free hai</span></div>`).join('');
$('#comp-grid').innerHTML=compHTML;
const compSet=$('#comp-grid-set'); if(compSet)compSet.innerHTML=compHTML;
function pickComp(el,i){const [n,t,c1,c2,band]=comps[i];
 $$('.comp').forEach(c=>c.classList.remove('sel'));$$('.comp').forEach(c=>{if(c.title.startsWith(n))c.classList.add('sel')});
 $('#chotu').innerHTML=chotuSVG(c1,c2,band,'live');
 toast(n+' chuna gaya — koi paisa nahi, sab free hai');
 chotuSay('happy','<b>'+n+' haazir hai!</b> Kaam shuru karein, bhai?');}

/* animation chips — 34, har ek spasht alag: alag prop, alag motion, alag kaam */
const ANIMS=[
 ['Saans lena','idle jeevant','◌',[['scale(1,1)','scale(1.07,.94)','scale(1,1)'],1600],'Dekho bhai, saans le raha hoon.'],
 ['Palak jhapakna','aankhein taaza','◉',[['scaleY(1)','scaleY(.86)','scaleY(1)','scaleY(.86)','scaleY(1)'],700],'Palak jhapki!'],
 ['Aankhein cursor dekhti hain','mouse ghumao','◎',[['translateX(0)','translateX(-9px)','translateX(9px)','translateX(0)'],1200],'Aankhein tumhare cursor ke peeche hain.'],
 ['Ankur hilna','khushi ki nishani','✿',[['rotate(0deg)','rotate(-7deg)','rotate(7deg)','rotate(0deg)'],1100],'Ankur hil gaya!'],
 ['Namaste jhukna','subah / milne par','☀',[['rotate(0deg) translateY(0)','rotate(9deg) translateY(7px) scaleY(.93)','rotate(0deg)'],1300],'Namaste bhai!'],
 ['Khush kudna','approval mile toh','★',[['translateY(0) scale(1.05,.92)','translateY(-34px) scale(.95,1.06)','translateY(0) scale(1.08,.9)','translateY(0)'],850],'Khush ho gaya!'],
 ['Dil bhejna','pyaar jatana','♥',[['rotate(0deg)','rotate(-6deg) translateY(-6px)','rotate(6deg) translateY(-6px)','rotate(0deg)'],1200],'Dil tumhare liye, bhai.'],
 ['Haath hilana','bulaane par','⚑',[['rotate(0deg)','rotate(-11deg)','rotate(11deg)','rotate(-11deg)','rotate(0deg)'],1000],'Idhar hoon bhai!'],
 ['Kaam — laptop','generation / sync','⚙',[['translateY(0)','translateY(3px) scaleY(.97)','translateY(0)','translateY(3px)','translateY(0)'],1500],'Laptop khul gaya, kaam chal raha hai…'],
 ['Typing tez','script likhte samay','✎',[['translateX(0)','translateX(-2.5px)','translateX(2.5px)','translateX(-2.5px)','translateX(0)'],620],'Type kar raha hoon, tez tez!'],
 ['Sochna','sawal par','?',[['rotate(0deg)','rotate(-8deg) translateY(-3px)','rotate(-8deg)','rotate(0deg)'],1600],'Soch raha hoon… idea aa raha hai.'],
 ['Neend — Zzz','raat ko','☾',[['scaleY(1) translateY(0)','scaleY(.9) translateY(6px)','scaleY(.9) translateY(6px)','scaleY(1)'],2200],'Thodi der so lu? Nazar kaam par hai…'],
 ['Gussa kaanpna','phenko toh','⚡',[['translateX(0)','translateX(-5px) rotate(-3deg)','translateX(5px) rotate(3deg)','translateX(-5px)','translateX(0)'],560],'Arre phenka kyun!'],
 ['Dance','khushi mein','♪',[['rotate(-9deg) translateY(0)','rotate(9deg) translateY(-13px)','rotate(-9deg)','rotate(9deg) translateY(-13px)','rotate(0deg)'],1400],'Thoda dance ho jaye!'],
 ['Chakkar sir ghoomna','pakad ke ghumao','◎',[['rotate(0deg)','rotate(180deg) scale(.94)','rotate(360deg)'],950],'Sir ghoom gaya! Gir jaunga bhai…'],
 ['Girna physics','chhodo toh','↓',[['translateY(-46px)','translateY(0) scaleY(.88)','translateY(-13px)','translateY(0)'],900],'Gir gaya… par uth gaya!'],
 ['Uchhalna bounce','khel mein','↑',[['translateY(0) scaleY(.9)','translateY(-22px) scaleY(1.05)','translateY(0) scaleY(.9)','translateY(-11px)','translateY(0)'],950],'Uchhal uchhal!'],
 ['Deewar takkar','phenko toh','⚑',[['translateX(0)','translateX(-42px) rotate(-8deg)','translateX(-34px) rotate(4deg)','translateX(0)'],850],'Deewar se takra gaya!'],
 ['Chalna pair hilte','khud idhar-udhar','→',[['translateX(0) rotate(0deg)','translateX(-16px) rotate(-3deg)','translateX(16px) rotate(3deg)','translateX(0)'],1500],'Idhar-udhar dekh ke aata hoon.'],
 ['Mudna disha badalna','chalte samay','↩',[['scaleX(1)','scaleX(-1)','scaleX(-1) translateX(-8px)','scaleX(1)'],1100],'Mud gaya, dusri taraf!'],
 ['Update ghanti','naya ready ho toh','!',[['rotate(0deg)','rotate(13deg)','rotate(-13deg)','rotate(9deg)','rotate(0deg)'],900],'Update hai bhai, suno!'],
 ['Confetti','Final OK par','✦',[['scale(1)','scale(1.14) rotate(-4deg)','scale(1) rotate(4deg)','scale(1)'],1000],'Final OK! Party ho jaye!'],
 ['Pakadna sikudna','drag karte samay','✚',[['scale(1)','scale(.8,.86)','scale(.8,.86)','scale(1)'],900],'Pakad liya! Sikud gaya.'],
 ['Chhodna phailna','drag chhodo','✚',[['scale(.84)','scale(1.16,.94)','scale(.97,1.04)','scale(1)'],850],'Chhod diya! Phail gaya.'],
 ['Roop badalna','companion chuno','♛',[['rotateY(0deg) scale(1)','rotateY(90deg) scale(.9)','rotateY(180deg) scale(1.05)','rotateY(360deg) scale(1)'],1150],'Naya roop haazir hai!'],
 ['Sync ghumna','sync dabao','↻',[['rotate(0deg)','rotate(360deg)'],1400],'Sync ghum raha hai, sab taaza hoga.'],
 ['Generation khushi','naya bane toh','✦',[['translateY(6px) scale(.92)','translateY(-18px) scale(1.08) rotate(5deg)','translateY(0) scale(1)'],1000],'Naya item ready! Approval mein hai.'],
 ['Approval haan nod','yaad dilana','✓',[['rotate(0deg)','rotate(7deg) translateY(4px)','rotate(0deg)','rotate(7deg) translateY(4px)','rotate(0deg)'],1050],'Haan bhai, approval baaki hai.'],
 ['Posting taala naa','post bolo toh','⚷',[['rotate(0deg)','rotate(-9deg)','rotate(9deg)','rotate(-9deg)','rotate(0deg)'],950],'Posting band hai, final OK tum doge.'],
 ['Subah angdai','app khulte hi','☀',[['scaleY(.88) translateY(8px)','scaleY(1.1) translateY(-9px)','scaleY(1)'],1400],'Subah ho gayi bhai, angdai le li!'],
 ['Page react dekhna','nav dabao','◐',[['translateX(0)','translateX(-12px) rotate(-5deg)','translateX(12px) rotate(5deg)','translateX(0)'],1150],'Naya page dekh liya!'],
 ['Phone chhota roop','phone kholo','▣',[['scale(1)','scale(.62) translateY(16px)','scale(.62) translateY(16px)','scale(1)'],1300],'Phone par chhota ho gaya, jagah bachayi!'],
 ['Bubble bolna','bolte samay','❝',[['scale(1)','scale(1.04,.96) translateY(-3px)','scale(.98,1.03)','scale(1.04,.96)','scale(1)'],1000],'Main bol raha hoon bhai, suno.'],
 ['Saaya kudna','kudne par saaya','●',[['translateY(0)','translateY(-26px) rotate(-6deg)','translateY(0) scaleY(.9)','translateY(0)'],880],'Saaya bhi kud gaya mere saath!'],
];
window.ANIMS=ANIMS;
$('#anim-chips').innerHTML=ANIMS.map(([n,w,prop],i)=>`<button class="chip" title="${n} — ${w}" data-act="playAnim(${i})">${prop} ${i+1}. ${n}<small>${w} · dabao, Chotu par chalegi</small></button>`).join('');


/* ---------- navigation ---------- */
/* titles/curView boot guard mein upar hain (25 Dec) */
function go(v){
 if(v==='analysis')refreshChotuCards(); /* Analysis card hamesha taaza liveDb se */
 if(v===curView){const sc=$('#scroll');if(sc)sc.scrollTo({top:0,behavior:'smooth'});toast((titles[v]||v)+' — yahin ho bhai');return}
 curView=v;
 $$('.view').forEach(s=>s.classList.toggle('on',s.id==='view-'+v));
 $$('[data-nav]').forEach(b=>{if(b.closest('.rail')||b.classList.contains('navitem')||b.classList.contains('mtab'))b.classList.toggle('on',b.dataset.nav===v)});
 $('#top-title').textContent=titles[v]||'Channel Manager';
 $('#scroll').scrollTo({top:0,behavior:'smooth'});
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-nav]');if(b)go(b.dataset.nav)});
$('#seg-chat').onclick=()=>{$('#seg-chat').classList.add('on');$('#seg-kaam').classList.remove('on');$('#composer-input').focus();chotuSay('happy','Chat mode! <b>Bolo bhai, kya karna hai?</b>')};
$('#seg-kaam').onclick=()=>{$('#seg-kaam').classList.add('on');$('#seg-chat').classList.remove('on');go('aaj')};
$('#sync-btn').onclick=e=>{const b=e.currentTarget;b.style.transition='.7s';b.style.transform='rotate(360deg)';setTimeout(()=>{b.style.transform=''},750);fetchLive(true)};

$('#chotu-wave-btn').onclick=()=>askApproval();
$$('.toggle').forEach(t=>t.onclick=()=>{
 if(t.dataset.locked){toast('Posting band hi rahegi — final OK tum doge tabhi');chotuSay('thinking','Posting ka taala <b>tumhare paas hai</b> bhai.');return}
 t.classList.toggle('on');
 if(t.id==='comp-toggle'||t.id==='set-companion'||t.id==='set-companion2'){const on=t.classList.contains('on');
  $('#chotu-wrap').style.display=on?'':'none';
  ['#comp-toggle','#set-companion','#set-companion2'].forEach(sel=>{const e=$(sel);if(e)e.classList.toggle('on',on)});
  if(on)chotuSay('happy','<b>Wapas aa gaya!</b>');}
});

/* ---------- toast + confetti ---------- */
let toastT;function toast(m){const t=$('#toast');t.textContent=m;t.classList.add('show');clearTimeout(toastT);toastT=setTimeout(()=>t.classList.remove('show'),3200)}
function confetti(from){const r=from.getBoundingClientRect(),cols=['#6da34d','#e8930c','#d94f6a','#3e7cb1','#f2c94c'];
 for(let i=0;i<34;i++){const c=document.createElement('div');c.className='confetti';
  c.style.background=cols[i%cols.length];c.style.left=(r.left+r.width/2)+'px';c.style.top=r.top+'px';
  document.body.appendChild(c);const a=Math.random()*Math.PI*2,d=70+Math.random()*150;
  c.animate([{transform:'translate(0,0) rotate(0)',opacity:1},
   {transform:`translate(${Math.cos(a)*d}px,${Math.sin(a)*d-90}px) rotate(${Math.random()*540-270}deg)`,opacity:1,offset:.55},
   {transform:`translate(${Math.cos(a)*d*1.15}px,${Math.sin(a)*d+190}px) rotate(${Math.random()*720-360}deg)`,opacity:0}],
   {duration:1250+Math.random()*500,easing:'cubic-bezier(.15,.8,.3,1)'}).onfinish=()=>c.remove()}}

/* ---------- Chotu behaviour ---------- */
const wrap=$('#chotu-wrap'),chotu=$('#chotu'),bubble=$('#bubble');
let bubbleT,stateT;
function chotuSay(state,html,ms=3400){
 chotu.className=state||'';wrap.classList.toggle('sleeping',state==='sleepy');
 bubble.classList.remove('ask');
 if(html){bubble.innerHTML=html;bubble.classList.add('show');clearTimeout(bubbleT);
  bubbleT=setTimeout(()=>bubble.classList.remove('show'),ms)}
 clearTimeout(stateT);
 if(state&&state!=='working'&&state!=='sleepy')stateT=setTimeout(()=>{chotu.className='';wrap.classList.remove('sleeping')},2400);
 if(state==='happy')hearts();
}
/* Chotu sawal poochhe toh jawab ke option bhi de — click karo, wohi follow karega */
let lastAsk=null;
function chotuAsk(html,options,state='thinking'){
 chotu.className=state;wrap.classList.remove('sleeping');
 bubble.innerHTML=html+'<div class="opts">'+options.map((o,i)=>`<button data-ask="${i}">${esc(o[0])}</button>`).join('')+'</div>';
 bubble.classList.add('show','ask');clearTimeout(bubbleT);
 lastAsk={html,options};
 bubble.querySelectorAll('[data-ask]').forEach(b=>b.onclick=e=>{e.stopPropagation();
   const [label,fn]=options[+b.dataset.ask]; bubble.classList.remove('show','ask');
   toast('Tumne kaha: '+label); if(fn)fn();});
 clearTimeout(stateT);stateT=setTimeout(()=>{chotu.className=''},2600);
}
function askApproval(){
 if(items.length)chotuAsk('<b>'+items.length+' item ready hain</b> bhai, approval dekho ge?',
  [['Haan, dikhao',()=>go('approval')],['Naya banao',()=>go('generation')],['Baad mein',()=>chotuSay('happy','Theek hai, main yaad dila dunga.')]]);
 else chotuAsk('Abhi <b>koi ready item nahi</b> hai bhai. Kya karun?',
  [['Live data parkho',()=>fetchLive(true)],['Naya banao',()=>go('generation')],['Calendar dekho',()=>go('calendar')]]);
}
function hearts(){const r=wrap.getBoundingClientRect();
 for(let i=0;i<7;i++){const h=document.createElement('div');h.className='heart';h.textContent='♥';
  h.style.color=['#d94f6a','#e8930c','#6da34d'][i%3];
  h.style.left=(r.left+18+Math.random()*76)+'px';h.style.top=(r.top+16)+'px';
  h.style.animationDelay=(i*0.09)+'s';document.body.appendChild(h);setTimeout(()=>h.remove(),1900)}}
/* aankhein cursor dekhti hain */
document.addEventListener('pointermove',e=>{
 const r=wrap.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+52;
 const dx=Math.max(-2.4,Math.min(2.4,(e.clientX-cx)/90)),dy=Math.max(-1.8,Math.min(1.8,(e.clientY-cy)/90));
 $$('#chotu .pupil').forEach(p=>p.setAttribute('transform',`translate(${dx} ${dy})`));
});
/* drag + phenkna (physics) + ghumana = chakkar */
let drag=null,vx=0,vy=0,px=null,py=null,spin=0,falling=false;
wrap.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,moved:0,t:Date.now()};
 const r=wrap.getBoundingClientRect();px=r.left;py=r.top;vx=vy=0;falling=false;
 wrap.setPointerCapture(e.pointerId);bubble.classList.remove('show')});
wrap.addEventListener('pointermove',e=>{if(!drag)return;
 const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.moved+=Math.abs(dx)+Math.abs(dy);
 px+=dx;py+=dy;vx=dx;vy=dy;spin+=dx*1.6;drag.x=e.clientX;drag.y=e.clientY;
 place();chotu.style.transform=`rotate(${Math.max(-26,Math.min(26,spin*.22))}deg) scale(1.04,.96)`});
wrap.addEventListener('pointerup',e=>{if(!drag)return;const quick=Date.now()-drag.t<260;
 chotu.style.transform='';
 if(drag.moved<7&&quick){chotuSay('happy','<b>Hehe!</b> Aur chhuo, maza aa raha hai.')}
 else if(Math.abs(spin)>420){chotuSay('dizzy','<b>Sir ghoom gaya!</b> Gir jaunga bhai…');fall()}
 else if(Math.abs(vx)+Math.abs(vy)>16){chotuSay('angry','<b>Arre phenka kyun!</b>');fall()}
 else fall();
 drag=null;spin=0});
function place(){wrap.style.left=px+'px';wrap.style.top=py+'px';wrap.style.right='auto';wrap.style.bottom='auto'}
function fall(){if(falling)return;falling=true;
 (function step(){if(drag){falling=false;return}
  vy+=1.5;px+=vx;py+=vy;vx*=.94;
  const floor=innerHeight-150,maxX=innerWidth-130;
  if(px<8){px=8;vx=Math.abs(vx)*.6} if(px>maxX){px=maxX;vx=-Math.abs(vx)*.6}
  if(py>=floor){py=floor;place();
   if(Math.abs(vy)>7){vy=-vy*.42;chotu.style.transform='scale(1.12,.86)';
    setTimeout(()=>chotu.style.transform='',130);requestAnimationFrame(step);return}
   falling=false;chotu.className='';return}
  place();requestAnimationFrame(step)})()}
/* kabhi khaali nahi baithta — idhar-udhar chalta hai, update deta hai */
let ui=0;
function nextUpdate(){
 const pool=[
  ()=>askApproval(),
  ()=>chotuAsk('Posting band hai, <b>bilkul surakshit</b> hai. Taala dekho ge?',
    [['Taala dekho',()=>{go('settings');setPanel('posting')}],['Theek hai',()=>chotuSay('happy','Bharosa rakho bhai.')]]),
  ()=>chotuAsk('Calendar mein aaj ka plan dekho ge?',
    [['Haan, calendar',()=>go('calendar')],['Generation kholo',()=>go('generation')],['Baad mein',()=>chotuSay('happy','Theek hai bhai.')]]),
  ()=>chotuAsk('Kuch naya banana hai bhai?',
    [['Reel banao',()=>{go('generation');pickGenChan('snap')}],['Gaana banao',()=>{go('generation')}],
     ['Abhi nahi',()=>chotuSay('happy','Jab bolo, tab bana dunga.')]]),
 ];
 pool[ui++%pool.length]();
}
setInterval(()=>{if(drag||falling||document.hidden)return;
 const r=wrap.getBoundingClientRect();px=r.left;py=r.top;
 const target=90+Math.random()*(innerWidth-320),dir=target>px?1:-1;
 chotu.classList.add('walking');chotu.style.transform=`scaleX(${dir})`;
 const t0=performance.now(),from=px;
 (function walk(t){if(drag){chotu.classList.remove('walking');chotu.style.transform='';return}
  const k=Math.min(1,(t-t0)/2600),e=k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2;
  px=from+(target-from)*e;place();
  if(k<1)requestAnimationFrame(walk);
  else{chotu.classList.remove('walking');chotu.style.transform='';
   nextUpdate()}})(t0);
},26000);
setTimeout(()=>{chotuSay('happy','<b>Namaste bhai!</b> Main Chotu.');setTimeout(askApproval,1600)},900);

/* ---------- composer ---------- */
const input=$('#composer-input');
input.addEventListener('input',()=>{input.style.height='auto';input.style.height=Math.min(120,input.scrollHeight)+'px'});
function send(){const v=input.value.trim();if(!v){askApproval();input.focus();return}
 input.value='';input.style.height='auto';
 if(/^(yaad rakho|yaad kar lo|yaad rakh|bhool jao|bhul jao|bhool ja)\b/i.test(v)){handleChotuMemory(v);return;}
 if(/^(haan|ha|yes|ok|theek|dikhao|khol)/i.test(v)&&lastAsk){const [label,fn]=lastAsk.options[0];
   bubble.classList.remove('show','ask');toast('Tumne kaha: '+label);fn&&fn();return}
 if(/^(nahi|na|no|baad)/i.test(v)&&lastAsk){bubble.classList.remove('show','ask');
   chotuSay('happy','Theek hai bhai, <b>baad mein</b> yaad dila dunga.');return}
 if(/approval|ready|dekho/i.test(v)){go('approval');chotuSay('working','Approval khol diya bhai, <b>'+items.length+' item</b> hain.')}
 else if(/bana|generate|nayi reel|naya/i.test(v)){go('generation');chotuSay('working','Generation khol diya bhai, <b>channel chuno aur banao.</b>')}
 else if(/calendar|plan|kal/i.test(v)){go('calendar');chotuSay('working','Calendar khol diya bhai.')}
 else if(/channel/i.test(v)){go('channels');chotuSay('happy','Teeno channel, <b>ek nazar mein.</b>')}
 else if(/post/i.test(v)){chotuAsk('Posting band hai bhai, <b>final OK</b> doge tabhi hoga. Taala dekho ge?',
   [['Taala dekho',()=>{go('settings');setPanel('posting')}],['Samajh gaya',()=>chotuSay('happy','Bharosa rakho bhai.')]])}
 else if(/sync|live|data/i.test(v)){fetchLive(true)}
 else askChotuWorker(v); /* asal Chotu worker; na chale toh local fallback andar hai */
 toast('Chotu ko mil gaya');}
$('#send-btn').onclick=send;
input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}});

/* ---------- command palette ---------- */
const pal=$('#palette'),palInput=$('#pal-input');
const cmds=[['Naya banao — Generation','generation','N'],['Approval kholo','approval','A'],['Calendar dekho','calendar','C'],['Channels dekho','channels','H'],['Reply baaki','reply','R'],['Analysis dekho','analysis','L'],['Chotu se milo','chotu','T'],['Settings','settings','S'],['Aaj ka kaam','aaj','G']];
function renderPal(q=''){const list=cmds.filter(c=>c[0].toLowerCase().includes(q.toLowerCase()));
 $('#pal-list').innerHTML=list.map(([n,v,k],i)=>`<button class="pal-item ${i===0?'sel':''}" data-go="${v}">${n}<kbd>${k}</kbd></button>`).join('')
  ||'<div class="pal-item">Kuch nahi mila, bhai</div>';
 $$('#pal-list .pal-item[data-go]').forEach(b=>b.onclick=()=>{go(b.dataset.go);pal.classList.remove('on')})}
function openPal(){pal.classList.add('on');palInput.value='';renderPal();setTimeout(()=>palInput.focus(),30)}
$('#search-btn').onclick=openPal;
palInput.addEventListener('input',()=>renderPal(palInput.value));
palInput.addEventListener('keydown',e=>{if(e.key==='Enter'){const f=$('#pal-list .pal-item[data-go]');if(f)f.click()}});
pal.addEventListener('click',e=>{if(e.target===pal)pal.classList.remove('on')});
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openPal()}
 if(e.key==='Escape')pal.classList.remove('on')});



/* ===== v6: har button asal working ===== */
function showMenu(anchor,items){closeMenu();const m=document.createElement('div');m.className='menu';m.id='pop-menu';
 m.innerHTML=items.map(([t,fn])=>`<button>${t}</button>`).join('');
 document.body.appendChild(m);const r=anchor.getBoundingClientRect();
 m.style.left=Math.min(r.left,innerWidth-230)+'px';m.style.top=(r.bottom+8)+'px';
 [...m.children].forEach((b,i)=>b.onclick=()=>{closeMenu();items[i][1]()});
 setTimeout(()=>document.addEventListener('click',closeMenu,{once:true}),10)}
function closeMenu(){const m=$('#pop-menu');if(m)m.remove()}
$('#title-btn').onclick=e=>{e.stopPropagation();showMenu(e.currentTarget,
 [['Aaj ka kaam',()=>go('aaj')],['Generation — naya banao',()=>go('generation')],['Approval',()=>go('approval')],
  ['Calendar',()=>go('calendar')],['Channels',()=>go('channels')],['Reply baaki',()=>go('reply')],
  ['Analysis',()=>go('analysis')],['Chotu companion',()=>go('chotu')],['Settings',()=>go('settings')]])};
let chotuMode='Smart';
$('#mode-btn').onclick=e=>{e.stopPropagation();showMenu(e.currentTarget,
 ['Smart','Tez','Gehra soch'].map(m=>[m+(m===chotuMode?' ✓':''),()=>{
   chotuMode=m;e.currentTarget.childNodes[1].textContent='Chotu · '+m;
   chotuSay('happy','Mode <b>'+m+'</b> ho gaya bhai.');toast('Chotu mode: '+m)}]))};
$('#posting-pill').onclick=()=>{go('settings');setPanel('posting');chotuSay('thinking','Posting band hai bhai, <b>taala tumhare paas hai.</b>')};
$('#attach-btn').onclick=()=>$('#attach-file').click();
$('#attach-file').onchange=e=>{const f=e.target.files[0];if(!f)return;
 $('#composer-input').value='File lagayi: '+f.name+' — is par kaam karo';$('#composer-input').focus();
 chotuSay('working','File mil gayi bhai: <b>'+esc(f.name)+'</b>');toast('File lag gayi: '+f.name)};

/* settings panels + prefs */
const setTitles={general:'General',notifications:'Notifications',account:'Account',companion:'Companion',posting:'Posting',safety:'Safety'};
function setPanel(k){$$('.set-panel').forEach(p=>p.classList.toggle('on',p.dataset.panel===k));
 $$('[data-set]').forEach(b=>b.classList.toggle('on',b.dataset.set===k));
 $('#set-title').textContent=setTitles[k]||'Settings'}
$$('[data-set]').forEach(b=>b.onclick=()=>setPanel(b.dataset.set));
try{const prefs=JSON.parse(localStorage.getItem('cm-prefs')||'{}');
 $$('[data-pref]').forEach(t=>{if(prefs[t.dataset.pref]!==undefined)t.classList.toggle('on',!!prefs[t.dataset.pref])});
 $$('[data-pref-sel]').forEach(sel=>{if(prefs[sel.dataset.prefSel])sel.value=prefs[sel.dataset.prefSel];
  sel.onchange=()=>{prefs[sel.dataset.prefSel]=sel.value;localStorage.setItem('cm-prefs',JSON.stringify(prefs));toast('Setting save ho gayi')}});
 $$('[data-pref]').forEach(t=>t.addEventListener('click',()=>setTimeout(()=>{
   prefs[t.dataset.pref]=t.classList.contains('on');localStorage.setItem('cm-prefs',JSON.stringify(prefs));
   toast('Setting save ho gayi')},0)));
}catch(e){}
const db=$('#data-btn');if(db)db.onclick=()=>{go('analysis');toast('Hisaab Analysis mein hai')};

/* modal preview */
const modalBg=$('#modal-bg'),modalCard=$('#modal-card');
function openModal(html){modalCard.innerHTML=html;modalBg.classList.add('on')}
function closeModal(){modalBg.classList.remove('on')}
modalBg.onclick=e=>{if(e.target===modalBg)closeModal()};
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal()});
function previewItem(i){const it=items[i],c=CH[it.ch];
 openModal(`<div class="player" data-ix="39" data-dv1="${it.grad}">
   <span class="kind" data-ix="47">${it.kind} · ${c.name}</span>
   <span class="play" id="modal-play" data-ix="48"><svg class="ic" viewBox="0 0 24 24" data-ix="49"><path d="M8 5.5v13l11-6.5z"/></svg></span>
   <div class="cap">${esc(it.title)}</div><div class="prog" id="modal-prog"></div></div>
  <div data-ix="10"><h2>${esc(it.title)}</h2>
   <p data-ix="24">${c.name} · ${it.kind} · ${it.dur} · bana hua hai, upload nahi hua. Play dabao, caption ke saath chalega.</p>
   <div data-ix="15">
    <button class="btn btn-green" data-ix="50" data-act="closeModal();go('approval')">Approval mein final OK do</button>
    <button class="btn btn-white" data-ix="51" data-act="closeModal();regenItem(${i},null)">Dobara banao</button>
    <button class="btn btn-ghost" data-ix="51" data-act="closeModal()">Band karo</button></div></div>`);
 $('#modal-play').onclick=()=>{const pr=$('#modal-prog');pr.style.transition='none';pr.style.width='0';
  requestAnimationFrame(()=>{pr.style.transition='width 4s linear';pr.style.width='100%'});
  chotuSay('happy','Chal raha hai bhai, <b>caption dekho.</b>');toast('Preview chal raha hai')};}
function regenItem(i,btn){const it=items[i];
 chotuSay('working','Dobara bana raha hoon bhai, <b>purana post nahi hoga.</b>');
 toast('Dobara ban raha hai — '+it.title.slice(0,34)+'…');
 setTimeout(()=>{if(!items.includes(it))return;it.title=it.title.replace(/ — naya version$/,'')+' — naya version';renderAppr();
  chotuSay('happy','<b>Naya version ready!</b> Approval mein dekho.');toast('Naya version Approval mein ready hai')},2600)}
function showAllItems(btn){renderAppr();toast(items.length+' item dikh rahe hain')}
function openChannel(k){const c=CH[k];const mine=items.map((it,i)=>[it,i]).filter(([it])=>it.ch===k);
 openModal(`<div data-ix="52"><div class="chan-logo" data-ix="39" data-dv1="${c.grad}">${c.letter}</div>
  <h2>${c.name}</h2><p data-ix="24">Is channel ke ready item: ${mine.length}. Posting final OK bina band hai.</p>
  ${mine.map(([it,i])=>`<div class="tl-row" data-ix="53"><div><h3>${esc(it.title)}</h3><p>${esc(it.kind)} · ${esc(it.dur)}</p></div>
   <div class="right"><button class="btn btn-white btn-sm" data-act="previewItem(${i})">Dekho</button></div></div>`).join('')||'<p data-ix="54">Abhi ready item nahi hai.</p>'}
  <div data-ix="55">
   <button class="btn btn-green" data-ix="50" data-act="closeModal();go('generation');pickGenChan('${k}')">Is channel ke liye naya banao</button>
   <button class="btn btn-ghost" data-ix="51" data-act="closeModal()">Band karo</button></div></div>`)}
function pickDay(el,d,n){/* purana raasta band — pickDayDate chalta hai */}
$('#today-btn').onclick=()=>{selDate=new Date();selDate.setHours(0,0,0,0);renderWeek();renderToday();toast('Aaj par aa gaye')};

/* generation */
let genCh='snap',genKind='Reel';
function pickGenChan(k){genCh=k;$$('#gen-chan button').forEach(b=>b.classList.toggle('on',b.dataset.ch===k));toast(CH[k].name+' chuna gaya')}
$$('#gen-chan button').forEach(b=>b.onclick=()=>pickGenChan(b.dataset.ch));
$$('#gen-kind button').forEach(b=>b.onclick=()=>{genKind=b.dataset.kind;toast(genKind+' chuna gaya');
 $$('#gen-kind button').forEach(x=>x.classList.toggle('on',x===b))});
$('#gen-btn').onclick=()=>{
 const topic=$('#gen-topic').value.trim()||'Aaj ki relatable bakchodi'; const style=$('#gen-style').value;
 const steps=['Script likh raha hai','Photo ban rahi hai (free route)','Reel/gaana ban raha hai','Caption aur quality jaanch','Approval mein bhejna'];
 const box=$('#gen-steps');box.innerHTML=steps.map((t,i)=>`<div class="step" id="gs-${i}"><span class="dot2">${i+1}</span>${t}</div>`).join('');
 $('#gen-btn').disabled=true;$('#gen-btn').textContent='Ban raha hai…';
 chotuSay('working','Generation shuru bhai — <b>'+CH[genCh].name+'</b> ke liye '+genKind+' ('+esc(style.split('—')[0].trim())+') ban raha hai. Preview mein ye flow-parkh hai, asal media live run se banta hai.',6000);
 let i=0;(function next(){if(i>0){const p=$('#gs-'+(i-1));if(p){p.classList.remove('doing');p.classList.add('done');const d=p.querySelector('.dot2');if(d)d.textContent='✓'}}
  if(i>=steps.length){$('#gen-btn').disabled=false;$('#gen-btn').textContent='Banao — Approval tak bhejo';
   items.unshift({ch:genCh,kind:genKind,title:topic,dur:genKind==='Gaana'?'3:05':'0:27',status:'ready',src:'preview',
    grad:gradFor(genCh)});
   if(dataSource!=='live')dataSource='preview';
   renderAppr();
   chotuAsk('<b>Naya preview item ready!</b> Approval mein hai, dekho ge?',[['Haan, dikhao',()=>go('approval')],['Aur banao',()=>go('generation')],['Baad mein',()=>chotuSay('happy','Theek hai bhai.')]]);
   toast('Naya item Approval mein ready hai');
   box.innerHTML+='<button class="btn btn-green" data-ix="56" data-act="go(\'approval\')">Approval mein dekho</button>';
   return}
  const cur=$('#gs-'+i);if(cur)cur.classList.add('doing');i++;setTimeout(next,1100)})()};

/* renderAnalysis v10 asal-data roop file ke aakhir mein hai */


/* 34 animation player */
function chotuHome(){const r=wrap.getBoundingClientRect();px=innerWidth-170;py=innerHeight-280;place();
 chotuSay('happy','<b>Main saamne hoon bhai!</b> Ab animation chalao.')}
$('#chotu-home-btn').onclick=chotuHome;
function playAnim(i){
 const [n,w,prop,[frames,dur],msg]=ANIMS[i];
 chotuHomeSilent();
 const propEl=$('#prop'); propEl.textContent=prop; propEl.classList.add('show');
 propEl.animate([{transform:'translateY(8px) scale(.6) rotate(-14deg)',opacity:0},
   {transform:'translateY(-8px) scale(1.18) rotate(8deg)',opacity:1,offset:.35},
   {transform:'translateY(-16px) scale(1) rotate(0deg)',opacity:1,offset:.75},
   {transform:'translateY(-24px) scale(.9)',opacity:0}],{duration:dur+450,easing:'cubic-bezier(.2,.8,.3,1)'})
  .onfinish=()=>propEl.classList.remove('show');
 chotu.className=(n.includes('laptop')||n.includes('Typing')||n.includes('Sync'))?'working':
   n.includes('Neend')?'sleepy':n.includes('Sochna')?'thinking':
   n.includes('Gussa')||n.includes('takkar')?'angry':n.includes('Dance')?'dance':
   n.includes('Chakkar')?'dizzy':n.includes('Chalna')||n.includes('Mudna')?'walking':'happy';
 wrap.classList.toggle('sleeping',chotu.className==='sleepy');
 const anim=chotu.animate(frames.map(f=>({transform:f})),
   {duration:dur,easing:'cubic-bezier(.25,.9,.3,1)'});
 if(n==='Confetti')confetti(wrap);
 if(n==='Dil bhejna')hearts();
 if(n==='Girna physics'){px=innerWidth-220;py=110;place();vx=6;vy=0;setTimeout(()=>fall(),dur*.55)}
 chotuSay(chotu.className,'<b>'+esc(n)+'</b> — '+esc(msg),Math.max(2600,dur+900));
 toast('Animation '+(i+1)+'/34: '+n);
 return anim;
}
function chotuHomeSilent(){if(innerWidth>860){px=innerWidth-170;py=innerHeight-280;place()}}
let allTimer=null;
$('#chotu-all-btn').onclick=e=>{if(allTimer){clearInterval(allTimer);allTimer=null;e.target.textContent='Saari 34 ek-ek karke chalao';return}
 e.target.textContent='Roko';let i=0;playAnim(i++);
 allTimer=setInterval(()=>{if(i>=34){clearInterval(allTimer);allTimer=null;
   e.target.textContent='Saari 34 ek-ek karke chalao';chotuSay('happy','<b>Saari 34 animation ho gayi!</b>');return}
  playAnim(i++)},2400)};


/* ===== v7: asal live data — fixed assign nahi ===== */
const CLOUD={url:'https://liwfvgotjqzpjeuttdhg.supabase.co',anon:'sb_publishable_ebIl1aSl2UW9MBJJGbsSDg_6-u7pyXb'};
function setSource(state,text){
 dataSource=state;
 const bar=$('#srcbar'); if(bar){bar.classList.toggle('live',state==='live');
  const t=$('#srcbar-text'); if(t)t.textContent=text;}
 const ls=$('#live-status');
 if(ls){ls.textContent=state==='live'?'Live data':state==='login'?'Login chahiye':state==='preview'?'Preview item':'Data parkha';
  ls.className='status '+(state==='live'?'st-ready':'st-wait');}
}
async function fetchLive(manual){
 setSource(dataSource,'Live data parkh raha hoon…');
 let auth=null; try{auth=JSON.parse(localStorage.getItem('mgmtAuth')||'null')}catch(e){}
 const token=auth&&(auth.access_token||auth.accessToken||auth.token);
 const uid=auth&&(auth.user_id||auth.userId||(auth.user&&auth.user.id));
 if(!token||!uid){
   setSource(items.some(i=>i.src==='preview')?'preview':'login',
     'Asal data live app ke login se aayega — preview mein jhootha fixed data nahi dikh raha. Live app mein login karke wahi design asal data ke saath chalega.');
   renderAppr();
   if(manual)chotuSay('thinking','Bhai, asal data ke liye <b>live login</b> chahiye. Preview mein jhootha data nahi dikhaunga.');
   return false;
 }
 try{
   const r=await fetchT(CLOUD.url+'/rest/v1/app_state?id=eq.'+encodeURIComponent(uid)+'&select=data,updated_at',
     {headers:{apikey:CLOUD.anon,Authorization:'Bearer '+token}});
   if(!r.ok)throw new Error('HTTP '+r.status);
   const rows=await r.json();
   const data=rows&&rows[0]&&rows[0].data;
   const live=extractItems(data);
   const previewItems=items.filter(i=>i.src==='preview');
   items=live.concat(previewItems);
   setSource('live','Live data mil gaya — '+live.length+' approval-ready item asal system se aaye hain.');
   renderAppr(); renderWeek();
   if(manual)chotuSay('happy','<b>Live data mil gaya bhai!</b> '+live.length+' item asal hain.');
   return true;
 }catch(e){
   setSource('offline','Live data nahi mila ('+e.message+') — jhootha data nahi dikh raha. Net/login parkh kar sync karo.');
   renderAppr();
   if(manual)chotuAsk('Live data nahi mila bhai ('+esc(e.message)+'). Dobara parkhun?',
     [['Dobara parkho',()=>fetchLive(true)],['Generation kholo',()=>go('generation')],['Baad mein',()=>chotuSay('happy','Theek hai bhai.')]]);
   return false;
 }
}
window.fetchLive=fetchLive;
const sb=$('#srcbar-sync'); if(sb)sb.onclick=()=>{toast('Live data parkh raha hoon…');fetchLive(true)};
const aal=$('#anim-all-link'); if(aal)aal.onclick=()=>{const b=$('#chotu-all-btn');if(b)b.click()};
const qs=$('#quota-sync'); if(qs)qs.onclick=()=>fetchLive(true);
const sca=$('#set-chotu-ask'); if(sca)sca.onclick=()=>askApproval();
window.addEventListener('online',()=>fetchLive(false));
window.addEventListener('offline',()=>setSource('offline','Net band hai — asal data nahi aa raha, jhootha nahi dikhayenge.'));
/* Init yahan NAHI: renderWeek/renderAnalysis neeche ke const
   (dateKeyOf, QUOTA_CAPS) use karte hain — pehle chalane par TDZ
   error se poora script mar jata tha (25 Dec live bug: data loading
   par atka, Analysis khula hi nahi). Init file ke ant mein hai. */


/* ==========================================================================
   CHOTU 34 ANIMATIONS — JS hissa. IIFE hai: purane ANIMS/playAnim se
   takraav nahi, window.playAnim override ho jata hai.
   Asli events -> key map:
     app khule/subah 'namaste' | bulao 'wave' | sawal 'think'
     idea/script ready 'idea' | generation chale 'work' | % 'ring'
     sync 'sync' | analysis khoj 'scan' | quality check 'check'
     naya item ready 'bell' | Final OK 'stamp' | posting band 'lock'
     calendar 'cal' | preview 'play' | gaana 'music' | photo 'cam'
     views badhe 'chart' | quota 'gauge' (kam ho toh 'warn')
     run fail 'fail' | retry/fix 'fix' | reject/saaf 'sweep'
     reply bheja 'plane' | save/export 'box' | raat idle 'sleep'
     wapas aao 'wake' | pasand/chhuo 'heart' | milestone 'dance'
     voice sunna 'listen' | ghumao 'dizzy' | chhodo 'fall'
     patrol/update 'walk' | idle 'breathe'/'eyes'
   ========================================================================== */
(() => {
'use strict';
const wrapEl = document.querySelector('#chotu-wrap');
const chotuEl = document.querySelector('#chotu');
const bubbleEl = document.querySelector('#bubble');
const shadowEl = document.querySelector('#chotu-shadow');
if (!wrapEl || !chotuEl) { console.warn('[chotu-anims] #chotu-wrap/#chotu nahi mila'); return; }

/* [naam, kab, key, bubble, visual farq] — chips isi se bante hain */
const ANIMS = [
 ['Saans lena','idle mein','breathe','Main yahin hoon bhai, <b>shaant saans</b> le raha hoon.','Pet phoolta-sikudta + halo ring phailta, koi jump nahi'],
 ['Aankhein daudna','padhte samay','eyes','Idhar-udhar <b>dekh raha hoon</b> bhai.','Sirf pupils/palak daudte, sir peeche jhukta'],
 ['Namaste','app khulte hi','namaste','<b>Namaste bhai!</b> Aaj ka kaam dekhein?','Dono haath judte, kamar jhukti, suraj kirnein'],
 ['Haath hilana','Chotu ko bulao','wave','<b>Main yahin hoon bhai!</b>','Sirf dahina haath upar wave, baayaan shaant'],
 ['Sochna','sawal par','think','Soch raha hoon… <b>idea aa raha hai.</b>','Haath thuddi par, soch ke gole uthte, ankur jhuka'],
 ['Idea chamka','idea ready','idea','<b>Idea aa gaya bhai!</b>','Bulb pop + kirnein, aankhein badi, ek chhoti kud'],
 ['Laptop typing','generation chale','work','Laptop khul gaya, <b>kaam chal raha hai…</b>','Shareer aage jhuka, tez typing, code bindu udte'],
 ['Progress ring','generation %','ring','Ban raha hai bhai, <b>ring bhar raha hai…</b>','Gol ring 0 se 100 bharta, beech mein % number'],
 ['Sync ghumna','sync dabao','sync','Sync kar raha hoon, <b>sab taaza hoga.</b>','Do teer chaaron or ghoomte, Chotu seedha khada'],
 ['Khojna — scan','analysis par','scan','Khoj raha hoon bhai, <b>dhyaan se…</b>','Magnifier chehre par L-R sarakta, sir peeche'],
 ['Checklist tick','quality check','check','Ek-ek karke <b>check ho gaya.</b>','Clipboard par 3 tick bante, ungli ishara, sir haan'],
 ['Ghanti — ready','naya item ready','bell','<b>Naya item ready hai</b> bhai, dekho ge?','Ghanti bajti, laal badge, haath upar ishara'],
 ['Final OK stamp','final OK mile','stamp','<b>Final OK mil gaya!</b> Thappa lag gaya.','Stamp upar se thappa, jhatka-ring, seal reh jata'],
 ['Posting taala','post ki baat ho','lock','Posting band hai bhai, <b>taala tumhare paas hai.</b>','Taala click band, haath cross, sir na mein hilta'],
 ['Calendar palatna','calendar/plan','cal','Calendar dekh raha hoon, <b>plan pakka.</b>','Panne palatte, taarikh bindu chamakta, haath tap'],
 ['Preview dekhna','reel preview','play','Preview chal raha hai, <b>caption dekho.</b>','Screen saamne, play dhadakta, aankhein L-R'],
 ['Gaana sunna','gaana ready','music','Gaana sun raha hoon bhai, <b>kya dhun hai!</b>','Headphones, notes udte, pair taal, groove L-R'],
 ['Photo khinchna','photo ready','cam','Photo ready bhai, <b>flash!</b>','Camera flash, polaroid neeche se nikalta'],
 ['Chart badhna','views badhe','chart','Views badh rahe hain bhai, <b>upar ja raha hai!</b>','3 bar badhte, haath upar rekha kheenchta, taara'],
 ['Quota gauge','quota check','gauge','Quota dekh raha hoon bhai, <b>sui bata rahi hai.</b>','Gauge sui ghoomti, pupils upar, panjon par'],
 ['Rukawat warning','error/quota kam','warn','<b>Ruko bhai!</b> Kuch rukawat hai, dekhta hoon.','Peela triangle, Chotu peeche hatta, haath upar'],
 ['Fail — baadal','run fail','fail','Ye wala nahi bana bhai, <b>dobara koshish karenge.</b>','Dhila shareer, murjhaya ankur, baarish girti'],
 ['Theek karna','retry/fix chale','fix','Theek kar raha hoon bhai, <b>gear kas raha hai.</b>','Wrench se gear kas-ta, chingari, zor lagata'],
 ['Safai jhaadu','reject/saaf','sweep','Saaf kar diya bhai, <b>purana gaya.</b>','Jhaadu L-R ghumta, dhool udti, saath sarakta'],
 ['Reply bhejna','reply/share','plane','Bhej diya bhai, <b>jahaz ud gaya!</b>','Kagaz jahaz loop karke udta, nazar peeche'],
 ['Save dabba','save/export','box','Save ho gaya bhai, <b>dabbe mein band.</b>','Card dabbe mein girta, dhakkan band, thapthapana'],
 ['Neend','raat/lambi idle','sleep','Thodi der so lu bhai? <b>Nazar kaam par hai…</b>','Chaand-takiya, Zzz uthte, aankhein band, jhuka'],
 ['Jagna','wapas aao','wake','<b>Jaag gaya bhai!</b> Kaam shuru karein?','Alarm bajta, angdai dono haath Y, jamhai'],
 ['Dil bhejna','chhuo/pasand','heart','Dil tumhare liye bhai.','Bada dil phool ke chhote dilon mein phat-ta, kudna nahi'],
 ['Dance','milestone','dance','<b>Milestone ho gaya!</b> Thoda dance!','Jagah badal ke ghumna, disco haath, tiles jalti'],
 ['Sunna — mic','voice command','listen','Sun raha hoon bhai, <b>bolo…</b>','Mic or jhuka, kaan par haath, awaaz gole aate'],
 ['Chakkar','pakad ke ghumao','dizzy','<b>Sir ghoom gaya!</b> Gir jaunga bhai…','Poora 360 spin, taare chaaron or, haath phadphadate'],
 ['Girna bounce','drag chhodo','fall','<b>Arre!</b> Gir ke uchhal gaya.','Upar se asal drop, squash-stretch, saaya, dhool'],
 ['Chalna','patrol/update','walk','Idhar-udhar dekh ke <b>update deta hoon.</b>','Asal chal ke jaata-mudta-aata, ulta haath-pair swing'],
];
const DUR = {breathe:2800,eyes:2600,namaste:2600,wave:2600,think:2800,idea:2200,
 work:2800,ring:3000,sync:3000,scan:2800,check:2900,bell:2600,stamp:2600,
 lock:2800,cal:2800,play:2800,music:3000,cam:2600,chart:2800,gauge:2800,
 warn:2600,fail:3000,fix:2800,sweep:2800,plane:2800,box:2800,sleep:3400,
 wake:2800,heart:2600,dance:3000,listen:2800,dizzy:2600,fall:1900,walk:3200};

/* munh ke bhaav (SVG .mouth ka path badalta hai, baad mein wapas) */
const MOUTH = {
 smile:'M52 66 Q60 73 68 66', grin:'M51 64 Q60 77 69 64 Q60 69 51 64',
 o:'M56 66 Q60 62 64 66 Q60 71 56 66', flat:'M54 69 L66 69',
 wavy:'M52 68 Q56 64 60 68 Q64 72 68 68', cat:'M54 66 Q57 70 60 66 Q63 70 66 66',
 yawn:'M55 64 Q60 60 65 64 Q67 72 60 73 Q53 72 55 64',
 small:'M55 67 Q60 71 65 67'};
const MOUTH_OF = {breathe:'small',eyes:'small',namaste:'cat',wave:'grin',think:'flat',
 idea:'o',work:'flat',ring:'small',sync:'smile',scan:'o',check:'smile',bell:'grin',
 stamp:'grin',lock:'flat',cal:'smile',play:'o',music:'cat',cam:'grin',chart:'grin',
 gauge:'o',warn:'o',fail:'wavy',fix:'flat',sweep:'smile',plane:'grin',box:'smile',
 sleep:'small',wake:'yawn',heart:'cat',dance:'grin',listen:'small',dizzy:'wavy',
 fall:'o',walk:'smile'};

/* ---------- props (chhote haath-bane SVG, koi bahari file nahi) ---------- */
const S = (inner, vb) => '<svg viewBox="' + (vb || '0 0 64 64') + '" aria-hidden="true">' + inner + '</svg>';
const PROP = {
 sun: S('<g stroke="#e8930c" stroke-width="4" stroke-linecap="round">' +
   '<path d="M32 3v8M32 53v8M3 32h8M53 32h8M11 11l6 6M47 47l6 6M53 11l-6 6M17 47l-6 6"/></g>' +
   '<circle cx="32" cy="32" r="14" fill="#f2c94c" stroke="#e8930c" stroke-width="3"/>'),
 bulb: S('<g stroke="#e8930c" stroke-width="3.5" stroke-linecap="round">' +
   '<path d="M32 2v6M8 14l5 4M56 14l-5 4M4 34h7M53 34h7"/></g>' +
   '<circle cx="32" cy="30" r="17" fill="#ffe9a8" stroke="#e8930c" stroke-width="3"/>' +
   '<path d="M26 34q3-8 6 0q3-8 6 0" fill="none" stroke="#c77b12" stroke-width="3" stroke-linecap="round"/>' +
   '<rect x="25" y="46" width="14" height="5" rx="2" fill="#8a8f85"/><rect x="27" y="52" width="10" height="5" rx="2" fill="#6d7268"/>'),
 ring: S('<circle class="cp-track" cx="74" cy="74" r="64"/><circle class="cp-fill" cx="74" cy="74" r="64"/>','0 0 148 148'),
 sync: S('<g fill="none" stroke-width="8" stroke-linecap="round">' +
   '<path d="M82 32a36 36 0 0 0-58-8" stroke="#6da34d"/><path d="M18 68a36 36 0 0 0 58 8" stroke="#3e7cb1"/></g>' +
   '<path d="M14 10l12 16-19 3z" fill="#6da34d"/><path d="M86 90L74 74l19-3z" fill="#3e7cb1"/>','0 0 100 100'),
 lens: S('<circle cx="27" cy="27" r="19" fill="rgba(190,225,255,.4)" stroke="#33502a" stroke-width="5"/>' +
   '<path d="M41 41 L58 58" stroke="#33502a" stroke-width="8" stroke-linecap="round"/>' +
   '<path d="M18 20q4-6 10-7" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>'),
 clip: S('<rect x="13" y="7" width="38" height="52" rx="6" fill="#fff" stroke="#c9b896" stroke-width="3"/>' +
   '<rect x="23" y="3" width="18" height="10" rx="4" fill="#a8c686" stroke="#73975a" stroke-width="2.5"/>' +
   '<g stroke="#d8e4c8" stroke-width="4" stroke-linecap="round"><path d="M31 24h13M31 38h13M31 52h13"/></g>' +
   '<path class="cp-tick" d="M18 24l4 4 8-9"/><path class="cp-tick t2" d="M18 38l4 4 8-9"/>' +
   '<path class="cp-tick t3" d="M18 52l4 4 8-9"/>'),
 bell: S('<circle cx="32" cy="9" r="5" fill="#c77b12"/>' +
   '<path d="M32 13c10 0 15 8 15 19 0 9 3 13 6 16H11c3-3 6-7 6-16 0-11 5-19 15-19z" fill="#f2ab3d" stroke="#c77b12" stroke-width="3"/>' +
   '<circle cx="32" cy="55" r="6" fill="#c77b12"/>' +
   '<g fill="none" stroke="#e8930c" stroke-width="3.5" stroke-linecap="round"><path d="M8 22q-5 9 0 18M56 22q5 9 0 18"/></g>'),
 stamp: S('<circle cx="32" cy="13" r="9" fill="#8a5a3b"/><path d="M27 20h10l3 14H24z" fill="#a06a42"/>' +
   '<rect x="13" y="34" width="38" height="12" rx="3" fill="#4e7d33"/>' +
   '<rect x="9" y="46" width="46" height="8" rx="2" fill="#33502a"/>' +
   '<path d="M25 40l5 4 9-8" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/>'),
 seal: S('<circle cx="32" cy="32" r="24" fill="rgba(214,238,196,.85)" stroke="#4e7d33" stroke-width="4" stroke-dasharray="7 5"/>' +
   '<path d="M20 33l8 8 16-17" fill="none" stroke="#4e7d33" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'),
 lock: S('<path d="M20 30v-8a12 12 0 0 1 24 0v8" fill="none" stroke="#6d7268" stroke-width="7"/>' +
   '<rect x="14" y="28" width="36" height="30" rx="7" fill="#f2ab3d" stroke="#c77b12" stroke-width="3"/>' +
   '<circle cx="32" cy="41" r="5" fill="#7a4a08"/><path d="M32 44v7" stroke="#7a4a08" stroke-width="5" stroke-linecap="round"/>'),
 cal: S('<rect x="9" y="11" width="46" height="46" rx="7" fill="#fff" stroke="#d9c9a8" stroke-width="3"/>' +
   '<path d="M9 18a7 7 0 0 1 7-7h32a7 7 0 0 1 7 7v7H9z" fill="#d94f6a"/>' +
   '<g stroke="#8a8f85" stroke-width="4" stroke-linecap="round"><path d="M20 6v10M44 6v10"/></g>' +
   '<g class="cp-page"><rect x="15" y="30" width="34" height="21" rx="4" fill="#fdf6e3"/></g>' +
   '<g fill="#cfe3ba"><circle cx="22" cy="36" r="3.4"/><circle cx="32" cy="36" r="3.4"/><circle cx="42" cy="36" r="3.4"/>' +
   '<circle cx="22" cy="46" r="3.4"/><circle cx="42" cy="46" r="3.4"/></g>' +
   '<circle class="cp-daydot" cx="32" cy="46" r="4.4" fill="#d94f6a"/>'),
 screen: S('<rect x="5" y="12" width="54" height="38" rx="7" fill="#33502a"/>' +
   '<rect x="10" y="17" width="44" height="28" rx="4" fill="#dff0cf"/>' +
   '<path class="cp-playbtn" d="M27 23l15 8-15 8z" fill="#4e7d33"/>' +
   '<path d="M24 57h16" stroke="#33502a" stroke-width="5" stroke-linecap="round"/>'),
 phones: S('<path d="M12 46V34a20 20 0 0 1 40 0v12" fill="none" stroke="#33502a" stroke-width="6" stroke-linecap="round"/>' +
   '<rect x="6" y="40" width="13" height="20" rx="6" fill="#d94f6a"/>' +
   '<rect x="45" y="40" width="13" height="20" rx="6" fill="#d94f6a"/>' +
   '<path d="M52 60q-8 5-16 3" fill="none" stroke="#33502a" stroke-width="4" stroke-linecap="round"/>'),
 cam: S('<rect x="7" y="20" width="50" height="34" rx="8" fill="#3c4038"/>' +
   '<path d="M22 20l4-8h12l4 8z" fill="#3c4038"/>' +
   '<circle cx="32" cy="37" r="12" fill="#22301c"/><circle cx="32" cy="37" r="8" fill="#7fb8d9"/>' +
   '<circle cx="29" cy="34" r="3" fill="#fff"/><circle cx="50" cy="27" r="3" fill="#f2c94c"/>'),
 polaroid: S('<rect x="14" y="6" width="36" height="50" rx="4" fill="#fff" stroke="#ddd3ba" stroke-width="2.5"/>' +
   '<rect x="19" y="11" width="26" height="30" fill="#bfe0f2"/>' +
   '<path d="M19 41l9-12 7 8 5-6 5 10z" fill="#7cb35a"/><circle cx="39" cy="18" r="3.6" fill="#f2c94c"/>'),
 chart: S('<path d="M10 6v48h48" fill="none" stroke="#8a8f85" stroke-width="4" stroke-linecap="round"/>' +
   '<rect class="cp-bar" x="16" y="38" width="10" height="16" rx="3" fill="#a8c686"/>' +
   '<rect class="cp-bar b2" x="30" y="27" width="10" height="27" rx="3" fill="#7cb35a"/>' +
   '<rect class="cp-bar b3" x="44" y="15" width="10" height="39" rx="3" fill="#4e7d33"/>' +
   '<path class="cp-star" d="M52 2l2.2 4.8 5.3.6-3.9 3.6 1 5.2-4.6-2.6-4.6 2.6 1-5.2-3.9-3.6 5.3-.6z" fill="#f2c94c"/>'),
 gauge: S('<path d="M10 48a26 26 0 0 1 12-23" fill="none" stroke="#d94f6a" stroke-width="8" stroke-linecap="round"/>' +
   '<path d="M25 23a26 26 0 0 1 15-1" fill="none" stroke="#f2ab3d" stroke-width="8" stroke-linecap="round"/>' +
   '<path d="M43 24a26 26 0 0 1 11 24" fill="none" stroke="#6da34d" stroke-width="8" stroke-linecap="round"/>' +
   '<g class="cp-needle"><path d="M32 50L32 28" stroke="#33502a" stroke-width="4.5" stroke-linecap="round"/></g>' +
   '<circle cx="32" cy="50" r="5.5" fill="#33502a"/>'),
 warn: S('<path d="M32 7L59 54H5z" fill="#f7c948" stroke="#c77b12" stroke-width="4" stroke-linejoin="round"/>' +
   '<path d="M32 26v15" stroke="#7a4a08" stroke-width="6" stroke-linecap="round"/>' +
   '<circle cx="32" cy="48" r="3.6" fill="#7a4a08"/>'),
 cloud: S('<path d="M20 50a11 11 0 0 1-2-21 16 16 0 0 1 29-4 12 12 0 0 1 5 25z" fill="#b9c6d4" stroke="#8fa3b8" stroke-width="3"/>'),
 gear: S('<g class="cp-gear" fill="#8a8f85">' +
   '<rect x="27" y="6" width="10" height="13" rx="3"/><rect x="27" y="6" width="10" height="13" rx="3" transform="rotate(60 32 32)"/>' +
   '<rect x="27" y="6" width="10" height="13" rx="3" transform="rotate(120 32 32)"/>' +
   '<rect x="27" y="6" width="10" height="13" rx="3" transform="rotate(180 32 32)"/>' +
   '<rect x="27" y="6" width="10" height="13" rx="3" transform="rotate(240 32 32)"/>' +
   '<rect x="27" y="6" width="10" height="13" rx="3" transform="rotate(300 32 32)"/>' +
   '<circle cx="32" cy="32" r="17"/></g><circle cx="32" cy="32" r="8" fill="#fdf6e3"/>' +
   '<g class="cp-wrench"><path d="M14 52L40 26" stroke="#33502a" stroke-width="8" stroke-linecap="round"/>' +
   '<path d="M42 12a10 10 0 1 0 10 14L44 20z" fill="#33502a"/></g>'),
 broom: S('<path d="M40 4L30 34" stroke="#a06a42" stroke-width="6" stroke-linecap="round"/>' +
   '<path d="M30 32l-16 24q18 7 36 0L34 32z" fill="#e8c877" stroke="#c9a44a" stroke-width="3"/>' +
   '<g stroke="#c9a44a" stroke-width="3" stroke-linecap="round"><path d="M24 42l-6 13M32 44v13M40 42l6 13"/></g>'),
 plane: S('<path d="M58 6L6 30l20 8 6 20 9-14 14 8z" fill="#fff" stroke="#3e7cb1" stroke-width="3" stroke-linejoin="round"/>' +
   '<path d="M58 6L26 38l6 20 4-16z" fill="#cfe6f5"/>'),
 box: S('<path class="cp-lid" d="M8 24h48l-5-11H13z" fill="#c98d54"/>' +
   '<path d="M10 24h44l-4 32H14z" fill="#e0aa6e" stroke="#b57e42" stroke-width="3"/>' +
   '<path d="M32 24v32" stroke="#b57e42" stroke-width="4"/>'),
 boxcard: S('<rect x="14" y="12" width="36" height="42" rx="6" fill="#fff" stroke="#cfe3ba" stroke-width="3"/>' +
   '<path d="M27 25l14 8-14 8z" fill="#d94f6a"/>'),
 moon: S('<path d="M44 8a24 24 0 1 0 12 36A27 27 0 0 1 44 8z" fill="#f7e3a1" stroke="#d9b84a" stroke-width="3"/>' +
   '<path d="M50 10l1.8 4 4.2.5-3.1 2.9.8 4.1-3.7-2-3.7 2 .8-4.1L44 14.5l4.2-.5z" fill="#f2c94c"/>' +
   '<ellipse cx="30" cy="56" rx="22" ry="7" fill="#dbe7f5"/>'),
 alarm: S('<path d="M14 14a10 10 0 0 1 12-6M50 14a10 10 0 0 0-12-6" fill="none" stroke="#c77b12" stroke-width="5" stroke-linecap="round"/>' +
   '<circle cx="32" cy="36" r="21" fill="#fff" stroke="#d94f6a" stroke-width="5"/>' +
   '<path d="M32 36V24M32 36l8 5" stroke="#33502a" stroke-width="4.5" stroke-linecap="round"/>' +
   '<path d="M20 54l-4 7M44 54l4 7" stroke="#33502a" stroke-width="4.5" stroke-linecap="round"/>'),
 heart: S('<path d="M32 56S8 40 8 23a13 13 0 0 1 24-6 13 13 0 0 1 24 6c0 17-24 33-24 33z" fill="#e86a84" stroke="#c23a55" stroke-width="3"/>'),
 mic: S('<rect x="24" y="5" width="16" height="30" rx="8" fill="#3c4038"/>' +
   '<g stroke="#a8c686" stroke-width="3" stroke-linecap="round"><path d="M28 14h8M28 21h8M28 28h8"/></g>' +
   '<path d="M15 26a17 17 0 0 0 34 0" fill="none" stroke="#33502a" stroke-width="5" stroke-linecap="round"/>' +
   '<path d="M32 46v10M22 59h20" stroke="#33502a" stroke-width="5" stroke-linecap="round"/>'),
 stars: S('<g fill="#f2c94c" stroke="#d9a41f" stroke-width="2">' +
   '<path d="M24 8l3.4 7.4 8 .9-5.9 5.4 1.6 7.9L24 25.6l-7.1 4-1.6-7.9-5.9-5.4 8-.9z"/>' +
   '<path d="M72 4l2.6 5.6 6.1.7-4.5 4.1 1.2 6-5.4-3-5.4 3 1.2-6-4.5-4.1 6.1-.7z"/>' +
   '<path d="M118 12l2.8 6 6.5.8-4.8 4.4 1.3 6.4-5.8-3.2-5.8 3.2 1.3-6.4-4.8-4.4 6.5-.8z"/></g>','0 0 144 72'),
};
const PART = {
 heart: S('<path d="M32 56S8 40 8 23a13 13 0 0 1 24-6 13 13 0 0 1 24 6c0 17-24 33-24 33z" fill="#e86a84"/>'),
 star: S('<path d="M32 4l7.6 16.4L57 22.6l-12.8 11.8 3.4 17.4L32 43l-15.6 8.8 3.4-17.4L7 22.6l17.4-2.2z" fill="#f2c94c"/>'),
 note: S('<path d="M26 50V14l26-6v34" fill="none" stroke="#7a5fb5" stroke-width="6" stroke-linejoin="round"/>' +
   '<circle cx="19" cy="51" r="8" fill="#7a5fb5"/><circle cx="45" cy="43" r="8" fill="#d94f6a"/>'),
 drop: S('<path d="M32 4q16 22 16 36a16 16 0 1 1-32 0q0-14 16-36z" fill="#7fb8d9"/>'),
 spark: S('<path d="M32 2l4 24 24 6-24 6-4 24-4-24L4 32l24-6z" fill="#f2ab3d"/>'),
 dust: S('<circle cx="24" cy="38" r="15" fill="#d8cfb8" opacity=".8"/><circle cx="42" cy="30" r="11" fill="#e6ddc8" opacity=".8"/>'),
 code: S('<circle cx="32" cy="32" r="13" fill="#7cb35a"/>'),
};

/* ---------- engine: prop layer, particles, safai ---------- */
let layer = wrapEl.querySelector('.cp-layer');
if (!layer) { layer = document.createElement('div'); layer.className = 'cp-layer'; wrapEl.appendChild(layer); }
let mouthEl = chotuEl.querySelector('.mouth');
const mouthOrig = mouthEl ? mouthEl.getAttribute('d') : null;
let timers = [], intervals = [], bubbleTimer = null, playingKey = null;

function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
function prop(name, cls) {
  const d = document.createElement('div');
  d.className = 'cp-prop ' + (cls || ''); d.innerHTML = PROP[name] || '';
  layer.appendChild(d); return d;
}
function div(cls, html, style) {
  const d = document.createElement('div');
  d.className = cls; if (html) d.innerHTML = html;
  if (style) d.setAttribute('style', style);
  layer.appendChild(d); return d;
}
/* particles: WAAPI se udte hain, har type ka apna raasta */
function burst(kind, n, x, y, mode) {
  for (let i = 0; i < n; i++) {
    const p = document.createElement('span');
    p.className = 'cp-p'; p.innerHTML = PART[kind] || PART.star;
    p.style.left = x + 'px'; p.style.top = y + 'px';
    if (kind === 'code') { p.style.width = '8px'; p.style.height = '8px'; }
    layer.appendChild(p);
    const a = (i / n) * Math.PI * 2 + Math.random() * .5;
    let dx, dy, dur = 1100 + Math.random() * 500;
    if (mode === 'rain') { dx = (Math.random() - .5) * 26; dy = 74 + Math.random() * 30; dur = 780; }
    else if (mode === 'rise') { dx = (Math.random() - .5) * 84; dy = -(64 + Math.random() * 52); }
    else if (mode === 'side') { dx = (i % 2 ? 1 : -1) * (44 + Math.random() * 40); dy = -(6 + Math.random() * 26); }
    else if (mode === 'notes') { dx = (i % 2 ? 1 : -1) * (30 + Math.random() * 30); dy = -(52 + Math.random() * 44); dur = 1500; }
    else { dx = Math.cos(a) * (46 + Math.random() * 44); dy = Math.sin(a) * 40 - 42; }
    const anim = p.animate([
      { transform: 'translate(0,0) rotate(0deg) scale(.6)', opacity: 0 },
      { opacity: 1, offset: .18 },
      { transform: 'translate(' + dx + 'px,' + dy + 'px) rotate(' + (Math.random() * 160 - 80) + 'deg) scale(1.05)', opacity: 0 }
    ], { duration: dur, delay: i * 85, easing: 'cubic-bezier(.2,.7,.3,1)', fill: 'both' });
    anim.onfinish = () => p.remove();
  }
}
function cpClear() {
  timers.forEach(clearTimeout); timers = [];
  intervals.forEach(clearInterval); intervals = [];
  layer.innerHTML = ''; playingKey = null;
  chotuEl.className = '';
  if (mouthEl && mouthOrig) { mouthEl.setAttribute('d', mouthOrig); mouthEl.removeAttribute('fill'); }
  [wrapEl, chotuEl, shadowEl].forEach(el => {
    if (!el) return;
    if (el.getAnimations) el.getAnimations().forEach(a => a.cancel());
    el.style.transform = '';
  });
  wrapEl.classList.remove('sleeping');
}
function cpSay(html, ms) {
  if (!bubbleEl || !html) return;
  bubbleEl.innerHTML = html; bubbleEl.classList.add('show');
  clearTimeout(bubbleTimer);
  bubbleTimer = setTimeout(() => bubbleEl.classList.remove('show'), ms || 3400);
}

/* ---------- har animation ka setup: prop + particle + khaas harkat ---------- */
const SETUP = {
 breathe() { div('cp-prop cp-halo'); },
 eyes() {},
 namaste() { prop('sun', 'cp-sun cp-tc cp-big'); burst('spark', 6, 98, 8, 'burst'); },
 wave() { burst('spark', 5, 158, 16, 'burst'); },
 think() {
   [[128, 44, 11], [142, 30, 16], [160, 12, 23]].forEach((d, i) => {
     const el = div('cp-dot', '', 'left:' + d[0] + 'px;top:' + d[1] + 'px;width:' + d[2] + 'px;height:' + d[2] + 'px');
     el.style.animationDelay = (i * .45) + 's';
   });
 },
 idea() { prop('bulb', 'cp-bulb cp-tc'); burst('spark', 7, 98, 4, 'burst'); },
 work() { burst('code', 8, 92, 104, 'rise');
          later(() => burst('code', 8, 108, 104, 'rise'), 1350); },
 ring() {
   prop('ring', 'cp-ringwrap');
   const pct = div('cp-pct', '0%');
   let v = 0;
   intervals.push(setInterval(() => {
     v = Math.min(100, v + 4); pct.textContent = v + '%';
     if (v >= 100) { intervals.forEach(clearInterval); intervals = []; }
   }, 108));
 },
 sync() { prop('sync', 'cp-syncarrows'); },
 scan() { prop('lens', 'cp-lens'); },
 check() { prop('clip', 'cp-clip cp-r cp-big'); later(() => burst('star', 5, 168, 58, 'burst'), 2050); },
 bell() { prop('bell', 'cp-bellprop cp-tr'); div('cp-badge', '!'); burst('spark', 5, 160, 20, 'burst'); },
 stamp() { prop('seal', 'cp-seal cp-bc'); prop('stamp', 'cp-stampprop cp-c cp-big'); div('cp-prop cp-shock'); },
 lock() { prop('lock', 'cp-lockprop cp-c cp-big'); },
 cal() { prop('cal', 'cp-calprop cp-l cp-big'); },
 play() { prop('screen', 'cp-screen cp-bc cp-big'); },
 music() { prop('phones', 'cp-phones');
           burst('note', 6, 52, 44, 'notes'); later(() => burst('note', 6, 140, 44, 'notes'), 900); },
 cam() { prop('polaroid', 'cp-polaroid cp-br cp-small'); prop('cam', 'cp-camprop cp-c cp-big'); div('cp-prop cp-flash'); },
 chart() { prop('chart', 'cp-chartprop cp-r cp-big'); },
 gauge() { prop('gauge', 'cp-gaugeprop cp-tc cp-big'); },
 warn() { prop('warn', 'cp-warnprop cp-tr cp-big'); },
 fail() { prop('cloud', 'cp-cloud cp-tc cp-big');
          burst('drop', 7, 82, 26, 'rain'); later(() => burst('drop', 7, 112, 26, 'rain'), 850); },
 fix() { prop('gear', 'cp-gearprop cp-r cp-big');
         later(() => burst('spark', 6, 166, 74, 'burst'), 520);
         later(() => burst('spark', 6, 166, 74, 'burst'), 1600); },
 sweep() { prop('broom', 'cp-broom cp-br cp-big');
           later(() => burst('dust', 6, 140, 140, 'side'), 420);
           later(() => burst('dust', 6, 120, 140, 'side'), 1500); },
 plane() { prop('plane', 'cp-planeprop cp-tr'); },
 box() { prop('box', 'cp-boxprop cp-bc cp-big'); prop('boxcard', 'cp-boxcard cp-bc'); },
 sleep() {
   wrapEl.classList.add('sleeping');
   prop('moon', 'cp-moon cp-tl cp-big');
   [['Z', 15, 0], ['Z', 21, 700], ['Z', 29, 1400]].forEach(z => {
     const el = div('cp-zzz', z[0], 'left:150px;top:36px;font-size:' + z[1] + 'px');
     el.style.animationDelay = z[2] + 'ms';
   });
 },
 wake() { prop('alarm', 'cp-alarm cp-tl'); prop('sun', 'cp-sun cp-tr cp-small'); },
 heart() { prop('heart', 'cp-bigheart cp-c cp-big');
           later(() => burst('heart', 9, 98, 78, 'rise'), 1350); },
 dance() { div('cp-prop cp-tiles', '<i></i><i></i><i></i><i></i>');
           burst('star', 7, 98, 30, 'burst'); later(() => burst('star', 7, 98, 30, 'burst'), 1500); },
 listen() {
   prop('mic', 'cp-mic cp-l');
   [0, 1, 2].forEach(i => {
     const s = 34 + i * 22;
     const el = div('cp-soundarc', '', 'left:' + (58 - i * 4) + 'px;top:' + (62 - i * 11) +
       'px;width:' + s + 'px;height:' + s + 'px');
     el.style.animationDelay = (i * .32) + 's';
   });
 },
 dizzy() { prop('stars', 'cp-stars'); },
 fall() {
   wrapEl.animate([
     { transform: 'translateY(-168px)', offset: 0 },
     { transform: 'translateY(-168px)', offset: .16, easing: 'cubic-bezier(.55,0,.85,1)' },
     { transform: 'translateY(0)', offset: .58 },
     { transform: 'translateY(-15px)', offset: .76, easing: 'cubic-bezier(.3,.7,.4,1)' },
     { transform: 'translateY(0)', offset: .88 },
     { transform: 'translateY(0)', offset: 1 }
   ], { duration: DUR.fall, fill: 'both' });
   if (shadowEl) shadowEl.animate([
     { transform: 'translateX(-50%) scale(.42)', opacity: .35, offset: 0 },
     { transform: 'translateX(-50%) scale(.42)', opacity: .35, offset: .16 },
     { transform: 'translateX(-50%) scale(1.12)', opacity: 1, offset: .6 },
     { transform: 'translateX(-50%) scale(1)', opacity: 1, offset: 1 }
   ], { duration: DUR.fall, fill: 'both' });
   later(() => burst('dust', 8, 98, 146, 'side'), DUR.fall * .58);
 },
 walk() {
   const dist = Math.min(150, Math.max(70, window.innerWidth * .16));
   div('cp-prop cp-ground', '<i></i>');
   wrapEl.animate([
     { transform: 'translateX(0)', offset: 0 },
     { transform: 'translateX(' + (-dist) + 'px)', offset: .44 },
     { transform: 'translateX(' + (-dist) + 'px)', offset: .56 },
     { transform: 'translateX(0)', offset: 1 }
   ], { duration: DUR.walk, easing: 'ease-in-out', fill: 'both' });
   chotuEl.animate([
     { transform: 'scaleX(1)', offset: 0 }, { transform: 'scaleX(1)', offset: .44 },
     { transform: 'scaleX(-1)', offset: .52 }, { transform: 'scaleX(-1)', offset: .92 },
     { transform: 'scaleX(1)', offset: 1 }
   ], { duration: DUR.walk, fill: 'both' });
 },
};

/* ---------- player ---------- */
function playAnim(i) {
  const a = ANIMS[i]; if (!a) return 0;
  mouthEl = chotuEl.querySelector('.mouth'); /* roop badalne par taaza */
  const name = a[0], when = a[1], key = a[2], msg = a[3];
  cpClear(); playingKey = key;
  chotuEl.className = 'cp-' + key;
  if (mouthEl) {
    const m = MOUTH_OF[key] || 'smile';
    mouthEl.setAttribute('d', MOUTH[m]);
    if (m === 'grin' || m === 'yawn') mouthEl.setAttribute('fill', '#7a3b2e');
    else mouthEl.removeAttribute('fill');
  }
  if (SETUP[key]) SETUP[key]();
  const dur = DUR[key] || 2600;
  cpSay(msg + ' <b>(' + (i + 1) + '/34 ' + name + ')</b>', dur + 700);
  if (typeof toast === 'function') toast('Animation ' + (i + 1) + '/34: ' + name + ' — ' + when);
  later(cpClear, dur + 250);
  return dur;
}
function playAnimByKey(key) {
  const i = ANIMS.findIndex(a => a[2] === key);
  return i < 0 ? 0 : playAnim(i);
}

/* saari 34 ek-ek karke — har ek ko uska poora samay milta hai */
let allOn = false, allIdx = 0;
function playAllAnims(btn) {
  if (allOn) { allOn = false; cpClear(); if (btn) btn.textContent = 'Saari 34 ek-ek karke chalao'; return; }
  allOn = true; allIdx = 0;
  if (btn) btn.textContent = 'Roko';
  (function step() {
    if (!allOn) return;
    if (allIdx >= ANIMS.length) {
      allOn = false; if (btn) btn.textContent = 'Saari 34 ek-ek karke chalao';
      cpSay('<b>Saari 34 animation ho gayi bhai!</b> Har ek alag thi na?', 4200);
      return;
    }
    const dur = playAnim(allIdx++);
    timers.push(setTimeout(step, dur + 450));
  })();
}

/* chips dobara banao (farq title mein) + all-button jodo — agar page par hain */
const chipsEl = document.querySelector('#anim-chips');
if (chipsEl) {
  chipsEl.innerHTML = ANIMS.map((a, i) =>
    '<button class="chip" title="' + a[0] + ' — ' + a[4] + '" data-act="playAnim(' + i + ')">' +
    (i + 1) + '. ' + a[0] + '<small>' + a[1] + ' · dabao, Chotu par chalegi</small></button>'
  ).join('');
}
const allBtn = document.querySelector('#chotu-all-btn');
if (allBtn) allBtn.onclick = () => playAllAnims(allBtn);

window.ANIMS = ANIMS;
window.playAnim = playAnim;
window.playAnimByKey = playAnimByKey;
window.playAllAnims = playAllAnims;
window.CP_ANIM_KEYS = ANIMS.map(a => a[2]);
})();
function cleanImageRouteProof(v){
 if(!v||typeof v!=="object"||Array.isArray(v))return null;
 const hex=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
 const pos=x=>Number.isSafeInteger(x)&&x>0;
 if(v.version!==1||v.verified!==true||v.source!=="generated"||
  !["cloudflare","agnes","pixabay"].includes(v.route)||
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
function safeMediaUrl(u){ if(typeof u!=="string") return "";
 const v=u.trim();
 if(/[\s\u0000-\u001f"'<>\\]/.test(v)) return "";
 return (/^https:\/\//i.test(v)||/^blob:/i.test(v)||/^\/(?!\/)/.test(v)||/^[\w.-]+\/[\w./-]*$/.test(v))?v:""; }
function postMedia(p){ if(!p) return {};
 /* Post par media_url na aaya ho par jude job par ho (sync aadha) toh
    player wahi chalaye — Approval khaali dikhana jhooth hoga.
    Gehri jaanch 17 Dec: song_outputs ke long/teaser/mp3 bhi media
    hain — MP3-only preview pehle hasMedia mein dikhta hi nahi tha. */
 const jobs=(typeof liveDb!=="undefined"&&Array.isArray(liveDb.generation_jobs))
  ?liveDb.generation_jobs.filter(j=>j.post_id===p.id):[];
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
/* Human video preview sirf is session ka blob hai — liveDb/sync mein kabhi
   nahi jayega (dusre device par mara hua link jhooth hoga), aur
   approval fingerprint mein bhi nahi (blob har session badalta hai,
   SHA hi asal pehchan hai). */
const _humanPreview=new Map();
const humanPreviewUrl=p=>_humanPreview.get(p&&p.id)||"";
const isHumanPost=p=>!!p&&(p.human_presence===true||p.source_type==="human_upload");
function hasMedia(p){ if(humanPreviewUrl(p)) return true;
 const m=postMedia(p); return !!(m.video||m.audio||m.thumb||m.generic); }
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
 const jobs=Array.isArray(liveDb.generation_jobs)?liveDb.generation_jobs:[];
 const mine=jobs.filter(j=>j.post_id===post.id&&(!kind||j.generation_kind===kind));
 return mine[mine.length-1]||null; }
/* Player asal mein chala ho tabhi approval par player_checked strict
   true likhega (batch16) — fingerprint se bandha, media badla toh
   purana play saboot nahi chalega. Sirf is session ka play gina
   jata hai; bina chalaye approve = player_checked false. */
const _playerPlayed=new Map();
function playerCheckedFor(p,fp){ return !!p&&!!fp&&_playerPlayed.get(p.id)===fp; }
function songPackageReady(p){
 const so=p&&p.song_outputs; if(!so||typeof so!=="object") return true;
 const L=so.long,T=so.teaser,M=so.mp3;
 if(!L&&!T) return true;
 return !!(L&&T&&M&&safeMediaUrl(L.media_url)&&safeMediaUrl(T.media_url)
  &&safeMediaUrl(M.media_url)
  &&L.sha256&&T.sha256&&M.sha256&&L.sha256!==T.sha256&&p.rights!=="red"); }
function postDestinations(p){ const ds=Array.isArray(p.destinations)?p.destinations.filter(d=>["youtube","instagram"].includes(d)):[];
 const out=[...new Set(ds)]; if(out.length)return out;
 if(p.platform==="both") return ["youtube","instagram"];
 return ["youtube","instagram"].includes(p.platform)?[p.platform]:[]; }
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
 const reg=Array.isArray(liveDb.assetRegistry)?liveDb.assetRegistry:[];
 const jobs=(typeof liveDb!=="undefined"&&Array.isArray(liveDb.generation_jobs))
  ?liveDb.generation_jobs.filter(j=>j.post_id===p.id):[];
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
 p.approved_at=new Date().toISOString();
 /* 26 Dec quality learning: Final OK feedback record */
 p.owner_feedback={decision:"approve",reason:"Final OK",at:p.approved_at};
 p.posting_status="pending_backend"; return true; }

/* ============================================================
   LIVE LAYER (25 Dec raat) — dikhai upar wali v7 preview hi hai,
   ye hissa sirf peeche ka asal data jodta hai:
   login/refresh, app_state se asal posts, Final OK ka asal
   fingerprint-bound write-back (CAS), Dobara = asal regen queue,
   Banao = asal generation queue. Posting band, taale waisi hi.
   Approval chain (sha256/fingerprint/markApproved) purane app se
   shabd-ba-shabd hai taaki backend gate se mel khaye.
   ============================================================ */
let liveDb=null;               /* asal app_state data */
let liveUid="", liveUpdatedAt="";
const CHMAP={snap:"snap",ramtech:"ram",editing:"frame",frame:"frame",ram:"ram"};
const CHREV={snap:"snap",ram:"ramtech",frame:"editing"};

/* --- data-act delegation (preview ke onclick ka CSP-safe roop) --- */
document.addEventListener("click",e=>{
  const el=e.target&&e.target.closest?e.target.closest("[data-act]"):null;
  if(!el)return;
  const act=el.getAttribute("data-act")||"";
  for(const part of act.split(";")){
    const s=part.trim(); if(!s)continue;
    let m;
    if(m=s.match(/^approve\((\d+),this\)$/))approve(+m[1],el);
    else if(m=s.match(/^regenItem\((\d+),(this|null)\)$/))regenItem(+m[1],m[2]==="this"?el:null);
    else if(m=s.match(/^previewItem\((\d+)\)$/))previewItem(+m[1]);
    else if(m=s.match(/^playAnim\((\d+)\)$/))playAnim(+m[1]);
    else if(m=s.match(/^pickComp\(this,(\d+)\)$/))pickComp(el,+m[1]);
    else if(m=s.match(/^pickDayDate\('([^']+)'\)$/))pickDayDate(m[1]);
    else if(m=s.match(/^openChannel\('(\w+)'\)$/))openChannel(m[1]);
    else if(m=s.match(/^pickGenChan\('(\w+)'\)$/))pickGenChan(m[1]);
    else if(m=s.match(/^go\('(\w+)'\)$/))go(m[1]);
    else if(s==="closeModal()")closeModal();
    else if(s==="fetchLive(true)")fetchLive(true);
  }
});
/* --- dynamic inline style ke var (data-dvN) lagao --- */
function applyDv(root){
  const els=root.querySelectorAll?root.querySelectorAll("[data-dv1],[data-dv2]"):[];
  els.forEach(el=>{for(const k of["dv1","dv2"]){
    const v=el.dataset[k]; if(v!=null)el.style.setProperty("--"+k,v);}});
  if(root.dataset&&(root.dataset.dv1!=null||root.dataset.dv2!=null))
    for(const k of["dv1","dv2"]){const v=root.dataset[k];
      if(v!=null)root.style.setProperty("--"+k,v);}
}
applyDv(document);
new MutationObserver(ms=>{for(const m of ms)
  m.addedNodes.forEach(n=>{if(n.nodeType===1)applyDv(n);});})
  .observe(document.documentElement,{childList:true,subtree:true});

/* --- auth: wahi mgmtAuth shape jo purana app likhta tha --- */
function readAuth(){try{const p=JSON.parse(localStorage.getItem("mgmtAuth")||"null");
  if(!p||typeof p!=="object"||Array.isArray(p))return null;
  const s=v=>typeof v==="string"&&v.trim()?v:"";
  return{access_token:s(p.access_token),refresh_token:s(p.refresh_token),
    expiresAt:typeof p.expiresAt==="number"?p.expiresAt:0,
    email:s(p.email),user_id:s(p.user_id)};}catch(e){return null}}
function jwtSubLive(tok){try{const part=String(tok||"").split(".")[1]||"";
  const b64=part.replace(/-/g,"+").replace(/_/g,"/");
  const p=JSON.parse(atob(b64+"=".repeat((4-b64.length%4)%4)));
  return p&&typeof p.sub==="string"?p.sub.trim():"";}catch(e){return""}}
function saveAuthLive(d,email){const old=readAuth()||{};
  const expAt=Number(d.expires_at)?Number(d.expires_at)*1000
    :Date.now()+((Number(d.expires_in)||3600)*1000);
  try{localStorage.setItem("mgmtAuth",JSON.stringify({
    access_token:d.access_token||"",refresh_token:d.refresh_token||old.refresh_token||"",
    expiresAt:expAt,email:email||(d.user&&d.user.email)||old.email||"",
    user_id:(d.user&&d.user.id)||old.user_id||jwtSubLive(d.access_token)||""}));}catch(e){}}
let refreshPromiseLive=null;
function refreshAuthLive(force){
  if(refreshPromiseLive)return refreshPromiseLive;
  refreshPromiseLive=(async()=>{const a=readAuth();
    if(!a||!a.refresh_token)return null;
    if(!force&&a.expiresAt&&a.expiresAt>Date.now()+60000)return a.access_token;
    try{const r=await fetchT(CLOUD.url+"/auth/v1/token?grant_type=refresh_token",
      {method:"POST",headers:{apikey:CLOUD.anon,"Content-Type":"application/json"},
       body:JSON.stringify({refresh_token:a.refresh_token})});
      if(!r.ok){if(r.status===400||r.status===401){
        const cur=readAuth();
        if(cur&&cur.refresh_token===a.refresh_token)
          try{localStorage.removeItem("mgmtAuth");}catch(e){}}
        return null;}
      const d=await r.json().catch(()=>({}));
      if(!d.access_token)return null;
      saveAuthLive(d,a.email);return d.access_token;
    }catch(e){return null;}
  })().finally(()=>{refreshPromiseLive=null;});
  return refreshPromiseLive;
}
async function ensureTokenLive(force){const a=readAuth();
  if(!a||!a.access_token)return null;
  if(!force&&a.expiresAt&&a.expiresAt>Date.now()+60000)return a.access_token;
  return refreshAuthLive(force);
}

/* --- login overlay (sirf login na ho tab; design preview wali) --- */
function showLogin(){
  let ov=$("#login-ov");
  if(!ov){ov=document.createElement("div");ov.id="login-ov";
    ov.innerHTML='<div class="card login-card"><h2>Channel Manager</h2>'
      +'<p>Asal data ke liye Cloud login karo bhai. Posting band hai, kuch post nahi hoga.</p>'
      +'<label>Email<input id="login-email" type="email" autocomplete="username"></label>'
      +'<label>Password<input id="login-pass" type="password" autocomplete="current-password"></label>'
      +'<button class="btn btn-green" id="login-btn">Login karo</button>'
      +'<button class="btn btn-ghost" id="login-skip">Abhi sirf design dekho</button>'
      +'<p id="login-err"></p></div>';
    document.body.appendChild(ov);
    $("#login-skip").onclick=()=>{ov.classList.remove("on");};
    $("#login-btn").onclick=async()=>{
      const email=$("#login-email").value.trim(),pass=$("#login-pass").value;
      const err=$("#login-err");err.textContent="";
      if(!email||!pass){err.textContent="Email aur password dono bharo bhai.";return;}
      $("#login-btn").disabled=true;$("#login-btn").textContent="Login ho raha hai…";
      try{const r=await fetchT(CLOUD.url+"/auth/v1/token?grant_type=password",
        {method:"POST",headers:{apikey:CLOUD.anon,"Content-Type":"application/json"},
         body:JSON.stringify({email,password:pass})});
        const d=await r.json().catch(()=>({}));
        if(!r.ok||!d.access_token)throw new Error(d.error_description||d.msg||("HTTP "+r.status));
        saveAuthLive(d,email);ov.classList.remove("on");
        toast("Login ho gaya bhai");fetchLive(true);
      }catch(e){err.textContent="Login nahi hua: "+e.message;}
      $("#login-btn").disabled=false;$("#login-btn").textContent="Login karo";};
  }
  ov.classList.add("on");
}

/* --- asal posts -> preview item --- */
function extractItems(data){
  if(!data||typeof data!=="object")return[];
  const toItem=p=>{const ch=CHMAP[String(p.channel||"").toLowerCase()]||"snap";
    const media=postMedia(p);
    const dur=p.duration_sec?Math.floor(p.duration_sec/60)+":"+String(Math.round(p.duration_sec%60)).padStart(2,"0"):"—";
    const so=p.song_outputs&&typeof p.song_outputs==="object"?p.song_outputs:null;
    const songPkg=!!(so&&(so.long||so.teaser||so.mp3));
    return{ch,kind:p.generation_kind||p.format||p.kind||"Reel",
      title:String(p.title||p.caption||p.topic||"Bina title"),dur,
      status:p.preview_only===true?"preview":"ready",grad:gradFor(ch),
      src:"live",media:media.video||media.audio||media.thumb||media.generic||null,
      mediaKind:media.video?"video":media.audio?"audio":media.thumb?"img":null,
      thumb:media.thumb||null,songPkg,songOutputs:so,
      id:p.id||null,post:p};};
  const postList=Array.isArray(data.posts)?data.posts:[];
  const readyPosts=postList.filter(p=>p&&(p.status==="READY"||(p.preview_only===true&&hasMedia(p))));
  const seen=new Set(readyPosts.map(p=>String(p.id||"")).filter(Boolean));
  const jobList=Array.isArray(data.generation_jobs)?data.generation_jobs:[];
  const readyJobs=jobList.filter(j=>{
    if(!j||typeof j!=="object")return false;
    const jid=String(j.post_id||j.id||"");
    if(jid&&seen.has(jid))return false;
    const st=String(j.generation_status||"").toLowerCase();
    const lc=String(j.generation_lifecycle||"").toLowerCase();
    const isReady=(st==="done"&&(j.package_ready===true||!!j.approval_pending))||lc==="ready";
    const isPrev=(j.preview_only===true&&hasMedia(j));
    return (isReady||isPrev)&&hasMedia(j);
  });
  return readyPosts.concat(readyJobs).map(toItem);
}

/* --- CAS write: updated_at token filter, andha overwrite kabhi nahi --- */
async function casWrite(){
  const token=await ensureTokenLive(false);
  if(!token||!liveUid)return{ok:false,why:"login"};
  const next=new Date(Math.max(Date.now(),(Date.parse(liveUpdatedAt)||0)+1)).toISOString();
  liveDb.updatedAt=next;
  const r=await fetchT(CLOUD.url+"/rest/v1/app_state?id=eq."+encodeURIComponent(liveUid)
    +"&updated_at=eq."+encodeURIComponent(liveUpdatedAt)+"&select=updated_at",
    {method:"PATCH",headers:{apikey:CLOUD.anon,Authorization:"Bearer "+token,
      "Content-Type":"application/json",Prefer:"return=representation"},
     body:JSON.stringify({data:liveDb,updated_at:next})});
  if(r.status===401){const t2=await ensureTokenLive(true);
    if(t2)return casWriteRetry(t2,next);}
  if(!r.ok)return{ok:false,why:"HTTP "+r.status};
  const rows=await r.json().catch(()=>null);
  if(!Array.isArray(rows)||!rows.length)return{ok:false,why:"takraav"};
  liveUpdatedAt=rows[0].updated_at||next;
  try{localStorage.setItem("mgmtAppV1",JSON.stringify(liveDb));}catch(e){}
  return{ok:true};
}
async function casWriteRetry(token,next){
  const r=await fetchT(CLOUD.url+"/rest/v1/app_state?id=eq."+encodeURIComponent(liveUid)
    +"&updated_at=eq."+encodeURIComponent(liveUpdatedAt)+"&select=updated_at",
    {method:"PATCH",headers:{apikey:CLOUD.anon,Authorization:"Bearer "+token,
      "Content-Type":"application/json",Prefer:"return=representation"},
     body:JSON.stringify({data:liveDb,updated_at:next})});
  if(!r.ok)return{ok:false,why:"HTTP "+r.status};
  const rows=await r.json().catch(()=>null);
  if(!Array.isArray(rows)||!rows.length)return{ok:false,why:"takraav"};
  liveUpdatedAt=rows[0].updated_at||next;
  try{localStorage.setItem("mgmtAppV1",JSON.stringify(liveDb));}catch(e){}
  return{ok:true};
}

/* --- fetchLive: asal data, refresh ke saath --- */
async function fetchLive(manual){
  setSource(dataSource,"Live data parkh raha hoon…");
  const token=await ensureTokenLive(false);
  const a=readAuth();
  const uid=a&&(a.user_id||jwtSubLive(a.access_token));
  if(!token||!uid){
    setSource(items.some(i=>i.src==="preview")?"preview":"login",
      "Asal data ke liye Cloud login karo — jhootha fixed data nahi dikh raha.");
    renderAppr();showLogin();
    return false;
  }
  liveUid=uid;
  try{
    /* Egress jad-fix (1 Jan): state 4MB tak ka hai; pehle sirf
       updated_at (100 byte) parkho - wahi ho toh poora data dobara
       download NAHI. Manual sync par bhi yahi: updated_at wahi =
       data wahi, jhootha refresh nahi. */
    if(liveDb&&liveUpdatedAt){
      const cr=await fetchT(CLOUD.url+"/rest/v1/app_state?id=eq."+encodeURIComponent(uid)
        +"&select=updated_at",
        {headers:{apikey:CLOUD.anon,Authorization:"Bearer "+token}});
      if(cr.ok){
        const crows=await cr.json().catch(()=>null);
        if(crows&&crows[0]&&crows[0].updated_at===liveUpdatedAt){
          const live0=extractItems(liveDb);
          items=live0.concat(items.filter(i=>i.src==="preview"));
          setSource("live","Live data wahi hai (badla nahi) - "+live0.length+" approval-ready item.");
          renderAppr();renderWeek();
          if(manual)chotuSay("happy","<b>Data wahi hai bhai</b>, kuch badla nahi - dobara download nahi kiya.");
          return true;
        }
      }
    }
    let r=await fetchT(CLOUD.url+"/rest/v1/app_state?id=eq."+encodeURIComponent(uid)
      +"&select=data,updated_at",
      {headers:{apikey:CLOUD.anon,Authorization:"Bearer "+token}});
    if(r.status===401){const t2=await ensureTokenLive(true);
      if(t2)r=await fetchT(CLOUD.url+"/rest/v1/app_state?id=eq."+encodeURIComponent(uid)
        +"&select=data,updated_at",
        {headers:{apikey:CLOUD.anon,Authorization:"Bearer "+t2}});}
    if(!r.ok)throw new Error("HTTP "+r.status);
    const rows=await r.json();
    if(!rows||!rows[0])throw new Error("cloud row nahi mili");
    liveDb=rows[0].data;liveUpdatedAt=rows[0].updated_at||"";
    const live=extractItems(liveDb);
    const previewItems=items.filter(i=>i.src==="preview");
    items=live.concat(previewItems);
    setSource("live","Live data mil gaya — "+live.length+" approval-ready item asal system se aaye hain.");
    renderAppr();renderWeek();if(typeof renderFinalOkBtn==="function")renderFinalOkBtn();
    if(manual)chotuSay("happy","<b>Live data mil gaya bhai!</b> "+live.length+" item asal hain.");
    return true;
  }catch(e){
    setSource("offline","Live data nahi mila ("+e.message+") — jhootha data nahi dikh raha. Net/login parkh kar sync karo.");
    renderAppr();
    if(manual)chotuAsk("Live data nahi mila bhai ("+esc(e.message)+"). Dobara parkhun?",
      [["Dobara parkho",()=>fetchLive(true)],["Generation kholo",()=>go("generation")],
       ["Baad mein",()=>chotuSay("happy","Theek hai bhai.")]]);
    return false;
  }
}
window.fetchLive=fetchLive;

/* --- Final OK: asal fingerprint-bound approval + CAS write --- */
async function approve(i,btn){
  const it=items[i];if(!it)return;
  if(it.src!=="live"||!it.post){ /* preview item: sirf flow-parkh */
    confetti(btn);items.splice(i,1);renderAppr();
    toast("Preview item ka Final OK — asal item live data se aayega");
    chotuSay("happy","<b>Preview flow pakka hai bhai.</b> Asal item par Final OK asal mein likha jayega.");
    return;
  }
  const p=it.post;
  if(p.preview_only===true){toast("Preview review hai — jaanch baaki, approve band hai");return;}
  if(p.rights==="red"){toast("Rights red hai, post band hai");return;}
  if(!markApproved(p)){
    toast("Approval band — media ka exact SHA/proof nahi hai. Bina dekhe approve nahi hoga.");
    chotuSay("thinking","Bhai, is item ka <b>media proof adhoora</b> hai, isliye Final OK band hai. Pehle Dekho se chalakar parkho.");
    return;
  }
  if(btn)btn.disabled=true;
  const w=await casWrite();
  if(!w.ok){
    toast("Final OK cloud par nahi likha gaya ("+w.why+") — dobara sync karke parkho");
    await fetchLive(false);return;
  }
  confetti(btn);items.splice(i,1);renderAppr();
  toast("Final OK asal mein likh gaya — posting tumhare kehne par hi hogi");
  if(items.length)chotuAsk("<b>Final OK mil gaya!</b> "+items.length+" item aur baaki hain, agla dekho ge?",
    [["Haan, agla dikhao",()=>go("approval")],["Calendar dekho",()=>go("calendar")],
     ["Baad mein",()=>chotuSay("happy","Theek hai bhai, main nazar rakhta hoon.")]]);
  else chotuSay("happy","<b>Sab approval ho gaya!</b> Posting tumhare kehne par hi hogi.");
}

/* --- Dobara: asal regen queue --- */
async function regenItem(i,btn){
  const it=items[i];if(!it)return;
  if(it.src!=="live"||!it.post){
    chotuSay("working","Dobara bana raha hoon bhai, <b>purana post nahi hoga.</b>");
    setTimeout(()=>{if(!items.includes(it))return;
      it.title=it.title.replace(/ — naya version$/,"")+" — naya version";renderAppr();
      chotuSay("happy","<b>Naya version ready!</b> Approval mein dekho.");},2600);
    return;
  }
  const p=it.post;
  const kind=p.generation_kind||"reel";
  const now=new Date().toISOString();
  /* 26 Dec quality learning: Dobara = owner reject feedback (purana
     format/topic learning loop tak, taaki agli generation badle) */
  const rejectFb={decision:"reject",reason:"Dobara button — purana pasand nahi aaya",at:now,
    previous_title:String(p.title||""),previous_topic:String(p.topic||p.title||""),
    previous_format:String(p.format||p.format_label||p.generation_kind||kind),
    previous_kind:String(kind)};
  liveDb.generation_jobs=Array.isArray(liveDb.generation_jobs)?liveDb.generation_jobs:[];
  liveDb.generation_jobs.push({id:"job-"+Date.now().toString(36)+Math.random().toString(36).slice(2,8),
    post_id:p.id,channel:p.channel,title:p.title,script:p.script||"",
    owner_feedback:rejectFb,
    description:p.description||"",caption:p.caption||"",
    generation_kind:kind,status:"queued",generation_status:"queued",
    generation_lifecycle:"queued",requested_at:now,started_at:"",finished_at:"",
    source:"Dobara button (naya frontend)",lyrics:"",lines:[],
    reel_kind:kind==="song"||kind==="song_reel"?"song":"",
    thumbnail_title:p.title,image_prompt:p.script||p.title,topic:p.topic||p.title,
    media_url:"",video_url:"",audio_url:"",thumbnail_url:"",
    generation_error:"",generation_artifact:"",generated_at:""});
  p.generation_status="queued";p.generation_lifecycle="queued";
  p.owner_feedback=rejectFb;p.rejected_at=now;
  p.generation_kind=kind;p.requested_at=now;p.generation_error="";
  if(["IDEA","SCRIPT","READY"].includes(p.status))p.status="MAKING";
  const w=await casWrite();
  if(!w.ok){toast("Dobara queue cloud par nahi gaya ("+w.why+")");await fetchLive(false);return;}
  items.splice(i,1);renderAppr();
  chotuSay("working","Dobara queue mein gaya bhai, <b>purana post nahi hoga.</b> Asal media agle run se banega.");
  toast("Dobara generation queue mein gaya — asal media run se banega");
}

/* --- Dekho: asal media chalega --- */
function previewItem(i){
  const it=items[i];if(!it)return;const c=CH[it.ch];
  const so=it.songOutputs||(it.post&&it.post.song_outputs)||null;
  const longUrl=so&&so.long?safeMediaUrl(so.long.media_url):"";
  const teaserUrl=so&&so.teaser?safeMediaUrl(so.teaser.media_url):"";
  const mp3Url=so&&so.mp3?safeMediaUrl(so.mp3.media_url):"";
  const pkgTabs=(longUrl||teaserUrl||mp3Url)
    ?'<div class="pkg-tabs">'
    +(longUrl?'<button class="btn btn-white btn-sm" data-song-src="'+esc(longUrl)+'" data-song-kind="video">YouTube 16:9</button>':'')
    +(teaserUrl?'<button class="btn btn-white btn-sm" data-song-src="'+esc(teaserUrl)+'" data-song-kind="video">IG Teaser 9:16</button>':'')
    +(mp3Url?'<button class="btn btn-white btn-sm" data-song-src="'+esc(mp3Url)+'" data-song-kind="audio">MP3 Audio</button>':'')
    +'</div>':"";
  const capText=it.post?(it.post.caption||it.post.description||""):"";
  const tagsList=it.post&&Array.isArray(it.post.tags)?it.post.tags.slice(0,8).map(t=>"#"+String(t).replace(/\s+/g,"")).join(" "):"";
  const capBox=(capText||tagsList)
    ?'<div class="cap-box">'
    +(capText?'<div>'+esc(capText)+'</div>':"")
    +(tagsList?'<div class="cap-tags">'+esc(tagsList)+'</div>':"")
    +'</div>':"";
  const player=it.media&&it.mediaKind==="video"
    ?'<video controls playsinline autoplay src="'+esc(it.media)+'" data-ix="player"></video>'
    :it.media&&it.mediaKind==="audio"
    ?'<div class="player" data-dv1="'+esc(it.grad)+'"><audio controls autoplay src="'+esc(it.media)+'"></audio><div class="cap">'+esc(it.title)+'</div></div>'
    :it.media&&it.mediaKind==="img"
    ?'<img src="'+esc(it.media)+'" alt="" data-ix="player">'
    :'<div class="player" data-dv1="'+esc(it.grad)+'"><span class="play" id="modal-play"><svg class="ic" viewBox="0 0 24 24"><path d="M8 5.5v13l11-6.5z"/></svg></span><div class="cap">'+esc(it.title)+'</div><div class="prog" id="modal-prog"></div></div>';
  openModal('<div id="modal-media-wrap">'+player+'</div>'+pkgTabs
    +'<div data-ix="modalbody"><h2>'+esc(it.title)+'</h2>'
    +'<p data-ix="modalsub">'+c.name+" · "+esc(it.kind)+" · "+esc(it.dur)
    +(it.src==="live"?" · asal media (cloud par uploaded).":" · preview item hai.")
    +'</p>'+capBox+'<div data-ix="modalacts">'
    +'<button class="btn btn-green" data-ix="modalbtn1" data-act="closeModal();go(\'approval\')">Approval mein final OK do</button>'
    +'<button class="btn btn-white" data-ix="modalbtn" data-act="closeModal();regenItem('+i+',null)">Dobara banao</button>'
    +'<button class="btn btn-ghost" data-ix="modalbtn" data-act="closeModal()">Band karo</button>'
    +"</div></div>");
  applyDv(modalCard);
  const bindPlay=()=>{const v=modalCard.querySelector("video,audio,img");
    if(v&&it.post){const mark=()=>{const fp=approvalFingerprint(it.post);
        if(fp)_playerPlayed.set(it.post.id,fp);};
      v.addEventListener("play",mark);v.addEventListener("load",mark);}};
  bindPlay();
  modalCard.querySelectorAll("[data-song-src]").forEach(btn=>{
    btn.onclick=()=>{const wrap=$("#modal-media-wrap");if(!wrap)return;
      const src=btn.getAttribute("data-song-src"),sk=btn.getAttribute("data-song-kind");
      wrap.innerHTML=sk==="audio"
        ?'<div class="player" data-dv1="'+esc(it.grad)+'"><audio controls autoplay src="'+esc(src)+'"></audio><div class="cap">'+esc(it.title)+'</div></div>'
        :'<video controls playsinline autoplay src="'+esc(src)+'" data-ix="player"></video>';
      applyDv(wrap);bindPlay();};
  });
  const mp=$("#modal-play");
  if(mp)mp.onclick=()=>{const pr=$("#modal-prog");
    if(pr){pr.style.transition="none";pr.style.width="0";
      requestAnimationFrame(()=>{pr.style.transition="width 4s linear";pr.style.width="100%";});}
    toast("Preview chal raha hai");};
}

/* --- Banao: asal generation queue (preview steps waisi hi) --- */
const _genBtn=$("#gen-btn");
if(_genBtn)_genBtn.onclick=async()=>{
  const topic=$("#gen-topic").value.trim()||"Aaj ki relatable bakchodi";
  const style=$("#gen-style").value;
  const steps=["Script likh raha hai","Photo ban rahi hai (free route)",
    "Reel/gaana ban raha hai","Caption aur quality jaanch","Approval mein bhejna"];
  const box=$("#gen-steps");
  box.innerHTML=steps.map((t,i)=>'<div class="step" id="gs-'+i+'"><span class="dot2">'+(i+1)+"</span>"+t+"</div>").join("");
  _genBtn.disabled=true;_genBtn.textContent="Ban raha hai…";
  const a=readAuth();
  if(!a||!a.access_token||!liveDb){
    chotuSay("thinking","Bhai, asal generation ke liye <b>login</b> chahiye. Login karo, phir queue asal mein jayega.",6000);
    showLogin();_genBtn.disabled=false;_genBtn.textContent="Banao — Approval tak bhejo";return;
  }
  const kind=genKind==="Gaana"?"song_reel":genKind==="Post"?"photo_post":"reel";
  const now=new Date().toISOString();
  const postId="post-"+Date.now().toString(36)+Math.random().toString(36).slice(2,8);
  liveDb.posts=Array.isArray(liveDb.posts)?liveDb.posts:[];
  liveDb.posts.push({id:postId,channel:CHREV[genCh],platform:"",title:topic,
    script:"",description:"",caption:"",source:"Naya frontend — Banao",
    musicSource:"",rights:"green",status:"MAKING",scheduleDate:"",scheduleTime:"",
    views:0,likes:0,comments:0,shares:0,saves:0,retention:0,flops:0,
    analysisNote:"",created:now.slice(0,10),generation_status:"queued",
    generation_lifecycle:"queued",generation_kind:kind,requested_at:now,
    topic,style});
  liveDb.generation_jobs=Array.isArray(liveDb.generation_jobs)?liveDb.generation_jobs:[];
  const gaanaLines=(kind==="song_reel"&&/[|\n]/.test(topic))
    ?topic.split(/[|\n]/).map(s=>s.trim()).filter(Boolean):[];
  liveDb.generation_jobs.push({id:"job-"+Date.now().toString(36)+Math.random().toString(36).slice(2,8),
    post_id:postId,channel:CHREV[genCh],title:gaanaLines[0]||topic,script:"",description:"",
    caption:"",generation_kind:kind,status:"queued",generation_status:"queued",
    generation_lifecycle:"queued",requested_at:now,started_at:"",finished_at:"",
    source:"Naya frontend — Banao",lyrics:gaanaLines.join("\n"),lines:gaanaLines,
    reel_kind:kind==="song_reel"?"song":"",thumbnail_title:topic,
    image_prompt:topic,topic,media_url:"",video_url:"",audio_url:"",
    thumbnail_url:"",generation_error:"",generation_artifact:"",generated_at:""});
  const w=await casWrite();
  let i=0;(function next(){
    if(i>0){const p=$("#gs-"+(i-1));if(p){p.classList.remove("doing");
      p.classList.add("done");const d=p.querySelector(".dot2");if(d)d.textContent="✓";}}
    if(i>=steps.length){
      _genBtn.disabled=false;_genBtn.textContent="Banao — Approval tak bhejo";
      if(w.ok){
        chotuAsk("<b>Generation queue mein gaya bhai!</b> Asal media agle run se banega, phir Approval mein aayega. Posting band hai.",
          [["Approval dekho",()=>go("approval")],["Aur banao",()=>go("generation")],
           ["Baad mein",()=>chotuSay("happy","Theek hai bhai.")]]);
        toast("Generation queue asal mein gaya — media run se banega");
      }else{
        toast("Queue cloud par nahi gaya ("+w.why+") — sync parkho");
        chotuSay("thinking","Bhai, queue <b>cloud par nahi gaya</b> ("+esc(w.why)+"). Dobara sync karke try karo.");
        fetchLive(false);
      }
      return;
    }
    const cur=$("#gs-"+i);if(cur)cur.classList.add("doing");i++;
    setTimeout(next,700);})();
};

/* Posting Final OK toggle — Settings ke Posting panel mein asal button.
   Preview ka locked toggle waisa hi hai; ye uske neeche asal taala hai.
   ON karne par bhi dusra taala POSTING_ENABLED band hai, post nahi hoga. */
async function togglePostingFinalOk(){
  if(!liveDb){toast("Pehle login/sync karo bhai, phir Final OK");showLogin();return;}
  const on=liveDb.postingFinalOk!==true;
  if(on){let istToday="";try{istToday=new Intl.DateTimeFormat("en-CA",
    {timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());}catch(e){}
    if(!istToday||istToday<"2026-12-17"){
      toast("Final OK abhi nahi — posting 17 Dec 2026 IST se pehle band hai");return;}
    if(!confirm("Final OK dein? Ye pehla taala hai — dusra taala workflow POSTING_ENABLED bhi khulne par hi approved post post honge."))return;}
  liveDb.postingFinalOk=on;
  const w=await casWrite();
  if(!w.ok){toast("Final OK cloud par nahi likha gaya ("+w.why+")");await fetchLive(false);return;}
  renderFinalOkBtn();
  toast(on?"Final OK ON — dusra taala POSTING_ENABLED khulne par hi posting hogi"
          :"Final OK OFF — posting band");
}
function renderFinalOkBtn(){
  const b=$("#final-ok-btn");if(!b)return;
  const on=liveDb&&liveDb.postingFinalOk===true;
  b.textContent=on?"Final OK band karo":"Final OK do";
  b.className=on?"btn btn-white":"btn btn-green";
}
(function(){
  const panel=document.querySelector('[data-panel="posting"] .card');
  if(!panel)return;
  const row=document.createElement("div");row.className="set-row";
  row.innerHTML='<div><h3>App Final OK</h3><p>Ye pehla taala hai. Dusra taala system mein band hai — dono khulein tabhi post hoga.</p></div>'
    +'<button class="btn btn-green" id="final-ok-btn">Final OK do</button>';
  panel.appendChild(row);
  row.querySelector("#final-ok-btn").onclick=togglePostingFinalOk;
  renderFinalOkBtn();
})();

/* ===== v10 (25 Dec): 6 chhoote point — asal live data wiring =====
   Reply / Calendar / Analysis / Quota ab app_state (liveDb) se bante
   hain; data na mile toh imaandaar khaali haalat, fixed number kabhi
   nahi. Chotu composer asal worker se jawab leta hai, fallback local.
   liveDb let hai aur ye function pehle render par bhi chalte hain,
   isliye TDZ se bachne ke liye liveState() try/catch mein hai. */
function liveState(){ try{ return (liveDb&&typeof liveDb==="object")?liveDb:null; }catch(e){ return null; } }
const CHKEY={snap:"snap",ramtech:"ram",ram:"ram",editing:"frame",frame:"frame",framewala:"frame"};
const chKeyOf=p=>CHKEY[String((p&&p.channel)||"").toLowerCase()]||"snap";
const numOf=v=>(typeof v==="number"&&isFinite(v))?v:null;
function istTodayStr(){ try{ return new Intl.DateTimeFormat("en-CA",
  {timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date()); }
  catch(e){ const d=new Date(); return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0"); } }
const dateKeyOf=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");

/* --- 3. Calendar: posts.scheduleDate/scheduleTime asal plan hai --- */
function planPosts(){
  const db=liveState(); if(!db||!Array.isArray(db.posts))return null;
  return db.posts.filter(p=>p&&typeof p.scheduleDate==="string"
    &&/^\d{4}-\d{2}-\d{2}$/.test(p.scheduleDate.trim()))
    .map(p=>({date:p.scheduleDate.trim(),
      time:typeof p.scheduleTime==="string"?p.scheduleTime.trim():"",
      ch:chKeyOf(p),title:String(p.title||p.caption||"Bina title"),
      status:String(p.status||"").toUpperCase()||"—",
      kind:String(p.generation_kind||p.format||p.kind||"Reel")}))
    .sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
}
function renderWeek(){
  const today=new Date();today.setHours(0,0,0,0);
  const plan=planPosts();
  $('#week').innerHTML=weekDates().map(d=>{
    const key=dateKeyOf(d);
    const isToday=d.getTime()===today.getTime(), isSel=d.getTime()===selDate.getTime();
    const dayPlan=plan?plan.filter(p=>p.date===key):[];
    const chans=[...new Set(dayPlan.map(p=>p.ch))];
    if(isToday&&!plan)chans.push(...[...new Set(items.map(i=>i.ch))].filter(c=>!chans.includes(c)));
    return `<div class="card day ${isSel?'today':''}" role="button" tabindex="0" data-act="pickDayDate('${d.toISOString()}')">
     <div class="dow">${DOW[d.getDay()]}${isToday?' · Aaj':''}</div><div class="dnum">${d.getDate()}</div>
     <div class="dots">${chans.length?chans.map(ch=>`<i data-ix="39" data-dv1="${CH[ch].color}"></i>`).join(''):'<i data-ix="40"></i>'}</div>
     ${dayPlan.length?`<div class="dow">${dayPlan.length} plan</div>`:''}</div>`}).join('');
  const ss=$('#stat-sched');
  if(ss)ss.textContent=plan?plan.filter(p=>p.date===istTodayStr()).length:'–';
}
function renderToday(){
  const el=$('#today-list'); if(!el||typeof selDate==='undefined')return;
  const today=new Date();today.setHours(0,0,0,0);
  const isToday=selDate.getTime()===today.getTime();
  const key=dateKeyOf(selDate);
  $('#day-title').textContent=(isToday?'Aaj — ':'')+DOW[selDate.getDay()]+'vaar, '+selDate.getDate()+' '+MON[selDate.getMonth()];
  const plan=planPosts();
  const ds=$('#day-status');
  if(plan){
    const list=plan.filter(p=>p.date===key);
    if(ds)ds.textContent=list.length?list.length+' schedule par':'Is din schedule khaali';
    el.innerHTML=list.length?list.map(p=>{const c=CH[p.ch];return `<div class="tl-row">
      <span class="thumb-s" data-ix="39" data-dv1="${gradFor(p.ch)}"><svg class="ic" viewBox="0 0 24 24" data-ix="41"><path d="M8 5.5v13l11-6.5z"/></svg></span>
      <div><h3>${esc(p.title)}</h3><p>${c.name} · ${esc(p.kind)}${p.time?' · '+esc(p.time)+' IST':''} · asal schedule (live data)</p></div>
      <div class="right"><span class="status ${p.status==='READY'||p.status==='APPROVED'?'st-ready':'st-wait'}">${esc(p.status)}</span></div></div>`}).join('')
      :`<div class="emptybox"><h3>Is din asal schedule mein kuch nahi hai</h3>
        <p>Live data mil gaya hai, par ${esc(key)} ke liye koi post schedule nahi hai. Jhootha plan nahi dikhayenge.</p>
        <button class="btn btn-green btn-sm" data-nav="generation">Naya banao</button></div>`;
    return;
  }
  const list=isToday?items:[];
  if(ds)ds.textContent=isToday?(list.length+' ready'):'Plan live data se aayega';
  el.innerHTML=list.length?list.slice(0,6).map(it=>{const c=CH[it.ch];return `<div class="tl-row">
    <span class="thumb-s" data-ix="39" data-dv1="${it.grad}"><svg class="ic" viewBox="0 0 24 24" data-ix="41"><path d="M8 5.5v13l11-6.5z"/></svg></span>
    <div><h3>${esc(it.title)}</h3><p>${c.name} · ${esc(it.kind)} · bana hua hai, upload nahi hua</p></div>
    <div class="right"><span class="status st-ready">Created</span><button class="btn btn-white btn-sm" data-nav="approval">Dekho</button></div></div>`}).join('')
    :`<div class="emptybox"><h3>${isToday?'Aaj koi ready item nahi hai':'Is din ka plan live data se aayega'}</h3>
      <p>Asal schedule live login/sync ke baad dikhega. Jhootha plan nahi dikhayenge.</p>
      <button class="btn btn-green btn-sm" data-nav="generation">Naya banao</button></div>`;
}

/* --- 1. Reply: app_state.replies (PENDING draft) asal queue hai --- */
function pendingReplies(){
  const db=liveState(); if(!db||!Array.isArray(db.replies))return null;
  return db.replies.filter(r=>r&&typeof r==="object"
    &&String(r.status||"PENDING").toUpperCase()!=="SENT"
    &&String(r.status||"PENDING").toUpperCase()!=="REJECTED");
}
function renderReply(){
  const card=$('#reply-card'), sub=$('#reply-sub'), side=$('#side-reply');
  const list=pendingReplies();
  if(side)side.textContent=list?list.length:'–';
  if(!card)return;
  if(!list){
    if(sub)sub.textContent='Comment aur message ke jawab asal live data se yahan aayenge.';
    card.innerHTML=`<div class="emptybox"><h3>Reply ka asal data abhi nahi mila</h3>
      <p>Live login/sync ke baad asal reply queue yahan dikhegi. Bina data ke "0, sab saaf" nahi kahenge.</p>
      <button class="btn btn-green btn-sm" data-act="fetchLive(true)">Live data parkho</button></div>`;
    return;
  }
  if(sub)sub.textContent=list.length
    ? list.length+' reply jawab ke liye baaki hain (asal live data). Bhejna tumhari haan ke baad hi hoga.'
    : 'Asal live data mein abhi koi reply baaki nahi hai.';
  card.innerHTML=list.length?list.slice(0,30).map(r=>{
    const ch=chKeyOf(r), c=CH[ch];
    return `<div class="tl-row">
     <span class="thumb-s" data-ix="39" data-dv1="${gradFor(ch)}">${c.letter}</span>
     <div><h3>${esc(r.author||'Bina naam')} · ${c.name}${r.platform?' · '+esc(r.platform):''}</h3>
     <p>${esc(String(r.text||'').slice(0,220))}</p>
     ${r.draft?`<p><b>Draft jawab:</b> ${esc(String(r.draft).slice(0,300))}</p>`:''}</div>
     <div class="right"><span class="status st-wait">${esc(String(r.status||'PENDING'))}</span></div></div>`}).join('')
    :`<div class="emptybox"><h3>Reply baaki nahi hai — ye asal live data se pakka hai</h3>
      <p>Naya comment/message aate hi draft jawab yahan aayega. Bhejna tumhari haan bina kabhi nahi hoga.</p>
      <button class="btn btn-white btn-sm" data-nav="channels">Channels dekho</button></div>`;
}

/* --- 5. Quota: provider_usage_ledger asal usage, cap provider_quota.py ke --- */
const QUOTA_CAPS={cloudflare_flux:['Cloudflare photo',25],agnes:['Agnes photo backup',120],
  kaggle:['Kaggle gaana',4],hf_zerogpu:['HF gaana backup',4],
  gemini:['Gemini script',100],groq:['Groq script',100],nvidia:['NVIDIA script',100],
  zhipu:['Zhipu',100],openrouter:['OpenRouter',50],local:['Local render',40],edge_tts:['Edge TTS awaaz',40]};
function renderQuota(){
  const body=$('#quota-body'); if(!body)return;
  const db=liveState();
  const led=db&&db.provider_usage_ledger;
  const note='<p data-ix="21">Cap apna suraksha cap hai (free budget), provider ka daava nahi. Card kahin nahi laga hai — quota khatm ho toh kaam rukega, bill kabhi nahi aayega.</p>';
  if(!led||typeof led!=="object"||!led.usage||typeof led.usage!=="object"){
    body.innerHTML='<p data-ix="21">Quota ka asal hisaab abhi live data mein nahi mila'
      +(db?' — provider_usage_ledger state mein nahi hai, matlab is hisaab se koi run abhi record nahi hua.'
          :' — pehle live login/sync karo.')
      +' Jhootha percent nahi dikhayenge.</p>'+note;
    return;
  }
  if(led.corrupt){
    body.innerHTML='<p data-ix="21">Quota ledger corrupt hai — fail-closed intezaar chal raha hai, isliye asal number nahi dikh sakta. Wajah: '
      +esc(String(led.corrupt_wajah||'ledger kharab hai'))+'</p>'+note;
    return;
  }
  const today=istTodayStr(), stale=led.date!==today;
  const rows=Object.keys(QUOTA_CAPS).map(route=>{
    const [label,cap]=QUOTA_CAPS[route];
    const raw=led.usage[route];
    const used=stale?0:(numOf(raw)!=null?raw:0);
    const pct=cap?Math.min(100,Math.round(used*100/cap)):0;
    return `<div data-ix="57"><b>${label}</b> <span data-ix="58">· ${used}/${cap} aaj istemal (${pct}%)${used>=cap?' · khatm — route switch/stop':pct>=90?' · 90% paar, savdhaan':''}</span>
     <div class="qbar"><i data-ix="59" data-dv1="${pct}"></i></div></div>`;
  }).join('');
  body.innerHTML='<p data-ix="21">Asal usage live data se'
    +(stale?' — ledger ki tareekh '+esc(String(led.date||'—'))+' hai, aaj ka hisaab agle run par reset hoga, isliye aaj 0 dikha rahe hain.'
           :' — ledger tareekh '+esc(String(led.date))+' (aaj).')
    +'</p>'+rows+note;
}

/* --- 4. Analysis: jo asal data mile wahi — status ginati + asal metrics --- */
/* Channel ke asal views/subscriber: nightly run app_state.nightlyAnalytics
   mein YouTube/Instagram se kheench kar rakhta hai (analytics_api).
   Wahi number yahan channel-wise judta hai; data na ho toh saaf
   wajah, jhootha number kabhi nahi. */
function channelStats(db){
  const na=db&&db.nightlyAnalytics;
  let rows=[];
  if(na&&Array.isArray(na.rows))rows=na.rows;
  else if(na&&na.channels&&typeof na.channels==="object"){
    for(const k in na.channels){const c=na.channels[k]||{};
      for(const plat of ["youtube","instagram"]){
        const rr=c[plat]&&c[plat].rows;
        if(Array.isArray(rr))rows=rows.concat(rr);}}}
  const out={};
  for(const k of ["snap","ram","frame"])
    out[k]={views:null,likes:null,comments:null,subs:null,rows:0,
            totalSubs:null,totalViews:null,igFollowers:null};
  const cm=(db&&db.channel_metrics&&typeof db.channel_metrics==="object")
    ?db.channel_metrics:{};
  for(const [src,k] of [["snap","snap"],["ramtech","ram"],["editing","frame"]]){
    const m=cm[src]||cm[k]; if(!m||typeof m!=="object")continue;
    out[k].totalSubs=numOf(m.subscribers);
    out[k].totalViews=numOf(m.views);
    out[k].igFollowers=numOf(m.ig_followers);
  }
  const seenRow=new Set();
  for(const r of rows){
    const rid=r&&typeof r==="object"
      ?String(r.platform||"")+"|"+String(r.external_id||r.id||""):"";
    if(rid&&rid!=="|"){if(seenRow.has(rid))continue;seenRow.add(rid);}
    if(!r||typeof r!=="object")continue;
    const k=chKeyOf(r), o=out[k]; o.rows++;
    const add=(f,v)=>{const n=numOf(v); if(n!=null)o[f]=(o[f]||0)+n;};
    add("views",r.views); add("likes",r.likes); add("comments",r.comments);
    add("subs",r.subscribers!=null?r.subscribers:r.subscribersGained);
  }
  /* posts metrics rows ki hi copy hai — sirf rows na hon tab jodo,
     warna views dugne gin jayenge (25 Dec double-count jad) */
  const posts=db&&Array.isArray(db.posts)?db.posts:[];
  for(const p of (rows.length?[]:posts)){
    if(!p||typeof p!=="object")continue;
    const o=out[chKeyOf(p)];
    const add=(f,v)=>{const n=numOf(v); if(n!=null&&n>0)o[f]=(o[f]||0)+n;};
    add("views",p.views); add("likes",p.likes); add("comments",p.comments);
    add("subs",p.subscribers);
  }
  return {stats:out,range:(na&&Array.isArray(na.range))?na.range:null,
          has:rows.length>0||posts.some(p=>p&&numOf(p.views)>0)
            ||Object.values(out).some(o=>o.totalSubs!=null||o.totalViews!=null)};
}
function channelStatsHTML(db){
  const {stats,range,has}=channelStats(db);
  const fmt=n=>n==null?"—":Math.round(n).toLocaleString("en-IN");
  const head='<h3 data-ix="57">Channel ke asal views aur subscriber</h3>'
    +(range&&range.length===2?'<p data-ix="58">Pichhle hisaab ki tareekh: '
      +esc(String(range[0]))+' se '+esc(String(range[1]))
      +' (YouTube/Instagram se asal kheenchha hua)</p>':'');
  if(!has)return head+'<p data-ix="60">Abhi channel views/subscriber ka asal data '
    +'state mein nahi aaya hai — nightly run analytics kheenchega tab yahan '
    +'asal number dikhega. Jhootha number nahi dikhayenge.</p>';
  return head+["snap","ram","frame"].map(k=>{
    const c=CH[k],o=stats[k];
    return `<div data-ix="57"><b>${c.name}</b> <span data-ix="58">`
      +(o.totalSubs!=null?`· kul subscriber ${fmt(o.totalSubs)} `:'')
      +(o.totalViews!=null?`· kul views ${fmt(o.totalViews)} `:'')
      +(o.igFollowers!=null?`· Instagram follower ${fmt(o.igFollowers)} `:'')
      +`· haal ke views ${fmt(o.views)}`
      +` · subscriber badhe ${fmt(o.subs)} · likes ${fmt(o.likes)}`
      +` · comments ${fmt(o.comments)}</span>`
      +`<div class="qbar"><i data-ix="59" data-dv1="${o.views?Math.min(100,8+Math.log10(o.views+1)*22):4}" data-dv2="${c.color}"></i></div></div>`;
  }).join('');
}
/* 26 Dec quality learning: Channel Intelligence decision (asal state
   db.qualityLearning se; data na mile toh saaf "data nahi mila") */
function qualityIntelHTML(db){
  const ql=db&&typeof db==="object"?db.qualityLearning:null;
  const qch=ql&&ql.channels&&typeof ql.channels==="object"?ql.channels:null;
  const rows=[['snap','SnapBakchod'],['ramtech','RamTech Labs'],['editing','FrameWala']].map(([k,n])=>{
    const info=qch&&qch[k]&&typeof qch[k]==="object"?qch[k]:null;
    if(!info)return `<div data-ix="57"><b>${esc(n)}</b> <span data-ix="58">· quality learning abhi nahi aaya — pehla nightly run ke baad.</span></div>`;
    const win=info.winning_format?`Winner: ${esc(String(info.winning_format))}`:'Winner abhi prove nahi hua';
    const avoid=Array.isArray(info.avoid_formats)&&info.avoid_formats.length?` · Avoid: ${esc(info.avoid_formats.map(String).join(', '))}`:'';
    const basis=info.basis?` · Basis: ${esc(String(info.basis))}`:'';
    return `<div data-ix="57"><b>${esc(n)}</b> <span data-ix="58">· ${esc(String(info.decision||'Data nahi mila'))}</span><br><span data-ix="58">${esc(String(info.next_action||''))} · ${win}${avoid}${basis}</span></div>`;
  }).join('');
  return `<div data-ix="57"><b>Quality learning — Channel Intelligence</b>${rows}</div>`;
}
function renderAnalysis(){
  const el=$('#analysis-card'); if(!el)return;
  renderReply(); renderQuota();
  const db=liveState();
  const side=$('#side-analysis');
  if(!db){
    if(side)side.textContent='–';
    el.innerHTML=channelStatsHTML(null)
      +['snap','ram','frame'].map(k=>{const c=CH[k];
      const mine=items.filter(i=>i.ch===k).length;
      return `<div data-ix="57"><b>${c.name}</b> <span data-ix="58">· ${mine} approval-ready item (preview haal)</span>
      <div class="qbar"><i data-ix="59" data-dv1="${mine?Math.min(100,20+mine*16):5}" data-dv2="${c.color}"></i></div></div>`}).join('')
      +qualityIntelHTML(db)
      +chotuQueueHTML(db)
      +'<p data-ix="60">Asal analysis live login/sync ke baad aayega. Views/likes jhoothe nahi dikhayenge. Data haal: <b>'+esc(dataSource)+'</b></p>';
    return;
  }
  const posts=(Array.isArray(db.posts)?db.posts:[]).filter(p=>p&&typeof p==="object");
  const posted=posts.filter(p=>/POSTED|PUBLISHED/.test(String(p.status||"").toUpperCase()));
  if(side)side.textContent=posted.length+' post';
  const sum=(list,f)=>list.reduce((a,p)=>a+(numOf(p[f])||0),0);
  const hasMetrics=posted.some(p=>['views','likes','comments','shares'].some(f=>numOf(p[f])!=null&&p[f]>0));
  el.innerHTML=channelStatsHTML(db)
  +['snap','ram','frame'].map(k=>{
    const c=CH[k], mine=posts.filter(p=>chKeyOf(p)===k);
    const ready=mine.filter(p=>String(p.status||"").toUpperCase()==="READY").length;
    const appr=mine.filter(p=>String(p.status||"").toUpperCase()==="APPROVED").length;
    const minePosted=mine.filter(p=>/POSTED|PUBLISHED/.test(String(p.status||"").toUpperCase()));
    const sched=mine.filter(p=>typeof p.scheduleDate==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(p.scheduleDate.trim())).length;
    return `<div data-ix="57"><b>${c.name}</b> <span data-ix="58">· kul ${mine.length} post · ${ready} approval-ready · ${appr} approved · ${sched} schedule par · ${minePosted.length} post hue</span>
    ${hasMetrics&&minePosted.length?`<span data-ix="58"> · views ${sum(minePosted,'views')} · likes ${sum(minePosted,'likes')} · comments ${sum(minePosted,'comments')}</span>`:''}
    <div class="qbar"><i data-ix="59" data-dv1="${mine.length?Math.min(100,10+ready*18+appr*10):4}" data-dv2="${c.color}"></i></div></div>`;
  }).join('')
  +qualityIntelHTML(db)
  +chotuQueueHTML(db)
  +'<p data-ix="60">'+(posted.length
      ? (hasMetrics?'Views/likes asal post data se hain (live sync '+esc(String(db.updatedAt||'—'))+').'
                   :'Post hue hain par views/likes ka asal data state mein abhi nahi aaya — jhootha number nahi dikhayenge.')
      : 'Abhi ek bhi post asal mein post nahi hua hai (posting band hai), isliye views/likes hai hi nahi — jhootha number nahi dikhayenge. Upar ki ginati asal live data se hai.')
  +'</p>';
}

/* --- 2. Chotu composer: asal worker, fallback local rule-based --- */
const CHOTU_WORKER="https://channel-manager-chotu.rishabhmishwork.workers.dev";
/* --- Chotu seekhna (27 Dec 2026): owner ki yaad cloud par + AI queue ---
   Pehle live app mein "yaad rakho" save hi nahi hota tha (worker
   app par bharosa karta tha) aur worker fail par sawal gum ho jata
   tha. Ab dono asal app_state (CAS write) mein jate hain. */
const CHOTU_MEM_MAX=50, CHOTU_MEM_CHARS=300, CHOTU_Q_MAX=100;
function chotuSecretLike(t){
  return /(sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]+|ghp_[A-Za-z0-9]+|AIza[A-Za-z0-9_-]{10,}|xoxb-|nvapi-|hf_[A-Za-z0-9]{8,}|Bearer\s+\S+|(?:api[_-]?key|password|passwd|secret|token)\s*[:=]\s*\S+)/i.test(String(t||""));
}
function chotuCleanMem(t){
  return String(t||"").replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g," ")
    .replace(/\s+/g," ").trim().slice(0,CHOTU_MEM_CHARS);
}
function chotuMemNorm(t){return String(t||"").toLowerCase().replace(/\s+/g," ").trim();}
/* Memory/AI queue save ke baad Analysis card turant taaza ho (27 Dec) */
function refreshChotuCards(){try{renderAnalysis()}catch(e){}}
async function handleChotuMemory(v){
  const s=String(v||"").trim();
  const forgetM=s.match(/^(?:bhool jao|bhul jao|bhool ja)\b[\s:,-]*(.*)$/i);
  const saveM=s.match(/^(?:yaad rakho|yaad kar lo|yaad rakh)\b[\s:,-]*(.*)$/i);
  const say=(t)=>chotuSay("thinking",esc(t),9000);
  if(!saveM&&!forgetM)return false;
  if(!liveDb||!liveUid){say("Yaad rakhne ke liye pehle login aur Sync karo bhai — bina cloud save ke main jhootha 'yaad rakh liya' nahi kahunga.");return true;}
  const text=(saveM?saveM[1]:forgetM[1]).trim();
  if(saveM){
    if(!text){say('Kya yaad rakhna hai? Aise likho: yaad rakho: FrameWala mein tez transition pasand hai');return true;}
    if(chotuSecretLike(text)){say("Ye secret/password/token jaisi baat hai — suraksha karan main ise yaad nahi rakhta.");return true;}
    const clean=chotuCleanMem(text);
    if(!clean){say("Ye baat saaf nahi thi, dobara likho.");return true;}
    const arr=Array.isArray(liveDb.chotuMemory)?liveDb.chotuMemory.filter(x=>typeof x==="string"):[];
    const norm=chotuMemNorm(clean);
    if(arr.some(x=>chotuMemNorm(x)===norm)){say("Ye baat pehle se yaad hai bhai.");return true;}
    arr.push(clean);
    liveDb.chotuMemory=arr.slice(-CHOTU_MEM_MAX);
    const w=await casWrite();
    refreshChotuCards();
    if(!w.ok){say("Yaad cloud par save nahi hui ("+String(w.why||"sync")+"). Dobara Sync karke try karo.");return true;}
    say("Yaad rakh liya bhai (cloud par save). Ab jawab mein isi ko dhyan rakhunga. Total yaadein: "+liveDb.chotuMemory.length);
    return true;
  }
  const arr=Array.isArray(liveDb.chotuMemory)?liveDb.chotuMemory.filter(x=>typeof x==="string"):[];
  if(!text){
    if(!arr.length){say("Abhi kuch yaad hi nahi hai.");return true;}
    liveDb.chotuMemory=[];
    const w=await casWrite();
    refreshChotuCards();
    say(w.ok?("Saari yaadein hata di ("+arr.length+"). Ab kuch yaad nahi."):("Yaadein cloud par hata nahi paya ("+String(w.why||"sync")+")."));
    return true;
  }
  if(chotuSecretLike(text)){say("Secret wali baat pehle se yaad nahi rakhi jati.");return true;}
  const needle=chotuMemNorm(chotuCleanMem(text));
  const keep=arr.filter(x=>!chotuMemNorm(x).includes(needle));
  if(keep.length===arr.length){say("Aisi koi yaad nahi mili jo hatani ho.");return true;}
  liveDb.chotuMemory=keep;
  const w=await casWrite();
  refreshChotuCards();
  say(w.ok?("Yaad hata di ("+(arr.length-keep.length)+" entry)."):("Yaad cloud se hata nahi payi ("+String(w.why||"sync")+")."));
  return true;
}
async function enqueueChotuQuestion(q,why){
  if(!liveDb||!liveUid)return {ok:false,why:"login"};
  const clean=String(q||"").replace(/\s+/g," ").trim().slice(0,1000);
  if(!clean)return {ok:false,why:"khaali"};
  if(chotuSecretLike(clean))return {ok:false,why:"secret"};
  const arr=Array.isArray(liveDb.aiQueue)?liveDb.aiQueue.filter(x=>x&&typeof x==="object"):[];
  const norm=chotuMemNorm(clean);
  if(arr.some(x=>String(x.status||"pending").toLowerCase()!=="answered"&&chotuMemNorm(x.question)===norm))
    return {ok:true,dup:true};
  arr.push({id:"q-"+Date.now().toString(36)+Math.random().toString(36).slice(2,8),
    question:clean,status:"pending",created_at:new Date().toISOString(),channel:"",
    source:"Chotu chat"+(why?" — "+String(why).slice(0,120):"")});
  liveDb.aiQueue=arr.slice(-CHOTU_Q_MAX);
  const w=await casWrite();
  refreshChotuCards();
  return w.ok?{ok:true}:{ok:false,why:w.why||"sync"};
}
function chotuEvidence(){
  const plan=planPosts(), replies=pendingReplies();
  const ev={approval_ready:items.length,data_source:dataSource,
    reply_pending:replies?replies.length:null,
    scheduled_today:plan?plan.filter(p=>p.date===istTodayStr()).length:null,
    posting:"band — final OK bina post nahi"};
  const db=liveState(); if(!db)return ev;
  if(Array.isArray(db.generation_jobs)){
    const jobs=db.generation_jobs.filter(j=>j&&typeof j==="object");
    const by={};
    jobs.forEach(j=>{const st=String(j.generation_status||j.status||"unknown").toUpperCase();by[st]=(by[st]||0)+1;});
    ev.generationByStatus=by;
    ev.stuckJobs=jobs.filter(j=>/WAITING|BLOCKED|FAILED|QA_FAILED|ERROR/.test(String(j.generation_status||j.status||"").toUpperCase()))
      .slice(-8).map(j=>({id:String(j.id||"").slice(0,80),channel:String(j.channel||""),
        kind:String(j.generation_kind||j.kind||""),status:String(j.generation_status||j.status||""),
        error:String(j.generation_error||j.error||"").slice(0,240)}));
  }
  const ql=db.qualityLearning;
  if(ql&&typeof ql==="object"&&ql.channels&&typeof ql.channels==="object"){
    const qlc={};
    for(const ch of ["snap","ramtech","editing"]){
      const c=ql.channels[ch]; if(!c||typeof c!=="object")continue;
      qlc[ch]={decision:String(c.decision||"").slice(0,240),
        next_action:String(c.next_action||"").slice(0,120),
        winning_format:String(c.winning_format||"").slice(0,80),
        avoid_formats:Array.isArray(c.avoid_formats)?c.avoid_formats.slice(0,4).map(String):[],
        directives:Array.isArray(c.directives)?c.directives.slice(0,5).map(x=>String(x).slice(0,200)):[]};
    }
    ev.qualityLearning=qlc;
    if(Array.isArray(ql.owner_feedback))
      ev.ownerFeedback=ql.owner_feedback.slice(-5).map(f=>({channel:String(f.channel||""),
        decision:String(f.decision||""),reason:String(f.reason||"").slice(0,120),
        format:String(f.format||"").slice(0,60)}));
  }
  if(Array.isArray(db.chotuMemory))ev.memory_count=db.chotuMemory.length;
  if(Array.isArray(db.aiQueue))ev.ai_queue_pending=db.aiQueue.filter(q=>q&&String(q.status||"pending").toLowerCase()!=="answered").length;
  return ev;
}
function chotuQueueHTML(db){
  const all=db&&Array.isArray(db.aiQueue)?db.aiQueue.filter(x=>x&&typeof x==="object"):[];
  if(!all.length)return '';
  const answered=all.filter(x=>String(x.status||"").toLowerCase()==="answered"&&x.answer).slice(-5).reverse();
  const pending=all.filter(x=>String(x.status||"pending").toLowerCase()!=="answered").length;
  let html='<div data-ix="57"><b>Chotu AI queue</b> <span data-ix="58">· pending '+pending+' · answered '+(all.length-pending)+'</span>';
  for(const a of answered){
    html+='<div data-ix="57"><span data-ix="58"><b>Sawal:</b> '+esc(String(a.question||'').slice(0,160))
      +'<br><b>Jawab:</b> '+esc(String(a.answer||'').slice(0,700)).replace(/\n/g,'<br>')
      +' <span data-ix="58">('+esc(String(a.provider||'nightly AI'))+')</span></span></div>';
  }
  if(!answered.length)html+='<div data-ix="57"><span data-ix="58">Abhi koi nightly jawab nahi aaya.</span></div>';
  return html+'</div>';
}
async function askChotuWorker(v){
  const localFallback=async(wajah)=>{
    const q=await enqueueChotuQuestion(v,wajah).catch(()=>({ok:false,why:"net"}));
    chotuAsk('Samajh gaya bhai — <b>“'+esc(v.slice(0,42))+'”</b> '+(wajah?esc(wajah)+' ':'')
      +(q.ok?'Sawal <b>AI queue</b> mein save kar diya — agle nightly run mein jawab bana kar yahan dikhega.'
            :'Sawal AI queue mein save nahi ho paya ('+esc(String(q.why||'sync'))+') — login/Sync karke dobara poochho.')
      +' Posting band hai. Is par kya karun?',
      [['Generation mein banao',()=>{go('generation');const t=$('#gen-topic');if(t)t.value=v}],
       ['Approval dekho',()=>go('approval')],['Rehne do',()=>chotuSay('happy','Theek hai bhai.')]]);
  };
  let token=null;
  try{ token=await ensureTokenLive(false); }catch(e){}
  if(!token){ await localFallback('Live jawab ke liye login chahiye.'); return; }
  chotuSay('working','Soch raha hoon bhai, <b>live jawab la raha hoon…</b>',30000);
  const evidence=chotuEvidence();
  const ctrl=new AbortController();
  const timer=setTimeout(()=>ctrl.abort(),80000);
  try{
    const r=await fetch(CHOTU_WORKER,{method:"POST",signal:ctrl.signal,
      headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},
      body:JSON.stringify({question:v,evidence})});
    const d=await r.json().catch(()=>({}));
    if(!r.ok||!d.answer)throw new Error(d.error||("HTTP "+r.status));
    const ans=String(d.answer);
    chotuSay('happy','<b>Jawab aa gaya bhai!</b> Poora jawab khol diya hai.');
    openModal('<div data-ix="modalbody"><h2>Chotu ka jawab</h2>'
      +'<p data-ix="modalsub">Sawal: '+esc(v.slice(0,200))+'</p>'
      +'<p data-ix="24">'+esc(ans).replace(/\n/g,'<br>')+'</p>'
      +'<p data-ix="modalsub">Route: '+esc(String(d.provider||'Chotu worker'))+' · posting band hai, kuch post nahi hua.</p>'
      +'<div data-ix="modalacts"><button class="btn btn-green" data-ix="modalbtn1" data-act="closeModal()">Samajh gaya</button>'
      +'<button class="btn btn-white" data-ix="modalbtn" data-act="closeModal();go(\'approval\')">Approval dekho</button></div></div>');
  }catch(e){
    await localFallback('Live Chotu jawab nahi mila ('+(e&&e.name==="AbortError"?'samay seema':esc(e.message||'net'))+').');
  }finally{ clearTimeout(timer); }
}
renderReply(); renderQuota();
/* Init sabse ant mein — saare const/function taiyaar hone ke baad
   (25 Dec TDZ bug ka jad-fix: pehle init beech mein tha, script
   mar jata tha, data loading par atka rehta tha) */
renderAppr(); renderWeek(); fetchLive(false);

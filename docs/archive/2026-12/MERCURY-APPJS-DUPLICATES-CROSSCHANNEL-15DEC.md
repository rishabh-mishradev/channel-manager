# Mercury draft — app.js duplicate jaanch cross-channel (15 Dec 2026)

Gap asal code se verify: `findDuplicates()` (app.js:2906) sirf ek channel ke title milata tha (`a.channel!==b.channel` skip), script/caption aur `asset_sha256`/`audio_sha256` milan nahi tha, shayari sirf exact `normText`, dono POSTED/ANALYSED/IMPROVE joda skip (purana posted dobara banana chhoot jata tha), `slice(0,8)` kul ginati chhupa deta tha, `ansDuplicates()` khaali par "jaanch saaf hai" bolta tha jabki jaanch seemit thi. Owner niyam: teeno channel mein koi content/photo/video repeat na ho.

Mercury low+65536 ek-ek call: round1 9,391 token disha sahi, chook pakdi — return shape `{total,items}` karke dusra caller `adviceScored()` (`dupSim.length`, `dupSim[0].text/score`, app.js:1778) tod diya aur jhooth likha ki sirf ansDuplicates caller hai; test placeholder ("paste karo") chalti hi nahi thi; test ginati galat; status DRAFT/channel ch1 invent; script min-size hisaab chhote hook ko 100% deta; poora sha chhaapta; hing/dev cross-lipi milan ka jhootha daava. Corrected round (17,160 token, beech mein ek 503) REJECT — scope-regression: poora API invent (`findDuplicates(posts,opts)`, `a.text`), CHANNELS array bana diya (asal object hai), normText Devanagari mita deta hai, sha/shayari jaanch gayab, test mein phir placeholder. Final neeche Muse splice hai, Mercury dhaanche par — jhootha Mercury-done nahi.

## Final splice (app.js + deploy/app.js dono mein findDuplicates/ansDuplicates badlo)

```javascript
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
```

## Jaanch sach
Offline probe (/tmp splice, asal normText/_titleWords/ACTIVE/CHANNELS shape stub) 14 assert PASS: cross-channel title, active-vs-posted pakda/dono-purane skip, script Jaccard (chhota hook badi script mein script-chetaavni nahi, asal near-duplicate pakda), sha prefix/case milan + galat sha ignore + poora sha text mein nahi, shayari near-duplicate ek lipi mein + cross-lipi jhootha milan nahi, 5 ek-jaise title = kul 10 jode/8 dikhe/ans mein "kul 10, aur 2", khaali par seema wala jawab, purana caller shape (array, [0].text, [0].score) barkarar. Asal pipeline apply nahi kiya (Phase 8 apply batch chal raha hai), browser jaanch NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein, shart: Phase 8 batch ke baad asal app.js dobara padh kar splice + deploy/app.js dohrana + JS suite (quality100/chotu) + browser duplicate sawal jaanch. Seema: script Jaccard 60% aur shayari 80% threshold asal data par NOT VERIFIED calibration hai; photo/video perceptual repeat app mein nahi, backend media/audio novelty draft ka kaam hai; `_cleanPost` media_sha256/thumbnail_sha256 rakhta hi nahi, isliye woh field yahan jaanche nahi gaye. Rollback: purane do function wapas. Posting taale band, delete khud nahi, sirf chetaavni.

Agla gap: Phase 8 apply ke baad iska + backup-import/SEV-MED-LOW apply lane, ya agla untouched gap.

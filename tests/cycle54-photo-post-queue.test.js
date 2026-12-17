"use strict";
/* Cycle54 apply (16 Dec 2026): app-side photo_post queue.
   Chalao: node tests/cycle54-photo-post-queue.test.js */
const fs=require("fs"),path=require("path"),vm=require("vm"),assert=require("assert");
function makeEl(){return{children:[],dataset:{},style:{setProperty(){}},handlers:{},
 classList:{add(){},remove(){},toggle(){},contains:()=>false},textContent:"",innerHTML:"",
 value:"",hidden:false,scrollTop:0,scrollHeight:0,scrollLeft:0,clientWidth:300,offsetWidth:100,
 addEventListener(){},appendChild(c){return c;},querySelectorAll:()=>[],querySelector:()=>null,
 getBoundingClientRect:()=>({width:100,height:40,left:0,top:0}),focus(){},remove(){},
 scrollTo(){},closest:()=>null,matches:()=>false,reset(){}};}
const store=new Map(),els=new Map();
const sandbox={console,setTimeout,clearTimeout,Date,JSON,Math,Promise,URL,AbortController,
 performance:{now:()=>0},requestAnimationFrame:()=>0,cancelAnimationFrame:()=>{},
 matchMedia:()=>({matches:true}),addEventListener(){},confirm:()=>true,prompt:()=>null,
 fetch:async()=>({ok:true,status:200,json:async()=>[]}),navigator:{onLine:true},
 FormData:class{},localStorage:{getItem:k=>store.has(k)?store.get(k):null,
  setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)},
 document:{body:makeEl(),hidden:false,
  getElementById:id=>{if(!els.has(id))els.set(id,makeEl());return els.get(id);},
  createElement:()=>makeEl(),addEventListener(){},querySelectorAll:()=>[],querySelector:()=>null}};
sandbox.window=sandbox;sandbox.globalThis=sandbox;
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"..","app.js"),"utf8")
 +"\n;renderAll=()=>{};"
 +"\n;globalThis.__t={queueGeneration,setDb:v=>{db=v;},getDb:()=>db};",
 sandbox,{filename:"app.js"});
const {queueGeneration,setDb,getDb}=sandbox.__t;
const toastText=()=>els.get("toast").textContent;
function setup(post){ setDb({posts:[post],generation_jobs:[]}); }
let n=0; const ok=(cond,name)=>{assert.ok(cond,name);console.log("PASS "+name);n++;};

/* 1: photo_post queue hota hai, reel nahi banta */
setup({id:"p1",channel:"snap",title:"Subah ki chai",caption:"Chai time",
 script:"lambi script",topic:"chai topic",image_prompt:"chai photo",reel_kind:"comedy",status:"IDEA"});
let job=queueGeneration("p1","photo_post");
ok(job&&job.generation_kind==="photo_post","photo_post kind barkarar");
ok(job.image_prompt==="chai photo","image_prompt post.image_prompt se");
ok(job.script==="","script job mein nahi gaya");
ok(job.reel_kind==="","reel_kind khaali");
ok(job.caption==="Chai time"&&job.topic==="chai topic","caption/topic sahi");
ok(/Photo Post queue/.test(toastText()),"toast Photo Post");

/* 2: image_prompt na ho toh topic, script kabhi nahi */
setup({id:"p2",channel:"snap",title:"Title",caption:"Cap",script:"SCRIPT",topic:"TOPIC",status:"IDEA"});
job=queueGeneration("p2","photo_post");
ok(job.image_prompt==="TOPIC","image_prompt fallback topic, script nahi");

/* 3: 18 Dec — caption/title label lazmi nahi, saaf photo queue */
setup({id:"p3",channel:"snap",title:"  ",caption:" ",script:"script hai",status:"IDEA"});
job=queueGeneration("p3","photo_post");
ok(job&&job.generation_kind==="photo_post"&&job.lyrics===""&&job.lines.length===0,
 "khaali caption/title saaf photo queue, script caption nahi bani");

/* 3b: song master script ko sirf identified song derivative mein lyrics maano. */
setup({id:"p3song",channel:"snap",title:"Song photo",caption:"",
 script:"line one|line two",generation_kind:"song_reel",reel_kind:"song",status:"IDEA"});
job=queueGeneration("p3song","photo_post");
ok(job&&job.lyrics==="line one\nline two"&&job.lines.length===2,
 "identified song master lyrics photo job mein copy hue");
ok(job&&job.script==="","song narration/script alag photo caption field mein nahi gaya");

/* Explicit lyrics_record ko generic script se pehle use karo. */
setup({id:"p3record",channel:"snap",title:"Lyrics photo",caption:"",
 script:"ordinary reel narration",
 lyrics_record:{lines:[{display_text:"pehli lyric"},{display_text:"doosri lyric"}]},
 status:"IDEA"});
job=queueGeneration("p3record","photo_post");
ok(job&&job.lyrics==="pehli lyric\ndoosri lyric"&&job.lines.length===2,
 "lyrics_record display lines photo job mein aayi");

/* 4: 18 Dec — label >500 bhi photo nahi rokta; lyrics >500 rokta hai */
setup({id:"p4",channel:"snap",title:"T",caption:"x".repeat(501),status:"IDEA"});
ok(queueGeneration("p4","photo_post")!==null,"caption label >500 saaf photo queue");
setup({id:"p5",channel:"snap",title:"y".repeat(501),caption:"",status:"IDEA"});
ok(queueGeneration("p5","photo_post")!==null,"title label >500 saaf photo queue");
setup({id:"p5b",channel:"snap",title:"T",caption:"",lyrics:"z".repeat(501),status:"IDEA"});
ok(queueGeneration("p5b","photo_post")===null,"lyrics >500 roka");

/* 5: caption khaali, title sahi -> saaf photo chalta hai */
setup({id:"p6",channel:"snap",title:"Sirf title",caption:"",status:"IDEA"});
job=queueGeneration("p6","photo_post");
ok(job&&job.generation_kind==="photo_post"&&job.lines.length===0,"title label nahi, saaf photo queue");

/* 6: galat kind ab bhi reel (purana vyavhaar) */
setup({id:"p7",channel:"snap",title:"T",caption:"C",script:"s",status:"IDEA"});
job=queueGeneration("p7","bogus");
ok(job.generation_kind==="reel","galat kind -> reel (purana)");

/* 7: button + handler wiring dono copy mein */
for(const f of ["app.js","deploy/app.js"]){
 const src=fs.readFileSync(path.join(__dirname,"..",f),"utf8");
 ok(src.includes('data-arg="photo_post">Photo Post banao'),f+" Photo Post button");
 ok(src.includes("['reel','song_reel','thumbnail','photo_post']"),f+" handler whitelist");
}
console.log(n+"/"+n+" pass");

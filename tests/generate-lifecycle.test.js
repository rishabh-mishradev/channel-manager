"use strict";
/* Generate button + lifecycle (Queued/Running/Generated/Ready) +
   Approval player job-media fallback. Chalao: node tests/generate-lifecycle.test.js */
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
function makeEl(){ const el={children:[],dataset:{},style:{setProperty(){}},handlers:{},
 classList:{add(){},remove(){},toggle(){},contains:()=>false},textContent:"",innerHTML:"",
 value:"",title:"",disabled:false,hidden:false,scrollTop:0,scrollHeight:0,scrollLeft:0,
 clientWidth:300,offsetWidth:100,addEventListener(e,f){(el.handlers[e]=el.handlers[e]||[]).push(f);},
 appendChild(c){el.children.push(c);return c;},querySelectorAll:()=>[],querySelector:()=>null,
 getBoundingClientRect:()=>({width:100,height:40,left:0,top:0}),focus(){},remove(){},
 scrollTo(){},closest:()=>null,matches:()=>false,reset(){}}; return el; }
function loadApp(){
 const store=new Map(), els=new Map();
 const sandbox={console,setTimeout,clearTimeout,Date,JSON,Math,Promise,URL,
  atob:s=>Buffer.from(s,"base64").toString("binary"),btoa:s=>Buffer.from(s,"binary").toString("base64"),
  AbortController,performance:{now:()=>0},requestAnimationFrame:()=>0,cancelAnimationFrame:()=>{},
  matchMedia:()=>({matches:true}),addEventListener(){},confirm:()=>true,prompt:()=>null,
  fetch:()=>Promise.reject(new Error("net nahi")),navigator:{onLine:true},
  caches:{keys:async()=>[],delete:async()=>true,open:async()=>({put:async()=>{},addAll:async()=>{}}),match:async()=>undefined},
  FormData:class{constructor(t){this.m=t._fields||{};}get(k){return this.m[k];}},
  localStorage:{getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)},
  document:{body:makeEl(),getElementById:id=>{if(!els.has(id))els.set(id,makeEl());return els.get(id);},
   createElement:()=>makeEl(),addEventListener(){},querySelectorAll:()=>[],querySelector:()=>null}};
 sandbox.window=sandbox; sandbox.globalThis=sandbox;
 const code=fs.readFileSync(path.join(__dirname,"..","app.js"),"utf8");
 const hook=`\n;globalThis.__t={queueGeneration,genLifecycle,mediaPlayerHTML,hasMedia,renderPipeline,renderApproval,resumeWaitingJob,getDb:()=>db,setDb:d=>{db=d;}};`;
 vm.runInNewContext(code+hook,sandbox,{filename:"app.js"});
 return {t:sandbox.__t,els,win:sandbox};
}
let pass=0;
function check(name,fn){ try{fn();pass++;console.log("PASS",name);}
 catch(e){console.log("FAIL",name,"-",e.message);process.exitCode=1;} }

check("Generate reel: asal job queue, lifecycle Queued, duplicate nahi",()=>{
 const {t,els}=loadApp(); const post=t.getDb().posts[0];
 const job=t.queueGeneration(post.id,"reel",{prompt:false});
 assert.ok(job&&job.generation_status==="queued"&&job.generation_lifecycle==="queued");
 assert.strictEqual(job.post_id,post.id); assert.strictEqual(post.status,"MAKING");
 assert.strictEqual(t.genLifecycle(job,post),"Queued");
 assert.ok(els.get("toast").textContent.includes("abhi bana nahi"),els.get("toast").textContent);
 const again=t.queueGeneration(post.id,"reel",{prompt:false});
 assert.strictEqual(again.id,job.id); assert.strictEqual(t.getDb().generation_jobs.length,1);
});
check("Generate gaana: lyrics bina queue nahi, lyrics ke saath job mein lyrics",()=>{
 const {t}=loadApp(); const post=t.getDb().posts[0]; post.script="sirf hook";
 assert.strictEqual(t.queueGeneration(post.id,"song",{prompt:false}),null);
 assert.strictEqual(t.getDb().generation_jobs.length,0);
 const job=t.queueGeneration(post.id,"song",{lyrics:"pehli line\ndusri line"});
 assert.ok(job&&job.lyrics.includes("pehli")&&job.lines.length===2&&job.reel_kind==="song");
});
check("Lifecycle naam: Running/Generated/Ready/Blocked",()=>{
 const {t}=loadApp();
 assert.strictEqual(t.genLifecycle({generation_status:"running"}),"Running");
 assert.strictEqual(t.genLifecycle({generation_status:"done",media_url:"https://x.test/a.mp4"},{status:"MAKING"}),"Generated");
 assert.strictEqual(t.genLifecycle({generation_status:"done",media_url:"https://x.test/a.mp4"},{status:"READY"}),"Ready");
 assert.strictEqual(t.genLifecycle({generation_status:"done"},{status:"READY"}),"QAFailed");
 assert.strictEqual(t.genLifecycle({generation_status:"WAITING_FOR_FREE_QUOTA"}),"WaitingFreeQuota");
 assert.strictEqual(t.genLifecycle({generation_status:"waiting"}),"Waiting");
 assert.strictEqual(t.genLifecycle({generation_status:"hold"}),"Hold");
 assert.strictEqual(t.genLifecycle({generation_status:"blocked"}),"Blocked");
});
check("Approval player: post par media na ho, job par ho toh video chalta hai",()=>{
 const {t}=loadApp(); const post=t.getDb().posts[0];
 post.status="READY"; post.media_url=""; post.video_url="";
 t.getDb().generation_jobs=[{id:"j1",post_id:post.id,generation_kind:"reel",
  generation_status:"done",media_url:"https://x.test/reel.mp4",video_url:"https://x.test/reel.mp4"}];
 assert.ok(t.hasMedia(post));
 assert.ok(t.mediaPlayerHTML(post).includes("<video controls"));
 t.renderApproval();
 assert.ok(t.getDb()&&true);
});
check("Pipeline card: teeno Generate button + lifecycle ginati",()=>{
 const {t,els}=loadApp(); t.renderPipeline();
 const html=els.get("pipelineBoard").innerHTML;
 for(const b of ["Reel banao","Gaana video banao","Thumbnail banao","Queued","Running","Rendered","Uploaded","Ready","Blocked"])
  assert.ok(html.includes(b),b+" missing");
});
check("Waiting resume button: explicit resume, duplicate band",()=>{
 const {t,els}=loadApp(); const post=t.getDb().posts[0];
 t.getDb().generation_jobs=[{id:"jw",post_id:post.id,generation_kind:"song",
  generation_status:"WAITING_FOR_FREE_GPU",generation_lifecycle:"WAITING_FOR_FREE_GPU",
  generation_error:"quota"}];
 t.renderPipeline();
 assert.ok(els.get("pipelineBoard").innerHTML.includes("Resume karo"),"button missing");
 const again=t.queueGeneration(post.id,"song",{lyrics:"a\nb"});
 assert.strictEqual(again.id,"jw"); assert.strictEqual(t.getDb().generation_jobs.length,1);
 const r=t.resumeWaitingJob("jw");
 assert.strictEqual(r.generation_status,"queued");
 assert.strictEqual(t.resumeWaitingJob("jw").generation_status,"queued");
 assert.strictEqual(t.getDb().generation_jobs.length,1);
});
console.log(pass+"/6 generate-lifecycle pass");

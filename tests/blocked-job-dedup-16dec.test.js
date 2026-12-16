"use strict";
/* Duplicate blocked job dedup (16 Dec 2026): Blocked active nahi tha,
   dobara queue har baar naya blocked job banata tha. Ab wahi job
   reuse/reset, purane duplicate hatenge, last_error bachega.
   Chalao: node tests/blocked-job-dedup-16dec.test.js */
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
let n=0; const ok=(c,name)=>{assert.ok(c,name);console.log("PASS "+name);n++;};
const post={id:"p1",channel:"snap",title:"Gaana",caption:"Cap",
 script:"line ek\nline do",lyrics:"line ek\nline do",status:"MAKING"};
const blocked=(id,err)=>({id,post_id:"p1",channel:"snap",
 generation_kind:"song_reel",status:"blocked",
 generation_status:"blocked",generation_lifecycle:"blocked",
 generation_error:err,lyrics:"line ek\nline do"});

/* 1: do duplicate blocked -> ek hi bache, naya reuse, queued */
setDb({posts:[{...post}],generation_jobs:[
 blocked("old","pehli wajah"),blocked("new","host allowlist wajah")]});
let job=queueGeneration("p1","song_reel",{prompt:false});
ok(job&&job.id==="new","sabse naya blocked job reuse");
ok(getDb().generation_jobs.length===1,"purana duplicate blocked hata");
ok(job.generation_status==="queued"&&job.generation_error==="",
 "queued reset, error saaf");
ok(job.last_error==="host allowlist wajah","purana error last_error mein");

/* 2: dobara queue -> active, duplicate nahi */
const again=queueGeneration("p1","song_reel",{prompt:false});
ok(again.id==="new"&&getDb().generation_jobs.length===1,
 "dobara queue duplicate nahi");

/* 3: dusre kind ka blocked haath nahi lagta */
setDb({posts:[{...post}],generation_jobs:[
 {...blocked("photo1","photo wajah"),generation_kind:"photo_post"},
 blocked("song1","song wajah")]});
job=queueGeneration("p1","song_reel",{prompt:false});
ok(getDb().generation_jobs.length===2
 &&getDb().generation_jobs.some(j=>j.id==="photo1"
   &&j.generation_status==="blocked"),
 "dusre kind ka blocked barkarar");

console.log(n+"/"+n+" pass");

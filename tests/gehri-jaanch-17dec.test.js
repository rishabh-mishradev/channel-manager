"use strict";
/* Gehri jaanch MP3 Approval kadi (17 Dec): MP3-only card dikhe,
 hasMedia song_outputs.mp3 dekhe, preview job post bina bhi
 Approval mein aaye, job cleaner preview fields na giraye,
 badge bina-media READY na gine.
 Chalao: node tests/gehri-jaanch-17dec.test.js */
const fs=require("fs"),path=require("path"),vm=require("vm"),assert=require("assert");
function makeEl(){const el={children:[],dataset:{},style:{setProperty(){}},handlers:{},
 classList:{add(){},remove(){},toggle(){},contains:()=>false},textContent:"",innerHTML:"",
 value:"",hidden:false,scrollTop:0,scrollHeight:0,scrollLeft:0,clientWidth:300,offsetWidth:100,
 addEventListener(ev,fn){(el.handlers[ev]=el.handlers[ev]||[]).push(fn);},
 appendChild(c){el.children.push(c);return c;},querySelectorAll:()=>[],querySelector:()=>null,
 getBoundingClientRect:()=>({width:100,height:40,left:0,top:0}),focus(){},remove(){},
 scrollTo(){},closest:()=>null,matches:()=>false,reset(){}};return el;}
const store=new Map(),els=new Map();
const sandbox={console,setTimeout,clearTimeout,Date,JSON,Math,Promise,URL,AbortController,
 performance:{now:()=>0},requestAnimationFrame:()=>0,cancelAnimationFrame:()=>{},
 matchMedia:()=>({matches:true}),addEventListener(){},confirm:()=>true,prompt:()=>null,
 fetch:async()=>({ok:true,status:200,json:async()=>[]}),navigator:{onLine:true},
 FormData:class{constructor(t){this.m=t._fields||{};}get(k){return this.m[k];}},
 localStorage:{getItem:k=>store.has(k)?store.get(k):null,
  setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)},
 document:{body:makeEl(),hidden:false,
  getElementById:id=>{if(!els.has(id))els.set(id,makeEl());return els.get(id);},
  createElement:()=>makeEl(),addEventListener(){},
  querySelectorAll:()=>[],querySelector:()=>null}};
sandbox.window=sandbox;sandbox.globalThis=sandbox;
const code=fs.readFileSync(path.join(__dirname,"..","app.js"),"utf8");
vm.runInNewContext(code+`
;globalThis.__t={hasMedia,songPackageHTML,previewJobs,previewJobCardsHTML,
 migrate,isPreviewReview,setDb:v=>{db=v;}};`,
 sandbox,{filename:"app.js"});
const t=sandbox.__t;
let pass=0;const fails=[];
const chk=(n,fn)=>{try{fn();pass++;console.log("PASS",n);}
 catch(e){fails.push(n);console.log("FAIL",n,"-",e.message);process.exitCode=1;}};

const mp3Post={id:"p1",title:"Gaana",preview_only:true,status:"MAKING",
 song_outputs:{mp3:{media_url:"https://x.example/gaana.mp3?token=1",
  sha256:"a".repeat(64),duration_sec:60}}};
chk("hasMedia MP3-only song_outputs dekhe",()=>{
 t.setDb({posts:[mp3Post],generation_jobs:[]});
 assert.strictEqual(t.hasMedia(mp3Post),true);
 assert.strictEqual(t.isPreviewReview(mp3Post),true);});
chk("songPackageHTML MP3-only card dikhaye",()=>{
 const html=t.songPackageHTML(mp3Post);
 assert.ok(html.includes("Gaana MP3"),html);
 assert.ok(html.includes("<audio"),html);});
chk("preview job post bina Approval card bane",()=>{
 const job={id:"job1",title:"Atka gaana",preview_only:true,
  generation_error:"vocal jaanch fail",
  song_outputs:{mp3:{media_url:"https://x.example/g.mp3?token=1",
   sha256:"b".repeat(64),duration_sec:60}}};
 t.setDb({posts:[],generation_jobs:[job]});
 assert.strictEqual(t.previewJobs().length,1);
 const html=t.previewJobCardsHTML();
 assert.ok(html.includes("Atka gaana"),html);
 assert.ok(html.includes("<audio"),html);});
chk("juda preview job dobara card na bane",()=>{
 const job={id:"job1",post_id:"p1",title:"Gaana",preview_only:true,
  song_outputs:{mp3:{media_url:"https://x.example/g.mp3?token=1"}}};
 t.setDb({posts:[mp3Post],generation_jobs:[job]});
 assert.strictEqual(t.previewJobs().length,0);});
chk("job cleaner preview fields bachaye",()=>{
 const db=t.migrate({posts:[],generation_jobs:[{id:"job1",
  preview_only:true,ready_blocked_wajah:"vocal",
  song_outputs:{mp3:{media_url:"https://x.example/g.mp3"}},
  approval_pending:{status:"pending"},fix_resume_count:1,
  resume_count:1,waiting_since:"2026-12-17T00:00:00Z"}]});
 const j=db.generation_jobs[0];
 assert.strictEqual(j.preview_only,true);
 assert.ok(j.song_outputs&&j.song_outputs.mp3);
 assert.ok(j.approval_pending);
 assert.strictEqual(j.fix_resume_count,1);});
chk("badge bina-media READY na gine (source)",()=>{
 assert.ok(code.includes('p.status==="READY"&&hasMedia(p)'));
 assert.ok(!code.includes('const ready = db.posts.filter(p=>p.status==="READY"||isPreviewReview(p))'));});
chk("app.js == deploy/app.js mirror",()=>{
 const dep=fs.readFileSync(path.join(__dirname,"..","deploy","app.js"),"utf8");
 assert.strictEqual(code,dep);});
console.log("pass",pass,"fail",fails.length);

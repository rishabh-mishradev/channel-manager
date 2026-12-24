"use strict";
/* Hissa C (24 Dec): C2 pronunciation approval UI + C45 Final OK
   code-raasta vyavhaar test. Live phone proof Rishabh parkhega. */
const fs=require("fs"),path=require("path"),vm=require("vm"),assert=require("assert");
function makeEl(){const el={children:[],dataset:{},style:{setProperty(){}},handlers:{},
 classList:{add(){},remove(){},toggle(){},contains:()=>false},textContent:"",innerHTML:"",
 value:"",hidden:false,scrollTop:0,scrollHeight:0,scrollLeft:0,clientWidth:300,offsetWidth:100,
 addEventListener(ev,fn){(el.handlers[ev]=el.handlers[ev]||[]).push(fn);},
 appendChild(c){el.children.push(c);return c;},querySelectorAll:()=>[],querySelector:()=>null,
 getBoundingClientRect:()=>({width:100,height:40,left:0,top:0}),focus(){},remove(){},
 scrollTo(){},closest:()=>null,matches:()=>false,reset(){}};return el;}
function loadApp(seedData){
 const store=new Map(),els=new Map();
 if(seedData)store.set("mgmtAppV1",JSON.stringify(seedData));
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
 vm.runInNewContext(code+`\n;globalThis.__t={pronunciationCard,approvePronunciation,togglePostingFinalOk,getDb:()=>db};`,
  sandbox,{filename:"app.js"});
 return{t:sandbox.__t,store,els};}

const seed={posts:[],generation_jobs:[{id:"snap-song-2026-W52",channel:"snap",
 generation_kind:"song",generation_status:"WAITING_FOR_LYRICS",
 song_wait_status:"WAITING_FOR_LYRICS",unknown_words:["zqxwv"],
 pronunciation_suggestions:{zqxwv:"ज़क़्सव"}}],
 pronunciation_approved:{purana:"पुराना"}};
const{t,store,els}=loadApp(seed);

// migrate mein approved map + unknown_words bache
assert.strictEqual(t.getDb().pronunciation_approved.purana,"पुराना");
assert.deepStrictEqual(t.getDb().generation_jobs[0].unknown_words,["zqxwv"]);

// card anjaan shabd + sujhav dikhata hai
const card=t.pronunciationCard();
assert.ok(card.includes("zqxwv")&&card.includes("ज़क़्सव"),"card mein shabd/sujhav nahi");

// approve: input se Devanagari, state save, job dobara queue
els.get("pron-zqxwv")||els.set("pron-zqxwv",makeEl());
els.get("pron-zqxwv").value="ज़क़्सव";
assert.strictEqual(t.approvePronunciation("zqxwv"),"ज़क़्सव");
assert.strictEqual(t.getDb().pronunciation_approved.zqxwv,"ज़क़्सव");
assert.strictEqual(t.getDb().generation_jobs[0].generation_status,"queued");
const saved=JSON.parse(store.get("mgmtAppV1"));
assert.strictEqual(saved.pronunciation_approved.zqxwv,"ज़क़्सव");

// galat (Roman) roop approve nahi hoga
els.set("pron-abc",makeEl());els.get("pron-abc").value="abc";
assert.strictEqual(t.approvePronunciation("abc"),null);

// C45: Final OK toggle state badalta hai, save hota hai
assert.strictEqual(t.getDb().postingFinalOk,false);
t.togglePostingFinalOk();
assert.strictEqual(t.getDb().postingFinalOk,true);
assert.strictEqual(JSON.parse(store.get("mgmtAppV1")).postingFinalOk,true);
t.togglePostingFinalOk();
assert.strictEqual(t.getDb().postingFinalOk,false);

console.log("hissaC-pronunciation-24dec: sab PASS");

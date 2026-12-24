"use strict";
/* Login-expire fix test (14 Dec; antim jod: C40 owner-only ke baad fixture mein user_id lazmi, asal login jaisa) — refresh single-flight, 401 retry, fail par saaf message.
 Chalao: node tests/auth-refresh.test.js (management_app folder se) */
const fs=require("fs"),path=require("path"),vm=require("vm"),assert=require("assert");
function makeEl(){const el={children:[],dataset:{},style:{setProperty(){}},handlers:{},
 classList:{add(){},remove(){},toggle(){},contains:()=>false},textContent:"",innerHTML:"",
 value:"",hidden:false,scrollTop:0,scrollHeight:0,scrollLeft:0,clientWidth:300,offsetWidth:100,
 addEventListener(ev,fn){(el.handlers[ev]=el.handlers[ev]||[]).push(fn);},
 appendChild(c){el.children.push(c);return c;},querySelectorAll:()=>[],querySelector:()=>null,
 getBoundingClientRect:()=>({width:100,height:40,left:0,top:0}),focus(){},remove(){},
 scrollTo(){},closest:()=>null,matches:()=>false,reset(){}};return el;}
function loadApp(seed,fetchStub){
 const store=new Map(Object.entries(seed||{})),els=new Map();
 const sandbox={console,setTimeout,clearTimeout,Date,JSON,Math,Promise,URL,AbortController,
  performance:{now:()=>0},requestAnimationFrame:()=>0,cancelAnimationFrame:()=>{},
  matchMedia:()=>({matches:true}),addEventListener(){},confirm:()=>true,prompt:()=>null,
  fetch:fetchStub,navigator:{onLine:true},
  FormData:class{constructor(t){this.m=t._fields||{};}get(k){return this.m[k];}},
  localStorage:{getItem:k=>store.has(k)?store.get(k):null,
   setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)},
  document:{body:makeEl(),hidden:false,
   getElementById:id=>{if(!els.has(id))els.set(id,makeEl());return els.get(id);},
   createElement:()=>makeEl(),addEventListener(){},
   querySelectorAll:()=>[],querySelector:()=>null}};
 sandbox.window=sandbox;sandbox.globalThis=sandbox;
 const code=fs.readFileSync(path.join(__dirname,"..","app.js"),"utf8");
 vm.runInNewContext(code+`\n;globalThis.__t={syncNow,ensureToken,refreshAuth,renderCloud,getDb:()=>db};`,
  sandbox,{filename:"app.js"});
 return{t:sandbox.__t,store,els};}
const cloud={mgmtCloud:JSON.stringify({url:"https://x.supabase.co",anon:"anon"})};
const auth=exp=>JSON.stringify({access_token:"old",refresh_token:"ref1",expiresAt:exp,email:"x@y.z",user_id:"u1"});
let pass=0;const pending=[];
const check=(n,fn)=>pending.push(async()=>{try{await fn();pass++;console.log("PASS",n);}
 catch(e){console.log("FAIL",n,"-",e.message);process.exitCode=1;}});
const has=(s,sub)=>assert.ok(String(s).includes(sub),`"${sub}" nahi mila: ${s}`);

check("expire token par sync pehle refresh karta hai, naya refresh_token save hota hai",async()=>{
 const calls=[];
 const fetchStub=async(url,o)=>{calls.push(url);
  if(String(url).includes("grant_type=refresh_token"))
   return{ok:true,status:200,json:async()=>({access_token:"new",refresh_token:"ref2",expires_in:3600})};
  if(o&&o.method==="POST")return{ok:true,status:201,json:async()=>[{id:"u1",data:{},updated_at:"2026-12-15T00:00:00.000Z"}]};
  return{ok:true,status:200,json:async()=>[]};};
 const{t,store}=loadApp({...cloud,mgmtAuth:auth(Date.now()-1000)},fetchStub);
 await t.syncNow();
 assert.strictEqual(calls.filter(u=>String(u).includes("refresh_token")).length,1);
 const saved=JSON.parse(store.get("mgmtAuth"));
 assert.strictEqual(saved.access_token,"new");
 assert.strictEqual(saved.refresh_token,"ref2");
 assert.ok(saved.expiresAt>Date.now()+3500000,"expiresAt ms mein sahi nahi");
});

check("ek saath 3 sync = refresh sirf 1 baar (purana token dobara nahi jata)",async()=>{
 let refreshes=0;
 const fetchStub=async(url,o)=>{await new Promise(r=>setTimeout(r,20));
  if(String(url).includes("grant_type=refresh_token")){refreshes++;
   return{ok:true,status:200,json:async()=>({access_token:"new",refresh_token:"ref2",expires_in:3600})};}
  if(o&&o.method==="POST")return{ok:true,status:201,json:async()=>[{id:"u1",data:{},updated_at:"2026-12-15T00:00:00.000Z"}]};
  return{ok:true,status:200,json:async()=>[]};};
 const{t}=loadApp({...cloud,mgmtAuth:auth(Date.now()-1000)},fetchStub);
 await Promise.all([t.syncNow(),t.syncNow(),t.syncNow()]);
 assert.strictEqual(refreshes,1,"refresh "+refreshes+" baar gaya — session marega");
});

check("REST 401 par force-refresh karke ek retry, sync ho jata hai",async()=>{
 let gets=0,refreshes=0;
 const fetchStub=async(url,o)=>{
  if(String(url).includes("grant_type=refresh_token")){refreshes++;
   return{ok:true,status:200,json:async()=>({access_token:"new",refresh_token:"ref2",expires_in:3600})};}
  if(o&&o.method==="POST")return{ok:true,status:201,json:async()=>[{id:"u1",data:{},updated_at:"2026-12-15T00:00:00.000Z"}]};
  /* C40: user row khaali ho toh legacy migration-read ka ek GET
     aur jata hai — 401-retry ginati sirf user-row GET par. */
  if(String(url).indexOf("id=eq.rishabh")>=0)return{ok:true,status:200,json:async()=>[]};
  gets++;return gets===1?{ok:false,status:401,json:async()=>[]}
   :{ok:true,status:200,json:async()=>[]};};
 const{t,els}=loadApp({...cloud,mgmtAuth:auth(Date.now()+3600000)},fetchStub);
 await t.syncNow();
 assert.strictEqual(refreshes,1);assert.strictEqual(gets,2);
 has(els.get("toast").textContent,"Sync ho gaya");
});

check("refresh fail (400) par purana login saaf, saaf expire message",async()=>{
 const fetchStub=async url=>{
  if(String(url).includes("grant_type=refresh_token"))
   return{ok:false,status:400,json:async()=>({error:"invalid_grant"})};
  return{ok:true,status:200,json:async()=>[]};};
 const{t,store,els}=loadApp({...cloud,mgmtAuth:auth(Date.now()-1000)},fetchStub);
 await t.syncNow();
 assert.ok(!store.has("mgmtAuth"),"mara login store mein pada hai");
 has(els.get("toast").textContent,"Login expire ho gaya hai");
 has(els.get("toast").textContent,"dobara Cloud login karo");
});

check("refresh net-fail par login nahi udta, dobara login nahi mangta",async()=>{
 const fetchStub=async()=>{throw new Error("net nahi");};
 const{t,store,els}=loadApp({...cloud,mgmtAuth:auth(Date.now()-1000)},fetchStub);
 await t.syncNow();
 assert.ok(store.has("mgmtAuth"),"net fail par login uda diya");
 has(els.get("toast").textContent,"dobara login ki zaroorat nahi");
});

check("REST 403 par login expire nahi bolta, permission wala saaf message deta hai",async()=>{
 /* GET par 403 */
 const getStub=async()=>({ok:false,status:403,json:async()=>[]});
 const a=loadApp({...cloud,mgmtAuth:auth(Date.now()+3600000)},getStub);
 await a.t.syncNow();
 has(a.els.get("toast").textContent,"Sync server ne roka (403)");
 has(a.els.get("toast").textContent,"login theek hai, permission jaancho");
 assert.ok(!a.els.get("toast").textContent.includes("expire"),"403 par expire bola");
 /* POST par 403 */
 const postStub=async(url,o)=>(o&&o.method==="POST")
  ?{ok:false,status:403,json:async()=>[]}
  :{ok:true,status:200,json:async()=>[]};
 const b=loadApp({...cloud,mgmtAuth:auth(Date.now()+3600000)},postStub);
 await b.t.syncNow();
 has(b.els.get("toast").textContent,"Sync server ne roka (403)");
 assert.ok(!b.els.get("toast").textContent.includes("expire"),"POST 403 par expire bola");
});

(async()=>{for(const fn of pending)await fn();
 console.log(`\nKul PASS: ${pass}${process.exitCode?" (kuch FAIL hai)":" — sab pass"}`);
 process.exit(process.exitCode||0);})();

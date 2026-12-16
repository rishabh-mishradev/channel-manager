"use strict";
/* 16 Dec 2026 do rukawat test:
   1) Sync 400 har baar — payload mein \u0000 (malformed-field sentinel)
      ya akela surrogate (emoji slice se tooti jodi) ho toh Postgres
      jsonb 400 deta hai. Fake server wahi vyavhaar karta hai: ganda
      body = 400, saaf body = safal. 400 par server ka asal message
      toast + sync-state mein dikhna chahiye.
   2) Chotu generic jawab — mushkil sawal ("upload karna hai toh title
      mein kya karo...") post-guard mein fans kar backend worker tak
      jaata hi nahi tha. Sawal backend ko jaye, asal aadesh par hi
      guard lage.
   Chalao: node tests/sync400-chotu-guard-16dec.test.js */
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
 vm.runInNewContext(code+`\n;globalThis.__t={syncNow,botAnswer,postGuard,sanitizeSyncPayload,loadAIQueue,loadQueue,getDb:()=>db};`,
  sandbox,{filename:"app.js"});
 return{t:sandbox.__t,store,els};}
const clone=v=>JSON.parse(JSON.stringify(v));
/* Postgres jsonb jaisa nakhra: body mein \u0000 ya akela surrogate
   escape ho toh 400, warna normal PostgREST vyavhaar. */
const GANDA=/\\u0000|\\ud[89ab][0-9a-f]{2}(?!\\ud[cdef][0-9a-f]{2})|(?<!\\ud[89ab][0-9a-f]{2})\\ud[cdef][0-9a-f]{2}/i;
function fakeServer(row,opts){
 const srv={row:row?clone(row):null,calls:[],opts:opts||{}};
 srv.fetch=async(url,init)=>{
  const u=new URL(String(url)),method=(init&&init.method)||"GET";
  const rawBody=(init&&init.body)||"";
  srv.calls.push({method,url:String(url),rawBody});
  const reply=(status,data)=>({ok:status<300,status,
   json:async()=>clone(data),text:async()=>JSON.stringify(data)});
  if(method==="GET"){
   const id=(u.searchParams.get("id")||"").replace(/^eq\./,"");
   return reply(200,srv.row&&srv.row.id===id?[srv.row]:[]); }
  if(srv.opts.hamesha400) return reply(400,{code:"22P05",
   message:"unsupported Unicode escape sequence",
   details:"\\u0000 cannot be converted to text",hint:null});
  if(GANDA.test(rawBody)) return reply(400,{code:"22P05",
   message:"unsupported Unicode escape sequence",
   details:"\\u0000 cannot be converted to text",hint:null});
  const body=JSON.parse(rawBody);
  if(method==="POST"){
   if(srv.row&&srv.row.id===body.id) return reply(201,[]);
   srv.row={id:body.id,data:body.data,updated_at:body.updated_at};
   return reply(201,[srv.row]); }
  if(method==="PATCH"){
   const id=(u.searchParams.get("id")||"").replace(/^eq\./,"");
   const tok=(u.searchParams.get("updated_at")||"").replace(/^eq\./,"");
   if(!srv.row||srv.row.id!==id||srv.row.updated_at!==tok) return reply(200,[]);
   srv.row={id,data:body.data,updated_at:body.updated_at};
   return reply(200,[srv.row]); }
  return reply(405,[]); };
 return srv; }
const baseDb=over=>({posts:[{id:"p1",channel:"snap",title:"Purana title",status:"IDEA"}],
 replies:[],trends:[],shayari:[],paused:{},usage:{},
 generation_jobs:[],noveltyLedger:[],assetRegistry:[],postingFinalOk:false,
 updatedAt:"2026-12-15T05:00:00.000Z",...(over||{})});
const seedFor=(local,baseline,baseSnap)=>({
 mgmtCloud:JSON.stringify({url:"https://x.supabase.co",anon:"anon"}),
 mgmtAuth:JSON.stringify({access_token:"tok",refresh_token:"ref",
  expiresAt:Date.now()+3600e3,email:"a@b.c",user_id:"user-1"}),
 mgmtAppV1:JSON.stringify(local),
 ...(baseline?{mgmtSyncBaseline:JSON.stringify(baseline)}:{}),
 ...(baseSnap?{mgmtSyncBase:JSON.stringify(baseSnap)}:{})});
/* Ganda local data: akela surrogate title mein, sentinel script mein,
   galat scheduleTime (migrate sentinel banayega), sahi emoji caption
   mein, photo_post job mein akela low surrogate, ajnabi key mein \0. */
function gandaLocal(){
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 local.posts[0].title="Title \uD83D akela surrogate";
 local.posts[0].script="\ufeff\0malformed-field";
 local.posts[0].caption="Sahi emoji \uD83D\uDD25 barkarar";
 local.posts[0].scheduleTime="9:00";
 local.generation_jobs=[{id:"j1",post_id:"p1",channel:"snap",
  title:"Photo post \uDD25 akela low",status:"queued",
  generation_status:"queued",generation_kind:"photo_post"}];
 local.nightlyNote="ajnabi key \0 aur \uD83D akela";
 return local; }

let pass=0;const pending=[];
const check=(n,fn)=>pending.push(async()=>{try{await fn();pass++;console.log("PASS",n);}
 catch(e){console.log("FAIL",n,"-",e.message);process.exitCode=1;}});

check("sanitizeSyncPayload unit: \\0/akela surrogate saaf, sahi emoji jodi barkarar, key bhi saaf",async()=>{
 const{t}=loadApp({},async()=>{throw new Error("net nahi");});
 const out=t.sanitizeSyncPayload({a:"x\0y",b:"\uD83D\uDD25",c:"\uD83D",d:"\uDD25",
  e:["\uD83D\uDD25","\0"], "k\0ey":{f:"\uD83Dx"}});
 assert.strictEqual(out.a,"x\ufffdy");
 assert.strictEqual(out.b,"\uD83D\uDD25","sahi emoji jodi toot gayi");
 assert.strictEqual(out.c,"\ufffd"); assert.strictEqual(out.d,"\ufffd");
 assert.deepStrictEqual(out.e,["\uD83D\uDD25","\ufffd"]);
 assert.strictEqual(out["k\ufffdey"].f,"\ufffdx");
 assert.ok(!GANDA.test(JSON.stringify(out)),"sanitize ke baad bhi ganda escape hai");
});

check("sync PATCH: ganda data sanitize hokar jaye, 400 na aaye, local sentinel barkarar",async()=>{
 const cloud=baseDb();
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"2026-12-15T05:00:00.123456+00:00"});
 const{t,els}=loadApp(seedFor(gandaLocal(),
  {local:cloud.updatedAt,cloud:cloud.updatedAt},
  {rowId:"user-1",token:"2026-12-15T05:00:00.123456+00:00",data:cloud}),srv.fetch);
 await t.syncNow();
 const patch=srv.calls.find(c=>c.method==="PATCH");
 assert.ok(patch,"PATCH gaya hi nahi");
 assert.ok(!GANDA.test(patch.rawBody),"wire body mein ab bhi \\u0000/akela surrogate hai");
 assert.strictEqual(srv.row.data.posts[0].title,"Title \ufffd akela surrogate");
 assert.strictEqual(srv.row.data.posts[0].caption,"Sahi emoji \uD83D\uDD25 barkarar");
 assert.strictEqual(srv.row.data.generation_jobs[0].generation_kind,"photo_post",
  "photo_post queue backend tak nahi gayi");
 assert.ok(els.get("toast").textContent.includes("Sync ho gaya"),els.get("toast").textContent);
 assert.ok(String(t.getDb().posts[0].script).includes("\0"),
  "local sentinel ud gaya — approval fail-closed kamzor hua");
});

check("sync POST (nayi row): ganda data sanitize hokar insert ho",async()=>{
 const srv=fakeServer(null);
 const{t}=loadApp(seedFor(gandaLocal(),null,null),srv.fetch);
 await t.syncNow();
 const post=srv.calls.find(c=>c.method==="POST");
 assert.ok(post,"POST gaya hi nahi");
 assert.ok(!GANDA.test(post.rawBody),"wire body ganda hai");
 assert.ok(srv.row&&srv.row.id==="user-1","row bani hi nahi (400 atka?)");
});

check("sync 400 par server ka asal message toast + sync-state mein dikhe",async()=>{
 const cloud=baseDb();
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-1"},{hamesha400:true});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 const{t,store,els}=loadApp(seedFor(local,
  {local:cloud.updatedAt,cloud:cloud.updatedAt},
  {rowId:"user-1",token:"tok-1",data:cloud}),srv.fetch);
 await t.syncNow();
 const toast=els.get("toast").textContent;
 assert.ok(toast.includes("400"),toast);
 assert.ok(toast.includes("unsupported Unicode escape sequence"),
  "server message toast mein nahi: "+toast);
 const st=JSON.parse(store.get("mgmtSyncState"));
 assert.strictEqual(st.ok,false);
 assert.ok(st.msg.includes("unsupported Unicode escape sequence"),
  "sync-state mein jad nahi: "+st.msg);
});

check("Chotu: asal post/upload aadesh par guard barkarar, queue/AI mein nahi",async()=>{
 const{t}=loadApp({},async()=>{throw new Error("net nahi");});
 for(const boli of ["post kardo","post karna hai","reel daal do","upload kardo",
   "reel post kar do abhi","kya tum reel post kar doge?"]){
  const a=t.botAnswer(boli);
  assert.ok(a.includes("khud post/upload nahi karta"),boli+" par guard nahi laga: "+a); }
 assert.strictEqual(t.loadQueue().length,0);
 assert.strictEqual(t.loadAIQueue().length,0);
});

check("Chotu: mushkil sawal generic guard mein na fanse, backend worker tak jaye",async()=>{
 const backendCalls=[];
 const fetchStub=async(url,init)=>{
  backendCalls.push({url:String(url),body:init&&init.body,
   headers:init&&init.headers});
  return {ok:true,status:200,
   json:async()=>({answer:"Title mein pehle 3 shabd hook rakho.",provider:"test-ai"}),
   text:async()=>""}; };
 const{t}=loadApp({mgmtAuth:JSON.stringify({access_token:"tok-test",
  refresh_token:"ref",expiresAt:Date.now()+3600e3,
  email:"a@b.c",user_id:"user-1"})},fetchStub);
 const sawal="YouTube par video upload karna hai toh title aur thumbnail mein kya karo ki CTR aur retention dono badhein, strategy samjhao?";
 const a=t.botAnswer(sawal);
 assert.ok(!a.includes("khud post/upload nahi karta"),"sawal guard mein fansa: "+a);
 assert.ok(a.includes("smart AI router"),"backend route ka jawab nahi: "+a);
 assert.strictEqual(backendCalls.length,1,"backend worker ko call hi nahi gayi");
 assert.ok(backendCalls[0].url.includes("workers.dev"),backendCalls[0].url);
 assert.ok(JSON.parse(backendCalls[0].body).question===sawal,"sawal backend tak pura nahi gaya");
 assert.strictEqual(backendCalls[0].headers.Authorization,"Bearer tok-test",
  "Authorization header backend tak nahi gaya");
 await new Promise(r=>setTimeout(r,30));
 const q=t.loadAIQueue();
 assert.ok(q.length&&q[0].status==="answered","backend jawab queue mein nahi aaya: "+JSON.stringify(q));
});

check("Chotu: sawal wali post baat guard nahi, aadesh-sawal mix bhi nahi",async()=>{
 const{t}=loadApp({},async()=>({ok:true,status:200,
  json:async()=>({answer:"jawab",provider:"test-ai"}),text:async()=>""}));
 for(const boli of [
   "post kab karna hai, timing kya sahi rahegi?",
   "abhi post karna hai par title kya rakhu ki views badhein?",
   "post karna hai, views kaise badhenge aur retention kyun gir raha hai, samjhao"]){
  const a=t.botAnswer(boli);
  assert.ok(!a.includes("khud post/upload nahi karta"),boli+" guard mein fansa: "+a); }
});

(async()=>{ for(const fn of pending) await fn();
 console.log("\n"+pass+"/"+pending.length+" pass");
 process.exit(process.exitCode||0); })();

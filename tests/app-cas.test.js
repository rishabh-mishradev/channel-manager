"use strict";
/* App-side CAS test (15 Dec 2026) — fake PostgREST asal CAS vyavhaar ke
   saath: PATCH updated_at filter match ho tabhi likhe, warna zero row.
   Koi asal network nahi. Chalao: node tests/app-cas.test.js */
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
 vm.runInNewContext(code+`\n;globalThis.__t={syncNow,casRebase,casNextToken,migrate,getDb:()=>db};`,
  sandbox,{filename:"app.js"});
 return{t:sandbox.__t,store,els};}

/* Fake PostgREST: ek row, asal CAS filter vyavhaar.
   hooks.onWrite(server, method) har likhai se pehle chalta hai —
   nightly/dusre writer ki beech-wali likhai yahin se ghusti hai. */
function fakeServer(row,hooks){
 const srv={row:row?JSON.parse(JSON.stringify(row)):null,calls:[],hooks:hooks||{}};
 srv.fetch=async(url,opts)=>{
  const u=new URL(String(url)),method=(opts&&opts.method)||"GET";
  const body=opts&&opts.body?JSON.parse(opts.body):null;
  srv.calls.push({method,url:String(url),prefer:(opts&&opts.headers&&opts.headers.Prefer)||"",body});
  const reply=(status,data)=>({ok:status<300,status,json:async()=>JSON.parse(JSON.stringify(data))});
  if(method==="GET"){
   const id=(u.searchParams.get("id")||"").replace(/^eq\./,"");
   return reply(200,srv.row&&srv.row.id===id?[srv.row]:[]); }
  if(srv.hooks.onWrite) srv.hooks.onWrite(srv,method);
  if(method==="POST"){ /* insert-if-absent */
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
const clone=v=>JSON.parse(JSON.stringify(v));
const baseDb=over=>({posts:[{id:"p1",channel:"snap",title:"Purana title",status:"IDEA"}],
 replies:[],trends:[],shayari:[],paused:{},usage:{Groq:{calls:2,last:"2026-12-14T10:00:00.000Z"}},
 generation_jobs:[{id:"j1",post_id:"p1",channel:"snap",title:"Job",status:"queued",generation_status:"queued"}],
 noveltyLedger:[],assetRegistry:[],postingFinalOk:false,
 updatedAt:"2026-12-15T05:00:00.000Z",...(over||{})});
const seedFor=(local,baseline,baseSnap)=>({
 mgmtCloud:JSON.stringify({url:"https://x.supabase.co",anon:"anon"}),
 mgmtAuth:JSON.stringify({access_token:"tok",refresh_token:"ref",
  expiresAt:Date.now()+3600e3,email:"a@b.c",user_id:"user-1"}),
 mgmtAppV1:JSON.stringify(local),
 ...(baseline?{mgmtSyncBaseline:JSON.stringify(baseline)}:{}),
 ...(baseSnap?{mgmtSyncBase:JSON.stringify(baseSnap)}:{})});
let pass=0;const pending=[];
const check=(n,fn)=>pending.push(async()=>{try{await fn();pass++;console.log("PASS",n);}
 catch(e){console.log("FAIL",n,"-",e.message);process.exitCode=1;}});

check("CAS PATCH token filter ke saath, blind merge-duplicates kabhi nahi",async()=>{
 const cloud=baseDb(); const srv=fakeServer({id:"user-1",data:cloud,updated_at:"2026-12-15T05:00:00.123456+00:00"});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 local.posts[0].title="Naya title";
 const{t,store}=loadApp(seedFor(local,{local:cloud.updatedAt,cloud:cloud.updatedAt},
  {rowId:"user-1",token:"2026-12-15T05:00:00.123456+00:00",data:cloud}),srv.fetch);
 await t.syncNow();
 const patch=srv.calls.find(c=>c.method==="PATCH");
 assert.ok(patch,"PATCH gaya hi nahi: "+JSON.stringify(srv.calls.map(c=>c.method)));
 assert.ok(decodeURIComponent(patch.url).includes("updated_at=eq.2026-12-15T05:00:00.123456+00:00"),patch.url);
 assert.ok(!srv.calls.some(c=>c.prefer.includes("merge-duplicates")),"blind upsert gaya");
 assert.strictEqual(srv.row.data.posts[0].title,"Naya title");
 const snap=JSON.parse(store.get("mgmtSyncBase"));
 assert.strictEqual(snap.token,srv.row.updated_at,"base snapshot token nahi mila");
});

check("race: nightly beech mein likhe toh rebase, dono ka kaam bache, Final OK owner wala",async()=>{
 const cloud=baseDb();
 let raced=false;
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-1"},{onWrite:(s,method)=>{
  if(method==="PATCH"&&!raced){ raced=true;
   const d=clone(s.row.data);
   d.generation_jobs[0].generation_status="rendered";
   d.generation_jobs[0].media_url="https://cdn.example/reel.mp4";
   d.nightlyAnalytics={range:["2026-12-01","2026-12-15"]};
   d.updatedAt="2026-12-15T06:30:00.000Z";
   s.row={id:"user-1",data:d,updated_at:"tok-2"}; } }});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z",postingFinalOk:true});
 local.posts[0].title="Owner ka naya title";
 const{t}=loadApp(seedFor(local,{local:cloud.updatedAt,cloud:cloud.updatedAt},
  {rowId:"user-1",token:"tok-1",data:cloud}),srv.fetch);
 await t.syncNow();
 assert.strictEqual(srv.calls.filter(c=>c.method==="PATCH").length,2,"conflict ke baad retry nahi hua");
 assert.strictEqual(srv.row.data.posts[0].title,"Owner ka naya title","owner edit uda");
 assert.strictEqual(srv.row.data.generation_jobs[0].generation_status,"rendered","nightly status kuchla gaya");
 assert.strictEqual(srv.row.data.generation_jobs[0].media_url,"https://cdn.example/reel.mp4");
 assert.ok(srv.row.data.nightlyAnalytics,"nightlyAnalytics uda");
 assert.strictEqual(srv.row.data.postingFinalOk,true,"owner Final OK nahi bacha");
});

check("persistent takraav: 1+3 koshish, phir likhai ruke, cloud kuchla nahi",async()=>{
 const cloud=baseDb(); let n=0;
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-0"},{onWrite:(s,method)=>{
  if(method==="PATCH"){ n++; s.row={...s.row,updated_at:"tok-"+n}; } }});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 local.posts[0].title="Local wala";
 const{t,els}=loadApp(seedFor(local,{local:cloud.updatedAt,cloud:cloud.updatedAt},
  {rowId:"user-1",token:"tok-0",data:cloud}),srv.fetch);
 await t.syncNow();
 assert.strictEqual(srv.calls.filter(c=>c.method==="PATCH").length,4,"bounded retry nahi");
 assert.strictEqual(srv.row.data.posts[0].title,"Purana title","cloud kuchla gaya");
 assert.strictEqual(t.getDb().posts[0].title,"Local wala","local data uda");
 assert.ok(els.get("toast").textContent.includes("takraav"),els.get("toast").textContent);
});

check("row na ho toh insert-if-absent; race insert par rebase, dusri row kuchli nahi",async()=>{
 const srv=fakeServer(null);
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 const{t}=loadApp(seedFor(local,null,null),srv.fetch);
 await t.syncNow();
 assert.ok(srv.calls.some(c=>c.method==="POST"&&c.prefer.includes("ignore-duplicates")));
 assert.strictEqual(srv.row.id,"user-1");
 /* race insert */
 let raced=false;
 const srv2=fakeServer(null,{onWrite:(s,method)=>{
  if(method==="POST"&&!raced){ raced=true;
   const d=baseDb({updatedAt:"2026-12-15T05:30:00.000Z"});
   d.posts.push({id:"p2",channel:"snap",title:"Dusre device ka",status:"IDEA"});
   s.row={id:"user-1",data:d,updated_at:"tok-race"}; } }});
 const local2=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 local2.posts[0].title="Is device ka";
 const app2=loadApp(seedFor(local2,null,null),srv2.fetch);
 await app2.t.syncNow();
 const titles=srv2.row.data.posts.map(p=>p.title);
 assert.ok(titles.includes("Dusre device ka"),"race row kuchli gayi: "+titles);
 assert.ok(titles.includes("Is device ka"),"local edit uda: "+titles);
});

check("dono taraf badlaav + base snapshot: cloud naya ho tab bhi local kaam jod kar push",async()=>{
 const base=baseDb();
 const cloud=clone(base); cloud.updatedAt="2026-12-15T07:00:00.000Z";
 cloud.generation_jobs[0].generation_status="rendered";
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-cloud"});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 local.posts[0].title="Local edit jo udna nahi chahiye";
 const{t}=loadApp(seedFor(local,{local:base.updatedAt,cloud:base.updatedAt},
  {rowId:"user-1",token:"tok-base",data:base}),srv.fetch);
 await t.syncNow();
 assert.strictEqual(srv.row.data.posts[0].title,"Local edit jo udna nahi chahiye");
 assert.strictEqual(srv.row.data.generation_jobs[0].generation_status,"rendered");
 assert.strictEqual(t.getDb().posts[0].title,"Local edit jo udna nahi chahiye");
});

check("postingFinalOk: local toggle na badla ho toh cloud owner wala bache; badla ho toh local",async()=>{
 const base=baseDb({postingFinalOk:true});
 const cloud=clone(base); cloud.updatedAt="2026-12-15T07:00:00.000Z";
 cloud.nightlyAnalytics={range:["a","b"]};
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-c"});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z",postingFinalOk:true});
 local.posts[0].title="Edit";
 const{t}=loadApp(seedFor(local,{local:base.updatedAt,cloud:base.updatedAt},
  {rowId:"user-1",token:"tok-b",data:base}),srv.fetch);
 await t.syncNow();
 assert.strictEqual(srv.row.data.postingFinalOk,true);
 /* owner ne is device par band kiya, cloud par abhi true hai */
 const srv2=fakeServer({id:"user-1",data:clone(cloud),updated_at:"tok-c"});
 const local2=baseDb({updatedAt:"2026-12-15T06:00:00.000Z",postingFinalOk:false});
 const app2=loadApp(seedFor(local2,{local:base.updatedAt,cloud:base.updatedAt},
  {rowId:"user-1",token:"tok-b",data:base}),srv2.fetch);
 await app2.t.syncNow();
 assert.strictEqual(srv2.row.data.postingFinalOk,false,"owner ka band karna nahi bacha");
});

check("cloud ka anjaan key push mein bache (migrate whitelist se nahi ude)",async()=>{
 const cloud=baseDb({updatedAt:"2026-12-15T05:00:00.000Z",nightlyFutureKey:{x:1}});
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-1"});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 const{t}=loadApp(seedFor(local,null,null),srv.fetch);
 await t.syncNow();
 assert.deepStrictEqual(srv.row.data.nightlyFutureKey,{x:1});
});

check("malformed PATCH jawab: fail-closed, andha retry nahi",async()=>{
 const cloud=baseDb();
 const calls=[];
 const fetchStub=async(url,opts)=>{ const m=(opts&&opts.method)||"GET"; calls.push(m);
  if(m==="GET") return{ok:true,status:200,json:async()=>[{id:"user-1",data:cloud,updated_at:"tok-1"}]};
  return{ok:true,status:200,json:async()=>({galat:true})}; };
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 const{t,els}=loadApp(seedFor(local,null,null),fetchStub);
 await t.syncNow();
 assert.strictEqual(calls.filter(m=>m==="PATCH").length,1);
 assert.ok(els.get("toast").textContent.includes("jawab samajh nahi"),els.get("toast").textContent);
});

check("pinned row gayab ho jaye toh dobara nahi banti, takraav fail",async()=>{
 const cloud=baseDb(); let raced=false;
 const srv=fakeServer({id:"user-1",data:cloud,updated_at:"tok-1"},{onWrite:(s,method)=>{
  if(method==="PATCH"&&!raced){ raced=true; s.row=null; } }});
 const local=baseDb({updatedAt:"2026-12-15T06:00:00.000Z"});
 const{t,els}=loadApp(seedFor(local,null,null),srv.fetch);
 await t.syncNow();
 assert.strictEqual(srv.row,null,"row chup-chaap dobara ban gayi");
 assert.ok(!srv.calls.some(c=>c.method==="POST"),"POST gaya");
 assert.ok(els.get("toast").textContent.includes("takraav"));
});

check("casRebase unit: usage delta, delete-vs-edit, nightly vs owner field",async()=>{
 const{t}=loadApp({},async()=>({ok:true,status:200,json:async()=>[]}));
 const notes=[];
 const base={usage:{Groq:{calls:2,last:"a"}},posts:[{id:"p1",title:"T",media_url:""}],
  generationQueue:[{id:"j9",status:"queued"}],updatedAt:"2026-12-15T05:00:00.000Z"};
 const local={usage:{Groq:{calls:5,last:"b"}},posts:[{id:"p1",title:"Owner title",media_url:""}],
  /* asal app mein queue migrate hokar generation_jobs mein hoti hai */
  generation_jobs:[{id:"j9",status:"queued"}],updatedAt:"2026-12-15T06:00:00.000Z"};
 const fresh={usage:{Groq:{calls:4,last:"c"}},posts:[{id:"p1",title:"T",media_url:"https://x/y.mp4"}],
  generationQueue:[{id:"j9",status:"queued"}],updatedAt:"2026-12-15T06:30:00.000Z"};
 const out=t.casRebase(base,local,fresh,notes);
 assert.strictEqual(out.usage.Groq.calls,7,"usage delta: fresh4 + (local5-base2)");
 assert.strictEqual(out.posts[0].title,"Owner title");
 assert.strictEqual(out.posts[0].media_url,"https://x/y.mp4");
 assert.ok(!("generationQueue" in out),"queue fold nahi hui");
 assert.ok(out.generation_jobs.some(j=>j.id==="j9"),"queue job uda");
 /* delete-vs-edit */
 const out2=t.casRebase({posts:[{id:"p1",title:"T"}]},{posts:[]},
  {posts:[{id:"p1",title:"Edited"}]},[]);
 assert.strictEqual(out2.posts.length,1,"delete-vs-edit mein edit uda");
 /* migrate postingFinalOk sakht true hi rakhe */
 assert.strictEqual(t.migrate({posts:[],postingFinalOk:true}).postingFinalOk,true);
 assert.strictEqual(t.migrate({posts:[],postingFinalOk:1}).postingFinalOk,false);
 /* token hamesha aage */
 assert.ok(t.casNextToken("2999-01-01T00:00:00.000Z")>"2999-01-01T00:00:00.000Z");
});

(async()=>{ for(const fn of pending) await fn();
 console.log(`\n${pass}/${pending.length} pass`);
 if(process.exitCode) console.log("KUCH FAIL HUA — upar dekho");
 process.exit(process.exitCode||0); })();

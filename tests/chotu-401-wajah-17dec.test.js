"use strict";
/* Chotu 401 wajah precise lane (17 Dec): worker error_code deta
 tha par app sirf code dikhata tha. Har code ki saaf Hinglish
 wajah + kya karna hai, 160 cap ke andar.
 Chalao: node tests/chotu-401-wajah-17dec.test.js */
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
vm.runInNewContext(code+`\n;globalThis.__t={chotuAuthWajah};`,
 sandbox,{filename:"app.js"});
const w=sandbox.__t.chotuAuthWajah;
let pass=0;const fails=[];
const chk=(n,fn)=>{try{fn();pass++;console.log("PASS",n);}
 catch(e){fails.push(n);console.log("FAIL",n,"-",e.message);process.exitCode=1;}};
const has=(s,sub)=>assert.ok(String(s).includes(sub),`"${sub}" nahi mila: ${s}`);

chk("auth_no_token saaf wajah",()=>has(w("auth_no_token"),"dobara Cloud login"));
chk("auth_no_email saaf wajah",()=>has(w("auth_no_email"),"email"));
chk("auth_owner_mismatch galat account bole",()=>{
 has(w("auth_owner_mismatch"),"owner");has(w("auth_owner_mismatch"),"sahi account");});
chk("auth_unconfirmed confirm bole",()=>has(w("auth_unconfirmed"),"confirm"));
chk("supabase reject 401 wajah+status",()=>{
 has(w("auth_supabase_reject_401"),"401");has(w("auth_supabase_reject_401"),"login");});
chk("supabase reject 403 wajah+status",()=>has(w("auth_supabase_reject_403"),"403"));
chk("supabase reject 429 thodi der bole",()=>has(w("auth_supabase_reject_429"),"thodi der"));
chk("supabase reject anjaan status bhi wajah de",()=>{
 has(w("auth_supabase_reject_500"),"500");has(w("auth_supabase_reject_500"),"login");});
chk("config wajah login se alag bole",()=>{
 has(w("auth_config_missing"),"config");has(w("auth_config_missing"),"setup");
 has(w("auth_config_url"),"config");});
chk("network wajah net/thodi der bole",()=>{
 has(w("auth_network"),"network");has(w("auth_network_timeout"),"thodi der");
 has(w("auth_network_typeerror"),"network");});
chk("redirect/bad_response wajah de",()=>{
 has(w("auth_redirect_302"),"setup");has(w("auth_bad_response"),"thodi der");});
chk("anjaan code par khaali (purana code fallback chalega)",()=>{
 assert.strictEqual(w("auth_xyz"),"");assert.strictEqual(w(""),"");
 assert.strictEqual(w(undefined),"");});
chk("har wajah 160 cap ke andar (queue last_error)",()=>{
 for(const c of ["auth_no_token","auth_no_email","auth_owner_mismatch",
  "auth_unconfirmed","auth_supabase_reject_401","auth_supabase_reject_403",
  "auth_supabase_reject_429","auth_supabase_reject_500",
  "auth_config_missing","auth_config_url","auth_bad_response",
  "auth_network","auth_network_timeout","auth_redirect_302"])
  assert.ok(w(c).length<=160,c+" lambi: "+w(c).length);});
chk("app.js == deploy/app.js mirror",()=>{
 const dep=fs.readFileSync(path.join(__dirname,"..","deploy","app.js"),"utf8");
 assert.strictEqual(code,dep);});
console.log("pass",pass,"fail",fails.length);

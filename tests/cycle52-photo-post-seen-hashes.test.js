"use strict";
/* Cycle52 apply (16 Dec 2026): photoPostSeenHashes migrate +
   casRebase union. Chalao: node tests/cycle52-photo-post-seen-hashes.test.js */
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
 +"\n;globalThis.__t={casRebase,migrate};",sandbox,{filename:"app.js"});
const {casRebase,migrate}=sandbox.__t;
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const A="a".repeat(64),B="b".repeat(64),C="c".repeat(64);
let m=migrate({posts:[],photoPostSeenHashes:[A,"galat",A,B,123,"A".repeat(64)]});
assert.ok(eq(m.photoPostSeenHashes,[A,B]),"migrate sanitize+dedupe");
console.log("PASS migrate sanitize+dedupe");
m=migrate({posts:[]});
assert.ok(eq(m.photoPostSeenHashes,[]),"migrate absent -> []");
console.log("PASS migrate absent -> []");
let r=casRebase({photoPostSeenHashes:[A]},{photoPostSeenHashes:[A,B]},
 {photoPostSeenHashes:[A,C]},[]);
assert.ok(eq([...r.photoPostSeenHashes].sort(),[A,B,C].sort()),"casRebase union");
console.log("PASS casRebase union");
r=casRebase({},{},{},[]);
assert.ok(!("photoPostSeenHashes" in r),"absent-everywhere no key");
console.log("PASS casRebase absent-everywhere no key");
r=casRebase({},{photoPostSeenHashes:"galat"},{photoPostSeenHashes:[A]},[]);
assert.ok(eq(r.photoPostSeenHashes,[A]),"malformed side ignored");
console.log("PASS casRebase malformed side ignored, sahi bacha");
console.log("5/5 pass");

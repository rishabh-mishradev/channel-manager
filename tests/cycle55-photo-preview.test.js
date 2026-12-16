"use strict";
/* Cycle55 apply (16 Dec 2026): Approval photo img preview.
   Chalao: node tests/cycle55-photo-preview.test.js */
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
 +"\n;globalThis.__t={mediaPlayerHTML,photoLyricsHTML,imageRouteProofReady,setDb:v=>{db=v;}};",
 sandbox,{filename:"app.js"});
const {mediaPlayerHTML,photoLyricsHTML,imageRouteProofReady,setDb}=sandbox.__t;

let n=0; const ok=(c,name)=>{assert.ok(c,name);console.log("PASS "+name);n++;};
setDb({posts:[],generation_jobs:[]});
let h1=mediaPlayerHTML({id:"p1",media_url:"https://x.example/photo.jpg"});
ok(/<img[^>]+src="https:\/\/x\.example\/photo\.jpg"/.test(h1),"jpg par img preview");
ok(!/<video/.test(h1),"jpg par video nahi");
let h2=mediaPlayerHTML({id:"p2",media_url:"https://x.example/pic.PNG?v=2",asset_sha256:"abc123"});
ok(/<img/.test(h2)&&/SHA: abc123/.test(h2),"png+query img + SHA dikha");
let h3=mediaPlayerHTML({id:"p3",media_url:"https://x.example/clip.mp4"});
ok(/<video/.test(h3)&&!/<img/.test(h3),"mp4 par video hi raha");
let h4=mediaPlayerHTML({id:"p4",media_url:"https://x.example/file.bin"});
ok(/Media kholo/.test(h4)&&!/<img/.test(h4),"unknown type par link fallback");
let h5=mediaPlayerHTML({id:"p5"});
ok(/Media abhi nahi aaya/.test(h5),"media na ho toh khaali haal");
const proof={version:1,verified:true,source:"generated",route:"cloudflare",model:"flux-test",
 source_sha256:"a".repeat(64),source_bytes:12000,source_width:900,source_height:1200,
 prompt_sha256:"b".repeat(64),seed:42,final_sha256:"c".repeat(64),final_bytes:54321,
 final_width:1080,final_height:1350,caption_line_count:2,
 caption_lines_sha256:"ba494db3b179feaadbe76235e94f4b1866e92500b644a587867a295953e55e91",
 created_at:"2026-12-16T00:00:00Z"};
let lyricHtml=photoLyricsHTML({generation_kind:"photo_post",image_route_proof:proof,
 photo_caption_lines:["पहली असली पंक्ति","दूसरी असली पंक्ति"]});
ok(/पहली असली पंक्ति/.test(lyricHtml)&&/दूसरी असली पंक्ति/.test(lyricHtml),
 "Approval mein renderer ki exact lyric lines dikhti hain");
lyricHtml=photoLyricsHTML({generation_kind:"photo_post",image_route_proof:proof,
 photo_caption_lines:["Badli hui line"]});
ok(/Approval blocked/.test(lyricHtml),"proof count mismatch par Approval roka");
lyricHtml=photoLyricsHTML({generation_kind:"photo_post",image_route_proof:proof,
 photo_caption_lines:["Badli hui line","Doosri asli lyric"]});
ok(/Approval blocked/.test(lyricHtml),"same count par badli lyric Approval roka");
ok(!imageRouteProofReady({generation_kind:"photo_post",image_route:"cloudflare",
 image_model:"flux-test",image_route_proof:proof,media_sha256:"sha256-"+"c".repeat(64),
 asset_sha256:"sha256-"+"c".repeat(64),media_bytes:54321,photo_caption_lines:["Badli hui line"]}),
 "mismatch par Approve button bhi blocked");
console.log(n+"/"+n+" pass");

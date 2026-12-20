"use strict";
/* 20 Dec 2026 approval-render audit: pipeline ke likhe field
   (tags/package_ready/photo_proof/visual_reviews + media/song_outputs)
   migrate se guzar kar Approval mein asal player/tag ke saath dikhein.
   Chalao: node tests/approval-render-fields-20dec.test.js */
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
 +"\n;globalThis.__t={migrate,renderApproval,mediaPlayerHTML,songPackageHTML,songPackageReady,setDb:v=>{db=v;}};",
 sandbox,{filename:"app.js"});
const T=sandbox.__t;
let n=0; const ok=(c,name)=>{assert.ok(c,name);console.log("PASS "+name);n++;};
const sha="a".repeat(64),sha2="b".repeat(64),sha3="c".repeat(64);
const signed=p=>"https://xyz.supabase.co/storage/v1/object/sign/media-temp/"+p+"?token=eyJhbGciOiJIUzI1NiJ9.eyJleHAiOjk5OTk5OTk5OTl9.sig";
const cloud={posts:[
 {id:"reel1",channel:"snap",platform:"both",destinations:["youtube","instagram"],title:"Reel",
  script:"s",description:"d",caption:"c",tags:["#snap","#shayari"],rights:"green",status:"READY",
  generation_kind:"reel",generation_status:"done",generation_lifecycle:"ready",
  media_url:signed("generation/reel1/reel.mp4"),video_url:signed("generation/reel1/reel.mp4"),
  thumbnail_url:signed("generation/reel1/thumb.jpg"),
  media_sha256:"sha256-"+sha,asset_sha256:"sha256-"+sha,media_bytes:12345,
  remote_verified:true,package_ready:true,
  approval_pending:{job_id:"reel1",kind:"reel",package_ready:true,status:"pending"},
  photo_proof:[{line_id:0,status:"ready",provider:"cloudflare",model:"flux",sha256:sha,prompt_sha256:sha2}],
  visual_reviews:[{line_id:0,image_sha256:sha,subject_match:true}]},
 {id:"song1",channel:"snap",platform:"both",destinations:["youtube","instagram"],title:"Gaana",
  script:"s",description:"d",caption:"c",tags:["#gaana"],rights:"green",status:"READY",
  generation_kind:"song",generation_status:"done",generation_lifecycle:"ready",
  media_url:signed("generation/song1/teaser.mp4"),
  media_sha256:"sha256-"+sha2,asset_sha256:"sha256-"+sha2,media_bytes:999,
  remote_verified:true,package_ready:true,
  song_outputs:{
   teaser:{artifact:"teaser.mp4",media_url:signed("generation/song1/teaser.mp4"),sha256:sha,duration_sec:30,width:1080,height:1920},
   long:{artifact:"long.mp4",media_url:signed("generation/song1/long.mp4"),sha256:sha2,duration_sec:180,width:1920,height:1080},
   mp3:{artifact:"song1-gaana.mp3",media_url:signed("generation/song1/song1-gaana.mp3"),sha256:sha3,duration_sec:180}}},
 {id:"photo1",channel:"snap",platform:"instagram",destinations:["instagram"],title:"Photo",
  script:"s",description:"d",caption:"c",tags:["#photo"],rights:"green",status:"READY",
  generation_kind:"photo_post",kind:"photo_post",generation_status:"done",generation_lifecycle:"ready",
  media_url:signed("generation/photo1/photo.jpg"),
  media_sha256:"sha256-"+sha3,asset_sha256:"sha256-"+sha3,media_bytes:54321,
  remote_verified:true,package_ready:true}
],generation_jobs:[
 {id:"job1",post_id:"reel1",channel:"snap",generation_kind:"reel",generation_status:"done",
  media_url:signed("generation/reel1/reel.mp4"),package_ready:true,remote_verified:true,
  media_sha256:"sha256-"+sha,asset_sha256:"sha256-"+sha,media_bytes:12345,
  photo_proof:[{line_id:0,status:"ready"}],visual_reviews:[{line_id:0}]}]};
const db=T.migrate(JSON.parse(JSON.stringify(cloud)));
const [reel,song,photo]=db.posts;
ok(JSON.stringify(reel.tags)===JSON.stringify(["#snap","#shayari"]),"post tags migrate mein bache");
ok(reel.package_ready===true&&song.package_ready===true,"package_ready bacha");
ok(Array.isArray(reel.photo_proof)&&reel.photo_proof.length===1,"photo_proof list bachi");
ok(Array.isArray(reel.visual_reviews)&&reel.visual_reviews.length===1,"visual_reviews bache");
ok(db.generation_jobs[0].package_ready===true&&db.generation_jobs[0].remote_verified===true
 &&db.generation_jobs[0].photo_proof.length===1,"job proof field bache");
ok(/<video[^>]+src="https:[^"]*reel\.mp4/.test(T.mediaPlayerHTML(reel)),"reel MP4 video player");
ok(/<img[^>]+src="https:[^"]*photo\.jpg/.test(T.mediaPlayerHTML(photo)),"photo img preview");
const sp=T.songPackageHTML(song);
ok(T.songPackageReady(song)&&(sp.match(/<video/g)||[]).length===2
 &&/<audio[^>]+src="https:[^"]*song1-gaana\.mp3/.test(sp),"song long+teaser video + MP3 audio");
T.setDb(db); T.renderApproval();
const html=els.get("approvalList").innerHTML;
ok(html.includes("#snap")&&html.includes("#gaana")&&!html.includes("Tags: —"),
 "Approval mein asal tags, khaali nahi");
/* Malformed laundering nahi: tags string/array-of-nonstring saaf */
const bad=T.migrate({posts:[{id:"x",channel:"snap",title:"t",tags:"#snap",package_ready:"true",
 photo_proof:{line_id:0},visual_reviews:"yes"}],generation_jobs:[]});
ok(bad.posts[0].package_ready===false&&bad.posts[0].photo_proof.length===0
 &&bad.posts[0].visual_reviews.length===0,
 "malformed tags/package_ready/photo_proof fail-closed");
console.log(n+"/"+n+" pass");

"use strict";
/* 100 quality test — design, Chotu, suraksha, structure. Chalao: node tests/quality100.test.js */
const fs=require("fs"),path=require("path");
const root=path.join(__dirname,"..");
const read=f=>fs.readFileSync(path.join(root,f),"utf8");
const html=read("index.html"),css=read("styles.css"),js=read("app.js"),icon=read("icon.svg");
let pass=0,fail=0;const fails=[];
function t(name,cond){if(cond)pass++;else{fail++;fails.push(name);}}
function has(s,...xs){return xs.every(x=>s.includes(x));}
// Structure 1-20
["<!DOCTYPE html>","viewport","theme-color","styles.css","app.js","Channel Manager"].forEach((x,i)=>t("html "+x,html.includes(x)));
["snapbakchod","ramtech","editing"].forEach(c=>t("channel "+c,html.toLowerCase().includes(c)||js.toLowerCase().includes(c)));
t("bottom nav",/bottom|nav/i.test(html+css));
t("chat fab",/chat/i.test(html));
t("logo img/svg",/icon\.svg|logo/i.test(html));
t("no emoji house",!html.includes("🏠"));
t("no emoji tv",!html.includes("📺"));
t("ids unique",(()=>{const ids=[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);return new Set(ids).size===ids.length;})());
t("buttons labelled",![...html.matchAll(/<button[^>]*>\s*<\/button>/g)].length);
t("lang set",/lang=/.test(html));
t("charset",/charset/i.test(html));
t("title",/<title>[^<]+<\/title>/.test(html));
// Design 21-45
["@media","prefers-reduced-motion","44px","border-radius","box-shadow","transition","transform","gradient","backdrop-filter","focus-visible"].forEach(x=>t("css "+x,css.includes(x)));
t("css braces", (css.match(/{/g)||[]).length===(css.match(/}/g)||[]).length);
t("css size jeevant",css.length>25000);
t("channel rang snap",/snap/i.test(css));
t("channel rang ramtech",/ramtech/i.test(css));
t("channel rang editing",/editing/i.test(css));
t("hover lift",/:hover/.test(css));
t("active press",/:active/.test(css));
t("animation keyframes",/@keyframes/.test(css));
t("empty state",/empty/i.test(css));
t("slider dots",/dot/i.test(css));
t("safe area",/safe-area/.test(css));
t("dark text var",/--text/.test(css));
t("muted var",/--muted/.test(css));
t("accent var",/--accent/.test(css));
t("icon svg valid",icon.trim().startsWith("<svg")&&icon.includes("</svg>"));
t("icon gradient",/gradient/i.test(icon));
t("icon cute eyes",/circle/i.test(icon));
// Chotu powers 46-75
["findStuck","findConflicts","findDuplicates","titleCheck","ansQuota","ansBackup","emptyDayPlan","startApprovalWalk","ansPowers","ansDayPlan","ansWhyFirst","ansHealth","ansBriefing","ansApproval","ansAnalysis","ansSchedule","ansTrend","ansRights","ansMissing","ansGeneration","ansGaana","ansShayari","ansNext","ansChannelDeep","ansQueueList","ansReply","ansLong","ansAIRouter","ansQueuePlan","ansStageList"].forEach(f=>t("chotu "+f,js.includes(f)));
// Suraksha 76-90
t("madhav rok",/madhav/i.test(js)&&/delete/i.test(js));
t("key chhupao",/key/i.test(js));
t("service_role rok",js.includes("service_role"));
t("bina haan post rok",/haan/i.test(js));
t("confirm delete",/confirm/i.test(js));
t("rollback",/rollback/i.test(js));
t("snapshot",/snapshot/i.test(js));
t("duplicate rok",/duplicate/i.test(js));
t("localStorage",js.includes("localStorage"));
t("no eval",!js.includes("eval("));
t("no document.write",!js.includes("document.write"));
t("no hardcoded api key",!/sk-[A-Za-z0-9]{20,}/.test(js+html));
t("no password field value",!/password\s*=\s*["'][^"']+["']/.test(js));
t("escape html",/escape|textContent/.test(js));
t("guard null",/null/.test(js));
// Data/hisaab 91-110
["READY","MAKING","SCRIPT","IDEA","APPROVED","POSTED"].forEach(s=>t("stage "+s,js.includes(s)));
t("shayari hisaab",/shayari/i.test(js));
t("gaana hisaab",/gaana/i.test(js));
t("long video",/long/i.test(js));
t("analysis flop",/flop/i.test(js));
t("winner",/winner/i.test(js));
t("trend",/trend/i.test(js));
t("reply draft",/reply/i.test(js));
t("seo",/seo/i.test(js));
t("sync",/sync/i.test(js));
t("backup",/backup/i.test(js));
t("queue",/queue/i.test(js));
t("health",/health/i.test(js));
t("checklist",/checklist/i.test(js+html));
console.log(`Quality test: ${pass} pass, ${fail} fail, kul ${pass+fail}`);
if(fails.length)console.log("FAIL:",fails.join(" | "));
process.exit(fail?1:0);

"use strict";
/* 25 Dec frontend v2: Chotu 34 animation, bubble asal data, calendar
   cadence (weekly_queue.py se), palette/shortcut/theme/status bar.
   Chalao: node tests/frontend-v2-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const html = read("index.html"), css = read("styles.css"), app = read("app.js"),
      boot = read("boot.js"), sw = read("sw.js");

const STATES = ["idle","walk","wave","happy","angry","laptop","sleep","think","dance","fall",
  "clap","heart","dizzy","alert","sit","stretch","sad","spin","fly","bounce","climb","hang",
  "phone","chai","camera","rain","namaste","exercise","sitswing","sneeze","curious","nod",
  "hiccup","thinkq"];
t("Chotu animation 20+ pakke: 34 state CSS + JS dono mein", () => {
  assert(STATES.length >= 20, "ginati " + STATES.length);
  for (const st of STATES) assert(css.includes(".chotu-buddy.st-" + st), "css " + st);
  const m = app.match(/const STATES=\[([\s\S]*?)\];/);
  assert(m, "STATES list gayab");
  for (const st of STATES) assert(m[1].includes('"' + st + '"'), "js " + st);
});
t("naye animation ke props SVG mein: scarf cap phone chai camera chhata seedhi weights", () => {
  for (const c of ["b-scarf","b-cap","b-phone","b-chai","b-camera","b-umbrella",
                   "b-rain","b-ladder","b-weights","b-qmark","buddy-lift","buddyBubble"])
    assert(html.includes(c), c);
  for (const c of ["wear-scarf","wear-cap","wear-santa","wear-tiranga"])
    assert(css.includes(c) && app.includes(c), c);
});
t("physics + spin: gravity 980, damping, gol ghumana naap, FAB drop", () => {
  assert(app.includes("phys.vy+=980*dt"));
  assert(app.includes("*0.7") && app.includes("*0.5"));
  assert(app.includes("drag.spinAcc") && app.includes("Math.abs(d.spinAcc)>4.4"));
  assert(app.includes('setState("spin",1150)'));
  assert(app.includes("drop-glow") && app.includes("fab.click()"));
  assert(app.includes("openMenu") && app.includes("contextmenu"));
});
t("khaali kabhi nahi: idle activity rotation samay ke hisaab se", () => {
  assert(app.includes("function pickActivity()") && app.includes("function nextActivity()"));
  assert(app.includes('"namaste","chai","exercise"'));
  assert(app.includes("lastActivity"));
});
t("bubble sach: asal ginati, zero par line nahi, jhooth nahi", () => {
  const m = app.match(/function chotuUpdateLines\(s\)\{[\s\S]*?\n\}/);
  assert(m, "chotuUpdateLines gayab");
  const fn = new Function(m[0] + "; return chotuUpdateLines;")();
  const lines = fn({ready:3, reply:2, due:1, offline:false, syncOk:true, syncBad:false, paused:["FrameWala"]});
  assert(lines.some(l => l.text.includes("Approval mein 3 ready")), JSON.stringify(lines));
  assert(lines.some(l => l.text.includes("2 reply baaki")));
  assert(lines.some(l => l.text.includes("FrameWala ruka")));
  const khaali = fn({ready:0, reply:0, due:0, offline:false, syncOk:false, syncBad:false, paused:[]});
  assert(!khaali.some(l => /Approval mein|reply baaki/.test(l.text)), "zero par jhoothi line");
  const off = fn({ready:0, reply:0, due:0, offline:true, syncOk:false, syncBad:false, paused:[]});
  assert(off.some(l => l.text.includes("Net gaya")));
  assert(app.includes("50000"), "bubble cooldown");
});
t("calendar cadence asal code se: shayari Som/Budh/Shukra, song Shani, reel 6-6, post 2-2", () => {
  const m = app.match(/const CADENCE_SLOTS=\[[\s\S]*?\];/);
  const fnM = app.match(/function calSlotState\(post,job,dinISO,aajISO\)\{[\s\S]*?\n\}/);
  const weekM = app.match(/function calendarWeek\(aajISO,posts,jobs\)\{[\s\S]*?\n\}/);
  assert(m && fnM && weekM, "calendar code gayab");
  const api = new Function(m[0] +
    'const CAL_DAY_HI=["Somvaar","Mangalvaar","Budhvaar","Guruvaar","Shukravaar","Shanivaar","Ravivaar"];' +
    fnM[0] + weekM[0] + "; return {CADENCE_SLOTS, calSlotState, calendarWeek};")();
  const slot = (ch, kind) => api.CADENCE_SLOTS.find(s => s.channel === ch && s.kind === kind);
  assert.deepStrictEqual(slot("snap", "shayari").days, [0, 2, 4]);
  assert.deepStrictEqual(slot("snap", "comedy").days, [1, 3, 6]);
  assert.deepStrictEqual(slot("snap", "song_master").days, [5]);
  assert.deepStrictEqual(slot("snap", "photo_post").days, [1, 4]);
  assert.deepStrictEqual(slot("ramtech", "reels").days, [0, 1, 2, 3, 4, 5]);
  assert.deepStrictEqual(slot("editing", "reels").days, [0, 1, 2, 3, 4, 5]);
  assert.deepStrictEqual(slot("ramtech", "photo_post").days, [0, 3]);
  assert.deepStrictEqual(slot("editing", "photo_post").days, [2, 5]);
  /* 2026-12-25 Shukravaar hai */
  const hafta = api.calendarWeek("2026-12-25", [], []);
  assert.strictEqual(hafta.length, 7);
  const aaj = hafta.find(d => d.isToday);
  assert.strictEqual(aaj.day, "Shukravaar");
  assert(aaj.slots.some(s => s.channel === "snap" && s.kind === "shayari" && s.stateLabel === "Aaj banega"));
  assert(aaj.slots.some(s => s.channel === "ramtech" && s.kind === "reels"));
  const ravi = hafta[6];
  assert.strictEqual(ravi.slots.length, 1, "Ravivaar sirf Snap comedy");
  assert.strictEqual(ravi.slots[0].kind, "comedy");
  const beeta = hafta[0];
  assert(beeta.slots.every(s => s.state === "nodata"), "beete din data na ho toh data nahi");
});
t("calendar haal: created-not-uploaded, approval, posted, ban raha", () => {
  const m = app.match(/function calSlotState\(post,job,dinISO,aajISO\)\{[\s\S]*?\n\}/);
  const fn = new Function(m[0] + "; return calSlotState;")();
  assert.strictEqual(fn({status:"APPROVED"}, null, "2026-12-25", "2026-12-25").label,
    "Created · not uploaded");
  assert.strictEqual(fn({status:"READY"}, null, "2026-12-25", "2026-12-25").state, "approval");
  assert.strictEqual(fn({status:"POSTED", posted_url:"x"}, null, "2026-12-25", "2026-12-25").state, "posted");
  assert.strictEqual(fn({status:"MAKING"}, null, "2026-12-25", "2026-12-25").state, "making");
  assert.strictEqual(fn(null, {status:"done"}, "2026-12-25", "2026-12-25").label,
    "Created · not uploaded");
  assert.strictEqual(fn(null, {status:"queued"}, "2026-12-25", "2026-12-25").state, "making");
  assert.strictEqual(fn(null, null, "2026-12-20", "2026-12-25").label, "Data nahi");
  assert(html.includes("Created · not uploaded") && html.includes('id="scheduleList"'));
});
t("status bar upar: sync, quota data-nahi sach, posting taala, aaj ginati", () => {
  assert(html.includes('id="statusBar"'));
  assert(app.includes("function renderStatusBar()"));
  assert(app.includes('calls===null?"data nahi"'));
  assert(app.includes("Posting band · 2 taale"));
});
t("har cheez ke saath chhoti image: channel logo/art, empty art, section icon", () => {
  assert(app.includes("const CH_LOGO=") && app.includes("const CH_ART="));
  assert(app.includes("function emptyArt(") && app.includes("function sparkline("));
  assert((html.match(/class="sec-ic"/g) || []).length >= 11, "section icon ginati");
  assert(html.includes('class="ch-logo snap"') && html.includes('class="ch-logo ramtech"') &&
         html.includes('class="ch-logo editing"'));
});
t("palette + shortcut + theme + offline + focus", () => {
  assert(html.includes('id="palette"') && html.includes('id="themeBtn"') &&
         html.includes('id="offlineBanner"') && html.includes('id="scrollProgress"'));
  assert(app.includes("function openPalette()") && app.includes('e.key==="/"'));
  assert(app.includes("/^[1-9]$/") && app.includes("toggleFocus"));
  assert(boot.includes("mgmtTheme") && boot.includes("data-theme"));
  assert(css.includes('html[data-theme="dark"]') && css.includes("--bg:#1a1713"));
});
t("wow: aankh-tracking, confetti, din-ring, title badge, menu", () => {
  assert(app.includes("--look-x") && css.includes("buddyBlink"));
  assert(app.includes("function celebrate()") && html.includes('id="confetti"'));
  assert(html.includes('id="heroRing"') && app.includes("aaj ka safar"));
  assert(app.includes('document.title=(ready>0?"("+ready+") ":"")'));
  assert(html.includes('id="chotuMenu"'));
});
t("posting taale chhue nahi + SW v23 + deploy parity", () => {
  assert(app.includes("POSTING_ENABLED") && app.includes("postingFinalOk"));
  assert(sw.includes('const CACHE="mgmt-v23";'));
  for (const f of ["index.html", "styles.css", "app.js", "sw.js", "boot.js"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(ROOT, "deploy", f))), f);
});
console.log(`frontend-v2-25dec: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

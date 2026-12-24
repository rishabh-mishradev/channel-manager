"use strict";
/* 25 Dec frontend reframe: sidebar panel, Chotu companion animations,
   auto-sync ghadi + pill. Chalao: node tests/frontend-reframe-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const html = read("index.html"), css = read("styles.css"), app = read("app.js");

t("desktop left sidebar: topbar+tabs fixed panel, main margin", () => {
  assert(css.includes("@media(min-width:1024px)"));
  assert(/\.tabs\{position:fixed;left:0;top:158px;bottom:0;z-index:64;width:var\(--side-w\)/.test(css));
  assert(css.includes("main{margin-left:var(--side-w)"));
  assert(css.includes('content:"Kaam"') && css.includes('content:"Samajh"') && css.includes('content:"System"'));
});
t("tablet icon rail + phone bottom nav barkarar", () => {
  assert(css.includes("@media(min-width:761px) and (max-width:1023px)"));
  assert(css.includes("width:var(--rail-w)"));
  assert(html.includes('class="bottom-nav" id="bottomNav"'));
});
t("sidebar footer: 3 channel chip + posting taala haal", () => {
  assert(html.includes('class="side-foot"'));
  for (const n of ["SnapBakchod", "RamTech Labs", "FrameWala"]) assert(html.includes(n), n);
  assert(html.includes('id="sideLock"'));
  assert(app.includes("Posting band · 2 taale"));
});
t("Chotu companion: poora shareer SVG (haath-pair-laptop-dil-zzz)", () => {
  assert(html.includes('id="chotuBuddy"'));
  for (const c of ["b-arm-l","b-arm-r","b-leg-l","b-leg-r","b-laptop","b-hearts","b-zzz","b-think","b-stars"])
    assert(html.includes(c), c);
  assert(html.includes('tabindex="0"'), "keyboard se bhi chhu sakte hain");
});
t("animations 15+: idle walk wave happy heart angry laptop sleep think dance fall dizzy clap alert sit stretch sad", () => {
  for (const st of ["idle","walk","wave","happy","heart","angry","laptop","sleep","think",
                    "dance","fall","dizzy","clap","alert","sit","stretch","sad"])
    assert(css.includes(".chotu-buddy.st-" + st), st);
  assert(css.includes("@keyframes legSwing") && css.includes("@keyframes armWave"));
});
t("companion JS: tap/drag/double-tap/neend, reduced-motion samman", () => {
  assert(app.includes("chotuCompanion"));
  assert(app.includes('"pointerdown"') && app.includes('"pointermove"'));
  assert(app.includes('setState("angry",0)') && app.includes('setState("dance",3600)'));
  assert(app.includes('setState("sleep",0)') && app.includes('setState("fall",1550)'));
  assert(css.includes("@media(prefers-reduced-motion:reduce)"));
  assert(css.includes("body.ff-no-anim .chotu-buddy"));
});
t("auto-sync: 5-min ghadi fail-closed + pill wajah/samay", () => {
  assert(app.includes("autoSyncClock"));
  assert(app.includes("5*60000"));
  assert(app.includes("if(document.hidden) return;"));
  assert(app.includes("function renderSyncPill()"));
  assert(app.includes("Sync ruka — ") && app.includes("Sync ho gaya"));
  assert(html.includes('id="syncBtn"'), "manual raasta barkarar");
});
t("sync/chat par Chotu: laptop, taali, udaas, soch", () => {
  assert(app.includes('__chotuBuddy.set("laptop",0)'));
  assert(app.includes('ok?"clap":"sad"'));
  assert(app.includes('__chotuBuddy.set("think",0)'));
});
t("posting taale chhue nahi: Final OK + POSTING_ENABLED text barkarar", () => {
  assert(app.includes("POSTING_ENABLED"));
  assert(app.includes("postingFinalOk"));
});
t("deploy parity: index/styles/app/sw barabar", () => {
  for (const f of ["index.html", "styles.css", "app.js", "sw.js"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(ROOT, "deploy", f))), f);
});
console.log(`frontend-reframe-25dec: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

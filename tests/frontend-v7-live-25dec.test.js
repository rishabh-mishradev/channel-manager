"use strict";
/* Frontend v7 live (25 Dec raat) — Rishabh ka aadesh: purana khichidi
   frontend hatao, v7 preview same-to-same live par daalo.
   Ye test pin karta hai: preview ki dikhai (rail/sidebar/composer/
   Chotu 34/chotuAsk), sakht CSP (inline zero), asal live wiring
   (login/refresh/CAS Final OK/regen+generation queue), posting band,
   deploy parity, SW cache naya. Chalao: node tests/frontend-v7-live-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, ".."), DEPLOY = path.join(ROOT, "deploy");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const index = read("index.html"), app = read("app.js"),
      css = read("styles.css"), headers = read("_headers"), sw = read("sw.js");

t("preview dikhai: rail+sidebar+seg+composer", () => {
  for (const s of ['class="rail"', 'class="side"', 'class="seg"',
                   "Nayi reel banao", "Chotu se bolo", "Aaj ka hisaab",
                   "Posting band"])
    assert(index.includes(s), s);
  assert(css.includes("--green:#6da34d"), "leaf-green");
  assert(css.includes("--bg:#f7f7f5"), "off-white");
});
t("purani khichidi gayab: rang-birange card/rainbow nahi", () => {
  assert(!/stat-card|hero-rainbow|rainbow/.test(index + css));
});
t("Chotu 34 animation + chotuAsk option", () => {
  assert(app.includes("chotuAsk"), "chotuAsk");
  assert(app.includes("playAnim"), "playAnim");
  assert(index.includes("34"), "34 ginati dikhai");
});
t("sakht CSP: inline script/style/onclick zero", () => {
  assert(!/<script(?![^>]*src=)[^>]*>/i.test(index), "inline script");
  assert(!/\son[a-z]+\s*=\s*"/i.test(index), "inline handler index");
  assert(!/\sstyle\s*=\s*"/i.test(index), "inline style index");
  assert(!/\son[a-z]+\s*=\s*"/i.test(app), "inline handler app");
  assert(!/\sstyle\s*=\s*"/i.test(app), "inline style app");
  assert(!/unsafe-inline|unsafe-eval/.test(headers), "unsafe CSP");
  assert(headers.includes("script-src 'self'"), "script-src");
  assert(headers.includes("style-src 'self'"), "style-src");
});
t("asal live wiring: login/refresh/CAS/queue", () => {
  for (const s of ["showLogin", "refreshAuthLive", "casWrite",
                   "markApproved", "approvalFingerprint", "extractItems",
                   "generation_jobs", "updated_at=eq."])
    assert(app.includes(s), s);
  assert(app.includes("mgmtAuth"), "auth shape wahi");
});
t("posting band taale barkarar", () => {
  assert(index.includes("Posting band"), "posting band dikhai");
  assert(!/POSTING_ENABLED\s*=\s*true/.test(app + index));
});
t("deploy parity + SW naya cache", () => {
  for (const f of ["index.html", "app.js", "styles.css", "sw.js", "_headers", "boot.js"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(DEPLOY, f))), f);
  assert(sw.includes('const CACHE="mgmt-v25";'), "sw cache v25");
});
console.log(`frontend-v7-live-25dec.test: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

"use strict";
/* 25 Dec 2026 live bug: init renderWeek() file ke beech mein tha,
   dateKeyOf/QUOTA_CAPS const baad mein — TDZ error se poora script
   mar gaya, data "loading" par atka, Analysis khula hi nahi.
   Fix: init sabse ant mein. Saath mein Analysis mein channel ke
   asal views/subscriber nightlyAnalytics se.
   Chalao: node tests/frontend-analysis-tdz-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const app = read("app.js");

t("1 init ant mein hai, beech mein renderWeek/renderAppr call nahi", () => {
  const initAt = app.lastIndexOf("renderAppr(); renderWeek(); fetchLive(false);");
  assert(initAt > app.indexOf("const dateKeyOf"), "init dateKeyOf ke baad");
  assert(initAt > app.indexOf("const QUOTA_CAPS"), "init QUOTA_CAPS ke baad");
  const early = app.slice(0, app.indexOf("const dateKeyOf"));
  assert(!/^renderWeek\(\);/m.test(early), "early renderWeek TDZ");
  assert(!early.includes("renderAppr();renderWeek();fetchLive"),
    "early init TDZ");
});
t("2 analysis: channel views/subscriber nightlyAnalytics se", () => {
  assert(app.includes("channelStatsHTML") && app.includes("nightlyAnalytics"));
  assert(app.includes("subscriber badhe") && app.includes("views "));
  assert(app.includes("Jhootha number nahi dikhayenge"));
});
t("3 deploy copy app.js se mel khata hai", () => {
  assert.strictEqual(read("deploy/app.js"), app, "deploy/app.js sync");
  assert.strictEqual(read("deploy/sw.js"), read("sw.js"), "deploy/sw.js sync");
});
console.log(pass + " PASS, " + fail + " FAIL");
process.exit(fail ? 1 : 0);

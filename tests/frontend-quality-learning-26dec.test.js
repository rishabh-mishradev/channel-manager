"use strict";
/* 26 Dec 2026: quality learning frontend wiring —
   Final OK/Dobara owner_feedback record, Analysis mein Channel
   Intelligence (asal db.qualityLearning se, data na mile toh saaf
   "data nahi mila"), deploy copy sync.
   Chalao: node tests/frontend-quality-learning-26dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const app = read("app.js");

t("1 Final OK owner_feedback approve record karta hai", () => {
  assert(app.includes('p.owner_feedback={decision:"approve"'));
  assert(app.includes('reason:"Final OK"'));
});
t("2 Dobara reject feedback job aur post par record hota hai", () => {
  assert(app.includes('decision:"reject"'));
  assert(app.includes("previous_format:String"));
  assert(app.includes("owner_feedback:rejectFb"));
  assert(app.includes("p.owner_feedback=rejectFb;p.rejected_at=now;"));
});
t("3 Analysis Channel Intelligence db.qualityLearning se dikhata hai", () => {
  assert(app.includes("function qualityIntelHTML(db)"));
  assert(app.includes("db.qualityLearning"));
  assert(app.includes("Quality learning — Channel Intelligence"));
  assert(app.includes("quality learning abhi nahi aaya"));
  assert(app.includes("qualityIntelHTML(db)"));
});
t("4 deploy copy app.js se mel khata hai", () => {
  assert.strictEqual(read("deploy/app.js"), app, "deploy/app.js sync");
});
console.log(pass + " PASS, " + fail + " FAIL");
process.exit(fail ? 1 : 0);

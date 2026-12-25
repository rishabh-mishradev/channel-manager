"use strict";
/* Frontend 6-point (25 Dec 2026, Rishabh aadesh): reply/calendar/
   analysis/quota asal app_state data se, Chotu composer asal worker
   se (fallback local), boot.js mare reference saaf. Fixed "0 sab
   saaf" jhooth band. Posting do taale, cron 0 barkarar.
   Chalao: node tests/frontend-6point-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const index = read("index.html"), app = read("app.js"), boot = read("boot.js");

t("1 reply: static 0 sab-saaf gaya, asal replies queue wired", () => {
  assert(!index.includes("sab saaf hai"), "static sab saaf");
  assert(index.includes('id="reply-card"') && index.includes('id="side-reply"'));
  assert(app.includes("pendingReplies") && app.includes("db.replies"));
  assert(app.includes("renderReply"));
});
t("2 chotu: worker live jawab + local fallback", () => {
  assert(app.includes("https://channel-manager-chotu.rishabhmishwork.workers.dev"));
  assert(app.includes("askChotuWorker") && app.includes("localFallback"));
  assert(app.includes('Authorization:"Bearer "+token'), "login token worker ko");
  assert(index.includes("channel-manager-chotu.rishabhmishwork.workers.dev"),
    "CSP connect-src worker");
});
t("3 calendar: scheduleDate/plan live data se", () => {
  assert(app.includes("planPosts") && app.includes("p.scheduleDate"));
  assert(index.includes('id="stat-sched"'));
  assert(!app.includes("items.filter(()=>isToday)"), "purana nakli calendar");
});
t("4 analysis: asal status/metrics, jhootha number nahi", () => {
  assert(app.includes("hasMetrics") && app.includes("jhootha number nahi"));
  assert(index.includes('id="side-analysis"'));
});
t("5 quota: provider_usage_ledger asal usage ya imaandaar wajah", () => {
  assert(app.includes("provider_usage_ledger") && app.includes("QUOTA_CAPS"));
  assert(index.includes('id="quota-body"'));
  assert(app.includes("ledger corrupt hai"), "corrupt wajah");
});
t("6 boot.js: mare reference installBtn/moreBtn/moreSheet gayab", () => {
  for (const s of ["installBtn", "moreBtn", "moreSheet", "moreClose"])
    assert(!boot.includes(s), s);
  assert(boot.includes("serviceWorker") && boot.includes("mgmtTheme"));
});
t("posting band + cron 0 barkarar", () => {
  assert(index.includes("Posting band"));
  assert(!/POSTING_ENABLED\s*=\s*true/.test(app + index));
  const wf = fs.readdirSync(path.join(ROOT, ".github/workflows"))
    .filter(f => f.endsWith(".yml"))
    .map(f => read(".github/workflows/" + f)).join("\n");
  assert(!/^\s*-?\s*cron:/m.test(wf), "cron schedule nahi hona chahiye");
  assert(!/^\s*schedule:/m.test(wf), "schedule trigger nahi");
});
console.log(`frontend-6point-25dec.test: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

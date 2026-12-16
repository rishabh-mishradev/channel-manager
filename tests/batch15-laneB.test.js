"use strict";
/* Batch15 lane B — SEV/MED-LOW (dono draft milan) + novelty/Phase8 UI +
   secretGuard S5 + backup-import safety + cross-channel duplicates.
   Chalao: node tests/batch15-laneB.test.js (management_app folder se) */
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");

function makeEl() {
  const el = { children: [], dataset: {}, style: { setProperty() {} }, handlers: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false, hidden: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    addEventListener(ev, fn) { (el.handlers[ev] = el.handlers[ev] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, closest: () => null, matches: () => false, reset() {} };
  return el;
}
function loadApp(seedStore, opts) {
  opts = opts || {};
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map();
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL, Intl,
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    matchMedia: () => ({ matches: true }), addEventListener() {},
    confirm: opts.confirm || (() => true), prompt: () => null,
    fetch: opts.fetch || (() => Promise.reject(new Error("test mein net nahi"))),
    navigator: { onLine: true },
    caches: { keys: async () => [], delete: async () => true, open: async () => ({ put: async () => {}, addAll: async () => {} }), match: async () => undefined },
    FormData: class { constructor(t) { this.m = t._fields || {}; } get(k) { return this.m[k]; } },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => { if (opts.failKeys && opts.failKeys.has(k)) throw new Error("QuotaExceeded"); store.set(k, String(v)); },
      removeItem: k => store.delete(k),
    },
    document: { body: makeEl(), hidden: false,
      getElementById: id => { if (!els.has(id)) els.set(id, makeEl()); return els.get(id); },
      createElement: () => makeEl(), addEventListener() {},
      querySelectorAll: () => [], querySelector: () => null },
  };
  sandbox.window = sandbox; sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const hook = `\n;globalThis.__t={_cleanScheduleDate,_cleanScheduleTime,postLine,migrate,mediaShaHex,
   approvalFingerprint,approvalStale,markApproved,togglePostingFinalOk,queueGeneration,
   _metricChannel,_metricDate,_metricPlatform,ensureToken,refreshAuth,rotateBackup,pushSyncBackup,
   safeSetSilent,saveAuth,setSyncState,noveltyStats,noveltyDashboardCard,learningCard,secretGuard,
   sanitizeImport,findDuplicates,ansDuplicates,renderPipeline,renderAnalysis,seed,
   getDb:()=>db,setDb:d=>{db=d;},save};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, store, els, win: sandbox };
}
let pass = 0; const pending = [];
const check = (n, fn) => pending.push(async () => {
  try { await fn(); pass++; console.log("PASS", n); }
  catch (e) { console.log("FAIL", n, "-", e.message); process.exitCode = 1; }
});
const toastOf = els => (els.get("toast") || {}).textContent || "";
const fire = (els, id, ev, arg) => els.get(id).handlers[ev][0](arg);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SHA = c => "sha256-" + c.repeat(64);

/* SEV-1 */
check("SEV-1 schedule date/time jaanch + postLine esc", () => {
  const { t } = loadApp();
  assert.strictEqual(t._cleanScheduleDate("2026-12-17"), "2026-12-17");
  assert.strictEqual(t._cleanScheduleDate("2026-02-31"), "\ufeff\0malformed-schedule-date", "rollover tareekh sentinel fail-closed");
  assert.strictEqual(t._cleanScheduleDate("<img src=x>"), "\ufeff\0malformed-schedule-date");
  assert.strictEqual(t._cleanScheduleTime("23:59"), "23:59");
  assert.strictEqual(t._cleanScheduleTime("24:00"), "\ufeff\0malformed-schedule-time");
  const db = t.migrate({ posts: [{ id: "p1", channel: "snap", title: "X", status: "READY",
    scheduleDate: "<img src=x onerror=alert(1)>", scheduleTime: "25:99" }] });
  assert.strictEqual(db.posts[0].scheduleDate, "\ufeff\0malformed-schedule-date");
  assert.strictEqual(db.posts[0].scheduleTime, "\ufeff\0malformed-schedule-time");
  const line = t.postLine({ title: "X", channel: "snap", platform: "", status: "READY",
    scheduleDate: "<b>kal</b>", scheduleTime: "<i>9</i>" });
  assert.ok(line.includes("&lt;b&gt;") && !line.includes("<b>kal"), line);
});

/* SEV-6 */
check("SEV-6 nightlyAnalytics channel label esc", () => {
  const { t, els } = loadApp();
  t.getDb().nightlyAnalytics = { channels: { "<img src=x onerror=alert(1)>":
    { youtube: { rows: [{}] }, instagram: { error: "token nahi" } } } };
  t.renderAnalysis();
  const html = els.get("analysisList").innerHTML;
  assert.ok(!html.includes("<img src=x"), html);
  assert.ok(html.includes("&lt;img"), html);
});

/* SEV-4 */
check("SEV-4 boot corrupt quarantine, purani quarantine overwrite nahi", () => {
  const a = loadApp({ mgmtAppV1: "{kharab json" });
  assert.strictEqual(a.store.get("mgmtCorruptBackup"), "{kharab json");
  assert.ok(a.t.getDb().posts.length > 0, "seed se shuru");
  const b = loadApp({ mgmtAppV1: "{dusra kharab", mgmtCorruptBackup: "pehla" });
  assert.strictEqual(b.store.get("mgmtCorruptBackup"), "pehla");
});

/* MED-7 + SEV-2/3 */
check("MED-7 registry fallback url/lifecycle bandha, SEV-2/3 fingerprint stale", () => {
  const { t } = loadApp();
  const db = t.getDb();
  const p = { id: "p1", channel: "snap", platform: "youtube", title: "Reel", script: "s",
    caption: "c", description: "d", rights: "green", source: "apna", musicSource: "pixabay",
    status: "READY", scheduleDate: "", scheduleTime: "", format: "short",
    media_url: "https://x.test/naya.mp4", video_url: "https://x.test/naya.mp4",
    audio_url: "", thumbnail_url: "", asset_sha256: "", destinations: ["youtube"] };
  db.posts = [p]; db.generation_jobs = [];
  db.assetRegistry = [{ post_id: "p1", sha: SHA("a"), media_ref: "https://x.test/purana.mp4" }];
  assert.strictEqual(t.mediaShaHex(p), "", "url mismatch par purana sha nahi");
  db.assetRegistry = [{ post_id: "p1", sha: SHA("a"), media_ref: "https://x.test/naya.mp4" }];
  assert.strictEqual(t.mediaShaHex(p), "a".repeat(64), "url match par sha");
  const p2 = { ...p, id: "p2", media_url: "", video_url: "", generation_lifecycle: "ready" };
  db.posts = [p2];
  db.assetRegistry = [{ post_id: "p2", sha: SHA("b") }];
  assert.strictEqual(t.mediaShaHex(p2), "b".repeat(64), "url na ho, Ready lifecycle par id se");
  p2.status = "IDEA"; p2.generation_lifecycle = "";
  assert.strictEqual(t.mediaShaHex(p2), "", "IDEA lifecycle par fallback nahi");
  /* resolved media fingerprint mein */
  p.asset_sha256 = SHA("c"); db.posts = [p];
  assert.strictEqual(t.markApproved(p), true);
  const fp1 = p.approval_fingerprint;
  assert.strictEqual(t.approvalStale(p), false);
  p.video_url = "https://x.test/badla.mp4"; p.media_url = "https://x.test/badla.mp4";
  assert.strictEqual(t.approvalStale(p), true, "media badla = stale");
  assert.strictEqual(t.markApproved(p), false, "badla fingerprint chup-chaap re-approve nahi");
  assert.strictEqual(p.approval_fingerprint, fp1);
});

/* LOW-12 */
check("LOW-12 Final OK 17 Dec 2026 IST guard, OFF hamesha", () => {
  const { t, els } = loadApp();
  const istToday = new Intl.DateTimeFormat("en-CA",
    { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  t.getDb().postingFinalOk = false;
  t.togglePostingFinalOk();
  if (istToday < "2026-12-17") {
    assert.strictEqual(t.getDb().postingFinalOk, false, "17 Dec se pehle ON refuse");
    assert.ok(toastOf(els).includes("17 Dec 2026"), toastOf(els));
  } else assert.strictEqual(t.getDb().postingFinalOk, true);
  t.getDb().postingFinalOk = true;
  t.togglePostingFinalOk();
  assert.strictEqual(t.getDb().postingFinalOk, false, "OFF hamesha allowed");
  const src = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  assert.ok(src.includes('timeZone:"Asia/Kolkata"') && !src.includes("16 Dec 2026 IST se pehle band"), "IST guard pin, purana 16 Dec text nahi");
});

/* MED-10 */
check("MED-10 metrics channel/platform/date disambiguate, ambiguous skip, seen", async () => {
  const { t, els, win } = loadApp();
  const mk = (id, channel, platform, created) => ({ id, channel, platform, title: "Ek hi title",
    status: "POSTED", views: 0, created, scheduleDate: "", posted_at: "" });
  t.getDb().posts = [mk("a", "snap", "youtube", "2026-12-10"), mk("b", "ramtech", "youtube", "2026-12-12")];
  assert.strictEqual(t._metricChannel("SnapBakchod"), "snap");
  assert.strictEqual(t._metricChannel("FrameWala"), "editing");
  assert.strictEqual(t._metricChannel("anjaan"), "");
  assert.strictEqual(t._metricDate("12 Dec 2026"), "2026-12-12");
  assert.strictEqual(t._metricDate("2026-12-12T10:00:00"), "2026-12-12");
  assert.strictEqual(t._metricDate("junk"), "");
  await win.importMetrics({ text: async () => "title,views\nEk hi title,999\n" });
  assert.strictEqual(t.getDb().posts[0].views, 0, "ambiguous pehla match nahi");
  assert.ok(toastOf(els).includes("ambiguous"), toastOf(els));
  await win.importMetrics({ text: async () => "title,channel,views\nEk hi title,RamTech Labs,555\n" });
  assert.strictEqual(t.getDb().posts[1].views, 555, "channel naam se sahi post");
  assert.strictEqual(t.getDb().posts[0].views, 0);
  await win.importMetrics({ text: async () => "title,date,views\nEk hi title,10 Dec 2026,111\nEk hi title,10 Dec 2026,222\n" });
  assert.strictEqual(t.getDb().posts[0].views, 111, "date se disambiguate + seen se dusri row nahi");
});

/* MED-11 */
check("MED-11 terminal job duplicate nahi, regenerate sakht true, QAFailed allowed", () => {
  const { t } = loadApp();
  const post = t.getDb().posts[0];
  t.getDb().generation_jobs = [{ id: "j1", post_id: post.id, generation_kind: "reel",
    generation_status: "done", generation_lifecycle: "ready", media_url: "https://x.test/a.mp4" }];
  post.status = "READY";
  const again = t.queueGeneration(post.id, "reel", { prompt: false });
  assert.strictEqual(again.id, "j1", "Ready terminal par wahi job");
  assert.strictEqual(t.getDb().generation_jobs.length, 1);
  const truthy = t.queueGeneration(post.id, "reel", { prompt: false, regenerate: "yes" });
  assert.strictEqual(truthy.id, "j1", "regenerate truthy kaafi nahi");
  const regen = t.queueGeneration(post.id, "reel", { prompt: false, regenerate: true });
  assert.ok(regen.id !== "j1" && t.getDb().generation_jobs.length === 2, "regenerate===true par naya");
  const post2 = t.getDb().posts[1];
  t.getDb().generation_jobs.push({ id: "jqa", post_id: post2.id, generation_kind: "reel",
    generation_status: "qa_failed", generation_lifecycle: "qa_failed" });
  const fresh = t.queueGeneration(post2.id, "reel", { prompt: false });
  assert.strictEqual(fresh.id, "jqa", "QAFailed retry purane job ko reuse kare");
  assert.strictEqual(fresh.generation_status, "queued", "QAFailed retry queued ho");
  assert.strictEqual(fresh.generation_error, "", "purani generation error active field se saaf ho");
});

/* LOW-13 */
check("LOW-13 ensureToken(force) expiresAt:0 nahi likhta, fail par purana auth", async () => {
  const exp = Date.now() + 3600e3;
  const seed = { mgmtAuth: JSON.stringify({ access_token: "old", refresh_token: "ref", expiresAt: exp, email: "a@b.c" }) };
  const okFetch = async () => ({ ok: true, status: 200,
    json: async () => ({ access_token: "new", refresh_token: "ref2", expires_in: 3600 }) });
  const a = loadApp(seed, { fetch: okFetch });
  assert.strictEqual(await a.t.ensureToken(true), "new", "valid token par bhi force refresh");
  assert.ok(JSON.parse(a.store.get("mgmtAuth")).expiresAt > Date.now());
  const failFetch = async () => ({ ok: false, status: 500, json: async () => ({}) });
  const b = loadApp(seed, { fetch: failFetch });
  assert.strictEqual(await b.t.ensureToken(true), null);
  const kept = JSON.parse(b.store.get("mgmtAuth"));
  assert.strictEqual(kept.access_token, "old");
  assert.strictEqual(kept.expiresAt, exp, "fail par expiry barkarar");
  const src = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  assert.ok(!src.includes("JSON.stringify({...cur,expiresAt:0})"), "expiresAt:0 write gayab");
});

/* LOW-14 + LOW-15 */
check("LOW-14 backup rotation 3 slot, LOW-15 safeSetSilent/saveAuth bool", () => {
  const { t, store, els } = loadApp();
  t.rotateBackup("pehla", { n: 1 }); t.rotateBackup("dusra", { n: 2 }); t.rotateBackup("teesra", { n: 3 });
  assert.strictEqual(JSON.parse(store.get("mgmtSyncBackup")).side, "teesra");
  assert.strictEqual(JSON.parse(store.get("mgmtSyncBackup2")).side, "dusra");
  assert.strictEqual(JSON.parse(store.get("mgmtSyncBackup3")).side, "pehla");
  t.rotateBackup("chautha", { n: 4 });
  assert.strictEqual(JSON.parse(store.get("mgmtSyncBackup3")).side, "dusra", "sabse purana gira");
  const fail = loadApp({}, { failKeys: new Set(["mgmtAuth", "mgmtSyncState"]) });
  assert.strictEqual(fail.t.safeSetSilent("mgmtSyncState", "{}"), false);
  assert.strictEqual(toastOf(fail.els), "", "silent path toast-spam nahi");
  assert.strictEqual(fail.t.setSyncState(true, "x"), false);
  assert.strictEqual(fail.t.saveAuth({ access_token: "t", refresh_token: "r", expires_in: 60 }, "a@b.c"), false);
  assert.ok(toastOf(fail.els).includes("Storage bhara"), "saveAuth user-path toast sahi");
});

/* LOW-16 */
check("LOW-16 form double-submit guard, 600ms baad phir chalu", async () => {
  const { t, els } = loadApp();
  const before = t.getDb().posts.length;
  const ev = () => ({ preventDefault() {}, target: { _fields: { channel: "snap", platform: "",
    title: "Guard wali reel", script: "hook", description: "", caption: "", source: "apna",
    musicSource: "pixabay", rights: "green", scheduleDate: "", scheduleTime: "" }, reset() {} } });
  fire(els, "postForm", "submit", ev());
  fire(els, "postForm", "submit", ev());
  assert.strictEqual(t.getDb().posts.length, before + 1, "dusra submit ruka");
  await sleep(700);
  fire(els, "postForm", "submit", ev());
  assert.strictEqual(t.getDb().posts.length, before + 2, "release ke baad phir chalu");
  const src = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  for (const f of ["postForm", "replyForm", "trendForm", "shayariForm", "cloudForm", "cloudLoginForm", "seoForm", "chatForm"])
    assert.ok(src.includes(`withSubmitGuard("${f}"`), f + " guard wiring");
});

/* Novelty UI */
check("Novelty stats/card + Pipeline mein card", () => {
  const { t, els } = loadApp();
  const st = t.noveltyStats({
    noveltyLedger: [{ channel: "snap", _fp: { a: 1 } }, { channel: "snap" }, { channel: "constructor" }],
    noveltyEvents: [
      { channel: "snap", event_type: "NOVELTY_CHECKED", reason_code: "EXACT_DUPLICATE" },
      { channel: "snap", event_type: "NOVELTY_CHECKED", reason_code: "near_duplicate" },
      { channel: "snap", event_type: "NOVELTY_CHECKED", reason_code: null },
      { channel: "ramtech", event_type: "GENERATION_FAILED", reason_code: "CAS_CONFLICT_RECHECK" }],
    noveltyReservations: [{ channel: "snap", status: "RESERVED" }, { channel: "snap", status: "DONE" }] });
  assert.strictEqual(st.snap.last60_coverage, 2);
  assert.strictEqual(st.snap.legacy_unverified, 1);
  assert.strictEqual(st.snap.exact_blocked, 1);
  assert.strictEqual(st.snap.near_held, 1);
  assert.strictEqual(st.snap.cleared, 1);
  assert.strictEqual(st.snap.active_reservations, 1);
  assert.strictEqual(st.unknown.last60_coverage, 1, "prototype channel unknown mein");
  assert.strictEqual(st.ramtech.cas_conflicts, 1);
  t.getDb().noveltyLedger = [{ channel: "snap", _fp: {} }];
  t.renderPipeline();
  assert.ok(els.get("pipelineBoard").innerHTML.includes("Novelty — repeat jaanch"));
  assert.ok(t.noveltyDashboardCard({}).includes("Abhi novelty data nahi"));
});

/* Phase8 UI */
check("Phase8 seed/migrate/pack/learning card esc+cap", async () => {
  const { t, els } = loadApp();
  assert.strictEqual(t.seed().nightlyAnalyticsLearning, null);
  const db = t.migrate({ posts: [], nightlyAnalyticsLearning: { enabled: false, note: "band" },
    nightlyResearchBriefs: { snap: { generated_on: "2026-12-15" } } });
  assert.strictEqual(db.nightlyAnalyticsLearning.enabled, false);
  assert.strictEqual(db.nightlyResearchBriefs.snap.generated_on, "2026-12-15");
  assert.strictEqual(t.migrate({ posts: [], nightlyAnalyticsLearning: "junk" }).nightlyAnalyticsLearning, null);
  const html = t.learningCard({ nightlyAnalyticsLearning: { enabled: true, dashboard: {
      total_posts: 3, snapshots: 5, stale_snapshots: 1,
      channels: { snap: { posts: 3, confidence: "high", views: { median: null }, reach: { median: 0 } } },
      weaknesses: [{ code: "<img src=x>", confidence: "low", suggested_fix: "hook badlo" }],
      experiments: [{ variable: "hook", change: "pehla second" }],
      competitor_inputs: [{ title: "Dusra", source: "yt", views: "9<script>", technique_only: true, copy_risk: "copy mat karo" }] } },
    nightlyResearchBriefs: { snap: { data_gaps: ["views", { x: 1 }],
      topic_candidates: [{ topic: "<b>idea</b>", why: "kyun", confidence: 0.5, copy_risk: true }] } } });
  assert.ok(html.includes("data nahi") && html.includes("reach median 0"), html);
  assert.ok(!html.includes("<img src=x") && !html.includes("<script>") && !html.includes("<b>idea"), html);
  assert.ok(html.includes("IDEA_ONLY") && html.includes("posting isse kabhi nahi khulti"), html);
  assert.ok(!html.includes("<button") && !html.includes("onclick"), "read-only card");
  /* pack import: sahi shape aaye, galat shape purana na udaye */
  await fire(els, "nightlyPackFile", "change", { target: { files: [{ text: async () => JSON.stringify({
    prompts: [], analyticsLearning: { enabled: false, note: "loop band" },
    researchBriefs: { snap: { generated_on: "2026-12-15" } } }) }] } });
  assert.strictEqual(t.getDb().nightlyAnalyticsLearning.note, "loop band");
  await fire(els, "nightlyPackFile", "change", { target: { files: [{ text: async () => JSON.stringify({
    prompts: [], analyticsLearning: { enabled: "haan" }, researchBriefs: { anjaan: {} } }) }] } });
  assert.strictEqual(t.getDb().nightlyAnalyticsLearning.note, "loop band", "galat shape purana nahi udata");
  t.renderAnalysis();
  assert.ok(els.get("analysisList").innerHTML.includes("Seekh aur sudhaar"));
});

/* SecretGuard S5 */
check("SecretGuard S5 aam baat allow, key shapes block, echo nahi", () => {
  const { t } = loadApp();
  const allow = ["token hai mere paas metro ka", "password hai to login kar lo",
    "password kaise badlun", "mera password bhool gaya", "mera number 9876543210 hai",
    "kal 2026-12-17 ko post karna hai", "views 123456 aaye"];
  for (const s of allow) assert.strictEqual(t.secretGuard(s), null, "allow: " + s);
  const block = ["hf_" + "a".repeat(24), "nvapi-" + "b".repeat(24),
    "Bearer " + "c".repeat(20), "mera otp 482913 hai", "pin 4829",
    "card 1234 5678 9012 3456 hai", "password\n" + "x".repeat(12),
    "sk - " + "d".repeat(24), "12345678:" + "e".repeat(32),
    "api_key: " + "f".repeat(16), "mera password " + "g".repeat(10)];
  for (const s of block) {
    const r = t.secretGuard(s);
    assert.ok(r && r.includes("RUKO"), "block: " + s.slice(0, 20));
    assert.ok(!r.includes(s), "secret echo nahi");
  }
  assert.strictEqual(t.secretGuard(null), null);
  assert.strictEqual(t.secretGuard(""), null);
});

/* Backup-import safety */
check("Backup import: cap/cancel/FinalOK-approval gira/proof bacha/proto drop", async () => {
  let allow = true;
  const { t, els, store } = loadApp({}, { confirm: () => allow });
  const before = t.getDb().posts.length;
  const ev = (obj, size) => ({ target: { value: "x", files: [{ size: size === undefined ? 100 : size,
    text: async () => (typeof obj === "string" ? obj : JSON.stringify(obj)) }] } });
  await fire(els, "importFile", "change", ev({ posts: [] }, 11 * 1024 * 1024));
  assert.strictEqual(t.getDb().posts.length, before, "10MB se badi file ruki");
  allow = false;
  await fire(els, "importFile", "change", ev({ posts: [] }));
  assert.strictEqual(t.getDb().posts.length, before, "cancel par data same");
  allow = true;
  const payload = { postingFinalOk: true, updatedAt: "2026-12-01T00:00:00Z",
    posts: [
      { id: "p1", channel: "snap", title: "Bina saboot approved", status: "APPROVED",
        approval_status: "approved", approval_fingerprint: SHA("a"), approved_at: "2026-12-01" },
      { id: "p2", channel: "snap", title: "Asal posted", status: "POSTED",
        posted_url: "https://youtube.com/shorts/abc", posted_at: "2026-12-10T10:00:00Z" },
      { id: "p3", channel: "snap", title: "Nakli posted", status: "POSTED",
        posted_url: "javascript:alert(1)", posted_at: "2026-12-10" }],
    replies: [{ id: "r1", channel: "snap", author: "x", text: "hi", status: "APPROVED" }],
    _queue: [{ id: "q1", text: "kaam", status: "pending" }],
    "__proto__": { polluted: true } };
  const e1 = ev(payload);
  await fire(els, "importFile", "change", e1);
  const db = t.getDb();
  assert.strictEqual(db.postingFinalOk, false, "import Final OK band");
  assert.strictEqual(db.posts.find(p => p.id === "p1").status, "READY");
  assert.strictEqual(db.posts.find(p => p.id === "p1").approval_fingerprint, "");
  assert.strictEqual(db.posts.find(p => p.id === "p2").status, "POSTED", "https saboot bacha");
  assert.strictEqual(db.posts.find(p => p.id === "p3").status, "READY", "nakli posted_url gira");
  assert.strictEqual(db.replies[0].status, "PENDING");
  assert.ok(store.has("mgmtPreImportBackup"), "pre-import copy bani");
  assert.strictEqual({}.polluted, undefined, "proto pollution nahi");
  assert.strictEqual(e1.target.value, "", "input reset");
  const n = t.getDb().posts.length;
  await fire(els, "importFile", "change", ev({ posts: [], _queue: "kharab" }));
  assert.strictEqual(t.getDb().posts.length, n, "kharab queue par db same");
  await fire(els, "importFile", "change", ev("{kharab"));
  assert.strictEqual(t.getDb().posts.length, n, "kharab JSON par db same");
});

/* Duplicates cross-channel */
check("Duplicates cross-channel title/script/sha/shayari + kul ginati", () => {
  const { t } = loadApp();
  const db = t.getDb();
  const sha = "a".repeat(64);
  db.posts = [
    { id: "1", channel: "snap", title: "Intezaar wali shayari reel", status: "READY",
      script: "pehli line dusri line teesri line chauthi line paanchvi", caption: "", asset_sha256: "sha256-" + sha },
    { id: "2", channel: "ramtech", title: "Intezaar wali shayari", status: "POSTED",
      script: "pehli line dusri line teesri line chauthi line paanchvi", caption: "", asset_sha256: sha.toUpperCase() },
    { id: "3", channel: "editing", title: "Bilkul alag wedding film", status: "POSTED", script: "", caption: "" },
    { id: "4", channel: "snap", title: "Purani posted kahani", status: "POSTED", script: "", caption: "" }];
  db.shayari = [
    { id: "s1", hing: "tum aaye nahi intezaar raha dil ka har pal", dev: "" },
    { id: "s2", hing: "tum aaye nahi intezaar raha dil ka har pal sada", dev: "" }];
  const d = t.findDuplicates();
  assert.ok(Array.isArray(d) && d.total >= 4, "array shape + total, kul " + d.total);
  assert.ok(d.some(x => x.type === "title" && x.channelA === "snap" && x.channelB === "ramtech"), "cross-channel title");
  assert.ok(d.some(x => x.type === "script"), "script milan");
  const media = d.find(x => x.type === "media");
  assert.ok(media && !media.text.includes(sha), "sha milan, poora sha text mein nahi");
  assert.ok(d.some(x => x.type === "shayari"), "shayari near-duplicate");
  assert.ok(d[0].text && typeof d[0].score === "number", "purana caller shape barkarar");
  db.posts = []; db.shayari = [];
  assert.ok(t.ansDuplicates().includes("poori saaf"), "khaali par seema saaf");
});

/* deploy identical */
check("app.js aur deploy/app.js identical", () => {
  const a = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const b = fs.readFileSync(path.join(__dirname, "..", "deploy", "app.js"), "utf8");
  assert.strictEqual(a, b);
});

(async () => {
  for (const fn of pending) await fn();
  console.log(`\n${pass}/${pending.length} batch15-laneB pass`);
  process.exit(process.exitCode || 0);
})();

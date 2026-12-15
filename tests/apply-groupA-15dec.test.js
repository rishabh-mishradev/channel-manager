"use strict";
/* Apply lane group A (15 Dec 2026) — backup export integrity +
   reply spam/draft + metrics import safety, asal app.js par.
   Chalao: node tests/apply-groupA-15dec.test.js (management_app folder se) */
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");

function makeEl(created) {
  const el = { children: [], dataset: {}, style: { setProperty() {} }, handlers: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false, hidden: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    addEventListener(ev, fn) { (el.handlers[ev] = el.handlers[ev] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, click() { el._clicked = true; },
    closest: () => null, matches: () => false, reset() {} };
  if (created) created.push(el);
  return el;
}
function loadApp(seedStore, opts) {
  opts = opts || {};
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map(), created = [], timers = [], confirms = [], blobs = [], revoked = [];
  class FakeURL extends URL {}
  FakeURL.createObjectURL = b => { blobs.push(b); return "blob:groupA-test"; };
  FakeURL.revokeObjectURL = u => revoked.push(u);
  const sandbox = {
    console, Date, JSON, Math, Promise, Intl, URL: FakeURL,
    Blob: class { constructor(parts, o) { this.parts = parts; this.type = o && o.type; } },
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout: () => {},
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    matchMedia: () => ({ matches: true }), addEventListener() {},
    confirm: msg => { confirms.push(String(msg)); return opts.confirm !== false; },
    prompt: () => null,
    fetch: () => Promise.reject(new Error("test mein net nahi")),
    navigator: { onLine: true },
    caches: { keys: async () => [], delete: async () => true, open: async () => ({ put: async () => {}, addAll: async () => {} }), match: async () => undefined },
    FormData: class { constructor(t) { this.m = t._fields || {}; } get(k) { return this.m[k]; } },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: k => store.delete(k),
    },
    document: { body: makeEl(), hidden: false,
      getElementById: id => { if (!els.has(id)) els.set(id, makeEl()); return els.get(id); },
      createElement: () => makeEl(created), addEventListener() {},
      querySelectorAll: () => [], querySelector: () => null },
  };
  sandbox.window = sandbox; sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const hook = `\n;globalThis.__t={buildBackupExport,verifyBackupExport,_canonicalJson,
   isSpamComment,draftFor,parseCSV,_metricNum,_metricDuration,sanitizeImport,
   getDb:()=>db,setDb:d=>{db=d;},save};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, store, els, win: sandbox, created, timers, confirms, blobs, revoked };
}
let pass = 0; const pending = [];
const check = (n, fn) => pending.push(async () => {
  try { await fn(); pass++; console.log("PASS", n); }
  catch (e) { console.log("FAIL", n, "-", e.message); process.exitCode = 1; }
});
const toastOf = els => (els.get("toast") || {}).textContent || "";
const NOW = "2026-12-15T07:30:00.000Z";

/* ---------- Backup export integrity ---------- */
check("backup build/verify round-trip, checksum stable, counts", () => {
  const { t } = loadApp();
  const db = { posts: [{ id: 1, title: "शायरी reel" }], replies: [], shayari: [{ id: 2 }], postingFinalOk: true };
  const e1 = t.buildBackupExport(db, ["a"], [1, 2], { kill: false }, NOW);
  const e2 = t.buildBackupExport(db, ["a"], [1, 2], { kill: false }, NOW);
  assert.strictEqual(e1._export.app, "channel-manager");
  assert.strictEqual(e1._export.version, 1);
  assert.strictEqual(e1._export.exported_at, NOW);
  assert.strictEqual(e1._export.sha256, e2._export.sha256, "checksum stable");
  assert.deepStrictEqual({ ...e1._export.counts }, { posts: 1, replies: 0, shayari: 1, queue: 1, aiQueue: 2 });
  assert.strictEqual(e1.postingFinalOk, true, "postingFinalOk jaisa hai waisa export mein");
  assert.strictEqual(t.verifyBackupExport(JSON.parse(JSON.stringify(e1))).ok, true, "round-trip verify");
  const tampered = JSON.parse(JSON.stringify(e1)); tampered.posts[0].title = "badla";
  const v = t.verifyBackupExport(tampered);
  assert.strictEqual(v.ok, false, "tamper pakda");
  assert.ok(v.problems.some(x => x.includes("checksum")), v.problems.join(","));
});
check("backup legacy/shape/circular/null suraksha", () => {
  const { t } = loadApp();
  assert.strictEqual(t.verifyBackupExport({ posts: [], _queue: [] }).legacy, true, "purana backup legacy");
  assert.strictEqual(t.verifyBackupExport([]).ok, false, "array legacy nahi");
  assert.strictEqual(t.verifyBackupExport(null).ok, false);
  assert.strictEqual(t.verifyBackupExport({ _export: "yes", posts: [] }).problems.length, 1, "_export string ek saaf problem");
  assert.strictEqual(t.buildBackupExport({ posts: "abc" }, [], [], {}, NOW)._export.counts.posts, 0, "string posts count 0");
  assert.strictEqual(t.buildBackupExport({}, null, null, null, NOW)._export.counts.queue, 0, "null queue crash nahi");
  assert.strictEqual(t.verifyBackupExport(t.buildBackupExport({}, [], [], {}, NOW)).ok, true, "khaali db ok");
  assert.throws(() => t.buildBackupExport(null, [], [], {}, NOW), /db object/);
  const circDb = { posts: [] }; circDb.self = circDb;
  assert.throws(() => t.buildBackupExport(circDb, [], [], {}, NOW), /circular/);
  const circ = { _export: { app: "channel-manager", version: 1, exported_at: NOW, counts: {}, sha256: "x" } };
  circ.self = circ;
  assert.strictEqual(t.verifyBackupExport(circ).ok, false, "circular verify throw nahi karta");
});
check("backup stale _export + undefined field round-trip", () => {
  const { t } = loadApp();
  const db = { posts: [{ id: "p1", title: "A", note: undefined }], replies: [], shayari: [],
    _export: { app: "purana", version: 99, sha256: "stale" } };
  const e = t.buildBackupExport(db, [], [], {}, NOW);
  assert.strictEqual(e._export.app, "channel-manager", "stale _export naye ko nahi dabata");
  assert.strictEqual(t.verifyBackupExport(JSON.parse(JSON.stringify(e))).ok, true,
    "JSON mein udne wala undefined checksum nahi todta");
});
check("export button: file bani, sachha toast, mgmtLastBackup, revoke", () => {
  const a = loadApp();
  a.els.get("exportBtn").handlers.click[0]();
  assert.strictEqual(a.blobs.length, 1, "ek blob bana");
  const parsed = JSON.parse(a.blobs[0].parts.join(""));
  assert.strictEqual(a.t.verifyBackupExport(parsed).ok, true, "download file verify hoti hai");
  const anchor = a.created.find(e => e._clicked);
  assert.ok(anchor && /^channel-manager-backup-\d{4}-\d{2}-\d{2}\.json$/.test(anchor.download), anchor && anchor.download);
  assert.ok(a.store.get("mgmtLastBackup"), "mgmtLastBackup likha (file bani ka matlab)");
  assert.ok(toastOf(a.els).includes("download hua ya nahi"), toastOf(a.els));
  assert.ok(!toastOf(a.els).includes("download ho gaya"), "jhootha download daava nahi");
  const timer = a.timers.find(x => x.ms === 10000);
  assert.ok(timer, "revoke timer laga");
  timer.fn();
  assert.deepStrictEqual(a.revoked, ["blob:groupA-test"], "blob URL revoke hua");
});
check("export circular db: toast fail, mgmtLastBackup nahi likha", () => {
  const a = loadApp();
  const db = a.t.getDb(); db.self = db;
  a.els.get("exportBtn").handlers.click[0]();
  assert.ok(toastOf(a.els).includes("Backup nahi bana"), toastOf(a.els));
  assert.strictEqual(a.store.has("mgmtLastBackup"), false, "fail par 7-din chetaavni band nahi");
  assert.strictEqual(a.blobs.length, 0);
});
check("import checksum chetaavni confirm mein, legacy note, sahi par Final OK band", async () => {
  const fire = async (app, obj) => {
    const ev = { target: { files: [{ size: 100, text: async () => JSON.stringify(obj) }], value: "x" } };
    await app.els.get("importFile").handlers.change[0](ev);
  };
  /* Tampered: confirm par chetaavni, cancel par data waisa hi */
  const a = loadApp(undefined, { confirm: false });
  const before = a.t.getDb().posts.length;
  const good = a.t.buildBackupExport({ posts: [], replies: [], shayari: [], postingFinalOk: true }, [], [], {}, NOW);
  const bad = JSON.parse(JSON.stringify(good)); bad.posts.push({ id: "x", title: "ghusaya" });
  await fire(a, bad);
  assert.ok(a.confirms[0].includes("CHETAUNI") && a.confirms[0].includes("checksum"), a.confirms[0]);
  assert.strictEqual(a.t.getDb().posts.length, before, "cancel par data nahi badla");
  /* Legacy: checksum nahi wali saaf note */
  const b = loadApp(undefined, { confirm: false });
  await fire(b, { posts: [] });
  assert.ok(b.confirms[0].includes("Purana backup hai (checksum nahi)"), b.confirms[0]);
  /* Sahi checksum: note + import + postingFinalOk band */
  const c = loadApp();
  await fire(c, good);
  assert.ok(c.confirms[0].includes("Checksum sahi hai"), c.confirms[0]);
  assert.strictEqual(c.t.getDb().postingFinalOk, false, "import par Final OK band (sanitizeImport)");
});

/* ---------- Reply spam/draft ---------- */
check("spam: chhupe link, zero-width/spaced/leet, phone, double paisa", () => {
  const { t } = loadApp();
  const spam = [
    "hxxp://example.com dekho", "https://example.com", "www.example.com par aao",
    "t.me/channel join karo", "wa.me/919876543210", "bit.ly/abc123",
    "free\u200Bfollower milega", "f r e e follower chahiye", "fr33 f0ll0w3r lo",
    "buy followers saste mein", "telegram par aao", "whatsapp pe aao",
    "mera number 9876543210 hai", "+91 98765 43210 par call karo",
    "crypto mein double paisa guaranteed return", "earn money fast passive income",
  ];
  for (const s of spam) assert.strictEqual(t.isSpamComment(s), true, "spam hona chahiye: " + s);
});
check("spam nahi: akele crypto/profit/telegram/whatsapp, lamba ID, aam baat", () => {
  const { t } = loadApp();
  const okTexts = [
    "crypto par video mast hai", "profit kaise badhayein batao",
    "telegram par video dekha tha", "whatsapp par dost se baat hui",
    "price kitna hai bhai", "mast video hai, 10000 followers ho gaye dhanyavaad",
    "order id 1234567890123 hai", "17 Dec ko 98765 views aaye",
    "shaadi ki booking date batao",
  ];
  for (const s of okTexts) assert.strictEqual(t.isSpamComment(s), false, "spam nahi hona chahiye: " + s);
});
check("draftFor channel: snap par rate/booking vaada nahi, baaki par hai", () => {
  const { t } = loadApp();
  const snapPrice = t.draftFor("price kitna hai", "snap");
  assert.ok(!snapPrice.includes("50%") && !snapPrice.includes("Rate"), snapPrice);
  const snapBook = t.draftFor("shaadi ki booking date batao", "snap");
  assert.ok(!snapBook.includes("50%") && !snapBook.toLowerCase().includes("badhai"), snapBook);
  assert.ok(t.draftFor("price kitna hai", "ramtech").includes("Rate"), "ramtech rate draft");
  assert.ok(t.draftFor("price kitna hai").includes("Rate"), "channel na mile toh purana vyavhaar");
  assert.ok(t.draftFor("shaadi ki booking date batao", "editing").toLowerCase().includes("badhai"), "editing booking draft");
  assert.ok(t.draftFor("mast video hai", "snap").includes("dhanyavaad"), "snap par aam draft chalta hai");
  assert.strictEqual(t.draftFor("price batao http://example.com telegram", "ramtech"), "", "spam draft khaali");
  assert.ok(!t.draftFor("facebook par dekha", "editing").includes("Booking"), "facebook -> booking nahi");
  assert.ok(!t.draftFor("main ashaadi hoon", "editing").toLowerCase().includes("badhai"), "ashaadi -> shaadi nahi");
});
check("caller wiring + deploy byte-identical", () => {
  const app = fs.readFileSync(path.join(__dirname, "..", "app.js"));
  const deploy = fs.readFileSync(path.join(__dirname, "..", "deploy", "app.js"));
  assert.ok(app.equals(deploy), "app.js aur deploy/app.js byte-identical");
  const src = app.toString("utf8");
  assert.ok(src.includes('draftFor(f.get("text"),f.get("channel"))'), "replyForm channel bhejta hai");
  assert.ok(src.includes("draftFor(r.text,r.channel)"), "autoDraft channel bhejta hai");
});

/* ---------- Metrics import safety ---------- */
check("_metricNum: suffix chalega, kharab roop reject", () => {
  const { t } = loadApp();
  const eq = (v, want) => assert.strictEqual(t._metricNum(v), want, `_metricNum(${JSON.stringify(v)})`);
  eq("-5", null); eq("0x10", null); eq("1e9", null); eq(true, null); eq(".5K", null);
  eq("+5", null); eq("", null); eq("-", null); eq(null, null); eq("abc", null);
  eq("1.2K", 1200); eq("3M", 3000000); eq("1.5 lakh", 150000); eq("2 crore", 20000000);
  eq("45%", 45); eq("1,200", 1200); eq("$1,200.50", 1200.5); eq("0", 0); eq(500, 500);
  assert.strictEqual(t._metricDuration("1:30"), "1:30");
  assert.strictEqual(t._metricDuration("1:02:03"), "1:02:03");
  assert.strictEqual(t._metricDuration("90"), "90");
  assert.strictEqual(t._metricDuration("1:99"), "", "1:99 reject");
  assert.strictEqual(t._metricDuration("abc"), "");
});
check("parseCSV duplicate header pehla jeetega, quoted comma sahi", () => {
  const { t } = loadApp();
  assert.strictEqual(t.parseCSV("title,views,title\nA,10,B")[0].title, "A");
  assert.strictEqual(t.parseCSV('title,views\n"Video, A",10')[0].title, "Video, A");
});
const fakeFile = (text, size) => ({ size: size !== undefined ? size : Buffer.byteLength(text), text: async () => text });
const resetPost = t => {
  t.getDb().posts = [{ id: "p1", title: "Video A", channel: "snap", platform: "youtube",
    posted_at: "2026-01-01", created: "2026-01-01", scheduleDate: "", status: "POSTED",
    views: 7, retention: 10, avg_view_duration: "0:30" }];
};
check("importMetrics kharab number purana nahi mitata, decimal niyam", async () => {
  const a = loadApp(); resetPost(a.t);
  await a.win.importMetrics(fakeFile("title,views,retention,avg_view_duration\nVideo A,-5,150,1:99"));
  assert.strictEqual(a.t.getDb().posts[0].views, 7, "negative views purana barkarar");
  assert.strictEqual(a.t.getDb().posts[0].retention, 10, "150% retention purana barkarar");
  assert.strictEqual(a.t.getDb().posts[0].avg_view_duration, "0:30", "1:99 duration purana barkarar");
  assert.strictEqual(a.t.getDb().posts[0].status, "POSTED", "kuch apply nahi toh ANALYSED nahi");
  /* Dusri sahi row usi post par lag sakti hai (seen kharab row ne nahi khaya) */
  await a.win.importMetrics(fakeFile("title,views,watch_time_hours,retention,avg_view_duration\nVideo A,10.5,2.5,45%,1:30"));
  assert.strictEqual(a.t.getDb().posts[0].views, 7, "decimal count 10.5 views reject, round nahi");
  assert.strictEqual(a.t.getDb().posts[0].watch_time_hours, 2.5, "decimal hours chalega");
  assert.strictEqual(a.t.getDb().posts[0].retention, 45, "45% retention chalega");
  assert.strictEqual(a.t.getDb().posts[0].avg_view_duration, "1:30");
  assert.strictEqual(a.t.getDb().posts[0].status, "ANALYSED");
  assert.ok(toastOf(a.els).includes("1 post ke number import"), toastOf(a.els));
});
check("importMetrics file/shape/ambiguous/seen suraksha", async () => {
  const a = loadApp(); resetPost(a.t);
  await a.win.importMetrics(fakeFile('{"posts":123}'));
  assert.ok(toastOf(a.els).includes("koi data nahi"), toastOf(a.els));
  assert.strictEqual(a.t.getDb().posts[0].views, 7, "kharab JSON shape par data untouched");
  await a.win.importMetrics(fakeFile('{"posts":"x"}'));
  assert.ok(toastOf(a.els).includes("koi data nahi"), toastOf(a.els));
  let textCalled = false;
  await a.win.importMetrics({ size: 6 * 1024 * 1024, text: async () => { textCalled = true; return "x"; } });
  assert.ok(toastOf(a.els).includes("5MB"), toastOf(a.els));
  assert.strictEqual(textCalled, false, "5MB se badi file padhi hi nahi gayi");
  await a.win.importMetrics(fakeFile("title,views\n"));
  assert.ok(toastOf(a.els).includes("koi data nahi"), toastOf(a.els));
  /* Ambiguous duplicate title skip */
  a.t.getDb().posts.push({ id: "p2", title: "Video A", channel: "snap", platform: "youtube",
    posted_at: "2026-01-01", created: "2026-01-01", scheduleDate: "", status: "POSTED", views: 0 });
  await a.win.importMetrics(fakeFile("title,views\nVideo A,100"));
  assert.ok(toastOf(a.els).includes("ambiguous"), toastOf(a.els));
  assert.strictEqual(a.t.getDb().posts[0].views, 7, "ambiguous pehla match nahi");
  /* Suffix + seen: pehli row lagegi, dusri usi post par nahi */
  resetPost(a.t);
  await a.win.importMetrics({ text: async () => "title,views\nVideo A,1.2K\nVideo A,9999" });
  assert.strictEqual(a.t.getDb().posts[0].views, 1200, "1.2K = 1200, dusri row seen se ruki");
});

(async () => {
  for (const fn of pending) await fn();
  console.log(`\n${pass}/${pending.length} PASS`);
  if (process.exitCode) console.log("FAILURES hain — upar dekho");
})();

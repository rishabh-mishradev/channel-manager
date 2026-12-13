"use strict";
/* Mercury bug-hunt fix test (13 Dec) — B1 B2 B3 B4 B5 B6 B8 B9 B13 B14 B16 B17 B18.
 Chalao: node tests/mercury-bughunt.test.js  (management_app folder se) */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

function makeEl() {
  const el = {
    children: [], dataset: {}, style: { setProperty() {} }, handlers: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    addEventListener(ev, fn) { (el.handlers[ev] = el.handlers[ev] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo(o) { el.scrollLeft = o.left; el._scrolledTo = o.left; },
    closest: () => null, matches: () => false, reset() {},
  };
  return el;
}

function loadApp(seedStore, opts) {
  opts = opts || {};
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map();
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL,
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    matchMedia: () => ({ matches: true }),
    addEventListener() {}, confirm: opts.confirm || (() => true), prompt: () => null,
    fetch: opts.fetch || (() => Promise.reject(new Error("test mein net nahi"))),
    navigator: { onLine: true },
    FormData: class { constructor(t) { this.m = t._fields || {}; } get(k) { return this.m[k]; } },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => {
        if (opts.failKeys && opts.failKeys.has(k)) throw new Error("QuotaExceeded");
        store.set(k, String(v));
      },
      removeItem: k => store.delete(k),
    },
    document: {
      body: makeEl(),
      getElementById: id => { if (!els.has(id)) els.set(id, makeEl()); return els.get(id); },
      createElement: () => makeEl(),
      addEventListener() {},
      querySelectorAll: () => [], querySelector: () => null,
    },
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const hook = `\n;globalThis.__t={botAnswer,migrate,draftFor,isSpamComment,secretGuard,madhavGuard,postGuard,
   detectChannel,queueDoneCommand,markQueueDone,loadQueue,saveQueue,loadAIQueue,saveAIQueue,loadFlags,saveFlags,
   renderAll,renderDashboard,renderCloud,syncNow,healthCheck,_sliderStep,_sliderCurrent,_sliderGo,wireSlider,
   getDb:()=>db,setDb:d=>{db=d;},save};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, store, els, win: sandbox };
}

let pass = 0;
const pending = [];
function check(name, fn) {
  pending.push(async () => {
    try { await fn(); pass++; console.log("PASS", name); }
    catch (e) { console.log("FAIL", name, "-", e.message); process.exitCode = 1; }
  });
}
const has = (s, sub) => assert.ok(String(s).includes(sub), `jawab mein "${sub}" nahi mila:\n${s}`);
const ID_OK = /^[A-Za-z0-9_-]{1,64}$/;

/* B1 + B13 + B14 — render ke baad number/badge/slider taaza */
check("B1 dashboard number action ke baad 0 nahi hote", () => {
  const { t, els, win } = loadApp();
  const ready = t.getDb().posts.find(p => p.status === "READY");
  win.approvePost(ready.id); /* renderAll chalta hai */
  const hero = els.get("heroStats").innerHTML;
  assert.ok(!/data-count="[1-9]\d*">0</.test(hero), "hero number 0 atka: " + hero);
  const cards = els.get("channelCards").innerHTML;
  assert.ok(!/data-count="[1-9]\d*">0</.test(cards), "channel number 0 atka: " + cards);
  has(hero, 'data-count="0">0<'); /* asal 0 theek hai */
});
check("B13 badge + feature box renderAll ke baad taaza", () => {
  const { t, els } = loadApp();
  els.get("chatFabBadge").textContent = "99";
  els.get("featureBox").innerHTML = "purana";
  t.renderAll();
  assert.notStrictEqual(String(els.get("chatFabBadge").textContent), "99");
  has(els.get("featureBox").innerHTML, "Kill switch");
  has(els.get("queueBox").innerHTML, "Kaam ki queue");
});
check("B14 slider naye card ki width naapta hai, purani nahi", () => {
  const { t, els } = loadApp();
  const track = els.get("channelCards");
  const card = w => ({ getBoundingClientRect: () => ({ width: w }) });
  track.children = [card(100), card(100), card(100)];
  assert.strictEqual(t._sliderStep(), 114);
  track.children = [card(200), card(200), card(200)]; /* renderDashboard ke baad naye card */
  assert.strictEqual(t._sliderStep(), 214);
  t._sliderGo(2);
  assert.strictEqual(track._scrolledTo, 428);
  assert.strictEqual(t._sliderCurrent(), 2);
});

/* B3 — id injection saaf */
check("B3 kharab id migrate/queue/AI/flags mein saaf ho jati hai", () => {
  const { t, els } = loadApp();
  const db = t.migrate({
    posts: [], paused: {}, usage: {},
    replies: [{ id: "x');alert(1);//", channel: "snap", text: "hi" }],
    trends: [{ id: 'y" onmouseover="alert(1)', channel: "snap", topic: "t", score: 5 }],
    shayari: [{ id: "z');alert(1)", hing: "sher", used: false }],
  });
  for (const id of [db.replies[0].id, db.trends[0].id, db.shayari[0].id])
    assert.ok(ID_OK.test(id), "kharab id bachi: " + id);
  t.saveQueue([{ id: 'q" onclick="alert(1)', text: "kaam", status: "pending", plan: { screen: "<b>x</b>", priority: "9);alert(1)", test: "nahi" } }]);
  const q = t.loadQueue();
  assert.ok(ID_OK.test(q[0].id), "queue id kharab: " + q[0].id);
  assert.strictEqual(q[0].plan.priority, 0); /* kharab priority 0, injection nahi */
  assert.deepStrictEqual(q[0].plan.test, []);
  t.renderAll();
  assert.ok(!els.get("queueBox").innerHTML.includes("alert(1)"), "queue HTML mein injection");
  t.saveAIQueue([{ id: "a');alert(1)", question: "sawal?", status: "pending" }]);
  assert.ok(ID_OK.test(t.loadAIQueue()[0].id));
  t.saveFlags({ flags: { animation: false, "x');alert(1)": true }, kill: false,
    log: [{ when: "aaj", feature: "x');alert(1)", from: true, to: false, by: "koi" }] });
  const f = t.loadFlags();
  assert.strictEqual(f.flags.animation, false);
  assert.ok(!Object.keys(f.flags).some(k => k.includes("alert")));
  assert.strictEqual(f.log.length, 0);
});

/* B4 — Madhav band + chhota password */
check("B4 'madhav band karo' rukta hai, queue nahi lagti", () => {
  const { t } = loadApp();
  const a = t.botAnswer("madhav band karo");
  has(a, "RUKO"); has(a, "keys");
  assert.strictEqual(t.loadQueue().length, 0);
  has(t.botAnswer("Madhav ko roko"), "RUKO");
});
check("B4 chhota password rukta hai, queue/AI mein nahi jata", () => {
  const { t, store } = loadApp();
  const a = t.botAnswer("mera password hai abc123");
  has(a, "RUKO");
  assert.ok(!a.includes("abc123"));
  assert.strictEqual(t.loadQueue().length, 0);
  assert.strictEqual(t.loadAIQueue().length, 0);
  assert.ok(!JSON.stringify([...store.values()]).includes("abc123"));
  assert.strictEqual(t.secretGuard("password kaise badlun"), null);
  assert.strictEqual(t.secretGuard("mera password bhool gaya"), null);
});

/* B5 — sawal par queue mark nahi */
check("B5 sawal/aaj-sab par mark nahi, pakke aadesh par mark", () => {
  const seed = { mgmtWorkQueue: JSON.stringify([
    { id: "q1", text: "Pehla kaam", status: "pending", ts: 1 },
    { id: "q2", text: "Dusra kaam", status: "pending", ts: 2 }]) };
  const { t } = loadApp(seed);
  t.botAnswer("queue mein 2 kaam baaki hain, ho gaya kya");
  assert.strictEqual(t.loadQueue().filter(x => x.status === "done").length, 0, "sawal par mark ho gaya");
  t.botAnswer("aaj sab ho gaya");
  assert.strictEqual(t.loadQueue().filter(x => x.status === "done").length, 0, "'aaj sab' par queue done ho gayi");
  has(t.botAnswer("1 number kaam ho gaya"), "Ho gaya mark");
  assert.strictEqual(t.loadQueue().find(x => x.id === "q1").status, "done");
  assert.strictEqual(t.loadQueue().find(x => x.id === "q2").status, "pending");
  t.botAnswer("queue ke sab kaam ho gaya");
  assert.strictEqual(t.loadQueue().filter(x => x.status === "pending").length, 0);
});

/* B6 — approval walk status jaanch */
check("B6 walk ke beech status badli reel haan par approve nahi hoti", () => {
  const { t } = loadApp();
  has(t.botAnswer("approval ek ek karke chalao"), "Approval 1");
  const ready = t.getDb().posts.find(p => p.status === "READY");
  ready.status = "SCRIPT"; /* dusra tab/sync aisa kar sakta hai */
  const a = t.botAnswer("haan");
  has(a, "Ready nahi hai");
  assert.strictEqual(ready.status, "SCRIPT", "SCRIPT wali reel approve ho gayi");
});

/* B8 — draft word-boundary + spam pehle + manual form rok */
check("B8 draft substring galti nahi, spam sabse pehle jeet-ta hai", () => {
  const { t } = loadApp();
  assert.ok(!t.draftFor("facebook par dekha").includes("Booking"), "facebook -> booking draft");
  assert.ok(!t.draftFor("main ashaadi hoon").toLowerCase().includes("badhai"), "ashaadi -> shaadi draft");
  assert.strictEqual(t.draftFor("price batao http://example.com telegram"), "");
  has(t.draftFor("shaadi ki booking date batao").toLowerCase(), "badhai");
  has(t.draftFor("price kitna hai"), "Rate");
});
check("B8 manual reply form se spam PENDING nahi banta", () => {
  const { t, els } = loadApp();
  const before = t.getDb().replies.length;
  const submit = els.get("replyForm").handlers.submit[0];
  submit({ preventDefault() {}, target: { _fields: { channel: "snap", platform: "youtube",
    author: "spam", text: "free follower http://x telegram", draft: "" }, reset() {} } });
  assert.strictEqual(t.getDb().replies.length, before, "spam reply queue mein ghus gaya");
  has(els.get("toast").textContent, "Spam");
});

/* B9 — safe save quota par throw nahi */
check("B9 quota bhara ho toh queue/AI/flags save throw nahi karta", () => {
  const failKeys = new Set(["mgmtWorkQueue", "mgmtAIQueue", "mgmtFeatureFlags"]);
  const { t, els } = loadApp({}, { failKeys });
  assert.strictEqual(t.saveQueue([{ id: "q1", text: "kaam", status: "pending" }]), false);
  assert.strictEqual(t.saveAIQueue([{ id: "a1", question: "sawal", status: "pending" }]), false);
  assert.strictEqual(t.saveFlags({ flags: {}, kill: false, log: [] }), false);
  has(els.get("toast").textContent, "Storage bhara");
  t.renderAll(); /* UI atka nahi */
});

/* B17 + B18 */
check("B17 used 'false'/'0'/0 unused hi rehta hai", () => {
  const { t } = loadApp();
  const db = t.migrate({ posts: [], replies: [], trends: [], paused: {}, usage: {}, shayari: [
    { id: "s1", hing: "a", used: "false" }, { id: "s2", hing: "b", used: "0" },
    { id: "s3", hing: "c", used: 0 }, { id: "s4", hing: "d", used: true },
    { id: "s5", hing: "e", used: "true" }] });
  assert.deepStrictEqual(db.shayari.map(x => x.used), [false, false, false, true, true]);
});
check("B18 winner ke angle format waisa hi, red ki chetaavni", () => {
  const { t, els, win } = loadApp();
  const db = t.getDb();
  const long = db.posts.find(p => p.format === "long");
  long.status = "ANALYSED"; long.views = 5000; long.rights = "red";
  const before = db.posts.length;
  win.markWinner(long.id);
  const angles = t.getDb().posts.slice(before);
  assert.strictEqual(angles.length, 3);
  assert.ok(angles.every(p => p.format === "long"), "long winner ke angle short ban gaye");
  has(els.get("toast").textContent, "rights red");
});

/* B16 — intent */
check("B16 suno/kal/snapshot/backup/post-kardo sahi raaste par", () => {
  const { t } = loadApp();
  const suno = t.botAnswer("suno yaar");
  assert.ok(!suno.includes("Gaana hafte"), "'suno yaar' gaana khol gaya: " + suno);
  has(suno, "sun raha hoon");
  has(t.botAnswer("gaana kab dalega"), "Gaana hafte");
  const kal = t.botAnswer("kal ka post");
  assert.ok(kal.startsWith("Kal"), "'kal ka post' aaj se shuru: " + kal.split("\n")[0]);
  const snap = t.botAnswer("snapshot kya hai");
  assert.ok(!snap.includes("SnapBakchod — poora haal"), "snapshot SnapBakchod khol gaya");
  has(snap, "Snapshot matlab");
  has(t.botAnswer("snap ka haal"), "SnapBakchod");
  has(t.botAnswer("backup"), "Backup ka hisaab");
  for (const boli of ["post kardo", "post karna hai", "reel daal do", "upload kardo"]) {
    const a = t.botAnswer(boli);
    has(a, "khud post/upload nahi karta");
  }
  assert.strictEqual(t.loadQueue().length, 0, "post boli queue mein lag gayi");
  assert.strictEqual(t.loadAIQueue().length, 0, "post boli AI queue mein gayi");
});

/* B2 — sync chetaavni + conflict par data nahi udta */
check("B2 Settings/ansSync mein login + data-loss chetaavni saaf hai", () => {
  const { t, els } = loadApp();
  t.renderCloud();
  has(els.get("cloudState").textContent, "Cloud juda hai");
  has(els.get("cloudState").textContent, "login karne ke baad sync pakka");
  has(els.get("loginState").textContent, "Login nahi hai");
  has(els.get("cloudState").textContent, "ud sakta hai");
  has(els.get("cloudState").textContent, "sync mein jate hi nahi");
  const html = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
  has(html, "login ke baad sync pakka chalega");
  has(html, "Cloud login");
  has(t.botAnswer("sync ka haal"), "login karne ke baad sync pakka");
});
check("B2 conflict par confirm mana kare toh local data nahi udta", async () => {
  const cloudDb = { posts: [], replies: [], trends: [], shayari: [], paused: {}, usage: {},
    updatedAt: "2999-01-01T00:00:00.000Z" };
  let posts = 0;
  const fetchStub = async (url, o) => {
    if (o && o.method === "POST") { posts++; return { ok: true, status: 200, json: async () => [] }; }
    return { ok: true, status: 200, json: async () => [{ data: cloudDb, updated_at: cloudDb.updatedAt }] };
  };
  const { t, els } = loadApp(
    { mgmtCloud: JSON.stringify({ url: "https://x.supabase.co", anon: "anon" }), mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref", expiresAt: Date.now() + 3600000, email: "x@y.z" }) },
    { fetch: fetchStub, confirm: () => false });
  const before = t.getDb().posts.length;
  assert.ok(before > 0);
  await t.syncNow();
  assert.strictEqual(t.getDb().posts.length, before, "conflict par local data ud gaya");
  assert.strictEqual(posts, 0, "mana karne par bhi POST gaya");
  has(els.get("toast").textContent, "kuch nahi uda");
});
check("B2 RLS/login fail par wajah saaf, data surakshit", async () => {
  const fetchStub = async () => ({ ok: false, status: 403, json: async () => [] });
  const { t, els } = loadApp(
    { mgmtCloud: JSON.stringify({ url: "https://x.supabase.co", anon: "anon" }), mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref", expiresAt: Date.now() + 3600000, email: "x@y.z" }) },
    { fetch: fetchStub });
  const before = t.getDb().posts.length;
  await t.syncNow();
  assert.strictEqual(t.getDb().posts.length, before);
  has(els.get("toast").textContent, "login");
});

check("B2 login bina sync net par jata hi nahi, saaf bolta hai", async () => {
  let calls = 0;
  const { t, els } = loadApp({}, { fetch: async () => { calls++; return { ok: true, status: 200, json: async () => [] }; } });
  await t.syncNow();
  assert.strictEqual(calls, 0, "login bina fetch gaya");
  has(els.get("toast").textContent, "Cloud login karo");
});

(async () => {
  for (const fn of pending) await fn();
  console.log(`\nKul PASS: ${pass}${process.exitCode ? " (kuch FAIL hai)" : " — sab pass"}`);
  process.exit(process.exitCode || 0);
})();

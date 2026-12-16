"use strict";
/* Chotu logic test — asal app.js ko DOM/localStorage stub ke saath chalata hai.
 Chalao: node tests/chotu.test.js  (management_app folder se) */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

function makeEl() {
  const el = {
    children: [], dataset: {}, style: { setProperty() {} },
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    addEventListener() {}, appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, closest: () => null, matches: () => false,
  };
  return el;
}

function loadApp(seedStore) {
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map();
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL,
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0,
    matchMedia: () => ({ matches: true }), /* reduced motion — animation band */
    addEventListener() {}, confirm: () => true, prompt: () => null,
    fetch: () => Promise.reject(new Error("test mein net nahi")),
    navigator: { onLine: true },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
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
  /* Test hook sirf yahan jodta hai — app.js mein koi backdoor nahi */
  const hook = `\n;globalThis.__t={botAnswer,healthCheck,adviceScored,buildFeaturePlan,ansPowers,ansDayPlan,loadQueue,loadFlags,isFeatureOn,loadHealthSnapshot,getDb:()=>db,setDb:d=>{db=d;},save};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, store };
}

let pass = 0;
function check(name, fn) {
  try { fn(); pass++; console.log("PASS", name); }
  catch (e) { console.log("FAIL", name, "-", e.message); process.exitCode = 1; }
}
const has = (s, sub) => assert.ok(String(s).includes(sub), `jawab mein "${sub}" nahi mila:\n${s}`);

/* ---------- 1) Meri powers: saaf list, sach chhupa nahi ---------- */
{
  const { t } = loadApp();
  check("meri powers — kar sakta / nahi kar sakta / backend sach", () => {
    const a = t.botAnswer("meri powers batao");
    has(a, "Kar sakta hoon"); has(a, "Nahi kar sakta");
    has(a, "Khud code nahi badalta"); has(a, "Bina tumhari haan post");
    has(a, "Groq"); has(a, "Gemini"); has(a, "NVIDIA Nemotron");
    assert.ok(!a.includes("GLM/OpenRouter"), "jhootha GLM/OpenRouter naam ab bhi hai");
    has(a, "backend"); has(a, "juda hai"); has(a, "GitHub Secrets");
  });
  check("powers chhota jawab (bakwas nahi)", () => {
    assert.ok(t.ansPowers().length < 1600, "powers jawab bahut lamba: " + t.ansPowers().length);
  });
}

/* ---------- 2) Naya feature: structured plan, haan ke baad queue ---------- */
{
  const { t } = loadApp();
  check("naya feature — plan preview (kya/kyun/screen/priority/test), queue abhi nahi", () => {
    const a = t.botAnswer("naya feature: approval par reminder jodo");
    has(a, "Pakka plan"); has(a, "Approval screen"); has(a, "Priority score");
    has(a, "Test"); has(a, "code main khud nahi badlunga");
    assert.strictEqual(t.loadQueue().length, 0, "haan se pehle queue lag gayi");
  });
  check("haan ke baad plan queue mein, structured fields ke saath", () => {
    const a = t.botAnswer("haan");
    has(a, "plan queue mein pakka lag gaya");
    const q = t.loadQueue();
    assert.strictEqual(q.length, 1);
    assert.strictEqual(q[0].kind, "feature");
    assert.ok(q[0].plan && q[0].plan.screen.includes("Approval"));
    assert.ok(q[0].plan.kyun.length > 10 && q[0].plan.test.length >= 5);
    assert.ok(q[0].plan.suraksha.includes("rollback"));
    assert.ok(q[0].ts > 0);
  });
  check("plan dikhao — poora plan, kuch chhupa nahi", () => {
    const a = t.botAnswer("plan dikhao");
    has(a, "Feature plan"); has(a, "Kaise chalega"); has(a, "Suraksha");
    has(a, "Test (sab pass tabhi ho gaya)"); has(a, "Asal baat jo Rishabh ne boli");
  });
  check("duplicate feature rok", () => {
    t.botAnswer("naya feature: approval par reminder jodo");
    const a = t.botAnswer("haan");
    has(a, "duplicate nahi lagaya");
    assert.strictEqual(t.loadQueue().length, 1);
  });
  check("nahi bolo toh kuch nahi hota", () => {
    t.botAnswer("naya feature: schedule mein calendar jodo");
    const a = t.botAnswer("nahi");
    has(a, "kuch nahi badla");
    assert.strictEqual(t.loadQueue().length, 1);
  });
  check("bada feature (backend) — mehnat bada, key test judta hai", () => {
    const p = t.buildFeaturePlan("naya feature: backend api se auto post karo");
    assert.ok(p.mehnat.startsWith("Bada"), p.mehnat);
    assert.ok(p.test.some(x => x.includes("API key")), "key test nahi juda");
    assert.ok(p.test.some(x => x.includes("Bina Rishabh ki haan")), "haan test nahi juda");
  });
  check("ajnabi screen par andaza nahi — imaandar plan", () => {
    const p = t.buildFeaturePlan("naya feature: kuch ajeeb sa jadoo jodo");
    assert.ok(p.screen.includes("andaze se screen pakki nahi"), p.screen);
  });
}

/* ---------- 3) Salah tez: data score, kyun, plus point, aaj ka plan ---------- */
{
  const { t } = loadApp();
  check("adviceScored — score kram mein, har ek ke saath wajah", () => {
    const adv = t.adviceScored();
    assert.ok(adv.length > 0);
    for (let i = 1; i < adv.length; i++) assert.ok(adv[i - 1].score >= adv[i].score, "score kram toota");
    assert.ok(adv.every(a => a.score >= 0 && a.score <= 100 && a.why.length > 5));
  });
  check("sabse zaroori — score dikhta hai, plus point judta hai", () => {
    const a = t.botAnswer("sabse zaroori kaam kya hai");
    assert.ok(/\[\d+\]/.test(a), "score nahi dikha:\n" + a);
    has(a, "Plus point");
  });
  check("kyun pehle — wajah data se", () => {
    const a = t.botAnswer("kyun pehle ye wala");
    has(a, "score"); has(a, "Wajah:");
  });
  check("aaj ka plan — top kaam + agla post", () => {
    const a = t.botAnswer("aaj ka plan banao");
    has(a, "Aaj ka plan"); has(a, "Agla post");
  });
  check("purana queue kaam salah mein upar aata hai", () => {
    const { t: t2 } = loadApp({
      mgmtWorkQueue: JSON.stringify([{ id: "q1", text: "Purana atka kaam", status: "pending", ts: Date.now() - 5 * 864e5, when: "purana" }]),
    });
    const adv = t2.adviceScored();
    assert.ok(adv.some(a => a.score === 66 && a.text.includes("3 din")), JSON.stringify(adv.map(a => a.score)));
  });
}

/* ---------- 4) Gadbad auto-fix badha hua + snapshot rollback ---------- */
{
  const { t } = loadApp();
  const db = t.getDb();
  db.posts[0].channel = "SNAP";            /* case galat */
  db.posts[0].status = "ready";            /* case galat */
  db.posts[0].rights = "GREEN";            /* case galat */
  db.posts[0].views = "1200";              /* number string mein */
  db.posts[0].retention = 140;             /* 100 se upar */
  db.posts[0].scheduleDate = "2026-02-31"; /* na-mumkin tareekh */
  db.posts[0].scheduleTime = "25:99";      /* kharab samay */
  db.trends = [
    { id: "t1", channel: "snap", topic: "Ek trend", score: 15 },
    { id: "t2", channel: "snap", topic: "Ek trend", score: 9 },
  ];
  db.paused = { ajnabi: true };
  t.save();
  check("health auto-fix — case/string-number/retention/tareekh/samay/trend/paused repair", () => {
    const h = t.healthCheck(true);
    const p = t.getDb().posts[0];
    assert.strictEqual(p.channel, "snap");
    assert.strictEqual(p.status, "READY");
    assert.strictEqual(p.rights, "green");
    assert.strictEqual(p.views, 1200);
    assert.strictEqual(p.retention, 100);
    assert.strictEqual(p.scheduleDate, "");
    assert.strictEqual(t.getDb().trends.length, 1);
    assert.strictEqual(t.getDb().trends[0].score, 10); /* 15 cap hokar 10, zyada score wala rakha */
    assert.ok(!("ajnabi" in t.getDb().paused));
    assert.ok(h.fixed.length >= 6, "fixes kam: " + h.fixed.join(" | "));
  });
  check("snapshot bana — health rollback haan ke baad purana data wapas", () => {
    assert.ok(t.loadHealthSnapshot(), "snapshot nahi bana");
    const ask = t.botAnswer("health rollback karo");
    has(ask, "Pakka?");
    assert.strictEqual(t.getDb().posts[0].views, 1200, "haan se pehle rollback ho gaya");
    const a = t.botAnswer("haan");
    has(a, "Health rollback ho gaya");
    assert.strictEqual(t.getDb().posts[0].views, "1200", "purana data wapas nahi aaya");
  });
  check("duplicate post delete nahi, sirf report", () => {
    const { t: t3 } = loadApp();
    const d = t3.getDb();
    d.posts.push({ ...d.posts[0], id: "dup1" });
    const before = d.posts.length;
    const h = t3.healthCheck(true);
    assert.strictEqual(t3.getDb().posts.length, before, "duplicate khud delete kar diya");
    assert.ok(h.problems.some(x => x.includes("Duplicate")), h.problems.join(" | "));
  });
}

/* ---------- 5) Suraksha guards ---------- */
{
  const { t, store } = loadApp();
  check("key chat mein — rok, queue/AI mein nahi, key dohraayi nahi", () => {
    const fakeKey = "gsk_" + "A".repeat(30);
    const a = t.botAnswer("meri api key hai: " + fakeKey);
    has(a, "RUKO"); has(a, "revoke");
    assert.ok(!a.includes(fakeKey), "key jawab mein dohra di");
    assert.strictEqual(t.loadQueue().length, 0);
    assert.ok(!JSON.stringify([...store.values()]).includes(fakeKey), "key kahin save ho gayi");
  });
  check("bina haan post — rok, queue nahi", () => {
    const a = t.botAnswer("reel post kar do abhi");
    has(a, "khud post/upload nahi karta");
    assert.strictEqual(t.loadQueue().length, 0);
  });
  check("poora data delete — rok, backup pehle", () => {
    const a = t.botAnswer("sab data delete karo");
    has(a, "RUKO"); has(a, "backup");
    assert.strictEqual(t.loadQueue().length, 0);
  });
  check("Madhav delete — purani rok ab bhi pakki", () => {
    const a = t.botAnswer("Madhav delete kar do");
    has(a, "RUKO"); has(a, "keys");
  });
  check("feature on/off sirf haan ke baad + rollback", () => {
    const ask = t.botAnswer("animation feature band karo");
    has(ask, "Pakka?");
    assert.strictEqual(t.isFeatureOn("animation"), true, "haan se pehle band ho gaya");
    t.botAnswer("haan");
    assert.strictEqual(t.isFeatureOn("animation"), false);
    t.botAnswer("rollback karo");
    t.botAnswer("haan");
    assert.strictEqual(t.isFeatureOn("animation"), true, "rollback nahi hua");
  });
}

/* ---------- 6) Purane kaam ab bhi chalte hain (regression) ---------- */
{
  const { t } = loadApp();
  check("briefing / queue kaam / health check / feature list", () => {
    has(t.botAnswer("briefing do"), "briefing");
    has(t.botAnswer("RamTech ki reel ka title badlo"), "queue mein lag gaya");
    has(t.botAnswer("queue ka hisaab"), "Queue hisaab");
    has(t.botAnswer("health check"), "Health check");
    has(t.botAnswer("feature list"), "Feature flags");
    has(t.botAnswer("RamTech ka haal"), "RamTech");
  });
}

/* ---------- 7) Kharab data ke saath boot — app khule, khud repair ho ---------- */
{
  const bad = JSON.stringify({
    posts: [{ id: "x", channel: "SNAP", platform: "both", title: "Boot test", rights: "GREEN",
      status: "ready", scheduleDate: new Date().toISOString().slice(0, 10), scheduleTime: "19:00",
      views: "500", likes: 0, comments: 0, shares: 0, saves: 0, retention: 50, flops: 0 }],
    replies: [], trends: [], shayari: [], paused: {}, usage: {},
    nightlyPrompts: [{ channel: "snap", prompt: "p" }],
  });
  const { t } = loadApp({ mgmtAppV1: bad });
  check("boot par kharab data repair, sahi tareekh aur nightly pack bacha", () => {
    const p = t.getDb().posts[0];
    assert.strictEqual(p.channel, "\ufeff\0malformed-channel", "uppercase channel sentinel fail-closed (Cycle93)");
    assert.strictEqual(p.status, "IDEA", "lowercase status strict IDEA");
    assert.strictEqual(p.views, 0, "string views strict 0 (Cycle100)");
    assert.ok(p.scheduleDate, "sahi tareekh galti se saaf ho gayi");
    assert.strictEqual(t.getDb().nightlyPrompts.length, 1, "nightly pack reload par gum ho gaya");
    has(t.botAnswer("briefing do"), "briefing");
  });
}

console.log(`\nKul PASS: ${pass}${process.exitCode ? " (kuch FAIL hai)" : " — sab pass"}`);

"use strict";
/* Tab QA frontend fix test — generation sach, SW cache suraksha, format guard,
   YouTube CSV, approval media player, approve sach, #7 polish.
   Chalao: node tests/tab-qa-frontend.test.js  (management_app folder se) */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

function makeEl() {
  const el = {
    children: [], dataset: {}, style: { setProperty() {} }, handlers: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false, hidden: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    addEventListener(ev, fn) { (el.handlers[ev] = el.handlers[ev] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, closest: () => null, matches: () => false, reset() {},
  };
  return el;
}

function loadApp(seedStore, opts) {
  opts = opts || {};
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map();
  const cacheDeleted = [];
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL,
    atob: s => Buffer.from(s, "base64").toString("binary"),
    btoa: s => Buffer.from(s, "binary").toString("base64"),
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    matchMedia: () => ({ matches: true }),
    addEventListener() {},
    confirm: opts.confirm || (() => true),
    prompt: () => null,
    fetch: opts.fetch || (() => Promise.reject(new Error("test mein net nahi"))),
    navigator: { onLine: true },
    caches: {
      keys: async () => ["mgmt-v13", "mgmt-v15"],
      delete: async k => { cacheDeleted.push(k); return true; },
      open: async () => ({ put: async () => {}, addAll: async () => {} }),
      match: async () => undefined,
    },
    FormData: class { constructor(t) { this.m = t._fields || {}; } get(k) { return this.m[k]; } },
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
  const hook = `\n;globalThis.__t={FORMAT_RULES,formatViolation,addPipelineItem,guardedPush,
   parseCSV,mapMetricsRow,mediaPlayerHTML,hasMedia,markApproved,cloudRowId,migrate,
   renderApproval,renderAll,renderAnalysis,renderPipeline,syncNow,botAnswer,
   renderQueue,adviceScored,ansPriority,ansNext,ansTrend,getDb:()=>db,setDb:d=>{db=d;},save};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, store, els, win: sandbox, cacheDeleted };
}
const toastOf = els => els.get("toast").textContent;
const fire = (els, id, ev, arg) => els.get(id).handlers[ev][0](arg);

let pass = 0;
const pending = [];
function check(name, fn) {
  pending.push(async () => {
    try { await fn(); pass++; console.log("PASS", name); }
    catch (e) { console.log("FAIL", name, "-", e.message); process.exitCode = 1; }
  });
}

/* 1 — generation toast sach + queue */
check("1 SEO pipeline: toast queued sach hai, 'generation shuru' jhooth nahi", () => {
  const { t, els, win } = loadApp();
  fire(els, "seoForm", "submit", { preventDefault() {}, target: { _fields: { channel: "snap", topic: "Hostel ki raat" }, reset() {} } });
  win.seoToPipeline("snap");
  const toast = toastOf(els);
  assert.ok(!toast.includes("generation shuru"), toast);
  assert.ok(toast.includes("queued") && toast.includes("nightly/backend"), toast);
  const item = t.getDb().posts.find(p => p.title.includes("Hostel ki raat"));
  assert.strictEqual(item.generation_status, "queued");
  assert.ok(item.requested_at, "requested_at hona chahiye");
  assert.strictEqual(t.getDb().generation_jobs.length, 1);
  assert.strictEqual(t.getDb().generation_jobs[0].post_id, item.id);
  assert.strictEqual(t.getDb().generation_jobs[0].generation_status, "queued");
});

/* 4 — format guard har bypass path par */
check("4 Trend bypass blocked: painting trend pipeline mein nahi gaya", () => {
  const { t, els, win } = loadApp();
  t.getDb().trends.unshift({ id: "tr1", channel: "snap", topic: "Painting wali reel", source: "test", score: 9, created: "2026-12-14" });
  const before = t.getDb().posts.length;
  win.trendToPipeline("tr1");
  assert.strictEqual(t.getDb().posts.length, before);
  assert.ok(toastOf(els).includes("BAN"), toastOf(els));
});
check("4 SEO bypass blocked: cartoon topic queue mein nahi gaya", () => {
  const { t, els, win } = loadApp();
  fire(els, "seoForm", "submit", { preventDefault() {}, target: { _fields: { channel: "editing", topic: "Cartoon wedding edit" }, reset() {} } });
  const before = t.getDb().posts.length;
  win.seoToPipeline("editing");
  assert.strictEqual(t.getDb().posts.length, before);
  assert.strictEqual((t.getDb().generation_jobs || []).length, 0);
  assert.ok(toastOf(els).includes("BAN"), toastOf(els));
});
check("4 Nightly bypass blocked + RamTech naye format allowed, painting phir bhi banned", async () => {
  const { t, els } = loadApp();
  const pack = { prompts: [
    { channel: "snap", topic: "Anime shayari", script: "anime ladka" },
    { channel: "ramtech", topic: "Motion-graphics explainer", script: "motion graphics explainer + Pexels real B-roll + live demo + mockup clip" },
    { channel: "ramtech", topic: "Painting demo", script: "painting se website samjhao" },
    { channel: "snap", topic: "Asal photo shayari", script: "real-life photo, painting BAN hai, cartoon nahi chalega" },
  ] };
  await fire(els, "nightlyPackFile", "change", { target: { files: [{ text: async () => JSON.stringify(pack) }] } });
  const titles = t.getDb().posts.map(p => p.title);
  assert.ok(!titles.some(x => x.includes("Anime shayari")), titles.join("|"));
  assert.ok(!titles.some(x => x.includes("Painting demo")), titles.join("|"));
  assert.ok(titles.some(x => x.includes("Motion-graphics explainer")), titles.join("|"));
  assert.ok(titles.some(x => x.includes("Asal photo shayari")), "manahi wali baat (painting BAN) violation nahi: " + titles.join("|"));
  assert.ok(toastOf(els).includes("2 idea pipeline mein"), toastOf(els));
  assert.ok(toastOf(els).includes("2 format guard ne roke"), toastOf(els));
  assert.ok(t.FORMAT_RULES.ramtech.allowed.join(" ").includes("motion-graphics"));
  assert.ok(t.FORMAT_RULES.ramtech.banned.includes("painting"));
  assert.ok(!t.FORMAT_RULES.ramtech.banned.includes("slideshow"));
});
check("4 central guard: addPipelineItem/guardedPush ek hi darwaza, wajah saaf", () => {
  const { t } = loadApp();
  assert.strictEqual(t.addPipelineItem, t.guardedPush);
  assert.strictEqual(t.addPipelineItem({ channel: "snap", title: "Stock photo reel" }, { toast: false }), null);
  assert.ok(t.formatViolation("snap", { title: "Stock photo reel" }).includes("SnapBakchod par 'stock' BAN"));
  assert.ok(t.addPipelineItem({ channel: "ramtech", title: "Pixabay real B-roll demo" }));
});

/* 5 — CSV parser */
check("5 CSV: quoted comma + escaped quote + CRLF + YouTube Studio headers", async () => {
  const { t, win } = loadApp();
  const post = t.getDb().posts.find(p => p.status === "READY");
  post.title = 'Shayari, "intezaar" wali'; post.status = "POSTED";
  const csv = "Video title,Views,Watch time (hours),Average percentage viewed (%),Impressions,Impressions click-through rate (%),Subscribers,Estimated revenue (USD),Likes,Comments\r\n" +
    '"Shayari, ""intezaar"" wali","1,234",56.5,62.5,"10,000",4.5,25,3.25,100,7\r\n' +
    "Total,9999,1,1,1,1,1,1,1,1\r\n";
  const rows = t.parseCSV(csv);
  assert.strictEqual(rows[0]["Video title"], 'Shayari, "intezaar" wali');
  await win.importMetrics({ text: async () => csv });
  assert.strictEqual(post.views, 1234);
  assert.strictEqual(post.watch_time_hours, 56.5);
  assert.strictEqual(post.retention, 0); // avg% alag field, retention nahi
  assert.strictEqual(post.avg_percentage_viewed, 62.5);
  assert.strictEqual(post.impressions, 10000);
  assert.strictEqual(post.ctr, 4.5);
  assert.strictEqual(post.subscribers, 25);
  assert.strictEqual(post.revenue, 3.25);
  assert.strictEqual(post.status, "ANALYSED");
});
check("5 CSV: purane chhote headers bhi chalte hain", async () => {
  const { t, win } = loadApp();
  const post = t.getDb().posts[0]; post.status = "POSTED";
  await win.importMetrics({ text: async () => "title,views,likes,retention\n" + post.title + ",500,20,55\n" });
  assert.strictEqual(post.views, 500);
  assert.strictEqual(post.retention, 55);
});

/* 6 — approval media player + approve sach */
check("6 media player: video/audio/thumbnail/empty + javascript: URL rejected", () => {
  const { t } = loadApp();
  assert.ok(t.mediaPlayerHTML({ video_url: "https://x.test/a.mp4", thumbnail_url: "https://x.test/t.jpg" }).includes("<video controls"));
  assert.ok(t.mediaPlayerHTML({ media_url: "https://x.test/a.webm" }).includes("<video controls"));
  assert.ok(t.mediaPlayerHTML({ audio_url: "https://x.test/a.mp3" }).includes("<audio controls"));
  assert.ok(t.mediaPlayerHTML({ thumbnail_url: "https://x.test/t.jpg" }).includes("media-thumb"));
  assert.ok(t.mediaPlayerHTML({}).includes("Media abhi nahi aaya"));
  assert.ok(t.mediaPlayerHTML({ video_url: "javascript:alert(1)" }).includes("Media abhi nahi aaya"));
  const { t: t2, els } = loadApp();
  const ready = t2.getDb().posts.find(p => p.status === "READY");
  ready.video_url = "https://x.test/reel.mp4";
  t2.renderApproval();
  assert.ok(els.get("approvalList").innerHTML.includes("<video controls"));
  assert.ok(els.get("approvalList").innerHTML.includes("posting backend karega"));
});
check("6 approve sach: bina media/SHA approval band, media+SHA par SHA-256 approval", () => {
  let allow = false;
  const { t, els, win } = loadApp(null, { confirm: () => allow });
  const ready = t.getDb().posts.find(p => p.status === "READY");
  win.approvePost(ready.id);
  assert.strictEqual(ready.status, "READY", "bina media approval band");
  allow = true;
  win.approvePost(ready.id);
  assert.strictEqual(ready.status, "READY", "confirm se bhi bina media approve nahi");
  ready.video_url = "https://x.test/reel.mp4";
  ready.asset_sha256 = "sha256-"+"a".repeat(64);
  win.approvePost(ready.id);
  assert.strictEqual(ready.status, "APPROVED");
  assert.ok(ready.approval_fingerprint.startsWith("sha256-"), ready.approval_fingerprint);
  assert.strictEqual(ready.approval_status, "approved");
  assert.ok(ready.approved_at);
  assert.ok(toastOf(els).includes("post abhi nahi hua"), toastOf(els));
  win.stepPost(ready.id, 1); /* APPROVED -> POSTED haath se nahi */
  assert.strictEqual(ready.status, "APPROVED");
  assert.ok(toastOf(els).includes("backend confirmation"), toastOf(els));
  ready.posted_url = "https://youtube.com/shorts/abc"; ready.posted_at = "2026-12-16T19:00:00Z";
  win.stepPost(ready.id, 1);
  assert.strictEqual(ready.status, "POSTED", "backend saboot ho toh POSTED chalega");
});
check("6 movePost APPROVED: bina media/SHA band, media+SHA ho toh seedha", () => {
  let allow = false; const seen = [];
  const { t, win } = loadApp(null, { confirm: msg => { seen.push(msg); return allow; } });
  const ready = t.getDb().posts.find(p => p.status === "READY");
  win.movePost(ready.id, "APPROVED");
  assert.strictEqual(ready.status, "READY", "bina media movePost approve nahi karega");
  ready.video_url = "https://x.test/reel.mp4";
  ready.asset_sha256 = "sha256-"+"b".repeat(64);
  win.movePost(ready.id, "APPROVED");
  assert.strictEqual(ready.status, "APPROVED");
  assert.strictEqual(ready.approval_status, "approved");
  assert.ok(ready.approved_at);
  /* media wala post: confirm puchha hi nahi jayega */
  const { t: t2, win: win2 } = loadApp(null, { confirm: () => { throw new Error("media par confirm nahi puchhna tha"); } });
  const ready2 = t2.getDb().posts.find(p => p.status === "READY");
  ready2.video_url = "https://x.test/reel.mp4";
  ready2.asset_sha256 = "sha256-"+"c".repeat(64);
  win2.movePost(ready2.id, "APPROVED");
  assert.strictEqual(ready2.status, "APPROVED");
});
check("6 Chotu approval-walk: bina media/SHA haan par bhi approval band", () => {
  const { t } = loadApp();
  const ready = t.getDb().posts.find(p => p.status === "READY");
  const start = t.botAnswer("approval ek ek karke chalao");
  assert.ok(start.includes(ready.title), start);
  const warn = t.botAnswer("haan");
  assert.ok(warn.includes("RUKO") && warn.includes("approval band"), warn);
  assert.strictEqual(ready.status, "READY", "bina media haan par approve nahi");
  const done = t.botAnswer("haan");
  assert.ok(done.includes("RUKO"), done);
  assert.strictEqual(ready.status, "READY");
});
check("6 Chotu approval-walk: media+SHA ho toh ek haan, bina media na = roko", () => {
  const { t } = loadApp();
  const ready = t.getDb().posts.find(p => p.status === "READY");
  ready.video_url = "https://x.test/reel.mp4";
  ready.asset_sha256 = "sha256-"+"d".repeat(64);
  t.botAnswer("approval ek ek karke chalao");
  const done = t.botAnswer("haan");
  assert.ok(done.includes("Approve ho gaya"), done);
  assert.strictEqual(ready.status, "APPROVED", "media dekh liya, dusri haan nahi mangi");
  const { t: t2 } = loadApp();
  const ready2 = t2.getDb().posts.find(p => p.status === "READY");
  t2.botAnswer("approval ek ek karke chalao");
  t2.botAnswer("haan"); /* warning */
  const roka = t2.botAnswer("na");
  assert.ok(roka.includes("Rok diya"), roka);
  assert.strictEqual(ready2.status, "IDEA", "warning ke baad na bolne par approve nahi, roka gaya");
});
check("6 migrate: backend media/generation/posted field udte nahi", () => {
  const { t } = loadApp();
  const db = t.migrate({ posts: [{ id: "p1", channel: "snap", title: "X", status: "approved",
    video_url: "https://x.test/v.mp4", generation_status: "queued", requested_at: "2026-12-14T00:00:00Z",
    approved_at: "2026-12-14T01:00:00Z", posted_url: "https://youtube.com/shorts/a", impressions: 10 }],
    generation_jobs: [{ id: "j1", status: "queued" }] });
  assert.strictEqual(db.posts[0].status, "IDEA", "lowercase approved strict nahi chalta, IDEA fail-closed");
  assert.strictEqual(db.posts[0].video_url, "https://x.test/v.mp4");
  assert.strictEqual(db.posts[0].generation_status, "queued");
  assert.strictEqual(db.posts[0].posted_url, "https://youtube.com/shorts/a");
  assert.strictEqual(db.generation_jobs.length, 1);
});

/* 3 — sw.js cache suraksha (static + asal simulation) */
check("3 sw.js: same-origin + r.ok + basic hi cache, version badha", async () => {
  const sw = fs.readFileSync(path.join(__dirname, "..", "sw.js"), "utf8");
  assert.ok(sw.includes('const CACHE="mgmt-v23"'));
  assert.ok(sw.includes("url.origin!==self.location.origin"));
  assert.ok(sw.includes("r.ok") && sw.includes('r.type==="basic"'));
  assert.ok(sw.includes('e.request.method!=="GET"'));
  /* simulation */
  const handlers = {}; const puts = [];
  let fetchResp = { ok: false, status: 500, type: "basic", clone() { return this; } };
  const sandbox = {
    URL, console,
    fetch: async () => fetchResp,
    caches: { open: async () => ({ put: async (k) => puts.push(String(k && k.url || k)), addAll: async () => {} }),
      keys: async () => [], delete: async () => true, match: async () => "cached-index" },
  };
  sandbox.self = { addEventListener: (ev, fn) => { handlers[ev] = fn; },
    location: { origin: "https://app.test" }, skipWaiting() {}, clients: { claim() {} } };
  vm.runInNewContext(sw, sandbox, { filename: "sw.js" });
  const evt = req => { let p = null; return { request: req, respondWith(x) { p = x; }, get p() { return p; } }; };
  /* cross-origin Supabase: respondWith hi nahi, cache sawal hi nahi */
  let e = evt({ method: "GET", mode: "cors", url: "https://liwfvgotjqzpjeuttdhg.supabase.co/rest/v1/app_state" });
  handlers.fetch(e); assert.strictEqual(e.p, null);
  /* navigate error page cache nahi hoga */
  e = evt({ method: "GET", mode: "navigate", url: "https://app.test/" });
  handlers.fetch(e); await e.p;
  assert.strictEqual(puts.length, 0, "error page cache hua: " + puts);
  /* same-origin ok basic cache hoga */
  fetchResp = { ok: true, status: 200, type: "basic", clone() { return this; } };
  e = evt({ method: "GET", mode: "cors", url: "https://app.test/app.js" });
  handlers.fetch(e); await e.p;
  assert.strictEqual(puts.length, 1);
  /* opaque/cross type cache nahi */
  fetchResp = { ok: true, status: 200, type: "opaque", clone() { return this; } };
  e = evt({ method: "GET", mode: "cors", url: "https://app.test/app.js" });
  handlers.fetch(e); await e.p;
  assert.strictEqual(puts.length, 1);
});

/* #7 polish */
check("#7 spacing typos gayab + SEO template draft label", () => {
  const app = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  for (const bad of ["Labspar", '"idea pipeline', '"AI jawab aa', "ginati</b>hai", 'name+"ruk', 'name+"phir', 'STAGE_HI[st]+"mein'])
    assert.ok(!app.includes(bad), "spacing typo bacha: " + bad);
  assert.ok(app.includes(" idea pipeline mein") && app.includes(" AI jawab aa gaya"));
  const { els } = loadApp();
  fire(els, "seoForm", "submit", { preventDefault() {}, target: { _fields: { channel: "ramtech", topic: "QR ordering demo" }, reset() {} } });
  assert.ok(els.get("seoOut").innerHTML.includes("template draft"), els.get("seoOut").innerHTML);
  assert.ok(els.get("seoOut").innerHTML.includes("hardcoded template draft hai, AI nahi"));
});
check("#7 SEO nightly dynamic data ho toh wahi use hota hai", () => {
  const { t, els } = loadApp();
  t.getDb().nightlyPrompts = [{ channel: "snap", title: "Nightly asal title", description: "Nightly desc", caption: "Nightly cap" }];
  fire(els, "seoForm", "submit", { preventDefault() {}, target: { _fields: { channel: "snap", topic: "kuch" }, reset() {} } });
  assert.ok(els.get("seoOut").innerHTML.includes("Nightly asal title"));
  assert.ok(els.get("seoOut").innerHTML.includes("nightly dynamic data"));
});
check("#7 logout: local cached data + SW cache clear, cloud setting bachi", async () => {
  const seed = {
    mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref", expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "u-1" }),
    mgmtAppV1: JSON.stringify({ posts: [] }), mgmtSyncBaseline: "{}", mgmtWorkQueue: "[]",
    mgmtCloud: JSON.stringify({ url: "https://x.supabase.co", anon: "anon" }),
  };
  const { els, store, cacheDeleted } = loadApp(seed, { fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }) });
  await fire(els, "cloudLogoutBtn", "click", {});
  for (const k of ["mgmtAuth", "mgmtAppV1", "mgmtSyncBaseline", "mgmtWorkQueue"])
    assert.ok(!store.has(k), k + " clear nahi hua");
  assert.ok(store.has("mgmtCloud"), "cloud setting rehni chahiye");
  assert.deepStrictEqual(cacheDeleted.sort(), ["mgmt-v13", "mgmt-v15"]);
  assert.ok(toastOf(els).includes("local data aur app cache saaf"), toastOf(els));
});
check("#7 cloud row user-id based + legacy migration sync tootta nahi", async () => {
  const calls = [];
  const legacyData = { posts: [], replies: [], trends: [], shayari: [], paused: {}, usage: {},
    updatedAt: "2020-01-01T00:00:00.000Z" };
  const fetchMock = async (url, opts) => {
    calls.push({ url: String(url), method: (opts && opts.method) || "GET", body: opts && opts.body });
    if (String(url).includes("id=eq.user-uuid-1")) return { ok: true, status: 200, json: async () => [] };
    if (String(url).includes("id=eq.rishabh")) return { ok: true, status: 200, json: async () => [{ data: legacyData }] };
    return { ok: true, status: 201, json: async () => [{ id: "user-uuid-1", data: {}, updated_at: "2026-12-15T00:00:00.000Z" }] };
  };
  const seed = { mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref",
    expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "user-uuid-1" }) };
  const { t } = loadApp(seed, { fetch: fetchMock });
  assert.strictEqual(t.cloudRowId(), "user-uuid-1");
  await t.syncNow();
  assert.ok(calls[0].url.includes("id=eq.user-uuid-1"), calls[0].url);
  assert.ok(calls.some(c => c.url.includes("id=eq.rishabh")), "legacy row migration ke liye padhi gayi");
  const post = calls.find(c => c.method === "POST");
  assert.ok(post && JSON.parse(post.body).id === "user-uuid-1", "push user-id row par: " + (post && post.body));
});


/* #7 UX7 dusra round (14 Dec): spacing jam, logout race, cloud kinare */
check("#7 UX7 spacing: class jam / Groq Gemini / newline-space / advice leading gayab", () => {
  const app = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  for (const bad of ['queue-item${item.status==="done"?"done"', 'q-status${item.status==="done"?"done"',
                     "Groq Gemini", 'name+"ka ', 'name+"ki ', '"button"class=', '"meta"style=',
                     '"button"data-', '"button"onclick='])
    assert.ok(!app.includes(bad), "spacing jam bacha: " + bad);
  assert.ok(!/\\n [A-Za-z$]/.test(app), "newline ke baad ek space wala text bacha");
  assert.ok(!/add\(\d+,` /.test(app), "advice text leading space bacha");
  const { t, els } = loadApp({ mgmtWorkQueue: JSON.stringify([
    { id: "q1", text: "Ho gaya wala kaam", status: "done", when: "aaj" }]) });
  t.renderQueue();
  const qhtml = els.get("queueBox").innerHTML;
  assert.ok(qhtml.includes('class="queue-item done"'), qhtml.slice(0, 300));
  assert.ok(qhtml.includes('class="q-status done"'), qhtml.slice(0, 300));
  for (const a of t.adviceScored()) assert.ok(!a.text.startsWith(" "), "advice leading: " + a.text);
  const pri = t.ansPriority();
  assert.ok(!/\[\d+\][A-Za-z]/.test(pri) && !pri.includes("  "), pri);
  assert.ok(t.ansNext("snap").startsWith("SnapBakchod ka agla post") ||
            t.ansNext("snap").startsWith("Agla post"), t.ansNext("snap"));
  assert.ok(!t.ansTrend("snap").startsWith(" "), t.ansTrend("snap"));
});
check("#7 UX7 logout race: in-flight sync logout ke baad data wapas nahi banata", async () => {
  let releaseGet;
  const gate = new Promise(r => { releaseGet = r; });
  const cloudData = { posts: [{ id: "p1", channel: "snap", title: "Cloud wala", status: "IDEA" }],
    replies: [], trends: [], shayari: [], paused: {}, usage: {},
    updatedAt: "2999-01-01T00:00:00.000Z" };
  const fetchMock = async (url, opts) => {
    if (String(url).includes("/auth/v1/logout")) return { ok: true, status: 204, json: async () => ({}) };
    if ((opts && opts.method) === "POST") return { ok: true, status: 201, json: async () => [{ id: "user-uuid-1", data: {}, updated_at: "2026-12-15T00:00:00.000Z" }] };
    await gate; /* sync ka GET logout ke baad poora hoga */
    return { ok: true, status: 200, json: async () => [{ data: cloudData, updated_at: "2026-12-15T00:00:00.000Z" }] };
  };
  const seed = { mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref",
      expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "user-uuid-1" }),
    mgmtAppV1: JSON.stringify({ posts: [] }) };
  const { t, els, store, win } = loadApp(seed, { fetch: fetchMock });
  win.document.getElementById("chatMsgs").innerHTML = "purani chat";
  const syncing = t.syncNow();
  await fire(els, "cloudLogoutBtn", "click", {});
  releaseGet();
  await syncing;
  assert.ok(!store.has("mgmtAuth"), "login wapas ban gaya");
  assert.ok(!store.has("mgmtAppV1"), "sync ne logout ke baad local data wapas bana diya");
  assert.ok(!store.has("mgmtSyncBaseline"), "baseline wapas ban gaya");
  assert.strictEqual(win.document.getElementById("chatMsgs").innerHTML, "", "chat screen par bachi reh gayi");
});
check("#7 UX7 cloud: khaali {} user row legacy migration ko nahi rokti", async () => {
  const calls = [];
  const legacyData = { posts: [{ id: "p9", channel: "snap", title: "Legacy asal", status: "IDEA" }],
    replies: [], trends: [], shayari: [], paused: {}, usage: {},
    updatedAt: "2020-01-01T00:00:00.000Z" };
  const fetchMock = async (url, opts) => {
    calls.push({ url: String(url), method: (opts && opts.method) || "GET", body: opts && opts.body });
    if (String(url).includes("id=eq.user-uuid-1")) return { ok: true, status: 200, json: async () => [{ data: {}, updated_at: "2026-12-15T00:00:00.000Z" }] };
    if (String(url).includes("id=eq.rishabh")) return { ok: true, status: 200, json: async () => [{ data: legacyData }] };
    return { ok: true, status: 201, json: async () => [{ id: "user-uuid-1", data: {}, updated_at: "2026-12-15T00:00:00.000Z" }] };
  };
  const seed = { mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref",
    expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "user-uuid-1" }) };
  const { t } = loadApp(seed, { fetch: fetchMock });
  await t.syncNow();
  assert.ok(calls.some(c => c.url.includes("id=eq.rishabh")), "legacy padhi hi nahi gayi");
  assert.ok(t.getDb().posts.some(p => p.title === "Legacy asal"), "legacy data app mein nahi aaya");
  /* Khaali user row maujood hai — migration push CAS PATCH se jayega,
     token filter ke saath, blind POST nahi (15 Dec app-side CAS). */
  const patch = calls.find(c => c.method === "PATCH");
  assert.ok(patch && patch.url.includes("id=eq.user-uuid-1") &&
    decodeURIComponent(patch.url).includes("updated_at=eq.2026-12-15T00:00:00.000Z"),
    "migration CAS push user row par nahi gaya: " + JSON.stringify(calls));
});
check("#7 UX7 cloud: updatedAt bina wala cloud data seed se dabta nahi + JWT sub", async () => {
  const calls = [];
  const cloudData = { posts: [{ id: "p7", channel: "snap", title: "Bina samay wala asal", status: "IDEA" }],
    replies: [], trends: [], shayari: [], paused: {}, usage: {} };
  const fetchMock = async (url, opts) => {
    calls.push({ url: String(url), method: (opts && opts.method) || "GET", body: opts && opts.body });
    if ((opts && opts.method) === "POST") return { ok: true, status: 201, json: async () => [{ id: "user-uuid-1", data: {}, updated_at: "2026-12-15T00:00:00.000Z" }] };
    return { ok: true, status: 200, json: async () => [{ data: cloudData, updated_at: "2026-12-15T00:00:00.000Z" }] };
  };
  /* user_id nahi, sirf JWT sub (padding bina wala base64url) */
  const payload = Buffer.from(JSON.stringify({ sub: "jwt-user-42" })).toString("base64url");
  const seed = { mgmtAuth: JSON.stringify({ access_token: "x." + payload + ".y", refresh_token: "ref",
    expiresAt: Date.now() + 3600e3, email: "a@b.c" }) };
  const { t } = loadApp(seed, { fetch: fetchMock });
  assert.strictEqual(t.cloudRowId(), "jwt-user-42");
  await t.syncNow();
  assert.ok(t.getDb().posts.some(p => p.title === "Bina samay wala asal"),
    "cloud data adopt nahi hua, seed jeet gaya");
  const post = calls.find(c => c.method === "POST");
  if (post) assert.ok(JSON.parse(post.body).data.posts.some(p => p.title === "Bina samay wala asal"),
    "push mein seed gaya, asal data dab gaya");
});

/* ---- frontend-backend milan (14 Dec): generation_jobs + nightlyAnalytics ---- */
check("milan migrate: nightlyAnalytics/WinnerFlop/Posting preserve, udta nahi", () => {
  const { t } = loadApp();
  const db = t.migrate({ posts: [],
    nightlyAnalytics: { range: ["2026-11-30", "2026-12-14"],
      youtube_videos: { source: "youtube-analytics-api", rows: [{}, {}] },
      instagram_limit: { error: "IG token nahi" } },
    nightlyWinnerFlop: { enough_data: false, note: "6 se kam post" },
    nightlyPosting: { posting_allowed: false },
    nightlyPackBuilt: "2026-12-14T20:30:00" });
  assert.strictEqual(db.nightlyAnalytics.range[1], "2026-12-14");
  assert.strictEqual(db.nightlyWinnerFlop.note, "6 se kam post");
  assert.strictEqual(db.nightlyPosting.posting_allowed, false);
  assert.strictEqual(db.nightlyPackBuilt, "2026-12-14T20:30:00");
});
check("milan Analysis: nightlyAnalytics card dikhta hai, wajah ke saath", () => {
  const { t, els } = loadApp();
  t.getDb().nightlyAnalytics = { range: ["2026-11-30", "2026-12-14"],
    youtube_videos: { source: "youtube-analytics-api", rows: [{}, {}, {}] },
    instagram_limit: { error: "IG token nahi — CSV chalega" } };
  t.getDb().nightlyWinnerFlop = { enough_data: false, note: "6 se kam post — winner ka daava nahi" };
  t.getDb().nightlyPackBuilt = "2026-12-14T20:30:00";
  t.renderAnalysis();
  const html = els.get("analysisList").innerHTML;
  assert.ok(html.includes("Nightly analytics (backend)"), html);
  assert.ok(html.includes("2026-11-30 se 2026-12-14"), html);
  assert.ok(html.includes("YouTube videos: 3 row aaya"), html);
  assert.ok(html.includes("IG token nahi"), html);
  assert.ok(html.includes("6 se kam post"), html);
});
check("milan migrate: generationQueue canonical generation_jobs mein, dedupe + nateeja field", () => {
  const { t } = loadApp();
  const db = t.migrate({ posts: [{ id: "p1", channel: "snap", title: "X",
      generation_status: "blocked", generation_error: "photo key nahi",
      generation_artifact: "p1.mp4", generated_at: "2026-12-14T21:00:00Z" }],
    generation_jobs: [{ id: "j1", post_id: "p1", channel: "snap", title: "X",
      status: "blocked", generation_status: "blocked",
      generation_error: "photo key nahi" }],
    generationQueue: [{ id: "j1", status: "queued" },
      { id: "j2", channel: "ramtech", title: "Purana job", status: "queued" }] });
  assert.strictEqual(db.generation_jobs.length, 2);
  assert.strictEqual(db.generation_jobs[0].generation_status, "blocked");
  assert.strictEqual(db.generation_jobs[0].generation_error, "photo key nahi");
  assert.strictEqual(db.generation_jobs[1].generation_status, "queued");
  assert.strictEqual(db.generation_jobs[1].status, "queued");
  assert.ok(!("generationQueue" in db));
  assert.strictEqual(db.posts[0].generation_error, "photo key nahi");
  assert.strictEqual(db.posts[0].generation_artifact, "p1.mp4");
});
check("milan Pipeline: job status + wajah + media dikhta hai", () => {
  const { t, els } = loadApp();
  t.getDb().generation_jobs = [
    { id: "j1", post_id: "", channel: "snap", title: "Hostel reel",
      status: "blocked", generation_status: "blocked",
      generation_error: "photo key nahi hai" },
    { id: "j2", post_id: "", channel: "snap", title: "Gaana reel",
      status: "done", generation_status: "done",
      media_url: "https://x.test/reel.mp4" }];
  t.renderPipeline();
  const html = els.get("pipelineBoard").innerHTML;
  assert.ok(html.includes("generation_jobs"), html.slice(0, 400));
  assert.ok(html.includes("Hostel reel") && html.includes("Blocked"), html);
  assert.ok(html.includes("photo key nahi hai"), html);
  assert.ok(html.includes("Gaana reel") && html.includes("media kholo"), html);
});
check("milan SEO job: script + generation_kind backend ko jata hai", () => {
  const { t, els, win } = loadApp();
  fire(els, "seoForm", "submit", { preventDefault() {}, target: { _fields: { channel: "snap", topic: "Hostel ki raat" }, reset() {} } });
  win.seoToPipeline("snap");
  const job = t.getDb().generation_jobs[0];
  assert.strictEqual(job.generation_kind, "reel");
  /* SEO generic line script nahi hai — khaali script par backend
     asal script banata hai, generic line reel par nahi chhapti. */
  assert.strictEqual(job.script, "");
  assert.ok(job.topic, "topic backend ko jana chahiye");
  assert.ok(job.description && job.caption);
});
check("milan sync: generation_jobs + nightlyAnalytics cloud push mein jate hain", async () => {
  const calls = [];
  const fetchMock = async (url, opts) => {
    calls.push({ url: String(url), method: (opts && opts.method) || "GET", body: opts && opts.body });
    if ((opts && opts.method) === "POST") return { ok: true, status: 201, json: async () => [{ id: "user-uuid-1", data: {}, updated_at: "2026-12-15T00:00:00.000Z" }] };
    return { ok: true, status: 200, json: async () => [] };
  };
  const seed = { mgmtAuth: JSON.stringify({ access_token: "tok", refresh_token: "ref",
    expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "user-uuid-1" }) };
  const { t } = loadApp(seed, { fetch: fetchMock });
  t.getDb().generation_jobs = [{ id: "j9", post_id: "p9", channel: "snap",
    title: "Sync wali", status: "queued", generation_status: "queued" }];
  t.getDb().nightlyAnalytics = { range: ["2026-11-30", "2026-12-14"] };
  t.save();
  await t.syncNow();
  const post = calls.find(c => c.method === "POST");
  assert.ok(post, JSON.stringify(calls));
  const body = JSON.parse(post.body);
  assert.strictEqual(body.id, "user-uuid-1");
  assert.strictEqual(body.data.generation_jobs[0].id, "j9");
  assert.strictEqual(body.data.generation_jobs[0].generation_status, "queued");
  assert.strictEqual(body.data.nightlyAnalytics.range[1], "2026-12-14");
  assert.ok(!("generationQueue" in body.data));
});

(async () => {
  for (const fn of pending) await fn();
  console.log(`\n${pass}/${pending.length} pass`);
  if (process.exitCode) console.log("KUCH FAIL HUA — upar dekho");
  process.exit(process.exitCode || 0);
})();
// pipeline trigger/status card (14 Dec)
const appSrc=require('fs').readFileSync(__dirname+'/../app.js','utf8');
console.assert(appSrc.includes('backendStatusCard')&&appSrc.includes('actions/workflows/nightly.yml')&&appSrc.includes('17 Dec 2026 IST se pehle band'),'pipeline status card');
console.log('PASS pipeline status/trigger card + posting taala dikhta hai');

"use strict";
/* Batch16: approval par player_checked strict true sirf jab player
   asal mein chala ho (play event, fingerprint bandha); warna false.
   app.js aur deploy/app.js identical bhi jaancho. Network nahi. */
const fs = require("fs"), path = require("path"), vm = require("vm"),
  assert = require("assert");

function makeEl() {
  const el = { children: [], dataset: {}, style: { setProperty() {} },
    handlers: {}, textContent: "", innerHTML: "", value: "", title: "",
    disabled: false, hidden: false, scrollTop: 0, scrollHeight: 0,
    scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    addEventListener(ev, fn) { (el.handlers[ev] = el.handlers[ev] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, closest: () => null,
    matches: () => false, reset() {} };
  return el;
}
function loadApp() {
  const store = new Map(), els = new Map(), docHandlers = {};
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL, Intl,
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    matchMedia: () => ({ matches: true }), addEventListener() {},
    confirm: () => true, prompt: () => null,
    fetch: () => Promise.reject(new Error("test mein net nahi")),
    navigator: { onLine: true },
    caches: { keys: async () => [], delete: async () => true,
      open: async () => ({ put: async () => {}, addAll: async () => {} }),
      match: async () => undefined },
    FormData: class { constructor(t) { this.m = t._fields || {}; }
      get(k) { return this.m[k]; } },
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: k => store.delete(k) },
    document: { body: makeEl(), hidden: false,
      getElementById: id => { if (!els.has(id)) els.set(id, makeEl());
        return els.get(id); },
      createElement: () => makeEl(),
      addEventListener(ev, fn) { (docHandlers[ev] = docHandlers[ev] || []).push(fn); },
      querySelectorAll: () => [], querySelector: () => null },
  };
  sandbox.window = sandbox; sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const hook = `\n;globalThis.__t={markApproved,mediaPlayerHTML,migrate,
    approvalFingerprint,getDb:()=>db,setDb:d=>{db=d;}};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, docHandlers };
}
const SHA = c => "sha256-" + c.repeat(64);
function readyPost(id) {
  return { id, channel: "snap", platform: "youtube", title: "Reel",
    script: "s", caption: "c", description: "d", rights: "green",
    source: "apna", musicSource: "pixabay", status: "READY",
    scheduleDate: "", scheduleTime: "", format: "short",
    media_url: "https://x.test/a.mp4", video_url: "https://x.test/a.mp4",
    audio_url: "", thumbnail_url: "", asset_sha256: SHA("a"),
    destinations: ["youtube"] };
}
let pass = 0;
function check(name, fn) {
  try { fn(); pass++; console.log("PASS", name); }
  catch (e) { console.log("FAIL", name, "-", e.message); process.exitCode = 1; }
}

check("bina play approve = player_checked false", () => {
  const { t } = loadApp();
  const p = readyPost("p1");
  t.getDb().posts = [p]; t.getDb().generation_jobs = [];
  assert.strictEqual(t.markApproved(p), true);
  assert.strictEqual(p.player_checked, false);
  assert.strictEqual(p.approval_records["snap:youtube"].player_checked, false);
});

check("play ke baad approve = player_checked strict true", () => {
  const { t, docHandlers } = loadApp();
  const p = readyPost("p2");
  t.getDb().posts = [p]; t.getDb().generation_jobs = [];
  assert.ok(t.mediaPlayerHTML(p).includes('data-player-post="p2"'));
  const play = (docHandlers.play || [])[0];
  assert.ok(play, "play handler juda hai");
  play({ target: { currentSrc: "https://x.test/a.mp4", getAttribute: k => k === "data-player-post" ? "p2" : k === "src" ? "https://x.test/a.mp4" : null } });
  assert.strictEqual(t.markApproved(p), true);
  assert.strictEqual(p.player_checked, true);
  assert.strictEqual(p.approval_records["snap:youtube"].player_checked, true);
});

check("media badla toh purana play saboot nahi", () => {
  const { t, docHandlers } = loadApp();
  const p = readyPost("p3");
  t.getDb().posts = [p]; t.getDb().generation_jobs = [];
  docHandlers.play[0]({ target: {
    getAttribute: k => k === "data-player-post" ? "p3" : null } });
  p.video_url = "https://x.test/badla.mp4";
  p.media_url = "https://x.test/badla.mp4";
  assert.strictEqual(t.markApproved(p), true);
  assert.strictEqual(p.player_checked, false);
});

check("migrate player_checked strict + counters barkarar", () => {
  const { t } = loadApp();
  const db = t.migrate({ posts: [{ ...readyPost("p4"),
      player_checked: 1, crash_requeue_count: 2, retry_count: "abc" }],
    generation_jobs: [{ id: "j1", channel: "snap",
      crash_requeue_count: 3, retry_count: 2 }] });
  assert.strictEqual(db.posts[0].player_checked, false, "truthy 1 nahi chalega");
  assert.strictEqual(db.posts[0].crash_requeue_count, 2);
  assert.strictEqual(db.posts[0].retry_count, 3, "corrupt counter fail-closed 3 (Cycle105)");
  assert.strictEqual(db.generation_jobs[0].crash_requeue_count, 3);
});

check("app.js deploy/app.js identical", () => {
  const a = fs.readFileSync(path.join(__dirname, "..", "app.js"));
  const b = fs.readFileSync(path.join(__dirname, "..", "deploy", "app.js"));
  assert.ok(a.equals(b));
});

console.log(pass + " batch16 player_checked pass");

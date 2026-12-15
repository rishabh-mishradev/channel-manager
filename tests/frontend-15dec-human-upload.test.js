"use strict";
/* 15 Dec frontend fix proof:
   1) mobile header Online badge overlap  2) Chotu FAB Aaj bar text
   3) desktop 1280 nav Generate/AI/Settings clip  4) double bullet
   5) human apni .mp4/.mov video — Pipeline+Approval presence,
      local preview, SHA, reload re-attach, koi posting nahi.
   Chalao: node tests/frontend-15dec-human-upload.test.js */
const fs = require("fs"), path = require("path"), vm = require("vm"),
  assert = require("assert"), crypto = require("crypto");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
const css = fs.readFileSync(path.join(root, "styles.css"), "utf8");
const app = fs.readFileSync(path.join(root, "app.js"), "utf8");

function makeEl() {
  const el = { children: [], dataset: {}, style: { setProperty() {} },
    handlers: {}, textContent: "", innerHTML: "", value: "", title: "",
    disabled: false, hidden: false, scrollTop: 0, scrollHeight: 0,
    scrollLeft: 0, clientWidth: 300, offsetWidth: 100, files: [],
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
  let blobN = 0;
  const fakeURL = { createObjectURL: () => "blob:human-" + (++blobN),
    revokeObjectURL() {} };
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, Intl,
    URL: fakeURL, crypto: crypto.webcrypto,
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
  const hook = `\n;globalThis.__t={postLine,metaHead,migrate,renderPipeline,
    renderApproval,renderDashboard,validateHumanVideoFile,addHumanVideoPost,
    attachHumanVideoFile,mediaPlayerHTML,humanMetaHTML,markApproved,
    approveDestination:window.approveDestination,postDestinations,
    getDb:()=>db,setDb:d=>{db=d;}};`;
  vm.runInNewContext(app + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, els, store, docHandlers };
}
const fakeFile = (name, type, bytes) => ({
  name, type, size: bytes.length, lastModified: 1700000000000,
  arrayBuffer: async () => new Uint8Array(bytes).buffer,
});
let pass = 0;
async function check(name, fn) {
  try { await fn(); pass++; console.log("PASS", name); }
  catch (e) { console.log("FAIL", name, "-", e.message); process.exitCode = 1; }
}

(async () => {
await check("1 mobile header: brand ellipsis + actions dusri pankti, badge overlap band", () => {
  assert.ok(/\.brand\{min-width:0\}/.test(css), "brand sikud sakta hai");
  assert.ok(/\.topbar h1,\.sub\{white-space:nowrap;overflow:hidden;text-overflow:ellipsis\}/.test(css));
  const m = css.slice(css.indexOf("@media(max-width:560px)"));
  assert.ok(m.includes(".topbar{flex-wrap:wrap"), "chhoti screen par wrap");
  assert.ok(m.includes(".top-actions{flex:1 1 100%"), "Online+button apni pankti mein");
  assert.ok(html.includes('id="netStatus"'), "Online badge maujood");
});

await check("2 Chotu FAB Aaj bar text nahi dhakega (.today daayein jagah)", () => {
  assert.ok(/\.today\{padding-right:100px\}/.test(css), "desktop Aaj bar FAB-jagah");
  const m = css.slice(css.indexOf("@media(max-width:760px)", css.indexOf(".today{padding-right")));
  assert.ok(m.includes(".today{padding-right:92px}"), "mobile Aaj bar FAB-jagah");
  assert.ok(/\.chat-fab\{width:56px;height:56px/.test(css), "FAB tap target barkarar");
});

await check("3 desktop nav clip band: wrap + compact, Generate/AI/Settings dikhenge", () => {
  const m = css.slice(css.indexOf("@media(min-width:761px)", css.indexOf("15 Dec frontend fix")));
  assert.ok(m.includes(".tabs{flex-wrap:wrap"), "nav wrap hoga, clip nahi");
  assert.ok(m.includes("overflow-x:visible"), "chhupa scroll band");
  for (const tab of ["generate", "ai", "settings"])
    assert.ok(html.includes(`data-tab="${tab}"`), tab + " nav mein hai");
});

await check("4 double bullet band: khaali platform par • • nahi", () => {
  const { t } = loadApp();
  const line = t.postLine({ title: "X", channel: "snap", platform: "",
    status: "READY", scheduleDate: "2026-12-16", scheduleTime: "19:00" });
  assert.ok(!line.includes("• •") && !/•\s+•/.test(line), line);
  assert.ok(line.includes("SnapBakchod • 2026-12-16 19:00 • Ready"), line);
  const both = t.postLine({ title: "Y", channel: "snap", platform: "both",
    status: "IDEA", scheduleDate: "", scheduleTime: "" });
  assert.ok(both.includes("YouTube + Instagram"), both);
  assert.ok(!/•\s+•/.test(t.metaHead({ channel: "ramtech", platform: "",
    scheduleDate: "", scheduleTime: "" })));
});

await check("5a human form UI: mp4/mov accept, presence tick, posting-na-hone ka sach", () => {
  assert.ok(html.includes('id="humanVideoForm"'), "human form hai");
  assert.ok(html.includes('accept=".mp4,.mov,video/mp4,video/quicktime"'));
  assert.ok(html.includes('name="humanPresence" type="checkbox" required'));
  assert.ok(html.includes("File server par upload ya post nahi hoti"));
  assert.ok(html.includes('id="humanVideoPreview"'), "preview jagah hai");
});

await check("5b file validation: sirf mp4/mov, khaali/badi/galath type reject", () => {
  const { t } = loadApp();
  assert.strictEqual(t.validateHumanVideoFile(fakeFile("a.mp4", "video/mp4", [1])).ok, true);
  assert.strictEqual(t.validateHumanVideoFile(fakeFile("a.MOV", "video/quicktime", [1])).ok, true);
  assert.strictEqual(t.validateHumanVideoFile(fakeFile("a.webm", "video/webm", [1])).ok, false);
  assert.strictEqual(t.validateHumanVideoFile(fakeFile("a.mp4", "image/png", [1])).ok, false);
  assert.strictEqual(t.validateHumanVideoFile(fakeFile("a.mp4", "video/mp4", [])).ok, false);
  assert.strictEqual(t.validateHumanVideoFile(null).ok, false);
});

await check("5c human video Pipeline+Approval READY, presence badge, preview, SHA, blob db mein nahi", async () => {
  const { t, els, store } = loadApp();
  t.getDb().posts = []; t.getDb().generation_jobs = [];
  const post = await t.addHumanVideoPost(
    { channel: "snap", platform: "both", title: "Meri apni video",
      description: "d", caption: "c", rights: "green",
      scheduleDate: "", scheduleTime: "", humanPresence: true },
    fakeFile("meri-video.mp4", "video/mp4", [1, 2, 3, 4]));
  assert.ok(post, "post bana");
  assert.strictEqual(post.status, "READY");
  assert.strictEqual(post.human_presence, true);
  assert.strictEqual(post.source_type, "human_upload");
  assert.deepStrictEqual([...post.destinations], ["youtube", "instagram"]);
  assert.ok(/^[0-9a-f]{64}$/.test(post.asset_sha256), "SHA bana: " + post.asset_sha256);
  assert.strictEqual(post.media_url, "", "blob URL db mein nahi");
  assert.ok(!String(store.get("mgmtAppV1")).includes("blob:"), "sync data mein blob nahi");
  assert.ok(t.mediaPlayerHTML(post).includes("blob:human-"), "preview player chala");
  t.renderPipeline();
  assert.ok(els.get("pipelineBoard").innerHTML.includes("Human presence"),
    "Pipeline mein presence badge");
  t.renderApproval();
  const ah = els.get("approvalList").innerHTML;
  assert.ok(ah.includes("Human presence") && ah.includes("meri-video.mp4"),
    "Approval mein presence + file naam");
  assert.ok(ah.includes("<video"), "Approval preview player");
  assert.ok(!post.posted_url && post.status !== "POSTED", "posting nahi hui");
});

await check("5d bina presence tick / galat file par entry nahi banti", async () => {
  const { t } = loadApp();
  t.getDb().posts = [];
  const a = await t.addHumanVideoPost(
    { channel: "snap", platform: "youtube", title: "X", humanPresence: false },
    fakeFile("a.mp4", "video/mp4", [1]));
  assert.strictEqual(a, null);
  const b = await t.addHumanVideoPost(
    { channel: "snap", platform: "youtube", title: "X", humanPresence: true },
    fakeFile("a.txt", "text/plain", [1]));
  assert.strictEqual(b, null);
  assert.strictEqual(t.getDb().posts.length, 0);
});

await check("5e reload ke baad: preview nahi toh approve band, wahi file jode toh khule, dusri file reject", async () => {
  const first = loadApp();
  first.t.getDb().posts = []; first.t.getDb().generation_jobs = [];
  const post = await first.t.addHumanVideoPost(
    { channel: "snap", platform: "youtube", title: "Apni video",
      rights: "green", humanPresence: true },
    fakeFile("apni.mov", "video/quicktime", [9, 9, 9]));
  /* Reload = naya app, db migrate se, session preview khaali */
  const second = loadApp();
  const db2 = second.t.migrate(JSON.parse(JSON.stringify(first.t.getDb())));
  second.t.setDb(db2);
  const p2 = db2.posts.find(x => x.id === post.id);
  assert.strictEqual(p2.human_presence, true, "migrate mein presence bacha");
  assert.strictEqual(p2.human_file_name, "apni.mov");
  assert.ok(second.t.humanMetaHTML(p2).includes("data-human-file"),
    "phir file chunne ka button");
  assert.strictEqual(second.t.markApproved(p2), false,
    "bina preview dekhe approve band");
  const wrong = await second.t.attachHumanVideoFile(p2.id,
    fakeFile("dusri.mp4", "video/mp4", [1, 1]));
  assert.strictEqual(wrong, null, "dusri file SHA mismatch par reject");
  const ok = await second.t.attachHumanVideoFile(p2.id,
    fakeFile("apni.mov", "video/quicktime", [9, 9, 9]));
  assert.ok(ok, "wahi file jud gayi");
  assert.ok(second.t.mediaPlayerHTML(p2).includes("<video"), "preview wapas");
  assert.strictEqual(second.t.markApproved(p2), true, "dekhne ke baad approve");
  assert.strictEqual(p2.status, "APPROVED");
  assert.ok(!p2.posted_url, "approve se posting nahi");
});

await check("5f platform na chuna ho toh entry nahi — 'both' default band", async () => {
  const { t } = loadApp();
  t.getDb().posts = [];
  for (const platform of ["", undefined, "galat"]) {
    const r = await t.addHumanVideoPost(
      { channel: "snap", platform, title: "X", humanPresence: true },
      fakeFile("a.mp4", "video/mp4", [1, 2]));
    assert.strictEqual(r, null, "platform=" + platform);
  }
  assert.strictEqual(t.getDb().posts.length, 0);
});

await check("deploy copies byte-identical (index/app/styles)", () => {
  for (const f of ["index.html", "app.js", "styles.css"]) {
    const a = fs.readFileSync(path.join(root, f));
    const b = fs.readFileSync(path.join(root, "deploy", f));
    assert.ok(a.equals(b), f + " deploy copy purani hai — copy karo");
  }
});

console.log(pass + " frontend-15dec pass");
})();

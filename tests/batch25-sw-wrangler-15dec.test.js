"use strict";
/* Batch25: MERCURY-SW-CACHE-STALE + MERCURY-WRANGLER-CONFIG drafts asal
   code se verify karke jode gaye hisse; reject hisse pin hain taaki
   dobara na ghus jayein. Chalao: node tests/batch25-sw-wrangler-15dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert"), vm = require("vm");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = async (name, fn) => { try { await fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const stripComments = s => s.replace(/\/\*[\s\S]*?\*\//g, "");

function loadSw(opts = {}) {
  const handlers = {}, puts = [], fetchCalls = [], logs = { error: [], warn: [] };
  const state = { claimed: false, deleted: [], skipped: false };
  const sandbox = {
    URL, Response,
    console: { error: (...a) => logs.error.push(a.join(" ")),
               warn: (...a) => logs.warn.push(a.join(" ")), log() {} },
    fetch: async (...args) => { fetchCalls.push(args);
      if (opts.fetchImpl) return opts.fetchImpl(...args);
      return { ok: true, status: 200, type: "basic", clone() { return this; } }; },
    caches: {
      open: async () => { if (opts.openFails) throw new Error("quota");
        return { put: async k => puts.push(String((k && k.url) || k)),
                 addAll: async files => { state.precached = files;
                   if (opts.addAllFails) throw new Error("404 icon"); } }; },
      keys: async () => { if (opts.keysFails) throw new Error("keys fail");
        return ["mgmt-v19", "mgmt-v21", "anya"]; },
      delete: async k => { state.deleted.push(k); return true; },
      match: async k => (opts.matchImpl ? opts.matchImpl(k) : undefined),
    },
  };
  sandbox.self = { addEventListener: (ev, fn) => { handlers[ev] = fn; },
    location: { origin: "https://app.test", href: "https://app.test/sw.js" },
    registration: { scope: "https://app.test/" },
    skipWaiting() { state.skipped = true; },
    clients: { claim() { state.claimed = true; } } };
  vm.runInNewContext(read("sw.js"), sandbox, { filename: "sw.js" });
  const evt = req => { let p = null, w = null;
    return { request: req, respondWith(x) { p = x; }, waitUntil(x) { w = x; },
             get p() { return p; }, get w() { return w; } }; };
  return { handlers, puts, fetchCalls, logs, state, evt };
}
const tick = () => new Promise(r => setImmediate(r));

(async () => {
  await t("sw install: precache safal, skipWaiting", async () => {
    const s = loadSw(), e = s.evt({});
    s.handlers.install(e); await e.w;
    assert(s.state.skipped);
    assert(s.state.precached.includes("app.js") && s.state.precached.includes("index.html"));
  });

  await t("sw install: addAll fail chup nahi — reject + log (draft Gap C)", async () => {
    const s = loadSw({ addAllFails: true }), e = s.evt({});
    s.handlers.install(e);
    await assert.rejects(e.w, /404 icon/);
    assert(s.logs.error.some(x => x.includes("precache fail")), s.logs.error.join());
  });

  await t("sw activate: purani cache saaf, v22 bachi, claim", async () => {
    const s = loadSw(), e = s.evt({});
    s.handlers.activate(e); await e.w;
    assert.deepStrictEqual(s.state.deleted.sort(), ["anya", "mgmt-v19", "mgmt-v21"]);
    assert(s.state.claimed);
  });

  await t("sw activate: keys fail par bhi claim (warn, atka nahi)", async () => {
    const s = loadSw({ keysFails: true }), e = s.evt({});
    s.handlers.activate(e); await e.w;
    assert(s.state.claimed);
    assert(s.logs.warn.length >= 1);
  });

  await t("sw navigate online: URL+no-cache fetch, index cache", async () => {
    const s = loadSw(), e = s.evt({ method: "GET", mode: "navigate", url: "https://app.test/" });
    s.handlers.fetch(e); const r = await e.p; await tick();
    assert.strictEqual(r.ok, true);
    assert.strictEqual(s.fetchCalls[0][0], "https://app.test/");
    assert.deepStrictEqual({ ...s.fetchCalls[0][1] },
      { cache: "no-cache", credentials: "same-origin" });
    assert.deepStrictEqual(s.puts, ["index.html"]);
  });

  await t("sw navigate error page cache nahi", async () => {
    const s = loadSw({ fetchImpl: async () =>
      ({ ok: false, status: 500, type: "basic", clone() { return this; } }) });
    const e = s.evt({ method: "GET", mode: "navigate", url: "https://app.test/" });
    s.handlers.fetch(e); await e.p; await tick();
    assert.deepStrictEqual(s.puts, []);
  });

  await t("sw navigate offline: cached index, na mile toh 503 (Gap E)", async () => {
    let s = loadSw({ fetchImpl: async () => { throw new Error("offline"); },
                     matchImpl: k => (k === "index.html" ? "cached-index" : undefined) });
    let e = s.evt({ method: "GET", mode: "navigate", url: "https://app.test/" });
    s.handlers.fetch(e); assert.strictEqual(await e.p, "cached-index");
    s = loadSw({ fetchImpl: async () => { throw new Error("offline"); } });
    e = s.evt({ method: "GET", mode: "navigate", url: "https://app.test/" });
    s.handlers.fetch(e); const r = await e.p;
    assert.strictEqual(r.status, 503);
    assert((await r.text()).includes("Offline"));
  });

  await t("sw shell subresource: no-cache fetch + cache, offline fallback/503", async () => {
    let s = loadSw();
    let req = { method: "GET", mode: "cors", url: "https://app.test/app.js" };
    let e = s.evt(req); s.handlers.fetch(e); await e.p; await tick();
    assert.strictEqual(s.fetchCalls[0][0], req);
    assert.deepStrictEqual({ ...s.fetchCalls[0][1] }, { cache: "no-cache" });
    assert.deepStrictEqual(s.puts, ["https://app.test/app.js"]);
    s = loadSw({ fetchImpl: async () => { throw new Error("offline"); } });
    e = s.evt(req); s.handlers.fetch(e);
    assert.strictEqual((await e.p).status, 503);
  });

  await t("sw shell-bahar/cross-origin/POST: respondWith hi nahi (Gap H band)", async () => {
    const s = loadSw();
    for (const req of [
      { method: "GET", mode: "cors", url: "https://app.test/checklist-report.json" },
      { method: "GET", mode: "cors", url: "https://x.supabase.co/rest/v1/app_state" },
      { method: "POST", mode: "cors", url: "https://app.test/app.js" },
    ]) { const e = s.evt(req); s.handlers.fetch(e);
         assert.strictEqual(e.p, null, req.url); }
    assert.deepStrictEqual(s.puts, []);
  });

  await t("sw cache put fail: jawab bacha, warn, unhandled rejection nahi (Gap F)", async () => {
    let unhandled = null;
    const onU = err => { unhandled = err; };
    process.on("unhandledRejection", onU);
    try {
      const s = loadSw({ openFails: true });
      const e = s.evt({ method: "GET", mode: "cors", url: "https://app.test/styles.css" });
      s.handlers.fetch(e); const r = await e.p;
      await tick(); await tick();
      assert.strictEqual(r.ok, true);
      assert(s.logs.warn.some(x => x.includes("cache put fail")), s.logs.warn.join());
      assert.strictEqual(unhandled, null);
    } finally { process.removeListener("unhandledRejection", onU); }
  });

  await t("sw static: v20, deploy copy same, reject hisse code mein nahi", () => {
    const sw = read("sw.js"), code = stripComments(sw);
    assert(code.includes('const CACHE="mgmt-v25";'));
    assert.strictEqual(read("deploy/sw.js"), sw, "deploy/sw.js root se alag");
    /* Draft REJECT pin: dead update-message, version.json auto-detect,
       sab-par no-store. Wajah sw.js ke upar wale comment mein hai. */
    for (const bad of ["SKIP_WAITING", "NEW_VERSION", "version.json", "postMessage"])
      assert(!code.includes(bad), bad + " code mein ghus gaya");
    assert(!/cache:\s*"no-store"/.test(code), "no-store fetch ghus gaya");
    assert(code.includes('cache:"no-cache"'));
  });

  await t("wrangler: sirf 4 asal key, draft ke galat section nahi", () => {
    const toml = read("worker/wrangler.toml");
    const lines = toml.split("\n").map(x => x.trim())
      .filter(x => x && !x.startsWith("#"));
    assert.deepStrictEqual(lines, [
      'name = "channel-manager-chotu"',
      'main = "chotu-worker.js"',
      'compatibility_date = "2026-12-15"',
      "workers_dev = true",
    ]);
    const code = lines.join("\n");
    for (const bad of ["[vars]", "[env.", "[observability]", "nodejs_compat",
                       "POSTING_ENABLED =", "compatibility_flags"])
      assert(!code.includes(bad), bad + " ghus gaya");
    /* Secret sirf NAAM comment mein, value/assignment kabhi nahi */
    for (const name of ["CHOTU_OWNER_EMAIL", "SUPABASE_URL", "SUPABASE_ANON_KEY",
                        "NVIDIA_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"]) {
      assert(toml.includes(name), name + " naam comment mein nahi");
      assert(!new RegExp("^\\s*" + name + "\\s*=", "m").test(toml),
        name + " ko value di gayi");
    }
  });

  await t("wrangler reject saboot: worker POSTING padhta nahi, Node API nahi", () => {
    const worker = read("worker/chotu-worker.js");
    assert(!worker.includes("POSTING_ENABLED") && !worker.includes("POSTING_NOT_BEFORE"),
      "worker posting var padhne laga — wrangler faisla dobara jaancho");
    assert(!/require\(|from\s+["']node:|process\./.test(worker),
      "Node API aa gaya — nodejs_compat faisla dobara jaancho");
    /* workers_dev=true ka saboot: CSP workers.dev par nirbhar hai */
    assert(read("_headers").includes("https://channel-manager-chotu.rishabhmishwork.workers.dev"));
    /* Posting taale asal jagah band hain */
    const nightly = read(".github/workflows/nightly.yml");
    assert(nightly.includes('POSTING_ENABLED: "false"'));
    assert(nightly.includes('POSTING_NOT_BEFORE: "2026-12-17"'));
  });

  console.log(`\nbatch25-sw-wrangler: ${pass} pass, ${fail} fail`);
  process.exit(fail ? 1 : 0);
})();

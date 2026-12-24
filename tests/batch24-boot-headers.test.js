"use strict";
/* Batch24: MERCURY-BOOT-JS + MERCURY-DEPLOY-HEADERS drafts asal code se
   verify karke jode gaye hisse. Reject hisse bhi yahi pin hain taaki
   dobara na ghus jayein. Chalao: node tests/batch24-boot-headers.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert"), vm = require("vm");
const ROOT = path.resolve(__dirname, ".."), DEPLOY = path.join(ROOT, "deploy");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };

const boot = read("boot.js"), index = read("index.html"),
      headers = read("_headers").replace(/\r\n/g, "\n"), app = read("app.js"), sw = read("sw.js");

/* --- nakli DOM mein boot.js asal chala kar behaviour jaancho --- */
function makeEl(id, match) {
  return { id, nodeType: 1, hidden: false, parentNode: null, attrs: {},
    _match: match || [], focused: false,
    matches(sel) { return this._match.includes(sel); },
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k]; },
    focus() { this.focused = true; } };
}
function runBoot() {
  const els = {
    installBtn: makeEl("installBtn", ["#installBtn"]),
    moreBtn: makeEl("moreBtn", ["#moreBtn"]),
    moreSheet: makeEl("moreSheet", []),
    moreClose: makeEl("moreClose", ["#moreClose"]),
  };
  els.moreSheet.hidden = true;
  const svg = makeEl("", []); svg.parentNode = els.moreBtn; /* closest NAHI hai */
  const gridBtn = makeEl("", [".more-grid [data-tab]"]); gridBtn.parentNode = els.moreSheet;
  const winHandlers = {}, docHandlers = {}; let swPath = null;
  const ctx = {
    window: { addEventListener: (k, fn) => { winHandlers[k] = fn; } },
    document: {
      getElementById: id => els[id] || null,
      addEventListener: (k, fn) => { docHandlers[k] = fn; },
    },
    navigator: { serviceWorker: { register: p => { swPath = p; return Promise.resolve(); } } },
    console,
  };
  vm.createContext(ctx);
  vm.runInContext(boot, ctx);
  docHandlers.DOMContentLoaded();
  return { els, svg, gridBtn, winHandlers, docHandlers, ctx, swPath: () => swPath };
}

t("boot: SW relative register, auto-reload/SKIP_WAITING nahi", () => {
  const r = runBoot();
  assert.strictEqual(r.swPath(), "sw.js");
  assert(!/SKIP_WAITING|controllerchange|location\.reload|updatefound/
    .test(boot.replace(/\/\*[\s\S]*?\*\//g, "")),
    "sw.js mein SKIP_WAITING handler hai hi nahi, auto-reload form udayega");
  assert(sw.includes("self.skipWaiting()"), "sw khud skipWaiting karta hai");
});

t("boot: moreBtn (SVG child, bina closest) toggle + aria + focus", () => {
  const r = runBoot();
  assert.strictEqual(r.els.moreBtn.getAttribute("aria-expanded"), "false");
  r.docHandlers.click({ target: r.svg });
  assert.strictEqual(r.els.moreSheet.hidden, false);
  assert.strictEqual(r.els.moreBtn.getAttribute("aria-expanded"), "true");
  assert.strictEqual(r.els.moreClose.focused, true, "focus sheet ke andar");
  r.docHandlers.click({ target: r.svg });
  assert.strictEqual(r.els.moreSheet.hidden, true);
  assert.strictEqual(r.els.moreBtn.getAttribute("aria-expanded"), "false");
  assert.strictEqual(r.els.moreBtn.focused, true, "focus More par wapas");
});

t("boot: Escape band karta hai, band sheet par kuch nahi", () => {
  const r = runBoot();
  r.docHandlers.keydown({ key: "Escape" });
  assert.strictEqual(r.els.moreSheet.hidden, true);
  r.docHandlers.click({ target: r.els.moreBtn });
  assert.strictEqual(r.els.moreSheet.hidden, false);
  r.els.moreBtn.focused = false;
  r.docHandlers.keydown({ key: "Escape" });
  assert.strictEqual(r.els.moreSheet.hidden, true);
  assert.strictEqual(r.els.moreBtn.focused, true);
  r.docHandlers.keydown({ key: "Enter" });
  assert.strictEqual(r.els.moreSheet.hidden, true);
});

t("boot: backdrop/moreClose band+focus wapas, grid tab focus nahi kheenchta", () => {
  const r = runBoot();
  r.docHandlers.click({ target: r.els.moreBtn });
  r.docHandlers.click({ target: r.els.moreSheet });
  assert.strictEqual(r.els.moreSheet.hidden, true);
  r.docHandlers.click({ target: r.els.moreBtn });
  r.els.moreBtn.focused = false;
  r.docHandlers.click({ target: r.gridBtn });
  assert.strictEqual(r.els.moreSheet.hidden, true);
  assert.strictEqual(r.els.moreBtn.focused, false, "tab chuna, focus wapas nahi");
  r.docHandlers.click({ target: r.els.moreBtn });
  r.docHandlers.click({ target: r.els.moreClose });
  assert.strictEqual(r.els.moreSheet.hidden, true);
  assert.strictEqual(r.els.moreBtn.focused, true);
});

t("boot: appinstalled prompt saaf + button chhupa; installBtn default dikhta hai", () => {
  const r = runBoot();
  r.ctx.window.__installPrompt = { prompt() {} };
  r.winHandlers.appinstalled();
  assert.strictEqual(r.ctx.window.__installPrompt, null);
  assert.strictEqual(r.els.installBtn.hidden, true);
  /* Draft ka hidden-default REJECT: app.js ka iraada button hamesha dikhe,
     prompt na aaye toh manual Install raasta wahi se milta hai. */
  assert(index.includes('<button id="installBtn" class="btn ghost" type="button">App lagao</button>'));
  assert(app.includes("button hamesha dikhega"));
  assert(app.includes('window.addEventListener("appinstalled"'), "app.js mein pehle se tha");
});

t("index: moreBtn/sheet aria, boot defer NAHI, manifest crossorigin barkarar", () => {
  assert(index.includes('id="moreBtn" aria-haspopup="dialog" aria-expanded="false" aria-controls="moreSheet"'));
  assert(index.includes('<div class="more-sheet" id="moreSheet" role="dialog" aria-label="Sab kuch" hidden>'));
  assert(!index.includes('aria-modal'), "focus-trap nahi, jhootha modal nahi");
  assert(index.includes('<script src="boot.js"></script>'), "beforeinstallprompt jaldi pakdo, defer nahi");
  assert(index.includes('rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials"'),
    "auth ke peeche manifest ke liye credentials barkarar");
});

t("headers: CORP + HSTS (bina preload/includeSubDomains) + asset no-cache", () => {
  assert(headers.includes("  Cross-Origin-Resource-Policy: same-origin\n"));
  assert(headers.includes("  Strict-Transport-Security: max-age=31536000\n"));
  assert(!/preload|includeSubDomains/.test(headers), "pages.dev subdomain par galat daava");
  for (const a of ["/app.js", "/boot.js", "/styles.css", "/index.html", "/sw.js", "/manifest.webmanifest"])
    assert(headers.includes(a + "\n  Cache-Control: no-cache") ||
           headers.includes(a + "\n  Content-Type: application/manifest+json\n  Cache-Control: no-cache"), a);
});

t("headers CSP: C42 asal host seemit, COEP nahi", () => {
  const csp = (headers.match(/Content-Security-Policy:\s*([^\n]+)/) || [])[1];
  /* safeMediaUrl koi bhi https media/thumbnail Approval mein chalata hai —
     img/media se https hataya toh preview tootega. */
  assert(csp.includes("img-src 'self' https://liwfvgotjqzpjeuttdhg.supabase.co data: blob:"));
  assert(csp.includes("media-src 'self' https://liwfvgotjqzpjeuttdhg.supabase.co blob:"));
  assert(!csp.includes("https: data:") && !csp.includes("*.supabase.co"));
  assert(app.includes("function safeMediaUrl"));
  /* Supabase URL + AI backend URL settings se badalte hain — placeholder
     YOUR_PROJECT lagaya toh sync/backend band ho jayega. */
  assert(csp.includes("connect-src 'self' https://liwfvgotjqzpjeuttdhg.supabase.co https://channel-manager-chotu.rishabhmishwork.workers.dev"));
  assert(!headers.includes("YOUR_") && !index.includes("YOUR_"));
  assert(!headers.includes("Cross-Origin-Embedder-Policy"),
    "COEP require-corp cross-origin media preview todega");
  assert(csp.includes("frame-ancestors 'none'"));
});

t("CSP meta = header minus frame-ancestors (meta mein woh ignore hota hai)", () => {
  const headerCsp = (headers.match(/Content-Security-Policy:\s*([^\n]+)/) || [])[1].trim();
  const metaCsp = (index.match(/<meta http-equiv="Content-Security-Policy" content="([^"]*)">/) || [])[1];
  const dirs = s => s.split(";").map(x => x.trim()).filter(Boolean);
  assert.deepStrictEqual(dirs(metaCsp),
    dirs(headerCsp).filter(d => !d.startsWith("frame-ancestors")));
});

t("mirrors byte-identical: boot/index/_headers", () => {
  for (const f of ["boot.js", "index.html", "_headers"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(DEPLOY, f))), f);
});

t("posting taale band barkarar", () => {
  for (const wf of ["nightly.yml", "checklist-ops.yml"]) {
    const y = read(".github/workflows/" + wf);
    assert(y.includes('POSTING_ENABLED: "false"'), wf);
    assert(!/POSTING_ENABLED:\s*"?true/.test(y), wf);
  }
});

console.log(`batch24-boot-headers: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

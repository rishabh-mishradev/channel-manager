"use strict";
/* Batch24: Mercury styles.css + index.html draft — jaanch ke baad juda hissa.
   Chalao: node tests/batch24-styles-index-15dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const html = read("index.html"), css = read("styles.css"), app = read("app.js");
const TABS = ["dashboard","channels","schedule","pipeline","approval","replies",
  "analysis","trends","shayari","generate","ai","settings"];

t("styles G1/G2 solid focus ring", () => {
  assert(css.includes(":focus-visible{outline:3px solid var(--accent)"));
  assert(/\.chat-form input:focus\{outline:none;border-color:var\(--accent\);\s*box-shadow:0 0 0 2px var\(--accent\)/.test(css));
});
t("styles G3/G4 touch 44, G5 dots muted", () => {
  assert(css.includes(".chat-voice{min-height:44px}"));
  assert(/\.q-btn\.q-del\{min-width:44px;min-height:44px/.test(css));
  assert(css.includes(".slider-dots button::after{background:var(--muted)}"));
  /* .on gradient zyada specific hai — active dot waisa hi */
  assert(css.includes(".slider-dots button.on::after{inset:18px 3px;background:var(--grad-brand)}"));
});
t("styles G7 overflow, G8 ff-no-anim sab, G9 panel height", () => {
  assert(/\.chat-head h3,\.queue-item \.q-text,\.hero h2,\.hero p,\.today,\.hint,\s*\.stage-col>h3,\.more-card h3\{overflow-wrap:anywhere\}/.test(css));
  assert(/body\.ff-no-anim \*,body\.ff-no-anim \*::before,body\.ff-no-anim \*::after\{\s*animation:none!important;transition:none!important\}/.test(css));
  assert(css.includes("height:min(600px,calc(100dvh - 100px - env(safe-area-inset-bottom)))"));
});
t("reject: dark mode + visible scrollbar draft nahi juda", () => {
  assert(!css.includes("prefers-color-scheme: dark"), "dark draft incomplete tha");
  assert(!css.includes("scrollbar-width:thin;scrollbar-color"), "scrollbar design-change");
});
t("index skip/noscript/main", () => {
  assert(html.includes('<a class="skip-link" href="#main-content">'));
  assert(html.includes("<noscript>") && html.includes('class="noscript-warn"'));
  assert(html.includes('<main id="main-content" tabindex="-1">'));
  assert(css.includes(".skip-link:focus{left:0}"));
});
t("index tablist 12 tab + 12 panel jode hue", () => {
  assert(html.includes('<nav class="tabs" id="tabs" role="tablist"'));
  for (const name of TABS) {
    assert(html.includes(`role="tab" id="tab-btn-${name}" data-tab="${name}"`), name);
    assert(html.includes(`aria-controls="tab-${name}"`), name);
    assert(html.includes(`<section id="tab-${name}" class="tab${name === "dashboard" ? " active" : ""}" role="tabpanel" aria-labelledby="tab-btn-${name}">`), name);
  }
  assert.strictEqual((html.match(/aria-selected="true"/g) || []).length, 1);
  assert.strictEqual((html.match(/aria-selected="false"/g) || []).length, 11);
});
t("app goTab ARIA sync + tablist keyboard", () => {
  assert(app.includes('x.setAttribute("aria-selected",on?"true":"false")'));
  assert(app.includes('x.setAttribute("aria-current","page")'));
  assert(app.includes('"ArrowRight","ArrowLeft","Home","End"'));
});
t("index live region + label + autocomplete", () => {
  for (const id of ["netStatus","loginState","cloudState","aiKeyState","aiBackendState"])
    assert(new RegExp(`id="${id}"[^>]*aria-live="polite"`).test(html), id);
  assert(html.includes('<div id="toast" role="status" aria-live="polite"></div>'));
  assert(html.includes('id="chatInput" autocomplete="off" placeholder="Puchho…" aria-label="Chotu se puchho"'));
  assert(/id="shayariFilter"[^>]*aria-label="Shayari mood se chhano" autocomplete="off"/.test(html));
  assert(html.includes('name="anon" type="password" placeholder="publishable key" autocomplete="off"'));
});
t("file input visually-hidden + label focus dikhe", () => {
  for (const id of ["metricsFile","nightlyPackFile","importFile"]) {
    const m = html.match(new RegExp(`<input id="${id}"[^>]*>`));
    assert(m && m[0].includes('class="visually-hidden"') && !/\shidden(?=[\s>])/.test(m[0]), id);
  }
  assert(css.includes("label.btn.file:focus-within{outline:3px solid var(--accent)"));
});
t("chat dialog labelledby, modal jhooth nahi, band par inert", () => {
  assert(html.includes('id="chatPanel" role="dialog" aria-labelledby="chatTitle" aria-hidden="true" inert'));
  assert(!html.includes("aria-modal"), "panel modal nahi hai");
  assert(html.includes('<h3 id="chatTitle">Chotu</h3>'));
  assert(app.includes("panel.inert=!willOpen"));
  assert(app.includes('fab.setAttribute("aria-expanded",willOpen?"true":"false")'));
});
t("bottom nav aria-current ek", () => {
  assert.strictEqual((html.match(/aria-current="page"/g) || []).length, 1);
});
t("mirror deploy parity", () => {
  for (const f of ["index.html", "styles.css", "app.js"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(ROOT, "deploy", f))), f);
});
console.log(`batch24-styles-index: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

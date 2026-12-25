"use strict";
/* Strict CSP jaanch (batch15 lane E, step-2) — inline script/onclick/onerror/style
   band, delegation allowlist dono taraf, meta = header minus frame-ancestors,
   mediaFingerprints seed/migrate. Chalao: node tests/strict-csp.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, ".."), DEPLOY = path.join(ROOT, "deploy");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const index = read("index.html"), app = read("app.js"),
      headers = read("_headers"), sw = read("sw.js"), css = read("styles.css");
const headerCsp = (headers.match(/Content-Security-Policy:\s*([^\n]+)/) || [])[1].trim();
const metaCsp = (index.match(/<meta http-equiv="Content-Security-Policy" content="([^"]*)">/) || [])[1];
const dirs = s => s.split(";").map(x => x.trim()).filter(Boolean);

t("meta CSP = header minus frame-ancestors", () => {
  assert(metaCsp, "meta missing");
  assert.deepStrictEqual(dirs(metaCsp),
    dirs(headerCsp).filter(d => !d.startsWith("frame-ancestors")));
});
t("script-src/style-src strict, unsafe band", () => {
  assert(!/unsafe-inline|unsafe-eval/.test(headerCsp + metaCsp));
  assert(dirs(headerCsp).includes("script-src 'self'"));
  assert(dirs(headerCsp).includes("style-src 'self'"));
});
t("index: inline script/handler/style zero, boot relative", () => {
  assert(!/<script(?![^>]*src=)[^>]*>/i.test(index));
  assert(!/\son[a-z]+\s*=\s*"/i.test(index));
  assert(!/\sstyle\s*=\s*"/i.test(index));
  assert(index.includes('<script src="boot.js"></script>'));
});
t("app: onclick/onerror/style attr/eval zero", () => {
  assert(!/\son[a-z]+\s*=\s*"/i.test(app), "inline handler");
  assert(!/\sstyle\s*=\s*"/i.test(app), "style attr");
  assert(!/\beval\s*\(|new Function\s*\(/.test(app));
  /* 4th jagah human apni video ka session preview player (15 Dec) —
     wahi delegation, inline onerror phir bhi zero */
  assert.strictEqual((app.match(/data-media-error="/g) || []).length, 4,
    "media error delegation 4 jagah");
});
t("sw mgmt-v24 + boot precache", () => {
  assert(sw.includes('const CACHE="mgmt-v24";'));
  assert(sw.includes('"boot.js"'));
});
t("mirrors byte-identical", () => {
  for (const f of ["index.html", "app.js", "_headers", "sw.js", "boot.js", "styles.css", "icon.svg", "manifest.webmanifest", "netlify.toml", "icons/apple-touch-icon.png", "icons/favicon-32.png", "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(DEPLOY, f))), f);
});
t("ACTION_HANDLERS keys == data-action dono taraf (26)", () => {
  const block = app.match(/ACTION_HANDLERS = Object\.assign\(Object\.create\(null\), \{([\s\S]*?)\n\}\);/);
  assert(block, "map missing");
  const keys = [...block[1].matchAll(/^  (\w+):/gm)].map(m => m[1]);
  const used = [...new Set([...app.matchAll(/data-action="([^"]+)"/g)].map(m => m[1]))];
  assert.strictEqual((app.match(/data-action="/g) || []).length, 32, "32 button"); /* 25Dec v2: Approval mein Caption copy (copyPostPack) joda */
  assert.strictEqual(keys.length, 26, "keys " + keys.length);
  assert.deepStrictEqual([...keys].sort(), [...used].sort());
  assert(app.includes("Object.prototype.hasOwnProperty.call(ACTION_HANDLERS, action)"),
    "prototype-safe jaanch");
});
t("style classes css mein, progress data-pct + sync", () => {
  for (const c of [".mt-6{", ".mt-8{", ".mt-10{", ".pre-line{", ".text-red{",
                   ".overflow-x-auto{", ".progress i{width:0}"])
    assert(css.includes(c), c);
  assert(app.includes('class="progress" data-pct="${pct}"'));
  assert(app.includes("syncProgressBars();"));
});
t("mediaFingerprints seed + migrate preserve", () => {
  assert(app.includes("mediaFingerprints:[],"), "seed");
  assert(app.includes("mediaFingerprints:_objs(d.mediaFingerprints)"), "migrate");
});
console.log(`strict-csp.test: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

"use strict";
/* 25 Dec frontend v7: Freebuff palette/rail+sidebar, Chotu 34 v7
   animation, chotuAsk jawab-option, settings companion andar,
   phone tab bar. Chalao: node tests/frontend-v7-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const html = read("index.html"), css = read("styles.css"), app = read("app.js"),
      sw = read("sw.js"), manifest = read("manifest.webmanifest");

t("v7 palette: off-white #f7f7f5 + leaf-green #6da34d, manifest mel", () => {
  assert(css.includes("--bg:#f7f7f5") && css.includes("--leaf:#6da34d"));
  assert(html.includes('<meta name="theme-color" content="#f7f7f5">'));
  assert(manifest.includes('"#f7f7f5"'));
  assert(!css.includes("#faf6f1"), "purana garam safed gaya");
});
t("icon rail + sidebar: rail button data-tab se asal tab kholte hain", () => {
  assert(html.includes('<nav class="rail" aria-label="Icon rail">'));
  for (const tab of ["dashboard", "approval", "schedule", "channels", "generate", "settings"])
    assert(html.includes('data-tab="' + tab + '"'), tab);
  assert(html.indexOf('id="railChotu"')>=0);
  assert(css.includes("@media(min-width:1024px)") && css.includes("width:var(--v7-rail)"));
  assert(css.includes("margin-left:calc(var(--v7-rail) + var(--side-w))"));
  assert(css.includes("body.focus-mode .rail{display:none}"));
});
t("purane ID/data-tab hook barkarar (namuna jaanch)", () => {
  for (const id of ["tabs", "bottomNav", "moreSheet", "chatFab", "chatPanel",
                    "chotuBuddy", "buddyBubble", "approvalList", "scheduleList",
                    "cloudLoginForm", "syncBtn", "palette", "statusBar", "sideLock"])
    assert(html.includes('id="' + id + '"'), id);
  assert((html.match(/role="tab" id="tab-btn-/g) || []).length === 12, "12 tab");
});
t("Chotu 34 v7 animation: key alag, live-state asal STATES mein", () => {
  const m = app.match(/const V7_ANIMS=\[([\s\S]*?)\];/);
  assert(m, "V7_ANIMS gayab");
  const anims = new Function("return [" + m[1] + "];")();
  assert.strictEqual(anims.length, 34, "ginati " + anims.length);
  assert.strictEqual(new Set(anims.map(a => a[0])).size, 34, "key dohra");
  const st = app.match(/const STATES=\[([\s\S]*?)\];/);
  for (const a of anims) {
    assert(st[1].includes('"' + a[3] + '"'), a[0] + " state " + a[3]);
    assert(a[1] && a[2] && a[4] && a[5], a[0] + " naam/kab/prop/line");
  }
  assert(app.includes("function playV7(key)") && app.includes("showProp(a[4])"));
  assert(html.includes('id="buddyProp"') && css.includes(".buddy-prop{"));
});
t("chotuAsk jawab-option: option button, click par follow, approval par ask", () => {
  assert(app.includes("function chotuAsk(text,options)"));
  assert(html.includes('id="buddyBubbleOpts"'));
  assert(css.includes(".buddy-bubble-opts button{"));
  assert(app.includes('if(line.tab==="approval") chotuAsk('));
  assert(app.includes("askApproval(){ askApproval(); }"));
});
t("settings companion andar: toggle, 4 roop, 34 chip, pasand save", () => {
  for (const id of ["companionCard", "companionToggle", "companionRoops",
                    "companionAnims", "companionAllBtn", "companionAskBtn"])
    assert(html.includes('id="' + id + '"'), id);
  for (const r of ["leaf", "rose", "blue", "amber"]) {
    assert(html.includes('data-roop="' + r + '"'), r);
    assert(css.includes(".chotu-buddy.roop-" + r + " .b-body"), r + " css");
  }
  assert(app.includes("mgmtChotuRoop") && app.includes("mgmtChotuOn"));
  assert(app.includes('role="switch"') === false, "switch html mein hai, app mein nahi");
  assert(html.includes('role="switch" aria-checked="true"'));
});
t("phone tab bar: poori patti, bade target, data-tab clickable", () => {
  assert(html.includes('class="bottom-nav" id="bottomNav"'));
  assert(css.includes(".bottom-nav{left:0;right:0;bottom:0"));
  assert(css.includes(".bottom-nav button{min-height:56px"));
  assert(app.includes('x.closest(".bottom-nav,.rail")'), "aria-current sync");
});
t("posting band barkarar + SW v23 + deploy parity", () => {
  assert(app.includes("POSTING_ENABLED") && app.includes("postingFinalOk"));
  assert(app.includes("Posting band · 2 taale"));
  assert(sw.includes('const CACHE="mgmt-v24";') && (css+html).includes("v8-live-preview-same"));
  for (const f of ["index.html", "styles.css", "app.js", "sw.js", "boot.js",
                   "manifest.webmanifest"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(ROOT, "deploy", f))), f);
});
console.log(`frontend-v7-25dec: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

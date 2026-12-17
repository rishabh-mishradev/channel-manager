/* FrameWala rendered-effect registry and 50-output cooldown sync.
   Asal suchi pipeline/effect_registry.py se; python test teeno
   (python/manifest/UI) barabar rakhta hai. Network nahi. */
const fs = require("fs"), path = require("path"), assert = require("assert");
const root = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(root, f), "utf8");
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; };

for (const f of ["app.js", "deploy/app.js"]) {
  const s = read(f);
  ok(s.includes("const EFFECT_COOLDOWN_WINDOW = 50;"), f + " cooldown 50");
  const m = s.match(/const EFFECT_REGISTRY = (\[.*?\]);/);
  ok(m, f + " registry maujood");
  const effects = JSON.parse(m[1]);
  ok(effects.length === 18, f + " 18 effect");
  ok(new Set(effects.map((e) => e.id)).size === 18, f + " id alag-alag");
  ok(effects.filter((e) => e.kind === "style").length === 10, f + " 10 style");
  ok(effects.filter((e) => e.kind === "recipe").length === 8, f + " 8 recipe");
  ok(effects.filter((e) => e.kind === "style")
      .every((e) => e.renderer === "blueprint_only"),
     f + " style blueprints labelled honestly");
  ok(effects.filter((e) => e.kind === "recipe")
      .every((e) => e.renderer === "pillow"),
     f + " rendered recipe effects labelled honestly");
  ok(s.includes("effectCooldownLedger:[]"), f + " seed ledger");
  ok(s.includes("effectCooldownLedger:_objs(d.effectCooldownLedger)"),
     f + " migrate ledger bacha");
  ok(s.includes("function effectCooldownStatus(ledger)"), f + " status helper");
}
// dono file ki registry ek barabar
const regOf = (f) => read(f).match(/const EFFECT_REGISTRY = (\[.*?\]);/)[1];
ok(regOf("app.js") === regOf("deploy/app.js"), "app/deploy registry barabar");
// manifest sync
const manifest = read("pipeline/channel_manifest.py");
ok(manifest.includes('"effect_registry": {"version": 2, "cooldown_window": 50,'),
   "manifest effect_registry");
ok(manifest.includes('"ledger_key": "effectCooldownLedger"'), "manifest ledger key");
ok(manifest.includes('"novelty_cooldown": 60'), "novelty cooldown 60 barkarar");
ok(manifest.includes('"enabled_default": False, "not_before": "2026-12-17"'),
   "posting taala band barkarar");

console.log("effect-registry-sync-16dec: " + n + " PASS");

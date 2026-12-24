"use strict";
/* Batch15 lane C guard — workflows permissions/concurrency/date,
   tests.yml hardening, deploy parity+live-hash, CSP step-1 interlock.
   Stdlib only, comment lines ignored jahan bypass ka khatra hai.
   Chalao: node tests/workflow-csp-deploy-guard.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const codeLines = s => s.split("\n").filter(l => l.trim() && !l.trim().startsWith("#"));

const WF = {
  "ace-song": ".github/workflows/ace-song.yml",
  "checklist-ops": ".github/workflows/checklist-ops.yml",
  "deploy-pages": ".github/workflows/deploy-pages.yml",
  "nightly": ".github/workflows/nightly.yml",
  "tests": ".github/workflows/tests.yml",
};
const wf = {}; for (const k in WF) wf[k] = read(WF[k]);

/* Top-level (column 0) block ke child lines */
function topBlock(lines, key) {
  const i = lines.findIndex(l => new RegExp("^" + key + ":\\s*$").test(l));
  if (i < 0) return null;
  const out = [];
  for (const l of lines.slice(i + 1)) {
    if (!l.trim()) continue;
    if (!/^\s/.test(l)) break;
    out.push(l.trim());
  }
  return out;
}

t("sab workflows: top-level permissions sirf contents: read", () => {
  for (const k in wf) {
    const lines = wf[k].split("\n");
    assert.strictEqual(lines.filter(l => /^permissions:/.test(l)).length, 1, k);
    assert.deepStrictEqual(topBlock(lines, "permissions"), ["contents: read"], k);
    assert.ok(!/contents:\s*write|write-all|permissions:\s*write/.test(wf[k]), k + " write permission");
  }
});

t("concurrency group/cancel pakke", () => {
  const want = {
    "ace-song": ["group: nightly-channel-loop  # Kaggle kernel race band (teesri trial)", "cancel-in-progress: false"],
    "checklist-ops": ["group: nightly-channel-loop", "cancel-in-progress: false"],
    "deploy-pages": ["group: deploy-channel-manager", "cancel-in-progress: false"],
    "nightly": ["group: nightly-channel-loop", "cancel-in-progress: false"],
    "tests": ["group: ${{ github.workflow }}-${{ github.ref }}", "cancel-in-progress: true"],
  };
  for (const k in want)
    assert.deepStrictEqual(topBlock(wf[k].split("\n"), "concurrency"), want[k], k);
});

t("har checkout persist-credentials: false", () => {
  for (const k in wf) {
    const lines = codeLines(wf[k]);
    const idx = lines.map((l, i) => /uses:\s*actions\/checkout/.test(l) ? i : -1).filter(i => i >= 0);
    assert.ok(idx.length >= 1, k + " checkout gayab");
    for (const i of idx)
      assert.ok(lines.slice(i, i + 4).some(l => /persist-credentials:\s*false/.test(l.trim())),
        k + " checkout bina persist-credentials:false");
  }
});

t("posting taale band: POSTING_ENABLED false, date >= 2026-12-17", () => {
  for (const k of ["checklist-ops", "nightly"]) {
    const lines = codeLines(wf[k]);
    const env = {};
    for (const l of lines) {
      const m = l.match(/^\s*(POSTING_ENABLED|POSTING_NOT_BEFORE):\s*"?([^"\s]+)"?\s*$/);
      if (m) env[m[1]] = m[2];
    }
    assert.strictEqual(env.POSTING_ENABLED, "false", k);
    assert.ok(env.POSTING_NOT_BEFORE >= "2026-12-17",
      k + " date " + env.POSTING_NOT_BEFORE + " < 2026-12-17");
  }
  for (const k in wf)
    assert.ok(!/POSTING_ENABLED:\s*"?true/.test(codeLines(wf[k]).join("\n")), k);
});

t("tests.yml hardening (draft guard)", () => {
  const lines = codeLines(wf["tests"]).map(l => l.trim());
  const has = re => lines.some(l => re.test(l));
  assert.ok(has(/^persist-credentials:\s*false$/), "persist");
  assert.ok(has(/^cancel-in-progress:\s*true$/), "cancel");
  assert.ok(has(/timeout\s+\$TIMEOUT_SECS\s+python\b/), "python timeout");
  assert.ok(has(/timeout\s+\$TIMEOUT_SECS\s+node\b/), "node timeout");
  assert.ok(lines.filter(l => l.includes("GITHUB_SHA") && l.includes("GITHUB_STEP_SUMMARY")).length >= 2, "sha summary dono");
  assert.ok(lines.filter(l => l.includes('[ -e "$f" ]')).length >= 2, "empty glob guard dono");
  assert.ok(lines.filter(l => l.includes('"$total" -gt 0')).length >= 2, "total>0 dono");
  assert.ok(!/secrets\./.test(wf["tests"]), "tests mein secret nahi");
});

t("deploy-pages: parity fail-closed + token jaanch + exact live hash", () => {
  const lines = codeLines(wf["deploy-pages"]);
  const body = lines.join("\n");
  assert.ok(/for f in app\.js boot\.js index\.html styles\.css sw\.js _headers/.test(body), "parity list");
  assert.ok(body.includes('test -f "$f"') && body.includes('test -f "deploy/$f"'), "fail-closed gayab file");
  assert.ok(body.includes('cmp -s "$f" "deploy/$f"'), "cmp parity");
  assert.ok(!/\bcp\s+.*deploy\//.test(body), "root->deploy cp sync parity chhupayega");
  assert.ok(body.includes("pages/projects/channel-manager-rishabh"), "token endpoint asal project");
  assert.ok(body.includes("CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}"), "account env");
  assert.ok(body.includes('sha256sum "deploy/$f"'), "expected hash deploy copy se");
  assert.ok(body.includes("for attempt in 1 2 3 4 5 6"), "retry");
  assert.ok(body.includes('[ "$code" = "200" ]'), "HTTP 200 jaanch");
  assert.ok(!body.includes("manifest.json"), "manifest.json invent nahi");
  assert.ok(!/grep[^\n]*mediaPlayerHTML/.test(body), "grep saboot nahi");
  /* 19 Dec 2026: timeout 15 -> 25 (test purane sach par tha).
     Wajah hisaab se: live-hash jaanch 4 file x 6 koshish x
     (curl --max-time 30 + sleep 10) = worst-case ~16 min, CSP
     header loop 6 x 40s = ~4 min, uspar wrangler npx download +
     deploy + token jaanch alag — 15 min par sahi deploy bhi
     beech mein timeout se kat sakta tha. 25 exact rakha hai taaki
     aage ka drift pakda jaye, aur har curl par --max-time lazmi
     hai taaki koi ek call bina bandhe latke nahi. */
  assert.ok(/timeout-minutes:\s*25/.test(body), "timeout 25");
  for (const l of lines.filter(x => /\bcurl\b/.test(x)))
    assert.ok(l.includes("--max-time"), "curl bina --max-time: " + l.trim());
  for (const p of ['"deploy/**"', '"app.js"', '"boot.js"', '"index.html"', '"styles.css"', '"sw.js"', '"_headers"'])
    assert.ok(wf["deploy-pages"].includes(p), "paths " + p);
});

t("CSP step-1: index inline zero, boot.js precache, mirrors identical", () => {
  const index = read("index.html"), sw = read("sw.js");
  assert.ok(!/<script(?![^>]*src=)[^>]*>/i.test(index), "inline script bacha");
  assert.ok(!/\son[a-z]+\s*=\s*"/i.test(index), "inline handler");
  assert.ok(!/\sstyle\s*=\s*"/i.test(index), "style attr");
  assert.ok(index.includes('<script src="boot.js"></script>'), "boot.js tag");
  assert.ok(sw.includes('const CACHE="mgmt-v21";'), "sw v20");
  assert.ok(sw.includes('"boot.js"'), "boot precache");
  for (const f of ["index.html", "sw.js", "boot.js", "_headers"])
    assert.ok(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(ROOT, "deploy", f))), "mirror " + f);
});

t("CSP interlock: app.js inline bacha ho toh strict flip NAHI, saaf ho toh strict lazmi", () => {
  const app = read("app.js"), index = read("index.html"), headers = read("deploy/_headers");
  const headerCsp = (headers.match(/Content-Security-Policy:\s*([^\n]+)/) || [])[1].trim();
  const metaCsp = (index.match(/<meta http-equiv="Content-Security-Policy" content="([^"]*)">/) || [])[1];
  const appInline = /\son[a-z]+\s*=\s*"/i.test(app) || /\sstyle\s*=\s*"/i.test(app);
  if (appInline) {
    /* Strict flip abhi app ke button/style tod dega — flip tabhi jab
       app.js onclick/style conversion ho jaye (do-kadam apply order). */
    assert.ok(headerCsp.includes("'unsafe-inline'"),
      "app.js inline bacha hai par header strict — button tootenge");
    assert.ok(!metaCsp || metaCsp.includes("'unsafe-inline'"), "meta strict jaldi flip");
  } else {
    assert.ok(!/unsafe-inline|unsafe-eval/.test(headerCsp), "app saaf, header strict karo");
    assert.ok(metaCsp, "app saaf, meta CSP lazmi");
    const dirs = s => s.split(";").map(x => x.trim()).filter(Boolean);
    assert.deepStrictEqual(dirs(metaCsp),
      dirs(headerCsp).filter(d => !d.startsWith("frame-ancestors")), "meta = header minus frame-ancestors");
  }
});

console.log(`workflow-csp-deploy-guard: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);

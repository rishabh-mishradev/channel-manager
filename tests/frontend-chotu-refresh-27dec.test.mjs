// 27 Dec 2026: Chotu memory/AI queue save ke baad Analysis card taaza ho.
// Live Chromium mock mein pakda: pending sawal save hone ke baad bhi card
// "pending 0" dikhata tha aur Analysis view kholne par bhi nahi badalta tha.
// Ab refreshChotuCards() save ke baad + go('analysis') par renderAnalysis()
// chalata hai (try/catch, taaki refresh fail se save response na toote).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (f) => readFileSync(new URL("../" + f, import.meta.url), "utf8");
const app = read("app.js");

test("Analysis view kholne par card liveDb se taaza render hota hai", () => {
  assert.match(app, /function go\(v\)\{\n if\(v==='analysis'\)refreshChotuCards\(\);/);
});

test("memory save/forget ke teeno path ke baad card refresh hota hai", () => {
  assert.match(app, /function refreshChotuCards\(\)\{try\{renderAnalysis\(\)\}catch\(e\)\{\}\}/);
  const mem = app.slice(app.indexOf("async function handleChotuMemory"),
    app.indexOf("async function enqueueChotuQuestion"));
  assert.ok((mem.match(/refreshChotuCards\(\);/g) || []).length >= 3,
    "handleChotuMemory ke teeno casWrite ke baad refresh");
});

test("AI queue enqueue ke baad card refresh hota hai", () => {
  const q = app.slice(app.indexOf("async function enqueueChotuQuestion"),
    app.indexOf("function chotuEvidence"));
  assert.ok(q.includes("const w=await casWrite();\n  refreshChotuCards();"),
    "enqueue casWrite ke baad refresh");
});

test("deploy/app.js app.js ka mirror hai", () => {
  assert.equal(read("deploy/app.js"), app);
});

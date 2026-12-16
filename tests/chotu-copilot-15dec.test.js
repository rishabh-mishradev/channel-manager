"use strict";
/* Chotu co-pilot (15 Dec Mercury draft splice) — asal app.js DOM stub par.
 Chain naam asal route, evidence backend body mein, awaaz speechSynthesis.
 Chalao: node tests/chotu-copilot-15dec.test.js (management_app se) */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

function makeEl() {
  const el = {
    children: [], dataset: {}, style: { setProperty() {} },
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    _listeners: {},
    addEventListener(type, fn) { (el._listeners[type] = el._listeners[type] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, closest: () => null, matches: () => false,
    setAttribute(k, v) { el[k] = v; }, getAttribute(k) { return el[k]; },
  };
  return el;
}

function loadApp(seedStore, opts) {
  opts = opts || {};
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map();
  const spoken = [];
  const fetches = [];
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL,
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0,
    matchMedia: () => ({ matches: true }),
    addEventListener() {}, confirm: () => true, prompt: () => null,
    fetch: (url, init) => {
      fetches.push({ url, init });
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ answer: "Backend jawab taiyaar hai", provider: "groq" }),
      });
    },
    navigator: { onLine: true },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: k => store.delete(k),
    },
    document: {
      body: makeEl(),
      getElementById: id => { if (!els.has(id)) els.set(id, makeEl()); return els.get(id); },
      createElement: () => makeEl(),
      addEventListener() {},
      querySelectorAll: () => [], querySelector: () => null,
    },
  };
  if (opts.voice !== false) {
    sandbox.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    sandbox.speechSynthesis = {
      cancel() { spoken.push({ cancel: true }); },
      speak(u) { spoken.push(u); },
      getVoices: () => [
        { lang: "en-US", name: "English US" },
        { lang: "hi-IN", name: "Hindi India" },
      ],
    };
  }
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const hook = `\n;globalThis.__t={botAnswer,ansAIRouter,aiRouterAsk,chotuEvidence,speakReply,chatReply,applyNightlyAIAnswers,loadAIQueue,isFeatureOn,AI_ROUTER_CHAIN,AI_ROUTING,getDb:()=>db,setDb:d=>{db=d;}};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, store, els, spoken, fetches };
}

let pass = 0;
function check(name, fn) {
  try { fn(); pass++; console.log("PASS", name); }
  catch (e) { console.log("FAIL", name, "-", e.message); process.exitCode = 1; }
}
const tick = () => new Promise(r => setTimeout(r, 30));

(async () => {
  /* 1) Chain naam asal route — GLM/OpenRouter nahi, NVIDIA hai, ACE gaana alag */
  {
    const { t } = loadApp();
    check("AI_ROUTER_CHAIN asal route + ACE-Step sirf gaana", () => {
      const names = t.AI_ROUTER_CHAIN.map(r => r.name).join(" | ");
      assert.ok(names.includes("Groq") && names.includes("Gemini")
        && names.includes("NVIDIA Nemotron"), names);
      assert.ok(!names.includes("GLM") && !names.includes("OpenRouter"), names);
      const ace = t.AI_ROUTER_CHAIN.find(r => r.name.includes("ACE-Step"));
      assert.ok(ace.role.includes("gaana") && ace.role.includes("text fallback nahi"), ace.role);
      const routing = JSON.stringify(t.AI_ROUTING);
      assert.ok(!routing.includes('"GLM"') && !routing.includes("OpenRouter"), routing);
      assert.ok(routing.includes("NVIDIA Nemotron"));
    });
    check("ansAIRouter sach — NVIDIA + awaaz, GLM nahi", () => {
      const a = t.ansAIRouter();
      assert.ok(a.includes("NVIDIA Nemotron"), a);
      assert.ok(!a.includes("GLM/OpenRouter"), a);
      assert.ok(a.includes("speechSynthesis"), a);
    });
  }

  /* 2) Evidence: asal keys, PENDING sahi, private text nahi, scrub */
  {
    const { t } = loadApp();
    const db = t.getDb();
    db.replies = [
      { id: "r1", channel: "snap", status: "PENDING", text: "private baat" },
      { id: "r2", channel: "editing", status: "PENDING", text: "dusri private" },
      { id: "r3", channel: "snap", status: "SENT", text: "gaya" },
    ];
    db.paused = { editing: true, snap: false };
    db.posts.push({ id: "px", channel: "snap", status: "READY",
      title: "Call karo 98765 43210 reel", scheduleDate: "", views: 0 });
    check("chotuEvidence — PENDING/paused/scrub, reply text nahi", () => {
      const ev = t.chotuEvidence();
      assert.strictEqual(ev.pendingReplies, 2);
      assert.strictEqual(ev.pendingRepliesByChannel.snap, 1);
      assert.strictEqual(JSON.stringify(ev.pausedChannels), JSON.stringify(["editing"]));
      assert.ok(ev.channels.snap.readyTitles.some(x => x.includes("[phone]")),
        JSON.stringify(ev.channels.snap.readyTitles));
      assert.ok(!JSON.stringify(ev).includes("private"), "reply text evidence mein gaya");
      assert.ok(!JSON.stringify(ev).includes("98765"), "phone evidence mein gaya");
    });
  }

  /* 3) Backend body mein sawal + evidence, jawab awaaz mein bhi */
  {
    const { t, fetches, spoken } = loadApp({
      mgmtAIBackend: JSON.stringify({ url: "https://backend.example.workers.dev" }),
      mgmtAuth: JSON.stringify({ access_token: "tok-test", refresh_token: "ref",
        expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "user-1" }),
    });
    const reply = t.aiRouterAsk("Approval ka haal kya hai?");
    check("aiRouterAsk — turant jawab string, chain asal", () => {
      assert.ok(reply.includes("Groq gpt-oss-120b → Gemini → NVIDIA Nemotron"), reply);
      assert.ok(!reply.includes("GLM"), reply);
    });
    await tick();
    check("backend body mein evidence gaya, key nahi", () => {
      assert.strictEqual(fetches.length, 1);
      const body = JSON.parse(fetches[0].init.body);
      assert.strictEqual(body.question, "Approval ka haal kya hai?");
      assert.ok(body.evidence && body.evidence.channels
        && typeof body.evidence.pendingReplies === "number",
        JSON.stringify(body).slice(0, 200));
      assert.ok(!JSON.stringify(body).toLowerCase().includes("api_key"));
    });
    check("backend jawab speechSynthesis se bola, Hindi voice", () => {
      const utter = spoken.filter(u => u.text);
      assert.ok(utter.some(u => u.text.includes("Backend jawab")), JSON.stringify(spoken));
      const u = utter.find(x => x.text.includes("Backend jawab"));
      assert.strictEqual(u.lang, "hi-IN");
      assert.strictEqual(u.voice.lang, "hi-IN");
    });
    check("queue answered mark hua", () => {
      const q = t.loadAIQueue();
      assert.strictEqual(q[0].status, "answered");
      assert.strictEqual(q[0].provider, "groq");
    });
  }

  /* 4) Awaaz toggle flag se band, chatReply likha jawab phir bhi */
  {
    const { t, spoken, els } = loadApp({
      mgmtFeatureFlags: JSON.stringify({ flags: { chotu_voice: false }, kill: false, log: [] }),
    });
    check("awaaz band flag par speakReply chup", () => {
      assert.strictEqual(t.isFeatureOn("chotu_voice"), false);
      assert.strictEqual(t.speakReply("Namaste"), false);
      assert.strictEqual(spoken.filter(u => u.text).length, 0);
    });
    check("toggle button haal band dikhata hai", () => {
      const btn = els.get("chatVoiceToggle");
      assert.ok(btn, "toggle button wire nahi hua");
      assert.strictEqual(btn.textContent, "Awaaz: band");
      assert.strictEqual(btn["aria-pressed"], "false");
    });
  }
  {
    const { t, spoken } = loadApp({}, { voice: false });
    check("speechSynthesis na ho toh crash nahi, jawab likha aata hai", () => {
      assert.strictEqual(t.speakReply("Namaste"), false);
      t.chatReply("Likha jawab");
    });
    await tick();
    check("bina awaaz ke bhi chatReply poora", () => {
      assert.strictEqual(spoken.length, 0);
    });
  }

  /* 5) Nightly aiAnswers apply — id se aur sawal se, duplicate sawal ek jawab */
  {
    const { t } = loadApp();
    t.aiRouterAsk("Kal ka plan kya hai?");
    const hit = t.applyNightlyAIAnswers({
      aiAnswers: [{ id: "ajnabi", question: "kal ka plan kya hai",
                    answer: "Kal 2 reel ready hain", provider: "groq" }],
    });
    check("applyNightlyAIAnswers sawal-match se jawab lagata hai", () => {
      assert.strictEqual(hit, 1);
      const q = t.loadAIQueue();
      assert.strictEqual(q[0].status, "answered");
      assert.strictEqual(q[0].answer, "Kal 2 reel ready hain");
    });
  }

  /* 6) Mushkil / compound sawal keyword trap mein na fanse — seedha aiRouterAsk jaye */
  {
    const { t, fetches } = loadApp({
      mgmtAIBackend: JSON.stringify({ url: "https://backend.example.workers.dev" }),
      mgmtAuth: JSON.stringify({ access_token: "tok-test", refresh_token: "ref",
        expiresAt: Date.now() + 3600e3, email: "a@b.c", user_id: "user-1" }),
    });
    const hardQ = "Is hafte teeno channels mein sabse zyada retention kis format se aayega aur kal ka exact plan kya hona chahiye?";
    const reply = t.botAnswer(hardQ);
    await tick();
    check("mushkil compound sawal rule-based mein nahi fansa, backend AI ko gaya", () => {
      assert.ok(reply.includes("smart AI router ko bhej diya hai"), reply);
      assert.strictEqual(fetches.length, 1);
      assert.strictEqual(JSON.parse(fetches[0].init.body).question, hardQ);
    });
  }

  /* 7) Lamba bina-viram jawab awaaz mein kate nahi — har tukda <=220, poora bole */
  {
    const { t, spoken } = loadApp();
    const long = "shabd ".repeat(90).trim();
    check("speakReply lamba bina-viram hissa poora bolta hai, tukde <=220", () => {
      assert.strictEqual(t.speakReply(long), true);
      const utter = spoken.filter(u => u.text).map(u => u.text);
      assert.ok(utter.length >= 3, JSON.stringify(utter.map(u => u.length)));
      assert.ok(utter.every(u => u.length <= 220), JSON.stringify(utter.map(u => u.length)));
      assert.strictEqual(utter.join(" "), long);
    });
  }

  console.log(`\nKul PASS: ${pass}${process.exitCode ? " (kuch FAIL hai)" : " — sab pass"}`);
  process.exit(process.exitCode || 0); /* auth refresh timer process na roke */
})();

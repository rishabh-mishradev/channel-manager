// tests/chotu-worker-hardening-15dec.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../worker/chotu-worker.js";

// ---------- Helpers ----------
const ORIGIN = "https://channel-manager-rishabh.pages.dev";
let emailCounter = 0;

function uniqueEmail() {
  emailCounter++;
  return `owner${emailCounter}@example.com`;
}

function makeRequest({ method = "POST", origin = ORIGIN, headers = {}, body = null } = {}) {
  const h = new Headers(headers);
  if (origin) h.set("Origin", origin);
  if (body !== null && !h.has("Content-Type")) h.set("Content-Type", "application/json");
  const init = { method, headers: h };
  if (body !== null) init.body = body;
  return new Request("https://channel-manager-rishabh.pages.dev/api/chat", init);
}

function makeEnv(overrides = {}) {
  const email = uniqueEmail();
  return {
    CHOTU_OWNER_EMAIL: email,
    SUPABASE_URL: "https://xyz.supabase.co",
    SUPABASE_ANON_KEY: "anon-key",
    NVIDIA_API_KEY: "nvidia-key",
    GROQ_API_KEY: "groq-key",
    GEMINI_API_KEY: "gemini-key",
    ...overrides,
  };
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function setupMock(handler) {
  const calls = [];
  global.fetch = async (url, options = {}) => {
    const entry = { url: String(url), options };
    calls.push(entry);
    return handler(entry, url, options);
  };
  return calls;
}

function defaultSupabaseUser(email) {
  return { email, email_confirmed_at: "2025-01-01T00:00:00Z" };
}

function nvidiaOk(text = "NVIDIA jawab") {
  return { choices: [{ message: { content: text } }] };
}
function groqOk(text = "Groq jawab") {
  return { choices: [{ message: { content: text } }] };
}
function geminiOk(text = "Gemini jawab") {
  return { candidates: [{ content: { parts: [{ text }] } }] };
}

function getOpenAICompatPrompt(call) {
  const body = JSON.parse(call.options.body);
  return body.messages[0].content;
}
function getGeminiPrompt(call) {
  const body = JSON.parse(call.options.body);
  return body.contents[0].parts[0].text;
}

// ---------- Auth / Owner ----------
test("owner check: ajnabee email -> 401", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse({ email: "ajnabee@example.com", email_confirmed_at: "2025-01-01T00:00:00Z" });
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 401);
});

test("owner check: unconfirmed email -> 401", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse({ email: env.CHOTU_OWNER_EMAIL });
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 401);
});

test("owner check: CHOTU_OWNER_EMAIL missing -> 503 (fail-closed)", async () => {
  const env = makeEnv({ CHOTU_OWNER_EMAIL: undefined });
  setupMock(async () => new Response(null, { status: 404 }));
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 503);
});

test("owner check: auth JSON parse fail -> 503 auth_network", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return new Response("not-json", { status: 200, headers: { "Content-Type": "text/plain" } });
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 503);
});

test("owner check: email case-insensitive + confirmed -> 200", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse({ email: env.CHOTU_OWNER_EMAIL.toUpperCase(), email_confirmed_at: "2025-01-01T00:00:00Z" });
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
});

// ---------- Body handling ----------
test("body 'null' -> 400, crash nahi", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: "null" });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 400);
});

test("body array -> 400", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: "[]" });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 400);
});

test("body string -> 400", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: '"hello"' });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 400);
});

test("Content-Type text/plain -> 415", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token", "Content-Type": "text/plain" }, body: "question=hi" });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 415);
});

test("Content-Length > 32768 -> 413", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const bigBody = JSON.stringify({ question: "x".repeat(40000) });
  const req = makeRequest({
    headers: { Authorization: "Bearer token", "Content-Length": String(bigBody.length) },
    body: bigBody,
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 413);
});

test("actual body > 32768 -> 413", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const bigBody = JSON.stringify({ question: "x".repeat(40000) });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: bigBody });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 413);
});

test("question number -> 400", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: 123 }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 400);
});

test("question object -> 400", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: { text: "hi" } }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 400);
});

// ---------- Secret scrub ----------
test("secret in sawal -> provider prompt mein REDACTED", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "mera key hai gsk_abc123def456" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  assert.ok(nv, "NVIDIA call hona chahiye");
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(!prompt.includes("gsk_abc123def456"), "secret prompt mein nahi hona chahiye");
  assert.ok(prompt.includes("[REDACTED]"), "REDACTED hona chahiye");
});

test("api_key: value in evidence -> REDACTED", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer token" },
    body: JSON.stringify({ question: "check karo", evidence: { api_key: "sk-secret123", note: "normal" } }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(!prompt.includes("sk-secret123"), "api_key value prompt mein nahi honi chahiye");
  assert.ok(prompt.includes("[REDACTED]"));
});

// ---------- Bidi / control / zero-width ----------
test("bidi U+202E sawal se hatao", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const evil = "hello\u202Eworld";
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: evil }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(!prompt.includes("\u202E"), "bidi char prompt mein nahi hona chahiye");
  assert.ok(prompt.includes("hello") && prompt.includes("world"));
});

test("zero-width U+200B hatao", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "a\u200Bb" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(!prompt.includes("\u200B"));
});

test("Devanagari ZWJ U+200D barkarar", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const hindi = "कर्म\u200Dफल"; // ZWJ ke saath
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: hindi }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(prompt.includes("\u200D"), "ZWJ barkarar rehna chahiye");
});

test("lone surrogate hatao", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "a\uD800b" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(!prompt.includes("\uD800"), "lone surrogate nahi hona chahiye");
});

// ---------- Evidence ----------
test("evidence non-object -> note, 200", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi", evidence: "string-evidence" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(prompt.includes("evidence galat format"), "note prompt mein hona chahiye");
});

test("evidence bahut bada -> chhod diya note, broken JSON nahi", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  // Deep-enough payload remains >8KB even after the bounded 20-key /
  // 200-char fallback sanitizer. A flat payload would legitimately shrink
  // below the new 8KB cap and must not be discarded.
  const bigEvidence = { sections: Array.from({length:10},(_,i)=>
    Object.fromEntries(Array.from({length:10},(_,j)=>["k"+j,"x".repeat(100)]))) };
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi", evidence: bigEvidence }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(prompt.includes("evidence bahut bada"), "note hona chahiye");
  // prompt valid JSON mein embed hai, toota hua JSON nahi
  assert.ok(!prompt.includes('{"data":"xxxx'), "toota JSON nahi hona chahiye");
});

// ---------- Provider safety ----------
test("provider timeout -> 503 with timeout reason", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    throw new DOMException("The operation was aborted due to timeout", "TimeoutError");
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 503);
  const data = await res.json();
  assert.equal(data.attempts.length, 3);
  assert.ok(data.attempts.every(a => a.reason === "timeout"));
});

test("provider http error -> fallback to agla route", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(null, 500);
    if (entry.url.includes("groq.com")) return jsonResponse(groqOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.provider, "Groq gpt-oss-120b");
});

test("sabhi provider fail -> 503, attempts safe reasons", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return jsonResponse(null, 500);
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 503);
  const data = await res.json();
  assert.equal(data.attempts.length, 3);
  for (const a of data.attempts) {
    assert.ok(a.reason === "http 500" || a.reason === "key nahi", `safe reason: ${a.reason}`);
    assert.ok(!a.reason.includes("nvidia-key"), "key leak nahi honi chahiye");
  }
});

test("fetch options: redirect manual + AbortSignal.timeout", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  await worker.fetch(req, env);
  for (const c of calls) {
    assert.equal(c.options.redirect, "manual", `redirect manual hona chahiye (error mode compat date par TypeError deta hai): ${c.url}`);
    assert.ok(c.options.signal, `signal hona chahiye: ${c.url}`);
  }
});

test("Gemini maxOutputTokens 1200", async () => {
  const env = makeEnv({ NVIDIA_API_KEY: undefined, GROQ_API_KEY: undefined });
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("generativelanguage.googleapis.com")) return jsonResponse(geminiOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const g = calls.find(c => c.url.includes("generativelanguage.googleapis.com"));
  assert.ok(g, "Gemini call hona chahiye");
  const body = JSON.parse(g.options.body);
  assert.equal(body.generationConfig.maxOutputTokens, 1200);
});

test("Authorization header provider ko nahi jata", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer user-token-123" }, body: JSON.stringify({ question: "hi" }) });
  await worker.fetch(req, env);
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const authHeader = nv.options.headers.Authorization || nv.options.headers.authorization;
  assert.ok(authHeader && authHeader.includes("nvidia-key"), "provider key honi chahiye");
  assert.ok(!authHeader.includes("user-token-123"), "user token nahi jana chahiye");
});

// ---------- Response ----------
test("Cache-Control no-store har jawab par", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.headers.get("Cache-Control"), "no-store");
});

test("answer cap 8000 + secret scrub", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk("x".repeat(10000) + " gsk_secretkey123"));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.ok(data.answer.length <= 8000, `answer cap: ${data.answer.length}`);
  assert.ok(!data.answer.includes("gsk_secretkey123"), "answer mein secret nahi");
});

// ---------- Rate limit ----------
test("rate limit: 20/min ke baad 429", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });

  for (let i = 0; i < 20; i++) {
    const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: `q${i}` }) });
    const res = await worker.fetch(req, env);
    assert.equal(res.status, 200, `request ${i} 200 hona chahiye`);
  }

  const req21 = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "q21" }) });
  const res21 = await worker.fetch(req21, env);
  assert.equal(res21.status, 429);
});

// ---------- CORS / method ----------
test("OPTIONS allowed origin -> 204", async () => {
  const req = makeRequest({ method: "OPTIONS" });
  const res = await worker.fetch(req, makeEnv());
  assert.equal(res.status, 204);
});

test("OPTIONS disallowed origin -> 403", async () => {
  const req = makeRequest({ method: "OPTIONS", origin: "https://evil.com" });
  const res = await worker.fetch(req, makeEnv());
  assert.equal(res.status, 403);
});

test("GET -> 405", async () => {
  const req = makeRequest({ method: "GET" });
  const res = await worker.fetch(req, makeEnv());
  assert.equal(res.status, 405);
});

test("origin disallowed -> 403", async () => {
  const env = makeEnv();
  setupMock(async () => new Response(null, { status: 404 }));
  const req = makeRequest({ origin: "https://evil.com", headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 403);
});

// ---------- Normal path ----------
test("normal path: owner verified, NVIDIA 200", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "namaste" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.provider, "NVIDIA Nemotron");
  assert.equal(data.answer, "NVIDIA jawab");
  assert.equal(res.headers.get("Cache-Control"), "no-store");
});

test("Hindi sawal kaam karta hai", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk("हिंदी जवाब"));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "मेरा चैनल कैसे बढ़ाऊं?" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.answer, "हिंदी जवाब");
  const nv = calls.find(c => c.url.includes("nvidia.com"));
  const prompt = getOpenAICompatPrompt(nv);
  assert.ok(prompt.includes("मेरा चैनल"), "Hindi sawal prompt mein hona chahiye");
});


test("Chotu hard questions get pointwise evidence-first instructions", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("groq.com")) return jsonResponse(groqOk("Point-wise jawab"));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer token" },
    body: JSON.stringify({
      question: "Mera MP4 Approval mein kyun nahi aaya?",
      evidence: {
        stuckJobs: [{ id: "snap-song-2026-W51", channel: "snap",
          generation_status: "blocked",
          generation_error: "Kaggle API: HTTP Error 403: Forbidden",
          artifact: "ace-kaggle-jobs.json" }],
        generationByStatus: { blocked: 1 },
      },
    }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const groq = calls.find(c => c.url.includes("groq.com"));
  const prompt = getOpenAICompatPrompt(groq);
  assert.ok(prompt.includes("1) Seedha nateeja"));
  assert.ok(prompt.includes("2) Saboot/logic"));
  assert.ok(prompt.includes("3) Agle kadam"));
  assert.ok(prompt.includes("actual job id"));
  assert.ok(prompt.includes("HTTP Error 403"));
  assert.ok(prompt.includes("Thumbnail, seed, prompt"));
  assert.ok(prompt.includes("Publishing 17 December 2026 IST se pehle band hai"));
  assert.ok(prompt.includes("explicit final OK"));
});

// ---------- Exact count answers ----------
test("count questions read owner-scoped Supabase state and bypass the LLM", async () => {
  const env = makeEnv();
  const ownerId = "7e57e8a4-4a2d-4ed0-9e76-8e2d274104cf";
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) {
      return jsonResponse({
        id: ownerId,
        email: env.CHOTU_OWNER_EMAIL,
        email_confirmed_at: "2025-01-01T00:00:00Z",
      });
    }
    if (entry.url.includes("/rest/v1/app_state")) {
      const url = new URL(entry.url);
      assert.equal(url.searchParams.get("id"), "eq." + ownerId);
      assert.equal(entry.options.headers.Authorization, "Bearer owner-token");
      return jsonResponse([{
        updated_at: "2025-12-17T10:00:00Z",
        data: {
          posts: [
            { id: "p1", channel: "snap", status: "READY" },
            { id: "p2", channel: "snap", status: "READY" },
            { id: "p3", channel: "snap", status: "POSTED" },
            { id: "p4", channel: "ramtech", status: "READY" },
          ],
        },
      }]);
    }
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer owner-token" },
    body: JSON.stringify({
      question: "SnapBakchod mein kitne Approval ready hain?",
      evidence: { channels: { snap: { total: 999, byStatus: { READY: 999 } } } },
    }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.provider, "Supabase backend");
  assert.match(data.answer, /SnapBakchod mein READY content: 2/);
  assert.match(data.answer, /2025-12-17T10:00:00Z/);
  assert.equal(calls.some(c => /nvidia\.com|groq\.com|generativelanguage\.googleapis\.com/.test(c.url)), false);
});

test("Devanagari count request is answered from backend rows", async () => {
  const env = makeEnv();
  const ownerId = "7e57e8a4-4a2d-4ed0-9e76-8e2d274104cf";
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) {
      return jsonResponse({
        id: ownerId,
        email: env.CHOTU_OWNER_EMAIL,
        email_confirmed_at: "2025-01-01T00:00:00Z",
      });
    }
    if (entry.url.includes("/rest/v1/app_state")) {
      return jsonResponse([{
        updated_at: "2025-12-17T10:00:00Z",
        data: {
          posts: [
            { id: "p1", channel: "snap", status: "READY" },
            { id: "p2", channel: "snap", status: "POSTED" },
          ],
        },
      }]);
    }
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer owner-token" },
    body: JSON.stringify({ question: "स्नैप में कितनी रेडी पोस्ट हैं?" }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.match(data.answer, /SnapBakchod mein READY content: 1/);
});

test("count questions fail clearly when backend snapshot is missing", async () => {
  const env = makeEnv();
  const ownerId = "7e57e8a4-4a2d-4ed0-9e76-8e2d274104cf";
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) {
      return jsonResponse({
        id: ownerId,
        email: env.CHOTU_OWNER_EMAIL,
        email_confirmed_at: "2025-01-01T00:00:00Z",
      });
    }
    if (entry.url.includes("/rest/v1/app_state")) return jsonResponse([], 200);
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer owner-token" },
    body: JSON.stringify({ question: "Kul kitne posts hain?" }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 503);
  const data = await res.json();
  assert.equal(data.error_code, "backend_count_state_missing");
  assert.equal(calls.some(c => /nvidia\.com|groq\.com|generativelanguage\.googleapis\.com/.test(c.url)), false);
});

test("ambiguous count request asks for a target instead of inventing a total", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer owner-token" },
    body: JSON.stringify({ question: "Kul kitne hain?" }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.match(data.answer, /Kaunsi ginati chahiye/);
  assert.equal(calls.some(c => c.url.includes("/rest/v1/app_state")), false);
  assert.equal(calls.some(c => /nvidia\.com|groq\.com|generativelanguage\.googleapis\.com/.test(c.url)), false);
});

// ---------- batch22 apply-lane extra kinare ----------
test("evidence password plain value -> REDACTED", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" },
    body: JSON.stringify({ question: "check", evidence: { password: "plainhunter2", nested: { access_token: "tokplain123" } } }) });
  assert.equal((await worker.fetch(req, env)).status, 200);
  const prompt = getOpenAICompatPrompt(calls.find(c => c.url.includes("nvidia.com")));
  assert.ok(!prompt.includes("plainhunter2") && !prompt.includes("tokplain123"));
});

test("JWT sawal se REDACTED + newline barkarar", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.signaturepart";
  const req = makeRequest({ headers: { Authorization: "Bearer token" },
    body: JSON.stringify({ question: "line1\nline2 " + jwt }) });
  assert.equal((await worker.fetch(req, env)).status, 200);
  const prompt = getOpenAICompatPrompt(calls.find(c => c.url.includes("nvidia.com")));
  assert.ok(!prompt.includes(jwt) && prompt.includes("line1\nline2"));
});

test("jawab bidi saaf + owner email whitespace config chalega", async () => {
  const env = makeEnv();
  env.CHOTU_OWNER_EMAIL = "  " + env.CHOTU_OWNER_EMAIL + " ";
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL.trim()));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk("theek\u202Ehai"));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  assert.ok(!(await res.json()).answer.includes("\u202E"));
});

test("provider bahut bada jawab -> agla route, crash nahi", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk("x".repeat(300000)));
    if (entry.url.includes("groq.com")) return jsonResponse(groqOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  assert.equal((await res.json()).provider, "Groq gpt-oss-120b");
});

test("status sawal backend state se deterministic, LLM bypass (17 Dec)", async () => {
  const env = makeEnv();
  const ownerId = "7e57e8a4-4a2d-4ed0-9e76-8e2d274104cf";
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) {
      return jsonResponse({ id: ownerId, email: env.CHOTU_OWNER_EMAIL,
        email_confirmed_at: "2025-01-01T00:00:00Z" });
    }
    if (entry.url.includes("/rest/v1/app_state")) {
      return jsonResponse([{ updated_at: "2026-12-17T02:00:00Z", data: {
        posts: [{ id: "p1", status: "READY" }],
        generation_jobs: [
          { id: "snap-song-1", channel: "snap",
            generation_status: "WAITING_FOR_VOCAL_REVIEW",
            generation_error: "lyric score 0.72" },
          { id: "job-2", channel: "ramtech", generation_status: "done" },
        ],
      } }]);
    }
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer test-token" },
    body: JSON.stringify({ question: "generation ka haal" }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.provider, "Supabase backend");
  assert.match(data.answer, /WAITING_FOR_VOCAL_REVIEW=1/);
  assert.match(data.answer, /Approval READY content: 1/);
  assert.match(data.answer, /snap-song-1/);
  assert.ok(!calls.some(c => c.url.includes("groq.com")));
});

test("chotuMemory bounded recall prompt mein jata hai (17 Dec)", async () => {
  const env = makeEnv();
  const ownerId = "7e57e8a4-4a2d-4ed0-9e76-8e2d274104cf";
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) {
      return jsonResponse({ id: ownerId, email: env.CHOTU_OWNER_EMAIL,
        email_confirmed_at: "2025-01-01T00:00:00Z" });
    }
    if (entry.url.includes("/rest/v1/app_state")) {
      return jsonResponse([{ updated_at: "2026-12-17T02:00:00Z", data: {
        chotuMemory: ["Jawab hamesha Hinglish mein do",
                      "password: hunter2 kabhi mat dikhao"],
      } }]);
    }
    if (entry.url.includes("groq.com")) return jsonResponse(groqOk("theek hai"));
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({
    headers: { Authorization: "Bearer test-token" },
    body: JSON.stringify({ question: "thumbnail kaise sudharun?" }),
  });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 200);
  const groqCall = calls.find(c => c.url.includes("groq.com"));
  assert.ok(groqCall);
  const prompt = getOpenAICompatPrompt(groqCall);
  assert.match(prompt, /Jawab hamesha Hinglish mein do/);
  assert.ok(!prompt.includes("hunter2"));
});

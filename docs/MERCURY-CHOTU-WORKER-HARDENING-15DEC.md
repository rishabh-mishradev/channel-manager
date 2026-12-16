# MERCURY CHOTU-WORKER HARDENING — 15 Dec 2026 (draft, apply nahi)

Gap: `worker/chotu-worker.js` (85 line, Chotu instant Cloudflare Worker) par dedicated
semantic hardening draft pehle nahi tha (sirf FAISLE-15DEC-APPLY mein worker banne ka
record hai). Probe (node, mocked fetch, network-zero) se sabit:

1. Koi bhi authenticated Supabase user (ajnabee email) 200 + provider call — owner
   jaanch hai hi nahi, "owner-only" comment jhootha tha. Free quota koi bhi login
   user jala sakta tha.
2. Body `null` par uncaught TypeError crash.
3. Sawal ka `gsk_` secret + U+202E bidi, evidence ka `api_key:` value — verbatim
   provider prompt mein gaya.
4. Content-Type `text/plain` par bhi 200; 200000-char sawal poora parse (body cap nahi).
5. Provider/auth fetch par timeout nahi, Gemini `maxOutputTokens` nahi.
6. Evidence `JSON.stringify().slice(6000)` toota JSON prompt mein bhejta tha.
7. Jawab par Cache-Control nahi, attempts mein asal error message, rate limit nahi.

Mercury: low, max 65536, ek call, kul 36,389 token (reasoning 23,112), finish=stop.
Overlay jaanch (/tmp, asal code untouched): pehle 35/36 — 1 FAIL test ki apni galti
(evidence 100000 char body-cap 413 ko 200 expect karta tha), test evidence 30 key x
700 karke sudhaara. Muse probe mein ek aur chook: evidence key-naam scrub nahi hota
tha (secret key mein ho toh leak) — draft code mein key clean+scrub+100 cap joda.
Sudhaar ke baad test 36/36 PASS. Probe dobara: ajnabee user 401 provider-call 0;
owner sahi raasta 200, prompt mein secret/bidi nahi, jawab ka secret bhi redacted.

Behaviour badlav (owner ko batana hai):
- Naya lazmi Worker secret `CHOTU_OWNER_EMAIL` — na ho toh 503 fail-closed, provider
  call zero. Apply/deploy se pehle ye secret set karna Rishabh ka step hai, warna
  Chotu instant band rahega (queue/nightly raasta barkarar).
- Sirf wahi email (case-insensitive) + confirmed email chalega; baaki 401.
- Body cap 32768 (413), Content-Type application/json lazmi (415), body plain
  object + sawal string lazmi (400, crash kabhi nahi).
- Sawal/evidence/jawab secret scrub, bidi/control saaf, Devanagari ZWJ/ZWNJ barkarar.
- Evidence structured caps, toota JSON kabhi nahi; bahut bada ho toh note ke saath chhoda.
- Auth 5s / provider 20s timeout, redirect error, Gemini maxOutputTokens 1200.
- Best-effort per-isolate rate limit 20/min (429) — durable nahi, comment mein saaf hai.
- Har jawab Cache-Control: no-store; attempts mein sirf surakshit wajah.

NOT VERIFIED: asal Cloudflare Worker deploy/runtime (AbortSignal.timeout wahan),
asal Supabase /auth/v1/user jawab shape, asal NVIDIA/Groq/Gemini, Windows laptop.
Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`).

## Hardened worker/chotu-worker.js (draft)

```javascript
// Chotu instant backend — Cloudflare Worker (free), faisla 15 Dec 2026.
// Kram: NVIDIA Nemotron pehla, Groq dusra, Gemini teesra.
// Key sirf Worker secrets mein, browser mein kabhi nahi.
// Auth: Supabase login token lazmi (owner-only app), CORS sirf app origin.

const ALLOWED_ORIGINS = new Set([
  "https://channel-manager-rishabh.pages.dev",
]);
const MAX_QUESTION = 4000;
const MAX_BODY = 32768;
const MAX_ANSWER = 8000;
const MAX_EVIDENCE_DEPTH = 5;
const MAX_EVIDENCE_KEYS = 50;
const MAX_EVIDENCE_STRING = 500;
const MAX_EVIDENCE_TOTAL = 4000;
const RATE_LIMIT_PER_MINUTE = 20;
const AUTH_TIMEOUT_MS = 5000;
const PROVIDER_TIMEOUT_MS = 20000;

const SECRET_PATTERNS = [
  /gsk_[A-Za-z0-9_-]+/g,
  /ghp_[A-Za-z0-9]+/g,
  /AIza[A-Za-z0-9_-]+/g,
  /sk-[A-Za-z0-9_-]+/g,
  /xoxb-[A-Za-z0-9-]+/g,
  /\d{8,10}:AA[A-Za-z0-9_-]+/g,
  /api_key\s*[:=]\s*["']?[A-Za-z0-9_-]+/gi,
  /Bearer\s+[A-Za-z0-9._~+/-]+=*/gi,
  /https?:\/\/[^/@\s]+@[^/\s]+/g,
];

function scrubSecrets(text) {
  if (typeof text !== "string") return text;
  let out = text;
  for (const re of SECRET_PATTERNS) {
    out = out.replace(re, "[REDACTED]");
  }
  return out;
}

function cleanText(s) {
  let out = "";
  for (const ch of s) {
    const cp = ch.codePointAt(0);
    // Devanagari ZWJ/ZWNJ rakho
    if (cp === 0x200D || cp === 0x200C) { out += ch; continue; }
    // bidi/control/zero-width hatao
    if (cp === 0x200B || cp === 0x200E || cp === 0x200F ||
        cp === 0xFEFF ||
        cp === 0x202A || cp === 0x202B || cp === 0x202C ||
        cp === 0x202D || cp === 0x202E ||
        cp === 0x2066 || cp === 0x2067 || cp === 0x2068 ||
        cp === 0x2069 || cp === 0x061C ||
        cp < 0x20 || (cp >= 0x7F && cp < 0xA0)) continue;
    out += ch;
  }
  // lone surrogate hatao
  let cleaned = "";
  for (let i = 0; i < out.length; i++) {
    const code = out.charCodeAt(i);
    if (code >= 0xD800 && code <= 0xDBFF) {
      if (i + 1 < out.length) {
        const next = out.charCodeAt(i + 1);
        if (next >= 0xDC00 && next <= 0xDFFF) {
          cleaned += out[i] + out[i + 1];
          i++;
          continue;
        }
      }
      continue;
    }
    if (code >= 0xDC00 && code <= 0xDFFF) continue;
    cleaned += out[i];
  }
  return cleaned;
}

function cors(origin) {
  return {
    "Access-Control-Allow-Origin": ALLOWED_ORIGINS.has(origin) ? origin : "null",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Vary": "Origin",
  };
}

function json(body, status, origin) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      ...cors(origin),
    },
  });
}

function sanitizeEvidence(value, opts = {}) {
  const { depth = 0, maxDepth = MAX_EVIDENCE_DEPTH, maxKeys = MAX_EVIDENCE_KEYS, maxStr = MAX_EVIDENCE_STRING } = opts;
  if (depth > maxDepth) return "[depth-cap]";
  if (value === null || value === undefined) return null;
  if (typeof value === "string") {
    let s = scrubSecrets(cleanText(value));
    if (s.length > maxStr) s = s.slice(0, maxStr) + "...";
    return s;
  }
  if (typeof value === "number" || typeof value === "boolean") return value;
  if (Array.isArray(value)) {
    const arr = [];
    for (const item of value) {
      if (arr.length >= maxKeys) break;
      arr.push(sanitizeEvidence(item, { ...opts, depth: depth + 1 }));
    }
    return arr;
  }
  if (typeof value === "object") {
    const obj = {};
    let count = 0;
    for (const [k, v] of Object.entries(value)) {
      if (count >= maxKeys) break;
      const safeKey = scrubSecrets(cleanText(k)).slice(0, 100);
      obj[safeKey] = sanitizeEvidence(v, { ...opts, depth: depth + 1 });
      count++;
    }
    return obj;
  }
  return String(value);
}

async function verifyOwner(request, env) {
  if (!env.CHOTU_OWNER_EMAIL) return null;
  const auth = request.headers.get("Authorization") || "";
  if (!auth.startsWith("Bearer ") || !env.SUPABASE_URL || !env.SUPABASE_ANON_KEY) return null;
  try {
    const r = await fetch(env.SUPABASE_URL.replace(/\/$/, "") + "/auth/v1/user", {
      method: "GET",
      headers: { apikey: env.SUPABASE_ANON_KEY, Authorization: auth },
      redirect: "error",
      signal: AbortSignal.timeout(AUTH_TIMEOUT_MS),
    });
    if (!r.ok) return null;
    const data = await r.json();
    const email = data?.email;
    if (typeof email !== "string") return null;
    if (email.toLowerCase() !== env.CHOTU_OWNER_EMAIL.toLowerCase()) return null;
    const confirmed = data?.email_confirmed_at || data?.confirmed_at;
    if (!confirmed) return null;
    return email;
  } catch {
    return null;
  }
}

async function openAICompat(url, key, model, prompt) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + key },
    body: JSON.stringify({ model, messages: [{ role: "user", content: prompt }], max_tokens: 1200 }),
    redirect: "error",
    signal: AbortSignal.timeout(PROVIDER_TIMEOUT_MS),
  });
  if (!r.ok) throw new Error("http " + r.status);
  const d = await r.json();
  const text = d?.choices?.[0]?.message?.content?.trim();
  if (!text) throw new Error("khaali jawab");
  return text;
}

async function gemini(key, prompt) {
  const r = await fetch("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent", {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-goog-api-key": key },
    body: JSON.stringify({
      contents: [{ parts: [{ text: prompt }] }],
      generationConfig: { maxOutputTokens: 1200 },
    }),
    redirect: "error",
    signal: AbortSignal.timeout(PROVIDER_TIMEOUT_MS),
  });
  if (!r.ok) throw new Error("http " + r.status);
  const d = await r.json();
  const text = d?.candidates?.[0]?.content?.parts?.map(p => p.text || "").join("").trim();
  if (!text) throw new Error("khaali jawab");
  return text;
}

// Best-effort per-isolate rate limit — durable nahi hai, sirf ek isolate ke liye.
const rateLimitStore = new Map();

function checkRateLimit(email) {
  const now = Date.now();
  const key = email.toLowerCase();
  const windowStart = now - 60000;
  const entries = rateLimitStore.get(key) || [];
  const recent = entries.filter(t => t > windowStart);
  if (recent.length >= RATE_LIMIT_PER_MINUTE) return false;
  recent.push(now);
  rateLimitStore.set(key, recent);
  return true;
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";

    if (request.method === "OPTIONS") {
      if (!ALLOWED_ORIGINS.has(origin)) {
        return new Response(null, { status: 403, headers: { "Cache-Control": "no-store", ...cors(origin) } });
      }
      return new Response(null, { status: 204, headers: { "Cache-Control": "no-store", ...cors(origin) } });
    }

    if (request.method !== "POST") {
      return json({ error: "sirf POST" }, 405, origin);
    }

    if (!ALLOWED_ORIGINS.has(origin)) {
      return json({ error: "origin band" }, 403, origin);
    }

    if (!env.CHOTU_OWNER_EMAIL) {
      return json({ error: "server config galat hai (owner email set nahi)" }, 503, origin);
    }

    const ownerEmail = await verifyOwner(request, env);
    if (!ownerEmail) {
      return json({ error: "login lazmi hai (owner)" }, 401, origin);
    }

    if (!checkRateLimit(ownerEmail)) {
      return json({ error: "bahut zyada requests, thoda ruk kar" }, 429, origin);
    }

    const contentType = request.headers.get("Content-Type") || "";
    if (!contentType.toLowerCase().startsWith("application/json")) {
      return json({ error: "Content-Type application/json hona chahiye" }, 415, origin);
    }

    const contentLength = parseInt(request.headers.get("Content-Length") || "0", 10);
    if (contentLength > MAX_BODY) {
      return json({ error: "body bahut bada hai" }, 413, origin);
    }

    let rawBody;
    try {
      rawBody = await request.text();
    } catch {
      return json({ error: "body padh nahi paye" }, 400, origin);
    }

    if (rawBody.length > MAX_BODY) {
      return json({ error: "body bahut bada hai" }, 413, origin);
    }

    let body;
    try {
      body = JSON.parse(rawBody);
    } catch {
      return json({ error: "JSON galat" }, 400, origin);
    }

    if (typeof body !== "object" || body === null || Array.isArray(body)) {
      return json({ error: "body plain object hona chahiye" }, 400, origin);
    }

    if (typeof body.question !== "string") {
      return json({ error: "sawal string hona chahiye" }, 400, origin);
    }

    let question = cleanText(body.question);
    question = scrubSecrets(question);
    question = question.slice(0, MAX_QUESTION).trim();
    if (!question) {
      return json({ error: "sawal khaali" }, 400, origin);
    }

    let evidenceStr = "";
    let evidenceNote = "";
    if (body.evidence !== undefined) {
      if (typeof body.evidence !== "object" || body.evidence === null || Array.isArray(body.evidence)) {
        evidenceNote = "evidence galat format tha, chhod diya";
      } else {
        let sanitized = sanitizeEvidence(body.evidence, {});
        let str = "";
        try {
          str = JSON.stringify(sanitized);
        } catch {
          str = "";
        }
        if (str.length > MAX_EVIDENCE_TOTAL) {
          sanitized = sanitizeEvidence(body.evidence, { maxDepth: 3, maxKeys: 20, maxStr: 200 });
          try {
            str = JSON.stringify(sanitized);
          } catch {
            str = "";
          }
          if (str.length > MAX_EVIDENCE_TOTAL) {
            evidenceNote = "evidence bahut bada tha, chhod diya";
            str = "";
          }
        }
        evidenceStr = str;
      }
    }

    let prompt = "Tum Chotu ho, Rishabh ke Channel Manager sahayak. Hinglish mein saaf, chhota, sachha jawab do. " +
      "Jo data mein nahi hai woh mat banao. Post/delete/paisa khud kabhi mat karo, sirf salah do.\n";
    if (evidenceNote) prompt += "Note: " + evidenceNote + "\n";
    if (evidenceStr) prompt += "App evidence saar: " + evidenceStr + "\n";
    prompt += "Sawal: " + question;

    const routes = [
      ["NVIDIA Nemotron", env.NVIDIA_API_KEY, () => openAICompat("https://integrate.api.nvidia.com/v1/chat/completions", env.NVIDIA_API_KEY, "nvidia/nemotron-3-super-120b-a12b", prompt)],
      ["Groq gpt-oss-120b", env.GROQ_API_KEY, () => openAICompat("https://api.groq.com/openai/v1/chat/completions", env.GROQ_API_KEY, "openai/gpt-oss-120b", prompt)],
      ["Gemini 2.5 Flash", env.GEMINI_API_KEY, () => gemini(env.GEMINI_API_KEY, prompt)],
    ];

    const attempts = [];
    for (const [name, key, run] of routes) {
      if (!key) {
        attempts.push({ route: name, reason: "key nahi" });
        continue;
      }
      try {
        const answer = await run();
        return json({ answer: scrubSecrets(answer.slice(0, MAX_ANSWER)), provider: name }, 200, origin);
      } catch (e) {
        let reason = "unknown";
        if (e instanceof DOMException && e.name === "TimeoutError") {
          reason = "timeout";
        } else if (e.message && e.message.startsWith("http ")) {
          reason = "http " + e.message.slice(5);
        } else if (e.message === "khaali jawab") {
          reason = "khaali jawab";
        }
        attempts.push({ route: name, reason });
      }
    }

    return json({ error: "koi AI route nahi chala", attempts }, 503, origin);
  },
};

```

## Test tests/chotu-worker-hardening-15dec.test.mjs (draft, node --test)

```javascript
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

test("owner check: auth JSON parse fail -> 401", async () => {
  const env = makeEnv();
  setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return new Response("not-json", { status: 200, headers: { "Content-Type": "text/plain" } });
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  const res = await worker.fetch(req, env);
  assert.equal(res.status, 401);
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
  const bigEvidence = Object.fromEntries(Array.from({length:30},(_,i)=>["k"+i,"x".repeat(700)]));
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

test("fetch options: redirect error + AbortSignal.timeout", async () => {
  const env = makeEnv();
  const calls = setupMock(async (entry) => {
    if (entry.url.includes("/auth/v1/user")) return jsonResponse(defaultSupabaseUser(env.CHOTU_OWNER_EMAIL));
    if (entry.url.includes("nvidia.com")) return jsonResponse(nvidiaOk());
    return new Response(null, { status: 404 });
  });
  const req = makeRequest({ headers: { Authorization: "Bearer token" }, body: JSON.stringify({ question: "hi" }) });
  await worker.fetch(req, env);
  for (const c of calls) {
    assert.equal(c.options.redirect, "error", `redirect error hona chahiye: ${c.url}`);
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

```

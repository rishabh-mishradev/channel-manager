// Chotu instant backend — Cloudflare Worker (free), faisla 15 Dec 2026.
// Kram: NVIDIA Nemotron pehla, Groq dusra, Gemini teesra.
// Key sirf Worker secrets mein, browser mein kabhi nahi.
// Auth: Supabase login token lazmi (owner-only app), CORS sirf app origin.
const ALLOWED_ORIGINS = new Set([
  "https://channel-manager-rishabh.pages.dev",
]);
const MAX_QUESTION = 4000;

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
    status, headers: { "Content-Type": "application/json", ...cors(origin) },
  });
}
async function verifyOwner(request, env) {
  const auth = request.headers.get("Authorization") || "";
  if (!auth.startsWith("Bearer ") || !env.SUPABASE_URL || !env.SUPABASE_ANON_KEY) return false;
  try {
    const r = await fetch(env.SUPABASE_URL.replace(/\/$/, "") + "/auth/v1/user", {
      headers: { apikey: env.SUPABASE_ANON_KEY, Authorization: auth },
    });
    return r.ok;
  } catch { return false; }
}
async function openAICompat(url, key, model, prompt) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + key },
    body: JSON.stringify({ model, messages: [{ role: "user", content: prompt }], max_tokens: 1200 }),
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
    body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }] }),
  });
  if (!r.ok) throw new Error("http " + r.status);
  const d = await r.json();
  const text = d?.candidates?.[0]?.content?.parts?.map(p => p.text || "").join("").trim();
  if (!text) throw new Error("khaali jawab");
  return text;
}
export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors(origin) });
    if (request.method !== "POST") return json({ error: "sirf POST" }, 405, origin);
    if (!ALLOWED_ORIGINS.has(origin)) return json({ error: "origin band" }, 403, origin);
    if (!(await verifyOwner(request, env))) return json({ error: "login lazmi hai" }, 401, origin);
    let body;
    try { body = await request.json(); } catch { return json({ error: "JSON galat" }, 400, origin); }
    const question = String(body.question || "").slice(0, MAX_QUESTION).trim();
    if (!question) return json({ error: "sawal khaali" }, 400, origin);
    const evidence = JSON.stringify(body.evidence || {}).slice(0, 6000);
    const prompt = "Tum Chotu ho, Rishabh ke Channel Manager sahayak. Hinglish mein saaf, chhota, sachha jawab do. " +
      "Jo data mein nahi hai woh mat banao. Post/delete/paisa khud kabhi mat karo, sirf salah do.\n" +
      "App evidence saar: " + evidence + "\nSawal: " + question;
    const routes = [
      ["NVIDIA Nemotron", env.NVIDIA_API_KEY, () => openAICompat("https://integrate.api.nvidia.com/v1/chat/completions", env.NVIDIA_API_KEY, "nvidia/nemotron-3-super-120b-a12b", prompt)],
      ["Groq gpt-oss-120b", env.GROQ_API_KEY, () => openAICompat("https://api.groq.com/openai/v1/chat/completions", env.GROQ_API_KEY, "openai/gpt-oss-120b", prompt)],
      ["Gemini 2.5 Flash", env.GEMINI_API_KEY, () => gemini(env.GEMINI_API_KEY, prompt)],
    ];
    const attempts = [];
    for (const [name, key, run] of routes) {
      if (!key) { attempts.push(name + ": key nahi"); continue; }
      try { return json({ answer: await run(), provider: name }, 200, origin); }
      catch (e) { attempts.push(name + ": " + String(e.message || e).slice(0, 120)); }
    }
    return json({ error: "koi AI route nahi chala", attempts }, 503, origin);
  },
};

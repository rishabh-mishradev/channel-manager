// Chotu learning (27 Dec 2026): worker LLM prompt mein app ka
// qualityLearning/owner feedback/stuck jobs evidence pahunchta hai,
// aur owner ki yaad (chotuMemory) bina secret leak ke.
import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../worker/chotu-worker.js";

const ORIGIN = "https://channel-manager-rishabh.pages.dev";
let n = 0;
const uid = () => `7e57e8a4-4a2d-4ed0-9e76-8e2d27410${String(100 + (++n)).slice(-3)}`;
const jr = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { "Content-Type": "application/json" } });

function setup(e, state, opts = {}) {
  const calls = [];
  const ownerId = uid();
  global.fetch = async (url, options = {}) => {
    const u = String(url);
    calls.push({ url: u, options });
    if (u.includes("/auth/v1/user")) return jr({ id: ownerId,
      email: e.CHOTU_OWNER_EMAIL, email_confirmed_at: "2025-01-01T00:00:00Z" });
    if (u.includes("/rest/v1/app_state")) {
      return jr([{ updated_at: new Date().toISOString(), data: state }]);
    }
    if (u.includes("generativelanguage")) {
      return jr({ candidates: [{ content: { parts: [{ text: opts.geminiText || "Gemini jawab" }] } }] });
    }
    if (u.includes("groq.com")) return jr({ choices: [{ message: { content: "Groq jawab" } }] });
    if (u.includes("nvidia.com")) return jr({ choices: [{ message: { content: "NVIDIA jawab" } }] });
    return new Response(null, { status: 404 });
  };
  return calls;
}

const ENV = { CHOTU_OWNER_EMAIL: "o@example.com",
  SUPABASE_URL: "https://xyz.supabase.co", SUPABASE_ANON_KEY: "anon",
  GROQ_API_KEY: "g", GEMINI_API_KEY: "ge", NVIDIA_API_KEY: "nv" };

const STATE = {
  chotuMemory: ["FrameWala mein tez transition pasand hai",
                "password: hunter2 kabhi mat dikhao"],
  qualityLearning: {
    channels: { snap: { decision: "Agli video song family par",
      next_action: "song family, naya topic", winning_format: "song/song",
      avoid_formats: ["bakchodi/comedy"],
      directives: ["'song/song' chala — usi family ka naya topic"] } },
    owner_feedback: [{ channel: "snap", decision: "reject",
      reason: "Dobara button", format: "shayari" }],
  },
  generation_jobs: [{ id: "song-1", channel: "snap",
    generation_kind: "song", generation_status: "WAITING_FOR_VOCAL_REVIEW",
    generation_error: "line 4 overlap" }],
};

async function ask(question, evidence) {
  const req = new Request("https://x/api", { method: "POST",
    headers: { Origin: ORIGIN, "Content-Type": "application/json",
      Authorization: "Bearer t" },
    body: JSON.stringify({ question, ...(evidence ? { evidence } : {}) }) });
  const res = await worker.fetch(req, ENV);
  return { status: res.status, data: await res.json() };
}
const geminiPrompt = (calls) => JSON.parse(
  calls.find(c => c.url.includes("generativelanguage")).options.body)
  .contents[0].parts[0].text;

test("worker prompt mein qualityLearning + stuckJobs evidence jata hai", async () => {
  const calls = setup(ENV, STATE);
  const { data } = await ask("Song kyun atka hai, aage kya karun?", {
    qualityLearning: STATE.qualityLearning,
    stuckJobs: [{ id: "song-1", status: "WAITING_FOR_VOCAL_REVIEW",
      error: "line 4 overlap" }],
  });
  assert.equal(data.provider, "Gemini 3.5 Flash-Lite");
  const p = geminiPrompt(calls);
  assert.match(p, /song\/song/);
  assert.match(p, /line 4 overlap/);
  assert.match(p, /Dobara button/);
  assert.match(p, /qualityLearning/);
  assert.ok(!p.includes("hunter2"));
});

test("worker prompt mein learning wala nirdesh aur memory dono hain", async () => {
  const calls = setup(ENV, STATE);
  await ask("Thumbnail kaise sudharun?");
  const p = geminiPrompt(calls);
  assert.match(p, /qualityLearning/);
  assert.match(p, /tez transition pasand/);
  assert.match(p, /memory/);
  assert.ok(!p.includes("hunter2"));
});

test("yaad rakho par worker jhootha save daava nahi karta", async () => {
  setup(ENV, STATE);
  const { data } = await ask("yaad rakho: mujhe tez transition pasand hai");
  assert.match(data.answer, /app ke Chotu chat/);
  assert.ok(!/yaad rakh liya/.test(data.answer));
});

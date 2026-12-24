# MERCURY — Chotu Co-pilot (15 Dec 2026, draft, apply NAHI)

## Gap (probe se sabit, untouched)
- app.js `applyNightlyAIAnswers(pack)` `pack.aiAnswers` padhta hai, par pipeline mein aiAnswers banane wala code hai hi nahi (grep 0) — AI queue ke sawal ka jawab kahin se nahi aata.
- `AI_ROUTER_CHAIN` mein "GLM / OpenRouter" naam hai, asal route/key nahi; asal route `dynamic_prompt_engine._llm(prompt)->(provider,text)` Groq gpt-oss-120b -> Gemini 2.5 Flash -> NVIDIA Nemotron. UI mein NVIDIA naam nahi.
- Awaaz bilkul nahi (speechSynthesis/SpeechRecognition 0). Owner: meethi awaaz + likha jawab, phone/laptop storage zero — isliye browser speechSynthesis hi, local LLM/WebLLM reject.
- `aiRouterAsk(question)` backend ko sirf sawal bhejta hai, evidence pack nahi; backend endpoint code hi nahi.
- Queue device-local (mgmtAIQueue), sync nahi.

## Mercury rounds (low, max 65536, ek-ek call, kul 32,193 token)
- R1 (6,282): design sahi, chook — invented state shape, chain shape {provider,model,label}, _call_provider stub, pytest/app_js_export invented, dedupe dusra id chhodta tha.
- R2 corrected (17,181): asal _llm/state keys/chain shape/speechSynthesis; chook — relative import, build_pack galat file, aiAnswers list nahi bani, ACE-Step text fallback, replies status chhota, catalogue sikuda, aiRouterAsk async invented.
- R3 corrected (8,730): import/aiAnswers/PENDING theek; regression — dedupe id par (sawal par nahi), `llm(question, state=state)` invented signature (asal `_llm(prompt)`), provider entry se (llm return se nahi), evidence prompt mein gaya hi nahi, validate_action(action,user,state) invented.

## Overlay jaanch (/tmp, network-zero, asal pipeline untouched)
- v3 module compile PASS. Probe: asal `_llm(prompt)` jaise mock se saare sawal FAILED ("unexpected keyword argument 'state'") — apply lane mein signature splice lazmi.
- Mercury test file nightly_pack import maangti hai, overlay mein ERROR — test-splice apply lane mein.

## Apply-ready shartein (apply lane, 10 draft ya repeat par)
1. chotu_brain: R2 ka evidence pack (asal keys, PENDING) + R3 ka answer_queue iskelet, par llm call `_llm(prompt)` jahan prompt = sawal + evidence saar, provider llm return se, dedupe sawal-normalize par aur har duplicate id ko jawab.
2. nightly_pack.build_pack mein ai_queue/state optional param, pack["aiAnswers"] + status/errors; asal pack variable apply lane mein verify.
3. app.js: chain naam asal route (GLM/OpenRouter hatao, NVIDIA jodo, ACE-Step gaana entry alag), aiRouterAsk body mein evidence (db global, scrub), chatReply(text) mein speechSynthesis Hindi voice + toggle, CSP inline handler nahi.
4. Action catalogue poora, fail-closed; post/delete/paisa/settings par owner haan, Chotu khud execute kabhi nahi.
5. Route kram owner faisla: Mercury sifaris Groq pehle; assignment doc NVIDIA pehle kehta tha.
NOT VERIFIED: backend Worker (deploy owner haan), awaaz quality phone par, live LLM jawab, queue sync.
Posting taale band. Kuch post/deploy/push/network/secrets nahi.

---
## Mercury R3 draft (jaisa aaya)
# v3 Draft — Corrected

## A. `chotu_brain.py`

```python
# chotu_brain.py
# v3: absolute imports, no dot-imports, no invented AIRouter generator.

import re

from dynamic_prompt_engine import _llm

# ---------------------------------------------------------------------------
# Action catalogue
# ---------------------------------------------------------------------------

PROPOSE_ACTIONS = {
    "queue_add",
    "approval_walk",
    "schedule_fill",
    "analysis",
    "trend",
    "script_draft",
    "competitor_research",
    "tomorrow_plan",
}

REQUIRE_OWNER_ACTIONS = {
    "post",
    "delete",
    "money",
    "settings_change",
    "upload",
    "reply_send",
    "account_change",
}

ALL_ACTIONS = PROPOSE_ACTIONS | REQUIRE_OWNER_ACTIONS

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def is_owner(user, state):
    owners = state.get("owners") or state.get("owner") or []
    if isinstance(owners, str):
        owners = [owners]
    return user in owners

def validate_action(action, channel, user, state):
    """
    Fail-closed validation.
    Unknown actions are blocked.
    Paused channels are checked with `paused.get(channel) is True`.
    """
    if action not in ALL_ACTIONS:
        return False, "unknown_action"

    # Paused check: only key existence is NOT enough.
    if state.get("paused", {}).get(channel) is True:
        if action not in REQUIRE_OWNER_ACTIONS:
            return False, "channel_paused"
        if not is_owner(user, state):
            return False, "owner_required"

    if action in REQUIRE_OWNER_ACTIONS and not is_owner(user, state):
        return False, "owner_required"

    return True, "ok"

# ---------------------------------------------------------------------------
# Scrub: phone/email only. No 32+ char pattern.
# ---------------------------------------------------------------------------

_PHONE_RE = re.compile(r"\+?\d[\d\s\-]{7,}\d")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

def _scrub(text):
    if not isinstance(text, str):
        return text
    text = _PHONE_RE.sub("[phone]", text)
    text = _EMAIL_RE.sub("[email]", text)
    return text

# ---------------------------------------------------------------------------
# answer_queue: top-level function
# ---------------------------------------------------------------------------

def answer_queue(queue, state, llm=None):
    """
    Returns:
      {
        "aiAnswers": [{"id", "question", "answer", "provider"}],
        "errors": [{"id", "error"}],
        "status": "DONE" | "PARTIAL" | "FAILED"
      }

    - Duplicate id => same answer, no second LLM call.
    - One failure does not stop the rest.
    - Status is explicit in the returned pack.
    """
    if llm is None:
        llm = _llm

    answers = []
    errors = []
    seen = {}

    for entry in queue:
        qid = entry.get("id")
        question = entry.get("question", "")
        provider = entry.get("provider", "llm")

        if qid in seen:
            answers.append({
                "id": qid,
                "question": question,
                "answer": seen[qid]["answer"],
                "provider": seen[qid]["provider"],
            })
            continue

        try:
            raw = llm(question, state=state)
            if not raw:
                raise ValueError("empty_answer")
            answer = _scrub(raw)
            item = {
                "id": qid,
                "question": question,
                "answer": answer,
                "provider": provider,
            }
            answers.append(item)
            seen[qid] = item
        except Exception as exc:  # noqa: BLE001
            errors.append({"id": qid, "error": str(exc)})

    if not answers and errors:
        status = "FAILED"
    elif errors:
        status = "PARTIAL"
    else:
        status = "DONE"

    return {
        "aiAnswers": answers,
        "errors": errors,
        "status": status,
    }

# ---------------------------------------------------------------------------
# Optional class wrapper. Top-level function still exists.
# ---------------------------------------------------------------------------

class ChotuBrain:
    def __init__(self, state=None):
        self.state = state or {}

    def answer_queue(self, queue, state=None, llm=None):
        return answer_queue(queue, state or self.state, llm=llm)
```

---

## B. `nightly_pack.py` patch

```python
# nightly_pack.py
# v3: build_pack lives here, NOT in dynamic_prompt_engine.py.
# Import style: no dot-imports.

from dynamic_prompt_engine import generate
from analytics_api import pull_all
from chotu_brain import answer_queue

def build_pack(state):
    """
    Build the nightly pack.

    NOTE: apply lane mein verify karo ki `pack` variable asal function se
    aaya hai. Yahan hum sirf naya pack banate hain; agar caller ke paas
    pehle se pack hai, to merge karna caller ka kaam hai.
    """
    queue = state.get("queue", [])
    result = answer_queue(queue, state)

    pack = {
        "aiAnswers": result["aiAnswers"],
        "errors": result["errors"],
        "status": result["status"],
        "context": generate(state.get("prompt", ""), state=state),
        "analytics": pull_all(state.get("channel")),
    }

    return pack
```

---

## C. `app.js` patch

### C.1. `AI_ROUTER_CHAIN`

```js
// v3: chain entries are the real ones.
// Groq / Gemini / NVIDIA Nemotron => text route.
// ACE-Step => separate song entry.

const AI_ROUTER_CHAIN = [
  { route: "text", provider: "Groq", where: "text-route", role: "text" },
  { route: "text", provider: "Gemini", where: "text-route", role: "text" },
  { route: "text", provider: "NVIDIA Nemotron", where: "text-route", role: "text" },
  { route: "song", provider: "ACE-Step", where: "song-entry", role: "song" }
];
```

### C.2. `aiRouterAsk`

```js
// v3: original non-async flow.
// It queues, calls fetch, then uses .then() -> chatAdd().
// Returns a string immediately.
// Uses global `db`, not invented `appState`.
// Adds evidence to request body.

function aiRouterAsk(question, channel, user, src) {
  const entry = {
    id: db.seq++,
    question,
    channel,
    user,
    src,
    status: "PENDING"
  };

  db.queue.push(entry);

  const evidence = {
    source: src,
    channel,
    user,
    ts: Date.now(),
    scrub: scrubForEvidence(question)
  };

  fetch("/api/ai-router", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      channel,
      user,
      src,
      evidence
    })
  })
    .then(res => res.json())
    .then(data => {
      if (data && data.answer) {
        chatAdd(channel, data.answer);
      } else {
        chatAdd(channel, "⚠️ AI route did not return an answer.");
      }
    })
    .catch(err => {
      console.error("aiRouterAsk error", err);
      chatAdd(channel, "⚠️ AI route failed.");
    });

  return "🤔";
}
```

### C.3. Pack apply lane verification

```js
// v3: verify pack variable comes from the real function.
function applyPack(pack) {
  if (!pack || !Array.isArray(pack.aiAnswers)) {
    throw new Error("pack.aiAnswers missing or invalid");
  }

  // Statuses used in app.js: PENDING / DONE / SENT / APPROVED
  // We keep those exact uppercase values.
  for (const item of pack.aiAnswers) {
    if (!item.id || !item.question || !item.answer || !item.provider) {
      throw new Error("malformed aiAnswers entry");
    }
  }

  // ... rest of apply logic
}
```

---

## D. Unittest tests

```python
# test_v3.py
import unittest

from chotu_brain import answer_queue, validate_action, _scrub
from nightly_pack import build_pack


class MockLLM:
    def __init__(self, responses=None, fail_questions=None):
        self.responses = responses or {}
        self.fail_questions = fail_questions or set()
        self.calls = []

    def __call__(self, question, state=None):
        self.calls.append(question)
        if question in self.fail_questions:
            raise RuntimeError("mock failure")
        return self.responses.get(question, "default answer")


class TestAnswerQueue(unittest.TestCase):
    def test_basic_answers(self):
        llm = MockLLM(responses={"q1": "ans1"})
        queue = [{"id": 1, "question": "q1"}]
        result = answer_queue(queue, {}, llm=llm)
        self.assertEqual(result["status"], "DONE")
        self.assertEqual(len(result["aiAnswers"]), 1)
        self.assertEqual(result["aiAnswers"][0]["answer"], "ans1")
        self.assertEqual(result["errors"], [])

    def test_duplicate_id_uses_same_answer(self):
        llm = MockLLM(responses={"q1": "ans1"})
        queue = [
            {"id": 1, "question": "q1"},
            {"id": 1, "question": "q1-again"},
        ]
        result = answer_queue(queue, {}, llm=llm)
        self.assertEqual(result["status"], "DONE")
        self.assertEqual(len(result["aiAnswers"]), 2)
        self.assertEqual(result["aiAnswers"][0]["answer"], "ans1")
        self.assertEqual(result["aiAnswers"][1]["answer"], "ans1")
        self.assertEqual(len(llm.calls), 1)

    def test_failure_continues(self):
        llm = MockLLM(
            responses={"good": "ok"},
            fail_questions={"bad"},
        )
        queue = [
            {"id": 1, "question": "bad"},
            {"id": 2, "question": "good"},
        ]
        result = answer_queue(queue, {}, llm=llm)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(len(result["aiAnswers"]), 1)
        self.assertEqual(result["aiAnswers"][0]["answer"], "ok")

    def test_all_fail(self):
        llm = MockLLM(fail_questions={"a", "b"})
        queue = [
            {"id": 1, "question": "a"},
            {"id": 2, "question": "b"},
        ]
        result = answer_queue(queue, {}, llm=llm)
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["aiAnswers"], [])
        self.assertEqual(len(result["errors"]), 2)


class TestValidateAction(unittest.TestCase):
    def setUp(self):
        self.state = {
            "owners": ["owner1"],
            "paused": {"ch1": True, "ch2": False},
        }

    def test_unknown_blocked(self):
        ok, reason = validate_action("hack", "ch1", "owner1", self.state)
        self.assertFalse(ok)
        self.assertEqual(reason, "unknown_action")

    def test_propose_allowed_when_not_paused(self):
        for action in ["queue_add", "analysis", "trend", "script_draft"]:
            ok, reason = validate_action(action, "ch2", "user1", self.state)
            self.assertTrue(ok, (action, reason))

    def test_require_owner_blocks_non_owner(self):
        ok, reason = validate_action("post", "ch2", "user1", self.state)
        self.assertFalse(ok)
        self.assertEqual(reason, "owner_required")

    def test_require_owner_allows_owner(self):
        ok, reason = validate_action("post", "ch2", "owner1", self.state)
        self.assertTrue(ok, reason)

    def test_paused_blocks_propose_even_for_owner(self):
        ok, reason = validate_action("analysis", "ch1", "owner1", self.state)
        self.assertFalse(ok)
        self.assertEqual(reason, "channel_paused")

    def test_paused_allows_owner_for_owner_action(self):
        ok, reason = validate_action("post", "ch1", "owner1", self.state)
        self.assertTrue(ok, reason)

    def test_paused_false_is_not_paused(self):
        ok, reason = validate_action("analysis", "ch2", "user1", self.state)
        self.assertTrue(ok, reason)


class TestScrub(unittest.TestCase):
    def test_phone_and_email_scrubbed(self):
        text = "call +91 98765 43210 or mail a@b.com"
        out = _scrub(text)
        self.assertIn("[phone]", out)
        self.assertIn("[email]", out)
        self.assertNotIn("98765", out)
        self.assertNotIn("a@b.com", out)

    def test_long_hash_and_title_preserved(self):
        long_hash = "a" * 64
        title = "A very long title that should not be cut"
        out = _scrub(f"{long_hash} {title}")
        self.assertIn(long_hash, out)
        self.assertIn(title, out)


class TestBuildPack(unittest.TestCase):
    def test_build_pack_contains_aiAnswers(self):
        llm = MockLLM(responses={"q1": "ans1"})
        state = {
            "queue": [{"id": 1, "question": "q1"}],
            "prompt": "nightly prompt",
            "channel": "ch1",
        }
        pack = build_pack(state)
        self.assertIn("aiAnswers", pack)
        self.assertEqual(pack["aiAnswers"][0]["answer"], "ans1")
        self.assertEqual(pack["status"], "DONE")


if __name__ == "__main__":
    unittest.main()
```

---

## E. NOT VERIFIED + owner faisle

### NOT VERIFIED

- `app.js` ka pura integration abhi test nahi hua; sirf patch dikhaya gaya hai.
- `db` global ka exact shape verify nahi hua — `db.seq`, `db.queue` ko asal file ke hisaab se confirm karo.
- `scrubForEvidence()` ka asal implementation app.js mein check karo.
- `ACE-Step` song entry ka exact API contract verify nahi hua.
- `dynamic_prompt_engine._llm` ka signature `(question, state=...)` maana gaya hai; agar alag ho to `answer_queue` mein thoda adjust karo.
- `analytics_api.pull_all` ka return shape verify nahi hua.

### Owner faisle

- Import style: **absolute imports** — `from dynamic_prompt_engine import _llm`, `from chotu_brain import answer_queue`.
- `build_pack` sirf `nightly_pack.py` mein rahega.
- `answer_queue()` top-level function rahega; class wrapper optional hai.
- Statuses: `PENDING / DONE / SENT / APPROVED` — wahi uppercase values.
- `validate_action` fail-closed hai, unknown action band hai.
- Paused check: `paused.get(channel) is True`.
- `_scrub` mein 32+ char pattern **nahi** rahega; sirf phone/email scrub.
- `AI_ROUTER_CHAIN` app.js mein hi rahega; Python copy aur `AIRouter()` generator hata diya gaya hai.
- ACE-Step sirf gaana generation ke liye hai, text ka final-fallback nahi.
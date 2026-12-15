"""Chotu co-pilot brain — nightly AI queue ke jawab + action catalogue.

15 Dec Mercury draft (docs/MERCURY-CHOTU-COPILOT-15DEC.md) asal code par
splice karke:
- Asal LLM signature `dynamic_prompt_engine._llm(prompt) -> (provider, text)`
  hai (Groq gpt-oss-120b -> Gemini 2.5 Flash -> NVIDIA Nemotron). Draft ka
  `llm(question, state=state)` invented tha — yahan prompt mein sawal +
  evidence saar jata hai, provider LLM ke return se aata hai.
- Dedupe sawal-normalize par hai (id par nahi); har duplicate id ko wahi
  jawab milta hai, LLM call ek hi baar.
- Evidence asal app-state keys se banta hai: posts/replies/paused/trends/
  usage/nightlyPrompts. Reply ka status bada "PENDING" hai, AI queue ka
  chhota "pending"/"answered" — dono apni jagah sahi.
- Action catalogue fail-closed hai. Chotu khud post/delete/paisa/settings
  kabhi execute nahi karta — woh sirf propose karta hai, asal kaam owner
  ki haan ke baad app/pipeline ke pakke raste se hota hai. Ye module koi
  action execute hi nahi karta, sirf jaanchta hai.
- Awaaz yahan nahi hai: browser speechSynthesis app.js mein hai (phone/
  laptop storage zero, local LLM nahi). Backend endpoint deploy owner ki
  haan ke bina nahi — ye module nightly pack ke andar chalta hai, aur
  build_pack mein ai_queue diye bina band (SKIPPED) rehta hai.
"""

import json
import re
import unicodedata

from dynamic_prompt_engine import _llm, _scrub_secrets

VALID_CHANNELS = ("snap", "ramtech", "editing")

# ---------------------------------------------------------------------------
# Action catalogue — poora, fail-closed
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

MAX_QUESTIONS = 20          # ek raat mein itne hi naye LLM jawab (quota suraksha)
MAX_QUESTION_CHARS = 4000   # prompt mein sawal isse bada nahi jayega
MAX_ANSWER_CHARS = 8000
MAX_EVIDENCE_CHARS = 6000
MAX_QUEUE_ENTRIES = 200     # queue cap — isse zyada entries par error

# ---------------------------------------------------------------------------
# Secret scrubbing — _scrub_secrets + extra patterns
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Bharatiya mobile (spaced bhi) ya +91 wala; tareekh (2026-12-15) nahi kategi
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\w)"
    r"|(?<!\w)\+\d{1,3}[\s-]\d{6,}(?!\w)")

# Labelled secrets: password=..., key=..., token=..., etc.
# NOTE: `key` standalone bhi add kiya — key=supersecretvalue123 jaisi
# chhoti value bhi poori redact ho.
_LABELLED_SECRET_RE = re.compile(
    r'(?i)(\b(?:password|passwd|pwd|secret|token|key|api[_-]?key|'
    r'access[_-]?key|private[_-]?key)\s*[:=]\s*)([^\s,;]+)'
)

# Space-wali labelled value: "mera password hunter2secret batao" —
# label ke baad (chahe beech mein hai/is ho) digit/mix value redact.
# Sirf akshar wala aam shabd ("password bhool gaya", "password hai
# kya") nahi katega: value mein digit lazmi hai aur lambai >= 3.
_LABELLED_SPACE_SECRET_RE = re.compile(
    r'(?i)(\b(?:password|passwd|pwd|secret|token|key|api[_ -]?key|'
    r'access[_ -]?key|private[_ -]?key)\s+(?:(?:hai|is)\s+)?["\']?)'
    r'((?=[A-Za-z0-9@#$%^&*._+\-]*\d)'
    r'[A-Za-z0-9][A-Za-z0-9@#$%^&*._+\-]{2,})'
)

# Long token-like strings (20+ chars, not pure hex/digits)
_TOKEN_RE = re.compile(r'\b(?![0-9a-fA-F]+\b)[A-Za-z0-9_-]{20,}\b')


def _scrub(text):
    """Phone/email + _scrub_secrets + labelled/token redaction."""
    if not isinstance(text, str):
        return text
    text = _EMAIL_RE.sub("[email]", text)
    text = _PHONE_RE.sub("[phone]", text)
    text = _scrub_secrets(text)
    text = _LABELLED_SECRET_RE.sub(r'\1[redacted]', text)
    text = _LABELLED_SPACE_SECRET_RE.sub(r'\1[redacted]', text)
    text = _TOKEN_RE.sub("[redacted]", text)
    return text


def _norm_question(text):
    """Dedupe key — app.js normText jaisi: chhota, nishan hata, jagah ek."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = "".join(ch for ch in text
                   if ord(ch) not in (0x200B, 0x200C, 0x200D, 0xFEFF)
                   and not (0x202A <= ord(ch) <= 0x202E))
    text = re.sub(r"[^\w\s]|_", " ", text.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _is_owner(user, state):
    if not user or not isinstance(user, str):
        return False
    owners = state.get("owners") or state.get("owner") or []
    if isinstance(owners, str):
        owners = [owners]
    if not isinstance(owners, (list, tuple, set)):
        return False
    return user in owners


def validate_action(action, channel, user, state):
    """Fail-closed jaanch. Returns (ok, wajah).

    - Unknown action / ajnabi channel / kharab state = band.
    - Paused channel (paused[ch] is True, sirf key hona kaafi nahi) par
      propose-action band hai, owner ke liye bhi; owner-action sirf
      owner ke liye khula hai (jaise pause hatana = settings_change).
    - Post/delete/paisa/settings/upload/reply/account par owner ki haan
      lazmi hai — Chotu khud execute kabhi nahi karta.
    """
    if not isinstance(state, dict):
        return False, "state_invalid"
    if not isinstance(action, str) or action not in ALL_ACTIONS:
        return False, "unknown_action"
    if channel is not None and channel not in VALID_CHANNELS:
        return False, "unknown_channel"

    paused = state.get("paused")
    if paused is not None and not isinstance(paused, dict):
        return False, "state_invalid"
    if isinstance(paused, dict) and paused.get(channel) is True:
        if action not in REQUIRE_OWNER_ACTIONS:
            return False, "channel_paused"
        if not _is_owner(user, state):
            return False, "owner_required"

    if action in REQUIRE_OWNER_ACTIONS and not _is_owner(user, state):
        return False, "owner_required"

    return True, "ok"


# ---------------------------------------------------------------------------
# Evidence pack — asal state keys, saar hi (script/reply-text kabhi nahi)
# ---------------------------------------------------------------------------

def _as_list(value):
    return value if isinstance(value, list) else []


def evidence_pack(state):
    """App state (posts/replies/paused/trends/usage) ka chhota scrubbed saar.

    Reply status bada "PENDING" ginna hai; paused sirf `is True` par.
    Title sirf READY walon ke (cap ke saath), phone/email + secrets scrub karke.
    """
    if not isinstance(state, dict):
        state = {}

    channels = {ch: {"total": 0, "by_status": {}, "ready_titles": []}
                for ch in VALID_CHANNELS}
    for post in _as_list(state.get("posts"))[:5000]:
        if not isinstance(post, dict):
            continue
        ch = post.get("channel")
        if ch not in channels:
            continue
        bucket = channels[ch]
        bucket["total"] += 1
        status = str(post.get("status") or "IDEA").upper()[:20]
        bucket["by_status"][status] = bucket["by_status"].get(status, 0) + 1
        if status == "READY" and len(bucket["ready_titles"]) < 5:
            title = _scrub(str(post.get("title") or ""))[:120].strip()
            if title:
                bucket["ready_titles"].append(title)

    pending_replies = 0
    pending_by_channel = {ch: 0 for ch in VALID_CHANNELS}
    for reply in _as_list(state.get("replies"))[:5000]:
        if not isinstance(reply, dict):
            continue
        if reply.get("status") == "PENDING":   # bada PENDING hi asal hai
            pending_replies += 1
            if reply.get("channel") in pending_by_channel:
                pending_by_channel[reply["channel"]] += 1

    paused_map = state.get("paused")
    paused = [ch for ch in VALID_CHANNELS
              if isinstance(paused_map, dict) and paused_map.get(ch) is True]

    trends = []
    for trend in _as_list(state.get("trends"))[:50]:
        if isinstance(trend, dict) and isinstance(trend.get("topic"), str):
            topic = _scrub(trend["topic"])[:80].strip()
            if topic:
                trends.append(topic)
        if len(trends) >= 5:
            break

    usage = {}
    raw_usage = state.get("usage")
    if isinstance(raw_usage, dict):
        for name, val in list(raw_usage.items())[:10]:
            calls = val.get("calls") if isinstance(val, dict) else None
            if isinstance(calls, int) and not isinstance(calls, bool) \
                    and calls >= 0:
                usage[_scrub(str(name))[:30]] = calls

    return {
        "channels": channels,
        "pending_replies": pending_replies,
        "pending_replies_by_channel": pending_by_channel,
        "paused_channels": paused,
        "trends": trends,
        "nightly_prompts": len(_as_list(state.get("nightlyPrompts"))),
        "ai_usage_calls": usage,
    }


# ---------------------------------------------------------------------------
# Prompt building — clear delimiters, injection-safe
# ---------------------------------------------------------------------------

_EVIDENCE_START = "<<<EVIDENCE_START>>>"
_EVIDENCE_END = "<<<EVIDENCE_END>>>"
_QUESTION_START = "<<<QUESTION_START>>>"
_QUESTION_END = "<<<QUESTION_END>>>"


def _sanitize_for_prompt(text):
    """Remove any delimiter-like text to prevent breaking out."""
    for delim in (_EVIDENCE_START, _EVIDENCE_END,
                  _QUESTION_START, _QUESTION_END):
        text = text.replace(delim, " ")
    return text


def build_prompt(question, evidence):
    """_llm(prompt) ke liye ek hi prompt: niyam + evidence saar + sawal.

    Question and evidence are scrubbed and wrapped in clear delimiters.
    """
    evidence_json = json.dumps(evidence, ensure_ascii=False)[:MAX_EVIDENCE_CHARS]
    evidence_json = _sanitize_for_prompt(_scrub(evidence_json))
    question = _sanitize_for_prompt(
        _scrub(str(question)[:MAX_QUESTION_CHARS]))
    return (
        "Tum Chotu ho, Rishabh ke teen channel (SnapBakchod, RamTech Labs, "
        "FrameWala) ka sahayak. Neeche app ke asal data ka saar (evidence) "
        "hai — jawab sirf isi evidence aur aam samajh se do, koi number, "
        "tareekh ya daava invent mat karo. Evidence mein baat na ho toh saaf "
        "bolo ki data mein nahi hai. Post/delete/paisa/settings tum khud "
        "kabhi nahi karte — aisi baat par owner ki haan wala rasta batao. "
        "Jawab chhota, saaf Hinglish mein do.\n\n"
        f"{_EVIDENCE_START}\n{evidence_json}\n{_EVIDENCE_END}\n\n"
        f"{_QUESTION_START}\n{question}\n{_QUESTION_END}"
    )


# ---------------------------------------------------------------------------
# answer_queue — aiAnswers list banti hai, har duplicate id ko jawab
# ---------------------------------------------------------------------------

def answer_queue(queue, state=None, llm=None):
    """AI queue ke pending sawalon ke jawab.

    Returns {"aiAnswers": [{id, question, answer, provider}],
             "errors": [{id, error}],
             "status": "DONE" | "PARTIAL" | "FAILED"}

    - llm asal signature wala hai: llm(prompt) -> (provider, text).
      Test mein mock bhi yahi shape dega; sirf text (str) aaye toh
      provider "llm" maan lete hain.
    - Dedupe sawal-normalize par; duplicate id ko wahi jawab/error,
      dusri LLM call nahi.
    - Queue status: "pending"/"PENDING"/na ho toh jawab; "answered"
      chhod do; ajnabi status par error (fail-closed).
    - Ek sawal fail ho toh baaki chalte hain. Ek baar mein
      MAX_QUESTIONS naye sawal hi (quota suraksha), zyada par error.
    - Queue total entries MAX_QUEUE_ENTRIES se zyada par baaki error.
    - Duplicate id ek hi baar process hota hai.
    - Punctuation-only sawal (norm khaali) -> question_blank, LLM call zero.
    - Sawal/evidence/answer/provider sab secret-scrubbed hote hain.
    """
    if llm is None:
        llm = _llm
    if not isinstance(queue, (list, tuple)):
        return {"aiAnswers": [],
                "errors": [{"id": None, "error": "queue_invalid"}],
                "status": "FAILED", "provider_calls": {}}

    # Queue cap: pehle MAX_QUEUE_ENTRIES entries hi process karo
    if len(queue) > MAX_QUEUE_ENTRIES:
        extra_errors = [{"id": entry.get("id") if isinstance(entry, dict) else None,
                         "error": "queue_cap_exceeded"}
                        for entry in queue[MAX_QUEUE_ENTRIES:]]
        queue = queue[:MAX_QUEUE_ENTRIES]
    else:
        extra_errors = []

    evidence = evidence_pack(state)
    answers, errors = [], []
    seen = {}          # norm sawal -> ("ok", answer, provider) | ("err", wajah)
    seen_ids = set()   # duplicate id rokne ke liye
    naye_sawal = 0
    provider_calls = {}

    for entry in queue:
        if not isinstance(entry, dict):
            errors.append({"id": None, "error": "entry_invalid"})
            continue
        qid = entry.get("id")
        if isinstance(qid, bool) or not isinstance(qid, (str, int)):
            qid = None
        # Duplicate id skip
        if qid is not None:
            if qid in seen_ids:
                continue
            seen_ids.add(qid)

        status = entry.get("status")
        if status == "answered":
            continue
        if status is not None and status not in ("pending", "PENDING"):
            errors.append({"id": qid, "error": "status_unknown"})
            continue
        question = entry.get("question")
        if not isinstance(question, str) or not question.strip():
            errors.append({"id": qid, "error": "question_blank"})
            continue

        # Punctuation-only check: normalized empty => blank
        key = _norm_question(question)
        if not key:
            errors.append({"id": qid, "error": "question_blank"})
            continue

        if key in seen:
            kind = seen[key]
            if kind[0] == "ok":
                answers.append({"id": qid, "question": _scrub(question),
                                "answer": kind[1], "provider": kind[2]})
            else:
                errors.append({"id": qid, "error": kind[1]})
            continue

        if naye_sawal >= MAX_QUESTIONS:
            seen[key] = ("err", "queue_cap_exceeded")
            errors.append({"id": qid, "error": "queue_cap_exceeded"})
            continue
        naye_sawal += 1

        # Scrub question before sending to LLM and storing
        safe_question = _scrub(question)

        try:
            raw = llm(build_prompt(safe_question, evidence))
            if isinstance(raw, (tuple, list)) and len(raw) == 2:
                provider, text = raw
            elif isinstance(raw, str):
                provider, text = "llm", raw
            else:
                raise ValueError("empty_answer")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("empty_answer")
            answer = _scrub(text.strip())[:MAX_ANSWER_CHARS]
            provider = _scrub(str(provider or "llm"))[:40].strip() or "llm"
            provider_calls[provider] = provider_calls.get(provider, 0) + 1
            seen[key] = ("ok", answer, provider)
            answers.append({"id": qid, "question": safe_question,
                            "answer": answer, "provider": provider})
        except Exception as exc:  # noqa: BLE001 — ek fail, baaki chalein
            wajah = _scrub_secrets(_scrub(str(exc)))[:200] or "llm_failed"
            seen[key] = ("err", wajah)
            errors.append({"id": qid, "error": wajah})

    # Add extra errors from queue cap
    errors.extend(extra_errors)

    if answers and errors:
        status_out = "PARTIAL"
    elif errors:
        status_out = "FAILED"
    else:
        status_out = "DONE"
    return {"aiAnswers": answers, "errors": errors, "status": status_out,
            "provider_calls": provider_calls}

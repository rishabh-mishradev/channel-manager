# Mercury song_factory semantic hardening draft (15 Dec 2026)

Draft only — asal `pipeline/song_factory.py` apply **nahi** kiya gaya. Posting taale band; koi post/push/deploy/network/secrets/migration nahi.

## Gap (offline probe se sabit, untouched/repeat nahi)
- `canonical_lyrics_record('shok', 'T')` string ko akshar-akshar 4 line bana deta tha; `arrange('shok jarurat')` bhi akshar todta tha aur `arrange([object()])` object repr gaane mein daal deta tha.
- Section-only `['[Verse]']` approved-lyrics tha; supplied blank singing line approved thi; pronunciation version `-1`, title NUL aur 100000-char line bina cap accepted the.
- `ensure_weekly_song_job` malformed `posts='important'` ko overwrite karke job banata tha.
- Done job mein `lyrics_id` gayab ho ya status `DONE` uppercase ho toh wahi gaana dobara `queued` ho jata tha (resurrection/repeat risk).
- Duplicate/divergent same-week entries (posts banam generation_jobs, alag sha/status) ignore hokar `EXISTS` milta tha.
- Forged/malformed lyrics record (`lines='shok'`, sha consistency jaanch bina) se job ban jata tha.
- `song_provider_route(None)` crash; `classify_song_failure('limitless creativity')` aur `'error 4290'` quota false-positive.
- ACE contract `fn_index=77` aur 100000-char lyrics accept karta tha.
- `resolve_ace_fn_index` cyclic/huge config par unbounded traversal kar sakta tha.

## Mercury rounds
- Helper: low reasoning, max 65536, ek-ek call.
- Round 1: 23,217 token. Module zyadatar sahi; chook — ACE newline ko control maana, missing state containers ko malformed maana, asal payload keys (`thinking/steps/batch_size/style`) unknown bol diye, `lyrics missing` classifier toota.
- Corrected round: 25,361 token. Upar wali chaar chook asal code/test saboot ke saath theek.
- Kul: 48,578 token.

## Jaanch (offline /tmp overlay, asal pipeline untouched)
- Naya hardening test: **52/52 PASS**.
- Maujooda `test_song_factory_phase5`: **50/50 PASS** (naye ke saath kul 102/102).
- `test_song_factory_bulk2` + batch10 overlay: 26/27 pehle pass; ek error sirf overlay mein `app.js` na hone se tha. `app.js`/deploy/workflow link jodne par posting-locks aur payload test **2/2 PASS**. Is hisaab se sambandhit overlay jaanch pass.
- Network-zero: Mercury call ke alawa koi network nahi; test offline.

## Apply-ready shart
Poori `song_factory.py` replacement + naya `pipeline/tests/test_song_factory_hardening_15dec.py`, phir poori Python/JS suite aur Windows laptop jaanch. Apply lane mein caller shapes dobara verify karna: nightly missing containers banata hai, present malformed containers par CONFLICT/no-mutation hoga.

## Behaviour badlav owner ko batana hai
- Bare string lyrics/arrange, section-only, blank supplied singing, control/NUL, caps ke bahar line/title/version reject honge; partial supplied singing mein `None` auto aur `singing_source='mixed'` hoga.
- Malformed/duplicate/divergent weekly state ya forged record par CONFLICT, state mutation nahi; done/queued/running same sha EXISTS, missing/different sha CONFLICT; blocked/waiting/failed same sha hi retry queued.
- Provider malformed input par crash ke bajaye wait; `limitless`/`4290` quota nahi.
- ACE `fn_index`/unknown key/huge lyrics reject; asal keys thinking/steps/batch_size/style/chorus_repeat validated.
- Cyclic/huge ACE config par fn index `None`, guess nahi.

## NOT VERIFIED
Live ACE/Kaggle/provider quota aur asal error strings, asal gaana/vocal quality, production state ke purane divergent record, Windows laptop aur poori suite apply ke samay jaanch baaki.

## Draft gin-ti
Parent hisaab mein ye **8va unapplied draft** hai (7 ke baad). 10 par ya repeat gap aane par pehle apply lane; abhi limit nahi aayi.

---

```python
# pipeline/song_factory.py
"""
Phase 5 Song Factory — canonical lyric/pronunciation contract, weekly identity,
provider routing, and dispatch failure classification.

Pure / offline module. Standard library only. No network, no secrets, no
repository imports beyond stdlib. Intentionally mirrors the *facts* of the
existing pipeline while fixing the known fallbacks and conflicts.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, date, time, timedelta, timezone

__all__ = [
    "IST",
    "SONG_PROVIDER_ORDER",
    "WORD_PRONUNCIATION",
    "LINE_PRONUNCIATION",
    "canonical_lyrics_record",
    "weekly_song_id",
    "ensure_weekly_song_job",
    "song_provider_route",
    "route_provider",
    "arrange",
    "providers_sharing_quota",
    "classify_song_failure",
    "ace_payload_contract",
    "resolve_ace_fn_index",
]

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc

# ---------------------------------------------------------------------------
# Lyric / pronunciation contract
# ---------------------------------------------------------------------------

# Word-level pronunciation map (keys are the documented Roman spellings).
# Values are Devanagari renderings for Hindi vocalisation.
WORD_PRONUNCIATION = {
    "shok": "शौक",
    "jarurat": "ज़रूरत",
    "lafzon": "लफ़्ज़ों",
    "bayaan": "बयान",
    "mohabbat": "मोहब्बत",
}

# Full-line pronunciation map. The production deployment should populate this
# with the same lines used by reel_factory._PRONUNCIATION. The module cannot
# import that private map (repository import forbidden here), so we keep an
# explicit, local, empty placeholder — callers may override at runtime.
LINE_PRONUNCIATION: dict[str, str] = {
    "abhi shok ke liye likhta hu": "अभी शौक के लिए लिखता हूँ",
    "kabhi jarurat ban jayegi": "कभी ज़रूरत बन जाएगी",
    "aaj lafzon mein bayaan karta hoon": "आज लफ़्ज़ों में बयान करता हूँ",
    "aaj lafzon mein bayaan karta hoon,": "आज लफ़्ज़ों में बयान करता हूँ",
    "kal yehi mohabbat ban jayegi": "कल यही मोहब्बत बन जाएगी",
}

# Splits a line into word-like chunks and everything else, in order. This
# preserves exact display spelling while letting us annotate each Roman word.
_TOKEN_RE = re.compile(
    r"([A-Za-z]+|[\u0900-\u097F]+|[0-9]+|[^A-Za-z0-9\u0900-\u097F]+)"
)

_DEVA_RE = re.compile(r"[\u0900-\u097F]")

# Hard caps (generous but bounded). No silent truncation.
MAX_LINES = 500
MAX_LINE_LEN = 2000
MAX_TOTAL_CHARS = 50000
MAX_TITLE_LEN = 200
MAX_VERSION = 1000
MIN_VERSION = 1
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
# For lyrics we allow newline and tab, but still reject NUL/other controls/DEL.
_LYRICS_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _is_devanagari_word(token: str) -> bool:
    return bool(_DEVA_RE.search(token)) and not re.search(r"[A-Za-z]", token)


def _validate_text_field(value, field_name: str, max_len: int) -> None:
    """Validate a text field: non-empty string, no control chars, length cap."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    if not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    if _CONTROL_RE.search(value):
        raise ValueError(f"{field_name} must not contain control characters")
    if len(value) > max_len:
        raise ValueError(f"{field_name} exceeds maximum length {max_len}")


def _line_pronunciation(line: str) -> tuple[list[str], bool]:
    """Return (singing parts, needs_review) for one display line.

    Parts preserve every token of the original line, in order.
    """
    stripped = line.strip()
    key = stripped.lower()
    if key in LINE_PRONUNCIATION:
        return [LINE_PRONUNCIATION[key]], False

    parts: list[str] = []
    review = False
    for chunk in _TOKEN_RE.findall(line):
        if re.fullmatch(r"[A-Za-z]+", chunk):
            key = chunk.lower()
            mapped = WORD_PRONUNCIATION.get(key)
            if mapped is not None:
                parts.append(mapped)
            else:
                # Unknown Roman word → never silently guess, mark for review.
                parts.append(chunk)
                review = True
        elif _is_devanagari_word(chunk):
            parts.append(chunk)  # Devanagari pronunciation is self-evident.
        else:
            parts.append(chunk)  # digits / punctuation / whitespace
    return parts, review


def canonical_lyrics_record(
    display_lines,
    title: str,
    author: str = "Rishabh",
    singing_lines=None,
    pronunciation_version: int = 1,
) -> dict:
    """Build the canonical lyrics record.

    Contract
    --------
    * `display_lines`: iterable of strings. Each entry is preserved EXACTLY
      (no truncation, no word altering cleanup). Empty/blank-only/non-str
      lines are rejected. Repeated lines are preserved.
    * `singing_lines`: optional list of same length as display_lines. When
      supplied it overrides the auto-generated singing text; length must
      match exactly. ``None`` entries mean auto for that line.
    * Unknown Roman words are flagged ``pronunciation_status == "review"``.
      Known words and Devanagari are flagged ``"ok"``. We never guess.
    * ``display_lyrics_sha256`` / ``singing_lyrics_sha256`` are full sha256
      hex digests of the exact lines joined with newlines.
    * ``status`` is ``"approved-lyrics"`` if no review lines, otherwise
      ``"needs-pronunciation-review"``.
    """
    # Reject bare string to avoid character iteration.
    if isinstance(display_lines, str):
        raise TypeError("display_lines must be an iterable of strings, not a string")
    if isinstance(singing_lines, str):
        raise TypeError("singing_lines must be a list or None, not a string")

    _validate_text_field(title, "title", MAX_TITLE_LEN)
    _validate_text_field(author, "author", MAX_TITLE_LEN)

    if isinstance(pronunciation_version, bool) or not isinstance(
        pronunciation_version, int
    ):
        raise ValueError("pronunciation_version must be an int (not bool)")
    if not (MIN_VERSION <= pronunciation_version <= MAX_VERSION):
        raise ValueError(
            f"pronunciation_version must be between {MIN_VERSION} and {MAX_VERSION}"
        )

    lines = list(display_lines)
    if not lines:
        raise ValueError("display_lines must not be empty")
    if len(lines) > MAX_LINES:
        raise ValueError(f"display_lines exceeds maximum {MAX_LINES} lines")

    total_chars = 0
    for idx, ln in enumerate(lines):
        if not isinstance(ln, str):
            raise ValueError(f"display_lines[{idx}] must be a string")
        if not ln.strip():
            raise ValueError(f"display_lines[{idx}] is empty/blank-only")
        if _CONTROL_RE.search(ln):
            raise ValueError(f"display_lines[{idx}] contains control characters")
        if len(ln) > MAX_LINE_LEN:
            raise ValueError(f"display_lines[{idx}] exceeds {MAX_LINE_LEN} chars")
        total_chars += len(ln)
    if total_chars > MAX_TOTAL_CHARS:
        raise ValueError(f"total display characters exceed {MAX_TOTAL_CHARS}")

    if singing_lines is not None:
        singing_lines = list(singing_lines)
        if len(singing_lines) != len(lines):
            raise ValueError(
                f"singing_lines length {len(singing_lines)} != "
                f"display_lines length {len(lines)}"
            )
        for idx, sl in enumerate(singing_lines):
            if sl is not None:
                if not isinstance(sl, str):
                    raise ValueError(f"singing_lines[{idx}] must be a string or None")
                if not sl.strip():
                    raise ValueError(f"singing_lines[{idx}] is empty/blank-only")
                if _CONTROL_RE.search(sl):
                    raise ValueError(f"singing_lines[{idx}] contains control characters")
                if len(sl) > MAX_LINE_LEN:
                    raise ValueError(f"singing_lines[{idx}] exceeds {MAX_LINE_LEN} chars")
    else:
        singing_lines = [None] * len(lines)

    record_lines: list[dict] = []
    current_section = "verse"
    overall_review = False

    for order, display_line in enumerate(lines):
        stripped = display_line.strip()
        if (
            len(stripped) >= 2
            and stripped.startswith("[")
            and stripped.endswith("]")
        ):
            # Section header, e.g. [Verse] / [Chorus] — no singing content.
            section = re.sub(r"[^A-Za-z0-9]+", "_", stripped[1:-1]).lower()
            current_section = section or "verse"
            record_lines.append(
                {
                    "line_id": f"L{order + 1:03d}",
                    "section_id": current_section,
                    "display_text": display_line,
                    "singing_text": "",
                    "display_order": order,
                    "language": "hi",
                    "pronunciation_status": "ok",
                }
            )
            continue

        parts, line_review = _line_pronunciation(display_line)
        if singing_lines[order] is not None:
            line_review = False
        if line_review:
            overall_review = True
        singing_line = (
            singing_lines[order]
            if singing_lines[order] is not None
            else "".join(parts)
        )
        record_lines.append(
            {
                "line_id": f"L{order + 1:03d}",
                "section_id": current_section,
                "display_text": display_line,
                "singing_text": singing_line,
                "display_order": order,
                "language": "hi",
                "pronunciation_status": "review" if line_review else "ok",
            }
        )

    # Require at least one singable (non-section) line.
    if not any(r["singing_text"] for r in record_lines):
        raise ValueError("lyrics must contain at least one non-section line")

    display_joined = "\n".join(lines)
    singing_joined = "\n".join(r["singing_text"] for r in record_lines)
    display_sha = hashlib.sha256(
        display_joined.encode("utf-8")
    ).hexdigest()
    singing_sha = hashlib.sha256(
        singing_joined.encode("utf-8")
    ).hexdigest()

    # Determine singing_source
    if all(sl is None for sl in singing_lines):
        singing_source = "auto"
    elif all(sl is not None for sl in singing_lines):
        singing_source = "supplied"
    else:
        singing_source = "mixed"

    return {
        "lyrics_id": display_sha,
        "channel": "snap",
        "display_language": "hi-roman",
        "singing_language": "hi",
        "title": title,
        "author": author,
        "pronunciation_version": pronunciation_version,
        "lines": record_lines,
        "line_count": len(record_lines),
        "display_lyrics_sha256": display_sha,
        "singing_lyrics_sha256": singing_sha,
        "singing_source": singing_source,
        "status": (
            "approved-lyrics"
            if not overall_review
            else "needs-pronunciation-review"
        ),
        "created_at": datetime.now(IST).isoformat(),
    }


# ---------------------------------------------------------------------------
# Weekly identity
# ---------------------------------------------------------------------------


def weekly_song_id(moment=None) -> str:
    """Asia/Kolkata ISO week identifier: "snap-song-YYYY-Www".

    Uses fixed +05:30 offset; no tzdata dependency. Naive datetimes are
    treated as UTC to make behaviour deterministic.
    """
    if moment is None:
        dt = datetime.now(IST)
    elif isinstance(moment, datetime):
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        dt = moment.astimezone(IST)
    elif isinstance(moment, date):
        dt = datetime.combine(moment, time.min).replace(tzinfo=IST)
    else:
        raise TypeError("moment must be datetime, date, or None")

    iso_year, iso_week, _ = dt.isocalendar()
    return f"snap-song-{iso_year}-W{iso_week:02d}"


# ---------------------------------------------------------------------------
# Weekly job seeding (idempotent, compatible with nightly shapes)
# ---------------------------------------------------------------------------

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def _validate_lyrics_record(lyrics_record) -> tuple[bool, str]:
    """Validate a lyrics_record dict. Returns (ok, error_message)."""
    if not isinstance(lyrics_record, dict):
        return False, "lyrics_record must be a dict"

    sha = lyrics_record.get("display_lyrics_sha256")
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        return False, "display_lyrics_sha256 must be lowercase 64 hex"

    lines = lyrics_record.get("lines")
    if not isinstance(lines, list) or not lines:
        return False, "lines must be a non-empty list"
    if len(lines) > MAX_LINES:
        return False, f"lines exceed maximum {MAX_LINES}"

    display_texts = []
    has_singable = False
    total_chars = 0
    for i, line in enumerate(lines):
        if not isinstance(line, dict):
            return False, f"lines[{i}] must be a dict"
        dt = line.get("display_text")
        if not isinstance(dt, str) or not dt.strip():
            return False, f"lines[{i}].display_text must be a non-empty string"
        if _CONTROL_RE.search(dt):
            return False, f"lines[{i}].display_text contains control characters"
        if len(dt) > MAX_LINE_LEN:
            return False, f"lines[{i}].display_text exceeds {MAX_LINE_LEN} chars"
        total_chars += len(dt)
        display_texts.append(dt)
        # Non-section line = not starting with '[' and ending with ']'
        stripped = dt.strip()
        if not (len(stripped) >= 2 and stripped.startswith("[") and stripped.endswith("]")):
            has_singable = True
    if not has_singable:
        return False, "lyrics must contain at least one non-section line"
    if total_chars > MAX_TOTAL_CHARS:
        return False, f"total display characters exceed {MAX_TOTAL_CHARS}"

    expected_sha = hashlib.sha256(
        "\n".join(display_texts).encode("utf-8")
    ).hexdigest()
    if sha != expected_sha:
        return False, "display_lyrics_sha256 does not match lines"

    title = lyrics_record.get("title")
    if title is not None:
        if not isinstance(title, str) or not title.strip():
            return False, "title must be a non-empty string if present"
        if _CONTROL_RE.search(title):
            return False, "title contains control characters"
        if len(title) > MAX_TITLE_LEN:
            return False, f"title exceeds {MAX_TITLE_LEN} chars"

    return True, ""


def _normalize_status(status) -> str:
    """Normalize a generation_status string: strip, lower."""
    if not isinstance(status, str):
        return ""
    return status.strip().lower()


def ensure_weekly_song_job(state, lyrics_record=None, moment=None) -> dict:
    """Seed (at most) one weekly song job; posts/generation_jobs LISTS hain.
    Missing lyrics -> WAITING_FOR_LYRICS, state untouched. Same week same
    lyrics -> EXISTS (done/queued/running dobara seed nahi; blocked/waiting
    retry queued). Different lyrics -> CONFLICT, overwrite kabhi nahi.

    Malformed state or record -> CONFLICT, no mutation.
    """
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    week_id = weekly_song_id(moment)

    if lyrics_record is None:
        return {"id": week_id, "seeded": False,
                "status": "WAITING_FOR_LYRICS", "job": None}

    ok, err = _validate_lyrics_record(lyrics_record)
    if not ok:
        return {"id": week_id, "seeded": False, "status": "CONFLICT",
                "wajah": err, "job": None}

    provided_sha = lyrics_record["display_lyrics_sha256"]

    # Validate containers without mutation.
    # Missing keys are allowed (will be created later); only present non-list
    # containers are malformed.
    for key in ("posts", "generation_jobs"):
        if key in state and not isinstance(state[key], list):
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "wajah": f"{key} must be a list", "job": None}

    # Ensure containers exist for later mutation.
    if "posts" not in state:
        state["posts"] = []
    if "generation_jobs" not in state:
        state["generation_jobs"] = []

    # Collect all entries with this week id.
    posts = [item for item in state["posts"] if isinstance(item, dict) and item.get("id") == week_id]
    jobs = [item for item in state["generation_jobs"] if isinstance(item, dict) and item.get("id") == week_id]

    # Divergence: multiple entries in same container.
    if len(posts) > 1 or len(jobs) > 1:
        return {"id": week_id, "seeded": False, "status": "CONFLICT",
                "wajah": "multiple entries for same week found", "job": None}

    # If both containers have an entry, they must agree.
    if posts and jobs:
        post, job = posts[0], jobs[0]
        post_sha = post.get("lyrics_id")
        job_sha = job.get("lyrics_id")
        if post_sha != job_sha:
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "wajah": "posts and generation_jobs disagree on lyrics_id",
                    "job": None}
        post_st = _normalize_status(post.get("generation_status"))
        job_st = _normalize_status(job.get("generation_status"))
        if post_st != job_st:
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "wajah": "posts and generation_jobs disagree on generation_status",
                    "job": None}

    existing = posts[0] if posts else (jobs[0] if jobs else None)

    if existing is not None:
        ex_sha = existing.get("lyrics_id")
        if not isinstance(ex_sha, str) or not _SHA_RE.fullmatch(ex_sha):
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "wajah": "existing entry has invalid lyrics_id", "job": None}
        if ex_sha != provided_sha:
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "wajah": "existing entry has different lyrics_id",
                    "existing_job": existing, "provided_lyrics_id": provided_sha}

        st = _normalize_status(existing.get("generation_status"))

        if st in ("done", "queued", "running"):
            # Same sha, already in terminal/active state → EXISTS, no mutation.
            return {"id": week_id, "seeded": False, "status": "EXISTS",
                    "job": existing}

        if st in ("blocked", "waiting", "failed"):
            # Retry: set both containers to queued, update record fields.
            display = [r.get("display_text", "") for r in lyrics_record.get("lines", [])
                       if isinstance(r, dict) and r.get("display_text")]
            for item in (posts[0] if posts else None, jobs[0] if jobs else None):
                if item is None:
                    continue
                item.update({"lyrics_record": lyrics_record,
                             "lyrics_id": provided_sha, "lines": display,
                             "lyrics": "\n".join(display),
                             "script": "\n".join(display),
                             "status": "MAKING", "generation_status": "queued",
                             "generation_kind": "song_reel", "reel_kind": "song",
                             "platform": item.get("platform", "")})
            # If only one container had an entry, create the counterpart.
            if not posts and jobs:
                job = jobs[0]
                post = dict(job); post["post_id"] = week_id
                state["posts"].insert(0, post)
            elif posts and not jobs:
                post = posts[0]
                job = dict(post); job["post_id"] = week_id
                state["generation_jobs"].insert(0, job)
            return {"id": week_id, "seeded": True, "status": "EXISTS",
                    "job": posts[0] if posts else jobs[0]}

        # Unknown status → CONFLICT.
        return {"id": week_id, "seeded": False, "status": "CONFLICT",
                "wajah": f"unknown generation_status: {st!r}", "job": None}

    # No existing entry → create new.
    display = [r.get("display_text", "") for r in lyrics_record.get("lines", [])
               if isinstance(r, dict) and r.get("display_text")]
    created_at = datetime.now(IST).isoformat()
    post = {"id": week_id, "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"],
            "title": lyrics_record.get("title") or "Gaana — Rishabh ke shabd",
            "script": "\n".join(display), "lines": display,
            "lyrics": "\n".join(display), "lyrics_record": lyrics_record,
            "lyrics_id": provided_sha, "description": "", "caption": "",
            "source": "weekly song factory", "rights": "green",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "song_reel", "reel_kind": "song",
            "requested_at": created_at[:10], "created_at": created_at}
    gen = dict(post); gen["post_id"] = week_id
    state["posts"].insert(0, post)
    state["generation_jobs"].insert(0, gen)
    return {"id": week_id, "seeded": True, "status": "CREATED", "job": post}


# ---------------------------------------------------------------------------
# Provider route (authoritative ordering)
# ---------------------------------------------------------------------------

# Why this order? The manifest quota in channel_manifest.py lists
# ["kaggle", "hf_zerogpu"], but generation_jobs._run_song executes HF routes
# first and Kaggle last — the manifest order is therefore misleading.
#
# HF official and HF fallback spaces share the *same* ZeroGPU quota pool:
# if official hits quota, the fallback spaces will hit the same quota. They
# are distinct providers for routing/fallback order, but grouped for quota
# accounting.
#
# Kaggle's GPU is independent, so it is tried only after HF (official and
# fallback) is exhausted or cannot be reached — and never before, so we
# honour the true execution order.
#
# No paid provider ever participates (Rs.0/free only).
SONG_PROVIDER_ORDER: tuple[str, ...] = (
    "hf_official",
    "hf_fallback_spaces",  # same ZeroGPU pool as hf_official
    "kaggle",              # independent GPU pool
)


def providers_sharing_quota(provider: str) -> set[str]:
    """Providers sharing the same free quota bucket."""
    if provider in ("hf_official", "hf_fallback_spaces"):
        return {"hf_official", "hf_fallback_spaces"}
    return {provider}


def song_provider_route(available: dict, last_error=None) -> dict:
    """Decide which free providers may be attempted.

    ``available`` maps provider -> True/False/None:
      * True  -> verified eligible (strict).
      * False -> quota exhausted / cannot use (skip).
      * None  -> eligibility unverified -> never try.

    Returns a routing dict; when no provider is eligible it also returns a
    final wait state (``WAITING_FOR_FREE_QUOTA`` or ``WAITING_FOR_FREE_GPU``)
    plus a reason (``wajah``).
    """
    if not isinstance(available, dict):
        return {
            "status": "wait",
            "routes": [],
            "eligible": [],
            "unverified": [],
            "quota_skip": [],
            "final_state": "WAITING_FOR_FREE_GPU",
            "reason": "available must be a dict",
        }

    eligible = [
        p
        for p in SONG_PROVIDER_ORDER
        if isinstance(available.get(p), bool) and available[p] is True
    ]
    unverified = [p for p in SONG_PROVIDER_ORDER if available.get(p) is None]
    quota_skip = [
        p for p in SONG_PROVIDER_ORDER if available.get(p) is False
    ]

    if eligible:
        return {
            "status": "proceed",
            "routes": eligible,
            "eligible": eligible,
            "unverified": unverified,
            "quota_skip": quota_skip,
            "final_state": None,
            "reason": "",
        }

    final_state = "WAITING_FOR_FREE_GPU"
    if last_error:
        cls = classify_song_failure(last_error)
        if cls in ("WAITING_FOR_FREE_QUOTA", "WAITING_FOR_FREE_GPU"):
            final_state = cls

    if unverified:
        reason = (
            "No provider has verified eligibility; unverified providers "
            f"are never tried: {', '.join(unverified)}. "
            "Eligibility must be verified before any attempt."
        )
    elif quota_skip:
        reason = (
            "All known providers are currently reported unavailable "
            f"(quota exhausted: {', '.join(quota_skip)}). "
            "Waiting for a free slot."
        )
    else:
        reason = "No provider currently reports a free GPU."

    return {
        "status": "wait",
        "routes": [],
        "eligible": [],
        "unverified": unverified,
        "quota_skip": quota_skip,
        "final_state": final_state,
        "reason": reason,
    }


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------

_QUOTA_RE = re.compile(
    r"\b(?:quota|quota exceeded|insufficient quota|resource exhausted|"
    r"too many requests|rate limit|rate-limit)\b|\b429\b",
    re.IGNORECASE,
)
_GPU_RE = re.compile(
    r"\b(?:gpu|cuda|capacity|zero gpu|zero-gpu|no free|busy|"
    r"out of capacity|backlog|queued)\b",
    re.IGNORECASE,
)
_LYRICS_RE = re.compile(r"\b(?:lyrics?|sing(?:ing)?|pronunciation)\b", re.IGNORECASE)
_ELIG_RE = re.compile(
    r"\b(?:eligib|unverified|unknown provider|provider unknown)\b",
    re.IGNORECASE,
)

_WAIT_STATES = {
    "WAITING_FOR_LYRICS",
    "WAITING_FOR_FREE_QUOTA",
    "WAITING_FOR_FREE_GPU",
    "PROVIDER_ELIGIBILITY_UNVERIFIED",
}


def classify_song_failure(error_text="", status="") -> str:
    """Map a failure to a canonical wait/block state.

    Quota errors always classify as ``WAITING_FOR_FREE_QUOTA`` so callers do
    NOT fall back to another provider sharing the same quota bucket.
    """
    if isinstance(status, str) and status in _WAIT_STATES:
        return status
    # Non-string inputs are treated as empty (no crash, no repr leak).
    err = error_text if isinstance(error_text, str) else ""
    st = status if isinstance(status, str) else ""
    combined = f"{err} {st}"
    if _QUOTA_RE.search(combined):
        return "WAITING_FOR_FREE_QUOTA"
    if _GPU_RE.search(combined):
        return "WAITING_FOR_FREE_GPU"
    if _LYRICS_RE.search(combined):
        return "WAITING_FOR_LYRICS"
    if _ELIG_RE.search(combined):
        return "PROVIDER_ELIGIBILITY_UNVERIFIED"
    return "blocked"


# ---------------------------------------------------------------------------
# ACE payload contract
# ---------------------------------------------------------------------------

ACE_MODEL = "acestep-v15-turbo"

_ACE_ALLOWED_KEYS = {
    "instrumental", "vocal_language", "model", "bpm",
    "duration", "lyrics", "chorus_repeat",
    "thinking", "steps", "batch_size", "style",
}
_ACE_MAX_LYRICS_LEN = 50000
_ACE_MAX_STYLE_LEN = 2000


def ace_payload_contract(payload) -> list[str]:
    """Validate an ACE payload dict. Returns list of problems (empty == OK)."""
    problems: list[str] = []
    if not isinstance(payload, dict):
        return ["payload must be a dict"]

    # Instrumental must be first problem when missing/true.
    if payload.get("instrumental") is not False:
        problems.append("instrumental must be explicitly False")

    # Reject unknown keys (especially fn_index).
    extra = set(payload) - _ACE_ALLOWED_KEYS
    if extra:
        problems.append(f"unknown keys not allowed: {', '.join(sorted(extra))}")

    if payload.get("vocal_language") != "hi":
        problems.append("vocal_language must be 'hi'")

    model = payload.get("model")
    if model != ACE_MODEL:
        problems.append(f"model must be {ACE_MODEL!r} (got {model!r})")

    bpm = payload.get("bpm")
    if isinstance(bpm, bool) or not isinstance(bpm, int):
        problems.append("bpm must be an int (reject bool)")
    elif not (40 <= bpm <= 240):
        problems.append("bpm must be within 40..240 (default 84)")

    duration = payload.get("duration")
    if isinstance(duration, bool) or not isinstance(duration, int):
        problems.append("duration must be an int (reject bool)")
    elif not (10 <= duration <= 600):
        problems.append("duration must be within 10..600 seconds (default 60)")

    # Optional keys validation.
    if "thinking" in payload and not isinstance(payload["thinking"], bool):
        problems.append("thinking must be a bool if present")
    if "steps" in payload:
        steps = payload["steps"]
        if isinstance(steps, bool) or not isinstance(steps, int):
            problems.append("steps must be an int if present")
        elif not (1 <= steps <= 64):
            problems.append("steps must be within 1..64 if present")
    if "batch_size" in payload:
        bs = payload["batch_size"]
        if isinstance(bs, bool) or not isinstance(bs, int):
            problems.append("batch_size must be an int if present")
        elif not (1 <= bs <= 16):
            problems.append("batch_size must be within 1..16 if present")
    if "style" in payload:
        style = payload["style"]
        if not isinstance(style, str) or not style.strip():
            problems.append("style must be a non-empty string if present")
        else:
            if len(style) > _ACE_MAX_STYLE_LEN:
                problems.append(f"style exceeds maximum length {_ACE_MAX_STYLE_LEN}")
            if _CONTROL_RE.search(style):
                problems.append("style must not contain control characters")
    if "chorus_repeat" in payload and not isinstance(payload["chorus_repeat"], bool):
        problems.append("chorus_repeat must be a bool if present")

    lyrics = payload.get("lyrics")
    if not isinstance(lyrics, str) or not lyrics.strip():
        problems.append("lyrics must be a non-empty string with section tags")
    else:
        if len(lyrics) > _ACE_MAX_LYRICS_LEN:
            problems.append(f"lyrics exceeds maximum length {_ACE_MAX_LYRICS_LEN}")
        if _LYRICS_CONTROL_RE.search(lyrics):
            problems.append("lyrics must not contain control characters (NUL, DEL, etc.)")
        if "[Verse]" not in lyrics and "[Chorus]" not in lyrics:
            problems.append("lyrics must contain section tags like [Verse]/[Chorus]")
        if payload.get("chorus_repeat") is not True:
            sections: dict[str, list[str]] = {}
            current = None
            for raw in lyrics.splitlines():
                s = raw.strip()
                msec = re.match(r"\[([^\]]+)\]$", s)
                if msec:
                    current = msec.group(1).lower()
                    sections.setdefault(current, [])
                    continue
                if current is not None:
                    sections[current].append(s)
            verse_text = "\n".join(sections.get("verse", []))
            chorus_text = "\n".join(sections.get("chorus", []))
            if verse_text and verse_text == chorus_text:
                problems.append(
                    "arrangement duplicates Verse and Chorus without "
                    "chorus_repeat=True"
                )
    return problems


# ---------------------------------------------------------------------------
# ACE fn index resolution (pure; no hardcoded fallback)
# ---------------------------------------------------------------------------

_MAX_DEPTH = 100
_MAX_NODES = 10000


def resolve_ace_fn_index(config_dict):
    """Return the index of ``generation_wrapper`` inside config_dict.

    No hardcoded 77 fallback. Returns ``None`` when not found — caller must
    WAIT/BLOCK rather than guess. Handles cyclic structures and huge configs
    via visited set, depth limit, and node count limit.
    """
    if not isinstance(config_dict, dict):
        return None

    # Preferred path: dependencies list with api_name.
    deps = config_dict.get("dependencies")
    if isinstance(deps, list):
        for i, dep in enumerate(deps):
            if isinstance(dep, dict) and dep.get("api_name") == "generation_wrapper":
                return i
        return None

    # Fallback DFS with guards.
    visited = set()
    stack = [(config_dict, 0)]
    nodes = 0
    while stack:
        obj, depth = stack.pop()
        if depth > _MAX_DEPTH:
            continue
        nodes += 1
        if nodes > _MAX_NODES:
            return None
        # Use id() to avoid treating equal-value objects as same (cycles).
        obj_id = id(obj)
        if obj_id in visited:
            continue
        visited.add(obj_id)

        if isinstance(obj, dict):
            if "generation_wrapper" in obj:
                v = obj["generation_wrapper"]
                if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                    return v
            # Push children with depth+1
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
        elif isinstance(obj, list):
            if "generation_wrapper" in obj:
                return obj.index("generation_wrapper")
            for v in obj:
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
    return None


route_provider = song_provider_route


def arrange(lines, chorus_repeat=False):
    """Structured ACE lyrics; Verse+Chorus duplicate sirf explicit repeat par."""
    if isinstance(lines, str):
        raise TypeError("lines must be an iterable of strings, not a string")
    if lines is None:
        lines = []
    clean = []
    for x in lines:
        if not isinstance(x, str):
            raise TypeError(f"each line must be a string, got {type(x).__name__}")
        s = x.strip()
        if s:
            clean.append(s)
    if not clean:
        raise ValueError("lines khaali hain")
    text = "[Verse]\n" + "\n".join(clean)
    if chorus_repeat is True:
        text += "\n[Chorus]\n" + "\n".join(clean)
    return text
```

```python
# pipeline/tests/test_song_factory_hardening_15dec.py
import sys
import os
import unittest
import hashlib
from datetime import datetime, timezone, timedelta

# Ensure module is importable from repo layout.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import song_factory as sf

IST = timezone(timedelta(hours=5, minutes=30))


class TestCanonicalLyricsRecord(unittest.TestCase):
    def test_string_input_rejected(self):
        with self.assertRaises(TypeError):
            sf.canonical_lyrics_record('shok', 'T')

    def test_section_only_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['[Verse]'], 'T')

    def test_singing_blank_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', singing_lines=[''])

    def test_singing_none_mixed(self):
        rec = sf.canonical_lyrics_record(['abhi shok ke liye likhta hu', 'kabhi jarurat ban jayegi'], 'T',
                                         singing_lines=[None, 'custom'])
        self.assertEqual(rec['singing_source'], 'mixed')
        self.assertEqual(rec['lines'][1]['singing_text'], 'custom')

    def test_pronunciation_version_range(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=-1)
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=0)
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=1001)
        # valid
        sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=1)

    def test_title_nul_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T\x00itle')

    def test_long_line_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['x' * 2001], 'T')

    def test_total_cap_rejected(self):
        # 26 lines of 2000 chars = 52000 > 50000
        lines = ['x' * 2000] * 26
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(lines, 'T')

    def test_valid_record_sha_and_status(self):
        lines = ['abhi shok ke liye likhta hu', '[Chorus]', 'kabhi jarurat ban jayegi']
        rec = sf.canonical_lyrics_record(lines, 'Title', author='Author')
        self.assertEqual(rec['status'], 'approved-lyrics')
        expected_sha = hashlib.sha256('\n'.join(lines).encode()).hexdigest()
        self.assertEqual(rec['display_lyrics_sha256'], expected_sha)
        self.assertEqual(rec['line_count'], 3)


class TestArrange(unittest.TestCase):
    def test_string_input_rejected(self):
        with self.assertRaises(TypeError):
            sf.arrange('shok jarurat')

    def test_object_in_list_rejected(self):
        with self.assertRaises(TypeError):
            sf.arrange([object()])

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            sf.arrange([])

    def test_valid(self):
        out = sf.arrange(['a', 'b'])
        self.assertEqual(out, '[Verse]\na\nb')


class TestEnsureWeeklySongJob(unittest.TestCase):
    def setUp(self):
        self.week_id = sf.weekly_song_id()
        self.valid_record = sf.canonical_lyrics_record(['line one', 'line two'], 'Title')

    def test_missing_lyrics(self):
        state = {'posts': [], 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state)
        self.assertEqual(res['status'], 'WAITING_FOR_LYRICS')
        self.assertEqual(state['posts'], [])
        self.assertEqual(state['generation_jobs'], [])

    def test_missing_containers_created(self):
        state = {}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CREATED')
        self.assertIn('posts', state)
        self.assertIn('generation_jobs', state)
        self.assertEqual(len(state['posts']), 1)
        self.assertEqual(len(state['generation_jobs']), 1)

    def test_malformed_state_posts_not_list(self):
        state = {'posts': 'important', 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(state['posts'], 'important')  # unchanged

    def test_malformed_record_invalid_sha(self):
        state = {'posts': [], 'generation_jobs': []}
        bad = dict(self.valid_record)
        bad['display_lyrics_sha256'] = 'deadbeef'
        res = sf.ensure_weekly_song_job(state, bad)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(state['posts'], [])

    def test_malformed_record_lines_not_list(self):
        state = {'posts': [], 'generation_jobs': []}
        bad = dict(self.valid_record)
        bad['lines'] = 'shok'
        res = sf.ensure_weekly_song_job(state, bad)
        self.assertEqual(res['status'], 'CONFLICT')

    def test_existing_done_missing_lyrics_id(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'done'}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')
        # no mutation
        self.assertEqual(state['posts'][0]['generation_status'], 'done')

    def test_existing_done_uppercase_same_sha(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'DONE',
                            'lyrics_id': self.valid_record['display_lyrics_sha256']}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['posts'][0]['generation_status'], 'DONE')  # unchanged

    def test_duplicate_entries_divergent(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'queued',
                            'lyrics_id': 'a' * 64},
                           {'id': self.week_id, 'generation_status': 'done',
                            'lyrics_id': 'b' * 64}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(len(state['posts']), 2)

    def test_post_done_gen_blocked_diff_sha(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'done',
                            'lyrics_id': 'a' * 64}],
                 'generation_jobs': [{'id': self.week_id, 'generation_status': 'blocked',
                                      'lyrics_id': 'b' * 64}]}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')

    def test_blocked_retry(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'blocked',
                            'lyrics_id': self.valid_record['display_lyrics_sha256']}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['posts'][0]['generation_status'], 'queued')
        # counterpart created
        self.assertEqual(len(state['generation_jobs']), 1)
        self.assertEqual(state['generation_jobs'][0]['generation_status'], 'queued')

    def test_only_one_container_entry(self):
        state = {'posts': [],
                 'generation_jobs': [{'id': self.week_id, 'generation_status': 'waiting',
                                      'lyrics_id': self.valid_record['display_lyrics_sha256']}]}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['generation_jobs'][0]['generation_status'], 'queued')
        self.assertEqual(len(state['posts']), 1)

    def test_unknown_status(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'weird',
                            'lyrics_id': self.valid_record['display_lyrics_sha256']}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')

    def test_create_new(self):
        state = {'posts': [], 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CREATED')
        self.assertEqual(len(state['posts']), 1)
        self.assertEqual(len(state['generation_jobs']), 1)


class TestSongProviderRoute(unittest.TestCase):
    def test_none_available(self):
        res = sf.song_provider_route(None)
        self.assertEqual(res['status'], 'wait')
        self.assertEqual(res['routes'], [])
        self.assertEqual(res['final_state'], 'WAITING_FOR_FREE_GPU')

    def test_malformed_available_non_dict(self):
        res = sf.song_provider_route('bad')
        self.assertEqual(res['status'], 'wait')

    def test_unknown_provider_truthy(self):
        res = sf.song_provider_route({'hf_official': 'yes'})
        self.assertEqual(res['status'], 'wait')
        self.assertEqual(res['routes'], [])

    def test_strict_true(self):
        res = sf.song_provider_route({'hf_official': True})
        self.assertEqual(res['status'], 'proceed')
        self.assertEqual(res['routes'], ['hf_official'])


class TestClassifySongFailure(unittest.TestCase):
    def test_limitless_creativity_not_quota(self):
        self.assertEqual(sf.classify_song_failure('limitless creativity'), 'blocked')

    def test_error_4290_not_quota(self):
        self.assertEqual(sf.classify_song_failure('error 4290'), 'blocked')

    def test_429_quota(self):
        self.assertEqual(sf.classify_song_failure('HTTP 429'), 'WAITING_FOR_FREE_QUOTA')

    def test_rate_limit(self):
        self.assertEqual(sf.classify_song_failure('rate limit exceeded'), 'WAITING_FOR_FREE_QUOTA')

    def test_gpu(self):
        self.assertEqual(sf.classify_song_failure('CUDA out of memory'), 'WAITING_FOR_FREE_GPU')

    def test_lyrics_missing(self):
        self.assertEqual(sf.classify_song_failure('lyrics missing'), 'WAITING_FOR_LYRICS')

    def test_lyrics_plural(self):
        self.assertEqual(sf.classify_song_failure('no lyrics provided'), 'WAITING_FOR_LYRICS')

    def test_non_string_inputs(self):
        self.assertEqual(sf.classify_song_failure(None, 123), 'blocked')
        self.assertEqual(sf.classify_song_failure(42, None), 'blocked')


class TestAcePayloadContract(unittest.TestCase):
    def valid_payload(self):
        return {
            'instrumental': False,
            'vocal_language': 'hi',
            'model': sf.ACE_MODEL,
            'bpm': 84,
            'duration': 60,
            'lyrics': '[Verse]\nline one\nline two',
            'chorus_repeat': False,
        }

    def test_fn_index_rejected(self):
        payload = self.valid_payload()
        payload['fn_index'] = 77
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('fn_index' in p for p in problems))

    def test_unknown_key_rejected(self):
        payload = self.valid_payload()
        payload['evil'] = True
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('unknown keys' in p for p in problems))

    def test_long_lyrics_rejected(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\n' + 'x' * 50001
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('exceeds maximum length' in p for p in problems))

    def test_control_chars_rejected(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\nline\x00'
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('control characters' in p for p in problems))

    def test_newline_lyrics_allowed(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\nline one\nline two\nline three'
        self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_tab_lyrics_allowed(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\nline\tone'
        self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_real_payload_keys_pass(self):
        payload = {
            'instrumental': False,
            'vocal_language': 'hi',
            'model': sf.ACE_MODEL,
            'bpm': 84,
            'duration': 60,
            'lyrics': '[Verse]\nline one\nline two',
            'chorus_repeat': False,
            'thinking': True,
            'steps': 30,
            'batch_size': 4,
            'style': 'cinematic',
        }
        self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_invalid_optional_keys(self):
        payload = self.valid_payload()
        payload['thinking'] = 'yes'
        payload['steps'] = 0
        payload['batch_size'] = 100
        payload['style'] = ''
        payload['chorus_repeat'] = 'no'
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('thinking' in p for p in problems))
        self.assertTrue(any('steps' in p for p in problems))
        self.assertTrue(any('batch_size' in p for p in problems))
        self.assertTrue(any('style' in p for p in problems))
        self.assertTrue(any('chorus_repeat' in p for p in problems))

    def test_valid_payload(self):
        self.assertEqual(sf.ace_payload_contract(self.valid_payload()), [])


class TestResolveAceFnIndex(unittest.TestCase):
    def test_cyclic_dict(self):
        cfg = {'a': {}}
        cfg['a']['self'] = cfg
        self.assertIsNone(sf.resolve_ace_fn_index(cfg))

    def test_huge_config(self):
        # Build a deep chain exceeding depth limit
        cfg = {}
        cur = cfg
        for _ in range(200):
            cur['next'] = {}
            cur = cur['next']
        self.assertIsNone(sf.resolve_ace_fn_index(cfg))

    def test_dependencies_api_name(self):
        cfg = {'dependencies': [{'api_name': 'other'}, {'api_name': 'generation_wrapper'}]}
        self.assertEqual(sf.resolve_ace_fn_index(cfg), 1)

    def test_direct_int(self):
        cfg = {'generation_wrapper': 5}
        self.assertEqual(sf.resolve_ace_fn_index(cfg), 5)

    def test_bool_rejected(self):
        cfg = {'generation_wrapper': True}
        self.assertIsNone(sf.resolve_ace_fn_index(cfg))


if __name__ == '__main__':
    unittest.main()
```

**Behavior changes (vs. previous draft):**

1. **Lyrics control characters**: New regex `_LYRICS_CONTROL_RE` allows newline (`\n`) and tab (`\t`) inside ACE lyrics while still rejecting NUL, other C0 controls, and DEL. Other text fields (title, author, display_lines, style) still use strict `_CONTROL_RE` (reject all controls including newline/tab).
2. **ensure_weekly_song_job**: Missing `posts`/`generation_jobs` keys in `state` are now allowed and will be created as empty lists before seeding. Only *present* non-list containers are treated as malformed (CONFLICT, no mutation).
3. **ACE payload contract**:
   - Added allowed keys: `thinking`, `steps`, `batch_size`, `style`.
   - Validation added: `thinking` must be bool if present; `steps` int 1–64; `batch_size` int 1–16; `style` non-empty string ≤2000 chars with no control chars; `chorus_repeat` bool if present.
   - Instrumental problem is now appended **first** (before unknown-key check) to satisfy ordering requirement.
   - Lyrics control check now uses `_LYRICS_CONTROL_RE` (newline/tab allowed).
4. **classify_song_failure**: Lyrics regex changed to `r"\b(?:lyrics?|sing(?:ing)?|pronunciation)\b"` so `"lyrics missing"` now correctly maps to `WAITING_FOR_LYRICS`. The `limitless creativity` and `4290` false-positive fixes are preserved (quota regex unchanged).

**NOT VERIFIED** (draft only, not applied/live):
- No network, secrets, posting, or repository mutation performed.
- Full integration with real `reel_factory.ace_payload` not exercised in this offline test harness.
- The exact shape of real payloads beyond the listed keys is assumed; any additional unexpected keys would still be rejected as unknown.
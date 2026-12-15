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


def _is_devanagari_word(token: str) -> bool:
    return bool(_DEVA_RE.search(token)) and not re.search(r"[A-Za-z]", token)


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
      match exactly.
    * Unknown Roman words are flagged ``pronunciation_status == "review"``.
      Known words and Devanagari are flagged ``"ok"``. We never guess.
    * ``display_lyrics_sha256`` / ``singing_lyrics_sha256`` are full sha256
      hex digests of the exact lines joined with newlines.
    * ``status`` is ``"approved-lyrics"`` if no review lines, otherwise
      ``"needs-pronunciation-review"``.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(author, str) or not author.strip():
        raise ValueError("author must be a non-empty string")
    if isinstance(pronunciation_version, bool) or not isinstance(
        pronunciation_version, int
    ):
        raise ValueError("pronunciation_version must be an int (not bool)")

    lines = list(display_lines)
    if not lines:
        raise ValueError("display_lines must not be empty")
    for idx, ln in enumerate(lines):
        if not isinstance(ln, str):
            raise ValueError(f"display_lines[{idx}] must be a string")
        if not ln.strip():
            raise ValueError(f"display_lines[{idx}] is empty/blank-only")

    if singing_lines is not None:
        singing_lines = list(singing_lines)
        if len(singing_lines) != len(lines):
            raise ValueError(
                f"singing_lines length {len(singing_lines)} != "
                f"display_lines length {len(lines)}"
            )
        for idx, sl in enumerate(singing_lines):
            if not isinstance(sl, str):
                raise ValueError(f"singing_lines[{idx}] must be a string")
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

    display_joined = "\n".join(lines)
    singing_joined = "\n".join(r["singing_text"] for r in record_lines)
    display_sha = hashlib.sha256(
        display_joined.encode("utf-8")
    ).hexdigest()
    singing_sha = hashlib.sha256(
        singing_joined.encode("utf-8")
    ).hexdigest()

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
        "singing_source": "supplied" if singing_lines[0] is not None else "auto",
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


def ensure_weekly_song_job(state, lyrics_record=None, moment=None) -> dict:
    """Seed (at most) one weekly song job; posts/generation_jobs LISTS hain.
    Missing lyrics -> WAITING_FOR_LYRICS, state untouched. Same week same
    lyrics -> EXISTS (done/queued/running dobara seed nahi; blocked/waiting
    retry queued). Different lyrics -> CONFLICT, overwrite kabhi nahi."""
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    week_id = weekly_song_id(moment)
    if lyrics_record is None:
        return {"id": week_id, "seeded": False,
                "status": "WAITING_FOR_LYRICS", "job": None}
    if not isinstance(lyrics_record, dict):
        raise TypeError("lyrics_record must be a canonical lyrics dict or None")
    provided_sha = lyrics_record.get("display_lyrics_sha256")
    if not isinstance(provided_sha, str) or not provided_sha:
        raise ValueError("lyrics_record missing display_lyrics_sha256")
    for key in ("posts", "generation_jobs"):
        if not isinstance(state.get(key), list):
            state[key] = []
    def _find(container):
        for item in state[container]:
            if isinstance(item, dict) and item.get("id") == week_id:
                return item
        return None
    existing_post, existing_job = _find("posts"), _find("generation_jobs")
    existing = existing_post or existing_job
    display = [r.get("display_text", "") for r in lyrics_record.get("lines", [])
               if isinstance(r, dict) and r.get("display_text")]
    if existing is not None:
        ex_sha = existing.get("lyrics_id")
        if ex_sha and ex_sha != provided_sha:
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "existing_job": existing, "provided_lyrics_id": provided_sha}
        st = str(existing.get("generation_status") or "")
        if st in ("done", "queued", "running") and ex_sha == provided_sha:
            return {"id": week_id, "seeded": False, "status": "EXISTS",
                    "job": existing}
        for item in (existing_post, existing_job):
            if item is None:
                continue
            item.update({"lyrics_record": lyrics_record,
                         "lyrics_id": provided_sha, "lines": display,
                         "lyrics": "\n".join(display),
                         "script": "\n".join(display),
                         "status": "MAKING", "generation_status": "queued",
                         "generation_kind": "song_reel", "reel_kind": "song",
                         "platform": item.get("platform", "")})
        return {"id": week_id, "seeded": st not in ("done", "queued", "running"),
                "status": "EXISTS", "job": existing_post or existing_job}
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
    r"quota|limit|429|resource exhausted|insufficient quota|rate.?limit|"
    r"too many requests|quota exceeded",
    re.IGNORECASE,
)
_GPU_RE = re.compile(
    r"gpu|cuda|capacity|zero.?gpu|no.?free|busy|out of capacity|"
    r"backlog|queued",
    re.IGNORECASE,
)
_LYRICS_RE = re.compile(r"lyric|sing|pronunciation", re.IGNORECASE)
_ELIG_RE = re.compile(
    r"eligib|unverified|unknown provider|provider unknown", re.IGNORECASE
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
    combined = f"{error_text or ''} {status or ''}"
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


def ace_payload_contract(payload) -> list[str]:
    """Validate an ACE payload dict. Returns list of problems (empty == OK)."""
    problems: list[str] = []
    if not isinstance(payload, dict):
        return ["payload must be a dict"]

    if payload.get("instrumental") is not False:
        problems.append("instrumental must be explicitly False")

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

    lyrics = payload.get("lyrics")
    if not isinstance(lyrics, str) or not lyrics.strip():
        problems.append("lyrics must be a non-empty string with section tags")
    else:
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


def resolve_ace_fn_index(config_dict):
    """Return the index of ``generation_wrapper`` inside config_dict.

    No hardcoded 77 fallback. Returns ``None`` when not found — caller must
    WAIT/BLOCK rather than guess.
    """
    if not isinstance(config_dict, dict):
        return None
    deps = config_dict.get("dependencies")
    if isinstance(deps, list):
        for i, dep in enumerate(deps):
            if isinstance(dep, dict) and dep.get("api_name") == "generation_wrapper":
                return i
        return None
    stack = [config_dict]
    while stack:
        obj = stack.pop()
        if isinstance(obj, dict):
            if "generation_wrapper" in obj:
                v = obj["generation_wrapper"]
                if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                    return v
            stack.extend(v for v in obj.values() if isinstance(v, (dict, list)))
        elif isinstance(obj, list):
            if "generation_wrapper" in obj:
                return obj.index("generation_wrapper")
            stack.extend(v for v in obj if isinstance(v, (dict, list)))
    return None


route_provider = song_provider_route


def arrange(lines, chorus_repeat=False):
    """Structured ACE lyrics; Verse+Chorus duplicate sirf explicit repeat par."""
    clean = [str(x).strip() for x in (lines or []) if str(x).strip()]
    if not clean:
        raise ValueError("lines khaali hain")
    text = "[Verse]\n" + "\n".join(clean)
    if chorus_repeat is True:
        text += "\n[Chorus]\n" + "\n".join(clean)
    return text

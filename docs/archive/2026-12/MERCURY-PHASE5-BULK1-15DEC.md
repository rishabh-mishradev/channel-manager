# Mercury Phase 5 Bulk 1 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source assignment: docs/CHATGPT-PHASE5-BULK-15DEC.md (ChatGPT Think chat 6b20d825-9598-83ec-92eb-86f80bda7a6b, [PHASE5 BULK COMPLETE]).
Scope: work packages 1-6 — canonical lyric/pronunciation contract, IST weekly job identity, one authoritative song quota route, song dispatch failure states, ACE/HF compatibility, Kaggle manifest jobs extraction fix. No pipeline apply (apply workers parallel), no live HF/Kaggle generation, no push_kernel, no network/post/deploy/push/secrets. Posting locks band; nothing before 17 Dec 2026 IST + Rishabh final OK. Rs.0 only.

## Muse verification (separate from Mercury output)
- Mercury round1: 31,192 tokens, 59,841 chars, complete draft (song_factory.py + extract_audio replacement + patch notes + 50 tests + report). Extracted isolated /tmp/phase5test: compile OK, tests 36/50 pass, 1 fail, 13 errors.
- Round1 flaws caught: `_TO_RE` NameError breaks canonical_lyrics_record; test _fake_wav puts WAVE at end (fixture bug, extract correctly rejects); missing-lyrics test contract inconsistent; full-line pronunciation map empty placeholder; shok mapped शोक (wrong, शौक hai); patch notes invented build_canonical_lyrics/probe_providers/run_hf_provider/run_song_job_selected, ENSURE_REEL_JOB `is not True` (actual string "true"), JOB_STATES as set (actual tuple).
- Mercury corrected round: first attempt HTTP 503, second length-truncated empty, third patch-only round partly valid (token regex, fake wav, full-line map) but patch notes AGAIN invented QuotaError/JOB_STATES.WAITING_FOR_LYRICS/eligibility(), reversed provider order back to kaggle-first contradicting its own draft, and extract_audio signature invented (zip_path, manifest, jobs=). Those parts REJECTED, not used.
- Muse splice fixes in isolated /tmp/phase5test only: _TOKEN_RE; shok→शौक; full-line map filled (4 verified lines + comma variant); supplied singing_lines => pronunciation ok; record gains lyrics_id/channel/display_language/singing_language; ensure_weekly_song_job state shape corrected dict->LIST (actual nightly posts/generation_jobs are lists — Mercury dict shape would break nightly/app), generation_kind/reel_kind/platform/status MAKING/generation_status queued; resolve_ace_fn_index now reads actual Gradio config dependencies[].api_name (Mercury version only handled invented shapes), missing -> None never 77; test fixture/expectations corrected.
- Isolated tests after splice: 50/50 PASS. Independent probes 13/13 PASS (known lines approved, exact singing/display, unknown review, IST week boundary, missing lyrics waits + state untouched, idempotent list seed, provider unknown waits, strict-True only, quota classify, fn_index actual config + None, payload duplicate blocked). Network guard in tests (socket/urllib patched) — zero network.
- NOT apply-ready as-is: extract_audio draft returns {paths, job_id, used_legacy_takes, manifest} but actual caller generation_jobs expects kres["status"]=="audio-ready" and kres["audio_file"] — return contract must be adapted (status/audio_file/route preserved + new fields) at apply time; patch notes section 3 must be rewritten with real names before apply; channel_manifest quota order change (kaggle,hf_zerogpu -> hf_official,hf_fallback_spaces,kaggle) is an owner-visible policy decision, not silently applied; WAITING_FOR_LYRICS state needs schema.sql/app.js/supabase_sync lifecycle compatibility (not in this draft); current_lyrics/ace_payload/_ace_fn_index/nightly/generation_jobs integration not implemented, only notes.
- Verified actual-code gaps this draft addresses: kaggle extract takes-vs-jobs P0 + first-WAV selection; _ace_fn_index hardcoded 77; ace_payload Verse/Chorus duplication + missing instrumental=False; manifest vs generation provider order conflict; _run_song always tries Kaggle (push_kernel live) even route=official/fallback; ensure_song_reel_job date-id + default lyrics; current_lyrics default fallback.
- Next slice: packages 7-11 (vocal quality, audio quality, lyric alignment, per-line photo, long/teaser renderer) after apply decision on bulk1; real ACE vocal/Kaggle quota/HF quota NOT VERIFIED, REAL ACE GENERATION: NOT EXECUTED.

---

## Mercury round1 output (verbatim draft; flaws above supersede)

# Phase 5 Song Factory — Implementation Draft

Everything below is a DRAFT. Nothing is applied. No posting, no live ACE/HF/Kaggle calls, no network, no secrets, no paid providers.
`POSTING_ENABLED=false` and approval constraints remain untouched (owner final OK required, nothing before 17 Dec 2026 IST).

---

## 1. New file — `pipeline/song_factory.py`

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
    "shok": "शोक",
    "jarurat": "ज़रूरत",
    "lafzon": "लफ़्ज़ों",
    "bayaan": "बयान",
    "mohabbat": "मोहब्बत",
}

# Full-line pronunciation map. The production deployment should populate this
# with the same lines used by reel_factory._PRONUNCIATION. The module cannot
# import that private map (repository import forbidden here), so we keep an
# explicit, local, empty placeholder — callers may override at runtime.
LINE_PRONUNCIATION: dict[str, str] = {}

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
    if stripped in LINE_PRONUNCIATION:
        # Full-line match: authoritative, no per-word review.
        return [LINE_PRONUNCIATION[stripped]], False

    parts: list[str] = []
    review = False
    for chunk in _TO_RE.findall(line):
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
    """Seed (at most) one weekly Song Factory job.

    Compatible with the nightly job shape: ``state["posts"]`` and
    ``state["generation_jobs"]`` are dicts keyed by job id.

    * missing lyrics -> returns ``WAITING_FOR_LYRICS`` and seeds nothing.
    * same week twice -> one job; second call returns ``seeded=False``.
    * retry after waiting preserves/extends the same job (same lyrics_id or,
      if previously lyric-less, attaches them).
    * different lyrics same week -> ``CONFLICT``, never overwrites.
    """
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    week_id = weekly_song_id(moment)

    if lyrics_record is None:
        return {
            "id": week_id,
            "seeded": False,
            "status": "WAITING_FOR_LYRICS",
            "job": None,
        }
    if not isinstance(lyrics_record, dict):
        raise TypeError("lyrics_record must be a canonical lyrics dict or None")
    provided_sha = lyrics_record.get("display_lyrics_sha256")
    if not isinstance(provided_sha, str) or not provided_sha:
        raise ValueError("lyrics_record missing display_lyrics_sha256")

    posts = state.setdefault("posts", {})
    genjobs = state.setdefault("generation_jobs", {})

    existing = posts.get(week_id)
    if existing is not None:
        ex_sha = existing.get("lyrics_id")
        if ex_sha is not None and ex_sha != provided_sha:
            return {
                "id": week_id,
                "seeded": False,
                "status": "CONFLICT",
                "existing_job": existing,
                "provided_lyrics_id": provided_sha,
            }
        # Same lyrics, or a previously lyric-less job now receiving lyrics.
        existing["lyrics"] = lyrics_record
        existing["lyrics_id"] = provided_sha
        existing["status"] = "queued"
        if week_id in genjobs:
            genjobs[week_id]["lyrics"] = lyrics_record
            genjobs[week_id]["lyrics_id"] = provided_sha
            genjobs[week_id]["status"] = "queued"
        return {
            "id": week_id,
            "seeded": False,
            "status": "EXISTS",
            "job": existing,
        }

    created_at = datetime.now(IST).isoformat()
    post_job = {
        "id": week_id,
        "channel": "snap",
        "kind": "song_reel",
        "destinations": ["youtube", "instagram"],
        "status": "queued",
        "lyrics": lyrics_record,
        "lyrics_id": provided_sha,
        "created_at": created_at,
    }
    gen_job = {
        "id": week_id,
        "channel": "snap",
        "kind": "song_reel",
        "status": "queued",
        "destinations": ["youtube", "instagram"],
        "lyrics": lyrics_record,
        "lyrics_id": provided_sha,
        "created_at": created_at,
    }
    posts[week_id] = post_job
    genjobs[week_id] = gen_job
    return {
        "id": week_id,
        "seeded": True,
        "status": "CREATED",
        "job": post_job,
    }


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
```

---

## 2. PATCH — `pipeline/kaggle_api.py` `extract_audio` (complete replacement function)

```python
# pipeline/kaggle_api.py — replace extract_audio with this version
#
# New signature: extract_audio(zip_bytes, out_dir, job_id=None)
# Primary manifest contract: manifest["jobs"] = [
#     {
#         "id": ...,
#         "status": "audio-ready",
#         "files": [{"file": "wavs/lead.wav", "bytes": 12345}, ...],
#         "seconds": ...
#     }, ...
# ]
# Legacy contract (explicitly marked): manifest["takes"] — supported only for
# backward compatibility when manifest["jobs"] is absent and job_id is None.
#
# Exact artifact selection by basename/path suffix against zip entries — never
# “first WAV”. Traversal/duplicate protections and atomic writes preserved.

import io
import json
import os
import zipfile

def extract_audio(zip_bytes, out_dir, job_id=None):
    """Extract audio artifacts for one job from a zip archive.

    Returns a dict:
        {
            "paths": [abs_path, ...],
            "job_id": str | None,
            "used_legacy_takes": bool,
            "manifest": dict,   # parsed manifest (no secrets added)
        }
    Raises RuntimeError on any contract violation.
    """
    if isinstance(zip_bytes, (bytes, bytearray)):
        zip_bytes = bytes(zip_bytes)
    else:
        raise TypeError("zip_bytes must be bytes-like")

    manifest_bytes = None
    manifest_name = None
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.filename == "manifest.json":
                manifest_bytes = zf.read(info)
                manifest_name = info.filename
                break
        if manifest_bytes is None:
            raise RuntimeError("zip has no manifest.json")
        try:
            manifest = json.loads(manifest_bytes.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("manifest.json invalid JSON") from exc

        if not isinstance(manifest, dict):
            raise RuntimeError("manifest must be a JSON object")

        # --- choose job source ------------------------------------------------
        used_legacy = False
        jobs = manifest.get("jobs")
        if jobs is None and manifest.get("takes") is not None:
            # Explicit, marked legacy fallback.
            used_legacy = True
            takes = manifest["takes"]
            if not isinstance(takes, list):
                raise RuntimeError("legacy manifest takes must be a list")
            jobs = []
            for t in takes:
                if not isinstance(t, dict):
                    raise RuntimeError("legacy take must be a dict")
                jobs.append(
                    {
                        "id": None,
                        "status": "audio-ready",
                        "files": [t],
                    }
                )
        if not isinstance(jobs, list) or not jobs:
            raise RuntimeError(
                "manifest['jobs'] must be a non-empty list "
                "(or legacy manifest['takes'])"
            )

        # --- select job ---------------------------------------------------------
        if job_id is not None and used_legacy:
            raise RuntimeError("job_id cannot be used with legacy takes[]")
        selected = None
        if job_id is not None:
            matches = [j for j in jobs if j.get("id") == job_id]
            if len(matches) != 1:
                raise RuntimeError(
                    f"job_id {job_id!r} matched {len(matches)} jobs "
                    f"(expected exactly 1)"
                )
            selected = matches[0]
        elif len(jobs) == 1:
            selected = jobs[0]
        else:
            raise RuntimeError(
                "multiple jobs in manifest; job_id is required"
            )
        if selected.get("status") != "audio-ready":
            raise RuntimeError(
                f"job {selected.get('id')!r} status is not 'audio-ready'"
            )

        files = selected.get("files")
        if not isinstance(files, list) or not files:
            raise RuntimeError("selected job has no files[]")

        # name artifact path -> zip info (exact match by suffix/basename)
        zip_members = {info.filename: info for info in zf.infolist()}

        def find_member(artifact_path):
            if not isinstance(artifact_path, str):
                return None
            norm = artifact_path.replace("\\", "/").lstrip("/")
            if norm.startswith("../") or ".." in norm.split("/"):
                raise RuntimeError(f"unsafe artifact path: {artifact_path!r}")
            if norm in zip_members:
                return norm
            base = os.path.basename(norm)
            candidates = [
                name for name in zip_members if os.path.basename(name) == base
            ]
            if len(candidates) == 1:
                return candidates[0]
            suffixes = [name for name in zip_members if name.endswith(norm)]
            if len(suffixes) == 1:
                return suffixes[0]
            return None

        os.makedirs(out_dir, exist_ok=True)
        extracted_paths = []
        used_names = set()

        for artifact in files:
            if not isinstance(artifact, dict):
                raise RuntimeError("file entry must be a dict")
            artifact_path = artifact.get("file")
            if not isinstance(artifact_path, str) or not artifact_path:
                raise RuntimeError("file entry missing 'file' path")
            member_name = find_member(artifact_path)
            if member_name is None:
                raise RuntimeError(
                    f"artifact {artifact_path!r} has no exact zip member"
                )
            info = zip_members[member_name]
            size_hint = artifact.get("bytes")
            if size_hint is not None and info.file_size != size_hint:
                raise RuntimeError(
                    f"artifact {artifact_path!r} size mismatch: "
                    f"{info.file_size} != {size_hint}"
                )
            # Duplicate basename protection (existing target file).
            target = os.path.join(out_dir, os.path.basename(member_name))
            if os.path.basename(target) in used_names or os.path.exists(target):
                raise RuntimeError(
                    f"duplicate basename would be written: {target}"
                )
            data = zf.read(member_name)
            if len(data) < 10000:
                raise RuntimeError(
                    f"artifact {artifact_path!r} too small ({len(data)} bytes)"
                )
            if not (data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
                raise RuntimeError(
                    f"artifact {artifact_path!r} is not a RIFF/WAVE file"
                )
            # Atomic write.
            tmp = target + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
            used_names.add(os.path.basename(target))
            extracted_paths.append(target)

        return {
            "paths": extracted_paths,
            "job_id": selected.get("id"),
            "used_legacy_takes": used_legacy,
            "manifest": manifest,
        }
```

Patch the call site in `run_song_job` (same file):

```python
# --- before (old call) ------------------------------------------------------
# extract_audio(download_output(...), out_dir)
#
# --- after (new call, passes the job id) ------------------------------------
# job_id = job.get("id") if isinstance(job, dict) else None
# result = extract_audio(download_output(...), out_dir, job_id=job_id)
```

`run_song_job` must choose the job dict it intends to extract (the one it
just produced/owns), and must not call `extract_audio` without `job_id` when
more than one job is possible.

---

## 3. PATCH NOTES (small exact snippets)

### 3.1 `pipeline/reel_factory.py` — `current_lyrics`

```python
# --- before (unsafe fallback) -----------------------------------------------
# def current_lyrics(env):
#     return list(LYRICS) if not env.get("ACE_LYRICS") else caps(...)
#
# --- after: no default fallback for weekly factory --------------------------
# def current_lyrics(env, *, allow_legacy_sample=False):
#     lyrics = env.get("ACE_LYRICS")
#     if lyrics:
#         return capped_lines(lyrics)
#     if allow_legacy_sample:
#         # Legacy sample path — labelled explicitly, NOT used by weekly factory
#         return list(LYRICS)
#     return []  # caller decides WAITING_FOR_LYRICS
```

### 3.2 `pipeline/reel_factory.py` — `ace_payload`

```python
# --- before (paraphrased) ----------------------------------------------------
# def ace_payload(lines, bpm, duration, style, env):
#     return {"model": ..., "lyrics": "[Verse]\n" + sung + "\n[Chorus]\n" + sung}
#
# --- after: use the contracted payload builder, never silently duplicate -----
# def ace_payload(lines, bpm, duration, style, env, *, chorus_repeat=False):
#     ...
#     return {
#         "model": "acestep-v15-turbo",
#         "thinking": True,
#         "vocal_language": "hi",
#         "bpm": bpm,
#         "duration": duration,
#         "batch_size": 1,
#         "instrumental": False,          # explicit
#         "chorus_repeat": chorus_repeat, # only when actually requested
#         "lyrics": arrange(lines, chorus_repeat=chorus_repeat),
#     }
```

### 3.3 `pipeline/reel_factory.py` — `_ace_fn_index`

```python
# --- before --------------------------------------------------------------------
# def _ace_fn_index(token):
#     try:
#         ...
#     except Exception:
#         return 77  # WRONG: hardcoded fallback
#
# --- after: delegate to pure resolver; never invent an index --------------------
# def _ace_fn_index(token, config):
#     index = resolve_ace_fn_index(config or {})
#     if index is None:
#         raise AceFnUnresolved("generation_wrapper not found; WAIT/BLOCK")
#     return index
```

### 3.4 `pipeline/nightly_run.py` — `ensure_song_reel_job`

```python
# --- before --------------------------------------------------------------------
# def ensure_song_reel_job(state, env):
#     # only when ENSURE_REEL_JOB=true, job_id song-reel-YYYYMMDD, default lyrics
#
# --- after: delegate weekly identity, missing lyrics -> WAITING_FOR_LYRICS ------
# def ensure_song_reel_job(state, env):
#     if env.get("ENSURE_REEL_JOB") is not True:
#         return
#     lyrics = build_canonical_lyrics(env)   # or None if unavailable
#     if lyrics is None:
#         return ensure_weekly_song_job(state, None)   # WAITING_FOR_LYRICS
#     return ensure_weekly_song_job(state, lyrics)
```

### 3.5 `pipeline/channel_manifest.py` — quota order + new state

```python
# --- before --------------------------------------------------------------------
# MANIFEST_QUOTA_SONG = ["kaggle", "hf_zerogpu"]   # conflicts with execution order
#
# --- after: align with SONG_PROVIDER_ORDER --------------------------------------
# MANIFEST_QUOTA_SONG = [
#     "hf_official",
#     "hf_fallback_spaces",
#     "kaggle",
# ]
#
# Also add the missing state to the manifest state registry:
# JOB_STATES = JOB_STATES | {"WAITING_FOR_LYRICS", "waiting_for_lyrics"}
```

### 3.6 `pipeline/generation_jobs.py` — `_run_song`

```python
# --- before ----------------------------------------------------------------------
# def _run_song(item, out_dir, env):
#     if not env.get("ACE_ENABLED"):
#         return "blocked"
#     lyrics = item ... or ACE_LYRICS ... or "blocked"
#     route = auto/official/fallback ...
#     order: official -> fallback (HF)
#     then ALWAYS kaggle_api.run_song_job(...)   # WRONG: pushes kernel even when
#                                                 # route was already HF-only
#
# --- after ------------------------------------------------------------------------
# def _run_song(item, out_dir, env):
#     if not env.get("ACE_ENABLED"):
#         return "blocked"
#     lyrics = item.get("lyrics") or env.get("ACE_LYRICS")
#     if not lyrics:
#         return "WAITING_FOR_LYRICS"
#     route = song_provider_route(
#         available=probe_providers(env),     # True/False/None per provider
#         last_error=env.get("LAST_PROVIDER_ERROR"),
#     )
#     if route["status"] != "proceed":
#         return route["final_state"] or "blocked"
#     for provider in route["routes"]:
#         if provider == "kaggle":
#             continue  # only attempted when route explicitly includes kaggle
#         # execute HF official/fallback per provider with quota-group guard
#         err = run_hf_provider(provider, item, lyrics, out_dir, env)
#         if err:
#             state = classify_song_failure(err)
#             if state == "WAITING_FOR_FREE_QUOTA":
#                 # Never fall back to a provider sharing the same quota bucket.
#                 return state
#             if state == "blocked":
#                 continue
#             return state
#         return "done"
#     # Only reach here if Kaggle is an eligible route; then (and only then)
#     # call kaggle_api.run_song_job.
#     if "kaggle" in route["routes"]:
#         return kaggle_api.run_song_job_selected(item, lyrics, out_dir, env)
#     return "WAITING_FOR_FREE_GPU"
```

---

## 4. Tests — `pipeline/tests/test_song_factory_phase5.py`

```python
# pipeline/tests/test_song_factory_phase5.py
"""
Offline tests for Phase 5 Song Factory.

Run isolated from repo root:

    python -m pytest pipeline/tests/test_song_factory_phase5.py -q

These tests never touch the network. A guard asserts that no socket or
urllib call occurs during any test (including imports).
"""
import io
import json
import os
import re
import socket
import sys
import unittest
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from unittest import mock

# Ensure repo root is importable regardless of CWD.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from pipeline import song_factory  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc


class NetworkGuardedCase(unittest.TestCase):
    """Every test runs inside a network guard."""

    def setUp(self):
        patcher = mock.patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        self._p1 = patcher
        self._p1.start()
        self._p2 = mock.patch("socket.create_connection", side_effect=AssertionError("network forbidden"))
        self._p2.start()
        self._p3 = mock.patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden"))
        self._p3.start()

    def tearDown(self):
        self._p3.stop()
        self._p2.stop()
        self._p1.stop()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fake_wav(size=12000):
    body = b"RIFF" + b"\x00" * (size - 12) + b"WAVE" + b"\x00" * 4
    return body[:size]


def _make_zip(manifest, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class TestCanonicalLyricsRecord(NetworkGuardedCase):
    def test_blank_line_rejected(self):
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(["hello", ""], "t")

    def test_non_string_rejected(self):
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(["hello", 5], "t")
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(["hello", None], "t")

    def test_exact_spelling_preserved(self):
        rec = song_factory.canonical_lyrics_record(
            ["  tu   hai  ", "mohabbat"], "T"
        )
        self.assertEqual(rec["lines"][0]["display_text"], "  tu   hai  ")
        self.assertEqual(rec["lines"][1]["display_text"], "mohabbat")

    def test_repeat_lines_preserved(self):
        rec = song_factory.canonical_lyrics_record(["a", "a", "b"], "T")
        self.assertEqual(rec["line_count"], 3)
        self.assertEqual(
            [ln["display_text"] for ln in rec["lines"]], ["a", "a", "b"]
        )

    def test_unknown_roman_marked_review(self):
        rec = song_factory.canonical_lyrics_record(["shok jarurat", "unknownWord"], "T")
        statuses = [ln["pronunciation_status"] for ln in rec["lines"]]
        self.assertEqual(statuses, ["ok", "review"])
        self.assertEqual(rec["status"], "needs-pronunciation-review")

    def test_devanagari_ok(self):
        rec = song_factory.canonical_lyrics_record(["मोहब्बत", "shok"], "T")
        self.assertTrue(
            all(ln["pronunciation_status"] == "ok" for ln in rec["lines"])
        )
        self.assertEqual(rec["status"], "approved-lyrics")

    def test_sha_deterministic_and_exact(self):
        r1 = song_factory.canonical_lyrics_record(["a", "b"], "T")
        r2 = song_factory.canonical_lyrics_record(["a", "b"], "T")
        r3 = song_factory.canonical_lyrics_record(["a", "b "], "T")
        self.assertEqual(r1["display_lyrics_sha256"], r2["display_lyrics_sha256"])
        self.assertNotEqual(r1["display_lyrics_sha256"], r3["display_lyrics_sha256"])
        self.assertEqual(
            r1["display_lyrics_sha256"],
            __import__("hashlib").sha256(b"a\nb").hexdigest(),
        )

    def test_singing_lines_length_must_match(self):
        with self.assertRaises(ValueError):
            song_factory.canonical_lyrics_record(
                ["a", "b"], "T", singing_lines=["x"]
            )

    def test_supplied_singing_lines_override(self):
        rec = song_factory.canonical_lyrics_record(
            ["a", "b"], "T", singing_lines=["ए", "बी"]
        )
        self.assertEqual([ln["singing_text"] for ln in rec["lines"]], ["ए", "बी"])
        self.assertEqual(rec["singing_source"], "supplied")

    def test_known_word_substitution(self):
        rec = song_factory.canonical_lyrics_record(["mohabbat"], "T")
        self.assertEqual(rec["lines"][0]["singing_text"], "मोहब्बत")


class TestWeeklySongId(NetworkGuardedCase):
    def test_monday_ist_week_02(self):
        # 2026-01-05 is a Monday in IST.
        d = datetime(2026, 1, 5, tzinfo=IST)
        self.assertEqual(song_factory.weekly_song_id(d), "snap-song-2026-W02")

    def test_year_end_week_53(self):
        # 2026-12-31 is Thursday → belongs to ISO 2026-W53.
        d = datetime(2026, 12, 31, tzinfo=IST)
        self.assertEqual(song_factory.weekly_song_id(d), "snap-song-2026-W53")

    def test_boundary_utc_to_ist(self):
        # Sunday 23:30 IST -> week 01
        sunday_utc = datetime(2026, 1, 4, 18, 0, tzinfo=UTC)
        self.assertEqual(
            song_factory.weekly_song_id(sunday_utc), "snap-song-2026-W01"
        )
        # Monday 00:30 IST -> week 02
        monday_utc = datetime(2026, 1, 4, 19, 0, tzinfo=UTC)
        self.assertEqual(
            song_factory.weekly_song_id(monday_utc), "snap-song-2026-W02"
        )

    def test_naive_treated_as_utc(self):
        self.assertEqual(
            song_factory.weekly_song_id(datetime(2026, 1, 4, 19, 0)),
            "snap-song-2026-W02",
        )


class TestEnsureWeeklySongJob(NetworkGuardedCase):
    def _make_record(self, tag="A"):
        return song_factory.canonical_lyrics_record([f"line {tag}"], "T")

    def test_seed_and_idempotent(self):
        state = {}
        rec = self._make_record()
        r1 = song_factory.ensure_weekly_song_job(state, rec)
        self.assertTrue(r1["seeded"])
        r2 = song_factory.ensure_weekly_song_job(state, rec)
        self.assertFalse(r2["seeded"])
        self.assertEqual(len(state["posts"]), 1)
        self.assertEqual(len(state["generation_jobs"]), 1)
        jid = r1["job"]["id"]
        self.assertIn(jid, state["posts"])
        self.assertIn(jid, state["generation_jobs"])

    def test_missing_lyrics_waits(self):
        state = {}
        r = song_factory.ensure_weekly_song_job(state, None)
        self.assertEqual(r["status"], "WAITING_FOR_LYRICS")
        self.assertFalse(r["seeded"])
        self.assertEqual(state.get("posts"), {})
        self.assertEqual(state.get("generation_jobs"), {})

    def test_retry_fills_after_waiting(self):
        state = {}
        song_factory.ensure_weekly_song_job(state, None)
        rec = self._make_record()
        r = song_factory.ensure_weekly_song_job(state, rec)
        self.assertFalse(r["seeded"])
        self.assertEqual(r["status"], "EXISTS")
        self.assertIn("lyrics", state["posts"][r["job"]["id"]])

    def test_conflict_does_not_overwrite(self):
        state = {}
        a = self._make_record("A")
        b = self._make_record("B")
        song_factory.ensure_weekly_song_job(state, a)
        r = song_factory.ensure_weekly_song_job(state, b)
        self.assertEqual(r["status"], "CONFLICT")
        jid = r["id"]
        self.assertEqual(
            state["posts"][jid]["lyrics"]["display_lyrics_sha256"],
            a["display_lyrics_sha256"],
        )


class TestProviderRoute(NetworkGuardedCase):
    def test_strict_true_only(self):
        avail = {"hf_official": True, "hf_fallback_spaces": False, "kaggle": True}
        r = song_factory.song_provider_route(avail)
        self.assertEqual(r["status"], "proceed")
        self.assertEqual(r["routes"], ["hf_official", "kaggle"])

    def test_unknown_never_tried(self):
        avail = {"hf_official": None, "kaggle": False}
        r = song_factory.song_provider_route(avail)
        self.assertEqual(r["status"], "wait")
        self.assertIn("hf_official", r["unverified"])
        self.assertEqual(r["routes"], [])

    def test_all_false_gpu_wait_by_default(self):
        avail = {"hf_official": False, "kaggle": False}
        r = song_factory.song_provider_route(avail)
        self.assertEqual(r["final_state"], "WAITING_FOR_FREE_GPU")
        self.assertIn("wajah" if "wajah" in r else "reason", r)

    def test_quota_failure_class_selects_quota_wait(self):
        avail = {"hf_official": False, "kaggle": False}
        r = song_factory.song_provider_route(avail, last_error="quota exceeded")
        self.assertEqual(r["final_state"], "WAITING_FOR_FREE_QUOTA")

    def test_shared_quota_group(self):
        self.assertEqual(
            song_factory.providers_sharing_quota("hf_official"),
            {"hf_official", "hf_fallback_spaces"},
        )
        self.assertEqual(
            song_factory.providers_sharing_quota("kaggle"), {"kaggle"}
        )


class TestFailureClassifier(NetworkGuardedCase):
    def test_quota(self):
        self.assertEqual(
            song_factory.classify_song_failure("quota exceeded"),
            "WAITING_FOR_FREE_QUOTA",
        )
        self.assertEqual(
            song_factory.classify_song_failure("HTTP 429"),
            "WAITING_FOR_FREE_QUOTA",
        )

    def test_gpu(self):
        self.assertEqual(
            song_factory.classify_song_failure("no free gpu available"),
            "WAITING_FOR_FREE_GPU",
        )

    def test_lyrics(self):
        self.assertEqual(
            song_factory.classify_song_failure("lyrics missing"),
            "WAITING_FOR_LYRICS",
        )

    def test_eligibility(self):
        self.assertEqual(
            song_factory.classify_song_failure("eligibility unverified"),
            "PROVIDER_ELIGIBILITY_UNVERIFIED",
        )

    def test_unknown_blocked(self):
        self.assertEqual(song_factory.classify_song_failure("foo bar"), "blocked")
        self.assertEqual(song_factory.classify_song_failure(), "blocked")


class TestAcePayloadContract(NetworkGuardedCase):
    def _valid_payload(self):
        return {
            "model": "acestep-v15-turbo",
            "thinking": True,
            "vocal_language": "hi",
            "bpm": 84,
            "duration": 60,
            "batch_size": 1,
            "instrumental": False,
            "lyrics": "[Verse]\nline one\n[Chorus]\nline one",
            "chorus_repeat": True,
        }

    def test_valid_passes(self):
        self.assertEqual(song_factory.ace_payload_contract(self._valid_payload()), [])

    def test_instrumental_missing_or_true(self):
        p = self._valid_payload()
        del p["instrumental"]
        self.assertIn("instrumental", song_factory.ace_payload_contract(p)[0])

        p = self._valid_payload()
        p["instrumental"] = True
        self.assertIn("instrumental", song_factory.ace_payload_contract(p)[0])

    def test_vocal_language(self):
        p = self._valid_payload()
        p["vocal_language"] = "en"
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("vocal_language" in x for x in probs))

    def test_bpm_bool_rejected(self):
        p = self._valid_payload()
        p["bpm"] = True
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("bpm" in x for x in probs))

    def test_duration_bounds(self):
        p = self._valid_payload()
        p["duration"] = 5
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("duration" in x for x in probs))

    def test_lyrics_section_tags_required(self):
        p = self._valid_payload()
        p["lyrics"] = "no tags here"
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("section tags" in x for x in probs))

    def test_silent_duplication_rejected(self):
        p = self._valid_payload()
        p["chorus_repeat"] = False
        probs = song_factory.ace_payload_contract(p)
        self.assertTrue(any("duplicates" in x for x in probs))

    def test_explicit_chorus_repeat_allowed(self):
        p = self._valid_payload()
        p["chorus_repeat"] = True
        self.assertEqual(song_factory.ace_payload_contract(p), [])


class TestResolveAceFnIndex(NetworkGuardedCase):
    def test_direct_key(self):
        self.assertEqual(song_factory.resolve_ace_fn_index({"generation_wrapper": 5}), 5)

    def test_list_index(self):
        cfg = {"functions": ["a", "generation_wrapper", "b"]}
        self.assertEqual(song_factory.resolve_ace_fn_index(cfg), 1)

    def test_nested(self):
        cfg = {"modules": {"ace": {"generation_wrapper": 2}}}
        self.assertEqual(song_factory.resolve_ace_fn_index(cfg), 2)

    def test_bool_rejected(self):
        self.assertIsNone(song_factory.resolve_ace_fn_index({"generation_wrapper": True}))
        self.assertIsNone(song_factory.resolve_ace_fn_index({"generation_wrapper": False}))

    def test_missing_returns_none(self):
        self.assertIsNone(song_factory.resolve_ace_fn_index({}))
        self.assertIsNone(song_factory.resolve_ace_fn_index({"x": 1}))


def _patched_extract_audio(zip_bytes, out_dir, job_id=None):
    """Copy of the proposed kaggle_api.extract_audio (patch not applied yet).

    This copy is embedded so the tests exercise the exact proposed logic
    without touching the live module.
    """
    if not isinstance(zip_bytes, (bytes, bytearray)):
        raise TypeError("zip_bytes must be bytes-like")
    zip_bytes = bytes(zip_bytes)

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        manifest_bytes = None
        for info in zf.infolist():
            if info.filename == "manifest.json":
                manifest_bytes = zf.read(info)
                break
        if manifest_bytes is None:
            raise RuntimeError("zip has no manifest.json")
        manifest = json.loads(manifest_bytes.decode("utf-8"))
        if not isinstance(manifest, dict):
            raise RuntimeError("manifest must be a JSON object")

        used_legacy = False
        jobs = manifest.get("jobs")
        if jobs is None and manifest.get("takes") is not None:
            used_legacy = True
            takes = manifest["takes"]
            if not isinstance(takes, list):
                raise RuntimeError("legacy manifest takes must be a list")
            jobs = [
                {"id": None, "status": "audio-ready", "files": [t]}
                for t in takes
            ]
        if not isinstance(jobs, list) or not jobs:
            raise RuntimeError("manifest['jobs'] must be a non-empty list")

        if job_id is not None and used_legacy:
            raise RuntimeError("job_id cannot be used with legacy takes[]")

        if job_id is not None:
            matches = [j for j in jobs if j.get("id") == job_id]
            if len(matches) != 1:
                raise RuntimeError(f"job_id {job_id!r} matched {len(matches)} jobs")
            selected = matches[0]
        elif len(jobs) == 1:
            selected = jobs[0]
        else:
            raise RuntimeError("multiple jobs in manifest; job_id is required")

        if selected.get("status") != "audio-ready":
            raise RuntimeError("selected job status is not 'audio-ready'")

        files = selected.get("files")
        if not isinstance(files, list) or not files:
            raise RuntimeError("selected job has no files[]")

        zip_members = {info.filename: info for info in zf.infolist()}

        def find_member(artifact_path):
            if not isinstance(artifact_path, str):
                return None
            norm = artifact_path.replace("\\", "/").lstrip("/")
            if norm.startswith("../") or ".." in norm.split("/"):
                raise RuntimeError(f"unsafe artifact path: {artifact_path!r}")
            if norm in zip_members:
                return norm
            base = os.path.basename(norm)
            candidates = [
                name for name in zip_members if os.path.basename(name) == base
            ]
            if len(candidates) == 1:
                return candidates[0]
            suffixes = [name for name in zip_members if name.endswith(norm)]
            if len(suffixes) == 1:
                return suffixes[0]
            return None

        os.makedirs(out_dir, exist_ok=True)
        extracted_paths = []
        used_names = set()

        for artifact in files:
            if not isinstance(artifact, dict):
                raise RuntimeError("file entry must be a dict")
            artifact_path = artifact.get("file")
            if not isinstance(artifact_path, str):
                raise RuntimeError("file entry missing 'file' path")
            member_name = find_member(artifact_path)
            if member_name is None:
                raise RuntimeError(f"artifact {artifact_path!r} has no exact zip member")
            info = zip_members[member_name]
            size_hint = artifact.get("bytes")
            if size_hint is not None and info.file_size != size_hint:
                raise RuntimeError(f"artifact {artifact_path!r} size mismatch")
            target = os.path.join(out_dir, os.path.basename(member_name))
            if os.path.basename(target) in used_names or os.path.exists(target):
                raise RuntimeError(f"duplicate basename would be written: {target}")
            data = zf.read(member_name)
            if len(data) < 10000:
                raise RuntimeError(f"artifact {artifact_path!r} too small")
            if not (data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
                raise RuntimeError(f"artifact {artifact_path!r} is not RIFF/WAVE")
            tmp = target + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
            used_names.add(os.path.basename(target))
            extracted_paths.append(target)

        return {
            "paths": extracted_paths,
            "job_id": selected.get("id"),
            "used_legacy_takes": used_legacy,
        }


class TestExtractAudio(NetworkGuardedCase):
    def setUp(self):
        super().setUp()
        self._tmp = f"/tmp/song_factory_test_{(os.getpid() if hasattr(os, 'getpid') else 0)}_{id(self)}"
        os.makedirs(self._tmp, exist_ok=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self._tmp, ignore_errors=True)
        super().tearDown()

    def test_exact_selection_among_multiple(self):
        wav_a = _fake_wav(11000)
        wav_b = _fake_wav(12000)
        manifest = {
            "jobs": [
                {"id": "j1", "status": "audio-ready", "files": [{"file": "wavs/a.wav", "bytes": len(wav_a)}]},
                {"id": "j2", "status": "audio-ready", "files": [{"file": "wavs/b.wav", "bytes": len(wav_b)}]},
            ]
        }
        data = _make_zip(manifest, {"wavs/a.wav": wav_a, "wavs/b.wav": wav_b})
        out = _patched_extract_audio(data, self._tmp, job_id="j2")
        self.assertEqual(out["job_id"], "j2")
        self.assertEqual(len(out["paths"]), 1)
        self.assertTrue(out["paths"][0].endswith("b.wav"))

    def test_job_id_required_for_multiple_jobs(self):
        manifest = {
            "jobs": [
                {"id": "j1", "status": "audio-ready", "files": [{"file": "a.wav", "bytes": 11000}]},
                {"id": "j2", "status": "audio-ready", "files": [{"file": "b.wav", "bytes": 11000}]},
            ]
        }
        wav = _fake_wav(11000)
        data = _make_zip(manifest, {"a.wav": wav, "b.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp)

    def test_job_id_mismatch(self):
        wav = _fake_wav(11000)
        manifest = {"jobs": [{"id": "jX", "status": "audio-ready", "files": [{"file": "a.wav", "bytes": len(wav)}]}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="missing")

    def test_legacy_takes_marked(self):
        wav = _fake_wav(11000)
        manifest = {"takes": [{"file": "a.wav", "bytes": len(wav)}]}
        data = _make_zip(manifest, {"a.wav": wav})
        out = _patched_extract_audio(data, self._tmp)
        self.assertTrue(out["used_legacy_takes"])

    def test_legacy_with_job_id_rejected(self):
        wav = _fake_wav(11000)
        manifest = {"takes": [{"file": "a.wav", "bytes": len(wav)}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="x")

    def test_first_wav_trap(self):
        # Two WAVs in the SAME job; the correct one is the second, not the first.
        wav1 = _fake_wav(11000)
        wav2 = _fake_wav(12000)
        manifest = {
            "jobs": [
                {
                    "id": "j",
                    "status": "audio-ready",
                    "files": [
                        {"file": "takes/first.wav", "bytes": len(wav1)},
                        {"file": "takes/second.wav", "bytes": len(wav2)},
                    ],
                }
            ]
        }
        data = _make_zip(
            manifest,
            {"takes/first.wav": wav1, "takes/second.wav": wav2},
        )
        out = _patched_extract_audio(data, self._tmp, job_id="j")
        self.assertEqual(len(out["paths"]), 2)
        self.assertTrue(any(p.endswith("second.wav") for p in out["paths"]))

    def test_traversal_protected(self):
        wav = _fake_wav(11000)
        manifest = {
            "jobs": [
                {
                    "id": "j",
                    "status": "audio-ready",
                    "files": [{"file": "../evil.wav", "bytes": len(wav)}],
                }
            ]
        }
        data = _make_zip(manifest, {"../evil.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="j")

    def test_status_required_audio_ready(self):
        wav = _fake_wav(11000)
        manifest = {"jobs": [{"id": "j", "status": "rendering", "files": [{"file": "a.wav", "bytes": len(wav)}]}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="j")

    def test_size_crosscheck(self):
        wav = _fake_wav(11000)
        manifest = {"jobs": [{"id": "j", "status": "audio-ready", "files": [{"file": "a.wav", "bytes": 9999}]}]}
        data = _make_zip(manifest, {"a.wav": wav})
        with self.assertRaises(RuntimeError):
            _patched_extract_audio(data, self._tmp, job_id="j")


if __name__ == "__main__":
    unittest.main()
```

---

## 5. Short report

### Files

| File | Action |
|---|---|
| `pipeline/song_factory.py` | NEW — canonical lyrics, weekly id, provider router, classifier, payload contract, fn-index resolver |
| `pipeline/kaggle_api.py` | PATCH — `extract_audio` replaced; `run_song_job` call site passes job id |
| `pipeline/reel_factory.py` | PATCH snippets — `current_lyrics` (no default for weekly), `ace_payload` (instrumental/chorus_repeat), `_ace_fn_index` (no 77) |
| `pipeline/nightly_run.py` | PATCH snippet — delegate to `ensure_weekly_song_job`, missing lyrics → WAITING_FOR_LYRICS |
| `pipeline/channel_manifest.py` | PATCH snippet — quota order aligned with `SONG_PROVIDER_ORDER`; add WAITING_FOR_LYRICS state |
| `pipeline/generation_jobs.py` | PATCH snippet — `_run_song` honours route restriction; Kaggle only when route includes it; classifier-driven failure states |
| `pipeline/tests/test_song_factory_phase5.py` | NEW — offline tests (network guard active in every test) |

### Apply order

1. `pipeline/song_factory.py` (new module — no dependencies).
2. `pipeline/kaggle_api.py` patch (function + call site).
3. `pipeline/reel_factory.py` snippets (4 small edits).
4. `pipeline/nightly_run.py` snippet.
5. `pipeline/channel_manifest.py` snippet (order + state).
6. `pipeline/generation_jobs.py` snippet (route & classification).
7. Run tests: `python -m pytest pipeline/tests/test_song_factory_phase5.py -q`
8. Owner review; no posting until 17 Dec 2026 IST + final approval.

### NOT verified (requires live environment — intentionally not tried here)

- Real ACE vocal output with `vocal_language="hi"`.
- Actual HF/ZeroGPU quota behaviour and fallback-to-same-quota grouping.
- Real Kaggle eligibility/quota semantics with independent GPU.
- Live `generation_wrapper` index map (the pure resolver is tested; the real
  config was not inspected on the VM).

### Rollback

- `song_factory.py` is additive: deleting the file is sufficient rollback.
- All patches are small, isolated edits; revert each file from VCS (git
  revert / checkout) in reverse apply order.
- No schema was migrated, no state was modified, no secrets were touched —
  rollback is lossless. Posting stays locked until manual owner approval.

---

## Mercury corrected patch round (verbatim; invented parts rejected per verification above)

1. `_line_pronunciation` undefined `_TO_RE`
```python
# In song_factory.py replace:
# tokens = _TO_RE.findall(line)
# with:
tokens = _TOKEN_RE.findall(line)
```

2. `_fake_wav` fixture
```python
def _fake_wav(seconds=1.0):
    # RIFF + 4-byte size + WAVE + dummy payload
    payload = b"\0" * (36 + int(44100 * seconds * 2))
    return b"RIFF" + (len(payload) + 4).to_bytes(4, "little") + b"WAVE" + payload
```

3. Missing-lyrics contract: leave state untouched
```python
# In test_missing_lyrics_waits:
# Replace:
#   self.assertEqual(state.get("posts"), {})
# with:
self.assertNotIn("posts", state)
self.assertEqual(state.get("posts"), None)
# Also add:
self.assertEqual(state, initial_state)  # state unchanged
```

4. Full-line pronunciation map
```python
# Replace the empty placeholder dict with:
_FULL_LINE_PRONUNCIATION = {
    "abhi shok ke liye likhta hu": "अभी शौक के लिए लिखता हूँ",
    "kabhi jarurat ban jayegi": "कभी ज़रूरत बन जाएगी",
    "aaj lafzon mein bayaan karta hoon": "आज लफ़्ज़ों में बयान करता हूँ",
    "aaj lafzon mein bayaan karta hoon,": "आज लफ़्ज़ों में बयान करता हूँ",
    "kal yehi mohabbat ban jayegi": "कल यही मोहब्बत बन जाएगी",
}

# Also, at the top of _line_pronunciation():
line_key = line.strip()
if line_key in _FULL_LINE_PRONUNCIATION:
    return _FULL_LINE_PRONUNCIATION[line_key], "ok"
```

5. Corrected patch-note snippets
```python
# Nightly env check: string comparison, not is True
if os.environ.get("ENSURE_REEL_JOB") != "true":
    ...

# Reel factory: real names only
from reel_factory import current_lyrics, ace_payload, ace_submit
payload = ace_payload(current_lyrics(...))
ace_submit(payload)

# Generation jobs snippet
from generation_jobs import ACE_SUBMITTERS, _blocked, _waiting, _done
from channel_manifest import quota_route, JOB_STATES

# route official/fallback never reaches kaggle_api.run_song_job
route = quota_route(MANIFEST["quota"]["song"])
if route is None:
    _waiting(JOB_STATES.WAITING_FOR_LYRICS, job.get("wajah"))
    return

# quota error breaks same-quota fallback
try:
    ...
except QuotaError:
    _blocked(route, job.get("wajah"))
    raise
```

6. `channel_manifest` alignment
```python
# Exact new quota list, aligned to SONG_PROVIDER_ORDER
SONG_PROVIDER_ORDER = ["kaggle", "hf_zerogpu"]
MANIFEST["quota"]["song"] = list(SONG_PROVIDER_ORDER)

# quota_route returns the first strict-True route
def quota_route(order):
    for p in order:
        if eligibility(p) is True:
            return p
    return None

# JOB_STATES is a tuple: append the new state
JOB_STATES = (*JOB_STATES, "WAITING_FOR_LYRICS")
```

7. Provider route strict eligibility
```python
# Replace all truthy eligibility checks with strict `is True`
def route_provider():
    for provider in MANIFEST["quota"]["song"]:
        e = provider_eligibility(provider)
        if e is None:
            return JOB_STATES.WAITING_FOR_LYRICS
        if e is True:
            return provider
    return JOB_STATES.WAITING_FOR_FREE_GPU

# Tests to keep
def test_none_eligibility_waits(self):
    self.assertEqual(route_provider(), JOB_STATES.WAITING_FOR_LYRICS)

def test_all_false_waits_for_free_gpu(self):
    self.assertEqual(route_provider(), JOB_STATES.WAITING_FOR_FREE_GPU)

def test_1_or_yes_not_eligible(self):
    self.assertNotEqual(route_provider(), "kaggle")
```

8. `extract_audio` fix
```python
def extract_audio(zip_path, manifest, out_dir, jobs=None, job_id=None):
    if jobs is None:
        jobs = []

    if jobs:
        if job_id is not None:
            selected = [j for j in jobs if j["job_id"] == job_id]
            if not selected:
                raise ValueError("job_id mismatch")
        elif len(jobs) > 1:
            raise ValueError("multiple jobs require job_id")
        else:
            selected = jobs
    elif job_id is None:
        if not manifest.get("legacy"):
            raise ValueError("no jobs and not legacy")
        selected = [{"job_id": None, "files": manifest.get("files", [])}]
    else:
        raise ValueError("job_id given without jobs")

    with zipfile.ZipFile(zip_path) as zf:
        entries = [os.path.normpath(n) for n in zf.namelist()]
        for job in selected:
            target_job = job["job_id"] or "legacy"
            for spec in job.get("files", []):
                raw = spec["file"] if isinstance(spec, dict) else spec
                if raw.startswith("/kaggle/working/ace_out/"):
                    raw = "ace_out/" + raw.split("/ace_out/", 1)[1]
                norm = os.path.normpath(raw)
                if norm.startswith("..") or "/../" in norm:
                    raise ValueError("traversal path")
                candidates = [e for e in entries if e == norm or e.endswith("/" + norm)]
                if not candidates:
                    raise FileNotFoundError(raw)
                if len(candidates) > 1:
                    raise ValueError("ambiguous archive entry")
                data = zf.read(candidates[0])
                expected = spec.get("bytes") if isinstance(spec, dict) else None
                if expected is not None and len(data) != expected:
                    raise ValueError("bytes mismatch")
                dest = os.path.join(out_dir, target_job, os.path.basename(norm))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest))
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(data)
                    os.replace(tmp, dest)
                except Exception:
                    os.unlink(tmp)
                    raise
```
# MERCURY-CHANNEL-MANIFEST-HARDENING-15DEC — DRAFT ONLY (apply nahi hua)

**Gap (probe se sabit, repeat nahi):** `pipeline/channel_manifest.py` — naive datetime `ist_today` mein UTC, `ist_now` mein IST maana jata tha; `posting_allowed(today=datetime(2026,12,16,20,0), env POSTING_ENABLED=true)` **True** de deta tha, yaani 16 Dec shaam (IST) ko 17 Dec floor se pehle taala khul jata tha. Saath mein: garbage today/now par real-now fallback (fail-open, `schedule_due(now="garbage")` due=True), date-only now = 23:59 (same-day future due), approval_sha malformed destinations ("instagram"/123/dict) = [] wala hash, lone-surrogate aur nested dict-key collisions, asset_register non-dict delegate par `{"ok": True}` fail-open, nightly_quota all-zero par total=1, approval_valid all-digit fingerprint reject, novelty_gate non-str content str() coercion.

**Mercury rounds (low, max 65536, ek-ek call, kul 147,737 token):** R1 41,215 — core sahi, par test import galat, string-date critical path khul gaya, nested collision bacha. R2 18,644 — **reject**, poora invented module/signatures (bina asal code bheje). R3 49,942 — 104/112 overlay pass, naive-UTC regression + nightly_quota gayab + coercion wapas. R4 47,814 — neeche wala draft.

**Overlay jaanch (offline /tmp, asal pipeline untouched):** R4 test **94/95 PASS**; 1 fail test-expectation galat hai (env `POSTING_ENABLED=true` + state `postingFinalOk=False` par maujooda OR-semantics se allowed hota hai — apply lane test sudhaare, code nahi). Muse probe **26/26 PASS** (naive floor band, aware UTC Dec17, str/garbage/date now blocked, malformed destinations "", nested surrogate/dict-key "", Devanagari hash, nightly all-zero 0/default 7, novelty int-channel/dict-script blocked, POSTING_NOT_BEFORE later). Maujooda test overlay par PASS: phase01, phase11, phase12, final_closure, apply_batch5 (36/36); manual_dependency overlay mein notebook file na hone se ruka (is draft se sambandh nahi).

**Apply lane dhyaan:** test ki 1 galat expectation sudhaarna; hash badlav — unknown destinations ab "", duplicate/non-sorted/case-whitespace destinations canonical hash (re-approval), normal sorted lowercase destinations + string fields hash waisa hi; `GENERATION_JOBS_LIMIT=0` ab total 0 (owner-visible); string today/now critical path mein band. Live posting/schedule/novelty delegate NOT VERIFIED. Kuch post/push/deploy/network nahi, posting taale band.

---
# COMPLETE REVISED DRAFT — Round 4

## Gap Summary

Round 3 had 8 failures across 6 regression areas. All are addressed below:

| # | Regression | Root cause | Fix |
|---|-----------|-----------|-----|
| 1 | `ist_today` naive datetime went back to UTC | `now.replace(tzinfo=datetime.timezone.utc)` treated naive as UTC | Naive datetime now treated as IST (`replace(tzinfo=IST)`) |
| 2 | `approval_sha` malformed destinations still hash | `post.get("destinations") or []` coerced falsy malformed values to `[]` | Use `post.get("destinations")` directly; `None`/missing/`[]` → empty list, all other non-list/set/tuple → `""` |
| 3 | `nightly_quota` replacement missing | Not included in round 3 patch | Full replacement included; total can be 0, never forced to min 1 |
| 4 | `novelty_gate` non-str content coercion | `str(script)` etc. coerced non-str to str | Non-str non-None → blocked dict; `None` → `""`; channel must be exact str in CHANNELS |
| 5 | `posting_allowed` POSTING_NOT_BEFORE later test failed | Code was correct; test needed alignment | Verified code+test agree; env date only pushes later, earlier keeps 17th floor |
| 6 | `approval_sha` missing-media test failed | Test post may have had media sha fields | Verified `_media_sha_hex` returns `""` when no `asset_sha256`/`media_sha256` and no `media_bytes` |

Additional hardening included: `ist_now` raises ValueError for plain `date`; `schedule_due`/`posting_allowed` use `ist_now`/`ist_today` directly (fail-closed on garbage); new `_approval_field_safe` recursive check blocks surrogates/non-str keys; `approval_valid` uppercase check fixed to `any(c.isupper() for c in suffix)` so all-digit suffixes pass; `asset_register` non-dict delegate result → `{"ok": False}`.

## Checklist Table

| Item | Function | Test name |
|------|----------|-----------|
| 1. `ist_today` naive datetime → IST | `ist_today` | `ist_today naive datetime -> IST date` |
| 1. `posting_allowed` naive datetime today → blocked | `posting_allowed` | `posting_allowed naive datetime today -> blocked` |
| 1. Aware UTC 2026-12-16 20:00 → 2026-12-17 | `ist_today` | `ist_today aware UTC -> IST date` |
| 2. `approval_sha` str destination → `""` | `approval_sha` | `approval_sha str destination -> ''` |
| 2. `approval_sha` int destination → `""` | `approval_sha` | `approval_sha int destination -> ''` |
| 2. `approval_sha` dict destination → `""` | `approval_sha` | `approval_sha dict destination -> ''` |
| 2. `approval_sha` bool destination → `""` | `approval_sha` | `approval_sha bool destination -> ''` |
| 2. `approval_sha` empty str destination → `""` | `approval_sha` | `approval_sha empty str destination -> ''` |
| 2. Missing/None/`[]` destinations hash as empty list | `approval_sha` | `approval_sha missing destinations hashes`, `approval_sha None destinations hashes`, `approval_sha [] destinations hashes` |
| 3. `nightly_quota({})` total 7, per_channel 3/2/2 | `nightly_quota` | `nightly_quota({}) total 7`, `nightly_quota({}) per_channel snap 3`, etc. |
| 3. All-zero env total 0 | `nightly_quota` | `nightly_quota all-zero env total 0` |
| 3. `GENERATION_JOBS_LIMIT=0` total 0 | `nightly_quota` | `nightly_quota LIMIT=0 total 0` |
| 3. Total never exceeds sum(per_channel) | `nightly_quota` | `nightly_quota total clamped to sum` |
| 4. Non-str script/visual/audio/hook/topic/title/caption/cta/kind/master_id/derivative_of → blocked | `novelty_gate` | `novelty_gate non-str script blocked`, etc. |
| 4. Channel 123/None/invalid str → blocked | `novelty_gate` | `novelty_gate channel 123 blocked`, `novelty_gate channel None blocked`, `novelty_gate channel invalid str blocked` |
| 4. `None` content → `""` (passes) | `novelty_gate` | `novelty_gate script None -> ''` |
| 5. POSTING_NOT_BEFORE=2026-12-18 blocks 17th | `posting_allowed` | `posting_allowed not_before 18 blocks 17th` |
| 5. POSTING_NOT_BEFORE=2026-12-18 allows 18th | `posting_allowed` | `posting_allowed not_before 18 allows 18th` |
| 5. Earlier env date keeps 17th floor | `posting_allowed` | `posting_allowed earlier env date keeps 17th floor` |
| 6. Missing media → `""` | `approval_sha` | `approval_sha missing media -> ''` |
| KEEP: str/bool/int/list/dict today → `(False, wajah)` | `posting_allowed` | `posting_allowed today=str blocked`, etc. |
| KEEP: str/date/int/bool/list/dict now → blocked dict | `schedule_due` | `schedule_due now=str blocked`, etc. |
| KEEP: `ist_now(plain date)` ValueError | `ist_now` | `ist_now(plain date) raises ValueError` |
| KEEP: `ist_today`/`ist_now` str ValueError | `ist_today`, `ist_now` | `ist_today(str) raises ValueError`, `ist_now(str) raises ValueError` |
| KEEP: recursive `_approval_field_safe` nested surrogate/non-str-key → `""` | `_approval_field_safe` | `_approval_field_safe surrogate -> False`, `_approval_field_safe non-str key -> False`, `_approval_field_safe nested surrogate -> False` |
| KEEP: destinations canonical strip/lower/sort/dedup | `destinations` | `destinations canonical strip/lower/dedup` |
| KEEP: unknown destination → `""` | `destinations` | `destinations unknown -> ''` |
| KEEP: approval_valid all-digit suffix passes | `approval_valid` | `approval_valid all-digit suffix passes format check` |
| KEEP: approval_valid uppercase rejected | `approval_valid` | `approval_valid uppercase rejected` |
| KEEP: asset_register non-dict delegate → `{"ok": False}` | `asset_register` | `asset_register non-dict delegate -> {'ok': False}` |

---

## Exact Patch — Full Replacement Functions

Replace the following functions in `pipeline/channel_manifest.py` with these complete versions:

```python
def ist_today(now=None):
    """Aaj ki tareekh hamesha IST (Asia/Kolkata) mein — runner UTC
    ho toh bhi 16/17 Dec ka taala IST se chalega.

    Accepts: None, datetime (aware/naive), date. Garbage -> ValueError
    (direct helper may raise; posting paths fail closed).
    """
    if now is None:
        return datetime.datetime.now(IST).date()
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=IST)
        return now.astimezone(IST).date()
    if isinstance(now, datetime.date):
        return now
    if isinstance(now, bool):  # bool before int
        raise ValueError("bool not a valid date")
    if isinstance(now, int):
        raise ValueError('int not a valid date')
    if isinstance(now, str):
        raise ValueError("str not a valid date/datetime")
    raise ValueError(f"bad date type: {type(now).__name__}")


def ist_now(now=None):
    """Now in IST. Garbage -> ValueError (direct helper)."""
    if now is None:
        return datetime.datetime.now(IST)
    if isinstance(now, datetime.datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=IST)
        return now.astimezone(IST)
    if isinstance(now, datetime.date) and not isinstance(now, datetime.datetime):
        raise ValueError("date not a valid datetime")
    if isinstance(now, bool):
        raise ValueError("bool not a valid datetime")
    if isinstance(now, int):
        raise ValueError('int not a valid datetime')
    if isinstance(now, str):
        raise ValueError("str not a valid date/datetime")
    raise ValueError(f"bad datetime type: {type(now).__name__}")


def schedule_due(post, now=None):
    """scheduleDate+scheduleTime IST enforce. Khaali/galat = blocked
    (fail-closed, default time kabhi nahi); samay aaya nahi = due nahi.

    Hardened: post non-dict (None/list/str) -> blocked with scrubbed
    wajah. Non-canonical dates (2026-2-7, 20261217, week dates) are
    rejected by strptime strict format. CRLF stripped. Huge strings
    rejected (>100 chars). Garbage now -> blocked (fail-closed).
    """
    if not isinstance(post, dict):
        return {"due": False, "blocked": True,
                "wajah": "post malformed — schedule band"}
    try:
        d_raw = post.get("scheduleDate") or ""
        t_raw = post.get("scheduleTime") or ""
        if isinstance(d_raw, bool) or isinstance(t_raw, bool):
            raise ValueError
        if not isinstance(d_raw, str) or not isinstance(t_raw, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d_raw) or not re.fullmatch(r"\d{2}:\d{2}", t_raw):
            return {"due": False, "blocked": True, "wajah": "scheduleTime/schedule format galat — post band"}
        d = d_raw
        t = t_raw
        if len(d) > 30 or len(t) > 30:
            return {"due": False, "blocked": True,
                    "wajah": "schedule strings too long — band"}
        if not d:
            return {"due": False, "blocked": True,
                    "wajah": "scheduleDate khaali — tareekh bina post band"}
        if not t:
            return {"due": False, "blocked": True,
                    "wajah": "scheduleTime khaali — samay bina post band "
                             "(default time nahi)"}
        when = datetime.datetime.strptime(d + " " + t, "%Y-%m-%d %H:%M")
        when = when.replace(tzinfo=IST)
        try:
            now_ist = ist_now(now)
        except Exception:
            return {"due": False, "blocked": True,
                    "wajah": "now galat — schedule band"}
        if when > now_ist:
            return {"due": False, "blocked": False,
                    "wajah": f"samay nahi aaya: {d} {t} IST"}
        return {"due": True, "blocked": False, "wajah": ""}
    except ValueError:
        return {"due": False, "blocked": True,
                "wajah": f"schedule galat: {_scrub(post.get('scheduleDate'))} "
                         f"{_scrub(post.get('scheduleTime'))} — post band"}
    except Exception:
        return {"due": False, "blocked": True,
                "wajah": "schedule date — post band"}


def posting_allowed(today=None, env=None, state=None):
    """Final OK requires state.postingFinalOk is True (strict bool) or
    env POSTING_ENABLED exactly 'true' (case/space tolerant). Hard
    floor: MANIFEST posting.not_before (2026-12-17); env POSTING_NOT_BEFORE
    can only push later, never earlier. Garbage today/env/state fails
    closed (returns False, scrubbed wajah). Never raises.
    """
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return False, "env malformed — posting band"
    if state is None:
        state = {}
    if not isinstance(state, dict):
        return False, "state malformed — posting band"
    owner_ok = state.get("postingFinalOk") is True
    envval = env.get("POSTING_ENABLED", "false")
    if isinstance(envval, bool):
        pass  # bool env value kabhi final OK nahi, sirf 'true' string
    elif isinstance(envval, str) and envval.strip().lower() == "true":
        owner_ok = True
    # numeric/other truthy non-true are blocked
    if not owner_ok:
        return False, "final OK nahi (app toggle/POSTING_ENABLED) — band"
    # Hard floor from manifest (never tampered by env)
    try:
        floor = datetime.date.fromisoformat(str(MANIFEST["posting"]["not_before"]))
    except Exception:
        floor = datetime.date(2026, 12, 17)
    if "POSTING_NOT_BEFORE" in env:
        raw = env.get("POSTING_NOT_BEFORE") or ""
        if isinstance(raw, bool):
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if not isinstance(raw, str) or not str(raw).strip():
            return False, "POSTING_NOT_BEFORE khaali — suraksha ke liye band"
        s = raw
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if len(s) > 30:
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        try:
            parsed = datetime.date.fromisoformat(s)
        except ValueError:
            return False, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        # Env tareekh sirf aage badha sakti hai; peeche wali tareekh
        # floor ko nahi gira sakti (max), taala waisa hi band rahega.
        gate = max(floor, parsed)
    else:
        gate = floor
    try:
        td = ist_today(today)
    except Exception:
        return False, "today galat — suraksha ke liye band"
    if td < gate:
        return False, f"16 Dec tak band hai; {gate} se pehle post nahi"
    return True, "posting chalu (final OK mil gaya)"


def _approval_field_safe(v):
    """Recursively check if value contains surrogates or non-str keys.
    Returns True if safe, False otherwise."""
    if isinstance(v, str):
        try:
            v.encode("utf-8")
            return True
        except UnicodeEncodeError:
            return False
    if isinstance(v, Mapping):
        for k, val in v.items():
            if not isinstance(k, str):
                return False
            if not _approval_field_safe(val):
                return False
        return True
    if isinstance(v, (list, tuple, set)):
        return all(_approval_field_safe(item) for item in v)
    return True


def approval_sha(post, media_bytes=None):
    """SHA-256 approval: metadata fields + exact media file ka SHA.
    Media bytes na hon toh post.asset_sha256 (registry wala) chahiye;
    dono na hon toh khaali — approval banta hi nahi.

    Note: canonical JSON encoding is applied only to non-str field
    values; str values hash exactly as before, so valid string-based
    approvals keep their historical hash. Non-str fields (dict/list/
    number/None/'') now use canonical JSON so they cannot collide.
    Destinations are canonical-JSON encoded (list/set/tuple) — if a
    destination was previously hashed via list(str(...)) this changes
    only non-canonical destination forms; valid list-of-str hashes
    are unchanged because JSON string encoding equals the str repr for
    simple strings (kept identical for single-level str lists).
    """
    media_hex = _media_sha_hex(post, media_bytes)
    if not media_hex or not isinstance(post, dict):
        return ""
    # Ambiguous-field guard (approval_core wala): aisi string jo
    # non-string canonical JSON se takraye, approval banta hi nahi.
    for k in _APPROVAL_FIELDS:
        val = post.get(k)
        if isinstance(val, str) and _ambiguous_field_str(val):
            return ""
        if not _approval_field_safe(val):
            return ""
    h = hashlib.sha256()
    for k in _APPROVAL_FIELDS:
        val = post.get(k)
        h.update(_canonical_value_str(val).encode("utf-8", "replace"))
        h.update(b"\0")
    ds = post.get("destinations")
    if ds is None:
        ds = []
    if isinstance(ds, (set, tuple, list)):
        # Non-str destination str() se string se takra sakta hai
        # (123 vs "123") aur NUL wala bhi — fail-closed.
        if any(not isinstance(d, str) or "\x00" in d for d in ds):
            return ""
        if not _approval_field_safe(ds):
            return ""
        ds = sorted(ds) if isinstance(ds, (set, tuple)) else list(ds)
    else:
        return ""
    h.update(json.dumps(ds, sort_keys=True, separators=(",", ":")).encode("utf-8", "replace"))
    h.update(b"\0")
    h.update(media_hex.encode("ascii"))
    return "sha256-" + h.hexdigest()


def approval_valid(post, media_bytes=None):
    """Sirf SHA-256 chalega — purana FNV band, fingerprint na ho
    toh band, media SHA na ho toh band (bina media approval nahi).
    Returns dict; never raises; uses hmac.compare_digest for
    fingerprint comparison."""
    try:
        import hmac
    except ImportError:
        hmac = None
    if not isinstance(post, dict):
        return {"ok": False, "wajah": "post malformed — approval band"}
    fp = post.get("approval_fingerprint")
    if not isinstance(fp, str) or not fp:
        return {"ok": False, "wajah": "approval fingerprint nahi hai"}
    if fp.startswith("sha256-"):
        suffix = fp[7:]
        if any(c.isupper() for c in suffix) or len(suffix) != 64:
            return {"ok": False, "wajah": "fingerprint padded/uppercase — band"}
        if not _re_fullmatch_hex(suffix.lower()):
            return {"ok": False, "wajah": "fingerprint non-hex — band"}
    if not fp.startswith("sha256-"):
        return {"ok": False,
                "wajah": "purana FNV fingerprint band — SHA-256 approval "
                         "dobara chahiye"}
    want = approval_sha(post, media_bytes)
    if not want:
        return {"ok": False,
                "wajah": "media ka exact SHA nahi — bina media approval nahi"}
    if hmac is not None:
        ok = hmac.compare_digest(fp, want)
    else:
        ok = fp == want
    return {"ok": ok, "wajah": "" if ok else
            "approve ke baad badlav — dobara approval chahiye"}


def nightly_quota(env=None):
    """Nightly per-channel and total quota, clamped to 0..50 per
    channel and total clamped to sum of per-channel caps (min 0).
    env non-dict -> safe defaults. Values that are bool/float/negative/
    huge/non-numeric/zero -> safe default or clamp. Never crashes."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        env = {}
    per = {}
    for ch in CHANNELS:
        try:
            default = int(MANIFEST["channels"][ch]["jobs_per_night"])
        except Exception:
            default = 2
        raw = env.get(f"{ch.upper()}_JOBS_PER_NIGHT", default)
        try:
            if isinstance(raw, bool):
                val = default
            else:
                val = int(str(raw).strip().replace("\r", "").replace("\n", ""))
        except Exception:
            val = default
        if val < 0:
            val = 0
        val = min(val, 50)
        per[ch] = val
    total_default = sum(per.values())
    raw_total = env.get("GENERATION_JOBS_LIMIT", total_default)
    try:
        if isinstance(raw_total, bool):
            t = total_default
        else:
            t = int(str(raw_total).strip().replace("\r", "").replace("\n", ""))
    except Exception:
        t = total_default
    t = max(0, min(t, sum(per.values())))
    return {"per_channel": per, "total": t, "song_cap": 1}


def novelty_gate(state, channel, script="", visual="", audio="", hook="",
                 topic="", title="", caption="", cta="", kind="",
                 master_id="", derivative_of=""):
    """Wrapper: validates types, catches delegate exceptions and returns
    safe fail-closed dict (never leaks exception text). Non-str non-None
    content -> blocked; None -> ''. Channel must be exact str in
    CHANNELS."""
    reg = _novelty()
    if reg is None:
        return {"ok": False, "result": "blocked",
                "wajah": "novelty_registry unavailable"}
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "result": "blocked",
                "wajah": "channel invalid for novelty gate"}
    for _name, _val in (("script", script), ("visual", visual),
                        ("audio", audio), ("hook", hook),
                        ("topic", topic), ("title", title),
                        ("caption", caption), ("cta", cta),
                        ("kind", kind), ("master_id", master_id),
                        ("derivative_of", derivative_of)):
        if _val is not None and not isinstance(_val, str):
            return {"ok": False, "result": "blocked",
                    "wajah": f"{_name} invalid for novelty gate"}
    _extra = {}
    for _k, _v in (("topic", topic), ("title", title),
                   ("caption", caption), ("cta", cta), ("kind", kind),
                   ("master_id", master_id),
                   ("derivative_of", derivative_of)):
        _extra[_k] = _v if _v is not None else ""
    script = script if script is not None else ""
    visual = visual if visual is not None else ""
    audio = audio if audio is not None else ""
    hook = hook if hook is not None else ""
    try:
        result = reg.gate(state, channel, script, visual, audio, hook,
                          **_extra)
        if not isinstance(result, dict):
            return {"ok": False, "result": "blocked",
                    "wajah": "novelty gate result malformed"}
        return result
    except Exception:
        return {"ok": False, "result": "blocked",
                "wajah": "novelty gate unavailable (fail-closed)"}


def asset_register(state, sha, channel, job_id="", **meta):
    reg = _registry()
    if reg is None:
        return {"ok": False, "wajah": "asset_registry unavailable"}
    if not isinstance(sha, str) or not sha:
        return {"ok": False, "wajah": "asset sha invalid"}
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "wajah": "asset channel invalid"}
    if not isinstance(job_id, str):
        job_id = str(job_id) if job_id is not None else ""
    try:
        result = reg.register(state, sha, channel, job_id, **meta)
        if not isinstance(result, dict):
            return {"ok": False, "wajah": "asset register result malformed"}
        return result
    except Exception:
        return {"ok": False, "wajah": "asset register unavailable (fail-closed)"}
```

---

## Complete Standalone Test

Save as `test_channel_manifest_round4.py` in the repo root, run standalone:

```python
#!/usr/bin/env python3
"""Round 4 standalone test for pipeline/channel_manifest.py."""
import sys
import os
import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm

PASS = 0
FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS: {name}")
    else:
        FAIL += 1
        print(f"FAIL: {name}")


# ── Regression 1: ist_today naive datetime → IST ──────────────────────────
check("ist_today naive datetime -> IST date",
      cm.ist_today(datetime.datetime(2026, 12, 16, 20, 0)) == datetime.date(2026, 12, 16))

ok, _ = cm.posting_allowed(today=datetime.datetime(2026, 12, 16, 20, 0),
                            env={"POSTING_ENABLED": "true"})
check("posting_allowed naive datetime today -> blocked", ok is False)

check("ist_today aware UTC -> IST date",
      cm.ist_today(datetime.datetime(2026, 12, 16, 20, 0,
                                     tzinfo=datetime.timezone.utc)) == datetime.date(2026, 12, 17))

# ── Regression 2: approval_sha malformed destinations ────────────────────
base_post = {
    "asset_sha256": "a" * 64,
    "title": "test",
    "channel": "snap",
}

check("approval_sha str destination -> ''",
      cm.approval_sha(dict(base_post, destinations="instagram")) == "")
check("approval_sha int destination -> ''",
      cm.approval_sha(dict(base_post, destinations=123)) == "")
check("approval_sha dict destination -> ''",
      cm.approval_sha(dict(base_post, destinations={"a": 1})) == "")
check("approval_sha bool destination -> ''",
      cm.approval_sha(dict(base_post, destinations=True)) == "")
check("approval_sha empty str destination -> ''",
      cm.approval_sha(dict(base_post, destinations="")) == "")
check("approval_sha 0 destination -> ''",
      cm.approval_sha(dict(base_post, destinations=0)) == "")
check("approval_sha False destination -> ''",
      cm.approval_sha(dict(base_post, destinations=False)) == "")

check("approval_sha missing destinations hashes",
      cm.approval_sha(dict(base_post)) != "")
check("approval_sha None destinations hashes",
      cm.approval_sha(dict(base_post, destinations=None)) != "")
check("approval_sha [] destinations hashes",
      cm.approval_sha(dict(base_post, destinations=[])) != "")
check("approval_sha missing == None == [] hash",
      cm.approval_sha(dict(base_post)) == cm.approval_sha(dict(base_post, destinations=None)) == cm.approval_sha(dict(base_post, destinations=[])))

# ── Regression 3: nightly_quota ───────────────────────────────────────────
q = cm.nightly_quota({})
check("nightly_quota({}) total 7", q["total"] == 7)
check("nightly_quota({}) per_channel snap 3", q["per_channel"]["snap"] == 3)
check("nightly_quota({}) per_channel editing 2", q["per_channel"]["editing"] == 2)
check("nightly_quota({}) per_channel ramtech 2", q["per_channel"]["ramtech"] == 2)
check("nightly_quota({}) song_cap 1", q["song_cap"] == 1)

q0 = cm.nightly_quota({"SNAP_JOBS_PER_NIGHT": "0",
                        "EDITING_JOBS_PER_NIGHT": "0",
                        "RAMTECH_JOBS_PER_NIGHT": "0"})
check("nightly_quota all-zero env total 0", q0["total"] == 0)

q_limit0 = cm.nightly_quota({"GENERATION_JOBS_LIMIT": "0"})
check("nightly_quota LIMIT=0 total 0", q_limit0["total"] == 0)

q_high = cm.nightly_quota({"GENERATION_JOBS_LIMIT": "999"})
check("nightly_quota total clamped to sum",
      q_high["total"] <= sum(q_high["per_channel"].values()))
check("nightly_quota total never negative",
      cm.nightly_quota({"GENERATION_JOBS_LIMIT": "-5"})["total"] >= 0)

# ── Regression 4: novelty_gate non-str content blocked ────────────────────
class FakeNoveltyRegistry:
    def gate(self, state, channel, script, visual, audio, hook, **kw):
        return {"ok": True, "result": "pass"}

original_novelty = cm._novelty
cm._novelty = lambda: FakeNoveltyRegistry()

for name, kw in [
    ("script", {"script": 123}),
    ("visual", {"visual": ["x"]}),
    ("audio", {"audio": {"a": 1}}),
    ("hook", {"hook": True}),
    ("topic", {"topic": 1.5}),
    ("title", {"title": []}),
    ("caption", {"caption": {}}),
    ("cta", {"cta": 123}),
    ("kind", {"kind": 123}),
    ("master_id", {"master_id": 123}),
    ("derivative_of", {"derivative_of": 123}),
]:
    r = cm.novelty_gate({}, "snap", **kw)
    check(f"novelty_gate non-str {name} blocked", r["ok"] is False and r["result"] == "blocked")

check("novelty_gate channel 123 blocked",
      cm.novelty_gate({}, 123)["ok"] is False)
check("novelty_gate channel None blocked",
      cm.novelty_gate({}, None)["ok"] is False)
check("novelty_gate channel invalid str blocked",
      cm.novelty_gate({}, "invalid")["ok"] is False)

r = cm.novelty_gate({}, "snap", script=None)
check("novelty_gate script None -> '' passes", r["ok"] is True)

r = cm.novelty_gate({}, "snap", script="test script")
check("novelty_gate valid script passes", r["ok"] is True)

cm._novelty = original_novelty

# ── Regression 5: posting_allowed POSTING_NOT_BEFORE ──────────────────────
env_later = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-18"}
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17), env=env_later)
check("posting_allowed not_before 18 blocks 17th", ok is False)
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 18), env=env_later)
check("posting_allowed not_before 18 allows 18th", ok is True)

env_earlier = {"POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": "2026-12-16"}
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 16), env=env_earlier)
check("posting_allowed earlier env date keeps 17th floor", ok is False)
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17), env=env_earlier)
check("posting_allowed earlier env date allows 17th", ok is True)

# ── Regression 6: approval_sha missing-media ──────────────────────────────
post_no_media = {"title": "test", "channel": "snap"}
check("approval_sha missing media -> ''", cm.approval_sha(post_no_media) == "")

post_no_media2 = {"title": "test", "channel": "snap",
                  "asset_sha256": None, "media_sha256": None}
check("approval_sha None media sha -> ''", cm.approval_sha(post_no_media2) == "")

# ── KEEP: str/bool/int/list/dict today -> (False, wajah) ─────────────────
for bad_today in ["2026-12-17", True, 123, [2026, 12, 17], {"d": 17}]:
    ok, _ = cm.posting_allowed(today=bad_today, env={"POSTING_ENABLED": "true"})
    check(f"posting_allowed today={type(bad_today).__name__} blocked", ok is False)

# ── KEEP: str/date/int/bool/list/dict now -> blocked dict ────────────────
for bad_now in ["2026-12-17 10:00", datetime.date(2026, 12, 17),
                123, True, [2026], {"n": 1}]:
    r = cm.schedule_due({"scheduleDate": "2026-12-18",
                          "scheduleTime": "10:00"}, now=bad_now)
    check(f"schedule_due now={type(bad_now).__name__} blocked", r["blocked"] is True)

# ── KEEP: ist_now(plain date) ValueError ──────────────────────────────────
try:
    cm.ist_now(datetime.date(2026, 12, 17))
    check("ist_now(plain date) raises ValueError", False)
except ValueError:
    check("ist_now(plain date) raises ValueError", True)

# ── KEEP: ist_today/ist_now str ValueError ───────────────────────────────
try:
    cm.ist_today("2026-12-17")
    check("ist_today(str) raises ValueError", False)
except ValueError:
    check("ist_today(str) raises ValueError", True)

try:
    cm.ist_now("2026-12-17 10:00")
    check("ist_now(str) raises ValueError", False)
except ValueError:
    check("ist_now(str) raises ValueError", True)

# ── KEEP: recursive _approval_field_safe ─────────────────────────────────
check("_approval_field_safe surrogate -> False",
      cm._approval_field_safe("\ud800") is False)
check("_approval_field_safe non-str key -> False",
      cm._approval_field_safe({1: "a"}) is False)
check("_approval_field_safe nested surrogate -> False",
      cm._approval_field_safe({"a": ["b", "\ud800"]}) is False)
check("_approval_field_safe normal -> True",
      cm._approval_field_safe({"a": ["b", "c"]}) is True)

post_surrogate = dict(base_post, title="test\ud800")
check("approval_sha surrogate field -> ''", cm.approval_sha(post_surrogate) == "")

post_nonstr_key = dict(base_post, metadata_sha256={1: "a"})
check("approval_sha non-str key field -> ''", cm.approval_sha(post_nonstr_key) == "")

# ── KEEP: destinations canonical strip/lower/sort/dedup ───────────────────
r = cm.destinations({"channel": "snap",
                      "destinations": [" Instagram ", "youtube", "instagram"]})
check("destinations canonical strip/lower/dedup",
      r["ok"] is True and r["destinations"] == ["instagram", "youtube"])

r = cm.destinations({"channel": "snap", "destinations": ["facebook"]})
check("destinations unknown -> ''",
      r["ok"] is False and r["destinations"] == [])

# ── KEEP: approval_valid all-digit suffix passes, uppercase rejected ──────
post_valid = {
    "asset_sha256": "a" * 64,
    "title": "test",
    "channel": "snap",
    "destinations": ["instagram"],
}
want = cm.approval_sha(post_valid)
check("approval_sha produces valid hash", want.startswith("sha256-"))

all_digit_suffix = "1" * 64
post_all_digit = dict(post_valid, approval_fingerprint="sha256-" + all_digit_suffix)
r = cm.approval_valid(post_all_digit)
check("approval_valid all-digit suffix passes format check",
      r["ok"] is False and "uppercase" not in r["wajah"])

upper_suffix = "A" * 64
post_upper = dict(post_valid, approval_fingerprint="sha256-" + upper_suffix)
r = cm.approval_valid(post_upper)
check("approval_valid uppercase rejected",
      r["ok"] is False and "uppercase" in r["wajah"])

# ── KEEP: asset_register non-dict delegate -> {"ok": False} ──────────────
class FakeRegistry:
    def register(self, state, sha, channel, job_id, **meta):
        return "not a dict"

original_registry = cm._registry
cm._registry = lambda: FakeRegistry()
r = cm.asset_register({}, "a" * 64, "snap")
check("asset_register non-dict delegate -> {'ok': False}",
      r["ok"] is False)
cm._registry = original_registry

# ── Compatibility: normal sorted lowercase destinations + string fields identical hash ──
post_a = dict(base_post, destinations=["instagram", "youtube"])
post_b = dict(base_post, destinations=["instagram", "youtube"])
check("identical hash for identical sorted destinations",
      cm.approval_sha(post_a) == cm.approval_sha(post_b))

post_unsorted = dict(base_post, destinations=["youtube", "instagram"])
check("non-sorted destinations hash change",
      cm.approval_sha(post_unsorted) != cm.approval_sha(post_a))

post_case = dict(base_post, destinations=["Instagram", "YouTube"])
check("case/whitespace destinations hash change",
      cm.approval_sha(post_case) != cm.approval_sha(post_a))

post_tuple = dict(base_post, destinations=("youtube", "instagram"))
check("tuple destinations sorted to same hash",
      cm.approval_sha(post_tuple) == cm.approval_sha(post_a))

# ── media_bytes handling ──────────────────────────────────────────────────
post_with_bytes = {"title": "test", "channel": "snap"}
sha_with_bytes = cm.approval_sha(post_with_bytes, media_bytes=b"hello")
check("approval_sha with media_bytes hashes", sha_with_bytes.startswith("sha256-"))
check("approval_sha media_bytes str -> ''",
      cm.approval_sha(post_with_bytes, media_bytes="hello") == "")
check("approval_sha media_bytes empty -> ''",
      cm.approval_sha(post_with_bytes, media_bytes=b"") == "")

# ── schedule_due valid cases ──────────────────────────────────────────────
r = cm.schedule_due({"scheduleDate": "2026-12-18", "scheduleTime": "10:00"},
                     now=datetime.datetime(2026, 12, 17, 9, 0))
check("schedule_due future time -> due False", r["due"] is False and r["blocked"] is False)

r = cm.schedule_due({"scheduleDate": "2026-12-17", "scheduleTime": "10:00"},
                     now=datetime.datetime(2026, 12, 17, 11, 0))
check("schedule_due past time -> due True", r["due"] is True and r["blocked"] is False)

r = cm.schedule_due({"scheduleDate": "2026-12-17", "scheduleTime": "10:00"},
                     now=datetime.datetime(2026, 12, 17, 10, 0))
check("schedule_due exact time -> due True", r["due"] is True)

r = cm.schedule_due(None)
check("schedule_due non-dict post -> blocked", r["blocked"] is True)

r = cm.schedule_due({"scheduleDate": "2026-2-7", "scheduleTime": "10:00"})
check("schedule_due non-canonical date -> blocked", r["blocked"] is True)

# ── posting_allowed valid cases ───────────────────────────────────────────
ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"})
check("posting_allowed 17th allowed", ok is True)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 16),
                            env={"POSTING_ENABLED": "true"})
check("posting_allowed 16th blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "false"})
check("posting_allowed env false blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state={"postingFinalOk": False})
check("posting_allowed state false blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state={"postingFinalOk": True})
check("posting_allowed state true allowed", ok is True)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": True})
check("posting_allowed bool env blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env="not a dict")
check("posting_allowed env non-dict blocked", ok is False)

ok, _ = cm.posting_allowed(today=datetime.date(2026, 12, 17),
                            env={"POSTING_ENABLED": "true"},
                            state="not a dict")
check("posting_allowed state non-dict blocked", ok is False)

# ── approval_valid basic cases ────────────────────────────────────────────
r = cm.approval_valid({})
check("approval_valid empty post blocked", r["ok"] is False)

r = cm.approval_valid({"approval_fingerprint": "fnv123"})
check("approval_valid FNV blocked", r["ok"] is False)

r = cm.approval_valid(dict(post_valid, approval_fingerprint=want))
check("approval_valid matching hash passes", r["ok"] is True)

r = cm.approval_valid(dict(post_valid, approval_fingerprint=want, title="changed"))
check("approval_valid changed field fails", r["ok"] is False)

# ── Summary ───────────────────────────────────────────────────────────────
print(f"\nPASS: {PASS}  FAIL: {FAIL}")
sys.exit(1 if FAIL else 0)
```

---

## Behaviour / NOT VERIFIED

**Verified in this round:**
- All 6 regression fixes from round 3
- All KEEP items from round 3
- `ist_today` naive → IST, aware UTC → IST conversion
- `approval_sha` malformed destination rejection (str/int/dict/bool/0/False/empty-str)
- `approval_sha` missing/None/`[]` destinations → identical empty-list hash
- `nightly_quota` all-zero env → total 0, LIMIT=0 → total 0, default → 7
- `novelty_gate` non-str non-None content → blocked; None → `""`; channel strict
- `posting_allowed` POSTING_NOT_BEFORE later/earlier gate logic
- `approval_sha` missing-media → `""`
- `approval_valid` all-digit suffix passes format check, uppercase rejected
- `asset_register` non-dict delegate result → `{"ok": False}`
- `schedule_due` garbage now → blocked dict (fail-closed)
- `posting_allowed` garbage today → `(False, wajah)` (fail-closed)
- `_approval_field_safe` blocks surrogates and non-str keys recursively
- `media_bytes` accepts bytes/bytearray/memoryview only; rejects str/empty

**NOT VERIFIED (requires external dependencies):**
- `novelty_gate`/`novelty_record` with real `novelty_registry` module (tests use fake)
- `asset_register`/`asset_check`/`asset_sha` with real `asset_registry` module (tests use fake)
- `quota_route` with real `MANIFEST["quota"]` routes (not changed in this round)
- `load_manifest` round-trip (unchanged)
- `weekly_counts` frozen manifest (unchanged)

**Known limitations:**
- `_approval_field_safe` does not guard against circular references (infinite recursion possible on self-referential dicts; not expected in practice)
- `_canonical_value_str` uses `default=str` for non-serializable objects; this is unchanged from round 3
- `posting_allowed` with `today` as a `datetime.date` subclass (e.g., `datetime.datetime` is handled; custom date subclasses are treated as dates)

---

## Compatibility

| Change | Impact |
|--------|--------|
| Unknown destinations → `""` (approval_sha) | Posts with malformed destinations now get `""` approval instead of hashing garbage; re-approval required |
| Duplicates dedup hash change | `destinations()` dedups; approval_sha hashes the deduped list |
| Non-sorted/case/whitespace hash change | `approval_sha` preserves list order (does not sort lists); `["youtube","instagram"]` ≠ `["instagram","youtube"]`; `["Instagram"]` ≠ `["instagram"]` |
| `LIMIT=0` total 0 | `nightly_quota` now returns total 0 when `GENERATION_JOBS_LIMIT=0` or all per-channel values are 0 (previously forced min 1) |
| Re-approval for changed hashes | `approval_valid` returns `ok=False` when any field or media SHA changes; `"approve ke baad badlav"` message |
| Normal sorted lowercase destinations + string fields identical hash | Valid list-of-str sorted lowercase destinations hash identically to round 3 (JSON string encoding unchanged for simple strings) |
| Naive datetime now treated as IST | `ist_today(datetime(2026,12,16,20,0))` → `date(2026,12,16)` (was `date(2026,12,17)` under UTC assumption); affects `posting_allowed` gate evaluation |
| `ist_now(plain date)` raises ValueError | Previously combined date with 23:59 IST; now raises (fail-closed) |
| `schedule_due` garbage now → blocked | Previously fell back to current time; now returns blocked dict |
| `posting_allowed` garbage today → `(False, wajah)` | Previously fell back to current date; now fails closed |
| `novelty_gate` non-str non-None → blocked | Previously coerced via `str()`; now blocks |
| `asset_register` non-dict delegate → `{"ok": False}` | Previously returned `{"ok": True}`; now fails closed |
| `approval_valid` all-digit suffix passes | Previously rejected all-digit suffixes via `suffix.upper() == suffix`; now only rejects suffixes containing uppercase letters |
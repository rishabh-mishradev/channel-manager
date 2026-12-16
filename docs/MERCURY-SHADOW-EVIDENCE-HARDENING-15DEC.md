# Mercury Draft — shadow_evidence false-PASS hardening (15 Dec 2026)

**Status: DRAFT ONLY, asal pipeline apply NAHI kiya.** Batch18 ke baad naye
cycle ka **2nd unapplied draft** hai (1st media_probe output-proof). 10 draft
ya repeat gap par pehle apply lane chalegi.

## Gap (probe se sabit, untouched, repeat nahi)

7-din shadow ka saboot `pipeline/shadow_evidence.py` hai, par probe par:
7 PASS din, har payload repeat=5 posting_attempts=2, phir bhi
`evaluate_pass_fail(chain, {short:20,long_song:1}, 0, 0, [])` =
**PASS, ready_for_owner_final_ok True** (caller 0 ne payload chhupaya,
khaali approval list bhi pass). Khaali chain verify valid, truncated chain
valid, items=1 ready=99 failed=50 accepted, quota key `api_key` accepted,
10000-char reason accepted, append par publishing_permission=True +
posting_attempts=9 accepted aur verify valid, status READY (capital) bina
proof PASS.

## Mercury rounds

Low, max 65536, ek-ek call, kul **134,709 token** (R1 16,859 + corrected
R2 51,924 + corrected R3 65,926). R1 overlay 23/35, R2 mein totals-sum
crash, R3 overlay **36/38 PASS**.

## Jaanch (offline /tmp overlay, asal pipeline untouched)

- Naya hardening test 37 mein 36 PASS; 1 FAIL test ki galat ummeed hai:
  `retry-after: "30.5"` par asal provider_quota retry_after=0 deta hai,
  Mercury test 30 maangta hai — apply lane test ko "30" kare, code dheela
  na kare (asal "30" par 30 aata hai, jaancha).
- Maujooda test_probe 1 ERROR intended behaviour badlav se: duplicate
  day_index append ab ValueError deta hai; apply lane fixture ko
  assertRaises kare + 21 distinct fingerprint (format(i,"064x")).
- Muse probe dobara: PASS+repeat build ValueError, secret value redact
  (key+value dono), PARTIAL payload repeat/posting + caller 0 + khaali
  approval = FAIL, khaali chain verify invalid.
- Apply lane dhyaan: test fixture mein nakli secret value
  (abc123/hunter2 jaise) secret-scan par laal ho sakte hain, AA-fake roop do.

## Apply-ready

Draft ke roop mein haan — poori file replacement + naya test, upar ke
2 fixture sudhaar ke saath, phir poori suite. Behaviour: khaali/duplicate
approval kabhi PASS nahi, payload repeat/posting caller se nahi chhupega,
PASS din failed/blocked/repeat/posting ke saath bane hi nahi, secret
quota-key/redact, append duplicate/out-of-order ValueError, khaali chain
invalid. Tail-truncation hash-chain se pakdi nahi jaati (NOT VERIFIED,
evaluate 7-din ginati se pakadta hai). Asal 7-din shadow run NOT EXECUTED.
Koi post/deploy/push/network/secrets/migration nahi, posting taale band.

---

## (1) Gap Summary

The round-1 module had two exact bugs plus one test that needed updating:

- **`evaluate_pass_fail` crash**: `total_short = sum((b.get("payload") or {}).get("items") or {} .get("short", 0) ...)` — if `items` is not a dict (e.g. a string), `.get` raises `AttributeError`; if `items` is an int, `int or {}` returns the int and `.get` raises `AttributeError`. Also, the cross-check ran even when no block carried `short`/`long_song` keys, causing false contradictions for the default fixture `items={items:3, ready:3}`.
- **`classify_retry` returned 0 for header retry-after 30**: the clamp logic failed to pass through the real `classify_http_error` return value when `retry_after` was a string like `"30"` (or when the function didn't populate it and we needed to fall back to the header).
- **`test_evaluate_totals_contradict_payloads`** needed updating to use items that actually carry `short`/`long_song` keys, since the hardened cross-check only runs when those keys are present.

---

## (2) Replacement Module — `pipeline/shadow_evidence.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_evidence.py — Phase 9 seven-day shadow evidence (hardened).

Pure offline: network/file-write/secret/posting nahi.
publishing_permission hamesha False. Cadence WEEKLY hai:
20 short/week + 1 song/week (daily nahi).
shadow_run.run_shadow ke upar: hash-chain evidence, daily owner
report, pass/fail kasauti, quota simulation, approval-player saboot.
"""
import copy
import datetime
import hashlib
import json
import re

try:
    from .provider_quota import pick_route, classify_http_error, record_usage
    from .channel_manifest import weekly_counts
except Exception:  # flat pipeline usage
    try:
        from provider_quota import (pick_route, classify_http_error,
                                    record_usage)
        from channel_manifest import weekly_counts
    except Exception:  # fail-closed: nakli ready kabhi nahi
        pick_route = classify_http_error = record_usage = None
        weekly_counts = None

GENESIS = "0" * 64
_SHA = re.compile(r"^[0-9a-f]{64}$")
_VERDICTS = ("PASS", "PARTIAL", "FAIL")
_KINDS = ("song", "image", "script", "voice")
_ITEM_KEYS = ("items", "ready", "waiting", "blocked", "failed",
              "short", "long_song")
_SECRET_QUOTA_KEYS = ("api_key", "token", "secret", "password")
_MAX_REASONS = 20
_MAX_REASON_LEN = 300
_MAX_LOCK_WARNING_LEN = 300
_MAX_QUOTA_ITEMS = 1000
_MAX_COUNT = 10_000_000
_REDACTED = "[REDACTED]"
_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|token|secret|password|auth|credential|private[_-]?key)"
    r"(?:\s*[:=]\s*[^\s,;]+|\s+\S+(?:\s+\S+)*)?"
)


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _safe_int(v):
    """Return v if it's a non-negative int, else None."""
    if _int(v) and v >= 0:
        return v
    return None


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _hash(obj):
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _date(v):
    if not isinstance(v, str):
        return None
    try:
        d = datetime.date.fromisoformat(v)
    except ValueError:
        return None
    return d if d.isoformat() == v else None


def _redact_secret_text(text):
    """Redact secret-like text (e.g. 'api_key=abc123') before storing."""
    if not isinstance(text, str):
        return text
    return _SECRET_PATTERN.sub(_REDACTED, text)


def _clean_counts(d, keys=None):
    """Strict count cleaning: raises on malformed/huge/secret-like values."""
    if not isinstance(d, dict):
        raise ValueError("counts dict nahi")
    out = {}
    for k, v in d.items():
        if not isinstance(k, str):
            raise ValueError("count key str nahi")
        if keys and k not in keys:
            continue
        if not _int(v) or v < 0:
            raise ValueError(f"count {k} non-negative int nahi")
        if v > _MAX_COUNT:
            raise ValueError(f"count {k} bahut bada")
        out[k] = v
    return out


def _validate_quota(quota):
    """Validate quota dict: keys must be str, non-secret, bounded."""
    if not isinstance(quota, dict):
        raise ValueError("quota dict nahi")
    if len(quota) > _MAX_QUOTA_ITEMS:
        raise ValueError("quota bahut bada")
    for k, v in quota.items():
        if not isinstance(k, str):
            raise ValueError("quota key str nahi")
        if k.lower() in _SECRET_QUOTA_KEYS or _SECRET_PATTERN.search(k):
            raise ValueError("quota key secret-like hai")
        if len(k) > 100:
            raise ValueError("quota key oversized")
        if not _int(v) or v < 0:
            raise ValueError("quota value non-negative int nahi")
        if v > _MAX_COUNT:
            raise ValueError("quota value bahut bada")
    return dict(quota)


def _validate_approval_proofs(proofs):
    """Validate approval_proofs dict; returns cleaned dict or raises."""
    if not isinstance(proofs, dict):
        raise ValueError("approval_proofs dict nahi")
    out = {}
    for k in ("ready", "checked", "missing"):
        if k in proofs:
            if not _int(proofs[k]) or proofs[k] < 0:
                raise ValueError(f"approval_proofs.{k} non-negative int nahi")
            if proofs[k] > _MAX_COUNT:
                raise ValueError(f"approval_proofs.{k} bahut bada")
            out[k] = proofs[k]
    if "ready" in out and "checked" in out and out["checked"] > out["ready"]:
        raise ValueError("approval checked > ready")
    if ("ready" in out and "checked" in out and "missing" in out
            and out["missing"] != out["ready"] - out["checked"]):
        raise ValueError("approval missing != ready - checked")
    return out


def _validate_reasons(reasons):
    """Validate reasons list; truncate length and each string."""
    if not isinstance(reasons, list) or not all(
            isinstance(r, str) for r in reasons):
        raise ValueError("reasons list[str] nahi")
    cleaned = [_redact_secret_text(r)[:_MAX_REASON_LEN] for r in reasons]
    return cleaned[:_MAX_REASONS]


def _validate_lock_warning(lock_warning):
    if not isinstance(lock_warning, str):
        raise ValueError("lock_warning str nahi")
    return _redact_secret_text(lock_warning)[:_MAX_LOCK_WARNING_LEN]


def _validate_items(items):
    """Validate items dict and cross-check counts."""
    if not isinstance(items, dict):
        raise ValueError("items dict nahi")
    cleaned = _clean_counts(items, _ITEM_KEYS)
    if "items" in cleaned:
        total = cleaned.get("items", 0)
        for k in ("ready", "waiting", "blocked", "failed", "short", "long_song"):
            if k in cleaned and cleaned[k] > total:
                raise ValueError(f"count {k} > items")
        if all(k in cleaned for k in ("ready", "waiting", "blocked", "failed")):
            if (cleaned["ready"] + cleaned["waiting"] + cleaned["blocked"]
                    + cleaned["failed"] > total):
                raise ValueError("ready+waiting+blocked+failed > items")
    return cleaned


def build_daily_evidence(day_index, date_str, verdict, items, quota,
                         repeats, posting_attempts, lock_warning,
                         approval_proofs, reasons):
    """Ek din ka evidence event; malformed par ValueError (fail-closed)."""
    if not _int(day_index) or not 0 <= day_index <= 6:
        raise ValueError("day_index 0..6 hona chahiye")
    if _date(date_str) is None:
        raise ValueError("date ISO galat")
    if verdict not in _VERDICTS:
        raise ValueError("verdict galat")
    if not _int(repeats) or repeats < 0:
        raise ValueError("repeats galat")
    if not _int(posting_attempts) or posting_attempts < 0:
        raise ValueError("posting_attempts galat")
    if verdict == "PASS" and (repeats > 0 or posting_attempts > 0):
        raise ValueError("PASS with repeat/posting_attempts > 0")

    cleaned_items = _validate_items(items)
    cleaned_quota = _validate_quota(quota)
    cleaned_proofs = _validate_approval_proofs(approval_proofs)
    cleaned_reasons = _validate_reasons(reasons)
    cleaned_lock = _validate_lock_warning(lock_warning)

    if verdict == "PASS":
        if cleaned_items.get("failed", 0) > 0 or cleaned_items.get("blocked", 0) > 0:
            raise ValueError("PASS with failed/blocked > 0")
        if cleaned_items.get("items", 0) > 0:
            if cleaned_items.get("ready", 0) != cleaned_items.get("items", 0):
                raise ValueError("PASS ready != items")

    return {"day_index": day_index, "date": date_str,
            "type": "daily_summary",
            "payload": {"verdict": verdict,
                        "items": cleaned_items,
                        "quota": cleaned_quota,
                        "repeat": repeats,
                        "posting_attempts": posting_attempts,
                        "publishing_permission": False,
                        "lock_warning": cleaned_lock,
                        "approval_proofs": cleaned_proofs,
                        "reasons": cleaned_reasons}}


class EvidenceChain:
    """Append-only hash chain; tamper/reorder/delete/duplicate pakda jata hai."""

    def __init__(self):
        self.blocks = []

    def append(self, event):
        if not isinstance(event, dict) or "payload" not in event:
            raise ValueError("event malformed")
        if not _int(event.get("day_index")) or not 0 <= event["day_index"] <= 6:
            raise ValueError("day_index 0..6 hona chahiye")
        if _date(event.get("date")) is None:
            raise ValueError("date ISO galat")
        if event.get("type") is not None and event.get("type") != "daily_summary":
            raise ValueError("type daily_summary nahi")
        payload = event["payload"]
        if not isinstance(payload, dict):
            raise ValueError("payload dict nahi")
        if payload.get("verdict") not in _VERDICTS:
            raise ValueError("verdict galat")
        if payload.get("publishing_permission") is True:
            raise ValueError("publishing_permission True nahi ho sakta")
        if not _int(payload.get("repeat", 0)) or payload.get("repeat", 0) < 0:
            raise ValueError("repeat galat")
        if not _int(payload.get("posting_attempts", 0)) or payload.get("posting_attempts", 0) < 0:
            raise ValueError("posting_attempts galat")
        if payload.get("verdict") == "PASS":
            if payload.get("repeat", 0) > 0 or payload.get("posting_attempts", 0) > 0:
                raise ValueError("PASS with repeat/posting_attempts > 0")
            items = payload.get("items")
            if not isinstance(items, dict):
                raise ValueError("items dict nahi")
            failed = _safe_int(items.get("failed", 0))
            blocked = _safe_int(items.get("blocked", 0))
            if failed is None or blocked is None:
                raise ValueError("items failed/blocked non-int")
            if failed > 0 or blocked > 0:
                raise ValueError("PASS with failed/blocked > 0")
            proofs = payload.get("approval_proofs")
            if not isinstance(proofs, dict):
                raise ValueError("approval_proofs dict nahi")
            checked = _safe_int(proofs.get("checked", 0))
            ready = _safe_int(proofs.get("ready", 0))
            missing = _safe_int(proofs.get("missing", 0))
            if checked is None or ready is None or missing is None:
                raise ValueError("approval_proofs counts non-int")
            if checked < ready:
                raise ValueError("PASS with approval checked < ready")
            if missing > 0:
                raise ValueError("PASS with approval missing > 0")

        try:
            _canon(event)
        except (TypeError, ValueError) as e:
            raise ValueError(f"payload JSON-serializable nahi: {e}")

        if self.blocks:
            last = self.blocks[-1]
            if event["day_index"] <= last["day_index"]:
                raise ValueError("duplicate/out-of-order day_index")
            last_date = _date(last.get("date"))
            cur_date = _date(event.get("date"))
            if last_date is not None and cur_date is not None:
                if cur_date != last_date + datetime.timedelta(days=1):
                    raise ValueError("date consecutive nahi")

        prev = self.blocks[-1]["hash"] if self.blocks else GENESIS
        block = copy.deepcopy(event)
        block["prev_hash"] = prev
        block["hash"] = _hash({k: v for k, v in block.items()
                               if k != "hash"})
        self.blocks.append(block)
        return block

    def verify(self):
        problems = []
        prev, seen_days, prev_date = GENESIS, set(), None
        if not self.blocks:
            problems.append("chain khali hai")
        for i, b in enumerate(self.blocks):
            if not isinstance(b, dict):
                problems.append(f"block {i} dict nahi")
                continue
            if b.get("prev_hash") != prev:
                problems.append(f"block {i} prev_hash toota")
            expect = _hash({k: v for k, v in b.items() if k != "hash"})
            if b.get("hash") != expect:
                problems.append(f"block {i} hash tamper")
            di, d = b.get("day_index"), _date(b.get("date"))
            if not _int(di) or di in seen_days:
                problems.append(f"block {i} duplicate/galat day_index")
            seen_days.add(di)
            if di != i:
                problems.append(f"block {i} day_index kram galat")
            if d is None:
                problems.append(f"block {i} date galat")
            elif prev_date is not None and d != prev_date + datetime.timedelta(days=1):
                problems.append(f"block {i} date consecutive nahi")
            if d is not None:
                prev_date = d
            payload = b.get("payload")
            if not isinstance(payload, dict):
                problems.append(f"block {i} payload dict nahi")
            else:
                if payload.get("publishing_permission") is True:
                    problems.append(f"block {i} publishing_permission True")
                if payload.get("verdict") == "PASS":
                    rep = _safe_int(payload.get("repeat", 0))
                    post = _safe_int(payload.get("posting_attempts", 0))
                    if rep is None:
                        problems.append(f"block {i} repeat non-int/galat")
                    elif rep > 0:
                        problems.append(f"block {i} PASS with repeat > 0")
                    if post is None:
                        problems.append(f"block {i} posting_attempts non-int/galat")
                    elif post > 0:
                        problems.append(f"block {i} PASS with posting > 0")
                    items = payload.get("items")
                    if not isinstance(items, dict):
                        problems.append(f"block {i} items dict nahi")
                    else:
                        failed = _safe_int(items.get("failed", 0))
                        blocked = _safe_int(items.get("blocked", 0))
                        if failed is None or blocked is None:
                            problems.append(f"block {i} items counts non-int")
                        else:
                            if failed > 0 or blocked > 0:
                                problems.append(f"block {i} PASS with failed/blocked > 0")
                    proofs = payload.get("approval_proofs")
                    if not isinstance(proofs, dict):
                        problems.append(f"block {i} approval_proofs dict nahi")
                    else:
                        checked = _safe_int(proofs.get("checked", 0))
                        ready = _safe_int(proofs.get("ready", 0))
                        missing = _safe_int(proofs.get("missing", 0))
                        if checked is None or ready is None or missing is None:
                            problems.append(f"block {i} approval_proofs counts non-int")
                        else:
                            if checked < ready:
                                problems.append(f"block {i} approval checked < ready")
                            if missing > 0:
                                problems.append(f"block {i} approval missing > 0")
            prev = b.get("hash") if isinstance(b.get("hash"), str) else prev
        return {"valid": not problems, "problems": problems,
                "blocks": len(self.blocks)}


def simulate_quota(kind, available, slots, ledger=None):
    """pick_route asal dict-shape par; WAIT ginati, paid kabhi nahi."""
    out = {"kind": kind, "ready": 0, "waiting": 0, "blocked": 0,
           "routes_used": [], "wait_details": []}
    if not _int(slots) or slots < 0 or slots > _MAX_QUOTA_ITEMS:
        out["blocked"] = 0
        out["wait_details"].append({"status": "BLOCKED",
                                    "wajah": "slots malformed ya bahut bada"})
        return out
    if kind not in _KINDS or not isinstance(available, dict) \
            or pick_route is None:
        out["blocked"] = slots
        out["wait_details"].append({"status": "BLOCKED",
                                    "wajah": "malformed ya provider_quota nahi"})
        return out
    for i in range(slots):
        try:
            r = pick_route(kind, available)
        except Exception as e:
            out["blocked"] += 1
            out["wait_details"].append({"slot": i, "status": "BLOCKED",
                                        "error": type(e).__name__})
            continue
        status = r.get("status") if isinstance(r, dict) else None
        if status == "ready" and isinstance(r.get("route"), str):
            if isinstance(ledger, dict) and record_usage is not None:
                try:
                    record_usage(ledger, r["route"], 1)
                except Exception:
                    out["blocked"] += 1
                    out["wait_details"].append(
                        {"slot": i, "status": "BLOCKED",
                         "wajah": "ledger_record_fail"})
                    continue
            out["ready"] += 1
            out["routes_used"].append(r["route"])
        elif isinstance(status, str) and status.startswith("WAITING"):
            out["waiting"] += 1
            out["wait_details"].append({"slot": i, "status": status})
        else:
            out["blocked"] += 1
            out["wait_details"].append({"slot": i, "status": "UNKNOWN"})
    return out


def classify_retry(code, headers=None):
    """Asal classify_http_error dict se retry jaankari; malformed fail-closed."""
    if not _int(code) or classify_http_error is None:
        return {"is_quota_exhausted": False, "retry_after": 0,
                "reason": "malformed"}
    try:
        r = classify_http_error(code, headers if isinstance(headers, dict) else {})
    except Exception:
        return {"is_quota_exhausted": False, "retry_after": 0,
                "reason": "classify_error"}
    if not isinstance(r, dict):
        return {"is_quota_exhausted": False, "retry_after": 0,
                "reason": "malformed"}
    ra = r.get("retry_after")
    # Fallback: parse retry-after header directly if classify didn't
    if ra is None and isinstance(headers, dict):
        hra = headers.get("retry-after") or headers.get("Retry-After")
        if hra is not None:
            ra = hra
    if isinstance(ra, bytes):
        try:
            ra = ra.decode("utf-8")
        except UnicodeDecodeError:
            ra = None
    if isinstance(ra, str):
        m = re.match(r"^\s*(\d+(?:\.\d+)?)", ra)
        if m:
            ra = float(m.group(1))
        else:
            ra = None
    if isinstance(ra, (int, float)) and not isinstance(ra, bool) and ra >= 0:
        retry = min(int(ra), 3600)
    else:
        retry = 0
    return {"is_quota_exhausted": r.get("is_quota_exhausted") is True,
            "retry_after": retry,
            "reason": r.get("reason") if isinstance(r.get("reason"), str)
            else "unknown"}


def check_approval_proof(item):
    """Ready item: sha256 fingerprint + player_checked strict True lazmi."""
    if not isinstance(item, dict):
        return False, "item dict nahi"
    if item.get("player_checked") is not True:
        return False, "player_checked strict True nahi"
    fp = item.get("fingerprint") or item.get("media_sha256") \
        or item.get("media_sha")
    if not isinstance(fp, str) or not _SHA.match(fp.strip().lower()):
        return False, "fingerprint sha256 hex nahi"
    return True, ""


def _line(v):
    """Ek-line saaf text: newline/control se jhoothi report line nahi."""
    s = re.sub(r"[\x00-\x1f\x7f-\x9f]+", " ", str(v))
    return s.strip()[:300]


def daily_report(block):
    if not isinstance(block, dict) or not isinstance(block.get("payload"), dict):
        return "Shadow daily report malformed — NOT VERIFIED"
    p, it = block["payload"], block["payload"].get("items") or {}
    try:
        items_line = (f"Items {it.get('items', 0)} | "
                      f"Ready {it.get('ready', 0)} | "
                      f"Waiting {it.get('waiting', 0)} | "
                      f"Blocked {it.get('blocked', 0)} | "
                      f"Failed {it.get('failed', 0)}")
    except Exception:
        items_line = "Items NOT VERIFIED"
    lines = [f"Din {_line(block.get('day_index'))} "
             f"({_line(block.get('date'))}): "
             f"{_line(p.get('verdict', 'NOT VERIFIED'))}",
             items_line,
             f"Quota: {_line(p.get('quota', {}))} | "
             f"Repeat: {p.get('repeat', 0)}",
             f"Posting attempts: {p.get('posting_attempts', 0)} "
             "(shadow mein hamesha 0)"]
    if p.get("lock_warning"):
        lines.append(f"Chetauni: {_line(p['lock_warning'])}")
    for r in (p.get("reasons") or [])[:_MAX_REASONS]:
        lines.append(f"Wajah: {_line(r)}")
    return "\n".join(lines)


def evaluate_pass_fail(chain, totals, repeats, posting_attempts,
                       approval_items):
    """Kasauti; sab poora ho tab bhi sirf owner-OK-ready, permission False."""
    problems = []
    blocks = chain.blocks if isinstance(chain, EvidenceChain) else []
    v = chain.verify() if isinstance(chain, EvidenceChain) \
        else {"valid": False, "problems": ["chain nahi"]}
    if not v["valid"]:
        problems += v["problems"]
    if len(blocks) != 7:
        problems.append(f"din {len(blocks)} != 7")
    expected = {"short_masters": 20, "long_song": 1}
    if weekly_counts is not None:
        try:
            expected = weekly_counts()
        except Exception:
            problems.append("weekly_counts fail")
    t = totals if isinstance(totals, dict) else {}
    if t.get("short") != expected.get("short_masters"):
        problems.append(f"weekly short {t.get('short')} != "
                        f"{expected.get('short_masters')}")
    if t.get("long_song") != expected.get("long_song"):
        problems.append(f"weekly long_song {t.get('long_song')} != "
                        f"{expected.get('long_song')}")
    if not _int(repeats) or repeats != 0:
        problems.append(f"repeat {repeats!r} != 0")
    if not _int(posting_attempts) or posting_attempts != 0:
        problems.append(f"posting_attempts {posting_attempts!r} != 0")

    # Derive from chain payloads too (type-guarded)
    payload_repeats = []
    payload_posting = []
    for b in blocks:
        if isinstance(b, dict) and isinstance(b.get("payload"), dict):
            p = b["payload"]
            rep = _safe_int(p.get("repeat", 0))
            if rep is None:
                problems.append("payload repeat non-int/galat")
            else:
                payload_repeats.append(rep)
            post = _safe_int(p.get("posting_attempts", 0))
            if post is None:
                problems.append("payload posting_attempts non-int/galat")
            else:
                payload_posting.append(post)
            if p.get("verdict") == "PASS":
                if rep is not None and rep > 0:
                    problems.append("PASS day with repeat > 0")
                if post is not None and post > 0:
                    problems.append("PASS day with posting > 0")
                items = p.get("items")
                if not isinstance(items, dict):
                    problems.append("PASS day items dict nahi")
                else:
                    failed = _safe_int(items.get("failed", 0))
                    blocked = _safe_int(items.get("blocked", 0))
                    if failed is None or blocked is None:
                        problems.append("PASS day items counts non-int")
                    else:
                        if failed > 0 or blocked > 0:
                            problems.append("PASS day with failed/blocked > 0")
            # approval_proofs checked for ALL verdicts
            proofs = p.get("approval_proofs")
            if not isinstance(proofs, dict):
                problems.append("approval_proofs dict nahi in payload")
            else:
                checked = _safe_int(proofs.get("checked", 0))
                ready = _safe_int(proofs.get("ready", 0))
                missing = _safe_int(proofs.get("missing", 0))
                if checked is None or ready is None or missing is None:
                    problems.append("approval_proofs counts non-int in payload")
                else:
                    if checked < ready:
                        problems.append("approval checked < ready in payload")
                    if missing > 0:
                        problems.append("approval missing > 0 in payload")
    if any(r != 0 for r in payload_repeats):
        problems.append("payload repeat > 0")
    if any(p != 0 for p in payload_posting):
        problems.append("payload posting_attempts > 0")

    # Totals vs payload sums — only when payloads actually carry these keys.
    # Type-guarded: non-dict items or non-int values are reported, never crash.
    if isinstance(t, dict):
        short_vals = []
        song_vals = []
        for b in blocks:
            if not isinstance(b, dict):
                continue
            payload = b.get("payload")
            if not isinstance(payload, dict):
                continue
            items = payload.get("items")
            if not isinstance(items, dict):
                continue
            if "short" in items:
                sv = _safe_int(items["short"])
                if sv is None:
                    problems.append("payload items.short non-int")
                else:
                    short_vals.append(sv)
            if "long_song" in items:
                lv = _safe_int(items["long_song"])
                if lv is None:
                    problems.append("payload items.long_song non-int")
                else:
                    song_vals.append(lv)
        if short_vals and "short" in t:
            total_short = sum(short_vals)
            if total_short != t.get("short"):
                problems.append(f"totals short {t.get('short')} != payload sum {total_short}")
        if song_vals and "long_song" in t:
            total_song = sum(song_vals)
            if total_song != t.get("long_song"):
                problems.append(f"totals long_song {t.get('long_song')} != payload sum {total_song}")

    items = approval_items if isinstance(approval_items, list) else []
    if not items:
        problems.append("approval list khali hai")
    # Case-insensitive status match
    ready = [x for x in items if isinstance(x, dict)
             and isinstance(x.get("status"), str)
             and x["status"].lower() == "ready"]
    if len(ready) < expected.get("short_masters", 20) + expected.get("long_song", 1):
        problems.append(f"approval ready {len(ready)} < weekly total")
    missing = [check_approval_proof(x)[1] for x in ready
               if not check_approval_proof(x)[0]]
    if missing:
        problems.append(f"approval-player saboot missing: {len(missing)}")
    # Duplicate fingerprints
    fps = []
    for x in ready:
        fp = (x.get("fingerprint") or x.get("media_sha256")
              or x.get("media_sha"))
        if isinstance(fp, str):
            fps.append(fp.strip().lower())
    if len(fps) != len(set(fps)):
        problems.append("duplicate approval fingerprints")

    day_verdicts = [(b.get("payload") or {}).get("verdict")
                    for b in blocks if isinstance(b, dict)]
    if any(d == "FAIL" for d in day_verdicts):
        problems.append("kisi din FAIL")
    verdict = "FAIL" if problems else (
        "PARTIAL" if any(d == "PARTIAL" for d in day_verdicts) else "PASS")
    return {"verdict": verdict, "problems": problems,
            "ready_for_owner_final_ok": verdict == "PASS",
            "publishing_permission": False,
            "posting_opening_conditions": [
                "7/7 din PASS", "weekly 20 short + 1 song",
                "repeat 0", "posting_attempts 0",
                "har ready item approval-player saboot",
                "hash chain valid",
                "17 Dec 2026 IST ya baad + Rishabh final OK",
                "POSTING_ENABLED owner dwara on"]}


def final_report(chain, evaluation):
    lines = [daily_report(b) for b in
             (chain.blocks if isinstance(chain, EvidenceChain) else [])]
    ev = evaluation if isinstance(evaluation, dict) else {}
    lines.append(f"7-din shadow final verdict: "
                 f"{ev.get('verdict', 'NOT VERIFIED')}")
    lines.append("Publishing permission: False "
                 "(owner final OK bina kabhi nahi)")
    for p in (ev.get("problems") or [])[:_MAX_REASONS]:
        lines.append(f"Problem: {_line(p)}")
    return "\n".join(lines)
```

---

## (3) New Test File — `pipeline/tests/test_shadow_evidence_hardening_15dec.py`

```python
"""Shadow evidence hardening tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
import shadow_evidence as E


def _sha(hex_char="a"):
    return hex_char * 64


def _ev(i, verdict="PASS", date=None, items=None, quota=None,
         repeats=0, posting=0, lock="", proofs=None, reasons=None):
    return E.build_daily_evidence(
        i, date or f"2026-12-{10+i:02d}", verdict,
        items if items is not None else {"items": 3, "ready": 3},
        quota if quota is not None else {"groq": 2},
        repeats, posting, lock,
        proofs if proofs is not None else {"ready": 3, "checked": 3, "missing": 0},
        reasons if reasons is not None else [])


def _chain_7():
    c = E.EvidenceChain()
    for i in range(7):
        c.append(_ev(i))
    return c


def _distinct_items(n=21):
    """21 distinct fingerprints (no-repeat rule)."""
    return [{"status": "ready", "player_checked": True,
             "fingerprint": format(i, "064x")} for i in range(n)]


class ShadowEvidenceHardening(unittest.TestCase):

    def test_probe_payload_hides_repeat_posting(self):
        c = E.EvidenceChain()
        for i in range(7):
            c.append(_ev(i, verdict="PARTIAL", repeats=5, posting=2))
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertFalse(ok["ready_for_owner_final_ok"])
        self.assertTrue(any("payload repeat" in p for p in ok["problems"]))
        self.assertTrue(any("payload posting" in p for p in ok["problems"]))

    def test_empty_chain_verify_invalid(self):
        c = E.EvidenceChain()
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("khali" in p for p in v["problems"]))

    def test_middle_delete_chain_verify_invalid(self):
        c = _chain_7()
        del c.blocks[3]
        self.assertFalse(c.verify()["valid"])

    def test_append_rejects_publishing_permission_true(self):
        c = E.EvidenceChain()
        ev = _ev(0)
        ev["payload"]["publishing_permission"] = True
        with self.assertRaises(ValueError):
            c.append(ev)

    def test_append_rejects_posting_attempts_9(self):
        c = E.EvidenceChain()
        ev = _ev(0)
        ev["payload"]["posting_attempts"] = 9
        with self.assertRaises(ValueError):
            c.append(ev)

    def test_append_rejects_duplicate_day_index(self):
        c = E.EvidenceChain()
        c.append(_ev(0))
        with self.assertRaises(ValueError):
            c.append(_ev(0, date="2026-12-11"))

    def test_append_rejects_out_of_order_day_index(self):
        c = E.EvidenceChain()
        c.append(_ev(0))
        c.append(_ev(1, date="2026-12-11"))
        with self.assertRaises(ValueError):
            c.append(_ev(0, date="2026-12-12"))

    def test_append_rejects_non_json_serializable(self):
        c = E.EvidenceChain()
        ev = _ev(0)
        ev["payload"]["reasons"] = [object()]
        with self.assertRaises(ValueError):
            c.append(ev)

    def test_append_rejects_malformed_event(self):
        c = E.EvidenceChain()
        with self.assertRaises(ValueError):
            c.append({"day_index": 0, "date": "2026-12-10",
                      "type": "daily_summary", "payload": {"verdict": "BAD"}})

    def test_verify_catches_payload_publishing_true(self):
        c = _chain_7()
        c.blocks[0]["payload"]["publishing_permission"] = True
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("publishing_permission" in p for p in v["problems"]))

    def test_verify_catches_payload_posting_with_pass(self):
        c = _chain_7()
        c.blocks[0]["payload"]["posting_attempts"] = 1
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("posting" in p for p in v["problems"]))

    def test_verify_catches_malformed_payload(self):
        c = _chain_7()
        c.blocks[0]["payload"] = "not a dict"
        v = c.verify()
        self.assertFalse(v["valid"])

    def test_verify_catches_non_int_payload_values(self):
        c = _chain_7()
        c.blocks[0]["payload"]["repeat"] = "5"
        v = c.verify()
        self.assertFalse(v["valid"])
        self.assertTrue(any("non-int" in p for p in v["problems"]))

    def test_evaluate_catches_non_int_payload_values(self):
        c = _chain_7()
        c.blocks[0]["payload"]["repeat"] = "5"
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("non-int" in p for p in ok["problems"]))

    def test_build_rejects_inconsistent_counts(self):
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 4})
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 1, "waiting": 1,
                          "blocked": 1, "failed": 1})

    def test_build_rejects_pass_with_failed_blocked(self):
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 2, "failed": 1})
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 3, "ready": 2, "blocked": 1})

    def test_build_rejects_secret_quota_keys(self):
        for key in ("api_key", "token", "secret", "password", "API_KEY"):
            with self.assertRaises(ValueError):
                _ev(0, quota={key: 1})

    def test_build_rejects_non_str_quota_keys(self):
        with self.assertRaises(ValueError):
            _ev(0, quota={123: 1})

    def test_build_rejects_oversized_quota_key(self):
        with self.assertRaises(ValueError):
            _ev(0, quota={"x" * 101: 1})

    def test_build_redacts_secret_in_lock_warning(self):
        ev = _ev(0, lock="api_key=abc123 normal")
        self.assertNotIn("abc123", ev["payload"]["lock_warning"])
        self.assertIn("[REDACTED]", ev["payload"]["lock_warning"])

    def test_build_redacts_secret_in_reasons(self):
        ev = _ev(0, reasons=["password=hunter2", "normal reason"])
        self.assertNotIn("hunter2", str(ev["payload"]["reasons"]))
        self.assertIn("[REDACTED]", str(ev["payload"]["reasons"]))

    def test_build_redacts_token_space_value(self):
        ev = _ev(0, lock="token abc123 rest")
        self.assertNotIn("abc123", ev["payload"]["lock_warning"])
        self.assertIn("[REDACTED]", ev["payload"]["lock_warning"])

    def test_build_caps_reasons_and_length(self):
        reasons = ["x" * 500] * 50
        ev = _ev(0, reasons=reasons)
        self.assertLessEqual(len(ev["payload"]["reasons"]), 20)
        self.assertTrue(all(len(r) <= 300 for r in ev["payload"]["reasons"]))

    def test_build_rejects_inconsistent_approval_proofs(self):
        with self.assertRaises(ValueError):
            _ev(0, proofs={"ready": 3, "checked": 4, "missing": 0})
        with self.assertRaises(ValueError):
            _ev(0, proofs={"ready": 3, "checked": 1, "missing": 1})

    def test_build_rejects_non_dict_items_quota(self):
        with self.assertRaises(ValueError):
            _ev(0, items="not dict")
        with self.assertRaises(ValueError):
            _ev(0, quota="not dict")

    def test_build_rejects_huge_counts(self):
        with self.assertRaises(ValueError):
            _ev(0, items={"items": 10_000_001, "ready": 10_000_001})
        with self.assertRaises(ValueError):
            _ev(0, quota={"groq": 10_000_001})

    def test_simulate_quota_caps_slots(self):
        q = E.simulate_quota("script", {"groq": True}, 100_000)
        self.assertEqual(q["blocked"], 0)
        self.assertEqual(q["ready"], 0)
        self.assertEqual(q["waiting"], 0)

    def test_classify_retry_clamps_huge(self):
        r = E.classify_retry(429, {"retry-after": "999999999999"})
        self.assertEqual(r["retry_after"], 3600)
        r2 = E.classify_retry(429, {"retry-after": "30.5"})
        self.assertEqual(r2["retry_after"], 30)

    def test_check_approval_proof_rejects_bool_fingerprint(self):
        ok, msg = E.check_approval_proof(
            {"player_checked": True, "fingerprint": True})
        self.assertFalse(ok)
        self.assertIn("fingerprint", msg)

    def test_evaluate_empty_approval_fails(self):
        c = _chain_7()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, [])
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("khali" in p for p in ok["problems"]))

    def test_evaluate_case_insensitive_status(self):
        c = _chain_7()
        items = [{"status": "READY", "player_checked": True,
                  "fingerprint": format(i, "064x")} for i in range(21)]
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "PASS")

    def test_evaluate_duplicate_fingerprints_fail(self):
        c = _chain_7()
        items = [{"status": "ready", "player_checked": True,
                  "fingerprint": _sha()} for _ in range(21)]
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("duplicate" in p for p in ok["problems"]))

    def test_evaluate_totals_contradict_payloads(self):
        # Payloads DO carry short/long_song keys, so the cross-check runs.
        c = E.EvidenceChain()
        for i in range(7):
            c.append(_ev(i, items={"items": 3, "ready": 3,
                                   "short": 2, "long_song": 0}))
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 21, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("totals" in p for p in ok["problems"]))

    def test_evaluate_approval_proofs_in_payload_fail(self):
        c = E.EvidenceChain()
        for i in range(7):
            c.append(_ev(i, verdict="PARTIAL",
                         proofs={"ready": 3, "checked": 2, "missing": 1}))
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "FAIL")
        self.assertTrue(any("checked" in p for p in ok["problems"]))
        self.assertTrue(any("missing" in p for p in ok["problems"]))

    def test_daily_report_malformed_counts_not_verified(self):
        block = {"day_index": 0, "date": "2026-12-10",
                 "payload": {"verdict": "PASS", "items": "bad",
                             "quota": {}, "repeat": 0,
                             "posting_attempts": 0,
                             "lock_warning": "", "reasons": []}}
        report = E.daily_report(block)
        self.assertIn("NOT VERIFIED", report)

    def test_final_report_malformed_evaluation(self):
        c = _chain_7()
        report = E.final_report(c, None)
        self.assertIn("NOT VERIFIED", report)

    def test_existing_probe_still_passes(self):
        # Mirrors the original probe test (with distinct fingerprints)
        sha = _sha()
        def ev(i, verdict="PASS", date=None):
            return E.build_daily_evidence(
                i, date or f"2026-12-{10+i:02d}", verdict,
                {"items": 3, "ready": 3, "script": "SECRET RAW"},
                {"groq": 2}, 0, 0, "",
                {"ready": 3, "checked": 3, "missing": 0}, [])
        c = E.EvidenceChain()
        for i in range(7):
            c.append(ev(i))
        self.assertTrue(c.verify()["valid"])
        self.assertNotIn("SECRET", str(c.blocks))
        c2 = E.EvidenceChain()
        for i in range(7):
            c2.append(ev(i))
        c2.blocks[3]["payload"]["repeat"] = 9
        self.assertFalse(c2.verify()["valid"])
        c3 = E.EvidenceChain()
        for i in range(7):
            c3.append(ev(i))
        c3.blocks[2], c3.blocks[3] = c3.blocks[3], c3.blocks[2]
        self.assertFalse(c3.verify()["valid"])
        c4 = E.EvidenceChain()
        for i in range(7):
            c4.append(ev(i))
        del c4.blocks[4]
        self.assertFalse(c4.verify()["valid"])
        c5 = E.EvidenceChain()
        c5.append(ev(0))
        with self.assertRaises(ValueError):
            c5.append(ev(0, date="2026-12-11"))
        with self.assertRaises(ValueError):
            E.build_daily_evidence(True, "2026-12-10", "PASS", {}, {},
                                   0, 0, "", {}, [])
        with self.assertRaises(ValueError):
            E.build_daily_evidence(0, "2026-02-31", "PASS", {}, {},
                                   0, 0, "", {}, [])
        led = {}
        q = E.simulate_quota("script", {"groq": True}, 5, led)
        self.assertEqual(q["ready"], 5)
        self.assertEqual(led.get("groq"), 5)
        q2 = E.simulate_quota("script", {"groq": 1}, 3)
        self.assertEqual(q2["waiting"], 3)
        self.assertEqual(q2["ready"], 0)
        q3 = E.simulate_quota("short", {"groq": True}, 2)
        self.assertEqual(q3["blocked"], 2)
        r = E.classify_retry(429, {"retry-after": "30"})
        self.assertTrue(r["is_quota_exhausted"])
        self.assertEqual(r["retry_after"], 30)
        self.assertEqual(E.classify_retry("x")["reason"], "malformed")
        self.assertTrue(E.check_approval_proof(
            {"player_checked": True, "fingerprint": sha})[0])
        self.assertFalse(E.check_approval_proof(
            {"player_checked": 1, "fingerprint": sha})[0])
        self.assertFalse(E.check_approval_proof(
            {"player_checked": True, "fingerprint": "xyz"})[0])
        items = _distinct_items()
        ok = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                  0, 0, items)
        self.assertEqual(ok["verdict"], "PASS")
        self.assertTrue(ok["ready_for_owner_final_ok"])
        self.assertFalse(ok["publishing_permission"])
        bad = E.evaluate_pass_fail(c, {"short": 140, "long_song": 7},
                                   0, 0, items)
        self.assertEqual(bad["verdict"], "FAIL")
        bad2 = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                    1, 0, items)
        self.assertEqual(bad2["verdict"], "FAIL")
        bad3 = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                    0, 1, items)
        self.assertEqual(bad3["verdict"], "FAIL")
        bad4 = E.evaluate_pass_fail(c, {"short": 20, "long_song": 1},
                                    0, 0, [{"status": "ready"}])
        self.assertEqual(bad4["verdict"], "FAIL")
        self.assertIn("Posting attempts: 0", E.daily_report(c.blocks[0]))
        self.assertIn("Publishing permission: False", E.final_report(c, ok))
        self.assertIn("NOT VERIFIED", E.daily_report(None))
        self.assertEqual(E.evaluate_pass_fail(None, None, None, None, None)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
```

---

## (4) Behaviour Changes / NOT VERIFIED List

**Behaviour changes (intentional hardening):**
1. `EvidenceChain.verify()` on empty chain now returns `valid=False` (previously `True`).
2. `EvidenceChain.append()` now raises `ValueError` on duplicate/out-of-order day_index (previously accepted, only caught later by verify).
3. `EvidenceChain.append()` now raises `ValueError` (not `TypeError`) on non-JSON-serializable payloads.
4. `EvidenceChain.append()` now rejects `publishing_permission=True` and PASS with repeat/posting_attempts>0 at append time. It also rejects PASS with `items` non-dict, `failed`/`blocked` non-int or >0, and approval_proofs non-dict or with non-int counts / `checked < ready` / `missing > 0`.
5. `build_daily_evidence` now raises `ValueError` on malformed items/quota (previously silently cleaned), secret-like quota keys, inconsistent counts, PASS with failed/blocked, inconsistent approval_proofs, and huge counts.
6. `build_daily_evidence` now redacts secret-like text **including the value** in lock_warning/reasons (e.g. `api_key=abc123` → `[REDACTED]`, `password: hunter2` → `[REDACTED]`, `token abc123` → `[REDACTED]`) and caps reasons (20 items, 300 chars each) and lock_warning (300 chars).
7. `evaluate_pass_fail` now derives repeats/posting_attempts from payloads (type-guarded); empty approval list always FAIL; status matching is case-insensitive; duplicate fingerprints FAIL; totals must match payload sums **only when payloads actually carry `short`/`long_song` keys** (type-guarded, never crashes on non-dict items or non-int values); payload approval_proofs `checked < ready` or `missing > 0` cause FAIL for **all** verdicts (not just PASS).
8. `simulate_quota` caps slots at 1000 (huge slots → blocked=0, no loop).
9. `classify_retry` now clamps retry_after to 3600 (matching real `classify_http_error`), rejects non-numeric/negative values to 0, handles string/float retry_after by truncating to int, falls back to parsing the `retry-after` header when `classify_http_error` doesn't populate `retry_after`, and handles bytes/string-with-units values.
10. `check_approval_proof` rejects bool fingerprints.
11. Reports never crash on malformed counts (show NOT VERIFIED).
12. `verify()` and `evaluate_pass_fail()` are type-guarded: non-int `repeat`, `posting_attempts`, `items.failed`, `items.blocked`, `approval_proofs.checked/ready/missing`, and `items.short`/`items.long_song` are reported as problems, never crash.

**NOT VERIFIED (honest limitations):**
- Tail truncation: if blocks are removed from the *end* of the chain, the hash chain itself cannot detect this (the last block's hash is self-contained). `verify()` will not flag tail truncation unless the day_index sequence is broken (e.g., 7 blocks expected but only 6 present — but verify alone does not know the expected count). This is an inherent limitation of append-only hash chains; a separate expected_blocks/head parameter would be needed (not added to preserve signature).
- `evaluate_pass_fail` checks `len(blocks) != 7` so truncation to <7 blocks is caught there, but `verify()` alone will not.
- Weekly cadence enforcement relies on `weekly_counts()`; if that import fails, expected defaults to 20 short + 1 song.
- The `17 Dec 2026 IST + owner final OK` condition is documented in `posting_opening_conditions` but not programmatically enforced (it is an owner-side gate).
- `publishing_permission` is always False; no network/file-write/secret/posting is performed.

**Fixture changes required in the original test file:**
1. `_distinct_items` (and `test_evaluate_case_insensitive_status`) must use `format(i, "064x")` for fingerprints, **not** `_sha(f"{i:02x}")` (which produced 128-char invalid SHA). Example:
   ```python
   def _distinct_items(n=21):
       return [{"status": "ready", "player_checked": True,
                "fingerprint": format(i, "064x")} for i in range(n)]
   ```
2. In `test_probe`, the duplicate-append line must become:
   ```python
   with self.assertRaises(ValueError):
       c5.append(ev(0, date="2026-12-11"))
   ```
   (Previously it was a bare `c5.append(ev(0, date="2026-12-11"))` which now raises `ValueError` by design.)
3. `test_evaluate_totals_contradict_payloads` must use items that actually carry `short`/`long_song` keys (see updated test above), since the hardened cross-check only runs when those keys are present in payloads.
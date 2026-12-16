#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_evidence.py — Phase 9 seven-day shadow evidence (hardened).

Pure offline: network/file-write/secret/posting nahi.
publishing_permission hamesha False. Cadence WEEKLY hai:
19 short/week (Snap 7 + FrameWala 6 + RamTech 6) + 1 song long/week.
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
    expected = {"short_masters": 18, "long_song": 1}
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
    if len(ready) < expected.get("short_masters", 18) + expected.get("long_song", 1):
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
                "7/7 din PASS", "weekly 18 short + 1 song long",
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

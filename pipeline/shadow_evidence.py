#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shadow_evidence.py — Phase 9 seven-day shadow evidence (draft).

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
# Event mein sirf ye ginati jaayegi — raw script/secret kabhi nahi.
_ITEM_KEYS = ("items", "ready", "waiting", "blocked", "failed",
              "short", "long_song")


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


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


def _clean_counts(d, keys=None):
    out = {}
    if not isinstance(d, dict):
        return out
    for k, v in d.items():
        if not isinstance(k, str) or (keys and k not in keys):
            continue
        if _int(v) and v >= 0:
            out[k] = v
    return out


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
    if not isinstance(lock_warning, str):
        raise ValueError("lock_warning str nahi")
    if not isinstance(reasons, list) or not all(
            isinstance(r, str) for r in reasons):
        raise ValueError("reasons list[str] nahi")
    proofs = {}
    if isinstance(approval_proofs, dict):
        for k in ("ready", "checked", "missing"):
            if _int(approval_proofs.get(k)) and approval_proofs[k] >= 0:
                proofs[k] = approval_proofs[k]
    return {"day_index": day_index, "date": date_str,
            "type": "daily_summary",
            "payload": {"verdict": verdict,
                        "items": _clean_counts(items, _ITEM_KEYS),
                        "quota": _clean_counts(quota),
                        "repeat": repeats,
                        "posting_attempts": posting_attempts,
                        "publishing_permission": False,
                        "lock_warning": lock_warning,
                        "approval_proofs": proofs,
                        "reasons": list(reasons)}}


class EvidenceChain:
    """Append-only hash chain; tamper/reorder/delete/duplicate pakda jata hai."""

    def __init__(self):
        self.blocks = []

    def append(self, event):
        if not isinstance(event, dict) or "payload" not in event:
            raise ValueError("event malformed")
        prev = self.blocks[-1]["hash"] if self.blocks else GENESIS
        # Deep copy: caller ka baad ka payload mutation chain ko
        # chup-chaap nahi badlega (tamper verify mein pakda jayega).
        block = copy.deepcopy(event)
        block["prev_hash"] = prev
        block["hash"] = _hash({k: v for k, v in block.items()
                               if k != "hash"})
        self.blocks.append(block)
        return block

    def verify(self):
        problems = []
        prev, seen_days, prev_date = GENESIS, set(), None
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
            prev = b.get("hash") if isinstance(b.get("hash"), str) else prev
        return {"valid": not problems, "problems": problems,
                "blocks": len(self.blocks)}


def simulate_quota(kind, available, slots, ledger=None):
    """pick_route asal dict-shape par; WAIT ginati, paid kabhi nahi."""
    out = {"kind": kind, "ready": 0, "waiting": 0, "blocked": 0,
           "routes_used": [], "wait_details": []}
    if kind not in _KINDS or not isinstance(available, dict) \
            or not _int(slots) or slots < 0 or pick_route is None:
        out["blocked"] = slots if _int(slots) and slots > 0 else 0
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
                    # Ledger corrupt = quota saboot nahi; ready ginna
                    # jhooth hoga, isliye blocked.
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
    return {"is_quota_exhausted": r.get("is_quota_exhausted") is True,
            "retry_after": ra if _int(ra) and ra >= 0 else 0,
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
    lines = [f"Din {_line(block.get('day_index'))} "
             f"({_line(block.get('date'))}): "
             f"{_line(p.get('verdict', 'NOT VERIFIED'))}",
             f"Items {it.get('items', 0)} | Ready {it.get('ready', 0)} | "
             f"Waiting {it.get('waiting', 0)} | Blocked {it.get('blocked', 0)} "
             f"| Failed {it.get('failed', 0)}",
             f"Quota: {_line(p.get('quota', {}))} | "
             f"Repeat: {p.get('repeat', 0)}",
             f"Posting attempts: {p.get('posting_attempts', 0)} "
             "(shadow mein hamesha 0)"]
    if p.get("lock_warning"):
        lines.append(f"Chetauni: {_line(p['lock_warning'])}")
    for r in p.get("reasons") or []:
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
    items = approval_items if isinstance(approval_items, list) else []
    ready = [x for x in items if isinstance(x, dict)
             and x.get("status") == "ready"]
    missing = [check_approval_proof(x)[1] for x in ready
               if not check_approval_proof(x)[0]]
    if missing:
        problems.append(f"approval-player saboot missing: {len(missing)}")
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
    for p in ev.get("problems") or []:
        lines.append(f"Problem: {_line(p)}")
    return "\n".join(lines)

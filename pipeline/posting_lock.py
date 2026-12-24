"""Ek posting taala — teen jagah teen niyam khatm (Run #79).

Pehle posting band karne ke teen alag niyam the:
- approval_core: exact + os.environ fallback + kill switch
- channel_manifest: strip + lower tolerant
- nightly_report: exact
- poster: per-post approval/kill-switch nahi jaanchta tha

Ab ek hi sach:
1. kill switch ON -> band (jaanch fail bhi band, fail-closed)
2. POSTING_ENABLED exactly "true" (case-insensitive, NO trim)
3. state.postingFinalOk strict True
4. date floor manifest (2026-12-17) + env POSTING_NOT_BEFORE sirf
   aage badha sakta hai
5. poster ke andar per-post approval: item.approved is True ya
   status "APPROVED" (warna post nahi)
Posting default band hai; dono taale (env + Final OK) lazmi.
"""
import datetime
import os
import re
from collections.abc import Mapping

IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
POSTING_FLOOR = datetime.date(2026, 12, 17)


def _env(env):
    if env is None:
        return os.environ
    return env if isinstance(env, Mapping) else None


def posting_enabled_ok(env=None):
    """POSTING_ENABLED exactly 'true' (case-insensitive), no trimming."""
    e = _env(env)
    if e is None:
        return False
    v = e.get("POSTING_ENABLED")
    return isinstance(v, str) and v.lower() == "true"


def final_ok(state=None):
    """state.postingFinalOk strict True (1/\"true\" nahi)."""
    return isinstance(state, dict) and state.get("postingFinalOk") is True


def kill_switch(env=None):
    """(on, wajah). Import/jaanch fail = on (fail-closed)."""
    try:
        from guardrails import kill_switch_on
        e = _env(env)
        on, why = kill_switch_on(env=e if e is not None else {})
        return bool(on), (str(why or "") or ("kill switch on" if on else ""))
    except Exception:
        return True, "kill switch jaanch fail (fail-closed)"


def per_post_approved(item):
    """Poster ke andar per-post approval. Fail-closed."""
    if not isinstance(item, dict):
        return False
    if item.get("approved") is True:
        return True
    return str(item.get("status") or "").strip().upper() == "APPROVED"


def _floor_date():
    floor = POSTING_FLOOR
    try:
        import channel_manifest
        floor = datetime.date.fromisoformat(
            str(channel_manifest.MANIFEST["posting"]["not_before"]))
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    return floor


def posting_date_floor(today=None, env=None):
    """(gate_date, wajah). Env galat = (None, wajah) fail-closed."""
    e = _env(env)
    if e is None:
        return None, "env malformed — posting band"
    floor = _floor_date()
    if "POSTING_NOT_BEFORE" in e:
        raw = e.get("POSTING_NOT_BEFORE")
        if isinstance(raw, bool):
            return None, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if not isinstance(raw, str) or not raw.strip():
            return None, "POSTING_NOT_BEFORE khaali — suraksha ke liye band"
        if len(raw) > 30:
            return None, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return None, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        try:
            parsed = datetime.date.fromisoformat(raw)
        except ValueError:
            return None, "POSTING_NOT_BEFORE galat — suraksha ke liye band"
        # Env sirf aage badha sakti hai, floor peeche nahi girti.
        return max(floor, parsed), ""
    return floor, ""


def config_lock(state=None, env=None):
    """Config taale: kill switch, POSTING_ENABLED, postingFinalOk.

    Returns (allowed, wajah) with the exact messages approval_core
    callers already expect.
    """
    on, why = kill_switch(env)
    if on:
        # Saaf, ek jaisa wajah — internal detail bahar nahi.
        if "jaanch fail" in str(why or ""):
            return False, "kill switch jaanch fail (fail-closed)"
        return False, "kill switch on"
    if not posting_enabled_ok(env):
        return False, "POSTING_ENABLED not true"
    if not final_ok(state):
        return False, "postingFinalOk not True"
    return True, "ok"


def evaluate(today=None, state=None, env=None):
    """Poore posting taale ka ek faisla -> (allowed, wajah)."""
    if env is not None and not isinstance(env, Mapping):
        return False, "env malformed — posting band"
    if state is not None and not isinstance(state, dict):
        return False, "state malformed — posting band"
    if today is not None and isinstance(today, (int, float, list, dict, bool)):
        return False, "today galat — suraksha ke liye band"
    app_ok = final_ok(state or {})
    env_ok = posting_enabled_ok(env)
    if not (app_ok and env_ok):
        return False, ("posting band: app Final OK "
                       f"{'ON' if app_ok else 'OFF'}, workflow "
                       f"POSTING_ENABLED {'true' if env_ok else 'false'}"
                       " -- dono lazmi hain")
    on, why = kill_switch(env)
    if on:
        if "jaanch fail" in str(why or ""):
            return False, "kill switch jaanch fail (fail-closed)"
        return False, "kill switch on"
    gate, why = posting_date_floor(today, env)
    if gate is None:
        return False, why
    try:
        import channel_manifest
        td = channel_manifest.ist_today(today)
    except Exception:
        return False, "today galat — suraksha ke liye band"
    if td < gate:
        return False, f"16 Dec tak band hai; {gate} se pehle post nahi"
    return True, "posting chalu (final OK mil gaya)"


def lock_reasons(state=None, env=None, now_ist=None):
    """Nightly report ke liye saari rukawaton ki list (same sach)."""
    reasons = []
    if not posting_enabled_ok(env):
        reasons.append("POSTING_ENABLED != 'true'")
    if not final_ok(state):
        reasons.append("postingFinalOk not strictly True")
    on, why = kill_switch(env)
    if on:
        reasons.append("kill switch on")
    e = _env(env) or {}
    floor = datetime.datetime(2026, 12, 17, tzinfo=IST_TZ)
    raw = e.get("POSTING_NOT_BEFORE")
    if raw is not None:
        if not isinstance(raw, str) or not raw.strip():
            reasons.append("POSTING_NOT_BEFORE malformed")
        else:
            try:
                parsed = datetime.datetime.fromisoformat(raw.strip())
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=IST_TZ)
                if parsed > floor:
                    floor = parsed
            except ValueError:
                reasons.append("POSTING_NOT_BEFORE malformed")
    now = now_ist
    if not isinstance(now, datetime.datetime):
        now = datetime.datetime.now(IST_TZ)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=IST_TZ)
    if now < floor:
        reasons.append(f"before posting floor {floor.isoformat()}")
    return reasons

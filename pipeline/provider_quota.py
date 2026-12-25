"""
Provider quota eligibility and route selection.

This module implements the `pick_route` contract described in the facts.
It is offline, pure, and never imports other pipeline modules.

Hardening notes:
- Canonical immutable route/group/wait tables are used internally.
  Public mutable copies (ROUTES_BY_KIND, SHARED_GROUPS,
  WAIT_STATE_BY_KIND) exist for backward compatibility; tampering with
  them does NOT affect pick_route / record_usage / check_group_available.
- record_usage / check_group_available only accept canonical route names.
  Case/whitespace variants are normalized to canonical form; anything else
  is rejected (ValueError for record_usage, False for check_group_available).
- If the ledger contains any non-canonical spelling of a canonical route,
  it is considered corrupt: record_usage raises ValueError without mutation,
  check_group_available returns False.
- classify_http_error: 402 -> payment_required (quota exhausted);
  401 -> auth_failed (not quota).
"""

from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Canonical internal tables (immutable)
# ---------------------------------------------------------------------------

_CANONICAL_ROUTES_BY_KIND: Dict[str, tuple] = {
    "song": ("kaggle", "hf_zerogpu"),
    "image": ("cloudflare_flux", "agnes", "pixabay"),
    "script": ("gemini", "groq", "nvidia", "local"),  # B27 TEXT_CHAIN kram
    "voice": ("edge_tts",),
    "agnes_video": ("agnes",),
}

_CANONICAL_WAIT_STATE_BY_KIND: Dict[str, str] = {
    "song": "WAITING_FOR_FREE_GPU",
    "image": "WAITING_FOR_FREE_QUOTA",
    "script": "WAITING_FOR_FREE_QUOTA",
    "voice": "WAITING_FOR_FREE_QUOTA",
    "agnes_video": "WAITING_FOR_FREE_QUOTA",
}

_CANONICAL_SHARED_GROUPS: Dict[str, tuple] = {
    "hf": ("hf_zerogpu",),
}

_CANONICAL_PAID_ROUTE_MARKERS = ("paid", "premium", "enterprise")

_READY_STATUS = "ready"
_DEFAULT_WAIT_STATE = "WAITING_FOR_FREE_QUOTA"

# Set of all canonical route names. Final jaanch 19 Dec: zhipu/
# openrouter DAILY_CAPS + actual-route markers mein the par kisi
# kind mein nahi, isliye canonical set se bahar the — cap 0,
# usage_status hamesha "exhausted", record_route_usage ValueError.
# Vision route bhi asal route hain, ginati sach honi chahiye.
_CANONICAL_ROUTES = frozenset(
    [route for routes in _CANONICAL_ROUTES_BY_KIND.values()
     for route in routes] + ["zhipu", "openrouter"]
)

# Upper bounds for usage amounts and capacities
_MAX_AMOUNT = 1_000_000
_MAX_CAPACITY = 1_000_000

# ---------------------------------------------------------------------------
# Public API (backward-compatible mutable copies)
# ---------------------------------------------------------------------------

ROUTES_BY_KIND: Dict[str, List[str]] = {
    kind: list(routes) for kind, routes in _CANONICAL_ROUTES_BY_KIND.items()
}

WAIT_STATE_BY_KIND: Dict[str, str] = dict(_CANONICAL_WAIT_STATE_BY_KIND)

DEFAULT_WAIT_STATE = _DEFAULT_WAIT_STATE

SHARED_GROUPS: Dict[str, List[str]] = {
    group: list(routes) for group, routes in _CANONICAL_SHARED_GROUPS.items()
}

PAID_ROUTE_MARKERS = _CANONICAL_PAID_ROUTE_MARKERS

READY_STATUS = _READY_STATUS

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_paid(route: str) -> bool:
    """True if route name contains any paid marker."""
    if not isinstance(route, str):
        return False
    lowered = route.lower()
    return any(marker in lowered for marker in _CANONICAL_PAID_ROUTE_MARKERS)


def _canonical_route_in_group(route: str) -> Optional[str]:
    """Return group name if canonical route belongs to a shared quota group."""
    for group, routes in _CANONICAL_SHARED_GROUPS.items():
        if route in routes:
            return group
    return None


def _normalize_route(route: Any) -> Optional[str]:
    """
    Normalize a route name to its canonical form.

    Accepts case/whitespace variants of canonical routes (e.g. 'HF_ZEROGPU',
    'hf_zerogpu '). Returns None for anything that is not a string or does
    not normalize to a canonical route.
    """
    if not isinstance(route, str):
        return None
    stripped = route.strip().lower()
    if stripped in _CANONICAL_ROUTES:
        return stripped
    return None


def _is_strictly_available(available: Any, route: str) -> bool:
    """
    Availability is strictly True (boolean), never truthy.
    `1`, `"yes"`, `"true"` are not accepted.
    Never raises even if `available` is an evil dict subclass.
    """
    if not isinstance(available, dict):
        return False
    try:
        return available.get(route) is True
    except Exception:
        return False


def _ledger_has_variant_keys(ledger: Dict[str, int]) -> bool:
    """
    Return True if any ledger key is a non-canonical spelling of a canonical route.
    """
    try:
        keys = list(ledger)
    except Exception:
        return True
    for key in keys:
        if isinstance(key, str):
            stripped = key.strip().lower()
            if stripped in _CANONICAL_ROUTES and stripped != key:
                return True
    return False


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def pick_route(kind: Any, available: Any) -> Dict[str, Any]:
    """
    Choose a route for a given kind.

    Returns a dict with keys:
      - status : "ready" or one of the WAITING_* states
      - route  : route string when status is "ready", else None
      - wajah  : human-readable explanation only when waiting

    Invalid or unhashable kinds never crash. Non-dict `available`
    is treated as unknown availability and the caller waits.
    Uses canonical internal tables; tampering with public tables
    (ROUTES_BY_KIND etc.) has no effect.
    """
    if not isinstance(kind, str):
        return {
            "status": _DEFAULT_WAIT_STATE,
            "route": None,
            "wajah": "unknown_kind",
        }

    if kind not in _CANONICAL_ROUTES_BY_KIND:
        wait_state = _CANONICAL_WAIT_STATE_BY_KIND.get(kind, _DEFAULT_WAIT_STATE)
        return {
            "status": wait_state,
            "route": None,
            "wajah": "unknown_kind",
        }

    wait_state = _CANONICAL_WAIT_STATE_BY_KIND.get(kind, _DEFAULT_WAIT_STATE)  # 4th trial: agnes_video KeyError

    if not isinstance(available, dict):
        return {
            "status": wait_state,
            "route": None,
            "wajah": "availability_not_dict",
        }

    for route in _CANONICAL_ROUTES_BY_KIND[kind]:
        if _is_paid(route):
            continue

        if not _is_strictly_available(available, route):
            continue

        group = _canonical_route_in_group(route)
        if group is not None:
            group_free = any(
                _is_strictly_available(available, member)
                for member in _CANONICAL_SHARED_GROUPS[group]
            )
            if not group_free:
                continue

        return {"status": _READY_STATUS, "route": route}

    return {
        "status": wait_state,
        "route": None,
        "wajah": "no_route_available",
    }


def classify_http_error(error_code: int, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Classify an HTTP error response into a structured result.

    Returns a dict with `is_quota_exhausted`, `retry_after`, and `reason`.
    `retry_after` is read from the `retry-after` / `Retry-After` header,
    clamped to [0, 3600], and malformed values are treated as 0.

    402 -> payment_required (quota exhausted)
    401 -> auth_failed (not quota)
    """
    retry_after = 0

    if headers is not None and hasattr(headers, 'get') and callable(headers.get):
        retry_after_raw = None

        if hasattr(headers, 'items') and callable(headers.items):
            try:
                for key, value in headers.items():
                    if isinstance(key, str) and key.lower() == 'retry-after':
                        retry_after_raw = value
                        break
            except Exception:
                retry_after_raw = None

        if retry_after_raw is None:
            for candidate in ('retry-after', 'Retry-After', 'RETRY-AFTER'):
                try:
                    retry_after_raw = headers.get(candidate)
                    if retry_after_raw is not None:
                        break
                except Exception:
                    continue

        if retry_after_raw is not None:
            if isinstance(retry_after_raw, bool):
                retry_after = 0
            elif isinstance(retry_after_raw, int):
                retry_after = retry_after_raw
            elif isinstance(retry_after_raw, str):
                s = retry_after_raw.strip()
                if s.startswith('+'):
                    s = s[1:]
                if s and all(c in '0123456789' for c in s):
                    s = s.lstrip('0') or '0'
                    if len(s) > 4:
                        retry_after = 3600
                    else:
                        retry_after = int(s)
                else:
                    retry_after = 0
            else:
                retry_after = 0

            retry_after = max(0, min(retry_after, 3600))

    if isinstance(error_code, int) and not isinstance(error_code, bool):
        if error_code == 429:
            is_quota, reason = True, "rate_limited"
        elif error_code == 403:
            is_quota, reason = True, "quota_exhausted"
        elif error_code == 503:
            is_quota, reason = True, "service_unavailable"
        elif error_code == 402:
            is_quota, reason = True, "payment_required"
        elif error_code == 401:
            is_quota, reason = False, "auth_failed"
        else:
            is_quota, reason = False, "unknown"
    else:
        is_quota, reason = False, "unknown"

    return {
        "is_quota_exhausted": is_quota,
        "retry_after": retry_after,
        "reason": reason,
    }


def record_usage(ledger: Dict[str, int], route: str, amount: int = 1) -> None:
    """
    Add usage to ledger for a canonical route.

    Only canonical route names are accepted (case/whitespace variants are
    normalized to canonical form). Unknown routes raise ValueError without
    mutating the ledger. If the route belongs to a shared group, every route
    in that group is incremented by the same amount.

    If the ledger contains any non-canonical spelling of a canonical route,
    it is considered corrupt and a ValueError is raised without mutation.
    """
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")

    canonical_route = _normalize_route(route)
    if canonical_route is None:
        raise ValueError("unknown route")  # no route value in message

    if _ledger_has_variant_keys(ledger):
        raise ValueError("ledger contains non-canonical route keys")

    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise ValueError("amount must be a positive integer")
    if amount > _MAX_AMOUNT:
        raise ValueError(f"amount exceeds maximum {_MAX_AMOUNT}")

    group = _canonical_route_in_group(canonical_route)

    keys_to_update = [canonical_route]
    if group is not None:
        for member in _CANONICAL_SHARED_GROUPS[group]:
            if member not in keys_to_update:
                keys_to_update.append(member)

    for key in keys_to_update:
        if key in ledger:
            value = ledger[key]
            if isinstance(value, dict):  # rebase {calls:n} roop
                value = value.get("calls")
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"ledger value for '{key}' must be a non-negative integer")
            ledger[key] = value

    for key in keys_to_update:
        current = ledger.get(key, 0)
        ledger[key] = current + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """
    Return True if the route's (shared) group usage is below `capacity`.

    Only canonical route names are accepted (case/whitespace variants are
    normalized). Unknown routes return False. Always fails closed on any
    invalid input, including a ledger that contains non-canonical route keys.
    """
    if not isinstance(ledger, dict):
        return False

    canonical_route = _normalize_route(route)
    if canonical_route is None:
        return False

    if _ledger_has_variant_keys(ledger):
        return False

    if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity <= 0:
        return False
    if capacity > _MAX_CAPACITY:
        return False

    group = _canonical_route_in_group(canonical_route)

    if group is not None:
        keys = list(_CANONICAL_SHARED_GROUPS[group])
    else:
        keys = [canonical_route]

    total_usage = 0
    for key in keys:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return False
            total_usage += value

    return total_usage < capacity



# ---------------------------------------------------------------------------
# Batch26 lane A (15 Dec 2026): asal env se availability + quota gate.
# Mercury draft ka shadow_evidence.probe_free_quota asal code mein hai
# hi nahi (invented) — reject. Yahan availability sirf un env key-naamo
# se banti hai jo asal caller pehle se padhta hai:
#   kaggle          KAGGLE_USERNAME+KAGGLE_KEY (kaggle_api.configured)
#   hf_zerogpu      HF_TOKEN ya ACE_ANONYMOUS="true" (generation_jobs)
#   cloudflare_flux CLOUDFLARE_ACCOUNT_ID/CF_ACCOUNT_ID +
#                   CLOUDFLARE_API_TOKEN/CF_API_TOKEN (generation_jobs)
#   groq/gemini/nvidia  GROQ_API_KEY/GEMINI_API_KEY/NVIDIA_API_KEY
#                   (dynamic_prompt_engine)
# local/edge_tts ke liye koi pakka env saboot nahi — fail-closed False
# (unknown = unavailable; quota khatm/unknown par intezaar, bill nahi).
# Key ki value kabhi return/log nahi hoti, sirf strict bool.
# ---------------------------------------------------------------------------

_KIND_ALIASES = {"thumbnail": "image", "photo": "image",
                 "gaana": "song"}


def _env_present(env: Any, *names: str) -> bool:
    """True sirf jab koi naam non-empty string value rakhta ho."""
    if not callable(getattr(env, "get", None)):
        return False
    for name in names:
        try:
            value = env.get(name)
        except Exception:
            return False
        if isinstance(value, str) and value.strip():
            return True
    return False


def availability_from_env(env: Any) -> Dict[str, bool]:
    """Free canonical routes ka {route: strict bool} asal env se.

    Paid route kabhi shamil nahi. Env dict na ho / evil mapping ho toh
    sab False (fail-closed)."""
    try:
        kaggle = (_env_present(env, "KAGGLE_USERNAME")
                  and _env_present(env, "KAGGLE_KEY"))
        hf = _env_present(env, "HF_TOKEN") or (
            str(_safe_env_get(env, "ACE_ANONYMOUS") or "").strip().lower() == "true")
        cf = (_env_present(env, "CLOUDFLARE_ACCOUNT_ID", "CF_ACCOUNT_ID")
              and _env_present(env, "CLOUDFLARE_API_TOKEN",
                               "CF_API_TOKEN"))
        return {
            "kaggle": kaggle is True,
            "hf_zerogpu": hf is True,
            "cloudflare_flux": cf is True,
            "agnes": _env_present(env, "AGNES_API_KEY") is True,
            "pixabay": _env_present(
                env, "PIXABAY_API_KEY") is True,
            "groq": _env_present(env, "GROQ_API_KEY") is True,
            "gemini": _env_present(env, "GEMINI_API_KEY") is True,
            "nvidia": _env_present(env, "NVIDIA_API_KEY") is True,
            "zhipu": _env_present(env, "ZHIPU_API_KEY") is True,
            "openrouter": _env_present(
                env, "OPENROUTER_API_KEY") is True,
            "local": False,
            "edge_tts": False,
        }
    except Exception:
        return {route: False for route in _CANONICAL_ROUTES}


def _safe_env_get(env: Any, name: str) -> Any:
    try:
        return env.get(name)
    except Exception:
        return None


def quota_gate(kind: Any, env: Any) -> Dict[str, Any]:
    """Dispatch se pehle quota faisla.

    Quota table wale kind (song/image/script/voice + thumbnail/photo/
    gaana alias) par pick_route ka ready/WAITING_* faisla. Table se
    bahar ke kind (reel/template/ajnabee) par status="not_applicable"
    — woh is table ka provider quota kharch hi nahi karte, unka asal
    raasta caller ke paas hai; yahan unhe rokna galat hoga."""
    if not isinstance(kind, str):
        return {"status": "not_applicable", "route": None}
    canonical = _KIND_ALIASES.get(kind.strip().lower(),
                                  kind.strip().lower())
    if canonical not in _CANONICAL_ROUTES_BY_KIND:
        return {"status": "not_applicable", "route": None}
    return pick_route(canonical, availability_from_env(env))


# ---------------------------------------------------------------------------
# 17 Dec 2026 lane A: usage ledger asal — pehle record_usage ka koi
# caller hi nahi tha (sirf shadow_evidence), gate sirf env-key dekhta
# tha. Ab: har kind ka ledger route, roz ka self-imposed free-budget
# cap (provider ka daava nahi — apna suraksha cap, env se badal sakta
# hai QUOTA_CAP_<ROUTE>), 90% warning, 100% par route switch ya stop
# wajah ke saath. Cap override: "0" = exhausted (fail-closed), galat
# value = default cap (fail-open kabhi nahi).
# ---------------------------------------------------------------------------

# A43 cap source likha: ye provider ka daava nahi, apna suraksha
# cap hai (env QUOTA_CAP_<ROUTE> se badle). CF asal pool 10,000
# neurons/UTC-din; flux cap 25 photo usi ke andar ka hisaab hai.
CF_NEURONS_PER_DAY = 10000
# Ek sach (antim jod jaanch): nightly.yml ke dono generation step
# (main chakkar + ACE-Step) env se 1200-1200 band hain, kul 2400
# < 10000 pool. PER_PROCESS 4500 sirf code-chhat hai (env na ho
# tab ka default); workflow env use hamesha 1200 par rakhta hai,
# isliye kul mein 4500 jodna jhooth tha (2400 != 6900 fail ki jad).
CF_NEURON_RUN_BUDGET_TOTAL = 2400  # A42: workflow env kul
CF_NEURON_PER_PROCESS_BUDGET = 4500  # code-chhat, env sirf kam kare
CAP_SOURCE = "self-imposed free-budget cap (env QUOTA_CAP_<ROUTE>)"
DAILY_CAPS: Dict[str, int] = {
    "kaggle": 4, "hf_zerogpu": 4,
    "cloudflare_flux": 25, "agnes": 120, "pixabay": 200,
    "groq": 100, "gemini": 100, "nvidia": 100,
    "zhipu": 100, "openrouter": 50,
    "local": 40, "edge_tts": 40,
}

# Ledger kind -> route kram (pehla pasandeeda). reel/template asal
# mein local render (ffmpeg/Pillow) kharch karte hain; thumbnail/
# photo_post photo route; script LLM route.
KIND_LEDGER_ROUTES: Dict[str, tuple] = {
    "song": ("kaggle", "hf_zerogpu"),
    "image": ("cloudflare_flux", "agnes", "pixabay"),
    "thumbnail": ("cloudflare_flux", "agnes", "pixabay", "local"),
    "photo_post": ("cloudflare_flux", "agnes", "pixabay"),
    "script": ("gemini", "groq", "nvidia"),  # B27: gemini-hard wahi gemini pool, local script ledger nahi
    "reel": ("local",),
    "template": ("local",),
    "voice": ("edge_tts",),
    "agnes_video": ("agnes",),
}

_KIND_LEDGER_ALIASES = {"direct_video": "agnes_video",
                        "ai_video": "agnes_video",
                        "photo": "image", "tasveer": "image",
                        "gaana": "song", "audio": "song",
                        "video": "reel", "short": "reel",
                        "song_reel": "reel", "thumb": "thumbnail"}


def canonical_ledger_kind(kind: Any) -> Optional[str]:
    if not isinstance(kind, str):
        return None
    k = kind.strip().lower()
    k = _KIND_LEDGER_ALIASES.get(k, k)
    return k if k in KIND_LEDGER_ROUTES else None


def route_cap(route: Any, env: Any = None) -> int:
    """Route ka roz cap; ajnabee route = 0 (exhausted, fail-closed)."""
    canonical = _normalize_route(route)
    if canonical is None:
        return 0
    raw = _safe_env_get(env, "QUOTA_CAP_" + canonical.upper())
    if isinstance(raw, str) and raw.strip().isdigit():
        return min(int(raw.strip()), _MAX_CAPACITY)
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return min(raw, _MAX_CAPACITY)
    return DAILY_CAPS.get(canonical, 0)


def _ledger_used(ledger: Any, route: str) -> Optional[int]:
    """Used ginati; corrupt value par None (fail-closed signal)."""
    if not isinstance(ledger, dict) or _ledger_has_variant_keys(ledger):
        return None
    value = ledger.get(route, 0)
    # A40/A43: rebase {calls:n} format bhi wahi ginati hai —
    # pehle gate use corrupt maan kar sab park kar deta tha.
    if isinstance(value, dict):
        value = value.get("calls")
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return None
    return value


def _unwrap_ledger(ledger: Any):
    """(usage|None, corrupt) — envelope {date,usage,...} ya seedha
    usage dict dono chalein. Corrupt envelope par usage None:
    gate/record fail-closed rahenge, chup-chaap reset kabhi nahi
    (17 Dec Copilot finding 2)."""
    if isinstance(ledger, dict) and "usage" in ledger \
            and "date" in ledger:
        if ledger.get("corrupt"):
            return None, True
        usage = ledger.get("usage")
        if not isinstance(usage, dict):
            return None, True
        return usage, False
    return ledger, False


def usage_status(ledger: Any, env: Any = None) -> Dict[str, Any]:
    """Har route {used, cap, pct, level ok|warning|exhausted|corrupt}."""
    ledger, _corrupt = _unwrap_ledger(ledger)
    out: Dict[str, Any] = {}
    for route in sorted(DAILY_CAPS):
        cap = route_cap(route, env)
        used = _ledger_used(ledger, route)
        if used is None:
            out[route] = {"used": None, "cap": cap, "pct": None,
                          "level": "corrupt"}
            continue
        pct = 100 if cap == 0 else min(999, round(used * 100 / cap))
        level = ("exhausted" if used >= cap
                 else "warning" if pct >= 90 else "ok")
        out[route] = {"used": used, "cap": cap, "pct": pct,
                      "level": level}
    return out


def quota_warnings(ledger: Any, env: Any = None) -> list:
    """90%+ wale route ki warning list (summary ke liye)."""
    return [{"route": r, "used": s["used"], "cap": s["cap"],
             "pct": s["pct"], "level": s["level"],
             "wajah": (f"{r} free quota {s['pct']}% "
                       f"({s['used']}/{s['cap']}) — "
                       + ("100% khatm, route switch/stop"
                          if s["level"] == "exhausted"
                          else "90% paar, savdhaan"))}
            for r, s in usage_status(ledger, env).items()
            if s["level"] in ("warning", "exhausted")]


def gate_with_ledger(kind: Any, env: Any, ledger: Any) -> Dict[str, Any]:
    """Ledger-aware gate: 100% par switch, sab khatm toh stop wajah.

    Wapas {status ready|WAITING_*|not_applicable, route, wajah?,
    switched_from?, warning?}. Corrupt ledger = fail-closed WAITING
    (provider kind par andha kharch kabhi nahi). Env-key availability
    sirf un route par shart hai jinke key asal mein chahiye
    (local/edge_tts bina key chalte hain — availability table mein
    woh fail-closed False hain, isliye yahan alag chhoot)."""
    canonical_kind = canonical_ledger_kind(kind)
    if canonical_kind is None:
        return {"status": "not_applicable", "route": None}
    wait = _CANONICAL_WAIT_STATE_BY_KIND.get(
        canonical_kind, _DEFAULT_WAIT_STATE)
    if canonical_kind == "song":
        wait = "WAITING_FOR_FREE_GPU"
    routes = KIND_LEDGER_ROUTES[canonical_kind]
    ledger, _corrupt = _unwrap_ledger(ledger)
    if _corrupt or not isinstance(ledger, dict) \
            or _ledger_has_variant_keys(ledger):
        return {"status": wait, "route": None,
                "wajah": "usage ledger corrupt — fail-closed intezaar"}
    available = availability_from_env(env)
    exhausted, unavailable = [], []
    for idx, route in enumerate(routes):
        used = _ledger_used(ledger, route)
        if used is None:
            return {"status": wait, "route": None,
                    "wajah": "usage ledger corrupt — fail-closed intezaar"}
        cap = route_cap(route, env)
        if used >= cap:
            exhausted.append(route)
            continue
        if route not in ("local", "edge_tts") \
                and available.get(route) is not True:
            unavailable.append(route)
            continue
        result: Dict[str, Any] = {"status": _READY_STATUS,
                                  "route": route}
        if idx > 0 and exhausted:
            result["switched_from"] = exhausted[0]
            result["wajah"] = (f"{exhausted[0]} quota 100% khatm — "
                               f"{route} par switch")
        pct = 100 if cap == 0 else round(used * 100 / cap)
        if pct >= 90:
            result["warning"] = (f"{route} free quota {pct}% "
                                 f"({used}/{cap}) — 90% paar")
        return result
    if exhausted and not unavailable:
        return {"status": wait, "route": None,
                "wajah": ("quota_100: " + ",".join(exhausted)
                          + " roz cap khatm — intezaar, paid band")}
    if exhausted:
        return {"status": wait, "route": None,
                "wajah": ("quota_100: " + ",".join(exhausted)
                          + " khatm, baaki route key nahi — intezaar")}
    return {"status": wait, "route": None,
            "wajah": "no_route_available"}


def record_kind_usage(ledger: Any, kind: Any, env: Any = None,
                      amount: int = 1) -> Dict[str, Any]:
    """Kind ka usage asal ledger mein record karo (record_usage caller).

    Route wahi jo gate chunta; gate WAITING ho toh bhi kaam ho chuka
    hai isliye pehle uplabdh/pasandeeda route par record (ginati sach
    rahe, cap se upar ja sakta hai — level exhausted dikhega).
    Kabhi raise nahi; corrupt ledger par error dict, mutation nahi."""
    canonical_kind = canonical_ledger_kind(kind)
    if canonical_kind is None:
        return {"kind": kind, "recorded": False,
                "wajah": "unknown_kind"}
    ledger, _corrupt = _unwrap_ledger(ledger)
    if _corrupt or not isinstance(ledger, dict) \
            or _ledger_has_variant_keys(ledger):
        return {"kind": canonical_kind, "recorded": False,
                "wajah": "ledger_corrupt"}
    decision = gate_with_ledger(canonical_kind, env, ledger)
    route = decision.get("route") or KIND_LEDGER_ROUTES[canonical_kind][0]
    try:
        record_usage(ledger, route, amount)
    except Exception as exc:  # noqa: BLE001
        return {"kind": canonical_kind, "recorded": False,
                "route": route, "wajah": type(exc).__name__}
    status = usage_status(ledger, env)[route]
    out = {"kind": canonical_kind, "recorded": True, "route": route,
           "used": status["used"], "cap": status["cap"],
           "pct": status["pct"], "level": status["level"]}
    if status["level"] in ("warning", "exhausted"):
        out["warning"] = (f"{route} free quota {status['pct']}% "
                          f"({status['used']}/{status['cap']})")
    if decision.get("switched_from"):
        out["switched_from"] = decision["switched_from"]
    return out


# Asal provider route naam (result/attempts se) -> ledger route.
# Kram mahatvapurna hai: "ace-step-hf-spaces-fallback" mein hf
# pehle pakdo, "pillow-thumbnail (FLUX nahi chala)" mein flux
# galti se na ginno — call hui hi nahi thi.
_ACTUAL_ROUTE_MARKERS = (
    ("hf_zerogpu", ("hf-spaces", "hf spaces", "hf fallback",
                    "huggingface", "hf_zerogpu", "zerogpu")),
    ("kaggle", ("kaggle",)),
    ("agnes", ("agnes", "agnes-ai", "agnes-image")),
    ("pixabay", ("pixabay",)),
    ("cloudflare_flux", ("cloudflare", "cloudflare_flux")),
    ("groq", ("groq",)),
    ("gemini", ("gemini",)),
    ("zhipu", ("zhipu",)),
    ("openrouter", ("openrouter",)),
    ("nvidia", ("nvidia", "nemotron")),
    ("edge_tts", ("edge_tts", "edge-tts", "edge tts")),
    ("local", ("local", "pillow", "ffmpeg", "template:")),
)
_NO_CALL_MARKERS = ("skipped", "credentials missing", "key nahi",
                    "not configured", "nahi chala", "disabled")


def canonical_actual_route(raw: Any) -> Optional[str]:
    """Result/attempt ke asal route naam se ledger route ya None.

    Provider call hui hi nahi (skipped/key nahi) toh None — kharch
    ginna jhooth hoga. Ajnabee route bhi None (andha ginna nahi)."""
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower()
    if not text:
        return None
    if "pillow" in text:
        # "pillow-thumbnail (FLUX nahi chala)": FLUX call nahi
        # hui, par local render asal mein hua — local ginno.
        return "local"
    if any(m in text for m in _NO_CALL_MARKERS):
        return None
    if text in _CANONICAL_ROUTES:
        return text
    # 19 Dec doosri jaanch: "agnes-flux+thumbnail-engine" mein
    # flux pehle pakda jata tha, Agnes usage Cloudflare mein
    # gin jata tha. Marker pehle (agnes sabse pehle hai),
    # flux-check aakhir mein.
    for route, markers in _ACTUAL_ROUTE_MARKERS:
        if any(m in text for m in markers):
            return route
    if "flux" in text and "pillow" not in text:
        return "cloudflare_flux"
    return None


def record_route_usage(ledger: Any, route: Any, env: Any = None,
                       amount: int = 1) -> Dict[str, Any]:
    """Asal route ka usage record (17 Dec Copilot finding 3).

    record_kind_usage gate se route andaza lagata tha — HF backup
    success Kaggle mein gin gaya. Ab caller result ka asal route
    deta hai, failed attempt bhi yahi se gina jata hai. Kabhi
    raise nahi; corrupt ledger par mutation nahi."""
    canonical = _normalize_route(route) \
        or canonical_actual_route(route)
    if canonical is None:
        return {"recorded": False, "route": None,
                "wajah": "unknown_route"}
    usage, _corrupt = _unwrap_ledger(ledger)
    if _corrupt or not isinstance(usage, dict) \
            or _ledger_has_variant_keys(usage):
        return {"recorded": False, "route": canonical,
                "wajah": "ledger_corrupt"}
    try:
        record_usage(usage, canonical, amount)
    except Exception as exc:  # noqa: BLE001
        return {"recorded": False, "route": canonical,
                "wajah": type(exc).__name__}
    status = usage_status(usage, env)[canonical]
    out = {"recorded": True, "route": canonical,
           "used": status["used"], "cap": status["cap"],
           "pct": status["pct"], "level": status["level"]}
    if status["level"] in ("warning", "exhausted"):
        out["warning"] = (f"{canonical} free quota {status['pct']}% "
                          f"({status['used']}/{status['cap']})")
    return out


def _valid_date_str(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    parts = value.split("-")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return False
    year, month, day = (int(p) for p in parts)
    return 2000 <= year <= 2100 and 1 <= month <= 12 \
        and 1 <= day <= 31


def daily_ledger(raw: Any, today: Any) -> Dict[str, Any]:
    """State wala ledger {date, usage, recorded_ids} aaj ke liye.

    Sahi purani tarih = roz reset (usage+recorded_ids saaf).
    Pehli baar (raw None) = khaali naya. Par malformed persisted
    state (string, non-dict usage, galat recorded_ids, bhavishya
    ki tarih) chup-chaap khaali nahi hoga — corrupt flag ke saath
    wapas, gate/record fail-closed, wajah saaf (17 Dec Copilot
    finding 2: pehle malformed ledger empty bankar gate ready de
    deta tha). Theek karne ka raasta: state se provider_usage_ledger
    hata do (owner step) — tab pehli-baar wala khaali ledger banega."""
    today_s = str(today or "")
    if raw is None:
        return {"date": today_s, "usage": {}, "recorded_ids": []}

    def _corrupt(wajah):
        return {"date": today_s, "usage": {}, "recorded_ids": [],
                "corrupt": True,
                "corrupt_wajah": (
                    "usage ledger corrupt hai (" + wajah + ") — "
                    "fail-closed intezaar; theek karne ke liye state "
                    "se provider_usage_ledger hatao (owner step)"),
                "corrupt_raw": (raw[:80] if isinstance(raw, str)
                                else raw if isinstance(
                                    raw, (int, float, bool))
                                else type(raw).__name__)}

    if not isinstance(raw, dict):
        return _corrupt("ledger dict nahi hai")
    if raw.get("corrupt"):
        return _corrupt("pichhli baar se corrupt chala aa raha hai")
    date = raw.get("date")
    if not _valid_date_str(date):
        return _corrupt("ledger ki tarih galat hai")
    if date > today_s:
        return _corrupt("ledger ki tarih bhavishya ki hai")
    usage = raw.get("usage")
    if not isinstance(usage, dict):
        return _corrupt("ledger usage dict nahi hai")
    ids = raw.get("recorded_ids", [])
    if not isinstance(ids, list) \
            or not all(isinstance(i, str) for i in ids):
        return _corrupt("ledger recorded_ids galat hai")
    if date != today_s:
        return {"date": today_s, "usage": {}, "recorded_ids": []}
    # A44: ek kharab route entry poora ledger park kar deti thi.
    # Kharab entry quarantine soochi mein, baaki route chalein —
    # ginati chup-chaap reset nahi, wajah saath jayegi.
    _clean_usage, _quarantined = {}, []
    for _route, _info in usage.items():
        if (isinstance(_info, int)
                and not isinstance(_info, bool) and _info >= 0) or (
                isinstance(_info, dict) and isinstance(
                    _info.get("calls"), int)
                and not isinstance(_info.get("calls"), bool)
                and _info["calls"] >= 0):
            _clean_usage[_route] = _info  # roop barkarar (int/dict)
        else:
            _quarantined.append(str(_route))
    _out = {"date": today_s, "usage": _clean_usage,
            "recorded_ids": ids[-2000:]}
    if _quarantined:
        _out["quarantined_routes"] = _quarantined
        _out["quarantine_wajah"] = (
            "kharab usage entry quarantine: "
            + ",".join(_quarantined)
            + " — baaki route ginati barkarar")
    return _out


# B16: ek key ki saari ginati ek jagah — Groq text+whisper (aur
# aage vision) ek hi in-process counter baant-te hain.
# Sach (antim jaanch 25 Dec, Mercury): ye counter SIRF is process
# ka hai — alag process (nightly/ACE step) ka apna counter hoga,
# isliye ye cross-process kul-cap ki guarantee NAHI deta. Kul
# din-cap ka asal sach upar wala ledger/budget hai; ye sirf ek
# process ke andar do raaston ko ek cap baantne deta hai.
import time as _time_shared
_SHARED_CALLS = {}


def shared_call_allow(route, cap, now=None):
    now = _time_shared.time() if now is None else now
    calls = [t for t in _SHARED_CALLS.get(route, [])
             if now - t < 86400]
    _SHARED_CALLS[route] = calls
    return len(calls) < max(0, int(cap))


def shared_call_record(route, now=None):
    now = _time_shared.time() if now is None else now
    _SHARED_CALLS.setdefault(route, []).append(now)
    return len(_SHARED_CALLS[route])


def shared_call_count(route, now=None):
    now = _time_shared.time() if now is None else now
    return len([t for t in _SHARED_CALLS.get(route, [])
                if now - t < 86400])

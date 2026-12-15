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
    "image": ("cloudflare_flux", "zhipu"),
    "script": ("groq", "gemini", "nvidia", "local"),
    "voice": ("edge_tts",),
}

_CANONICAL_WAIT_STATE_BY_KIND: Dict[str, str] = {
    "song": "WAITING_FOR_FREE_GPU",
    "image": "WAITING_FOR_FREE_QUOTA",
    "script": "WAITING_FOR_FREE_QUOTA",
    "voice": "WAITING_FOR_FREE_QUOTA",
}

_CANONICAL_SHARED_GROUPS: Dict[str, tuple] = {
    "hf": ("hf_zerogpu",),
}

_CANONICAL_PAID_ROUTE_MARKERS = ("paid", "premium", "enterprise")

_READY_STATUS = "ready"
_DEFAULT_WAIT_STATE = "WAITING_FOR_FREE_QUOTA"

# Set of all canonical route names
_CANONICAL_ROUTES = frozenset(
    route for routes in _CANONICAL_ROUTES_BY_KIND.values() for route in routes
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

    wait_state = _CANONICAL_WAIT_STATE_BY_KIND[kind]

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
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"ledger value for '{key}' must be a non-negative integer")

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
#   zhipu           ZHIPU_API_KEY (generation_jobs)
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
            _safe_env_get(env, "ACE_ANONYMOUS") == "true")
        cf = (_env_present(env, "CLOUDFLARE_ACCOUNT_ID", "CF_ACCOUNT_ID")
              and _env_present(env, "CLOUDFLARE_API_TOKEN",
                               "CF_API_TOKEN"))
        return {
            "kaggle": kaggle is True,
            "hf_zerogpu": hf is True,
            "cloudflare_flux": cf is True,
            "zhipu": _env_present(env, "ZHIPU_API_KEY") is True,
            "groq": _env_present(env, "GROQ_API_KEY") is True,
            "gemini": _env_present(env, "GEMINI_API_KEY") is True,
            "nvidia": _env_present(env, "NVIDIA_API_KEY") is True,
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

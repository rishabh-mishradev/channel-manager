# ---------------------------- provider_quota.py ----------------------------
"""
Provider quota eligibility and route selection.

This module implements the `pick_route` contract described in the facts.
It is offline, pure, and never imports other pipeline modules.

Feature flags: no global flag exists here; this module only exports pure
helpers. Paid route markers are always skipped.
"""

from typing import Any, Dict, List, Optional

# Known route map (kind -> ordered list)
ROUTES_BY_KIND: Dict[str, List[str]] = {
    "song": ["kaggle", "hf_zerogpu"],
    "image": ["cloudflare_flux", "zhipu"],
    "script": ["groq", "gemini", "nvidia", "local"],
    "voice": ["edge_tts"],
}

# Kind -> waiting state when no route is available
WAIT_STATE_BY_KIND: Dict[str, str] = {
    "song": "WAITING_FOR_FREE_GPU",
    "image": "WAITING_FOR_FREE_QUOTA",
    "script": "WAITING_FOR_FREE_QUOTA",
    "voice": "WAITING_FOR_FREE_QUOTA",
}
DEFAULT_WAIT_STATE = "WAITING_FOR_FREE_QUOTA"

# Shared-quota groups: group name -> routes in that group
SHARED_GROUPS: Dict[str, List[str]] = {
    "hf": ["hf_zerogpu"],   # Hugging Face Spaces share one quota
}

# Paid route markers (hypothetical; actual paid list is not part of the facts)
PAID_ROUTE_MARKERS = ("paid", "premium", "enterprise")

READY_STATUS = "ready"


def _is_paid(route: str) -> bool:
    """True if route name contains any paid marker."""
    lowered = route.lower()
    return any(marker in lowered for marker in PAID_ROUTE_MARKERS)


def _route_in_group(route: str) -> Optional[str]:
    """Return group name if route belongs to a shared quota group."""
    for group, routes in SHARED_GROUPS.items():
        if route in routes:
            return group
    return None


def _is_strictly_available(available: Dict[str, Any], route: str) -> bool:
    """
    Availability is strictly True (boolean), never truthy.
    `1`, `"yes"`, `"true"` are not accepted.
    """
    if not isinstance(available, dict):
        return False
    return available.get(route) is True


def pick_route(kind: Any, available: Any) -> Dict[str, Any]:
    """
    Choose a route for a given kind.

    Returns a dict with keys:
      - status : "ready" or one of the WAITING_* states
      - route  : route string when status is "ready", else None
      - wajah  : human-readable explanation only when waiting

    Invalid or unhashable kinds never crash. Non-dict `available`
    is treated as unknown availability and the caller waits.
    """
    # Explicitly guard for non-string / unhashable kind.
    if not isinstance(kind, str):
        return {
            "status": DEFAULT_WAIT_STATE,
            "route": None,
            "wajah": "unknown_kind",
        }

    if kind not in ROUTES_BY_KIND:
        wait_state = WAIT_STATE_BY_KIND.get(kind, DEFAULT_WAIT_STATE)
        return {
            "status": wait_state,
            "route": None,
            "wajah": "unknown_kind",
        }

    wait_state = WAIT_STATE_BY_KIND[kind]

    # available must be a dict; otherwise we have no information.
    if not isinstance(available, dict):
        return {
            "status": wait_state,
            "route": None,
            "wajah": "availability_not_dict",
        }

    for route in ROUTES_BY_KIND[kind]:
        if _is_paid(route):
            continue

        if not _is_strictly_available(available, route):
            continue

        # Shared-group routes share one quota; at least one member must be free.
        group = _route_in_group(route)
        if group is not None:
            group_free = any(
                _is_strictly_available(available, member)
                for member in SHARED_GROUPS[group]
            )
            if not group_free:
                continue

        return {"status": READY_STATUS, "route": route}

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
    """
    retry_after = 0

    # Parse retry_after from headers if dict-like (never crash)
    if headers is not None and hasattr(headers, 'get') and callable(headers.get):
        retry_after_raw = None

        # Try to find case-insensitive key via items() if available
        if hasattr(headers, 'items') and callable(headers.items):
            try:
                for key, value in headers.items():
                    if isinstance(key, str) and key.lower() == 'retry-after':
                        retry_after_raw = value
                        break
            except Exception:
                retry_after_raw = None

        # Fallback to direct get attempts for common case variants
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
                # Accept only ASCII digits (0-9), no superscripts, Arabic-Indic, etc.
                if s and all(c in '0123456789' for c in s):
                    # Strip leading zeros, but keep at least one digit
                    s = s.lstrip('0') or '0'
                    # Clamp to 3600 without int() on huge strings
                    if len(s) > 4:
                        retry_after = 3600
                    else:
                        retry_after = int(s)
                else:
                    retry_after = 0
            else:
                retry_after = 0

            retry_after = max(0, min(retry_after, 3600))

    # Determine quota status (fail-closed for non-int / bool error_code)
    if isinstance(error_code, int) and not isinstance(error_code, bool):
        if error_code == 429:
            is_quota, reason = True, "rate_limited"
        elif error_code == 403:
            is_quota, reason = True, "quota_exhausted"
        elif error_code == 503:
            is_quota, reason = True, "service_unavailable"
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
    Add usage to ledger for a route.
    If the route belongs to a shared group, every route in that group
    is incremented by the same amount (without double-counting the route).
    """
    # Validate ledger
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")

    # Validate route
    if not isinstance(route, str) or len(route) == 0:
        raise ValueError("route must be a non-empty string")

    # Validate amount (bool rejected)
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise ValueError("amount must be a positive integer")

    # Determine group membership
    group = _route_in_group(route)

    # Collect all keys to update (route + distinct group members)
    keys_to_update = [route]
    if group is not None:
        for member in SHARED_GROUPS[group]:
            if member not in keys_to_update:
                keys_to_update.append(member)

    # Validate existing values before any mutation (corrupt ledger must not reset)
    for key in keys_to_update:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"ledger value for '{key}' must be a non-negative integer")

    # Now mutate (each key exactly once)
    for key in keys_to_update:
        current = ledger.get(key, 0)
        ledger[key] = current + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """
    Return True if the route's (shared) group usage is below `capacity`.
    For non-group routes, only the route's own usage is checked.
    Always fails closed (returns False) on any invalid input.
    """
    # Fail-closed validation
    if not isinstance(ledger, dict):
        return False
    if not isinstance(route, str) or len(route) == 0:
        return False
    if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity <= 0:
        return False

    # Determine group membership
    group = _route_in_group(route)

    # Collect relevant keys
    if group is not None:
        keys = list(SHARED_GROUPS[group])
    else:
        keys = [route]

    # Validate existing values and compute total (missing = 0)
    total_usage = 0
    for key in keys:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return False
            total_usage += value

    return total_usage < capacity

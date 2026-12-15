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
    headers = headers if headers is not None else {}
    retry_after_raw = headers.get("retry-after") or headers.get("Retry-After")
    retry_after = 0
    if retry_after_raw is not None:
        try:
            retry_after = int(retry_after_raw)
        except (TypeError, ValueError):
            retry_after = 0
    retry_after = max(0, min(retry_after, 3600))

    is_quota = error_code in (429, 403, 503)
    reason = "unknown"
    if error_code == 429:
        reason = "rate_limited"
    elif error_code == 403:
        reason = "quota_exhausted"
    elif error_code == 503:
        reason = "service_unavailable"

    return {
        "is_quota_exhausted": is_quota,
        "retry_after": retry_after,
        "reason": reason,
    }


def record_usage(ledger: Dict[str, int], route: str, amount: int = 1) -> None:
    """
    Add usage to ledger for a route.
    If the route belongs to a shared group, every route in that group
    is incremented by the same amount.
    """
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")
    if amount <= 0:
        raise ValueError("amount must be positive")

    ledger[route] = ledger.get(route, 0) + amount
    group = _route_in_group(route)
    if group is not None:
        for member in SHARED_GROUPS[group]:
            ledger[member] = ledger.get(member, 0) + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """
    Return True if the route's (shared) group usage is below `capacity`.
    For non-group routes, only the route's own usage is checked.
    """
    group = _route_in_group(route)
    if group is not None:
        total_usage = sum(ledger.get(member, 0) for member in SHARED_GROUPS[group])
        return total_usage < capacity
    return ledger.get(route, 0) < capacity

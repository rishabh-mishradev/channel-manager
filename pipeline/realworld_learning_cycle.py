# realworld_learning_cycle.py
"""
Real-world learning cycle module for Channel Manager.

This module implements a fail-closed cycle that either completes successfully,
stops due to budget/quota exhaustion, or is blocked due to invalid/missing inputs
or unmet rights/novelty requirements.

Status codes:
    - COMPLETED: All cycles/records processed within budget and quota.
    - STOPPED_BY_BUDGET: Budget or quota exhausted before completion.
    - BLOCKED: Input validation failed or rights/novelty/publishing_permission violated.

Hard rules:
    - No network access.
    - No posting/upload/schedule/reply.
    - publishing_permission must always be False.
    - Missing metrics are None, never 0.
    - Actual 0 stays 0.
    - Views != reach.
    - No fabricated data.
    - Fail-closed on malformed input.
    - Standard library only.
"""

from __future__ import annotations

import math
from typing import Any, Dict

# Status constants
COMPLETED = "COMPLETED"
STOPPED_BY_BUDGET = "STOPPED_BY_BUDGET"
BLOCKED = "BLOCKED"

# Default maximum number of cycles if not specified
DEFAULT_MAX_CYCLES = 6


def realworld_learning_cycle(config: Dict[str, Any]) -> str:
    """
    Execute a real-world learning cycle based on the provided configuration.

    Args:
        config: Dictionary with keys:
            - budget (float/int): Available budget. Must be >= 0.
            - quota (int): Available quota (e.g., number of records). Must be >= 0.
            - rights (bool): Whether content rights are granted. Must be True.
            - novelty (bool): Whether novelty check passed. Must be True.
            - publishing_permission (bool): Must be False.
            - max_cycles (int, optional): Maximum number of cycles. Default 6.
            - records (list, optional): List of records to process. If provided,
              quota limits the number of records processed.

    Returns:
        str: One of COMPLETED, STOPPED_BY_BUDGET, BLOCKED.

    Raises:
        No exceptions; all errors are converted to BLOCKED.
    """
    # Fail-closed on malformed input
    if not isinstance(config, dict):
        return BLOCKED

    # Validate required fields
    required_keys = ("budget", "quota", "rights", "novelty", "publishing_permission")
    for key in required_keys:
        if key not in config:
            return BLOCKED

    budget = config["budget"]
    quota = config["quota"]
    rights = config["rights"]
    novelty = config["novelty"]
    publishing_permission = config["publishing_permission"]

    # Type checks
    if not isinstance(budget, (int, float)) or isinstance(budget, bool):
        return BLOCKED
    if not isinstance(quota, int) or isinstance(quota, bool):
        return BLOCKED
    if not isinstance(rights, bool):
        return BLOCKED
    if not isinstance(novelty, bool):
        return BLOCKED
    if not isinstance(publishing_permission, bool):
        return BLOCKED

    # Value checks
    if isinstance(budget, float) and not math.isfinite(budget):
        return BLOCKED  # NaN/inf would otherwise slip past every comparison
    if budget < 0 or quota < 0:
        return BLOCKED
    if not rights or not novelty:
        return BLOCKED
    if publishing_permission:
        return BLOCKED

    # Optional max_cycles
    max_cycles = config.get("max_cycles", DEFAULT_MAX_CYCLES)
    if not isinstance(max_cycles, int) or isinstance(max_cycles, bool) or max_cycles <= 0:
        return BLOCKED

    # Optional records list
    records = config.get("records", None)
    if records is not None:
        if not isinstance(records, list):
            return BLOCKED
        # Validate each record is a dict (fail-closed)
        for record in records:
            if not isinstance(record, dict):
                return BLOCKED
        # 1 budget + 1 quota per record, checked before consuming, so a
        # float budget b funds ceil(b) records (b=2.5 -> 3). Arithmetic
        # instead of a loop: same result, no hang on huge inputs.
        if len(records) > quota or len(records) > math.ceil(budget):
            return STOPPED_BY_BUDGET
        return COMPLETED

    # No records -> run cycles (same ceil semantics as records)
    if max_cycles > quota or max_cycles > math.ceil(budget):
        return STOPPED_BY_BUDGET
    return COMPLETED


if __name__ == "__main__":
    # Quick self-test (not part of unit tests)
    example = {
        "budget": 10,
        "quota": 10,
        "rights": True,
        "novelty": True,
        "publishing_permission": False,
        "max_cycles": 3,
    }
    print(realworld_learning_cycle(example))  # COMPLETED

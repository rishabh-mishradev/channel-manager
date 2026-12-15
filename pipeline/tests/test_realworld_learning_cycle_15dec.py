# tests/test_realworld_learning_cycle.py
"""
Unit tests for realworld_learning_cycle module.
"""

import sys
import unittest
from pathlib import Path

# Resolve module path relative to this test file
MODULE_PATH = Path(__file__).resolve().parents[1] / "realworld_learning_cycle.py"
sys.path.insert(0, str(MODULE_PATH.parent))

from realworld_learning_cycle import (
    BLOCKED,
    COMPLETED,
    STOPPED_BY_BUDGET,
    realworld_learning_cycle,
)


class TestRealworldLearningCycle(unittest.TestCase):
    """Test cases for the cycle function."""

    def setUp(self):
        """Base valid configuration.

        Hardening 15 Dec: COMPLETED ab asal saboot (valid records) bina
        nahi; budget poori ikai (int) hi; max_cycles hard cap 6.
        Purane dheele test yahi sakht karke rakhe hain, gate dheela nahi.
        """
        self.valid_config = {
            "budget": 10,
            "quota": 10,
            "rights": True,
            "novelty": True,
            "publishing_permission": False,
            "max_cycles": 3,
            "records": [
                {"id": "r1", "source": "youtube", "views": 100},
                {"id": "r2", "source": "instagram", "reach": 50},
                {"id": "r3", "source": "youtube", "views": 0},
            ],
        }

    # --- Successful cycle ---
    def test_successful_cycle(self):
        """Valid inputs should yield COMPLETED."""
        result = realworld_learning_cycle(self.valid_config)
        self.assertEqual(result, COMPLETED)

    # --- Budget stop at runtime ---
    def test_budget_stop_runtime(self):
        """Budget exhaustion during cycles should yield STOPPED_BY_BUDGET."""
        config = self.valid_config.copy()
        config["budget"] = 1  # 3 records ke liye budget kam
        config["max_cycles"] = 5
        result = realworld_learning_cycle(config)
        self.assertEqual(result, STOPPED_BY_BUDGET)

    # --- Quota stop with competitor records ---
    def test_quota_stop_competitor_records(self):
        """Quota exhaustion while processing records should yield STOPPED_BY_BUDGET."""
        config = self.valid_config.copy()
        config["records"] = [
            {"id": f"r{i}", "source": "youtube", "views": i}
            for i in range(5)
        ]
        config["max_cycles"] = 5
        config["quota"] = 3  # only 3 records can be processed
        result = realworld_learning_cycle(config)
        self.assertEqual(result, STOPPED_BY_BUDGET)

    # --- Blocked cases ---
    def test_blocked_missing_key(self):
        """Missing required key should yield BLOCKED."""
        config = self.valid_config.copy()
        del config["rights"]
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_rights_false(self):
        """rights=False should yield BLOCKED."""
        config = self.valid_config.copy()
        config["rights"] = False
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_novelty_false(self):
        """novelty=False should yield BLOCKED."""
        config = self.valid_config.copy()
        config["novelty"] = False
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_publishing_permission_true(self):
        """publishing_permission=True should yield BLOCKED."""
        config = self.valid_config.copy()
        config["publishing_permission"] = True
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_invalid_budget_type(self):
        """Non-numeric budget should yield BLOCKED."""
        config = self.valid_config.copy()
        config["budget"] = "ten"
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_invalid_quota_type(self):
        """Non-integer quota should yield BLOCKED."""
        config = self.valid_config.copy()
        config["quota"] = 3.5
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_negative_budget(self):
        """Negative budget should yield BLOCKED."""
        config = self.valid_config.copy()
        config["budget"] = -1
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_malformed_records(self):
        """Non-dict record should yield BLOCKED."""
        config = self.valid_config.copy()
        config["records"] = [1, 2, 3]
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_non_dict_config(self):
        """Non-dict config should yield BLOCKED."""
        self.assertEqual(realworld_learning_cycle("invalid"), BLOCKED)

    def test_blocked_invalid_max_cycles(self):
        """max_cycles <= 0 or non-int should yield BLOCKED."""
        config = self.valid_config.copy()
        config["max_cycles"] = 0
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)
        config["max_cycles"] = "three"
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_blocked_nan_and_inf_budget(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            config = self.valid_config.copy(); config["budget"] = bad
            self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_exact_boundary_and_float_budget(self):
        # Sakht: float budget (ceil semantics) ab BLOCKED, khaali records
        # par COMPLETED nahi — saboot bina learning poori nahi.
        config = self.valid_config.copy()
        config.update(budget=3, quota=3, max_cycles=3)
        self.assertEqual(realworld_learning_cycle(config), COMPLETED)
        config.update(budget=2.5, quota=3, max_cycles=3)
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)
        config.update(budget=2, max_cycles=3)  # 3 records, budget 2
        self.assertEqual(realworld_learning_cycle(config), STOPPED_BY_BUDGET)
        config.update(budget=0, quota=0, records=[])
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)
        config = self.valid_config.copy()
        del config["records"]  # records gayab -> BLOCKED
        self.assertEqual(realworld_learning_cycle(config), BLOCKED)

    def test_forbidden_imports_absent(self):
        source = (Path(__file__).resolve().parents[1]
                  / "realworld_learning_cycle.py").read_text(encoding="utf-8")
        for name in ("nightly_run", "generation_jobs", "supabase_sync",
                     "posting", "comment_dm_engine", "requests", "urllib"):
            self.assertNotIn(f"import {name}", source)
            self.assertNotIn(f"from {name}", source)


if __name__ == "__main__":
    unittest.main()

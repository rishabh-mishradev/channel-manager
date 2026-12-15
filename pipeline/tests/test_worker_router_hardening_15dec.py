"""Worker router hardening tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from unittest.mock import patch

import worker_router
from worker_router import select_jobs_for_night


def make_job(job_id, channel="a", status="queued", kind=None, reel_kind=None, owner=None, expires=0):
    job = {
        "id": job_id,
        "channel": channel,
        "generation_status": status,
        "lease_owner": owner,
        "lease_expires_at": expires,
    }
    if kind is not None:
        job["generation_kind"] = kind
    if reel_kind is not None:
        job["reel_kind"] = reel_kind
    return job


class TestSelectJobsForNightHardening(unittest.TestCase):

    def setUp(self):
        self.quota = {
            "per_channel": {"a": 1, "b": 1, "c": 1},
            "total": 10,
            "song_cap": 1,
        }
        self.state = {"generation_jobs": []}

    def test_01_flag_off_returns_disabled(self):
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "false"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [])
        self.assertEqual(meta, {"disabled": True})

    def test_02_flag_on_normal_selection(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a"),
            make_job("b1", channel="b"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["a1", "b1"])
        self.assertEqual(skipped, [])
        self.assertEqual(meta["usage"], {"a": 1, "b": 1, "c": 0})
        self.assertEqual(meta["conflicts"], [])

    def test_03_string_per_channel_cap_invalid_quota(self):
        quota = {"per_channel": {"a": "2"}, "total": 10, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [])
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_04_bool_per_channel_cap_invalid_quota(self):
        quota = {"per_channel": {"a": True}, "total": 10, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_05_negative_per_channel_cap_invalid_quota(self):
        quota = {"per_channel": {"a": -1}, "total": 10, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_06_huge_per_channel_cap_invalid_quota(self):
        quota = {"per_channel": {"a": 51}, "total": 10, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_07_total_bool_invalid_quota(self):
        quota = {"per_channel": {"a": 1}, "total": True, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_08_total_negative_invalid_quota(self):
        quota = {"per_channel": {"a": 1}, "total": -1, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_09_song_cap_bool_invalid_quota(self):
        quota = {"per_channel": {"a": 1}, "total": 10, "song_cap": True}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_10_song_cap_negative_invalid_quota(self):
        quota = {"per_channel": {"a": 1}, "total": 10, "song_cap": -1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_11_channel_list_skipped_invalid_channel(self):
        self.state["generation_jobs"] = [make_job("a1", channel=["a"])]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [{"job_id": "a1", "reason": "invalid_channel"}])

    def test_12_channel_non_string_skipped(self):
        self.state["generation_jobs"] = [make_job("a1", channel=123)]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [{"job_id": "a1", "reason": "invalid_channel"}])

    def test_13_lease_expires_string_with_owner_conflict(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a", owner="w1", expires="not-a-number")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(meta["conflicts"], [
            {"job_id": "a1", "owner": "w1", "reason": "malformed_lease"}])

    def test_14_lease_owner_empty_string_conflict(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a", owner="", expires=100)]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(meta["conflicts"], [
            {"job_id": "a1", "owner": "", "reason": "malformed_lease"}])

    def test_15_lease_owner_non_string_conflict(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a", owner=123, expires=100)]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(meta["conflicts"], [
            {"job_id": "a1", "owner": 123, "reason": "malformed_lease"}])

    def test_16_lease_owner_none_no_conflict(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a", owner=None, expires=100)]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["a1"])

    def test_17_workers_string_treated_as_single_worker(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        with patch("worker_router.acquire_lease", return_value={"id": "a1"}) as mock_acquire:
            selected, skipped, meta = select_jobs_for_night(
                self.state, self.quota,
                env={"WORKER_ROUTER_ENABLED": "true"},
                workers="nightly")
        mock_acquire.assert_called_once()
        args, kwargs = mock_acquire.call_args
        self.assertEqual(args[2], "nightly")

    def test_18_workers_empty_list_defaults_worker_default(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        with patch("worker_router.acquire_lease", return_value={"id": "a1"}) as mock_acquire:
            selected, skipped, meta = select_jobs_for_night(
                self.state, self.quota,
                env={"WORKER_ROUTER_ENABLED": "true"},
                workers=[])
        args, kwargs = mock_acquire.call_args
        self.assertEqual(args[2], "worker_default")

    def test_19_workers_invalid_entries_defaults_worker_default(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        with patch("worker_router.acquire_lease", return_value={"id": "a1"}) as mock_acquire:
            selected, skipped, meta = select_jobs_for_night(
                self.state, self.quota,
                env={"WORKER_ROUTER_ENABLED": "true"},
                workers=["", 123])
        args, kwargs = mock_acquire.call_args
        self.assertEqual(args[2], "worker_default")

    def test_20_duplicate_job_id_skipped(self):
        # Lane D joint behaviour: worker_lease fencing duplicate
        # identity par fail-closed hai, isliye pehli copy bhi select
        # nahi hogi (draft akela purane lease par pehli select karta
        # tha). Duplicate id = data kharab, manual safai lagegi;
        # quota burn nahi hoga.
        self.state["generation_jobs"] = [
            make_job("a1", channel="a"),
            make_job("a1", channel="a"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertIn({"job_id": "a1", "reason": "duplicate_job_id"}, skipped)
        self.assertIn({"job_id": "a1", "reason": "lease_failed"},
                      meta["conflicts"])
        self.assertEqual(meta["usage"]["a"], 0)

    def test_21_song_substring_not_song(self):
        self.state["generation_jobs"] = [
            make_job("s1", channel="a", kind="notsong_reel"),
            make_job("s2", channel="b", kind="song"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["s1", "s2"])

    def test_22_song_kind_list_not_song(self):
        self.state["generation_jobs"] = [
            make_job("s1", channel="a", kind=["song"]),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["s1"])

    def test_23_song_cap_blocks_second_song(self):
        self.state["generation_jobs"] = [
            make_job("s1", channel="a", kind="song"),
            make_job("s2", channel="b", kind="song_reel"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["s1"])
        self.assertIn({"job_id": "s2", "reason": "song_cap"}, skipped)

    def test_24_reel_kind_song_case_insensitive(self):
        self.state["generation_jobs"] = [
            make_job("s1", channel="a", reel_kind="SONG"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["s1"])

    def test_25_now_string_invalid_now(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now="today")
        self.assertEqual(selected, [])
        self.assertEqual(meta, {"error": "invalid_now"})

    def test_26_now_nan_invalid_now(self):
        import math
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now=float("nan"))
        self.assertEqual(meta, {"error": "invalid_now"})

    def test_27_now_inf_invalid_now(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now=float("inf"))
        self.assertEqual(meta, {"error": "invalid_now"})

    def test_28_now_bool_invalid_now(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now=True)
        self.assertEqual(meta, {"error": "invalid_now"})

    def test_29_generation_jobs_dict_invalid_state(self):
        state = {"generation_jobs": {"a": 1}}
        selected, skipped, meta = select_jobs_for_night(
            state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_state"})

    def test_30_generation_jobs_str_invalid_state(self):
        state = {"generation_jobs": "abc"}
        selected, skipped, meta = select_jobs_for_night(
            state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_state"})

    def test_31_generation_jobs_none_invalid_state(self):
        state = {"generation_jobs": None}
        selected, skipped, meta = select_jobs_for_night(
            state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_state"})

    def test_32_generation_jobs_missing_ok(self):
        state = {}
        selected, skipped, meta = select_jobs_for_night(
            state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [])
        self.assertEqual(meta["usage"], {"a": 0, "b": 0, "c": 0})

    def test_33_env_mapping_accepted(self):
        from collections import OrderedDict
        env = OrderedDict([("WORKER_ROUTER_ENABLED", "true")])
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env=env)
        self.assertEqual([j["id"] for j in selected], ["a1"])

    def test_34_env_non_mapping_disabled(self):
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env="not-a-mapping")
        self.assertEqual(meta, {"disabled": True})

    def test_35_total_zero_skips_all_total_quota(self):
        quota = {"per_channel": {"a": 1}, "total": 0, "song_cap": 1}
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [{"job_id": "a1", "reason": "total_quota"}])

    def test_36_per_channel_zero_skips_channel_quota(self):
        quota = {"per_channel": {"a": 0}, "total": 10, "song_cap": 1}
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [{"job_id": "a1", "reason": "a_quota"}])

    def test_37_whitespace_job_id_missing(self):
        self.state["generation_jobs"] = [make_job("   ", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [{"job_id": None, "reason": "missing_job_id"}])

    def test_38_job_id_whitespace_preserved(self):
        self.state["generation_jobs"] = [make_job(" a1 ", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], [" a1 "])

    def test_39_usage_only_counts_selected(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a"),
            make_job("a2", channel="a"),
            make_job("b1", channel="b"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta["usage"], {"a": 1, "b": 1, "c": 0})

    def test_40_meta_quotas_echoes_input(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertIs(meta["quotas"], self.quota)

    def test_41_acquire_lease_raises_exception_conflict(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        with patch("worker_router.acquire_lease", side_effect=RuntimeError("boom")):
            selected, skipped, meta = select_jobs_for_night(
                self.state, self.quota,
                env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(meta["conflicts"], [
            {"job_id": "a1", "reason": "boom"}])

    def test_42_acquire_lease_returns_none_conflict(self):
        self.state["generation_jobs"] = [make_job("a1", channel="a")]
        with patch("worker_router.acquire_lease", return_value=None):
            selected, skipped, meta = select_jobs_for_night(
                self.state, self.quota,
                env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(meta["conflicts"], [
            {"job_id": "a1", "reason": "lease_failed"}])

    def test_43_waiting_reported_once(self):
        self.state["generation_jobs"] = [
            make_job("w1", channel="a", status="WAITING_x"),
            make_job("w2", channel="b", status="WAITING_y"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        reasons = [entry["reason"] for entry in skipped]
        self.assertEqual(reasons.count("WAITING_x"), 1)
        self.assertEqual(reasons.count("WAITING_y"), 1)

    def test_44_waiting_malformed_entry_tolerated(self):
        self.state["generation_jobs"] = [
            "not-a-dict",
            make_job("w1", channel="a", status="WAITING_x"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(selected, [])
        self.assertEqual(skipped, [{"job_id": "w1", "reason": "WAITING_x"}])

    def test_45_live_lease_conflict(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a", owner="other", expires=1000),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now=500)
        self.assertEqual(selected, [])
        self.assertEqual(meta["conflicts"], [
            {"job_id": "a1", "owner": "other"}])

    def test_46_expired_lease_not_conflict(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a", owner="other", expires=100),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now=500)
        self.assertEqual([j["id"] for j in selected], ["a1"])
        self.assertEqual(meta["conflicts"], [])

    def test_47_every_queued_job_exactly_one_outcome(self):
        self.state["generation_jobs"] = [
            make_job("a1", channel="a"),
            make_job("a2", channel="a"),
            make_job("b1", channel="b", kind="song"),
            make_job("b2", channel="b", kind="song"),
            make_job("c1", channel="c", owner="other", expires=1000),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota,
            env={"WORKER_ROUTER_ENABLED": "true"}, now=500)
        outcomes = [j["id"] for j in selected]
        outcomes += [entry["job_id"] for entry in skipped]
        outcomes += [entry["job_id"] for entry in meta["conflicts"]]
        self.assertEqual(sorted(outcomes), ["a1", "a2", "b1", "b2", "c1"])
        self.assertEqual(len(outcomes), 5)

    def test_48_invalid_state_not_dict(self):
        selected, skipped, meta = select_jobs_for_night(
            "not-a-dict", self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_state"})

    def test_49_invalid_quota_not_dict(self):
        selected, skipped, meta = select_jobs_for_night(
            self.state, "bad", env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})

    def test_50_quota_per_channel_non_string_key_invalid(self):
        quota = {"per_channel": {1: 1}, "total": 10, "song_cap": 1}
        selected, skipped, meta = select_jobs_for_night(
            self.state, quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual(meta, {"error": "invalid_quota"})


if __name__ == "__main__":
    unittest.main()

# Mercury draft — worker_router hardening (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya. Posting taale band.

## Gap (probe se sabit, asal code)
`pipeline/worker_router.py` flag ON par kharab data par crash karta tha, aur caller
`generation_jobs` har exception par us raat ZERO job select karta hai — ek kharab
job/quota = poori raat barbaad:
- per_channel cap string "2" -> TypeError crash; bool cap True=1 accept; negative/huge unvalidated; total=True=1.
- job channel list -> TypeError unhashable crash.
- lease_owner ke saath lease_expires_at string -> TypeError crash.
- workers="nightly" (string) -> lease owner "n" (pehla akshar).
- Duplicate job id dono select, quota double-burn, ek hi lease do baar.
- Song substring: kind "notsong_reel" song gin kar asal song ko song_cap se rokta tha; kind list bhi stringify hokar song.
- generation_jobs dict/str -> chup-chaap keys/chars iterate.
- now string/NaN par lease_failed conflict (sach chhupa), env sirf dict.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (10,400 token): code zyadatar sahi, par CRITICAL regression — now=None par
  invalid_now. Asal caller now bhejta hi nahi, isliye flag ON = har raat zero select.
  Apne 50 test mein 17 FAIL + 10 ERROR, jad yahi ek bug.
- Corrected round (47,030 token): REJECT scope-regression — signature invent
  `select_jobs_for_night(generation_jobs, workers, env, now=None)`, state/quota gayab.
- Final Muse splice: round-1 code + 4 fix (now=None default 0.0; song sab field
  case-insensitive caller jaisa; whitespace worker invalid; whitespace channel
  invalid_channel).

## Design
- Strict quota: per_channel string key, int-not-bool 0..50; total 0..150; song_cap 0..50; warna invalid_quota.
- generation_jobs non-list -> invalid_state; missing key = khaali OK.
- now None=0.0; non-None str/bool/NaN/inf/list -> invalid_now (lease timing ajnabee = unsafe).
- Duplicate id -> duplicate_job_id skip; har queued job exactly ek jagah selected/skipped/conflicts.
- Malformed lease (owner khaali/non-string, expiry ajnabee) -> conflict, lease chori nahi.
- Workers: bare string = ek worker; list/tuple mein pehla valid non-empty; warna worker_default.
- Song exact token: generation_kind/kind in song/song_reel/song_video/gaana_video ya reel_kind/type=song, case-insensitive, string only.
- env koi bhi Mapping; WAITING_* ek hi baar report; acquire_lease koi bhi exception -> conflict.

## Test (offline asal run, /tmp copy + asal worker_lease)
- Mercury ke 50 test splice ke baad 50/50 PASS.
- Muse probe 7/7 PASS network-zero (now=None caller shape, SONG_REEL, ws worker/channel, str cap, dup, workers string).
- Phase6 overlay 8/8 PASS (spliced router ke saath asal test file).

## Apply-ready
Haan draft ke roop mein: worker_router.py poora badlo, test file
pipeline/tests/test_worker_router_hardening.py jodo, poori suite chalao.
Behaviour badlav owner ko batana hai: kharab quota ab invalid_quota dekar zero select
karega (pehle crash par bhi zero hi hota tha, ab wajah saaf hai); duplicate id dusri
copy ab skip hogi. Flag abhi band hai, live raat NOT VERIFIED.

## Spliced worker_router.py
```python
# ---------------------------- worker_router.py ----------------------------
"""
Worker router: selects queued jobs under nightly quotas.

Feature flag: WORKER_ROUTER_ENABLED defaults OFF and is on only for the
exact string `"true"` (case-sensitive). The quota dictionary is provided by
the caller from `channel_manifest.nightly_quota(env)`; this module does not
re-implement or invent quota defaults.
"""

import math
import os
from typing import Any, Dict, List, Mapping, Optional, Tuple

FLAG_NAME = "WORKER_ROUTER_ENABLED"

# Import worker_lease with fallback for pipeline-style bare imports.
try:
    from worker_lease import acquire_lease
except ImportError:  # pragma: no cover - depends on repo layout
    from pipeline import worker_lease  # type: ignore
    acquire_lease = worker_lease.acquire_lease


def _is_int_not_bool(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _quota_is_valid(quota: Any) -> bool:
    """Fail closed if quota is missing, not a dict, or malformed."""
    if not isinstance(quota, dict):
        return False
    per_channel = quota.get("per_channel")
    if not isinstance(per_channel, dict):
        return False
    for key, value in per_channel.items():
        if not isinstance(key, str):
            return False
        if not _is_int_not_bool(value) or not (0 <= value <= 50):
            return False
    total = quota.get("total")
    if not _is_int_not_bool(total) or not (0 <= total <= 150):
        return False
    song_cap = quota.get("song_cap")
    if not _is_int_not_bool(song_cap) or not (0 <= song_cap <= 50):
        return False
    return True


def _valid_now(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(value)
    return False


def _is_song_job(job: Dict[str, Any]) -> bool:
    generation_kind = job.get("generation_kind")
    kind = job.get("kind")
    if isinstance(generation_kind, str) and generation_kind.lower() in {
        "song", "song_reel", "song_video", "gaana_video"
    }:
        return True
    if isinstance(kind, str) and kind.lower() in {
        "song", "song_reel", "song_video", "gaana_video"
    }:
        return True
    reel_kind = job.get("reel_kind")
    job_type = job.get("type")
    if isinstance(reel_kind, str) and reel_kind.lower() == "song":
        return True
    if isinstance(job_type, str) and job_type.lower() == "song":
        return True
    return False


def select_jobs_for_night(
    state: Dict[str, Any],
    quota: Dict[str, Any],
    env: Optional[Mapping[str, str]] = None,
    workers: Optional[List[str]] = None,
    now: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """
    Deterministically select queued jobs for tonight.

    Parameters
    ----------
    state : dict
        Dictionary containing the `generation_jobs` list.
    quota : dict
        The nightly quota dict produced by `channel_manifest.nightly_quota`.
        Expected keys: per_channel (dict), total (int), song_cap (int).
    env : dict, optional
        Environment variables. If None, uses os.environ.
    workers : list of str, optional
        Candidate worker names. Defaults to ['worker_default'].
    now : float, optional
        Current timestamp for lease checks. Defaults to 0.

    Returns
    -------
    (selected_jobs, skipped_report, meta)
        selected_jobs : list of job dicts that received leases
        skipped_report : list of {job_id, reason} for skipped jobs
        meta : dict with quota usage and conflict details
    """
    if env is None:
        current_env = dict(os.environ)
    elif isinstance(env, Mapping):
        current_env = env
    else:
        current_env = {}
    if current_env.get(FLAG_NAME, "false") != "true":
        return [], [], {"disabled": True}

    if not isinstance(state, dict):
        return [], [], {"error": "invalid_state"}
    generation_jobs = state.get("generation_jobs", [])
    if not isinstance(generation_jobs, list):
        return [], [], {"error": "invalid_state"}
    if not _quota_is_valid(quota):
        return [], [], {"error": "invalid_quota"}
    if now is not None and not _valid_now(now):
        return [], [], {"error": "invalid_now"}

    per_channel = quota["per_channel"]
    total_cap = quota["total"]
    song_cap = quota["song_cap"]

    if workers is None:
        candidate_workers = ["worker_default"]
    elif isinstance(workers, (list, tuple)):
        candidate_workers = [w for w in workers if isinstance(w, str) and w.strip() != ""]
        if not candidate_workers:
            candidate_workers = ["worker_default"]
    else:
        candidate_workers = [workers] if isinstance(workers, str) and workers.strip() != "" else ["worker_default"]
    worker = candidate_workers[0]

    current_time = now if now is not None else 0.0

    selected: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    usage: Dict[str, int] = {channel: 0 for channel in per_channel}
    song_used = 0
    seen_job_ids = set()

    # Normalise and sort queued jobs.
    queued: List[Dict[str, Any]] = []
    for job in generation_jobs:
        if not isinstance(job, dict):
            continue
        _st = job.get("generation_status") or job.get("status")
        if _st == "queued":
            _jid = job.get("id") or job.get("job_id")
            if not isinstance(_jid, str) or _jid.strip() == "":
                skipped.append({"job_id": None, "reason": "missing_job_id"})
                continue
            queued.append(job)
    queued.sort(key=lambda job: job.get("id") or job.get("job_id") or "")

    for job in queued:
        job_id = job.get("id") or job.get("job_id")
        channel = job.get("channel")

        if job_id in seen_job_ids:
            skipped.append({"job_id": job_id, "reason": "duplicate_job_id"})
            continue
        seen_job_ids.add(job_id)

        if not isinstance(channel, str) or channel.strip() == "":
            skipped.append({"job_id": job_id, "reason": "invalid_channel"})
            continue

        # Skip jobs with a live lease (another worker owns them).
        owner = job.get("lease_owner")
        expires = job.get("lease_expires_at", 0)
        if owner is not None:
            if not isinstance(owner, str) or owner == "":
                conflicts.append({"job_id": job_id, "owner": owner, "reason": "malformed_lease"})
                continue
            if not _valid_now(expires):
                conflicts.append({"job_id": job_id, "owner": owner, "reason": "malformed_lease"})
                continue
            if expires > current_time:
                conflicts.append({"job_id": job_id, "owner": owner})
                continue

        # Song cap (exact token match).
        is_song = _is_song_job(job)
        if is_song and song_used >= song_cap:
            skipped.append({"job_id": job_id, "reason": "song_cap"})
            continue

        # Per-channel cap.
        channel_cap = per_channel.get(channel, 0)
        if usage.get(channel, 0) >= channel_cap:
            skipped.append({"job_id": job_id, "reason": f"{channel}_quota"})
            continue

        # Total cap.
        if len(selected) >= total_cap:
            skipped.append({"job_id": job_id, "reason": "total_quota"})
            continue

        # Try to acquire lease on behalf of the first candidate worker.
        try:
            _leased = acquire_lease(state, job_id, worker, now=current_time)
        except Exception as exc:
            conflicts.append({"job_id": job_id, "reason": str(exc)})
            continue
        if _leased is None:  # lease fail = select nahi (fail-closed)
            conflicts.append({"job_id": job_id, "reason": "lease_failed"})
            continue

        selected.append(job)
        usage[channel] = usage.get(channel, 0) + 1
        if is_song:
            song_used += 1

    # WAITING_* jobs are reported as skipped, though they are not dropped.
    reported_skipped = set()
    for entry in skipped:
        jid = entry.get("job_id")
        if jid is not None:
            reported_skipped.add(jid)
    for job in generation_jobs:
        if not isinstance(job, dict):
            continue
        _st = job.get("generation_status") or job.get("status")
        if isinstance(_st, str) and _st.startswith("WAITING_"):
            jid = job.get("id") or job.get("job_id")
            if jid is None or jid in reported_skipped:
                continue
            skipped.append({"job_id": jid, "reason": _st})
            reported_skipped.add(jid)

    meta = {
        "quotas": quota,
        "usage": usage,
        "conflicts": conflicts,
    }
    return selected, skipped, meta
```

## Test file (50 test)
```python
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
        self.state["generation_jobs"] = [
            make_job("a1", channel="a"),
            make_job("a1", channel="a"),
        ]
        selected, skipped, meta = select_jobs_for_night(
            self.state, self.quota, env={"WORKER_ROUTER_ENABLED": "true"})
        self.assertEqual([j["id"] for j in selected], ["a1"])
        self.assertIn({"job_id": "a1", "reason": "duplicate_job_id"}, skipped)
        self.assertEqual(meta["usage"]["a"], 1)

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
```

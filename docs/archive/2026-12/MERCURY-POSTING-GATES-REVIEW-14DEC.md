## 1. Proven bugs

### B1 — Asset-registry duplicate check ignores channel when `job_id` is the same
- **File/function:** `pipeline/asset_registry.py`, `check()` and `register()`
- **Severity:** High (violates the “exact asset repeat across job/channel blocked” invariant)
- **What is wrong:**
  `check()` only blocks when:
  ```python
  e.get("sha") == sha and e.get("job_id") != job_id
  ```
  It does not compare `channel`. Therefore the same exact SHA can be re-registered with the same `job_id` on a different channel, and `register()` will not block it. It will instead return the already-existing entry, making the second channel silently use the first channel’s registration.

- **Minimal fix:**
  ```python
  def check(state, sha, job_id="", channel=None):
      ...
      for e in reg:
          if isinstance(e, dict) and e.get("sha") == sha:
              if e.get("job_id") != job_id or (
                      channel is not None and e.get("channel") != channel):
                  return {"ok": False, "status": "blocked",
                          "wajah": "exact asset repeat ..."}
      return {"ok": True}
  ```
  and in `register()`:
  ```python
  r = check(state, sha, job_id, channel)
  ```

- **Exact test:**
  ```python
  import asset_registry
  sha = "sha256-" + "ab" * 32
  st = {"assetRegistry": [{"sha": sha, "job_id": "j1",
                            "channel": "snap"}]}
  res = asset_registry.register(st, sha, "ramtech", "j1")
  assert res["ok"] is False
  assert res["status"] == "blocked"
  ```

---

### B2 — Naïve datetime handling is inconsistent between `ist_today()` and `ist_now()`
- **File/function:** `pipeline/channel_manifest.py`, `ist_today()` / `ist_now()`
- **Severity:** Medium (causes schedule due/block decisions to diverge from posting-gate date)
- **What is wrong:**
  - `ist_today()` treats a naïve datetime as **UTC**:
    ```python
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    ```
  - `ist_now()` treats a naïve datetime as **IST**:
    ```python
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    ```
  If a caller passes the same naïve UTC datetime to both functions, `posting_allowed()` and `schedule_due()` can compute different dates/times.

- **Minimal fix:** make both functions treat naïve datetimes as UTC:
  ```python
  def ist_now(now=None):
      ...
      if isinstance(now, datetime.datetime):
          if now.tzinfo is None:
              now = now.replace(tzinfo=datetime.timezone.utc)
          return now.astimezone(IST)
  ```

- **Exact test:**
  ```python
  import datetime
  import channel_manifest as cm
  now = datetime.datetime(2026, 12, 16, 23, 30)  # naïve UTC
  assert cm.ist_today(now) == datetime.date(2026, 12, 17)
  # Schedule for 2026-12-17 00:00 IST must already be due at this instant
  post = {"scheduleDate": "2026-12-17", "scheduleTime": "00:00"}
  assert cm.schedule_due(post, now=now)["due"] is True
  ```

---

### B3 — Novelty gate filters by channel, so cross-channel duplicate content is not blocked
- **File/function:** `pipeline/novelty_registry.py`, `gate()`
- **Severity:** Medium (if novelty is meant to be global across all channels)
- **What is wrong:**
  ```python
  led = [e for e in state["noveltyLedger"] if e.get("channel") == channel][-COOLDOWN:]
  ```
  The same script/visual/audio/hook can be repeat after an hour on a different channel, bypassing the 60-entry cooldown. The module header says “shared last-60 novelty registry”, and the requirement is that the novelty ledger blocks duplicates. If the intended semantics are global, this is a bug.

- **Minimal fix:** remove the per-channel filter:
  ```python
  led = state["noveltyLedger"][-COOLDOWN:]
  ```

- **Exact test:**
  ```python
  import novelty_registry as nr
  st = {"noveltyLedger": []}
  assert nr.record(st, "snap", job_id="j1", script="same topic")["ok"]
  r = nr.gate(st, "ramtech", script="same topic")
  assert r["ok"] is False
  ```

---

## 2. Speculated risks

- **`_yt_send_bytes()` retry counter is not reset after a `308` status query.**
  After a normal send returns `308`, `tries` is reset to `0`. But after a failed send followed by a query returning `308`, the code updates `offset` without resetting `tries`. Under repeated transient failures this can cause a premature “too many retries” error. This is not proven to trigger in normal operation, but it is risky.

- **`ig_post_reel_resumable()` reads the entire video into memory and performs a single non-resumable JSON.**
  For a large `.mp4` this can exhaust memory or hit gateway timeouts. The function is named “resumable” but only uses Meta’s container endpoint; actual byte transfer is one `POST`. This should be stress-tested before production.

- **`posting_allowed()` trusts `state["postingFinalOk"]` without proof that the state object is server-side.**
  If this state is attacker-controlled, the gate is trivially bypassable. This is an application-level assumption, not verifiable from the code alone.

---

## 3. Missing tests

- **Asset registry same-job different-channel duplicate**
  ```python
  sha = "sha256-" + "cd" * 32
  st = {"assetRegistry": [{"sha": sha, "job_id": "j1",
                            "channel": "snap"}]}
  assert asset_registry.check(st, sha, "j1", "ramtech")["ok"] is False
  ```

- **Approval SHA mismatch after changing any approved field**
  ```python
  post = {"title": "A", "channel": "snap", "platform": "youtube",
          "destinations": ["youtube"], "scheduleDate": "2026-12-18",
          "scheduleTime": "10:00", "asset_sha256": "ab" * 32}
  fp = channel_manifest.approval_sha(post)
  assert channel_manifest.approval_valid({**post, "approval_fingerprint": fp})["ok"]
  post["title"] = "B"
  assert not channel_manifest.approval_valid({**post, "approval_fingerprint": fp})["ok"]
  ```

- **`schedule_due` malformed/edge inputs**
  ```python
  assert cm.schedule_due({"scheduleDate": "2026-2-30", "scheduleTime": "10:00"})["blocked"]
  assert cm.schedule_due({"scheduleDate": "2026-12-17", "scheduleTime": "24:00"})["blocked"]
  assert cm.schedule_due({"scheduleDate": "2026-12-17", "scheduleTime": "00:00"},
                         now=datetime.datetime(2026, 12, 17, 0, 0, tzinfo=cm.IST))["due"]
  ```

- **Posting gate with final OK but invalid env date**
  ```python
  assert not cm.posting_allowed(today=datetime.date(2026, 12, 18),
                                env={"POSTING_ENABLED": "true",
                                     "POSTING_NOT_BEFORE": "garbage"},
                                state={"postingFinalOk": True})[0]
  ```

- **Pending-channel direct entry must never reach token/network**
  ```python
  r = posting.yt_upload("editing", "t", "d", [], today=D,
                        state={"postingFinalOk": True},
                        opener=lambda *a, **k: (_ for _ in ()).throw(
                            AssertionError("network")))
  assert r["status"] == "blocked"
  ```

---

## 4. Verdict per area

- **Posting lock:** PASS — hard date floor (`2026-12-17`) is enforced both for `POSTING_ENABLED` and `state.postingFinalOk`; malformed/empty `POSTING_NOT_BEFORE` fail closed.
- **Schedule IST:** CONDITIONAL PASS — aware datetimes are handled correctly; naïve datetime misclassification is a proven risk and should be fixed.
- **Novelty:** PARTIAL — per-channel exact-signature duplicates are blocked; cross-channel duplicates are not. If global novelty is required, the gate fails.
- **Waiting resume:** NOT FULLY REVIEWABLE — `supabase_sync`, `generation_jobs`, and `ramtech_p0` were not provided. The visible `quota_route()` is fail-closed and never selects a paid fallback.
- **Asset registry:** FAIL — the same-job/different-channel duplicate bypass violates the stated exact-asset invariant. Remote insert logic itself appears to follow the intent of `resolution=ignore-duplicates`, but this local check must be fixed first.
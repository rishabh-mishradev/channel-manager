# Mercury review — kaggle_api/guardrails/telegram_alert/asset_registry/channel_manifest (15 Dec 01:20 IST, 48,799 token kul — pehli koshish length par khaali 27,022 + dusri 21,777)

## Muse verification (code mein jaancha)
- VERIFIED (naya): asset_registry.check() sirf job_id alag ho tab duplicate SHA rokta hai — same job_id + dusra channel ok=True deta hai, jabki docstring "dusre job/channel par blocked" kehta hai aur insert_remote DB mein same-job/dusra-channel block karta hai. register() dusri entry nahi banata (purani entry lautata hai), isliye risk check() par bharosa karne wale caller ka hai — local ok, remote blocked, divergence.
- VERIFIED (naya, latent): channel_manifest ist_today naive datetime ko UTC maanta hai, ist_now naive ko IST — ek hi input par alag tareekh sambhav. Production mein posting_allowed ko today aam taur par date milta hai, isliye abhi bypass sabit nahi; naive IST datetime aaye toh 16 Dec shaam ko 17 Dec dikh sakta hai.
- PEHLE SE GYAT (dohraaya): nightly_quota malformed env int par ValueError crash; guardrails PublishLedger corrupt JSON par crash (atomic _save hai); kaggle extract_audio manifest take se naam milaye bina pehla WAV uthata hai.
- Posting/upload bypass nahi mila; shell/secret-leak nahi. run_song_job ke andar gate nahi hai par caller nightly hai — gate caller par hai, is batch se bypass sabit nahi.

---
**Verified from code**

- **asset_registry.py:49–62** — Medium — `check()` blocks duplicate SHA only when `job_id` differs; same `job_id` + different channel passes. Docstring/design says different job *or* channel must block. Trigger: pipeline reuses identical media bytes for two channels under the same job ID. Impact: forbidden cross-channel asset reuse locally succeeds; remote `insert_remote` then rejects it, causing state-vs-DB divergence.
- **asset_registry.py:172–179 vs 75–77** — Low/Medium — Local `register` allows same-sha/same-job/different-channel; `insert_remote` blocks it. Impact: `sync_state_remote` (line 195–201) records errors for entries that were locally "ok"; inconsistent enforcement creates false alarm logs and a registry that says one thing, Supabase another.
- **channel_manifest.py:37–54** — Medium/High — `ist_today` assumes naive datetimes are **UTC** (line 43–44); `ist_now` assumes they are **IST** (line 50–51). Same kind of input yields different dates. Trigger: caller passes naive IST local time `2026-12-16 20:00`; `ist_today` converts to `2026-12-17`, so `posting_allowed` (line 141–144) returns allowed a day before the floor. Impact: early posting before 17 Dec floor if any production caller supplies naive IST clock values.
- **channel_manifest.py:250–255** — Medium — `nightly_quota` does `int(env.get(... or default))` with no validation. Trigger: `SNAP_JOBS_PER_NIGHT=abc` or `GENERATION_JOBS_LIMIT=` non-numeric. Impact: crash (ValueError) during nightly quota computation; no fail-closed fallback.
- **guardrails.py:37–39** — Medium — `PublishLedger.__init__` runs `json.load` with no try/except or schema check. Trigger: corrupted/hand-edited ledger JSON, partial write (despite atomic `_save`), or a schema change. Impact: module exceptions on init; publishes/audit unavailable until manual repair.
- **kaggle_api.py:122–124** — Medium — `extract_audio` picks `next(iter(wavs.items()))`, i.e., first WAV arbitrary order. Trigger: inner zip contains multiple `.wav` files while manifest has several `audio-ready` takes. Impact: wrong audio take published under the chosen manifest entry.
- **kaggle_api.py:102–108** — Low/Medium — `z.read(n)` loads every entry (including nested zip) fully in memory. Trigger: crafted/large Kaggle output. Impact: memory exhaustion / OOM crash; less hardening than streaming reads.

**Speculation (caller-dependent, not provable from these files only)**

- **kaggle_api.py:132–161** — `run_song_job` executes an external push/upload (Kaggle kernel with GPU+internet) with no posting-gate, cap, or kill-switch check inside the function. If any production orchestrator invokes it while `POSTING_ENABLED=false` or before floor, it is an unintended upload/side-effect. Cannot be verified here because callers are not in the provided code.
- **kaggle_api.py:68–82** — No idempotency: every invocation re-pushes the kernel. A scheduler retry or double-dispatch creates a second concurrent Kaggle run → duplicate GPU/quota burn. Guarding must exist in caller.
- **kaggle_api.py:91–94** — `user_name` interpolated raw into query string. Trigger: username containing `&`/`?`/other reserved chars. Impact: malformed/injected query, possibly wrong user's output.
- **guardrails.py:43–50** — Fixed temp filename `.ledger.json.tmp`; two concurrent writers clobber each other. Only matters if production uses multiple processes/workers on same ledger path.
- **telegram_alert.py:62–81** — Single retry on 429, then generic failure message. Harmless but weak: no backoff/circuit, no retries report details.

**Negatives checked (no issue found)**: no shell/subprocess execution anywhere; no token/secret in logged URLs or error strings in provided code paths; `_save` atomic via `os.replace`; `schedule_due`/`destinations`/`approval_valid`/`posting_allowed` fail closed on malformed inputs; all remote calls catch HTTP errors and return clean status dicts.

**Wiring (from provided code only)**

- **kaggle_api.run_song_job** — no production caller visible in these files; expected nightly/queue worker usage; `opener` injection suggests tests exist.
- **guardrails.PublishLedger / kill_switch_on** — no caller visible in provided files; expected publish-command consumer.
- **telegram_alert.send_alert** — no caller visible; CLI `__main__` (line 84–87) exists for manual/test.
- **asset_registry** — comment at line 186 says "Nightly yahi bulata hai" → nightly consumer implied but not in provided code; `insert_remote`/`sync_state_remote` have test-friendly `opener` params.
- **channel_manifest** — no caller visible; exported helper functions suggest central runner imports (unknown file).

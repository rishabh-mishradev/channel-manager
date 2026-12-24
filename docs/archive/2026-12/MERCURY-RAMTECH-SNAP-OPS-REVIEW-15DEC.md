# Mercury review — ramtech_p0/snap_engine/checklist_ops/dry_run/nightly_pack/storage_archive/whisper_captions/edge_tts_tunnel (15 Dec 01:05 IST, 33,760 token)

## Muse verification (code mein jaancha)
- VERIFIED: ramtech_p0.py:58 privacy gate self-reported `privacy_masked` flag par bharosa karta hai — flag true ho toh title mein asal phone number hote hue bhi gate ok (test_ramtech_p0.py:16 yahi assert karta hai). Abhi koi production caller flag set nahi karta (grep: sirf gate + test), isliye risk latent hai, posting-gate alag hai.
- VERIFIED: checklist_ops.analytics_checkpoints None/galat ISO string par crash karega (fromisoformat/tzinfo bina try), par abhi sirf test caller hai — production mein unwired.
- GALAT/RESOLVED: next_hook None nahi lautata — galat channel par ValueError, warna hamesha dict (hook_rotation.py:73-98).
- VERIFIED: snap_engine mein GENERATION_JOBS_LIMIT set + per-channel env na ho toh har channel ko poora total milta hai (3x tak) — comment mein test/manual likha hai par production rok nahi.
- VERIFIED: storage_archive manifest corrupt ho toh old=[] karke purani entries overwrite ho jati hain.
- AADHA: nightly_pack.build_pack mein nightly_reply_drafts() bina try/except hai; andar fetch error status mein aata hai par ai_draft_reply ka exception poora pack gira sakta hai.

---

# Code Review — Cumulative Findings

---

## FILE: pipeline/ramtech_p0.py

### [HIGH] द 58 — Privacy mask gate bypass by self-reported flag
```python
58: if not scan["ok"] and not item.get("privacy_masked"):
```
The gate trusts the caller’s `privacy_masked` boolean. Any pipeline step can set `privacy_masked=true` **without actually masking** and the item will pass G even when the generated blob contains a live phone/email/UPI/GSTIN. This is a pure authorization bypass on a privacy control — the flag should be derived from verified masked output (e.g., compare `mask_text(blob) != blob`) or set only by the masking function itself.

### [MEDIUM] lines 96–103 — `ledger_record` duplicates entries when `job_id` is empty
```python
 99: if not any(e.get("job_id") == job_id and job_id for e in led
100:            if isinstance(e, dict)):
```
When `job_id=""` (default), `job_id` is falsy so the condition never matches; every call appends a new ledger line. The same topic/hook sig can occupy multiple slots in the last-60 window, causing later `ledger_check` calls to report a false *repeat* and block legitimate content. The dedup logic should key on content signatures, not only on job_id.

### [MEDIUM] lines 72–83 — `_ledger` mutates state from a read-only check
```python
79: for e in state.pop("ramtechLedger", []) or []:
```
`ledger_check` (read path) calls `_ledger`, which performs `state.pop("ramtechLedger")` — a destructive mutation — and appends into `state["noveltyLedger"]`. Calling `ledger_check` twice has different side effects the second time. If this state is the source of truth for persistence/UI diffs, these implicit mutations can cause unexpected renders or stale reads.

### [LOW] lines 105–131 — `weekly_seed` can duplicate same topic across weeks
```python
117: if jid in have:
118:     continue
```
Uniqueness is by id only (`ramtech-YYYYwWW-i-slug`). The same topic (e.g., “Cafe QR ordering demo”) from last week will get a different id and be re-seeded, while `ledger_check` only looks at the ledger (which may have been trimmed). This can yield two HOLD idea posts for the identical topic. Consider dedup by topic within the posts list.

### [LOW] lines 32–36 — `strip_72_claim` leaves “jaldi mein” when not followed by “site live”/“live”
```python
35: return t.replace("jaldi mein site live", "site live, demo dekho") \
36:         .replace("jaldi mein live", "live demo dekho")
```
If the input was “72 ghante mein ready hoga”, the substitution yields “jaldi mein ready hoga” — the “jaldi mein” phrase remains. Minor copy-quality issue only.

### [LOW] line 65 — `visual_source` matching is strict
```python
65: in ("real", "screenshot", "screen_record", "live_demo")
```
Any underscore variant (e.g., `screen_record`, `live_demo`, `real_photo`) fails the `in` check, so the item is held even though it is a real source. Consider normalizing separators.

---

## FILE: pipeline/snap_engine.py

### [LOW] line 92 — comment/value mismatch for nightly ceil
```python
92: per_night = -(-WEEKLY_REELS // 7)  # ceil = 3
```
For `WEEKLY_REELS=8`, the line evaluates to `2`, not `3`. Not a functional bug, but the comment misleads maintainers.

### [MEDIUM] lines 120–127 — per-channel quota inflated to global limit
```python
123: for ch, name in (("snap", "SNAP_JOBS_PER_NIGHT"),
126:     if not env.get(name):
127:         per_channel[ch] = total
```
When `GENERATION_JOBS_LIMIT` is set but individual channel limits are not, each channel inherits the full `total`. Net effect: up to 3×total jobs can be scheduled. The comment says this is for “test/manual” — but nothing prevents a production run from carrying only `GENERATION_JOBS_LIMIT`, effectively defeating the global cap.

### [LOW] lines 53–64 — `kind="bakchodi"/"comedy"` inherits random visual mode
```python
57: forced = MODE_FOR_KIND.get(kind)
58: if forced:
```
For comedy kinds, `forced=None`, so `visual_mode` can land on `real_photo` (or `song_video`). If comedy should be 2D-only, this is an unintended mode selection. Flagged as potential business-logic bug, not crash.

---

## FILE: pipeline/checklist_ops.py

### [HIGH] lines 103–106 — `analytics_checkpoints` uncaught on malformed input
```python
103: if isinstance(posted_at, str):
104:     posted_at = datetime.datetime.fromisoformat(posted_at)
105: if posted_at.tzinfo is None:
106:     posted_at = posted_at.replace(tzinfo=IST)
```
- `posted_at=None` → `AttributeError` at line 105.
- Invalid ISO string → `ValueError` from `fromisoformat`.
- `now` naive vs `posted_at` aware → `TypeError` in line 107.

This function is reachable from reporting paths; a bad analytics row will crash the whole report/ops pipeline.

### [HIGH] line 35 — `next_hook` can return None (unverified)
```python
35: hook = hook or next_hook(channel, topic, history=history)
```
If `next_hook(...)` returns `None` (e.g., exhausted history, unknown channel), then line 47 `hook["hook_line"]` raises `TypeError: 'NoneType' object is not subscriptable`. I could not verify `next_hook`’s contract because `hook_rotation.py` is outside this batch — flagged unverified.

### [LOW] lines 14–23 — top-level imports make the module all-or-nothing
```python
14: from dry_run import run_dry_run
15: from growth_pack import instagram_pack, youtube_pack
...
```
Any one of the 8 imported modules failing (missing dependency, syntax error) kills the whole ops pipeline, including unrelated bits like `supabase_keepalive`. The docstring markets this file as a combined runner — the failure domain is very wide.

### [LOW] line 100 — `analytics_checkpoints` appears unwired internally
It is defined but never called within this module. Likely consumed externally, but if that consumer is a dead path, the T+6h/24h/72h/7d checkpoints never run — verify wiring.

---

## FILE: pipeline/dry_run.py

### [LOW] line 86 — `yt_private_payload` injected with empty description/tags when yp missing
```python
87: (yp or {}).get("description", "")
```
If `youtube_pack` is absent, the dry-run still emits a private payload with empty title/description/tags. Acceptable for a dry check, but the payload may pass validation despite missing actual YouTube metadata.

---

## FILE: pipeline/nightly_pack.py

### [MEDIUM] lines 41–54 — repo-file prompt history silently overwritten
```python
51: json.dump({"hashes": ...}, open(path, "w"))
```
- The file is opened without a context manager (fd leak).
- On corrupt JSON, `_history_hashes` returns `[]` and a later `_save_history` overwrites any existing hash list with only the new run — losing dedupe state. In a CI environment where this file is not committed back, the fallback is inherently lossy; the code does acknowledge this in `historyNote`, but the corrupt-file path is not graceful.

### [MEDIUM] line 113 — `nightly_reply_drafts()` uncaught
```python
113: reply_drafts, reply_status = nightly_reply_drafts()
```
If this API fails (network, auth), the whole pack build crashes with an unhandled exception. Compare to `posting` status which is wrapped in try/except (lines 116–120) — reply-draft fetching is not.

### [LOW] lines 85–89 — `from_state` asymmetry loses one source
```python
85: from_state = history is not None or hook_history is not None
```
If only one of `history`/`hook_history` is provided, `from_state=True`, the other falls back to local file, and `_save_history` is skipped — the recovered history is never persisted back. Dedupe can silently regress.

---

## FILE: pipeline/storage_archive.py

### [MEDIUM] lines 183–193 — manifest corruption → data loss of all prior entries
```python
187: if not isinstance(old, list):
188:     old = []
...
192: json.dump(old, f, ensure_ascii=False, indent=2)
```
If the manifest file is truncated/corrupt (e.g., previous crash mid-write), `old` resets to `[]` and the file is overwritten with only the new entry — earlier archive entries are lost. Better: write a new file (`.next`), or merge into a backup, or at least preserve the corrupt blob in a `.bak`.

### [MEDIUM] lines 117–118 — full file read into memory
```python
117: with open(send_path, "rb") as f:
118:     data = f.read()
```
For the 50 MB near-limit case this is heavy (plus multipart copies). On constrained CI runners this can OOM. Streaming the multipart body (chunked) avoids the spike.

### [LOW] lines 73/160 — `mkstemp` and `getsize` assume path exists
`os.path.getsize(path)` (line 161) and `tempfile.mkstemp` (line 73) are called without guarding for missing/corrupt input paths. If `archive_file` is called with a bad path, `FileNotFoundError` propagates — nightly crash.

---

## FILE: pipeline/whisper_captions.py

### [MEDIUM] line 104 → 119 — `opener` returning None → AttributeError outside try
```python
104: d = opener(GROQ_URL, body, headers)
119: words = _clean_words(d.get("words"))
```
If `opener` (test stub or fetch wrapper) returns `None` or a non-dict, line 119 raises `AttributeError` in the caller — outside the function’s own try/except. In production the urllib path always returns a dict, so only test-path risk.

### [LOW] line 96 — remote filename taken from `send_path` basename
```python
96: fname = os.path.basename(send_path).replace('"', "")
```
When a temp copy was made, the filename becomes random (`whisper-*.mp3`). Not harmful, but downstream consumers lose the original file name.

---

## FILE: pipeline/edge_tts_tunnel.py

### [LOW] line 64 — `synth()` has no error handling on write
```python
64: open(out,'wb').write(audio)
```
If `out`’s directory does not exist, or is unwritable, `PermissionError`/`FileNotFoundError` propagates uncaught. Any nightly step calling `synth` with a bad output path dies without a contextual error.

### [LOW] lines 22–31 — `tunnel()` does not validate proxy URL scheme/port
```python
22: p = urlparse(proxy_url())
23: s = socket.create_connection((p.hostname, p.port), timeout=20)
```
If `https_proxy` holds e.g. `ftp://host` (no port) or is garbage, `p.port=None` raises `TypeError`; `p.hostname=None` also fails. Env is trusted, but a typo in CI secrets should yield a clear error, not an obscure socket exception.

---

## Unverified section (not proven from reviewed code)
- **`next_hook` return contract** — if it may return `None` (checklist_ops.py:35), the `hook["hook_line"]` access will crash. Needs `hook_rotation.py` inspection.
- **`channel_manifest.approval_sha` / `approval_valid` behavior** — ramtech_p0.py:133–140 delegates to an external module. If the module is missing or the signature scheme changed, nightly approval checks could silently pass or fail. Needs review of `channel_manifest`.
- **`PublishLedger.can_publish` semantics** — guardrail path (checklist_ops.py:45) may rely on a file that never gets created; cannot verify its failure mode from this batch.
- **`nightly_quota` shape** — snap_engine.py:111 expects a dict with `"per_channel"`; if the function returns a different shape, the `except Exception` silently swallows it and defaults apply. Fine, but invisible.
- **`GROQ_API_KEY` exposure in Groq multipart** — the key is only in the `Authorization` header; exception strings redact it (whisper_captions.py:101–112). Not a finding, just confirmed.
- **`weekly_seed` ledger interaction** — seed posts set `"ledger_ok": chk["ok"]` but never call `ledger_record`; the ledger is not updated with seeded topics. Could allow the *same* topic to be both seeded and later approved without dedupe.

---

## Top-5 Fix Priority

1. **[HIGH] ramtech_p0.py:58 — privacy gate bypass**  
   Replace the self-reported `privacy_masked` flag with a verified check (e.g., compare `mask_text(blob)` against `blob`, or require the caller to pass the masked output).
2. **[HIGH] checklist_ops.py:103–106 — `analytics_checkpoints` crash on malformed dates**  
   Wrap `fromisoformat`/comparison in try/except and return `{"error": ...}` gracefully; also guard `posted_at=None`.
3. **[HIGH] checklist_ops.py:35 — `next_hook` None guard**  
   If `next_hook` can return `None`, bail with a clear error instead of `TypeError` at line 47.
4. **[MEDIUM] storage_archive.py:183–193 — manifest corruption → data loss**  
   Never overwrite the only manifest; write `manifest.json.next` then atomically rename, or preserve a `.bak` copy on corrupt reads.
5. **[MEDIUM] snap_engine.py:120–127 — quota inflation**  
   Make the “per-channel=total” fallback explicit only for test mode (env gate like `DRY_RUN=1`), or refuse to run if `GENERATION_JOBS_LIMIT` is set without per-channel values.
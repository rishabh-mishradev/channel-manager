# MERCURY THUMBNAIL-VARIANT-NOVELTY — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Draft: Thumbnail Variant Registry Gap Fix

## 1) Gap Proof

**File:** `pipeline/generation_jobs.py`, lines ~810–890 (excerpt shown).

| Line (approx) | Code | Issue |
|---|---|---|
| ~874 | `main = 'C' if 'C' in seen else clean[0]['variant']` | Only **one** variant selected as main |
| ~875–877 | `main_entry = next(...)` / `main_full_path = main_entry['_path']` | Only main variant's path passed downstream |
| ~883 | `return _done(main_full_path, main_artifact, ...)` | Novelty/registry check sees only main variant |
| ~878 | `public_variants = [...]` | Metadata only — no fingerprints, no registration |

**Consequence:** Variants A/B that are not chosen as main are never fingerprinted or registered. A future job can regenerate identical content as an unselected variant and pass the repeat check → **alternate publishable**.

---

## 2) Design

1. **Store SHA256 per variant** during the existing validation loop (currently computed but discarded after dedupe check).
2. **After all validation passes** (bg_path check included), **register all three fingerprints** in the novelty/registry store — not just main.
3. **Fail-closed:** if any registration fails, return `_blocked` — do not proceed to `_done`.
4. Downstream repeat check queries registry for **all** variant fingerprints, not just main. (Registry query side is out of scope for this patch — see NOT VERIFIED.)

---

## 3) Code Patch Proposal

**Patch 1 — store SHA per entry** (modify existing `clean.append` line, ~869):

```python
        clean.append({'variant': v, 'artifact': os.path.basename(p),
                      'bytes': b, 'contrast': c, '_path': p,
                      '_sha': _sha.hexdigest()})
```

**Patch 2 — register all variant fingerprints** (insert after bg_path check, ~872, before main selection):

```python
    # GAP FIX: register ALL variant fingerprints (A/B/C) in novelty/registry.
    # Unselected variants must not be reusable undetected.
    # NOT VERIFIED: actual registry API name/signature — replace placeholder.
    try:
        _register_variant_fingerprints(
            channel=channel,
            fingerprints=[
                {'variant': x['variant'], 'sha256': x['_sha'],
                 'artifact': x['artifact'], 'bytes': x['bytes']}
                for x in clean
            ]
        )
    except Exception as e:
        return _blocked(f"variant registry: {type(e).__name__}: {e}"[:300])
```

No other changes. Existing validation, dedupe, and main-selection logic untouched.

---

## 4) Tests (10)

| # | Case | Expected |
|---|---|---|
| 1 | Valid A/B/C, main=C | Registry called 3× with correct sha256 per variant |
| 2 | Valid A/B/C, main=A (no C) | A, B, C all registered despite A being main |
| 3 | Registry raises exception | Job blocked (`_blocked`), no `_done` returned |
| 4 | Two variants same sha256 (within batch) | Still blocked — existing dedupe preserved |
| 5 | Variant letter 'D' or duplicate 'A' | Still blocked — existing validation preserved |
| 6 | Path missing/empty file | Still blocked — existing validation preserved |
| 7 | Contrast 4.4 (<4.5) | Still blocked — existing validation preserved |
| 8 | Font size 40 (<44) | Still blocked — existing validation preserved |
| 9 | Lines = 4 (outside 1–3) | Still blocked — existing validation preserved |
| 10 | bg_path set but no variant C | Still blocked — existing check preserved |

---

## 5) NOT VERIFIED

- **Registry API name/signature** — `_register_variant_fingerprints` is a placeholder; actual function name, params, and module unknown. Must be confirmed against the real novelty/registry module.
- **Registry storage backend** — Supabase? Redis? filesystem? Unknown.
- **Registry sync/async** — whether call is blocking or needs await.
- **Channel variable availability** — `channel` is used in the excerpt (`supabase_sync.CHANNEL_NAMES[channel]`), so assumed in scope; verify function signature.
- **Whether registry already has partial registration elsewhere** — possible duplicate registration if another code path also registers.
- **POSTING_ENABLED=false / 17 Dec 2026 gate** — no live posting until final OK; patch is safe to apply in draft/QA.
# MERCURY RIGHTS-EVIDENCE-SIDECAR — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# DRAFT ONLY — Rights Evidence Sidecar + Append-Only Journal
**Posting band:** `POSTING_ENABLED=false` — 17 Dec 2026 final OK se pehle kuch post nahi.  
**Scope:** Tum Channel Manager (SnapBakchod, RamTech Labs, FrameWala). Fail-closed, gate dheela nahi.

---

## 1) Gap Proof (file:line)

- `pipeline/asset_registry.py:18-20` — `_META_KEYS` mein `"rights"` hai, par ye **free-form string label** hai metadata ke andar. Koi cryptographic binding nahi exact media bytes se.
- `pipeline/asset_registry.py:1-60` — Poora module exact-asset registry hai (SHA-256 = identity), par koi `.rights.json` sidecar ya append-only rights journal ka reference nahi.
- `grep -r rights_evidence/rights.json .` → **zero results**. Sidecar/journal code exist hi nahi karta.
- Docstring (`asset_registry.py:6-9`) sirf asset registry ke invariants define karta hai; rights evidence ka koi tamper-evident source of truth nahi hai.

**Result:** Asset par sirf free-form `rights` label hai. Ye label `PENDING_OWNER_REVIEW` se `VERIFIED` kabhi promote nahi ho sakta — evidence ka koi verifiable, append-only trail hi nahi hai.

---

## 2) Design

### 2.1 Sidecar (`.rights.json`)
- Har exact asset (file bytes ka SHA-256) ke saath ek sidecar. Name = `<asset_sha256>.rights.json` (root path NOT VERIFIED — §5 dekho).
- Schema:
  ```json
  {
    "schema_version": 1,
    "asset_sha256": "<64 hex lowercase>",
    "channel": "snap|editing|ramtech",
    "status": "PENDING_OWNER_REVIEW|VERIFIED|REJECTED",
    "rights_claim": {
      "holder": "string",
      "license": "string",
      "provenance": "string"
    },
    "evidence": [
      {"type": "document", "sha256": "<64 hex>", "note": "string"}
    ],
    "journal_ref": "<journal entry id>",
    "created_at_ist": "ISO8601",
    "updated_at_ist": "ISO8601"
  }
  ```
- **Fail-closed:** `asset_sha256` mismatch → reject. Malformed JSON → reject. Invalid `status`/`channel` → reject. Secret/PII (`_SECRET_PATTERNS`) in claim/evidence → reject.

### 2.2 Append-only journal
- Har entry immutable. Row shape:
  - `journal_id` (monotonic)
  - `asset_sha256`
  - `channel`
  - `event_type` (`CLAIM` | `REVIEW` | `REJECT`)
  - `event_payload` (JSON)
  - `prev_journal_hash` (SHA-256 of previous row)
  - `journal_hash` (SHA-256 of all above fields)
  - `created_at_ist`
- No UPDATE/DELETE. Latest status = journal replay.

### 2.3 Status resolution
| Journal state | Derived status |
|---|---|
| No entries | `PENDING_OWNER_REVIEW` |
| Last = CLAIM | `PENDING_OWNER_REVIEW` |
| Last = REVIEW(outcome=VERIFIED) | `VERIFIED` |
| Last = REJECT | `REJECTED` |

- `PENDING_OWNER_REVIEW` **kabhi** `VERIFIED` nahi banta without explicit REVIEW event.
- Metadata `rights` label sirf display hai; status derivation mein use nahi hota.

### 2.4 Integration
- Register path (`insert_remote` / asset register) par: sidecar validate → journal append → phir hi asset register.
- Secret/PII patterns rights_claim/evidence par bhi apply — match → block/redact.

---

## 3) Code Patch Proposal

Anchor: `pipeline/asset_registry.py` (existing `_hex_ok`, `_normalize_sha`, constants se).

```python
# --- Rights evidence sidecar + append-only journal (draft) ---

_RIGHTS_SIDECAR_SUFFIX = ".rights.json"          # path root NOT VERIFIED
_RIGHTS_STATUSES = ("PENDING_OWNER_REVIEW", "VERIFIED", "REJECTED")
_RIGHTS_EVENTS = ("CLAIM", "REVIEW", "REJECT")
_JOURNAL_TABLE = "public.rights_journal"           # DDL NOT VERIFIED


def _rights_sidecar_ok(sidecar_path, asset_sha):
    """Sidecar exact bytes se bandha hona chahiye. Fail-closed."""
    if not isinstance(sidecar_path, str) or not isinstance(asset_sha, str):
        return False
    if not _hex_ok(asset_sha):
        return False
    try:
        with open(sidecar_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("schema_version") != 1:
        return False
    if data.get("asset_sha256") != asset_sha.lower():
        return False
    if data.get("channel") not in CHANNELS:
        return False
    if data.get("status") not in _RIGHTS_STATUSES:
        return False
    claim = data.get("rights_claim")
    if not isinstance(claim, dict):
        return False
    for key in ("holder", "license", "provenance"):
        val = claim.get(key)
        if val is not None and (not isinstance(val, str) or len(val) > _MAX_META_VAL):
            return False
        if val is not None and any(p.search(val) for p in _SECRET_PATTERNS):
            return False
    ev = data.get("evidence")
    if ev is not None:
        if not isinstance(ev, list) or len(ev) > 50:
            return False
        for item in ev:
            if not isinstance(item, dict):
                return False
            if item.get("type") not in ("document", "url_ref"):
                return False
            if not _hex_ok(item.get("sha256", "")):
                return False
    return True


def _rights_journal_append(asset_sha, channel, event_type, payload):
    """Append-only. Return journal_id ya raise. Fail-closed."""
    if not _hex_ok(asset_sha) or channel not in CHANNELS:
        raise ValueError("malformed rights journal args")
    if event_type not in _RIGHTS_EVENTS:
        raise ValueError("unknown rights event type")
    if not isinstance(payload, dict):
        raise ValueError("payload must be object")
    for k, v in payload.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValueError("payload keys/values must be strings")
        if any(p.search(v) for p in _SECRET_PATTERNS):
            raise ValueError("secret/PII in rights payload")
    # NOTE: actual DB insert NOT VERIFIED — §5 dekho.
    # prev_hash = _rights_journal_last_hash(asset_sha, channel)
    # journal_hash = hashlib.sha256(
    #     f"{prev_hash}|{asset_sha}|{channel}|{event_type}|"
    #     f"{json.dumps(payload, sort_keys=True)}".encode()
    # ).hexdigest()
    # INSERT INTO _JOURNAL_TABLE (...) VALUES (...)
    # return journal_id


def _rights_status(asset_sha, channel):
    """Derive status from journal. Missing = PENDING_OWNER_REVIEW."""
    if not _hex_ok(asset_sha) or channel not in CHANNELS:
        raise ValueError("malformed rights status args")
    # NOTE: journal read NOT VERIFIED — §5 dekho.
    # entries = _rights_journal_read(asset_sha, channel)
    # if not entries:
    #     return "PENDING_OWNER_REVIEW"
    # last = entries[-1]
    # if last.event_type == "REVIEW" and last.payload["outcome"] == "VERIFIED":
    #     return "VERIFIED"
    # if last.event_type == "REJECT":
    #     return "REJECTED"
    # return "PENDING_OWNER_REVIEW"
```

---

## 4) Tests (12 — negative samet)

1. **Missing sidecar** → `_rights_status` returns `PENDING_OWNER_REVIEW` (kabhi VERIFIED nahi).
2. **Sidecar present, sha matches, journal empty** → `PENDING_OWNER_REVIEW` (CLAIM alone insufficient).
3. **Sidecar present, sha matches, journal last=REVIEW(VERIFIED)** → `VERIFIED`.
4. **Sidecar sha mismatch** (file bytes hash ≠ sidecar `asset_sha256`) → `_rights_sidecar_ok` False, register blocked.
5. **Malformed sidecar JSON** → False, blocked.
6. **Sidecar status invalid** (`"VERIFIED_BY_FAKE"`) → False, blocked.
7. **Journal entry malformed** (unknown event_type) → `_rights_journal_append` raises ValueError.
8. **Secret in rights_claim** (`"token_abc12345"`) → `_rights_sidecar_ok` False.
9. **Empty/invalid channel** → dono functions raise ValueError.
10. **Tampered journal hash chain** (prev_journal_hash mismatch) → status derivation blocked/raise.
11. **Repeat CLAIM with conflicting holder** → append allowed (append-only), status stays PENDING, conflict flagged as warning.
12. **Non-hex asset_sha** → `_hex_ok` False, sab functions reject.

---

## 5) NOT VERIFIED List

- `.rights.json` sidecar ka exact storage path/root (`rights_evidence/` directory?) — codebase mein confirm nahi hua.
- `public.rights_journal` table ka DDL (columns, constraints, triggers) — schema.sql excerpt mein nahi tha.
- `_rights_journal_last_hash` / `_rights_journal_read` internal helpers ka existence/signature.
- `insert_remote` ka full body (excerpt mein visible nahi) — integration point assume kiya, verify karna hai.
- Journal append ka transaction/atomicity behavior (rollback on failure).
- Sidecar git-tracked hai ya artifact store mein — NOT VERIFIED.
- Existing registered assets ka backfill plan (unregistered rights = `PENDING_OWNER_REVIEW`).
- "Free/no-card" constraint ka rights evidence par koi effect — NOT VERIFIED.
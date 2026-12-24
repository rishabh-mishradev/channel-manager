# Cycle34 Draft: seen_hashes Persisted Store

> **Draft hai, apply ka daava nahi.** Posting hamesha band (`POSTING_ENABLED=false`, 17 Dec 2026 + owner final OK). Sirf diye gaye asal facts use kiye hain, baaki `UNKNOWN` mark kiya hai.

---

## 1. Context aur Scope

Cycle33 draft ne photo_post wiring design kiya tha (run_job mein render call, `photo_post_*` prefix keys, protected keys `generation_status`/`file`/`artifact`/`bytes` nahi chhune). Par `seen_hashes` ka persisted store `UNKNOWN` chhoda gaya. Cycle34 is gap ko band karta hai.

**Current weakness (code se pakka):**

- `pipeline/channel_formats.py:455` — `render_photo_post(photo_path, caption, channel, output_dir, source_prompt=None, seen_hashes=None)`
- `seen_hashes=None` ho toh code empty set maanta hai → novelty check sirf `output_dir` mein existing files par chalta hai
- Line ~357 comment: caller apne persisted hashes de — par persisted store code mein **EXIST NAHI karta**
- `pipeline/asset_registry.py` mein `rightsJournal` pattern already hai — same pattern use karenge

---

## 2. State Key Design — Faisla

**Faisla: `rightsJournal` pattern follow karo — append-only hash-chain.**

### Wajah (simple list vs hash-chain)

| Criteria | Simple List | Hash-Chain (rightsJournal pattern) |
|---|---|---|
| Tamper detection | ❌ Koi entry delete/modify kar de, pata nahi chalega | ✅ Har entry previous entry ke hash se linked — koi bhi change chain toot deta hai |
| Audit trail | ⚠️ Sirf hashes, context nahi | ✅ channel, output_path, timestamp, entry_id — pura context |
| Codebase consistency | ❌ Naya pattern introduce karna padega | ✅ Already `rightsJournal` mein established hai |
| Append-only guarantee | ⚠️ Enforce karna padega | ✅ Hash-chain inherently append-only hai (middle mein insert karne par chain toot jaati hai) |

**Simple list kyun nahi?** Tamper detection zero hai. Koi bhi entry delete kar de, novelty gate silently kamzor ho jaata hai — aur pata bhi nahi chalega. Hash-chain ye guarantee deta hai ki agar koi state modify kare, toh `_load_seen_hashes` fail-closed hoga.

### NAYA (prastaav) state key

```python
state["seenHashesJournal"] = [
    {
        "entry_id": 1,
        "sha": "a" * 64,          # 64-hex string (novelty_hash)
        "channel": "telegram",     # valid channel
        "output_path": "output/photos/2026/12/17/photo_001.jpg",
        "prev_entry_hash": None,   # pehli entry ke liye None
        "created_at_ist": "2026-12-17T10:30:00+05:30",
        "entry_hash": "sha256 hex digest of canonical entry"
    }
]
```

### Entry Schema — Exact

| Field | Type | Constraint |
|---|---|---|
| `entry_id` | int | 1 se sequential, har nayi entry +1 |
| `sha` | str | exactly 64 lowercase hex chars (`[0-9a-f]{64}`) |
| `channel` | str | non-empty, valid channel |
| `output_path` | str | non-empty, rendered file ka path |
| `prev_entry_hash` | str \| None | pehli entry ke liye `None`, warna previous entry ka `entry_hash` |
| `created_at_ist` | str | ISO 8601 with `+05:30` offset |
| `entry_hash` | str | `sha256` of canonical JSON (excluding `entry_hash` itself) |

**`entry_hash` computation (canonical):**

```python
import hashlib, json

canonical = json.dumps(
    {k: v for k, v in entry.items() if k != "entry_hash"},
    sort_keys=True, ensure_ascii=False
)
entry["entry_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
```

---

## 3. Load/Validate Function — Fail-Closed

**NAYA (prastaav): `_load_seen_hashes(state)`**

```python
def _load_seen_hashes(state):
    """
    Returns (seen_hashes_set, error_reason).

    - Key absent: (set(), None) — pehla use, khaali set
    - Key present but malformed: (None, reason) — fail-closed
    - Chain tampered: (None, reason) — fail-closed
    """
    if "seenHashesJournal" not in state:
        return set(), None

    journal = state["seenHashesJournal"]

    if not isinstance(journal, list):
        return None, f"seenHashesJournal malformed: list expected, got {type(journal).__name__}"

    prev_hash = None
    seen = set()

    for i, entry in enumerate(journal):
        if not isinstance(entry, dict):
            return None, f"seenHashesJournal malformed: entry[{i}] dict expected"

        for field in ("entry_id", "sha", "channel", "output_path",
                       "prev_entry_hash", "created_at_ist", "entry_hash"):
            if field not in entry:
                return None, f"seenHashesJournal malformed: entry[{i}] missing '{field}'"

        if entry["entry_id"] != i + 1:
            return None, f"seenHashesJournal tampered: entry_id sequence broken at [{i}]"

        if not isinstance(entry["sha"], str) or len(entry["sha"]) != 64 \
           or not all(c in "0123456789abcdef" for c in entry["sha"]):
            return None, f"seenHashesJournal malformed: entry[{i}] sha not 64-hex"

        if entry["prev_entry_hash"] != prev_hash:
            return None, f"seenHashesJournal tampered: prev_entry_hash mismatch at [{i}]"

        # entry_hash verify
        canonical = json.dumps(
            {k: v for k, v in entry.items() if k != "entry_hash"},
            sort_keys=True, ensure_ascii=False
        )
        expected = hashlib.sha256(canonical.encode()).hexdigest()
        if entry["entry_hash"] != expected:
            return None, f"seenHashesJournal tampered: entry_hash mismatch at [{i}]"

        seen.add(entry["sha"])
        prev_hash = entry["entry_hash"]

    return seen, None
```

### Absent vs Malformed — Farq Pakka

| State Condition | Return | Behavior |
|---|---|---|
| **Absent** (key hai hi nahi) | `(set(), None)` | ✅ Pehla use — render allowed |
| **Malformed** (key hai, structure galat) | `(None, reason)` | ❌ Fail-closed — render band |
| **Tampered** (structure sahi, chain verify nahi hoti) | `(None, reason)` | ❌ Fail-closed — render band |

Ye farq crucial hai: **absent = first use**, **malformed/tampered = bug ya attack**. Dono ko same treat karna galat hoga — absent ko reject karoge toh first use kabhi nahi hoga; malformed ko allow karoge toh novelty gate kamzor ho jaata hai.

---

## 4. Append Function — Fail-Closed

**NAYA (prastaav): `_seen_hashes_append(state, sha, channel, output_path)`**

```python
def _seen_hashes_append(state, sha, channel, output_path):
    """
    Fail-closed append. Sirf tab call karo jab render success ho.
    Returns (success: bool, error: str | None).
    """
    journal = state.get("seenHashesJournal", [])

    # Duplicate append check (defense in depth)
    for entry in journal:
        if entry["sha"] == sha:
            return False, "duplicate append blocked: sha already in seenHashesJournal"

    prev_hash = journal[-1]["entry_hash"] if journal else None

    entry = {
        "entry_id": len(journal) + 1,
        "sha": sha,
        "channel": channel,
        "output_path": output_path,
        "prev_entry_hash": prev_hash,
        "created_at_ist": datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(),
    }
    entry["entry_hash"] = hashlib.sha256(
        json.dumps({k: v for k, v in entry.items()}, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()

    journal.append(entry)
    state["seenHashesJournal"] = journal
    return True, None
```

### Kab Append Karo

| Scenario | Append? |
|---|---|
| `render_photo_post` result `{"status": "ok", ...}` | ✅ Haan |
| `render_photo_post` result `{"status": "rejected", ...}` | ❌ Kabhi nahi |
| Duplicate sha (pehle se store mein hai) | ❌ Block karo |

**Duplicate append block kyun?** Render pehle hi duplicate reject kar deta hai, par race condition ya caller bug ki surat mein ye guard hai. Append-only guarantee bhi maintain hoti hai.

---

## 5. render_photo_post Changes — seen_hashes=None Fail-Closed

**NAYA (prastaav): `seen_hashes=None` ab reject hoga**

```python
# channel_formats.py:455 — render_photo_post
def render_photo_post(photo_path, caption, channel, output_dir,
                      source_prompt=None, seen_hashes=None):
    if seen_hashes is None:
        return {
            "status": "rejected",
            "reason": "seen_hashes required (fail-closed): caller ko state se load karke dena hoga"
        }
    # ... baaki logic unchanged
```

### Impact on Existing Test

- `test_apply_batch28_photo_teaser` currently `seen_hashes` bina call karta hai
- Is test ko update karna hoga: `seen_hashes=set()` pass karo (ya state initialize karke `_load_seen_hashes` se load karo)
- Ye **intentional breaking change** hai — fail-closed policy ka part

---

## 6. run_job/Caller Integration

**NAYA (prastaav): run_job mein flow**

```python
def run_job(...):
    # 1. State load (existing mechanism)
    state = load_state(...)

    # 2. seen_hashes load from state
    seen_hashes, err = _load_seen_hashes(state)
    if err:
        return {"status": "error", "reason": err}

    # 3. render_photo_post call (Cycle33 design ke hisaab se)
    result = render_photo_post(
        photo_path, caption, channel, output_dir,
        source_prompt=source_prompt,
        seen_hashes=seen_hashes
    )

    # 4. Success par store update
    if result["status"] == "ok":
        ok, err = _seen_hashes_append(
            state, result["novelty_hash"], channel, result["output_path"]
        )
        if not ok:
            return {"status": "error", "reason": err}
        # 5. State save
        # UNKNOWN: exact save mechanism is draft mein nahi dikha
        save_state(state)

    return result
```

### Pehla Use Flow (Absent State)

```
1. state = {}                          # no seenHashesJournal key
2. seen, err = _load_seen_hashes(state) → (set(), None)
3. result = render_photo_post(..., seen_hashes=seen) → ok
4. _seen_hashes_append(state, result["novelty_hash"], ...) → state["seenHashesJournal"] = [entry1]
5. save_state(state)
```

**Note:** Caller kabhi `None` pass nahi karta — hamesha `_load_seen_hashes` ka result pass karta hai. `render_photo_post` mein `None` check sirf direct calls ke liye safety net hai.

---

## 7. seen_hashes=None Weakness — Fix Summary

**Problem recap:**
- Abhi: `seen_hashes=None` → empty set → novelty check sirf output_dir files par
- Iska matlab: agar image pehle kisi aur directory mein render hui thi, toh duplicate detect nahi hoga

**Fix (fail-closed):**

| Scenario | Behavior |
|---|---|
| `seen_hashes=None` (direct call) | ❌ Reject — "seen_hashes required (fail-closed)" |
| `seen_hashes=set()` + state absent | ✅ Allowed — pehla use, render ke baad store create |
| `seen_hashes=loaded_set` + state valid | ✅ Allowed — normal flow |
| `seen_hashes` + state malformed | ❌ Reject — load error |
| `seen_hashes` + state tampered | ❌ Reject — load error |

---

## 8. Capacity/Rotation

**Default: no cap, append-only.**

**Wajah:**
- Har entry ~200 bytes (JSON overhead ke saath)
- 1M entries ≈ 200MB — manageable
- Cap lagane par purane hashes hatane padenge → **novelty gate kamzor**
- Example: 10k entries ka cap → 10k ke baad purane hashes gayab → wahi image dobara pass ho sakti hai

**Agar cap chahiye (optional, NAYA prastaav):**
- Configurable: `SEEN_HASHES_MAX_ENTRIES`
- Cap hit hone par: **block new renders** (fail-closed) instead of auto-prune
- Auto-prune **kabhi nahi** — novelty gate kamzor hota hai
- Manual intervention: operator ko alert, phir woh decide kare

**Recommendation:** No cap. Storage cheap hai, novelty gate integrity expensive hai.

---

## 9. Test Cases — 14 Tests

```python
# === 1. Absent state → first use ===
def test_seen_hashes_absent_state_first_use():
    state = {}
    seen, err = _load_seen_hashes(state)
    assert seen == set()
    assert err is None

# === 2. Malformed: not a list ===
def test_seen_hashes_malformed_not_list():
    state = {"seenHashesJournal": "garbage"}
    seen, err = _load_seen_hashes(state)
    assert seen is None
    assert "malformed" in err

# === 3. Malformed: entry missing field ===
def test_seen_hashes_malformed_entry_missing_field():
    state = {"seenHashesJournal": [{"entry_id": 1}]}
    seen, err = _load_seen_hashes(state)
    assert seen is None
    assert "missing" in err

# === 4. Malformed: sha not 64-hex ===
def test_seen_hashes_malformed_sha_not_64hex():
    state = {"seenHashesJournal": [{
        "entry_id": 1, "sha": "short", "channel": "tg",
        "output_path": "p.jpg", "prev_entry_hash": None,
        "created_at_ist": "2026-12-17T10:00:00+05:30",
        "entry_hash": "x" * 64
    }]}
    seen, err = _load_seen_hashes(state)
    assert seen is None
    assert "64-hex" in err

# === 5. Tampered: entry_id sequence broken ===
def test_seen_hashes_tampered_entry_id_sequence():
    # entry_id 1, 3 (2 skip) — chain valid ho par sequence galat
    state = {"seenHashesJournal": [entry1, entry3]}
    seen, err = _load_seen_hashes(state)
    assert seen is None
    assert "entry_id" in err

# === 6. Tampered: prev_entry_hash mismatch ===
def test_seen_hashes_tampered_prev_hash_mismatch():
    # entry[1]["prev_entry_hash"] != entry[0]["entry_hash"]
    state = {"seenHashesJournal": [entry0, entry1_with_wrong_prev]}
    seen, err = _load_seen_hashes(state)
    assert seen is None
    assert "prev_entry_hash" in err

# === 7. Tampered: entry_hash mismatch ===
def test_seen_hashes_tampered_entry_hash_mismatch():
    # entry[0]["entry_hash"] galat (sha change karke entry_hash update nahi kiya)
    state = {"seenHashesJournal": [entry0_with_modified_sha]}
    seen, err = _load_seen_hashes(state)
    assert seen is None
    assert "entry_hash" in err

# === 8. Duplicate novelty → reject ===
def test_seen_hashes_duplicate_reject():
    seen = {"a" * 64}
    result = render_photo_post("photo.jpg", "cap", "tg", "out", seen_hashes=seen)
    assert result["status"] == "rejected"
    assert "duplicate" in result["reason"]

# === 9. Reject par store change nahi ===
def test_seen_hashes_reject_no_store_change():
    state = {"seenHashesJournal": [valid_entry]}
    before = copy.deepcopy(state)
    result = render_photo_post("photo.jpg", "cap", "tg", "out",
                               seen_hashes={"a" * 64})
    assert result["status"] == "rejected"
    assert state == before

# === 10. Success par store mein append ===
def test_seen_hashes_ok_appends_to_store():
    state = {}
    seen, _ = _load_seen_hashes(state)
    result = render_photo_post("photo.jpg", "cap", "tg", "out", seen_hashes=seen)
    assert result["status"] == "ok"
    ok, err = _seen_hashes_append(state, result["novelty_hash"], "tg", result["output_path"])
    assert ok
    assert len(state["seenHashesJournal"]) == 1
    assert state["seenHashesJournal"][0]["sha"] == result["novelty_hash"]

# === 11. Duplicate append blocked ===
def test_seen_hashes_duplicate_append_blocked():
    state = {"seenHashesJournal": [valid_entry]}
    ok, err = _seen_hashes_append(state, valid_entry["sha"], "tg", "p.jpg")
    assert not ok
    assert "duplicate" in err

# === 12. None seen_hashes → fail-closed ===
def test_seen_hashes_none_fail_closed():
    result = render_photo_post("photo.jpg", "cap", "tg", "out", seen_hashes=None)
    assert result["status"] == "rejected"
    assert "fail-closed" in result["reason"]

# === 13. Cap: no auto-prune, block instead ===
def test_seen_hashes_cap_no_auto_prune():
    # cap = 10, 11th entry → block, prune nahi
    state = {"seenHashesJournal": [entry1..entry10]}
    ok, err = _seen_hashes_append(state, new_sha, "tg", "p.jpg")
    assert not ok
    assert "cap" in err
    assert len(state["seenHashesJournal"]) == 10  # prune nahi hua

# === 14. Global novelty across channels ===
def test_seen_hashes_global_novelty_across_channels():
    # channel A mein image render, channel B mein same image → reject
    seen = {"a" * 64}
    result_a = render_photo_post("photo.jpg", "cap", "channel_a", "out", seen_hashes=seen)
    assert result_a["status"] == "ok"
    # append to store
    ok, _ = _seen_hashes_append(state, result_a["novelty_hash"], "channel_a", result_a["output_path"])
    assert ok
    # channel B same image
    seen_b, _ = _load_seen_hashes(state)
    result_b = render_photo_post("photo.jpg", "cap", "channel_b", "out", seen_hashes=seen_b)
    assert result_b["status"] == "rejected"
    assert "duplicate" in result_b["reason"]
```

---

## 10. Apply Checklist Table

| # | Kya | Kahan (file/function) | Kya badlega |
|---|---|---|---|
| 1 | `_load_seen_hashes` | `pipeline/channel_formats.py` (NAYA function) | Naya function add |
| 2 | `_seen_hashes_append` | `pipeline/channel_formats.py` (NAYA function) | Naya function add |
| 3 | `render_photo_post` | `pipeline/channel_formats.py:455` | `seen_hashes=None` reject logic add |
| 4 | `run_job` | `pipeline/...` (exact file UNKNOWN) | State load → `_load_seen_hashes` → render → `_seen_hashes_append` → save |
| 5 | State key | `state["seenHashesJournal"]` | Naya key add |
| 6 | Test `test_apply_batch28_photo_teaser` | `tests/...` (exact path UNKNOWN) | `seen_hashes=set()` pass karo |
| 7 | 14 naye tests | `tests/test_seen_hashes.py` (NAYA file) | Naya test file |

### Bilkul Nahi Chhuna

- `render_photo_post` ke protected keys: `generation_status`, `file`, `artifact`, `bytes`
- `rightsJournal` pattern (existing) — usko touch nahi karna
- `_photo_post_rejected` rejection path
- `output_dir` validation logic
- `render_photo_post` ke existing success/reject response schema (`{"status": "ok", ...}` / `{"status": "rejected", ...}`)

---

## 11. UNKNOWN List

1. **run_job exact file/line** — Cycle33 draft mein design tha, par exact implementation location code mein nahi dikha
2. **State save mechanism** — `rights_journal_append` state modify karta hai, par state kahan save hota hai (file? memory? DB?) code mein nahi dikha
3. **State load mechanism** — `load_state` function ka exact implementation/location nahi dikha
4. **Channel validation logic** — `channel` valid kaise check hota hai (exact function) nahi dikha
5. **Existing test file location** — `test_apply_batch28_photo_teaser` kis file mein hai, exact path nahi pata
6. **Output directory structure** — `output_path` ka exact format/pattern code mein nahi dikha
7. **Timestamp format** — `created_at_ist` ka exact format rightsJournal mein kya hai — maine ISO 8601 assume kiya, verify karo
8. **`hashlib`/`json` imports** — `channel_formats.py` mein already imported hain ya nahi, verify karo (novelty_hash sha256 use karta hai, toh `hashlib` almost certainly hai)
9. **`copy` module** — test 9 mein `copy.deepcopy` use hua, test file mein import karna padega

---

## 12. Summary — Key Decisions

| Decision | Choice | Wajah |
|---|---|---|
| State key design | Hash-chain (rightsJournal pattern) | Tamper detection + audit trail + consistency |
| `seen_hashes=None` | Reject (fail-closed) | Novelty gate kamzor nahi hona chahiye |
| Absent state | First use, empty set | Pehla use valid hai, malformed nahi |
| Malformed/tampered | Fail-closed, render band | Attack ya bug — silent ignore nahi |
| Append timing | Sirf `status == "ok"` par | Reject par store kabhi nahi badalta |
| Duplicate append | Block karo | Defense in depth |
| Capacity | No cap default | Storage cheap, novelty integrity expensive |
| Channel isolation | Global set | Cross-channel duplicates bhi block hone chahiye |
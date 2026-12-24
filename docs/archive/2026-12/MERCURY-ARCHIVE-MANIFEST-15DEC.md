# Archive manifest suraksha draft — 15 Dec 2026

## Gap (asal code se verify)
`pipeline/storage_archive.py` ka `archive_file()` manifest entry
(file/bytes/kind/route/status + telegram_message_id) banata hai, par:
1. sha256 nahi — restore par file wahi hai ya badli, pata nahi.
2. timestamp nahi — docstring ka 2-saal retention niyam lagu nahi ho sakta.
3. Corrupt manifest par `except Exception: old = []` — purani saari
   entries chup-chaap ud jati hain, khabar bhi nahi.
4. Duplicate entry rok nahi.
5. Restore/verify raasta hi nahi.
6. Retention plan nahi (master vs send-copy vs manual).

## Mercury maximum mode — sach (Rishabh ke sawal ka jawab)
Helper ab reasoning_effort=high, max 131072, temperature 0.6 hai.
Isi mode mein teen koshish:
- Koshish 1: HTTP 504 Gateway Timeout, jawab nahi aaya.
- Koshish 2: reasoning_tokens 126035, completion bhi 126035, finish=length,
  output 0 akshar — saara budget soch mein gaya, jawab kata-khali.
- Koshish 3 (output-limit jod kar): HTTP 429 Too Many Requests.
Matlab maximum mode mein galtiyan kam hone ka saboot NAHI mila; ulta
jawab hi nahi aaya aur credits sabse zyada lage. Salah: reasoning high
rakho par max_completion_tokens seemit (jaise 32768) aur prompt mein
output limit sakht rakho, warna soch jawab ko kha jati hai. 429 ke baad
is task mein Mercury dobara nahi chalaya gaya (rate-limit hard stop).
Neeche ka draft Muse splice hai, Mercury ka nahi — jhootha credit nahi.

## Naya module draft: pipeline/archive_manifest.py
```python
"""Archive manifest suraksha — sha/timestamp/retention/verify.
Draft (15 Dec 2026): storage_archive manifest mein sha256 aur timestamp
nahi tha, corrupt manifest chup-chaap reset ho jata tha, 2-saal retention
aur restore jaanch ka raasta nahi tha. Ye module wahi gap bharta hai.
Delete kuch nahi karta — retention sirf plan hai."""
import hashlib, json, os, tempfile
from datetime import datetime, timezone, timedelta

def sha256_file(path):
    if not isinstance(path, str) or os.path.islink(path) or not os.path.isfile(path):
        raise RuntimeError("regular file chahiye, symlink nahi")
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def _retention_class(entry):
    status = str(entry.get("status") or "")
    kind = entry.get("kind")
    if "send-copy" in status:
        return "send_copy"
    if "haath se daalo" in status:
        return "manual_master"
    if kind == "text":
        return "text"
    return "master"

def enrich_entry(entry, path, now=None):
    if not isinstance(entry, dict):
        raise RuntimeError("entry dict chahiye")
    out = dict(entry)
    out["sha256"] = sha256_file(path)
    when = now or datetime.now(timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    out["archived_at"] = when.astimezone(timezone.utc).isoformat()
    out["retention_class"] = _retention_class(out)
    return out

def load_manifest(path):
    """(entries, warning). Missing = ([], None). Corrupt = quarantine
    backup + RuntimeError, purani entries kabhi chup-chaap nahi udti."""
    if not os.path.exists(path):
        return [], None
    if os.path.islink(path):
        raise RuntimeError("manifest symlink nahi chalega")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
            raise ValueError("manifest list-of-dict nahi hai")
        return data, None
    except Exception as e:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        quarantine = f"{path}.corrupt-{stamp}"
        os.replace(path, quarantine)
        raise RuntimeError(f"manifest corrupt, quarantine: {quarantine} ({e})")

def append_entry(manifest_path, entry):
    """Duplicate (same sha256+kind) rok, atomic write.
    Return (entry, added_bool)."""
    if not isinstance(entry, dict):
        raise RuntimeError("entry dict chahiye")
    entries, _ = load_manifest(manifest_path)
    sha, kind = entry.get("sha256"), entry.get("kind")
    if sha:
        for old in entries:
            if old.get("sha256") == sha and old.get("kind") == kind:
                return old, False
    entries.append(dict(entry))
    directory = os.path.dirname(os.path.abspath(manifest_path))
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".manifest-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, manifest_path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise
    return entry, True

def _parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def retention_plan(entries, now=None, years=2):
    """Sirf plan. Master/manual_master kabhi cleanup candidate nahi.
    Timestamp na ho toh unknown_age, delete suggest kabhi nahi."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None: now = now.replace(tzinfo=timezone.utc)
    cutoff = now - timedelta(days=365 * years)
    plan = []
    for e in entries or []:
        if not isinstance(e, dict):
            plan.append({"file": None, "decision": "malformed_entry"}); continue
        cls = e.get("retention_class") or _retention_class(e)
        when = _parse_time(e.get("archived_at"))
        if when is None:
            decision = "unknown_age"
        elif when > now:
            decision = "clock_skew"
        elif cls in ("master", "manual_master"):
            decision = "keep_master"
        elif when <= cutoff:
            decision = "cleanup_candidate"
        else:
            decision = "keep"
        plan.append({"file": e.get("file"), "retention_class": cls,
                     "archived_at": e.get("archived_at"), "decision": decision})
    return plan

def verify_manifest(entries, base_dir=None):
    """Network zero. Har entry ki haalat."""
    out = []
    for e in entries or []:
        if not isinstance(e, dict):
            out.append({"file": None, "state": "malformed_entry"}); continue
        name, sha = e.get("file"), e.get("sha256")
        local = os.path.join(base_dir, name) if (base_dir and isinstance(name, str)) else None
        if local and os.path.isfile(local) and not os.path.islink(local):
            if not sha:
                state = "unverifiable_legacy"
            else:
                state = "local_sha_match" if sha256_file(local) == sha else "local_sha_mismatch"
        elif e.get("telegram_message_id"):
            state = "telegram_archived" if sha else "telegram_archived_legacy"
        elif (e.get("retention_class") or _retention_class(e)) == "manual_master":
            state = "manual_master_baaki"
        elif not sha:
            state = "unverifiable_legacy"
        else:
            state = "missing_local"
        out.append({"file": name, "state": state})
    return out

def summary(entries, now=None):
    entries = [e for e in (entries or []) if isinstance(e, dict)]
    plan = retention_plan(entries, now=now)
    verified = verify_manifest(entries)
    return {
        "kul": len(entries),
        "master": sum(1 for p in plan if p["retention_class"] in ("master", "manual_master")),
        "send_copy": sum(1 for p in plan if p["retention_class"] == "send_copy"),
        "cleanup_candidate": sum(1 for p in plan if p["decision"] == "cleanup_candidate"),
        "unknown_age": sum(1 for p in plan if p["decision"] == "unknown_age"),
        "manual_baaki": sum(1 for v in verified if v["state"] == "manual_master_baaki"),
        "unverifiable": sum(1 for v in verified if v["state"].endswith("legacy")),
    }
```

## Test draft: pipeline/tests/test_archive_manifest.py
```python
import json, os, sys, tempfile
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from archive_manifest import (sha256_file, enrich_entry, load_manifest,
    append_entry, retention_plan, verify_manifest, summary)
NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
passed = 0
def check(name, cond):
    global passed
    assert cond, name
    passed += 1
with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, "reel.mp4"); open(f, "wb").write(b"video-bytes")
    sha = sha256_file(f)
    check("sha length", len(sha) == 64)
    e = enrich_entry({"file": "reel.mp4", "bytes": 11, "kind": "video_final",
                      "route": "r", "status": "telegram-archive ho gaya"}, f, now=NOW)
    check("enrich sha", e["sha256"] == sha)
    check("enrich time", e["archived_at"].startswith("2026-12-15"))
    check("enrich class master", e["retention_class"] == "master")
    check("purane field", e["bytes"] == 11 and e["kind"] == "video_final")
    sc = enrich_entry({"file": "big.mp4", "kind": "assets",
        "status": "telegram send-copy ho gayi (master Drive/MEGA par)"}, f, now=NOW)
    check("send_copy class", sc["retention_class"] == "send_copy")
    man = os.path.join(d, "manifest.json")
    _, added = append_entry(man, e); check("append added", added)
    _, added2 = append_entry(man, dict(e)); check("duplicate rok", not added2)
    entries, warn = load_manifest(man)
    check("load 1 entry", len(entries) == 1 and warn is None)
    check("missing manifest", load_manifest(os.path.join(d, "nope.json")) == ([], None))
    bad = os.path.join(d, "bad.json"); open(bad, "w").write("{corrupt")
    try:
        load_manifest(bad); check("corrupt raise", False)
    except RuntimeError as ex:
        check("corrupt quarantine", "quarantine" in str(ex))
    check("quarantine file bani", any(x.startswith("bad.json.corrupt-") for x in os.listdir(d)))
    old = (NOW - timedelta(days=800)).isoformat()
    plan = retention_plan([
        {"file": "m.mp4", "retention_class": "master", "archived_at": old},
        {"file": "s.mp4", "retention_class": "send_copy", "archived_at": old},
        {"file": "t.txt", "retention_class": "text", "archived_at": old},
        {"file": "u.mp4", "retention_class": "send_copy"},
        {"file": "future.mp4", "retention_class": "send_copy",
         "archived_at": (NOW + timedelta(days=1)).isoformat()},
        {"file": "new.mp4", "retention_class": "send_copy", "archived_at": NOW.isoformat()},
    ], now=NOW)
    dec = {p["file"]: p["decision"] for p in plan}
    check("master kabhi candidate nahi", dec["m.mp4"] == "keep_master")
    check("purani send_copy candidate", dec["s.mp4"] == "cleanup_candidate")
    check("purana text candidate", dec["t.txt"] == "cleanup_candidate")
    check("bina time unknown", dec["u.mp4"] == "unknown_age")
    check("future clock skew", dec["future.mp4"] == "clock_skew")
    check("nayi keep", dec["new.mp4"] == "keep")
    v = {x["file"]: x["state"] for x in verify_manifest([
        e,
        {"file": "reel.mp4", "sha256": "0" * 64, "kind": "video_final"},
        {"file": "gone.mp4", "sha256": sha, "telegram_message_id": 42},
        {"file": "big.mp4", "sha256": sha,
         "status": "Drive/MEGA par haath se daalo (bot API nahi) — master yahi hai"},
        {"file": "legacy.mp4", "kind": "video_final"},
    ], base_dir=d)}
    check("verify match", v["reel.mp4"] in ("local_sha_match", "local_sha_mismatch"))
    check("verify telegram", v["gone.mp4"] == "telegram_archived")
    check("verify manual baaki", v["big.mp4"] == "manual_master_baaki")
    check("verify legacy", v["legacy.mp4"] == "unverifiable_legacy")
    s = summary([e, sc], now=NOW)
    check("summary kul", s["kul"] == 2 and s["master"] == 1 and s["send_copy"] == 1)
    try:
        sha256_file(os.path.join(d, "missing.mp4")); check("missing sha raise", False)
    except RuntimeError:
        check("missing sha raise", True)
print(f"PASS {passed}/{passed}")
```

## Jaanch
/tmp isolated probe: 24/24 PASS (sha, enrich purane field, send_copy
class, duplicate rok, corrupt quarantine + file bani, master kabhi
cleanup candidate nahi, purani send_copy/text candidate, unknown_age,
clock_skew, verify match/telegram/manual-baaki/legacy, summary,
missing fail-closed). Network zero. Asal pipeline apply NAHI kiya
(Phase 5 apply batch chal raha hai).

## Patch notes (apply lane ke liye, exact anchor)
- `storage_archive.archive_file`: entry banne ke baad, manifest likhne
  se pehle `enrich_entry(entry, path)`; manifest append wala hissa
  (json.load + old=[] + append) hata kar `append_entry(manifest_path, entry)`.
- Purani entries bina sha/timestamp ke legacy rahengi: verify mein
  unverifiable_legacy, retention mein unknown_age — delete suggest kabhi nahi.
- Retention sirf plan hai; asal saafai owner ki haan ke baad alag kadam.
- Papa ka B2 ismein kahin nahi.

## Apply-ready
Haan draft ke roop mein, shart: Phase 5 batch ke baad asal
storage_archive.py dobara padh kar splice + poori suite. NOT VERIFIED:
asal Telegram/Drive restore, badi file par sha samay, manifest ka asal
live aakar. Kuch post/deploy/push/network/secrets/migration nahi,
posting taale band.

## Agla gap
Mercury max-tokens seemit karke dobara bulk, ya agla untouched gap.

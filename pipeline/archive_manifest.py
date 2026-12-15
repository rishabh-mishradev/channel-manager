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

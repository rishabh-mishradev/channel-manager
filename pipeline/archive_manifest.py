"""Archive manifest suraksha — sha/timestamp/retention/verify.
Delete kuch nahi karta — retention sirf plan hai.
Hardening draft (15 Dec 2026): stored retention_class spoof se master
cleanup candidate banta tha, verify base_dir ke bahar ../ padh leta tha,
garbage sha par telegram_archived jhootha bharosa deta tha, append bina
validation duplicate/traversal accept karta tha. Ye splice wahi band
karta hai; public naam/signature/return shape wahi."""
import hashlib, json, math, os, re, tempfile
from datetime import datetime, timezone, timedelta

_SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")

def _norm_sha(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value.lower() if _SHA_RE.match(value) else None

def _entries_list(entries):
    """list/tuple -> list; None -> []; baaki -> None (malformed)."""
    if entries is None:
        return []
    if isinstance(entries, (list, tuple)):
        return list(entries)
    return None

def _check_now(now):
    if now is None:
        return datetime.now(timezone.utc)
    if not isinstance(now, datetime):
        raise RuntimeError("now datetime hona chahiye")
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)

def sha256_file(path):
    if not isinstance(path, str) or "\x00" in path or os.path.islink(path) \
            or not os.path.isfile(path):
        raise RuntimeError("regular file chahiye, symlink nahi")
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def _retention_class(entry):
    # Stored retention_class kabhi trust nahi — spoof se master
    # cleanup candidate ban jata tha. Class status/kind se hi bane.
    status = str(entry.get("status") or "")
    if "haath se daalo" in status:
        return "manual_master"
    if "send-copy" in status:
        return "send_copy"
    if entry.get("kind") == "text":
        return "text"
    return "master"

def enrich_entry(entry, path, now=None):
    if not isinstance(entry, dict):
        raise RuntimeError("entry dict chahiye")
    when = _check_now(now)
    out = dict(entry)
    out["sha256"] = sha256_file(path)
    out["archived_at"] = when.astimezone(timezone.utc).isoformat()
    out["retention_class"] = _retention_class(out)
    return out

def load_manifest(path):
    """(entries, warning). Missing = ([], None). Corrupt = quarantine
    backup + RuntimeError, purani entries kabhi chup-chaap nahi udti."""
    if not isinstance(path, str) or "\x00" in path:
        raise RuntimeError("manifest path string chahiye")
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

def _valid_basename(name):
    return isinstance(name, str) and bool(name) and "\x00" not in name \
        and "/" not in name and "\\" not in name and name not in (".", "..")

def append_entry(manifest_path, entry):
    """Validation + duplicate rok, atomic write. Return (entry, added).
    Bina-sha duplicate (file+kind) ruke; dono sha valid aur alag hon toh
    re-archive upgrade judta hai; sha ek ho toh ruke."""
    if not isinstance(entry, dict):
        raise RuntimeError("entry dict chahiye")
    if not _valid_basename(entry.get("file")):
        raise RuntimeError("file basename-only string chahiye")
    raw_sha = entry.get("sha256")
    sha = _norm_sha(raw_sha)
    if raw_sha is not None and sha is None:
        raise RuntimeError("sha256 64-hex hona chahiye")
    kind = entry.get("kind")
    if kind is not None and not isinstance(kind, str):
        raise RuntimeError("kind string hona chahiye")
    entries, _ = load_manifest(manifest_path)
    for old in entries:
        if old.get("kind") != kind:
            continue
        old_sha = _norm_sha(old.get("sha256"))
        if sha and old_sha == sha:
            return old, False
        if old.get("file") == entry.get("file") and not sha:
            return old, False
    new_entry = dict(entry)
    if sha:
        new_entry["sha256"] = sha
    entries.append(new_entry)
    directory = os.path.dirname(os.path.abspath(manifest_path))
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".manifest-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, manifest_path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass  # C49:CLEANUP
        raise
    return new_entry, True

def _parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def _valid_years(years):
    if isinstance(years, bool) or not isinstance(years, (int, float)):
        return 2
    if not math.isfinite(years) or not (0 < years <= 100):
        return 2
    return years

def retention_plan(entries, now=None, years=2):
    """Sirf plan. Master/manual_master kabhi cleanup candidate nahi.
    years invalid -> safe default 2, crash kabhi nahi."""
    now = _check_now(now)
    cutoff = now - timedelta(days=365 * _valid_years(years))
    rows = _entries_list(entries)
    if rows is None:
        return [{"file": None, "decision": "malformed_entry"}]
    plan = []
    for e in rows:
        if not isinstance(e, dict):
            plan.append({"file": None, "decision": "malformed_entry"}); continue
        cls = _retention_class(e)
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

def _inside_base(base_dir, name):
    """base_dir ke andar ka asal path, warna None. Traversal, absolute,
    symlink-bahar, NUL, non-string base — sab None, file padhi nahi jati."""
    if not isinstance(base_dir, str) or not isinstance(name, str) \
            or "\x00" in base_dir or "\x00" in name or not name:
        return None
    try:
        base_abs = os.path.realpath(base_dir)
        target = os.path.realpath(os.path.join(base_abs, name))
        if os.path.commonpath([base_abs, target]) != base_abs:
            return None
    except (ValueError, OSError):
        return None
    return target

def verify_manifest(entries, base_dir=None):
    """Network zero. Har entry ki haalat."""
    rows = _entries_list(entries)
    if rows is None:
        return [{"file": None, "state": "malformed_entry"}]
    out = []
    for e in rows:
        if not isinstance(e, dict):
            out.append({"file": None, "state": "malformed_entry"}); continue
        name = e.get("file")
        raw_sha = e.get("sha256")
        sha = _norm_sha(raw_sha)
        local = _inside_base(base_dir, name) if base_dir is not None else None
        if base_dir is not None and isinstance(name, str) and name \
                and local is None:
            state = "path_outside_base"
        elif local and os.path.isfile(local) and not os.path.islink(local):
            if sha is None:
                state = "unverifiable_legacy" if raw_sha is None \
                    else "unverifiable_malformed"
            else:
                state = "local_sha_match" if sha256_file(local) == sha \
                    else "local_sha_mismatch"
        elif e.get("telegram_message_id"):
            if sha is not None:
                state = "telegram_archived"
            elif raw_sha is None:
                state = "telegram_archived_legacy"
            else:
                state = "telegram_archived_malformed"
        elif _retention_class(e) == "manual_master":
            state = "manual_master_baaki"
        elif sha is None:
            state = "unverifiable_legacy" if raw_sha is None \
                else "unverifiable_malformed"
        else:
            state = "missing_local"
        out.append({"file": name, "state": state})
    return out

def summary(entries, now=None):
    rows = _entries_list(entries)
    rows = [e for e in rows if isinstance(e, dict)] if rows else []
    plan = retention_plan(rows, now=now)
    verified = verify_manifest(rows)
    return {
        "kul": len(rows),
        "master": sum(1 for p in plan if p.get("retention_class") in ("master", "manual_master")),
        "send_copy": sum(1 for p in plan if p.get("retention_class") == "send_copy"),
        "cleanup_candidate": sum(1 for p in plan if p["decision"] == "cleanup_candidate"),
        "unknown_age": sum(1 for p in plan if p["decision"] == "unknown_age"),
        "manual_baaki": sum(1 for v in verified if v["state"] == "manual_master_baaki"),
        "unverifiable": sum(1 for v in verified
                            if v["state"].endswith(("legacy", "malformed"))),
    }

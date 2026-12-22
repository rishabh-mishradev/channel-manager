# pipeline/storage_cleanup.py
"""Supabase media-temp bucket cleanup — asal delete, sirf plan nahi.

16 Dec 2026: bucket se delete ka code hi nahi tha, retention sirf
plan banta tha, file jama hoti rehti thi. Ab:
- Publish ho chuke post ki bucket copy delete/archive candidate hai
  (asal video channel par ja chuka, bucket copy bekaar hai).
- Test media (test/ prefix ya test- job) retention ke baad hate.
- media_expires_at + grace guzar chuki generation/ file hate,
  lekin jo post abhi Approval/ready hai uski file kabhi nahi.
Dry-run default hai — asal delete sirf execute=True par, jo nightly
mein STORAGE_CLEANUP_EXECUTE=1 flag se aata hai. Kuch asal delete
bina flag ke kabhi nahi hota.
"""
import datetime

_TERMINAL_OK = {"POSTED", "published", "PUBLISHED"}
_KEEP_STATUSES = {"READY", "APPROVED", "MAKING", "SCRIPT", "IDEA",
                  "queued", "running", "done", "rendered", "waiting"}


def _approval_ready_package(item):
    """Reviewable Approval package (nightly gate kasauti) — uski
    file expiry/test/published-copy kisi raaste se delete nahi
    hogi (Rishabh aadesh 22 Dec 21:54)."""
    if not isinstance(item, dict):
        return False
    _ap = item.get("approval_pending")
    _ap_ok = _ap is True or (
        isinstance(_ap, dict)
        and _ap.get("status") == "pending"
        and _ap.get("probe_ok") is True
        and _ap.get("remote_verified") is True
        and _ap.get("package_ready") is True)
    _media = str(item.get("media_url")
                 or item.get("video_url") or "")
    return (item.get("package_ready") is True
            and item.get("remote_verified") is True
            and _ap_ok
            and _media.startswith("https://"))


def _ready_linked_ids(state):
    ids = set()
    if isinstance(state, dict):
        for container in ("posts", "generation_jobs"):
            for item in state.get(container) or []:
                if _approval_ready_package(item):
                    for _k in ("id", "post_id"):
                        if item.get(_k):
                            ids.add(str(item[_k]))
    return ids


def _is_ready_linked(item, ready_ids):
    return _approval_ready_package(item) or bool(
        ({str(item.get("id") or ""),
          str(item.get("post_id") or "")} - {""}) & ready_ids)


def _parse_iso(s):
    try:
        dt = datetime.datetime.fromisoformat(
            str(s).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except Exception:
        return None


def plan_cleanup(state, now=None, test_retention_days=2,
                 expiry_grace_days=7):
    """Delete candidate list banao. State badlo mat, delete mat karo."""
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    elif isinstance(now, str):
        now = _parse_iso(now) or datetime.datetime.now(
            datetime.timezone.utc)
    out = []
    if not isinstance(state, dict):
        return out
    # Final jaanch: song_outputs ke path plan mein aate hi nahi
    # the aur done/rendered hamesha keep tha — bucket bharna
    # pakka tha. READY/APPROVED post ki file kabhi nahi hategi.
    def _paths(item):
        ps = []
        if isinstance(item.get("media_path"), str) \
                and item["media_path"]:
            ps.append(item["media_path"])
        so = item.get("song_outputs")
        if isinstance(so, dict):
            for v in so.values():
                if isinstance(v, dict) and isinstance(
                        v.get("media_path"), str) and v["media_path"]:
                    ps.append(v["media_path"])
        return ps
    ready_ids = _ready_linked_ids(state)
    keep_paths = set()
    for container in ("posts", "generation_jobs"):
        for item in state.get(container) or []:
            if isinstance(item, dict) and (
                    str(item.get("status") or "") in (
                        "READY", "APPROVED")
                    or _is_ready_linked(item, ready_ids)):
                keep_paths.update(_paths(item))
    seen = set()
    for container in ("posts", "generation_jobs"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if _is_ready_linked(item, ready_ids):
                continue
            status = str(item.get("status")
                         or item.get("generation_status") or "")
            posted = (status in _TERMINAL_OK
                      or bool(item.get("posted_url"))
                      or bool(item.get("posted_at")))
            exp = _parse_iso(item.get("media_expires_at"))
            for path in _paths(item):
                if path in seen or path in keep_paths:
                    continue
                is_test = (path.startswith("test/")
                           or str(item.get("id") or "")
                           .startswith("test-"))
                reason = None
                if posted:
                    reason = "published_bucket_copy"
                elif is_test and exp is not None and now > exp + \
                        datetime.timedelta(
                            days=test_retention_days):
                    reason = "test_retention"
                elif (not is_test and status not in (
                        "READY", "APPROVED", "MAKING", "SCRIPT",
                        "IDEA", "queued", "running", "waiting")
                        and exp is not None and now > exp +
                        datetime.timedelta(
                            days=expiry_grace_days)):
                    reason = "expired_retention"
                if reason:
                    seen.add(path)
                    out.append({
                        "bucket": item.get("media_bucket")
                        or "media-temp",
                        "object_path": path,
                        "reason": reason,
                        "item_id": item.get("id"),
                        "container": container,
                    })
    return out


def run_cleanup(state, deleter, execute=False, now=None, **kw):
    """Plan banao; execute=True ho tabhi deleter se asal delete karo.
    Delete safal ho toh state mein nishaan lagao taaki dobara na
    koshish ho aur record saaf rahe."""
    plan = plan_cleanup(state, now=now, **kw)
    result = {"dry_run": not execute, "planned": len(plan),
              "deleted": 0, "failed": [], "plan": plan}
    if not execute:
        return result
    if not callable(deleter):
        result["failed"] = [{"object_path": p["object_path"],
                             "error": "deleter callable nahi hai"}
                            for p in plan]
        return result
    done_paths = set()
    for entry in plan:
        try:
            res = deleter(entry["bucket"], entry["object_path"])
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": type(e).__name__}
        if isinstance(res, dict) and res.get("ok"):
            result["deleted"] += 1
            done_paths.add(entry["object_path"])
        else:
            result["failed"].append({
                "object_path": entry["object_path"],
                "error": str((res or {}).get("error") or "delete fail")[:200]})
    if done_paths and isinstance(state, dict):
        stamp = (now.isoformat() if isinstance(now, datetime.datetime)
                 else datetime.datetime.now(
                     datetime.timezone.utc).isoformat())
        for container in ("posts", "generation_jobs"):
            items = state.get(container)
            if not isinstance(items, list):
                continue
            _ready_ids = _ready_linked_ids(state)
            for item in items:
                if isinstance(item, dict) and \
                        item.get("media_path") in done_paths and \
                        not _is_ready_linked(item, _ready_ids):
                    item["media_deleted_at"] = stamp
                    item["media_url"] = ""
    return result

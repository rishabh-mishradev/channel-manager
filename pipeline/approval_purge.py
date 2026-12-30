# pipeline/approval_purge.py
"""Approval ki kharab media saaf karo — bucket file + card dono.

22 Dec 2026 Rishabh aadesh: Approval mein padi ek bhi media sahi
nahi hai, jahan stored hai wahan se delete karo, faltu space le
rahi hai.

Sach jo iski jad hai: storage_cleanup READY/APPROVED ki file
kabhi nahi hatata tha, aur preview/blocked media ke liye koi
delete raasta hi nahi tha — kharab media bucket mein jamti rahi.

Ye purge sirf Approval-visible item chhuta hai:
- post status READY, ya preview_only media wala post/job,
  ya approval_pending wala item;
- usse juda counterpart (post <-> generation_job) bhi, warna
  sync purani media wapas la dega.
APPROVED/POSTED/published item kabhi nahi chhuta (posting band
hai, published copy ka ilaaj storage_cleanup ke paas hai).

Bucket object asal mein delete hota hai (deleter se), phir state
se media field hat-te hain. Script/title/caption/lyrics/novelty
ledger barkarar — sirf kharab media jati hai, kaam dobara ban
sakta hai. Delete fail ho toh woh item jaisa tha waisa rehta hai
(retry mumkin), jhootha "saaf ho gaya" kabhi nahi.

Dry-run default hai. Asal delete sirf execute=True par, jo
manual workflow (approval-purge.yml) deta hai. Schedule kahin
nahi — bina Rishabh presence kuch apne aap nahi chalega.
"""
import copy
import datetime
import json
import os
import re
import sys
import urllib.parse

_MEDIA_URL_FIELDS = (
    "media_url", "video_url", "audio_url", "thumbnail_url",
    "image_url", "cover_url", "download_url",
)
_MEDIA_PATH_FIELDS = (
    "media_path", "video_path", "audio_path", "thumbnail_path",
    "image_path", "cover_path",
)
_STRIP_FIELDS = _MEDIA_URL_FIELDS + _MEDIA_PATH_FIELDS + (
    "song_outputs", "asset_sha256", "media_sha256", "sha256",
    "media_bytes", "media_expires_at", "package_ready",
    "remote_verified", "approval_ready", "approval_pending",
    "photo_proof", "image_route_proof", "image_route",
    "image_model", "visual_reviews", "audio", "voice",
    "upload_status", "player_checked",
)
_PROTECTED_STATUSES = {"APPROVED", "POSTED", "PUBLISHED",
                       "published", "posted"}
_STORAGE_RE = re.compile(
    r"/storage/v1/object/(?:sign/|public/)?([^/]+)/(.+)$")


def _has_media(item):
    if any(isinstance(item.get(f), str) and item[f].strip()
           for f in _MEDIA_URL_FIELDS + _MEDIA_PATH_FIELDS):
        return True
    so = item.get("song_outputs")
    return isinstance(so, dict) and bool(so)


def _approval_ready_package(item):
    """Reviewable Approval package (nightly gate kasauti) — purge
    kabhi nahi chhuyega (Rishabh aadesh 22 Dec 21:54: jo reel
    approval_ready hui woh gayab na ho)."""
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


def _protected(item):
    status = str(item.get("status") or "")
    gen = str(item.get("generation_status") or "")
    return (status in _PROTECTED_STATUSES
            or gen in _PROTECTED_STATUSES
            or bool(item.get("posted_url"))
            or bool(item.get("posted_at"))
            or bool(item.get("published_url"))
            or bool(item.get("published_at")))


def approval_visible(item):
    """App ke renderApproval jaisa hi sach: READY post, ya
    preview_only media wala card, ya approval_pending."""
    if not isinstance(item, dict) or _protected(item):
        return False
    if item.get("status") == "READY":
        return True
    if item.get("approval_pending"):
        return True
    return item.get("preview_only") is True and _has_media(item)


def _path_from_url(url):
    """Signed/public storage URL se (bucket, object_path).
    URL kabhi print nahi hota — sirf path nikalta hai."""
    if not isinstance(url, str) or not url.strip():
        return None
    try:
        path = urllib.parse.urlparse(url.strip()).path
    except Exception:
        return None
    m = _STORAGE_RE.search(urllib.parse.unquote(path))
    if not m:
        return None
    bucket, obj = m.group(1), m.group(2).strip("/")
    if not bucket or not obj or ".." in obj.split("/"):
        return None
    return bucket, obj


def _item_paths(item):
    """Item ke saare bucket object: (bucket, path) set.
    Sirf generation/ ya test/ prefix — deleter bhi yahi rok
    lagata hai, ajnabi file kabhi nahi udegi."""
    out = set()
    default_bucket = str(item.get("media_bucket") or "media-temp")
    stack = [item]
    seen = set()
    while stack:
        cur = stack.pop()
        if id(cur) in seen:
            continue
        seen.add(id(cur))
        if isinstance(cur, dict):
            for key, val in cur.items():
                if key in ("posted_url", "published_url"):
                    continue
                if isinstance(val, str) and val.strip():
                    if key in _MEDIA_PATH_FIELDS or (
                            key.endswith("_path")
                            and (val.startswith("generation/")
                                 or val.startswith("test/"))):
                        out.add((default_bucket, val.strip()))
                    elif key in _MEDIA_URL_FIELDS or \
                            key.endswith("_url"):
                        got = _path_from_url(val)
                        if got:
                            out.add(got)
                elif isinstance(val, (dict, list)):
                    stack.append(val)
        elif isinstance(cur, list):
            stack.extend(cur)
    return {(b, p) for b, p in out
            if p.startswith("generation/")
            or p.startswith("test/")}


_TS_FIELDS = ("created_at", "generated_at", "finished_at")


def _parse_ts(value):
    """ISO8601 -> aware datetime (naive = UTC). Fail -> None.
    Sirf stdlib — dateutil workflow mein hai hi nahi."""
    if isinstance(value, datetime.datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def _item_ts(item):
    """Media ki umar ka sabse taaza saboot. updated_at NAHI —
    woh har sync par badalta hai, purani media taazi dikhegi.
    Ek bhi field parse na ho -> None."""
    stamps = [t for t in (_parse_ts(item.get(f))
                          for f in _TS_FIELDS) if t]
    return max(stamps) if stamps else None


def _old_enough(item, before):
    """before=None -> purana vyavhaar. before ho toh timestamp
    missing/unparseable = target NAHI (fail-closed: taazi
    media bachana pehle hai)."""
    if before is None:
        return True
    ts = _item_ts(item)
    return ts is not None and ts < before


def plan_purge(state, before=None, include_ready=False):
    """Target item + delete hone wale object ki yojna.
    State badlo mat.

    before (ISO8601/datetime) diya ho toh sirf cutoff se purani
    media target hogi — chal rahe run ki taazi proof-media
    queue hue purge se kabhi nahi udegi. Jude counterpart
    (post <-> job) mein ek bhi taaza/unknown ho toh poora
    group chhod do: dono ek hi bucket object saajha kar sakte
    hain, aur sync purani media wapas la sakta hai."""
    targets = []          # (container, item)
    target_ids = set()
    if not isinstance(state, dict):
        return {"targets": [], "objects": []}
    if before is not None:
        before = _parse_ts(before)
        if before is None:
            raise ValueError(
                "before valid ISO8601 timestamp hona chahiye")
    items = [(c, it) for c in ("posts", "generation_jobs")
             for it in (state.get(c) or [])
             if isinstance(it, dict)]
    # Approval-ready package + juda counterpart hamesha surakshit,
    # cutoff ho ya na ho — uski file/card purge target nahi banegi.
    _ready_ids = set()
    for _c, _it in items:
        if not include_ready and _approval_ready_package(_it):
            for _k in ("id", "post_id"):
                if _it.get(_k):
                    _ready_ids.add(str(_it[_k]))

    def _ready_linked(item):
        if include_ready:
            return False
        return _approval_ready_package(item) or bool(
            ({str(item.get("id") or ""),
              str(item.get("post_id") or "")} - {""})
            & _ready_ids)

    def linked(item):
        ids = {str(item.get("id") or ""),
               str(item.get("post_id") or "")} - {""}
        return [it for _, it in items if it is not item and ids & {
            str(it.get("id") or ""),
            str(it.get("post_id") or "")}]

    for container, item in items:
        if _ready_linked(item):
            continue
        if not approval_visible(item):
            continue
        if not _old_enough(item, before):
            continue
        if before is not None and any(
                _has_media(peer) and not _protected(peer)
                and not _old_enough(peer, before)
                for peer in linked(item)):
            continue  # taaza counterpart — poora group bacha
        targets.append((container, item))
        if item.get("id"):
            target_ids.add(str(item["id"]))
        if item.get("post_id"):
            target_ids.add(str(item["post_id"]))
    # Jude counterpart: READY post ka job / preview job ka post
    # bhi saaf hoga, warna sync media wapas la dega. Cutoff ho
    # toh counterpart bhi purana hona lazmi hai.
    have = {id(it) for _, it in targets}
    for container, item in items:
        if id(item) in have or _protected(item) \
                or _ready_linked(item):
            continue
        ids = {str(item.get("id") or ""),
               str(item.get("post_id") or "")}
        if (ids & target_ids and _has_media(item)
                and _old_enough(item, before)):
            targets.append((container, item))
    objects = set()
    for _, item in targets:
        objects.update(_item_paths(item))
    # Approval-ready reel ki file kisi aur target ke saath saajha
    # ho tab bhi delete nahi hogi.
    for _c, _it in items:
        if _ready_linked(_it):
            objects -= _item_paths(_it)
    return {"targets": targets, "objects": sorted(objects)}


def _strip_item(item, stamp):
    for field in _STRIP_FIELDS:
        item.pop(field, None)
    item["preview_only"] = False
    if item.get("status") == "READY":
        item["status"] = "MAKING"
    gen = str(item.get("generation_status") or "")
    if gen.lower() in ("done", "rendered", "uploaded",
                       "blocked", "qa_failed", "failed") or \
            gen.upper() in ("WAITING_FOR_VOCAL_REVIEW",
                            "QA_FAILED"):
        # Media gayi, kaam dobara banna hai. Purane hafte ke
        # queued job ko nightly khud park karta hai.
        item["generation_status"] = "queued"
    item.pop("generation_error", None)
    item.pop("ready_blocked_wajah", None)
    item["media_deleted_at"] = stamp
    item["media_purged_wajah"] = (
        "Rishabh aadesh 22 Dec: Approval kharab media saaf")


def run_purge(state, deleter, execute=False, now=None,
              before=None, include_ready=False):
    """Plan + (execute ho toh) asal delete + state safai.
    Delete fail wale item ko haath nahi lagta. before ho toh
    sirf cutoff se purani media jayegi; approval_visible_*
    ginati kul dikhne wali media ki hi rahegi (sach), aur
    eligible_remaining batayega kitni purani bachi."""
    plan = plan_purge(state, before=before, include_ready=include_ready)
    result = {
        "dry_run": not execute,
        "targets": len(plan["targets"]),
        "objects": len(plan["objects"]),
        "deleted": 0,
        "failed": [],
        "stripped": 0,
        "eligible_remaining": len(plan["targets"]),
        "cutoff": (before if isinstance(before, str)
                   else before.isoformat()
                   if isinstance(before, datetime.datetime)
                   else None),
        "approval_visible_before": sum(
            1 for c in ("posts", "generation_jobs")
            for it in (state.get(c) or [])
            if isinstance(it, dict) and approval_visible(it))
        if isinstance(state, dict) else 0,
    }
    if not execute:
        return result
    if not callable(deleter):
        result["failed"] = [{"object_path": p,
                             "error": "deleter callable nahi hai"}
                            for _, p in plan["objects"]]
        return result
    deleted = set()
    for bucket, path in plan["objects"]:
        try:
            res = deleter(bucket, path)
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": type(e).__name__}
        if isinstance(res, dict) and res.get("ok"):
            deleted.add((bucket, path))
            result["deleted"] += 1
        else:
            result["failed"].append({
                "object_path": path,
                "error": str((res or {}).get("error")
                             or "delete fail")[:200]})
    stamp = (now.isoformat() if isinstance(now, datetime.datetime)
             else datetime.datetime.now(
                 datetime.timezone.utc).isoformat())
    for _, item in plan["targets"]:
        paths = _item_paths(item)
        if paths and not paths <= deleted:
            continue  # iski file nahi udi — card waisa hi rakho
        _strip_item(item, stamp)
        result["stripped"] += 1
    result["approval_visible_after"] = sum(
        1 for c in ("posts", "generation_jobs")
        for it in (state.get(c) or [])
        if isinstance(it, dict) and approval_visible(it))
    result["eligible_remaining"] = len(
        plan_purge(state, before=before, include_ready=include_ready)["targets"])
    return result


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    execute = "--execute" in argv
    include_ready = "--include-ready" in argv
    before = None
    if "--before" in argv:
        idx = argv.index("--before")
        if idx + 1 >= len(argv) or _parse_ts(argv[idx + 1]) is None:
            print(json.dumps(
                {"ok": False,
                 "error": "--before ko valid ISO8601 chahiye"}))
            return 2
        before = argv[idx + 1]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import supabase_sync
    client = supabase_sync.SupabaseState()
    if not client.ready:
        print(json.dumps({"ok": False,
                          "error": "SUPABASE secrets missing: "
                                   + ",".join(client.missing())}))
        return 2
    state = client.fetch()
    if not isinstance(state, dict) or not state:
        print(json.dumps({"ok": False,
                          "error": "app_state khaali/mila nahi — "
                                   "kuch delete nahi hua"}))
        return 2
    # Backup: delete se pehle ke target card ka record artifact
    # mein jayega (script/caption/lyrics bachein), par signed
    # URL kabhi nahi — woh redact hokar jayenge.
    backup_path = os.environ.get("APPROVAL_PURGE_BACKUP", "")
    if execute and backup_path:
        plan = plan_purge(state, before=before, include_ready=include_ready)
        rows = []
        for container, item in plan["targets"]:
            row = copy.deepcopy(item)
            for field in _MEDIA_URL_FIELDS:
                row.pop(field, None)
            so = row.get("song_outputs")
            if isinstance(so, dict):
                for out in so.values():
                    if isinstance(out, dict):
                        out.pop("media_url", None)
            row["_container"] = container
            rows.append(row)
        with open(backup_path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False)
    result = run_purge(state, client.delete_media,
                       execute=execute, before=before,
                       include_ready=include_ready)
    if execute and result["stripped"]:
        client.upsert(state)
        # A4: read-after-write cache nahi, asal fresh row.
        try:
            fresh = client.fetch(fresh=True)
        except TypeError:
            fresh = client.fetch()
        result["approval_visible_refetch"] = sum(
            1 for c in ("posts", "generation_jobs")
            for it in (fresh.get(c) or [])
            if isinstance(it, dict) and approval_visible(it))
    # Cutoff ho toh taazi media jaanboojh kar bachi hai — ok ka
    # matlab hai purani eligible kuch nahi bacha, kul 0 nahi.
    bacha = (result.get("eligible_remaining", 0) if before
             else result.get("approval_visible_after", 0))
    result["ok"] = not result["failed"] and bacha == 0
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] or not execute else 1


if __name__ == "__main__":
    raise SystemExit(main())

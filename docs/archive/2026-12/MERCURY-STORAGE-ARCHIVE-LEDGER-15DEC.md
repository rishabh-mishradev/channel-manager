# Mercury maximum-mode lane — storage archive ledger gap (15 Dec 2026)

## Sach pehle: Mercury maximum mode is round mein test NAHI ho paya
- Helper default ab `reasoning_effort=high`, `max_completion_tokens=131072` hai (verify kiya).
- Mercury ko bulk prompt asal `pipeline/storage_archive.py` ke saath bheja, jawab mein **HTTP 429 Too Many Requests** aaya. Rate-limit par dobara request nahi bheji (hard stop niyam).
- Isliye "maximum mode se galtiyan kam huin ya nahi" ka is round mein koi saboot nahi hai — na haan, na na. Draft neeche Muse splice hai, Mercury ka likha nahi. Agli Mercury round (limit khulne par) mein yahi tulna karni hogi.

## Gap (asal code par probe se verify)
1. Manifest entry sirf `file/bytes/kind/route/status` — sha256, archived_at, channel/job, retention_until kuch nahi; 2-saal storage niyam ka hisaab rakha hi nahi ja sakta tha.
2. Corrupt manifest JSON chup-chaap `[]` reset karke history overwrite kar deta tha (probe: corrupt file ek entry se badal gayi).
3. Wahi file baar-baar archive = duplicate entry, aur ARCHIVE_ENABLED par har run Telegram re-upload (idempotency nahi).
4. Manifest write non-atomic (`open("w")` + dump) — crash par ledger corrupt.
5. `ARCHIVE_ENABLED=True` (bool) par AttributeError crash; `route_for(size="big")` par TypeError (probe verify).
6. Retention/cleanup planner hi nahi — 2 saal purana kya hai, master vs send-copy, sab free-text status mein ghula tha.

## Draft kya karta hai (asal pipeline apply NAHI, Phase 5 batch chal raha hai)
- Entry mein `sha256` (streaming), `archived_at`, `retention_until` (+2 saal, 29 Feb -> 28 Feb), `channel`/`job_id` (optional kwargs, purane caller bina badle chalte hain), `master_status` (telegram-master / telegram-send-copy-master-pending / route-only / text-supabase / manual-drive-pending / telegram-failed).
- Idempotency: wahi sha + safal master status manifest mein ho toh dobara upload nahi, "already archived" return. Route-only/failed entry baad mein upgrade hoti hai, duplicate nahi banti.
- Corrupt/non-list manifest: fail-closed RuntimeError + `.corrupt-<ts>` quarantine copy, history overwrite kabhi nahi. Missing manifest = nayi shuruaat.
- Atomic manifest write: same-dir temp + flush/fsync + os.replace; symlink manifest refused barkarar.
- Type hardening: ARCHIVE_ENABLED sirf exact "true" string; route_for size non-int/bool/negative = unknown.
- `retention_plan(manifest_path, now=None)`: cleanup candidates + unknown-retention + active ginati; **delete kabhi nahi karta**, owner approval lazmi; retention data na ho toh unknown (auto-delete kabhi nahi).

## Jaanch (offline, asal run)
- /tmp copy par splice, `py_compile` OK, test file neeche — **8/8 PASS**, network zero (opener stub ginati: idempotent dusri baar calls=1 hi raha).
- Cover: sha sahi, leap retention, corrupt fail-closed+quarantine, no-reupload, route-only upgrade, type hardening, telegram failure entry, retention plan delete-nahi, atomic tmp saaf.

## Apply-ready?
Haan draft ke roop mein, sharton ke saath:
- Apply lane mein asal file dobara padh kar splice (Phase 5 batch ke baad), phir poori suite.
- Caller wiring: generation_jobs/reel_factory `channel=`/`job_id=` pass karein (abhi None jayega, todta kuch nahi).
- Purane manifest entries mein sha/retention nahi hai — retention_plan unhe unknown ginenga, delete kabhi nahi; backfill owner faisla.
- Asal Telegram archive/Drive master **NOT VERIFIED** (network band tha); send-copy master ab bhi haath se Drive/MEGA — draft use chhupata nahi, `master-pending` saaf likhta hai.
- Rollback: sirf storage_archive.py purana version; naye manifest fields purana code ignore karta hai.

## Agla gap
Mercury limit khulte hi maximum-mode tulna round (wahi prompt dobara, galti ginati), ya media+audio novelty / Phase 7 apply lane Phase 5 batch ke baad.

Kuch post/deploy/push/network/secrets/migration nahi hua (Mercury 429 ke alawa koi bahari call nahi), posting taale band hain.

## Patch (diff)
```diff
--- pipeline/storage_archive.py	2026-12-15 05:54:28.381438793 +0000
+++ /tmp/mercury-max/work/storage_archive.py	2026-12-15 07:11:00.877321660 +0000
@@ -22,7 +22,9 @@
 symlink upload/manifest, predictable temp, corrupt manifest reset, multipart
 CRLF injection, subprocess injection. Fail closed with RuntimeError.
 """
+import hashlib
 import json
+from datetime import datetime, timezone
 import collections.abc
 import os
 import re
@@ -53,6 +55,8 @@
     ext = os.path.splitext(filename)[1].lower()
     if ext in (".md", ".json", ".txt", ".sql", ".csv"):
         return "text", ROUTES["text"]
+    if isinstance(size_bytes, bool) or not isinstance(size_bytes, int) or size_bytes < 0:
+        size_bytes = None
     if ext in (".mp4", ".mov", ".mp3", ".wav"):
         if size_bytes is not None and size_bytes >= BOT_LIMIT:
             return "assets", ("50MB+ file — master Drive/MEGA; Telegram par "
@@ -369,65 +373,178 @@
     return result
 
 
+def _sha256_file(path):
+    h = hashlib.sha256()
+    with open(path, "rb") as f:
+        for chunk in iter(lambda: f.read(1024 * 1024), b""):
+            h.update(chunk)
+    return h.hexdigest()
+
+
+def _now_iso(now=None):
+    if now is None:
+        dt = datetime.now(timezone.utc)
+    elif isinstance(now, datetime):
+        dt = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
+    elif isinstance(now, str):
+        dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
+        if dt.tzinfo is None:
+            dt = dt.replace(tzinfo=timezone.utc)
+    else:
+        raise RuntimeError("now must be datetime or ISO string")
+    return dt.astimezone(timezone.utc)
+
+
+def _retention_until(dt):
+    try:
+        return dt.replace(year=dt.year + 2)
+    except ValueError:  # 29 Feb -> 28 Feb do saal baad
+        return dt.replace(year=dt.year + 2, day=28)
+
+
+def _load_manifest(manifest_path):
+    """Missing = []; corrupt/non-list = fail closed + quarantine, history
+    kabhi overwrite nahi."""
+    if not os.path.exists(manifest_path):
+        return []
+    try:
+        with open(manifest_path, encoding="utf-8") as f:
+            old = json.load(f)
+    except Exception as e:
+        _quarantine(manifest_path)
+        raise RuntimeError("archive manifest corrupt — history bachane ke "
+                           "liye ruk gaya, quarantine copy bani") from e
+    if not isinstance(old, list):
+        _quarantine(manifest_path)
+        raise RuntimeError("archive manifest list nahi hai — ruk gaya")
+    return old
+
+
+def _quarantine(manifest_path):
+    try:
+        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
+        dst = f"{manifest_path}.corrupt-{stamp}"
+        with open(manifest_path, "rb") as src, open(dst, "xb") as out:
+            out.write(src.read())
+    except OSError:
+        pass
+
+
+def _write_manifest(manifest_path, entries):
+    d = os.path.dirname(os.path.abspath(manifest_path)) or "."
+    fd, tmp = tempfile.mkstemp(prefix=".archive-manifest-", suffix=".tmp", dir=d)
+    try:
+        with os.fdopen(fd, "w", encoding="utf-8") as f:
+            json.dump(entries, f, ensure_ascii=False, indent=2)
+            f.flush(); os.fsync(f.fileno())
+        os.replace(tmp, manifest_path)
+    except Exception:
+        try: os.unlink(tmp)
+        except OSError: pass
+        raise
+
+
+_SUCCESS_MASTER = ("telegram-master", "telegram-send-copy-master-pending")
+
+
+def retention_plan(manifest_path, now=None):
+    """2-saal cleanup CANDIDATES sirf list karta hai — delete kabhi nahi,
+    owner approval lazmi. Retention data na ho toh unknown (auto-delete
+    kabhi nahi)."""
+    if not isinstance(manifest_path, str) or os.path.islink(manifest_path):
+        raise RuntimeError("manifest_path string aur non-symlink chahiye")
+    entries = _load_manifest(manifest_path)
+    cutoff = _now_iso(now)
+    due, unknown, active = [], [], 0
+    for e in entries:
+        until = e.get("retention_until") if isinstance(e, dict) else None
+        try:
+            until_dt = _now_iso(until) if isinstance(until, str) else None
+        except Exception:
+            until_dt = None
+        if until_dt is None:
+            unknown.append(e)
+        elif until_dt <= cutoff:
+            due.append(e)
+        else:
+            active += 1
+    return {"cleanup_candidates": due, "unknown_retention": unknown,
+            "active_count": active, "total": len(entries),
+            "deletes_anything": False,
+            "note": "owner approval bina kuch delete nahi hoga"}
+
+
 def archive_file(path, caption="", manifest_path=None, env=None,
-                 opener=None):
-    """Hybrid storage asal kadam: route tay + Telegram archive (taala
-    khula ho toh) + manifest entry. Drive/MEGA par bot-API nahi hai
-    isliye wahan haath se daalna saaf likha jayega, jhootha 'uploaded'
-    nahi. Papa B2 kabhi nahi. ARCHIVE_ENABLED=true ke bina sirf
-    manifest/route, network bilkul nahi."""
+                 opener=None, channel=None, job_id=None, now=None):
+    """Hybrid storage asal kadam + bharosemand ledger: sha256 identity,
+    archived_at/retention_until (2 saal), idempotent (wahi sha dobara
+    upload nahi), corrupt manifest fail-closed, atomic manifest write.
+    ARCHIVE_ENABLED sirf exact 'true' string se khulta hai."""
     if env is None:
         env = os.environ
     if not isinstance(env, collections.abc.Mapping):
         env = {}
-    # Path checks
     path = _safe_path(path)
     size = os.path.getsize(path)
     kind, route = route_for(path, size)
+    enabled_raw = env.get("ARCHIVE_ENABLED", "")
+    enabled = isinstance(enabled_raw, str) and enabled_raw.strip().lower() == "true"
+    sha = _sha256_file(path)
+    entries = []
+    if manifest_path:
+        if not isinstance(manifest_path, str):
+            raise RuntimeError("manifest_path must be a string")
+        if os.path.islink(manifest_path):
+            raise RuntimeError("manifest_path cannot be a symlink")
+        mp_abs = os.path.abspath(manifest_path)
+        if "\\" in mp_abs or ".." in mp_abs.split(os.sep):
+            raise RuntimeError("manifest path traversal")
+        entries = _load_manifest(mp_abs)
+        for old in entries:
+            if (isinstance(old, dict) and old.get("sha256") == sha
+                    and old.get("master_status") in _SUCCESS_MASTER):
+                out = dict(old)
+                out["status"] = "already archived (wahi sha, dobara upload nahi)"
+                return out
+    dt = _now_iso(now)
     entry = {"file": os.path.basename(path), "bytes": size, "kind": kind,
-             "route": route, "status": "route-only (ARCHIVE_ENABLED band)"}
-    if env.get("ARCHIVE_ENABLED", "").strip().lower() == "true":
+             "route": route, "sha256": sha,
+             "archived_at": dt.isoformat(),
+             "retention_until": _retention_until(dt).isoformat(),
+             "channel": channel if isinstance(channel, str) else None,
+             "job_id": job_id if isinstance(job_id, str) else None,
+             "master_status": "route-only",
+             "status": "route-only (ARCHIVE_ENABLED band)"}
+    if enabled:
         ext = os.path.splitext(path)[1].lower()
-        if kind == "video_final" or (kind == "assets"
-                                     and ext in (".mp4", ".mov")):
+        if kind == "video_final" or (kind == "assets" and ext in (".mp4", ".mov")):
             try:
-                res = telegram_archive(path, caption, env=env,
-                                       opener=opener)
-                entry["status"] = ("telegram send-copy ho gayi (master "
-                                   "Drive/MEGA par)" if res.get("send_copy")
-                                   else "telegram-archive ho gaya")
-                entry["telegram_message_id"] = (
-                    res.get("result") or {}).get("message_id")
+                res = telegram_archive(path, caption, env=env, opener=opener)
+                if res.get("send_copy"):
+                    entry["master_status"] = "telegram-send-copy-master-pending"
+                    entry["status"] = "telegram send-copy ho gayi (master Drive/MEGA par)"
+                else:
+                    entry["master_status"] = "telegram-master"
+                    entry["status"] = "telegram-archive ho gaya"
+                entry["telegram_message_id"] = (res.get("result") or {}).get("message_id")
             except Exception as e:
+                entry["master_status"] = "telegram-failed"
                 entry["status"] = f"telegram fail: {e}"[:300]
         elif kind == "text":
+            entry["master_status"] = "text-supabase"
             entry["status"] = "Supabase sync app se hota hai (text/logs)"
         else:
+            entry["master_status"] = "manual-drive-pending"
             entry["status"] = "Drive/MEGA par haath se daalo (bot API nahi) — master yahi hai"
     if manifest_path:
-        # Validate manifest path: must be string, existing file or creatable, no symlink
-        if not isinstance(manifest_path, str):
-            raise RuntimeError("manifest_path must be a string")
-        if os.path.islink(manifest_path):
-            raise RuntimeError("manifest_path cannot be a symlink")
-        # Ensure directory exists? Not required but avoid path traversal
-        mp_abs = os.path.abspath(manifest_path)
-        # Sanitize: no backslash, no '..' components
-        if "\\" in mp_abs or ".." in mp_abs.split(os.sep):
-            raise RuntimeError("manifest path traversal")
-        try:
-            with open(mp_abs, encoding="utf-8") as f:
-                old = json.load(f)
-            if not isinstance(old, list):
-                old = []
-        except Exception:
-            old = []
-        old.append(entry)
-        with open(mp_abs, "w", encoding="utf-8") as f:
-            json.dump(old, f, ensure_ascii=False, indent=2)
+        # route-only purani entry wahi sha par upgrade hoti hai, duplicate nahi
+        entries = [e for e in entries
+                   if not (isinstance(e, dict) and e.get("sha256") == sha
+                           and e.get("master_status") in ("route-only", "telegram-failed", "manual-drive-pending"))]
+        entries.append(entry)
+        _write_manifest(mp_abs, entries)
     return entry
 
-
 if __name__ == "__main__":
     import sys
     for p in sys.argv[1:]:
```

## Test file (pipeline/tests/test_storage_archive_ledger.py ke roop mein)
```python
import hashlib, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storage_archive as s

ENV = {"ARCHIVE_ENABLED": "true", "TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}

class Ledger(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.p = os.path.join(self.d, "a.mp4")
        open(self.p, "wb").write(b"video-bytes"); self.m = os.path.join(self.d, "man.json")
        self.calls = 0
    def opener(self, url, body, headers):
        self.calls += 1
        return {"ok": True, "result": {"message_id": 42}}
    def test_sha_and_retention_leap(self):
        e = s.archive_file(self.p, manifest_path=self.m, env={}, now="2028-02-29T00:00:00Z",
                           channel="snap", job_id="j1")
        self.assertEqual(e["sha256"], hashlib.sha256(b"video-bytes").hexdigest())
        self.assertTrue(e["retention_until"].startswith("2030-02-28"))
        self.assertEqual((e["channel"], e["job_id"]), ("snap", "j1"))
    def test_corrupt_manifest_fail_closed(self):
        open(self.m, "w").write("{corrupt")
        with self.assertRaises(RuntimeError):
            s.archive_file(self.p, manifest_path=self.m, env={})
        self.assertEqual(open(self.m).read(), "{corrupt")
        self.assertTrue(any(".corrupt-" in x for x in os.listdir(self.d)))
    def test_idempotent_no_reupload(self):
        s.archive_file(self.p, manifest_path=self.m, env=ENV, opener=self.opener)
        e = s.archive_file(self.p, manifest_path=self.m, env=ENV, opener=self.opener)
        self.assertEqual(self.calls, 1); self.assertIn("already archived", e["status"])
        self.assertEqual(len(json.load(open(self.m))), 1)
    def test_route_only_upgrade_no_duplicate(self):
        s.archive_file(self.p, manifest_path=self.m, env={})
        e = s.archive_file(self.p, manifest_path=self.m, env=ENV, opener=self.opener)
        self.assertEqual(e["master_status"], "telegram-master")
        self.assertEqual(len(json.load(open(self.m))), 1)
    def test_type_hardening(self):
        e = s.archive_file(self.p, env={"ARCHIVE_ENABLED": True})
        self.assertEqual(e["master_status"], "route-only")
        self.assertEqual(s.route_for("a.mp4", "big")[0], "video_final")
        self.assertEqual(s.route_for("a.mp4", True)[0], "video_final")
        self.assertEqual(s.route_for("a.mp4", -5)[0], "video_final")
    def test_telegram_failure_entry(self):
        def bad(url, body, headers): return {"ok": False, "description": "nope"}
        e = s.archive_file(self.p, manifest_path=self.m, env=ENV, opener=bad)
        self.assertEqual(e["master_status"], "telegram-failed")
    def test_retention_plan_never_deletes(self):
        s.archive_file(self.p, manifest_path=self.m, env={}, now="2026-01-01T00:00:00Z")
        entries = json.load(open(self.m)); entries.append({"file": "old.mp4"})
        json.dump(entries, open(self.m, "w"))
        plan = s.retention_plan(self.m, now="2029-01-01T00:00:00Z")
        self.assertEqual(len(plan["cleanup_candidates"]), 1)
        self.assertEqual(len(plan["unknown_retention"]), 1)
        self.assertFalse(plan["deletes_anything"])
        self.assertTrue(os.path.exists(self.p))
    def test_atomic_no_tmp_left(self):
        s.archive_file(self.p, manifest_path=self.m, env={})
        self.assertFalse(any(x.endswith(".tmp") for x in os.listdir(self.d)))

if __name__ == "__main__":
    unittest.main(verbosity=2)
```

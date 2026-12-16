## Verdicts + Patches

### Defect 7 — guardrails ledger robustness

**(a) REAL** — `PublishLedger.__init__` does `self.data = json.load(f)` with no try/except; a corrupt/truncated file raises `JSONDecodeError`, and valid JSON missing `counts`/`log` causes later `KeyError` in `count_today`/`record_publish`.  
Fix: **fail-closed** — quarantine the bad file to a timestamped `.bak`, set a `corrupt` flag, make `can_publish` return `ok=False` and `record_publish` raise. Counts are never reset to zero, so the daily cap cannot be bypassed by corruption.

**(b) REAL** — `tmp = os.path.join(directory, f".{os.path.basename(self.path)}.tmp")` is a fixed name; two concurrent writers collide. Added `tempfile.mkstemp` uniqueness, `try/except BaseException` cleanup, and a directory `os.fsync` after `os.replace` (correct on Linux).

**(c) REAL** — if `_save` raises after the in-memory increment, memory and disk diverge. Fixed by snapshotting previous counts/log length and rolling back before re-raising.

---

### Guardrails corrected code

```python
import datetime, json, os, tempfile, time
from brand_bible import channel_brand

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def _today_ist(now=None):
    now = now or datetime.datetime.now(IST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    return now.astimezone(IST).date().isoformat()

def kill_switch_on(kill_file=None, env=None):
    env = env if env is not None else os.environ
    if str(env.get("PUBLISH_KILL_SWITCH", "")).strip() in ("1", "true", "yes"):
        return True, "env PUBLISH_KILL_SWITCH on hai"
    kf = kill_file or env.get("PUBLISH_KILL_FILE")
    if kf and os.path.exists(kf):
        return True, f"kill file maujood hai: {kf}"
    return False, ""

class PublishLedger:
    def __init__(self, path):
        self.path = path
        self.corrupt = False
        self.data = {"counts": {}, "log": []}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    loaded = json.load(f)
                if not isinstance(loaded, dict):
                    raise ValueError("ledger root is not a dict")
                if not isinstance(loaded.get("counts"), dict):
                    raise ValueError("ledger 'counts' is not a dict")
                if not isinstance(loaded.get("log"), list):
                    raise ValueError("ledger 'log' is not a list")
                self.data = loaded
            except (json.JSONDecodeError, OSError, ValueError) as exc:
                self.corrupt = True
                self._corrupt_reason = str(exc)
                self._corrupt_backup = f"{path}.corrupt.{int(time.time())}.bak"
                try:
                    os.replace(path, self._corrupt_backup)
                except OSError:
                    pass
    def _save(self):
        # Unique tmp (mkstemp) + cleanup on failure + directory fsync.
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        base = os.path.basename(self.path)
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=f".{base}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            dirfd = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    def count_today(self, channel, platform, now=None):
        return self.data["counts"].get(f"{_today_ist(now)}:{channel}:{platform}", 0)
    def can_publish(self, channel, platform, approved=False, kill_file=None,
                    env=None, now=None):
        reasons = []
        if self.corrupt:
            reasons.append(
                "LEDGER CORRUPT: ledger file damaged, quarantined to "
                f"{self._corrupt_backup}; publish blocked until ledger repaired")
            return {"ok": False, "reasons": reasons,
                    "used_today": None, "cap": None,
                    "date_ist": _today_ist(now)}
        killed, why = kill_switch_on(kill_file, env)
        if killed:
            reasons.append(f"KILL SWITCH: {why}")
        cap = channel_brand(channel).get("daily_cap", {}).get(platform)
        used = self.count_today(channel, platform, now)
        if cap is not None and used >= cap:
            reasons.append(f"daily cap poora: {channel}/{platform} {used}/{cap} (IST)")
        if not approved:
            reasons.append("Rishabh ki haan (approval) nahi mili — publish band")
        return {"ok": not reasons, "reasons": reasons,
                "used_today": used, "cap": cap, "date_ist": _today_ist(now)}
    def record_publish(self, channel, platform, title="", now=None):
        if self.corrupt:
            raise RuntimeError(
                "PublishLedger corrupt; refusing to record publish (fail-closed)")
        key = f"{_today_ist(now)}:{channel}:{platform}"
        new_count = self.data["counts"].get(key, 0) + 1
        entry = {"date_ist": _today_ist(now), "channel": channel,
                 "platform": platform, "title": title}
        prev_counts = self.data["counts"].copy()
        prev_log_len = len(self.data["log"])
        try:
            self.data["counts"][key] = new_count
            self.data["log"].append(entry)
            self._save()
        except BaseException:
            self.data["counts"] = prev_counts
            self.data["log"] = self.data["log"][:prev_log_len]
            raise
        return new_count
```

---

### Defect 3 — RamTech gate

**(d) REAL** — `if not scan["ok"] and not item.get("privacy_masked"):` trusts the flag alone; `privacy_masked=True` passes with raw PII still present. Fix: stop trusting the flag; scan **each field individually** and block if any raw PII is found anywhere in the scanned fields. A genuinely masked field passes because the `•••masked•••` replacement does not match the regexes.

**(e) REAL** — only `title/script/caption/description/topic` scanned. Extended scan set: `hook_line`, `cta`, `thumbnail_title`, `on_screen_text`, `lyrics`, `lines` (list fields joined into one string). Chosen because they are user-visible creative fields plausibly present on an item; no helper functions invented — list handling is inlined.

**(f) REAL** — `if (item.get("channel") or "") != "ramtech":` and caller `if _ch == "ramtech":` are exact matches; `"RamTech"`/`" ramtech "` bypass. Fix with `.strip().lower()` in both `gate()` and the caller. Exact caller lines shown below.

**(g) REAL** — caller has no try/except around `import ramtech_p0` / `gate()`. Fix per-job fail-closed: on any exception, mark this job blocked via the same `supabase_sync.apply_job_result` + `summary.append` pattern, then `continue`.

---

### RamTech gate corrected code

```python
def gate(item):
    """RamTech job chalega ya HOLD. Wapas {ok, status, wajah}."""
    if (item.get("channel") or "").strip().lower() != "ramtech":
        return {"ok": True}
    _SCAN = ("title", "script", "caption", "description", "topic",
             "hook_line", "cta", "thumbnail_title", "on_screen_text",
             "lyrics", "lines")
    parts = []
    for k in _SCAN:
        v = item.get(k)
        if isinstance(v, list):
            v = " ".join(str(x) for x in v if x is not None)
        parts.append(str(v or ""))
    blob = " ".join(parts)
    if CLAIM_72.search(blob):
        return {"ok": False, "status": "blocked",
                "wajah": "72 ghante ka daava band hai — line badlo"}
    privacy_hits = []
    for k in _SCAN:
        v = item.get(k)
        if isinstance(v, list):
            v = " ".join(str(x) for x in v if x is not None)
        r = privacy_scan(v)
        if not r["ok"]:
            privacy_hits.extend(f"{k}:{h}" for h in r["hits"])
    if privacy_hits:
        return {"ok": False, "status": "blocked",
                "wajah": "privacy masking gate: "
                         + ",".join(privacy_hits)
                         + " dikh raha hai — mask karke privacy_masked=true karo"}
    real = bool(item.get("real_demo") or item.get("screenshot")
                or item.get("screen_record")
                or str(item.get("visual_source") or "").lower()
                in ("real", "screenshot", "screen_record", "live_demo"))
    if not real:
        return {"ok": False, "status": "hold",
                "wajah": "mockup sirf CONCEPT hai — HOLD, asal "
                         "screenshot/screen-record mile tabhi READY"}
    return {"ok": True}
```

---

### Caller patch (lines 818–842 in `generation_jobs.py`)

Replace the whole `if _ch == "ramtech":` block with:

```python
        # RamTech P0 gate: 72h daava / privacy / mockup-HOLD
        if (_ch or "").strip().lower() == "ramtech":
            try:
                import ramtech_p0 as _rp
                _g = _rp.gate(item)
            except Exception as _exc:
                _st = "blocked"  # fail-closed per-job; others continue
                supabase_sync.apply_job_result(state, item.get("id"), {
                    "generation_status": _st, "kind": kind,
                    "generation_error": f"ramtech gate failed: {_exc}",
                    "generation_note": "gate-error"})
                summary.append({"id": item.get("id"),
                    "container": entry["container"], "channel": _ch,
                    "kind": kind, "generation_status": _st,
                    "generation_lifecycle": "blocked", "media_url": "",
                    "thumbnail_url": "", "artifact": "", "route": "",
                    "error": f"ramtech gate failed: {_exc}",
                    "media_note": "", "note": "ramtech-p0 gate-error"})
                continue
            if not _g["ok"]:
                _st = "blocked"  # hold bhi blocked lifecycle, wajah saaf
                supabase_sync.apply_job_result(state, item.get("id"), {
                    "generation_status": _st, "kind": kind,
                    "generation_error": _g["wajah"],
                    "generation_note": "HOLD concept" if _g.get("status")=="hold" else "gate"})
                summary.append({"id": item.get("id"),
                    "container": entry["container"], "channel": _ch,
                    "kind": kind, "generation_status": _st,
                    "generation_lifecycle": "blocked", "media_url": "",
                    "thumbnail_url": "", "artifact": "", "route": "",
                    "error": _g["wajah"], "media_note": "", "note": "ramtech-p0 gate"})
                continue
```

Also update the earlier exact-match at line ~722 the same way: `if (_ch or "").strip().lower() == "ramtech":` (that pre-gate check is outside the shown excerpt, but the same normalization must be applied there).

---

## Plain-assert test sketches (flat imports, run from `pipeline/`)

```python
# test_guardrails_defect7.py
import json, os, tempfile
import guardrails

def test_corrupt_ledger_fails_closed():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "ledger.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write("{not valid json")
    led = guardrails.PublishLedger(p)
    assert led.corrupt
    res = led.can_publish("ramtech", "ig", approved=True)
    assert res["ok"] is False
    assert any("CORRUPT" in r for r in res["reasons"])
    try:
        led.record_publish("ramtech", "ig")
        assert False, "record_publish should raise on corrupt ledger"
    except RuntimeError:
        pass
    baks = [x for x in os.listdir(d) if ".corrupt." in x]
    assert baks, "corrupt ledger should be quarantined"

def test_valid_ledger_roundtrip():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "ledger.json")
    led = guardrails.PublishLedger(p)
    n = led.record_publish("ramtech", "ig", now=guardrails._today_ist())
    assert n == 1
    led2 = guardrails.PublishLedger(p)
    assert led2.count_today("ramtech", "ig") == 1
    led2.record_publish("ramtech", "ig")
    assert led2.count_today("ramtech", "ig") == 2
    tmps = [x for x in os.listdir(d) if x.endswith(".tmp")]
    assert not tmps, "no leftover tmp files"
```

```python
# test_ramtech_defect3.py
import ramtech_p0 as rp

def test_channel_variant_normalized():
    for ch in ("ramtech", "RamTech", " RAMTECH ", "ramtech "):
        assert rp.gate({"channel": ch, "script": "hello",
                        "real_demo": True})["ok"] is True

def test_non_ramtech_bypasses():
    item = {"channel": "other", "script": "call 9876543210",
            "real_demo": True}
    assert rp.gate(item)["ok"] is True

def test_privacy_flag_alone_not_enough():
    item = {"channel": "ramtech",
            "script": "email foo@bar.com, phone 9876543210",
            "privacy_masked": True,
            "real_demo": True}
    res = rp.gate(item)
    assert res["ok"] is False
    assert res["status"] == "blocked"
    assert "privacy" in res["wajah"].lower()

def test_masked_text_passes():
    item = {"channel": "ramtech",
            "script": "email •••masked•••, phone •••masked•••",
            "privacy_masked": True,
            "real_demo": True}
    assert rp.gate(item)["ok"] is True

def test_list_fields_scanned():
    item = {"channel": "ramtech",
            "lyrics": ["my phone is 9876543210", "normal line"],
            "real_demo": True}
    res = rp.gate(item)
    assert res["ok"] is False
    assert "lyrics" in res["wajah"]

def test_hook_and_cta_scanned():
    item = {"channel": "ramtech",
            "hook_line": "call 9876543210 now",
            "real_demo": True}
    res = rp.gate(item)
    assert res["ok"] is False
    assert "hook_line" in res["wajah"]
```

---

## Remaining risks

- **Cross-process lost update in ledger**: unique tmp files fix tmp collisions, but two processes can still read the same `counts`, both write count+1, and one increment is lost. This is a read-modify-write race beyond the scope of `_save`; a file lock or DB would be needed for true cross-process atomicity.
- **Directory fsync** is correct on Linux local filesystems; on NFS/network mounts it may not guarantee durability.
- **Quarantine race**: if two processes detect corruption simultaneously, one `os.replace` may fail (the file is already moved); handled by `except OSError: pass`, and both still fail-closed.
- **Gate field list** is a best-effort extension; any future user-visible field not in `_SCAN` remains unscanned.
- **Caller catch**: `except Exception` around import/gate does not protect against exceptions raised inside `supabase_sync.apply_job_result` itself (e.g., DB outage), which would still crash the run.
- **`gate()` ignores `privacy_masked` entirely**: the flag is now decorative for gating; it still appears in the guidance message. This is intentional to prevent fail-open trust.
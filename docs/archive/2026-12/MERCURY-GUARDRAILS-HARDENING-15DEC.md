# MERCURY — Guardrails semantic hardening (15 Dec 2026, draft, apply NAHI)

## Gap (probe se sabit, untouched, repeat nahi)
- counts key malformed (`2026-12-20:snap:youtube ` trailing space, `SNAP` uppercase, `:extra`, `junk`) par ledger broken NAHI hota tha, count_today=0, can_publish ok=True cap=2 — purana count ghayab, daily cap bypass.
- kill_switch_on(kill_file=123/list) aur env PUBLISH_KILL_FILE galat type par (False,"") fail-open.
- Do PublishLedger ek hi file par record_publish -> final count 1, ek log ghayab (concurrent lost update, cap race).
- record_publish title mein secret-jaisa lamba token verbatim ledger mein store; log entry sirf dict check (`{"x":"y"*100000}` accept).

## Mercury rounds (low, max 65536, ek-ek call, kul 93,109 token)
- R1 (66,374): khaali, reasoning budget, 0 char.
- R2 (5,994): module zyadatar sahi; chook — calendar date 2026-13-40 accept, fresh-reload par lock leak, log validation kamzor, email/phone scrub nahi.
- Corrected R3 (20,741): sab theek; test Muse test-splice se likha.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test 8/8 PASS (brand_bible overlay stub cap=2; asal brand_bible overlay mein dependency adhoori thi, draft ki galti nahi).
- Probe: malformed/invalid-date key broken+SENTINEL, valid ledger cap band, kill galat type fail-closed, concurrent count 2 log 2 lock saaf, title email/phone/token/bidi redact, corrupt reload par lock release.

## Apply-ready
Poori file replacement `pipeline/guardrails.py` + naya test `pipeline/tests/test_guardrails_hardening_15dec.py`, phir poori suite Windows laptop samet. API/signatures wahi.

## Behaviour badlav owner ko batana hai
- Kharab counts key/log entry wala purana ledger broken/quarantine hoga, cap reset nahi hoga — sahi ledger waisa chalega.
- Kill file galat type = kill switch ON (fail-closed).
- record_publish lockfile `<ledger>.lock` banayega, 10s timeout par fail-closed error, 300s purana stale lock todega.
- Title mein email/phone/lamba token [REDACTED] hoga.
- record_publish cap se upar bhi sach record karta rahega (semantics nahi badla).

NOT VERIFIED: asal multi-process race, Windows lock behaviour, live ledger shape. Koi post/deploy/push/network/secrets/migration nahi, posting taale band.

## Draft module — pipeline/guardrails.py
```python
"""#31 Daily cap + kill switch + approval lock — publish ka darwaza."""

import collections.abc
import datetime
import json
import os
import re
import tempfile
import time
import unicodedata

from brand_bible import channel_brand

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

VALID_CHANNELS = ("snap", "ramtech", "editing")
VALID_PLATFORMS = ("youtube", "instagram")
SENTINEL = 10**9
MAX_LOG_SIZE = 1000
MAX_TITLE_LEN = 300
MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_COUNTS_KEYS = 10000
MAX_COUNT_VALUE = 10**9
LOCK_TIMEOUT = 10
LOCK_STALE_AFTER = 300

KILL_ON_VALUES = ("1", "true", "yes", "on")

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_LONG_TOKEN_RE = re.compile(r"\b[A-Za-z0-9_\-]{40,}\b")
_SECRET_RE = re.compile(r"\b(?:[A-Za-z0-9+/]{40,}={0,2})\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?91[\s-]?)?\d{10,}(?!\w)")


def _today_ist(now=None):
    """Return today's date in IST as ISO string.

    Naive datetimes are assumed to be IST; aware ones are converted.
    Malformed values (str, int, etc.) raise ValueError.
    """
    if now is None:
        now = datetime.datetime.now(IST)
    if not isinstance(now, datetime.datetime):
        raise ValueError("now must be a datetime instance")
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    return now.astimezone(IST).date().isoformat()


def _valid_iso_date(s):
    """Return True if s is a valid ISO date string (real calendar date)."""
    if not isinstance(s, str):
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def _valid_count_key(key):
    """Validate a counts key format and date."""
    if not isinstance(key, str):
        return False
    m = re.fullmatch(
        r"(\d{4}-\d{2}-\d{2}):(snap|ramtech|editing):(youtube|instagram)",
        key)
    if not m:
        return False
    return _valid_iso_date(m.group(1))


def _valid_log_entry(entry):
    """Validate a log entry exactly like __init__ does."""
    if not isinstance(entry, dict):
        return False
    if set(entry.keys()) != {"date_ist", "channel", "platform", "title"}:
        return False
    d = entry.get("date_ist")
    ch = entry.get("channel")
    pl = entry.get("platform")
    ti = entry.get("title")
    if not isinstance(d, str) or not _valid_iso_date(d):
        return False
    if ch not in VALID_CHANNELS or pl not in VALID_PLATFORMS:
        return False
    if not isinstance(ti, str) or len(ti) > MAX_TITLE_LEN:
        return False
    return True


def kill_switch_on(kill_file=None, env=None):
    """Check whether the kill switch is active (fail-closed).

    Returns (bool, reason). If the switch is on, the reason is generic and
    does not expose the underlying file path.
    """
    if env is None:
        env = os.environ
    if not isinstance(env, collections.abc.Mapping):
        env = {}

    sw = env.get("PUBLISH_KILL_SWITCH", "")
    if isinstance(sw, str):
        stripped = sw.strip().lower()
        if stripped in KILL_ON_VALUES:
            return True, "kill switch enabled via env"
        if stripped:
            return True, "kill switch unrecognized value (fail-closed)"
    elif sw is not None and sw != "":
        return True, "kill switch unrecognized value (fail-closed)"

    kf = kill_file if kill_file is not None else env.get("PUBLISH_KILL_FILE")
    if kf is not None:
        if isinstance(kf, str):
            if kf.strip():
                try:
                    if os.path.exists(kf.strip()):
                        return True, "kill file present"
                except Exception:
                    return True, "kill file existence check failed"
        else:
            return True, "kill file invalid type (fail-closed)"

    return False, ""


class PublishLedger:
    """Stores daily publish counts and log, with fail-closed validation."""

    def __init__(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError("path must be a non-blank string")
        self.path = path
        self.broken = False
        self.corrupt = False
        self.data = {"counts": {}, "log": []}

        if os.path.islink(path):
            self._mark_broken()
            return

        if not os.path.exists(path):
            return

        if not os.path.isfile(path):
            self._mark_broken()
            return

        try:
            if os.path.getsize(path) > MAX_FILE_SIZE:
                self._mark_broken()
                return
        except OSError:
            self._mark_broken()
            return

        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            self._mark_broken()
            return

        if not isinstance(data, dict):
            self._mark_broken()
            return

        counts = data.get("counts")
        log = data.get("log")

        if not isinstance(counts, dict):
            self._mark_broken()
            return

        if len(counts) > MAX_COUNTS_KEYS:
            self._mark_broken()
            return

        for key, val in counts.items():
            if not _valid_count_key(key):
                self._mark_broken()
                return
            if isinstance(val, bool) or not isinstance(val, int):
                self._mark_broken()
                return
            if val < 0 or val > MAX_COUNT_VALUE:
                self._mark_broken()
                return

        if not isinstance(log, list):
            self._mark_broken()
            return

        if len(log) > MAX_LOG_SIZE:
            self._mark_broken()
            return

        for entry in log:
            if not _valid_log_entry(entry):
                self._mark_broken()
                return

        self.data = data

    def _mark_broken(self):
        self.broken = True
        self.corrupt = True
        try:
            if os.path.isfile(self.path) and not os.path.islink(self.path):
                os.replace(self.path, f"{self.path}.corrupt.{int(time.time())}.bak")
        except OSError:
            pass

    def _save(self):
        """Atomically write ledger to disk.

        Uses tempfile.mkstemp + fsync + os.replace. Refuses to write
        through a symlink; cleans up temp file on failure.
        """
        if os.path.islink(self.path):
            raise PermissionError("refusing to write through symlink")

        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)

        fd, tmp_path = tempfile.mkstemp(
            dir=directory, prefix=".ledger-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def count_today(self, channel, platform, now=None):
        """Return count for channel+platform today.

        Returns SENTINEL (10**9) on broken ledger, invalid channel/platform,
        malformed now, or malformed stored count. Missing key -> 0.
        """
        if self.broken:
            return SENTINEL
        try:
            if channel not in VALID_CHANNELS or platform not in VALID_PLATFORMS:
                return SENTINEL
        except TypeError:
            return SENTINEL
        try:
            key = f"{_today_ist(now)}:{channel}:{platform}"
        except ValueError:
            return SENTINEL

        val = self.data["counts"].get(key)
        if val is None:
            return 0
        if isinstance(val, bool) or not isinstance(val, int) or val < 0 or val > MAX_COUNT_VALUE:
            return SENTINEL
        return val

    def can_publish(self, channel, platform, approved=False, kill_file=None,
                    env=None, now=None):
        """Evaluate whether publishing is allowed (fail-closed)."""
        reasons = []

        if self.broken:
            reasons.append("ledger broken")

        killed, why = kill_switch_on(kill_file, env)
        if killed:
            reasons.append(f"kill switch active: {why}")

        try:
            channel_valid = channel in VALID_CHANNELS
        except TypeError:
            channel_valid = False
        try:
            platform_valid = platform in VALID_PLATFORMS
        except TypeError:
            platform_valid = False

        if not channel_valid:
            reasons.append(f"unknown channel: {channel}")
        if not platform_valid:
            reasons.append(f"unknown platform: {platform}")

        try:
            date_ist = _today_ist(now)
        except ValueError:
            reasons.append("invalid timestamp")
            date_ist = None

        brand = None
        if channel_valid:
            try:
                brand = channel_brand(channel)
            except Exception:
                reasons.append(f"brand lookup failed for {channel}")

        cap = None
        if brand is not None and not isinstance(brand, dict):
            reasons.append(f"brand config invalid for {channel}")
            brand = None
        if brand is not None:
            dc = brand.get("daily_cap", {})
            if isinstance(dc, dict):
                cap = dc.get(platform)
            else:
                reasons.append(f"daily_cap invalid for {channel}")

        cap_valid = (
            isinstance(cap, int) and not isinstance(cap, bool) and cap >= 0
        )
        if not cap_valid:
            reasons.append(f"cap invalid for {channel}/{platform}")
            cap = None

        used = self.count_today(channel, platform, now)

        if cap_valid and used >= cap:
            reasons.append(
                f"daily cap reached: {channel}/{platform} {used}/{cap}")

        if approved is not True:
            reasons.append("approval required from Rishabh")

        return {
            "ok": not reasons,
            "reasons": reasons,
            "used_today": used,
            "cap": cap,
            "date_ist": date_ist,
        }

    def _acquire_lock(self, lock_path):
        """Acquire an exclusive lock file. Returns True on success."""
        deadline = time.time() + LOCK_TIMEOUT
        while True:
            try:
                fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                with os.fdopen(fd, "w") as f:
                    f.write(str(os.getpid()))
                return True
            except FileExistsError:
                try:
                    st = os.stat(lock_path)
                except OSError:
                    continue
                if time.time() - st.st_mtime > LOCK_STALE_AFTER:
                    try:
                        os.unlink(lock_path)
                    except OSError:
                        pass
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
            except OSError:
                return False

    def _release_lock(self, lock_path):
        try:
            os.unlink(lock_path)
        except OSError:
            pass

    def record_publish(self, channel, platform, title="", now=None):
        """Record a publish. Raises ValueError on invalid state/params.

        Atomic save; rolls back in-memory data on save failure.
        """
        if self.broken:
            raise RuntimeError("ledger corrupt — record band (fail-closed)")
        if channel not in VALID_CHANNELS:
            raise ValueError(f"invalid channel: {channel}")
        if platform not in VALID_PLATFORMS:
            raise ValueError(f"invalid platform: {platform}")

        try:
            d = _today_ist(now)
        except ValueError:
            raise ValueError("invalid now parameter") from None

        if not isinstance(title, str):
            try:
                title = str(title)
            except Exception:
                title = ""
        title = _CONTROL_RE.sub("", title)
        title = _SECRET_RE.sub("[REDACTED]", title)
        title = _EMAIL_RE.sub("[REDACTED]", title)
        title = _PHONE_RE.sub("[REDACTED]", title)
        title = _LONG_TOKEN_RE.sub("[REDACTED]", title)
        title = title[:MAX_TITLE_LEN]

        key = f"{d}:{channel}:{platform}"
        old_counts = dict(self.data["counts"])
        old_log = list(self.data["log"])

        lock_path = self.path + ".lock"
        if not self._acquire_lock(lock_path):
            raise RuntimeError("could not acquire ledger lock (timeout)")

        try:
            try:
                if os.path.exists(self.path):
                    try:
                        with open(self.path, encoding="utf-8") as f:
                            fresh = json.load(f)
                    except Exception:
                        raise RuntimeError("ledger corrupt during concurrent read") from None
                    if not isinstance(fresh, dict):
                        raise RuntimeError("ledger corrupt during concurrent read")
                    fcounts = fresh.get("counts")
                    flog = fresh.get("log")
                    if not isinstance(fcounts, dict) or not isinstance(flog, list):
                        raise RuntimeError("ledger corrupt during concurrent read")
                    if len(fcounts) > MAX_COUNTS_KEYS:
                        raise RuntimeError("ledger corrupt during concurrent read")
                    for k, v in fcounts.items():
                        if not _valid_count_key(k):
                            raise RuntimeError("ledger corrupt during concurrent read")
                        if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > MAX_COUNT_VALUE:
                            raise RuntimeError("ledger corrupt during concurrent read")
                    if len(flog) > MAX_LOG_SIZE:
                        raise RuntimeError("ledger corrupt during concurrent read")
                    for entry in flog:
                        if not _valid_log_entry(entry):
                            raise RuntimeError("ledger corrupt during concurrent read")
                    self.data = dict(fresh)
                    self.data["counts"] = fcounts
                    self.data["log"] = flog
            except OSError:
                raise RuntimeError("could not read ledger for concurrent update") from None

            old_count = self.data["counts"].get(key, 0)
            new_count = old_count + 1
            if new_count > MAX_COUNT_VALUE:
                self.data["counts"] = old_counts
                self.data["log"] = old_log
                raise RuntimeError("count exceeds maximum allowed value")
            self.data["counts"][key] = new_count
            self.data["log"] = self.data["log"] + [
                {"date_ist": d, "channel": channel, "platform": platform,
                 "title": title}
            ]
            if len(self.data["log"]) > MAX_LOG_SIZE:
                self.data["log"] = self.data["log"][-MAX_LOG_SIZE:]

            try:
                self._save()
            except BaseException:
                self.data["counts"] = old_counts
                self.data["log"] = old_log
                raise
        finally:
            self._release_lock(lock_path)

        return self.data["counts"][key]
```

## Draft test — pipeline/tests/test_guardrails_hardening_15dec.py
```python
import datetime, json, os, tempfile, unittest
import guardrails as g
NOW=datetime.datetime(2026,12,20,10,tzinfo=g.IST)
def led(data):
    fd,p=tempfile.mkstemp(suffix=".json");os.write(fd,json.dumps(data).encode());os.close(fd)
    return g.PublishLedger(p),p
class T(unittest.TestCase):
    def test_malformed_keys_broken(self):
        for k in ["2026-12-20:snap:youtube ","2026-12-20:SNAP:youtube","junk","2026-13-40:snap:youtube","2026-02-30:snap:youtube"]:
            l,p=led({"counts":{k:99},"log":[]});self.assertTrue(l.broken,k);self.assertEqual(l.count_today("snap","youtube",NOW),g.SENTINEL)
    def test_valid_ledger_cap(self):
        l,p=led({"counts":{"2026-12-20:snap:youtube":2},"log":[{"date_ist":"2026-12-20","channel":"snap","platform":"youtube","title":"hi"}]})
        self.assertFalse(l.broken);self.assertFalse(l.can_publish("snap","youtube",approved=True,env={},now=NOW)["ok"])
    def test_kill_file_bad_type(self):
        self.assertTrue(g.kill_switch_on(kill_file=123,env={})[0])
        self.assertTrue(g.kill_switch_on(env={"PUBLISH_KILL_FILE":["x"]})[0])
        self.assertFalse(g.kill_switch_on(env={})[0])
    def test_concurrent_no_lost(self):
        l1,p=led({"counts":{},"log":[]});l2=g.PublishLedger(p)
        l1.record_publish("snap","youtube","a",NOW);l2.record_publish("snap","youtube","b",NOW)
        d=json.load(open(p));self.assertEqual(d["counts"]["2026-12-20:snap:youtube"],2);self.assertEqual(len(d["log"]),2)
        self.assertFalse(os.path.exists(p+".lock"))
    def test_title_scrub(self):
        l,p=led({"counts":{},"log":[]})
        l.record_publish("snap","youtube","mail a@b.com phone +919876543210 token "+"A"*45+" \u202eevil",NOW)
        t=json.load(open(p))["log"][0]["title"]
        self.assertNotIn("a@b.com",t);self.assertNotIn("9876543210",t);self.assertNotIn("A"*45,t);self.assertNotIn("\u202e",t)
    def test_log_junk_broken(self):
        l,p=led({"counts":{},"log":[{"x":"y"*1000}]});self.assertTrue(l.broken)
        l,p=led({"counts":{},"log":[{"date_ist":"2026-13-01","channel":"snap","platform":"youtube","title":"x"}]});self.assertTrue(l.broken)
    def test_unhashable_no_crash(self):
        l,p=led({"counts":{},"log":[]})
        self.assertEqual(l.count_today(["snap"],"youtube",NOW),g.SENTINEL)
        self.assertFalse(l.can_publish(["snap"],"youtube",approved=True,env={},now=NOW)["ok"])
    def test_lock_released_on_corrupt_reload(self):
        l,p=led({"counts":{},"log":[]})
        open(p,"w").write("{corrupt")
        with self.assertRaises(Exception): l.record_publish("snap","youtube","x",NOW)
        self.assertFalse(os.path.exists(p+".lock"))
if __name__=="__main__": unittest.main()
```

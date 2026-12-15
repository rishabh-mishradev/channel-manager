"""#31 Daily cap + kill switch + approval lock — publish ka darwaza."""

import collections.abc
import datetime
import json
import os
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

KILL_ON_VALUES = ("1", "true", "yes", "on")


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
    if kf is not None and isinstance(kf, str) and kf.strip():
        try:
            if os.path.exists(kf.strip()):
                return True, "kill file present"
        except Exception:
            return True, "kill file existence check failed"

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

        for val in counts.values():
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                self._mark_broken()
                return

        if not isinstance(log, list):
            self._mark_broken()
            return

        for entry in log:
            if not isinstance(entry, dict):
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
        if channel not in VALID_CHANNELS or platform not in VALID_PLATFORMS:
            return SENTINEL
        try:
            key = f"{_today_ist(now)}:{channel}:{platform}"
        except ValueError:
            return SENTINEL

        val = self.data["counts"].get(key)
        if val is None:
            return 0
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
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

        if channel not in VALID_CHANNELS:
            reasons.append(f"unknown channel: {channel}")
        if platform not in VALID_PLATFORMS:
            reasons.append(f"unknown platform: {platform}")

        try:
            date_ist = _today_ist(now)
        except ValueError:
            reasons.append("invalid timestamp")
            date_ist = None

        brand = None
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
        title = "".join(ch for ch in title if unicodedata.category(ch) != "Cc")
        title = title[:MAX_TITLE_LEN]

        key = f"{d}:{channel}:{platform}"
        old_counts = dict(self.data["counts"])
        old_log = list(self.data["log"])

        old_count = old_counts.get(key, 0)
        self.data["counts"][key] = old_count + 1
        self.data["log"] = old_log + [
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

        return self.data["counts"][key]

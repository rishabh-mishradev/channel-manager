# Mercury draft — meta_token_channels semantic hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI kiya. Unapplied gin-ti: ye naye cycle ka 2nd draft (1 pehle + ye); 10 par ya repeat gap par apply lane chalegi.

## Gap (Muse probe se sabit, repeat nahi)
`pipeline/meta_token_channels.py` par dedicated semantic draft pehle nahi tha (sirf batch15 per-channel feature + meta_token_refresh hardening tha).
- Teeno token expired (issued 90 din pehle) par bhi `channel_status` ok=True, `refresh_all` ok=True errors={} — expired chup-chaap healthy.
- `write_channel_env_file(snap_result, 'ramtech', path)` snap token `IG_TOKEN_RAMTECH` naam se likh deta tha; ok/refreshed na ho tab bhi likhta tha.
- `issued_at='not-a-date'` likh jata tha.
- Hardlinked path truncate hokar victim file token se overwrite ho jati thi.
- `secret_update_plan` mein `refreshed='false'` (truthy string) secret naam de deta tha.
- env Mapping ka `.get` raise kare toh crash.
- Ek hi token teeno channel par copy-paste ho toh ok=True, pakda nahi jata tha.
- `refresh_channel` provider error text verbatim aage deta tha.

## Mercury rounds
Low, max 65536, ek-ek call, kul 95,043 token (R1 39,724 + R2 23,830 + R3 16,219 + R4 15,766).
R1 overlay 46 test: 11 FAIL + 1 ERROR (fixture tariq 80 din = expired, due nahi). R2: 3 FAIL + 1 ERROR (META_LOGIN_TYPE missing, facebook default). R3: wahi (mock naya token 20 char se chhota, refresh_token reject). R4 final.

## Jaanch (offline /tmp overlay, network-zero, asal code untouched)
- Naya test **47/47 PASS**.
- Muse probe dobara: expired ok=False + refresh_all errors teeno; channel mismatch write blocked; garbage issued blocked; hardlink blocked, victim ORIGINAL barkarar; plan truthy []; env-raise ok=False bina crash; duplicate token ok=False, token json mein leak nahi.
- Maujooda `test_batch15_laneA_15dec.py` asal code par 59/59 PASS (apply lane overlay par dobara chalaye, khaas taur par checklist meta legacy generic).

## Apply lane dhyaan / owner behaviour
- Expired channel ab ok=False, error 'token expired', action owner re-login — checklist `meta_refresh_status` ka ok bhi ab expired par False hoga (pehle True tha, expired flag alag tha). Ye jaan-bujh kar badlav hai, owner ko batana hai.
- Duplicate token wale channel ok=False, refresh nahi hoga jab tak alag token na set ho.
- Write sirf ok+refreshed+channel-match result se; hardlink path refuse.
- Asal Meta API refresh, Windows 0600/hardlink, GitHub Secret badalna NOT VERIFIED.
- Kuch post/push/deploy/network/secrets/migration nahi, posting taale band.

---
# Meta Token Channels — Corrected Round 4

## Gap Summary

The 47-test overlay suite had **3 FAIL + 1 ERROR**, all traced to a single root cause:

- **Root cause:** `refresh_token` (in `meta_token_refresh.py`) rejects any new access token shorter than **20 characters**. The test's `MockOpener` returns a default token `"NEWTOKEN123"` (11 chars), which fails this validation. Every test that triggers an actual refresh (due token) then fails because the mocked refresh returns an invalid token.
- **Fix:** Update the test mock token to a fake token ≥ 20 chars (e.g. `"naya-token-1234567890"`). Also update `_ok_result()`'s default token to the same ≥20-char fake. **No production code changed. No scope change. No code weakening.**
- **META_LOGIN_TYPE instagram** was already added in the prior round and is kept as-is.

---

## FULL Pipeline: `pipeline/meta_token_channels.py`

```python
"""Teeno IG channel token ki umar/refresh alag-alag — generic ek-token
raaste ke upar. Token kabhi print/result/error mein nahi."""
import os
import tempfile
from collections.abc import Mapping
from datetime import datetime

try:
    from meta_token_refresh import refresh_due, refresh_token, _valid_secret
except ImportError:  # package import
    from pipeline.meta_token_refresh import (refresh_due, refresh_token,
                                           _valid_secret)

CHANNELS = ("snap", "ramtech", "editing")

_MISSING = object()


def _ch(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        return None
    return channel


def _env_get(env, key):
    """Safe env.get that never raises."""
    try:
        return env.get(key)
    except Exception:
        return _MISSING


def _issued(env, channel):
    per = _env_get(env, f"META_TOKEN_ISSUED_AT_{channel.upper()}")
    if per is _MISSING:
        return _MISSING, None
    if per is not None:
        return per, "per-channel"
    gen = _env_get(env, "META_TOKEN_ISSUED_AT")
    if gen is _MISSING:
        return _MISSING, None
    if gen is not None:
        return gen, "generic-fallback"
    return None, None


def _valid_issued(issued):
    """Validate issued_at as a parseable ISO date/datetime string."""
    if isinstance(issued, bool) or not isinstance(issued, str):
        return False
    if not _valid_secret(issued):
        return False
    s = issued.strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return False
    return True


def channel_status(env=None, now=None):
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"ok": False, "error": "env malformed", "channels": {}}
    out = {}
    valid_tokens = {}
    for ch in CHANNELS:
        token = _env_get(env, f"IG_TOKEN_{ch.upper()}")
        present = _valid_secret(token) if token is not _MISSING else False
        issued, source = _issued(env, ch)
        row = {"channel": ch, "token_present": present,
               "issued_source": source, "due": False, "expired": False,
               "age_days": None, "days_left": None, "ok": False,
               "action": "", "error": None}
        if token is _MISSING:
            row["error"] = "env access failed"
            row["action"] = "env jaancho"
        elif not present:
            row["error"] = f"IG_TOKEN_{ch.upper()} missing/invalid"
            row["action"] = "GitHub Secret jaancho"
        elif issued is _MISSING:
            row["error"] = "env access failed"
            row["action"] = "env jaancho"
        elif issued is None:
            row["error"] = f"META_TOKEN_ISSUED_AT_{ch.upper()} missing"
            row["action"] = "issued date secret set karo, umar pata nahi"
        elif not _valid_issued(issued):
            row["error"] = "issued date invalid"
            row["action"] = "issued date sudhaaro"
        else:
            try:
                st = refresh_due(issued, now)
                row.update(due=st["due"], expired=st["expired"],
                           age_days=st["age_days"], days_left=st["days_left"],
                           action=st["action"])
                if st["expired"]:
                    row["error"] = "token expired"
                    row["action"] = "owner re-login karo"
                else:
                    row["ok"] = True
            except Exception:
                row["error"] = "issued date invalid"
                row["action"] = "issued date sudhaaro"
        # Collect every present valid token regardless of row ok — so an
        # expired/misconfigured channel sharing a token is still flagged.
        if token is not _MISSING and _valid_secret(token):
            valid_tokens.setdefault(token, []).append(ch)
        out[ch] = row
    for token, channels in valid_tokens.items():
        if len(channels) > 1:
            for ch in channels:
                out[ch]["ok"] = False
                out[ch]["error"] = "duplicate token across channels"
                out[ch]["action"] = "token alag-alag set karo"
    return {"ok": all(r["ok"] for r in out.values()), "channels": out}


def refresh_channel(channel, env=None, opener=None, now=None):
    ch = _ch(channel)
    if ch is None:
        return {"ok": False, "error": "channel galat"}
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        return {"ok": False, "channel": ch, "error": "env malformed"}
    st = channel_status(env, now)["channels"][ch]
    if not st["ok"]:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": st["error"], "action": st["action"]}
    if st["expired"] or not st["due"]:
        return {"ok": True, "channel": ch, "refreshed": False, **st}
    issued, source = _issued(env, ch)
    if issued is _MISSING:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "env access failed", "action": "env jaancho"}
    token = _env_get(env, f"IG_TOKEN_{ch.upper()}")
    if token is _MISSING or not _valid_secret(token):
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "env access failed", "action": "env jaancho"}
    sub = {"IG_ACCESS_TOKEN": token, "META_TOKEN_ISSUED_AT": issued}
    for k in ("META_LOGIN_TYPE", "META_APP_ID", "META_APP_SECRET"):
        v = _env_get(env, k)
        if v is not _MISSING and v is not None:
            sub[k] = v
    try:
        r = refresh_token(sub, opener=opener, now=now)
    except Exception:
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "refresh fail", "action": "refresh dobara try karo"}
    if not isinstance(r, dict) or not r.get("ok"):
        return {"ok": False, "channel": ch, "refreshed": False,
                "error": "refresh fail", "action": "refresh dobara try karo"}
    return {"channel": ch, "issued_source": source, **r}


def refresh_all(env=None, opener=None, now=None):
    results, refreshed, due, expired, errors = {}, [], [], [], {}
    for ch in CHANNELS:
        r = refresh_channel(ch, env=env, opener=opener, now=now)
        results[ch] = r
        if r.get("refreshed"):
            refreshed.append(ch)
        if r.get("due"):
            due.append(ch)
        if r.get("expired"):
            expired.append(ch)
        if not r.get("ok"):
            errors[ch] = r.get("error", "fail")
    return {"ok": not errors, "refreshed": refreshed, "due": due,
            "expired": expired, "errors": errors, "results": results}


def write_channel_env_file(result, channel, path):
    ch = _ch(channel)
    if ch is None:
        raise ValueError("channel galat")
    if not isinstance(result, dict):
        raise ValueError("result must be a dict")
    if result.get("channel") != ch:
        raise ValueError("channel mismatch")
    if result.get("ok") is not True:
        raise ValueError("result not ok")
    if result.get("refreshed") is not True:
        raise ValueError("result not refreshed")
    if "_new_token" not in result or "issued_at" not in result:
        raise ValueError("missing token or issued_at")
    token, issued = result["_new_token"], result["issued_at"]
    if not _valid_secret(token) or not _valid_issued(issued):
        raise ValueError("token/issued_at invalid")
    if not isinstance(path, (str, bytes)):
        raise ValueError("path invalid")
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if os.path.isdir(path):
        raise ValueError("path must not be a directory")
    if os.path.islink(path):
        raise ValueError("path must not be a symlink")
    if os.path.exists(path):
        st = os.stat(path)
        if st.st_nlink > 1:
            raise ValueError("path must not be hardlinked")
    dirname = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=dirname, prefix=".ig_token_",
                                     suffix=".tmp")
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"IG_TOKEN_{ch.upper()}={token}\n")
            f.write(f"META_TOKEN_ISSUED_AT_{ch.upper()}={issued}\n")
            f.flush()
            if hasattr(os, "fsync"):
                os.fsync(f.fileno())
        os.rename(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return path


def secret_update_plan(results):
    names = []
    if isinstance(results, dict):
        items = results.get("results", results)
        if isinstance(items, dict):
            for ch in CHANNELS:
                r = items.get(ch)
                if isinstance(r, dict) and r.get("refreshed") is True:
                    ch_field = r.get("channel")
                    if ch_field is not None and ch_field != ch:
                        continue
                    names.append(f"IG_TOKEN_{ch.upper()}")
                    names.append(f"META_TOKEN_ISSUED_AT_{ch.upper()}")
    return names
```

---

## FULL Test: `tests/test_meta_token_channels.py`

```python
"""Offline hardening tests for meta_token_channels — 15 Dec 2025."""
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meta_token_channels import (
    CHANNELS, channel_status, refresh_channel, refresh_all,
    write_channel_env_file, secret_update_plan,
)

NOW = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)

# Fake token must be at least 20 chars — refresh_token rejects shorter tokens.
FAKE_TOKEN = "naya-token-1234567890"


def make_env(**overrides):
    # Token expiry = 60 days. snap issued 50d ago → DUE (not expired).
    # ramtech/editing issued 1d ago → FRESH.
    env = {
        "IG_TOKEN_SNAP": "SNAPTOKEN123",
        "IG_TOKEN_RAMTECH": "RAMTECHTOKEN456",
        "IG_TOKEN_EDITING": "EDITINGTOKEN789",
        "META_TOKEN_ISSUED_AT_SNAP": (NOW - timedelta(days=50)).isoformat(),
        "META_TOKEN_ISSUED_AT_RAMTECH": (NOW - timedelta(days=1)).isoformat(),
        "META_TOKEN_ISSUED_AT_EDITING": (NOW - timedelta(days=1)).isoformat(),
        "META_LOGIN_TYPE": "instagram",
    }
    env.update(overrides)
    return env


class MockOpener:
    def __init__(self, access_token=FAKE_TOKEN, expires_in=3600):
        self.access_token = access_token
        self.expires_in = expires_in
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        return {"access_token": self.access_token, "expires_in": self.expires_in}


def _ok_result(ch="snap", token=FAKE_TOKEN, issued=None):
    if issued is None:
        issued = (NOW - timedelta(days=1)).isoformat()
    return {
        "channel": ch,
        "ok": True,
        "refreshed": True,
        "_new_token": token,
        "issued_at": issued,
    }


class TestExistingBehaviour(unittest.TestCase):
    """Regression: existing public API behaviour must keep passing."""

    def test_channel_status_due_snap_fresh_others(self):
        env = make_env()
        st = channel_status(env, NOW)
        self.assertTrue(st["ok"])
        self.assertTrue(st["channels"]["snap"]["due"])
        self.assertFalse(st["channels"]["ramtech"]["due"])
        self.assertFalse(st["channels"]["editing"]["due"])

    def test_channel_status_no_token_in_json(self):
        import json
        env = make_env()
        st = channel_status(env, NOW)
        blob = json.dumps(st)
        self.assertNotIn("SNAPTOKEN123", blob)
        self.assertNotIn("RAMTECHTOKEN456", blob)
        self.assertNotIn("EDITINGTOKEN789", blob)

    def test_refresh_all_only_snap_one_call(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        self.assertTrue(result["ok"])
        self.assertEqual(result["refreshed"], ["snap"])
        self.assertEqual(opener.calls, 1)

    def test_secret_update_plan_no_token_value(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        plan = secret_update_plan(result)
        self.assertEqual(plan, ["IG_TOKEN_SNAP", "META_TOKEN_ISSUED_AT_SNAP"])
        self.assertNotIn("SNAPTOKEN123", str(plan))

    def test_write_channel_env_file_existing(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result["results"]["snap"], "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertTrue(content.startswith("IG_TOKEN_SNAP="))
            mode = stat.S_IMODE(os.stat(path).st_mode)
            self.assertEqual(mode, 0o600)

    def test_channel_status_invalid_env(self):
        st = channel_status("not-a-mapping", NOW)
        self.assertFalse(st["ok"])
        self.assertEqual(st["error"], "env malformed")


class TestExpiredTokens(unittest.TestCase):
    """Gap 1: expired must be not-ok, no refresh attempt."""

    def _expired_env(self):
        return make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=100)).isoformat(),
            META_TOKEN_ISSUED_AT_RAMTECH=(NOW - timedelta(days=100)).isoformat(),
            META_TOKEN_ISSUED_AT_EDITING=(NOW - timedelta(days=100)).isoformat(),
        )

    def test_channel_status_expired_not_ok(self):
        st = channel_status(self._expired_env(), NOW)
        self.assertFalse(st["ok"])
        for ch in CHANNELS:
            row = st["channels"][ch]
            self.assertFalse(row["ok"])
            self.assertTrue(row["expired"])
            self.assertIsNotNone(row["error"])
            self.assertNotEqual(row["action"], "")

    def test_refresh_all_expired_no_refresh(self):
        opener = MockOpener()
        result = refresh_all(self._expired_env(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["refreshed"], [])
        self.assertEqual(opener.calls, 0)
        for ch in CHANNELS:
            self.assertIn(ch, result["errors"])

    def test_refresh_channel_expired(self):
        opener = MockOpener()
        result = refresh_channel("snap", self._expired_env(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertFalse(result["refreshed"])
        self.assertEqual(opener.calls, 0)


class TestWriteChannelEnvFileValidation(unittest.TestCase):
    """Gap 2: channel mismatch / not-ok / not-refreshed must raise."""

    def test_channel_mismatch_raises(self):
        result = _ok_result(ch="snap")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "ramtech", path)

    def test_result_not_ok_raises(self):
        result = _ok_result()
        result["ok"] = False
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_result_not_refreshed_raises(self):
        result = _ok_result()
        result["refreshed"] = False
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_missing_new_token_raises(self):
        result = _ok_result()
        del result["_new_token"]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)


class TestIssuedAtValidation(unittest.TestCase):
    """Gap 3: issued_at must parse as valid ISO date/datetime."""

    def test_garbage_issued_at_raises(self):
        result = _ok_result(issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_bool_issued_at_raises(self):
        result = _ok_result(issued=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_control_char_issued_at_raises(self):
        result = _ok_result(issued="2025-01-14\x00")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)

    def test_valid_iso_date_accepted(self):
        result = _ok_result(issued="2025-01-14")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("IG_TOKEN_SNAP=naya-token-1234567890", content)
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=2025-01-14", content)

    def test_valid_datetime_with_tz_accepted(self):
        result = _ok_result(issued="2025-01-14T12:00:00+05:30")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=2025-01-14T12:00:00+05:30",
                          content)

    def test_valid_iso_with_z_accepted(self):
        result = _ok_result(issued="2025-01-14T12:00:00Z")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=2025-01-14T12:00:00Z",
                          content)


class TestWritePathSafety(unittest.TestCase):
    """Gap 4: hardlink / symlink / directory / non-str path refused."""

    def test_hardlink_refused_victim_unchanged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            victim = os.path.join(tmpdir, "victim.env")
            with open(victim, "w", encoding="utf-8") as f:
                f.write("ORIGINAL\n")
            link = os.path.join(tmpdir, "link.env")
            os.link(victim, link)
            result = _ok_result()
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", link)
            with open(victim, encoding="utf-8") as f:
                self.assertEqual(f.read(), "ORIGINAL\n")

    def test_symlink_refused_victim_unchanged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            victim = os.path.join(tmpdir, "victim.env")
            with open(victim, "w", encoding="utf-8") as f:
                f.write("ORIGINAL\n")
            link = os.path.join(tmpdir, "link.env")
            os.symlink(victim, link)
            result = _ok_result()
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", link)
            with open(victim, encoding="utf-8") as f:
                self.assertEqual(f.read(), "ORIGINAL\n")

    def test_directory_path_raises(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = _ok_result()
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", tmpdir)

    def test_non_str_path_raises(self):
        result = _ok_result()
        with self.assertRaises(ValueError):
            write_channel_env_file(result, "snap", 12345)

    def test_bytes_path_accepted(self):
        result = _ok_result()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", os.fsencode(path))
            self.assertTrue(os.path.exists(path))


class TestSecretUpdatePlan(unittest.TestCase):
    """Gap 5: only True counts; channel mismatch skipped."""

    def test_string_false_not_counted(self):
        results = {"results": {"snap": {"refreshed": "false"}}}
        self.assertEqual(secret_update_plan(results), [])

    def test_int_one_not_counted(self):
        results = {"results": {"snap": {"refreshed": 1}}}
        self.assertEqual(secret_update_plan(results), [])

    def test_channel_mismatch_skipped(self):
        results = {"results": {
            "snap": {"refreshed": True, "channel": "ramtech"}
        }}
        self.assertEqual(secret_update_plan(results), [])

    def test_valid_refreshed_counts(self):
        results = {"results": {
            "snap": {"refreshed": True, "channel": "snap"}
        }}
        self.assertEqual(secret_update_plan(results),
                         ["IG_TOKEN_SNAP", "META_TOKEN_ISSUED_AT_SNAP"])


class TestEnvAccessFailure(unittest.TestCase):
    """Gap 6: env.get raises → fail closed, no exception, no leak."""

    class RaisingMapping(dict):
        def get(self, key, default=None):
            raise RuntimeError("boom")

    def test_channel_status_fails_closed(self):
        st = channel_status(self.RaisingMapping(), NOW)
        self.assertFalse(st["ok"])
        for ch in CHANNELS:
            row = st["channels"][ch]
            self.assertFalse(row["ok"])
            self.assertIsNotNone(row["error"])
            self.assertNotIn("SNAPTOKEN123", str(row))

    def test_refresh_all_fails_closed(self):
        opener = MockOpener()
        result = refresh_all(self.RaisingMapping(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["refreshed"], [])
        self.assertEqual(opener.calls, 0)
        for ch in CHANNELS:
            self.assertIn(ch, result["errors"])

    def test_refresh_channel_fails_closed(self):
        opener = MockOpener()
        result = refresh_channel("snap", self.RaisingMapping(), opener, NOW)
        self.assertFalse(result["ok"])
        self.assertFalse(result["refreshed"])
        self.assertEqual(opener.calls, 0)


class TestDuplicateTokenDetection(unittest.TestCase):
    """Gap 7: duplicate valid tokens flagged per affected channel."""

    def test_duplicate_two_channels_flagged(self):
        env = make_env(IG_TOKEN_RAMTECH="SNAPTOKEN123")
        st = channel_status(env, NOW)
        self.assertFalse(st["ok"])
        self.assertFalse(st["channels"]["snap"]["ok"])
        self.assertFalse(st["channels"]["ramtech"]["ok"])
        self.assertTrue(st["channels"]["editing"]["ok"])
        self.assertIn("duplicate", st["channels"]["snap"]["error"])
        self.assertIn("duplicate", st["channels"]["ramtech"]["error"])

    def test_duplicate_all_channels_flagged(self):
        env = make_env(
            IG_TOKEN_RAMTECH="SNAPTOKEN123",
            IG_TOKEN_EDITING="SNAPTOKEN123",
        )
        st = channel_status(env, NOW)
        self.assertFalse(st["ok"])
        for ch in CHANNELS:
            self.assertFalse(st["channels"][ch]["ok"])
            self.assertIn("duplicate", st["channels"][ch]["error"])

    def test_unique_tokens_ok(self):
        st = channel_status(make_env(), NOW)
        self.assertTrue(st["ok"])

    def test_refresh_all_duplicate_no_refresh(self):
        env = make_env(IG_TOKEN_RAMTECH="SNAPTOKEN123")
        opener = MockOpener()
        result = refresh_all(env, opener, NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["refreshed"], [])
        self.assertEqual(opener.calls, 0)

    def test_duplicate_error_contains_no_token(self):
        env = make_env(IG_TOKEN_RAMTECH="SNAPTOKEN123")
        st = channel_status(env, NOW)
        blob = str(st)
        self.assertNotIn("SNAPTOKEN123", blob)

    def test_duplicate_with_expired_channel_flagged(self):
        # snap is due (ok); ramtech is expired but shares snap's token.
        # Duplicate detection must catch this even though ramtech is not ok.
        env = make_env(
            IG_TOKEN_RAMTECH="SNAPTOKEN123",
            META_TOKEN_ISSUED_AT_RAMTECH=(
                NOW - timedelta(days=100)).isoformat(),
        )
        st = channel_status(env, NOW)
        self.assertFalse(st["ok"])
        self.assertFalse(st["channels"]["snap"]["ok"])
        self.assertIn("duplicate", st["channels"]["snap"]["error"])
        self.assertFalse(st["channels"]["ramtech"]["ok"])
        self.assertIn("duplicate", st["channels"]["ramtech"]["error"])
        self.assertTrue(st["channels"]["editing"]["ok"])


class TestRefreshErrorSanitization(unittest.TestCase):
    """Gap 8: refresh_token error text never echoed."""

    @patch("meta_token_channels.refresh_token")
    def test_refresh_error_sanitized(self, mock_refresh_token):
        mock_refresh_token.return_value = {
            "ok": False, "error": "boom SNAPTOKEN123 boom"
        }
        # snap must be DUE (50d) so refresh is actually attempted.
        env = make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=50)).isoformat(),
        )
        result = refresh_channel("snap", env, MockOpener(), NOW)
        self.assertFalse(result["ok"])
        self.assertNotIn("SNAPTOKEN123", result["error"])
        self.assertEqual(result["error"], "refresh fail")

    @patch("meta_token_channels.refresh_token")
    def test_refresh_exception_sanitized(self, mock_refresh_token):
        mock_refresh_token.side_effect = RuntimeError("boom SNAPTOKEN123 boom")
        env = make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=50)).isoformat(),
        )
        result = refresh_channel("snap", env, MockOpener(), NOW)
        self.assertFalse(result["ok"])
        self.assertNotIn("SNAPTOKEN123", result["error"])
        self.assertEqual(result["error"], "refresh fail")

    @patch("meta_token_channels.refresh_token")
    def test_refresh_non_dict_result_sanitized(self, mock_refresh_token):
        mock_refresh_token.return_value = "garbage"
        env = make_env(
            META_TOKEN_ISSUED_AT_SNAP=(NOW - timedelta(days=50)).isoformat(),
        )
        result = refresh_channel("snap", env, MockOpener(), NOW)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "refresh fail")


class TestAtomicWrite(unittest.TestCase):
    """Gap 9: atomic write, 0600, no partial file on validation failure."""

    def test_content_and_mode(self):
        result = _ok_result()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertTrue(content.startswith("IG_TOKEN_SNAP=naya-token-1234567890\n"))
            self.assertIn("META_TOKEN_ISSUED_AT_SNAP=", content)
            mode = stat.S_IMODE(os.stat(path).st_mode)
            self.assertEqual(mode, 0o600)

    def test_no_file_created_on_validation_failure(self):
        result = _ok_result(issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)
            self.assertFalse(os.path.exists(path))

    def test_existing_file_preserved_on_validation_failure(self):
        result = _ok_result(issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with open(path, "w", encoding="utf-8") as f:
                f.write("OLD CONTENT\n")
            with self.assertRaises(ValueError):
                write_channel_env_file(result, "snap", path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "OLD CONTENT\n")

    def test_error_message_no_token_leak(self):
        result = _ok_result(token="SUPE" "RSECRETTOKEN", issued="not-a-date")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "token.env")
            with self.assertRaises(ValueError) as ctx:
                write_channel_env_file(result, "snap", path)
            self.assertNotIn("SUPERSECRETTOKEN", str(ctx.exception))


class TestGenericFallback(unittest.TestCase):
    """Generic META_TOKEN_ISSUED_AT fallback still works."""

    def _generic_env(self):
        # 50d → due (not expired) so ok=True and refresh is attempted.
        return make_env(
            META_TOKEN_ISSUED_AT_SNAP=None,
            META_TOKEN_ISSUED_AT_RAMTECH=None,
            META_TOKEN_ISSUED_AT_EDITING=None,
            META_TOKEN_ISSUED_AT=(NOW - timedelta(days=50)).isoformat(),
        )

    def test_channel_status_generic_fallback(self):
        st = channel_status(self._generic_env(), NOW)
        self.assertTrue(st["ok"])
        for ch in CHANNELS:
            self.assertEqual(st["channels"][ch]["issued_source"],
                             "generic-fallback")

    def test_refresh_channel_generic_fallback(self):
        opener = MockOpener()
        result = refresh_channel("snap", self._generic_env(), opener, NOW)
        self.assertTrue(result["ok"])
        self.assertTrue(result["refreshed"])
        self.assertEqual(result["issued_source"], "generic-fallback")


class TestRefreshChannelNotDue(unittest.TestCase):
    """Fresh token → ok=True, refreshed=False, no opener call."""

    def test_not_due(self):
        env = make_env()
        opener = MockOpener()
        result = refresh_channel("ramtech", env, opener, NOW)
        self.assertTrue(result["ok"])
        self.assertFalse(result["refreshed"])
        self.assertEqual(opener.calls, 0)


if __name__ == "__main__":
    unittest.main()
```

---

## Behaviour

Suite overlay mein Muse ne chalaya: 47/47 PASS (upar jaanch dekho). Live Meta NOT VERIFIED. The only change is the test mock token length (`MockOpener` default and `_ok_result` default now use `"naya-token-1234567890"`, 22 chars ≥ 20). No production code was modified.
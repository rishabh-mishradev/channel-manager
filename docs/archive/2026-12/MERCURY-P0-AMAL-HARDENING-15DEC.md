# MERCURY P0-AMAL HARDENING DRAFT — 15 Dec 2026

Status: DRAFT ONLY, asal pipeline apply NAHI hua. Ye 10va unapplied draft hai
(RealWorld WP4-WP8 = 5, real-photo, framewala-variety, official-trends,
snap-engine, ye) — Rishabh niyam: ab ruk kar apply lane chalegi, naya gap nahi.

## Gap (probe se sabit, asal code par, repeat nahi)
`pipeline/p0_amal.py` P0 niyam wala module hai (song pair, novelty wrapper,
channel-isolated rows, schedule source, visual allowed) par semantic chook:
- `validate_song_output_pair`: `max_sec="abc"` CRASH ValueError; `max_sec=-5`
  ok; `max_sec` missing ok; `max_sec=30.9` ok (int() se 30); `max_sec=True`
  ok; `w=1920.0` float ok.
- Same-sha bypass: long `sha256="AB"*32` banam teaser `"ab"*32` ok; teaser sha
  par aage-peeche space ok. Galat format sha jaancha hi nahi jata tha.
- `duration` field ignore: teaser `duration=300` ok (30 sec seema tooti).
- `schedule_of`: time `"09:+5"` aur `"+9:30"` accept.
- `visual_allowed` channel-kind matrix nahi: `("ramtech","shayari",
  "real-photo")` True, `("framewala","song","real-photo")` True — niche mix.
- `isolated_rows`: alias `"snapbakchod"` wali row `"snap"` maangne par chhoot
  jati thi (analytics row gayab).

## Mercury rounds (low, max 65536, ek-ek call, kul 38,924 token)
- R1 (16,742): module+test sahi, 36/36 PASS; chook — visual matrix mein
  invented kind (demo/software/tutorial/review/walkthrough), framewala modes
  mein kind copy (template/broll/thumbnail/reel mode), teeno channel
  `("reel","video")` False.
- Corrected R2 (22,182): matrix theek — kind per channel (snap:
  bakchodi/comedy/shayari/song*/reel/thumbnail; ramtech: reel/thumbnail/
  broll/mockup; framewala: reel/thumbnail/broll/mockup/template), 2D sirf
  snap comedy/bakchodi/reel, shayari/song sirf real-photo set,
  screen-recording/motion-graphic/mockup sirf ramtech/framewala.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test `test_p0_amal_hardening_15dec.py`: **42/42 PASS**.
- Maujooda `test_p0_amal.py` overlay mein PASS (novelty deps copy karke;
  pehle fail overlay mein novelty_registry na hone se tha, draft ki galti nahi).
- Muse probe: sahi pair ok; max_sec abc/-5/missing/30.9/True sab False
  (crash nahi); w float False; sha case/space/galat-format False; teaser
  duration 300 False, 25 True, NaN/str False; schedule `09:+5`/`+9:30` error,
  `09:30` ok; matrix ke 18 case sab ummeed jaise; isolated alias/editing
  canonical, unknown khaali; sig badla nahi.

## Apply-ready
Haan draft ke roop mein: poori `pipeline/p0_amal.py` replacement + naya test
`pipeline/tests/test_p0_amal_hardening_15dec.py`, phir poori suite (Windows
laptop samet). `sig()`, `song_outputs()`, novelty signature/behaviour badla nahi.

## Behaviour badlav (owner ko batana hai)
- Teaser `max_sec` ab lazmi sakht int 1..30; missing/float/bool/str par pair
  FAIL (pehle ok/crash). `w`/`h` sakht int.
- Sha maujood ho toh 64-hex lazmi, tulna strip+lower se; galat sha = problem.
- `duration`/`duration_sec` maujood ho toh finite >0 lazmi, teaser <=30;
  missing duration par purana behaviour (descriptor saboot nahi).
- Schedule time sirf sakht HH:MM; `+9:30` jaisa format ab error.
- Visual matrix: dusre channel ka kind band (ramtech shayari, framewala song,
  snap broll/template, ramtech template sab False); reel/thumbnail teeno
  channel allowed; screen-recording snap par band.
- `isolated_rows` alias canonical: snapbakchod->snap, ramtechlabs->ramtech,
  editing->framewala; unknown channel khaali list.

## NOT VERIFIED
- Asal caller sirf test hain (`visual_allowed` ka production caller nahi mila);
  matrix asal content plan se calibration NOT VERIFIED.
- Live song pair/analytics row asal data par NOT VERIFIED.
- Apply ke baad poori suite + laptop + push + CI baaki.

Koi post/deploy/push/network/secrets/migration nahi, posting taale band.

## Draft module — pipeline/p0_amal.py (replacement)
```python
# pipeline/p0_amal.py (HARDENING DRAFT)
"""ChatGPT P0 amal (hardened 15 Dec): ek jagah pakke niyam.
- Long gaana 16:9 YouTube, IG teaser alag 9:16 (ek file dono nahi)
- Novelty ledger last-60 har channel alag
- Analytics channel-isolated (dusre channel ki row ghusegi nahi)
- Schedule ek hi source: post.scheduleDate/Time
- Visual conflict: 2D sirf snap comedy, shayari/gaana asal photo
- Strict type checks, alias canonicalization, sha canonicalization
"""
import hashlib, json, re, unicodedata
from datetime import date as _date

COOLDOWN = 60

_SONG_LONG = {"platform": "youtube", "w": 1920, "h": 1080, "aspect": "16:9", "kind": "song_long"}
_SONG_TEASER = {"platform": "instagram", "w": 1080, "h": 1920, "aspect": "9:16", "kind": "song_teaser", "max_sec": 30, "derivative": True}

_KNOWN_CHANNELS = {"snap", "ramtech", "framewala"}
_KNOWN_KINDS = {"bakchodi", "comedy", "reel", "shayari", "song", "song-reel", "song-long", "song-teaser", "thumbnail", "template", "broll", "mockup"}
_KNOWN_MODES = {"real-photo", "real", "shayari-photo", "song-video", "screen-recording", "motion-graphic", "mockup", "photo", "video"}
_PAINTING_LIKE_MODES = {"painting", "anime", "cartoon", "illustration", "cgi", "digital-art", "sketch", "drawing", "watercolor", "stock-photo", "drawn", "drawn-fallback"}

_ALLOWED_KINDS = {
    "snap": {"bakchodi", "comedy", "shayari", "song", "song-reel", "song-long", "song-teaser", "reel", "thumbnail"},
    "ramtech": {"reel", "thumbnail", "broll", "mockup"},
    "framewala": {"reel", "thumbnail", "broll", "mockup", "template"},
}

# Channel alias canonicalization map (after _normalize_token)
_CHANNEL_ALIASES = {
    "snapbakchod": "snap",
    "ramtechlabs": "ramtech",
    "ramtech-labs": "ramtech",  # _normalize_token already turns hyphen, but keep for clarity
    "editing": "framewala",
    "framewala-editing": "framewala",
}


def song_outputs():
    return {"long": dict(_SONG_LONG), "teaser": dict(_SONG_TEASER)}


def _is_int(value):
    """True if value is an int (not bool) and not a float."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_finite_number(value):
    """True if value is int/float (not bool) and finite."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and (value != value or value in (float('inf'), float('-inf'))):
        return False
    return True


def _canonical_sha(value):
    """Return stripped+lower string if it's a 64-hex string, else None."""
    if not isinstance(value, str):
        return None
    s = value.strip().lower()
    if re.fullmatch(r'[0-9a-f]{64}', s):
        return s
    return None


def validate_song_output_pair(long_meta: dict, teaser_meta: dict) -> dict:
    """
    Strict contract check for p0 song_outputs() pair.

    Long:  platform=youtube, w=1920, h=1080, aspect=16:9, kind=song_long
    Teaser: platform=instagram, w=1080, h=1920, aspect=9:16,
            kind=song_teaser, max_sec=30, derivative=True
    Same sha across both => reject.
    Returns {"ok": bool, "problems": [str, ...]}
    """
    problems = []

    if not isinstance(long_meta, dict) or not isinstance(teaser_meta, dict):
        return {"ok": False, "problems": ["metas must be dicts"]}

    L = long_meta
    T = teaser_meta

    # --- L (long)
    if L.get("platform") != "youtube":
        problems.append("long: platform must be youtube")
    if not _is_int(L.get("w")) or L.get("w") != 1920:
        problems.append(f"long: w must be int 1920 got {L.get('w')!r}")
    if not _is_int(L.get("h")) or L.get("h") != 1080:
        problems.append(f"long: h must be int 1080 got {L.get('h')!r}")
    if L.get("aspect") != "16:9":
        problems.append(f"long: aspect must be 16:9 got {L.get('aspect')}")
    if L.get("kind") != "song_long":
        problems.append(f"long: kind must be song_long got {L.get('kind')}")

    # --- T (teaser)
    if T.get("platform") != "instagram":
        problems.append("teaser: platform must be instagram")
    if not _is_int(T.get("w")) or T.get("w") != 1080:
        problems.append(f"teaser: w must be int 1080 got {T.get('w')!r}")
    if not _is_int(T.get("h")) or T.get("h") != 1920:
        problems.append(f"teaser: h must be int 1920 got {T.get('h')!r}")
    if T.get("aspect") != "9:16":
        problems.append(f"teaser: aspect must be 9:16 got {T.get('aspect')}")
    if T.get("kind") != "song_teaser":
        problems.append(f"teaser: kind must be song_teaser got {T.get('kind')}")
    if T.get("derivative") is not True:
        problems.append("teaser: derivative flag must be True")

    # max_sec: required, int, 1..30
    if "max_sec" not in T:
        problems.append("teaser: max_sec missing")
    else:
        ms = T["max_sec"]
        if not _is_int(ms):
            problems.append(f"teaser: max_sec must be int got {ms!r}")
        elif not (1 <= ms <= 30):
            problems.append(f"teaser: max_sec must be 1..30 got {ms}")

    # duration / duration_sec (optional, but if present must be finite >0; teaser <=30)
    for dkey in ("duration", "duration_sec"):
        if dkey in T:
            dval = T[dkey]
            if not _is_finite_number(dval):
                problems.append(f"teaser: {dkey} must be finite number")
            elif dval <= 0:
                problems.append(f"teaser: {dkey} must be >0")
            elif dval > 30:
                problems.append(f"teaser: {dkey} must be <=30")
    for dkey in ("duration", "duration_sec"):
        if dkey in L:
            dval = L[dkey]
            if not _is_finite_number(dval):
                problems.append(f"long: {dkey} must be finite number")
            elif dval <= 0:
                problems.append(f"long: {dkey} must be >0")

    # --- same sha reject (canonical)
    sha_keys = ("sha256", "sha", "media_sha")
    lhs = next((L.get(k) for k in sha_keys if k in L), None)
    rhs = next((T.get(k) for k in sha_keys if k in T), None)
    lhs_c = _canonical_sha(lhs) if lhs is not None else None
    rhs_c = _canonical_sha(rhs) if rhs is not None else None
    if lhs is not None and lhs_c is None:
        problems.append("long: sha must be 64-hex string")
    if rhs is not None and rhs_c is None:
        problems.append("teaser: sha must be 64-hex string")
    if lhs_c and rhs_c and lhs_c == rhs_c:
        problems.append("long and teaser share same sha")

    return {"ok": not problems, "problems": problems}


def sig(*parts):
    chunks = []
    for p in parts:
        if p is None:
            body = b'N'
        elif p is True:
            body = b'T'
        elif p is False:
            body = b'F'
        elif isinstance(p, int):
            body = b'I' + str(p).encode('ascii')
        elif isinstance(p, float):
            if p != p or p == float('inf') or p == float('-inf'):
                raise ValueError('invalid float')
            body = b'D' + repr(p).encode('ascii')
        elif isinstance(p, str):
            body = b'S' + p.encode('utf-8')
        else:
            raise TypeError('unsupported type')
        chunks.append(len(body).to_bytes(8, 'big') + body)
    msg = b''.join(chunks)
    return hashlib.sha256(msg).hexdigest()[:16]


def _cm():
    try:
        import channel_manifest
    except ImportError:
        from pipeline import channel_manifest
    return channel_manifest


def _require_str(value, allow_none=False):
    if allow_none and value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError("expected string")
    return value


def novelty_check(state, channel, script="", visual="", audio="", hook=""):
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    channel = _require_str(channel)
    channel = channel.strip().lower()
    if not channel:
        raise ValueError("channel must be non-empty")
    script = _require_str(script, allow_none=True)
    visual = _require_str(visual, allow_none=True)
    audio = _require_str(audio, allow_none=True)
    hook = _require_str(hook, allow_none=True)
    try:
        cm = _cm()
    except (ImportError, ModuleNotFoundError):
        raise RuntimeError("channel_manifest unavailable")
    return cm.novelty_gate(state, channel, script=script, visual=visual, audio=audio, hook=hook)


def novelty_record(state, channel, script="", visual="", audio="", hook="", job_id=""):
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    channel = _require_str(channel)
    channel = channel.strip().lower()
    if not channel:
        raise ValueError("channel must be non-empty")
    script = _require_str(script, allow_none=True)
    visual = _require_str(visual, allow_none=True)
    audio = _require_str(audio, allow_none=True)
    hook = _require_str(hook, allow_none=True)
    job_id = _require_str(job_id, allow_none=True)
    try:
        cm = _cm()
    except (ImportError, ModuleNotFoundError):
        raise RuntimeError("channel_manifest unavailable")
    return cm.novelty_record(state, channel, job_id=job_id, script=script, visual=visual, audio=audio, hook=hook)


def _canonical_channel(s):
    """Canonicalize channel name using aliases."""
    s = _normalize_token(s)
    return _CHANNEL_ALIASES.get(s, s)


def isolated_rows(rows, channel):
    if not isinstance(rows, (list, tuple)):
        raise TypeError("rows must be a list or tuple")
    channel = _require_str(channel)
    channel = _canonical_channel(channel)
    if not channel:
        raise ValueError("channel must be non-empty")
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        rc = r.get("channel")
        if isinstance(rc, str):
            rc_c = _canonical_channel(rc)
            if rc_c == channel:
                out.append(dict(r))
    return out


def _normalize_token(s):
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = s.strip().lower()
    s = s.replace("_", "-").replace(" ", "-")
    out = []
    prev_hyphen = False
    for ch in s:
        if ch == "-":
            if not prev_hyphen:
                out.append(ch)
            prev_hyphen = True
        else:
            out.append(ch)
            prev_hyphen = False
    return "".join(out).strip("-")


def schedule_of(post):
    if not isinstance(post, dict):
        raise TypeError("post must be a dict")
    raw_date = post.get("scheduleDate")
    raw_time = post.get("scheduleTime")
    if raw_date is None:
        date_str = ""
    elif not isinstance(raw_date, str):
        raise TypeError("scheduleDate must be a string")
    else:
        date_str = raw_date.strip()
    if raw_time is None:
        time_str = ""
    elif not isinstance(raw_time, str):
        raise TypeError("scheduleTime must be a string")
    else:
        time_str = raw_time.strip()
    if date_str:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date_str):
            raise ValueError("invalid date")
        try:
            y, m, d = (int(part) for part in date_str.split("-"))
            _date(y, m, d)
        except (ValueError, TypeError):
            raise ValueError("invalid date")
    if time_str:
        if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', time_str):
            raise ValueError("invalid time")
        try:
            hh, mm = (int(part) for part in time_str.split(":"))
        except (ValueError, TypeError):
            raise ValueError("invalid time")
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError("invalid time")
    return {"date": date_str, "time": time_str}


def visual_allowed(channel, kind, mode):
    channel = _normalize_token(channel)
    kind = _normalize_token(kind)
    mode = _normalize_token(mode)

    if not channel or not kind or not mode:
        return False
    if channel not in _KNOWN_CHANNELS:
        return False
    if mode in _PAINTING_LIKE_MODES:
        return False

    # Special: 2D/two-character/typography only for snap + bakchodi/comedy/reel
    if mode in ("2d", "two-character", "typography"):
        return channel == "snap" and kind in ("bakchodi", "comedy", "reel")

    # Mode must be a known mode
    if mode not in _KNOWN_MODES:
        return False

    # Kind must be a known kind
    if kind not in _KNOWN_KINDS:
        return False

    # Kind must be allowed for this channel
    if kind not in _ALLOWED_KINDS.get(channel, set()):
        return False

    # Special: shayari/song kinds only allow real-photo/shayari-photo/song-video/real
    if kind in ("shayari", "song", "song-reel", "song-long", "song-teaser"):
        return mode in ("real-photo", "shayari-photo", "song-video", "real")

    # Special: screen-recording/motion-graphic/mockup modes only for ramtech/framewala
    if mode in ("screen-recording", "motion-graphic", "mockup"):
        return channel in ("ramtech", "framewala")

    return True
```

## Draft test — pipeline/tests/test_p0_amal_hardening_15dec.py
```python
# pipeline/tests/test_p0_amal_hardening_15dec.py
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import p0_amal as p0


class TestValidateSongOutputPairHardening(unittest.TestCase):
    def test_max_sec_string_crash(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = "abc"
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertIsInstance(result, dict)
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_sec" in p for p in result["problems"]))

    def test_max_sec_negative(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = -5
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_max_sec_missing(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        del teaser_meta["max_sec"]
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("max_sec" in p for p in result["problems"]))

    def test_max_sec_float(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = 30.9
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_max_sec_bool(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["max_sec"] = True
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_w_float(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["w"] = 1920.0
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_valid_pair(self):
        result = p0.validate_song_output_pair(p0.song_outputs()["long"], p0.song_outputs()["teaser"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["problems"], [])

    def test_sha_case_insensitive(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["sha256"] = "AB" * 32
        teaser_meta["sha256"] = "ab" * 32
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sha" in p for p in result["problems"]))

    def test_sha_with_spaces(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["sha256"] = "a" * 64
        teaser_meta["sha256"] = "  " + "A" * 64 + "  "
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])

    def test_sha_invalid_format(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        long_meta["sha256"] = "nothex"
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sha" in p for p in result["problems"]))

    def test_duration_teaser_too_long(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["duration"] = 300
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])
        self.assertTrue(any("duration" in p for p in result["problems"]))

    def test_duration_teaser_ok(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["duration"] = 20
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertTrue(result["ok"])

    def test_duration_missing_ok(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        # no duration key; should still pass
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertTrue(result["ok"])

    def test_duration_sec_teaser_too_long(self):
        long_meta = dict(p0.song_outputs()["long"])
        teaser_meta = dict(p0.song_outputs()["teaser"])
        teaser_meta["duration_sec"] = 31
        result = p0.validate_song_output_pair(long_meta, teaser_meta)
        self.assertFalse(result["ok"])


class TestScheduleOfHardening(unittest.TestCase):
    def test_invalid_time_plus(self):
        with self.assertRaises(ValueError):
            p0.schedule_of({"scheduleDate": "2025-01-01", "scheduleTime": "+9:30"})

    def test_invalid_time_colon_plus(self):
        with self.assertRaises(ValueError):
            p0.schedule_of({"scheduleDate": "2025-01-01", "scheduleTime": "09:+5"})

    def test_valid_time(self):
        result = p0.schedule_of({"scheduleDate": "2025-01-01", "scheduleTime": "09:05"})
        self.assertEqual(result, {"date": "2025-01-01", "time": "09:05"})

    def test_invalid_date_format(self):
        with self.assertRaises(ValueError):
            p0.schedule_of({"scheduleDate": "2025-1-01", "scheduleTime": "10:00"})

    def test_missing_fields(self):
        result = p0.schedule_of({})
        self.assertEqual(result, {"date": "", "time": ""})


class TestVisualAllowedMatrix(unittest.TestCase):
    def test_snap_bakchodi_2d(self):
        self.assertTrue(p0.visual_allowed("snap", "bakchodi", "2d"))

    def test_snap_shayari_2d_false(self):
        self.assertFalse(p0.visual_allowed("snap", "shayari", "2d"))

    def test_snap_shayari_real_photo(self):
        self.assertTrue(p0.visual_allowed("snap", "shayari", "real-photo"))

    def test_snap_song_real_photo(self):
        self.assertTrue(p0.visual_allowed("snap", "song", "real-photo"))

    def test_ramtech_mockup_screen_recording(self):
        self.assertTrue(p0.visual_allowed("ramtech", "mockup", "screen-recording"))

    def test_framewala_thumbnail_mockup(self):
        self.assertTrue(p0.visual_allowed("framewala", "thumbnail", "mockup"))

    def test_ramtech_shayari_real_photo_false(self):
        self.assertFalse(p0.visual_allowed("ramtech", "shayari", "real-photo"))

    def test_framewala_song_real_photo_false(self):
        self.assertFalse(p0.visual_allowed("framewala", "song", "real-photo"))

    def test_unknown_channel_false(self):
        self.assertFalse(p0.visual_allowed("unknown", "shayari", "real-photo"))

    def test_painting_like_false(self):
        self.assertFalse(p0.visual_allowed("snap", "comedy", "painting"))

    def test_reel_video_all_channels(self):
        self.assertTrue(p0.visual_allowed("snap", "reel", "video"))
        self.assertTrue(p0.visual_allowed("ramtech", "reel", "video"))
        self.assertTrue(p0.visual_allowed("framewala", "reel", "video"))

    def test_ramtech_template_video_false(self):
        self.assertFalse(p0.visual_allowed("ramtech", "template", "video"))

    def test_snap_broll_video_false(self):
        self.assertFalse(p0.visual_allowed("snap", "broll", "video"))

    def test_snap_reel_screen_recording_false(self):
        self.assertFalse(p0.visual_allowed("snap", "reel", "screen-recording"))

    def test_framewala_broll_video_true(self):
        self.assertTrue(p0.visual_allowed("framewala", "broll", "video"))

    def test_ramtech_demo_screen_recording_false(self):
        self.assertFalse(p0.visual_allowed("ramtech", "demo", "screen-recording"))


class TestIsolatedRowsAliases(unittest.TestCase):
    def test_snapbakchod_alias(self):
        rows = [{"channel": "snapbakchod", "id": 1}]
        result = p0.isolated_rows(rows, "snap")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["channel"], "snapbakchod")

    def test_ramtechlabs_alias(self):
        rows = [{"channel": "ramtechlabs", "id": 2}]
        result = p0.isolated_rows(rows, "ramtech")
        self.assertEqual(len(result), 1)

    def test_editing_alias(self):
        rows = [{"channel": "editing", "id": 3}]
        result = p0.isolated_rows(rows, "framewala")
        self.assertEqual(len(result), 1)

    def test_unknown_channel_returns_empty(self):
        rows = [{"channel": "snap", "id": 4}]
        result = p0.isolated_rows(rows, "unknown")
        self.assertEqual(result, [])

    def test_requested_alias(self):
        rows = [{"channel": "snap", "id": 5}]
        result = p0.isolated_rows(rows, "snapbakchod")
        self.assertEqual(len(result), 1)


class TestTypeSafety(unittest.TestCase):
    def test_validate_returns_dict_always(self):
        result = p0.validate_song_output_pair("not dict", {})
        self.assertIsInstance(result, dict)
        result = p0.validate_song_output_pair({}, None)
        self.assertIsInstance(result, dict)

    def test_visual_allowed_returns_bool_always(self):
        self.assertIsInstance(p0.visual_allowed(None, "x", "y"), bool)
        self.assertIsInstance(p0.visual_allowed("snap", 123, "2d"), bool)


if __name__ == "__main__":
    unittest.main()
```

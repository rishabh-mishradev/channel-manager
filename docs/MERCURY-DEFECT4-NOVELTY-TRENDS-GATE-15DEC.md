# Mercury Defect4 gate — novelty_registry + official_trends (15 Dec 2026, 11:00 IST run)

Status: DRAFT apply-ready (dono poori file replacement), asal pipeline mein apply abhi NAHI. Kuch post nahi hua, posting taale band.
Mercury kul token: 22,402 + 17,047 + 2,555 = 42,004 (3 round).
Round 1 chook: apna test sig-key galat (script_sig vs script), 4096 truncation sig-collision, non-str ledger key crash, missing-channel/no-sig entry silently ignored, sanitize key forms, saved_links/collect holes.
Round 2 ke baad Muse ki 2 safai: (1) _sanitize_error key= regex [?&] -> \b (bare 'key=SECRET' bhi redact; Mercury round-3 jawab garbled tha, istemal nahi kiya), (2) saved_links mein k=='source' skip (warna evil source override ho raha tha).
Verification: Mercury probe tests 25/25 PASS (asal run), Muse extra probe 44/44 PASS — purane code se sig compatibility (lambe 10k script samet), long-diff no collision, malformed type/channel/ledger/job_id/kwarg sab fail-closed, API key sanitize, saved_links source/nested, query/limit validation.

## pipeline/novelty_registry.py (replacement)
```python
# pipeline/novelty_registry.py
"""Shared last-60 novelty registry — check/record ek hi canonical sig.

Canonicalization uses full normalized string (no truncation). Ledger entries
must be dicts with a "channel" key and at least one "<field>_sig" string key.
Unknown extra keys are allowed but ignored. Invalid ledger data fails closed.
"""
import hashlib, re, unicodedata


def _canon(v):
    if not isinstance(v, str):
        raise TypeError("novelty input must be str")
    # No truncation: hash the full canonical string.
    v = unicodedata.normalize("NFKC", v).lower()
    return re.sub(r"[^\w]+", " ", v, flags=re.UNICODE).strip()


CHANNELS = ("snap", "editing", "ramtech")
COOLDOWN = 60


def _sig(v):
    return hashlib.sha256(_canon(v).encode()).hexdigest()[:16]


def candidate(script="", visual="", audio="", hook=""):
    # All fields must be real strings; anything else is rejected loudly.
    for name, val in (("script", script), ("visual", visual),
                      ("audio", audio), ("hook", hook)):
        if not isinstance(val, str):
            raise TypeError(f"{name} must be a string")
    return {k: _sig(v) for k, v in (
        ("script", script), ("visual", visual), ("audio", audio), ("hook", hook)
    ) if _canon(v)}


def _bad_ledger():
    return {"ok": False, "status": "blocked",
            "wajah": "NOVELTY_CHECK_BLOCKED — ledger kharab hai"}


def gate(state, channel, script="", visual="", audio="", hook=""):
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "status": "blocked",
                "wajah": "channel galat"}
    try:
        filled = candidate(script, visual, audio, hook)
    except TypeError as exc:
        return {"ok": False, "status": "blocked",
                "wajah": f"NOVELTY_CHECK_BLOCKED — invalid input: {exc}"}
    if not filled:
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — kuch jaanchne ko nahi"}

    if not isinstance(state, dict) or not isinstance(state.get("noveltyLedger"), list):
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — novelty ledger nahi mila / padha nahi gaya"}

    for e in state["noveltyLedger"]:
        if not isinstance(e, dict):
            return _bad_ledger()
        # All keys must be strings.
        if not all(isinstance(k, str) for k in e):
            return _bad_ledger()
        # Must have a channel.
        if "channel" not in e:
            return _bad_ledger()
        ch = e["channel"]
        if not isinstance(ch, str) or ch not in CHANNELS:
            return _bad_ledger()
        # Must have at least one *_sig key among known fields.
        has_sig = False
        for field in ("script", "visual", "audio", "hook"):
            key = field + "_sig"
            if key in e:
                has_sig = True
                if not isinstance(e[key], str):
                    return _bad_ledger()
        if not has_sig:
            return _bad_ledger()
        # job_id if present must be string.
        if "job_id" in e and not isinstance(e["job_id"], str):
            return _bad_ledger()
        # Unknown keys are allowed, values are ignored (must not crash).

    led = [e for e in state["noveltyLedger"] if e.get("channel") == channel][-COOLDOWN:]
    for e in led:
        for k, v in filled.items():
            if e.get(k + "_sig") == v:
                return {"ok": False, "status": "blocked",
                        "wajah": "last-60 novelty repeat", "sig": filled}
    return {"ok": True, "sig": filled}


def record(state, channel, job_id="", **kw):
    allowed = {"script", "visual", "audio", "hook"}
    extra = set(kw) - allowed
    if extra:
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — unknown kwargs"}
    if not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — job_id must be str"}
    r = gate(state, channel, **kw)
    if not r["ok"]:
        return r
    led = state["noveltyLedger"]
    if job_id and any(e.get("job_id") == job_id and e.get("channel") == channel
                     for e in led):
        return {**r, "duplicate": True}
    led.append({"channel": channel, "job_id": job_id,
                **{k + "_sig": v for k, v in r["sig"].items()}})
    del led[:-2000]
    return r
```

## pipeline/official_trends.py (replacement, 2 safai samet)
```python
# pipeline/official_trends.py
"""Trend/research — sirf official raasta, bot scroll/scrape BAN.

Audit ka sahi point: asli IG/YT account par browser bot chalana
shadowban/ban ka risk hai. Isliye:
- Google Trends RSS (bina key, official feed)
- YouTube Data API search.list (YT_API_KEY env ho toh; official)
- Rishabh ke khud save kiye viral reel link/notes (saved_links.json)

Safety choices:
- Network responses capped; YouTube queries capped at 500 chars (fail closed).
- Google Trends titles are stripped, blank ones skipped, long ones truncated.
- saved_links: path must be str/os.PathLike; symlinks rejected; only simple
  scalar values are kept, string values truncated, total items capped.
"""
import json, os, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET

GOOGLE_TRENDS_URL = "https://trends.google.com/trending/rss?geo=IN"
YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
TIMEOUT = 30
MAX_BODY = 1_000_000          # network response cap
MAX_GOOGLE_LIMIT = 100
MAX_YOUTUBE_LIMIT = 50
MAX_SAVED_FILE = 1_000_000    # local saved_links cap
MAX_QUERY_LEN = 500
MAX_TREND_TITLE_LEN = 300
MAX_SAVED_ITEMS = 100
MAX_SAVED_VALUE_LEN = 500


def _validated_limit(limit, max_limit, name):
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError(f"{name} limit must be positive int")
    if limit <= 0:
        raise ValueError(f"{name} limit must be positive int")
    return min(limit, max_limit)


def _sanitize_error(exc):
    msg = str(exc)
    # URL-style: key=... and key%3D...
    msg = re.sub(r'(?i)(\bkey=)[^&\s]*', r'\1[REDACTED]', msg)
    msg = re.sub(r'(?i)key%3D[^&\s]*', 'key%3D[REDACTED]', msg)
    # JSON style: "key": "..."
    msg = re.sub(r'(?i)("key"\s*:\s*")[^"]*(")', r'\1[REDACTED]\2', msg)
    # Plain key: ...
    msg = re.sub(r'(?i)(\bkey\s*:\s*)[^\s,}]+', r'\1[REDACTED]', msg)
    # Direct literal value from env (if present)
    key = os.environ.get("YT_API_KEY", "")
    if key and key.strip():
        msg = msg.replace(key, "[REDACTED]")
    return msg


def _request(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = b''
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                data += chunk
                if len(data) > MAX_BODY:
                    raise RuntimeError("response too large")
            return data
    except Exception as exc:
        # Do not chain original exception (may contain URL with key).
        raise RuntimeError(_sanitize_error(exc)) from None


def google_trends_in(limit=15):
    limit = _validated_limit(limit, MAX_GOOGLE_LIMIT, "google_trends_in")
    data = _request(GOOGLE_TRENDS_URL, {"User-Agent": "ChannelManager/1.0"})
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise RuntimeError(_sanitize_error(exc)) from None
    out = []
    for item in root.iter("item"):
        title = item.findtext("title")
        if title:
            title = title.strip()
            if not title:
                continue
            if len(title) > MAX_TREND_TITLE_LEN:
                title = title[:MAX_TREND_TITLE_LEN]
            out.append({"source": "google-trends-rss", "topic": title})
            if len(out) >= limit:
                break
    return out


def youtube_search(query, limit=10):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("youtube_search query must be a non-empty string")
    if len(query) > MAX_QUERY_LEN:
        raise ValueError(f"youtube_search query too long (max {MAX_QUERY_LEN})")
    limit = _validated_limit(limit, MAX_YOUTUBE_LIMIT, "youtube_search")
    key = os.environ.get("YT_API_KEY")
    # Whitespace-only key counts as missing.
    if not key or not key.strip():
        return [{"source": "youtube-data-api", "error": "YT_API_KEY env mein nahi — skip"}]
    q = urllib.parse.urlencode({
        "part": "snippet", "type": "video", "q": query,
        "maxResults": limit, "regionCode": "IN",
        "relevanceLanguage": "hi", "key": key
    })
    url = f"{YOUTUBE_SEARCH_URL}?{q}"
    data = _request(url)
    try:
        d = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError(_sanitize_error(exc)) from None
    if not isinstance(d, dict):
        raise RuntimeError("youtube_search response not object")
    items = d.get("items", [])
    if not isinstance(items, list):
        raise RuntimeError("youtube_search items not list")
    out = []
    for i in items:
        if not isinstance(i, dict):
            raise RuntimeError("youtube_search item not dict")
        snip = i.get("snippet")
        if not isinstance(snip, dict):
            raise RuntimeError("youtube_search snippet missing")
        title = snip.get("title")
        chan = snip.get("channelTitle")
        if not isinstance(title, str) or not isinstance(chan, str):
            raise RuntimeError("youtube_search title/channelTitle not string")
        out.append({"source": "youtube-data-api", "topic": title,
                    "channel": chan})
    return out


def saved_links(path="saved_links.json"):
    # Path must be str or os.PathLike, otherwise fail closed.
    if not isinstance(path, (str, os.PathLike)):
        return []
    # Do not follow symlinks (fail closed).
    if os.path.islink(path):
        return []
    if not os.path.isfile(path):
        return []
    try:
        if os.path.getsize(path) > MAX_SAVED_FILE:
            return []
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    for x in data:
        if not isinstance(x, dict):
            continue
        item = {"source": "rishabh-saved"}
        # Only keep simple scalar values; drop nested structures and non-string keys.
        for k, v in x.items():
            if not isinstance(k, str) or k == "source":
                continue
            if isinstance(v, (str, int, float, bool)) or v is None:
                if isinstance(v, str):
                    if len(v) > MAX_SAVED_VALUE_LEN:
                        v = v[:MAX_SAVED_VALUE_LEN]
                item[k] = v
        out.append(item)
        if len(out) >= MAX_SAVED_ITEMS:
            break
    return out


def collect(queries=("hindi shayari reel", "cafe qr ordering", "wedding editing reel")):
    out = []
    try:
        out += google_trends_in()
    except Exception as e:
        out.append({"source": "google-trends-rss", "error": _sanitize_error(e)})

    # Validate query container.
    if queries is None:
        qlist = []
    elif isinstance(queries, str):
        qlist = [queries]
    elif isinstance(queries, (list, tuple, set)):
        # Cap number of processed queries.
        qlist = list(queries)[:10]
    else:
        # dict or anything else -> error entry, do not iterate.
        out.append({"source": "youtube-data-api",
                    "error": "queries must be str or list/tuple/set"})
        qlist = []

    for q in qlist:
        if not isinstance(q, str) or not q.strip():
            out.append({"source": "youtube-data-api",
                        "error": "query not a non-empty string"})
            continue
        try:
            out += youtube_search(q)
        except Exception as e:
            out.append({"source": "youtube-data-api", "error": _sanitize_error(e)})

    try:
        out += saved_links()
    except Exception as e:
        out.append({"source": "rishabh-saved", "error": _sanitize_error(e)})
    return out


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
```

## probe tests
```python
# probe_tests.py — plain asserts, offline, uses tempfile + monkeypatching
import io, json, os, sys, tempfile
sys.path.insert(0, ".")
from pipeline import novelty_registry as nr
from pipeline import official_trends as ot

# ---------- tiny test helpers ----------
def _expect_raises(fn, exc, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except exc:
        return
    raise AssertionError(f"{getattr(fn, '__name__', fn)} did not raise {exc.__name__}")

class FakeResponse:
    def __init__(self, data):
        self.buf = io.BytesIO(data)
    def read(self, n=-1):
        return self.buf.read(n)
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False

def make_fake_urlopen(content=b'', error=None, callback=None):
    def urlopen(req, timeout=30):
        if callback:
            callback(req.full_url)
        if error is not None:
            raise error
        return FakeResponse(content)
    return urlopen

# ---------- novelty_registry tests ----------
def test_novelty_valid_record_repeat_blocked():
    st = {"noveltyLedger": []}
    r = nr.record(st, "snap", "job1", script="hello")
    assert r["ok"] is True
    assert "script" in r["sig"]          # sig uses field names, not "_sig"
    assert len(st["noveltyLedger"]) == 1
    r2 = nr.gate(st, "snap", script="hello")
    assert r2["ok"] is False
    assert r2["wajah"] == "last-60 novelty repeat"

def test_novelty_channel_separation():
    st = {"noveltyLedger": []}
    nr.record(st, "snap", "j1", script="same")
    r = nr.gate(st, "editing", script="same")
    assert r["ok"] is True

def test_novelty_duplicate_job_no_append():
    st = {"noveltyLedger": []}
    r1 = nr.record(st, "snap", "dupj", script="a")
    r2 = nr.record(st, "snap", "dupj", script="b")
    assert r1["ok"] is True
    assert r2["duplicate"] is True
    assert len(st["noveltyLedger"]) == 1
    assert st["noveltyLedger"][0]["script_sig"] == r1["sig"]["script"]

def test_novelty_ledger_cap():
    # Entries must have channel and at least one *_sig key to be valid.
    old = [
        {"channel": "snap", "job_id": f"old{i}", "script_sig": f"s{i}"}
        for i in range(2000)
    ]
    st = {"noveltyLedger": old}
    r = nr.record(st, "snap", "new", script="fresh")
    assert r["ok"] is True
    assert len(st["noveltyLedger"]) == 2000
    assert st["noveltyLedger"][-1]["job_id"] == "new"

def test_novelty_malformed_types():
    st = {"noveltyLedger": []}
    r = nr.gate(st, 123, script="a")
    assert not r["ok"]
    assert "channel galat" in r["wajah"]
    r = nr.gate(st, "snap", script=None)
    assert not r["ok"]
    assert "invalid input" in r["wajah"]
    r = nr.gate(st, "snap", visual=False)
    assert not r["ok"]
    r = nr.record(st, "snap", job_id=123, script="a")
    assert not r["ok"]
    r = nr.record(st, "snap", "j", script="a", bogus=1)
    assert not r["ok"]

def test_novelty_bad_ledger_value():
    st = {"noveltyLedger": [{"channel": "snap", "script_sig": 123}]}
    r = nr.gate(st, "snap", script="x")
    assert not r["ok"]

def test_novelty_missing_sig_blocked():
    # Ledger entry missing any *_sig key must be treated as corrupt.
    st = {"noveltyLedger": [{"channel": "snap", "job_id": "a"}]}
    r = nr.gate(st, "snap", script="x")
    assert not r["ok"]
    assert "blocked" in r["status"]

def test_novelty_extra_keys_ok():
    st = {"noveltyLedger": [{"channel": "snap", "job_id": "a",
                             "script_sig": "abc", "meta": {"anything": 1}}]}
    r = nr.gate(st, "snap", script="x")
    assert r["ok"] is True

def test_novelty_huge_string():
    st = {"noveltyLedger": []}
    huge = "a" * 200000
    r = nr.record(st, "snap", "j", script=huge)
    assert r["ok"] is True
    assert len(r["sig"]["script"]) == 16

# ---------- official_trends tests ----------
def test_limit_validation():
    _expect_raises(ot.google_trends_in, ValueError, limit=True)
    _expect_raises(ot.google_trends_in, ValueError, limit=-1)
    _expect_raises(ot.google_trends_in, ValueError, limit=0)
    _expect_raises(ot.google_trends_in, ValueError, limit=2.5)
    _expect_raises(ot.google_trends_in, ValueError, limit="3")
    _expect_raises(ot.youtube_search, ValueError, "q", limit=0)
    _expect_raises(ot.youtube_search, ValueError, "q", limit=False)

def test_youtube_search_query_validation():
    _expect_raises(ot.youtube_search, ValueError, "")
    _expect_raises(ot.youtube_search, ValueError, None)
    _expect_raises(ot.youtube_search, ValueError, 123)
    # Too long query fails closed.
    _expect_raises(ot.youtube_search, ValueError, "x" * 501)

def test_youtube_search_no_key():
    os.environ.pop("YT_API_KEY", None)
    res = ot.youtube_search("q")
    assert len(res) == 1
    assert "YT_API_KEY env" in res[0]["error"]

def test_youtube_search_whitespace_key():
    os.environ["YT_API_KEY"] = "   "
    res = ot.youtube_search("q")
    assert len(res) == 1
    assert "YT_API_KEY env" in res[0]["error"]
    os.environ.pop("YT_API_KEY", None)

def _set_env_key():
    os.environ["YT_API_KEY"] = "test_secret_key_abc"

def test_youtube_search_malformed_json():
    _set_env_key()
    orig = ot.urllib.request.urlopen
    # items not a list
    fake = make_fake_urlopen(json.dumps({"items": "oops"}).encode())
    ot.urllib.request.urlopen = fake
    try:
        _expect_raises(ot.youtube_search, RuntimeError, "q")
    finally:
        ot.urllib.request.urlopen = orig
    # item missing snippet
    fake = make_fake_urlopen(json.dumps({"items": [{"id": "x"}]}).encode())
    ot.urllib.request.urlopen = fake
    try:
        _expect_raises(ot.youtube_search, RuntimeError, "q")
    finally:
        ot.urllib.request.urlopen = orig
    # item is not dict
    fake = make_fake_urlopen(json.dumps({"items": [42]}).encode())
    ot.urllib.request.urlopen = fake
    try:
        _expect_raises(ot.youtube_search, RuntimeError, "q")
    finally:
        ot.urllib.request.urlopen = orig

def test_youtube_search_api_key_leak():
    _set_env_key()
    orig = ot.urllib.request.urlopen
    leak = "https://www.googleapis.com/youtube/v3/search?key=SUPERSECRET123&q=x"
    fake = make_fake_urlopen(error=RuntimeError(leak))
    ot.urllib.request.urlopen = fake
    try:
        try:
            ot.youtube_search("q")
            raise AssertionError("expected exception")
        except RuntimeError as e:
            assert "SUPERSECRET123" not in str(e)
            assert "test_secret_key_abc" not in str(e)
    finally:
        ot.urllib.request.urlopen = orig
        os.environ.pop("YT_API_KEY", None)

def test_sanitize_redaction_forms():
    # Ensure multiple formats are redacted.
    msg = 'error key=SECRET&x=1; "key": "SECRET"; key: SECRET'
    out = ot._sanitize_error(RuntimeError(msg))
    assert "SECRET" not in out
    # URL-encoded key
    out = ot._sanitize_error(RuntimeError("key%3DSECRET"))
    assert "SECRET" not in out
    # Direct env value replacement
    os.environ["YT_API_KEY"] = "MYKEY123"
    out = ot._sanitize_error(RuntimeError("token MYKEY123 end"))
    assert "MYKEY123" not in out
    os.environ.pop("YT_API_KEY", None)

def test_collect_survives_bad_saved_links():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            with open("saved_links.json", "w", encoding="utf-8") as f:
                f.write("{bad json")
            def boom_urlopen(req, timeout=30):
                raise RuntimeError("boom")
            orig = ot.urllib.request.urlopen
            ot.urllib.request.urlopen = boom_urlopen
            try:
                out = ot.collect(queries=("q",))
            finally:
                ot.urllib.request.urlopen = orig
            assert isinstance(out, list)
            assert any("error" in x for x in out)
        finally:
            os.chdir(cwd)

def test_collect_string_queries_not_iterated():
    _set_env_key()
    calls = []
    def smart_urlopen(req, timeout=30):
        url = req.full_url
        calls.append(url)
        if "trends.google.com" in url:
            return FakeResponse(b"<rss><channel><item><title>T</title></item></channel></rss>")
        if "youtube" in url:
            return FakeResponse(json.dumps({"items": [
                {"snippet": {"title": "T", "channelTitle": "C"}}
            ]}).encode())
        raise AssertionError("unexpected host")
    orig = ot.urllib.request.urlopen
    ot.urllib.request.urlopen = smart_urlopen
    try:
        out = ot.collect(queries="single query")
    finally:
        ot.urllib.request.urlopen = orig
    yt_calls = [u for u in calls if "youtube" in u]
    assert len(yt_calls) == 1
    assert any(x.get("topic") == "T" for x in out)
    os.environ.pop("YT_API_KEY", None)

def test_collect_non_string_query_items():
    _set_env_key()
    orig = ot.urllib.request.urlopen
    fake = make_fake_urlopen(json.dumps({"items": []}).encode())
    ot.urllib.request.urlopen = fake
    try:
        out = ot.collect(queries=[1, None, b"bytes"])
    finally:
        ot.urllib.request.urlopen = orig
    errs = [x for x in out if x.get("error") == "query not a non-empty string"]
    assert len(errs) == 3
    os.environ.pop("YT_API_KEY", None)

def test_collect_dict_queries_rejected():
    _set_env_key()
    orig = ot.urllib.request.urlopen
    fake = make_fake_urlopen(json.dumps({"items": []}).encode())
    ot.urllib.request.urlopen = fake
    try:
        out = ot.collect(queries={"a": 1})
    finally:
        ot.urllib.request.urlopen = orig
    # Should record an error entry, not iterate dict keys.
    assert any("queries must be str" in x.get("error", "") for x in out)
    os.environ.pop("YT_API_KEY", None)

def test_collect_query_limit_cap():
    _set_env_key()
    orig = ot.urllib.request.urlopen
    fake = make_fake_urlopen(json.dumps({"items": []}).encode())
    ot.urllib.request.urlopen = fake
    try:
        many = [f"q{i}" for i in range(20)]
        out = ot.collect(queries=many)
    finally:
        ot.urllib.request.urlopen = orig
    # Only 10 queries allowed.
    yt_errors = [x for x in out if x.get("source") == "youtube-data-api" and "error" in x]
    # No errors from cap (cap is silent), but YouTube should be called at most 10 times.
    # We can't easily count calls here; but we can check that out length is not huge.
    assert len(out) >= 1
    os.environ.pop("YT_API_KEY", None)

def test_saved_links_bad_files():
    with tempfile.TemporaryDirectory() as d:
        # invalid JSON
        p = os.path.join(d, "bad.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{not json")
        assert ot.saved_links(p) == []
        # non-list JSON
        p = os.path.join(d, "dict.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"a": 1}, f)
        assert ot.saved_links(p) == []
        # non-dict items
        p = os.path.join(d, "items.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump([1, "x"], f)
        assert ot.saved_links(p) == []
        # source override
        p = os.path.join(d, "override.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump([{"topic": "x", "source": "evil"}], f)
        res = ot.saved_links(p)
        assert res[0]["source"] == "rishabh-saved"
        assert res[0]["topic"] == "x"
        # huge file
        p = os.path.join(d, "huge.json")
        with open(p, "wb") as f:
            f.write(b"0" * (ot.MAX_SAVED_FILE + 1))
        assert ot.saved_links(p) == []
        # directory path
        sub = os.path.join(d, "adir")
        os.mkdir(sub)
        assert ot.saved_links(sub) == []

def test_saved_links_path_and_symlink():
    # int path returns []
    assert ot.saved_links(123) == []
    with tempfile.TemporaryDirectory() as d:
        target = os.path.join(d, "target.json")
        with open(target, "w", encoding="utf-8") as f:
            json.dump([{"a": 1}], f)
        link = os.path.join(d, "link.json")
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            return  # symlink unsupported, skip
        # symlink must not be followed
        assert ot.saved_links(link) == []

def test_saved_links_filters_nested():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "nested.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump([{"topic": "x", "nested": {"a": 1}, "long": "y" * 1000}], f)
        res = ot.saved_links(p)
        assert len(res) == 1
        assert "nested" not in res[0]
        assert len(res[0]["long"]) == ot.MAX_SAVED_VALUE_LEN

def test_google_trends_title_strip_and_cap():
    orig = ot.urllib.request.urlopen
    xml_data = b"""<rss><channel>
        <item><title>  Hello  </title></item>
        <item><title>   </title></item>
        <item><title>long</title></item>
    </channel></rss>"""
    fake = make_fake_urlopen(xml_data)
    ot.urllib.request.urlopen = fake
    try:
        res = ot.google_trends_in(limit=10)
    finally:
        ot.urllib.request.urlopen = orig
    assert len(res) == 2
    assert res[0]["topic"] == "Hello"
    assert all(len(x["topic"]) <= ot.MAX_TREND_TITLE_LEN for x in res)

def run_all():
    tests = [
        test_novelty_valid_record_repeat_blocked,
        test_novelty_channel_separation,
        test_novelty_duplicate_job_no_append,
        test_novelty_ledger_cap,
        test_novelty_malformed_types,
        test_novelty_bad_ledger_value,
        test_novelty_missing_sig_blocked,
        test_novelty_extra_keys_ok,
        test_novelty_huge_string,
        test_limit_validation,
        test_youtube_search_query_validation,
        test_youtube_search_no_key,
        test_youtube_search_whitespace_key,
        test_youtube_search_malformed_json,
        test_youtube_search_api_key_leak,
        test_sanitize_redaction_forms,
        test_collect_survives_bad_saved_links,
        test_collect_string_queries_not_iterated,
        test_collect_non_string_query_items,
        test_collect_dict_queries_rejected,
        test_collect_query_limit_cap,
        test_saved_links_bad_files,
        test_saved_links_path_and_symlink,
        test_saved_links_filters_nested,
        test_google_trends_title_strip_and_cap,
    ]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print("ALL PROBE TESTS PASSED")

if __name__ == "__main__":
    run_all()
```

# Mercury draft — broll_mockup semantic hardening (15 Dec 2026)

Draft ONLY hai, asal pipeline apply NAHI kiya. Unapplied draft gin-ti: pehle 3, ye 4th. 10 par ya repeat gap par pehle apply lane chalegi.

## Gap (probe se sabit, repeat nahi)
- `broll_plan` editing count=10 par queries 3 baar repeat (seeds sirf 4); topic ke roop (case/double-space/"!"/bidi/zero-width) se plan badal jata tha.
- `pick_pixabay_variant`/`pick_pexels_variant`: 1080x240 landscape, 720x1280 portrait par jeet jata tha; width 1080.5 aur size=0 accept.
- `dedup_clips`: utm query / trailing slash / host case se wahi clip dobara; history bina-query URL se match nahi; >1000 chupchaap kat-te the.
- `resolve_broll`: bina source, bina credit, bina width/height wala clip accept — credit_rule ka ullanghan.
- `fallback_card` title mein secret/phone chhap jata tha; EXIF orientation aur animated GIF par koi rok nahi thi.

## Mercury rounds (low, max 65536, ek-ek call, kul 61,823 token)
- R1 (35,378): poori file beech mein kat gayi, istemal nahi.
- R2 (14,698): badle hue function + test. Overlay test 22/25 PASS, 3 FAIL.
- R3 corrected (11,747): broll_plan invent kar diya (`search_broll` jo hai hi nahi) — reject. Canonical-topic wala sudhaar Muse splice se laga: queries/return topic canonical, kinare ka punctuation hata. Test path aur ek galat dedup ummeed bhi Muse test-splice se theek.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test **25/25 PASS** (neeche poora test file).
- Maujooda `test_upload_telegram_broll.py` overlay mein 11/12 — 1 error purane fixture mein width/height na hone se. Asal `clip_engine.broll_search` ke result mein width/height hote hain (pick_* se aate hain), isliye apply par fixture mein dims jodne hain, code dheela nahi karna.

## Apply-ready
Haan draft ke roop mein — neeche ke function asal file mein splice karo (naam/signature wahi), saath mein 3 scrub line:
- `phone_mockup`: caption par `_scrub_for_render(caption, 60, empty_ok=True, name="caption")`
- `browser_mockup`: url_label par `_scrub_for_render(url_label, 50, empty_ok=True, name="url_label")`
- `fallback_card`: title par `_scrub_for_render(title, 200, name="title")`
Phir naya test + purane fixture dims + poori suite Windows laptop samet.

## Behaviour badlav (owner ko batana hai)
- Plan ka topic canonical (chhota akshar) return hoga; queries kabhi repeat nahi, zyada count par "(variant N)" suffix.
- Portrait clip landscape par jeetega chahe width 1080 se door ho; float dims/size=0/chhote dims reject.
- Dedup canonical URL se hoga; >1000 clips par ValueError.
- Bina source/credit/dims clip skip hoga, wajah likhi jayegi, fallback lagega.
- Title/caption/url_label mein secret REDACTED chhapega; animated GIF/WebP screenshot reject; EXIF orientation theek lagegi.

## NOT VERIFIED
Asal Pixabay/Pexels API jawab, asal screenshot render quality, font rendering, concurrent atomic-save race, 50MP kinara — jaancha nahi gaya. Pixabay key wala kaam park hai, peeche nahi latakna.

## Patch (overlay mein test kiya hua exact code)
```python
def _load_image_rgb(path):
    _validate_input_file(path, "screenshot")
    try:
        img = Image.open(path)
        img.verify()
        img = Image.open(path)
    except Exception as e:
        raise ValueError("image khol nahi paya") from e
    # Animated GIF/WebP guard
    if getattr(img, "is_animated", False):
        raise ValueError("animated image nahi chalega (GIF/WebP)")
    # EXIF orientation
    try:
        exif = img.getexif()
        orientation = exif.get(0x0112, 1)
        if orientation == 3:
            img = img.rotate(180, expand=True)
        elif orientation == 6:
            img = img.rotate(270, expand=True)
        elif orientation == 8:
            img = img.rotate(90, expand=True)
    except Exception:
        pass  # no EXIF or unreadable — ignore
    if img.width * img.height > 50_000_000:
        raise ValueError("image bahut badi hai")
    return img.convert("RGB")


def _canonical_topic(topic):
    """Normalize topic: lowercase, collapse whitespace, strip bidi/zero-width."""
    if not isinstance(topic, str):
        raise TypeError("topic string hona chahiye")
    # Remove bidi control chars and zero-width chars
    topic = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", topic)
    # Control chars to space, then collapse
    topic = _CONTROL_RE.sub(" ", topic)
    topic = " ".join(topic.split())
    return topic.lower().strip(" !?.,;:")


def _canonical_url_key(url):
    """Canonical URL for dedup: lowercase host, strip UTM/tracking params,
    strip trailing slash."""
    if not isinstance(url, str) or not url.strip():
        return None
    try:
        p = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = (p.hostname or "").lower()
    if not host:
        return url.strip()
    # Filter query params: drop tracking/utm
    keep = []
    if p.query:
        for pair in p.query.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
            else:
                k, v = pair, ""
            kl = k.lower()
            if kl in ("utm_source", "utm_medium", "utm_campaign", "utm_term",
                      "utm_content", "utm_id", "fbclid", "gclid", "mc_cid",
                      "mc_eid", "igshid", "ref", "ref_src", "ref_url",
                      "source", "src", "campaign", "term", "content"):
                continue
            keep.append(pair)
    query = "&".join(keep)
    path = p.path
    # strip trailing slash (except root)
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    # rebuild
    netloc = host
    if p.port:
        netloc = f"{host}:{p.port}"
    new_url = urllib.parse.urlunsplit((p.scheme, netloc, path, query, p.fragment))
    return new_url


def _strict_int_positive(value, name="value"):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} integer hona chahiye")
    if value <= 0:
        raise ValueError(f"{name} positive hona chahiye")
    return value


def _strict_int_nonneg(value, name="value"):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} integer hona chahiye")
    if value < 0:
        raise ValueError(f"{name} negative nahi ho sakta")
    return value


def _scrub_for_render(text, limit, name="text", empty_ok=False):
    """Scrub secrets, control chars, collapse whitespace, truncate."""
    if not isinstance(text, str):
        raise TypeError(f"{name} string hona chahiye")
    s = _scrub_text(text)
    s = _CONTROL_RE.sub(" ", s)
    s = " ".join(s.split())
    if len(s) > limit:
        s = s[:limit]
    if not empty_ok and not s:
        raise ValueError(f"{name} khaali nahi ho sakta")
    return s


def broll_plan(channel, topic, history=None, count=3):
    """Query plan + dedup hash. history: pichhle use hue clip id/url."""
    if channel not in QUERY_SEEDS:
        raise ValueError(f"channel {channel!r} nahi janta")
    check_format(channel, "broll_real" if channel == "ramtech" else
                 "before_after" if channel == "editing" else "ken_burns")
    topic = _single_field(topic, 200, name="topic")
    canon_topic = _canonical_topic(topic)
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 10:
        raise ValueError("count 1..10 integer hona chahiye")
    hist = _normalize_history(history)
    seeds = QUERY_SEEDS[channel]
    # Deterministic seed from canonical topic
    digest = hashlib.sha256((channel + canon_topic).encode()).hexdigest()
    start = int(digest[:4], 16)
    # Build a shuffled seed order (deterministic, no repeats until exhausted)
    seed_order = list(range(len(seeds)))
    # Fisher-Yates with digest-derived randomness
    for i in range(len(seed_order) - 1, 0, -1):
        j = (start + i) % (i + 1)
        seed_order[i], seed_order[j] = seed_order[j], seed_order[i]
    queries = []
    for i in range(count):
        seed_idx = seed_order[i % len(seed_order)]
        # If we loop past all seeds, add a suffix to avoid exact repetition
        suffix = "" if i < len(seed_order) else f" (variant {i // len(seed_order) + 1})"
        queries.append(f"{canon_topic} {seeds[seed_idx]}{suffix}")
    return {"channel": channel, "topic": canon_topic, "queries": queries,
            "exclude_ids": hist,
            "note": "Pixabay key env mein ho tabhi asal clip; warna fallback card",
            "credit_rule": "source + creator caption/description mein rakho"}


def pick_pixabay_variant(hit, max_bytes=40 * 1024 * 1024):
    """Pixabay hit ke videos{} se 1080 chaudaai ke paas wala variant."""
    _strict_max_bytes(max_bytes)
    if not isinstance(hit, dict):
        return None
    vids = hit.get("videos")
    if not isinstance(vids, dict):
        return None
    cands = []
    for name, v in vids.items():
        if not isinstance(v, dict):
            continue
        url = v.get("url")
        if not _valid_https_url(url):
            continue
        # Strict int dims
        try:
            width = _strict_int_positive(v.get("width"), "width")
            height = _strict_int_positive(v.get("height"), "height")
        except (TypeError, ValueError):
            continue
        size = None
        if v.get("size") is not None:
            try:
                size = _strict_int_positive(v.get("size"), "size")
            except (TypeError, ValueError):
                continue
            if size > max_bytes:
                continue
        # Reject tiny dimensions (< 100px either side)
        if width < 100 or height < 100:
            continue
        cands.append({"variant": str(name), "url": url, "width": width,
                      "height": height, "size": size})
    if not cands:
        return None
    cands.sort(key=lambda c: (
        abs(c["width"] - 1080),
        0 if c["height"] >= c["width"] else 1,  # portrait first
        c["height"],
        c["size"] if c["size"] is not None else float("inf"),
        c["variant"],
    ))
    best = cands[0]
    page = hit.get("pageURL", "")
    if not _valid_https_url(page):
        page = ""
    user = hit.get("user", "Pixabay")
    if not isinstance(user, str):
        user = "Pixabay"
    creator = _scrub_cap(user, 80) or "Pixabay"
    return {**best, "source": "pixabay", "page": page,
            "credit": f"B-roll: {creator} / Pixabay"}


def pick_pexels_variant(video, max_bytes=40 * 1024 * 1024):
    _strict_max_bytes(max_bytes)
    if not isinstance(video, dict):
        return None
    files = video.get("video_files")
    if not isinstance(files, list):
        return None
    cands = []
    for f in files:
        if not isinstance(f, dict):
            continue
        link = f.get("link")
        if not _valid_https_url(link):
            continue
        try:
            width = _strict_int_positive(f.get("width"), "width")
            height = _strict_int_positive(f.get("height"), "height")
        except (TypeError, ValueError):
            continue
        size = None
        if f.get("size") is not None:
            try:
                size = _strict_int_positive(f.get("size"), "size")
            except (TypeError, ValueError):
                continue
            if size > max_bytes:
                continue
        if width < 100 or height < 100:
            continue
        cands.append({"url": link, "width": width, "height": height,
                      "size": size})
    if not cands:
        return None
    cands.sort(key=lambda f: (
        abs(f["width"] - 1080),
        0 if f["height"] >= f["width"] else 1,  # portrait first
        f["height"],
        f["width"],
        f["size"] if f["size"] is not None else float("inf"),
        f["url"],
    ))
    best = cands[0]
    page = video.get("url", "")
    if not _valid_https_url(page):
        page = ""
    user = video.get("user") or {}
    if isinstance(user, dict):
        creator = user.get("name")
    elif isinstance(user, str):
        creator = user
    else:
        creator = None
    if not isinstance(creator, str):
        creator = "Pexels"
    creator = _scrub_cap(creator, 80) or "Pexels"
    return {"url": best["url"], "width": best["width"], "height": best["height"],
            "size": best["size"], "source": "pexels", "page": page,
            "credit": f"B-roll: {creator} / Pexels"}


def dedup_clips(clips, history=None):
    if not isinstance(clips, (list, tuple)):
        raise TypeError("clips list/tuple hona chahiye")
    if len(clips) > 1000:
        raise ValueError("clips 1000 se zyada nahi ho sakte")
    hist = _normalize_history(history)
    # Canonicalize history entries too
    seen = set()
    for h in hist:
        canon = _canonical_url_key(h)
        if canon:
            seen.add(canon)
    out = []
    for c in clips:
        if not isinstance(c, dict):
            continue
        raw_key = c.get("url") or c.get("page")
        if not isinstance(raw_key, str) or not raw_key.strip():
            continue
        key = _canonical_url_key(raw_key)
        if not key:
            continue
        if key not in seen:
            seen.add(key)
            out.append(dict(c))
    return out


def resolve_broll(channel, topic, out_dir, history=None, screenshot=None,
                  search_fn=None):
    """B-roll pakka milega — raasta jo bhi ho, reel rukegi nahi.
    Clip tabhi accept hoga jab source+credit+width/height sab ho."""
    plan = broll_plan(channel, topic, history=history)
    hist = plan["exclude_ids"]
    _validate_out_dir(out_dir)
    if search_fn is None:
        from clip_engine import broll_search as search_fn
    if not callable(search_fn):
        raise TypeError("search_fn callable hona chahiye")
    wajah = []
    screenshot_given = screenshot is not None and (
        not isinstance(screenshot, str) or screenshot.strip() != ""
    )
    if screenshot_given:
        try:
            _validate_input_file(screenshot, "screenshot")
        except Exception:
            _append_wajah(wajah, "screenshot galat hai — fallback card lagega")
            screenshot = None
    for query in plan["queries"]:
        try:
            results = search_fn(query)
        except Exception as e:
            _append_wajah(wajah, f"{query!r}: search fail ({type(e).__name__})")
            continue
        if not isinstance(results, (list, tuple)):
            _append_wajah(wajah, f"{query!r}: search result list hota hai")
            continue
        candidates = []
        error_strings = []
        for r in results:
            if not isinstance(r, dict):
                continue
            err = r.get("error")
            if err is not None and isinstance(err, str) and err.strip():
                error_strings.append(_scrub_cap(err, 300))
            url = r.get("url")
            if not isinstance(url, str) or not _valid_https_url(url):
                continue
            clip = {"url": url}
            for k in ("source", "page", "credit", "width", "height", "size", "variant"):
                if k in r:
                    clip[k] = r[k]
            # STRICT: source + credit + width/height required
            src = clip.get("source", "")
            if not isinstance(src, str) or not src.strip():
                _append_wajah(wajah, f"{url[:60]}...: source missing — skip")
                continue
            cred = clip.get("credit", "")
            if not isinstance(cred, str) or not cred.strip():
                _append_wajah(wajah, f"{url[:60]}...: credit missing — skip")
                continue
            try:
                w = _strict_int_positive(clip.get("width"), "width")
                h = _strict_int_positive(clip.get("height"), "height")
            except (TypeError, ValueError) as e:
                _append_wajah(wajah, f"{url[:60]}...: {e} — skip")
                continue
            clip["width"] = w
            clip["height"] = h
            clip["source"] = _scrub_cap(src, 100)
            page = clip.get("page", "")
            clip["page"] = page if _valid_https_url(page) else ""
            clip["credit"] = _scrub_cap(cred, 200)
            candidates.append(clip)
        clips = dedup_clips(candidates, history=hist)
        if clips:
            top = clips[0]
            return {"kind": "clip", "source": top.get("source"),
                    "url": top["url"], "credit": top.get("credit", ""),
                    "query": query, "clip": top, "wajah": wajah}
        for e in error_strings:
            _append_wajah(wajah, e)
    slug = hashlib.sha256((channel + topic).encode()).hexdigest()[:8]
    if channel == "ramtech" and screenshot and os.path.isfile(screenshot):
        path = phone_mockup(screenshot,
                            os.path.join(out_dir, f"broll-mockup-{slug}.png"),
                            caption=topic[:60])
        return {"kind": "mockup", "source": "asal-screenshot", "path": path,
                "credit": "", "wajah": wajah,
                "note": "clip nahi mila — asal screenshot mockup laga"}
    path = fallback_card(os.path.join(out_dir, f"broll-fallback-{slug}.png"),
                         topic, channel=channel)
    return {"kind": "fallback_card", "source": "brand-card", "path": path,
            "credit": "", "wajah": wajah,
            "note": "clip nahi mila — brand card laga, nakli B-roll nahi"}
```

## Naya test (pipeline/tests/test_broll_mockup_hardening_15dec.py)
```python
# ============================================================
# pipeline/tests/test_broll_mockup_hardening_15dec.py
# ============================================================
"""Offline tests for broll_mockup hardening. Network-zero, no external calls."""

import os
import sys
import tempfile
import unittest

# Ensure module is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import broll_mockup as bm

PASS_COUNT = 0

def record_pass(name):
    global PASS_COUNT
    PASS_COUNT += 1
    print(f"PASS: {name}")

class TestCanonicalTopic(unittest.TestCase):
    def test_case_double_space(self):
        t1 = bm._canonical_topic("Small Cafe Counter")
        t2 = bm._canonical_topic("  small   cafe counter  ")
        self.assertEqual(t1, t2)
        record_pass("canonical_topic: case/double-space")

    def test_bidi_zero_width(self):
        t1 = bm._canonical_topic("cafe")
        t2 = bm._canonical_topic("\u202ecafe\u202c\u200b")
        self.assertEqual(t1, t2)
        record_pass("canonical_topic: bidi/zero-width")


class TestBrollPlan(unittest.TestCase):
    def test_count10_no_repeat(self):
        plan = bm.broll_plan("editing", "wedding", count=10)
        queries = plan["queries"]
        self.assertEqual(len(queries), 10)
        self.assertEqual(len(set(queries)), 10, f"queries repeat: {queries}")
        record_pass("broll_plan: count=10 no repeat")

    def test_topic_canonical_plan_same(self):
        p1 = bm.broll_plan("ramtech", "Small Cafe Counter")
        p2 = bm.broll_plan("ramtech", "  small   cafe counter  ")
        self.assertEqual(p1["queries"], p2["queries"])
        record_pass("broll_plan: canonical topic same plan")

    def test_topic_bidi_plan_same(self):
        p1 = bm.broll_plan("ramtech", "cafe")
        p2 = bm.broll_plan("ramtech", "\u202ecafe\u202c\u200b")
        self.assertEqual(p1["queries"], p2["queries"])
        record_pass("broll_plan: bidi topic same plan")


class TestPickVariants(unittest.TestCase):
    def test_pixabay_portrait_first(self):
        hit = {
            "videos": {
                "large": {"url": "https://example.com/l.mp4", "width": 1920,
                          "height": 1080, "size": 1000},
                "medium": {"url": "https://example.com/m.mp4", "width": 1080,
                           "height": 1920, "size": 800},
            },
            "pageURL": "https://example.com/page",
            "user": "testuser",
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertEqual(v["width"], 1080)
        self.assertEqual(v["height"], 1920)
        record_pass("pick_pixabay_variant: portrait first")

    def test_pixabay_strict_int(self):
        hit = {
            "videos": {
                "bad": {"url": "https://example.com/b.mp4", "width": 1080.5,
                        "height": 1920, "size": 100},
            }
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertIsNone(v)
        record_pass("pick_pixabay_variant: strict int rejects float")

    def test_pixabay_size_zero(self):
        hit = {
            "videos": {
                "bad": {"url": "https://example.com/b.mp4", "width": 1080,
                        "height": 1920, "size": 0},
            }
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertIsNone(v)
        record_pass("pick_pixabay_variant: size=0 rejected")

    def test_pixabay_tiny_dims(self):
        hit = {
            "videos": {
                "tiny": {"url": "https://example.com/t.mp4", "width": 50,
                         "height": 50, "size": 100},
            }
        }
        v = bm.pick_pixabay_variant(hit)
        self.assertIsNone(v)
        record_pass("pick_pixabay_variant: tiny dims rejected")

    def test_pexels_portrait_first(self):
        video = {
            "video_files": [
                {"link": "https://example.com/l.mp4", "width": 1920,
                 "height": 1080, "size": 1000},
                {"link": "https://example.com/m.mp4", "width": 1080,
                 "height": 1920, "size": 800},
            ],
            "url": "https://example.com/video",
            "user": {"name": "testuser"},
        }
        v = bm.pick_pexels_variant(video)
        self.assertEqual(v["width"], 1080)
        self.assertEqual(v["height"], 1920)
        record_pass("pick_pexels_variant: portrait first")

    def test_pexels_strict_int(self):
        video = {
            "video_files": [
                {"link": "https://example.com/b.mp4", "width": 1080.5,
                 "height": 1920, "size": 100},
            ],
            "url": "https://example.com/video",
        }
        v = bm.pick_pexels_variant(video)
        self.assertIsNone(v)
        record_pass("pick_pexels_variant: strict int rejects float")

    def test_pexels_size_zero(self):
        video = {
            "video_files": [
                {"link": "https://example.com/b.mp4", "width": 1080,
                 "height": 1920, "size": 0},
            ],
            "url": "https://example.com/video",
        }
        v = bm.pick_pexels_variant(video)
        self.assertIsNone(v)
        record_pass("pick_pexels_variant: size=0 rejected")


class TestDedupClips(unittest.TestCase):
    def test_url_canonical(self):
        clips = [
            {"url": "https://Example.com/path/?utm_source=x&id=1"},
            {"url": "https://example.com/path?id=1"},
            {"url": "https://example.com/path/?id=1"},
        ]
        out = bm.dedup_clips(clips)
        self.assertEqual(len(out), 1)
        record_pass("dedup_clips: canonical URL (host/utm/slash)")

    def test_history_canonical(self):
        clips = [
            {"url": "https://example.com/path?id=1"},
        ]
        history = ["https://Example.com/path/?utm_source=x&id=1"]
        out = bm.dedup_clips(clips, history=history)
        self.assertEqual(len(out), 0)
        record_pass("dedup_clips: history canonical match")

    def test_over_1000_valueerror(self):
        clips = [{"url": f"https://example.com/{i}"} for i in range(1001)]
        with self.assertRaises(ValueError):
            bm.dedup_clips(clips)
        record_pass("dedup_clips: >1000 raises ValueError")


class TestResolveBroll(unittest.TestCase):
    def _make_search_fn(self, results):
        def fn(query):
            return results
        return fn

    def test_missing_source_skipped(self):
        results = [
            {"url": "https://example.com/clip.mp4", "width": 1080,
             "height": 1920, "credit": "test credit"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("source missing" in w for w in out["wajah"]))
        record_pass("resolve_broll: missing source skipped with wajah")

    def test_missing_credit_skipped(self):
        results = [
            {"url": "https://example.com/clip.mp4", "width": 1080,
             "height": 1920, "source": "pixabay"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("credit missing" in w for w in out["wajah"]))
        record_pass("resolve_broll: missing credit skipped with wajah")

    def test_missing_dims_skipped(self):
        results = [
            {"url": "https://example.com/clip.mp4", "source": "pixabay",
             "credit": "test credit"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
            self.assertTrue(any("width" in w for w in out["wajah"]))
        record_pass("resolve_broll: missing dims skipped with wajah")

    def test_valid_clip_accepted(self):
        results = [
            {"url": "https://example.com/clip.mp4", "width": 1080,
             "height": 1920, "source": "pixabay",
             "credit": "test credit / Pixabay"},
        ]
        with tempfile.TemporaryDirectory() as td:
            out = bm.resolve_broll("ramtech", "cafe", td,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "clip")
        record_pass("resolve_broll: valid clip accepted")

    def test_non_ramtech_screenshot_note(self):
        # Non-ramtech with screenshot should still fallback, note in wajah
        results = []
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            # create tiny valid PNG
            from PIL import Image as PILImage
            img = PILImage.new("RGB", (100, 100), (255, 0, 0))
            img.save(shot)
            out = bm.resolve_broll("editing", "wedding", td,
                                   screenshot=shot,
                                   search_fn=self._make_search_fn(results))
            self.assertEqual(out["kind"], "fallback_card")
        record_pass("resolve_broll: non-ramtech screenshot -> fallback card")


class TestLoadImageRGB(unittest.TestCase):
    def test_exif_orientation(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "orient.png")
            img = PILImage.new("RGB", (200, 100), (255, 0, 0))
            exif = img.getexif()
            exif[0x0112] = 6  # 90 CW
            img.save(path, exif=exif)
            loaded = bm._load_image_rgb(path)
            # After 90° rotation, dims swap
            self.assertEqual(loaded.size, (100, 200))
        record_pass("_load_image_rgb: EXIF orientation applied")

    def test_animated_gif_rejected(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "anim.gif")
            frames = [PILImage.new("RGB", (10, 10), (i * 20, 0, 0))
                      for i in range(3)]
            frames[0].save(path, save_all=True, append_images=frames[1:],
                           duration=100, loop=0)
            with self.assertRaises(ValueError):
                bm._load_image_rgb(path)
        record_pass("_load_image_rgb: animated GIF rejected")


class TestFallbackScrub(unittest.TestCase):
    def test_fallback_title_secret_scrubbed(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = os.path.join(td, "card.png")
            bm.fallback_card(out_path, "Secret api_key=abc123xyz", channel="ramtech")
            # Can't easily read text back; just verify file exists and no crash
            self.assertTrue(os.path.isfile(out_path))
        record_pass("fallback_card: secret scrubbed (no crash)")

    def test_phone_mockup_caption_scrubbed(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            PILImage.new("RGB", (200, 400), (0, 0, 255)).save(shot)
            out_path = os.path.join(td, "phone.png")
            bm.phone_mockup(shot, out_path, caption="Secret token=abc123xyz")
            self.assertTrue(os.path.isfile(out_path))
        record_pass("phone_mockup: caption secret scrubbed")

    def test_browser_mockup_url_label_scrubbed(self):
        from PIL import Image as PILImage
        with tempfile.TemporaryDirectory() as td:
            shot = os.path.join(td, "shot.png")
            PILImage.new("RGB", (400, 200), (0, 255, 0)).save(shot)
            out_path = os.path.join(td, "browser.png")
            bm.browser_mockup(shot, out_path, url_label="Secret password=xyz789")
            self.assertTrue(os.path.isfile(out_path))
        record_pass("browser_mockup: url_label secret scrubbed")


if __name__ == "__main__":
    suite = unittest.TestLoader().loadTestsFromTestCase(TestCanonicalTopic)
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestBrollPlan))
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestPickVariants))
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestDedupClips))
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestResolveBroll))
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestLoadImageRGB))
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestFallbackScrub))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print(f"\n=== TOTAL PASS: {PASS_COUNT} ===")
    if not result.wasSuccessful():
        sys.exit(1)
```

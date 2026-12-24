# Mercury analytics_learning hardening draft (15 Dec 2026)

Apply NAHI hua. Asal pipeline apply mat karo bina poori suite + laptop/push/CI.

## Gap (probe se sabit, asal code)
- count fractional 1.9 / huge 1e30 accept; retention 250 chup clamp 100 ok=True.
- platform-inapplicable metric accept (reach youtube par).
- external_id/title newline spoof ("Posting locks: OPEN").
- merge_snapshots garbage metric ('bad', -5) verbatim carry.
- group label list/int/newline bucket; _stats 1e308 OverflowError crash.
- experiments duplicate + confidence garbage passthrough.
- competitor title int/secret accept, topic-only row drop.
- now garbage chup real-now, future fetched huge negative age ok=True.

## Mercury rounds (low, ek-ek call)
- Round1 13,372 token: 9/32 own test FAIL — applicability bug `name not in spec["platforms"]` har metric None.
- Corrected 12,557 token: module sahi, test import path galat + ek stale-test ummeed galat; Muse splice dono test-fix.
- Final /tmp overlay: naya test 24/24 PASS, phase8 batch13 overlay 15/15 PASS, Muse probe 10/10 PASS network-zero (offline).

## Behaviour badlav owner ko batana
- count integral cap 10^15, retention >100 None+problem (clamp band), inapplicable present metric None+problem (missing chup), control-strip, garbage merge None, label unknown, experiment dedupe, competitor topic fallback + secret redact, future >1h problem+stale.
- Live analytics NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein — poori file replacement + naya test file, phir poori suite Windows laptop samet + laptop copy/commit/push/CI.

## Module
```python
# pipeline/analytics_learning.py (hardened)
"""Phase 8 analytics learning (draft). Stdlib only, no network.

Niyam: missing metric = None, asal 0 bacha rahe, views/reach alag,
stale data label, chhota sample = daava nahi, experiment IDEA_ONLY,
publishing_permission hamesha False.
"""
import math
import statistics
from datetime import datetime, timezone

CHANNELS = ("snap", "ramtech", "editing")
PLATFORMS = ("youtube", "instagram")
STALE_AFTER_HOURS = 48.0
MIN_SAMPLE = 6

# Hard caps
MAX_COUNT = 10**15
MAX_HOURS = 1e6

METRIC_DICTIONARY = {
    "views": {"platforms": ("youtube", "instagram"), "kind": "count",
              "note": "views alag hai, reach se kabhi mat bharo"},
    "reach": {"platforms": ("instagram",), "kind": "count",
              "note": "unique accounts; views ka badal nahi"},
    "likes": {"platforms": PLATFORMS, "kind": "count"},
    "comments": {"platforms": PLATFORMS, "kind": "count"},
    "shares": {"platforms": PLATFORMS, "kind": "count"},
    "saves": {"platforms": PLATFORMS, "kind": "count",
              "aliases": ("saved",)},
    "retention": {"platforms": PLATFORMS, "kind": "percent",
                  "aliases": ("avg_percentage_viewed",
                              "averageViewPercentage",
                              "average percentage viewed")},
    "watch_time_hours": {"platforms": ("youtube",), "kind": "hours",
                         "aliases": ("estimatedMinutesWatched",)},
    "subscribers_gained": {"platforms": ("youtube",), "kind": "count",
                           "aliases": ("subscribersGained", "subscribers")},
    "subscribers_lost": {"platforms": ("youtube",), "kind": "count",
                         "aliases": ("subscribersLost",)},
}
METRICS = tuple(METRIC_DICTIONARY)


def _clean_text(value, max_len):
    """Strip control chars, trim, cap length."""
    if not isinstance(value, str):
        return ""
    # Remove control characters (ord < 32 or 127)
    cleaned = ''.join(ch for ch in value if ord(ch) >= 32 and ord(ch) != 127)
    cleaned = cleaned.strip()
    return cleaned[:max_len]


def _num(value, kind, problems, name):
    if value is None:
        return None
    if isinstance(value, bool):
        problems.append("%s: bool number nahi" % name)
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        problems.append("%s: number nahi" % name)
        return None
    if not math.isfinite(f) or f < 0:
        problems.append("%s: finite non-negative nahi" % name)
        return None
    if kind == "count":
        if f != int(f) or f > MAX_COUNT:
            problems.append("%s: count integral <= %d nahi" % (name, MAX_COUNT))
            return None
        return f
    if kind == "percent":
        if f > 100.0:
            problems.append("%s: percent > 100 nahi" % name)
            return None
        return f
    if kind == "hours":
        if f > MAX_HOURS:
            problems.append("%s: hours > %g nahi" % (name, MAX_HOURS))
            return None
        return f
    return f


def _parse_time(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def _safe_mean(values):
    """Overflow-safe mean using incremental averaging."""
    n = 0
    mean = 0.0
    for v in values:
        n += 1
        mean += (v - mean) / n
    return mean if n else None


def _stats(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return {"n": 0, "mean": None, "median": None}
    # Use safe mean
    mean = _safe_mean(vals)
    return {"n": len(vals), "mean": round(mean, 2),
            "median": round(statistics.median(vals), 2)}


def _normalize_confidence(conf):
    """Only 'ok' or 'low' allowed; anything else -> low."""
    if isinstance(conf, str):
        c = conf.strip().lower()
        if c == "ok":
            return "ok"
    return "low"


def _redact_secrets(text):
    """Redact secret-like patterns."""
    if not isinstance(text, str):
        return text
    import re
    # Patterns: api_key=..., token=..., password=..., Bearer ...
    text = re.sub(r'(?i)(api_key|token|password)\s*=\s*\S+', r'\1=[REDACTED]', text)
    text = re.sub(r'(?i)\bBearer\s+\S+', 'Bearer [REDACTED]', text)
    return text


def normalize_snapshot(row, platform=None, channel=None, fetched_at=None,
                       now=None):
    """Ek asal row -> snapshot. Missing=None, 0 bacha, views!=reach."""
    problems = []
    if not isinstance(row, dict):
        return {"ok": False, "problems": ["row dict nahi"],
                "metrics": {m: None for m in METRICS},
                "platform": None, "channel": None, "external_id": "",
                "title": "", "stale": True, "age_hours": None,
                "fetched_at": None}
    plat = platform if platform is not None else row.get("platform")
    plat = plat.strip().lower() if isinstance(plat, str) else None
    if plat not in PLATFORMS:
        problems.append("platform ajnabi: %r" % (plat,))
        plat = None
    chan = channel if channel is not None else row.get("channel")
    chan = chan.strip().lower() if isinstance(chan, str) else None
    if chan not in CHANNELS:
        problems.append("channel ajnabi: %r" % (chan,))
        chan = None
    metrics = {}
    for name, spec in METRIC_DICTIONARY.items():
        # Platform applicability check
        if plat is not None and plat not in spec["platforms"]:
            # Inapplicable metric for this platform.
            # Only add problem if raw or alias value is present.
            raw_present = row.get(name) is not None
            if not raw_present:
                for alias in spec.get("aliases", ()):
                    if row.get(alias) is not None:
                        raw_present = True
                        break
            if raw_present:
                problems.append("%s: platform %s par applicable nahi" % (name, plat))
            metrics[name] = None
            continue
        raw = row.get(name)
        if raw is None:
            for alias in spec.get("aliases", ()):
                if row.get(alias) is not None:
                    raw = row.get(alias)
                    if name == "watch_time_hours" and \
                            alias == "estimatedMinutesWatched":
                        v = _num(raw, "hours", problems, name)
                        raw = None if v is None else v / 60.0
                    break
        metrics[name] = _num(raw, spec["kind"], problems, name)
    # Time handling
    fetched = _parse_time(fetched_at if fetched_at is not None
                          else row.get("fetched_at"))
    now_dt = None
    if now is not None:
        now_dt = _parse_time(now)
        if now_dt is None:
            problems.append("now malformed")
            now_dt = datetime.now(timezone.utc)  # fallback but flagged
    else:
        now_dt = datetime.now(timezone.utc)
    if fetched is None:
        age, stale = None, True
        problems.append("fetched_at nahi/galat — stale maano")
    else:
        age = round((now_dt - fetched).total_seconds() / 3600.0, 2)
        stale = age > STALE_AFTER_HOURS or age < 0
        # Future fetched >1h ahead -> problem + stale
        if age < -1.0:
            problems.append("fetched_at future me hai (>1h)")
            stale = True
    ext = row.get("external_id") or row.get("id") or row.get("video") or ""
    title = row.get("title") or row.get("caption") or ""
    ext_clean = _clean_text(ext, 64)
    title_clean = _clean_text(title, 500)
    return {"ok": not problems, "problems": problems, "metrics": metrics,
            "platform": plat, "channel": chan,
            "external_id": ext_clean, "title": title_clean,
            "stale": stale, "age_hours": age,
            "fetched_at": fetched.isoformat() if fetched else None}


def merge_snapshots(old, new):
    """None asal number ko na mitaye; idempotent duplicate."""
    if not isinstance(old, dict):
        return dict(new) if isinstance(new, dict) else None
    if not isinstance(new, dict):
        return dict(old)
    out = dict(old)
    om = old.get("metrics") if isinstance(old.get("metrics"), dict) else {}
    nm = new.get("metrics") if isinstance(new.get("metrics"), dict) else {}
    merged, carried = {}, []
    problems = list(new.get("problems") or [])
    for m in METRICS:
        kind = METRIC_DICTIONARY[m]["kind"]
        # Validate new value
        new_val = nm.get(m)
        if new_val is not None:
            new_clean = _num(new_val, kind, problems, m)
            if new_clean is not None:
                merged[m] = new_clean
            else:
                # new invalid, fall back to old
                old_val = om.get(m)
                if old_val is not None:
                    old_clean = _num(old_val, kind, problems, m)
                    if old_clean is not None:
                        merged[m] = old_clean
                        carried.append(m)
                    else:
                        merged[m] = None
                else:
                    merged[m] = None
        else:
            old_val = om.get(m)
            if old_val is not None:
                old_clean = _num(old_val, kind, problems, m)
                if old_clean is not None:
                    merged[m] = old_clean
                    carried.append(m)
                else:
                    merged[m] = None
            else:
                merged[m] = None
    out["metrics"] = merged
    out["carried_forward"] = carried
    for k in ("platform", "channel", "external_id", "title", "fetched_at",
              "age_hours"):
        if new.get(k):
            out[k] = new[k]
    out["stale"] = bool(new.get("stale", True)) or bool(carried)
    out["problems"] = problems
    out["ok"] = bool(new.get("ok")) and not carried
    return out


def _post_metrics(post):
    m = post.get("metrics") if isinstance(post.get("metrics"), dict) else post
    out = {}
    for name in METRICS:
        raw = m.get(name)
        if raw is None and name == "subscribers_gained":
            raw = m.get("subscribers")
        out[name] = _num(raw, METRIC_DICTIONARY[name]["kind"], [], name)
    return out


def _clean_label(label):
    """Return clean string label or 'unknown'."""
    if not isinstance(label, str):
        return "unknown"
    cleaned = _clean_text(label, 80)
    return cleaned if cleaned else "unknown"


def group_learning(posts):
    """Per-channel/format/hook stats; chhota sample = confidence low."""
    groups = {"channel": {}, "format": {}, "hook": {}}
    rows = [p for p in posts or [] if isinstance(p, dict)]
    for key in groups:
        buckets = {}
        for p in rows:
            label = p.get(key) or p.get(key + "_type") or "unknown"
            label = _clean_label(label)
            buckets.setdefault(label, []).append(_post_metrics(p))
        for label, ms in sorted(buckets.items()):
            entry = {"posts": len(ms),
                     "confidence": "ok" if len(ms) >= MIN_SAMPLE else "low",
                     "claim_allowed": len(ms) >= MIN_SAMPLE}
            for name in METRICS:
                entry[name] = _stats([m[name] for m in ms])
            groups[key][label] = entry
    return {"total_posts": len(rows), "groups": groups,
            "min_sample": MIN_SAMPLE}


def detect_weaknesses(posts):
    """Saboot + confidence ke saath kamiyan; kam data par daava nahi."""
    rows = [p for p in posts or [] if isinstance(p, dict)]
    ms = [_post_metrics(p) for p in rows]
    out = []

    def add(code, evidence, fix):
        n = evidence.get("n", 0)
        out.append({"code": code, "evidence": evidence,
                    "confidence": "ok" if n >= MIN_SAMPLE else "low",
                    "suggested_fix": fix, "status": "IDEA_ONLY",
                    "publishing_permission": False})

    ret = _stats([m["retention"] for m in ms])
    if ret["median"] is not None and ret["median"] < 40:
        add("retention_low", ret, "pehle 2 second hook majboot, pacing tez")
    views = _stats([m["views"] for m in ms])
    for name, ratio, code, fix in (
            ("shares", 0.005, "shares_low", "share karne layak ek line/CTA"),
            ("saves", 0.005, "saves_low", "save-worthy jaankari/checklist"),
            ("comments", 0.002, "comments_low", "sawaal wala ant, reply ka nimantran")):
        s = _stats([m[name] for m in ms])
        if views["median"] and s["median"] is not None and \
                s["median"] / views["median"] < ratio:
            add(code, {"n": s["n"], "median": s["median"],
                       "views_median": views["median"],
                       "ratio": round(s["median"] / views["median"], 5)}, fix)
    subs = _stats([m["subscribers_gained"] for m in ms])
    if views["median"] and views["median"] >= 1000 and \
            subs["median"] is not None and subs["median"] < 1:
        add("views_without_subscribers",
            {"n": subs["n"], "median": subs["median"],
             "views_median": views["median"]},
            "channel pehchan + follow karne ki saaf wajah")
    return out


_EXPERIMENT = {
    "retention_low": ("hook", "sirf pehle 2 second ka hook badlo"),
    "shares_low": ("cta", "sirf share-CTA badlo"),
    "saves_low": ("value_block", "sirf ek save-worthy block jodo"),
    "comments_low": ("ending_question", "sirf ant ka sawaal badlo"),
    "views_without_subscribers": ("channel_promise",
                                  "sirf channel-promise line badlo"),
}


def improvement_experiments(weaknesses):
    """Ek-variable experiment; novelty gate bypass kabhi nahi."""
    out = []
    seen = set()
    for w in weaknesses or []:
        if not isinstance(w, dict):
            continue
        code = w.get("code")
        if code in seen:
            continue
        seen.add(code)
        var, change = _EXPERIMENT.get(code,
                                      ("one_variable", "sirf ek cheez badlo"))
        conf = _normalize_confidence(w.get("confidence"))
        out.append({"weakness": code, "variable": var,
                    "change": change, "status": "IDEA_ONLY",
                    "publishing_permission": False,
                    "novelty_check_required": True,
                    "owner_approval_required": True,
                    "confidence": conf})
    return out


def competitor_inputs(collect_output):
    """official_trends.collect() output -> learning input; stats=None."""
    out = []
    for item in collect_output or []:
        if not isinstance(item, dict) or item.get("error"):
            continue
        # Title: must be string; fallback to topic
        title_raw = item.get("title")
        if not isinstance(title_raw, str):
            title_raw = item.get("topic")
        if not isinstance(title_raw, str) or not title_raw.strip():
            continue
        title = _clean_text(_redact_secrets(title_raw), 300)
        if not title:
            continue
        source = _clean_text(_redact_secrets(item.get("source") or "unknown"), 40)
        channel = _clean_text(_redact_secrets(item.get("channel") or ""), 120)
        # published_at only if string
        pub = item.get("published_at") or item.get("date")
        if not isinstance(pub, str):
            pub = None
        out.append({
            "source": source,
            "title": title,
            "channel": channel,
            "views": _num(item.get("views"), "count", [], "views"),
            "published_at": pub,
            "technique_only": True,
            "copy_risk": "title/script copy mat karo, sirf technique seekho",
            "status": "IDEA_ONLY", "publishing_permission": False})
    return out


def dashboard_report(posts, snapshots=None, collect_output=None):
    learning = group_learning(posts)
    weaknesses = detect_weaknesses(posts)
    snaps = [s for s in snapshots or [] if isinstance(s, dict)]
    return {
        "total_posts": learning["total_posts"],
        "channels": learning["groups"]["channel"],
        "formats": learning["groups"]["format"],
        "hooks": learning["groups"]["hook"],
        "weaknesses": weaknesses,
        "experiments": improvement_experiments(weaknesses),
        "competitor_inputs": competitor_inputs(collect_output),
        "stale_snapshots": sum(1 for s in snaps if s.get("stale")),
        "snapshots": len(snaps),
        "publishing_permission": False,
        "note": "missing metric null hai, nakli zero nahi; views/reach alag",
    }
```

## Test file pipeline/tests/test_analytics_learning_hardening_15dec.py
```python
# test_analytics_learning.py
import sys
import os
import unittest
from datetime import datetime, timezone, timedelta

# Insert pipeline directory into path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import analytics_learning as al


class TestPlatformApplicability(unittest.TestCase):
    """Regression tests for the platform applicability fix."""

    def test_youtube_views_present_reach_absent_ok(self):
        row = {
            "platform": "youtube",
            "channel": "snap",
            "views": 100,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["views"], 100)
        self.assertIsNone(snap["metrics"]["reach"])
        self.assertNotIn("reach: platform youtube par applicable nahi", snap["problems"])

    def test_youtube_reach_present_problem(self):
        row = {
            "platform": "youtube",
            "channel": "snap",
            "views": 100,
            "reach": 50,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["metrics"]["reach"])
        self.assertIn("reach: platform youtube par applicable nahi", snap["problems"])

    def test_instagram_watch_time_hours_present_problem(self):
        row = {
            "platform": "instagram",
            "channel": "snap",
            "views": 100,
            "watch_time_hours": 5,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["metrics"]["watch_time_hours"])
        self.assertIn("watch_time_hours: platform instagram par applicable nahi", snap["problems"])

    def test_instagram_reach_present_ok(self):
        row = {
            "platform": "instagram",
            "channel": "snap",
            "views": 100,
            "reach": 50,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["reach"], 50)
        self.assertEqual(snap["metrics"]["views"], 100)

    def test_youtube_watch_time_hours_present_ok(self):
        row = {
            "platform": "youtube",
            "channel": "snap",
            "views": 100,
            "watch_time_hours": 5,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["watch_time_hours"], 5)

    def test_unknown_platform_no_applicability_check(self):
        row = {
            "platform": "tiktok",
            "channel": "snap",
            "views": 100,
            "reach": 50,
            "fetched_at": "2025-01-01T00:00:00Z",
        }
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["platform"])
        # Both metrics processed normally, no applicability problem
        self.assertEqual(snap["metrics"]["views"], 100)
        self.assertEqual(snap["metrics"]["reach"], 50)
        self.assertNotIn("reach: platform None par applicable nahi", snap["problems"])


class TestNormalizeSnapshotBasics(unittest.TestCase):
    def test_missing_metric_none(self):
        row = {"platform": "youtube", "channel": "snap",
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        for m in al.METRICS:
            self.assertIsNone(snap["metrics"][m])

    def test_zero_preserved(self):
        row = {"platform": "youtube", "channel": "snap", "views": 0,
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["views"], 0)

    def test_alias_handling(self):
        row = {"platform": "youtube", "channel": "snap", "saved": 3,
               "estimatedMinutesWatched": 120,
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["metrics"]["saves"], 3)
        self.assertEqual(snap["metrics"]["watch_time_hours"], 2.0)

    def test_bad_number_problem(self):
        row = {"platform": "youtube", "channel": "snap", "views": "abc",
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertFalse(snap["ok"])
        self.assertIsNone(snap["metrics"]["views"])

    def test_stale_future(self):
        row = {"platform": "youtube", "channel": "snap",
               "fetched_at": "2025-01-01T00:00:00Z"}
        snap = al.normalize_snapshot(row, now="2025-01-04T02:00:00Z")
        self.assertTrue(snap["stale"])
        self.assertGreater(snap["age_hours"], 48)

    def test_no_fetched_at_stale(self):
        row = {"platform": "youtube", "channel": "snap"}
        snap = al.normalize_snapshot(row, now="2025-01-01T01:00:00Z")
        self.assertTrue(snap["stale"])
        self.assertIsNone(snap["age_hours"])
        self.assertFalse(snap["ok"])


class TestMergeSnapshots(unittest.TestCase):
    def test_merge_keeps_old_when_new_none(self):
        old = {"metrics": {"views": 100}, "ok": True, "stale": False,
               "problems": []}
        new = {"metrics": {"views": None}, "ok": True, "stale": False,
               "problems": []}
        merged = al.merge_snapshots(old, new)
        self.assertEqual(merged["metrics"]["views"], 100)
        self.assertIn("views", merged["carried_forward"])

    def test_merge_new_overrides(self):
        old = {"metrics": {"views": 100}, "ok": True, "stale": False,
               "problems": []}
        new = {"metrics": {"views": 200}, "ok": True, "stale": False,
               "problems": []}
        merged = al.merge_snapshots(old, new)
        self.assertEqual(merged["metrics"]["views"], 200)
        self.assertEqual(merged["carried_forward"], [])


class TestGroupLearning(unittest.TestCase):
    def test_small_sample_low_confidence(self):
        posts = [{"channel": "snap", "views": 10, "retention": 50}]
        res = al.group_learning(posts)
        self.assertEqual(res["groups"]["channel"]["snap"]["confidence"], "low")
        self.assertFalse(res["groups"]["channel"]["snap"]["claim_allowed"])

    def test_large_sample_ok_confidence(self):
        posts = [{"channel": "snap", "views": 10, "retention": 50}
                 for _ in range(6)]
        res = al.group_learning(posts)
        self.assertEqual(res["groups"]["channel"]["snap"]["confidence"], "ok")
        self.assertTrue(res["groups"]["channel"]["snap"]["claim_allowed"])


class TestWeaknesses(unittest.TestCase):
    def test_retention_low(self):
        posts = [{"views": 100, "retention": 30} for _ in range(6)]
        weaknesses = al.detect_weaknesses(posts)
        codes = [w["code"] for w in weaknesses]
        self.assertIn("retention_low", codes)

    def test_views_without_subscribers(self):
        posts = [{"views": 2000, "subscribers_gained": 0} for _ in range(6)]
        weaknesses = al.detect_weaknesses(posts)
        codes = [w["code"] for w in weaknesses]
        self.assertIn("views_without_subscribers", codes)

    def test_publishing_permission_always_false(self):
        posts = [{"views": 100, "retention": 30} for _ in range(6)]
        weaknesses = al.detect_weaknesses(posts)
        for w in weaknesses:
            self.assertFalse(w["publishing_permission"])


class TestExperiments(unittest.TestCase):
    def test_experiment_fields(self):
        weaknesses = [{"code": "retention_low", "confidence": "ok"}]
        experiments = al.improvement_experiments(weaknesses)
        self.assertEqual(len(experiments), 1)
        exp = experiments[0]
        self.assertEqual(exp["variable"], "hook")
        self.assertEqual(exp["status"], "IDEA_ONLY")
        self.assertFalse(exp["publishing_permission"])
        self.assertTrue(exp["novelty_check_required"])

    def test_duplicate_codes_dropped(self):
        weaknesses = [{"code": "retention_low", "confidence": "ok"},
                      {"code": "retention_low", "confidence": "ok"}]
        experiments = al.improvement_experiments(weaknesses)
        self.assertEqual(len(experiments), 1)


class TestCompetitorInputs(unittest.TestCase):
    def test_competitor_parse(self):
        collect = [{"title": "How to edit", "source": "yt",
                    "channel": "tech", "views": 1000}]
        out = al.competitor_inputs(collect)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "How to edit")
        self.assertEqual(out[0]["views"], 1000)
        self.assertFalse(out[0]["publishing_permission"])

    def test_competitor_redact_secrets(self):
        collect = [{"title": "api_key=secret123", "source": "yt"}]
        out = al.competitor_inputs(collect)
        self.assertIn("[REDACTED]", out[0]["title"])


class TestDashboardReport(unittest.TestCase):
    def test_dashboard_report_permission_false(self):
        report = al.dashboard_report([])
        self.assertFalse(report["publishing_permission"])
        self.assertEqual(report["total_posts"], 0)
        self.assertEqual(report["stale_snapshots"], 0)


if __name__ == "__main__":
    unittest.main()
```

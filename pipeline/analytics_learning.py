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
    if kind == "percent":
        f = min(f, 100.0)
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
    fetched = _parse_time(fetched_at if fetched_at is not None
                          else row.get("fetched_at"))
    now_dt = _parse_time(now) or datetime.now(timezone.utc)
    if fetched is None:
        age, stale = None, True
        problems.append("fetched_at nahi/galat — stale maano")
    else:
        age = round((now_dt - fetched).total_seconds() / 3600.0, 2)
        stale = age > STALE_AFTER_HOURS or age < 0
    ext = row.get("external_id") or row.get("id") or row.get("video") or ""
    title = row.get("title") or row.get("caption") or ""
    return {"ok": not problems, "problems": problems, "metrics": metrics,
            "platform": plat, "channel": chan,
            "external_id": str(ext)[:64], "title": str(title)[:500],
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
    for m in METRICS:
        if nm.get(m) is not None:
            merged[m] = nm[m]
        elif om.get(m) is not None:
            merged[m] = om[m]
            carried.append(m)
        else:
            merged[m] = None
    out["metrics"] = merged
    out["carried_forward"] = carried
    for k in ("platform", "channel", "external_id", "title", "fetched_at",
              "age_hours"):
        if new.get(k):
            out[k] = new[k]
    out["stale"] = bool(new.get("stale", True)) or bool(carried)
    out["problems"] = list(new.get("problems") or [])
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


def _stats(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return {"n": 0, "mean": None, "median": None}
    return {"n": len(vals), "mean": round(statistics.fmean(vals), 2),
            "median": round(statistics.median(vals), 2)}


def group_learning(posts):
    """Per-channel/format/hook stats; chhota sample = confidence low."""
    groups = {"channel": {}, "format": {}, "hook": {}}
    rows = [p for p in posts or [] if isinstance(p, dict)]
    for key in groups:
        buckets = {}
        for p in rows:
            label = p.get(key) or p.get(key + "_type") or "unknown"
            buckets.setdefault(str(label)[:80], []).append(_post_metrics(p))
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
    for w in weaknesses or []:
        if not isinstance(w, dict):
            continue
        var, change = _EXPERIMENT.get(w.get("code"),
                                      ("one_variable", "sirf ek cheez badlo"))
        out.append({"weakness": w.get("code"), "variable": var,
                    "change": change, "status": "IDEA_ONLY",
                    "publishing_permission": False,
                    "novelty_check_required": True,
                    "owner_approval_required": True,
                    "confidence": w.get("confidence", "low")})
    return out


def competitor_inputs(collect_output):
    """official_trends.collect() output -> learning input; stats=None."""
    out = []
    for item in collect_output or []:
        if not isinstance(item, dict) or item.get("error"):
            continue
        title = str(item.get("title") or "")[:300]
        if not title:
            continue
        out.append({
            "source": str(item.get("source") or "unknown")[:40],
            "title": title,
            "channel": str(item.get("channel") or "")[:120],
            "views": _num(item.get("views"), "count", [], "views"),
            "published_at": item.get("published_at") or item.get("date"),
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

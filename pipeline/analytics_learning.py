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


# Retention curve (Batch28): repo mein curve ka koi producer nahi hai
# (analytics_api sirf scalar retention deta hai) — isliye ye sirf
# fail-closed ingest hai: curve maujood+saaf ho tabhi use hoga,
# missing/galat = None, kabhi 0/[]/andaaza nahi. 30% drop threshold
# provisional hai, asal data par calibration NOT VERIFIED.
RETENTION_DROP_RATIO = 0.30
_MAX_CURVE_POINTS = 10_000


def _clean_retention_curve(raw):
    """[(second, retention_percent), ...] saaf karo, warna None.

    Har point 2-item list/tuple, second finite >=0 aur sakht badhta
    hua, percent finite 0..100, bool/string kabhi number nahi. Ek bhi
    point galat = poori curve None (aadhi curve se daava nahi)."""
    if not isinstance(raw, (list, tuple)) or not raw:
        return None
    if len(raw) > _MAX_CURVE_POINTS:
        return None
    out = []
    prev_sec = None
    for point in raw:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            return None
        sec, pct = point
        if isinstance(sec, bool) or isinstance(pct, bool) \
                or not isinstance(sec, (int, float)) \
                or not isinstance(pct, (int, float)):
            return None
        sec, pct = float(sec), float(pct)
        if not math.isfinite(sec) or not math.isfinite(pct) \
                or sec < 0 or pct < 0 or pct > 100.0:
            return None
        if prev_sec is not None and sec <= prev_sec:
            return None
        prev_sec = sec
        out.append((sec, pct))
    return out


def _find_drop_point(curve):
    """Pehla second jahan retention pichhle point se >30% (relative)
    gire; curve missing/galat/khaali ya aisa drop na ho toh None."""
    clean = _clean_retention_curve(curve)
    if not clean or len(clean) < 2:
        return None
    prev = clean[0][1]
    for sec, pct in clean[1:]:
        if prev > 0 and pct < prev * (1.0 - RETENTION_DROP_RATIO):
            return sec
        prev = pct
    return None


def _post_metrics(post):
    m = post.get("metrics") if isinstance(post.get("metrics"), dict) else post
    out = {}
    for name in METRICS:
        raw = m.get(name)
        if raw is None and name == "subscribers_gained":
            raw = m.get("subscribers")
        out[name] = _num(raw, METRIC_DICTIONARY[name]["kind"], [], name)
    # Curve metrics dict mein ho ya post par (apply_metrics_to_posts
    # scalar metrics post par rakhta hai) — dono jagah dekho, par
    # saaf curve na mile toh None hi rahega.
    raw_curve = m.get("retention_curve")
    if raw_curve is None and m is not post:
        raw_curve = post.get("retention_curve")
    out["retention_curve"] = _clean_retention_curve(raw_curve)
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
    # Curve drop-point (Batch28): sirf asal saaf curve wale post gine
    # jayenge; curve na ho toh koi curve-weakness nahi (fail-closed),
    # upar wala scalar retention_low apni jagah chalta rahega.
    drop_points = [dp for dp in
                   (_find_drop_point(m.get("retention_curve")) for m in ms)
                   if dp is not None]
    if drop_points:
        dp_stats = _stats(drop_points)
        dp_median = dp_stats["median"]
        evidence = {"n": dp_stats["n"],
                    "drop_point_median": dp_median,
                    "drop_threshold_pct": RETENTION_DROP_RATIO * 100}
        if dp_median is not None and dp_median <= 2:
            add("retention_hook_low", evidence,
                "sirf pehle 2 second ka hook badlo")
        elif dp_median is not None and dp_median <= 10:
            add("retention_pacing_low", evidence,
                "pacing tez karo, beech mein value jaldi do")
        elif dp_median is not None:
            add("retention_value_block_low", evidence,
                "sirf ek save-worthy block jodo")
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
    "retention_hook_low": ("hook", "sirf pehle 2 second ka hook badlo"),
    "retention_pacing_low": ("pacing",
                             "sirf pacing badlo, beech mein value jaldi do"),
    "retention_value_block_low": ("value_block",
                                  "sirf ek save-worthy block jodo"),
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


import re as _re
_COMP_VIDEO_ID_RE = _re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

def competitor_inputs(collect_output):
    """official_trends.collect() output -> learning input; missing=None.
    Enrichment (likes/comments/ids/duration/description) + hardening
    (non-str title skip, secret redact, control-strip). IDEA_ONLY."""
    out = []
    for item in collect_output or []:
        if not isinstance(item, dict) or item.get("error"):
            continue
        raw_title = None
        for cand in (item.get("title"), item.get("topic")):
            if isinstance(cand, str) and cand.strip():
                raw_title = cand
                break
        if raw_title is None:
            continue
        title = _clean_text(_redact_secrets(raw_title), 300)
        if not title:
            continue
        vid = item.get("video_id") or item.get("videoId")
        vid = vid if isinstance(vid, str) and _COMP_VIDEO_ID_RE.fullmatch(vid) else None
        cid = item.get("channel_id") or item.get("channelId")
        cid = cid if isinstance(cid, str) and cid.strip() and len(cid) <= 64 else None
        dur = item.get("duration_seconds")
        dur = dur if isinstance(dur, int) and not isinstance(dur, bool) and dur >= 0 else None
        desc = item.get("description")
        pub = item.get("published_at") or item.get("date")
        out.append({
            "source": _clean_text(_redact_secrets(item.get("source") if isinstance(item.get("source"), str) else "unknown"), 40) or "unknown",
            "title": title,
            "channel": _clean_text(_redact_secrets(item.get("channel") if isinstance(item.get("channel"), str) else ""), 120),
            "views": _num(item.get("views"), "count", [], "views"),
            "likes": _num(item.get("likes"), "count", [], "likes"),
            "comments": _num(item.get("comments"), "count", [], "comments"),
            "video_id": vid, "channel_id": cid, "duration_seconds": dur,
            "description": _clean_text(_redact_secrets(desc), 500) if isinstance(desc, str) else "",
            "published_at": pub if isinstance(pub, str) else None,
            "technique_only": True,
            "copy_risk": "title/script copy mat karo, sirf technique seekho",
            "status": "IDEA_ONLY", "publishing_permission": False})
    return out


CONFIDENT_SAMPLE = 30  # isse kam par threshold provisional, daava nahi
_MAX_CALIBRATE_SNAPSHOTS = 100_000


def calibrate_channel_thresholds(snapshots, channel):
    """Per-channel winner/flop threshold asal fresh snapshots se.

    Niyam: sirf isi channel ka data, stale/age-unknown hatao, null
    metric kabhi 0 nahi (skip + ginti), asal 0 bacha rahe, views/reach
    alag metric. n < MIN_SAMPLE par threshold None (daava nahi);
    MIN_SAMPLE..CONFIDENT_SAMPLE-1 par provisional (confidence low,
    claim_allowed False); uske upar confidence ok. Median = beech ka
    threshold, p25 = flop seema, p75 = winner seema — ye varnan hai,
    statistically validated daava nahi. IDEA_ONLY, publish kabhi nahi.
    """
    chan = channel.strip().lower() if isinstance(channel, str) else None
    if chan not in CHANNELS:
        raise ValueError("channel ajnabi: %r" % (channel,))
    if snapshots is None:
        rows = []
    elif isinstance(snapshots, (list, tuple)):
        rows = list(snapshots[:_MAX_CALIBRATE_SNAPSHOTS])
    else:
        raise TypeError("snapshots list hona chahiye")
    values = {m: [] for m in METRICS}
    nulls = {m: 0 for m in METRICS}
    seen = excluded_stale = excluded_other = 0
    for snap in rows:
        if not isinstance(snap, dict):
            continue
        seen += 1
        s_chan = snap.get("channel")
        s_chan = s_chan.strip().lower() if isinstance(s_chan, str) else None
        if s_chan != chan:
            excluded_other += 1
            continue
        age = snap.get("age_hours")
        if isinstance(age, bool) or not isinstance(age, (int, float)) \
                or not math.isfinite(age):
            age = None
        if snap.get("stale") or age is None or age < 0 \
                or age > STALE_AFTER_HOURS:
            excluded_stale += 1
            continue
        metrics = snap.get("metrics") \
            if isinstance(snap.get("metrics"), dict) else {}
        for name in METRICS:
            v = _num(metrics.get(name), METRIC_DICTIONARY[name]["kind"],
                     [], name)
            if v is None:
                nulls[name] += 1  # null/invalid skip — 0 kabhi nahi
            else:
                values[name].append(v)
    out_metrics = {}
    for name in METRICS:
        vals = values[name]
        n = len(vals)
        if n < MIN_SAMPLE:
            out_metrics[name] = {
                "n": n, "null_skipped": nulls[name], "threshold": None,
                "flop_threshold": None, "winner_threshold": None,
                "mean": None, "median": None, "confidence": "low",
                "claim_allowed": False}
            continue
        stats = _stats(vals)
        p25, _p50, p75 = statistics.quantiles(vals, n=4, method="inclusive")
        confident = n >= CONFIDENT_SAMPLE
        out_metrics[name] = {
            "n": n, "null_skipped": nulls[name],
            "threshold": stats["median"],
            "flop_threshold": round(p25, 2),
            "winner_threshold": round(p75, 2),
            "mean": stats["mean"], "median": stats["median"],
            "confidence": _normalize_confidence("ok" if confident else "low"),
            "claim_allowed": confident}
    return {"channel": chan, "metrics": out_metrics,
            "snapshots_seen": seen, "excluded_stale": excluded_stale,
            "excluded_other_channel": excluded_other,
            "min_sample": MIN_SAMPLE, "confident_sample": CONFIDENT_SAMPLE,
            "stale_after_hours": STALE_AFTER_HOURS,
            "status": "IDEA_ONLY", "publishing_permission": False,
            "note": "null metric 0 nahi; kam data par daava nahi; "
                    "views/reach alag"}


def competitor_compare(posts, competitors_by_channel):
    """Channel-wise: apne median views vs competitor median
    views/video. Chhota sample = gap daava nahi, sirf ginati.
    IG share/like official API se nahi milte — yahan sirf YT
    views/subscriber tulna hai, woh seema saaf likhi hai."""
    rows = [p for p in posts or [] if isinstance(p, dict)]
    comp = competitors_by_channel \
        if isinstance(competitors_by_channel, dict) else {}
    out = {}
    for channel in CHANNELS:
        own_views = [_post_metrics(p)["views"] for p in rows
                     if _clean_label(p.get("channel")) == channel]
        own_views = [v for v in own_views if v is not None]
        comp_rows = comp.get(channel) \
            if isinstance(comp.get(channel), list) else []
        vpv, subs = [], []
        for r in comp_rows:
            if not isinstance(r, dict):
                continue
            v = _num(r.get("views_per_video"), "count", [],
                     "views_per_video")
            if v is None:
                views = _num(r.get("views"), "count", [], "views")
                videos = _num(r.get("videos"), "count", [], "videos")
                if views is not None and videos:
                    v = views / videos
            if v is not None:
                vpv.append(v)
            sv = _num(r.get("subscribers"), "count", [],
                      "subscribers")
            if sv is not None:
                subs.append(sv)
        own_med = statistics.median(own_views) if own_views else None
        comp_med = statistics.median(vpv) if vpv else None
        enough = len(own_views) >= MIN_SAMPLE and len(vpv) >= 3
        gap = None
        if enough and own_med is not None and comp_med:
            gap = round(comp_med / max(1.0, own_med), 2)
        out[channel] = {
            "own_posts_with_views": len(own_views),
            "own_median_views": own_med,
            "competitors": len(comp_rows),
            "competitor_median_views_per_video": comp_med,
            "competitor_median_subscribers":
                statistics.median(subs) if subs else None,
            "gap_ratio_competitor_over_own": gap,
            "claim_allowed": bool(enough and gap is not None),
            "note": ("saboot kam — gap daava nahi"
                     if not enough else
                     "gap>1 matlab competitor aage; technique "
                     "seekho, copy nahi"),
            "ig_limit": "IG competitor share/like official API "
                        "se nahi milte"}
    return out


def learning_directives(posts):
    """Post ke baad seekh -> agle script/topic ke saaf nirdesh.
    Winner format/hook (saboot ho tab) + weakness fix; kam data
    par khaali directives, jhootha nirdesh nahi. Ye list dynamic
    prompt ke research segment mein jaati hai."""
    rows = [p for p in posts or [] if isinstance(p, dict)]
    directives = []
    learning = group_learning(rows)
    for group_key in ("format", "hook"):
        best, best_med = None, None
        for label, entry in learning["groups"][group_key].items():
            if label == "unknown" or not entry.get("claim_allowed"):
                continue
            med = (entry.get("views") or {}).get("median")
            if med is not None and (best_med is None
                                    or med > best_med):
                best, best_med = label, med
        if best:
            directives.append(
                f"winner {group_key} '{best}' ka andaaz rakho "
                f"(median views {best_med:g}), topic naya rakho")
    for exp in improvement_experiments(detect_weaknesses(rows)):
        if exp.get("confidence") == "ok":
            directives.append(
                f"experiment: {exp['change']} "
                f"(sirf {exp['variable']} badlo)")
    return {"directives": directives[:6],
            "posts_seen": len(rows),
            "claim_allowed": bool(directives),
            "status": "IDEA_ONLY", "publishing_permission": False,
            "note": "kam data par directive nahi banta"}


def dashboard_report(posts, snapshots=None, collect_output=None,
                     competitors_by_channel=None):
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
        "competitor_compare": competitor_compare(
            posts, competitors_by_channel),
        "learning_directives": learning_directives(posts),
        "thresholds": {ch: calibrate_channel_thresholds(snaps, ch)
                       for ch in CHANNELS},
        "stale_snapshots": sum(1 for s in snaps if s.get("stale")),
        "snapshots": len(snaps),
        "publishing_permission": False,
        "note": "missing metric null hai, nakli zero nahi; views/reach alag",
    }

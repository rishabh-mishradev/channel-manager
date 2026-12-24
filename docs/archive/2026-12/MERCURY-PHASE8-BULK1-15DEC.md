# Mercury Phase 8 Bulk1 — Analytics Learning (15 Dec 2026)

## Maximum mode ka sach (Rishabh ke sawaal ka jawab)
- Mercury ko reasoning_effort=high + max_completion_tokens=131072 par chalaya gaya. Nateeja: **131,417 token lage, saare 130,353 completion token reasoning mein gaye, finish=length, jawab 0 akshar khaali aaya.** Matlab maximum token par Mercury sochta hi reh gaya, code diya hi nahi.
- Dobara high + 32,000 par chalane ki koshish par **429 Too Many Requests** aaya, isliye is task mein Mercury ko aur call nahi ki gayi (rate-limit hard stop).
- Farak ka sach: maximum mode ne is baar galti kam nahi ki — output hi nahi diya aur credits sabse zyada lage. High reasoning kaam ka hai, par max token seema ke saath (jaise 32k) taaki reasoning ke baad jawab ki jagah bache. Neeche ka draft Muse splice hai, Mercury ka nahi — jhootha Mercury-done nahi likha jayega.
- ChatGPT Phase 8 PDF mein sirf prompts aaye, jawab collapsed/khaali the (Phase 7 jaisa). Saar prompt se liya: analytics ingestion, competitor/trend research, per-channel/format/hook learning, kamiyan, agli video sudhaar, novelty sambandh, dashboard, offline tests, missing=null, views/reach alag, stale label.

## Gap asal code se verify
- `analytics_api.normalize_rows` views missing par reach utha leta hai aur missing metrics 0 bana deta hai — nakli zero + views/reach ghulna. Phase 8 ka pehla sudhaar yahi hai.
- `winner_flop` hai par per-format/per-hook learning, weakness saboot, experiment loop nahi.
- `official_trends.collect` competitor title/channel hi rakhta hai; statistics/date missing = None rakhna hoga, invent nahi.
- Research-improvement draft pehle se hai; ye uske upar learning layer hai, dohraav nahi.

## Naya module draft: pipeline/analytics_learning.py
```python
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
```

## Test draft: pipeline/tests/test_analytics_learning.py
```python
import json, math, socket, sys
sys.path.insert(0, "/tmp/p8")
import analytics_learning as al

socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
passed = failed = 0
def check(name, cond):
    global passed, failed
    if cond: passed += 1; print("PASS", name)
    else: failed += 1; print("FAIL", name)

now = "2026-12-15T12:00:00+00:00"
s = al.normalize_snapshot({"views": 0, "reach": 50, "likes": True,
                           "shares": float("nan"), "comments": -3,
                           "retention": 140, "saved": 7,
                           "estimatedMinutesWatched": 120},
                          "instagram", "snap", "2026-12-15T11:00:00+00:00", now)
check("asal 0 bacha", s["metrics"]["views"] == 0)
check("views reach alag", s["metrics"]["reach"] == 50)
check("bool None", s["metrics"]["likes"] is None)
check("nan None", s["metrics"]["shares"] is None)
check("negative None", s["metrics"]["comments"] is None)
check("retention clamp", s["metrics"]["retention"] == 100)
check("saved alias", s["metrics"]["saves"] == 7)
check("watch hours", s["metrics"]["watch_time_hours"] == 2.0)
check("missing None", s["metrics"]["subscribers_lost"] is None)
check("fresh not stale", s["stale"] is False)

old = al.normalize_snapshot({"views": 100, "likes": 5}, "youtube", "snap",
                            "2026-12-01T00:00:00+00:00", now)
check("purana stale", old["stale"] is True and old["age_hours"] > 48)
new = al.normalize_snapshot({"views": None, "likes": 9}, "youtube", "snap",
                            "2026-12-15T11:00:00+00:00", now)
m = al.merge_snapshots(old, new)
check("None asal na mitaye", m["metrics"]["views"] == 100)
check("naya number jeeta", m["metrics"]["likes"] == 9)
check("carried stale label", m["stale"] is True and "views" in m["carried_forward"])
check("idempotent", al.merge_snapshots(m, m)["metrics"] == m["metrics"])
check("malformed row", al.normalize_snapshot("x")["ok"] is False)
check("ajnabi channel", al.normalize_snapshot({}, "youtube", "nope")["channel"] is None)

posts = [{"channel": "snap", "format": "shayari", "hook": "dard",
          "views": 2000, "retention": 25, "shares": 2, "saves": 1,
          "comments": 1, "subscribers_gained": 0} for _ in range(8)]
posts += [{"channel": "ramtech", "format": "demo", "hook": "sawaal",
           "views": 500, "retention": 70} for _ in range(2)]
g = al.group_learning(posts)
check("channel group", g["groups"]["channel"]["snap"]["posts"] == 8)
check("chhota sample low", g["groups"]["channel"]["ramtech"]["confidence"] == "low")
check("bada sample claim", g["groups"]["channel"]["snap"]["claim_allowed"] is True)
check("format hook alag", "shayari" in g["groups"]["format"] and "dard" in g["groups"]["hook"])
w = al.detect_weaknesses(posts)
codes = {x["code"] for x in w}
check("retention weakness", "retention_low" in codes)
check("shares weakness", "shares_low" in codes)
check("sab IDEA_ONLY", all(x["status"] == "IDEA_ONLY" and
      x["publishing_permission"] is False for x in w))
ex = al.improvement_experiments(w)
check("ek variable", all(e["variable"] and e["novelty_check_required"]
      and e["owner_approval_required"] for e in ex))
ci = al.competitor_inputs([{"source": "youtube-data-api", "title": "X",
                            "channel": "Y"},
                           {"source": "z", "error": "boom"}])
check("competitor stats None", len(ci) == 1 and ci[0]["views"] is None
      and ci[0]["technique_only"] is True)
rep = al.dashboard_report(posts, [old, s], [{"title": "T"}])
check("dashboard json", bool(json.dumps(rep)))
check("dashboard stale ginati", rep["stale_snapshots"] == 1)
check("dashboard permission band", rep["publishing_permission"] is False)
check("dictionary views reach", "views" in al.METRIC_DICTIONARY
      and "reach" in al.METRIC_DICTIONARY)

print("%d/%d PASS" % (passed, passed + failed))
sys.exit(1 if failed else 0)
```

## Jaanch sach
- /tmp isolated copy mein py_compile OK, probe **30/30 PASS**, socket guard network-zero.
- Asal pipeline apply NAHI kiya (Phase 5 apply batch chal raha hai).

## Patch notes (apply lane ke liye)
1. `analytics_api.normalize_rows`: signature barkarar, andar `analytics_learning.normalize_snapshot` use karo; views reach se mat bharo, missing None rakho. Purane caller jo 0 expect karte hain unki jaanch pehle (winner_flop score None-safe banana hoga).
2. Nightly wiring: pull_all_channels ke baad snapshots merge, phir dashboard_report state mein `analyticsLearning` key par; RESEARCH_LOOP_ENABLED default OFF ke peeche.
3. App dashboard section baad mein; stale warning aur confidence dikhana lazmi, chhote sample par daava nahi.
4. Rollback: module + wiring hatao, state key chhodo (purana code ignore karega), posting taale untouched.

## Apply-ready?
Draft ke roop mein haan, shart ke saath: normalize_rows caller audit, winner_flop None-safe, nightly wiring, app UI, asal analytics data par threshold jaanch NOT VERIFIED. Real competitor statistics NOT VERIFIED. Kuch post/upload/schedule/deploy/push/network/secrets nahi, posting taale band.

## Agla hissa
Phase 8 bulk2: normalize_rows null-preserving patch + winner_flop None-safe + nightly wiring design, ya Phase 5 apply ke baad bulk1 apply lane.

# Mercury draft — analytics map/apply nakli-zero band (15 Dec 2026)

## Gap (probe se sabit, asal code)
`normalize_rows` mein Phase 8 niyam hai missing=None, asal 0 bacha — par
`map_metrics_to_posts` `_to_finite_nonneg` se missing ko 0.0 bana deta tha aur
`apply_metrics_to_posts` us nakli 0 se post ke asal views (500) aur retention
(60) mita kar status ANALYSED kar deta tha. Retention 250 clamp nahi hota tha,
bool likes chup-chaap 0, ek hi platform ki duplicate row views double
(100+100=200), do-platform merge mein watch_time_hours judta nahi tha
(2 ghante gayab, sirf 3 bacha) aur retention first-wins tha.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (23,900 token): code probe 9/9 PASS. Chook: test import
  `from analytics import` invent, existing-test assert note aadha/galat.
- Corrected round (9,083 token): REJECT — scope-regression, `A.apply`
  jaisi API invent, test file hi badal di. Sirf assert-badlaav table sahi thi.
- Final Muse splice: round-1 code + additive `platforms` list + test import
  asal pattern par. /tmp probe **23/23 PASS**, network zero.

## Faisle
- Missing/galat/bool/negative/NaN/inf = None, asal 0 bacha.
- Duplicate (platform, external_id) row: aakhri jeete (export chronological,
  corrected snapshot); sum/max nahi.
- Alag platform: count + watch_time_hours juden; retention/avg
  views-weighted average, views na hon toh maujood wala, dono missing None.
- apply: None post ko chhue nahi; asal metric bina status/platform/count
  nahi badalta; asal metric par hi POSTED->ANALYSED; retention clamp 100.
- Title-match + ambiguous external-id vyavhaar barkarar.

## Apply ke samay existing test badlaav (test_analytics_reply_p0.py)
1. `metrics_by_post_id["p1"]["views"]==300` -> `==100` (duplicate last-wins)
2. `metrics_by_post_id["p1"]["retention"]==0` -> `is None`
3. `st["posts"][0]["retention"]==0` -> `st["posts"][0].get("retention") is None`

## Apply-ready
Haan, sharton ke saath: pipeline/analytics_api.py mein sirf ye do function
badlo, nayi test file pipeline/tests/test_analytics_map_apply.py rakho,
upar ke 3 assert badlo, poori suite chalao. Asal pipeline apply abhi NAHI
kiya gaya. Live analytics number NOT VERIFIED. Posting taale band.

## Code (splice-ready)
```python
def map_metrics_to_posts(rows, posts):
    """Rows -> {post_id: metrics}. Pehle external id, phir ek-matra title."""
    post_list = []
    if isinstance(posts, list):
        for p in posts:
            if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"]:
                post_list.append(p)
    by_ext, ambiguous_ext = {}, set()
    for p in post_list:
        for plat, ext in _external_ids(p).items():
            if not _good_id(ext):
                continue
            key = (plat, ext)
            if key in by_ext:
                ambiguous_ext.add(key)
            else:
                by_ext[key] = p
    for key in ambiguous_ext:
        by_ext.pop(key, None)
    by_title = {}
    for p in post_list:
        title = _clean_text(p.get("title"))
        if title:
            by_title.setdefault(title.lower(), []).append(p)

    # Pass 1: har row ko (post, platform, external_id) se map karo.
    # Ek hi (platform, external_id) ki duplicate rows: aakhri row jeete
    # (kyunki export chronological hota hai, aakhri sabse naya/corrected data).
    raw = {}  # pid -> {(platform, ext): metrics_dict}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        platform = _clean_text(r.get("platform"))
        ext = _clean_text(r.get("external_id") or r.get("id"))
        p = None
        if platform and _good_id(ext):
            p = by_ext.get((platform, ext))
        if p is None:
            title = _clean_text(r.get("title"))
            if title:
                cand = by_title.get(title.lower(), [])
                if len(cand) == 1:
                    p = cand[0]
        if p is None:
            continue
        pid = p["id"]
        m = {}
        for k in ("views", "likes", "comments", "shares", "saves",
                  "retention", "avg_percentage_viewed", "watch_time_hours",
                  "subscribers"):
            m[k] = _num_or_none(
                r.get(k),
                clamp100=(k in ("retention", "avg_percentage_viewed"))
            )
        m["platform"] = platform or ""
        m["channel"] = _clean_text(r.get("channel")) or _clean_text(p.get("channel"))
        m["external_id"] = ext if _good_id(ext) else ""
        key = (m["platform"], m["external_id"])
        raw.setdefault(pid, {})[key] = m

    # Pass 2: platforms merge karo.
    out = {}
    for pid, plat_map in raw.items():
        merged = {}
        # Count metrics + watch_time_hours: cross-platform sum.
        # Agar kisi platform ka metric None hai, use skip karo.
        count_keys = ("views", "likes", "comments", "shares", "saves",
                      "subscribers", "watch_time_hours")
        for k in count_keys:
            vals = [m[k] for m in plat_map.values() if m.get(k) is not None]
            merged[k] = sum(vals) if vals else None

        # retention/avg: views-weighted average jab dono ke views hon,
        # warna maujood wala; dono missing toh None.
        for k in ("retention", "avg_percentage_viewed"):
            entries = [(m[k], m.get("views")) for m in plat_map.values()
                       if m.get(k) is not None]
            if not entries:
                merged[k] = None
                continue
            has_all_views = all(v is not None for _, v in entries)
            total_v = sum(v for _, v in entries if v is not None)
            if len(entries) > 1 and has_all_views and total_v > 0:
                merged[k] = sum(r * v for r, v in entries) / total_v
            else:
                # weighted nahi kar sakte: pehla entry jiske paas views ho, warna pehla
                chosen = None
                for r, v in entries:
                    if v is not None and v > 0:
                        chosen = r
                        break
                merged[k] = chosen if chosen is not None else entries[0][0]

        # platform/external_id/channel: pehle wali platform ki info rakho.
        first = next(iter(plat_map.values()))
        merged["platforms"] = list(dict.fromkeys(
            m["platform"] for m in plat_map.values() if m["platform"]))
        merged["platform"] = first["platform"]
        merged["channel"] = first["channel"]
        merged["external_id"] = first["external_id"]
        out[pid] = merged
    return out


def apply_metrics_to_posts(state, metrics_by_post_id):
    n = 0
    if not isinstance(state, dict) or not isinstance(metrics_by_post_id, dict):
        return n
    for p in state.get("posts") or []:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        m = metrics_by_post_id.get(p["id"])
        if not isinstance(m, dict):
            continue
        updated = False
        for k in ("views", "likes", "comments", "shares", "saves", "retention",
                  "avg_percentage_viewed", "watch_time_hours", "subscribers"):
            v = m.get(k)
            if v is None or isinstance(v, bool):
                continue
            try:
                f = float(v)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(f) or f < 0:
                continue
            # retention/avg 0-100 clamp
            if k in ("retention", "avg_percentage_viewed") and f > 100:
                f = 100.0
            p[k] = f
            updated = True
        if updated:
            p["metrics_platform"] = _clean_text(m.get("platform"))
            p["metrics_external_id"] = _clean_text(m.get("external_id"))
            if p.get("status") == "POSTED":
                p["status"] = "ANALYSED"
            n += 1
    return n
```

## Test file (pipeline/tests/test_analytics_map_apply.py)
```python
import unittest
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analytics_api as _A
map_metrics_to_posts=_A.map_metrics_to_posts
apply_metrics_to_posts=_A.apply_metrics_to_posts


class TestMapMetricsToPosts(unittest.TestCase):
    """map_metrics_to_posts ke liye offline tests."""

    def setUp(self):
        self.posts = [
            {"id": "p1", "title": "Video A", "youtube_video_id": "yt1"},
            {"id": "p2", "title": "Video B", "instagram_media_id": "ig1"},
            {"id": "p3", "title": "Video C", "youtube_video_id": "yt2",
             "instagram_media_id": "ig2"},
        ]

    def test_missing_metric_is_none_not_zero(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "views": "100"}]
        result = map_metrics_to_posts(rows, self.posts)
        m = result["p1"]
        self.assertEqual(m["views"], 100.0)
        self.assertIsNone(m["likes"])
        self.assertIsNone(m["comments"])
        self.assertIsNone(m["retention"])
        self.assertIsNone(m["watch_time_hours"])

    def test_actual_zero_stays_zero(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "views": "0"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["views"], 0.0)

    def test_bool_metric_is_none(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "likes": True}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p1"]["likes"])

    def test_negative_metric_is_none(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "views": "-5"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p1"]["views"])

    def test_nan_inf_metric_is_none(self):
        for bad in ("nan", "inf", "-inf"):
            rows = [{"platform": "youtube", "external_id": "yt1", "views": bad}]
            result = map_metrics_to_posts(rows, self.posts)
            self.assertIsNone(result["p1"]["views"])

    def test_retention_clamped_to_100(self):
        rows = [{"platform": "youtube", "external_id": "yt1", "retention": "250"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["retention"], 100.0)

    def test_duplicate_same_platform_last_wins(self):
        rows = [
            {"platform": "youtube", "external_id": "yt1", "views": "100"},
            {"platform": "youtube", "external_id": "yt1", "views": "150"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["views"], 150.0)

    def test_cross_platform_counts_sum(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100"},
            {"platform": "instagram", "external_id": "ig2", "views": "50"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p3"]["views"], 150.0)

    def test_cross_platform_watch_time_sums(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "watch_time_hours": "10"},
            {"platform": "instagram", "external_id": "ig2", "watch_time_hours": "5"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p3"]["watch_time_hours"], 15.0)

    def test_retention_views_weighted_average(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100", "retention": "60"},
            {"platform": "instagram", "external_id": "ig2", "views": "300", "retention": "40"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        # (60*100 + 40*300) / 400 = 45
        self.assertAlmostEqual(result["p3"]["retention"], 45.0)

    def test_retention_only_one_platform_has_it(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100", "retention": "60"},
            {"platform": "instagram", "external_id": "ig2", "views": "300"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p3"]["retention"], 60.0)

    def test_retention_both_missing(self):
        rows = [
            {"platform": "youtube", "external_id": "yt2", "views": "100"},
            {"platform": "instagram", "external_id": "ig2", "views": "300"},
        ]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertIsNone(result["p3"]["retention"])

    def test_title_match_unique(self):
        rows = [{"platform": "youtube", "title": "Video A", "views": "100"}]
        result = map_metrics_to_posts(rows, self.posts)
        self.assertEqual(result["p1"]["views"], 100.0)

    def test_ambiguous_external_id_ignored(self):
        posts = [
            {"id": "p1", "title": "A", "youtube_video_id": "same"},
            {"id": "p2", "title": "B", "youtube_video_id": "same"},
        ]
        rows = [{"platform": "youtube", "external_id": "same", "views": "100"}]
        result = map_metrics_to_posts(rows, posts)
        self.assertEqual(result, {})

    def test_empty_rows_returns_empty(self):
        self.assertEqual(map_metrics_to_posts([], self.posts), {})


class TestApplyMetricsToPosts(unittest.TestCase):
    """apply_metrics_to_posts ke liye offline tests."""

    def test_none_metric_does_not_touch_post(self):
        state = {"posts": [{"id": "p1", "status": "POSTED", "views": 50}]}
        metrics = {"p1": {"views": None, "likes": None}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        p = state["posts"][0]
        self.assertEqual(p["views"], 50)
        self.assertEqual(p["status"], "POSTED")
        self.assertNotIn("metrics_platform", p)

    def test_actual_metric_updates_status(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"views": 100, "platform": "youtube", "external_id": "yt1"}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        p = state["posts"][0]
        self.assertEqual(p["views"], 100)
        self.assertEqual(p["status"], "ANALYSED")
        self.assertEqual(p["metrics_platform"], "youtube")
        self.assertEqual(p["metrics_external_id"], "yt1")

    def test_already_analysed_stays_analysed(self):
        state = {"posts": [{"id": "p1", "status": "ANALYSED"}]}
        metrics = {"p1": {"views": 100}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_wrong_shape_no_crash(self):
        self.assertEqual(apply_metrics_to_posts("bad", {"p1": {"views": 1}}), 0)
        self.assertEqual(apply_metrics_to_posts({"posts": []}, "bad"), 0)
        self.assertEqual(apply_metrics_to_posts(None, None), 0)

    def test_zero_metric_is_applied(self):
        state = {"posts": [{"id": "p1", "status": "POSTED", "views": 50}]}
        metrics = {"p1": {"views": 0}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["views"], 0)
        self.assertEqual(state["posts"][0]["status"], "ANALYSED")

    def test_retention_clamped_in_apply(self):
        state = {"posts": [{"id": "p1", "status": "POSTED"}]}
        metrics = {"p1": {"retention": 250}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 1)
        self.assertEqual(state["posts"][0]["retention"], 100.0)

    def test_bool_metric_skipped(self):
        state = {"posts": [{"id": "p1", "status": "POSTED", "likes": 5}]}
        metrics = {"p1": {"likes": True}}
        n = apply_metrics_to_posts(state, metrics)
        self.assertEqual(n, 0)
        self.assertEqual(state["posts"][0]["likes"], 5)
        self.assertEqual(state["posts"][0]["status"], "POSTED")



class TestPlatformsList(unittest.TestCase):
    def test_platforms_list(self):
        posts=[{"id":"p3","title":"C","youtube_video_id":"yt2","instagram_media_id":"ig2"}]
        rows=[{"platform":"youtube","external_id":"yt2","views":100},
              {"platform":"instagram","external_id":"ig2","views":50}]
        m=map_metrics_to_posts(rows,posts)["p3"]
        self.assertEqual(m["platforms"],["youtube","instagram"])

if __name__ == "__main__":
    unittest.main()
```

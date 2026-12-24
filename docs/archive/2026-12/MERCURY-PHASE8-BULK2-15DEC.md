# Mercury Phase 8 Bulk2 — normalize_rows null-preserving + winner_flop None-safe (15 Dec 2026)

## Mode farak ka sach (sabse zaroori)
- Mercury ko medium reasoning (helper default, max 65536) par ek-ek call karke, beech mein ruk kar chalaya. Teen koshish, teeno jawab khaali:
  1. medium + 65536: 63,367 token, saare 62,735 completion reasoning mein, finish=length, output 0 akshar.
  2. medium + 16000 (seema jod kar): 16,325 token, reasoning 15,637, finish=length, output 0.
  3. medium + 65536 skeleton dekar: 65,631 token, reasoning 65,175, finish=length, output 0.
- Matlab medium mode mein Mercury soch mein hi poora budget kha jata hai; galtiyan low mode se kam huin ya nahi, iska saboot nahi mila kyunki code aaya hi nahi. Low mode kam se kam jawab deta tha (galtiyon ke saath). Medium/high code bulk ke liye is samay kaam ka nahi jab tak reasoning budget alag se seemit na ho — faisla parent/Rishabh ka.
- Neeche ka draft Muse splice hai, Mercury ka nahi. Jhootha Mercury-done nahi.

## Gap asal code se verify
- `analytics_api.normalize_rows`: views missing par reach views ban jata tha (probe: reach 500 -> views 500.0), baaki missing metrics 0.0 nakli zero, score bhi usi par.
- `winner_flop` score sort; None-score ka koi bandobast nahi tha.
- IG insights (`instagram_channel_analytics`) missing value par vv=0 bharta hai.
- Callers: youtube_video_analytics / youtube_channel_analytics / instagram_channel_analytics (normalize_rows), nightly_pack + checklist_ops (winner_flop).

## Patch code (analytics_api.py mein _metric jodo, normalize_rows + winner_flop badlo)
```python
def _metric(value, clamp100=False):
    """Phase 8: missing/invalid = None (nakli zero nahi), asal 0 bacha."""
    if value is None or isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v < 0:
        return None
    if clamp100 and v > 100:
        v = 100.0
    return v

def _validate_date_range(start, end):
    if not isinstance(start, str) or not isinstance(end, str):
        return "invalid date"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", end):
        return "invalid date"
    try:
        sd = datetime.date.fromisoformat(start)
        ed = datetime.date.fromisoformat(end)
    except Exception:
        return "invalid date"
    if sd > ed:
        return "start after end"
    if (ed - sd).days > 366:
        return "range too long"
    return None


def normalize_rows(rows, platform):
    """Ek shape, par missing metric None rahega, asal 0 bacha rahega.
    views/reach alag hain — reach kabhi views nahi banega."""
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        plat = _clean_text(platform if platform is not None else r.get("platform"))
        channel = _clean_text(r.get("channel"))
        vid = _clean_text(r.get("video") or r.get("id"))
        title = _clean_text(r.get("title") or r.get("caption"))
        views = _metric(r.get("views"))
        reach = _metric(r.get("reach"))
        likes = _metric(r.get("likes"))
        comments = _metric(r.get("comments"))
        shares = _metric(r.get("shares"))
        saves = _metric(r.get("saves") if r.get("saves") is not None else r.get("saved"))
        retention = _metric(r.get("retention"), clamp100=True)
        avg = _metric(
            r.get("avg_percentage_viewed") if r.get("avg_percentage_viewed") is not None
            else r.get("averageViewPercentage") if r.get("averageViewPercentage") is not None
            else r.get("average percentage viewed"), clamp100=True)
        wth = _metric(r.get("watch_time_hours"))
        if wth is None:
            est = _metric(r.get("estimatedMinutesWatched"))
            if est is not None:
                wth = est / 60.0
        subs = _metric(
            r.get("subscribers") if r.get("subscribers") is not None else r.get("subscribersGained"))
        row = {"platform": plat, "channel": channel, "id": vid,
               "external_id": vid, "title": title,
               "views": views, "reach": reach, "likes": likes,
               "comments": comments, "shares": shares, "saves": saves,
               "retention": retention, "avg_percentage_viewed": avg,
               "watch_time_hours": wth, "subscribers": subs}
        missing = [k for k in ("views", "shares", "saves", "comments")
                   if row[k] is None]
        if views is None:
            row["score"] = None
        else:
            score = round(views + 20 * (shares or 0) + 20 * (saves or 0)
                          + 5 * (comments or 0), 1)
            row["score"] = score if math.isfinite(score) else None
            if row["score"] is None and "views" not in missing:
                missing.append("score")
        row["score_missing"] = missing
        out.append(row)
    return sorted(out, key=lambda x: (x["score"] is None, -(x["score"] or 0)))


def winner_flop(rows):
    """Winner/flop daava sirf scored rows par; None-score bahar,
    6 se kam scored par daava nahi."""
    if not isinstance(rows, list):
        return {"enough_data": False, "rows": 0,
                "note": "6 se kam post — winner/flop ka daava nahi, data jama karo"}
    scored = []
    for r in rows:
        if isinstance(r, dict) and _metric(r.get("score")) is not None:
            scored.append((_metric(r.get("score")), r))
    if len(scored) < 6:
        plat = ""
        for r in rows:
            if isinstance(r, dict) and r.get("platform"):
                plat = r["platform"]
                break
        scored = [(r["score"], r) for r in normalize_rows(rows, plat)
                  if r["score"] is not None]
    scored.sort(key=lambda x: -x[0])
    sorted_rows = [r for _, r in scored]
    if len(sorted_rows) < 6:
        return {"enough_data": False, "rows": len(sorted_rows),
                "note": "6 se kam scored post — winner/flop ka daava nahi, data jama karo"}
    return {"enough_data": True, "winners": sorted_rows[:3],
            "flops": sorted_rows[-3:],
            "note": "winner ke 3 angle naye andaaz mein, flop wala andaaz 14 din band"}


```

## Caller wiring notes (apply samay)
1. IG insights: `vv = 0` ki jagah `vv = None`, `values[0].get("value", 0)` ki jagah `.get("value")`, except mein `vv = None`; `_to_finite_nonneg(vv)` hatao, normalize_rows ka _metric sambhalega. Insights fail par row mein koi metric key nahi — missing None rahega.
2. nightly_pack/checklist_ops winner_flop return shape wahi hai; enough_data False par rows = scored ginati hai, kul rows nahi — report text mein ye saaf rakho.
3. Jo caller row["views"] number maan kar arithmetic kare, use None sambhalna hoga; grep apply samay: `["views"]`, `["score"]`, `.get("views")` pipeline + app.js. App dashboard mein None ko "data nahi" dikhao, 0 nahi.
4. score_missing khaali na ho to score aadha hai — dashboard/learning mein poora daava mat karo.
5. Purani stored rows jinme nakli 0 bhara hai, woh peeche se theek nahi hongi; naye snapshot se hi sach aayega. Purane data ko learning mein kam bharosa do.

## Test (offline asal run)
- /tmp copy par splice, py_compile OK, probe 15/15 PASS network guard ke saath: reach alag/views None, asal 0 bacha, bool/negative/NaN/string-invalid None, aadha score + score_missing, None-score sort ant mein, watch_time asal 0 overwrite nahi, estimatedMinutesWatched convert, aliases + clamp, malformed safe, winner_flop 6 scored daava, None-score daave se bahar, numeric string.
- Asal pipeline apply nahi kiya (Phase 7 apply batch chal raha hai).

## Apply-ready
Haan draft ke roop mein, sharton ke saath: Phase 7 batch ke baad asal analytics_api.py dobara padh kar splice, IG insights patch saath, caller grep (views/score arithmetic), poori Python suite + JS dashboard None jaanch, phir laptop/push/CI. Asal API data par threshold NOT VERIFIED. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## Agla gap
Phase 8 bulk3 (nightly wiring flag OFF + dashboard None dikhawat) ya media+audio novelty apply lane.

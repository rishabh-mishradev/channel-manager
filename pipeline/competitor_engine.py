# pipeline/competitor_engine.py
"""Competitor system — khud dhunde, khud badle (Rishabh order 16 Dec).

List Rishabh nahi dega. Har channel apne 10 competitor khud chunta hai:
- YouTube Data API official raasta hi (search.list niche query se
  channelId, channels.list se subscriber/view/video ginati).
  Scraping/bot scroll BAN hai.
- Level band apne size se banta hai: zero par chhote-par-active
  channel (50..50,000 subs), jaise-jaise apna channel badhe band
  upar uthta hai aur bade competitor judte hain.
- Jinse aage nikal gaye (apne subs AUR views dono >= competitor)
  ya jo 180 din se inactive hain, woh hat-te hain.
- Quota: search.list 100 unit/query. Roz 1 query/channel rotation
se chalti hai (dusri query agle din; pehli fail/khaali ho toh dusri
usi run mein fallback) — aam din 3 channel = 300 unit + channels.list
~3, purani list retained+merge hoti hai isliye quality nahi girti.
Aaj (IST) ka data state mein fresh ho toh same-day rerun par search
bilkul skip (0 unit). Transient failure par ek bounded retry;
worst case (har query fail+retry) bhi Google free quota ke andar.
  YouTube free quota 10,000 unit/roz — iske andar aaram se.
- Instagram competitor ki official API nahi hai (dusre ke account
  ke share/like official raaste se nahi milte) — IG taraf sirf apne
  account ke insights + Rishabh ke save kiye link chalte hain.
  Ye seema chhupayi nahi gayi hai.
State record: state["competitors"][channel] = [ {channel_id, title,
subscribers, views, videos, views_per_video, score, added_at,
last_seen_at, reason} ] — nightly upsert mein persist hota hai.
"""
import datetime
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request

CHANNELS = ("snap", "ramtech", "editing")
MAX_COMPETITORS = 10
MAX_QUERIES_PER_CHANNEL = 2
SEARCH_QUOTA_COST = 100
CHANNELS_QUOTA_COST = 1
INACTIVE_DAYS = 180
TIMEOUT = 30
MAX_BODY = 1_000_000
MAX_REQUEST_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 1
RETRYABLE_HTTP_CODES = frozenset({408, 429, 500, 502, 503, 504})
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30),
                        "IST")

# Niche queries — channel ke kaam se, kisi naam ki list nahi.
NICHE_QUERIES = {
    "snap": ("hindi shayari shorts", "hindi comedy relatable shorts"),
    "ramtech": ("hindi tech tips small business", "website banaye hindi"),
    "editing": ("photo editing before after hindi", "mobile photo edit tutorial hindi"),
}

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"


def _api_key(env=None):
    env = os.environ if env is None else env
    for name in ("YOUTUBE_API_KEY", "YT_API_KEY"):
        v = env.get(name)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def level_band(own_subs):
    """Apne size ke hisaab se competitor band (subs min, max).
    Zero par bhi band hai — chhote active channel hi pehle
    competitor hain, crore-subs wale nahi."""
    try:
        own = max(0, int(own_subs or 0))
    except (TypeError, ValueError):
        own = 0
    lo = max(50, int(own * 0.3))
    hi = max(50_000, own * 30)
    return lo, hi


def _num(v):
    try:
        n = int(str(v).replace(",", ""))
        return n if n >= 0 else 0
    except (TypeError, ValueError):
        return 0


def score_candidate(cand, own_subs):
    """Score: views/video (asal taakat), subs band ke andar stretch
    (apne se thoda bada = seekhne layak), activity. Band ke bahar
    bahut bada/chhota score ghata hai, zero nahi — band khaali ho
    toh bhi kuch mile."""
    subs = _num(cand.get("subscribers"))
    views = _num(cand.get("views"))
    videos = max(1, _num(cand.get("videos")))
    vpv = views / videos
    lo, hi = level_band(own_subs)
    score = math.log10(vpv + 1) * 40.0
    # Stretch: apne se 3x-10x bada sabse achha competitor
    own = max(100, int(own_subs or 0))
    ratio = subs / own
    if 1.0 <= ratio <= 10.0:
        score += 30.0
    elif 0.3 <= ratio < 1.0:
        score += 18.0
    elif 10.0 < ratio <= 100.0:
        score += 12.0
    # Band ke bahar log-scale sakht penalty: crore-subs channel
    # views/video ke zor par zero-level list mein top nahi karega,
    # par band khaali ho toh woh phir bhi candidate bacha rahega
    # (score zero/negative-filter nahi hai).
    if subs < lo:
        score -= 20.0 + 10.0 * math.log10(lo / max(1, subs))
    if subs > hi:
        score -= 40.0 + 15.0 * math.log10(subs / hi)
    return round(score, 2)


def is_surpassed(comp, own_subs, own_views):
    """Jisse aage nikal gaye: apne subs AUR views dono >=."""
    return (_num(own_subs) >= _num(comp.get("subscribers"))
            and _num(own_views) >= _num(comp.get("views"))
            and _num(comp.get("subscribers")) > 0)


def select_competitors(existing, candidates, own_subs, own_views,
                       now=None, limit=MAX_COMPETITORS,
                       exclude_ids=None):
    """10 competitor chuno: purane jo ab bhi layak hain bachein,
    surpassed/inactive hatein, naye bade juden. Har successful refresh
    mein retained aur naye candidates ko ek score par rank karo, taaki
    channel grow hone par naya level purani full list ko replace kar sake."""
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    excluded = {str(x) for x in (exclude_ids or []) if x}
    by_id = {}
    for c in (candidates or []):
        if isinstance(c, dict) and c.get("channel_id") \
                and str(c["channel_id"]) not in excluded:
            by_id[str(c["channel_id"])] = dict(c)
    kept = []
    dropped = []
    for old in (existing or []):
        if not isinstance(old, dict) or not old.get("channel_id"):
            continue
        cid = str(old["channel_id"])
        if cid in excluded:
            dropped.append({"channel_id": cid, "reason": "self"})
            continue
        fresh = by_id.get(cid, old)  # nayi ginati mile toh wahi
        merged = {**old, **fresh}
        if is_surpassed(merged, own_subs, own_views):
            dropped.append({"channel_id": cid, "reason": "surpassed"})
            continue
        last = merged.get("last_upload_at") or merged.get("last_seen_at")
        try:
            last_dt = datetime.datetime.fromisoformat(
                str(last).replace("Z", "+00:00"))
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=datetime.timezone.utc)
            if (now - last_dt).days > INACTIVE_DAYS and cid not in by_id:
                dropped.append({"channel_id": cid, "reason": "inactive"})
                continue
        except (TypeError, ValueError):
            pass  # C49:PARSE-GUARD
        merged["score"] = score_candidate(merged, own_subs)
        merged["views_per_video"] = round(
            _num(merged.get("views"))
            / max(1, _num(merged.get("videos"))), 1)
        merged["last_checked_at"] = now.isoformat(timespec="seconds")
        # last_seen sirf tab jab candidate mein asal mein dobara
        # dikha — warna inactive-drop kabhi fire hi nahi hoga.
        if cid in by_id:
            merged["last_seen_at"] = now.isoformat(timespec="seconds")
        kept.append(merged)
    kept_ids = {str(k["channel_id"]) for k in kept}
    fresh_pool = []
    for cid, c in by_id.items():
        if cid in kept_ids:
            continue
        if is_surpassed(c, own_subs, own_views):
            continue
        c = dict(c)
        c["score"] = score_candidate(c, own_subs)
        c["added_at"] = now.isoformat(timespec="seconds")
        c["last_seen_at"] = now.isoformat(timespec="seconds")
        c["reason"] = "auto_discovered"
        fresh_pool.append(c)
    selected = kept + fresh_pool
    selected.sort(key=lambda x: -x.get("score", 0))
    if len(selected) > limit:
        dropped += [{"channel_id": str(s["channel_id"]),
                     "reason": "weakest"} for s in selected[limit:]]
        selected = selected[:limit]
    return {"competitors": selected, "dropped": dropped}


def _get_json(url, opener=None, on_attempt=None):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    open_fn = opener or urllib.request.urlopen
    for attempt in range(MAX_REQUEST_ATTEMPTS):
        try:
            if callable(on_attempt):
                on_attempt()
            with open_fn(req, timeout=TIMEOUT) as resp:
                body = resp.read(MAX_BODY + 1)
            if len(body) > MAX_BODY:
                raise RuntimeError("response bahut bada")
            try:
                return json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise RuntimeError("YouTube API invalid JSON") from None
        except urllib.error.HTTPError as exc:
            if (attempt + 1 < MAX_REQUEST_ATTEMPTS
                    and exc.code in RETRYABLE_HTTP_CODES):
                time.sleep(RETRY_DELAY_SECONDS)
                continue
            raise RuntimeError(
                f"YouTube API HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if attempt + 1 < MAX_REQUEST_ATTEMPTS:
                time.sleep(RETRY_DELAY_SECONDS)
                continue
            raise RuntimeError(
                f"YouTube API network {type(exc).__name__}") from None
    raise RuntimeError("YouTube API request attempts exhausted")


def _safe_failure(exc):
    message = str(exc)
    if (message.startswith("YouTube API HTTP ")
            or message.startswith("YouTube API network ")
            or message == "YouTube API invalid JSON"
            or message == "response bahut bada"):
        return message[:100]
    return type(exc).__name__


def discover_candidates(channel, env=None, opener=None,
                        queries=None, rotate_day=None):
    """Niche search se candidate channel + unki ginati.
    Wapas (candidates, quota_units, error). Key na ho toh saaf
    error, jhootha candidate kabhi nahi.
    rotate_day (din ka ordinal) mile aur queries na di hon toh roz
    sirf 1 niche query chalti hai, dusri agle din — pehli se koi
    channel na mile toh dusri usi run mein fallback chalegi, taaki
    quota bache par candidate pool khaali na rahe."""
    key = _api_key(env)
    if not key:
        return [], 0, "YOUTUBE_API_KEY nahi hai"
    all_qs = list(NICHE_QUERIES.get(channel, ()))
    fallback_qs = []
    if queries:
        qs = list(queries)[:MAX_QUERIES_PER_CHANNEL]
    elif isinstance(rotate_day, int) \
            and not isinstance(rotate_day, bool) and len(all_qs) > 1:
        first = rotate_day % len(all_qs)
        qs = [all_qs[first]]
        fallback_qs = all_qs[:first] + all_qs[first + 1:]
    else:
        qs = all_qs[:MAX_QUERIES_PER_CHANNEL]
    quota = 0

    def request_json(url, cost):
        nonlocal quota

        def charge_attempt():
            nonlocal quota
            quota += cost

        return _get_json(url, opener, on_attempt=charge_attempt)

    channel_ids = []
    errors = []
    since = (datetime.datetime.now(datetime.timezone.utc)
             - datetime.timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
    queue = list(qs)
    while queue:
        q = queue.pop(0)
        params = urllib.parse.urlencode({
            "part": "snippet", "type": "video", "q": q,
            "order": "viewCount", "publishedAfter": since,
            "regionCode": "IN", "maxResults": 25, "key": key})
        try:
            data = request_json(f"{SEARCH_URL}?{params}",
                                SEARCH_QUOTA_COST)
        except Exception as exc:  # noqa: BLE001
            # Ek query fail = dusri query ka data nahi khoyega;
            # quota phir bhi gina jayega (charge_attempt pehle laga).
            errors.append(_safe_failure(exc))
            data = {}
        for item in data.get("items") or []:
            cid = ((item.get("snippet") or {}).get("channelId") or "")
            if cid and cid not in channel_ids:
                channel_ids.append(cid)
        if not channel_ids and fallback_qs:
            # Rotation wali query khaali/fail: dusri query fallback,
            # warna aaj ka candidate pool khaali reh jayega.
            queue.extend(fallback_qs)
            fallback_qs = []
    candidates = []
    for i in range(0, len(channel_ids), 50):
        batch = channel_ids[i:i + 50]
        params = urllib.parse.urlencode({
            "part": "snippet,statistics", "id": ",".join(batch),
            "key": key})
        try:
            data = request_json(f"{CHANNELS_URL}?{params}",
                                CHANNELS_QUOTA_COST)
        except Exception as exc:  # noqa: BLE001
            errors.append(_safe_failure(exc))
            continue
        for item in data.get("items") or []:
            stats = item.get("statistics") or {}
            if stats.get("hiddenSubscriberCount"):
                continue
            subs = _num(stats.get("subscriberCount"))
            views = _num(stats.get("viewCount"))
            videos = _num(stats.get("videoCount"))
            candidates.append({
                "channel_id": item.get("id"),
                "title": str((item.get("snippet") or {}).get("title") or "")[:120],
                "subscribers": subs, "views": views, "videos": videos,
                "views_per_video": round(views / max(1, videos), 1),
                "platform": "youtube",
            })
    # Partial failure: candidates mile toh error note ke saath wapas;
    # kuch na mila aur error hai toh wahi error (purani list bachegi).
    return candidates, quota, "; ".join(errors)


def own_metrics(state, channel):
    """Apne channel ki ginati state se (analytics sync bharta hai).
    Na mile toh 0 — zero level band tab bhi kaam karta hai."""
    own = ((state.get("channel_metrics") or {}).get(channel) or {})
    return _num(own.get("subscribers")), _num(own.get("views"))


def own_channel_id(state, channel):
    """Apna channel_id state se (self-exclusion ke liye), na mile
    toh khaali — nakli id kabhi nahi banti."""
    metrics = (state.get("channel_metrics") or {}).get(channel) or {}
    for src in (metrics, state.get("channel_ids") or {}):
        if isinstance(src, dict):
            v = src.get("channel_id") if src is metrics \
                else src.get(channel)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _aware(now):
    if isinstance(now, datetime.datetime):
        return now if now.tzinfo else now.replace(
            tzinfo=datetime.timezone.utc)
    return datetime.datetime.now(datetime.timezone.utc)


def _fresh_today(prev, old_list, band, now_dt):
    """Aaj (IST) ka successful competitor data state mein hai?
    Status ok/partial/fresh_skip + updated_at aaj IST + list
    khaali nahi + level band wahi. Band badla ho toh fresh nahi —
    naya level naye competitor maangta hai."""
    if not old_list or not isinstance(prev, dict):
        return False
    if prev.get("status") not in ("ok", "partial", "fresh_skip"):
        return False
    prev_band = prev.get("band")
    if isinstance(prev_band, (list, tuple)) \
            and list(prev_band) != list(band):
        return False
    try:
        prev_dt = datetime.datetime.fromisoformat(
            str(prev.get("updated_at", "")).replace("Z", "+00:00"))
    except ValueError:
        return False
    if prev_dt.tzinfo is None:
        prev_dt = prev_dt.replace(tzinfo=datetime.timezone.utc)
    if prev_dt > now_dt + datetime.timedelta(minutes=5):
        return False  # future stamp = clock/state gadbad, fresh nahi
    return prev_dt.astimezone(IST).date() \
        == now_dt.astimezone(IST).date()


def _discover(channel, env, opener, rotate_day):
    try:
        return discover_candidates(channel, env=env, opener=opener,
                                   rotate_day=rotate_day)
    except TypeError as exc:
        # Purana stub rotate_day nahi jaanta — bina rotation ke
        # chalao (nightly_pack ke collect stub jaisa hi compat).
        if "rotate_day" not in str(exc):
            raise
        return discover_candidates(channel, env=env, opener=opener)


def update_competitors(state, env=None, opener=None, now=None):
    """Nightly entry: teeno channel ke 10-10 competitor taaza karo.
    Ek channel fail ho toh baaki chalein, purani list bachi rahe."""
    if not isinstance(state, dict):
        return {"error": "state dict nahi"}
    comp = state.setdefault("competitors", {})
    if not isinstance(comp, dict):
        comp = {}
        state["competitors"] = comp
    status_map = state.setdefault("competitors_status", {})
    if not isinstance(status_map, dict):
        status_map = {}
        state["competitors_status"] = status_map
    now_dt = _aware(now)
    stamp = now_dt.isoformat(timespec="seconds")
    rotate_day = now_dt.astimezone(IST).date().toordinal()
    summary = {"channels": {}, "quota_units": 0, "updated_at": stamp}
    refreshed_any = False
    for channel in CHANNELS:
        own_subs, own_views = own_metrics(state, channel)
        band = level_band(own_subs)
        old_list = comp.get(channel) if isinstance(
            comp.get(channel), list) else []
        prev = status_map.get(channel)
        if _fresh_today(prev, old_list, band, now_dt):
            # Aaj ka data hai — dobara search nahi, 0 unit.
            # updated_at purana hi rakho, warna freshness window
            # har rerun par aage badhta rahega aur kal bhi skip hoga.
            entry = {
                "status": "fresh_skip",
                "kept": len(old_list), "count": len(old_list),
                "candidates_found": 0, "added": 0,
                "quota_units": 0, "own_subs": own_subs,
                "own_views": own_views, "band": band,
                "error": "",
                "reason": "aaj (IST) ka competitor data fresh hai, "
                          "search skip — quota bacha",
                "updated_at": prev.get("updated_at")}
            summary["channels"][channel] = entry
            status_map[channel] = dict(entry)
            continue
        refreshed_any = True
        try:
            candidates, quota, err = _discover(
                channel, env, opener, rotate_day)
        except Exception as e:  # noqa: BLE001
            candidates, quota, err = [], 0, _safe_failure(e)
        if not isinstance(candidates, list):
            candidates = []
        summary["quota_units"] += quota
        if not candidates:
            # Fail YA khaali result: purani list bilkul untouched.
            # Khaali search par select chalana list shrink kar deta.
            entry = {
                "status": "kept_old" if old_list else "empty",
                "kept": len(old_list), "count": len(old_list),
                "candidates_found": 0, "added": 0,
                "quota_units": quota, "own_subs": own_subs,
                "own_views": own_views, "band": band,
                "error": err or "koi candidate nahi mila",
                "updated_at": stamp}
            summary["channels"][channel] = entry
            status_map[channel] = dict(entry)
            continue
        result = select_competitors(
            old_list, candidates, own_subs, own_views, now=now,
            exclude_ids=[own_channel_id(state, channel)])
        comp[channel] = result["competitors"]
        old_ids = {str(c.get("channel_id")) for c in old_list
                   if isinstance(c, dict)}
        added = sum(1 for c in result["competitors"]
                    if str(c.get("channel_id")) not in old_ids)
        entry = {
            "status": "partial" if err else "ok",
            "count": len(result["competitors"]),
            "candidates_found": len(candidates), "added": added,
            "dropped": result["dropped"],
            "quota_units": quota, "own_subs": own_subs,
            "own_views": own_views, "band": band,
            "error": err, "updated_at": stamp}
        summary["channels"][channel] = entry
        status_map[channel] = dict(entry)
    if refreshed_any:
        state["competitors_updated_at"] = stamp
    # Live saboot: summary state mein persist hota hai (nightly
    # upsert), taaki app/log mein dikhe refresh asal mein chala.
    state["competitors_summary"] = summary
    return summary

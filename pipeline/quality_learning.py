"""Asli quality learning loop (26 Dec 2026).

Yahan se pichhli galtiyan, owner ke reject/approve aur (jab asal data
mile) views agla prompt/format badalte hain:

- har job/post ka record: channel, kind, topic, hook, format, status,
  reason, quality gate wajah, route/seed (jo item par hai)
- jeeti recipe ka bhandar + haari recipe ki kaali soochi
- owner Final OK/reject (app.js owner_feedback, approval_records)
- channel intelligence: kaun sa format chala/band, agli video kis
  family/format par aur kyun (basis ke saath)
- directives: asal strings jo dynamic_prompt_engine/ reel_factory ke
  agle script prompt mein jaati hain

Nakli number kabhi nahi: views/retention na mile toh saaf "data nahi
mila". Posting permission hamesha False.
"""
from __future__ import annotations

import datetime
import hashlib
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

CHANNELS = ("snap", "ramtech", "editing")
CHANNEL_LABEL = {"snap": "SnapBakchod", "ramtech": "RamTech Labs",
                 "editing": "FrameWala"}
WAIT_PREFIXES = ("waiting", "queued", "running")
MAX_ATTEMPTS = 180
MAX_FEEDBACK = 80
MAX_RECIPES_PER_CHANNEL = 30
MAX_DIRECTIVES = 5

_CHANNEL_ALIASES = {
    "snap": "snap", "snapbakchod": "snap",
    "ramtech": "ramtech", "ram": "ramtech", "ramtechlabs": "ramtech",
    "editing": "editing", "edit": "editing", "frame": "editing",
    "framewala": "editing",
}
_FAIL_ACTIONS = {
    "OWNER_REJECT": "owner reject — woh format band, naya format/angle lo",
    "NOVELTY_BLOCK": "repeat block — topic/hook/visual naya, last 60 se mila toh mat bhejo",
    "PHOTO_GATE": "photo gate fail — scene line se seedha jodo, chehra frame mein, overlay ke liye jagah",
    "VISUAL_REVIEW": "vision review fail — portrait, ek subject, hands out of frame, simple background",
    "RENDER_MP4": "render fail — pehle simple clean shot, extra layer kam",
    "SCRIPT_FAIL": "script fail — chhoti clear line, hook pehle 2 second",
    "VOCAL_LYRIC": "vocal/lyric fail — chhoti saaf line, ek hi natural awaaz",
    "QUALITY_GATE": "quality gate fail — line ka exact scene, asli photo, face safe",
    "OTHER_BLOCK": "pichhli galti — naya angle, wahi cheez nahi",
}
_ACTION_CATEGORY_ORDER = (
    "OWNER_REJECT", "NOVELTY_BLOCK", "PHOTO_GATE", "VISUAL_REVIEW",
    "RENDER_MP4", "QUALITY_GATE", "SCRIPT_FAIL", "VOCAL_LYRIC",
    "OTHER_BLOCK",
)
_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]+|Bearer\s+\S+|api_key[=:]\s*\S+|"
    r"token[=:]\s*\S+|password[=:]\s*\S+|secret[=:]\s*\S+)",
    re.I)


def _qclean(value: Any, cap: int = 220) -> str:
    text = value if isinstance(value, str) else (
        "" if value is None else str(value))
    text = _SECRET_RE.sub("[REDACTED]", text)
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max(1, cap)]


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    if not math.isfinite(val) or val < 0:
        return None
    return val


def normalize_channel(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    key = re.sub(r"[^a-z]", "", value.strip().lower())
    return _CHANNEL_ALIASES.get(key, "")


def _now_iso(now: Any = None) -> str:
    if isinstance(now, str) and now.strip():
        return now.strip()[:40]
    if isinstance(now, datetime.datetime):
        dt = now
    else:
        dt = datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).isoformat()


def _status_of(item: Dict[str, Any]) -> str:
    raw = item.get("generation_status")
    if not isinstance(raw, str) or not raw.strip():
        raw = item.get("status")
    st = raw.strip().lower() if isinstance(raw, str) else ""
    if st in ("done", "completed", "ready", "generated", "rendered"):
        return "done"
    if st in ("blocked", "failed", "error", "qa_failed"):
        return "blocked"
    if st.startswith(WAIT_PREFIXES):
        return "waiting"
    return st or "unknown"


def classify_failure(item: Dict[str, Any], status: str = "") -> str:
    """Creative/technical failure category; env waits alag."""
    if status == "done" and not item.get("owner_feedback_reject"):
        return ""
    if status in ("waiting", "queued", "running"):
        return ""
    src = _qclean(item.get("source"), 120).lower()
    rc = _qclean(item.get("reason_code"), 80).upper()
    why = _qclean(item.get("generation_error") or item.get("error")
                 or item.get("wajah"), 500)
    why_l = why.lower()
    if (isinstance(item.get("owner_feedback"), dict)
            and str(item["owner_feedback"].get("decision")).lower()
            == "reject") or "dobara" in src:
        return "OWNER_REJECT"
    if "OWNER_REJECT" in rc:
        return "OWNER_REJECT"
    if "NOVELTY" in rc or "novelty" in why_l:
        return "NOVELTY_BLOCK"
    if "VOCAL" in rc or "LYRIC" in rc or "vocal" in why_l or "lyric" in why_l:
        return "VOCAL_LYRIC"
    if "PHOTO" in rc or "photo" in why_l or "image" in why_l:
        if "vision" in why_l or "visual review" in why_l:
            return "VISUAL_REVIEW"
        return "PHOTO_GATE"
    if "video" in why_l and ("probe" in why_l or "ffprobe" in why_l
                             or "mp4" in why_l):
        return "RENDER_MP4"
    if "render" in why_l or "ffmpeg" in why_l or "probe" in why_l:
        return "RENDER_MP4"
    if "script" in why_l:
        return "SCRIPT_FAIL"
    if "quality gate" in why_l or "qa" in rc or "quality" in why_l:
        return "QUALITY_GATE"
    if rc:
        return rc[:40] if rc in _FAIL_ACTIONS else "OTHER_BLOCK"
    return "OTHER_BLOCK" if status == "blocked" else ""


def _kind_of(item: Dict[str, Any]) -> str:
    for key in ("reel_kind", "generation_kind", "kind"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            k = val.strip().lower()
            if k in ("song", "song_reel", "song_video", "song_master"):
                return "song"
            if k in ("shayari",):
                return "shayari"
            if k in ("bakchodi", "comedy"):
                return "bakchodi"
            if k in ("reel", "reels", "video", "photo_post", "image",
                     "thumbnail", "template"):
                continue
            return k[:30]
    return "reel"


def _format_of(item: Dict[str, Any]) -> str:
    var = item.get("variety")
    if isinstance(var, dict) and var.get("style"):
        return _qclean(var.get("style"), 60)
    plan = item.get("snap_plan")
    if isinstance(plan, dict):
        ce = plan.get("comedy_engine")
        vm = plan.get("visual_mode")
        if ce or vm:
            return _qclean(f"{ce or 'snap'}:{vm or 'photo'}", 60)
    for key in ("format", "format_label"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return _qclean(val, 60)
    return _kind_of(item)


def _recipe_key(channel: str, item: Dict[str, Any]) -> Tuple[str, str]:
    """(key, display label) stabil recipe pehchan."""
    kind = _kind_of(item)
    fmt = _format_of(item)
    key = f"{channel}|{kind}|{fmt}".lower()
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]
    label = f"{kind}/{fmt}" if fmt and fmt != kind else kind
    return f"{channel}:{kind}:{fmt}:{digest}", label[:80]


def _timestamp(item: Dict[str, Any]) -> str:
    for key in ("finished_at", "updated_at", "generated_at", "requested_at",
                "created", "at"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:40]
    return ""


def _attempt_record(channel: str, item: Dict[str, Any]) -> Dict[str, Any]:
    status = _status_of(item)
    category = classify_failure(item, status)
    key, label = _recipe_key(channel, item)
    q = item.get("quality")
    gate_reasons: List[str] = []
    if isinstance(q, dict) and isinstance(q.get("reasons"), list):
        gate_reasons = [_qclean(x, 160) for x in q["reasons"][:4] if x]
    vr_done = 0
    vr_total = 0
    if isinstance(item.get("visual_reviews"), list):
        vr_total = len(item["visual_reviews"])
        vr_done = sum(
            1 for r in item["visual_reviews"] if isinstance(r, dict))
    reason = _qclean(item.get("generation_error") or item.get("error")
                    or item.get("wajah"), 300)
    if not reason and category:
        reason = category
    if not reason and isinstance(item.get("owner_feedback"), dict):
        reason = _qclean(item["owner_feedback"].get("reason"), 300)
    hook_val = item.get("hook_line")
    if not hook_val and isinstance(item.get("hook"), dict):
        hook_val = item["hook"].get("hook_line")
    return {
        "job_id": _qclean(item.get("id") or item.get("post_id"), 100),
        "channel": channel,
        "kind": _kind_of(item),
        "topic": _qclean(item.get("topic") or item.get("title"), 160),
        "hook": _qclean(hook_val, 160),
        "format": _qclean(_format_of(item), 60),
        "recipe_key": key,
        "recipe_label": label,
        "status": status,
        "failure_category": category,
        "reason_code": _qclean(item.get("reason_code"), 60),
        "wajah": reason,
        "gate_reasons": gate_reasons,
        "route": _qclean(item.get("route") or item.get("photo_route"), 100),
        "seed": item.get("song_winner", {}).get("seed")
        if isinstance(item.get("song_winner"), dict) else None,
        "visual_reviews": vr_total,
        "at": _timestamp(item),
    }


def _merge_item(base: Dict[str, Any], fresh: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, val in fresh.items():
        if val in (None, "", [], {}):
            continue
        if key in ("generation_error", "error", "wajah", "reason_code",
                   "generation_status", "status", "quality", "route",
                   "owner_feedback", "source", "finished_at", "updated_at"):
            merged[key] = val
        elif key not in merged or merged.get(key) in (None, "", [], {}):
            merged[key] = val
    return merged


def _all_items(state: Dict[str, Any],
               extra_jobs: Optional[Iterable[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for container in ("posts", "generation_jobs", "generationQueue"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            ch = normalize_channel(item.get("channel"))
            if not ch:
                continue
            iid = _qclean(item.get("id") or item.get("post_id"), 100)
            key = iid or f"anon-{len(order)}"
            if key in by_id:
                by_id[key] = _merge_item(by_id[key], item)
            else:
                by_id[key] = dict(item)
                order.append(key)
    for item in extra_jobs or []:
        if not isinstance(item, dict):
            continue
        iid = _qclean(item.get("id") or item.get("post_id"), 100)
        key = iid or f"extra-{len(order)}"
        if key in by_id:
            by_id[key] = _merge_item(by_id[key], item)
        else:
            by_id[key] = dict(item)
            order.append(key)
    return [by_id[k] for k in order]


def _feedback_records(state: Dict[str, Any],
                      items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()

    def _add(ch: str, decision: str, reason: str, fmt: str, kind: str,
             topic: str, at: str, source: str, ref_id: str) -> None:
        decision = decision.lower()
        if decision not in ("approve", "reject") or not ch:
            return
        key = (ref_id or topic, decision, at[:19], fmt)
        if key in seen:
            return
        seen.add(key)
        out.append({
            "job_id": _qclean(ref_id, 100),
            "channel": ch,
            "decision": decision,
            "reason": _qclean(reason, 200),
            "format": _qclean(fmt or kind or "unknown", 60),
            "kind": _qclean(kind or "reel", 30),
            "topic": _qclean(topic, 160),
            "at": at[:40],
            "source": _qclean(source, 80),
        })

    for item in items:
        ch = normalize_channel(item.get("channel"))
        if not ch:
            continue
        fb = item.get("owner_feedback")
        iid = _qclean(item.get("id") or item.get("post_id"), 100)
        if isinstance(fb, dict):
            dec = str(fb.get("decision") or "").strip().lower()
            _add(ch, dec, fb.get("reason") or "",
                 fb.get("previous_format") or _format_of(item),
                 fb.get("previous_kind") or _kind_of(item),
                 fb.get("previous_topic") or fb.get("previous_title")
                 or item.get("topic") or item.get("title") or "",
                 str(fb.get("at") or _timestamp(item) or ""),
                 "owner_feedback", iid)
        # Purane records: approval_records / status (owner_feedback
        # maujood ho toh wahi authority hai — dohri ginti nahi)
        _fb_valid = (isinstance(fb, dict) and str(
            fb.get("decision") or "").strip().lower() in (
                "approve", "reject"))
        appr = item.get("approval_records")
        if isinstance(appr, dict) and not _fb_valid:
            for dest, rec in appr.items():
                if not isinstance(rec, dict):
                    continue
                if rec.get("rejected_at"):
                    _add(ch, "reject", "approval_records rejected_at", "", "",
                         item.get("title") or item.get("topic") or "",
                         str(rec.get("rejected_at") or ""),
                         "approval_records", iid)
                elif rec.get("approved") is True:
                    _add(ch, "approve", "Final OK", "", "",
                         item.get("title") or item.get("topic") or "",
                         str(rec.get("approved_at") or ""),
                         "approval_records", iid)
        st = str(item.get("status") or "").strip().upper()
        if st == "APPROVED" and not _fb_valid:
            _add(ch, "approve", "Final OK", "", "",
                 item.get("title") or item.get("topic") or "",
                 str(item.get("approved_at") or _timestamp(item) or ""),
                 "post_status", iid)
        src = _qclean(item.get("source"), 120).lower()
        if "dobara" in src and st not in ("APPROVED",):
            _add(ch, "reject", "Dobara button — purana pasand nahi aaya",
                 "", _kind_of(item),
                 item.get("topic") or item.get("title") or "",
                 _timestamp(item), "dobara_job", iid)
    return out[-MAX_FEEDBACK:]


def _post_metrics(state: Dict[str, Any],
                  analytics_rows: Optional[List[Dict[str, Any]]]
                  ) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Any]]:
    """Channel-wise numeric views rows only; missing = kuch nahi."""
    by_channel: Dict[str, List[Dict[str, Any]]] = {
        ch: [] for ch in CHANNELS}
    missing = 0
    rows: List[Any] = []
    # 30 Dec jad: wahi post state + analytics_rows dono mein aaye
    # toh views do baar gin kar n jhootha badh jata tha. Id mile
    # toh ek post ek hi baar ginega.
    _seen_ids = set()

    def _dup(item: Dict[str, Any]) -> bool:
        _id = item.get("id") or item.get("post_id") or item.get(
            "external_id")
        if not isinstance(_id, (str, int)) or isinstance(_id, bool) \
                or not str(_id).strip():
            return False
        _key = str(_id).strip()
        if _key in _seen_ids:
            return True
        _seen_ids.add(_key)
        return False

    posts = state.get("posts") if isinstance(state.get("posts"), list) else []
    for p in posts:
        if not isinstance(p, dict):
            continue
        ch = normalize_channel(p.get("channel"))
        if not ch:
            continue
        views = _num(p.get("views"))
        if views is None or views <= 0:
            if str(p.get("status") or "").upper() in (
                    "POSTED", "PUBLISHED"):
                missing += 1
            continue
        if _dup(p):
            continue
        by_channel[ch].append({
            "format": _format_of(p),
            "views": views,
            "likes": _num(p.get("likes")),
            "comments": _num(p.get("comments")),
            "shares": _num(p.get("shares")),
            "saves": _num(p.get("saves")),
            "retention": _num(p.get("retention")),
            "source": "state_posts",
        })
    if isinstance(analytics_rows, list):
        rows = analytics_rows
    for row in rows:
        if not isinstance(row, dict):
            continue
        ch = normalize_channel(row.get("channel") or row.get("channel_id"))
        if not ch:
            continue
        views = _num(row.get("views"))
        if views is None or views <= 0:
            missing += 1
            continue
        if _dup(row):
            continue
        by_channel[ch].append({
            "format": _qclean(row.get("format") or row.get("format_type")
                             or row.get("hook") or "unknown", 60),
            "views": views,
            "likes": _num(row.get("likes")),
            "comments": _num(row.get("comments")),
            "shares": _num(row.get("shares")),
            "saves": _num(row.get("saves")),
            "retention": _num(row.get("retention")),
            "source": "analytics_rows",
        })
    meta = {
        "rows_with_views": sum(len(v) for v in by_channel.values()),
        "posts_missing_metrics": missing,
    }
    return by_channel, meta


def _median(values: List[float]) -> float:
    vals = sorted(values)
    n = len(vals)
    mid = n // 2
    if n % 2:
        return vals[mid]
    return (vals[mid - 1] + vals[mid]) / 2.0


def _analytics_winner(rows: List[Dict[str, Any]]) -> Tuple[str, str, str]:
    """Views winner sirf asal saboot par (30 Dec jad).

    Pehle ek hi video ke views se format 'winner' ban jata tha,
    'unknown' format bhi jeet sakta tha, aur provisional (n<3)
    daava bhi directive bankar script prompt mein chala jata tha.
    Kasauti: kul n>=3, winner format ke >=2 video, format asal
    naam wala, aur winner median baaki sab ke median se upar.
    Saboot kam ho toh directive nahi, sirf imaandaar basis."""
    if not rows:
        return "", "views/retention data nahi mila — andaze se faisla nahi", ""
    groups: Dict[str, List[float]] = {}
    for r in rows:
        fmt = str(r.get("format") or "unknown").strip() or "unknown"
        if fmt.lower() == "unknown":
            continue
        groups.setdefault(fmt, []).append(r["views"])
    n = len(rows)
    if not groups:
        return "", (f"views data n={n} par format naam nahi mila — "
                    "winner daava nahi"), ""
    best_fmt, best_val, best_n = "", None, 0
    for fmt, vals in groups.items():
        med = _median(vals)
        if best_val is None or med > best_val:
            best_fmt, best_val, best_n = fmt, med, len(vals)
    rest = [v for fmt, vals in groups.items() if fmt != best_fmt
            for v in vals]
    if n < 3 or best_n < 2 or not rest or best_val <= _median(rest):
        return "", (f"provisional views data n={n} "
                    f"('{best_fmt}' x{best_n}, median {best_val:g}) — "
                    "saboot kam, winner daava/directive nahi"), ""
    return (f"views data: '{best_fmt}' aage (median views {best_val:g}, "
            f"n={n}) — usi andaaz par naya topic"), (
                f"views data: '{best_fmt}' median {best_val:g}, n={n}"), best_fmt


def build_learning(state: Optional[Dict[str, Any]] = None,
                   extra_jobs: Optional[Iterable[Dict[str, Any]]] = None,
                   analytics_rows: Optional[List[Dict[str, Any]]] = None,
                   now: Any = None) -> Dict[str, Any]:
    st = state if isinstance(state, dict) else {}
    items = _all_items(st, extra_jobs)
    attempts: List[Dict[str, Any]] = []
    for item in items:
        ch = normalize_channel(item.get("channel"))
        if not ch:
            continue
        attempts.append(_attempt_record(ch, item))
    attempts = attempts[-MAX_ATTEMPTS:]
    feedback = _feedback_records(st, items)
    metric_rows, metric_meta = _post_metrics(st, analytics_rows)

    channels: Dict[str, Dict[str, Any]] = {}
    directives: Dict[str, List[str]] = {}
    for ch in CHANNELS:
        ch_attempts = [a for a in attempts if a["channel"] == ch]
        ch_feedback = [f for f in feedback if f["channel"] == ch]
        recipes: Dict[str, Dict[str, Any]] = {}

        def _rec(key: str, label: str) -> Dict[str, Any]:
            r = recipes.get(key)
            if r is None:
                if len(recipes) >= MAX_RECIPES_PER_CHANNEL:
                    # purani/ghair-zaroori recipe hatao (sabse kam hits)
                    victim = min(
                        recipes,
                        key=lambda k: (recipes[k]["approved"]
                                       + recipes[k]["done"],
                                       -recipes[k]["blocked"]))
                    recipes.pop(victim, None)
                r = {"label": label, "done": 0, "blocked": 0,
                     "waiting": 0, "approved": 0, "rejected": 0,
                     "failures": {}}
                recipes[key] = r
            return r

        for a in ch_attempts:
            r = _rec(a["recipe_key"], a["recipe_label"])
            st_a = a["status"]
            if st_a == "done":
                r["done"] += 1
            elif st_a == "blocked":
                r["blocked"] += 1
                cat = a["failure_category"] or "OTHER_BLOCK"
                r["failures"][cat] = r["failures"].get(cat, 0) + 1
            elif st_a == "waiting":
                r["waiting"] += 1
        # Owner feedback mapped to kind/format recipe (direct lookup or
        # best matching label; feedback on old post may lack key).
        unmatched_feedback: List[Dict[str, Any]] = []
        for f in ch_feedback:
            match_key = ""
            for k, r in recipes.items():
                if (f["format"] and f["format"] == r["label"].split("/")[-1]):
                    match_key = k
                    break
                parts = r["label"].split("/")
                if f["kind"] and f["kind"] == parts[0]:
                    match_key = k
                    break
            if not match_key:
                k2 = f"{ch}:{f['kind']}:{f['format']}"
                dig = hashlib.sha256(k2.lower().encode("utf-8")).hexdigest()[:10]
                match_key = f"{ch}:{f['kind']}:{f['format']}:{dig}"
                label = (f"{f['kind']}/{f['format']}"
                         if f["format"] and f["format"] != f["kind"]
                         else f["kind"])
                _rec(match_key, label[:80])
            if f["decision"] == "approve":
                recipes[match_key]["approved"] += 1
            else:
                recipes[match_key]["rejected"] += 1
                fa = recipes[match_key]["failures"]
                fa["OWNER_REJECT"] = fa.get("OWNER_REJECT", 0) + 1
                unmatched_feedback.append(f)

        # Categories per channel
        cat_counts: Dict[str, int] = {}
        for a in ch_attempts:
            if a["status"] != "blocked":
                continue
            cat = a["failure_category"] or "OTHER_BLOCK"
            cat_counts[cat] = cat_counts.get(cat, 0) + 1

        done_n = sum(1 for a in ch_attempts if a["status"] == "done")
        blocked_n = sum(1 for a in ch_attempts if a["status"] == "blocked")
        waiting_n = sum(1 for a in ch_attempts if a["status"] == "waiting")

        dirs: List[str] = []
        # 1) Owner rejected formats (strongest signal)
        rejected_recipes = sorted(
            [(r["label"], r) for r in recipes.values() if r["rejected"] > 0],
            key=lambda x: (-x[1]["rejected"], x[0]))
        for label, r in rejected_recipes[:2]:
            dirs.append(
                f"'{label}' owner ne reject kiya ({r['rejected']} baar) — "
                "woh format band karo, naya format/angle lo")
        # 2) Repeated creative failure formats (2+)
        failing = sorted(
            [(r["label"], r) for r in recipes.values()
             if r["blocked"] >= 2 and r not in
             [x[1] for x in rejected_recipes]],
            key=lambda x: (-x[1]["blocked"], x[0]))
        for label, r in failing[:2]:
            top_cat = max(r["failures"].items(),
                          key=lambda kv: kv[1])[0] if r["failures"] else "OTHER_BLOCK"
            dirs.append(
                f"'{label}' {r['blocked']} baar fail ({top_cat}) — "
                + _FAIL_ACTIONS.get(top_cat, _FAIL_ACTIONS["OTHER_BLOCK"]))
        # 3) Winning recipe (approved first, then done)
        winners = sorted(
            [(r["label"], r) for r in recipes.values()
             if r["rejected"] == 0
             and (r["approved"] > 0 or r["done"] > 0)],
            key=lambda x: (-x[1]["approved"], -x[1]["done"],
                           x[1]["blocked"], x[0]))
        if winners:
            label, r = winners[0]
            how = (f"owner Final OK x{r['approved']}"
                   if r["approved"] else f"pass x{r['done']}")
            dirs.append(
                f"'{label}' chala ({how}) — usi family ka naya topic/angle, "
                "exact copy nahi")
        # 4) Top failure category action
        if cat_counts:
            top_cat = sorted(
                cat_counts.items(),
                key=lambda kv: (-kv[1], _ACTION_CATEGORY_ORDER.index(kv[0])
                                if kv[0] in _ACTION_CATEGORY_ORDER else 99)
            )[0][0]
            action = _FAIL_ACTIONS.get(top_cat, _FAIL_ACTIONS["OTHER_BLOCK"])
            if not any(action in _d for _d in dirs):
                dirs.append(f"pichhli galti '{top_cat}' "
                            f"({cat_counts[top_cat]}x) — " + action)
        # 5) Analytics (real numeric only)
        aw, abasis, a_fmt = _analytics_winner(metric_rows.get(ch, []))
        if aw:
            dirs.append(aw)
        # dedupe + cap
        clean_dirs: List[str] = []
        for d in dirs:
            d = _qclean(d, 220)
            if d and d not in clean_dirs:
                clean_dirs.append(d)
            if len(clean_dirs) >= MAX_DIRECTIVES:
                break
        directives[ch] = clean_dirs

        # Decision (Channel Intelligence)
        basis_bits = [f"attempts={len(ch_attempts)} (done={done_n}, "
                      f"blocked={blocked_n}, waiting={waiting_n})"]
        if ch_feedback:
            ap = sum(1 for f in ch_feedback if f["decision"] == "approve")
            rj = sum(1 for f in ch_feedback if f["decision"] == "reject")
            basis_bits.append(f"owner approve={ap}, reject={rj}")
        basis_bits.append(abasis)
        if not ch_attempts and not ch_feedback:
            decision = ("Data nahi mila — abhi andaza nahi; naya experiment "
                        "chalao aur result record hone do.")
            next_action = "naya experiment"
            win_label = ""
            avoid_labels: List[str] = []
        else:
            win_label = winners[0][0] if winners else (
                f"views:{a_fmt}" if a_fmt else "")
            avoid_labels = [label for label, _ in rejected_recipes]
            avoid_labels += [label for label, _ in failing
                             if label not in avoid_labels]
            if win_label and avoid_labels:
                decision = (f"Agli video '{win_label}' family par, "
                            f"'{avoid_labels[0]}' se door — kyun: "
                            + "; ".join(basis_bits))
                next_action = f"{win_label} family, naya topic"
            elif win_label:
                decision = (f"Agli video '{win_label}' family par naya "
                            "topic — kyun: " + "; ".join(basis_bits))
                next_action = f"{win_label} family, naya topic"
            elif avoid_labels:
                decision = (f"'{avoid_labels[0]}' band; naya format/angle "
                            "chuno — kyun: " + "; ".join(basis_bits))
                next_action = "naya format/angle"
            else:
                top_txt = (f" sabse zyada '{max(cat_counts, key=cat_counts.get)}'"
                           if cat_counts else "")
                decision = ("Abhi koi winner prove nahi hua" + top_txt
                            + " — kyun: " + "; ".join(basis_bits))
                next_action = "naya format/angle, winner copy nahi"
        channels[ch] = {
            "name": CHANNEL_LABEL[ch],
            "attempts": len(ch_attempts),
            "done": done_n,
            "blocked": blocked_n,
            "waiting": waiting_n,
            "failures": dict(sorted(cat_counts.items())),
            "winning_format": win_label,
            "avoid_formats": avoid_labels[:4],
            "approved": sum(1 for f in ch_feedback
                            if f["decision"] == "approve"),
            "rejected": sum(1 for f in ch_feedback
                            if f["decision"] == "reject"),
            "analytics_basis": abasis,
            "decision": _qclean(decision, 320),
            "next_action": _qclean(next_action, 160),
            "directives": clean_dirs,
            "basis": _qclean("; ".join(basis_bits), 240),
        }

    return {
        "version": 1,
        "updated_at": _now_iso(now),
        "channels": channels,
        "directives": directives,
        "attempts": attempts,
        "owner_feedback": feedback,
        "analytics": {
            "rows_with_views": metric_meta["rows_with_views"],
            "posts_missing_metrics": metric_meta["posts_missing_metrics"],
            "note": ("views/retention data mila" if metric_meta["rows_with_views"]
                     else "views/retention data nahi mila — andaze se number nahi"),
        },
        "publishing_permission": False,
        "note": ("learning record se banta hai; missing metric null hai, "
                 "nakli number kabhi nahi"),
    }


def update_state(state: Dict[str, Any],
                 extra_jobs: Optional[Iterable[Dict[str, Any]]] = None,
                 analytics_rows: Optional[List[Dict[str, Any]]] = None,
                 now: Any = None) -> Dict[str, Any]:
    """State mein qualityLearning + qualityDirectives persist karo."""
    ledger = build_learning(state, extra_jobs=extra_jobs,
                            analytics_rows=analytics_rows, now=now)
    if isinstance(state, dict):
        state["qualityLearning"] = ledger
        state["qualityDirectives"] = {
            ch: list(ledger["directives"].get(ch) or [])
            for ch in CHANNELS}
    return ledger


def directives_for(state: Optional[Dict[str, Any]],
                   channel: Optional[str],
                   limit: int = MAX_DIRECTIVES) -> List[str]:
    """Agle script prompt ke liye channel directives (bounded, clean)."""
    ch = normalize_channel(channel) or str(channel or "").strip().lower()
    if ch not in CHANNELS:
        return []
    learned = state.get("qualityLearning") if isinstance(state, dict) else None
    raw: Any = None
    if isinstance(learned, dict):
        d = learned.get("directives")
        if isinstance(d, dict):
            raw = d.get(ch)
    if not isinstance(raw, list) and isinstance(state, dict):
        qd = state.get("qualityDirectives")
        if isinstance(qd, dict):
            raw = qd.get(ch)
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for item in raw:
        text = _qclean(item, 220)
        if text and text not in out:
            out.append(text)
        if len(out) >= max(1, int(limit)):
            break
    return out


def summary_view(ledger: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Pack/summary ke liye halka view (poora attempts log nahi)."""
    if not isinstance(ledger, dict):
        return {"present": False}
    channels = {}
    for ch in CHANNELS:
        info = ledger.get("channels", {}).get(ch)
        if not isinstance(info, dict):
            continue
        channels[ch] = {
            "decision": info.get("decision"),
            "next_action": info.get("next_action"),
            "winning_format": info.get("winning_format"),
            "avoid_formats": list(info.get("avoid_formats") or []),
            "basis": info.get("basis"),
            "analytics_basis": info.get("analytics_basis"),
            "directives": list(info.get("directives") or []),
            "attempts": info.get("attempts"),
            "done": info.get("done"),
            "blocked": info.get("blocked"),
            "waiting": info.get("waiting"),
            "approved": info.get("approved"),
            "rejected": info.get("rejected"),
        }
    return {
        "present": True,
        "version": ledger.get("version"),
        "updated_at": ledger.get("updated_at"),
        "channels": channels,
        "directives": dict(ledger.get("directives") or {}),
        "owner_feedback_count": len(ledger.get("owner_feedback") or []),
        "attempts_count": len(ledger.get("attempts") or []),
        "analytics": dict(ledger.get("analytics") or {}),
        "publishing_permission": False,
    }

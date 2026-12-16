"""Phase D-F (16 Dec 2026): channel production, performance learning,
10 sample/channel proof.

Phase D — channel production: teeno channel ke liye asal engines se
production plan (Snap=snap_engine, FrameWala=framewala_variety +
effect 50-cooldown ledger, RamTech=weekly topics + privacy gate).
Plan IDEA star par hai: asal media/READY/posting ka daava kabhi nahi,
publishing_permission hamesha False, rights NOT_VERIFIED.

Phase E — performance learning: analytics_learning + best_time ke
asal nateeje se per-channel seekh. Kam data par daava nahi
(confidence low / claim_allowed False), missing metric null hi
rahega (0 kabhi nahi), experiment IDEA_ONLY, owner approval zaroori.

Phase F — 10 sample/channel proof: har channel ke 10 alag sample
plan banakar jaanch (unique combo, allowed format, explicit
destination, posting band). Ye SAMPLE PLAN saboot hai, asal rendered
MP4/photo saboot NAHI — media_proof hamesha NOT_VERIFIED likha hai.

Network nahi, secret nahi, posting taale chhue nahi.
"""
import copy
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import analytics_learning
import best_time
import channel_formats
import channel_manifest
import framewala_variety
import ramtech_p0
import snap_engine
import weekly_queue

CHANNELS = ("snap", "editing", "ramtech")
SAMPLES_PER_CHANNEL = 10
_MAX_SAMPLES = 60

# Phase D: weekly production aakar manifest/weekly_queue se hi —
# yahan dusra sach nahi banega.
_SNAP_KINDS = ("shayari", "comedy", "comedy", "shayari", "comedy",
               "comedy", "shayari", "comedy", "song", "comedy")
_RAMTECH_FORMATS = ("screen_record", "ui_demo", "dashboard",
                    "motion_graphics", "live_demo", "broll_real")


def _combo(channel, *parts):
    raw = "|".join([channel] + [str(p) for p in parts])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _base_item(channel, slot, kind, fmt, topic, combo_key, seed):
    # Format asal gate se — banned/ajnabee format plan mein ghusega hi nahi.
    channel_formats.check_format(channel, fmt)
    return {
        "id": f"phase-df-{channel}-{slot}-{combo_key}",
        "channel": channel,
        "kind": kind,
        "format": fmt,
        "topic": topic,
        "combo_key": combo_key,
        "seed": seed,
        "status": "IDEA",
        "generation_status": "hold",
        "rights": "NOT_VERIFIED",
        "destinations": ["youtube", "instagram"],
        "publishing_permission": False,
        "media_proof": "NOT_VERIFIED",
        "production_steps": [
            "asal script/topic owner jaanch",
            "asal media banao (channel format niyam)",
            "quality + novelty + rights gate",
            "Approval mein asal MP4/photo chale tabhi READY",
        ],
    }


def _snap_items(count, seed_prefix, history=None):
    hist = list(history or [])
    items = []
    for i in range(count):
        kind = _SNAP_KINDS[i % len(_SNAP_KINDS)]
        plan = snap_engine.pick_plan(
            hist, seed=f"{seed_prefix}-snap-{i}", kind=kind,
            topic=f"{seed_prefix}-snap-topic-{i}")
        hist.append(plan)
        item = _base_item("snap", i, kind, plan["visual_mode"],
                          plan.get("topic") or f"snap {kind} {i}",
                          plan["combo_key"], f"{seed_prefix}-snap-{i}")
        item["plan"] = {k: plan.get(k) for k in
                        ("visual_mode", "script_sig", "visual_sig",
                         "audio_sig", "cooldown_ok")}
        items.append(item)
    return items


def _editing_items(count, seed_prefix, history=None, effect_ledger=None):
    hist = list(history or [])
    items = []
    for i in range(count):
        pick = framewala_variety.pick_next(
            hist, seed=f"{seed_prefix}-editing-{i}",
            effect_ledger=effect_ledger)
        hist.append(pick)
        item = _base_item("editing", i, "reels", pick["style"],
                          pick.get("topic") or pick["style"],
                          pick["combo_key"], f"{seed_prefix}-editing-{i}")
        item["plan"] = {k: pick.get(k) for k in
                        ("style", "effect", "transition", "thumbnail",
                         "song_mood", "hook", "pacing", "unique",
                         "effect_cooldown_ok")}
        items.append(item)
    return items


def _ramtech_items(count, seed_prefix):
    items = []
    topics = ramtech_p0.WEEKLY_TOPICS
    for i in range(count):
        slug, topic, cta = topics[i % len(topics)]
        fmt = _RAMTECH_FORMATS[i % len(_RAMTECH_FORMATS)]
        # Dusra chakkar wahi topic ho toh angle alag — combo repeat nahi.
        cycle = i // len(topics)
        angle = topic if cycle == 0 else f"{topic} — hissa {cycle + 1}"
        combo = _combo("ramtech", slug, fmt, cycle)
        item = _base_item("ramtech", i, "reels", fmt, angle, combo,
                          f"{seed_prefix}-ramtech-{i}")
        item["cta"] = cta
        item["concept_only"] = True
        item["visual_source"] = "mockup_concept"
        # Privacy gate asal code se; asal screenshot bina HOLD hi rahega.
        gate = ramtech_p0.gate({"channel": "ramtech", "topic": angle,
                                "cta": cta})
        item["privacy_gate"] = {"ok": gate.get("ok") is True,
                                "status": gate.get("status", "hold"),
                                "wajah": gate.get("wajah", "")}
        items.append(item)
    return items


def channel_production_plan(state=None, seed_prefix="phase-d",
                            counts=None):
    """Phase D: teeno channel ka production plan (IDEA, post nahi).

    counts na mile toh weekly_queue ke asal weekly target:
    snap 7 short (3 shayari+4 comedy, har din ek)+1 song long, editing 6, ramtech 6 (Sunday rest).
    State se snap history + effect ledger padha jata hai (badla nahi
    jata); kharab state par bhi plan banta hai, history khaali maankar.
    """
    if not isinstance(seed_prefix, str) or not seed_prefix.strip():
        raise ValueError("seed_prefix khaali nahi chalega")
    if counts is None:
        counts = {ch: sum(kinds.values()) for ch, kinds in
                  weekly_queue.WEEKLY_TARGETS.items()}
    if not isinstance(counts, dict):
        raise ValueError("counts dict chahiye")
    clean = {}
    for ch in CHANNELS:
        n = counts.get(ch, 0)
        if isinstance(n, bool) or not isinstance(n, int) \
                or n < 0 or n > _MAX_SAMPLES:
            raise ValueError(f"count galat {ch}: {n!r}")
        clean[ch] = n
    state = state if isinstance(state, dict) else {}
    snap_hist = state.get("snapHistory")
    snap_hist = snap_hist if isinstance(snap_hist, list) else []
    ledger = state.get("effectCooldownLedger")
    ledger = ledger if isinstance(ledger, list) else []
    items = []
    items += _snap_items(clean["snap"], seed_prefix, snap_hist)
    items += _editing_items(clean["editing"], seed_prefix,
                            effect_ledger=ledger)
    items += _ramtech_items(clean["ramtech"], seed_prefix)
    return {
        "phase": "D",
        "items": items,
        "counts": clean,
        "total": len(items),
        "publishing_permission": False,
        "posting": dict(channel_manifest.MANIFEST["posting"]),
        "note": "IDEA plan hai; asal media/READY/posting saboot nahi",
    }


def apply_production_plan(state, seed_prefix="phase-d", counts=None):
    """Plan state['posts'] mein jodo, idempotent (duplicate id nahi).
    Kitne naye jude, wahi ginti wapas."""
    if not isinstance(state, dict):
        raise ValueError("state dict chahiye")
    if "posts" in state and not isinstance(state["posts"], list):
        raise ValueError("posts list chahiye")
    plan = channel_production_plan(state, seed_prefix, counts)
    have = {p.get("id") for p in state.get("posts") or []
            if isinstance(p, dict)}
    added = 0
    for item in plan["items"]:
        if item["id"] in have:
            continue
        state.setdefault("posts", []).append(copy.deepcopy(item))
        have.add(item["id"])
        added += 1
    return added


# --- Phase E: performance learning -----------------------------------

def performance_learning(posts=None, snapshots=None, collect_output=None):
    """Asal analytics se seekh; kam data = daava nahi, IDEA_ONLY."""
    posts = [p for p in posts or [] if isinstance(p, dict)]
    report = analytics_learning.dashboard_report(
        posts, snapshots=snapshots, collect_output=collect_output)
    channels = {}
    for ch in CHANNELS:
        group = report["channels"].get(ch) or {}
        thresholds = report["thresholds"].get(ch) or {}
        views_thr = (thresholds.get("metrics") or {}).get("views") or {}
        channels[ch] = {
            "posts": group.get("posts", 0),
            "confidence": group.get("confidence", "low"),
            "claim_allowed": group.get("claim_allowed") is True,
            "views_threshold": views_thr.get("threshold"),
            "views_winner_threshold": views_thr.get("winner_threshold"),
            "views_flop_threshold": views_thr.get("flop_threshold"),
            "threshold_claim_allowed":
                views_thr.get("claim_allowed") is True,
            "best_time": best_time.recommend_best_time(ch, posts),
        }
    return {
        "phase": "E",
        "channels": channels,
        "weaknesses": report["weaknesses"],
        "experiments": report["experiments"],
        "competitor_inputs": report["competitor_inputs"],
        "stale_snapshots": report["stale_snapshots"],
        "snapshots": report["snapshots"],
        "publishing_permission": False,
        "note": "missing metric null hai, nakli zero nahi; "
                "experiment IDEA_ONLY, owner approval zaroori",
    }


def apply_performance_learning(state, posts=None, snapshots=None,
                               collect_output=None):
    """Seekh state['performanceLearning'] mein rakho (cap 20 entry).
    Posts na mile toh state ke posts hi asal data hain."""
    if not isinstance(state, dict):
        raise ValueError("state dict chahiye")
    if posts is None:
        posts = state.get("posts") or []
    learning = performance_learning(posts, snapshots, collect_output)
    hist = state.get("performanceLearning")
    if hist is None:
        hist = []
        state["performanceLearning"] = hist
    elif not isinstance(hist, list):
        raise ValueError("performanceLearning list chahiye")
    hist.append(learning)
    del hist[:-20]
    return learning


# --- Phase F: 10 sample/channel proof --------------------------------

def sample_proof(seed_prefix="phase-f",
                 per_channel=SAMPLES_PER_CHANNEL, state=None):
    """Har channel ke per_channel sample plan + jaanch nateeja.

    Saboot ka star saaf hai: sample PLAN saboot (unique/format/
    destination/posting-band), asal rendered media saboot NAHI.
    """
    if isinstance(per_channel, bool) or not isinstance(per_channel, int) \
            or per_channel < 1 or per_channel > _MAX_SAMPLES:
        raise ValueError(f"per_channel galat: {per_channel!r}")
    plan = channel_production_plan(
        state, seed_prefix, counts={ch: per_channel for ch in CHANNELS})
    verdict = verify_sample_proof(plan["items"], per_channel)
    return {
        "phase": "F",
        "per_channel": per_channel,
        "items": plan["items"],
        "verdict": verdict,
        "media_proof": "NOT_VERIFIED",
        "publishing_permission": False,
        "note": "sample plan saboot hai; asal MP4/photo render, "
                "Approval playback aur live post saboot nahi",
    }


def verify_sample_proof(items, per_channel=SAMPLES_PER_CHANNEL):
    """Sample suchi ki fail-closed jaanch. Ek bhi kami = PASS nahi."""
    problems = []
    if not isinstance(items, list):
        return {"ok": False, "verdict": "FAIL",
                "problems": ["items list nahi"], "counts": {}}
    counts = {ch: 0 for ch in CHANNELS}
    ids, combos = set(), set()
    for item in items:
        if not isinstance(item, dict):
            problems.append("item dict nahi")
            continue
        ch = item.get("channel")
        if ch not in CHANNELS:
            problems.append(f"channel ajnabee: {ch!r}")
            continue
        counts[ch] += 1
        if item.get("id") in ids:
            problems.append(f"duplicate id: {item.get('id')}")
        ids.add(item.get("id"))
        combo = (ch, item.get("combo_key"))
        if not item.get("combo_key") or combo in combos:
            problems.append(f"combo repeat/khaali: {combo}")
        combos.add(combo)
        try:
            channel_formats.check_format(ch, item.get("format"))
        except Exception:
            problems.append(f"format band/ajnabee: {ch} {item.get('format')!r}")
        if item.get("destinations") != ["youtube", "instagram"]:
            problems.append(f"destination saaf nahi: {item.get('id')}")
        if item.get("publishing_permission") is not False:
            problems.append(f"publishing band nahi: {item.get('id')}")
        if item.get("status") != "IDEA":
            problems.append(f"sample READY daava: {item.get('id')}")
    for ch in CHANNELS:
        if counts[ch] < per_channel:
            problems.append(f"{ch} sample kam: {counts[ch]}<{per_channel}")
    ok = not problems
    return {"ok": ok,
            "verdict": "SAMPLE_PLAN_PROOF_PASS" if ok else "FAIL",
            "problems": problems, "counts": counts,
            "total": len(items), "media_proof": "NOT_VERIFIED",
            "publishing_permission": False}

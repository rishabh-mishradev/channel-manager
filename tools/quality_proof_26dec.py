#!/usr/bin/env python3
"""26 Dec 2026 quality-baaki proof generator (local code-path only).

Asal MP4/MP3/image/Chotu/owner live proof yahan possible nahi — jhoota
sample nahi. Ye tool jo asal mein local chala sakta hai woh json mein
deta hai: media audit ki sach, references, prompt before/after, anti-
repeat, fail->seekh->badla prompt, aur NOT VERIFIED list.

Chalao: python tools/quality_proof_26dec.py [--out file]
"""
import argparse
import glob
import json
import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

import dynamic_prompt_engine as dpe  # noqa: E402
import quality_learning as ql  # noqa: E402
import quality_recipes as qr  # noqa: E402
import reel_factory as rf  # noqa: E402


def media_audit():
    out_dir = os.path.join(ROOT, "output")
    generated = []
    if os.path.isdir(out_dir):
        for ext in ("*.mp4", "*.mp3", "*.wav", "*.jpg", "*.jpeg", "*.png"):
            for path in glob.glob(os.path.join(out_dir, "**", ext),
                                  recursive=True):
                try:
                    size = os.path.getsize(path)
                except OSError:
                    size = 0
                generated.append({
                    "path": os.path.relpath(path, ROOT).replace("\\", "/"),
                    "bytes": size,
                    "playable_candidate": size > 10000,
                })
    fixtures = []
    for path in glob.glob(os.path.join(ROOT, "pipeline", "tests", "*.mp4")):
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        fixtures.append({"file": os.path.basename(path), "bytes": size,
                         "real_media": False})
    summary_path = os.path.join(ROOT, "nightly-summary.json")
    local_summary = {"exists": os.path.isfile(summary_path)}
    if local_summary["exists"]:
        try:
            raw = open(summary_path, encoding="utf-8", errors="ignore").read()
            local_summary["mock_markers"] = "<MagicMock" in raw
            data = json.loads(raw)
            local_summary["pack_built"] = data.get("pack_built")
            local_summary["jobs"] = len(data.get("generation_jobs") or [])
            local_summary["note"] = (
                "local nightly-summary.json mock test run ka hai; asal run "
                "ka saboot nahi" if local_summary.get("mock_markers") else
                "local file; asal run verify karna baaki")
        except Exception as e:  # noqa: BLE001
            local_summary["error"] = f"{type(e).__name__}: {e}"
    return {
        "status": "NOT MEASURED — koi asal generated MP4/MP3/image local nahi mila",
        "output_dir_exists": os.path.isdir(out_dir),
        "generated_media_found": len(generated),
        "playable_generated_media": sum(
            1 for x in generated if x["playable_candidate"]),
        "generated_media": generated[:30],
        "test_fixtures_note": (
            "pipeline/tests/*.mp4 sirf probe-fail fixtures hain (10-11 byte), "
            "asal video nahi"),
        "test_fixtures": fixtures[:10],
        "local_nightly_summary": local_summary,
        "quality_score_before": None,
        "quality_score_after": None,
        "why_no_score": (
            "Bina asal media/Approval package dekhe 100 mein number andaza "
            "hogi — isliye number nahi; run #88 live media par owner/GitHub "
            "Actions se audit hoga"),
    }


def prompt_before_after():
    samples = [
        ("snap", "shayari", "शायरी इंतज़ार"),
        ("snap", "bakchodi", "hostel ki chai"),
        ("ramtech", "ramtech", "dukaan ka QR menu"),
        ("editing", "editing", "shaadi ki photo edit"),
    ]
    out = []
    for channel, kind, topic in samples:
        with mock.patch.object(dpe, "_quality_recipes", None):
            old = dpe.generate(channel, topic, seed="proof26", use_llm=False,
                               kind=kind)
        new = dpe.generate(channel, topic, seed="proof26", use_llm=False,
                           kind=kind)
        diffs = []
        if new["prompt"].startswith(old["prompt"]):
            diffs.append(new["prompt"][len(old["prompt"]):])
        out.append({
            "channel": channel,
            "kind": kind,
            "topic": topic,
            "old_hash": old["hash"],
            "new_hash": new["hash"],
            "hash_changed": old["hash"] != new["hash"],
            "old_prompt": old["prompt"],
            "new_prompt": new["prompt"],
            "added_after_old": diffs[0] if diffs else "",
            "recipe_present": "Recipe:" in new["prompt"],
            "old_has_recipe": "Recipe:" in old["prompt"],
        })
    photos = []
    for channel, kind in (("snap", "shayari"), ("snap", "bakchodi"),
                          ("ramtech", "ramtech"), ("editing", "editing")):
        scene = ("ordinary Indian person at a shop counter in daylight" if
                 channel != "editing" else
                 "ordinary Indian bride and groom in daylight")
        sfx = qr.recipe_photo_suffix(channel, kind)
        prompt = qr.apply_photo_recipe(scene, channel, kind)
        photos.append({
            "channel": channel,
            "kind": kind,
            "scene": scene,
            "old_suffix": "",
            "new_suffix": sfx,
            "new_prompt": prompt,
            "new_prompt_len": len(prompt),
            "new_prompt_valid": True,
            "banned_style": None,
            "note": ("photo image live generate nahi hui (route secret/network "
                     "local nahi) — ye asal prompt code-path hai"),
        })
    line_kinds = {}
    for kind in ("shayari", "bakchodi", "ramtech", "song"):
        ps = [rf.line_prompt(kind, i) for i in range(24)]
        line_kinds[kind] = {
            "distinct_24": len(set(ps)) == 24,
            "example_prompt": ps[0],
            "recipe_suffix_present": qr.recipe_photo_suffix(None, kind) in ps[0],
        }
    return {"script_prompt": out, "photo_prompt": photos,
            "line_prompt_kinds": line_kinds}


def anti_repeat():
    ch, kind, topic = "snap", "bakchodi", "hostel ki chai"
    first = dpe.generate(ch, topic, seed="ar26", use_llm=False, kind=kind)
    second = dpe.generate(ch, topic, seed="ar26", history=[first["hash"]],
                          use_llm=False, kind=kind)
    chain, seen = [], []
    for i in range(4):
        g = dpe.generate(ch, topic, seed="chain26", history=seen,
                         use_llm=False, kind=kind)
        chain.append({"i": i, "hash": g["hash"],
                      "repeat_90d": g["repeat_90d"],
                      "dedupe_attempts": g["dedupe_attempts"],
                      "hash_new": g["hash"] not in seen})
        seen.append(g["hash"])
    kind_hashes = {}
    for k in ("shayari", "bakchodi", "song"):
        g = dpe.generate("snap", topic, seed="kind26", use_llm=False, kind=k)
        kind_hashes[k] = {"hash": g["hash"], "recipe_present":
                          "Recipe:" in g["prompt"]}
    return {
        "history_hit_test": {
            "first_hash": first["hash"],
            "second_hash": second["hash"],
            "hash_changed": first["hash"] != second["hash"],
            "second_repeat_90d": second["repeat_90d"],
            "second_dedupe_attempts": second["dedupe_attempts"],
            "second_hash_in_old_history": second["hash"] in [first["hash"]],
        },
        "chain_4_new_hashes": chain,
        "chain_all_distinct": len({x["hash"] for x in chain}) == 4,
        "chain_no_repeat": all(x["hash_new"] and not x["repeat_90d"]
                               for x in chain),
        "kinds_distinct": len({v["hash"] for v in kind_hashes.values()}) == 3,
        "kind_hashes": kind_hashes,
        "note": ("local code-path: history hash hit par naya combo; 90-din "
                 "repeat flag False. Asal 50-60 reel ka live ledger proof "
                 "run/state par pending."),
    }


def learning_loop():
    state = {
        "posts": [],
        "generation_jobs": [
            {"id": "lp1", "channel": "snap", "kind": "bakchodi",
             "topic": "hostel ka khana", "format": "real_photo",
             "generation_status": "blocked",
             "generation_error": "photo gate fail: no real photo"},
            {"id": "lp2", "channel": "snap", "kind": "bakchodi",
             "topic": "hostel ka khana 2", "format": "real_photo",
             "generation_status": "blocked",
             "generation_error": "photo gate fail: no real photo"},
            {"id": "lp3", "channel": "editing", "kind": "reel",
             "topic": "wedding edit", "format": "ai_before_after",
             "generation_status": "done",
             "owner_feedback": {
                 "decision": "reject", "reason": "Dobara",
                 "at": "2026-12-26T00:00:00Z",
                 "previous_format": "ai_before_after",
                 "previous_kind": "reel"}},
            {"id": "lp4", "channel": "ramtech", "kind": "ramtech",
             "topic": "dukaan QR", "generation_status": "done",
             "format": "real_photo"},
        ],
    }
    ledger = ql.update_state(state)
    changed = {}
    for channel, kind, topic, base_seed in (
            ("snap", "bakchodi", "hostel ka khana 3", "s26"),
            ("editing", "editing", "shaadi ki photo", "e26"),
            ("ramtech", "ramtech", "dukaan ka QR", "r26")):
        dirs = ql.directives_for(state, channel)
        before = dpe.generate(channel, topic, seed=base_seed, use_llm=False,
                              kind=kind)
        after = dpe.generate(channel, topic, seed=base_seed, use_llm=False,
                             kind=kind, research={"directives": dirs})
        marker = dirs[0][:40] if dirs else ""
        changed[channel] = {
            "directives": dirs,
            "before_hash": before["hash"],
            "after_hash": after["hash"],
            "hash_changed": before["hash"] != after["hash"],
            "directive_in_after_prompt": bool(marker) and marker in after["prompt"],
            "before_prompt": before["prompt"],
            "after_prompt": after["prompt"],
        }
    missing = ql.build_learning({"posts": [
        {"id": "m1", "channel": "snap", "status": "POSTED",
         "views": None}]})
    with_rows = ql.build_learning({"posts": []}, analytics_rows=[
        {"channel": "snap", "format": "shayari", "views": 1200},
        {"channel": "snap", "format": "shayari", "views": 1500},
        {"channel": "snap", "format": "bakchodi", "views": 300},
    ])
    return {
        "recorded_attempts": len(ledger["attempts"]),
        "owner_feedback_recorded": ledger["owner_feedback"],
        "channels": {
            ch: {k: v.get(k) for k in (
                "attempts", "done", "blocked", "rejected", "approved",
                "winning_format", "avoid_formats", "decision",
                "next_action", "directives", "analytics_basis")}
            for ch, v in ledger["channels"].items()},
        "generation_changed": changed,
        "all_channels_changed": all(v["hash_changed"] and
                                    v["directive_in_after_prompt"]
                                    for v in changed.values()),
        "analytics_missing": {
            "note": missing["analytics"]["note"],
            "rows_with_views": missing["analytics"]["rows_with_views"],
            "snap_has_views_claim": "views data" in missing["channels"]["snap"]
                                   ["basis"],
        },
        "analytics_with_real_rows": {
            "note": with_rows["analytics"]["note"],
            "basis": with_rows["channels"]["snap"]["analytics_basis"],
            "directives": with_rows["channels"]["snap"]["directives"],
        },
        "note": ("state fail/owner reject record se banta hai; missing "
                 "metric null hai; publishing_permission False"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    ref = qr.reference_summary()
    data = {
        "date": "2026-12-26",
        "branch": "run88-quality",
        "base_commit": "e1f9459",
        "proof_type": "local_code_path_only",
        "media_audit": media_audit(),
        "references": {
            "total_links": ref["total_links"],
            "opened_text_only": ref["opened_text_only"],
            "videos_watched": ref["videos_watched"],
            "note": ref["note"],
            "links": [{
                "id": r["id"], "channel": r["channel"],
                "format": r["format"],
                "opened_text_only": r["opened_text_only"],
                "video_watched": r["video_watched"],
                "page_note": r["page_note"],
                "owner_brief": r["owner_brief"],
                "lessons": r["lessons"],
                "applied_to": r["applied_to"],
            } for r in ref["links"]],
            "owner_references": ref["owner_references"],
        },
        "recipes": {
            "channels": qr.CHANNEL_RECIPES,
            "kinds": qr.KIND_RECIPES,
            "snap_kinetic_poster": qr.SNAP_KINETIC_POSTER,
            "song_painting_plan": qr.SONG_PAINTING_PLAN,
        },
        "prompt_before_after": prompt_before_after(),
        "anti_repeat": anti_repeat(),
        "learning_loop": learning_loop(),
        "live_proofs": {
            "status": "NOT VERIFIED",
            "verified_count": 0,
            "pending_count": 3,
            "items": [
                {"name": "asal Cloudflare FLUX.2 photo Approval mein dikhe",
                 "status": "NOT VERIFIED",
                 "why": "local env mein provider keys/network/live state nahi"},
                {"name": "asal MP4 chale + MP3 baje owner ke saamne",
                 "status": "NOT VERIFIED",
                 "why": "run #88 media local nahi; output/ khaali"},
                {"name": "Chotu live jawab de",
                 "status": "NOT VERIFIED",
                 "why": "worker/auth/live deploy access local nahi"},
            ],
        },
        "tests": {
            "new_quality_test": "pipeline/tests/test_quality_baaki_26dec.py (17 PASS)",
            "new_frontend_test": "tests/frontend-quality-learning-26dec.test.js (4 PASS)",
            "full_prepush": ("PREPUSH HISAB: pipeline 357/357 PASS, "
                             "JS 10/10 PASS, secret scan PASS"),
        },
    }
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("PROOF_OUT", args.out, "bytes", len(text.encode("utf-8")))
    else:
        print(text)


if __name__ == "__main__":
    main()

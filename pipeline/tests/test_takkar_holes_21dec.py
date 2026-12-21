"""Takkar ke bache hole (21 Dec 2026): shared old-week predicate,
RamTech ledger stale-skip, constant-field saafai, waiting
tentative, corrupt quarantine.

Chalao: python3 pipeline/tests/test_takkar_holes_21dec.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_integration as ni  # noqa: E402
import novelty_registry as nr  # noqa: E402
import weekly_queue as wq  # noqa: E402

fails = []
checks = 0


def chk(name, cond):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# ---- 1. shared old-week predicate ----
chk("1a purana hafta old",
    wq.week_relation({"week_key": "2026-W51"}, "2026-W52") == "old")
chk("1b aane wala hafta future, old nahi",
    wq.week_relation({"week_key": "2027-W01"}, "2026-W52") == "future"
    and not wq.is_old_week_item({"week_key": "2027-W01"}, "2026-W52"))
chk("1c malformed week_key old nahi, id ka hafta chalega",
    wq.week_relation({"week_key": "garbage",
                      "id": "ramtech-reels-2026-W51-0"},
                     "2026-W52") == "old"
    and wq.week_relation({"week_key": "2026-W99"},
                         "2026-W52") == "unknown")
chk("1d W53 sirf asal saal mein",
    wq.parse_week_key("2026-W53") is not None
    and wq.parse_week_key("2025-W53") is None)
chk("1e week_key jeet-ta hai (requeue par badalta hai)",
    wq.week_relation({"week_key": "2026-W52",
                      "id": "ramtech-reels-2026-W51-0"},
                     "2026-W52") == "current")


def _entry(job_id, channel="ramtech", script="cafe website online order",
           hook="cafe wala dhyan do", topic="cafe website"):
    cand = nr.candidate(script=script, hook=hook, topic=topic,
                        kind="reels")
    return {"channel": channel, "job_id": job_id, "post_id": job_id,
            "kind": "reels", "seq": 1,
            **{k: v for k, v in cand.items()
               if k.endswith("_sig")}}


def _gate(state, job_id="ramtech-naya-2"):
    return nr.gate(state, "ramtech",
                   script="cafe website online order",
                   hook="cafe wala dhyan do", topic="cafe website",
                   kind="reels", self_job_id=job_id)


# ---- 2. RamTech ledger stale-skip ----
_old = {"id": "ramtech-purana-1", "post_id": "ramtech-purana-1",
        "channel": "ramtech", "kind": "reels",
        "generation_kind": "reel", "status": "MAKING",
        "generation_status": "done", "media_url": "https://x/r.mp4",
        "package_ready": True, "approval_pending": False}
_state = {"generation_jobs": [dict(_old)], "posts": [dict(_old)],
          "noveltyLedger": [_entry("ramtech-purana-1")],
          "noveltyEvents": []}
chk("2a approval_pending=False RamTech purana entry naya job nahi rokta",
    _gate(_state).get("ok") is True)
_old_pending = dict(_old, approval_pending={"status": "pending"})
_state2 = {"generation_jobs": [dict(_old_pending)],
           "posts": [dict(_old_pending)],
           "noveltyLedger": [_entry("ramtech-purana-1")],
           "noveltyEvents": []}
chk("2b approval pending RamTech ab bhi rokta hai",
    _gate(_state2).get("ok") is False)
_old_pub = dict(_old, published_url="https://youtube/x")
_state3 = {"generation_jobs": [dict(_old_pub)],
           "posts": [dict(_old_pub)],
           "noveltyLedger": [_entry("ramtech-purana-1")],
           "noveltyEvents": []}
chk("2c published RamTech approval_pending=False par bhi rokta hai",
    _gate(_state3).get("ok") is False)
_old_missing = {k: v for k, v in _old.items()
                if k != "approval_pending"}
_state4 = {"generation_jobs": [dict(_old_missing)],
           "posts": [dict(_old_missing)],
           "noveltyLedger": [_entry("ramtech-purana-1")],
           "noveltyEvents": []}
chk("2d approval marker missing ho toh rok barkarar",
    _gate(_state4).get("ok") is False)

# ---- 3. constant-field saafai ----
_f = ni._candidate_fields(
    {"script": "asal script yahan hai", "visual_source": "concept_demo",
     "voice": "hm_omega", "musicSource": "Pixabay / library",
     "title": "Cafe title", "topic": "cafe"}, "ramtech")
chk("3a constant visual/audio candidate se bahar",
    _f["visual"] == "" and _f["audio"] == ""
    and _f["script"] == "asal script yahan hai")
_f2 = ni._candidate_fields(
    {"script": "asal script", "visual_prompt": "cafe counter asal photo",
     "audio_prompt": "halki bansuri dhun", "visual_source": "concept_demo",
     "voice": "hm_omega", "title": "T", "topic": "cafe"}, "ramtech")
chk("3b asal prompt kabhi nahi katega",
    _f2["visual"] == "cafe counter asal photo"
    and _f2["audio"] == "halki bansuri dhun")
_bag = ni.build_candidate(
    {"script": "asal script", "visual_source": "concept_demo",
     "title": "T", "topic": "cafe", "kind": "reels"}, "ramtech")
_fp3 = _bag.get("_fp") or {}
_meta = _fp3.get("metadata_fingerprint") or {}
chk("3c RamTech demo constant metadata/visual/audio sig nahi banata",
    not _meta.get("shingle_hashes")
    and (_fp3.get("visual_fingerprint") or {}).get("value")
    == "NOT_AVAILABLE"
    and (_fp3.get("audio_fingerprint") or {}).get("value")
    == "NOT_AVAILABLE")

# ---- 4. waiting tentative ----
_parked = {"id": "ramtech-reels-2026-W51-0",
           "post_id": "ramtech-reels-2026-W51-0", "channel": "ramtech",
           "kind": "reels", "generation_kind": "reel",
           "seed_placeholder": True, "deferred_seed": True,
           "status": "waiting", "generation_status": "waiting"}
_state5 = {"generation_jobs": [dict(_parked)], "posts": [dict(_parked)],
           "noveltyLedger": [_entry("ramtech-reels-2026-W51-0")],
           "noveltyEvents": []}
chk("4a parked waiting seed tentative — ledger entry nahi rokegi",
    _gate(_state5).get("ok") is True)
_waiting = {k: v for k, v in _parked.items() if k != "deferred_seed"}
_state6 = {"generation_jobs": [dict(_waiting)], "posts": [dict(_waiting)],
           "noveltyLedger": [_entry("ramtech-reels-2026-W51-0")],
           "noveltyEvents": []}
chk("4b bina deferred nishan generic waiting ab bhi rokta hai",
    _gate(_state6).get("ok") is False)
_parked_media = dict(_parked, media_url="https://x/r.mp4")
_state7 = {"generation_jobs": [dict(_parked_media)],
           "posts": [dict(_parked_media)],
           "noveltyLedger": [_entry("ramtech-reels-2026-W51-0")],
           "noveltyEvents": []}
chk("4c parked par asal media ho toh rok barkarar",
    _gate(_state7).get("ok") is False)

# ---- 5. corrupt quarantine ----
_corrupt = {"channel": "snap", "job_id": "kharab-1",
            "script_sig": "garbage"}
_state8 = {"generation_jobs": [], "posts": [],
           "noveltyLedger": [dict(_corrupt)], "noveltyEvents": []}
_r8 = _gate(_state8)
chk("5a doosre channel ki corrupt entry sab band nahi karti",
    _r8.get("ok") is True and _r8.get("quarantined") == 1
    and _state8["noveltyLedger"] == []
    and _state8["noveltyQuarantine"][0]["entry"]["job_id"] == "kharab-1")
_state9 = {"generation_jobs": [dict(_old_pending)],
           "posts": [dict(_old_pending)],
           "noveltyLedger": [dict(_corrupt),
                             _entry("ramtech-purana-1")],
           "noveltyEvents": []}
chk("5b quarantine ke baad valid duplicate phir bhi rokta hai",
    _gate(_state9).get("ok") is False
    and len(_state9.get("noveltyQuarantine") or []) == 1)
_state10 = {"generation_jobs": [], "posts": [],
            "noveltyLedger": [dict(_corrupt, channel="ramtech",
                                   job_id="ramtech-naya-2")],
            "noveltyEvents": []}
chk("5c apni/apne channel ki corrupt entry fail-closed",
    _gate(_state10).get("ok") is False
    and not _state10.get("noveltyQuarantine"))
_state11 = {"generation_jobs": [], "posts": [],
            "noveltyLedger": ["kharab", 42], "noveltyEvents": []}
chk("5d anjaan corrupt entry khud-ba-khud nahi hategi",
    _gate(_state11).get("ok") is False
    and not _state11.get("noveltyQuarantine"))
chk("5e owner haath se saari corrupt entry quarantine kar sakta hai",
    nr.quarantine_corrupt_ledger(_state11) == 2
    and _state11["noveltyLedger"] == []
    and len(_state11["noveltyQuarantine"]) == 2
    and _gate(_state11).get("ok") is True)

print(f"\n{checks - len(fails)}/{checks} PASS")
sys.exit(1 if fails else 0)

"""Wiring-gap fix (17 Dec): derived topic script tak, competitor ids
collect tak, research loop default, summary visibility.

Sab fixture/mock — network/quota zero. Posting taale band.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("RESEARCH_LOOP_ENABLED", None)

import nightly_pack

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print("PASS", name)
    else:
        failed += 1
        print("FAIL", name)


TODAY = datetime.date.today()
YDAY = (TODAY - datetime.timedelta(days=1)).isoformat()
OLD = (TODAY - datetime.timedelta(days=100)).isoformat()
COMP_ID = "UC" + "a" * 22

ROWS = [
    # Snap: purani zyada-views (velocity kam) vs nayi (velocity zyada)
    {"source": "youtube-data-api", "niche_channel": "snap",
     "title": "Purani Mashhoor Shayari #shorts", "topic": "Purani Mashhoor Shayari #shorts",
     "views": 100000, "likes": 5000, "published_at": OLD,
     "channel_id": "UC" + "b" * 22, "video_id": "vold0000001"},
    {"source": "youtube-data-api", "niche_channel": "snap",
     "title": "Intezaar Wali Raat Shayari", "topic": "Intezaar Wali Raat Shayari",
     "views": 20000, "likes": 900, "published_at": YDAY,
     "channel_id": "UC" + "c" * 22, "video_id": "vnew0000001"},
    # RamTech: sirf competitor playlist row (niche tag nahi)
    {"source": "youtube-playlist-items",
     "title": "Cafe Mein QR Order Kaise Chalta Hai",
     "topic": "Cafe Mein QR Order Kaise Chalta Hai",
     "views": 30000, "likes": 700, "published_at": YDAY,
     "channel_id": COMP_ID, "video_id": "vcomp000001"},
]

captured = {}


def fake_collect(competitor_ids=None):
    captured["ids"] = list(competitor_ids or [])
    return [dict(r) for r in ROWS]


STATE = {
    "competitors": {"ramtech": [{"channel_id": COMP_ID, "title": "Comp"}],
                    "snap": [], "editing": []},
    "competitors_summary": {"channels": {"ramtech": {"count": 1,
                            "status": "ok", "added": 1,
                            "quota_units": 3}},
                            "quota_units": 3, "updated_at": "2026-12-17"},
    "weeklyQueueSummary": {"date_ist": "2026-12-17", "weekday": "Thursday",
                           "today_slots": ["snap/shayari"],
                           "today_total_videos": 3, "week": {}},
    "posts": [],
}

old_collect = nightly_pack.collect
nightly_pack.collect = fake_collect
try:
    pack = nightly_pack.build_pack(
        history=[], hook_history={}, analytics={"rows": []},
        use_llm=False, state=dict(STATE))
finally:
    nightly_pack.collect = old_collect

used = {u["channel"]: u["topic"] for u in pack["usedTopics"]}
check("collect ko state competitor id mila", captured.get("ids") == [COMP_ID])
check("snap topic verbatim title nahi",
      used["snap"] not in ("Intezaar Wali Raat Shayari",
                           "Purani Mashhoor Shayari #shorts"))
check("snap velocity wala derived topic chuna",
      used["snap"].startswith("Intezaar Wali Raat Shayari")
      and "apni bilkul nayi rachna" in used["snap"])
check("ramtech competitor row se derived topic",
      used["ramtech"].startswith("Cafe Mein QR Order")
      and "apna asal demo angle" in used["ramtech"])
check("editing bina trend ke default topic (khaali nahi)",
      bool(used["editing"]))
prompts = {p["channel"]: p for p in pack["prompts"]}
check("derived topic script prompt tak pahuncha",
      prompts["snap"].get("topic") == used["snap"]
      and prompts["ramtech"].get("topic") == used["ramtech"])
check("trendCandidates pack mein, derived ke saath",
      pack["trendCandidates"]["snap"]
      and pack["trendCandidates"]["snap"][0]["derived_topic"] == used["snap"])
check("competitorsSummary pack mein",
      pack["competitorsSummary"]["quota_units"] == 3)
check("weeklyQueueSummary pack mein",
      pack["weeklyQueueSummary"]["today_total_videos"] == 3)
check("research loop default chalu",
      pack["analyticsLearning"]["enabled"] is True)
check("publishing permission band",
      all(p.get("publishing_permission") is False
          for p in pack["prompts"]))

# Used topic skip: top candidate ka title pehle se istemal hai
state2 = dict(STATE)
state2["posts"] = [{"topic": "Intezaar Wali Raat Shayari"}]
nightly_pack.collect = fake_collect
try:
    pack2 = nightly_pack.build_pack(
        history=[], hook_history={}, analytics={"rows": []},
        use_llm=False, state=state2)
finally:
    nightly_pack.collect = old_collect
used2 = {u["channel"]: u["topic"] for u in pack2["usedTopics"]}
check("used trending topic skip, agla derived",
      used2["snap"].startswith("Purani Mashhoor Shayari"))

# Explicit topic override barkarar, candidates phir bhi dikhte hain
nightly_pack.collect = fake_collect
try:
    pack3 = nightly_pack.build_pack(
        history=[], hook_history={}, analytics={"rows": []},
        use_llm=False, state=dict(STATE),
        topics={"snap": "mera apna vishay"})
finally:
    nightly_pack.collect = old_collect
used3 = {u["channel"]: u["topic"] for u in pack3["usedTopics"]}
check("explicit topic override barkarar",
      used3["snap"] == "mera apna vishay"
      and bool(pack3["trendCandidates"]["snap"]))

# Research loop =0 par band, generation phir bhi banti hai
os.environ["RESEARCH_LOOP_ENABLED"] = "0"
nightly_pack.collect = fake_collect
try:
    pack4 = nightly_pack.build_pack(
        history=[], hook_history={}, analytics={"rows": []},
        use_llm=False, state=dict(STATE))
finally:
    nightly_pack.collect = old_collect
    os.environ.pop("RESEARCH_LOOP_ENABLED", None)
check("research =0 band par topic/prompt bane",
      pack4["analyticsLearning"]["enabled"] is False
      and pack4["researchBriefs"] == {}
      and len(pack4["prompts"]) == 3)

# Purana bina-argument collect stub ab bhi chale (double call nahi)
calls = []
nightly_pack.collect = lambda: calls.append(1) or []
try:
    pack5 = nightly_pack.build_pack(
        history=[], hook_history={}, analytics={"rows": []},
        use_llm=False, state=dict(STATE))
finally:
    nightly_pack.collect = old_collect
check("bina-arg collect stub ek hi baar chala",
      calls == [1] and len(pack5["prompts"]) == 3)

# App + log visibility wiring (static)
root = os.path.join(os.path.dirname(__file__), "..", "..")
app = open(os.path.join(root, "app.js"), encoding="utf-8").read()
check("app competitors summary dikhata hai",
      "competitors_summary" in app and "nightlyCompetitorsSummary" in app)
check("app weekly queue summary dikhata hai",
      "weeklyQueueSummary" in app and "nightlyWeeklyQueueSummary" in app)
run_src = open(os.path.join(root, "pipeline", "nightly_run.py"),
               encoding="utf-8").read()
check("nightly summary log mein dono summary",
      'summary["competitors_summary"]' in run_src
      and 'summary["weekly_queue_summary"]' in run_src)

print("%d/%d PASS" % (passed, passed + failed))
sys.exit(1 if failed else 0)

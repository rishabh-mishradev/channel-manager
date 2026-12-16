"""Batch28: retention-curve + schedule-time Mercury drafts — asal gap
apply, invented reject. Chalao:
python3 pipeline/tests/test_apply_batch28_15dec.py"""
import copy, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analytics_learning as al
import best_time as bt

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

def codes(posts):
    return [w["code"] for w in al.detect_weaknesses(posts)]

# ── Retention curve: draft cases (case 3 sudhara — draft ka
# [(0,100),(1,98),(15,70)] uske apne >30%-from-prev niyam par drop
# hai hi nahi: 70 !< 98*0.7=68.6; isliye (15,60) rakha) ──
chk("hook drop 1s", "retention_hook_low" in codes(
    [{"retention_curve": [(0, 100), (1, 60), (2, 50)]}]))
chk("pacing drop 5s", "retention_pacing_low" in codes(
    [{"retention_curve": [(0, 100), (1, 95), (5, 60)]}]))
chk("value drop 15s", "retention_value_block_low" in codes(
    [{"retention_curve": [(0, 100), (1, 98), (15, 60)]}]))
chk("draft case3 asal mein drop nahi", al._find_drop_point(
    [(0, 100), (1, 98), (15, 70)]) is None)
chk("missing curve: scalar retention_low phir bhi, curve-code nahi",
    codes([{"retention": 30}]) == ["retention_low"])
chk("empty curve no crash/no code", codes(
    [{"retention_curve": []}]) == [])
chk("gradual curve no drop", codes(
    [{"retention_curve": [(0, 100), (1, 99), (2, 98), (3, 97)]}]) == [])
chk("boundary exactly 2s hook", "retention_hook_low" in codes(
    [{"retention_curve": [(0, 100), (2, 60)]}]))
chk("boundary exactly 10s pacing", "retention_pacing_low" in codes(
    [{"retention_curve": [(0, 100), (10, 65)]}]))
chk("mixed None+valid median 2 hook", "retention_hook_low" in codes([
    {"retention_curve": None},
    {"retention_curve": [(0, 100), (3, 50)]},
    {"retention_curve": [(0, 100), (1, 40)]}]))
chk("flat curve no code", codes(
    [{"retention_curve": [(0, 100), (1, 100), (2, 100)]}]) == [])
chk("exactly 30% drop trigger nahi (>30 chahiye)",
    al._find_drop_point([(0, 100), (1, 70)]) is None)
chk("metrics dict ke andar curve", "retention_hook_low" in codes(
    [{"metrics": {"retention_curve": [(0, 100), (1, 50)]}}]))
chk("missing curve _post_metrics mein None, 0/[] nahi",
    al._post_metrics({"views": 5})["retention_curve"] is None)
for naam, galat in [
        ("bool pct", [(0, 100), (1, True)]),
        ("string pct", [(0, 100), (1, "50")]),
        ("pct >100", [(0, 100), (1, 101)]),
        ("negative sec", [(-1, 100), (1, 50)]),
        ("non-increasing sec", [(0, 100), (0, 50)]),
        ("dict point", [{"sec": 0, "pct": 100}, (1, 50)]),
        ("NaN pct", [(0, 100), (1, float("nan"))]),
        ("inf sec", [(0, 100), (float("inf"), 50)]),
        ("curve string", "0:100,1:50")]:
    chk("galat curve reject: " + naam,
        al._find_drop_point(galat) is None
        and codes([{"retention_curve": galat}]) == [])
w = al.detect_weaknesses(
    [{"retention_curve": [(0, 100), (5, 60)]}] * 6)
chk("curve weakness confidence ok n=6, publish band",
    w and w[0]["confidence"] == "ok"
    and w[0]["publishing_permission"] is False
    and w[0]["status"] == "IDEA_ONLY")
exp = al.improvement_experiments(al.detect_weaknesses(
    [{"retention_curve": [(0, 100), (5, 60)]}]))
chk("experiment mapping pacing (fallback nahi)",
    exp and exp[0]["variable"] == "pacing"
    and exp[0]["publishing_permission"] is False)

# ── Best time: asal shape (channel key, posted_at aware, metrics) ──
def post(hour_ist, likes, channel="snap", **kw):
    p = {"channel": channel,
         "posted_at": "2026-11-01T%02d:15:00+05:30" % hour_ist,
         "views": 1000, "likes": likes, "comments": 0, "shares": 0,
         "scheduleDate": "2026-12-20", "scheduleTime": "10:00"}
    p.update(kw)
    return p

def history(peak=10):
    # 36 post: peak slot 12 (likes 200), baaki 2 slot 12-12 (likes 20)
    out = [post(peak, 200) for _ in range(12)]
    for h in [x for x in (6, 14, 18) if x != peak][:2]:
        out += [post(h, 20) for _ in range(12)]
    return out

r = bt.recommend_best_time("snap", history(10))
chk("best slot IST 10:00-12:00", r["ok"]
    and r["suggestions"][0]["slot"] == "10:00-12:00"
    and r["suggestions"][0]["sample_count"] == 12
    and r["publishing_permission"] is False and r["advisory_only"])
chk("alag peak alag slot",
    bt.recommend_best_time("snap", history(18))["suggestions"][0]["slot"]
    == "18:00-20:00")
chk("UTC posted_at IST bucket (04:30Z = 10:00 IST)",
    bt.recommend_best_time("snap",
        [post(10, 200, posted_at="2026-11-01T04:30:00Z")
         for _ in range(30)])["suggestions"][0]["slot"] == "10:00-12:00")
chk("exact MIN_SAMPLES pass", bt.recommend_best_time(
    "editing", [post(10, 50, channel="editing")
                for _ in range(bt.MIN_SAMPLES)])["ok"])
chk("empty no_history", bt.recommend_best_time("snap", [])["reason"]
    == "no_history")
chk("display-name channel reject (asal key snap hai)",
    bt.recommend_best_time("SnapBakchod", history())["reason"]
    == "invalid_channel")
chk("low sample daava nahi", bt.recommend_best_time(
    "ramtech", [post(10, 50, channel="ramtech")] * 10)["reason"]
    == "low_sample")
h = history(); h[0]["posted_at"] = "not-a-date"
r = bt.recommend_best_time("snap", h)
chk("malformed time exclude+ginti, chupchaap nahi",
    r["excluded_bad_time"] == 1 and r["sample_count"] == 35)
h = history(); h[0]["posted_at"] = "2026-11-01T10:15:00"  # naive
chk("naive time andaaza nahi (exclude)",
    bt.recommend_best_time("snap", h)["excluded_bad_time"] == 1)
h = history(); h[0]["likes"] = None
r = bt.recommend_best_time("snap", h)
chk("missing metric fake 0 nahi (exclude+ginti)",
    r["excluded_missing_metric"] == 1 and r["sample_count"] == 35)
h = history(); h[0]["views"] = 0
chk("views 0 par engagement andaaza nahi",
    bt.recommend_best_time("snap", h)["excluded_missing_metric"] == 1)
chk("sab asal 0 engagement = signal nahi, slot daava nahi",
    bt.recommend_best_time("snap", [post(10, 0)] * 36)["reason"]
    == "no_engagement_signal")
chk("dusre channel ke post ginti mein nahi",
    bt.recommend_best_time("snap",
        history() + [post(10, 999, channel="ramtech")] * 5
        )["excluded_other_channel"] == 5)
spread = [post(h, 100) for h in range(0, 24, 2) for _ in range(3)]
chk("har slot chhota sample = daava nahi",
    bt.recommend_best_time("snap", spread)["reason"] == "low_slot_sample")
h = history(); asal = copy.deepcopy(h)
bt.recommend_best_time("snap", h)
chk("input/scheduleDate mutate nahi", h == asal)
r = bt.recommend_best_time("snap", history())
chk("suggestions <=3, slot format sahi", len(r["suggestions"]) <= 3
    and all(len(s["slot"].split("-")) == 2
            and s["slot"].endswith(":00") for s in r["suggestions"]))

wf = open(os.path.join(os.path.dirname(__file__), "..", "..",
                       ".github/workflows/nightly.yml")).read()
chk("posting taale band", 'POSTING_ENABLED: "false"' in wf
    and 'POSTING_NOT_BEFORE: "2026-12-17"' in wf)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

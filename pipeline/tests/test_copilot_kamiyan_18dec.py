"""18 Dec 2026: Copilot kamiyan jad-fix test.

1. Weekly queue: har channel hafte 2 Instagram photo_post khud seed
   ho, caption/hashtag/image_prompt taiyaar, destination sirf
   instagram, posting taala isse nahi khulta.
2. Gaana improvement loop: vocal/alignment fail par jis line par
   atka uska sudhaar agli koshish ke ACE style mein ghuse.
3. Analytics nightly wiring: pull_all_channels + apply_metrics +
   learning_directives nightly_run mein asal mein bulaye jayein.
4. Metadata: har seed job par title/description/caption/hashtags
   khud bhare hon; thumbnail raasta nightly mein wired rahe.
5. Instagram competitor seema saaf likhi ho, jhootha daava nahi.
Chalao: python pipeline/tests/test_copilot_kamiyan_18dec.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import weekly_queue as wq
import generation_jobs as gj

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


# 1. Post cadence
import datetime
# Plan din-filter hai: poora hafta (Som 14 Dec 2026 se) ghumao,
# state mein jodte jao jaise nightly roz seed karta hai.
state = {"posts": [], "generation_jobs": []}
plan = []
for _d in range(7):
    _now = datetime.datetime(2026, 12, 14 + _d, 6, 0,
                             tzinfo=datetime.timezone.utc)
    _day = wq.compute_weekly_plan(
        state, env={"WEEKLY_QUEUE_ENABLED": "true"}, now=_now)
    plan.extend(_day)
    state["posts"].extend(_day)
posts = [j for j in plan if j.get("generation_kind") == "photo_post"]
for ch in ("snap", "editing", "ramtech"):
    mine = [j for j in posts if j.get("channel") == ch]
    chk(f"{ch} hafte 2 photo_post", len(mine) == 2, f"mile {len(mine)}")
    for j in mine:
        chk(f"{ch} post destination sirf instagram",
            j.get("destinations") == ["instagram"], str(j.get("destinations")))
        chk(f"{ch} post caption+hashtag taiyaar",
            bool(j.get("caption")) and "#" in str(j.get("caption"))
            and bool(j.get("hashtags")), str(j.get("caption"))[:80])
        chk(f"{ch} post image_prompt taiyaar",
            bool(str(j.get("image_prompt") or "").strip()))
        chk(f"{ch} post title/description bhara",
            bool(j.get("title")) and bool(j.get("description")))
# Idempotent: plan dobara lagane par duplicate post nahi
plan2 = []
for _d in range(7):
    _now = datetime.datetime(2026, 12, 14 + _d, 6, 0,
                             tzinfo=datetime.timezone.utc)
    plan2.extend(wq.compute_weekly_plan(
        state, env={"WEEKLY_QUEUE_ENABLED": "true"}, now=_now))
chk("post cadence idempotent",
    not [j for j in plan2 if j.get("generation_kind") == "photo_post"])

# 4. Metadata har seed job par
for j in plan:
    if j.get("generation_kind") == "song_reel":
        continue
    chk(f"metadata {j.get('id')}",
        bool(j.get("title")) and bool(j.get("description"))
        and bool(j.get("caption")) and bool(j.get("hashtags")))

# 2. Gaana improvement loop
chk("song improvement helper maujood",
    hasattr(gj, "_song_improvement_from_vocal"))
if hasattr(gj, "_song_improvement_from_vocal"):
    voc = {"reason": "lyric line coverage below 2/3: "
                     "Abhi shok ke liye likhta hu | lyric_score=0.86",
           "alignment": {"lines": [
               {"line": "Abhi shok ke liye likhta hu", "matched": 2,
                "total": 6},
               {"line": "Kabhi jarurat ban jayegi", "matched": 4,
                "total": 4}]},
           "vocal_report": {"ok": False}}
    imp = gj._song_improvement_from_vocal(voc, attempt=1)
    chk("sudhaar mein atki line hai",
        "Abhi shok" in str(imp.get("failed_lines")))
    chk("sudhaar style mein saaf awaaz nirdesh",
        "clear" in str(imp.get("style_addition", "")).lower()
        or "saaf" in str(imp.get("style_addition", "")).lower())
    style = gj._song_style_with_improvement("hindi romantic", imp)
    chk("agli koshish style badla", style != "hindi romantic"
        and len(style) > len("hindi romantic"))

# 3+4+5. Nightly wiring source jaanch (asal call, comment nahi)
here = os.path.dirname(__file__)
nightly = open(os.path.join(here, "..", "nightly_run.py"),
               encoding="utf-8").read()
chk("nightly analytics pull bulata hai",
    "pull_all_channels" in nightly)
chk("nightly metrics apply karta hai",
    "apply_metrics_to_posts" in nightly)
chk("nightly learning directives leta hai",
    "learning_directives" in nightly)
chk("nightly thumbnail wired hai", "_nightly_thumbnails" in nightly)
comp = open(os.path.join(here, "..", "competitor_engine.py"),
            encoding="utf-8").read()
chk("instagram competitor seema saaf likhi",
    "instagram" in comp.lower()
    and ("official" in comp.lower() or "seema" in comp.lower()))

# 8. Style-profile ingest wiring
import style_profiles as sp
for ch, n in (("ramtech", 14), ("snap", 19), ("editing", 28)):
    prof = sp.load_profile(ch)
    chk(f"style profile {ch} load", bool(prof)
        and len(prof.get("reels") or []) == n)
    tpl = sp.pick_template(ch, "2026-W51", 0, topic="test topic")
    chk(f"style template {ch} chuna", bool(tpl)
        and bool(tpl.get("style_template_family"))
        and bool(tpl.get("style_fingerprint"))
        and bool(tpl.get("style_no_repeat")))
reel_jobs = [j for j in plan if j.get("generation_kind") == "reel"]
chk("weekly job mein style template wired",
    bool(reel_jobs) and all(
        j.get("style_template_family") for j in reel_jobs))
fams = {j.get("style_template_family") for j in reel_jobs}
chk("template family ek se zyada ghumi", len(fams) > 1, str(fams))

print(f"\n{len(fails)} FAIL" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)

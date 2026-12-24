"""Batch27: 10 Mercury output drafts — asal gap apply, invented reject.
Chalao: python3 pipeline/tests/test_apply_batch27_15dec.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr, reel_factory as rf, clip_engine as ce

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

# Nightly seed channel (FrameWala/RamTech saboot)
st = {"posts": []}
r = nr.ensure_reel_job(st, {"ENSURE_REEL_JOB": "true",
                            "ENSURE_REEL_CHANNEL": "editing"})
chk("editing seed", r["seeded"] and st["posts"][0]["channel"] == "editing"
    and st["posts"][0]["reel_kind"] == "editing"
    and st["posts"][0]["rights"] == "yellow"
    and r["id"].startswith("test-reel-editing-"))
st2 = {"posts": []}
r2 = nr.ensure_reel_job(st2, {"ENSURE_REEL_JOB": "true"})
chk("snap test-reel naya topic, purani shayari nahi", r2["seeded"]
    and st2["posts"][0]["channel"] == "snap"
    and st2["posts"][0]["lines"] is None
    and bool(st2["posts"][0]["topic"].strip())
    and "Mohabbat ka khy kasur" not in st2["posts"][0]["script"])
st3 = {"posts": []}
r3 = nr.ensure_reel_job(st3, {"ENSURE_REEL_JOB": "true",
                              "ENSURE_REEL_CHANNEL": "galat"})
chk("galat channel fail-closed", r3["seeded"] is False and not st3["posts"])
wf = open(os.path.join(os.path.dirname(__file__), "..", "..",
                       ".github/workflows/nightly.yml"), encoding="utf-8").read()
chk("workflow input+env", "ensure_reel_channel" in wf
    and "ENSURE_REEL_CHANNEL" in wf
    and 'POSTING_ENABLED: "false"' in wf
    and 'POSTING_NOT_BEFORE: "2026-12-17"' in wf)

# Hook + caption pace gate (asal image detail ke liye solid nahi —
# reasons mein hook/caption aana hi jaanch hai)
line = "ek do teen chaar paanch chhe saat aath"
g = rf.quality_gate(["/nonexistent.jpg"], [line], "bakchodi",
    audio_meta={"voice": True, "voice_offsets": [1.2],
                "voice_line_durations": [0.8]})
chk("hook late pakda", any("hook late" in x for x in g["reasons"]))
chk("caption sar-sar pakda", any("sar-sar" in x for x in g["reasons"]))
g2 = rf.quality_gate(["/nonexistent.jpg"], [line], "bakchodi",
    audio_meta={"voice": True, "voice_offsets": [0.2],
                "voice_line_durations": [3.0]})
chk("sahi pace pass", not any("hook" in x or "sar-sar" in x
                              for x in g2["reasons"]))

# Loudnorm ek hi sach
chk("loudnorm -14 TP-1.5", ce.loudnorm_filter() == "loudnorm=I=-14:TP=-1.5:LRA=11")
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "clip_engine.py"), encoding="utf-8").read()
chk("duplicate loudnorm string gaya",
    '"loudnorm=I=-14:LRA=11:TP=-1.5,aresample' not in src)

# Pehle se wired — draft daava galat, code saboot
gj = open(os.path.join(os.path.dirname(__file__), "..",
                       "generation_jobs.py"), encoding="utf-8").read()
chk("vocal alignment wiring maujood",
    "transcribe_words" in gj and "align_reference_lyrics" in gj)
app = open(os.path.join(os.path.dirname(__file__), "..", "..",
                        "app.js"), encoding="utf-8").read()
chk("player expiry+chotu fail-note", "mediaUrlExpired" in app
    and "last_error" in app)
chk("posting taale app mein", "2026-12-17" in app and "postingFinalOk" in app)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

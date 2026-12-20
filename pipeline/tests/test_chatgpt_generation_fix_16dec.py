"""ChatGPT Generation Fix Plan amal (16 Dec): A-F jaanch."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import novelty_lifecycle as nl
import reel_factory as rf
import supabase_sync as ss
import thumbnail_engine as te

NOW = "2026-12-16T12:00:00+00:00"
OLD = "2026-12-16T11:00:00+00:00"


def fp(script="s1", hook="h1", topic="t1", visual="v1", meta="m1"):
    return {
        "script_fingerprint": {"value": script},
        "hook_fingerprint": {"value": hook},
        "topic_fingerprint": {"value": topic},
        "visual_fingerprint": {"value": visual},
        "metadata_fingerprint": {"value": meta},
    }


def state_with(job="job-a", created=NOW, **kw):
    st = {}
    r = nl.reserve(st, "snap", job, fp(**kw), created, ttl_seconds=21600)
    assert r["ok"], r
    return st


# A: alag script, wahi topic/visual/metadata -> allowed
st = state_with()
r = nl.reserve(st, "snap", "job-b",
               fp(script="s2", hook="h2"), NOW)
assert r["ok"], r
# A: alag job, wahi script -> block (purani reservation par bhi)
st = state_with(created=OLD)
r = nl.reserve(st, "snap", "job-b", fp(hook="h9", topic="t9"), NOW)
assert not r["ok"] and "strong" in r["message"], r
# A: same job retry, weak badla -> idempotent
st = state_with()
r = nl.reserve(st, "snap", "job-a",
               fp(topic="t9", visual="v9", meta="m9"), NOW)
assert r["ok"] and r.get("duplicate"), r

# B: validator 1-4 line, min 44; asal textlength wrap
assert te.validate_thumbnail_lines(["a"], 44)
assert te.validate_thumbnail_lines(["a", "b", "c", "d"], 44)
assert not te.validate_thumbnail_lines(["a"] * 5, 44)
assert not te.validate_thumbnail_lines(["a"], 43)
import tempfile
with tempfile.TemporaryDirectory() as td:
    out = os.path.join(td, "t.png")
    meta = te.render_thumbnail(
        "Bahut lamba title jo pehle teen line mein nahi aata tha "
        "aur thumbnail ruk jata tha har baar", "snap", out)
    assert 1 <= len(meta["lines"]) <= 4, meta
    assert meta["font_size"] >= 44, meta

# C: shayari fallback varied, purani 4 line nahi, history full -> blocked
job = {"kind": "shayari", "channel": "snap", "id": "j1",
       "topic": "intezaar"}
lines1, src1 = rf.script_lines(dict(job), history=[])
assert "Mohabbat ka khy kasur" not in " ".join(lines1), lines1
lines2, _ = rf.script_lines(
    {"kind": "shayari", "channel": "snap", "id": "j2",
     "topic": "baarish"}, history=lines1)
assert lines2 != lines1, (lines1, lines2)
try:
    rf.script_lines(dict(job), history=[
        "दिल कुछ कहना चाहता है आज फिर से", "रात भर जागी एक अधूरी बात रही",
        "मन में छुपा है एक पुराना सवाल", "गुज़रा हूँ जिससे खुद को पाया वहाँ",
        "लफ़्ज़ छोटे हैं, एहसास गहरा है", "ख़ामोशी ने वो कहा जो ज़ुबान ना कह सकी",
        "हर दर्द ने एक नया सबक दिया है", "आँखें बोलती हैं, लफ़्ज़ थक जाते हैं",
        "जो बीत गया वो सबक बन गया", "वक़्त ने हर ज़ख़्म पर मरहम रखा है",
        "दूरियाँ भी कभी मोहब्बत होती हैं", "इंतज़ार में भी एक सुकून छुपा है",
        "आज फिर खुद से मुलाक़ात हुई है", "कल फिर नई सुबह, नई आस होगी",
        "दिल अब भी उसी मोड़ पर खड़ा है", "मंज़िल दूर है, पर हौसला साथ है"])
    raise AssertionError("fresh na mile toh blocked hona chahiye tha")
except RuntimeError as e:
    assert "blocked" in str(e)

# D: READY gate — remote_verified missing/sha missing -> READY nahi
def ready_state(result):
    st = {"posts": [{"id": "p1", "status": "MAKING",
                     "generation_kind": "reel"}],
          "generation_jobs": [{"id": "j1", "post_id": "p1"}]}
    ss.apply_job_result(st, "j1", result)
    return st["posts"][0]["status"]

base = {"generation_status": "done", "kind": "reel",
        "video_url": "https://x.example/v.mp4",
        "media_url": "https://x.example/v.mp4",
        "media_sha256": "sha256-" + "a" * 64,
        "media_bytes": 1234, "remote_verified": True,
        "approval_pending": {"status": "pending", "probe_ok": True}}
assert ready_state(dict(base)) == "READY"
for bad in ({k: v for k, v in base.items()
             if k != "remote_verified"},
            dict(base, media_sha256=""),
            dict(base, media_bytes=0),
            dict(base, approval_pending={"status": "pending",
                                         "probe_ok": False})):
    assert ready_state(bad) != "READY", bad

# F: RamTech bina screenshot -> concept demo label pakka
with tempfile.TemporaryDirectory() as td:
    job = {"kind": "ramtech", "id": "r1"}
    imgs, src = rf.backgrounds(job, 2, td)
    assert job["concept_label"] == "concept demo", job
    assert "concept demo label" in src, src

# E: Chotu asal error (app.js + deploy ek jaise)
root = os.path.join(os.path.dirname(__file__), "..", "..")
a = open(os.path.join(root, "app.js"), encoding="utf-8").read()
b = open(os.path.join(root, "deploy", "app.js"), encoding="utf-8").read()
assert a == b
assert "generationBlockedList" in a and "asal error" in a

print("chatgpt generation fix PASS")

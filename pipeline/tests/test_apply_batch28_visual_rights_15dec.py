"""Batch28: Mercury visual-review-producer + rights-evidence-sidecar
drafts — asal gap apply, invented reject. Network bilkul nahi
(opener mock hai). Chalao:
python3 pipeline/tests/test_apply_batch28_visual_rights_15dec.py"""
import json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import asset_registry as ar
import reel_factory as rf
from PIL import Image

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

def noise_img(seed):
    r = random.Random(seed)
    img = Image.new("RGB", (270, 480))
    img.putdata([(r.randint(0, 255), r.randint(0, 255),
                  r.randint(0, 255)) for _ in range(270 * 480)])
    return img

bgs = [noise_img(1), noise_img(2)]
lines = ["ek ladka baarish mein", "dusri line ka scene"]

def review(i, img, **over):
    base = {"line_id": i, "image_sha256": rf.photo_review_key(img),
            "subject_match": True, "photorealistic": True,
            "face_status": "not_present", "detail_ok": True,
            "anatomy_ok": True, "natural_appearance": True,
            "text_free": True}
    base.update(over)
    return base

# gate asal shape par (draft ke path/hash test galat the: bgs PIL
# image hain, hash exact RGB pixel ka hai, return tuple hai)
req, reasons = rf._visual_review_gate(
    bgs, lines, "song", [review(0, bgs[0]), review(1, bgs[1])])
chk("gate valid reviews pass", reasons == [] and len(req) == 2)
_, r = rf._visual_review_gate(bgs, lines, "song", None)
chk("gate missing review fail-closed",
    sum("exact-image visual review missing" in x for x in r) == 2)
_, r = rf._visual_review_gate(
    bgs[:1], lines[:1], "song",
    [review(0, bgs[0], image_sha256="0" * 64)])
chk("gate hash mismatch", any("another image" in x for x in r))
for field, over, needle in (
        ("subject", {"subject_match": False}, "subject not visually"),
        ("photo", {"photorealistic": False}, "real-photo appearance"),
        ("face", {"face_status": "cropped"}, "face missing/cropped"),
        ("detail", {"detail_ok": False}, "visual detail")):
    _, r = rf._visual_review_gate(
        bgs[:1], lines[:1], "song", [review(0, bgs[0], **over)])
    chk(f"gate {field} false pakda", any(needle in x for x in r))
_, r = rf._visual_review_gate(bgs, lines, "song", [review(0, bgs[0])])
chk("gate count mismatch", any("count does not match" in x for x in r))
_, r = rf._visual_review_gate(
    bgs[:1], lines[:1], "song", [review(0, bgs[0]), review(0, bgs[0])])
chk("gate duplicate line_id nullify",
    any("exact-image visual review missing" in x for x in r))
# Draft daava galat tha: non-dict skip hota hai par count mismatch
# phir bhi fail karta hai — reasons khaali NAHI hote.
_, r = rf._visual_review_gate(
    bgs[:1], lines[:1], "song", ["not-a-dict", review(0, bgs[0])])
chk("gate non-dict par count fail (draft sudhra)",
    any("count does not match" in x for x in r))

# producer: mock Gemini opener, asal network nahi
ENV = {"GEMINI_API_KEY": "test-key-not-real"}
seen = []
def opener_ok(req, timeout):
    seen.append(req)
    verdict = {"subject_match": True, "photorealistic": True,
               "face_status": "uncropped", "detail_ok": True,
               "anatomy_ok": True, "natural_appearance": True,
               "text_free": True,
               "image_sha256": "f" * 64}  # model hash spoof — ignore
    return json.dumps({"candidates": [{"content": {"parts": [
        {"text": json.dumps(verdict)}]}}]}).encode()

reviews = rf.produce_visual_reviews(bgs, lines, "shayari",
                                    env=ENV, opener=opener_ok)
chk("producer reviews bane",
    isinstance(reviews, list) and len(reviews) == 2)
chk("producer hash exact pixel se bandha, model spoof ignore",
    reviews[0]["image_sha256"] == rf.photo_review_key(bgs[0])
    and reviews[1]["image_sha256"] == rf.photo_review_key(bgs[1])
    and [x["line_id"] for x in reviews] == [0, 1])
chk("producer request shape (gemini endpoint + inline_data)",
    len(seen) == 2
    and "generativelanguage.googleapis.com" in seen[0].full_url
    and b"inline_data" in seen[0].data
    and b"image/jpeg" in seen[0].data)
gate = rf.quality_gate(bgs, lines, "shayari",
                       audio_meta={"voice": True,
                                   "voice_line_durations": [2.0, 2.0]},
                       visual_reviews=reviews)
chk("producer review se quality_gate pass", gate["ok"])
if not gate["ok"]:
    print("  gate reasons:", gate["reasons"])

def opener_verdict(verdict):
    return lambda req, timeout: json.dumps(
        {"candidates": [{"content": {"parts": [
            {"text": json.dumps(verdict)}]}}]}).encode()

neg = rf.produce_visual_reviews(
    bgs[:1], lines[:1], "song", env=ENV,
    opener=opener_verdict({"subject_match": False,
                           "photorealistic": False,
                           "face_status": "cropped",
                           "detail_ok": False,
                           "anatomy_ok": False,
                           "natural_appearance": False,
                           "text_free": False}))
chk("producer negative verdict wapas (gate wajah bolega)",
    neg is not None and neg[0]["subject_match"] is False)
_, r = rf._visual_review_gate(bgs[:1], lines[:1], "song", neg)
chk("negative verdict gate par fail", len(r) == 7)

def opener_boom(req, timeout):
    raise OSError("network band (test)")
chk("producer opener fail = None",
    rf.produce_visual_reviews(bgs, lines, "song", env=ENV,
                              opener=opener_boom) is None)
chk("producer malformed JSON = None",
    rf.produce_visual_reviews(bgs, lines, "song", env=ENV,
                              opener=lambda req, t: b"not json") is None)
chk("producer non-bool verdict = None",
    rf.produce_visual_reviews(
        bgs[:1], lines[:1], "song", env=ENV,
        opener=opener_verdict({"subject_match": "yes",
                               "photorealistic": True,
                               "face_status": "not_present",
                               "detail_ok": True})) is None)
chk("producer bad face enum = None",
    rf.produce_visual_reviews(
        bgs[:1], lines[:1], "song", env=ENV,
        opener=opener_verdict({"subject_match": True,
                               "photorealistic": True,
                               "face_status": "fine",
                               "detail_ok": True})) is None)
chk("producer bina key = None",
    rf.produce_visual_reviews(bgs, lines, "song", env={},
                              opener=opener_ok) is None)
chk("producer NO_NET = None",
    rf.produce_visual_reviews(
        bgs, lines, "song",
        env={**ENV, "REEL_FACTORY_NO_NET": "1"},
        opener=opener_ok) is None)
chk("producer ramtech par nahi (gate maangta hi nahi)",
    rf.produce_visual_reviews(bgs, lines, "ramtech", env=ENV,
                              opener=opener_ok) is None)
chk("producer count mismatch = None",
    rf.produce_visual_reviews(bgs, lines[:1], "song", env=ENV,
                              opener=opener_ok) is None)

job = {"id": "t", "channel": "snap", "kind": "shayari"}
chk("ensure job bharta hai",
    rf.ensure_visual_reviews(job, bgs, lines, env=ENV,
                             opener=opener_ok)
    and len(job["visual_reviews"]) == 2)
bad_job = {"id": "t", "channel": "snap", "kind": "song",
           "visual_reviews": [{"line_id": 0}]}
# Nightly #39 jad: stale/galat review chipka rehne se producer
# chalta hi nahi tha — ab stale badalta hai, exact sahi review
# hi bachta hai (naya regression test alag file mein).
chk("ensure stale galat review badal kar asal review bharta hai",
    rf.ensure_visual_reviews(bad_job, bgs, lines, env=ENV,
                             opener=opener_ok) is True
    and len(bad_job["visual_reviews"]) == 2
    and all(r.get("image_sha256") for r in bad_job["visual_reviews"]))
empty_job = {"id": "t", "channel": "snap", "kind": "song"}
chk("ensure producer fail par job waisa hi (gate fail-closed)",
    rf.ensure_visual_reviews(empty_job, bgs, lines, env={},
                             opener=opener_ok) is False
    and "visual_reviews" not in empty_job)

rf_src = open(os.path.join(os.path.dirname(__file__), "..",
                           "reel_factory.py"),
              encoding="utf-8").read()
sv_src = open(os.path.join(os.path.dirname(__file__), "..",
                           "song_video.py"),
              encoding="utf-8").read()
chk("wiring reel_factory + song_video",
    "ensure_visual_reviews(job, _review_bgs, lines)" in rf_src
    and "rf.ensure_visual_reviews(job, _review_bgs, lines)" in sv_src)

# rights evidence journal
SHA = "sha256-" + "a" * 64
HEX = "a" * 64
def sidecar(**over):
    base = {"schema_version": 1, "asset_sha256": HEX,
            "channel": "snap", "status": "PENDING_OWNER_REVIEW",
            "rights_claim": {"holder": "Rishabh",
                             "license": "own-generated",
                             "provenance": "channel-manager pipeline"},
            "evidence": [{"type": "document",
                          "sha256": "b" * 64,
                          "note": "generation log"}]}
    base.update(over)
    return base

st = {}
chk("rights 1: koi entry nahi = PENDING, gate band",
    ar.rights_status(st, SHA, "snap")["status"]
    == "PENDING_OWNER_REVIEW"
    and ar.rights_gate(st, SHA, "snap")["ok"] is False)
chk("rights sidecar shape sahi",
    ar.rights_sidecar_ok(sidecar(), SHA, channel="snap"))
chk("rights sidecar akela VERIFIED daava gate nahi kholta",
    ar.rights_gate(st, SHA, "snap",
                   sidecar=sidecar(status="VERIFIED"))["ok"] is False)
r = ar.rights_journal_append(
    st, SHA, "snap", "CLAIM",
    {"holder": "Rishabh", "license": "own-generated"})
chk("rights 2: CLAIM akela PENDING hi",
    r["ok"] and ar.rights_status(st, SHA, "snap")["status"]
    == "PENDING_OWNER_REVIEW")
r = ar.rights_journal_append(st, SHA, "snap", "REVIEW",
                             {"outcome": "VERIFIED"})
chk("rights 3: REVIEW ke baad VERIFIED + gate khula",
    r["ok"] and ar.rights_status(st, SHA, "snap")["status"]
    == "VERIFIED"
    and ar.rights_gate(st, SHA, "snap",
                       sidecar=sidecar(status="VERIFIED"))["ok"])
chk("rights journal hash-chain bandhi",
    st["rightsJournal"][1]["prev_journal_hash"]
    == st["rightsJournal"][0]["journal_hash"]
    and st["rightsJournal"][0]["prev_journal_hash"] == "")
chk("rights 4: sidecar sha mismatch band",
    not ar.rights_sidecar_ok(sidecar(asset_sha256="c" * 64), SHA))
chk("rights 5: malformed sidecar band",
    not ar.rights_sidecar_ok("not-a-dict", SHA)
    and not ar.rights_sidecar_ok(sidecar(schema_version=2), SHA)
    and not ar.rights_sidecar_ok(sidecar(evidence=[]), SHA)
    and not ar.rights_sidecar_ok(sidecar(extra_key="x"), SHA))
chk("rights 6: invalid status band",
    not ar.rights_sidecar_ok(sidecar(status="VERIFIED_BY_FAKE"), SHA))
chk("rights 7: unknown event / galat outcome band",
    not ar.rights_journal_append(st, SHA, "snap", "APPROVE",
                                 {"x": "y"})["ok"]
    and not ar.rights_journal_append(
        st, SHA, "snap", "REVIEW", {"outcome": "MAYBE"})["ok"])
secretish = "tok" + "en_" + "a" * 12
bad_claim = sidecar()
bad_claim["rights_claim"] = {"holder": secretish, "license": "own",
                             "provenance": "pipeline"}
chk("rights 8: secret claim/payload band",
    not ar.rights_sidecar_ok(bad_claim, SHA)
    and not ar.rights_journal_append(
        st, SHA, "snap", "CLAIM",
        {"holder": secretish, "license": "own"})["ok"])
chk("rights 9: galat channel band",
    not ar.rights_journal_append(
        st, SHA, "galat", "CLAIM",
        {"holder": "Rishabh", "license": "own"})["ok"]
    and ar.rights_status(st, SHA, "galat")["ok"] is False)
chk("rights 12: non-hex sha band",
    not ar.rights_journal_append(
        st, "not-a-sha", "snap", "CLAIM",
        {"holder": "Rishabh", "license": "own"})["ok"]
    and ar.rights_gate(st, "not-a-sha", "snap")["ok"] is False)

st2 = {}
ar.rights_journal_append(st2, SHA, "snap", "CLAIM",
                         {"holder": "Rishabh", "license": "own"})
r = ar.rights_journal_append(st2, SHA, "snap", "CLAIM",
                             {"holder": "Koi Aur", "license": "own"})
chk("rights 11: conflicting holder warning + PENDING",
    r["ok"] and "warning" in r
    and ar.rights_status(st2, SHA, "snap")["status"]
    == "PENDING_OWNER_REVIEW")
ar.rights_journal_append(st2, SHA, "snap", "REVIEW",
                         {"outcome": "VERIFIED"})
ar.rights_journal_append(st2, SHA, "snap", "REJECT",
                         {"reason": "owner ne mana kiya"})
chk("rights VERIFIED ke baad REJECT = REJECTED",
    ar.rights_status(st2, SHA, "snap")["status"] == "REJECTED"
    and ar.rights_gate(st2, SHA, "snap")["ok"] is False)
ar.rights_journal_append(st2, SHA, "snap", "CLAIM",
                         {"holder": "Rishabh", "license": "own"})
chk("rights REJECT ke baad naya CLAIM = PENDING",
    ar.rights_status(st2, SHA, "snap")["status"]
    == "PENDING_OWNER_REVIEW")
st2["rightsJournal"][0]["payload"]["holder"] = "Badla Hua"
chk("rights 10: tampered journal = status band + append band",
    ar.rights_status(st2, SHA, "snap")["ok"] is False
    and ar.rights_gate(st2, SHA, "snap")["ok"] is False
    and not ar.rights_journal_append(
        st2, SHA, "snap", "REVIEW", {"outcome": "VERIFIED"})["ok"])

app_src = open(os.path.join(os.path.dirname(__file__), "..", "..",
                            "app.js"), encoding="utf-8").read()
chk("rightsJournal app state mein bachta hai (seed+migrate)",
    "rightsJournal:[]," in app_src
    and "rightsJournal:_objs(d.rightsJournal)" in app_src)

for wf in ("nightly.yml", "checklist-ops.yml"):
    src = open(os.path.join(os.path.dirname(__file__), "..", "..",
                            ".github/workflows", wf),
               encoding="utf-8").read()
    chk(f"posting taale {wf}",
        'POSTING_ENABLED: "false"' in src
        and 'POSTING_NOT_BEFORE: "2026-12-17"' in src)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)

"""Run #58 blocker 2: FrameWala editing visual gate (21 Dec 2026).

Jad: _framewala_template asal photo par code-drawn editor overlay
(BEFORE/AFTER/label pill, slider panel, format tag) lagata hai —
har render attempt mein wahi overlay, photo regen use badalta
nahi. Purana _vision_prompt sakht paribhasha + "when unsure
false" pehle deta tha, editing chhoot aakhir mein chipki thi;
model ne overlay text ko generated text aur blend/split
composite ko synthetic maan kar line 1/3 text_free=false, line 3
photorealistic=false diya — 3 nayi photo par bhi wahi. Upar se
gate model ki wajah text_free-only fail par dikhata hi nahi tha.

Fix parkh: (1) editing prompt mein overlay suchi + faisla-niyam
paribhashaon se pehle, paribhashaon ke andar chhoot; (2) asal
generated text/logo/painting par fail-closed barkarar shabd;
(3) non-editing prompt aparivartit sakht; (4) gate har field
fail par model wajah dikhaye.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf  # noqa: E402
from PIL import Image  # noqa: E402

# _framewala_template ke saare code-drawn tag shabd — prompt ki
# suchi inse peeche rahi toh naya tag phir text_free girayega.
TEMPLATE_TAGS = (
    "BEFORE", "AFTER", "EDIT...", "RANG", "B&W", "CROP",
    "CROP DONE", "PANORAMA", "TEDHA", "SEEDHA", "MACRO DETAIL",
    "WHITE BALANCE", "HDR", "MILKY WAY", "ND 2.0s", "FLASH",
    "CPL", "f/1.8", "PANNING", "SILHOUETTE",
    "Roshni", "Rang", "Safai",
)


def test_editing_prompt_overlay_suchi_pehle():
    p = rf._vision_prompt("Apni photo bhejo, reel banao", "editing")
    # purane teston ke shabd barkarar
    assert "BEFORE/AFTER" in p and "text_free" in p
    assert "slider" in p and "call-to-action" in p
    # har template tag suchi mein hai
    for tag in TEMPLATE_TAGS:
        assert tag in p, f"overlay tag prompt mein nahi: {tag}"
    assert "EV +0.0" in p and "<>" in p
    # suchi + faisla-niyam field paribhashaon se pehle aate hain
    assert p.index("KNOWN EDITOR OVERLAYS") < p.index('"text_free" (')
    assert p.index("DECISION RULES") < p.index('"photorealistic" (')
    # paribhasha ke andar chhoot, aakhir mein chipki note nahi
    assert "do NOT count" in p
    assert "overlay text is not generated" in p
    assert "underlying photograph" in p
    assert "never a reason to answer false" in p


def test_editing_prompt_fail_closed_barkarar():
    p = rf._vision_prompt("before after", "editing")
    # photo ke andar ka asal generated text/logo ab bhi false
    assert "false only for" in p
    assert "logos or watermarks" in p
    assert "painting" in p and "cartoon" in p
    assert "3D render or AI illustration" in p
    # unsure par false barkarar (sirf overlay isse bahar hai)
    assert "When unsure about the underlying photograph" in p
    # false par exact defect naam se maanga gaya (jad dikhe)
    assert "name the exact defect" in p


def test_non_editing_prompt_aparivartit_sakht():
    for kind in ("song", "shayari", "bakchodi", "snap"):
        p = rf._vision_prompt("koi line", kind)
        assert "KNOWN EDITOR OVERLAYS" not in p, kind
        assert "do NOT count" not in p, kind
        assert ("true only if there are no generated words" in p), kind
        assert p.endswith("When unsure, answer false / uncertain."), kind


def _review(img, **over):
    r = {"line_id": 0, "image_sha256": rf.photo_review_key(img),
         "subject_match": True, "photorealistic": True,
         "detail_ok": True, "natural_appearance": True,
         "anatomy_ok": True, "text_free": True,
         "face_status": "not_present", "route": "gemini",
         "reason": "asal photo, sirf editor pill dikhe"}
    r.update(over)
    return r


def test_gate_text_free_only_fail_par_wajah_dikhe():
    img = Image.new("RGB", (64, 64), (120, 90, 60))
    _req, reasons = rf._visual_review_gate(
        [img], ["line"], "editing",
        [_review(img, text_free=False,
                 reason="BEFORE pill par text dikha")])
    joined = "; ".join(reasons)
    assert "generated text/banner/logo not verified absent" in joined
    # run58 line 1 ki wajah yahi gayab thi
    assert "visual review wajah (gemini): BEFORE pill" in joined, joined


def test_gate_har_field_fail_par_wajah_aur_pass_par_nahi():
    img = Image.new("RGB", (64, 64), (60, 90, 120))
    for over in ({"photorealistic": False}, {"anatomy_ok": False},
                 {"natural_appearance": False},
                 {"face_status": "cropped"}):
        _req, reasons = rf._visual_review_gate(
            [img], ["line"], "editing", [_review(img, **over)])
        assert any("visual review wajah" in r for r in reasons), \
            (over, reasons)
    _req, reasons = rf._visual_review_gate(
        [img], ["line"], "editing", [_review(img)])
    assert reasons == [], reasons


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_")]
    for n, f in fns:
        f()
        print("PASS", n)
    print(f"{len(fns)}/{len(fns)} pass")

#!/usr/bin/env python3
"""Reel Factory — Channel Manager khud reel banata hai (Muse haath se nahi).
Queue: Snap song+shayari+bakchodi, FrameWala editing, RamTech reel.
Song: ACE-Step 1.5 Turbo recipe (docs/ACE-STEP-PLAN.md) HF Space route;
ACE_ENABLED=true + (HF_TOKEN ya ACE_ANONYMOUS=true) ho tabhi asal call
(/generation_wrapper, 49-param data array), warna dry-run job file.
Post kabhi nahi — posting.py ke do taale alag hain; ye sirf render karta hai.

Quality bar (Rishabh, pakka): blank/text-only reel REJECT. Har reel mein
asal visual background (Snap = photo-realistic photo via gen_images router, RamTech =
motion-graphics shop/phone scene — painting BAN, FrameWala = before/after
split scene), shabd-dar-shabd reveal (ek line, pace ke saath), Ken Burns
motion, lineon ke beech crossfade, aur chord-progression music-bed
(ek sine drone NAHI). Quality gate fail ho toh status 'preview-ready'
kabhi nahi milega.

Shayari voice (14 Dec sudhaar, pakki seekh): poora misra EK saans mein
Edge TTS (soft polite hi-IN-Swara, rate -8%), tukde nahi, radif normal,
misron ke beech ~0.75s rukna, koi echo nahi, music-bed awaaz ke neeche
-25dB se bhi halka, sar-sar zero (lowpass + halka compressor). Shayari
mein awaaz na ho toh quality gate 'preview-ready' NAHI dega — sirf
music-bed wali shayari adhuri hai. Screen par Rishabh ke shabd jaisi
spelling hai waisi; bolne ke liye alag Devanagari roop (SHAYARI_SPOKEN)
sirf pronunciation ke liye hai, screen text kabhi nahi badalta.
Photo: HAR LINE ke liye alag photo-realistic Indian scene photo
gen_images router se generate hoti hai (Cloudflare FLUX ->
Pollinations draft; stock photo Snap par BAN, painting style bhi BAN —
Rishabh 14 Dec: painting nahi, photos chahiye). Fallback chain per
line: apni cached line-photo -> router generate -> cached/borrowed
hero photo -> drawn-fallback. Cache naam mein 'photo' hai taaki purani
painting cache kabhi dobara na chale.
"""
import base64, glob, hashlib, io, json, math, os, re, subprocess, sys
import tempfile, urllib.request, uuid, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import REAL_LIFE_STYLE as PHOTO_STYLE
from real_photo_rules import (banned_style_in, ensure_real_photo_prompt,
                              sanitize_banned_style)
try:
    import quality_recipes as _quality_recipes
except ImportError:  # pragma: no cover - package import
    from . import quality_recipes as _quality_recipes
from collections.abc import Mapping

# Regen suffix ek hi jagah: real_photo_rules "photorealistic" shabd
# ban karta hai (3d render canonical) -- woh shabd prompt mein aaya
# toh har forced regen provider call se pehle ValueError par mar
# jata tha aur job WAITING_FOR_FREE_QUOTA mein atak jata tha
# (Freebuff audit 20 Dec 2026, asal code se parkha gaya).
_REGEN_PHOTO_SUFFIX = (" Alternate camera angle and different "
                       "natural lighting from the previous attempt; "
                       "real-life photograph, no text, no logo, "
                       "natural hands and faces.")


def _build_regen_feedback_suffix(review_feedback=None):
    """Visual review fail wajah se targeted regen instruction.

    Run #74 jad: pehle har retry mein wahi generic suffix jata tha,
    isliye AI-render/anatomy/text-in-image wapas dohrate the.
    Banned style shabd (photorealistic/3d/render/cgi/anime/cartoon)
    kabhi nahi daalta taaki real_photo_rules validate pass rahe.
    """
    hints = []
    text = ""
    if isinstance(review_feedback, dict):
        text = " ".join(str(v) for v in review_feedback.values() if v)
    elif isinstance(review_feedback, (list, tuple, set)):
        text = " ".join(str(v) for v in review_feedback if v)
    elif isinstance(review_feedback, str):
        text = review_feedback
    low = text.lower()
    if any(k in low for k in ("photorealistic", "real-photo", "ai-generated",
                              "synthetic", "glossy", "plastic")):
        hints.append("raw unedited camera snapshot with natural grain, "
                     "everyday imperfect lighting, candid documentary feel")
    if any(k in low for k in ("natural_appearance", "natural face", "skin",
                              "airbrushed", "waxy")):
        hints.append("real skin pores, uneven natural tone, ordinary "
                     "unretouched faces")
    if any(k in low for k in ("anatomy", "hand", "finger", "limb")):
        hints.append("keep hands relaxed at sides or out of close-up, "
                     "clear natural five-finger proportions")
    if any(k in low for k in ("text_free", "watermark", "logo", "banner",
                              "letter", "writing")):
        hints.append("plain blank walls and surfaces with zero signs, "
                     "zero posters, zero printed letters")
    if any(k in low for k in ("face_status", "cropped", "missing")):
        hints.append("frame head and shoulders fully inside shot with "
                     "comfortable headroom")
    if any(k in low for k in ("duplicate", "near-duplicate", "near dup",
                              "too similar", "same photo")):
        # Package-gate near-dup regen (Guarantee-B item 6): nayi
        # photo pichhli se asal mein alag dikhe, sirf seed badalna
        # kaafi nahi tha — scene/composition/background teeno badlo.
        hints.append("completely different location, background, "
                     "composition, pose and colour palette from "
                     "every other photo in this set")
    if not hints:
        return _REGEN_PHOTO_SUFFIX
    return _REGEN_PHOTO_SUFFIX + " Focus fix: " + "; ".join(hints) + "."


def _regen_feedback_extra(review_feedback=None):
    """Visual review fail wajah se sirf extra focus-fix suffix.

    Empty string returns when no specific defect feedback exists.
    """
    full = _build_regen_feedback_suffix(review_feedback)
    if full.startswith(_REGEN_PHOTO_SUFFIX):
        return full[len(_REGEN_PHOTO_SUFFIX):]
    return full


def _final_video_filter(n_segments, xfade_filters, prev, caption_chain,
                        simple=False, total=None, accent=None, overlay=None):
    """Final render ka video filter graph.

    Run #75 jad: khali caption_chain (hook line ya sanitize-empty) se
    '[vx],format=...' banta tha aur ffmpeg 'No such filter: ''' par
    crash hota tha. Ab khaali chain par sirf format lagta hai, koi
    khaali filter nahi.
    """
    if simple:
        if n_segments == 1:
            return "[0:v]format=yuv420p[vout]"
        cin = "".join(f"[{i}:v]" for i in range(n_segments))
        return (f"{cin}concat=n={n_segments}:v=1:a=0,"
                "format=yuv420p[vout]")
    # Caption chain ko comma par split NAHI karte: drawtext ke expressions
    # mein comma hote hain (between(t,1,2), min(1,(t-...))). Khaali chains
    # render_with_meta mein pehle hi filter ho jate hain.
    chain = caption_chain.strip() if isinstance(caption_chain, str) else ""
    mg = ""
    if isinstance(overlay, str) and overlay.strip():
        mg = overlay.strip()
    elif total is not None:
        from motion_graphics import final_overlay_chain
        mg = final_overlay_chain(total, W, H, accent=accent)
    if n_segments == 1:
        tail = ",".join(x for x in (chain, mg, "format=yuv420p") if x)
        return f"[0:v]{tail}[vout]"
    base = ";".join(xfade_filters) + f";[{prev}]"
    tail = ",".join(x for x in (chain, mg, "format=yuv420p") if x)
    return base + tail + "[vout]"


def _run_final_render_ffmpeg(final_cmd, n_segments, timeout):
    """Final ffmpeg render + surakshit saral-concat fallback.

    Pehla fail hone par stderr tail exact diagnostic ke liye rakha
    jata hai; doosra raasta bina xfade/caption ka simple concat hai.
    Dono fail hon toh dono wajah ValueError mein aati hain.
    """
    def _tail(err):
        txt = _scrub_secrets(str(err or ""))[-600:]
        return txt.strip() or "stderr khaali"
    try:
        subprocess.run(final_cmd, check=True, timeout=timeout,
                       capture_output=True, text=True)
        return ""
    except subprocess.TimeoutExpired:
        raise ValueError("ffmpeg timed out during final render")
    except subprocess.CalledProcessError as exc:
        err1 = _tail(exc.stderr)
        simple = _final_video_filter(n_segments, [], "", "", simple=True)
        fb_cmd = list(final_cmd)
        idx = fb_cmd.index("-filter_complex")
        fb_cmd[idx + 1] = simple
        try:
            subprocess.run(fb_cmd, check=True, timeout=timeout,
                           capture_output=True, text=True)
            return ("simple concat fallback: " + err1)[:700]
        except subprocess.TimeoutExpired:
            raise ValueError(
                "ffmpeg timed out during final render "
                "(simple fallback bhi)")
        except subprocess.CalledProcessError as exc2:
            raise ValueError(
                "ffmpeg failed during final render: "
                + err1[:350] + " | simple fallback: "
                + _tail(exc2.stderr)[:350])


def _intra_reel_photo_dup_lines(paths, max_dist=None):
    # B21: wahi ek threshold media_novelty se.
    if max_dist is None:
        try:
            import media_novelty as _mn21
            max_dist = _mn21.IMAGE_DUP_DIST
        except Exception:
            max_dist = 10
    """Ek reel ke andar kaunsi line ki photo pehle ki line se match
    karti hai (perceptual dhash). Returns set of 0-based line indices
    that are too similar to an earlier line. Solid blank images are
    skipped (same rule as media_novelty) — they are caught by the
    real-photo gate instead."""
    dups = set()
    try:
        from PIL import Image
        import media_novelty as _mn
    except Exception:
        return dups
    hashes = []
    for i, p in enumerate(paths):
        if not p or not os.path.isfile(p):
            hashes.append(None)
            continue
        try:
            with Image.open(p) as im:
                if _mn._is_solid(im):
                    hashes.append(None)
                    continue
                h = _mn._dhash(im)
        except Exception:
            hashes.append(None)
            continue
        for prev_i, prev_h in enumerate(hashes):
            if prev_h is None:
                continue
            try:
                dist = _mn._dist([h], [prev_h])
            except Exception:
                continue
            if dist is not None and dist <= max_dist:
                dups.add(i)
                break
        hashes.append(h)
    return dups

SHAYARI = ["Mohabbat ka khy kasur tha jalim", "Galtiya toh humse hui thi",
           "Tune hi bana diya ishq ko qaatil",
           "Warna saanson mein bas tu hi thi bas tu hi thi"]
LYRICS = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
          "Aaj lafzon mein bayaan karta hoon,",
          "Kal yehi mohabbat ban jayegi"]
QUEUE = [
    {"id": "snap-song", "channel": "snap", "kind": "song", "lines": LYRICS,
     "topic": "apne likhe gaane ki pehli jhalak"},
    {"id": "snap-shayari", "channel": "snap", "kind": "shayari", "lines": SHAYARI,
     "topic": "mohabbat shayari"},
    {"id": "snap-bakchodi", "channel": "snap", "kind": "bakchodi", "lines": None,
     "topic": "student life bakchodi, exam ke pehle raat"},
    {"id": "framewala-editing", "channel": "editing", "kind": "editing", "lines": None,
     "topic": "FrameWala variety editing, har reel unique style"},
    {"id": "ramtech-reel", "channel": "ramtech", "kind": "ramtech", "lines": None,
     "topic": "chhote business ke liye website demo"},
]
CHANNEL_NAMES = {"snap": "SnapBakchod", "editing": "FrameWala",
                 "ramtech": "RamTech Labs"}
KIND_LABELS = {"song": "Gaana", "shayari": "Shayari", "bakchodi": "Bakchodi",
               "editing": "Editing", "ramtech": "Business Website"}
COLORS = {"snap": (58, 16, 48), "editing": (64, 36, 8), "ramtech": (8, 28, 58)}
W, H = 1080, 1920
# safe zone (safe_zones.py ka conservative overlap): text iske andar hi
SAFE = {"x0": 60, "y0": 240, "x1": 920, "y1": 1560}
def _pick_font(*paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return paths[0]


def _ff_path(p):
    """drawtext filter ke andar path — Windows C:\\ aur space wala
    path (C:\\Users\\Rishabh Mishra\\...) bina quote/escape ke
    filtergraph tod deta hai (laptop laneE fail, 15 Dec)."""
    return "'" + str(p).replace("\\", "/").replace(":", "\\:") \
        .replace("'", "\\'") + "'"


# Runner (ubuntu-latest) par Noto hamesha nahi hota — font na mile
# toh render exception par girta tha aur MP4 banta hi nahi tha
# (run #3 shak). DejaVu/Liberation fallback pakka.
SERIF = _pick_font("/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
                   r"C:\Windows\Fonts\georgiab.ttf",
                   r"C:\Windows\Fonts\timesbd.ttf")
SANS = _pick_font("/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
                  # Run #73: fonts-noto-extra (sirf ExtraBold)
                  # install bhaari tha, render-deps timeout hua.
                  # Runner par ab NotoSans-Bold (noto-core) chalega.
                  "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                  r"C:\Windows\Fonts\arialbd.ttf")
SANS_R = _pick_font("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                    r"C:\Windows\Fonts\arialbd.ttf")
DEVANAGARI = _pick_font(
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\mangalb.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def font_check():
    """Font asal mein load hota hai ya sirf path hai — Pillow se khol
    kar jaancho (ChatGPT P0: fonts-noto install + asal load). Wapas
    {naam: {path, ok, wajah}}; workflow ispar fail hoga."""
    from PIL import ImageFont
    out = {}
    for name, path in (("serif", SERIF), ("sans", SANS),
                       ("sans_r", SANS_R), ("devanagari", DEVANAGARI)):
        try:
            f = ImageFont.truetype(path, 42)
            # Devanagari + Latin dono ke akshar naap kar dekho (tofu
            # dabba bhi width deta hai, isliye naam bhi jaancho)
            ok = f.getlength("Mohabbat") > 0 and f.getlength("मोहब्बत") > 0
            if name == "devanagari":
                # DejaVu fallback Devanagari glyph nahi rakhta —
                # width milta hai par screen par square (tofu) aata
                # hai (21 Dec Approval jaanch). Family asal
                # Devanagari font ki ho tabhi ok.
                fam = f.getname()[0].lower()
                ok = ok and any(k in fam for k in
                                ("devanagari", "nirmala", "mangal"))
            out[name] = {"path": path, "ok": bool(ok),
                         "family": f.getname()[0]}
        except Exception as e:  # noqa: BLE001
            out[name] = {"path": path, "ok": False,
                         "wajah": _scrub_secrets(e)}
    return out


ACE_STYLE = ("Emotional Indian Hindi romantic sad acoustic ballad, "
             "dry upfront male lead vocal, sparse acoustic piano and soft "
             "guitar, light subtle tabla, no reverb, no backing vocals, "
             "no heavy drums, slow gentle tempo, intimate studio recording")

# Snap photo prompts — HAR LINE ki alag photo-realistic photo generate
# hoti hai (Rishabh, 14 Dec: stock band, painting band, photos chahiye,
# har scene/line haathon-haath generate).
# Hero scene sirf fallback hai jab router fail ho. Pollinations route
# 46s/image throttle karta hai isliye 4-line reel mein ~3 min lag sakta
# hai; Cloudflare key ho toh wahi pehle, tez aur bada size.
# Photo sirf Cloudflare (17 Dec faisla); Zhipu vision backup hai.
HERO_SCENES = {
    # 14 Dec jad: dusk + diya + golden hour + haveli + poet jaise scene
    # model ko painting bana dete the. Ab sab normal din, aam jagah,
    # aam kapde — jaise kisi ne phone se asal photo kheenchi ho.
    "song": ("ordinary young Indian man in a plain t-shirt writing in a "
             "notebook at a small table near a window in daytime, "
             "simple room, cup of chai beside him"),
    "shayari": ("ordinary young Indian man in a blue shirt and jeans and "
                "young Indian woman in a green salwar kameez with dupatta "
                "sitting apart on concrete steps beside a river in a "
                "small town in bright daylight, looking away from each "
                "other, sad faces, plain concrete railing and green "
                "trees behind them"),
    "bakchodi": ("ordinary Indian college student in a t-shirt at a "
                 "hostel desk in daytime, stack of books and notes, cup "
                 "of chai, tired funny expression"),
}
HERO_SCENES["snap"] = HERO_SCENES["bakchodi"]
def hero_prompt(kind):
    _strict_nonempty_str(kind, "kind")
    if kind not in HERO_SCENES:
        raise ValueError("unknown hero scene kind")
    return _ensure_real_photo_prompt(
        HERO_SCENES[kind] + ". "
        + _quality_recipes.recipe_photo_suffix(kind=kind))


# Har line ka apna scene — ek hi photo ke crop nahi, alag photo
LINE_SCENES = {
    "shayari": [
        "ordinary young Indian man in a blue buttoned shirt sitting alone "
        "on concrete river steps in bright daylight, medium shot, sad "
        "face looking away, hands out of frame, plain railing and trees "
        "behind him",
        "ordinary young Indian man in a dark kurta sitting alone on a "
        "plastic chair on a plain rooftop in daytime, looking down "
        "sadly, hands out of frame, water tank and neighbouring "
        "houses behind him",
        "empty concrete steps beside a river in a small Indian town in "
        "bright daylight, a few red rose petals scattered on the steps, "
        "plain railing, green trees, no people",
        "close-up of an ordinary young Indian man in a buttoned shirt "
        "outdoors in morning daylight, wet eyes, hands out of frame, "
        "plain wall and trees behind him",
    ],
    "song": [
        "ordinary young Indian man in a plain t-shirt writing in a "
        "notebook at a small table near a window in daytime, simple "
        "room, cup of chai beside him",
        "ordinary young Indian man sitting at a desk in daytime with a "
        "paper envelope and notebook beside him, looking at it "
        "thoughtfully, hands out of frame, simple room",
        "open notebook pages on a rooftop parapet in daytime over a "
        "small Indian town, houses and water tanks behind, no people",
        "ordinary young Indian man in everyday clothes walking alone on "
        "a village road in bright daylight, medium shot, hands out of "
        "frame, trees and fields beside the road",
    ],
    "bakchodi": [
        "ordinary Indian college student in a t-shirt at a hostel desk "
        "in daytime, big stack of books, cup of chai, tired funny "
        "expression",
        "ordinary Indian student in a hoodie standing at a hostel room "
        "door in a corridor in daytime, empty notebook under his arm, "
        "funny pleading expression, hands out of frame",
        "ordinary Indian student asleep with his head on open books at "
        "a hostel desk in daytime, empty chai cup beside him",
        "ordinary Indian college student laughing outside a college "
        "building in bright morning daylight, medium shot, hands out "
        "of frame",
    ],
    # Run #81/#82 jad: RamTech ke paas asal photo raasta tha hi
    # nahi — sirf drawn concept-demo scene, photo_proof hamesha
    # missing, gate kabhi pass ho hi nahi sakta tha. Ab RamTech
    # bhi per-line asal photo (snap jaisa proof + vision gate).
    "ramtech": [
        "ordinary Indian shop owner in a plain shirt standing "
        "behind his small shop counter in daytime, shelves of "
        "goods behind him, looking at his phone with a worried "
        "expression, hands out of frame",
        "ordinary Indian customer in everyday clothes standing "
        "outside a small Indian shop in daytime, hands out of frame, "
        "shop shutter and street behind",
        "ordinary Indian shop owner smiling at his shop counter "
        "in daytime, phone lying on the counter with a blank screen, "
        "happy customer beside the counter, shelves behind",
        "small Indian shop front in bright daylight with a "
        "customer walking in, plain signboard without any "
        "writing, street and parked scooter beside, no close faces",
    ],
}


LINE_SCENES["snap"] = LINE_SCENES["bakchodi"]


def line_prompt(kind, idx, line=None, diversity=None, context=None):
    _strict_nonempty_str(kind, "kind")
    if kind not in LINE_SCENES:
        raise ValueError("unknown line scene kind")
    _strict_int(idx, "idx")
    scenes = LINE_SCENES[kind]
    locks = {
        "song": ("same adult Indian man every time: medium-brown skin, "
                 "short black hair, neat stubble; any recurring woman same "
                 "face, hair and clothes"),
        "shayari": "same adult Indian man, consistent face/clothing",
        "bakchodi": ("same adult Indian college student whenever he appears: "
                     "medium-brown skin, short black hair, consistent face "
                     "and clothing"),
        "ramtech": ("same adult Indian shop owner whenever he appears: "
                    "medium-brown skin, short black hair, consistent "
                    "face and clothing"),
    }
    locks["snap"] = locks["bakchodi"]
    # WP2c: scene cycle ke saath deterministic composition/camera/light
    # variation — 4 ke baad wahi prompt repeat nahi hoga
    cycle = idx // len(scenes)
    _comp = ("medium shot at eye level",
             "medium shot, subject centred",
             "close shot at eye level",
             "medium shot, slightly high angle")
    _cam = ("phone camera", "DSLR camera",
            "compact camera", "film camera")
    _light = ("soft morning light", "bright midday light",
              "warm late-afternoon light", "even daylight")
    # Composition recipe suffix ki authority hai; variation mein
    # sirf camera/light ghumega (dohra composition prompt phulata
    # tha, 900 seema tootti thi).
    variation = (f"{_cam[cycle % len(_cam)]}, "
                 f"{_light[(cycle // len(_cam))
                            % len(_light)]}")
    from scene_director import direct as _direct_scene
    _script_scene = (_direct_scene(kind, line, context=context)
                     if isinstance(line, str) else None)
    scene = scenes[idx % len(scenes)]
    if _script_scene:
        # Script-grounded scene: line ke shabdon se hi jagah/vyakti/mood.
        scene = _script_scene
    elif kind == "song":
        scene = scene.replace("plain t-shirt", "plain charcoal t-shirt")
        scene = scene.replace("everyday clothes", "plain charcoal t-shirt")
    elif kind == "shayari":
        scene = scene.replace("dark kurta", "blue buttoned shirt and jeans")
    elif kind == "bakchodi":
        scene = scene.replace("in a t-shirt", "in a navy hoodie")
        scene = scene.replace("in a hoodie", "in a navy hoodie")

    visual_context = ""
    if line is not None:
        if not isinstance(line, str) or not line.strip() or len(line) > 2000:
            raise ValueError("line must be non-empty text up to 2000 characters")
        # Run #79: lyric line jyon-ki-tyon photo prompt mein jaati thi —
        # banned shabd (cartoon/painting/sketch...) lyric mein ho toh teen
        # attempt crash. Ab line bhi sanitize hoti hai, gate sakht rehta hai.
        _safe_line = sanitize_banned_style(line.strip())
        # "words na likho" guard suffix mein pakka hai; yahan dohra
        # nahi (prompt lambai seema). Lambi line ka pehla hissa hi
        # visual meaning ke liye kaafi hai (caption poori line dikhata hai).
        visual_context = f". Scene meaning: {_safe_line[:120]}"
    # B2 + run78 jad: diversity setting prompt mein asal mein
    # aani chahiye, warna ledger signature reserve hota hai par
    # photo wahi fixed scene ki banti hai. Fixed scene ka
    # location/wardrobe suffix se takrata tha ("river steps" +
    # "hostel corridor"), isliye diversity ho toh fixed scene
    # ki jagah sirf subject+pose (bina jagah/outfit) rakho aur
    # ek hi Scene setting (location/wardrobe/prop) authority
    # bane; composition/light picks se shuru hokar per-line
    # ghumein, taaki har line alag bhi ho.
    _div_suffix = ""
    if isinstance(diversity, dict) and isinstance(
            diversity.get("picks"), dict):
        _picks = diversity["picks"]
        _comps = ("medium shot at eye level", "close shot at eye level",
                  "medium shot from the side",
                  "medium shot, slightly high angle",
                  "wide shot with subject left of frame",
                  "medium shot, subject centred")
        _lights = ("soft morning light", "bright midday light",
                   "warm late-afternoon light", "even daylight",
                   "overcast soft light")
        _base = str(diversity.get("seed_salt") or "")
        _off = sum(_base.encode()) if _base else 0
        _comp0 = (_comps.index(_picks["composition"])
                  if _picks.get("composition") in _comps else _off)
        _light0 = (_lights.index(_picks["light"])
                   if _picks.get("light") in _lights else _off)
        _framing = (
            f"Line framing: {_comps[(idx + _comp0) % len(_comps)]}, "
            f"{_lights[(idx * 2 + _light0) % len(_lights)]}")
        _setting = [_picks.get(k) for k in
                    ("location", "wardrobe", "prop")]
        if all(isinstance(v, str) and v.strip() for v in _setting) \
                and _script_scene is None:
            _subjects = {
                "song": "ordinary young Indian man",
                "shayari": "ordinary young Indian man",
                "bakchodi": "ordinary Indian college student",
                "snap": "ordinary Indian college student",
                "ramtech": "ordinary Indian shop owner",
            }
            _poses = {
                "song": ("writing in a notebook, absorbed in thought",
                         "looking at a paper envelope on the desk, "
                         "hopeful expression, hands out of frame",
                         "looking away thoughtfully, humming to himself",
                         "walking slowly, lost in thought"),
                "shayari": ("sitting alone, sad face looking away, "
                            "hands out of frame",
                            "sitting alone, looking down sadly, "
                            "hands out of frame",
                            "standing alone, looking at the ground, "
                            "thoughtful expression, hands out of frame",
                            "wet eyes, looking away, hands out of frame"),
                "bakchodi": ("tired funny expression, slumped shoulders, "
                             "hands out of frame",
                             "pleading funny expression, hands out of frame",
                             "asleep with his head resting on folded arms",
                             "laughing, hands out of frame"),
            }
            _poses["snap"] = _poses["bakchodi"]
            _poses["ramtech"] = (
                "standing behind his shop counter looking at a "
                "phone, worried expression, hands out of frame",
                "standing outside his shop looking at the street, "
                "worried expression, hands out of frame",
                "smiling at the counter, phone resting on the counter",
                "welcoming a customer into his shop, hopeful "
                "expression, hands out of frame")
            scene = (f"{_subjects[kind]} "
                     f"{_poses[kind][idx % len(_poses[kind])]}")
            # variation ka composition/light framing se takrayega;
            # diversity raaste par sirf camera rakho.
            variation = _cam[(cycle // len(_comp)) % len(_cam)]
            _div_suffix = (
                f". Scene setting: {_setting[0].strip()}, wearing "
                f"{_setting[1].strip()}, {_setting[2].strip()}. "
                f"{_framing}; keep the scene location and clothing "
                "exactly as in the Scene setting, do not add "
                "another place or outfit")
        elif _script_scene is not None:
            variation = _cam[(cycle // len(_comp)) % len(_cam)]
            _div_suffix = f". {_framing}"
        else:
            _div_suffix = (
                f". {_framing}; keep the scene location and "
                "clothing exactly as described above, do not add "
                "another place or outfit")
    elif isinstance(diversity, dict) and diversity.get("prompt_suffix"):
        _div_suffix = ". " + str(diversity["prompt_suffix"])
    _out = _ensure_real_photo_prompt(
        scene + ", " + variation + ", " + locks[kind]
        + _div_suffix + visual_context + ". "
        + _quality_recipes.recipe_photo_suffix(kind=kind))
    # Anatomy jad (run96): pose "hands out of frame" ke saath style ka
    # "natural five-finger hands" model ko haath banane par majboor
    # karta tha -> fused fingers wali photo. Aise prompt mein haath
    # saaf out-of-frame maango.
    if "hands out of frame" in _out.lower():
        _out = _out.replace(
            "natural five-finger hands, ", "hands out of frame, ")
    from real_photo_rules import subject_lock_missing
    _miss = subject_lock_missing(_out)
    if _miss:
        raise ValueError(
            "line_prompt subject lock missing (" + kind + "): "
            + ", ".join(_miss))
    return _out


ACE_SPACE = "https://ace-music-ace-step-v1-5.hf.space"


def current_lyrics(env=None, *, allow_legacy_sample=False):
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        raise TypeError("env must be a mapping or None")

    raw = env.get("ACE_LYRICS")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        # Weekly factory purana gaana dobara nahi gayega; legacy sample
        # sirf explicit labelled raaste par.
        return list(LYRICS) if allow_legacy_sample is True else []
    if not isinstance(raw, str):
        raise TypeError("ACE_LYRICS must be a string")

    lines = []
    for part in raw.replace("|", "\n").splitlines():
        cleaned = _clean_text(part, 2000)
        if cleaned:
            lines.append(cleaned)
    if not lines:
        raise ValueError("ACE_LYRICS produced no non-empty lyric lines")
    return lines


# C3 (24 Dec): pronunciation ka EK hi sach song_factory mein hai —
# yahan doosri copy nahi, wahi map + wahi cap.
import song_factory as _sf
_PRONUNCIATION = _sf.LINE_PRONUNCIATION
_WORD_PRONUNCIATION = _sf.WORD_PRONUNCIATION

def _quota_photo_routes(job):
    """Quota gate ka faisla (item quota_route/quota_switched_from)
    photo runner padhe: (pasandeeda, band-list). Ledger naam
    cloudflare_flux -> runner naam cloudflare."""
    job = job if isinstance(job, dict) else {}
    _map = {"cloudflare_flux": "cloudflare", "cloudflare": "cloudflare",
            "agnes": "agnes", "pixabay": "pixabay"}
    pref = _map.get(str(job.get("quota_route") or "").strip().lower())
    banned = _map.get(
        str(job.get("quota_switched_from") or "").strip().lower())
    return pref, ([banned] if banned and banned != pref else [])


def ace_lyrics_pronunciation(lines):
    if lines is None:
        return []
    if not isinstance(lines, list):
        raise TypeError("lines must be a list of strings")

    out = []
    for line in lines:
        if not isinstance(line, str):
            raise TypeError("each lyric line must be a string")
        # 4th trial B7: exact lyrics chup-chaap kat jate the
        # (681-char line 109 char bankar gayi). Cap paar = saaf
        # wajah ke saath rukho, truncation kabhi nahi.
        if len(line.strip()) > _sf.ACE_MAX_LINE_LEN:
            raise ValueError(
                "lyric line cap se lambi hai — exact "
                "lyrics kaat kar nahi bheje jayenge, line chhoti "
                "karke dobara do")
        if any(len(w) > _sf.ACE_MAX_WORD_LEN for w in line.split()):
            raise ValueError(
                "lyric shabd cap se lamba hai — exact "
                "lyrics kaat kar nahi bheje jayenge")
        line = _clean_text(line, _sf.ACE_MAX_LINE_LEN)
        if not line:
            continue
        if _sf.is_section_header(line):
            # Section tag arrange() normalize karega; shabd-map
            # is par nahi lagega.
            out.append(line)
            continue
        key = line.strip().lower().rstrip(",")
        if key in _PRONUNCIATION:
            out.append(_PRONUNCIATION[key])
            continue
        words = []
        for word in line.split():
            # Input-pipe (28 Dec): sirf ,. strip hota tha —
            # "dil" / hai? / (mohabbat) Roman hi ACE tak jaata
            # tha. Saara kinara-punctuation hata kar map dekho.
            base = word.lower().strip("\",.!?;:()[]{}'’")
            if base in _WORD_PRONUNCIATION:
                words.append(_WORD_PRONUNCIATION[base])
            else:
                words.append(_clean_text(word, _sf.ACE_MAX_WORD_LEN))
        out.append(" ".join(words))
    return out

def _ace_int(value, name, low, high):
    """ACE int: asal int ya digit-string (env hamesha string hoti
    hai — ace-song.yml ACE_BPM/ACE_DURATION input dete hi payload
    TypeError se phat jata tha). Bool/float/anjaan string reject."""
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    return _strict_int(value, name, low, high)


def ace_payload(lyrics_lines, bpm=None, duration=None, style=None,
                env=None, *, chorus_repeat=False, seed=-1):
    from collections.abc import Mapping

    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        raise TypeError("env must be a Mapping or None")

    if not isinstance(lyrics_lines, list):
        raise TypeError("lyrics_lines must be a list")
    if not lyrics_lines:
        raise ValueError("lyrics_lines must not be empty")

    sung = ace_lyrics_pronunciation(lyrics_lines)
    if not sung:
        raise ValueError("lyrics_lines produced no pronounceable lines")
    _sung_only = [ln for ln in sung
                  if not _sf.is_section_header(ln)]
    if not _sung_only:
        raise ValueError("lyrics_lines produced no pronounceable lines")

    if bpm is None:
        bpm = env.get("ACE_BPM", 84)
        if bpm is None:
            bpm = 84
        else:
            bpm = _ace_int(bpm, "ACE_BPM", 40, 240)
    else:
        bpm = _ace_int(bpm, "bpm", 40, 240)

    if duration is None:
        duration = env.get("ACE_DURATION")
        if duration is None:
            duration = _sf.word_duration_floor(
                _sung_only, chorus_repeat=chorus_repeat is True)
        else:
            duration = _ace_int(duration, "ACE_DURATION", 5, 600)
    else:
        duration = _ace_int(duration, "duration", 5, 600)
    # Guarantee-C (28 Dec): item/env duration shabd-floor se neeche
    # ho toh floor jeetega — pehle sirf default duration bandhi thi,
    # item duration 20 par 80 shabd thoons kar mumbling banti thi.
    # (Run #81/#84: 1.5 shabd/second + line saans, wahi formula.)
    duration = max(duration, _sf.word_duration_floor(
        _sung_only, chorus_repeat=chorus_repeat is True))
    # Input-pipe (28 Dec): floor ke saath ceiling bhi — 21 shabd
    # 300s (ya purana item duration 60) mein phail kar humming/
    # mumbling banta tha, escalation cap sirf fail ke baad aata
    # tha. Dheemi-se-dheemi gayaki ~0.6 shabd/second + line saans
    # se zyada duration input mein nahi jayegi.
    _words = sum(len(ln.split()) for ln in _sung_only)
    _lines_n = len(_sung_only)
    if chorus_repeat is True:
        _words *= 2
        _lines_n *= 2
    _ceiling = max(45, round(_words / 0.6 + _lines_n * 2 + 6))
    duration = min(duration, _ceiling)

    if style is None:
        style = env.get("ACE_STYLE", ACE_STYLE)
        if style is None:
            style = ACE_STYLE
        else:
            style = _strict_nonempty_str(style, "ACE_STYLE")
    else:
        style = _strict_nonempty_str(style, "style")

    if len(style) > 4000:
        raise ValueError(
            "ACE style 4000 akshar se lamba hai — caption seema "
            "512 hai, style chhota karo")
    # Input-pipe (28 Dec): _clean_text(style, 1000) lambi style
    # chup-chaap kaat deta tha; dedupe ke baad woh 512 ke andar
    # aakar kata caption ACE tak jaata tha. Ab poori style saaf
    # hokar dedupe hogi, seema paar par saaf rukegi.
    base_style = _clean_text(style, 4000)
    # Guarantee3-Model (28 Dec): ACE caption ki documented seema 512
    # akshar hai. Frozen recipe 524 akshar thi — aakhiri hissa
    # ("clear Hindi pronunciation...") model tak pahunchta hi nahi
    # tha, aur aadhe phrase base+addition dono mein dohraaye the
    # (dhyaan bant-ta tha). Phrase dedupe karo; phir bhi 512 paar
    # ho toh quota jalane se pehle saaf wajah ke saath ruko —
    # chup-chaap kata caption mumbling ki jad hai.
    _caption = base_style + \
        ", clear Hindi pronunciation, every word clearly sung"
    _seen, _phrases = set(), []
    for _p in _caption.split(","):
        _p = _p.strip()
        if _p and _p.lower() not in _seen:
            _seen.add(_p.lower())
            _phrases.append(_p)
    # Near-duplicate phrase bhi dhyaan baant-ta hai: jo phrase
    # kisi lambe phrase ke andar poora shamil hai ("sparse ...
    # soft guitar" < "... soft guitar only") woh hatao — arth
    # lambe (sakht) phrase mein bacha rehta hai.
    _phrases = [_p for _p in _phrases if not any(
        _q is not _p and len(_q) > len(_p)
        and (" " + _p.lower() + " ") in (" " + _q.lower() + " ")
        for _q in _phrases)]
    _caption = ", ".join(_phrases)
    if len(_caption) > 512:
        raise ValueError(
            f"ACE caption {len(_caption)} akshar hai, documented "
            "seema 512 hai — style chhota karo, kata caption "
            "quota jala kar mumbling dega")
    if isinstance(seed, bool) or not isinstance(seed, int) \
            or not (-1 <= seed <= 2147483647):
        raise ValueError("seed -1 ya 0..2147483647 int hona chahiye")
    if seed == -1:
        # C15: -1 random record-bina tha; ab lyrics+style se pakka
        # seed payload/manifest mein dikhega, wahi job wahi seed.
        seed = __import__("song_factory").deterministic_seed(
            "\n".join(sung), _caption, bpm, duration)

    _lyrics = _sf.arrange(sung, chorus_repeat=chorus_repeat is True)
    # Input-pipe (28 Dec): anjaan Roman shabd legacy/manual
    # raaste par Hinglish hi ACE tak jaata tha (canonical gate
    # wahan tha hi nahi). Payload banne ki jagah hi aakhiri
    # chauki hai: section tag chhod kar lyrics pure Devanagari.
    for _ln in _lyrics.splitlines():
        if _sf.is_section_header(_ln.strip()):
            continue
        if re.search(r"[A-Za-z]", _ln):
            raise ValueError(
                "lyrics mein Roman/Hinglish shabd hain — ACE ko "
                "pure Devanagari hi jayenge; pronunciation map/"
                "approved se Devanagari roop do, quota nahi jalega")
    if len(_lyrics) > 4096:
        raise ValueError(
            f"ACE lyrics {len(_lyrics)} akshar hain, documented "
            "seema 4096 hai — kate shabd quota jala kar mumbling "
            "denge, lyrics chhote karo")
    _payload = {
        "seed": seed,
        "model": "acestep-v15-turbo",
        "thinking": True,
        "vocal_language": "hi",
        "bpm": bpm,
        "steps": 8,
        # Turbo ka documented shift 3.0 hai; GenerationParams ka
        # default 1.0 base/SFT ke liye hai aur turbo par khud
        # sudharta NAHI — Kaggle raaste par ye gayab tha, gaana
        # galat timestep schedule par ban raha tha.
        "shift": 3.0,
        "duration": duration,
        "batch_size": 1,
        "style": _caption,
        "instrumental": False,
        "chorus_repeat": chorus_repeat is True,
        "lyrics": _lyrics,
    }
    _problems = _sf.ace_payload_contract(_payload)
    if _problems:
        raise ValueError("ACE payload contract fail: "
                         + "; ".join(_problems))
    return _payload


def ace_gradio_data(payload):
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")

    for key in ("model", "style", "lyrics"):
        if key not in payload:
            raise ValueError(f"payload missing required field: {key}")
        value = payload[key]
        if not isinstance(value, str):
            raise TypeError(f"payload.{key} must be a string")
        if not value.strip():
            raise ValueError(f"payload.{key} must not be empty")

    model = payload["model"]
    style = payload["style"]
    lyrics = payload["lyrics"]

    bpm = _strict_int(payload.get("bpm"), "bpm", 40, 240)
    steps = _strict_int(payload.get("steps"), "steps", 1, 64)
    duration = _strict_int(payload.get("duration"), "duration", 5, 300)
    batch = _strict_int(payload.get("batch_size"), "batch_size", 1, 16)

    thinking = payload.get("thinking", True)
    if not isinstance(thinking, bool):
        raise TypeError("thinking must be a bool")

    vocal = payload.get("vocal_language", "hi")
    if vocal is None:
        vocal = "hi"
    if not isinstance(vocal, str) or not vocal.strip():
        raise ValueError("vocal_language must be a non-empty string")
    vocal = _clean_text(vocal, 10)

    return [
        model,                     # selected_model
        "custom",                  # generation_mode
        "",                        # simple_query_input
        vocal,                     # simple_vocal_language
        style,                     # Prompt (caption)
        lyrics,                    # Lyrics
        bpm,                       # BPM
        "",                        # Key Signature
        "4",                       # Time Signature
        vocal,                     # Vocal Language
        steps,                     # DiT Inference Steps
        7.0,                       # guidance_scale
        int(payload.get("seed") or -1) < 0,  # Random Seed sirf -1 par
        str(payload.get("seed", -1)),        # Seed (C16: hardcode -1 khatm)
        None,                      # Reference Audio
        duration,                  # Audio Duration (s)
        batch,                     # batch size
        None,                      # Source Audio
        "",                        # Audio Codes
        0.0,                       # repainting_start
        -1,                        # repainting_end
        "Fill the audio semantic mask based on the given conditions:",
        1.0,                       # audio_cover_strength
        "text2music",              # task_type
        False,                     # use_adg
        0.0,                       # cfg_interval_start
        1.0,                       # cfg_interval_end
        # shift payload se (turbo=3.0); galat shift chup-chaap
        # default par nahi girega — payload contract pakdega.
        float(payload.get("shift", 3.0)),
        "ode",                     # Inference Method
        "",                        # Custom Timesteps
        "mp3",                     # Audio Format
        # LM temperature 0.7: documented consistency range
        # 0.7-0.85 ka neeche wala sira — planner har take mein
        # kam bhatkega, diversity seed se aayegi.
        0.7,                       # LM Temperature
        thinking,                  # Thinking
        2.0,                       # LM CFG Scale
        0,                         # LM Top-K
        0.9,                       # LM Top-P
        "NO USER INPUT",           # LM Negative Prompt
        True,                      # use_cot_metas
        # use_cot_caption band: frozen caption LM har take mein
        # dobara likh deta tha (temperature sampling) — freeze
        # asal mein freeze hi nahi tha. Caption hamara pakka,
        # LM sirf blueprint/metas banayega.
        False,                     # use_cot_caption
        True,                      # use_cot_language
        None,                      # gr.State (chhupa input)
        False,                     # constrained_decoding_debug
        True,                      # allow_lm_batch
        False,                     # Get Scores
        False,                     # Get LRC
        0.5,                       # score_scale
        8,                         # lm_batch_chunk_size
        None,                      # track_name
        [],                        # complete_track_classes
        False,                     # parameter_167
        None, None, None, None,    # 4 gr.State (chhupe)
    ]


def _ace_headers(token):
    h = {"Content-Type": "application/json"}
    if token is None:
        return h
    if not _valid_token(token):
        raise ValueError("invalid token format")
    h["Authorization"] = f"Bearer {token.strip()}"
    return h


class AceFnUnresolved(RuntimeError):
    """generation_wrapper fn_index config mein nahi — WAIT/BLOCK,
    invent index (purana 77) kabhi nahi."""


def _ace_fn_index(token, config=None):
    """generation_wrapper ka fn_index /config se; na mile toh
    AceFnUnresolved. config diya ho toh network nahi (test/probe)."""
    import song_factory
    if config is None:
        import urllib.request
        req = urllib.request.Request(ACE_SPACE + "/config",
                                     headers=_ace_headers(token))
        data = _urlopen_capped(req, 30, 2 * 1024 * 1024)
        config = json.loads(data.decode("utf-8", "replace"))
    index = song_factory.resolve_ace_fn_index(config)
    if index is None:
        raise AceFnUnresolved(
            "generation_wrapper fn_index config mein nahi mila — "
            "WAIT/BLOCK, invent index band")
    return index

def _ace_call(payload, token, env=None):
    """Browser-UI wala queue raasta: queue/join (54 inputs, fn_index,
    session_hash), phir queue/data SSE. Call-API is Space par chhupe
    gr.State inputs ki wajah se sirf 'error: null' deta hai; queue
    raasta asal error message deta hai. Returns output list (55 items:
    0-7 audio, 9 details, 10 status, 11 seed)."""
    import urllib.error
    import urllib.request
    env = _env_dict(env)
    timeout = _clamp_float(env.get("ACE_TIMEOUT"), 900, 30, 3600)
    session = uuid.uuid4().hex
    join_body = json.dumps({
        "data": ace_gradio_data(payload),
        "fn_index": _ace_fn_index(token),
        "session_hash": session,
    }).encode("utf-8")
    req = urllib.request.Request(
        ACE_SPACE + "/gradio_api/queue/join", data=join_body,
        headers=_ace_headers(token))
    try:
        data = _urlopen_capped(req, 60, 1024 * 1024)
        resp = json.loads(data.decode("utf-8", "replace"))
        if not isinstance(resp, dict) or not resp.get("event_id"):
            raise RuntimeError("queue/join response missing event_id")
    except urllib.error.HTTPError as e:
        body = _read_capped(e, 4096).decode("utf-8", "replace")
        raise RuntimeError(f"queue/join HTTP {e.code}: "
                           f"{_scrub_secrets(body)[:600]}")
    req = urllib.request.Request(
        ACE_SPACE + f"/gradio_api/queue/data?session_hash={session}",
        headers=_ace_headers(token))
    seen = []
    total_bytes = 0
    try:
        opener = _bounded_opener()
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        body = _read_capped(e, 4096).decode("utf-8", "replace")
        raise RuntimeError(f"queue/data HTTP {e.code}: "
                           f"{_scrub_secrets(body)[:600]}")
    try:
        while True:
            raw = r.readline()
            if not raw:
                break
            total_bytes += len(raw)
            if total_bytes > 100 * 1024 * 1024:
                raise RuntimeError("queue stream too large")
            if len(raw) > 2 * 1024 * 1024:
                raise RuntimeError("queue stream line too large")
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            try:
                msg = json.loads(line[5:])
            except Exception:
                continue
            if not isinstance(msg, dict):
                continue
            kind = msg.get("msg")
            if kind in ("estimation", "process_starts", "progress", "log"):
                seen.append(_scrub_secrets(json.dumps(msg))[:240])
                if len(seen) > 8:
                    seen = seen[-8:]
            elif kind == "process_completed":
                out = msg.get("output")
                if not isinstance(out, dict):
                    out = {}
                if out.get("error"):
                    err = _scrub_secrets(out["error"])[:1100]
                    q = " ; ".join(seen[-4:])[:600]
                    raise RuntimeError(
                        f"Space error: {err} | queue: {q}")
                data_list = out.get("data")
                if not isinstance(data_list, list):
                    raise RuntimeError("Space returned no output list")
                return data_list
            elif kind == "close_stream":
                break
    finally:
        try:
            r.close()
        except Exception:
            pass  # C49:CLEANUP
    q = " ; ".join(seen[-4:])[:800]
    raise RuntimeError(
        "queue stream bina process_completed band hua | "
        f"queue: {_scrub_secrets(q)}")


def is_audio_bytes(data):
    """Asal audio hai ya error page? MP3 (ID3/frame-sync), WAV, OGG,
    FLAC magic + kam-se-kam 10KB (60s gaana isse kahin bada hota hai).
    Bina iske Space ka error HTML .mp3 bankar 'done' ho sakta tha."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        return False
    data = bytes(data)
    if len(data) < 10000:
        return False
    return (data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3",
            b"\xff\xf2") or data[:4] == b"RIFF" and data[8:12] == b"WAVE"
            or data[:4] == b"OggS" or data[:4] == b"fLaC")


def is_audio_file(path):
    try:
        with open(path, "rb") as f:
            head = f.read(16)
        return os.path.getsize(path) >= 10000 and is_audio_bytes(
            head + b"\x00" * 10000)
    except OSError:
        return False


def ace_submit(payload, out_dir, env=None):
    """HF Space route. ACE_ENABLED=true ke bina dry-run, network nahi.
    Token ho toh token ke saath; bina token sirf tab jab
    ACE_ANONYMOUS=true saaf taur par set ho (ZeroGPU anonymous quota).
    Asal call par audio download karke out_dir mein save hota hai;
    fail ho toh job file mein exact error, jhootha 'submitted' nahi."""
    env = _env_dict(env)
    os.makedirs(out_dir, exist_ok=True)
    job = {"route": "hf-space ACE-Music/Ace-Step-v1.5 /generation_wrapper",
           "payload": payload, "status": "dry-run"}
    token = env.get("HF_TOKEN")
    anonymous = str(env.get("ACE_ANONYMOUS") or "").strip().lower() == "true"
    if env.get("ACE_ENABLED") == "true" and (token or anonymous):
        job["auth"] = "hf-token" if token else "anonymous"
        try:
            returns = _ace_call(payload, token, env=env)
            job["generation_status"] = (returns[10]
                                        if len(returns) > 10 else None)
            job["seed"] = returns[11] if len(returns) > 11 else None
            job["generation_details"] = (
                _scrub_secrets(returns[9])[:2000]
                if len(returns) > 9 and isinstance(returns[9], str)
                else None)
            audio = next((a for a in returns[:8]
                          if isinstance(a, dict) and (a.get("url")
                                                      or a.get("path"))),
                         None)
            if not audio:
                raise RuntimeError(
                    "Space ne complete kiya par audio khaali: "
                    f"status={job['generation_status']!r}")
            url = _resolve_audio_url(audio)
            ext = _audio_extension(audio)
            dest = os.path.join(out_dir, "ace-song" + ext)
            req = urllib.request.Request(url, headers=_ace_headers(token))
            data = _urlopen_capped(req, 180, 100 * 1024 * 1024)
            if not is_audio_bytes(data):
                raise RuntimeError(
                    f"download asal audio nahi hai ({len(data)} bytes, "
                    f"shuruaat {data[:40]!r}) — gaana nahi bana")
            _atomic_write_bytes(dest, data)
            job.update(status="audio-ready", audio_file=dest,
                       audio_bytes=os.path.getsize(dest))
        except Exception as e:
            job.update(status="error",
                       error=_scrub_secrets(
                           f"{type(e).__name__}: {e}")[:1600])
    path = os.path.join(out_dir, "ace-song-job.json")
    job_bytes = json.dumps(job, ensure_ascii=False, indent=2).encode("utf-8")
    _atomic_write_bytes(path, job_bytes)
    return job


# 17 FrameWala format (weekly_queue.FRAMEWALA_FORMATS) — har format
# ki apni lines, apna render template (neeche _framewala_template).
# Sirf naam ka farak nahi: lines, pixel edit aur composition teeno
# format ke hisaab se badalte hain (Rishabh 16 Dec 13:22 shikayat:
# "har baar sirf before/after reel").
FRAMEWALA_FORMAT_LINES = {
    "portrait_grade": ["Portrait mein naya glow",
                       "Skin tone aur rang, dono perfect",
                       "Grade se chehra khil gaya",
                       "Apni photo bhejo, reel banao"],
    "bicycle_crop": ["Crop galat, photo kamzor",
                     "Frame tight karo, subject hero",
                     "Sahi crop, poora farak",
                     "Apni photo bhejo, reel banao"],
    "architecture_perspective": ["Building tedhi dikh rahi hai",
                                 "Perspective seedha karo",
                                 "Linein seedhi, photo pro",
                                 "Apni photo bhejo, reel banao"],
    "night_market_low_light": ["Andhere mein photo kho gayi",
                               "Roshni uthao, rang jagao",
                               "Night market phir chamka",
                               "Apni photo bhejo, reel banao"],
    "monsoon_bw": ["Baarish ke rang, ek taraf",
                   "Black and white ka jaadu",
                   "Monsoon ab film jaisa",
                   "Apni photo bhejo, reel banao"],
    "sprinter_panning": ["Daudta khiladi, background ruka",
                         "Panning se speed dikhti hai",
                         "Subject saaf, hawa tez",
                         "Apni photo bhejo, reel banao"],
    "macro_marigold": ["Genda phool, paas se dekho",
                       "Har pankhudi saaf dikhi",
                       "Macro detail ka kamaal",
                       "Apni photo bhejo, reel banao"],
    "narmada_panorama": ["Nadi ka kinara, chauda frame",
                         "Panorama mein poora nazara",
                         "Ek frame, lambi kahani",
                         "Apni photo bhejo, reel banao"],
    "thali_white_balance": ["Thali peeli pad gayi hai",
                            "White balance theek karo",
                            "Khaana ab asal rang mein",
                            "Apni photo bhejo, reel banao"],
    "bhopal_hdr": ["Aasmaan safed, zameen kaali",
                   "HDR se dono sambhle",
                   "Har hissa saaf dikha",
                   "Apni photo bhejo, reel banao"],
    "bee_falls_nd": ["Jharna ruk-ruk ke beh raha",
                     "ND filter, lamba exposure",
                     "Paani resham jaisa hua",
                     "Apni photo bhejo, reel banao"],
    "hanle_milky_way": ["Hanle ka aasmaan, taare bhare",
                        "Milky Way saaf nikli",
                        "Andhera bhi bolta hai",
                        "Apni photo bhejo, reel banao"],
    "potter_flash": ["Kumhaar andhere mein khoya",
                     "Side flash se roshni aayi",
                     "Mitti ke haath chamke",
                     "Apni photo bhejo, reel banao"],
    "cpl_glass_bangles": ["Choodiyon par chamak zyada",
                          "CPL ghumao, reflection gaya",
                          "Kaanch ke rang saaf hue",
                          "Apni photo bhejo, reel banao"],
    "aperture_old_delhi": ["Purani Dilli ki gali",
                           "Aperture khula, peeche dhundla",
                           "Subject alag khada dikha",
                           "Apni photo bhejo, reel banao"],
    "kite_silhouette": ["Patang aasmaan mein chhoti",
                        "Silhouette se aakar bada",
                        "Kaala aakar, rangin aasmaan",
                        "Apni photo bhejo, reel banao"],
    "ai_before_after": ["Ye thi raw photo",
                        "Ye hai edited wali",
                        "Farak sirf ek edit ka",
                        "Apni photo bhejo, reel banao"],
}

# Har format ka apna render template-id (composition + overlay).
# split-wipe sirf ai_before_after ka hai — baaki sab alag.
FRAMEWALA_TEMPLATES = {
    "portrait_grade": "grade_sliders",
    "bicycle_crop": "crop_guides",
    "architecture_perspective": "straighten_guides",
    "night_market_low_light": "exposure_lift_meter",
    "monsoon_bw": "diagonal_bw_split",
    "sprinter_panning": "panning_speed_lines",
    "macro_marigold": "magnifier_detail",
    "narmada_panorama": "panorama_letterbox",
    "thali_white_balance": "temperature_slider",
    "bhopal_hdr": "hdr_histogram",
    "bee_falls_nd": "nd_long_exposure",
    "hanle_milky_way": "milky_way_contrast",
    "potter_flash": "flash_burst",
    "cpl_glass_bangles": "polarizer_dial",
    "aperture_old_delhi": "bokeh_aperture",
    "kite_silhouette": "silhouette_horizon",
    "ai_before_after": "split_wipe",
}

# Run #70 jad: editing photo prompt har format ke liye same generic
# "real-life photograph for photo editing lesson" tha — Hanle Milky Way
# par kameenay ka galat subject banta tha aur visual gate fail hota tha.
# Ab har format ka apna asli scene/subject prompt hai.
FRAMEWALA_FORMAT_SCENES = {
    "portrait_grade": (
        "a real portrait photograph of a smiling young Indian woman "
        "in soft window light, natural skin texture, plain warm "
        "background, face clearly visible"),
    "bicycle_crop": (
        "a real street photograph of a parked bicycle beside a "
        "colourful wall, full bicycle in frame, natural daylight, "
        "simple background"),
    "architecture_perspective": (
        "a real architectural photograph of a modern building from "
        "street level, strong vertical lines, clear sky, whole "
        "facade visible"),
    "night_market_low_light": (
        "a real night-market photograph of Indian street food stalls "
        "glowing with warm lights and vendors, dark evening sky, "
        "colourful produce and lanterns"),
    "monsoon_bw": (
        "a real monsoon street photograph of rain falling on a wet "
        "Indian lane with a person holding an umbrella and "
        "monsoon trees, strong contrast"),
    "sprinter_panning": (
        "a real sports photograph of a sprinting athlete on a running "
        "track, side view, sharp runner against motion-blurred track "
        "and stands"),
    "macro_marigold": (
        "a real macro photograph of orange marigold flowers with "
        "dew drops, petals filling the frame, soft green bokeh "
        "background"),
    "narmada_panorama": (
        "a real wide landscape photograph of the Narmada river with "
        "rocky riverbank, distant hills and open sky, panoramic view"),
    "thali_white_balance": (
        "a real overhead food photograph of a steel Indian thali with "
        "roti, dal, sabzi and rice on a wooden table, natural colours"),
    "bhopal_hdr": (
        "a real cityscape photograph of Bhopal at golden hour with a "
        "mosque dome and buildings under a bright sky with clouds, "
        "balanced light on land and sky"),
    "bee_falls_nd": (
        "a real landscape photograph of Bee Falls waterfall "
        "cascading down rocks surrounded by green forest, silky "
        "long-exposure water, daylight"),
    "hanle_milky_way": (
        "a real night-sky landscape photograph at Hanle, Ladakh: the "
        "Milky Way galaxy arch bright and clear across a dense "
        "star-filled sky above a dark mountain horizon and empty "
        "desert foreground, no people"),
    "potter_flash": (
        "a real photograph of an Indian potter shaping a clay pot on "
        "a spinning wheel in a dim workshop, hands and wet clay "
        "clearly lit by warm side light"),
    "cpl_glass_bangles": (
        "a real close-up photograph of colourful glass bangles on a "
        "woman's wrist in daylight, bright reflections and "
        "transparent glass colours"),
    "aperture_old_delhi": (
        "a real street photograph of a busy Old Delhi lane with "
        "shopfronts and a person in the foreground, soft blurred "
        "background, warm daylight"),
    "kite_silhouette": (
        "a real sunset photograph of a paper kite flying high in a "
        "warm orange sky above rooftops, silhouette of a person "
        "flying the kite"),
    "ai_before_after": (
        "a real photograph of a scenic Indian travel scene with "
        "clear subject, natural light and detail"),
}


# ------------------------------------------------- hook + duration (21 Dec)
# Approval jaanch: kisi reel mein hook nahi tha (audience rukti
# nahi), reel 11-15s ki thi (25s chahiye), caption mein LLM meta
# (Length/Shot/Script) ghus raha tha. Hook pehli spoken line hai
# (owner lyrics/shayari lines kabhi nahi badalti — wahan hook
# sirf overlay banner hai), script 6 line tak badhta hai aur
# render segment hold se kul ~25s pakka karta hai.
HOOK_POOLS = {
    "bakchodi": ("Ruko, ye wala scene tumne bhi jiya hoga",
                 "Aakhiri line tak ruko, punch wahi hai",
                 "Ye galti tum bhi karte ho, sach batao",
                 "Pehle hasna mat, aakhir mein samjhoge"),
    "ramtech": ("Customer ja raha hai, wajah ye hai",
                "Dukaan hai par Google par dikhte nahi?",
                "Ek tap aur order seedha phone par",
                "Ye chhoti galti roz paisa kha rahi hai"),
    "editing": ("Photo wahi, farak dekh kar hairaan rahoge",
                "Edit se pehle ye ek cheez dekho",
                "Aakhiri frame tak ruko, farak wahi dikhega",
                "Raw photo ko pro banana itna aasaan hai"),
    "shayari": ("रुको, ये लफ़्ज़ तुम्हारे लिए हैं",
                "आख़िरी मिसरा दिल छू जाएगा",
                "ये बात सिर्फ़ महसूस करने की है"),
}
_BEAT_POOLS = {
    "bakchodi": ("Dost bola tension mat le, khud gayab ho gaya",
                 "Plan pakka tha, neend ne dhokha de diya",
                 "Sabko laga main serious hoon, main acting mein tha",
                 "Aakhir mein hasi hi bachi, wahi kaafi hai"),
    "ramtech": ("Menu, timing aur order, sab ek jagah saaf",
                "Customer ko call ghumana nahi padta",
                "Demo pehle dekho, pasand aaye tabhi aage badho",
                "Chhota setup, roz ka kaam aasaan"),
    "editing": ("Rang, roshni aur crop, teeno sambhal gaye",
                "Photo ab phone par bhi pro lagti hai",
                "Farak chhota nahi, saaf dikhai deta hai",
                "Ek edit aur poori photo badal gayi"),
    "shayari": ("वक़्त ने हर ज़ख़्म पर मरहम रखा है",
                "इंतज़ार में भी एक सुकून छुपा है",
                "दिल अब भी उसी मोड़ पर खड़ा है",
                "मंज़िल दूर है, पर हौसला साथ है"),
}
_META_LINE_RE = None


def _is_meta_line(line):
    """LLM meta/prompt line hai? (Length/Shot/Script/HOOK/time)"""
    import re as _re
    t = str(line or "").strip(" -*#`")
    if not t:
        return True
    if _re.fullmatch(r"\**\s*(hook|body|cta|intro|outro|ending|"
                     r"setup|punchline|payoff|scene\s*\d*|shot\s*\d*)"
                     r"\s*\**\s*:?", t, _re.IGNORECASE):
        return True
    # Markdown headings jaise "Hook Line", "Beech (The Proof & Process)",
    # "Visuals (Har line ke sath...)" — ye bolne ki line nahi hain.
    if _re.fullmatch(
            r"\**\s*(?:\d+[.)]\s*)?(hook|body|cta|intro|outro|"
            r"ending|setup|punchline|payoff|scene|shot|beech|middle|"
            r"visuals?|audio(?:\s*/\s*voiceover)?|voiceover|"
            r"script|heading|title|reel\s+script)\b"
            r"(?:\s*\([^)]*\))?\s*\**\s*:?", t, _re.IGNORECASE):
        return True
    # B23: "Chalo aaj kuch naya karte hain" asal dialogue hai,
    # meta nahi. Sirf intro-wala "chalo/theek hai" + script/reel
    # shabd ho tab meta.
    if _re.match(r"^(here is|here's|this (script|reel)|sure|"
                 r"certainly|y?le lo|ye?h?\s*(?:lo|lijiye|liye|li?jiye))\b",
                 t, _re.IGNORECASE):
        return True
    if _re.match(r"^(chalo|theek hai|bilkul)\b[^:]{0,40}"
                 r"\b(script|reel|shuru karte hain)\s*:?\s*$",
                 t, _re.IGNORECASE):
        return True
    # "Length:** 30 seconds", "Shot 1:** ...", "Script & ...",
    # "Topic: ...", "Visual prompt: ..." — label wala meta
    if _re.match(r"^\**\s*(reel\s*)?(length|duration|topic|mood|"
                 r"camera|tone|cta|format|visual(\s*prompt)?|"
                 r"prompt|hook|audio|music|scene|setting|style|"
                 r"caption|hashtags?|description|intro|outro|"
                 r"ending|body|shot\s*\d+|line\s*\d+|script"
                 r"(\s*&[^:]*)?|voiceover|text\s*overlay|"
                 r"on[- ]screen(\s*text)?)\b[^:]{0,30}[:*]",
                 t, _re.IGNORECASE):
        return True
    if _re.match(r"^\[?\d{1,2}:\d{2}\b", t):
        return True
    return False


_AUDIO_LABEL_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\*{0,2}\s*"
    r"(audio(?:\s*/\s*voiceover|\s*/\s*voice\s*over)?|"
    r"voiceover|voice\s*over|narration|dialogue|cta)"
    r"\b\s*\*{0,2}\s*:\s*\*{0,2}\s*(.*)$",
    re.IGNORECASE)


def _clean_spoken_value(val):
    v = str(val or "").strip()
    v = re.sub(r"^\s*[-*•]\s*", "", v)
    v = v.replace("**", "").strip()
    v = v.strip("*_` ").strip()
    if len(v) >= 2 and v[0] in '\"“”' and v[-1] in '\"“”':
        v = v[1:-1].strip()
    return v.strip("*_` ").strip()


def _looks_like_direction(val, label):
    """Audio/Voiceover label ke andar delivery direction (spoken nahi)."""
    low = str(val or "").lower()
    if any(q in low for q in ('"', '“', '”')):
        return False
    markers = ("tone", "delivery", "naram", "polite", "muskurahat",
               "voice", "energy", "pause", "warm", "calm", "friendly",
               "soft", "dheere", "tez", "awaaz", "bolne", "padhne",
               "ke sath", "ke saath")
    hits = sum(1 for m in markers if m in low)
    _lbl = str(label or "").lower()
    _combined = "/" in _lbl or "voiceover" in _lbl
    if hits >= 2 and len(low.split()) <= 18:
        return True
    return _combined and hits >= 1 and len(low.split()) <= 18


def clean_script_lines(text, hook_text=None):
    """LLM script text -> saaf spoken lines (meta kabhi nahi).

    Run #70 jad: Markdown script mein **Audio:**/**Audio/Voiceover:** asal
    spoken lines hoti hain aur **Visual:**/**Visuals:** meta. Pehle sirf
    Visual lines bach jaati thi aur Audio lines gayab ho jati thi. Ab
    pehle explicit Audio/Voiceover labels se spoken lines nikalte hain;
    labels na hon toh purana line-wise safai fallback.
    Run #74b: dono raaste sanitize_caption_lines() se guzarte hain.
    """
    raw_text = str(text or "")
    audio_lines = []
    for raw in raw_text.splitlines():
        m = _AUDIO_LABEL_RE.match(raw)
        if not m:
            continue
        label, value = m.group(1), _clean_spoken_value(m.group(2))
        if not value or _is_meta_line(value):
            continue
        if _looks_like_direction(value, label):
            continue
        audio_lines.append(value)
    if audio_lines:
        return sanitize_caption_lines(audio_lines, hook_text=hook_text)
    out = []
    for raw in raw_text.splitlines():
        t = raw.strip(" -*#`")
        t = re.sub(r"^\[?\d{1,2}:\d{2}(\s*[-–]+\s*\d{1,2}:\d{2})?"
                   r"\]?\s*", "", t).strip(" :*#-")
        t = t.replace("**", "").strip()
        if not t or _is_meta_line(t):
            continue
        # Numbered visual-direction bullets ("1. Ek real-life photo ...")
        # bolne ki line nahi hain — LLM script plan se aati hain.
        _low = t.lower()
        if (re.match(r"^\d+[.)]\s*", t)
                and any(k in _low for k in (
                    "real-life photo", "real life photo", "visual",
                    "photo ek", "screen par", "shot"))):
            continue
        out.append(t)
    return sanitize_caption_lines(out, hook_text=hook_text)


_CAPTION_META_PREFIX_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\*{0,2}\s*"
    r"(?:visuals?|audio(?:\s*/\s*voiceover)?|voice\s*over|voiceover|"
    r"narration|prompt|image\s*prompt|photo\s*prompt|scene|"
    r"situation(?:\s*description)?|hook|format|tone|delivery|"
    r"camera|lighting|duration|note|caption|cta|label|stage)"
    r"\s*\*{0,2}\s*:\s*",
    re.IGNORECASE)


def sanitize_caption_lines(lines, hook_text=None):
    """Caption mein SIRF boli jaane wali lines — hook/prompt/meta kabhi nahi.

    Run #74: hook video ke pehle 2 second ke visual/awaaz mein hota hai,
    caption mein nahi. Meta/prompt/situation/label prefixes aur markdown
    bilkul strip kiye jate hain.
    """
    hook_norm = re.sub(r"\s+", " ", str(hook_text or "")).strip().lower()
    cleaned = []
    for raw in (lines or []):
        if not isinstance(raw, str):
            continue
        t = raw.strip()
        if not t:
            continue
        t = re.sub(r"^\[?\d{1,2}:\d{2}(\s*[-–]+\s*\d{1,2}:\d{2})?\]?\s*",
                   "", t).strip()
        _pm = _CAPTION_META_PREFIX_RE.match(t)
        if _pm:
            _lbl = _pm.group(0).lower()
            if any(k in _lbl for k in ("visual", "prompt", "scene",
                                        "situation", "camera",
                                        "lighting", "duration",
                                        "format", "tone", "delivery",
                                        "note", "label", "stage",
                                        "hook")):
                continue
            t = t[_pm.end():].strip()
            if not t:
                continue
        t = _clean_spoken_value(t)
        if not t or _is_meta_line(t):
            continue
        low = re.sub(r"\s+", " ", t).strip().lower()
        if hook_norm and low == hook_norm:
            continue
        cleaned.append(t)
    return cleaned


def _seed_pick(pool, job, salt):
    seed = int(hashlib.sha256(
        f"{job.get('id') or ''}|{job.get('novelty_variation') or 0}"
        f"|{job.get('topic') or ''}|{salt}".encode("utf-8")
    ).hexdigest()[:8], 16)
    return pool[seed % len(pool)]


def ensure_hook_and_beats(lines, job, spoken=True):
    """Hook pehli line + kul 6 line (25s ki neev). Owner lines
    par spoken=False — lines jyon ki tyon, hook sirf overlay."""
    kind = job.get("kind")
    lines = [str(x).strip() for x in (lines or []) if str(x).strip()]
    pool = HOOK_POOLS.get(kind)
    if not pool or kind == "song":
        return lines
    hook = _seed_pick(pool, job, "hook")
    job["hook_text"] = hook
    if not spoken:
        return lines
    lines = sanitize_caption_lines(lines)
    if lines and lines[0].lower() == hook.lower():
        body = lines
    else:
        body = [hook] + [x for x in lines
                         if x.lower() != hook.lower()]
    beats = _BEAT_POOLS.get(kind) or ()
    i = 0
    while len(body) < 6 and beats:
        cand = beats[(int(hashlib.sha256(
            f"{job.get('id') or ''}|{job.get('novelty_variation') or 0}"
            f"|{job.get('topic') or ''}".encode()).hexdigest()[:4], 16)
            + i) % len(beats)]
        i += 1
        if cand not in body:
            # CTA aakhiri rahe: beat usse pehle ghusao
            if kind == "editing" and len(body) >= 2:
                body.insert(len(body) - 1, cand)
            else:
                body.append(cand)
        if i > 12:
            break
    return body[:7]


def stretch_durations(durations, kind, target=25.0):
    """Segment hold badha kar kul ~25s (gaana apni lay par).
    Awaaz nahi khichti — visual hold badhta hai, motion chalta
    rehta hai. Har segment 7s se zyada nahi."""
    durs = [float(d) for d in durations]
    if kind == "song" or not durs:
        return durs
    xfade = 0.30
    total = sum(durs) - xfade * (len(durs) - 1)
    if total >= target - 0.5:
        return durs
    need = target - total
    room = [max(0.0, 7.0 - d) for d in durs]
    if sum(room) <= 0:
        return durs
    add = min(need, sum(room))
    for i in range(len(durs)):
        durs[i] = round(durs[i] + add * room[i] / sum(room), 3)
    return durs



class _ScriptBlocked(RuntimeError):
    """Jaan-boojh kar blocked script (90-din repeat / Roman shayari):
    fallback pool se chup-chaap nahi badlega. Provider ka apna
    RuntimeError isse alag hai — woh fallback_reason ke saath
    local fallback par jayega (24 Dec jad: pehle except RuntimeError
    dono ko ek maan kar provider fail par bhi crash karta tha)."""


def script_lines(job, history=None, hook=None):
    """history/hook milein toh dynamic engine dedupe + rotation ke
    saath script banata hai (generation queue se aata hai); na milein
    toh purana raasta. Hook line script ki pehli line pakki.

    Batch-6 merge: draft ki strict jaanch barkarar, par asal
    generation/fallback raasta wapas (draft mein gayab tha) aur
    diye gaye lines par cap/dedupe NAHI — poori lyrics, duplicates
    samet, order mein (Defect 5)."""
    if not isinstance(job, dict):
        raise TypeError("job must be a dict")
    kind = job.get("kind")
    if not isinstance(kind, str) or kind not in KNOWN_KINDS:
        raise ValueError("unknown job kind")
    if history is not None:
        if not isinstance(history, list) or not all(
                isinstance(h, str) for h in history):
            raise TypeError("history must be a list of strings or None")
    if hook is not None and not isinstance(hook, str):
        raise TypeError("hook must be a string or None")
    if job.get("channel") == "snap":
        # SnapBakchod plan: visual mode/comedy engine alag,
        # last-60 script/visual/audio no-repeat.
        import snap_engine
        plan = snap_engine.pick_plan(
            job.get("snap_history"), seed=job.get("id", ""),
            kind=kind, topic=job.get("topic", "") or "")
        job["snap_plan"] = plan
        if not job.get("topic"):
            job["topic"] = (
                f"SnapBakchod {plan['comedy_engine']} comedy, "
                f"visual {plan['visual_mode']}, hook {plan['hook']}")
    raw_lines = job.get("lines")
    if raw_lines:
        if not isinstance(raw_lines, list):
            raise TypeError("lines must be a list of strings")
        lines = []
        for line in raw_lines:
            if not isinstance(line, str):
                raise TypeError("each line must be a string")
            cleaned = line.strip()
            if not cleaned:
                raise ValueError("lines must not contain empty strings")
            lines.append(cleaned)
        # Owner ke shabd kabhi nahi badalte — hook sirf overlay
        return ensure_hook_and_beats(lines, job, spoken=False), \
            "rishabh-ke-shabd"
    if kind == "editing" and job.get("format") in FRAMEWALA_FORMAT_LINES:
        # 16 Dec quality shikayat ki jad: weekly_queue ka 17-format
        # rotation renderer tak aata tha, par yahan framewala_variety
        # pick topic overwrite kar deta tha — photo kisi aur vishay
        # ki banti thi aur lines bhi before/after wali aa jati thi,
        # isliye har reel ek jaisi lagti thi. Format wala job ab
        # apna topic + apni format-lines rakhega; variety pick sirf
        # bina-format wale purane editing job ke liye hai.
        fmt = job["format"]
        lines = list(FRAMEWALA_FORMAT_LINES[fmt])
        _cta = ("Apni photo bhejo, reel banao",
                "Photo bhejo, aisa edit pao",
                "Try karo, farak khud dekho")
        _seed = hashlib.sha256(
            str(job.get("id") or fmt).encode("utf-8")).hexdigest()
        lines[-1] = _cta[int(_seed[:4], 16) % len(_cta)]
        return ensure_hook_and_beats(lines, job), \
            f"framewala-format:{fmt}"
    if kind == "editing":
        # FrameWala variety: har reel unique style/effect/thumbnail/
        # song/reference, history se repeat band (dedupe).
        import framewala_variety
        hist = list(job.get("variety_history") or []) + list(history or [])
        pick = framewala_variety.pick_next(
            hist, seed=job.get("id", ""),
            effect_ledger=job.get("effect_ledger"))
        job["variety"] = pick
        job["topic"] = (f"FrameWala {pick['label']} editing, "
                        f"effect {pick['effect']}, reference "
                        f"{pick['reference']}, song {pick['song_mood']}")
    try:
        from dynamic_prompt_engine import generate
        # Run #81 jad: kind engine tak jata hi nahi tha, prompt
        # Hinglish maangta tha, Roman shayari par yahan crash
        # hokar poori snap reel ruk jaati thi. Ab kind jata hai
        # (Devanagari prompt + correction retry engine mein) aur
        # phir bhi Roman/repeat aaye toh crash nahi — wajah
        # record karke varied Devanagari fallback (history-aware,
        # repeat band) chalega. Gate dheela nahi: Roman line
        # aage kabhi nahi jayegi.
        _q_research = None
        _q_dirs = job.get("quality_directives")
        _q_clean = []
        if isinstance(_q_dirs, list):
            _q_clean = [str(_x).strip()[:220] for _x in _q_dirs[:5]
                        if isinstance(_x, str) and str(_x).strip()]
        # 30 Dec jad: quality_next_action banta tha par padhta koi
        # nahi tha (kagazi learning). Ab woh bhi script directive
        # bankar prompt tak jayega.
        _q_next = job.get("quality_next_action")
        if isinstance(_q_next, str) and _q_next.strip():
            _q_next_txt = ("Agla kadam (views/owner seekh): "
                           + _q_next.strip()[:160])
            if _q_next_txt not in _q_clean:
                _q_clean = (_q_clean + [_q_next_txt])[:6]
        if _q_clean:
            _q_research = {"directives": _q_clean}
        _g_kw = {"history": history, "hook": hook, "kind": kind}
        # Style pehchan wiring (30 Dec): weekly_queue job par
        # style family/tareeka/caption chipkata tha, generation
        # padhta hi nahi tha — ab script prompt tak asal mein jata hai.
        _style = {k: job.get(k) for k in (
            "style_family", "style_family_tareeka",
            "style_template_rules", "style_caption_tareeka")
            if isinstance(job.get(k), str) and job.get(k).strip()}
        if _style:
            _g_kw["style"] = _style
        if _q_research:
            _g_kw["research"] = _q_research
        g = generate(job.get("channel"), job.get("topic") or "",
                     **_g_kw)
        if g.get("repeat_90d"):
            job["script_fallback_reason"] = (
                "prompt 90-din repeat — varied local fallback")
            raise _ScriptBlocked("prompt 90-din repeat hai")
        text = g.get("script") or ""
        lines = clean_script_lines(text)[:6]
        if kind == "shayari" and len(lines) >= 3 and not all(
                any("\u0900" <= c <= "\u097f" for c in _x)
                for _x in lines):
            job["script_fallback_reason"] = (
                "roman-shayari: LLM ne Roman shayari di, "
                "Devanagari fallback chalega")
            raise _ScriptBlocked(
                "shayari Roman mili — Devanagari fallback")
        if len(lines) >= 3:
            if g.get("llm_error"):
                job["script_fallback_reason"] = str(
                    g["llm_error"])[:300]
                job["script_source_label"] = "local-fallback"
            return ensure_hook_and_beats(lines, job), \
                g.get("source", "dynamic-engine")
        job["script_fallback_reason"] = (
            f"dynamic-engine se {len(lines)} line mili, 3 chahiye")
    except _ScriptBlocked as _sb:
        # Run #81: blocked script = generation crash tha. Ab
        # wajah record hai, neeche wala varied fallback chalega
        # (shayari pool history-aware hai, repeat phir bhi band;
        # pool khatm ho toh wahan saaf blocked milega).
        if not job.get("script_fallback_reason"):
            job["script_fallback_reason"] = str(_sb)[:300]
    except Exception as _se:
        job["script_fallback_reason"] = (
            f"{type(_se).__name__}: {_se}")[:300]
    job["script_source_label"] = "local-fallback"
    if kind == "editing":
        pick = job.get("variety")
        if not pick:
            import framewala_variety
            pick = framewala_variety.pick_next(
                job.get("variety_history"), seed=job.get("id", ""),
                effect_ledger=job.get("effect_ledger"))
            job["variety"] = pick
        return ensure_hook_and_beats(list(pick["lines"]), job), \
            f"framewala-variety:{pick['style']}"
    # 16 Dec: fallback mein purani di hui shayari kabhi nahi —
    # topic par nayi line, warna wahi reel baar-baar banti thi.
    _topic = str(job.get("topic") or "dil ki baat").strip()
    if kind == "shayari":
        # ChatGPT Generation Fix: wahi 4 line repeat band. Topic/job/
        # history se varied chunaav; saare combination history mein
        # hon toh blocked (purani shayari nayi bankar nahi jayegi).
        _pools = (
            ("दिल कुछ कहना चाहता है आज फिर से",
             "रात भर जागी एक अधूरी बात रही",
             "मन में छुपा है एक पुराना सवाल",
             "गुज़रा हूँ जिससे खुद को पाया वहाँ"),
            ("लफ़्ज़ छोटे हैं, एहसास गहरा है",
             "ख़ामोशी ने वो कहा जो ज़ुबान ना कह सकी",
             "हर दर्द ने एक नया सबक दिया है",
             "आँखें बोलती हैं, लफ़्ज़ थक जाते हैं"),
            ("जो बीत गया वो सबक बन गया",
             "वक़्त ने हर ज़ख़्म पर मरहम रखा है",
             "दूरियाँ भी कभी मोहब्बत होती हैं",
             "इंतज़ार में भी एक सुकून छुपा है"),
            ("आज फिर खुद से मुलाक़ात हुई है",
             "कल फिर नई सुबह, नई आस होगी",
             "दिल अब भी उसी मोड़ पर खड़ा है",
             "मंज़िल दूर है, पर हौसला साथ है"),
        )
        _hist = " \n ".join(history or []).lower()
        _seed = int(hashlib.sha256(
            f"{job.get('id') or ''}|{_topic}|{len(history or [])}"
            .encode("utf-8")).hexdigest()[:8], 16)
        _combos = []
        for _a in range(4):
            for _b in range(4):
                for _c in range(4):
                    for _d in range(4):
                        _combos.append((_pools[0][_a], _pools[1][_b],
                                        _pools[2][_c], _pools[3][_d]))
        for _i in range(len(_combos)):
            _cand = _combos[(_seed + _i) % len(_combos)]
            if not any(_l.lower() in _hist for _l in _cand):
                return ensure_hook_and_beats(list(_cand), job), \
                    "local-fallback-varied"
        raise RuntimeError(
            "shayari fallback blocked: fresh shayari nahi mili, "
            "purani repeat band — naya topic/history chahiye")
    if kind in ("ramtech", "bakchodi"):
        # Run68 jad: fixed fallback har retry par wahi script ->
        # voiceover duplicate sim=1.0, retry badal hi nahi sakta tha.
        # Topic+nv seed se varied pools; history takraav par agli
        # combination, sab exhaust toh blocked (repeat band).
        _nv = job.get("novelty_variation") or 0
        if kind == "ramtech":
            _occ = str(job.get("occupation") or "business").strip()
            _svc = str(job.get("service") or "website").strip()
            _pools = (
                (f"{_occ} hai, {_svc} abhi nahi?",
                 f"{_topic} — customer pehle phone par dekhta hai",
                 "Online nahi toh customer dusri dukaan gaya",
                 f"{_occ} ke liye {_svc} aaj hi shuru karo"),
                (f"Customer {_occ} ko Google par dhoondhta hai",
                 f"{_svc} bina bharosa kaise banega",
                 "Demo pehle dekho, paisa baad mein",
                 "RamTech Labs — pehla kadam aaj"),
                (f"{_topic} ka hal phone mein hai",
                 f"{_occ} ki pehchan ab online bhi ho",
                 f"{_svc} live matlab customer seedha aap tak",
                 "Chhota business, badi pehchan — RamTech"),
                ("WhatsApp par order, website par bharosa",
                 f"{_occ} wala kaam ab digital bhi",
                 f"{_svc} se customer khud aayega",
                 "Aaj demo dekho, kal customer badhao"),
                (f"{_occ} ka kaam achha, par online dikhta nahi",
                 "Customer pehle review padhta hai",
                 f"{_svc} matlab bharosa pehle din se",
                 "RamTech ke saath online shuruaat karo"),
                ("Purana customer bhi phone par hai",
                 f"{_topic} mein peeche rehna mehnga padega",
                 "Ek link bhejo, poora kaam dikhao",
                 "Demo free hai, faisla aapka hai"),
            )
        else:
            _pools = (
                ("Exam kal hai, syllabus aaj khula hai",
                 "Notes dost ke, neend meri gayab hai",
                 "Padhai kam, confidence full hai",
                 "Result jo bhi ho, bakchodi pakki hai"),
                (f"{_topic} — ye scene sabke saath hua hai",
                 "Ghar wale bole, padhai kab hogi",
                 "Phone bola, ek reel aur dekh lo",
                 "Kal se pakka, ye roz ka jhooth hai"),
                ("Hostel ki raat, maggi ka saath",
                 "Dost bola, assignment bhej de",
                 "Teacher ne dekha, sab chup ho gaye",
                 "Student life hai, tension free nahi"),
                ("Pocket khaali, plan full hai",
                 "Mummy ka phone, awaaz dheemi ho gayi",
                 "Dost hasa, main bhi has diya",
                 "Yehi toh asli student kahani hai"),
                ("Subah ki class, neend abhi baaki hai",
                 "Attendance kam, bahane zyada hain",
                 "Canteen mein plan, library mein neend",
                 "Degree milegi, yaadein pakki hain"),
                ("Dost ki bike, petrol mera gaya",
                 "Group study matlab sirf chai",
                 "Sir ne poochha, sab neeche dekha",
                 "Student life mein ye roz hota hai"),
            )
        # Teen-fix 22 Dec: sirf 4/6 fixed script the — pool istemal
        # hote hi har naya fallback purane se takrata tha, retry
        # (novelty_variation rotation) bhi wahi script deta tha.
        # Ab shayari jaisa per-line-position mix-combo: har position
        # ke saare option (6^4=1296 combo), seed id|topic|nv taaki
        # retry asal mein naya script de. History kasauti sakht
        # barkarar: combo ki koi line history mein ho toh skip;
        # sab exhaust toh blocked, repeat kabhi nahi.
        _hist = " \n ".join(history or []).lower()
        _seed = int(hashlib.sha256(
            f"{job.get('id') or ''}|{_topic}|{int(_nv or 0)}"
            .encode("utf-8")).hexdigest()[:8], 16)
        _opts = [tuple(_p[_pos] for _p in _pools) for _pos in range(4)]
        _combos = [(_a, _b, _c, _d) for _a in _opts[0]
                   for _b in _opts[1] for _c in _opts[2]
                   for _d in _opts[3]]
        for _i in range(len(_combos)):
            _cand = _combos[(_seed + _i) % len(_combos)]
            if len(set(_cand)) != len(_cand):
                continue
            if not any(_l.lower() in _hist for _l in _cand):
                return ensure_hook_and_beats(list(_cand), job), \
                    "local-fallback-varied"
        raise RuntimeError(
            f"{kind} fallback blocked: fresh script nahi mili, "
            "purani repeat band")
    fall = {
        "song": list(LYRICS),
        "bakchodi": ["Exam kal hai, syllabus aaj khula hai",
                     "Notes dost ke, neend meri gayab hai",
                     "Padhai kam, confidence full hai",
                     "Result jo bhi ho, bakchodi pakki hai"],
        "editing": ["Ye thi raw photo", "Ye hai edited wali",
                    "Farak sirf ek click ka hai",
                    "Apni photo bhejo, reel banao"],
        "ramtech": ["Dukaan hai, website nahi?",
                    "Customer Google par dhoondhta hai",
                    "Site live, demo dekho",
                    "RamTech Labs — pehla kadam aaj"],
    }
    if kind == "song":
        return fall[kind], "local-fallback"
    return ensure_hook_and_beats(fall[kind], job), "local-fallback"


# ---------------------------------------------------------------- timing
def line_duration(line):
    """Pace: shabd zyada toh samay zyada — sar-sar nahi, hold bhi mile."""
    text = _clean_text(line, 500)
    words = [w for w in text.split() if w]
    n = min(len(words), 64)
    return round(min(max(2.8, 0.45 * n + 0.9), 30.0), 2)


def _has_dangerous_chars(text):
    """Bidi/zero-width (ZWJ chhodkar)/lone-surrogate/control hai?"""
    for ch in text:
        o = ord(ch)
        if o == 0x200D:            # ZWJ allowed (Devanagari conjunct)
            continue
        if 0x200B <= o <= 0x200F or 0x202A <= o <= 0x202E \
                or 0x2066 <= o <= 0x2069 or 0xD800 <= o <= 0xDFFF \
                or o < 0x20 or 0x7F <= o <= 0x9F:
            return True
    return False


def _looks_like_secret(text):
    return bool(
        re.search(r"(?i)(api[_-]?key|secret|token|password|passwd)"
                  r"\s*[=:]", text)
        or re.search(r"\b(sk-[A-Za-z0-9]{10,}|gsk_[A-Za-z0-9]{10,})\b",
                     text))


def _safe_line_repr(line):
    """Reasons mein line; secret-like ho toh kabhi echo nahi."""
    return "[redacted]" if _looks_like_secret(line) else repr(line)


def word_timings(line, duration, voice_start=None, voice_dur=None):
    if not isinstance(line, str):
        raise TypeError("line must be a string")
    text = line.strip()
    if not text:
        return []

    dur = _strict_float(duration, "duration", low=0.0)
    if dur <= 0:
        raise ValueError("duration must be positive")

    words = text.split()[:80]
    if not words:
        return []

    if (voice_start is None) != (voice_dur is None):
        raise ValueError("voice_start and voice_dur must be provided together")

    if voice_start is not None:
        vs = _strict_float(voice_start, "voice_start", low=0.0)
        vd = _strict_float(voice_dur, "voice_dur", low=0.0,
                            exclude_zero=True)
        # Fail-closed: voice window duration ke andar hi. Asal caller
        # dur = max(2.8, VOICE_LEAD+voice+pause) banata hai, isliye
        # asal render par ye kabhi nahi lagega; lage toh dur hisaab
        # galat hai, gate dheela mat karo.
        if vs + vd > dur:
            raise ValueError("voice_start + voice_dur exceeds duration")
        weights = [min(2, len(word)) for word in words]
        total_w = sum(weights)
        out, acc = [], 0
        for word, weight in zip(words, weights):
            start = vs + vd * acc / total_w
            acc += weight
            end = vs + vd * acc / total_w
            out.append({
                "word": word,
                "start": round(start, 3),
                "end": round(end, 3),
            })
        return out

    step = (dur * 0.72) / len(words)
    out = []
    for i, word in enumerate(words):
        start = 0.25 + i * step
        end = dur if i + 1 == len(words) else 0.25 + (i + 1) * step
        out.append({
            "word": word,
            "start": round(start, 3),
            "end": round(end, 3),
        })
    return out


# ---------------------------------------------------------------- layout
def _has_devanagari(text):
    return any("\u0900" <= c <= "\u097f" for c in str(text or ""))


def _caption_font_path(kind, text=None):
    # Devanagari caption par Devanagari font hi — SERIF/SANS par
    # square (tofu) aata tha (21 Dec Approval jaanch, 2 reel)
    if _has_devanagari(text):
        return DEVANAGARI
    return SERIF if kind in ("song", "shayari") else SANS


def _font(kind, size, text=None):
    from PIL import ImageFont
    size = _strict_int(size, "font size")
    return ImageFont.truetype(_caption_font_path(kind, text), size)


# Caption ki pehli row hamesha yahi se shuru hoti hai — 1-row wali
# line bhi, 2-row wali bhi. Pehle block bottom-anchor tha
# (y = safe_y1 - line_h*rows), isliye 1-row line neeche aur 2-row
# line ki pehli row upar padti thi: font upar-neeche hota dikhta
# tha (Rishabh 16 Dec 13:22). Ab ek seedhi baseline pakki hai.
CAPTION_Y0 = 1344


def _caption_rows_max(size):
    """CAPTION_Y0 se safe_y1 tak is size par kitni row aa sakti hain."""
    line_h = max(1, int(size * 1.32))
    return max(1, (SAFE["y1"] - CAPTION_Y0) // line_h)


def _split_word_chunks(word, probe, font, max_w):
    """Ek akela shabd max_w se chauda ho toh tukdo mein kaato.

    Sirf aakhri raasta hai (font 24 tak ghata kar bhi na fit ho):
    crash/overflow se behtar hai caption tukdo mein dikhe. Har
    tukda apne asal shabd ka word_index rakhta hai, taaki
    word-timing usi shabd ke samay par lage.
    """
    chunks, cur = [], ""
    for ch in word:
        trial = cur + ch
        if cur and probe.textlength(trial, font=font) > max_w:
            chunks.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        chunks.append(cur)
    return chunks or [word]


def _caption_tokens(words, probe, font, max_w, allow_split):
    """[(text, word_index, width)] ya None agar koi shabd na fit ho."""
    tokens = []
    for wi, word in enumerate(words):
        ww = probe.textlength(word, font=font)
        if ww <= max_w:
            tokens.append((word, wi, ww))
        elif allow_split:
            for chunk in _split_word_chunks(word, probe, font, max_w):
                tokens.append((chunk, wi,
                               probe.textlength(chunk, font=font)))
        else:
            return None
    return tokens


def _caption_rows(tokens, space, max_w):
    rows, cur, cur_w = [], [], 0.0
    for tok in tokens:
        add = tok[2] if not cur else cur_w + space + tok[2]
        if cur and add > max_w:
            rows.append((cur, cur_w))
            cur, cur_w = [tok], tok[2]
        else:
            cur.append(tok)
            cur_w = add
    if cur:
        rows.append((cur, cur_w))
    return rows


def caption_size_for(lines, kind):
    """Poori reel ke liye EK font size — sabse lambi line ke hisaab
    se sabse bada size jisme har line safe zone ke andar fit ho.

    Guarantee-B 28 Dec: pehle <=2 row ki shart thi aur 30 se neeche
    size jaata hi nahi tha — lambi line par 30 return hota tha,
    layout safe zone se bahar jaata tha aur quality gate har
    regen par wahi wajah dohrata tha. Ab font chhota hota hai
    (24 tak) aur row badhti hai (CAPTION_Y0..safe_y1 ke andar
    jitni aayein). Usse bhi lambi line par 24 return hoga aur
    _fit_layout us line ko akele aur chhota/split karke fit
    karega — crash kabhi nahi.
    """
    from PIL import Image, ImageDraw
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    max_w = SAFE["x1"] - SAFE["x0"] - 40
    clean = [_clean_text(ln, 300).split() for ln in (lines or [])
             if isinstance(ln, str)]
    clean = [w for w in clean if w] or [[""]]
    for size in range(82, 23, -3):
        font = _font(kind, size, " ".join(
            ln for ln in (lines or []) if isinstance(ln, str)))
        space = probe.textlength(" ", font=font)
        ok = True
        for words in clean:
            tokens = _caption_tokens(words, probe, font, max_w,
                                     allow_split=False)
            if tokens is None or len(_caption_rows(
                    tokens, space, max_w)) > _caption_rows_max(size):
                ok = False
                break
        if ok:
            return size
    return 24


def layout_line(line, kind, size=None):
    rows, size = _fit_layout(line, kind, size=size)
    return rows, size


def layout_boxes(line, kind):
    rows, _ = layout_line(line, kind)
    return [b for row in rows for b in row]


def boxes_in_safe_zone(boxes):
    """Khaali list / nakli size (negative/NaN/bool) kabhi safe nahi."""
    if not isinstance(boxes, list) or not boxes:
        return False
    for b in boxes:
        if not isinstance(b, dict):
            return False
        try:
            x, y, w, h = b["x"], b["y"], b["w"], b["h"]
        except KeyError:
            return False
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) for v in (x, y, w, h)):
            return False
        if w <= 0 or h <= 0:
            return False
        if x < SAFE["x0"] or y < SAFE["y0"] or x + w > SAFE["x1"] \
                or y + h > SAFE["y1"]:
            return False
    return True


# ------------------------------------------------------------- backgrounds
def _scrim(img):
    """Neeche dark gradient (text legibility) + upar halka, vignette."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img).astype(np.float32)
    yy = np.linspace(0, 1, H)[:, None]
    dark = np.clip((yy - 0.52) / 0.48, 0, 1) ** 1.4 * 0.82
    top = np.clip((0.20 - yy) / 0.20, 0, 1) * 0.45
    factor = (1 - np.maximum(dark, top))[:, :, None]
    xx = np.linspace(-1, 1, W)[None, :]
    vig = 1 - 0.22 * np.clip(xx ** 2 + (yy * 2 - 1) ** 2 - 0.55, 0, 1)
    a = a * factor * vig[:, :, None]
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def _hero_variants(hero_path, n, start=0, scrim=True):
    """Ek hero photo se per-line alag crop/pan/grade variants."""
    from PIL import Image, ImageEnhance
    if not _safe_image_file(hero_path):
        raise OSError("unsafe image source")
    try:
        Image.MAX_IMAGE_PIXELS = 90_000_000
    except Exception:
        pass  # C49:OPTIONAL-FEATURE
    src = Image.open(hero_path).convert("RGB")
    # neeche ka route-logo/watermark crop — frame mein nahi aana chahiye
    src = src.crop((0, 0, src.width, int(src.height * 0.94)))
    crops = [(0.00, 0.00, 1.00), (0.07, 0.03, 0.86),
             (0.00, 0.08, 0.88), (0.10, 0.00, 0.84)]
    grades = [(1.00, 1.05), (1.06, 1.12), (0.94, 1.00), (1.03, 1.15)]
    temps = [(1.03, 1.00, 0.95), (1.00, 0.99, 1.03),
             (0.96, 0.98, 1.06), (1.05, 1.00, 0.93)]
    out = []
    for j in range(n):
        i = start + j
        fx, fy, fz = crops[i % len(crops)]
        cw, ch = src.width * fz, src.height * fz
        # Guarantee-B: square (Agnes 1024x1024) photo ko portrait
        # frame mein stretch nahi karna — cover-crop W:H aspect
        # par hoga. Portrait asal photo par hisaab jyon ka tyon.
        _aspect = W / H
        if cw / ch > _aspect:
            cw = ch * _aspect
        else:
            ch = cw / _aspect
        _x = min(src.width * fx, max(0.0, src.width - cw))
        _y = min(src.height * fy, max(0.0, src.height - ch))
        box = (int(_x), int(_y), int(_x + cw), int(_y + ch))
        img = src.crop(box).resize((W, H), Image.LANCZOS)
        bright, color = grades[i % len(grades)]
        import numpy as np
        mean = float(np.asarray(img.convert("L")).mean())
        if mean < 85:
            bright *= 1.38
            color *= 1.22
            img = ImageEnhance.Contrast(img).enhance(1.18)
        img = ImageEnhance.Brightness(img).enhance(bright)
        img = ImageEnhance.Color(img).enhance(color)
        img = ImageEnhance.Contrast(img).enhance(1.04)
        img = ImageEnhance.Sharpness(img).enhance(1.35)
        r, g, b = img.split()
        tr, tg, tb = temps[i % len(temps)]
        img = Image.merge("RGB", (r.point(lambda v: min(255, int(v * tr))),
                                  g.point(lambda v: min(255, int(v * tg))),
                                  b.point(lambda v: min(255, int(v * tb)))))
        out.append(_scrim(img) if scrim else img)
    return out


def _gradient(top, bottom):
    import numpy as np
    from PIL import Image
    t = np.linspace(0, 1, H)[:, None, None]
    a = np.array(top, float)[None, None, :] * (1 - t) \
        + np.array(bottom, float)[None, None, :] * t
    return Image.fromarray(np.repeat(a, W, axis=1).astype("uint8"))


def _rr(d, box, r, **kw):
    d.rounded_rectangle(box, radius=r, **kw)


def _text(d, xy, s, size, fill, font_path=SANS_R, anchor=None):
    from PIL import ImageFont
    d.text(xy, s, font=ImageFont.truetype(font_path, size), fill=fill,
           anchor=anchor)


def ramtech_scene(idx, total, concept_demo=False, seed=""):
    """Motion-graphics shop + phone website scene (painting BAN hai).
    Har line par alag element highlight hota hai. concept_demo=True
    par screen par saaf "CONCEPT DEMO" label lagta hai — asal
    screenshot ka jhootha daava kabhi nahi.

    Run #60: seed diya ho toh palette/layout/deco seed se badalta
    hai — pehle har RamTech concept-demo reel ka scene ek jaisa
    tha, isliye doosre job ke per-line fingerprint se media
    novelty par pakka takraav hota tha. Khaali seed = purana
    legacy scene jyon ka tyon (byte-identical)."""
    from PIL import Image, ImageDraw
    seed_text = str(seed or "").strip()
    # Legacy defaults — khaali seed par yahi sab chalega.
    top, bottom = (6, 18, 44), (10, 44, 84)
    dot_step, dot_off = 90, 60
    glow1 = (-260, 240, 340, 840, (0, 190, 220, 42))
    glow2 = (780, 820, 1260, 1300, (255, 150, 40, 22))
    awning = ((235, 84, 60), (250, 240, 225))
    shop_fill, shop_dx, shop_dy = (16, 34, 66), 0, 0
    sign_fill = (255, 176, 32)
    sign_text_c = (30, 20, 0)
    px, py, pw, ph = 470, 380, 470, 820
    phone_tint = (246, 249, 252)
    header_fill = (0, 150, 160)
    order_fill = (255, 122, 26)
    jar_cols = [(255, 170, 60), (90, 200, 160), (240, 110, 130),
                (110, 150, 255), (255, 220, 90), (170, 120, 255)]
    tiles = [(255, 170, 60), (90, 200, 160), (240, 110, 130),
             (110, 150, 255)]
    tile_shape = "ellipse"
    price_base, price_step = 199, 150
    cards_x, cards_y, card_w = 70, 830, 375
    card_fill = (13, 32, 64, 235)
    card_text_c = (255, 255, 255)
    card_sub_c = (180, 205, 240)
    card_outline_c = (70, 110, 165)
    accents = [(0, 190, 220), (255, 176, 32), (80, 220, 140)]
    label_box, label_fill = (60, 250, 470, 330), (255, 176, 32, 240)
    label_text_c = (24, 18, 8)
    deco = []
    if seed_text:
        import random
        rng = random.Random(hashlib.sha256(
            seed_text.encode("utf-8")).hexdigest())
        # Palette: luminance bhi alag, sirf hue nahi — warna
        # dhash (grayscale) par scene wahi ka wahi dikhta tha.
        (top, bottom, header_fill, sign_fill, label_rgb,
         order_fill, awning, card_rgb) = rng.choice([
            ((6, 18, 44), (10, 44, 84), (0, 150, 160),
             (255, 176, 32), (255, 176, 32), (255, 122, 26),
             ((235, 84, 60), (250, 240, 225)), (13, 32, 64)),
            ((48, 8, 36), (110, 26, 64), (190, 40, 90),
             (255, 214, 90), (120, 230, 200), (40, 170, 90),
             ((255, 190, 60), (90, 30, 80)), (58, 16, 48)),
            ((4, 42, 36), (12, 104, 78), (230, 120, 30),
             (140, 240, 190), (255, 200, 70), (210, 50, 60),
             ((30, 160, 120), (250, 245, 220)), (8, 52, 44)),
            ((40, 30, 6), (116, 88, 20), (30, 110, 190),
             (255, 240, 200), (255, 150, 80), (30, 150, 110),
             ((200, 90, 30), (255, 235, 190)), (62, 48, 14)),
            ((26, 10, 58), (76, 36, 128), (180, 110, 10),
             (170, 220, 255), (255, 120, 170), (40, 190, 190),
             ((140, 80, 230), (245, 240, 255)), (38, 20, 74)),
            ((12, 36, 70), (84, 140, 190), (200, 60, 50),
             (255, 220, 120), (160, 255, 190), (240, 140, 30),
             ((40, 120, 210), (255, 255, 255)), (20, 52, 92)),
            ((54, 54, 60), (122, 122, 130), (20, 160, 150),
             (255, 190, 60), (255, 220, 90), (220, 70, 50),
             ((90, 90, 100), (240, 240, 240)), (66, 66, 74)),
            ((70, 22, 8), (150, 66, 26), (40, 140, 80),
             (255, 230, 170), (140, 220, 255), (190, 40, 90),
             ((240, 150, 60), (120, 50, 20)), (84, 36, 18)),
        ])
        label_fill = label_rgb + (240,)
        card_fill = card_rgb + (235,)
        shop_fill = card_rgb
        dot_step = rng.choice([70, 90, 110])
        dot_off = rng.choice([30, 60])
        glow1 = rng.choice([
            (-260, 240, 340, 840, (0, 190, 220, 42)),
            (-320, 60, 280, 660, (255, 220, 120, 52)),
            (-180, 520, 420, 1120, (150, 255, 190, 44)),
            (-300, 900, 300, 1500, (255, 150, 200, 46))])
        glow2 = rng.choice([
            (780, 820, 1260, 1300, (255, 150, 40, 22)),
            (720, 120, 1220, 620, (140, 220, 255, 40)),
            (820, 1150, 1320, 1650, (255, 240, 160, 36)),
            (640, 620, 1140, 1120, (190, 170, 255, 38))])
        # Bade deco band/gole: seed ki pehchan background mein
        # saaf dikhe, par text ke neeche hi rahe (pehle bante hain).
        band_y = rng.choice([320, 680, 1040, 1400])
        deco.append(("band", band_y, header_fill + (46,)))
        for _ in range(3):
            cx = rng.choice([80, 300, 540, 780, 980])
            cy = rng.choice([180, 520, 900, 1280, 1620])
            r = rng.choice([90, 140, 190])
            deco.append(("ring", (cx - r, cy - r, cx + r, cy + r),
                         sign_fill + (70,)))
        shop_dx = rng.choice([-30, -10, 15, 40, 65])
        shop_dy = rng.choice([-70, -35, 0, 45, 90])
        px = rng.choice([440, 475, 510, 540])
        py = rng.choice([300, 350, 400, 455])
        pw = rng.choice([455, 485, 515])
        ph = rng.choice([820, 860, 900])
        phone_tint = rng.choice([(246, 249, 252), (252, 246, 232),
                                 (235, 244, 252), (238, 250, 240),
                                 (30, 34, 48), (52, 36, 64)])
        # Element theme flip (run #60): kuch seed par card/
        # dukaan/label/sign light-dark ulta — bade hisse ki
        # luminance badalti hai, text rang saath badalta hai
        # taaki padhna saaf rahe.
        if rng.random() < 0.35:
            card_fill = (242, 240, 234, 242)
            card_text_c = (24, 28, 40)
            card_sub_c = (70, 80, 100)
            card_outline_c = (170, 175, 185)
        if rng.random() < 0.30:
            shop_fill = (238, 232, 220)
        if rng.random() < 0.30:
            label_fill = (24, 26, 38, 245)
            label_text_c = (255, 220, 120)
        if rng.random() < 0.30:
            sign_fill = (30, 34, 52)
            sign_text_c = (255, 214, 110)
        jar_cols = rng.sample(jar_cols, len(jar_cols))
        tiles = rng.sample(tiles, len(tiles))
        tile_shape = rng.choice(["ellipse", "rect", "triangle"])
        price_base = rng.choice([149, 199, 249, 299])
        price_step = rng.choice([100, 150, 200])
        cards_x = rng.choice([45, 70, 95])
        cards_y = rng.choice([760, 820, 880, 940])
        card_w = rng.choice([360, 375, 390])
        accents = rng.sample(
            [(0, 190, 220), (255, 176, 32), (80, 220, 140),
             (255, 120, 170), (170, 140, 255)], 3)
        label_x = rng.choice([45, 60, 80])
        label_y = rng.choice([235, 250, 265])
        label_box = (label_x, label_y, label_x + 410, label_y + 80)
        if px + pw > 985:      # phone frame se bahar na jaye
            px = 985 - pw
        if cards_x + card_w > px - 15:  # card phone na dhaanke
            cards_x = max(30, px - 15 - card_w)
    img = _gradient(top, bottom)
    d = ImageDraw.Draw(img, "RGBA")
    if seed_text:
        # Macro background split (run #60): horizon + side band
        # ki jagah/shade seed se — dhash ke bade hisse badalte
        # hain, sirf chhoti sajawat se distance nahi badhta tha.
        import random as _random
        hrng = _random.Random(hashlib.sha256(
            ("split|" + seed_text).encode("utf-8")).hexdigest())
        horizon = hrng.choice([520, 820, 1120, 1420])
        ground = hrng.choice([(16, 60, 44), (74, 44, 22),
                              (30, 34, 86), (92, 30, 54),
                              (120, 96, 40), (20, 80, 96)])
        d.rectangle([0, horizon, W, H], fill=ground + (185,))
        band_w = hrng.choice([0, 180, 300, 430])
        if band_w:
            band_c = hrng.choice([(255, 226, 160), (160, 220, 255),
                                  (255, 180, 200), (190, 255, 210)])
            if hrng.random() < 0.5:
                d.rectangle([0, 0, band_w, H], fill=band_c + (92,))
            else:
                d.rectangle([W - band_w, 0, W, H],
                            fill=band_c + (92,))
    for gx in range(dot_off, W, dot_step):        # grid dots
        for gy in range(dot_off, H, dot_step):
            d.ellipse([gx, gy, gx + 5, gy + 5], fill=(120, 180, 255, 46))
    d.ellipse(list(glow1[:4]), fill=glow1[4])     # glows
    d.ellipse(list(glow2[:4]), fill=glow2[4])
    for kind_deco, shape, col in deco:
        if kind_deco == "band":
            d.polygon([(0, shape), (W, shape - 260),
                       (W, shape - 60), (0, shape + 200)], fill=col)
        else:
            d.ellipse(list(shape), outline=col, width=10)
    if seed_text:
        # Seed-unique background (run #60): sirf palette badalne
        # se dhash distance nahi badhta tha (macro layout ek
        # jaisa), isliye chaand/baadal, latki light, confetti
        # aur neeche skyline har seed par alag banti hai. Sab
        # shop/phone/card ke PEECHE hai — text saaf rahega.
        import math as _math
        import random as _random
        prng = _random.Random(hashlib.sha256(
            ("bg|" + seed_text).encode("utf-8")).hexdigest())
        moon_x = prng.choice([140, 320, 540, 760, 940])
        moon_y = prng.choice([100, 150, 200])
        moon_r = prng.choice([55, 80, 110])
        moon_c = prng.choice([(255, 226, 140), (240, 244, 255),
                              (255, 190, 150), (190, 240, 220)])
        d.ellipse([moon_x - moon_r, moon_y - moon_r,
                   moon_x + moon_r, moon_y + moon_r],
                  fill=moon_c + (215,))
        for _ in range(4):                    # baadal
            cx = prng.randint(60, W - 60)
            cy = prng.choice([80, 140, 210, 300])
            cs = prng.choice([0.7, 1.0, 1.3])
            cloud_c = prng.choice([(255, 255, 255), (200, 215, 240),
                                   (90, 100, 140)])
            for dx, dy, r in [(-70, 8, 46), (0, -16, 62),
                              (72, 10, 48), (0, 18, 56)]:
                d.ellipse([cx + (dx - r) * cs, cy + (dy - r * 0.62) * cs,
                           cx + (dx + r) * cs, cy + (dy + r * 0.62) * cs],
                          fill=cloud_c + (95,))
        for row in range(2):                  # latki light
            base_y = prng.choice([300, 380, 460]) + row * 90
            phase = prng.uniform(0, 6.28)
            sag = prng.choice([36, 54, 72])
            for lx in range(30, W, 54):
                ly = base_y + sag * abs(_math.sin(lx / 270.0 + phase))
                lc = prng.choice(accents + [(255, 226, 140)])
                d.ellipse([lx - 9, ly - 9, lx + 9, ly + 9],
                          fill=lc + (200,))
        for _ in range(26):                   # confetti
            cx = prng.randint(20, W - 20)
            cy = prng.randint(40, H - 40)
            r = prng.choice([30, 48, 68, 90])
            cc = prng.choice([(255, 220, 140), (140, 220, 255),
                              (255, 150, 190), (170, 255, 200),
                              (255, 255, 255)])
            shape_kind = prng.choice(["circle", "rect", "triangle"])
            if shape_kind == "circle":
                d.ellipse([cx - r, cy - r, cx + r, cy + r],
                          fill=cc + (130,))
            elif shape_kind == "rect":
                d.rectangle([cx - r, cy - r // 2, cx + r, cy + r // 2],
                            fill=cc + (130,))
            else:
                d.polygon([(cx, cy - r), (cx - r, cy + r),
                           (cx + r, cy + r)], fill=cc + (130,))
        bx = 0                                # skyline (neeche)
        while bx < W:
            bw = prng.choice([90, 130, 170, 210])
            btop = prng.choice([1380, 1460, 1540, 1620])
            bshade = prng.choice([(18, 26, 52), (34, 44, 78),
                                  (52, 40, 74), (24, 54, 60),
                                  (70, 52, 40)])
            d.rectangle([bx, btop, bx + bw, H], fill=bshade + (225,))
            for wy in range(btop + 34, H - 30, 46):
                for wx in range(bx + 16, bx + bw - 18, 34):
                    if prng.random() < 0.45:
                        d.rectangle([wx, wy, wx + 13, wy + 18],
                                    fill=(255, 214, 120, 190))
            bx += bw + prng.choice([4, 10, 18])
    # dukaan awning (left)
    for i in range(6):
        c = awning[0] if i % 2 == 0 else awning[1]
        d.polygon([(70 + shop_dx + i * 52, 470 + shop_dy),
                   (122 + shop_dx + i * 52, 470 + shop_dy),
                   (112 + shop_dx + i * 52, 545 + shop_dy),
                   (80 + shop_dx + i * 52, 545 + shop_dy)], fill=c)
    _rr(d, [82 + shop_dx, 545 + shop_dy, 370 + shop_dx, 800 + shop_dy],
        14, fill=shop_fill, outline=(90, 150, 220), width=3)
    for row, sy in enumerate(range(610 + shop_dy, 800 + shop_dy, 62)):
        d.line([(98 + shop_dx, sy), (354 + shop_dx, sy)],
               fill=(120, 165, 220), width=6)     # shelf + samaan
        for j in range(5):
            jx = 108 + shop_dx + j * 50
            _rr(d, [jx, sy - 42, jx + 36, sy - 4], 7,
                fill=jar_cols[(row * 5 + j) % len(jar_cols)])
            d.rectangle([jx + 8, sy - 50, jx + 28, sy - 42],
                        fill=(240, 240, 240))
    for bx in range(110 + shop_dx, 360 + shop_dx, 62):  # latke bulb
        d.line([(bx, 545 + shop_dy), (bx, 572 + shop_dy)],
               fill=(200, 210, 230), width=3)
        d.ellipse([bx - 11, 572 + shop_dy, bx + 11, 596 + shop_dy],
                  fill=(255, 214, 110))
    _rr(d, [112 + shop_dx, 392 + shop_dy, 340 + shop_dx, 452 + shop_dy],
        16, fill=sign_fill)
    _text(d, (226 + shop_dx, 422 + shop_dy), "DUKAAN", 40,
          sign_text_c, SANS, "mm")
    # phone mockup (right-centre)
    _rr(d, [px, py, px + pw, py + ph], 54, fill=(12, 14, 22),
        outline=(170, 200, 235), width=5)
    _rr(d, [px + 22, py + 22, px + pw - 22, py + ph - 22], 40,
        fill=phone_tint)
    d.ellipse([px + pw // 2 - 11, py + 40, px + pw // 2 + 11, py + 62],
              fill=(30, 36, 50))
    _rr(d, [px + 22, py + 84, px + pw - 22, py + 196], 0,
        fill=header_fill)
    _text(d, (px + 52, py + 112), "Aapki Dukaan", 44, (255, 255, 255), SANS)
    _text(d, (px + 52, py + 162), "Online order chalu", 29, (210, 245, 245))
    # search bar (line 2 par highlight)
    sb = [px + 48, py + 222, px + pw - 48, py + 292]
    _rr(d, sb, 35, fill=(255, 255, 255), outline=(255, 176, 32) if idx == 1
        else (190, 200, 215), width=7 if idx == 1 else 3)
    d.ellipse([sb[0] + 24, sb[1] + 18, sb[0] + 58, sb[1] + 52],
              outline=(90, 100, 120), width=6)
    d.line([(sb[0] + 52, sb[1] + 46), (sb[0] + 72, sb[1] + 66)],
           fill=(90, 100, 120), width=7)
    _text(d, (sb[0] + 92, sb[1] + 35), "dukaan near me", 31, (70, 80, 100),
          SANS_R, "lm")
    # product cards
    for i, c in enumerate(tiles):
        cx = px + 48 + (i % 2) * 196; cy = py + 318 + (i // 2) * 196
        _rr(d, [cx, cy, cx + 178, cy + 178], 20, fill=(255, 255, 255),
            outline=(215, 224, 238), width=3)
        _rr(d, [cx + 16, cy + 14, cx + 162, cy + 96], 14, fill=c)
        if tile_shape == "rect":
            _rr(d, [cx + 58, cy + 26, cx + 120, cy + 88], 10,
                fill=(255, 255, 255, 190))
        elif tile_shape == "triangle":
            d.polygon([(cx + 89, cy + 24), (cx + 56, cy + 88),
                       (cx + 122, cy + 88)], fill=(255, 255, 255, 190))
        else:
            d.ellipse([cx + 58, cy + 26, cx + 120, cy + 88],
                      fill=(255, 255, 255, 190))
        _rr(d, [cx + 16, cy + 108, cx + 120, cy + 126], 8,
            fill=(190, 200, 215))
        _text(d, (cx + 16, cy + 140),
              f"Rs {price_base + i * price_step}", 29, (20, 120, 90), SANS)
    _rr(d, [px + 48, py + ph - 118, px + pw - 48, py + ph - 44], 36,
        fill=order_fill)
    _text(d, (px + pw // 2, py + ph - 81), "Order karein", 38,
          (255, 255, 255), SANS, "mm")
    if idx == 0:                                   # website nahi — grey + X
        d.rectangle([px + 22, py + 22, px + pw - 22, py + ph - 22],
                    fill=(10, 14, 26, 150))
        d.ellipse([px + pw // 2 - 84, py + 330, px + pw // 2 + 84, py + 498],
                  fill=(225, 55, 55))
        d.line([(px + pw // 2 - 42, py + 372), (px + pw // 2 + 42, py + 456)],
               fill=(255, 255, 255), width=20)
        d.line([(px + pw // 2 + 42, py + 372), (px + pw // 2 - 42, py + 456)],
               fill=(255, 255, 255), width=20)
        _text(d, (px + pw // 2, py + 560), "Website nahi", 44,
              (255, 255, 255), SANS, "mm")
    # floating cards (left, line-wise highlight)
    cards = [("Google par", "milega", accents[0]),
             ("Live demo", "dekho", accents[1]),
             ("Order seedha", "phone par", accents[2])]
    for i, (a, b, c) in enumerate(cards):
        cy = cards_y + i * 138
        hot = (idx == i + 1) or idx == total - 1
        _rr(d, [cards_x, cy, cards_x + card_w, cy + 122], 24,
            fill=card_fill,
            outline=c if hot else card_outline_c, width=6 if hot else 3)
        d.ellipse([cards_x + 26, cy + 28, cards_x + 92, cy + 94], fill=c)
        if hot:  # check mark, glyph par bharosa nahi
            d.line([(cards_x + 42, cy + 62), (cards_x + 56, cy + 78),
                    (cards_x + 80, cy + 44)], fill=(10, 24, 44), width=9)
        else:
            d.ellipse([cards_x + 52, cy + 54, cards_x + 66, cy + 68],
                      fill=(10, 24, 44))
        _text(d, (cards_x + 118, cy + 28), a, 36, card_text_c, SANS)
        _text(d, (cards_x + 118, cy + 74), b, 32, card_sub_c)
    if concept_demo:
        _rr(d, list(label_box), 20, fill=label_fill)
        _text(d, ((label_box[0] + label_box[2]) // 2,
                  (label_box[1] + label_box[3]) // 2),
              "CONCEPT DEMO", 42, label_text_c, SANS, "mm")
    return _scrim(img)


def _landscape(box):
    """Rich landscape scene (vibrant). Before version isi ka desaturated
    roop hai — ek hi scene, imaandaar before/after, nakli photo nahi."""
    from PIL import Image, ImageDraw
    import random
    rng = random.Random(7)
    w, h = box[2] - box[0], box[3] - box[1]
    img = Image.new("RGB", (w, h), (86, 170, 235))
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(h):                             # sky gradient
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(70 + 185 * t), int(160 + 45 * t),
                                       int(235 - 105 * t)))
    sx, sy = w * 0.68, h * 0.16                    # suraj + kirnein
    for a in range(0, 360, 24):
        import math as _m
        d.line([(sx + 92 * _m.cos(_m.radians(a)), sy + 92 * _m.sin(_m.radians(a))),
                (sx + 128 * _m.cos(_m.radians(a)), sy + 128 * _m.sin(_m.radians(a)))],
               fill=(255, 226, 140, 170), width=9)
    d.ellipse([sx - 78, sy - 78, sx + 78, sy + 78], fill=(255, 214, 80))
    d.ellipse([sx - 58, sy - 58, sx + 58, sy + 58], fill=(255, 232, 150))
    for cx, cy, cs in [(0.16, 0.14, 1.0), (0.42, 0.09, 0.7), (0.88, 0.30, 0.8)]:
        for dx, dy, r in [(-70, 8, 46), (0, -16, 62), (72, 10, 48), (0, 18, 56)]:
            d.ellipse([w * cx + (dx - r) * cs, h * cy + (dy - r * 0.62) * cs,
                       w * cx + (dx + r) * cs, h * cy + (dy + r * 0.62) * cs],
                      fill=(255, 255, 255, 225))
    for bx, by in [(0.24, 0.24), (0.32, 0.20), (0.55, 0.26)]:   # panchhi
        d.arc([w * bx - 26, h * by - 14, w * bx, h * by + 14], 200, 340,
              fill=(40, 60, 90), width=5)
        d.arc([w * bx, h * by - 14, w * bx + 26, h * by + 14], 200, 340,
              fill=(40, 60, 90), width=5)
    # pahaad, shading facets ke saath
    d.polygon([(0, h * 0.64), (w * 0.30, h * 0.26), (w * 0.58, h * 0.64)],
              fill=(74, 122, 168))
    d.polygon([(w * 0.30, h * 0.26), (w * 0.58, h * 0.64), (w * 0.34, h * 0.64)],
              fill=(56, 98, 142))
    d.polygon([(w * 0.38, h * 0.64), (w * 0.68, h * 0.32), (w, h * 0.64)],
              fill=(92, 140, 182))
    d.polygon([(w * 0.68, h * 0.32), (w, h * 0.64), (w * 0.72, h * 0.64)],
              fill=(70, 116, 158))
    for px_, py_, ps in [(0.30, 0.26, 52), (0.68, 0.32, 40)]:    # barf
        d.polygon([(w * px_ - ps, h * py_ + ps * 1.15), (w * px_, h * py_),
                   (w * px_ + ps, h * py_ + ps * 1.15),
                   (w * px_ + ps * 0.4, h * py_ + ps * 0.8),
                   (w * px_, h * py_ + ps * 1.05),
                   (w * px_ - ps * 0.45, h * py_ + ps * 0.75)],
                  fill=(255, 255, 255))
    d.rectangle([0, h * 0.64, w, h], fill=(62, 172, 88))         # maidan
    for _ in range(260):                           # ghaas ke stroke
        x, y = rng.uniform(0, w), rng.uniform(h * 0.66, h * 0.99)
        c = rng.choice([(46, 148, 70), (84, 196, 104), (120, 214, 120)])
        d.line([(x, y), (x + rng.uniform(-7, 7), y - rng.uniform(14, 34))],
               fill=c, width=4)
    d.polygon([(w * 0.44, h * 0.64), (w * 0.56, h * 0.64),
               (w * 0.74, h), (w * 0.24, h)], fill=(84, 202, 242))  # nadi
    for _ in range(46):                            # nadi chamak
        y = rng.uniform(h * 0.68, h * 0.98)
        spread = 0.06 + (y / h - 0.64) * 0.55
        x = w * rng.uniform(0.5 - spread, 0.5 + spread)
        d.line([(x, y), (x + rng.uniform(22, 58), y)],
               fill=(220, 248, 255, 200), width=5)
    for tx, ts in [(0.09, 1.0), (0.19, 0.78), (0.85, 0.9), (0.94, 0.7)]:
        x, base = w * tx, h * 0.86
        d.polygon([(x - 13 * ts, base), (x - 6 * ts, base - 120 * ts),
                   (x + 6 * ts, base - 120 * ts), (x + 13 * ts, base)],
                  fill=(104, 68, 38))
        for _ in range(26):                        # patto ke guchhe
            a, r = rng.uniform(0, 6.28), rng.uniform(0, 66 * ts)
            import math as _m
            cx_, cy_ = x + r * _m.cos(a), base - 175 * ts + r * 0.72 * _m.sin(a)
            cr = rng.uniform(24, 46) * ts
            c = rng.choice([(34, 150, 70), (48, 172, 82), (70, 196, 96),
                            (28, 128, 60)])
            d.ellipse([cx_ - cr, cy_ - cr, cx_ + cr, cy_ + cr], fill=c)
    for _ in range(80):                            # phool, tane ke saath
        x, y = rng.uniform(0, w), rng.uniform(h * 0.80, h * 0.98)
        d.line([(x, y + 20), (x, y)], fill=(40, 140, 64), width=4)
        c = rng.choice([(255, 90, 120), (255, 200, 60), (255, 255, 255),
                        (255, 140, 70)])
        for dx, dy in [(-9, 0), (9, 0), (0, -9), (0, 9)]:
            d.ellipse([x + dx - 8, y + dy - 8, x + dx + 8, y + dy + 8], fill=c)
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 226, 110))
    return img


def _dull(img):
    """Before roop: wahi scene, rang/roshni ghata kar."""
    from PIL import ImageEnhance
    out = ImageEnhance.Color(img).enhance(0.10)
    out = ImageEnhance.Brightness(out).enhance(0.80)
    return ImageEnhance.Contrast(out).enhance(0.82)


STYLE_PALETTES = {
    "animation_2d": ((20,20,60),(255,140,40),"2D ANIMATION"),
    "lyric_typography": ((10,10,16),(255,220,90),"LYRICS"),
    "pencil_art": ((235,230,220),(60,55,50),"PENCIL ART"),
    "portrait_edit": ((50,24,40),(255,180,200),"PORTRAIT"),
    "wedding_cinematic": ((40,26,14),(255,205,120),"WEDDING"),
    "haldi_edit": ((90,60,4),(255,205,30),"HALDI"),
    "color_grade": ((14,30,34),(90,230,210),"COLOR GRADE"),
    "vn_template": ((24,24,70),(140,180,255),"VN TEMPLATE"),
    "party_edit": ((46,8,60),(255,90,200),"PARTY"),
    "before_after": ((26,16,44),(255,176,32),"BEFORE / AFTER"),
}
def editing_scene(idx, total, style=None):
    """Before/after split scene — slider har line par aage badhta hai.
    Nakli AI photo demo nahi: code se bana landscape, dull vs vibrant."""
    from PIL import Image, ImageDraw
    bg, accent, tag = STYLE_PALETTES.get(style or "before_after",
                                         STYLE_PALETTES["before_after"])
    img = _gradient(bg, tuple(min(255, c + 34) for c in bg))
    d = ImageDraw.Draw(img, "RGBA")
    _rr(d, [90, 250, 90 + 34 + 26 * len(tag), 330], 20,
        fill=accent + (235,))
    _text(d, (107, 290), tag, 42, (24, 18, 8), SANS, "lm")
    for gx in range(60, W, 110):
        for gy in range(60, H, 110):
            d.ellipse([gx, gy, gx + 5, gy + 5], fill=(255, 210, 150, 40))
    box = (90, 390, 990, 1010)
    vivid = _landscape(box); dull = _dull(vivid)
    frac = [0.16, 0.52, 0.84, 0.52][idx % 4]
    split = int(box[0] + (box[2] - box[0]) * frac)
    img.paste(vivid, (box[0], box[1]))
    img.paste(dull.crop((0, 0, split - box[0], box[3] - box[1])), (box[0], box[1]))
    d = ImageDraw.Draw(img, "RGBA")
    _rr(d, [box[0] - 6, box[1] - 6, box[2] + 6, box[3] + 6], 30,
        outline=(255, 214, 140), width=6)
    d.line([(split, box[1]), (split, box[3])], fill=(255, 255, 255), width=7)
    cy = (box[1] + box[3]) // 2
    d.ellipse([split - 52, cy - 52, split + 52, cy + 52], fill=(255, 176, 32),
              outline=(255, 255, 255), width=6)
    _text(d, (split, cy), "<>", 44, (40, 24, 0), SANS, "mm")
    _rr(d, [box[0] + 26, box[1] + 26, box[0] + 252, box[1] + 96], 18,
        fill=(20, 20, 26, 205))
    _text(d, (box[0] + 139, box[1] + 61), "BEFORE", 38, (220, 220, 220), SANS, "mm")
    _rr(d, [box[2] - 226, box[1] + 26, box[2] - 26, box[1] + 96], 18,
        fill=(255, 122, 26, 235))
    _text(d, (box[2] - 126, box[1] + 61), "AFTER", 38, (255, 255, 255), SANS, "mm")
    # adjustment panel
    _rr(d, [90, 1040, 990, 1220], 28, fill=(18, 14, 34, 238),
        outline=(150, 110, 190), width=3)
    sliders = [("Roshni", [0.25, 0.55, 0.85, 0.8][idx % 4], (255, 214, 80)),
               ("Rang", [0.2, 0.5, 0.9, 0.85][idx % 4], (255, 110, 150)),
               ("Safai", [0.3, 0.6, 0.88, 0.9][idx % 4], (110, 220, 200))]
    for i, (name, f, c) in enumerate(sliders):
        y = 1086 + i * 54
        _text(d, (140, y), name, 34, (240, 235, 255), SANS_R, "lm")
        _rr(d, [330, y - 11, 880, y + 11], 11, fill=(70, 60, 95))
        _rr(d, [330, y - 11, 330 + int(550 * f), y + 11], 11, fill=c)
        kx = 330 + int(550 * f)
        d.ellipse([kx - 21, y - 21, kx + 21, y + 21], fill=(255, 255, 255),
                  outline=c, width=6)
    return _scrim(img)


def _fallback_scene(kind, idx, total):
    """Image route fail ho toh bhi blank nahi — code-drawn raat/landscape.
    Manifest mein source imaandaari se 'drawn-fallback' likhega."""
    from PIL import Image, ImageDraw
    import random
    img = _gradient((10, 16, 54), (88, 34, 72))
    d = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(11 + idx)
    for _ in range(220):
        x, y, r = rng.uniform(0, W), rng.uniform(0, 1100), rng.uniform(2, 6)
        d.ellipse([x, y, x + r, y + r], fill=(255, 240, 200, rng.randint(90, 230)))
    d.ellipse([700, 330, 920, 550], fill=(252, 226, 160))          # chaand
    d.ellipse([640, 300, 850, 510], fill=(16, 22, 62, 255))
    for i, (base, c) in enumerate([(1180, (30, 44, 84)), (1300, (22, 34, 66)),
                                   (1440, (14, 24, 48))]):
        pts = [(0, H)]
        for x in range(0, W + 120, 120):
            pts.append((x, base - 90 * abs(math.sin(x / 190 + i * 1.7 + idx))))
        pts.append((W, H))
        d.polygon(pts, fill=c)
    for _ in range(420):                           # brush-stroke texture
        x, y = rng.uniform(0, W), rng.uniform(240, 1500)
        c = rng.choice([(255, 190, 110), (150, 170, 255), (255, 150, 190),
                        (120, 230, 210)])
        d.line([(x, y), (x + rng.uniform(18, 52), y + rng.uniform(-6, 6))],
               fill=c + (rng.randint(12, 34),), width=rng.randint(4, 8))
    for hx in (90, 300, 760):                      # ghar, jali khidkiyan
        hy = 1130 + (hx % 3) * 26
        d.rectangle([hx, hy, hx + 190, hy + 210], fill=(18, 26, 58))
        d.polygon([(hx - 22, hy), (hx + 95, hy - 92), (hx + 212, hy)],
                  fill=(34, 30, 72))
        for wx in (hx + 28, hx + 112):
            for wy in (hy + 38, hy + 118):
                d.rectangle([wx, wy, wx + 48, wy + 58], fill=(255, 196, 96))
                d.line([(wx + 24, wy), (wx + 24, wy + 58)],
                       fill=(120, 80, 40), width=5)
    for tx in (60, 540, 1000):                     # ped silhouettes
        d.polygon([(tx - 16, 1420), (tx - 7, 1180), (tx + 7, 1180),
                   (tx + 16, 1420)], fill=(12, 20, 44))
        for _ in range(30):
            a, r = rng.uniform(0, 6.28), rng.uniform(0, 105)
            cx_, cy_ = tx + r * math.cos(a), 1060 + r * 0.74 * math.sin(a)
            cr = rng.uniform(30, 58)
            d.ellipse([cx_ - cr, cy_ - cr, cx_ + cr, cy_ + cr],
                      fill=rng.choice([(16, 42, 52), (20, 56, 62),
                                       (26, 70, 66)]))
    for i in range(26):                                            # diye
        x, y = rng.uniform(40, W - 40), rng.uniform(1330, 1560)
        d.ellipse([x, y, x + 26, y + 16], fill=(150, 84, 40))
        d.ellipse([x + 8, y - 16, x + 18, y + 2], fill=(255, 190, 70))
    return _scrim(img)


def _borrowed_hero(job, out_dir):
    """Dusri reel ki asal hero photo — drawn-fallback se behtar.
    Pehle isi out_dir ke assets, phir output/ ke sibling folders.
    snap-song hero ko prathmikta. Sirf photo-cache; purani painting
    cache (bina 'photo' naam wali) kabhi borrow nahi hogi."""
    own = f"{_safe_id(job)}-photo-hero.jpg"
    cands = []
    env = os.environ.get("REEL_FACTORY_HERO_FALLBACK")
    if env:
        cands.append(env)
    cands += sorted(_glob(os.path.join(out_dir, "assets", "*-photo-hero.jpg")))
    parent = os.path.dirname(os.path.abspath(out_dir))
    if os.path.basename(parent) == "output" or \
            os.environ.get("REEL_FACTORY_HERO_SEARCH") == "1":
        cands += _glob(os.path.join(parent, "*", "assets", "*-photo-hero.jpg"))
    ok = [c for c in cands if os.path.basename(c) != own
          and _safe_image_file(c)]
    if not ok:
        return None
    ok.sort(key=lambda c: (os.path.basename(c) != "snap-song-photo-hero.jpg",
                           -os.path.getmtime(c)))
    return ok[0]


def _real_input_images(env_name, *default_dirs):
    """Asal input photo/screenshot folder se (env ya output/inputs/...).
    RamTech = asal software screenshot, FrameWala = before/after jodi
    (before-1.jpg/after-1.jpg ...). Na mile toh khaali list."""
    dirs = [os.environ.get(env_name)] + list(default_dirs)
    for d in dirs:
        if d and os.path.isdir(d):
            imgs = sorted(_glob(os.path.join(d, "*.jpg")) +
                          _glob(os.path.join(d, "*.png")))
            imgs = [i for i in imgs if _safe_image_file(i)]
            if imgs:
                return imgs[:100]
    return []

def _cover_image(path, scrim=True):
    from PIL import Image
    if not _safe_image_file(path):
        raise OSError("unsafe image source")
    try:
        Image.MAX_IMAGE_PIXELS = 90_000_000
    except Exception:
        pass  # C49:OPTIONAL-FEATURE
    img = Image.open(path).convert("RGB")
    # pillarbox/letterbox kaale kinare kaato (thali photo shikayat)
    _g = img.convert("L")
    _bbox = _g.point(lambda v: 255 if v > 18 else 0).getbbox()
    if _bbox and (_bbox[0] > img.width * 0.04
                  or _bbox[1] > img.height * 0.04
                  or _bbox[2] < img.width * 0.96
                  or _bbox[3] < img.height * 0.96):
        img = img.crop(_bbox)
    scale = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * scale) + 1,
                      int(img.height * scale) + 1), Image.LANCZOS)
    x = (img.width - W) // 2
    y = (img.height - H) // 2
    out = img.crop((x, y, x + W, y + H))
    return _scrim(out) if scrim else out

def _before_after_image(before_path, after_path, idx):
    from PIL import Image, ImageDraw
    before, after = _cover_image(before_path), _cover_image(after_path)
    frac = [0.25, 0.55, 0.8, 0.55][idx % 4]
    split = int(W * frac)
    img = after.copy()
    img.paste(before.crop((0, 0, split, H)), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    d.line([(split, 0), (split, H)], fill=(255, 255, 255), width=7)
    _tag_pill(d, 60, 1268, "BEFORE", (20, 20, 26, 205), (220, 220, 220))
    _tag_pill(d, W - 60, 1268, "AFTER", (255, 122, 26, 235),
              (255, 255, 255), right=True)
    return img


def _tag_pill(d, x, y, text, fill, fg, right=False, size=34):
    """Chhota label pill; right=True par x dahina kinara hai.
    Y hamesha caption ke upar (1268) ya channel pill ke neeche
    (324) — chehre/aankhon wali patti (380-1100) par kabhi nahi,
    wahi purani galti thi (label aankhon par padta tha)."""
    from PIL import ImageFont
    font = ImageFont.truetype(SANS, size)
    tw = d.textlength(text, font=font)
    w = int(tw + 44)
    x0 = x - w if right else x
    x0 = max(24, min(x0, W - 24 - w))  # kinare se kata label band
    _rr(d, [x0, y, x0 + w, y + 56], 18, fill=fill)
    _text(d, (x0 + w / 2, y + 28), text, size, fg, SANS, "mm")
    return w


def apply_edit_filter(img, format_id):
    """AI photo par asal Pillow edit filter (Rishabh 16 Dec 11:45).

    Har FrameWala format ka apna asal edit hai — naam ka blueprint
    nahi, pixel asal mein badalte hain. 16 Dec 13:22 shikayat ke
    baad kamzor edit mazboot kiye: farak aankh se saaf dikhna
    chahiye (bee_falls/bhopal/macro pehle itne halke the ki
    before/after ek jaisa lagta tha). Wapas nayi RGB image,
    size wahi.
    """
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    im = img.convert("RGB")
    f = str(format_id or "ai_before_after")
    if f == "monsoon_bw":
        out = ImageOps.autocontrast(
            ImageOps.grayscale(im).convert("RGB"), cutoff=1)
        out = ImageEnhance.Contrast(out).enhance(1.35)
        return ImageEnhance.Brightness(out).enhance(0.94)
    if f == "kite_silhouette":
        # aakar kaala, aasmaan rangin — silhouette asal mein dikhe
        out = ImageEnhance.Contrast(im).enhance(2.6)
        out = ImageEnhance.Brightness(out).enhance(0.62)
        return ImageEnhance.Color(out).enhance(1.35)
    if f == "night_market_low_light":
        # gamma lift: andhere hisse asal mein uthte hain
        lut = [min(255, int(255 * (v / 255) ** 0.58)) for v in range(256)]
        out = im.point(lut * 3)
        out = ImageEnhance.Color(out).enhance(1.45)
        return ImageEnhance.Sharpness(out).enhance(1.5)
    if f == "hanle_milky_way":
        # kaala aasmaan aur kaala, taare/roshni aur chamke, neela rang
        lut = [min(255, int(255 * (v / 255) ** 1.55)) for v in range(256)]
        out = im.point(lut * 3)
        r, g, b = out.split()
        b = b.point(lambda v: min(255, int(v * 1.30)))
        r = r.point(lambda v: int(v * 0.82))
        out = Image.merge("RGB", (r, g, b))
        return ImageEnhance.Color(out).enhance(1.40)
    if f == "thali_white_balance":
        # garam peela cast saaf kam, thanda santulan saaf dikhe
        r, g, b = im.split()
        r = r.point(lambda v: int(v * 0.76))
        b = b.point(lambda v: min(255, int(v * 1.34)))
        out = Image.merge("RGB", (r, g, b))
        out = ImageEnhance.Brightness(out).enhance(1.07)
        return ImageEnhance.Color(out).enhance(1.35)
    if f == "bhopal_hdr":
        # HDR tone-map: andhera uthe, safed hissa ruke, local contrast
        lut = [min(255, int(255 * (v / 255) ** 0.72) if v < 180
               else int(180 + (v - 180) * 0.55)) for v in range(256)]
        out = im.point(lut * 3)
        out = out.filter(ImageFilter.UnsharpMask(
            radius=6, percent=150, threshold=2))
        return ImageEnhance.Color(out).enhance(1.45)
    if f == "bee_falls_nd":
        # ND long-exposure: khada (vertical) motion blur — paani
        # resham jaisa beh-ta dikhe, sirf halka blur nahi
        w, h = im.size
        streak = im.resize((w, max(8, h // 28)), Image.BILINEAR) \
            .resize((w, h), Image.BILINEAR)
        out = Image.blend(im, streak, 0.78)
        out = ImageEnhance.Color(out).enhance(1.35)
        return ImageEnhance.Brightness(out).enhance(1.08)
    if f == "sprinter_panning":
        # background aada (horizontal) motion blur, beech ka subject
        # saaf — speed asal mein dikhe
        w, h = im.size
        blur = im.resize((max(8, w // 30), h), Image.BILINEAR) \
            .resize((w, h), Image.BILINEAR)
        mask = Image.new("L", im.size, 0)
        from PIL import ImageDraw as _ID
        _ID.Draw(mask).ellipse(
            [w * 0.26, h * 0.12, w * 0.74, h * 0.88], fill=255)
        out = Image.composite(im, blur, mask.filter(
            ImageFilter.GaussianBlur(radius=30)))
        return ImageEnhance.Color(out).enhance(1.25)
    if f == "aperture_old_delhi":
        # khula aperture: kinare zor se dhundhle, beech saaf
        blur = im.filter(ImageFilter.GaussianBlur(radius=17))
        blur = ImageEnhance.Brightness(blur).enhance(1.16)
        blur = ImageEnhance.Color(blur).enhance(1.35)
        mask = Image.new("L", im.size, 0)
        from PIL import ImageDraw as _ID
        _ID.Draw(mask).ellipse(
            [im.width * 0.18, im.height * 0.14,
             im.width * 0.82, im.height * 0.86], fill=255)
        return Image.composite(im, blur, mask.filter(
            ImageFilter.GaussianBlur(radius=45)))
    if f == "bicycle_crop":
        w, h = im.size
        crop = im.crop((int(w * 0.18), int(h * 0.14),
                        int(w * 0.82), int(h * 0.86)))
        out = crop.resize((w, h), Image.LANCZOS)
        out = ImageEnhance.Color(out).enhance(1.28)
        return ImageEnhance.Sharpness(out).enhance(1.6)
    if f == "narmada_panorama":
        w, h = im.size
        crop = im.crop((0, int(h * 0.30), w, int(h * 0.70)))
        out = crop.resize((w, h), Image.LANCZOS)
        out = ImageEnhance.Contrast(out).enhance(1.22)
        return ImageEnhance.Color(out).enhance(1.50)
    if f == "architecture_perspective":
        w, h = im.size
        # pehle zoom-crop taaki transform ke baad kaala kinara
        # (purana kaala trikon) na aaye, phir keystone sudhaar
        # bade canvas par transform + beech se crop: kaala kinara
        # frame se bahar rehta hai (purana kaala trikon khatm)
        bw, bh = int(w * 1.35), int(h * 1.35)
        big = im.resize((bw, bh), Image.LANCZOS)
        big = big.transform(
            (bw, bh), Image.PERSPECTIVE,
            (1, 0.05, -int(bw * 0.025), 0, 1, 0, 0, -0.00004),
            Image.BICUBIC)
        x0, y0 = (bw - w) // 2, (bh - h) // 2
        out = big.crop((x0, y0, x0 + w, y0 + h))
        out = ImageEnhance.Contrast(out).enhance(1.18)
        return ImageEnhance.Sharpness(out).enhance(1.5)
    if f == "macro_marigold":
        # beech ka hissa bada karke detail — macro asal mein paas aaye
        w, h = im.size
        crop = im.crop((int(w * 0.22), int(h * 0.30),
                        int(w * 0.78), int(h * 0.70)))
        out = crop.resize((w, h), Image.LANCZOS)
        out = out.filter(ImageFilter.UnsharpMask(radius=2, percent=190))
        return ImageEnhance.Color(out).enhance(1.55)
    if f == "cpl_glass_bangles":
        # CPL dehaze: chamak/reflection dabey, rang gehre hon
        lut = [min(255, int(v * 1.18)) if v < 200
               else int(200 + (v - 200) * 0.45) for v in range(256)]
        out = im.point(lut * 3)
        out = ImageEnhance.Contrast(out).enhance(1.45)
        return ImageEnhance.Color(out).enhance(1.65)
    if f == "potter_flash":
        # side flash: ek taraf se roshni, kinare andhere (vignette)
        import numpy as np
        a = np.asarray(im).astype(np.float32)
        yy, xx = np.mgrid[0:im.height, 0:im.width]
        dist = np.sqrt(((xx - im.width * 0.30) / (im.width * 0.95)) ** 2
                       + ((yy - im.height * 0.38)
                          / (im.height * 0.80)) ** 2)
        gain = np.clip(1.38 - 0.76 * dist, 0.62, 1.38)[:, :, None]
        out = Image.fromarray(np.clip(a * gain, 0, 255).astype("uint8"))
        out = ImageEnhance.Contrast(out).enhance(1.30)
        return ImageEnhance.Sharpness(out).enhance(1.4)
    # portrait_grade / ai_before_after / baaki: glow + grade + sharp
    from PIL import ImageChops
    glow = im.filter(ImageFilter.GaussianBlur(radius=14))
    out = ImageChops.screen(im, ImageEnhance.Brightness(glow)
                            .enhance(0.55))
    out = ImageEnhance.Color(out).enhance(1.50)
    out = ImageEnhance.Contrast(out).enhance(1.26)
    r, g, b = out.split()                      # halka garam rang
    r = r.point(lambda v: min(255, int(v * 1.07)))
    b = b.point(lambda v: int(v * 0.92))
    out = Image.merge("RGB", (r, g, b))
    return out.filter(ImageFilter.UnsharpMask(radius=2, percent=130))


def apply_recipe_effect(img, rendered_effect):
    """Apply one catalogued recipe effect/intensity to the edited photo."""
    from PIL import (Image, ImageChops, ImageDraw, ImageEnhance,
                     ImageFilter, ImageOps)
    import effect_recipe

    if not isinstance(rendered_effect, dict):
        raise ValueError("rendered effect must be a dict")
    effect_id = rendered_effect.get("effect_id")
    variant = rendered_effect.get("variant")
    if (effect_id not in effect_recipe.AXES["effect"]
            or isinstance(variant, bool)
            or not isinstance(variant, int) or not 0 <= variant < 128):
        raise ValueError("rendered effect family/variant galat hai")
    format_id = rendered_effect.get("format")
    expected_signature = (
        f"render:v1:{format_id}:{effect_id}:{variant:03d}")
    if (rendered_effect.get("renderer") != "pillow"
            or rendered_effect.get("signature") != expected_signature):
        raise ValueError("rendered effect signature galat hai")
    im = img.convert("RGB")
    w, h = im.size

    if effect_id == "beat_pop":
        out = ImageEnhance.Color(im).enhance(1.05 + variant * 0.004)
        out = ImageEnhance.Contrast(out).enhance(1.02 + variant * 0.002)
        return ImageEnhance.Brightness(out).enhance(
            0.97 + (variant % 16) * 0.002)
    if effect_id == "zoom_punch":
        scale = 1.01 + (variant % 16) * 0.004
        crop_w, crop_h = int(w / scale), int(h / scale)
        focus_x = (variant % 16) / 15
        focus_y = (variant // 16) / 7
        left = int((w - crop_w) * focus_x)
        top = int((h - crop_h) * focus_y)
        return im.crop((left, top, left + crop_w, top + crop_h)).resize(
            (w, h), Image.LANCZOS)
    if effect_id == "glitch_cut":
        red, green, blue = im.split()
        offset = 1 + variant % 6  # bada RGB shift glitch lagta tha
        red = ImageChops.offset(red, offset, 0)
        blue = ImageChops.offset(blue, -offset, 0)
        out = Image.merge("RGB", (red, green, blue))
        draw = ImageDraw.Draw(out, "RGBA")
        for y in range(variant + 2, h, 29 + variant % 37):
            draw.rectangle((0, y, w, min(h, y + 1 + variant % 4)),
                           fill=(255, 255, 255, 45))
        return out
    if effect_id == "smooth_slide":
        offset = 1 + variant * 2
        ghost = ImageChops.offset(im, offset, 0).filter(
            ImageFilter.GaussianBlur(radius=0.2 + variant * 0.004))
        return Image.blend(im, ghost, 0.08 + variant * 0.002)
    if effect_id == "spin_reveal":
        angle = 0.1 + variant * 0.025
        rotated = im.rotate(angle, resample=Image.BICUBIC,
                            expand=False, fillcolor=(0, 0, 0))
        scale = 1.01 + variant * 0.0005
        crop_w, crop_h = int(w / scale), int(h / scale)
        left, top = (w - crop_w) // 2, (h - crop_h) // 2
        return rotated.crop((left, top, left + crop_w, top + crop_h)).resize(
            (w, h), Image.LANCZOS)
    if effect_id == "mask_wipe":
        posterized = ImageOps.posterize(im, 1 + variant % 8)
        mask = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(mask)
        x_top = int(w * (0.18 + (variant % 16) * 0.025))
        x_bottom = int(w * (0.40 + (variant // 16) * 0.07))
        draw.polygon(((x_top, 0), (w, 0), (w, h), (x_bottom, h)),
                     fill=255)
        out = Image.composite(posterized, im, mask)
        return ImageEnhance.Contrast(out).enhance(
            1.0 + variant * 0.0015)
    if effect_id == "flash_cut":
        flash = Image.new("RGB", (w, h), (255, 255, 255))
        out = Image.blend(im, flash, 0.01 + variant * 0.0012)
        return ImageEnhance.Contrast(out).enhance(
            1.01 + (variant % 32) * 0.004)
    if effect_id == "slow_push":
        scale = 1.005 + variant * 0.0008
        crop_w, crop_h = int(w / scale), int(h / scale)
        left, top = (w - crop_w) // 2, (h - crop_h) // 2
        out = im.crop((left, top, left + crop_w, top + crop_h)).resize(
            (w, h), Image.LANCZOS)
        return out.filter(ImageFilter.GaussianBlur(
            radius=0.1 + variant * 0.005))
    raise ValueError(f"unsupported rendered effect: {effect_id}")



def _framewala_template(before, after, fmt, idx, total, label):
    """Har format ka apna render template (16 Dec 13:22 shikayat).

    Pehle 17 format ke liye ek hi composition thi: beech mein
    split-wipe, upar BEFORE/AFTER, aur format-label aankhon par —
    isliye rotation hote hue bhi har reel before/after hi lagti
    thi. Ab composition + overlay format ke hisaab se hai
    (FRAMEWALA_TEMPLATES); split-wipe sirf ai_before_after ka hai.
    idx ke saath edit aage badhta hai (before -> after), label
    channel pill ke neeche (y324) ya caption ke upar (y1268) —
    chehre wali patti par nahi.
    """
    from PIL import Image, ImageDraw, ImageFilter
    tpl = FRAMEWALA_TEMPLATES.get(fmt, "split_wipe")
    # p kul line par aage badhe — idx%4 cycle 6-7 line par beech
    # mein wapas BEFORE par le jata tha (21 Dec jaanch)
    p = idx / (total - 1) if total > 1 else 1.0
    state = "BEFORE" if p == 0 else ("AFTER" if p == 1 else "EDIT...")

    if tpl == "split_wipe":
        frac = 0.18 + 0.82 * p
        img = _scrim(after.copy())
        split = int(W * frac)
        if split < W:
            img.paste(_scrim(before.copy()).crop((0, 0, split, H)),
                      (0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        if 0 < split < W:
            d.line([(split, 0), (split, H)], fill=(255, 255, 255),
                   width=7)
            cy = H // 2
            d.ellipse([split - 46, cy - 46, split + 46, cy + 46],
                      fill=(255, 176, 32), outline=(255, 255, 255),
                      width=6)
            _text(d, (split, cy), "<>", 40, (40, 24, 0), SANS, "mm")
        _tag_pill(d, 60, 1268, "BEFORE", (20, 20, 26, 205),
                  (220, 220, 220))
        _tag_pill(d, W - 60, 1268, "AFTER", (255, 122, 26, 235),
                  (255, 255, 255), right=True)
    elif tpl == "diagonal_bw_split":
        # monsoon B&W: tedhi (diagonal) rekha ke ek taraf rang,
        # dusri taraf black-and-white, rekha aage badhti hai
        # B&W (after) dahine se badhta hai: p=0 poora rang (before),
        # p=1 poora B&W. Pehle mask ulta tha — before mein B&W aur
        # after mein rang dikh raha tha (proof frame mein pakda).
        img = _scrim(before.copy())
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        x_top = int(W * (1.05 - 1.45 * p))
        x_bot = int(W * (1.45 - 1.45 * p))
        md.polygon([(x_top, 0), (W, 0), (W, H), (x_bot, H)], fill=255)
        img.paste(_scrim(after.copy()), (0, 0), mask)
        d = ImageDraw.Draw(img, "RGBA")
        d.line([(x_top, 0), (x_bot, H)], fill=(255, 255, 255), width=7)
        _tag_pill(d, 60, 1268, "RANG", (20, 20, 26, 205),
                  (220, 220, 220))
        _tag_pill(d, W - 60, 1268, "B&W", (255, 122, 26, 235),
                  (255, 255, 255), right=True)
    elif tpl == "crop_guides":
        # bicycle crop: pehle thirds-grid + crop dabba sikudta hai,
        # phir cropped photo poori frame mein
        if p < 0.8:
            img = _scrim(before.copy())
            d = ImageDraw.Draw(img, "RGBA")
            for gx in (W // 3, 2 * W // 3):
                d.line([(gx, 380), (gx, 1240)], fill=(255, 255, 255, 110),
                       width=3)
            for gy in (380 + 287, 380 + 573):
                d.line([(60, gy), (W - 60, gy)],
                       fill=(255, 255, 255, 110), width=3)
            m = int(60 + 170 * p)          # crop dabba andar sikudta
            d.rectangle([m, 380 + int(m * 0.9), W - m,
                         1240 - int(m * 0.9)],
                        outline=(255, 176, 32), width=8)
            for cx, cy in ((m, 380 + int(m * 0.9)),
                           (W - m, 1240 - int(m * 0.9))):
                d.ellipse([cx - 20, cy - 20, cx + 20, cy + 20],
                          fill=(255, 176, 32), outline=(255, 255, 255),
                          width=5)
            _tag_pill(d, W - 60, 1268, "CROP", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
        else:
            img = _scrim(after.copy())
            d = ImageDraw.Draw(img, "RGBA")
            _tag_pill(d, W - 60, 1268, "CROP DONE", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
    elif tpl == "panorama_letterbox":
        # narmada panorama: kaali patti upar-neeche band hoti hai,
        # beech mein chauda panorama, stitch rekhaein halki
        img = _scrim(Image.blend(before, after, p))
        d = ImageDraw.Draw(img, "RGBA")
        bar = int(180 + 260 * p)
        d.rectangle([0, 0, W, bar], fill=(0, 0, 0, 255))
        d.rectangle([0, H - bar, W, H], fill=(0, 0, 0, 255))
        for sx in (W // 3, 2 * W // 3):
            d.line([(sx, bar), (sx, H - bar)],
                   fill=(255, 255, 255, int(120 * (1 - p)) + 30), width=3)
        _tag_pill(d, W - 60, H - bar - 76, "PANORAMA",
                  (255, 122, 26, 235), (255, 255, 255), right=True)
    elif tpl == "straighten_guides":
        # architecture: pehle tedhi laal guide-linein, edit ke baad
        # seedhi hari linein — sudhaar aankh se dikhe
        img = _scrim(Image.blend(before, after, p))
        d = ImageDraw.Draw(img, "RGBA")
        for gx in (180, 540, 900):
            lean = int(150 * (1 - p))
            col = (255, 90, 70, 220) if p < 1 else (90, 230, 140, 220)
            d.line([(gx + lean, 400), (gx - lean, 1240)], fill=col,
                   width=6)
        _tag_pill(d, W - 60, 1268,
                  "TEDHA" if p < 1 else "SEEDHA",
                  (255, 122, 26, 235), (255, 255, 255), right=True)
    elif tpl == "magnifier_detail":
        # macro: badi photo + gol magnifier mein beech ka detail bada
        img = _scrim(Image.blend(before, after, max(p, 0.35)))
        d = ImageDraw.Draw(img, "RGBA")
        cx, cy, r = W - 300, 980, 215
        detail = before.crop((int(W * 0.32), int(H * 0.36),
                              int(W * 0.68), int(H * 0.64))) \
            .resize((2 * r, 2 * r), Image.LANCZOS)
        cmask = Image.new("L", (2 * r, 2 * r), 0)
        ImageDraw.Draw(cmask).ellipse([0, 0, 2 * r, 2 * r], fill=255)
        img.paste(detail, (cx - r, cy - r), cmask)
        d = ImageDraw.Draw(img, "RGBA")
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=(255, 214, 120), width=10)
        d.line([(cx + int(r * 0.72), cy + int(r * 0.72)),
                (cx + int(r * 1.25), cy + int(r * 1.25))],
               fill=(255, 214, 120), width=26)
        _tag_pill(d, 60, 1268, "MACRO DETAIL", (20, 20, 26, 205),
                  (255, 214, 120))
    else:
        # baaki format: poori frame before->after badalti hai, upar
        # format ka apna overlay (meter/slider/dial/panel) — har
        # overlay alag, isliye reel pehchan mein alag lagti hai
        # Saaf split: baayein BEFORE, daayein AFTER, rekha aage
        # badhti hai — blend mein farak dikhta hi nahi tha
        img = _scrim(after.copy())
        split = int(W * (0.15 + 0.85 * p))
        if split < W:
            img.paste(_scrim(before.copy()).crop((0, 0, split, H)),
                      (0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        if 0 < split < W:
            d.line([(split, 0), (split, H)], fill=(255, 255, 255),
                   width=7)
        if tpl == "grade_sliders":
            _rr(d, [90, 1050, 990, 1240], 28, fill=(18, 14, 34, 235),
                outline=(255, 180, 200), width=3)
            for i, (name, f0, f1, c) in enumerate((
                    ("Roshni", 0.25, 0.80, (255, 214, 80)),
                    ("Rang", 0.20, 0.90, (255, 110, 150)),
                    ("Safai", 0.30, 0.88, (110, 220, 200)))):
                y = 1096 + i * 52
                f = f0 + (f1 - f0) * p
                _text(d, (140, y), name, 32, (240, 235, 255), SANS_R, "lm")
                _rr(d, [330, y - 10, 880, y + 10], 10, fill=(70, 60, 95))
                _rr(d, [330, y - 10, 330 + int(550 * f), y + 10], 10,
                    fill=c)
                kx = 330 + int(550 * f)
                d.ellipse([kx - 19, y - 19, kx + 19, y + 19],
                          fill=(255, 255, 255), outline=c, width=6)
        elif tpl == "exposure_lift_meter":
            x0, y0, y1 = W - 130, 520, 1180
            _rr(d, [x0, y0, x0 + 46, y1], 23, fill=(10, 10, 18, 200))
            fh = int((y1 - y0 - 16) * (0.15 + 0.85 * p))
            _rr(d, [x0 + 8, y1 - 8 - fh, x0 + 38, y1 - 8], 15,
                fill=(255, 214, 80))
            _tag_pill(d, W - 60, 1268, f"EV +{2 * p:.1f}",
                      (255, 122, 26, 235), (255, 255, 255), right=True)
        elif tpl == "temperature_slider":
            x0, x1, y = 140, W - 140, 1180
            for i in range(40):            # neela -> safed -> narangi
                t = i / 39
                c = (int(90 + 165 * t), int(160 + 60 * t - 90 * t * t),
                     int(255 - 200 * t))
                d.rectangle([x0 + i * (x1 - x0) // 40, y - 16,
                             x0 + (i + 1) * (x1 - x0) // 40, y + 16],
                            fill=c)
            kx = int(x0 + (x1 - x0) * (0.82 - 0.34 * p))
            d.ellipse([kx - 30, y - 30, kx + 30, y + 30],
                      fill=(255, 255, 255), outline=(20, 20, 26), width=6)
            _tag_pill(d, 60, 1268, "WHITE BALANCE", (20, 20, 26, 205),
                      (255, 214, 120))
        elif tpl in ("hdr_histogram", "milky_way_contrast"):
            # asal luminance histogram (photo ke apne pixel se)
            hist = Image.blend(before, after, p).convert("L") \
                .histogram()
            bins = [sum(hist[i * 16:(i + 1) * 16]) for i in range(16)]
            top = max(bins) or 1
            _rr(d, [90, 1060, 620, 1240], 24, fill=(10, 10, 18, 215))
            for i, b in enumerate(bins):
                bh = int(130 * b / top)
                d.rectangle([120 + i * 30, 1210 - bh, 142 + i * 30, 1210],
                            fill=(120, 200, 255) if tpl == "hdr_histogram"
                            else (190, 170, 255))
            _tag_pill(d, W - 60, 1268,
                      "HDR" if tpl == "hdr_histogram" else "MILKY WAY",
                      (255, 122, 26, 235), (255, 255, 255), right=True)
        elif tpl == "nd_long_exposure":
            for gx in range(120, W, 120):  # beh-te paani ki rekhaein
                d.line([(gx, 700), (gx, 1180)],
                       fill=(190, 230, 255, int(40 + 110 * p)), width=5)
            _tag_pill(d, W - 60, 1268, "ND 2.0s", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
        elif tpl == "flash_burst":
            cx, cy = 190, 560
            for k in range(12):
                import math as _m
                a = k * _m.pi / 6
                r1 = 46 + int(90 * p)
                d.line([(cx + 30 * _m.cos(a), cy + 30 * _m.sin(a)),
                        (cx + r1 * _m.cos(a), cy + r1 * _m.sin(a))],
                       fill=(255, 230, 150, 235), width=10)
            d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34],
                      fill=(255, 244, 200))
            _tag_pill(d, W - 60, 1268, "FLASH", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
        elif tpl == "polarizer_dial":
            cx, cy, r = 210, 1090, 105
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=(10, 10, 18, 205), outline=(255, 214, 120),
                      width=7)
            import math as _m
            a = _m.radians(-70 + 140 * p)
            d.line([(cx - int(r * 0.8 * _m.cos(a)),
                     cy - int(r * 0.8 * _m.sin(a))),
                    (cx + int(r * 0.8 * _m.cos(a)),
                     cy + int(r * 0.8 * _m.sin(a)))],
                   fill=(255, 214, 120), width=12)
            _tag_pill(d, W - 60, 1268, "CPL", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
        elif tpl == "bokeh_aperture":
            import random as _rnd
            rng = _rnd.Random(7)
            for _ in range(26):
                bx = rng.choice([rng.uniform(40, 260),
                                 rng.uniform(W - 260, W - 40)])
                by = rng.uniform(480, 1220)
                br = rng.uniform(26, 74)
                d.ellipse([bx - br, by - br, bx + br, by + br],
                          fill=(255, 226, 170, int(30 + 90 * p)),
                          outline=(255, 240, 210, int(60 + 120 * p)),
                          width=4)
            _tag_pill(d, W - 60, 1268, "f/1.8", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
        elif tpl == "panning_speed_lines":
            for i, gy in enumerate(range(560, 1200, 90)):
                ln = int((140 + (i % 3) * 90) * (0.3 + 0.7 * p))
                d.line([(40, gy), (40 + ln, gy)],
                       fill=(255, 255, 255, 200), width=8)
                d.line([(W - 40 - ln, gy + 40), (W - 40, gy + 40)],
                       fill=(255, 255, 255, 200), width=8)
            _tag_pill(d, W - 60, 1268, "PANNING", (255, 122, 26, 235),
                      (255, 255, 255), right=True)
        elif tpl == "silhouette_horizon":
            d.line([(0, 1240), (W, 1240)], fill=(255, 176, 32, 230),
                   width=6)
            _tag_pill(d, W - 60, 1268, "SILHOUETTE",
                      (255, 122, 26, 235), (255, 255, 255), right=True)
    # format label channel pill ke neeche, state dahine — dono
    # aankhon wali patti se upar (y324-380)
    d = ImageDraw.Draw(img, "RGBA")
    # Label insaani shabdon mein — raw format id / malformed
    # label screen par kabhi nahi (21 Dec jaanch)
    _label = str(label or "").replace("_", " ").replace("-", " ")
    _label = " ".join(w for w in _label.split()
                      if w.lower() not in ("malformed", "format"))
    _tag_pill(d, 60, 324, (_label.title() or "Edit")[:26],
              (10, 10, 16, 200), (255, 214, 120), size=32)
    _tag_pill(d, W - 60, 324, state, (255, 122, 26, 235),
              (255, 255, 255), right=True, size=32)
    # BEFORE/AFTER sirf split_wipe mein (wahi upar banta hai);
    # baaki template ke apne tag ke upar dohre label kat-te the
    return img


def _ai_photo_edit_images(job, n_lines, out_dir):
    """FrameWala: AI photo (sirf photo-quality route) + asal edit
    filter. Asal before/after jodi na ho toh ye raasta hai
    (Rishabh 16 Dec 11:45). Photo na bane toh ValueError wajah ke
    saath — drawn/mockup fallback kabhi nahi.
    Wapas (images, bg_source)."""
    from PIL import Image, ImageDraw
    import gen_images as _gi
    fmt = str(job.get("format") or "ai_before_after")
    topic = str(job.get("topic") or "FrameWala photo edit")
    assets = os.path.join(out_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    ai_path = job.get("ai_photo_path")
    route = "ai-photo-provided"
    if not (isinstance(ai_path, str) and _safe_image_file(ai_path)):
        ai_path = os.path.join(
            assets, f"{_safe_id(job)}-framewala-ai-photo.jpg")
        _cached_route = None
        if (_safe_image_file(ai_path)
                and os.path.getsize(ai_path) > 20000
                and job.get("_force_regen_photo") is not True):
            _cached_route = (_read_route_safe(ai_path + ".route")
                             or "route-unknown")
        # 4th trial A3: cached photo ka route unknown/draft ho toh
        # pehle seedha ValueError uth jata tha, regeneration kabhi
        # hoti hi nahi thi aur resume par wahi photo phir milti
        # thi. Ab route proof na mile toh nayi photo banao.
        if _cached_route in _gi.PHOTO_QUALITY_ROUTES:
            route = _cached_route
        else:
            if os.environ.get("REEL_FACTORY_NO_NET") == "1":
                raise ValueError(
                    "FrameWala render blocked: AI photo chahiye par "
                    "network band hai (REEL_FACTORY_NO_NET=1) aur "
                    "asal before/after jodi bhi nahi hai")
            import gen_images
            # Run #78 jad: topic/label ("2D Animation") prompt mein
            # ghus kar banned-style crash karata tha, teenon attempt
            # wahi dohrate the. Prompt banne par hi saaf karo; gate
            # (ensure/validate) sakht barkarar hai.
            _topic_clean = sanitize_banned_style(topic)
            _scene = sanitize_banned_style(
                FRAMEWALA_FORMAT_SCENES.get(fmt) or (
                    "a real-life photograph that clearly shows "
                    + _topic_clean))
            _div = job.get("scene_diversity")
            _div_suffix = ""
            if isinstance(_div, dict) and isinstance(
                    _div.get("picks"), dict):
                _div_suffix = (
                    f". Framing: {_div['picks'].get('composition')}, "
                    f"{_div['picks'].get('light')}; keep the scene "
                    "location exactly as described, do not add "
                    "another place")
            prompt = ensure_real_photo_prompt(
                f"{_scene}. This is a real-life photograph for a photo "
                f"editing lesson about {_topic_clean}{_div_suffix}. "
                + _quality_recipes.recipe_photo_suffix("editing", fmt))
            if job.get("_force_regen_photo") is True:
                prompt += _REGEN_PHOTO_SUFFIX
                prompt += _regen_feedback_extra(
                    job.get("_regen_line_feedback"))
            try:
                _q_pref, _q_banned = _quota_photo_routes(job)
                route = gen_images.generate(
                    prompt, ai_path, prefer_route=_q_pref,
                    exclude_routes=_q_banned,
                    # Run #72 jad: yahan _line_force defined hi nahi
                    # tha (woh line-photo loop ka local hai) — har
                    # FrameWala AI-photo koshish NameError par girti
                    # thi aur WAITING_FOR_FREE_QUOTA label ke peeche
                    # chhupti thi. Seed salt ki shart wahi jo upar
                    # prompt suffix ki hai: _force_regen_photo.
                    seed=int(hashlib.sha256(
                        (_safe_id(job) + "|"
                         + (str(job.get("_photo_seed_salt") or "")
                            if job.get("_force_regen_photo") is True
                            else "")
                         ).encode("utf-8")).hexdigest()[:8], 16)
                    % gen_images.MAX_SEED)
            except Exception as exc:
                raise ValueError(
                    "FrameWala render blocked: actual before/after "
                    "jodi nahi hai aur AI photo bhi nahi bani — "
                    f"{exc}") from exc
        if route not in _gi.PHOTO_QUALITY_ROUTES:
            raise ValueError(
                f"FrameWala render blocked: AI photo draft route "
                f"{route} se aayi — sirf Cloudflare photo "
                f"route chalegi, painting/draft band")
    # Run #48 jad: editing photo ka proof banta hi nahi tha,
    # summary mein photo_proof hamesha khaali. Sidecar se asal
    # provider/model/sha proof job mein rakho (quality_gate ke
    # per-line manifest se alag key, woh snap ke liye hai).
    _proof = _read_provenance_sidecar(ai_path + ".json")
    # Run #50 jad: proof 1 entry, visual_reviews 4 (har line ka
    # template) -- gate len(reviews)==len(photo_proof) kabhi mel
    # nahi khata tha. Ek hi asal photo har line ke template ki jad
    # hai, isliye proof har line_id par wahi sach (wahi sha) rakhta
    # hai. Status ready tabhi jab sidecar asal mein verified ho:
    # provider/model/sha teeno gate wale hon, warna missing.
    _verified = (
        isinstance(_proof, dict)
        and (_proof.get("provider"), _proof.get("model"))
        in _gi.APPROVED_PROVIDER_MODELS
        and isinstance(_proof.get("sha256"), str)
        and len(_proof["sha256"]) == 64
        and isinstance(_proof.get("prompt_sha256"), str)
        and len(_proof["prompt_sha256"]) == 64)
    job["editing_photo_proof"] = [{
        "line_id": _i, "route": route,
        "status": "ready" if _verified else "missing",
        "provider": _proof.get("provider")
        if isinstance(_proof, dict) else None,
        "model": _proof.get("model")
        if isinstance(_proof, dict) else None,
        "sha256": _proof.get("sha256")
        if isinstance(_proof, dict) else None,
        "prompt_sha256": _proof.get("prompt_sha256")
        if isinstance(_proof, dict) else None,
        "image_quality": (_proof.get("quality_gate")
                          if isinstance(_proof, dict)
                          and isinstance(_proof.get("quality_gate"), dict)
                          else None)}
        for _i in range(max(1, int(n_lines)))]
    # Edit asal photo par, scrim uske baad dono par barabar —
    # pehle scrim-wali photo par edit lagta tha, farak dab jata tha.
    # Before = original photo jaisi hai waisi — jaan-boojh kar
    # feeka/blur karna nakli comparison hai, band. After = asal
    # edit filter, sudhaar wahi dikhega jo sach mein hua.
    _orig = _cover_image(ai_path, scrim=False)
    before = _orig
    after = apply_edit_filter(_orig, fmt)
    rendered_effect = job.get("rendered_effect")
    if rendered_effect is not None:
        if not isinstance(rendered_effect, dict):
            raise ValueError("rendered effect must be a dict")
        if rendered_effect.get("format") != fmt:
            raise ValueError("rendered effect format does not match job")
        after = apply_recipe_effect(after, rendered_effect)
    label = str(job.get("format_label") or fmt)
    imgs = [_framewala_template(before, after, fmt, idx, n_lines, label)
            for idx in range(n_lines)]
    # B13: ek photo har line ka proof nahi — har line ke asal
    # template frame ka alag sha saboot mein.
    try:
        import io as _io13
        for _i13, _im13 in enumerate(imgs):
            _b13 = _io13.BytesIO()
            _im13.convert("RGB").save(_b13, "PNG")
            if _i13 < len(job.get("editing_photo_proof") or []):
                job["editing_photo_proof"][_i13]["frame_sha256"] = \
                    hashlib.sha256(_b13.getvalue()).hexdigest()
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    source = (f"AI photo via {route} + asal edit filter "
              f"({fmt}/{FRAMEWALA_TEMPLATES.get(fmt, 'split_wipe')})")
    if rendered_effect is not None:
        source += f" + {rendered_effect['signature']}"
    return imgs, source + " before/after"


# WP2d/WP2e: snap per-line asal photo lazmi — hero/borrowed/drawn
# fallback band, missing photo = SnapPhotoUnavailable (WAIT).
SNAP_KINDS = ("song", "shayari", "bakchodi", "snap")
# B7: ek canonical kind soochi — baaki sab yahi se.
CANONICAL_KINDS = ("song", "shayari", "bakchodi", "editing",
                   "ramtech", "snap")
_PHOTO_SIDECAR_MAX_BYTES = 128 * 1024
_MAX_IMAGE_PIXELS_SNAP = 90_000_000


class SnapPhotoUnavailable(Exception):
    def __init__(self, kind, missing, reasons, quota_like=False):
        self.kind = kind
        self.missing = sorted(set(missing))
        self.reasons = list(reasons)
        self.quota_like = bool(quota_like)
        super().__init__(
            f"SnapPhotoUnavailable(kind={kind!r}, missing={self.missing})")


def _looks_like_quota(text, http_code=None, exc=None):
    # B35: structured pehchan pehle — HTTP code / exception class;
    # text mein sirf pakke sanket, "busy/capacity" kabhi nahi.
    code = http_code if isinstance(http_code, int) else getattr(
        exc, "code", None)
    if isinstance(code, int) and not isinstance(code, bool):
        return code in (402, 429)
    if exc is not None and type(exc).__name__ in (
            "QuotaExceeded", "RateLimitError", "ResourceExhausted"):
        return True
    low = str(text).lower()
    if any(m in low for m in ("config error", "invalid config",
                              "busy config")):
        return False
    return any(t in low for t in (
        "http 429", "error 429", "status 429", "429 too many",
        "quota khatm", "quota exceeded", "quota exhausted",
        "rate limit", "too many requests",
        "waiting_for_free_quota", "neurons khatm",
        "neuron quota"))


def _photo_missing_reason_code(text):
    """Photo missing/atak ki wajah ka ek code (Run #81 P0-1/P0-3).

    Gate/annotation mein 'photo nahi mili' jaisi aadhi baat band —
    har line ke saath code aata hai: PROMPT_MISMATCH, PHOTO_SHA_MISMATCH,
    SIDECAR_MISSING, VISION_DEAD, QUOTA_WAIT, INTRA_REEL_DUPLICATE,
    PHOTO_ROUTES_FAILED, PREFETCH/MODEL_DEAD waghera.
    """
    low = str(text or "").lower()
    if not low.strip():
        return ""
    if "intra-reel duplicate" in low:
        return "INTRA_REEL_DUPLICATE"
    if _looks_like_quota(text):
        return "QUOTA_WAIT"
    if "vision model mara" in low or "vision_route_dead" in low \
            or "koi live vision route nahi" in low:
        return "VISION_DEAD"
    if "vision" in low and ("fail" in low or "nahi hua" in low
                             or "missing" in low or "skipped" in low):
        return "VISION_FAIL"
    if any(x in low for x in ("models-list mein missing",
                              "live models-list", "lane band",
                              "dead model")):
        return "MODEL_DEAD"
    if "prompt mismatch" in low:
        return "PROMPT_MISMATCH"
    if "sha256 mismatch" in low:
        return "PHOTO_SHA_MISMATCH"
    if "sidecar missing" in low:
        return "SIDECAR_MISSING"
    if "sidecar" in low and ("malformed" in low or "symlink" in low):
        return "SIDECAR_INVALID"
    if "provider/model" in low:
        return "PROVIDER_PROOF_INVALID"
    if "route" in low and ("not photo-quality" in low or "draft" in low
                           or "unknown" in low or "not allowed" in low):
        return "ROUTE_INVALID"
    if any(x in low for x in ("dims", "portrait", "bytes mismatch",
                              "sidecar version", "sidecar source",
                              "prompt proof missing")):
        return "SIDECAR_MISMATCH"
    if "all routes failed" in low:
        return "PHOTO_ROUTES_FAILED"
    if "generation fail" in low:
        return "PHOTO_GEN_FAIL"
    if "banned" in low:
        return "BANNED_PROMPT"
    return "PHOTO_UNAVAILABLE"


def _read_provenance_sidecar(sidecar_path):
    import json as _json
    if not os.path.isfile(sidecar_path) or os.path.islink(sidecar_path):
        return None
    try:
        if os.path.getsize(sidecar_path) > _PHOTO_SIDECAR_MAX_BYTES:
            return None
        with open(sidecar_path, "r", encoding="utf-8") as f:
            obj = _json.load(f)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def _file_sha256_hex(path):
    import hashlib as _hl
    h = _hl.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _image_portrait_dims(path):
    from PIL import Image
    old = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = _MAX_IMAGE_PIXELS_SNAP
    try:
        with Image.open(path) as im:
            return im.size
    finally:
        Image.MAX_IMAGE_PIXELS = old


def _cached_prompt_sha(expected_prompt):
    """Current prompt ka exact subject-lock SHA (cache match ke liye)."""
    if not isinstance(expected_prompt, str) or not expected_prompt.strip():
        return ""
    try:
        import gen_images as _gi_prompt
        # Run #81 jad: wahi canonical roop jo generate() sidecar mein
        # likhta hai (sanitize + subject-lock). Pehle sanitize chhoot
        # jata tha — regen suffix wale prompt ka trailing '.' sidecar
        # mein strip hota tha aur har verify 'prompt mismatch' deta tha.
        locked = _gi_prompt.canonical_prompt(expected_prompt)
        return hashlib.sha256(locked.encode("utf-8")).hexdigest()
    except Exception:
        return ""


def _verify_cached_line_photo(line_path, route, allowed_routes,
                              expected_prompt=None):
    sidecar_path = line_path + ".json"
    if not os.path.lexists(sidecar_path):
        return False, "sidecar missing"
    if os.path.islink(sidecar_path):
        return False, "sidecar is symlink"
    obj = _read_provenance_sidecar(sidecar_path)
    if obj is None:
        return False, "sidecar malformed/invalid"
    if route not in allowed_routes:
        return False, "route not photo-quality"
    ver = obj.get("version")
    if isinstance(ver, bool) or ver != 2:
        return False, "sidecar version unsupported"
    if obj.get("route") != route:
        return False, "sidecar route mismatch"
    import gen_images as _gi2
    if (obj.get("provider"), obj.get("model")) \
            not in _gi2.APPROVED_PROVIDER_MODELS:
        return False, "provider/model proof missing/not approved"
    if obj.get("source") != "generated":
        return False, "sidecar source unknown"
    try:
        actual_sha = _file_sha256_hex(line_path)
    except Exception:
        return False, "photo unreadable"
    expected_sha = obj.get("sha256")
    if not isinstance(expected_sha, str) or \
            not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha) or \
            expected_sha.lower() != actual_sha.lower():
        return False, "sha256 mismatch"
    prompt_sha = obj.get("prompt_sha256")
    if not isinstance(prompt_sha, str) or \
            not re.fullmatch(r"[a-fA-F0-9]{64}", prompt_sha):
        return False, "prompt proof missing"
    if expected_prompt is not None:
        # Run #68 jad: purani/cached photo ka prompt_sha naye prompt
        # se mel nahi khata tha, par cache verify pass ho jata tha
        # aur quality gate baad mein 'exact prompt SHA-256 proof'
        # se block kar deta tha. Ab cache wahi prompt hone par hi
        # reuse hoga; mismatch par nayi photo banegi.
        _want_prompt_sha = _cached_prompt_sha(expected_prompt)
        if not _want_prompt_sha or prompt_sha.lower() != _want_prompt_sha:
            return False, "prompt mismatch"
    w, h = obj.get("width"), obj.get("height")
    # Guarantee-B 28 Dec: EK kasauti — Agnes square 1024x1024
    # generate() aur song_photo_gate (w>h reject, min 512) dono
    # mein pass tha, par yahan w<h lazmi tha, isliye har square
    # photo verify par gir kar regen loop mein phans jaati thi.
    # Ab portrait YA square, par min-dim 512 wahi jo song gate
    # maangta hai — chhoti photo square ke naam par nahi ghusegi,
    # landscape ab bhi band hai.
    if isinstance(w, bool) or isinstance(h, bool) or \
            not isinstance(w, int) or not isinstance(h, int) or \
            w < 512 or h < 512 or w > h:
        return False, "sidecar dims invalid"
    try:
        iw, ih = _image_portrait_dims(line_path)
    except Exception:
        return False, "photo khuli nahi"
    if iw != w or ih != h:
        return False, "dims mismatch"
    if iw > ih or min(iw, ih) < 512:
        return False, "actual image not portrait/square"
    b = obj.get("bytes")
    if isinstance(b, bool) or not isinstance(b, int) or b <= 0:
        return False, "sidecar bytes invalid"
    try:
        actual_size = os.path.getsize(line_path)
    except OSError:
        return False, "photo size unreadable"
    if b != actual_size:
        return False, "bytes mismatch"
    return True, ""


def _backfill_cached_line_photo(line_path, route, allowed_routes):
    return False, "legacy photo has no verifiable FLUX.2 proof; regenerate"


def _photo_excluded(job, line_path):
    """Package-gate fail wali photo dobara toh nahi aa gayi?

    Guarantee-B item 6: regen plan fail line ki sha256 + dHash
    job mein exclusion ke roop mein rakhta hai. Nayi photo exact
    sha se mile ya dHash distance <= IMAGE_DUP_DIST (wahi ek
    kasauti) par near-duplicate ho toh woh photo qabool nahi —
    caller nayi seed se dobara banayega. Exclusion list na ho /
    malformed ho toh False (purana vyavhaar), solid photo par
    sirf exact sha (media_novelty ka wahi niyam).
    """
    if not isinstance(job, dict):
        return False
    excl_sha = job.get("_photo_exclude_sha256")
    excl_hash = job.get("_photo_exclude_dhash")
    sha_set = ({str(x).lower() for x in excl_sha
                if isinstance(x, str)
                and re.fullmatch(r"[a-fA-F0-9]{64}", x)}
               if isinstance(excl_sha, (list, tuple, set)) else set())
    hash_set = set()
    if isinstance(excl_hash, (list, tuple, set)):
        for x in excl_hash:
            if isinstance(x, str) and re.fullmatch(
                    r"[a-fA-F0-9]{16}", x):
                hash_set.add(int(x, 16))
            elif isinstance(x, int) and not isinstance(x, bool) \
                    and 0 <= x < (1 << 64):
                hash_set.add(x)
    if not sha_set and not hash_set:
        return False
    try:
        if sha_set and _file_sha256_hex(line_path).lower() in sha_set:
            return True
    except Exception:
        return False
    if not hash_set:
        return False
    try:
        from PIL import Image
        import media_novelty as _mn_ex
        with Image.open(line_path) as im:
            if _mn_ex._is_solid(im):
                return False
            dist_max = _mn_ex.IMAGE_DUP_DIST
            new_hash = int(_mn_ex._dhash(im), 16)
    except Exception:
        return False
    return any(bin(new_hash ^ old).count("1") <= dist_max
               for old in hash_set)


class _DeadlinePhotoSkip(Exception):
    """Deadline ke paas photo generation skip — fail nahi, WAITING."""


def backgrounds(job, n_lines, out_dir, lines=None):
    n_lines = _strict_int(n_lines, "n_lines", 1, 2000)  # 1 Jan: koi script/song line-count cap nahi

    if not isinstance(job, dict):
        raise TypeError("job must be a dict")

    kind = job.get("kind")
    if not isinstance(kind, str) or kind not in KNOWN_KINDS:
        raise ValueError("unknown job kind")

    if kind == "ramtech":
        shots = _real_input_images(
            "RAMTECH_SCREENSHOTS_DIR",
            os.path.join(out_dir, "inputs", "ramtech"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "ramtech"))
        if shots:
            # B26: asal screenshot hai toh concept label nahi chipkega.
            job.pop("concept_label", None)
            job.pop("concept_only", None)
            job["visual_source"] = "asal-screenshot"
            # Run #81/#82: asal screenshot ka bhi per-line proof
            # (sha bandha) — bina proof gate pass nahi hoga.
            job["photo_manifest"] = [{
                "line_id": _i, "route": "asal-screenshot",
                "status": "ready", "provider": "asal-before-after",
                "model": "asal-photo",
                "sha256": _file_sha256_hex(shots[_i % len(shots)]),
                "prompt_sha256": _file_sha256_hex(
                    shots[_i % len(shots)]),
                "line": (lines[_i] if isinstance(lines, list)
                         and _i < len(lines) else "")}
                for _i in range(n_lines)]
            return [_cover_image(shots[i % len(shots)])
                    for i in range(n_lines)], \
                f"asal software screenshot x{len(shots)} (painting BAN)"
        # Run #81/#82 jad: screenshot na ho toh drawn concept-demo
        # scene banta tha, photo_proof kabhi banta hi nahi tha aur
        # nightly gate par RamTech hamesha STUCK rehta tha. Ab
        # concept label sach ke saath rahega, par background
        # per-line ASAL photo hoga (neeche snap wala hi raasta:
        # proof manifest + vision review + regen). Drawn scene
        # generation raaste se hata.
        job["visual_source"] = "concept_demo"
        job["concept_label"] = "concept demo"

    if kind == "editing":
        imgs = _real_input_images(
            "EDITING_BEFORE_AFTER_DIR",
            os.path.join(out_dir, "inputs", "editing"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "editing"))
        befores = [i for i in imgs if "before" in os.path.basename(i).lower()]
        afters = [i for i in imgs if "after" in os.path.basename(i).lower()]
        if befores and afters:
            _bsha = _file_sha256_hex(befores[0])
            job["editing_photo_proof"] = [{
                "line_id": _i, "route": "asal-before-after",
                "status": "ready", "provider": "asal-before-after",
                "model": "asal-photo", "sha256": _bsha,
                "prompt_sha256": _bsha}
                for _i in range(max(1, int(n_lines)))]
            return [_before_after_image(befores[i % len(befores)],
                                         afters[i % len(afters)], i)
                    for i in range(n_lines)], \
                f"asal before/after jodi x{min(len(befores), len(afters))}"
        # Rishabh 16 Dec 11:45: asal jodi na ho toh AI se photo
        # banwaye aur usi par asal edit filter se before/after kare.
        # Format har din alag (weekly_queue rotation); drawn/mockup
        # fallback ab bhi band hai.
        return _ai_photo_edit_images(job, n_lines, out_dir)

    safe_job_id = _safe_id(job)
    assets = os.path.join(out_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    # Teen-fix 22 Dec: per-line regen — _regen_line_ids ho toh
    # sirf fail line ki photo dobara bane, pass line cached rahe
    # (quota-killer all-line regen band). List na ho/galat ho toh
    # purana global vyavhaar.
    _regen_ids = job.get("_regen_line_ids")
    _regen_set = ({int(x) for x in _regen_ids
                   if isinstance(x, int) and not isinstance(x, bool)}
                  if isinstance(_regen_ids, (list, tuple, set))
                  and _regen_ids else None)
    force = (os.environ.get("REEL_FACTORY_FORCE_IMAGE") == "1"
             or (job.get("_force_regen_photo") is True
                 and _regen_set is None))
    no_net = os.environ.get("REEL_FACTORY_NO_NET") == "1"
    hero = os.path.join(assets, f"{safe_job_id}-photo-hero.jpg")
    borrowed = None

    imgs, counts, errs = [], {}, []
    photo_manifest = []
    # RamTech bhi per-line asal photo + proof (run #81/#82 jad).
    snap_mode = kind in SNAP_KINDS or kind == "ramtech"
    missing_lines, missing_reasons = [], []
    allowed_routes = set()
    if snap_mode:
        import gen_images as _gen_images
        allowed_routes = set(_gen_images.PHOTO_QUALITY_ROUTES)

    for i in range(n_lines):
        line_path = os.path.join(
            assets, f"{safe_job_id}-photo-line{i + 1}.jpg")
        line_text = lines[i] if isinstance(lines, list) and i < len(lines) else None
        try:
            _ctx = {"topic": job.get("topic") or "",
                    "title": job.get("title") or ""}
            prompt = line_prompt(
                kind, i, line_text, diversity=job.get("scene_diversity"),
                context=_ctx) if kind in LINE_SCENES else None
            if prompt and kind == "ramtech":
                # Occupation/service/problem photo mein dikhe —
                # har RamTech reel ek jaisi dukaan na lage.
                _ctx = [str(job.get(_k) or "").strip()
                        for _k in ("occupation", "service",
                                   "problem")]
                _ctx = [sanitize_banned_style(_c)[:80]
                        for _c in _ctx if _c]
                if _ctx:
                    prompt += (". Business context: "
                               + ", ".join(_ctx))
        except Exception as _lp_e:
            # B7: line_prompt fail traceback nahi, saaf wajah missing.
            prompt = None
            missing_lines.append(i + 1)
            missing_reasons.append(
                f"line{i + 1}: line_prompt fail: {_lp_e}")
            if snap_mode:
                photo_manifest.append({
                    "line_id": i, "path": line_path, "route": None,
                    "status": "missing", "provider": None,
                    "model": None, "sha256": None,
                    "prompt_sha256": None, "prompt": None,
                    "cache_hit": False, "line": line_text or ""})
            continue
        _line_force = force or (
            job.get("_force_regen_photo") is True
            and _regen_set is not None and i in _regen_set)
        if prompt and _line_force:
            _fb = job.get("_regen_line_feedback")
            if isinstance(_fb, dict):
                _fb = _fb.get(i) or _fb.get(str(i)) or _fb.get("*")
            prompt += _REGEN_PHOTO_SUFFIX
            prompt += _regen_feedback_extra(_fb)
            if int(job.get("_regen_attempt") or 0) >= 2:
                prompt += (" Simpler composition: one person only, "
                           "medium shot, hands out of frame, plain "
                           "background.")
        have = (_safe_image_file(line_path)
                and os.path.getsize(line_path) > 20000)
        src = None
        missing_for_line = None
        line_route = None

        if have and not _line_force:
            route = _read_route_safe(line_path + ".route") or "route-unknown"
            line_route = route
            if not snap_mode:
                src = f"cached-line-photo via {route}"
            elif route in allowed_routes:
                ok, why = _verify_cached_line_photo(
                    line_path, route, allowed_routes,
                    expected_prompt=prompt)
                if ok:
                    src = f"cached-line-photo via {route} (prov)"
                elif why == "sidecar missing":
                    ok_back, why_back = _backfill_cached_line_photo(
                        line_path, route, allowed_routes)
                    if ok_back:
                        src = (f"cached-line-photo via {route} "
                               "(legacy prov)")
                    else:
                        missing_for_line = (
                            f"cached photo backfill fail via {route}: "
                            f"{why_back}")
                else:
                    missing_for_line = (
                        f"cached photo verify fail via {route}: {why}")
            elif route in ("pollinations", "ovh-sdxl"):
                missing_for_line = f"cached draft route {route}"
            elif route == "route-unknown":
                missing_for_line = "cached line-photo route-unknown"
            else:
                missing_for_line = f"cached route {route} not photo-quality"
        if src is None and not no_net:
            # Guarantee2-all: photo phase ke andar deadline check
            # nahi tha — pehla render attempt per-line photo
            # (route timeout 180s tak) reserve paar karke step-kill
            # kha sakta tha, jeeta gaana saboot gayab. Deadline mein
            # 4 min se kam bache hon toh nayi photo generation shuru
            # hi nahi hogi (cached photo upar chal chuki hai);
            # missing wajah deadline ke saath record hogi, package
            # WAITING mein preserved rahega, agla run uthayega.
            _dl_epoch = 0.0
            try:
                _dl_epoch = float(os.environ.get(
                    "GENERATION_DEADLINE_EPOCH") or 0)
            except (TypeError, ValueError):
                _dl_epoch = 0.0
            if _dl_epoch > 0:
                import time as _dl_time
                _dl_remain = (_dl_epoch - _dl_time.time()) / 60.0
                if _dl_remain < 4:
                    missing_for_line = (
                        f"deadline mein {_dl_remain:.0f} min bache "
                        "— photo generation agle run mein "
                        "(step-kill se bachav)")
                    src = None
                    # neeche manifest/missing wiring chalegi
                    if snap_mode:
                        pass
                    # generation block skip: no_net jaisa vyavhaar
                    # sirf is line ke liye
                    _skip_gen = True
                else:
                    _skip_gen = False
            else:
                _skip_gen = False
            try:
                if _skip_gen:
                    raise _DeadlinePhotoSkip(missing_for_line)
                import gen_images
                _q_pref, _q_banned = _quota_photo_routes(job)
                for _ex_try in range(3):
                    route = gen_images.generate(
                        prompt, line_path,
                        prefer_route=(_q_pref or ("agnes" if int(
                            job.get("_regen_attempt") or 0) >= 3
                            and "agnes" not in _q_banned else None)),
                        exclude_routes=_q_banned,
                        seed=int(hashlib.sha256(
                            (safe_job_id + "|line" + str(i + 1) + "|"
                             + (str(job.get("_photo_seed_salt") or "")
                                if _line_force else "")
                             + (f"|excl{_ex_try}" if _ex_try else "")
                             + "|nv"
                             + str(job.get("novelty_variation") or 0)
                             ).encode("utf-8")).hexdigest()[:8], 16)
                        % gen_images.MAX_SEED)
                    line_route = route
                    if snap_mode and route not in allowed_routes:
                        raise RuntimeError(f"draft route {route} used")
                    if snap_mode:
                        ok_gen, why_gen = _verify_cached_line_photo(
                            line_path, route, allowed_routes,
                            expected_prompt=prompt)
                        if not ok_gen:
                            raise RuntimeError(
                                f"generated sidecar verify fail: {why_gen}")
                    if not _photo_excluded(job, line_path):
                        break
                    if _ex_try >= 2:
                        raise RuntimeError(
                            "intra-reel duplicate excluded photo "
                            "dobara aayi (near-duplicate exclusion)")
                src = f"generated-line-photo via {route} (prov)"
                # 4th trial A2: cached verify fail ke baad nayi
                # photo ban jaye toh purani missing wajah saaf —
                # warna safal generation par bhi WAITING uth jata tha.
                missing_for_line = None
            except _DeadlinePhotoSkip:
                pass  # C49:OPTIONAL-FEATURE missing_for_line deadline wajah ke saath set hai
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1}: {type(e).__name__}: {e}")[:300])
                if snap_mode:
                    missing_for_line = _scrub_secrets(
                        f"generation fail: {type(e).__name__}: {e}")[:600]

        if snap_mode and missing_for_line is None and src is None:
            missing_for_line = "photo unavailable"
        if snap_mode:
            proof = (_read_provenance_sidecar(line_path + ".json")
                     if src is not None else None)
            photo_manifest.append({
                "line_id": i, "path": line_path, "route": line_route,
                "status": "quota" if missing_for_line and _looks_like_quota(missing_for_line)
                          else ("missing" if missing_for_line else "ready"),
                "provider": proof.get("provider")
                if isinstance(proof, dict) else None,
                "model": proof.get("model") if isinstance(proof, dict) else None,
                "sha256": proof.get("sha256") if isinstance(proof, dict) else None,
                "prompt_sha256": proof.get("prompt_sha256")
                if isinstance(proof, dict) else None,
                "prompt": prompt,
                "image_quality": (proof.get("quality_gate")
                                  if isinstance(proof, dict)
                                  and isinstance(
                                      proof.get("quality_gate"), dict)
                                  else None),
                "cache_hit": bool(proof.get("cache_hit"))
                if isinstance(proof, dict) else False,
                "reason_code": (_photo_missing_reason_code(missing_for_line)
                                if missing_for_line else ""),
                "line": line_text or ""})
        if snap_mode and missing_for_line is not None:
            missing_lines.append(i + 1)
            missing_reasons.append(f"line{i + 1}: {missing_for_line}")
            continue

        if src is not None:
            try:
                imgs.append(_hero_variants(line_path, 1, start=i)[0])
                job.setdefault("_raw_review_images", {})[i] = \
                    _hero_variants(line_path, 1, start=i, scrim=False)[0]
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1} photo khuli nahi: "
                    f"{type(e).__name__}: {e}")[:300])
                if snap_mode:
                    missing_lines.append(i + 1)
                    missing_reasons.append(
                        f"line{i + 1}: photo khuli nahi: "
                        f"{type(e).__name__}: {e}")
                    continue
                imgs.append(_fallback_scene(kind, i, n_lines))
                src = "drawn-fallback (photo fail)"
        elif not snap_mode:
            if _safe_image_file(hero) and os.path.getsize(hero) > 20000:
                imgs.append(_hero_variants(hero, 1, start=i)[0])
                src = "hero-photo (cached fallback)"
            else:
                if borrowed is None:
                    borrowed = _borrowed_hero(job, out_dir) or ""
                if borrowed:
                    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
                    src = ("hero-photo (borrowed "
                           f"{os.path.basename(borrowed)} fallback)")
                else:
                    imgs.append(_fallback_scene(kind, i, n_lines))
                    src = "drawn-fallback"

        if src is not None:
            counts[src] = counts.get(src, 0) + 1

    if snap_mode:
        job["photo_manifest"] = photo_manifest
        # Run #74b: ek reel ke andar bhi do line ki photo ek jaisi
        # (perceptual dhash dist <= 10) nahi honi chahiye — missing_lines
        # chahe khaali ho ya bhari, maujood photos ki dup jaanch hamesha chale.
        if len(photo_manifest) > 1:
            _present_paths = [
                (m.get("path") if m.get("status") == "ready" else None)
                for m in photo_manifest]
            _dup_idxs = _intra_reel_photo_dup_lines(_present_paths)
            if _dup_idxs:
                _existing_missing = set(missing_lines)
                _regen_merged = {
                    int(x) for x in (job.get("_regen_line_ids") or [])
                    if isinstance(x, int) and not isinstance(x, bool)}
                for _di in sorted(_dup_idxs):
                    photo_manifest[_di]["status"] = "missing"
                    _regen_merged.add(_di)
                    if (_di + 1) not in _existing_missing:
                        missing_lines.append(_di + 1)
                        missing_reasons.append(
                            f"line{_di + 1}: intra-reel duplicate photo "
                            "(too similar to an earlier line in this reel)")
                job["photo_manifest"] = photo_manifest
                job["_regen_line_ids"] = sorted(_regen_merged)
    if missing_lines:
        # Run #75: missing line bhi per-line regen mein aaye — warna
        # _regen_line_ids None rehne par retry saari lines dobara
        # banata tha (quota waste) aur pass line cached nahi rehti.
        _miss_merge = {
            int(x) for x in (job.get("_regen_line_ids") or [])
            if isinstance(x, int) and not isinstance(x, bool)}
        for _mi in missing_lines:
            if isinstance(_mi, int) and not isinstance(_mi, bool) and _mi > 0:
                _miss_merge.add(_mi - 1)
        if _miss_merge:
            job["_regen_line_ids"] = sorted(_miss_merge)
        unique = sorted(set(missing_lines))
        reasons, seen = [], set()
        for idx, ln in enumerate(missing_lines):
            if ln not in seen:
                seen.add(ln)
                reasons.append(missing_reasons[idx])
        raise SnapPhotoUnavailable(
            kind, unique, reasons,
            quota_like=any(_looks_like_quota(r) for r in reasons))

    label = "per-line photo: " + ", ".join(
        f"{key} x{count}" for key, count in sorted(counts.items()))
    if errs:
        label += " | router errors: " + " ; ".join(errs)[:300]
    return imgs, label


def backgrounds_with_manifest(job, n_lines, out_dir, lines=None):
    """backgrounds() tuple shape barkarar + photo_manifest side-channel."""
    imgs, label = backgrounds(job, n_lines, out_dir, lines)
    return imgs, label, list(job.get("photo_manifest") or [])


# ------------------------------------------------------------------ audio
# midi note numbers; har kind ka chord progression (sine drone NAHI)
CHORDS = {
    "song": [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)],      # Am F C G
    "shayari": [(57, 60, 64), (53, 57, 60), (50, 53, 57), (52, 56, 59)],   # Am F Dm E
    "bakchodi": [(48, 52, 55), (55, 59, 62), (57, 60, 64), (53, 57, 60)],  # C G Am F
    "editing": [(50, 54, 57), (57, 61, 64), (59, 62, 66), (55, 59, 62)],   # D A Bm G
    "ramtech": [(48, 52, 55), (53, 57, 60), (55, 59, 62), (48, 52, 55)],   # C F G C
}


def _hz(midi):
    midi = _finite_float(midi, 'midi')
    return 440.0 * 2 ** ((midi - 69) / 12)


# --- mood-aware BGM (Batch28, Mercury BGM-MOOD-MATCH draft apply) ---
# Draft ke jo hisse asal code se nahi mile, woh REJECT hue:
# - BPM tempo_range: synthesis mein koi BPM grid nahi hai; asal tempo
#   lever arpeggio beat hai (legacy 0.62/0.78s, seeded family arp_beat),
#   isliye arp_beat_factor hai, nakli BPM daava nahi.
# - romantic "maj7": CHORDS sirf triad hain aur seeded voicing 3-note
#   maanti hai; chautha note jodna dono raaste todta. Romantic = dheema
#   arp + halki pluck, third jaisa hai waisa.
# - dynamic voice ducking envelope: make_music_bed ke paas voice-activity
#   map aata hi nahi; asal ducking BED_GAIN_WITH_VOICE static gain +
#   mix_voice_and_bed hai. Mood sirf gain ceiling neeche clamp karta hai
#   (kabhi upar nahi — gate dheela nahi hota).
MOOD_PROFILES = {
    "sad":      {"gain_ceiling": 0.7,  "arp_beat_factor": 1.45,
                 "pluck_factor": 0.75, "third": "minor"},
    "comedy":   {"gain_ceiling": 1.0,  "arp_beat_factor": 0.62,
                 "pluck_factor": 1.25, "third": "major"},
    "romantic": {"gain_ceiling": 0.85, "arp_beat_factor": 1.18,
                 "pluck_factor": 0.7,  "third": None},
}
VALID_MOODS = frozenset(MOOD_PROFILES)


def _validate_mood(mood):
    """None ya VALID_MOODS mein se ek; baaki sab fail-closed."""
    if mood is None:
        return None
    if not isinstance(mood, str) or mood not in VALID_MOODS:
        raise ValueError(
            f"unknown mood: {mood!r}; expected one of {sorted(VALID_MOODS)}")
    return mood


def _mood_chords(kind, mood):
    """Mood ka third-bias asal CHORDS triad par: sad=minor third,
    comedy=major third, romantic=None (jaisa hai). Root/fifth nahi
    chhedte; ajeeb interval ho toh chord waisa hi (invent nahi)."""
    chords = CHORDS[kind]
    target = {"minor": 3, "major": 4}.get(MOOD_PROFILES[mood]["third"])
    if target is None:
        return chords
    out = []
    for chord in chords:
        interval = chord[1] - chord[0]
        if interval in (3, 4) and interval != target:
            chord = (chord[0], chord[1] + (target - interval), chord[2])
        out.append(chord)
    return out


# --- seeded BGM arrangement families (15 Dec BGM seed-variation draft) ---
# Har family ka register band, pad/bass/pluck/melody balance, harmonic
# brightness, arpeggio octave/density/decay aur gate duty alag hai, taaki
# alag job ka bed asal mein alag bane (sirf transpose se audio_novelty
# ki band-token kasauti nahi badalti thi — probe se sabit).
# (naam, transpose_lo, transpose_hi, pad, bass, pluck, melody,
#  harm2, harm3, arp_octave, arp_beat_s, arp_decay, gate_duty,
#  gate_floor, melody_octave, melody_rest_p)
_BED_FAMILIES = (
    ("mid_tremolo",   -5,  5, 0.20, 0.30, 0.24, 0.20, 0.37, 0.15, 12, 0.62, 5.5, 0.625, 0.12, 12, 0.15),
    ("bright_pluck",   0, 10, 0.12, 0.20, 0.46, 0.24, 0.55, 0.30, 12, 0.39, 7.0, 0.75, 0.25, 12, 0.10),
    ("sparse_bass_arp", -8, 2, 0.15, 0.46, 0.20, 0.16, 0.30, 0.10, 12, 1.10, 4.0, 0.50, 0.10, 12, 0.30),
    ("high_shimmer",   3, 12, 0.17, 0.13, 0.30, 0.28, 0.45, 0.42, 24, 0.46, 6.0, 0.625, 0.18, 12, 0.12),
    ("rhythmic_gated", -2, 8, 0.22, 0.34, 0.27, 0.20, 0.37, 0.15, 12, 0.50, 5.5, 0.375, 0.05, 12, 0.15),
    ("wide_arp",      -6,  6, 0.14, 0.25, 0.40, 0.22, 0.40, 0.18, 12, 0.55, 4.5, 0.625, 0.15, 12, 0.12),
    ("deep_bass",    -14, -2, 0.16, 0.42, 0.26, 0.24, 0.35, 0.18, 12, 0.62, 4.5, 0.50, 0.08, 0, 0.15),
    ("musicbox",       1, 10, 0.07, 0.11, 0.42, 0.36, 0.18, 0.05, 12, 0.66, 3.0, 0.75, 0.30, 12, 0.05),
    ("pulse",         -7,  4, 0.16, 0.52, 0.22, 0.18, 0.32, 0.12, 12, 0.44, 5.0, 0.50, 0.08, 12, 0.20),
    ("glass_pad",      2, 11, 0.24, 0.10, 0.12, 0.22, 0.60, 0.48, 12, 0.90, 3.5, 0.875, 0.35, 12, 0.15),
)


def _validate_bed_seed(seed):
    """Seed str/int ya None. Raw seed meta mein kabhi nahi jata.
    Bool/blank/oversize/control-char/malformed = fail-closed."""
    if seed is None:
        return None
    if isinstance(seed, bool):
        raise TypeError("seed bool nahi ho sakta")
    if isinstance(seed, int):
        if seed.bit_length() > 850:      # ~256 decimal akshar se zyada
            raise ValueError("seed bahut bada hai")
        return str(seed)
    if not isinstance(seed, str):
        raise TypeError("seed str/int/None hona chahiye")
    if not seed.strip():
        raise ValueError("seed khaali nahi ho sakta")
    if len(seed) > 256:
        raise ValueError("seed 256 akshar se bada hai")
    if any(ord(c) < 32 or 127 <= ord(c) < 160 for c in seed):
        raise ValueError("seed mein control character hai")
    return seed


def _seeded_bed_mix(kind, durs, sr, seed_str, chords_override=None,
                    arp_beat_factor=1.0, pluck_factor=1.0):
    """Seed se deterministic arrangement bed. Wahi seed+kind+durations
    = byte-identical (retry idempotent); alag seed = alag family/
    transpose/chord-order/gate/melody. Global random/time/hash() nahi.
    Note cap: pad/melody <=96 midi, pluck <=100 midi."""
    import random
    import numpy as np

    digest = hashlib.sha256(seed_str.encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))
    fam = _BED_FAMILIES[rng.randrange(len(_BED_FAMILIES))]
    (name, tr_lo, tr_hi, pad_g, bass_g, pluck_g, mel_g, harm2, harm3,
     arp_oct, arp_beat, arp_decay, gate_duty, gate_floor,
     mel_oct, mel_rest) = fam
    transpose = rng.randint(tr_lo, tr_hi)
    # seed-specific balance jitter — family ek ho tab bhi spectral
    # shape har job ki alag (band-token kasauti ke liye lazmi)
    pad_g *= rng.uniform(0.55, 1.5)
    bass_g *= rng.uniform(0.55, 1.5)
    pluck_g *= rng.uniform(0.6, 1.7)
    mel_g *= rng.uniform(0.6, 1.7)
    harm2 *= rng.uniform(0.55, 1.7)
    harm3 *= rng.uniform(0.45, 1.9)
    arp_beat *= rng.uniform(0.78, 1.28)
    bass_oct = rng.choice((0, 0, 12))
    # per-chord-position transpose + third alteration: harmony ka
    # rang seed-wise badalta hai, sirf poora bed upar-neeche nahi
    chord_shift = [rng.choice((-4, -2, 0, 0, 2, 4)) for _ in range(4)]
    third_shift = [rng.choice((-1, 0, 0, 1)) for _ in range(4)]
    # formant centre: harmonic emphasis kis band mein hai, ye seed
    # tay karta hai (500..3500 Hz) — spectral shape ka sabse bada farak
    formant_hz = 500 * (7 ** rng.random())
    formant_width = rng.uniform(0.7, 1.6)
    gate_step_s = rng.choice((0.2, 0.25, 0.25, 1 / 3))
    # harmonic rhythm: segment ke andar agla chord kab ghusega
    # (seed-wise alag samay — window alignment tootta hai)
    split_frac = [rng.uniform(0.35, 0.9) for _ in range(8)]
    drone_interval = rng.choice((0, 7, 12, 19, 24))
    drone_gain = rng.uniform(0.04, 0.20)
    drone_trem_hz = rng.uniform(0.08, 1.8)
    mel_g *= 1.45
    pluck_g *= 1.3 * pluck_factor
    pad_g *= 0.85
    arp_beat *= arp_beat_factor
    chords = chords_override if chords_override is not None else CHORDS[kind]
    order = list(range(len(chords)))
    rng.shuffle(order)
    if order == sorted(order) and len(order) > 1:
        order = order[1:] + order[:1]
    # voicing spread: har chord-position ka octave offset (seed-fixed)
    voicing = [rng.choice((-12, -12, 0, 12, 12)) for _ in range(3)]
    arp_order = [rng.randrange(3) for _ in range(16)]
    arp_oct_jump = [rng.choice((0, 12, 12)) for _ in range(16)]
    gate_on = [rng.random() < gate_duty for _ in range(16)]
    if not any(gate_on):
        gate_on[rng.randrange(16)] = True
    gate_phase = rng.randrange(16)
    accents = [rng.uniform(0.65, 1.35) for _ in range(16)]
    mel_step = rng.choice((0.2, 0.25, 0.25, 1 / 3, 0.5))
    # melody pattern: extended chord-tone index ya rest (None)
    mel_pattern = [None if rng.random() < mel_rest else rng.randrange(8)
                   for _ in range(16)]
    if all(m is None for m in mel_pattern):
        mel_pattern[rng.randrange(16)] = rng.randrange(8)
    mel_pan = [rng.uniform(-0.6, 0.6) for _ in range(16)]
    detune = rng.uniform(1.0008, 1.0032)

    total = sum(durs)
    n = int(total * sr)
    mix = np.zeros((n, 2), dtype=np.float64)
    pos = 0
    for ci, dur in enumerate(durs):
        chord = chords[order[ci % len(order)]]
        cshift = chord_shift[ci % 4]
        notes = [min(96, chord[i] + transpose + cshift + voicing[i]
                     + (third_shift[ci % 4] if i == 1 else 0))
                 for i in range(len(chord))]
        m = int(dur * sr)
        if m <= 0:
            pos += m
            continue
        t = np.arange(m) / sr
        env = np.minimum(1, t / 0.45) * np.minimum(1, (dur - t) / 0.55)
        env = np.clip(env, 0, 1) ** 1.3
        seg = np.zeros((m, 2))
        next_chord = chords[order[(ci + 1) % len(order)]]
        split_at = int(m * split_frac[ci % len(split_frac)])
        sub_spans = [(0, split_at, notes, chord, cshift),
                     (split_at, m,
                      [min(96, next_chord[i] + transpose
                           + chord_shift[(ci + 1) % 4] + voicing[i]
                           + (third_shift[(ci + 1) % 4] if i == 1 else 0))
                       for i in range(len(next_chord))],
                      next_chord, chord_shift[(ci + 1) % 4])]
        for lo, hi, sub_notes, sub_chord, sub_shift in sub_spans:
            if hi <= lo:
                continue
            tt = t[lo:hi]
            # sub-chord kinare par chhota crossfade (click nahi)
            xf = np.ones(hi - lo)
            ramp_n = min(int(0.12 * sr), (hi - lo) // 2)
            if ramp_n > 1:
                if lo > 0:
                    xf[:ramp_n] *= np.linspace(0, 1, ramp_n)
                if hi < m:
                    xf[-ramp_n:] *= np.linspace(1, 0, ramp_n)
            for note in sub_notes:               # pad, harmonics + chorus
                f = _hz(note)
                for ch, det in enumerate((1.0, detune)):
                    wave = np.sin(2 * np.pi * f * det * tt)
                    for k_h, base in ((2, harm2), (3, harm3),
                                      (4, harm3 * 0.6), (5, harm3 * 0.35),
                                      (6, harm3 * 0.2)):
                        # formant emphasis: centre ke paas harmonic tez
                        emph = math.exp(
                            -((math.log2(k_h * f / formant_hz)) ** 2)
                            / (2 * formant_width ** 2))
                        wave = wave + base * (0.2 + 3.0 * emph) * np.sin(
                            2 * np.pi * f * k_h * det * tt)
                    seg[lo:hi, ch] += pad_g * wave * xf
            bass_note = sub_chord[0] + transpose + sub_shift - 12 + bass_oct
            bass = bass_g * np.sin(2 * np.pi * _hz(bass_note) * tt) \
                + bass_g * 0.24 * np.sin(2 * np.pi * _hz(bass_note) * 2 * tt)
            seg[lo:hi, 0] += bass * xf
            seg[lo:hi, 1] += bass * xf
        # 16-step gate (0.25s step) pad+bass par, kinare smooth
        step_n = max(1, int(gate_step_s * sr))
        gidx = ((np.arange(m) + pos) // step_n + gate_phase) % 16
        gate = np.where(np.asarray(gate_on)[gidx], 1.0, gate_floor)
        ramp = min(int(0.02 * sr), step_n // 2)
        if ramp > 1:
            for bnd in range(step_n - (pos % step_n), m, step_n):
                lo, hi = max(0, bnd - ramp), min(m, bnd + ramp)
                if hi > lo:
                    gate[lo:hi] = np.linspace(gate[lo], gate[hi - 1],
                                               hi - lo)
        seg *= gate[:, None]
        # arpeggio pluck: seed order/octave/accent
        k = 0
        while k * arp_beat < dur - 0.1:
            slot = k % 16
            note = min(100, chord[arp_order[slot]] + transpose + cshift
                       + arp_oct + arp_oct_jump[slot])
            start = int(k * arp_beat * sr)
            ln = min(m - start, int(0.55 * sr))
            if ln > 0:
                tt = np.arange(ln) / sr
                pluck = (np.sin(2 * np.pi * _hz(note) * tt)
                         + 0.35 * np.sin(2 * np.pi * _hz(note) * 2 * tt)) \
                    * np.exp(-tt * arp_decay) * pluck_g * accents[slot]
                seg[start:start + ln, k % 2] += pluck
                seg[start:start + ln, 1 - k % 2] += pluck * 0.55
            k += 1
        seg *= env[:, None]
        end = min(n, pos + m)
        mix[pos:end] += seg[:end - pos]
        pos += m

    # soft melody line: 16-step pattern poori lambai par, chord ke
    # hisaab se note (segment se chord chunav), pan seed-fixed
    ext_offsets = (0, 1, 2, 0, 1, 2, 0, 2)
    ext_oct = (0, 0, 0, 12, 12, 12, 19, 19)
    bounds, acc = [], 0.0
    for ci, dur in enumerate(durs):
        bounds.append((acc, acc + dur, chords[order[ci % len(order)]]))
        acc += dur
    step_i = 0
    while step_i * mel_step < total - 0.05:
        slot = step_i % 16
        tone = mel_pattern[slot]
        if tone is not None:
            at = step_i * mel_step
            seg_i = next((i for i, (lo, hi, c) in enumerate(bounds)
                          if lo <= at < hi), len(bounds) - 1)
            chord = bounds[seg_i][2]
            note = chord[ext_offsets[tone]] + transpose \
                + chord_shift[seg_i % 4] + mel_oct \
                + ext_oct[tone]
            while note > 96:
                note -= 12
            start = int(at * sr)
            ln = min(n - start, int(mel_step * 1.8 * sr))
            if ln > 0:
                tt = np.arange(ln) / sr
                mel = (np.sin(2 * np.pi * _hz(note) * tt)
                       + 0.30 * np.sin(2 * np.pi * _hz(note) * 2 * tt)) \
                    * np.exp(-tt * 2.8) * mel_g * accents[slot]
                fade = min(int(0.015 * sr), ln // 2)
                if fade > 1:
                    mel[:fade] *= np.linspace(0, 1, fade)
                pan = mel_pan[slot]
                mix[start:start + ln, 0] += mel * (1 - max(pan, 0) * 0.7)
                mix[start:start + ln, 1] += mel * (1 + min(pan, 0) * 0.7)
        step_i += 1
    # seed drone: poori lambai par halki tremolo parat (register seed ka)
    if n > 0:
        tt = np.arange(n) / sr
        drone_note = chords[0][0] + transpose + drone_interval - 12
        trem = 0.55 + 0.45 * np.sin(2 * np.pi * drone_trem_hz * tt)
        drone = drone_gain * trem * (
            np.sin(2 * np.pi * _hz(drone_note) * tt)
            + 0.4 * np.sin(2 * np.pi * _hz(drone_note) * 2 * tt))
        mix[:, 0] += drone
        mix[:, 1] += drone
    return mix, {"family": name, "transpose": transpose}


def make_music_bed(kind, durations, out_wav, gain=1.0, seed=None,
                   mood=None):
    """Chord-progression pad + bass + halki arpeggio pluck, code se.
    Ye music-bed hai, gaya gaana NAHI (woh ACE-Step se aayega).
    gain<1 awaaz ke neeche duck karne ke liye (peak 0.72*gain).
    seed=None: purana synthesis bilkul waisa hi (byte-identical).
    seed mile toh arrangement-family variation (har job ka bed alag);
    raw seed meta mein kabhi nahi, sirf bed_seed_hash + descriptor.
    mood=None: legacy byte-identical. mood sad/comedy/romantic:
    MOOD_PROFILES (gain ceiling sirf neeche clamp, arp tempo, third
    bias); galat mood ValueError (fail-closed, chup fallback nahi)."""
    import numpy as np

    # -- strict input validation -----------------------------------
    seed_str = _validate_bed_seed(seed)
    mood = _validate_mood(mood)
    if kind not in CHORDS:
        raise ValueError(f"unknown kind: {kind!r}")
    gain = _finite_float(gain, 'gain')
    if gain <= 0 or gain > 10:
        raise ValueError(f"gain out of range: {gain}")
    mood_clamped = False
    if mood is not None and gain > MOOD_PROFILES[mood]["gain_ceiling"]:
        gain = MOOD_PROFILES[mood]["gain_ceiling"]
        mood_clamped = True

    if isinstance(durations, (str, bytes, dict)) or not hasattr(durations, '__iter__'):
        raise TypeError("durations must be an iterable of numbers")
    durs = []
    for i, d in enumerate(durations):
        try:
            fd = float(d)
        except (TypeError, ValueError):
            raise ValueError(f"duration[{i}] not numeric: {d!r}")
        if not math.isfinite(fd) or fd < 0:
            raise ValueError(f"duration[{i}] invalid: {fd}")
        durs.append(fd)
    if not durs:
        raise ValueError("durations must not be empty")
    total = sum(durs)
    if total <= 0 or total > 3600:
        raise ValueError(f"total duration {total:g} out of range")

    sr = 44100
    chords = _mood_chords(kind, mood) if mood is not None else CHORDS[kind]
    arp_factor = MOOD_PROFILES[mood]["arp_beat_factor"] if mood else 1.0
    pluck_factor = MOOD_PROFILES[mood]["pluck_factor"] if mood else 1.0
    n = int(total * sr)
    bed_variation = None
    if seed_str is not None:
        mix, bed_variation = _seeded_bed_mix(
            kind, durs, sr, seed_str, chords_override=chords,
            arp_beat_factor=arp_factor, pluck_factor=pluck_factor)
    else:
        mix = np.zeros((n, 2), dtype=np.float64)
        pos = 0
        for ci, dur in enumerate(durs):
            chord = chords[ci % len(chords)]
            m = int(dur * sr)
            t = np.arange(m) / sr
            env = np.minimum(1, t / 0.45) * np.minimum(1, (dur - t) / 0.55)
            env = np.clip(env, 0, 1) ** 1.3
            seg = np.zeros((m, 2))
            for note in chord:                       # pad, harmonics + chorus
                f = _hz(note)
                for ch, det in enumerate((1.0, 1.0018)):
                    seg[:, ch] += (0.30 * np.sin(2 * np.pi * f * det * t)
                                   + 0.11 * np.sin(2 * np.pi * f * 2 * det * t)
                                   + 0.045 * np.sin(2 * np.pi * f * 3 * det * t))
            bass = 0.34 * np.sin(2 * np.pi * _hz(chord[0] - 12) * t) \
                + 0.08 * np.sin(2 * np.pi * _hz(chord[0] - 12) * 2 * t)
            seg[:, 0] += bass; seg[:, 1] += bass
            beat = (0.62 if kind == "bakchodi" else 0.78) * arp_factor
            k = 0
            while k * beat < dur - 0.1:              # arpeggio pluck
                note = chord[k % len(chord)] + 12
                start = int(k * beat * sr)
                ln = min(m - start, int(0.55 * sr))
                tt = np.arange(ln) / sr
                pluck = (np.sin(2 * np.pi * _hz(note) * tt)
                         + 0.35 * np.sin(2 * np.pi * _hz(note) * 2 * tt)) \
                    * np.exp(-tt * 5.5) * 0.20 * pluck_factor
                seg[start:start + ln, k % 2] += pluck
                seg[start:start + ln, 1 - k % 2] += pluck * 0.55
                k += 1
            seg *= env[:, None]
            end = min(n, pos + m)
            mix[pos:end] += seg[:end - pos]
            pos += m


    fade = min(int(0.4 * sr), n // 2)
    if fade > 0:
        mix[:fade] *= np.linspace(0, 1, fade)[:, None]
        mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = np.abs(mix).max() or 1.0
    pcm = (mix / peak * 0.72 * gain * 32767).astype("<i2")
    _atomic_write_wav(out_wav, 2, 2, sr, pcm.tobytes())
    meta = {"chords": len({c for c in chords}), "kind": "chord-pad-music-bed",
            "bed_gain": gain,
            "bed_peak_dbfs": round(20 * math.log10(0.72 * gain), 1),
            "note": "music-bed hai, gaya gaana nahi"}
    if mood is not None:
        meta["bed_mood"] = mood
        meta["mood_gain_clamped"] = mood_clamped
    if seed_str is not None:
        meta["bed_seed_hash"] = hashlib.sha256(
            seed_str.encode("utf-8")).hexdigest()[:8]
        meta["bed_variation"] = bed_variation
    return meta


# ------------------------------------------------------------- voiceover
# Shayari/bakchodi mein asal awaaz; gaana ACE-Step ka hai, RamTech/
# FrameWala abhi bed par hai. REEL_FACTORY_NO_VOICE=1 se band.
VOICE_PROFILES = {
    "shayari": {"voice": "hi-IN-SwaraNeural", "rate": "-8%",
                "pitch": "+2Hz"},
    "bakchodi": {"voice": "hi-IN-MadhurNeural", "rate": "-4%",
                  "pitch": "+0Hz"},
    # 20 Dec Approval shikayat: RamTech/FrameWala mein awaaz hi
    # nahi thi — voice sirf shayari/bakchodi par thi. Dono par
    # Hindi voiceover lazmi, bed neeche duck hoga.
    "ramtech": {"voice": "hi-IN-MadhurNeural", "rate": "+0%",
                "pitch": "+0Hz"},
    "editing": {"voice": "hi-IN-SwaraNeural", "rate": "+0%",
                "pitch": "+0Hz"},
}
VOICE_LEAD = 0.35        # segment shuru hone ke baad awaaz ka intezaar
MISRA_PAUSE = 0.75       # misron ke beech rukna (pakki seekh)
LAST_HOLD = 1.5          # aakhiri misre ke baad hold
BED_GAIN_WITH_VOICE = 0.07   # bed peak ~-25.9dBFS, awaaz ke bahut neeche
# Screen spelling Rishabh ki hai, badlegi nahi; ye sirf bolne ka roop hai
SHAYARI_SPOKEN = {
    "Mohabbat ka khy kasur tha jalim":
        "मोहब्बत का क्या कसूर था ज़ालिम।",
    "Galtiya toh humse hui thi":
        "गलतियाँ तो हमसे हुई थीं।",
    "Tune hi bana diya ishq ko qaatil":
        "तूने ही बना दिया इश्क़ को क़ातिल।",
    "Warna saanson mein bas tu hi thi bas tu hi thi":
        "वरना साँसों में बस तू ही थी, बस तू ही थी।",
}
# saaf awaaz: halka compressor, koi echo nahi, sar-sar ke liye lowpass
VOICE_CHAIN = ("aresample=44100,highpass=f=65,"
               "acompressor=threshold=-22dB:ratio=1.5:attack=12:"
               "release=220,lowpass=f=7500")


def spoken_text(line):
    if not isinstance(line, str):
        raise TypeError(f"line must be str, got {type(line).__name__}")
    return SHAYARI_SPOKEN.get(line, line)


def pronunciation_missing(lines):
    """batch28: jin lines ka Devanagari spoken roop dict mein nahi
    hai, woh list. Shayari mein missing = needs-pronunciation-review
    (fail-closed) — Roman spelling chup-chaap TTS ko nahi jayegi.
    Bakchodi ki azaad lines par ye laagu nahi (wahan fallback hai)."""
    if not isinstance(lines, list):
        return ["<lines list nahi hai>"]
    # Run #48 jad: nayi shayari line map mein na ho toh awaaz
    # hi band thi. Devanagari line Hindi TTS seedha bolta hai;
    # sirf Roman/Hinglish line ko spoken roop chahiye.
    return [line for line in lines
            if not isinstance(line, str)
            or (line not in SHAYARI_SPOKEN
                and not any("\u0900" <= ch <= "\u097f"
                            for ch in line))]


def _tts_python():
    here = os.path.dirname(os.path.abspath(__file__))
    env = os.environ.get("REEL_FACTORY_TTS_PYTHON")
    cands = []
    if env:
        cands.append(env)
    cands += [
        os.path.join(here, "..", "tools", "ttsvenv", "bin", "python"),
        "/tmp/ttsvenv/bin/python",
        sys.executable,
        "/usr/bin/python3",
        "/usr/bin/python",
    ]
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.abspath(c)
    raise RuntimeError("no suitable TTS python executable found")


def _read_wav_mono(path):
    """Decode any audio to mono float32, strict and fast."""
    try:
        proc = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', path,
             '-f', 'f32le', '-ar', '44100', '-ac', '1', '-'],
            capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError('ffmpeg timeout while decoding audio')
    if proc.returncode != 0:
        msg = (proc.stderr or b'').decode('utf-8', errors='replace').strip()
        raise RuntimeError('ffmpeg decode failed: ' + _scrub_error(msg))
    raw = proc.stdout
    if len(raw) % 4 != 0:
        raise RuntimeError('ffmpeg produced invalid sample frame size')
    import numpy as np
    return np.frombuffer(raw, dtype=np.float32).copy()


import re as _re
import socket
import stat
from glob import glob as _glob
import time
from pathlib import Path
import shutil
_VOICE_RE = _re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")
_RATE_RE = _re.compile(r"^[+-]\d+%$")
_PITCH_RE = _re.compile(r"^[+-]\d+Hz$")


def validate_voice_profile(prof):
    """Voice naam/rate/pitch jaanch — galat profile par TTS chup-chaap
    fail hone ke bajaye saaf wajah (ChatGPT P0)."""
    problems = []
    if not isinstance(prof, dict):
        return ["voice profile not a dict"]
    voice = prof.get("voice")
    rate = prof.get("rate")
    pitch = prof.get("pitch")
    if not isinstance(voice, str) or not _VOICE_RE.match(voice):
        problems.append(f"voice naam galat: {voice!r} "
                        "(hi-IN-SwaraNeural jaisa chahiye)")
    if not isinstance(rate, str) or not _RATE_RE.match(rate):
        problems.append(f"rate galat: {rate!r} (-8% jaisa)")
    if not isinstance(pitch, str) or not _PITCH_RE.match(pitch):
        problems.append(f"pitch galat: {pitch!r} (+2Hz jaisa)")
    return problems


def validate_voice_part(part, line):
    """Bani awaaz asal hai: lambai, peak, khamoshi nahi."""
    problems = []
    if not isinstance(part, dict):
        return ["voice part not a dict"]
    try:
        dur = float(part.get("duration") or 0)
    except (TypeError, ValueError):
        dur = float('nan')
    if not math.isfinite(dur) or not (0.4 <= dur <= 20):
        problems.append(f"awaaz lambai {dur!r}s ajeeb hai ({line!r})")
    try:
        peak = float(part.get("peak") or 0)
    except (TypeError, ValueError):
        peak = float('nan')
    if not math.isfinite(peak) or peak < 0.05:
        problems.append(f"awaaz lagbhag khamosh hai ({line!r})")
    return problems



def _kokoro_voice_fallback(spoken, voice, mp3_path):
    """Edge-TTS fail par Kokoro-82M Hindi (Apache-2.0) fallback.
    Package na ho toh saaf wajah — nakli awaaz kabhi nahi."""
    try:
        from kokoro import KPipeline
    except Exception as e:
        raise RuntimeError(
            "Kokoro fallback uplabdh nahi (package nahi): "
            + type(e).__name__)
    pipeline = KPipeline(lang_code="h")
    kokoro_voice = "hf_alpha" if "Swara" in str(voice) else "hm_omega"
    chunks = []
    for _gs, _ps, audio in pipeline(spoken, voice=kokoro_voice):
        chunks.append(audio)
    if not chunks:
        raise RuntimeError("Kokoro ne audio nahi diya")
    import numpy as _np
    import subprocess as _sp
    samples = _np.concatenate(
        [_np.asarray(c, dtype=_np.float32) for c in chunks])
    pcm = (_np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    _sp.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le",
             "-ar", "24000", "-ac", "1", "-i", "-",
             "-codec:a", "libmp3lame", mp3_path],
            input=pcm, check=True, capture_output=True, timeout=120)
    if not os.path.isfile(mp3_path) or os.path.getsize(mp3_path) <= 2000:
        raise RuntimeError("Kokoro MP3 khaali bani")
    return mp3_path


def synth_voice(lines, kind, assets_dir):
    """Har line poori EK saans mein Edge TTS se. Returns list of
    {samples(float32 mono), duration, peak, spoken}. Cache assets/voice
    mein — wahi line dobara quota nahi khaati. Fail ho toh exception,
    caller imaandaari se gate block karega."""
    import time
    import numpy as np
    import hashlib

    if kind not in VOICE_PROFILES:
        raise ValueError(f"unknown voice kind: {kind!r}")
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a non-empty list of strings")
    for line in lines:
        if not isinstance(line, str) or not line.strip():
            raise ValueError(f"invalid line: {line!r}")
    if kind == "shayari":
        _missing = pronunciation_missing(lines)
        if _missing:
            raise RuntimeError(
                "needs-pronunciation-review: SHAYARI_SPOKEN mein "
                f"spoken roop nahi hai: {_missing!r}")

    assets_dir = _safe_assets_dir(assets_dir)
    prof = VOICE_PROFILES[kind]
    _vp = validate_voice_profile(prof)
    if _vp:
        raise RuntimeError("voice profile galat: " + "; ".join(_vp))

    here = os.path.dirname(os.path.abspath(__file__))
    tunnel = os.path.join(here, "edge_tts_tunnel.py")
    vdir = os.path.join(assets_dir, "voice")
    os.makedirs(vdir, exist_ok=True)

    tts_python = _tts_python()
    # B30: kul TTS seema — 3 try x 90s x har line anant nahi.
    import time as _time_b30
    try:
        _tts_budget = max(30.0, float(os.environ.get(
            "TTS_TOTAL_BUDGET_S", "240")))
    except Exception:
        _tts_budget = 240.0
    _tts_deadline = _time_b30.monotonic() + _tts_budget
    parts = []
    for line in lines:
        spoken = spoken_text(line)
        key = hashlib.sha1(
            f"{prof['voice']}|{prof['rate']}|{prof['pitch']}|{spoken}"
            .encode()).hexdigest()[:16]
        mp3 = os.path.join(vdir, f"{kind}-{key}.mp3")
        wav = os.path.join(vdir, f"{kind}-{key}.wav")

        # Generate mp3 if cache missing / invalid / oversize
        if not _safe_cache_file(mp3, 2000):
            last = None
            for attempt in range(3):
                _remain = _tts_deadline - _time_b30.monotonic()
                if _remain <= 5:
                    raise RuntimeError(
                        f"TTS kul budget {_tts_budget:.0f}s khatm — "
                        "awaaz blocked wajah ke saath")
                try:
                    _r = subprocess.run(
                        [tts_python, tunnel, spoken, prof["voice"], mp3,
                         prof["rate"], prof["pitch"]],
                        capture_output=True, text=True,
                        timeout=min(90, _remain))
                    if _r.returncode != 0:
                        err = (_r.stderr or _r.stdout or "").strip()[-300:]
                        raise RuntimeError(
                            "edge-tts tunnel fail: "
                            + (_scrub_error(err) or f"exit {_r.returncode}"))
                    if os.path.getsize(mp3) > 2000:
                        break
                    raise RuntimeError("TTS khaali file")
                except Exception as e:
                    last = e
                    time.sleep(2 + attempt * 2)
            else:
                try:
                    _kokoro_voice_fallback(spoken, prof["voice"], mp3)
                except Exception as _ke:
                    # B30: ek hi wajah — Edge fail + halka backup
                    # uplabdh nahi (Kokoro bhaari torch, package
                    # mein nahi; daava nahi, saaf blocked).
                    raise RuntimeError(
                        "awaaz blocked: Edge TTS fail aur offline "
                        "backup uplabdh nahi (Kokoro package nahi "
                        f"hai) — {last}")
        else:
            # Make sure mp3 is not a symlink and regenerate if it is
            if os.path.islink(mp3):
                os.unlink(mp3)
                return synth_voice(lines, kind, assets_dir)  # retry fresh

        # Convert to wav if missing or invalid
        if not _safe_cache_file(wav, 2000):
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", mp3,
                     "-af", VOICE_CHAIN, "-ar", "44100", "-ac", "1", wav],
                    capture_output=True, timeout=60, check=True)
            except subprocess.CalledProcessError as e:
                msg = (e.stderr or b"").decode("utf-8", errors="replace").strip()
                raise RuntimeError("ffmpeg voice conversion failed: "
                                   + _scrub_error(msg))

        x = _read_wav_mono(wav)
        idx = np.where(np.abs(x) > 0.012)[0]      # kinare ki khamoshi kaato
        _trim_start = 0
        if len(idx):
            _trim_start = max(0, idx[0] - 900)
            x = x[_trim_start:idx[-1] + 1600]
        f = int(0.02 * 44100)                     # click na aaye
        if len(x) > 2 * f:
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        rms = float(np.sqrt(np.mean(x ** 2))) or 1.0
        gain = min(10 ** (-19 / 20) / rms, 0.90 / (np.abs(x).max() or 1))
        x = (x * gain).astype(np.float32)
        part = {"samples": x, "duration": round(len(x) / 44100, 3),
                "peak": round(float(np.abs(x).max()), 3),
                "spoken": spoken}
        # Asal caption timing Edge WordBoundary sidecar se (27 Dec
        # jad: pehle caption shabd-lambai andaze par chalta tha).
        # Trim offset ghata kar timings katai hui awaaz se milti
        # hain. Sidecar na mile (purana cache/Kokoro) toh source
        # "estimate" saaf record hota hai, jhootha asal daava nahi.
        part["caption_timing_source"] = "estimate"
        try:
            from caption_timing import align_to_line, load_sidecar
            _bounds = load_sidecar(mp3)
            if _bounds:
                _timings, _src = align_to_line(
                    line, _bounds,
                    trim_offset=_trim_start / 44100,
                    voice_duration=part["duration"])
                if _timings:
                    part["word_timings"] = _timings
                    part["caption_timing_source"] = _src
        except Exception as _cexc:
            part["caption_timing_error"] = type(_cexc).__name__
        _bad = validate_voice_part(part, line)
        if _bad:
            raise RuntimeError("voice validation fail: " + "; ".join(_bad))
        parts.append(part)
    return parts


def mix_voice_and_bed(parts, offsets, bed_wav, total, out_wav):
    """Voice (centre) + ducked bed ek stereo wav mein. Peak 0.94 se
    upar ho toh poora mix neeche — clipping zero."""
    import numpy as np
    sr = 44100

    # Validate parts
    if not isinstance(parts, list) or not parts:
        raise ValueError("parts must be a non-empty list")
    if not isinstance(offsets, (list, tuple)) or len(offsets) != len(parts):
        raise ValueError("offsets must match parts length")
    for i, off in enumerate(offsets):
        off = _finite_float(off, f"offset[{i}]")
        if off < 0 or off > 3600:
            raise ValueError(f"offset[{i}] out of range: {off}")
    total = _finite_float(total, "total")
    if total <= 0 or total > 3600:
        raise ValueError(f"total out of range: {total}")
    if not os.path.isfile(bed_wav):
        raise ValueError(f"bed_wav not found: {bed_wav}")

    bed = _read_wav_stereo(bed_wav)
    n = int(total * sr)
    mix = np.zeros((n, 2), dtype=np.float32)
    m = min(n, len(bed))
    mix[:m] += bed[:m]

    for part, off in zip(parts, offsets):
        if not isinstance(part, dict) or "samples" not in part:
            raise ValueError("malformed voice part")
        x = part["samples"]
        if not isinstance(x, np.ndarray) or x.dtype != np.float32:
            raise ValueError("voice samples must be float32 ndarray")
        if not np.all(np.isfinite(x)):
            raise ValueError("voice samples contain NaN/inf")
        a = int(off * sr)
        b = min(n, a + len(x))
        if b > a:
            mix[a:b, 0] += x[:b - a]
            mix[a:b, 1] += x[:b - a]
    peak = float(np.abs(mix).max()) or 1.0
    if peak > 0.94:
        mix *= 0.94 / peak
        peak = 0.94
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    _atomic_write_wav(out_wav, 2, 2, sr, pcm.tobytes())
    return round(peak, 3)


# ------------------------------------------------------------ quality gate
def image_detail(img):
    """Blank gradient pakadne ka metric: padosi pixel ka ausat farak.
    Naapa hua: v1 blank gradient 0.94, asal photo variant 1.96-2.35
    (scrim ke baad), drawn scene 3.5+. Threshold beech mein 1.6."""
    import numpy as np
    try:
        a = np.asarray(img.convert("L").resize((270, 480)), dtype=float)
        return float((np.abs(np.diff(a, axis=1)).mean()
                      + np.abs(np.diff(a, axis=0)).mean()) / 2)
    except Exception:
        return 0.0


DETAIL_MIN = 1.6


def photo_review_key(img):
    """Hash exact RGB pixels so visual approval cannot outlive an image edit."""
    if not hasattr(img, "convert") or not hasattr(img, "width") \
            or not hasattr(img, "height"):
        raise ValueError("review image is malformed")
    rgb = img.convert("RGB")
    h = hashlib.sha256()
    h.update(f"{rgb.width}x{rgb.height}:".encode("ascii"))
    h.update(rgb.tobytes())
    return h.hexdigest()


def _visual_review_gate(bg_images, lines, kind, visual_reviews):
    required = []
    reasons = []
    if kind not in ("song", "shayari", "bakchodi", "editing", "snap",
                    "ramtech"):
        return required, reasons

    by_line = {}
    if isinstance(visual_reviews, list):
        for review in visual_reviews:
            if not isinstance(review, dict):
                continue
            line_id = review.get("line_id")
            if isinstance(line_id, int) and not isinstance(line_id, bool):
                if line_id not in by_line:
                    by_line[line_id] = review
                else:
                    by_line[line_id] = None

    for i, img in enumerate(bg_images):
        try:
            key = photo_review_key(img)
        except (AttributeError, TypeError, ValueError):
            key = None
            reasons.append(f"line {i}: image cannot be visually reviewed")
        line = lines[i] if i < len(lines) and isinstance(lines[i], str) else ""
        required.append({"line_id": i, "image_sha256": key,
                         "expected_subject":
                             sanitize_banned_style(line) if line else line})
        if key is None:
            continue
        review = by_line.get(i)
        if review is None:
            reasons.append(f"line {i}: exact-image visual review missing")
            continue
        if review.get("image_sha256") != key:
            reasons.append(f"line {i}: visual review is for another image")
            continue
        if review.get("subject_match") is not True:
            reasons.append(f"line {i}: requested subject not visually verified")
        if review.get("photorealistic") is not True:
            reasons.append(f"line {i}: real-photo appearance not verified")
        if review.get("face_status") not in ("not_present", "uncropped"):
            reasons.append(f"line {i}: face missing/cropped/uncertain")
        if review.get("detail_ok") is not True:
            reasons.append(f"line {i}: visual detail not verified")
        if review.get("natural_appearance") is not True:
            reasons.append(f"line {i}: natural face/skin appearance not verified")
        if review.get("anatomy_ok") is not True:
            reasons.append(f"line {i}: hand/face/limb anatomy not verified")
        if review.get("text_free") is not True:
            reasons.append(f"line {i}: generated text/banner/logo not verified absent")
        # Model ki apni wajah (producer route/reason) — fail par
        # Approval mein dikhe ki image mein asal mein kya tha.
        # Run #58 jad: wajah sirf subject/photorealistic/detail
        # fail par dikhti thi, text_free-only fail (line 1) ki
        # asal wajah kahin nahi aayi — jad andhere mein rahi.
        # Ab koi bhi field fail ho toh wajah saath jayegi.
        _vr_reason = review.get("reason")
        if isinstance(_vr_reason, str) and _vr_reason.strip() and (
                any(review.get(f) is not True for f in
                    ("subject_match", "photorealistic", "detail_ok",
                     "natural_appearance", "anatomy_ok", "text_free"))
                or review.get("face_status") not in
                ("not_present", "uncropped")):
            reasons.insert(0,
                f"line {i}: visual review wajah "
                f"({review.get('route') or 'vision'}): "
                + _scrub_secrets(_vr_reason)[:400])

    if isinstance(visual_reviews, list) and len(visual_reviews) != len(bg_images):
        reasons.append("visual review count does not match image count")
    return required, reasons


# ------------------------------------------------- visual review producer
# Batch28 (15 Dec): gate tha par producer kahin nahi tha — job
# ["visual_reviews"] koi bharta hi nahi tha, isliye har snap/editing
# reel 'exact-image visual review missing' par rukti thi. Producer
# Gemini vision route hai (channel-manager ki apni GEMINI_API_KEY,
# Madhav ki nahi; nightly.yml env mein GEMINI_API_KEY +
# NVIDIA_API_KEY dono pehle se hain).
# 16 Dec sudhaar (seed snap reel phir bhi blocked, media_url khaali):
# jad ye thi ki producer ka har fail chup-chaap None ho jata tha —
# key nahi / HTTP 429 / parse fail, sab ka ek hi generic gate
# message 'exact-image visual review missing', asal wajah kahin
# dikhti hi nahi thi, aur dusra vision route (NVIDIA Nemotron VL)
# istemal hi nahi hota tha. Ab: Gemini fail -> NVIDIA vision
# fallback, aur dono fail hon toh saaf wajah job
# ["visual_review_error"] mein jaati hai jo gate reasons ->
# generation_error tak pahunchti hai. Gate phir bhi fail-closed:
# nakli review kabhi nahi banta, wajah sirf sach bolti hai.
# image_sha256 file-bytes ka nahi photo_review_key (exact RGB
# pixel) hash hai, aur hash model se kabhi nahi liya jata — yahi
# code bandhta hai. Ek image = ek call per route, retry nahi
# (quota guard); jo route ek baar HTTP/auth/quota par mare, baaki
# lineon par woh route dobara nahi jalaya jata.
_VISUAL_REVIEW_KINDS = ("song", "shayari", "bakchodi", "editing", "snap", "ramtech")
# B19 pakka niyam: pehli raay negative ho toh dusre PROVIDER se
# ek dusri raay (negative cap); koi provider poora pass bole toh
# pass, warna pehli negative. Saari raay vision_opinions mein
# record — pass-shopping chhupa nahi, hadd bandhi hai.
VISION_SECOND_OPINION_RULE = (
    "negative par dusre provider se ek dusri raay; poora pass "
    "bole toh pass warna pehli negative; saari raay record")
# Producer wajah ka ek hi cap. 17 Dec precise lane mein 2000 tha,
# par Copilot audit ne pakda: 24 line x 5 route ki wajah 2000 mein
# kat sakti hai — wajah poori dikhni chahiye, cap sirf state
# bloat rokne ke liye hai (24 line ka poora hisaab ismein aa
# jata hai). Sab jagah yahi constant.
VISUAL_REVIEW_ERROR_MAX = 60000
_FACE_STATUSES = ("not_present", "uncropped", "cropped", "missing",
                  "uncertain")
_GEMINI_MODEL_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_NVIDIA_MODEL_RE = re.compile(r"^[A-Za-z0-9._/-]+$")
try:
    from vision_models import (ZHIPU_VISION_MODEL as _ZHIPU_VISION_MODEL,
                               gemini_review_models,
                               nvidia_review_models,
                               active_vision_routes,
                               CLOUDFLARE_VISION_MODEL_DEFAULT,
                               OPENROUTER_VISION_MODELS, ZHIPU_ENDPOINTS,
                               openrouter_allow, openrouter_record,
                               cloudflare_vision_allow,
                               cloudflare_vision_call_limit,
                               cloudflare_vision_count,
                               increment_cloudflare_vision_count)
except ImportError:  # package-style import par bhi chale
    from pipeline.vision_models import (
        ZHIPU_VISION_MODEL as _ZHIPU_VISION_MODEL,
        gemini_review_models, nvidia_review_models,
        active_vision_routes, CLOUDFLARE_VISION_MODEL_DEFAULT,
                               OPENROUTER_VISION_MODELS, ZHIPU_ENDPOINTS,
                               openrouter_allow, openrouter_record,
        cloudflare_vision_allow, cloudflare_vision_call_limit,
        cloudflare_vision_count, increment_cloudflare_vision_count)
_NVIDIA_VISION_MODEL = nvidia_review_models({})[0]
# Global review lock (17 Dec Copilot finding 4): Zhipu concurrency
# 1 hai aur baaki provider quota bhi — review ek samay par ek hi
# chale, chahe caller kitne thread se bulaye.
import threading as _threading
_VISUAL_REVIEW_LOCK = _threading.Lock()


# B18: vision kasauti scene-prompt se bandhi — line bhaav ke liye,
# scene asal subject ke liye. ensure_visual_reviews manifest se
# line->scene bhar deta hai; prompt mein dono dikhenge.
_VISION_SCENE_BY_LINE = {}


def _vision_prompt(line, kind, scene=None):
    # Run #58 jad (FrameWala editing, 3 attempt fail): frame
    # _framewala_template ka composited frame hai — asal photo par
    # code se bane editor overlay (BEFORE/AFTER/label pill, slider
    # panel, tag) har attempt mein wahi rehte hain, photo regen
    # unhe badalta hi nahi. Purana prompt pehle sakht paribhasha
    # deta tha ("text_free true only if no generated words...",
    # "photorealistic true only if real-life photograph") aur
    # "when unsure answer false", editing chhoot sabse aakhir mein
    # chipki thi — model ne overlay text ko hi generated text aur
    # blend/split composite ko synthetic maan kar line 1/3 par
    # text_free=false, line 3 par photorealistic=false diya, teen
    # nayi photo par bhi wahi nateeja. Ab editing mein chhoot
    # pehle, paribhashaon ke andar, aur overlay ki poori suchi ke
    # saath hai; fail-closed barkarar — photo ke andar ka asal
    # generated text/logo/watermark ya painting/cartoon/3D ab bhi
    # false hi hoga. Non-editing prompt shabd-dar-shabd waisa hi.
    if kind == "editing":
        return (
            "You are a strict visual reviewer for a photo-editing "
            "before/after frame. FIRST understand what you are "
            "looking at: this frame is a real-life photograph with "
            "editor UI drawn over it by our own template code. The "
            "intended subject line is: "
            + json.dumps(_scrub_secrets(line)[:500])
            + " (kind: editing). It is an editing instruction or "
            "call-to-action, not a literal scene. "
            "KNOWN EDITOR OVERLAYS — these are drawn by us, are "
            "expected, and must be IGNORED when judging every "
            "field: a format-name label pill (its text can be ANY "
            "format title such as 'Hanle Milky Way', 'Bhopal HDR', "
            "'Portrait grade', 'Monsoon black and white', 'Thali "
            "white balance' — never treat that pill as generated "
            "text inside the photo) and a BEFORE / "
            "EDIT... / AFTER state pill near the top; BEFORE/AFTER "
            "pills near the bottom; one format tag pill "
            "such as RANG, B&W, CROP, CROP DONE, PANORAMA, TEDHA, "
            "SEEDHA, MACRO DETAIL, EV +0.0 to EV +2.0, WHITE "
            "BALANCE, HDR, MILKY WAY, ND 2.0s, FLASH, CPL, f/1.8, "
            "PANNING or SILHOUETTE; a slider panel with the words "
            "Roshni, Rang, Safai; meter, dial, histogram panel, "
            "crop/straighten guide lines, letterbox bars, a "
            "magnifier circle, bokeh circles, speed lines, a "
            "flash burst, a split-wipe or diagonal split line "
            "with a <> handle, and a before/after blend or "
            "filter difference between parts of the frame (that "
            "difference is the edit being taught). "
            "DECISION RULES: (1) If the only words or graphics "
            "present are the known editor overlays above, "
            "text_free is true — overlay text is not generated "
            "text. (2) Judge photorealistic on the underlying "
            "photograph only: overlays, blend/ghost transition, "
            "split halves and filter difference do not make it "
            "synthetic. (3) Answer false only for a defect in "
            "the underlying photograph itself. "
            "Look at the image and answer ONLY with a JSON "
            "object, no other text, with exactly these keys: "
            '"subject_match" (true when the underlying photograph '
            "is a clear real-life photo suitable as the subject "
            'of that editing lesson), "photorealistic" (true if '
            "the underlying photograph looks like a real-life "
            "photograph, ignoring the known overlays; false only "
            "if the underlying scene itself is a painting, "
            'cartoon, 3D render or AI illustration), '
            '"natural_appearance" (true only if skin and faces '
            "in the underlying photograph have natural texture "
            'and are not airbrushed or synthetic-looking), '
            '"anatomy_ok" (true only if visible hands, fingers, '
            "faces and limbs in the underlying photograph are "
            "anatomically plausible, with no fused/missing/extra "
            'fingers), "text_free" (true if the underlying '
            "photograph contains no generated words, captions, "
            "text bands, logos or watermarks — the known editor "
            "overlays listed above do NOT count; false only for "
            "text/logo/watermark inside the photograph itself "
            "beyond those overlays), "
            '"face_status" (one of "not_present", "uncropped", '
            '"cropped", "missing", "uncertain" — uncropped only '
            "if every face in the underlying photograph is fully "
            'inside the frame), "detail_ok" (true only if the '
            "underlying photograph is sharp and detailed, not "
            'blank, blurred or a plain gradient), "reason" (one '
            "short sentence saying what the underlying photograph "
            "shows; if any field is false, name the exact defect "
            "in the photograph itself, e.g. the exact generated "
            "word/logo you saw or why it is not a real photo). "
            "When unsure about the underlying photograph, answer "
            "false / uncertain; the mere presence of the known "
            "editor overlays is never a reason to answer false.")
    _scene = scene or _VISION_SCENE_BY_LINE.get(str(line or ""))
    _scene_txt = ""
    if kind == "ramtech":
        # RamTech frame asal dukaan/business photo ya asal
        # software screenshot hota hai, concept-demo label ke
        # saath. Screenshot ki asal UI / dukaan ka asal mahaul
        # generated text nahi hai; photo ke andar ka nakli
        # generated shabd/logo/watermark ab bhi false hoga.
        _scene_txt = (
            " This is a RamTech business frame: a real shop/"
            "business photograph or a real software screenshot "
            "shown as a labelled concept demo. Judge the "
            "underlying real scene; a real screenshot UI is not "
            "generated text, but invented words, logos or "
            "watermarks inside a photograph are still a defect.")
    if isinstance(_scene, str) and _scene.strip():
        _scene_txt = (
            " The photo was generated from this scene prompt, which "
            "is the authority for subject/place/clothing: "
            + json.dumps(_scrub_secrets(
                sanitize_banned_style(_scene))[:700])
            + ". Judge subject_match against that scene first and "
            "the line mood second; a faithful visual metaphor of "
            "the line (empty chair/road/steps for loss or waiting) "
            "is a match, an unrelated subject is not.")
    return (
        "You are a strict visual reviewer for a short-video background "
        "photo. The intended subject line is: "
        + json.dumps(_scrub_secrets(
            sanitize_banned_style(str(line or "")))[:500])
        + " (kind: " + kind + ")." + _scene_txt
        + " Look at the image and answer ONLY "
        "with a JSON object, no other text, with exactly these keys: "
        '"subject_match" (true if the image clearly shows the '
        'intended subject/scene OR a faithful visual metaphor of '
        'the line mood — e.g. an empty chair/road/steps for loss '
        'or waiting lines is a match; false only if the subject '
        'is unrelated to the line), "photorealistic" (true only if it '
        "looks like a real-life photograph, not a painting, cartoon, "
        '3D render or AI illustration), "natural_appearance" (true '
        "only if skin and faces have natural texture and are not "
        'airbrushed or synthetic-looking), "anatomy_ok" (true only '
        "if visible hands, fingers, faces and limbs are anatomically "
        'plausible, with no fused/missing/extra fingers), "text_free" '
        " (true only if there are no generated words, captions, text "
        'bands, logos or watermarks), "face_status" (one of '
        '"not_present", "uncropped", "cropped", "missing", '
        '"uncertain" — uncropped only if every face is fully inside '
        'the frame), "detail_ok" (true only if the image is sharp '
        "and detailed, not blank, blurred or a plain gradient), "
        '"reason" (one short sentence saying what the image actually '
        "shows and why it passes or fails). "
        "When unsure, answer false / uncertain.")


def _vision_thumb(img):
    """(exact-pixel review_key, jpeg base64) — review usi image se
    bandha hai jo gate dekhega, thumbnail sirf model ko jaata hai."""
    review_key = photo_review_key(img)
    thumb = img.convert("RGB")
    scale = min(1024 / thumb.width, 1365 / thumb.height, 1.0)
    if scale < 1.0:
        thumb = thumb.resize(
            (max(1, round(thumb.width * scale)),
             max(1, round(thumb.height * scale))))
    buf = io.BytesIO()
    thumb.save(buf, format="JPEG", quality=88)
    return review_key, base64.b64encode(buf.getvalue()).decode("ascii")


def build_visual_proof(verdict, model, sha256):
    """API fields ko system-proof object mein badlo.
    Vision API sha256 return na kare, isliye input review key khud
    image ke exact-pixel hash se banaya jata hai."""
    if (not isinstance(verdict, dict)
            or not isinstance(model, str) or not model.strip()
            or not re.fullmatch(r"[a-fA-F0-9]{64}",
                               str(sha256 or ""))):
        raise ValueError("verified visual proof incomplete")
    reason = str(verdict.get("reason") or "").strip()
    return {
        "verified": True,
        "model": model.strip(),
        "sha256": str(sha256).lower(),
        "verdict": reason or "parsed vision verdict",
    }


def _parse_labeled_vision_verdict(text):
    """Markdown/prose labeled verdict -> dict ya None (strict).

    Llama vision kabhi JSON ki jagah '**Subject Match:** true' jaisi
    lines deta hai (run #68). Saare 6 boolean fields + face_status
    explicit hone lazmi hain; missing/yes/1/unknown -> None. Koi field
    dheela nahi, gate waisa hi strict rehta hai.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    keymap = {
        "subjectmatch": "subject_match",
        "photorealistic": "photorealistic",
        "naturalappearance": "natural_appearance",
        "anatomyok": "anatomy_ok",
        "textfree": "text_free",
        "detailok": "detail_ok",
        "facestatus": "face_status",
        "reason": "reason",
    }
    got = {}
    for raw_line in text.splitlines():
        line = raw_line.strip().strip("-*• \t")
        if not line:
            continue
        line = re.sub(r"^\*\*(.+?)\*\*\s*[:=]\s*", r"\1: ", line)
        m = re.match(r"([A-Za-z][A-Za-z _-]{1,32}?)\s*[:=]\s*(.+)$",
                     line)
        if not m:
            continue
        k = re.sub(r"[^a-z]", "", m.group(1).lower())
        field = keymap.get(k)
        if not field:
            continue
        v = m.group(2).strip().strip("*`\"'").strip()
        if field == "reason":
            got["reason"] = v[:200]
            continue
        if field == "face_status":
            fs = v.lower().rstrip(".").replace(" ", "_").replace("-", "_")
            if fs in ("not_applicable", "n/a", "na", "none", "no_face"):
                fs = "not_present"
            got[field] = fs
            continue
        low = v.lower().rstrip(".")
        if low not in ("true", "false"):
            return None
        got[field] = (low == "true")
    need_bool = ("subject_match", "photorealistic", "detail_ok",
                 "natural_appearance", "anatomy_ok", "text_free")
    if any(field not in got for field in need_bool):
        return None
    if "face_status" not in got:
        return None
    return got


def _repair_json_newlines(text):
    """JSON strings ke andar raw newline/tab ko space karo.

    Run #70 Gemini: '"anatomy_ok\n": true' — key ke andar newline se
    json.loads fail. Quotes ke andar control chars replace hote hain;
    bahar ka structure waisa hi rehta hai, validation strict rehti hai.
    """
    out = []
    in_str = False
    esc = False
    for ch in str(text or ""):
        if in_str:
            if esc:
                out.append(ch)
                esc = False
            elif ch == "\\":
                out.append(ch)
                esc = True
            elif ch in "\r\n\t":
                out.append(" ")
            else:
                out.append(ch)
        else:
            if ch == '"':
                in_str = True
            out.append(ch)
    return "".join(out)


def _json_object_from_candidate(cand):
    base = str(cand or "").strip()
    if not base:
        return None
    tries = [base, _repair_json_newlines(base)]
    for b in list(tries):
        start, end = b.find("{"), b.rfind("}")
        if 0 <= start < end:
            tries.append(b[start:end + 1])
    for t in tries:
        try:
            v = json.loads(t)
        except Exception:
            continue
        if isinstance(v, dict):
            return v
    return None


def _parse_vision_verdict(text):
    """Model text -> saaf verdict dict ya None. ```json fence aur
aas-paas ki bakbak bardasht hai, par field type sakht hain:
bool ki jagah 'yes' aaya toh verdict hi reject (fail-closed)."""
    if not isinstance(text, str) or not text.strip():
        return None
    cleaned = text.strip()
    candidates = []
    for m in re.finditer(r"```[A-Za-z0-9_-]*\s*(.*?)```",
                         cleaned, re.S):
        candidates.append(m.group(1))
    stripped = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", cleaned)
    stripped = re.sub(r"\s*```\s*$", "", stripped)
    candidates.append(cleaned)
    candidates.append(stripped)
    verdict = None
    for cand in candidates:
        verdict = _json_object_from_candidate(cand)
        if isinstance(verdict, dict):
            break
    if not isinstance(verdict, dict):
        verdict = _parse_labeled_vision_verdict(cleaned)
    if not isinstance(verdict, dict):
        return None
    # Key ke andar whitespace/newline ho toh normalize (field names
    # sakht allowlist se hi guzarte hain).
    norm = {}
    for k, v in verdict.items():
        if not isinstance(k, str):
            continue
        nk = re.sub(r"[\s-]+", "_", k.strip().lower()).strip("_")
        norm[nk] = v
    verdict = norm
    for field in ("subject_match", "photorealistic", "detail_ok",
                  "natural_appearance", "anatomy_ok", "text_free"):
        v = verdict.get(field)
        if isinstance(v, str) and v.strip().lower() in ("true","false"):
            verdict[field] = v.strip().lower() == "true"
        elif not isinstance(v, bool):
            return None
    fs = verdict.get("face_status")
    if isinstance(fs, str):
        fs = fs.strip().lower().replace(" ", "_").replace("-", "_")
        if fs in ("not_applicable", "n/a", "na", "none", "no_face"):
            fs = "not_present"
        verdict["face_status"] = fs
    if verdict.get("face_status") not in _FACE_STATUSES:
        return None
    reason = verdict.get("reason")
    return {"subject_match": verdict["subject_match"],
            "photorealistic": verdict["photorealistic"],
            "natural_appearance": verdict["natural_appearance"],
            "anatomy_ok": verdict["anatomy_ok"],
            "text_free": verdict["text_free"],
            "face_status": verdict["face_status"],
            "detail_ok": verdict["detail_ok"],
            "reason": (_scrub_secrets(reason)[:200]
                       if isinstance(reason, str) else "")}


def _vision_error_body(exc):
    """HTTPError body ek hi baar padho aur cache karo (retry check +
    wajah dono ke liye; read() stream consume kar leta hai)."""
    cached = getattr(exc, "_vision_body_cache", None)
    if isinstance(cached, str):
        return cached
    detail = ""
    try:
        body = exc.read(2048)
        if isinstance(body, (bytes, bytearray)):
            detail = bytes(body).decode("utf-8", "replace")
    except Exception:
        detail = ""
    try:
        setattr(exc, "_vision_body_cache", detail)
    except Exception:
        pass  # C49:PROGRESS-CALLBACK
    return detail


def _vision_transient_error(exc):
    """503/500/502/504 aur rate-limit 429 transient hain; hard quota
    429 (billing/current quota/exceeded) retry nahi."""
    code = getattr(exc, "code", None)
    if not isinstance(code, int) or isinstance(code, bool):
        return False
    if code in (500, 502, 503, 504):
        return True
    if code == 429:
        low = _vision_error_body(exc).lower()
        if any(k in low for k in (
                "quota", "billing", "daily limit", "rate limit",
                "too many requests")):
            return False
        return True
    return False


def _vision_http_wajah(route, exc):
    """HTTP/network fail ki saaf, secret-free wajah. Provider ka
    error body chhota scrub karke saath hai taaki 'API key not
    valid' / quota jaisi asal baat dikhe, key kabhi nahi."""
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        detail = ""
        try:
            detail = _scrub_secrets(
                _vision_error_body(exc))[:160]
        except Exception:
            detail = ""
        return f"{route} HTTP {code}" + (f": {detail}" if detail else "")
    return f"{route} network fail: {type(exc).__name__}"


def _parse_fail_wajah(route, content):
    """Har route ki parse wajah ek jaisi (run #60): khaali jawab
    par '(khaali jawab)' pakka — pehle cloudflare/openrouter ki
    wajah mein content tha hi nahi aur baaki mein khaali par
    sirf 'fail: ' reh jata tha, jad dikhti hi nahi thi."""
    if not isinstance(content, str) or not content.strip():
        return f"{route} verdict parse/validate fail: (khaali jawab)"
    return (f"{route} verdict parse/validate fail: "
            + _scrub_secrets(content)[:200])


_VISION_HTTP_CALLS = [0]


def _vision_call(req, opener, timeout=60):
    # B20: route ke andar retry bhi asal HTTP call hai — ginati
    # yahi badhegi, ledger/review http_calls asal barabar hoga.
    _VISION_HTTP_CALLS[0] += 1
    if opener is not None:
        raw = opener(req, timeout)
    else:
        raw = _urlopen_capped(req, timeout, 1024 * 1024)
    if isinstance(raw, (bytes, bytearray)):
        return json.loads(bytes(raw).decode("utf-8"))
    if isinstance(raw, dict):
        return raw
    raise ValueError("vision response bytes/dict nahi")


def _gemini_review_one(img_b64, line, kind, env, opener, model=None):
    """(verdict|None, wajah) — wajah khaali sirf safalta par."""
    key = env.get("GEMINI_API_KEY")
    if not isinstance(key, str) or not key.strip() \
            or "\n" in key or "\r" in key:
        return None, "GEMINI_API_KEY env mein nahi"
    model = model or gemini_review_models(env)[0]
    if not isinstance(model, str) \
            or not _GEMINI_MODEL_RE.match(model.strip()):
        return None, "GEMINI_MODEL galat hai"
    def _body(with_optional):
        cfg = {"temperature": 0}
        if with_optional:
            cfg["response_mime_type"] = "application/json"
            # Thinking model soch mein token kha kar JSON aadha
            # chhod sakta hai (nightly #39 parse-fail jad).
            cfg["thinking_config"] = {"thinking_budget": 0}
        return json.dumps({
            "contents": [{"parts": [
                {"text": _vision_prompt(line, kind)},
                {"inline_data": {"mime_type": "image/jpeg",
                                "data": img_b64}},
            ]}],
            "generation_config": cfg,
        }).encode()

    def _req(with_optional):
        return urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + model.strip() + ":generateContent",
            data=_body(with_optional),
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": key.strip()})
    def _extract(data):
        """(text, promptFeedback, finishReason) — candidates hi
        na hon (promptFeedback block) toh khaali text, KeyError
        nahi (run #60: 'gemini network fail: KeyError' jad chhupa
        raha tha)."""
        if not isinstance(data, dict):
            return "", None, None
        pf = data.get("promptFeedback")
        cands = data.get("candidates")
        if not isinstance(cands, list) or not cands \
                or not isinstance(cands[0], dict):
            return "", pf, None
        cand = cands[0]
        content = cand.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        text = ""
        if isinstance(parts, list):
            text = "\n".join(
                p["text"] for p in parts
                if isinstance(p, dict) and not p.get("thought")
                and isinstance(p.get("text"), str))
        return text, pf, cand.get("finishReason")

    def _gemini_call(with_optional):
        # Run #70: Gemini 503 high-demand transient tha aur ek hi
        # call par route mar jata tha. Bounded retry + backoff
        # (hard quota 429 retry nahi hota).
        retries = 1
        try:
            raw_r = (env or {}).get("VISION_TRANSIENT_RETRIES", 1)
            retries = max(0, min(2, int(float(raw_r))))
        except Exception:
            retries = 1
        last = None
        for attempt in range(retries + 1):
            try:
                return _vision_call(_req(with_optional), opener)
            except Exception as e:
                last = e
                if attempt < retries and _vision_transient_error(e):
                    try:
                        time.sleep(min(3.0, 1.0 * (attempt + 1)))
                    except Exception:
                        pass  # C49:PROCESS-WAIT
                    continue
                raise
        raise last if last is not None else RuntimeError("gemini call fail")

    try:
        _plain = False
        try:
            data = _gemini_call(True)
        except Exception as e:
            # Nightly #40: kuch model optional config (thinking/
            # mime) par HTTP 400 dete hain — ek retry saade body
            # se, warna route bina wajah mare. Sirf 400 par.
            if getattr(e, "code", None) != 400:
                raise
            _plain = True
            data = _gemini_call(False)
        text, _pf, _fr = _extract(data)
        if _fr not in (None, "STOP"):
            return None, f"gemini finishReason={_fr}"
        if not text.strip() and not _plain:
            # Run #60 FrameWala: gemini khaali jawab de raha tha
            # (optional config par empty parts) aur chain aage
            # badhe bina review missing ho gaya. Ek plain-body
            # retry — wahi route, wahi cap slot.
            data = _gemini_call(False)
            text, _pf, _fr = _extract(data)
            if _fr not in (None, "STOP"):
                return None, f"gemini finishReason={_fr}"
        if not text.strip():
            wajah = "gemini khaali jawab (empty response)"
            if _pf:
                wajah += (" promptFeedback="
                          + _scrub_secrets(str(_pf))[:160])
            return None, wajah
    except Exception as e:
        return None, _vision_http_wajah("gemini", e)
    verdict = _parse_vision_verdict(text)
    if verdict is None:
        return None, _parse_fail_wajah("gemini", text)
    return verdict, ""


def _nvidia_review_one(img_b64, line, kind, env, opener, model=None):
    """NVIDIA Nemotron VL (OpenAI-compatible chat, image_url data
    URI). Wahi channel-manager NVIDIA_API_KEY jo nightly env mein
    hai; model NVIDIA_VISION_MODEL se badla ja sakta hai."""
    key = env.get("NVIDIA_API_KEY")
    if not isinstance(key, str) or not key.strip() \
            or "\n" in key or "\r" in key:
        return None, "NVIDIA_API_KEY env mein nahi"
    model = model or nvidia_review_models(env)[0]
    if not isinstance(model, str) \
            or not _NVIDIA_MODEL_RE.match(model.strip()):
        return None, "NVIDIA_VISION_MODEL galat hai"
    def _req(with_optional):
        payload = {
            "model": model.strip(),
            "messages": [{"role": "user", "content": [
                {"type": "image_url",
                 "image_url": {"url": "data:image/jpeg;base64,"
                                + img_b64}},
                {"type": "text", "text": _vision_prompt(line, kind)},
            ]}],
            "temperature": 0,
            # VL reasoning model hai — 512 par soch mein hi token
            # khatm hokar JSON aadha reh sakta hai.
            "max_tokens": 4096,
        }
        if with_optional:
            # Reasoning band: verdict JSON chahiye, lambi soch
            # nahi — soch content khaali chhod deti thi.
            payload["chat_template_kwargs"] = {
                "enable_thinking": False}
        return urllib.request.Request(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + key.strip()})
    try:
        try:
            data = _vision_call(_req(True), opener)
        except Exception as e:
            # Nightly #40: chat_template_kwargs har model par
            # chalta nahi (Llama Vision HTTP 400 de sakta hai) —
            # ek retry bina optional field ke. Sirf 400 par.
            if getattr(e, "code", None) != 400:
                raise
            data = _vision_call(_req(False), opener)
        _msg = data["choices"][0]["message"]
        content = _msg.get("content")
        if not (isinstance(content, str) and content.strip()) and \
                not isinstance(content, list):
            content = _msg.get("reasoning_content") or content
        if isinstance(content, list):
            content = "\n".join(
                p["text"] for p in content
                if isinstance(p, dict)
                and isinstance(p.get("text"), str))
    except Exception as e:
        return None, _vision_http_wajah("nvidia", e)
    verdict = _parse_vision_verdict(content)
    if verdict is None:
        return None, _parse_fail_wajah("nvidia", content)
    return verdict, ""




def _extract_provider_text(obj, _depth=0):
    """Cloudflare/OpenAI envelope se asal model text nikalo.

    Run #70: Cloudflare ka result OpenAI chat.completion envelope tha
    (choices[0].message.content) aur code sirf result['response']
    dekhta tha, isliye poora envelope content ban kar parse fail hua.
    """
    if _depth > 4:
        return None
    if isinstance(obj, str):
        return obj
    if not isinstance(obj, dict):
        return None
    _empty_seen = False
    for key in ("response", "content", "text", "output_text",
                "generated_text"):
        val = obj.get(key)
        if isinstance(val, str):
            if val.strip():
                return val
            _empty_seen = True
            continue
        if isinstance(val, (dict, list)):
            got = _extract_provider_text(val, _depth + 1)
            if got:
                return got
            if got == "":
                _empty_seen = True
    choices = obj.get("choices")
    if isinstance(choices, list) and choices:
        c0 = choices[0]
        if isinstance(c0, dict):
            msg = c0.get("message")
            if isinstance(msg, dict):
                got = _extract_provider_text(msg, _depth + 1)
                if got:
                    return got
                if got == "":
                    _empty_seen = True
            txt = c0.get("text")
            if isinstance(txt, str):
                if txt.strip():
                    return txt
                _empty_seen = True
    if isinstance(obj, list):
        parts = []
        for item in obj:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                got = _extract_provider_text(item, _depth + 1)
                if got:
                    parts.append(got)
                elif got == "":
                    _empty_seen = True
        if parts:
            return "\n".join(parts)
    if _empty_seen:
        return ""
    return None


def _cloudflare_vision_review_one(img_b64, line, kind, env, opener,
                                  model=None):
    """Cloudflare llama vision fallback; FLUX neuron pool ke saath cap."""
    account = env.get("CLOUDFLARE_ACCOUNT_ID")
    token = env.get("CLOUDFLARE_API_TOKEN")
    if (not isinstance(account, str) or not account.strip()
            or not isinstance(token, str) or not token.strip()):
        return None, "CLOUDFLARE_API_TOKEN/CLOUDFLARE_ACCOUNT_ID env mein nahi"
    model = model or CLOUDFLARE_VISION_MODEL_DEFAULT
    if model != CLOUDFLARE_VISION_MODEL_DEFAULT:
        return None, "Cloudflare vision model whitelist mismatch"
    url = (f"https://api.cloudflare.com/client/v4/accounts/"
           f"{account.strip()}/ai/run/{model}")
    # Cloudflare llama-vision schema: messages mein sirf text,
    # image alag field mein data URI (image_url content 403/400
    # deta tha, run #48 jad).
    payload = {
        "messages": [
            {"role": "user",
             "content": _vision_prompt(line, kind)},
        ],
        "image": "data:image/jpeg;base64," + img_b64,
        "max_tokens": 1024,
    }

    def _call(payload_obj):
        def _req():
            return urllib.request.Request(
                url, data=json.dumps(payload_obj).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + token.strip()},
                method="POST")
        try:
            data = _vision_call(_req(), opener, timeout=60)
        except Exception as _e:
            # Meta license agreement (403/5016): ek baar agree
            # bhej kar asal call dobara; warna asal wajah bahar.
            _detail = ""
            try:
                _raw = _e.read(2048)
                if isinstance(_raw, (bytes, bytearray)):
                    _detail = bytes(_raw).decode("utf-8", "replace")
            except Exception:
                _detail = ""
            if not (getattr(_e, "code", None) == 403
                    and ("5016" in _detail
                         or "agreement" in _detail.lower())):
                raise
            _agree = urllib.request.Request(
                url, data=json.dumps({"prompt": "agree"}).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + token.strip()},
                method="POST")
            try:
                _vision_call(_agree, opener, timeout=60)
            except Exception:
                # Agree connection par kata/khaali jawab aaya toh
                # bhi asal call ek baar - agreement server par lag
                # chuka ho sakta hai (run #49 jad).
                pass  # C49:OPTIONAL-FEATURE
            data = _vision_call(_req(), opener, timeout=60)
        if isinstance(data, dict) and data.get("success") is False:
            raise RuntimeError(str(data.get("errors") or "cloudflare fail")[:200])
        result = data.get("result") if isinstance(data, dict) else None
        if result is None and isinstance(data, dict) and any(
                k in data for k in ("choices", "response", "content",
                                    "text")):
            result = data
        content = _extract_provider_text(result)
        if not isinstance(content, str):
            content = json.dumps(result, ensure_ascii=False) \
                if result is not None else None
        return content

    try:
        content = _call(payload)
    except Exception as exc:
        return None, _vision_http_wajah("cloudflare-vision", exc)
    verdict = _parse_vision_verdict(content)
    if verdict is None and isinstance(content, str) and content.strip():
        # Llama vision kabhi JSON ki jagah prose deta hai (run #63).
        # Ek hi compact JSON-only retry — strict parse/gate waisa hi,
        # koi field dheela nahi.
        _compact = (
            "Return ONLY one valid JSON object, no prose, with keys "
            '"subject_match", "photorealistic", "natural_appearance", '
            '"anatomy_ok", "text_free", "detail_ok" as true/false booleans, '
            '"face_status" as one of not_present/uncropped/cropped/missing/'
            'uncertain, and "reason" as a short string. Judge the actual '
            "image strictly. Subject line: "
            + json.dumps(_scrub_secrets(line)[:300])
            + "; kind: " + str(kind)
        )
        if kind == "editing":
            _compact += (
                "; known template overlays (format-name label pills "
                "including 'Hanle Milky Way' or any other format title, "
                "BEFORE/AFTER, slider panel, histogram, split line, "
                "crop guides) are NOT generated text and must be "
                "ignored for text_free and photorealistic.")
        _payload2 = dict(payload)
        _payload2["messages"] = [
            {"role": "user", "content": _compact}]
        _payload2["max_tokens"] = 512
        try:
            _content2 = _call(_payload2)
            _verdict2 = _parse_vision_verdict(_content2)
            if _verdict2 is not None:
                return _verdict2, ""
        except Exception:
            pass  # C49:OPTIONAL-FEATURE
    if verdict is None:
        return None, _parse_fail_wajah("cloudflare-vision", content)
    return verdict, ""


def _zhipu_review_one(img_b64, line, kind, env, opener, model=None):
    """Zhipu free vision backup (17 Dec 2026 Rishabh faisla).

    International z.ai key, api.z.ai endpoint, sirf free
    glm-4.6v-flash — paid model env se bhi kabhi nahi chalega
    (balance $0, no-card niyam). Chain mein Gemini/NVIDIA ke
    baad aakhri backup; concurrency 1 hai isliye producer ka
    sequential kram hi chalega, parallel call kabhi nahi.
    Timeout cap 60s — fail ho toh chain/run nahi rukta, wajah
    poori aati hai aur gate fail-closed rehta hai."""
    key = env.get("ZHIPU_API_KEY")
    if not isinstance(key, str) or not key.strip() \
            or "\n" in key or "\r" in key:
        return None, "ZHIPU_API_KEY env mein nahi"
    model = model or env.get("ZHIPU_VISION_MODEL") or _ZHIPU_VISION_MODEL
    if not isinstance(model, str) \
            or model.strip().lower() != _ZHIPU_VISION_MODEL:
        return None, ("ZHIPU_VISION_MODEL sirf free glm-4.6v-flash "
                      "chalega, paid model band hai")
    def _req(with_optional, endpoint=None):
        payload = {
            "model": _ZHIPU_VISION_MODEL,
            "messages": [{"role": "user", "content": [
                {"type": "image_url",
                 "image_url": {"url": "data:image/jpeg;base64,"
                                + img_b64}},
                {"type": "text", "text": _vision_prompt(line, kind)},
            ]}],
            "temperature": 0,
            "max_tokens": 1024,
        }
        if with_optional:
            # Thinking band: verdict JSON chahiye, lambi soch nahi.
            payload["thinking"] = {"type": "disabled"}
        return urllib.request.Request(
            endpoint or ZHIPU_ENDPOINTS[0],
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + key.strip()})
    try:
        try:
            data = _vision_call(_req(True), opener, timeout=60)
        except Exception as e:
            # thinking field har deployment par chale ye pakka
            # nahi — ek retry bina optional field ke. Sirf 400 par,
            # auth/quota par bekaar retry kabhi nahi.
            if getattr(e, "code", None) == 400:
                data = _vision_call(_req(False), opener, timeout=60)
            elif getattr(e, "code", None) in (401, 403, 404):
                # B20: 429 par dusra endpoint = dohra kharch, band.
                # Key dusre platform ki ho sakti hai — dusra endpoint
                data = _vision_call(
                    _req(True, ZHIPU_ENDPOINTS[1]), opener, timeout=60)
            else:
                raise
        _msg = data["choices"][0]["message"]
        content = _msg.get("content")
        if not (isinstance(content, str) and content.strip()) and \
                not isinstance(content, list):
            content = _msg.get("reasoning_content") or content
        if isinstance(content, list):
            content = "\n".join(
                p["text"] for p in content
                if isinstance(p, dict)
                and isinstance(p.get("text"), str))
    except Exception as e:
        return None, _vision_http_wajah("zhipu-vision", e)
    verdict = _parse_vision_verdict(content)
    if verdict is None:
        return None, _parse_fail_wajah("zhipu-vision", content)
    return verdict, ""



def _openrouter_review_one(img_b64, line, kind, env, opener,
                           model=None):
    """OpenRouter free vision (18 Dec): 20 RPM + 50/day cap,
    key na ho toh wajah ke saath skip — chain rukti nahi."""
    key = env.get("OPENROUTER_API_KEY")
    if not isinstance(key, str) or not key.strip() \
            or "\n" in key or "\r" in key:
        return None, "OPENROUTER_API_KEY env mein nahi"
    model = model or OPENROUTER_VISION_MODELS[0]
    if model not in OPENROUTER_VISION_MODELS:
        return None, "OpenRouter model whitelist mismatch"
    if not openrouter_allow():
        return None, "openrouter cap khatm (20/min ya 50/day)"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "image_url",
             "image_url": {"url": "data:image/jpeg;base64,"
                            + img_b64}},
            {"type": "text", "text": _vision_prompt(line, kind)},
        ]}],
        "temperature": 0, "max_tokens": 1024,
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key.strip()})
    try:
        openrouter_record()
        data = _vision_call(req, opener, timeout=60)
        _msg = data["choices"][0]["message"]
        content = _msg.get("content")
        if isinstance(content, list):
            content = "\n".join(
                p["text"] for p in content
                if isinstance(p, dict)
                and isinstance(p.get("text"), str))
    except Exception as e:
        return None, _vision_http_wajah("openrouter", e)
    verdict = _parse_vision_verdict(content)
    if verdict is None:
        return None, _parse_fail_wajah("openrouter", content)
    return verdict, ""


def _vision_review_one_detailed(img, line, kind, env, opener,
                                dead_routes=None,
                                hard_dead_routes=None):
    """Global lock ke saath asal review — ek samay par ek hi
    (Zhipu concurrency 1, quota suraksha)."""
    with _VISUAL_REVIEW_LOCK:
        return _vision_review_one_detailed_inner(
            img, line, kind, env, opener, dead_routes=dead_routes,
            hard_dead_routes=hard_dead_routes)


def _vision_review_one_detailed_inner(img, line, kind, env, opener,
                                      dead_routes=None,
                                      hard_dead_routes=None):
    """Ek image: Gemini pehle, fail par NVIDIA. (review|None, wajah).
    Negative verdict bhi review bankar wapas aata hai taaki gate
    asal wajah bole; sirf route/parse fail par None + wajah."""
    try:
        review_key, img_b64 = _vision_thumb(img)
    except Exception:
        return None, "image thumbnail/review-key bana nahi"
    wajahs = []
    first_negative = None
    # B19 pakka niyam: 1 negative + dusre provider ka pass = pass
    # (false-negative rescue); 2 alag provider negative = fail.
    # Saari raay review["vision_opinions"] mein record hogi.
    _opinions = []
    # Run #51 jad: chain mein saare zinda route (8 tak) aa gaye aur
    # negative par producer har route ghumta tha -- ek line par
    # 8 x 60s, 3 regeneration attempt aur doosra pass mila kar
    # nightly step timeout mein mar gaya, media bana hi nahi.
    # Dusri raay ka matlab pehli + ek aur hai, aath raay nahi:
    # negative raay cap 2, kul route-call cap 4 (route fail par
    # rescue ke liye agla route phir bhi milega). Env se badla ja
    # sakta hai, seema ke andar hi.
    def _cap(name, default, hi):
        try:
            return max(1, min(hi, int(float(
                (env or {}).get(name, default)))))
        except Exception:
            return default
    _max_negative = _cap("VISION_MAX_NEGATIVE_OPINIONS", 2, 4)
    _max_calls = _cap("VISION_MAX_ROUTE_CALLS", 4, 8)
    _negative_providers = set()
    _calls = 0
    # Route chain (nightly #39: dono pehle route fail = chaaron
    # line missing, poora gaana blocked). Ab paanch route: Gemini
    # Flash -> NVIDIA Nemotron VL -> NVIDIA Llama Vision (wahi
    # key, alag model) -> Gemini Flash-Lite (alag quota pool) ->
    # Zhipu free vision glm-4.6v-flash (17 Dec backup, aakhri).
    _gemini_models = gemini_review_models(env)
    _nvidia_models = nvidia_review_models(env)
    _active_list = list(active_vision_routes(env))
    _active_routes = set(_active_list)
    _cf_count = cloudflare_vision_count()
    _cf_cap = cloudflare_vision_call_limit(env)
    _route_chain = (
        ("gemini", _gemini_review_one, _gemini_models[0]),
        ("zhipu-vision", _zhipu_review_one, None),
        # Run #60: gemini-lite chain mein tha hi nahi (sirf
        # preflight/active list mein tha) — gemini khaali de toh
        # dusra gemini quota pool kabhi milta hi nahi tha.
        ("gemini-lite", _gemini_review_one, _gemini_models[1]),
        ("nvidia", _nvidia_review_one, _nvidia_models[0]),
        ("nvidia-glm", _nvidia_review_one, _nvidia_models[1]),
        ("nvidia-nemotron", _nvidia_review_one, _nvidia_models[2]),
        ("openrouter-nemotron", _openrouter_review_one,
         OPENROUTER_VISION_MODELS[0]),
        ("openrouter-gemma", _openrouter_review_one,
         OPENROUTER_VISION_MODELS[1]),
        ("cloudflare-vision", _cloudflare_vision_review_one,
         CLOUDFLARE_VISION_MODEL_DEFAULT))
    # Run68 blocker: chain fixed order thi, active sirf filter --
    # alive route aakhir mein ho toh route-call cap 4 mare rescue
    # route kha jate the, alive tak pahunch hi nahi hoti thi.
    # Ab alive-first: active list ke kram se sort (alive, phir
    # rescue), baaki chain order tie-break.
    _rank = {r: i for i, r in enumerate(_active_list)}
    _route_chain = tuple(sorted(
        _route_chain,
        key=lambda t: _rank.get(t[0], len(_rank))))
    for _ridx, (route, fn, _model) in enumerate(_route_chain):
        if route not in _active_routes:
            wajahs.append(f"{route} preflight missing model — skipped")
            continue
        if route == "cloudflare-vision":
            if not cloudflare_vision_allow(_cf_count, _cf_cap):
                wajahs.append(
                    f"cloudflare-vision quota cap {_cf_count}/{_cf_cap} — skipped")
                continue
        if hard_dead_routes is not None and route in hard_dead_routes:
            # Hard-dead attempton mein yaad (job _visual_dead_routes):
            # cap slot khaye bina skip, rescue route ko mauka mile.
            wajahs.append(f"{route} hard-dead (pichhle attempt) — skip")
            continue
        if dead_routes is not None and route in dead_routes:
            wajahs.append(f"{route} pehle hi fail (quota/auth) — skip")
            continue
        if _calls >= _max_calls:
            _baaki = [r for r, _f, _m in _route_chain[_ridx:]
                      if r in _active_routes]
            wajahs.append(
                f"route-call cap {_max_calls} poora -- baaki route "
                "is line par nahi chalenge (run51 samay-seema): "
                + ", ".join(_baaki))
            break
        _calls += 1
        _http0 = _VISION_HTTP_CALLS[0]
        if route == "cloudflare-vision":
            _cf_count = increment_cloudflare_vision_count(env=env)
        _t0 = time.monotonic()
        verdict, wajah = fn(img_b64, line, kind, env, opener,
                            model=_model)
        _elapsed = time.monotonic() - _t0
        _http_n = _VISION_HTTP_CALLS[0] - _http0
        if verdict is not None:
            review = {"image_sha256": review_key, "route": route,
                      "http_calls": _http_n, **verdict}
            # Chain audit 17 Dec: ek model ka false-negative poori
            # reel blocked kar deta tha. Negative par baaki route
            # se dusri raay; koi pass bole toh wahi review, sab
            # negative toh pehla negative (gate wajah bolega).
            _opinions.append({"route": route, "http_calls": _http_n,
                              "pass": bool(
                verdict.get("subject_match") is True
                and verdict.get("photorealistic") is True
                and verdict.get("detail_ok") is True),
                "reason": str(verdict.get("reason") or "")[:160]})
            if (verdict.get("subject_match") is True
                    and verdict.get("photorealistic") is True
                    and verdict.get("detail_ok") is True
                    and verdict.get("natural_appearance") is True
                    and verdict.get("anatomy_ok") is True
                    and verdict.get("text_free") is True
                    and verdict.get("face_status") in
                    ("not_present", "uncropped")):
                review["vision_opinions"] = list(_opinions)
                return review, ""
            if first_negative is None:
                first_negative = review
            # Dusri raay dusre provider se hi matlab rakhti hai:
            # gemini ke baad gemini-lite wahi provider hai (run
            # #60 chain), uski negative raay cap nahi khayegi —
            # warna zhipu key na ho toh nvidia ki asal dusri
            # raay kabhi milti hi nahi.
            _negative_providers.add(route.split("-")[0])
            wajahs.append(f"{route} negative verdict: "
                          + str(verdict.get("reason") or "")[:120])
            if len(_negative_providers) >= _max_negative:
                _baaki = [r for r, _f, _m
                          in _route_chain[_ridx + 1:]
                          if r in _active_routes]
                wajahs.append(
                    f"negative raay cap {_max_negative} poora -- "
                    "dusri raay ho gayi, baaki route nahi chalenge "
                    "(run51 samay-seema)"
                    + (": " + ", ".join(_baaki) if _baaki else ""))
                break
            continue
        # Wajah mein route ka naam pakka: gemini-lite/llama ki
        # wajah bhi 'gemini/nvidia HTTP' bolti thi, kaun sa
        # route mara pehchana nahi jaata tha (nightly #42).
        _khaali = "khaali jawab" in wajah
        _parse = "parse" in wajah.lower()
        if "env mein nahi" in wajah:
            # 4th trial A4: bina-key wala skip asal HTTP call nahi
            # hai — cap kha jaye toh rescue route kabhi nahi milta.
            _calls -= 1
        elif any(f"HTTP {c}" in wajah
                 for c in (401, 403, 404, 429)) and _elapsed < 15:
            # Guarantee2-B: mari key/quota route fast fail hokar
            # route-call cap kha jata tha aur zinda rescue route
            # tak pahunch hi nahi hoti thi. Route hard-dead mark
            # hoga (neeche), isliye refund se loop nahi banta.
            _calls -= 1
        elif (_parse or _khaali) and _elapsed < 15:
            # Run #60: fast (<15s) parse/khaali fail ne cap kha
            # liya aur rescue route (openrouter/cloudflare) tak
            # pahunch hi nahi hui. Route dead-mark hoga (neeche),
            # isliye refund se loop nahi banta — agla route milega.
            _calls -= 1
        if not wajah.startswith(route):
            wajah = f"{route}: {wajah}"
        wajahs.append(wajah)
        # Hard-dead (auth/quota/not-found/env/khaali) attempton
        # mein yaad rahega; transient 5xx/network/parse sirf is
        # produce call ka cooldown hai — agle attempt par phir
        # mauka (run #60: 5xx wala route har regen mein mara
        # maan liya jata tha, zinda route bhi band).
        def _mark_hard(*routes):
            if dead_routes is not None:
                dead_routes.update(routes)
            if hard_dead_routes is not None:
                hard_dead_routes.update(routes)
        if any(f"HTTP {c}" in wajah for c in (401, 403)):
            # Auth fail key-level hai: same-provider sibling bhi
            # hard-dead, warna mari key cap kha jayegi.
            _prov = route.split("-")[0]
            _mark_hard(*[r for r, _f, _m in _route_chain
                         if r.split("-")[0] == _prov])
        elif "HTTP 429" in wajah:
            # Quota model-level hai, dusre model ka pool alag ho
            # sakta hai (run #63): sirf ye route hard-dead.
            # Cloudflare 429 bina quota/neuron shabd ke rate-limit
            # ho sakta hai — is produce call mein cooldown, agle
            # attempt/line par mauka (run #68 W51 backlog ke baad
            # ek 429 ne poore job ka CF route hamesha band kar diya tha).
            _low429 = wajah.lower()
            if route == "cloudflare-vision" and not any(
                    k in _low429 for k in (
                        "neuron", "quota", "daily", "allocation",
                        "exceeded")):
                if dead_routes is not None:
                    dead_routes.add(route)
            else:
                _mark_hard(route)
        elif any(f"HTTP {c}" in wajah for c in (404, 410)):
            _mark_hard(route)
        elif "env mein nahi" in wajah:
            _mark_hard(route)
        elif _khaali:
            # Khaali jawab dene wala route is job ke liye mara —
            # har attempt/line par wahi khaali ghumana quota aur
            # samay dono barbaad hai.
            _mark_hard(route)
        elif any(f"HTTP {c}" in wajah
                 for c in (500, 502, 503, 504)) \
                or "network fail" in wajah or _parse:
            # Teesri trial: timeout/5xx/parse par route dead
            # nahi hota tha, cap 4 pehle 4 route kha jata tha
            # aur rescue kabhi milta hi nahi tha. Is produce
            # call ke liye cooldown, hard-dead NAHI — agla
            # attempt phir try karega.
            if dead_routes is not None:
                dead_routes.add(route)
    if first_negative is not None:
        first_negative["vision_opinions"] = list(_opinions)
        return first_negative, ""
    # Run #81 P0-2: review na bane toh wajah mein saaf likho ki vision
    # model mara hai — pehle sirf 'visual review missing' aata tha aur
    # jad andhere mein reh jaati thi. Har route ki asal wajah saath
    # rehti hai.
    _why_txt = "; ".join(wajahs) or "koi vision route active nahi tha"
    return None, ("vision model mara hai — koi vision route verdict "
                  "nahi de paya: " + _why_txt)


def _vision_review_one(img, line, kind, env, opener):
    """Purana contract: review dict ya None (fail-closed)."""
    review, _wajah = _vision_review_one_detailed(
        img, line, kind, env, opener)
    return review


def produce_visual_reviews_detailed(bg_images, lines, kind, env=None,
                                    opener=None, hard_dead_routes=None):
    """(reviews|None, wajah) — wajah khaali sirf safalta par.
    All-or-nothing barkarar: ek line ka review na bane toh poora
    set None, par wajah ab saaf hai (kis line, kis route, kyun)."""
    if kind not in _VISUAL_REVIEW_KINDS:
        return None, f"kind {kind!r} par visual review nahi chalta"
    if not isinstance(bg_images, list) or not isinstance(lines, list) \
            or not bg_images or len(bg_images) != len(lines) \
            or len(bg_images) > 64:
        return None, "bg_images/lines count malformed hai"
    env = _env_dict(env)
    if env.get("REEL_FACTORY_NO_NET") == "1":
        return None, "REEL_FACTORY_NO_NET=1 — vision review band hai"
    reviews = []
    dead_routes = set()
    _same_image_cache = {}
    for i, (img, line) in enumerate(zip(bg_images, lines)):
        if not isinstance(line, str) or not line.strip():
            return None, f"line {i}: line khaali hai, review nahi banega"
        # B13: FrameWala ek hi photo har line ki jad hai — vision
        # call ek baar, verdict har line par wahi sach (sha bandha).
        _ckey = None
        if kind == "editing":
            try:
                _ckey = photo_review_key(img)
            except Exception:
                _ckey = None
        if _ckey and _ckey in _same_image_cache:
            review = dict(_same_image_cache[_ckey])
            wajah = ""
        else:
            review, wajah = _vision_review_one_detailed(
                img, line, kind, env, opener, dead_routes=dead_routes,
                hard_dead_routes=hard_dead_routes)
            if review is not None and _ckey:
                _same_image_cache[_ckey] = dict(review)
        if review is None:
            return None, f"line {i}: {wajah}"
        reviews.append({"line_id": i, "line": line, **review})
    return reviews, ""


def produce_visual_reviews(bg_images, lines, kind, env=None, opener=None):
    """Saari imageon ke exact-image review, ya None (all-or-nothing)."""
    reviews, _wajah = produce_visual_reviews_detailed(
        bg_images, lines, kind, env=env, opener=opener)
    return reviews


def ensure_visual_reviews(job, bg_images, lines, env=None, opener=None):
    """job mein review na hon toh producer se bharo; True = poore.

    Nightly #39 jad do hisso mein thi: (1) producer all-or-
    nothing tha — ek line fail toh bane hue review bhi fenk
    diye jate the, har attempt quota dobara jalti thi; (2)
    attempt-2 mein nayi photo par purana (stale) review chipka
    rehta tha, producer chalta hi nahi tha. Ab: exact-image se
    bandha sahi review kabhi overwrite nahi hota, stale/galat
    review badal jata hai, bane hue partial review bachte hain
    aur sirf missing line dobara try hoti hai. Gate fail-
    closed barkarar — nakli review kabhi nahi banta."""
    if not isinstance(job, dict):
        return False
    # Run #81/#82: RamTech visual review producer se bahar tha,
    # gate review maangta tha — review kabhi banta hi nahi tha.
    kind = job.get("kind")
    if kind not in _VISUAL_REVIEW_KINDS or \
            not isinstance(bg_images, list) or \
            not isinstance(lines, list) or \
            len(bg_images) != len(lines) or not bg_images:
        job["visual_review_error"] = (
            f"kind {kind!r} / bg_images-lines count par visual "
            "review nahi chalega")[:400]
        return False
    env_d = _env_dict(env)
    kept = {}
    existing = job.get("visual_reviews")
    if isinstance(existing, list):
        for review in existing:
            if not isinstance(review, dict):
                continue
            lid = review.get("line_id")
            if not isinstance(lid, int) or isinstance(lid, bool) \
                    or not (0 <= lid < len(bg_images)) \
                    or lid in kept:
                continue
            try:
                key = photo_review_key(bg_images[lid])
            except Exception:
                continue
            # Photo wahi, lyric badla toh purana review stale
            # hai (Mercury audit) — review line se bhi bandha.
            # Legacy review (line field hi nahi) ek baar bachta
            # hai aur line stamp lag jata hai, taaki agla lyric
            # badlav pakda jaye; exact-image bandhan waisa hi.
            if (review.get("image_sha256") == key
                    and review.get("line") in (None, lines[lid])
                    and all(isinstance(review.get(f), bool) for f in
                            ("subject_match", "photorealistic", "detail_ok",
                             "natural_appearance", "anatomy_ok", "text_free"))
                    and review.get("face_status") in _FACE_STATUSES):
                kept[lid] = {**review, "line": lines[lid]}
    if len(kept) == len(bg_images):
        # Exact-image review pehle se hai toh network chahiye hi
        # nahi (NO_NET par bhi pass) — purana kram yahan pakka
        # fail karta tha.
        job["visual_reviews"] = [kept[i] for i in sorted(kept)]
        job.pop("visual_review_error", None)
        return True
    if env_d.get("REEL_FACTORY_NO_NET") == "1":
        job["visual_review_error"] = (
            "REEL_FACTORY_NO_NET=1 — vision review band hai")
        return False
    wajahs = []
    dead_routes = set()
    # B18: photo_manifest ka asal scene prompt vision tak.
    _VISION_SCENE_BY_LINE.clear()
    _man18 = job.get("photo_manifest") or job.get(
        "editing_photo_proof") or []
    if isinstance(_man18, list):
        for _e18 in _man18:
            if isinstance(_e18, dict) and _e18.get("prompt"):
                _lid18 = _e18.get("line_id")
                if isinstance(_lid18, int) and 0 <= _lid18 < len(lines):
                    _VISION_SCENE_BY_LINE[str(lines[_lid18])] = str(
                        _e18["prompt"])
    # Run #60: hard-dead route attempton mein yaad — regen par
    # wahi mare route (auth/quota/khaali) phir nahi jalenge,
    # transient 5xx ismein aata hi nahi isliye use phir mauka.
    _saved_dead = job.get("_visual_dead_routes")
    hard_dead_routes = ({r for r in _saved_dead
                         if isinstance(r, str) and r}
                        if isinstance(_saved_dead, (list, tuple, set))
                        else set())
    for i, (img, line) in enumerate(zip(bg_images, lines)):
        if i in kept:
            continue
        if not isinstance(line, str) or not line.strip():
            wajahs.append(f"line {i}: line khaali hai")
            continue
        review, wajah = _vision_review_one_detailed(
            img, line, kind, env_d, opener, dead_routes=dead_routes,
            hard_dead_routes=hard_dead_routes)
        if review is None:
            wajahs.append(f"line {i}: {wajah}")
        else:
            kept[i] = {"line_id": i, "line": line, **review}
    if hard_dead_routes:
        job["_visual_dead_routes"] = sorted(hard_dead_routes)
    else:
        job.pop("_visual_dead_routes", None)
    if kept:
        job["visual_reviews"] = [kept[i] for i in sorted(kept)]
    else:
        job.pop("visual_reviews", None)
    if len(kept) == len(bg_images):
        job.pop("visual_review_error", None)
        return True
    job["visual_review_error"] = _scrub_secrets(
        "; ".join(wajahs) or "visual review adhoora")[:VISUAL_REVIEW_ERROR_MAX]
    return False


def _prompt_includes_lyric(prompt, line):
    """Prompt mein line ka wohi roop hai jo line_prompt banata hai?

    Guarantee-B 28 Dec: line_prompt lyric ko sanitize karke
    "Scene meaning: <sanitized>." mein rakhta hai — banned shabd
    (cartoon->real-life photo), aakhir ka comma/period strip aur
    double-space collapse ke baad asal line prompt mein shabd-shah
    milti hi nahi thi, isliye exact-lyric jaanch har regen par
    wahi fail dohrati thi. Jaanch ab sanitize-roop par hai:
    asal line mile toh pass, warna Scene-meaning anchor ke saath
    sanitized roop, warna (anchor bina bane prompt par) ghair-
    generic sanitized roop ka substring. Sirf "real-life photo"
    jaisa generic tukda bina anchor ke pass nahi hoga — woh har
    prompt mein hota hai, linkage ka saboot nahi hai.
    """
    if not isinstance(prompt, str) or not isinstance(line, str):
        return False
    if line and line in prompt:
        return True
    try:
        sanitized = sanitize_banned_style(line.strip())
    except Exception:
        return False
    if not sanitized:
        return False
    if f"Scene meaning: {sanitized}" in prompt:
        return True
    if sanitized in ("real-life photo",) or len(sanitized.split()) < 2:
        return False
    return sanitized in prompt


def _photo_manifest_problems(photo_manifest, lines):
    if photo_manifest is None:
        return []
    if not isinstance(photo_manifest, list) or len(photo_manifest) != len(lines):
        return ["photo manifest count does not match line count"]
    try:
        from gen_images import (APPROVED_PROVIDER_MODELS,
                                PHOTO_QUALITY_ROUTES)
    except ImportError:
        return ["photo route allowlist unavailable"]
    from real_photo_rules import (subject_lock_missing,
                                 validate_real_photo_prompt)

    reasons = []
    for i, entry in enumerate(photo_manifest):
        if not isinstance(entry, dict):
            reasons.append(f"line {i}: photo manifest entry malformed")
            continue
        line_id = entry.get("line_id")
        if (isinstance(line_id, bool) or not isinstance(line_id, int)
                or line_id != i or entry.get("line") != lines[i]):
            reasons.append(f"line {i}: photo is not linked to its exact lyric")
        if entry.get("status") != "ready":
            reasons.append(f"line {i}: photo generation is not ready")
        # 30 Dec jad (verdict sachai): image-quality verdict sidecar
        # mein dab jata tha — hard/unknown photo bhi READY ginati
        # mein ja sakti thi. Hard/unknown ab gate rokega; soft
        # warning bankar dikhega (chhupega nahi).
        _iq = entry.get("image_quality")
        if isinstance(_iq, dict) and _iq.get("verdict") in (
                "hard", "unknown"):
            reasons.append(
                f"line {i}: image quality verdict "
                f"{_iq.get('verdict')} — photo upload layak nahi")
        route = entry.get("route")
        # Asal screenshot/before-after: prompt hai hi nahi, proof
        # file sha hai — generated-photo wale prompt niyam yahan
        # lagana pakka fail tha (run #82 audit).
        if route in ("asal-screenshot", "asal-before-after") \
                and (entry.get("provider"), entry.get("model")) \
                == ("asal-before-after", "asal-photo"):
            _sha = entry.get("sha256")
            if not isinstance(_sha, str) or not re.fullmatch(
                    r"[a-fA-F0-9]{64}", _sha):
                reasons.append(
                    f"line {i}: photo SHA-256 proof missing")
            continue
        if not isinstance(route, str) or route not in PHOTO_QUALITY_ROUTES:
            reasons.append(f"line {i}: non-approved photo route")
        if (entry.get("provider"), entry.get("model")) \
                not in APPROVED_PROVIDER_MODELS:
            reasons.append(f"line {i}: approved photo provider/model proof missing")
        photo_sha = entry.get("sha256")
        if not isinstance(photo_sha, str) or \
                not re.fullmatch(r"[a-fA-F0-9]{64}", photo_sha):
            reasons.append(f"line {i}: photo SHA-256 proof missing")
        prompt = entry.get("prompt")
        if not _prompt_includes_lyric(prompt, lines[i]):
            reasons.append(f"line {i}: prompt does not include its exact lyric")
            continue
        import gen_images as _gen_images
        prompt_sha = entry.get("prompt_sha256")
        expected_prompt_sha = hashlib.sha256(
            _gen_images.canonical_prompt(prompt).encode("utf-8")
        ).hexdigest()
        if not isinstance(prompt_sha, str) or \
                not re.fullmatch(r"[a-fA-F0-9]{64}", prompt_sha) or \
                prompt_sha.lower() != expected_prompt_sha:
            reasons.append(f"line {i}: exact prompt SHA-256 proof missing/mismatch")
        if subject_lock_missing(prompt):
            reasons.append(f"line {i}: subject lock prompt missing")
        try:
            validate_real_photo_prompt(prompt)
        except (TypeError, ValueError):
            reasons.append(f"line {i}: prompt is not a valid real-photo prompt")
    return reasons


def _photo_manifest_warnings(photo_manifest):
    """Soft/missing image-quality verdict ki saaf warning list.

    Soft photo (dhundhli/jali kinara) gate nahi rokegi — AND-logic
    ka niyam barkarar — par verdict mein dikhegi, taaki READY ka
    matlab 'sab perfect' na samjha jaye."""
    warnings = []
    if not isinstance(photo_manifest, list):
        return warnings
    for i, entry in enumerate(photo_manifest):
        if not isinstance(entry, dict) or entry.get("status") != "ready":
            continue
        _iq = entry.get("image_quality")
        if isinstance(_iq, dict) and _iq.get("verdict") == "soft":
            _why = "; ".join(str(r) for r in (_iq.get("reasons") or []))
            warnings.append(
                f"line {i}: image quality soft"
                + (f" ({_why})" if _why else ""))
        elif _iq is None and entry.get("route") in (
                "cloudflare", "agnes", "pixabay"):
            warnings.append(
                f"line {i}: image quality verdict record nahi hai")
    return warnings


def quality_gate(bg_images, lines, kind, audio_meta=None,
                 bg_source=None, visual_reviews=None, photo_manifest=None,
                 hook_text=None):
    """'preview-ready' tabhi jab background asal visual ho (blank nahi),
    har line ka word-timing ho, text safe zone mein fit ho — aur
    har photo ka exact-image subject/realism/face/detail review ho.
    Shayari mein asal awaaz ho (sirf music-bed = adhuri reel)."""
    reasons, details = [], []

    # Strict type/length checks -----------------------------------------
    if not isinstance(bg_images, list) or not isinstance(lines, list):
        reasons.append("bg_images and lines must be lists")
        return {"ok": False, "reasons": reasons,
                "bg_detail": details, "words_timed": 0}
    if len(bg_images) != len(lines):
        reasons.append(f"bg_images count {len(bg_images)} != lines count {len(lines)}")
    if not bg_images or not lines:
        reasons.append("empty bg_images or lines")

    # Validate kind
    if kind not in CANONICAL_KINDS:
        reasons.append(f"invalid kind: {kind!r}")

    # bg_source handling: strict fail-closed ----------------------------
    # Snap: draft-route/painting band. RamTech/editing: mockup/drawn
    # bg_source preview-ready nahi (WP4).
    if bg_source is not None:
        if not isinstance(bg_source, str):
            reasons.append("bg_source must be string or None")
        elif kind in ("ramtech", "editing"):
            low = bg_source.lower()
            # RamTech labeled concept demo chalega (Rishabh 16 Dec
            # 11:45); bina label mockup/drawn ab bhi band. FrameWala
            # AI photo + asal edit filter bhi chalega.
            labeled_concept = (kind == "ramtech"
                               and "concept demo label" in low)
            ai_edit = (kind == "editing"
                       and "ai photo via" in low
                       and "asal edit filter" in low)
            if not labeled_concept and not ai_edit and any(
                    k in low for k in ("mockup", "drawn", "concept")):
                reasons.append(
                    f"background mockup/drawn hai ({bg_source}) — "
                    "asal screenshot/before-after bina preview-ready nahi")
        elif kind in ("song", "shayari", "bakchodi"):
            bad = banned_style_in(bg_source)
            low = bg_source.lower()
            draft = any(k in low for k in (
                "pollinations", "ovh", "route-unknown", "hero-photo",
                "borrowed", "drawn"))
            if bad or draft:
                reasons.append(
                    f"background asal normal photo nahi ({bg_source}) — "
                    "ye draft route ki painting-jaisi tasveer hai; "
                    "Cloudflare se asal photo generate hone par hi "
                    "preview-ready milega")

    # Image detail checks -------------------------------------------------
    for i, img in enumerate(bg_images):
        d = image_detail(img)
        details.append(round(d, 2))
        if not math.isfinite(d):
            reasons.append(f"line {i}: detail non-finite")
        elif d < DETAIL_MIN:
            reasons.append(f"line {i}: background blank/gradient "
                           f"(detail {d:.2f} < {DETAIL_MIN})")

    # Word timing and safe-zone checks ------------------------------------
    words = 0
    for line in lines:
        if not isinstance(line, str):
            reasons.append(f"line not str: {type(line).__name__}")
            continue
        if not line.strip():
            reasons.append("blank line")
            continue
        if _has_dangerous_chars(line.strip()):
            reasons.append("line contains bidi/control/zero-width "
                           f"characters: {_safe_line_repr(line)}")
            continue
        if _looks_like_secret(line.strip()):
            reasons.append("line contains secret-like content: "
                           f"{_safe_line_repr(line)}")
            continue
        timings = word_timings(line, line_duration(line))
        words += len(timings)
        if len(timings) != len(line.split()):
            reasons.append(f"word-timing adhura: {_safe_line_repr(line)}")
        for t in timings:
            if not isinstance(t, dict) or "start" not in t or "end" not in t:
                reasons.append(f"malformed timing in {_safe_line_repr(line)}")
                continue
            try:
                s = float(t["start"]); e = float(t["end"])
            except (TypeError, ValueError):
                reasons.append(f"non-numeric timing in {_safe_line_repr(line)}")
                continue
            if not math.isfinite(s) or not math.isfinite(e) or s >= e:
                reasons.append(f"word-timing ulta: {_safe_line_repr(line)}")
        if not boxes_in_safe_zone(layout_boxes(line, kind)):
            reasons.append(f"text safe zone se bahar: {_safe_line_repr(line)}")

    # Batch27 hook + caption-sync render gate: pehli awaaz 0.5s ke
    # andar shuru ho (hook late = retention gaya) aur har line ke
    # shabd usi line ki asal awaaz ke andar khatm hon (150ms chhoot).
    if isinstance(audio_meta, dict):
        _offs = audio_meta.get("voice_offsets")
        if isinstance(_offs, list) and _offs and \
                isinstance(_offs[0], (int, float)) and \
                not isinstance(_offs[0], bool) and _offs[0] > 0.5:
            reasons.append(
                f"hook late: pehli awaaz {_offs[0]:.2f}s par "
                "(0.5s ke andar chahiye)")
        _durs = audio_meta.get("voice_line_durations")
        if isinstance(_durs, list) and len(_durs) == len(lines):
            for _i, (_ln, _vd) in enumerate(zip(lines, _durs)):
                if not isinstance(_ln, str) or not _ln.strip() or \
                        isinstance(_vd, bool) or \
                        not isinstance(_vd, (int, float)) or _vd <= 0:
                    continue
                try:
                    _wt = word_timings(_ln, max(line_duration(_ln),
                                                float(_vd)),
                                       voice_start=0.0,
                                       voice_dur=float(_vd))
                except Exception:
                    reasons.append(f"caption sync jaanch fail line {_i}")
                    continue
                # word_timings hamesha voice window mein fit hota hai,
                # asal khatra sar-sar pace hai: 0.18s/shabd se tez
                # caption padha nahi jata.
                if _wt and float(_vd) / len(_wt) < 0.18:
                    reasons.append(
                        f"caption sar-sar line {_i}: "
                        f"{float(_vd)/len(_wt):.2f}s/shabd "
                        "(0.18s/shabd se tez)")

    # WP7: gaane mein voice + vocal_verified + lyric alignment
    # teeno asal jaanch se True lazmi — daava kabhi nahi
    if kind == "song":
        if not isinstance(audio_meta, dict):
            reasons.append("song mein audio_meta missing")
        else:
            if audio_meta.get("voice") is not True:
                reasons.append("song mein awaaz ka saboot nahi")
            if audio_meta.get("vocal_verified") is not True:
                reasons.append(
                    "song vocal_verified nahi hai — asal sung jaanch "
                    "bina preview-ready nahi")
            if audio_meta.get("lyric_alignment_verified") is not True:
                reasons.append(
                    "song lyric_alignment_verified nahi hai — asal "
                    "timing jaanch bina preview-ready nahi")

    # Audio metadata strictness -------------------------------------------
    # WP3: awaaz shayari + bakchodi dono mein lazmi
    if kind in ("shayari", "bakchodi", "ramtech", "editing"):
        if not isinstance(audio_meta, dict):
            # ramtech/editing visual-only gate call (audio_meta diya
            # hi nahi) par awaaz jaanch nahi; asal render hamesha
            # audio_meta deta hai, wahan awaaz lazmi hai.
            if kind in ("shayari", "bakchodi"):
                reasons.append(f"{kind} mein audio_meta missing")
        else:
            voice = audio_meta.get("voice")
            if voice is not True and not (
                    kind in ("ramtech", "editing")
                    and audio_meta.get("voice_exempt")):
                reasons.append(f"{kind} mein awaaz nahi (sirf music-bed) — "
                               "adhuri reel, preview-ready nahi")
            elif audio_meta.get("voice_exempt"):
                pass  # preview render: awaaz jaanch nahi
            else:
                durs = audio_meta.get("voice_line_durations")
                if not isinstance(durs, list) or len(durs) != len(lines):
                    reasons.append(
                        "voice_line_durations count lines se nahi milta")
                elif any(isinstance(d, bool) or
                         not isinstance(d, (int, float)) or
                         not math.isfinite(d) or d <= 0 for d in durs):
                    reasons.append("voice_line_durations galat hai")
                offs = audio_meta.get("voice_offsets")
                if offs is not None:
                    if not isinstance(offs, list) or \
                            len(offs) != len(lines) or \
                            any(isinstance(o, bool) or
                                not isinstance(o, (int, float)) or
                                not math.isfinite(o) or o < 0
                                for o in offs) or \
                            any(offs[i] >= offs[i + 1]
                                for i in range(len(offs) - 1)):
                        reasons.append("voice_offsets badhte hue nahi hain")
                mix_peak = audio_meta.get("mix_peak", 0)
                # bed_peak missing = naapa hi nahi gaya, range jaanch
                # skip (asal caller kabhi nahi deta toh har shayari
                # fail hoti); present ho toh [-60,-24] lazmi.
                bed_peak = audio_meta.get("bed_peak_dbfs")
                if isinstance(mix_peak, bool) or \
                        not isinstance(mix_peak, (int, float)) or \
                        not math.isfinite(mix_peak):
                    reasons.append("mix_peak non-finite")
                elif mix_peak < 0 or mix_peak > 0.97:
                    reasons.append(
                        f"audio peak out of range: {mix_peak}")
                if bed_peak is not None and (
                        isinstance(bed_peak, bool) or
                        not isinstance(bed_peak, (int, float)) or
                        not math.isfinite(bed_peak)):
                    reasons.append("bed_peak_dbfs non-finite")
                elif bed_peak is not None and \
                        (bed_peak < -60 or bed_peak > -24):
                    reasons.append(
                        f"music-bed level out of range: {bed_peak}dBFS")

    # B23 + 30 Dec jad: caption-awaaz mel — har boli line ka
    # caption banna chahiye. Pehle bina shart ek line ki chhoot
    # thi: 1-line reel bina caption aur 2-line reel ek caption
    # par bhi pass ho jati thi (blank-caption verdict jhootha).
    # Chhoot sirf asal hook line ko hai, jab hook_text wahi line
    # ho aur hook banner use pehle segment par dikhata hai.
    _spoken = [ln for ln in lines
               if isinstance(ln, str) and ln.strip()]
    _cap_lines = sanitize_caption_lines(_spoken, hook_text=hook_text)
    _hook_norm = re.sub(r"\s+", " ", str(hook_text or "")).strip().lower()
    _hook_exempt = 1 if _hook_norm and any(
        re.sub(r"\s+", " ", ln).strip().lower() == _hook_norm
        for ln in _spoken) else 0
    if _spoken and len(_cap_lines) < len(_spoken) - _hook_exempt:
        reasons.append(
            f"caption gayab: {len(_spoken)} line mein sirf "
            f"{len(_cap_lines)} caption bane — caption-awaaz "
            "mel nahi")
    review_requirements, review_reasons = _visual_review_gate(
        bg_images, lines, kind, visual_reviews)
    reasons.extend(review_reasons)
    reasons.extend(_photo_manifest_problems(photo_manifest, lines))

    return {"ok": not reasons, "reasons": reasons,
            "warnings": _photo_manifest_warnings(photo_manifest),
            "bg_detail": details, "words_timed": words,
            "visual_review_required": review_requirements}


# ----------------------------------------------------------------- render
def _reel_motion_vf(idx, dur):
    """Segment zoom/pan vf hissa (15 Dec motion-quality draft, sudhra).

    Draft ki galtiyaan yahan nahi: _ease_in_out(0)/(_ease_in_out(1))
    precompute karne se expression linear hi rehta tha (0 aur 1),
    _ease_in_out(0.5)=0.5 se pan aadha ho jata tha, 25% zoom + 120px
    pan baked pill/chehra kaat deta, aur zoompan par fps=30:round=0
    ffmpeg mein option hi nahi hai (asal error). Yahan smoothstep
    asal expression mein hai, zoom 1.0->1.14, pan crop-margin ke
    andar bandha hai (window kabhi frame se bahar nahi), input
    1620x2880 supersample hai taaki zoompan jitter kam ho.
    Parallax nahi: bg+pill ek hi baked layer hai, alag foreground
    asset bina nakli depth nahi banegi.
    """
    if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0:
        raise ValueError("idx non-negative int ho")
    if isinstance(dur, bool) or not isinstance(dur, (int, float)) \
            or not math.isfinite(dur) or dur <= 0:
        raise ValueError("dur finite positive ho")
    frames = max(1, int(round(float(dur) * 30)))
    t = f"(on/{frames - 1})" if frames > 1 else "0"
    eased = f"({t}*{t}*(3-2*{t}))"
    if idx % 2 == 0:  # zoom-in, pan ek disha
        z = f"min(1+0.14*{eased},1.14)"
        direction = 1
    else:             # zoom-out, pan ulti disha
        z = f"max(1.14-0.14*{eased},1.0)"
        direction = -1
    # Pan margin ke 40% (x) / 30% (y) ke andar: x hamesha
    # [0, iw-iw/zoom] mein, isliye kinara kabhi khaali/clamp nahi.
    x = (f"(iw-iw/zoom)/2+{direction}*0.40*((iw-iw/zoom)/2)"
         f"*(2*{eased}-1)")
    y = (f"(ih-ih/zoom)/2-0.30*((ih-ih/zoom)/2)*(2*{eased}-1)")
    return (f"scale=1620:2880:flags=lanczos,zoompan=z='{z}'"
            f":x='{x}':y='{y}':d={frames}:s=1080x1920:fps=30")


def _transition_for(kind, idx):
    """Line-transition: gaana/shayari par dissolve (sukoon), baaki
    par smooth slide disha badal-badal kar. Draft ka fadeblack
    har dusri line par kaala dip deta — reject."""
    if isinstance(idx, bool) or not isinstance(idx, int) or idx < 1:
        raise ValueError("idx positive int ho")
    if kind in ("song", "shayari", "bakchodi", "editing", "ramtech"):
        # smoothleft/right slide se caption bhi saath sarakta tha —
        # font hilta dikhta tha (16 Dec shikayat). Dissolve mein
        # text apni jagah rehta hai, sirf photo badalti hai.
        return "dissolve"
    raise ValueError(f"unknown kind: {kind!r}")


_FRAMEWALA_TRANSITIONS = (
    "dissolve", "fade", "wipeleft", "wiperight", "wipeup", "wipedown")


def _framewala_transition_for(rendered_effect, idx):
    if not isinstance(rendered_effect, dict):
        raise ValueError("FrameWala rendered effect must be a dict")
    variant = rendered_effect.get("variant")
    if (isinstance(variant, bool) or not isinstance(variant, int)
            or not 0 <= variant < 128):
        raise ValueError("FrameWala rendered effect variant is invalid")
    if isinstance(idx, bool) or not isinstance(idx, int) or idx < 1:
        raise ValueError("idx positive int ho")
    return _FRAMEWALA_TRANSITIONS[
        (variant + idx - 1) % len(_FRAMEWALA_TRANSITIONS)]


def _overlay_pill(img, job, idx, total):
    """Pehle jaisa logo pill (channel + kind), sirf progress
    bindu/dots nahi — Rishabh 14 Dec sudhaar."""
    from PIL import ImageDraw, ImageFont
    if not isinstance(job, dict) or 'channel' not in job or 'kind' not in job:
        raise ValueError("job must be dict with 'channel' and 'kind'")
    try:
        channel_label = CHANNEL_NAMES[job['channel']]
        kind_label = KIND_LABELS.get(job['kind'], job['kind'])
    except (KeyError, TypeError) as e:
        raise ValueError(f"invalid job labels: {e}") from e

    d = ImageDraw.Draw(img, "RGBA")
    label = f"{channel_label}  ·  {kind_label}"
    # Chauda fallback font (DejaVu — CI/nightly runner par Noto
    # ExtraBold nahi hota) par label safe zone se bahar jaakar render
    # crash karta tha. Font ghata kar fit karo, 28 se neeche nahi;
    # phir bhi na fit ho toh neeche wala check fail-closed rahega.
    from safe_zones import ZONES_9X16
    _max_w = ZONES_9X16["safe"][2]
    _size = 40
    font = ImageFont.truetype(SANS, _size)
    tw = d.textlength(label, font=font)
    while tw + 96 > _max_w and _size > 28:
        _size -= 2
        font = ImageFont.truetype(SANS, _size)
        tw = d.textlength(label, font=font)
    pill = (SAFE["x0"], SAFE["y0"], tw + 96, 72)
    from safe_zones import check_box
    if not check_box(pill, "9x16")["ok"]:
        raise ValueError("channel pill outside safe zone")
    x0, y0 = pill[:2]
    _rr(d, [x0, y0, x0 + pill[2], y0 + pill[3]], 36,
        fill=(8, 10, 24, 165),
        outline=(255, 196, 96, 200), width=2)
    d.ellipse([x0 + 24, y0 + 22, x0 + 52, y0 + 50],
              fill=(255, 140, 40, 255))
    d.text((x0 + 68, y0 + 36), label, font=font,
           fill=(255, 244, 224), anchor="lm")
    hook = job.get("hook_text")
    if idx == 0 and isinstance(hook, str) and hook.strip():
        # Hook banner pehle segment par — audience yahi rukti hai
        hfont_path = _caption_font_path(job["kind"], hook)
        hsize = 52
        hfont = ImageFont.truetype(hfont_path, hsize)
        words, rows, cur = hook.split(), [], ""
        for w_ in words:
            trial = (cur + " " + w_).strip()
            if d.textlength(trial, font=hfont) > W - 220 and cur:
                rows.append(cur); cur = w_
            else:
                cur = trial
        if cur:
            rows.append(cur)
        bh = 44 + len(rows) * 66
        _rr(d, [60, 360, W - 60, 360 + bh], 28,
            fill=(8, 10, 24, 190), outline=(255, 196, 96, 220),
            width=3)
        for ri, row in enumerate(rows):
            d.text((W // 2, 360 + 44 + ri * 66), row, font=hfont,
                   fill=(255, 214, 120), anchor="mm")
    return img


def _drawtext_chain(job, line, duration, tmp, timings=None, start_time=0.0,
                    text_prefix=""):
    """Har shabd apne samay par aata hai (cumulative), current shabd
    sunehra, pehle wale cream — asal word-by-word, daava nahi.
    timings mile toh awaaz-sync wale, warna pace wale."""
    import tempfile
    if not isinstance(job, dict) or 'kind' not in job:
        raise ValueError("job must be dict with 'kind'")

    if not isinstance(duration, (int, float)) or not math.isfinite(duration):
        raise ValueError(f"invalid duration: {duration!r}")
    if duration <= 0 or duration > 7200:
        raise ValueError(f"duration out of range: {duration}")
    if (isinstance(start_time, bool)
            or not isinstance(start_time, (int, float))
            or not math.isfinite(start_time) or start_time < 0):
        raise ValueError("start_time finite non-negative hona chahiye")
    if not isinstance(text_prefix, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{0,40}", text_prefix):
        raise ValueError("text_prefix galat hai")

    # Run #74b/#75: written caption render mein hook/meta/prompt kabhi na
    # jaye — timings wale raaste par bhi sanitized line hi use ho.
    _orig_line = line
    _san_cap = sanitize_caption_lines([line], hook_text=job.get("hook_text"))
    if not _san_cap:
        return ""
    line = _san_cap[0]
    if timings is not None and line != _orig_line:
        # Timings original line ke hain, sanitized line se mel nahi khate;
        # pace timings se safe render (galat/hook caption kabhi nahi).
        timings = None
    rows, size = layout_line(line, job["kind"],
                             size=job.get("_caption_size"))
    if timings is None:
        timings = word_timings(line, duration)
    flat = [b for row in rows for b in row]
    words = line.split()
    # Guarantee-B: split hue lambe shabd ke tukde flat mein zyada
    # hote hain, timing asal shabd ki hai — box apne word_index
    # ki timing lega. Timings shabd se kam hon (word_timings cap /
    # awaaz ke shabd kam) toh bache shabd bache samay mein pace
    # se bandhenge, crash nahi; galat shabd wali timing ab bhi
    # fail-closed hai.
    if len(timings) != len(words):
        _prefix_ok = len(timings) < len(words) and all(
            isinstance(tm, dict) and tm.get("word") == words[i]
            for i, tm in enumerate(timings))
        if not _prefix_ok:
            raise ValueError(
                f"timings count {len(timings)} != words {len(words)}")
        _last_end = float(timings[-1]["end"]) if timings else 0.25
        if not timings or _last_end >= duration - 1e-9:
            _step = (duration * 0.72) / len(words)
            timings = [{
                "word": w,
                "start": round(0.25 + i * _step, 3),
                "end": round(duration if i + 1 == len(words)
                             else 0.25 + (i + 1) * _step, 3),
            } for i, w in enumerate(words)]
        else:
            _n_pad = len(words) - len(timings)
            _step = (duration - _last_end) / _n_pad
            timings = list(timings) + [{
                "word": words[len(timings) + j],
                "start": round(_last_end + j * _step, 3),
                "end": round(duration if j + 1 == _n_pad
                             else _last_end + (j + 1) * _step, 3),
            } for j in range(_n_pad)]

    # Validate timings
    for i, tm in enumerate(timings):
        if not isinstance(tm, dict):
            raise ValueError(f"timing[{i}] not dict")
        try:
            s = float(tm["start"]); e = float(tm["end"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"timing[{i}] missing/ bad start/end")
        if not math.isfinite(s) or not math.isfinite(e) or s < 0 or e > duration or s >= e:
            raise ValueError(f"timing[{i}] invalid interval: ({s},{e})")
        if "word" not in tm or tm["word"] != words[i]:
            raise ValueError(f"timing[{i}] word mismatch")
    box_timings = []
    for i, box in enumerate(flat):
        wi = box.get("word_index", i) if isinstance(box, dict) else i
        if isinstance(wi, bool) or not isinstance(wi, int) \
                or not (0 <= wi < len(timings)):
            raise ValueError(f"box[{i}] word_index galat hai")
        box_timings.append(timings[wi])

    font = _caption_font_path(job["kind"], line)
    parts = []
    for i, (box, tm) in enumerate(zip(flat, box_timings)):
        start = float(tm["start"]) + start_time
        end = float(tm["end"]) + start_time
        tf = os.path.join(tmp, f"{text_prefix}w{i}.txt")
        # Write textfile atomically, refusing symlinks
        fd, tmp_tf = tempfile.mkstemp(suffix='.txt', dir=tmp)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(box["word"])
        os.replace(tmp_tf, tf)

        base = (f"drawtext=fontfile={_ff_path(font)}"
                f":textfile={_ff_path(tf)}:fontsize={size}"
                f":x={box['x']}:y={box['y']}:shadowcolor=black@0.92"
                f":shadowx=0:shadowy=4:borderw=4:bordercolor=black@0.85")
        # Shabd fade bhi smoothstep: linear alpha pop lagta tha.
        _u = f"min(1\\,(t-{start})/0.20)"
        fade = f"({_u})*({_u})*(3-2*({_u}))"
        parts.append(f"{base}:fontcolor=0xFFD166"
                     f":enable='between(t,{start},{end})'"
                     f":alpha='{fade}'")
        if tm["end"] < duration - 1e-9:
            parts.append(f"{base}:fontcolor=0xFFF8EB"
                         f":enable='between(t,{end},{duration + start_time})'"
                         f":alpha='1'")
    return ",".join(parts)


def _component_fingerprints(job, bgs, bg_source, voice_parts, bed_wav,
                            tmp_dir):
    """Reel ke andar ke component fingerprints (15 Dec component-
    novelty draft): per-line PIL photo/screenshot/composite,
    combined voiceover, BGM bed. tmp delete se PEHLE banta hai.
    Wapas (components, error): fingerprint blocked/malformed par
    error non-None (fail-closed, chup pass nahi). Same-job dedupe
    canonical JSON key par — cyclic screenshot self-block nahi.
    Role: screenshot sirf asal screenshot par (run #60: concept
    demo ke bg_source mein "asal screenshot nahi" likha hai, us
    substring se woh screenshot ban jata tha — concept demo ab
    per_line hai), editing composite=per_line (before/after
    jhootha role nahi), hero sirf jab bg_source hero kahe aur
    per-line photo na ho, warna per_line."""
    import media_novelty as _mn
    import audio_novelty as _an
    components, seen = [], set()

    def _add(fp, role, source, is_audio):
        if is_audio:
            ok = isinstance(fp, dict) and fp.get("kind") == "audio" \
                and isinstance(fp.get("tokens"), list) and fp["tokens"]
        else:
            ok = isinstance(fp, dict) and fp.get("ok") is True
        if not ok:
            wajah = fp.get("wajah") if isinstance(fp, dict) else None
            return f"component fingerprint fail ({role}): {wajah or 'malformed'}"
        key = (role, json.dumps(fp, sort_keys=True))
        if key not in seen:
            seen.add(key)
            components.append({"fp": fp, "role": role, "source": source})
        return None

    kind = job.get("kind")
    _bg_src = bg_source.strip().lower() \
        if isinstance(bg_source, str) else ""
    _concept_demo = (
        str(job.get("visual_source") or "").strip().lower()
        == "concept_demo"
        or "concept demo" in _bg_src
        or "screenshot nahi" in _bg_src)
    _asal_screenshot = (
        kind == "ramtech" and not _concept_demo
        and (_bg_src.startswith("asal software screenshot")
             or _bg_src.startswith("asal screenshot")))
    if _asal_screenshot:
        img_role = "screenshot"
    elif isinstance(bg_source, str) and "hero-photo" in bg_source \
            and "generated-line-photo" not in bg_source \
            and "cached-line-photo" not in bg_source:
        img_role = "hero"
    else:
        img_role = "per_line"
    for i, img in enumerate(bgs or []):
        err = _add(_mn.fingerprint_image_pil(img), img_role,
                   f"bg[{i}]", False)
        if err:
            return components, err
    if voice_parts:
        # combined voiceover wav: samples float32 mono 44100 Hz
        # (synth_voice ffmpeg -ar 44100 se pakka), beech mein halki
        # khamoshi. Wahi lines/cache awaaz dusre job mein repeat
        # pakdi jayegi — no-repeat niyam se sahi, owner ko batana hai.
        import numpy as np
        gap = np.zeros(int(0.25 * 44100), dtype=np.float32)
        chunks = []
        for p in voice_parts:
            chunks.append(np.asarray(p["samples"], dtype=np.float32))
            chunks.append(gap)
        combined = np.concatenate(chunks) if chunks else gap
        voice_wav = os.path.join(tmp_dir, "voiceover.wav")
        pcm = (np.clip(combined, -1, 1) * 32767).astype("<i2")
        _atomic_write_wav(voice_wav, 1, 2, 44100, pcm.tobytes())
        err = _add(_an.fingerprint_audio_path(voice_wav), "voiceover",
                   "voice_parts", True)
        if err:
            return components, err
    if bed_wav:
        # BGM sakht gate: seeded bed (make_music_bed seed) ke baad hi
        # imaandaar hai; seed wiring render_with_meta mein hai.
        err = _add(_an.fingerprint_audio_path(bed_wav), "bgm",
                   "bed.wav", True)
        if err:
            return components, err
    return components, None


def render_with_meta(job, lines, out_dir, line_seconds=None,
                     audio_path=None, out_name=None):
    """audio_path mile toh wahi asal audio (ACE-Step gaya gaana) reel
    mein lagega. Shayari/bakchodi mein Edge TTS voiceover + ducked
    bed, segment lambai asal boli gayi awaaz se banti hai. Baaki
    chord music-bed. out_name file ka naam badalta hai (v2 jaisi)."""
    if not isinstance(job, dict):
        raise ValueError("job must be a dictionary")
    for key in ("id", "kind", "channel"):
        if key not in job or not isinstance(job[key], str):
            raise ValueError(f"job {key} is malformed")

    stem_candidate = out_name if out_name is not None else job["id"]
    if not _is_safe_name(stem_candidate):
        raise ValueError("unsafe output stem")

    out_dir = _prepare_out_dir(out_dir)
    stem = stem_candidate
    line_seconds = _validate_line_seconds(line_seconds)
    lines = _validate_lines(lines)

    voice_parts, voice_err = None, None
    want_voice = (
        job["kind"] in VOICE_PROFILES
        and audio_path is None
        and line_seconds is None
        and os.environ.get("REEL_FACTORY_NO_VOICE") != "1"
        and os.environ.get("REEL_FACTORY_NO_NET") != "1"
    )
    if want_voice:
        try:
            voice_parts = synth_voice(
                lines, job["kind"], os.path.join(out_dir, "assets"))
        except Exception as exc:
            voice_err = _scrub_text(exc)

    audio_dur = None
    if audio_path is not None:
        if not isinstance(audio_path, str) or not audio_path:
            raise ValueError("invalid audio path")
        if os.path.islink(audio_path):
            raise ValueError("audio path cannot be a symlink")
        if not os.path.isfile(audio_path):
            raise ValueError(f"audio file not found: {os.path.basename(audio_path)}")
        try:
            from media_probe import probe_audio
            probe_result = probe_audio(audio_path)
        except Exception as exc:
            raise ValueError("audio probe failed") from exc
        if not isinstance(probe_result, dict) or probe_result.get("ok") is not True:
            problems = probe_result.get("problems") if isinstance(probe_result, dict) else None
            problem_text = ""
            if isinstance(problems, list):
                problem_text = "; ".join(str(p) for p in problems)
            raise ValueError("invalid audio probe result" + (": " + problem_text if problem_text else ""))
        duration = probe_result.get("duration")
        if duration is None or isinstance(duration, bool):
            raise ValueError("invalid audio duration")
        try:
            audio_dur = float(duration)
        except (TypeError, ValueError):
            raise ValueError("invalid audio duration")
        if not math.isfinite(audio_dur) or audio_dur <= 0:
            raise ValueError("invalid audio duration")

    if audio_dur is not None:
        each = audio_dur / len(lines)
        durations = [round(each + (0.30 if i else 0), 3)
                     for i in range(len(lines))]
    elif voice_parts:
        if len(voice_parts) != len(lines):
            raise ValueError("voice synthesis result mismatch")
        durations = [round(max(2.8, VOICE_LEAD + p["duration"]
                               + (MISRA_PAUSE if i < len(lines) - 1
                                  else LAST_HOLD)), 3)
                     for i, p in enumerate(voice_parts)]
    else:
        durations = []
        for line in lines:
            if line_seconds is not None:
                duration = float(line_seconds)
            else:
                duration = line_duration(line)
            durations.append(round(_finite_duration(duration, "line duration"), 3))

    for i, duration in enumerate(durations):
        durations[i] = round(_finite_duration(duration, f"segment {i} duration"), 3)

    durations = stretch_durations(durations, job["kind"])
    xfade = 0.30
    total = sum(durations) - xfade * (len(durations) - 1)
    if not math.isfinite(total) or total <= 0:
        raise ValueError("total duration must be finite and positive")

    bgs, bg_source = backgrounds(job, len(lines), out_dir, lines)
    if not isinstance(bgs, list) or len(bgs) != len(lines):
        raise ValueError("backgrounds result is malformed")

    tmp = None
    created_outside = []
    try:
        tmp = tempfile.mkdtemp(prefix="reel_factory_")

        bed_wav = None
        if audio_path is not None:
            wav = audio_path
            audio_meta = {"kind": "ace-step-generated-song",
                          "file": audio_path, "voice": True,
                          "note": "ACE-Step se gaya gaana, reel mein laga"}
        else:
            bed_wav = os.path.join(tmp, "bed.wav")
            bed_durs = [d - (xfade if i else 0)
                        for i, d in enumerate(durations)]
            if any(not math.isfinite(b) or b <= 0 for b in bed_durs):
                raise ValueError("segment duration too short for crossfade")
            # BGM seed: wahi job/lines retry par wahi bed, naya job
            # ya nayi lines = naya bed (15 Dec BGM draft wiring).
            # audio_path (ACE gaana) raaste par bed banta hi nahi.
            _job_seed = hashlib.sha256("|".join([
                job["id"], job["channel"], job["kind"],
                str(job.get("retry_count") or 0),
                str(job.get("novelty_variation") or 0),
                "\n".join(lines)]).encode("utf-8")).hexdigest()
            # bed_mood sirf job mein saaf diya ho tabhi; kind se mood
            # guess NAHI (galat mood = ValueError, render fail-closed).
            audio_meta = make_music_bed(
                job["kind"], bed_durs, bed_wav,
                gain=BED_GAIN_WITH_VOICE if voice_parts else 1.0,
                seed=_job_seed, mood=job.get("bed_mood"))
            if not isinstance(audio_meta, dict):
                raise ValueError("music bed result is malformed")
            wav = bed_wav
            if voice_parts:
                offsets, acc = [], 0.0
                for i, d in enumerate(durations):
                    offsets.append(round(acc - xfade * i + VOICE_LEAD, 3))
                    acc += d
                wav = os.path.join(tmp, "mix.wav")
                audio_meta.update({
                    "voice": True,
                    "voice_profile": VOICE_PROFILES[job["kind"]],
                    "voice_line_durations": [p["duration"]
                                             for p in voice_parts],
                    "caption_timing_sources": [
                        p.get("caption_timing_source", "estimate")
                        for p in voice_parts],
                    "voice_offsets": offsets,
                    "misra_pause_sec": MISRA_PAUSE,
                    "mix_peak": mix_voice_and_bed(voice_parts, offsets,
                                                  bed_wav, total, wav),
                    "note": "asal awaaz + ducked music-bed, echo nahi"})
            else:
                audio_meta["voice"] = False
                if line_seconds is not None:
                    audio_meta["voice_exempt"] = "line_seconds preview"
                if voice_err:
                    audio_meta["voice_error"] = voice_err

        # component fingerprints tmp delete se pehle; fail-closed:
        # fingerprint na bane toh preview-ready kabhi nahi
        component_fingerprints, _comp_err = _component_fingerprints(
            job, bgs, bg_source, voice_parts, bed_wav, tmp)
        # Batch28: visual review producer — job mein review na hon
        # toh Gemini vision se exact-image review bharo; fail ho
        # toh gate fail-closed rahega (nakli review kabhi nahi).
        _raw_map = job.get("_raw_review_images") or {}
        _review_bgs = [_raw_map.get(_i, bgs[_i])
                       for _i in range(len(bgs))]
        ensure_visual_reviews(job, _review_bgs, lines)
        gate = quality_gate(
            _review_bgs, lines, job["kind"], audio_meta, bg_source=bg_source,
            visual_reviews=job.get("visual_reviews"),
            photo_manifest=(job.get("photo_manifest")
                            if job.get("photo_manifest") else None),
            hook_text=job.get("hook_text"))
        gate = _validate_gate(gate)
        if _comp_err:
            gate = dict(gate)
            gate["ok"] = False
            gate["reasons"] = list(gate.get("reasons") or []) + [_comp_err]
        # Producer fail ki saaf wajah gate tak (16 Dec): sirf
        # 'exact-image visual review missing' se jad nahi dikhti thi
        # — key/HTTP/parse, jo bhi hua, generation_error mein jaye.
        if voice_err:
            gate = dict(gate)
            gate["ok"] = False
            gate["reasons"] = list(gate.get("reasons") or []) + [
                "awaaz fail asal wajah: "
                + _scrub_secrets(str(voice_err))[:300]]
        _vr_err = job.get("visual_review_error")
        if isinstance(_vr_err, str) and _vr_err.strip():
            gate = dict(gate)
            gate["ok"] = False
            gate["reasons"] = list(gate.get("reasons") or []) + [
                "visual review producer fail: "
                + _scrub_secrets(_vr_err)[:VISUAL_REVIEW_ERROR_MAX]]

        # B22: gate fail par poora render nahi — segment/final
        # ffmpeg kharch band, wajah gate mein saaf. Preview ke
        # liye pehla frame PNG sasta saboot hai, MP4 nahi banta
        # aur status preview-blocked hi rehta hai (bypass nahi).
        if not gate.get("ok"):
            _prev_png = _safe_output_path(
                out_dir, stem + "-gate-preview.png")
            try:
                bgs[0].copy().save(_prev_png)
                created_outside.append(_prev_png)
            except Exception:
                _prev_png = None
            return {"file": None,
                    "preview_frame": _prev_png,
                    "duration_sec": round(total, 2),
                    "background_source": bg_source,
                    "visual_reviews": list(
                        job.get("visual_reviews") or []),
                    "visual_review_error":
                        job.get("visual_review_error") or "",
                    "photo_manifest": list(
                        job.get("photo_manifest")
                        or job.get("editing_photo_proof") or []),
                    "component_fingerprints":
                        component_fingerprints,
                    "quality": gate,
                    "audio": audio_meta,
                    "rendered_effect": job.get("rendered_effect"),
                    "render_fallback": "",
                    "render_fallback_captions_ok": False,
                    "render_skipped_gate_fail": True,
                    "probe": {"ok": False,
                              "reason": "gate fail — render nahi hua"},
                    "status": "preview-blocked-quality"}
        # Poori reel ek caption size + ek baseline (hilna band).
        job["_caption_size"] = caption_size_for(lines, job["kind"])
        framewala_post_transition_captions = (
            job.get("channel") == "editing"
            and job.get("kind") == "editing"
            and isinstance(job.get("rendered_effect"), dict))
        caption_segments = []
        # 30 Dec jad: caption saboot asal ginati se — pehle ek bhi
        # caption bane toh True ho jata tha aur bina fallback ke
        # captions_ok hamesha True tha, chahe caption gayab hon.
        _caption_required = len(sanitize_caption_lines(
            list(lines or []), hook_text=job.get("hook_text")))
        _caption_drawn = 0
        segments = []
        for i, (line, dur) in enumerate(zip(lines, durations)):
            frame = bgs[i].copy()
            bg_png = _safe_output_path(out_dir, f"{stem}-{i}.png")
            created_outside.append(bg_png)
            frame.save(bg_png)
            from PIL import Image
            pill_png = os.path.join(tmp, f"pill{i}.png")
            pill = _overlay_pill(
                Image.new("RGBA", frame.size, (0, 0, 0, 0)),
                job, i, len(lines))
            pill.save(pill_png)
            seg = os.path.join(tmp, f"seg{i}.mp4")
            # Asal Edge WordBoundary timing pehle; na ho toh purana
            # andaza (source audio_meta mein record hai).
            _asal = (voice_parts[i].get("word_timings")
                     if voice_parts else None)
            if _asal:
                timings = [{"word": t["word"],
                            "start": round(VOICE_LEAD + t["start"], 3),
                            "end": round(VOICE_LEAD + t["end"], 3)}
                           for t in _asal]
            else:
                timings = (word_timings(line, dur, VOICE_LEAD,
                                        voice_parts[i]["duration"])
                           if voice_parts else None)
            if framewala_post_transition_captions:
                caption_segments.append((
                    line, dur, timings or word_timings(line, dur)))
                captions = ""
            else:
                captions = _drawtext_chain(job, line, dur, tmp, timings)
                if captions and captions.strip():
                    _caption_drawn += 1
            caption_filter = f"{captions}," if captions else ""
            filter_complex = (
                f"[0:v]{_reel_motion_vf(i, dur)}[motion];"
                f"[motion][1:v]overlay=0:0:shortest=1,{caption_filter}"
                "unsharp=5:5:0.55:5:5:0.0,"
                "eq=saturation=1.10:contrast=1.05,"
                "format=yuv420p[vout]")
            try:
                subprocess.run(["ffmpeg", "-y", "-v", "error",
                                "-loop", "1", "-framerate", "30",
                                "-t", str(dur), "-i", bg_png,
                                "-loop", "1", "-framerate", "30",
                                "-t", str(dur), "-i", pill_png,
                                "-filter_complex", filter_complex,
                                "-map", "[vout]", "-t", str(dur),
                                "-c:v", "libx264",
                                "-crf", "17", "-preset", "medium", seg],
                               check=True, timeout=_FFMPEG_TIMEOUT)
            except subprocess.TimeoutExpired:
                raise ValueError("ffmpeg timed out during segment render")
            except subprocess.CalledProcessError:
                raise ValueError("ffmpeg failed during segment render")
            segments.append(seg)

        inputs = []
        for seg in segments:
            inputs += ["-i", seg]
        filt, prev, offset = [], "0:v", 0.0
        for i in range(1, len(segments)):
            offset += durations[i - 1] - xfade
            if offset < 0:
                raise ValueError("segment durations too short for crossfade")
            out = f"vx{i}"
            transition = (
                _framewala_transition_for(job["rendered_effect"], i)
                if framewala_post_transition_captions
                else _transition_for(job["kind"], i))
            filt.append(
                f"[{prev}][{i}:v]xfade="
                f"transition={transition}"
                f":duration={xfade}:offset={offset:.2f}[{out}]")
            prev = out

        mp4 = _safe_output_path(out_dir, stem + ".mp4")
        if audio_path:
            af = ("loudnorm=I=-14:TP=-1.5:LRA=11,"
                  f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2")
        elif voice_parts:
            af = ("loudnorm=I=-15:TP=-1.5:LRA=7,"
                  f"afade=t=out:st={max(total - 0.9, 0):.2f}:d=0.9")
        else:
            af = "loudnorm=I=-14:TP=-1.5:LRA=11"

        caption_chain = ""
        if framewala_post_transition_captions:
            caption_offset = 0.0
            caption_chains = []
            for i, (line, dur, timings) in enumerate(caption_segments):
                _chain = _drawtext_chain(
                    job, line, dur, tmp, timings, start_time=caption_offset,
                    text_prefix=f"line{i}_")
                if _chain and _chain.strip():
                    caption_chains.append(_chain)
                if i < len(caption_segments) - 1:
                    caption_offset += dur - xfade
            caption_chain = ",".join(
                c for c in caption_chains if c.strip())
            _caption_drawn = len(caption_chains)
        _captions_ok_actual = _caption_drawn >= _caption_required
        _simple_mode = (job.get("_render_simple") is True)
        from motion_graphics import (accent_for, channel_name,
                                     clean_text as _mg_clean,
                                     final_overlay_chain)
        _mg_title = _mg_clean(
            job.get("topic") or job.get("title") or "", 64)
        _mg_font = _caption_font_path(job["kind"], _mg_title or "title")
        _mg_overlay = final_overlay_chain(
            total, W, H, accent=accent_for(job.get("channel")),
            title=_mg_title,
            subtitle=channel_name(job.get("channel") or job["kind"]),
            font=_mg_font, text_dir=tmp, kind=job["kind"])
        filter_complex = _final_video_filter(
            len(segments), filt, prev, caption_chain,
            simple=_simple_mode, total=total,
            accent=accent_for(job.get("channel")),
            overlay=_mg_overlay)

        created_outside.append(mp4)
        # Teesri trial: lambi reel/long 5M par 50MiB seema
        # paar; duration hisaab se maxrate (44MiB lakshya).
        _mr = min(5_000_000, max(800_000, int(
            44 * 1024 * 1024 * 8 / max(total, 1)) - 192_000))
        _final_cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-i", wav,
                      "-filter_complex", filter_complex,
                      "-map", "[vout]", "-map", f"{len(segments)}:a",
                      "-c:v", "libx264", "-crf", "19",
                      "-maxrate", str(_mr),
                      "-bufsize", str(_mr * 2), "-preset", "medium",
                      "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                      "-af", af,
                      "-t", f"{total:.2f}", "-movflags", "+faststart", mp4]
        _render_fallback = _run_final_render_ffmpeg(
            _final_cmd, len(segments),
            max(_FFMPEG_TIMEOUT, int(float(total) * 10)))
        if not _render_fallback and _simple_mode:
            _render_fallback = "simple concat fallback (_render_simple)"
        if _render_fallback and framewala_post_transition_captions:
            # Simple concat drops post-transition caption_chain.
            _render_fallback_captions_ok = False
        else:
            # Non-FrameWala captions segment ke andar baked hain;
            # bina fallback ke bhi saboot asal ginati hi hai —
            # pehle yahan bina jaanch True mil jata tha.
            _render_fallback_captions_ok = _captions_ok_actual
        if not _render_fallback_captions_ok:
            gate = dict(gate)
            gate["ok"] = False
            gate["reasons"] = list(gate.get("reasons") or []) + [
                "fallback render: caption gayab"
                if _render_fallback else
                f"caption gayab: {_caption_required} chahiye the, "
                f"{_caption_drawn} bane"]

        probe_ok = False
        try:
            from media_probe import probe_media
            probe = probe_media(
                mp4, max_duration=max(180.0, float(total) + 5.0))
        except Exception:
            probe = None

        if isinstance(probe, dict) and probe.get("ok") is True:
            width = probe.get("width")
            height = probe.get("height")
            duration = probe.get("duration")
            if (width == 1080 and height == 1920
                    and not isinstance(duration, bool)
                    and isinstance(duration, (int, float))
                    and math.isfinite(duration)
                    and duration > 0
                    and abs(duration - total) <= max(0.5, 0.02 * total)):
                probe_ok = True

        if not probe_ok:
            try:
                os.unlink(mp4)
            except OSError:
                pass  # C49:CLEANUP
            if mp4 in created_outside:
                created_outside.remove(mp4)

        status = ("preview-ready"
                  if gate["ok"] and probe_ok
                  else "preview-blocked-quality")

        return {"file": mp4 if probe_ok else None,
                "duration_sec": round(total, 2),
                "background_source": bg_source,
                "visual_reviews": list(job.get("visual_reviews") or []),
                "visual_review_error":
                    job.get("visual_review_error") or "",
                "photo_manifest": list(
                    job.get("photo_manifest")
                    or job.get("editing_photo_proof") or []),
                "component_fingerprints": component_fingerprints,
                "quality": gate,
                "audio": audio_meta,
                "rendered_effect": job.get("rendered_effect"),
                "render_fallback": _render_fallback,
                "render_fallback_captions_ok": _render_fallback_captions_ok,
                "probe": {"ok": probe_ok, "reason": "ok" if probe_ok else "invalid output media"},
                "status": status}
    except BaseException:
        for path in created_outside:
            try:
                os.unlink(path)
            except OSError:
                pass  # C49:CLEANUP
        raise
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def render(job, lines, out_dir, seconds_per_line=None):
    return render_with_meta(job, lines, out_dir,
                            line_seconds=seconds_per_line)["file"]


def run(out_dir, only=None, out_name=None):
    out_dir = _prepare_out_dir(out_dir)
    if out_name is not None and not _is_safe_name(out_name):
        raise ValueError("unsafe out_name")

    if only is not None:
        found = any(isinstance(q, dict) and q.get("id") == only
                    for q in QUEUE)
        if not found:
            print(f"unknown reel id: {only}", file=sys.stderr)
            raise ValueError("unknown reel id")

    manifest = {"posting": "BAND — 16 Dec taala, final OK ke baad hi",
                "reels": []}

    for job in QUEUE:
        job_id = job.get("id") if isinstance(job, dict) else None
        if only is not None and job_id != only:
            continue

        lines, src = script_lines(job)
        ace_job, audio_path = None, None
        if job["kind"] == "song":
            prev_path = os.path.join(out_dir, "ace-song-job.json")
            if os.path.islink(prev_path):
                raise ValueError("previous ACE job file symlink not allowed")
            if os.path.exists(prev_path):
                try:
                    with open(prev_path, "r", encoding="utf-8") as handle:
                        prev = json.load(handle)
                except Exception:
                    prev = {}
                if not isinstance(prev, dict):
                    prev = {}
                if prev.get("status") == "audio-ready":
                    candidate = prev.get("audio_file")
                    if candidate:
                        viable = _viable_existing_audio(candidate, out_dir)
                        if viable is not None:
                            ace_job, audio_path = prev, viable
                elif prev.get("status") == "error" and \
                        os.environ.get("ACE_ENABLED") != "true":
                    ace_job = prev

            if ace_job is None:
                ace_job = ace_submit(ace_payload(lines), out_dir)
                if not isinstance(ace_job, dict):
                    raise ValueError("ACE job result is malformed")
                if ace_job.get("status") == "audio-ready":
                    audio_path = ace_job.get("audio_file")
                    if audio_path:
                        audio_path = _viable_existing_audio(audio_path, out_dir)
                        if audio_path is None:
                            raise ValueError("ACE audio output is not usable")

        meta = render_with_meta(job, lines, out_dir,
                                audio_path=audio_path,
                                out_name=out_name if only else None)

        entry = {"id": job["id"], "channel": job["channel"],
                 "channel_name": CHANNEL_NAMES[job["channel"]],
                 "kind": job["kind"], "lines": lines, "script_source": src,
                 "file": meta["file"], "status": meta["status"],
                 "duration_sec": meta["duration_sec"],
                 "background_source": meta["background_source"],
                 "quality": meta["quality"], "audio": meta["audio"],
                 "probe": meta.get("probe"),
                 "word_timing": "word-by-word cumulative reveal"}
        if job["kind"] == "song":
            entry["ace"] = ace_job.get("status") if isinstance(ace_job, dict) else "missing"
            entry["note"] = (
                "ACE-Step gaya gaana reel mein laga hai"
                if audio_path else
                "preview chord music-bed par hai; asal gaya gaana "
                "ACE-Step job se aayega (HF token quota) — gaya "
                "gaana hone ka daava nahi")

        if isinstance(meta.get("file"), str) and meta["file"]:
            try:
                from storage_archive import archive_file
                entry["archive"] = archive_file(
                    meta["file"], caption=job["id"],
                    manifest_path=os.path.join(out_dir, "archive-manifest.json"),
                    channel=job.get("channel") if isinstance(job, dict) else None,
                    job_id=job.get("id") if isinstance(job, dict) else None)
            except Exception as exc:
                entry["archive"] = {"status": "archive jaanch fail: " + _scrub_text(exc)[:200]}
        else:
            entry["archive"] = {"status": "skipped-invalid-media"}

        manifest["reels"].append(entry)
        print(job["id"], entry["status"], src, meta["background_source"],
              "detail", meta["quality"].get("bg_detail"))

    _write_json_atomic(os.path.join(out_dir, "manifest.json"), manifest)
    return manifest




def _clamp_int(value, default, low, high):
    if isinstance(value, bool):
        value = default
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        n = default
    if not math.isfinite(float(n)):
        n = default
    return min(max(n, low), high)


def _clamp_float(value, default, low, high):
    try:
        f = float(value)
    except (TypeError, ValueError, OverflowError):
        f = default
    if not math.isfinite(f):
        f = default
    return min(max(f, low), high)


def _clean_text(value, max_len=2000):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = "".join(ch for ch in value if ch >= " " or ch == "\t")
    value = re.sub(r"\s+", " ", value).strip()
    return value[:max_len]


def _safe_id(job):
    if isinstance(job, dict):
        raw = job.get("id")
    else:
        raw = None
    if not isinstance(raw, str):
        raw = ""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", raw)[:64]
    return safe or "reel"


_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")


_BEARER_RE = re.compile(r"(?i)(?<=\b)bearer\s+[A-Za-z0-9._\-]{4,}")


_PROVIDER_TOKEN_RE = re.compile(
    r"(?i)\b(?:hf_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,}|"
    r"github_pat_[A-Za-z0-9_\-]{20,})\b")


_HEX_RE = re.compile(r"(?i)\b[0-9a-f]{32,}\b")


_UNIX_PATH_RE = re.compile(r"(?i)(/[A-Za-z0-9_\-./@+~]{2,})")


_WIN_PATH_RE = re.compile(r"(?i)[A-Za-z]:\\[^\s\"']*")


def _scrub_secrets(value):
    if value is None:
        return ""
    text = str(value)
    text = _BEARER_RE.sub("<redacted-token>", text)
    text = _PROVIDER_TOKEN_RE.sub("<redacted-token>", text)
    text = _HEX_RE.sub("<redacted-hex>", text)
    text = _UNIX_PATH_RE.sub("<path>", text)
    text = _WIN_PATH_RE.sub("<path>", text)
    return text.strip()


def _valid_token(token):
    if token is None:
        return False
    if not isinstance(token, str):
        return False
    token = token.strip()
    if not token or len(token) > 2048:
        return False
    if "\n" in token or "\r" in token or "\x00" in token:
        return False
    return bool(_TOKEN_RE.match(token))


def _ensure_real_photo_prompt(text):
    # Batch-6 sudhaar: draft wala sirf clean karta tha, real-life
    # photo style gayab ho gaya tha — asal rule (real_photo_rules)
    # se hi guzaro, painting/stock band barkarar.
    text = _clean_text(text, 2000)
    if not text:
        text = HERO_SCENES["song"]
    return ensure_real_photo_prompt(text)


ACE_HOST = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(ACE_SPACE).netloc


def _env_dict(env):
    if env is None:
        return os.environ
    if isinstance(env, Mapping):
        return env
    return {}


def _read_capped(resp, max_bytes):
    chunks = []
    total = 0
    while True:
        room = max_bytes - total + 1
        if room <= 0:
            raise RuntimeError("response too large")
        chunk = resp.read(min(65536, room))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise RuntimeError("response too large")
        chunks.append(chunk)
    return b"".join(chunks)


class _AceRedirectHandler(urllib.request.HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            new = urllib.parse.urlparse(newurl)
            old = urllib.parse.urlparse(req.full_url)
        except Exception:
            return None
        if (new.scheme != "https" or new.netloc != old.netloc
                or new.username or new.password or new.port):
            return None
        new_req = urllib.request.Request(newurl, headers=dict(req.headers))
        # Same host only; Authorization is safe to keep, but revalidate.
        if "Authorization" in new_req.headers:
            new_req.headers["Authorization"] = req.headers.get("Authorization")
        return new_req


def _bounded_opener():
    import urllib.request
    return urllib.request.build_opener(
        _AceRedirectHandler(), urllib.request.ProxyHandler({}))


def _urlopen_capped(req, timeout, max_bytes):
    opener = _bounded_opener()
    resp = opener.open(req, timeout=timeout)
    try:
        return _read_capped(resp, max_bytes)
    finally:
        resp.close()


def _resolve_audio_url(audio):
    if not isinstance(audio, dict):
        raise RuntimeError("invalid audio object")
    raw = audio.get("url") or audio.get("path") or ""
    if not isinstance(raw, str):
        raw = str(raw)
    if raw.startswith("/"):
        raw = ACE_SPACE + raw
    try:
        parsed = urllib.parse.urlparse(raw)
    except Exception:
        raise RuntimeError("invalid audio URL")
    if parsed.scheme != "https" or parsed.netloc != ACE_HOST:
        raise RuntimeError("invalid audio host")
    if parsed.username or parsed.password or parsed.port:
        raise RuntimeError("invalid audio credentials")
    if not parsed.path.startswith("/gradio_api/file="):
        raise RuntimeError("invalid audio path")
    import ipaddress
    try:
        ipaddress.ip_address(parsed.hostname)
        raise RuntimeError("noncanonical IP host")
    except ValueError:
        pass  # C49:PARSE-GUARD
    return raw


def _audio_extension(audio):
    name = (audio.get("orig_name") or audio.get("path") or "x.mp3")
    if not isinstance(name, str):
        name = str(name)
    ext = os.path.splitext(name.split("?")[0])[1].lower()
    if ext not in (".mp3", ".wav", ".ogg", ".flac"):
        ext = ".mp3"
    return ext


def _atomic_write_bytes(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if os.path.islink(path):
        raise RuntimeError("refusing symlink target")
    tmp = f"{path}.tmp{uuid.uuid4().hex[:8]}"
    try:
        with open(tmp, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
        raise
    try:
        dfd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass  # C49:BEST-EFFORT-WRITE


def _fit_layout(line, kind, size=None):
    """Line ko caption zone mein fit karo — crash kabhi nahi.

    Guarantee-B 28 Dec: lambi line par pehle ya toh akela lamba
    shabd ValueError deta tha, ya 30 size par row safe zone se
    bahar nikal jaati thi (quality gate fail, regen bekaar).
    Ab kram hai: diya gaya size pehle (reel-bhar ek size), fit
    na ho toh font chhota (24 tak, phir 16 tak), row zone ke
    andar badha kar, aur akela shabd phir bhi chauda ho toh use
    tukdo mein split karke (word_index se timing bandha rahega).
    Aakhri haal mein bhi boxes bante hain, exception nahi.
    """
    from PIL import Image, ImageDraw

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    safe_x0, safe_x1 = SAFE["x0"], SAFE["x1"]
    max_w = safe_x1 - safe_x0 - 40

    text = _clean_text(line, 300) if isinstance(line, str) else ""
    words = text.split() or [""]

    if size is not None:
        start_size = _strict_int(size, "caption size", 16, 82)
        candidates = [start_size] + [
            s for s in range(min(start_size - 1, 82), 15, -2)]
    else:
        candidates = list(range(82, 15, -3))
    chosen = None
    for cand in candidates:
        font = _font(kind, cand, line)
        space = probe.textlength(" ", font=font)
        tokens = _caption_tokens(words, probe, font, max_w,
                                 allow_split=cand <= 24)
        if tokens is None:
            continue
        rows = _caption_rows(tokens, space, max_w)
        chosen = (cand, font, space, rows)
        if len(rows) <= _caption_rows_max(cand):
            break
    cand, font, space, rows = chosen
    line_h = int(cand * 1.32)
    y = CAPTION_Y0
    out = []
    for row, row_w in rows:
        x = (safe_x0 + safe_x1) / 2 - row_w / 2
        placed = []
        for word, wi, word_w in row:
            placed.append({"word": word, "word_index": wi,
                           "x": round(x), "y": y,
                           "w": round(word_w), "h": line_h})
            x += word_w + space
        out.append(placed)
        y += line_h
    return out, cand


_MAX_IMAGE_FILE = 80 * 1024 * 1024


def _safe_image_file(path):
    if not isinstance(path, str):
        return False
    try:
        if os.path.islink(path):
            return False
        if not os.path.isfile(path):
            return False
        return os.path.getsize(path) <= _MAX_IMAGE_FILE
    except OSError:
        return False


def _read_route_safe(path):
    try:
        if os.path.islink(path):
            return None
        if os.path.getsize(path) > 2048:
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            data = fh.read(2048)
        return _clean_text(data, 256) or None
    except OSError:
        return None




def _strict_int(value, name, low=None, high=None):
    """Return an int, rejecting bools, non-ints, NaN/Inf, and out-of-range
    values.  Failure raises TypeError/ValueError and never silently clamps."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be an integer, not bool")
    if not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    if low is not None and value < low:
        raise ValueError(f"{name} must be >= {low}")
    if high is not None and value > high:
        raise ValueError(f"{name} must be <= {high}")
    return value


def _strict_float(value, name, low=None, high=None, exclude_zero=False):
    """Return a finite float, rejecting bools, non-numbers, NaN/Inf, and
    out-of-range values."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a number, not bool")
    if not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError(f"{name} must be finite")
    if low is not None and f < low:
        raise ValueError(f"{name} must be >= {low}")
    if high is not None and f > high:
        raise ValueError(f"{name} must be <= {high}")
    if exclude_zero and f == 0:
        raise ValueError(f"{name} must not be zero")
    return f


def _strict_nonempty_str(value, name, max_len=None):
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")
    if max_len is not None and len(value) > max_len:
        raise ValueError(f"{name} exceeds maximum length {max_len}")
    return value


KNOWN_KINDS = set(CANONICAL_KINDS)  # B7 ek soochi




_PATH_RE = re.compile(r'(?<![\w.-])(?:/[^\s:]+)+(?![^\s:]*\w)')


def _scrub_error(msg: str) -> str:
    """Replace absolute paths with '<path>' in error strings."""
    return _PATH_RE.sub('<path>', msg)


def _finite_float(value, name):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(v):
        raise ValueError(f"{name} must be finite")
    return v


def _atomic_write_wav(out_path, channels, sampwidth, framerate, frames):
    """Write WAV atomically, refusing to follow symlinks on out_path."""
    out_path = os.path.abspath(out_path)
    d = os.path.dirname(out_path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix='.wav', dir=d)
    try:
        with os.fdopen(fd, 'wb') as f:
            with wave.open(f, 'wb') as wf:
                wf.setnchannels(channels)
                wf.setsampwidth(sampwidth)
                wf.setframerate(framerate)
                wf.writeframes(frames)
        os.replace(tmp, out_path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
        raise


def _read_wav_stereo(path):
    """Decode any audio to stereo float32 (n,2), strict and fast."""
    try:
        proc = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', path,
             '-f', 'f32le', '-ar', '44100', '-ac', '2', '-'],
            capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError('ffmpeg timeout while decoding audio')
    if proc.returncode != 0:
        msg = (proc.stderr or b'').decode('utf-8', errors='replace').strip()
        raise RuntimeError('ffmpeg decode failed: ' + _scrub_error(msg))
    raw = proc.stdout
    if len(raw) % 8 != 0:
        raise RuntimeError('ffmpeg produced invalid stereo frames')
    import numpy as np
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def _safe_cache_file(path, min_size, max_size=50_000_000):
    """Return True if path exists, is not a symlink, and size in range."""
    if not os.path.exists(path):
        return False
    if os.path.islink(path):
        return False
    try:
        sz = os.path.getsize(path)
    except OSError:
        return False
    return min_size <= sz <= max_size


def _safe_assets_dir(assets_dir):
    if not isinstance(assets_dir, str) or not assets_dir:
        raise ValueError('assets_dir must be a non-empty string')
    return os.path.abspath(assets_dir)




_MAX_LINE_LENGTH = 2000


_MIN_LINE_SECONDS = 0.1


_MAX_LINE_SECONDS = 300.0


_FFMPEG_TIMEOUT = 600


_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$")


def _is_safe_name(name):
    return isinstance(name, str) and _SAFE_NAME_RE.fullmatch(name) is not None


def _reject_symlinks_in(path):
    current = os.path.abspath(path)
    parts = []
    while True:
        parts.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for part in reversed(parts):
        if os.path.islink(part):
            raise ValueError("symlink in path is not allowed")


def _prepare_out_dir(out_dir):
    if not isinstance(out_dir, str) or not out_dir:
        raise ValueError("invalid output directory")
    _reject_symlinks_in(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    _reject_symlinks_in(out_dir)
    return os.path.abspath(out_dir)


def _safe_output_path(out_dir, name):
    if not _is_safe_name(name):
        raise ValueError("unsafe output filename")
    out_dir = os.path.abspath(out_dir)
    target = os.path.join(out_dir, name)
    target_real = os.path.realpath(target)
    out_real = os.path.realpath(out_dir)
    if os.path.commonpath([out_real, target_real]) != out_real:
        raise ValueError("unsafe output path")
    if os.path.islink(target):
        raise ValueError("output symlink not allowed")
    return target


def _validate_line_seconds(line_seconds):
    if line_seconds is None:
        return None
    if isinstance(line_seconds, bool) or not isinstance(line_seconds, (int, float)):
        raise ValueError("line_seconds must be a finite number")
    value = float(line_seconds)
    if not math.isfinite(value) or value < _MIN_LINE_SECONDS or value > _MAX_LINE_SECONDS:
        raise ValueError("line_seconds is outside the allowed range")
    return value


def _validate_lines(lines):
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a non-empty list")
    result = []
    for i, line in enumerate(lines):
        if not isinstance(line, str):
            raise ValueError(f"line {i} is not text")
        if not line.strip():
            raise ValueError(f"line {i} is empty")
        if len(line) > _MAX_LINE_LENGTH:
            raise ValueError(f"line {i} is too long")
        for ch in line:
            if ord(ch) < 32 or ord(ch) == 127:
                raise ValueError(f"line {i} contains control characters")
        result.append(line)
    return result


def _finite_duration(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be finite and positive")
    return number


def _validate_gate(gate):
    if not isinstance(gate, dict):
        raise ValueError("quality gate is malformed")
    ok = gate.get("ok")
    if not isinstance(ok, bool):
        raise ValueError("quality gate ok must be boolean")
    return gate


def _scrub_text(text):
    s = str(text)
    home = os.path.expanduser("~")
    if home and home != "~":
        s = s.replace(home, "~")
    return s


def _viable_existing_audio(candidate, out_dir):
    if not isinstance(candidate, str) or not candidate:
        return None
    if not os.path.isabs(candidate):
        candidate = os.path.join(out_dir, candidate)
    if os.path.islink(candidate):
        return None
    if not os.path.isfile(candidate):
        return None
    candidate_real = os.path.realpath(candidate)
    out_real = os.path.realpath(out_dir)
    if os.path.commonpath([out_real, candidate_real]) != out_real:
        return None
    return candidate


def _write_json_atomic(path, data):
    out_dir = os.path.dirname(os.path.abspath(path))
    _reject_symlinks_in(out_dir)
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".manifest-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
        raise


def main(argv=None):
    # istemaal: reel_factory.py [out_dir] [--only snap-shayari]
    #           [--out-name snap-shayari-v2] [--force-image]
    args = list(sys.argv[1:] if argv is None else argv)
    only = out_name = None
    if "--force-image" in args:
        os.environ["REEL_FACTORY_FORCE_IMAGE"] = "1"
        args.remove("--force-image")

    for flag in ("--only", "--out-name"):
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args):
                raise ValueError(f"{flag} needs a value")
            value = args[i + 1]
            if flag == "--only":
                only = value
            else:
                out_name = value
            del args[i:i + 2]

    if len(args) > 1:
        raise ValueError("too many positional arguments")

    out = args[0] if args else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "output",
        "reel_queue_14dec_v2")
    return run(os.path.abspath(out), only=only, out_name=out_name)


if __name__ == "__main__":
    main()

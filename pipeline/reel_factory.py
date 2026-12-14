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
gen_images router se generate hoti hai (Cloudflare FLUX -> Zhipu CogView
-> Pollinations; stock photo Snap par BAN, painting style bhi BAN —
Rishabh 14 Dec: painting nahi, photos chahiye). Fallback chain per
line: apni cached line-photo -> router generate -> cached/borrowed
hero photo -> drawn-fallback. Cache naam mein 'photo' hai taaki purani
painting cache kabhi dobara na chale.
"""
import glob, hashlib, json, math, os, subprocess, sys, tempfile
import urllib.request, uuid, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import REAL_LIFE_STYLE as PHOTO_STYLE
from real_photo_rules import banned_style_in, ensure_real_photo_prompt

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
     "topic": "chhote business ke liye website, 72 ghante mein live"},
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
    import os
    for p in paths:
        if os.path.exists(p):
            return p
    return paths[0]


# Runner (ubuntu-latest) par Noto hamesha nahi hota — font na mile
# toh render exception par girta tha aur MP4 banta hi nahi tha
# (run #3 shak). DejaVu/Liberation fallback pakka.
SERIF = _pick_font("/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
                   r"C:\Windows\Fonts\georgiab.ttf",
                   r"C:\Windows\Fonts\timesbd.ttf")
SANS = _pick_font("/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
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
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\mangalb.ttf")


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
            out[name] = {"path": path, "ok": bool(ok),
                         "family": f.getname()[0]}
        except Exception as e:  # noqa: BLE001
            out[name] = {"path": path, "ok": False, "wajah": str(e)}
    return out


ACE_STYLE = ("Emotional Indian Punjabi-Hindi romantic sad acoustic ballad, "
             "soulful male vocal, soft acoustic guitar, warm piano, subtle "
             "tabla, mellow strings, intimate studio mix")

# Snap photo prompts — HAR LINE ki alag photo-realistic photo generate
# hoti hai (Rishabh, 14 Dec: stock band, painting band, photos chahiye,
# har scene/line haathon-haath generate).
# Hero scene sirf fallback hai jab router fail ho. Pollinations route
# 46s/image throttle karta hai isliye 4-line reel mein ~3 min lag sakta
# hai; Cloudflare/Zhipu key hon toh wahi pehle, tez aur bada size.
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
def hero_prompt(kind):
    return ensure_real_photo_prompt(HERO_SCENES[kind])


# Har line ka apna scene — ek hi photo ke crop nahi, alag photo
LINE_SCENES = {
    "shayari": [
        "ordinary young Indian man in a blue buttoned shirt and jeans and "
        "young Indian woman in a green salwar kameez with dupatta over "
        "her shoulders, sitting two metres apart on concrete river steps "
        "in bright daylight, looking away from each other, sad faces, "
        "plain railing and trees behind them",
        "ordinary young Indian man in a dark kurta sitting alone on a "
        "plastic chair on a plain rooftop in daytime, head in his "
        "hands, water tank and neighbouring houses behind him",
        "empty concrete steps beside a river in a small Indian town in "
        "bright daylight, a few red rose petals scattered on the steps, "
        "plain railing, green trees, no people",
        "close-up of an ordinary young Indian man in a buttoned shirt "
        "outdoors in morning daylight, hand on his chest, wet eyes, "
        "plain wall and trees behind him",
    ],
    "song": [
        "ordinary young Indian man in a plain t-shirt writing in a "
        "notebook at a small table near a window in daytime, simple "
        "room, cup of chai beside him",
        "ordinary young Indian man sealing a paper envelope at a desk "
        "in daytime, notebook and pen beside him, simple room",
        "open notebook pages on a rooftop parapet in daytime over a "
        "small Indian town, houses and water tanks behind, no people",
        "ordinary young Indian man and woman in everyday clothes "
        "holding hands while walking on a village road in bright "
        "daylight, trees and fields beside the road",
    ],
    "bakchodi": [
        "ordinary Indian college student in a t-shirt at a hostel desk "
        "in daytime, big stack of books, cup of chai, tired funny "
        "expression",
        "ordinary Indian student in a hoodie knocking on a hostel room "
        "door holding an empty notebook, corridor in daytime, funny "
        "pleading expression",
        "ordinary Indian student asleep with his head on open books at "
        "a hostel desk in daytime, empty chai cup beside him",
        "group of ordinary Indian college students laughing outside a "
        "college building in bright morning daylight, holding notebooks",
    ],
}


def line_prompt(kind, idx):
    scenes = LINE_SCENES.get(kind) or [HERO_SCENES[kind]]
    return ensure_real_photo_prompt(scenes[idx % len(scenes)])


ACE_SPACE = "https://ace-music-ace-step-v1-5.hf.space"


def current_lyrics(env=None):
    """ACE_LYRICS env (workflow input) ho toh wahi naye lyrics,
    warna Rishabh ke diye hue LYRICS. Line alag newline ya '|' se.
    env diya ho toh wahi padho — caller ka gate aur ye ek hi env
    dekhein, warna gate khula aur andar dry-run jaisa mismatch hota
    tha (14 Dec jaanch mein pakda)."""
    env = env if env is not None else os.environ
    raw = (env.get("ACE_LYRICS") or "").strip()
    if not raw:
        return list(LYRICS)
    lines = [l.strip() for l in raw.replace("|", "\n").splitlines()
             if l.strip()]
    return lines or list(LYRICS)


_PRONUNCIATION = {
    "abhi shok ke liye likhta hu": "अभी शौक के लिए लिखता हूँ",
    "kabhi jarurat ban jayegi": "कभी ज़रूरत बन जाएगी",
    "aaj lafzon mein bayaan karta hoon": "आज लफ़्ज़ों में बयान करता हूँ",
    "aaj lafzon mein bayaan karta hoon,": "आज लफ़्ज़ों में बयान करता हूँ",
    "kal yehi mohabbat ban jayegi": "कल यही मोहब्बत बन जाएगी",
}
_WORD_PRONUNCIATION = {"shok": "शौक", "jarurat": "ज़रूरत",
    "lafzon": "लफ़्ज़ों", "bayaan": "बयान", "mohabbat": "मोहब्बत"}

def ace_lyrics_pronunciation(lines):
    """ACE ko Devanagari do taaki shok ko shook na bole; screen par
    Rishabh ke asal Roman shabd hi rahenge."""
    out=[]
    for line in lines:
        key=str(line).strip().lower().rstrip(",")
        if key in _PRONUNCIATION:
            out.append(_PRONUNCIATION[key]); continue
        out.append(" ".join(_WORD_PRONUNCIATION.get(w.lower().strip(",."), w)
                            for w in str(line).split()))
    return out

def ace_payload(lyrics_lines, bpm=None, duration=None, style=None,
                env=None):
    env = env if env is not None else os.environ
    sung = ace_lyrics_pronunciation(lyrics_lines)
    base_style = style or env.get("ACE_STYLE") or ACE_STYLE
    return {"model": "acestep-v15-turbo", "thinking": True,
            "vocal_language": "hi",
            "bpm": int(bpm or env.get("ACE_BPM") or 84),
            "steps": 8,
            "duration": int(duration or env.get("ACE_DURATION") or 60),
            "batch_size": 1,
            "style": base_style + ", clear Hindi pronunciation, every word clearly sung",
            "lyrics": "[Verse]\n" + "\n".join(sung) + "\n[Chorus]\n"
                      + "\n".join(sung)}


def ace_gradio_data(payload):
    """Space ke generation_wrapper ke 54 inputs, usi kram mein
    (14 Dec 2026 ko /gradio_api/info + /config se jaancha gaya:
    49 API parameters + 5 chhupe gr.State — index 40 aur aakhir ke 4,
    None jaate hain; bina inke handler 'needed: 54, got: 49' deta hai
    aur call-API sirf 'error: null' dikhata hai). Baaki sab Space ke
    apne defaults hain; recipe wale hisse payload se aate hain."""
    return [
        payload.get("model", "acestep-v15-turbo"),  # selected_model
        "custom",                                    # generation_mode
        "",                                          # simple_query_input
        payload.get("vocal_language", "hi"),         # simple_vocal_language
        payload["style"],                            # Prompt (caption)
        payload["lyrics"],                           # Lyrics
        payload.get("bpm", 84),                      # BPM
        "",                                          # Key Signature
        "4",                                         # Time Signature
        payload.get("vocal_language", "hi"),         # Vocal Language
        payload.get("steps", 8),                     # DiT Inference Steps
        7.0,                                         # guidance_scale
        True,                                        # Random Seed
        "-1",                                        # Seed
        None,                                        # Reference Audio
        payload.get("duration", 60),                 # Audio Duration (s)
        payload.get("batch_size", 1),                # batch size
        None,                                        # Source Audio
        "",                                          # Audio Codes
        0.0,                                         # repainting_start
        -1,                                          # repainting_end
        "Fill the audio semantic mask based on the given conditions:",
        1.0,                                         # audio_cover_strength
        "text2music",                                # task_type
        False,                                       # use_adg
        0.0,                                         # cfg_interval_start
        1.0,                                         # cfg_interval_end
        3.0,                                         # shift
        "ode",                                       # Inference Method
        "",                                          # Custom Timesteps
        "mp3",                                       # Audio Format
        0.85,                                        # LM Temperature
        bool(payload.get("thinking", True)),         # Thinking
        2.0,                                         # LM CFG Scale
        0,                                           # LM Top-K
        0.9,                                         # LM Top-P
        "NO USER INPUT",                             # LM Negative Prompt
        True,                                        # use_cot_metas
        True,                                        # use_cot_caption
        True,                                        # use_cot_language
        None,                                        # gr.State (chhupa input)
        False,                                       # constrained_decoding_debug
        True,                                        # allow_lm_batch
        False,                                       # Get Scores
        False,                                       # Get LRC
        0.5,                                         # score_scale
        8,                                           # lm_batch_chunk_size
        None,                                        # track_name
        [],                                          # complete_track_classes
        False,                                       # parameter_167
        None, None, None, None,                      # 4 gr.State (chhupe)
    ]


def _ace_headers(token):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _ace_fn_index(token):
    """generation_wrapper ka fn_index /config se (Space update par badal
    sakta hai); na mile toh 14 Dec 2026 ko jaancha hua 77."""
    try:
        req = urllib.request.Request(ACE_SPACE + "/config",
                                     headers=_ace_headers(token))
        with urllib.request.urlopen(req, timeout=30) as r:
            cfg = json.loads(r.read())
        for i, dep in enumerate(cfg.get("dependencies", [])):
            if dep.get("api_name") == "generation_wrapper":
                return i
    except Exception:
        pass
    return 77


def _ace_call(payload, token, env=None):
    """Browser-UI wala queue raasta: queue/join (54 inputs, fn_index,
    session_hash), phir queue/data SSE. Call-API is Space par chhupe
    gr.State inputs ki wajah se sirf 'error: null' deta hai; queue
    raasta asal error message deta hai. Returns output list (55 items:
    0-7 audio, 9 details, 10 status, 11 seed)."""
    import urllib.error
    session = uuid.uuid4().hex
    req = urllib.request.Request(
        ACE_SPACE + "/gradio_api/queue/join",
        data=json.dumps({"data": ace_gradio_data(payload),
                         "fn_index": _ace_fn_index(token),
                         "session_hash": session}).encode(),
        headers=_ace_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            json.loads(r.read())["event_id"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"queue/join HTTP {e.code}: "
                           f"{e.read().decode('utf-8', 'replace')[:600]}")
    req = urllib.request.Request(
        ACE_SPACE + f"/gradio_api/queue/data?session_hash={session}",
        headers=_ace_headers(token))
    timeout = float((env if env is not None else os.environ)
                    .get("ACE_TIMEOUT") or 900)
    seen = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                msg = json.loads(line[5:])
                kind = msg.get("msg")
                if kind in ("estimation", "process_starts", "progress",
                            "log"):
                    seen.append(json.dumps(msg)[:240])
                elif kind == "process_completed":
                    out = msg.get("output") or {}
                    if out.get("error"):
                        raise RuntimeError(
                            f"Space error: {str(out['error'])[:1100]} | "
                            f"queue: {' ; '.join(seen[-4:])[:600]}")
                    return out.get("data") or []
                elif kind == "close_stream":
                    break
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"queue/data HTTP {e.code}: "
                           f"{e.read().decode('utf-8', 'replace')[:600]}")
    raise RuntimeError("queue stream bina process_completed band hua | "
                       f"queue: {' ; '.join(seen[-4:])[:800]}")


def is_audio_bytes(data):
    """Asal audio hai ya error page? MP3 (ID3/frame-sync), WAV, OGG,
    FLAC magic + kam-se-kam 10KB (60s gaana isse kahin bada hota hai).
    Bina iske Space ka error HTML .mp3 bankar 'done' ho sakta tha."""
    if not data or len(data) < 10000:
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
    env = env if env is not None else os.environ
    os.makedirs(out_dir, exist_ok=True)
    job = {"route": "hf-space ACE-Music/Ace-Step-v1.5 /generation_wrapper",
           "payload": payload, "status": "dry-run"}
    token = env.get("HF_TOKEN")
    anonymous = env.get("ACE_ANONYMOUS") == "true"
    if env.get("ACE_ENABLED") == "true" and (token or anonymous):
        job["auth"] = "hf-token" if token else "anonymous"
        try:
            returns = _ace_call(payload, token, env=env)
            job["generation_status"] = returns[10] if len(returns) > 10 else None
            job["seed"] = returns[11] if len(returns) > 11 else None
            job["generation_details"] = (returns[9][:2000]
                                         if len(returns) > 9
                                         and isinstance(returns[9], str)
                                         else None)
            audio = next((a for a in returns[:8]
                          if isinstance(a, dict) and (a.get("url")
                                                      or a.get("path"))),
                         None)
            if not audio:
                raise RuntimeError("Space ne complete kiya par audio khaali: "
                                   f"status={job['generation_status']!r}")
            url = audio.get("url") or (ACE_SPACE + "/gradio_api/file="
                                       + audio["path"])
            if url.startswith("/"):
                url = ACE_SPACE + url
            ext = os.path.splitext(
                (audio.get("orig_name") or audio.get("path") or "x.mp3")
                .split("?")[0])[1] or ".mp3"
            dest = os.path.join(out_dir, "ace-song" + ext)
            req = urllib.request.Request(url, headers=_ace_headers(token))
            with urllib.request.urlopen(req, timeout=180) as r:
                data = r.read()
            if not is_audio_bytes(data):
                raise RuntimeError(
                    f"download asal audio nahi hai ({len(data)} bytes, "
                    f"shuruaat {data[:40]!r}) — gaana nahi bana")
            with open(dest, "wb") as f:
                f.write(data)
            job.update(status="audio-ready", audio_file=dest,
                       audio_bytes=os.path.getsize(dest))
        except Exception as e:
            job.update(status="error", error=f"{type(e).__name__}: {e}"[:1600])
    path = os.path.join(out_dir, "ace-song-job.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    return job


def script_lines(job, history=None, hook=None):
    """history/hook milein toh dynamic engine dedupe + rotation ke
    saath script banata hai (generation queue se aata hai); na milein
    toh purana raasta. Hook line script ki pehli line pakki."""
    if job.get("channel") == "snap":
        # SnapBakchod plan: visual mode/comedy engine alag,
        # last-60 script/visual/audio no-repeat.
        import snap_engine
        plan = snap_engine.pick_plan(
            job.get("snap_history"), seed=job.get("id", ""),
            kind=job.get("kind"), topic=job.get("topic", ""))
        job["snap_plan"] = plan
        if not job.get("topic"):
            job["topic"] = (f"SnapBakchod {plan['comedy_engine']} "
                            f"comedy, visual {plan['visual_mode']}, "
                            f"hook {plan['hook']}")
    if job["lines"]:
        return job["lines"], "rishabh-ke-shabd"
    if job["kind"] == "editing":
        # FrameWala variety: har reel unique style/effect/thumbnail/
        # song/reference, history se repeat band (dedupe).
        import framewala_variety
        hist = list(job.get("variety_history") or []) + list(history or [])
        pick = framewala_variety.pick_next(hist, seed=job.get("id", ""))
        job["variety"] = pick
        job["topic"] = (f"FrameWala {pick['label']} editing, "
                        f"effect {pick['effect']}, reference "
                        f"{pick['reference']}, song {pick['song_mood']}")
    try:
        from dynamic_prompt_engine import generate
        g = generate(job["channel"], job["topic"], history=history,
                     hook=hook)
        if g.get("repeat_90d"):
            raise RuntimeError("prompt 90-din repeat hai")
        text = g.get("script") or ""
        lines = [l.strip(" -*#") for l in text.splitlines() if l.strip()][:6]
        if len(lines) >= 3:
            return lines, g.get("source", "dynamic-engine")
    except Exception:
        pass
    if job["kind"] == "editing":
        import framewala_variety
        pick = framewala_variety.pick_next(
            job.get("variety_history"), seed=job.get("id", ""))
        job["variety"] = pick
        return list(pick["lines"]), f"framewala-variety:{pick['style']}"
    fall = {
        "song": list(LYRICS),
        "shayari": list(SHAYARI),
        "bakchodi": ["Exam kal hai, syllabus aaj khula hai",
                     "Notes dost ke, neend meri gayab hai",
                     "Padhai kam, confidence full hai",
                     "Result jo bhi ho, bakchodi pakki hai"],
        "editing": ["Ye thi raw photo", "Ye hai edited wali",
                    "Farak sirf ek click ka hai",
                    "Apni photo bhejo, reel banao"],
        "ramtech": ["Dukaan hai, website nahi?",
                    "Customer Google par dhoondhta hai",
                    "72 ghante mein site live",
                    "RamTech Labs — pehla kadam aaj"],
    }
    return fall[job["kind"]], "local-fallback"


# ---------------------------------------------------------------- timing
def line_duration(line):
    """Pace: shabd zyada toh samay zyada — sar-sar nahi, hold bhi mile."""
    return round(max(2.8, 0.45 * len(line.split()) + 0.9), 2)


def word_timings(line, duration, voice_start=None, voice_dur=None):
    """Shabd-dar-shabd reveal timing. Awaaz ho toh shabd asal bole gaye
    samay mein lambai ke hisaab se bante hain (awaaz ke saath sync);
    bina awaaz pehle 72% samay mein ek-ek karke, phir line hold."""
    words = line.split()
    if not words:
        return []
    if voice_start is not None and voice_dur:
        weights = [max(2, len(w)) for w in words]
        total_w = sum(weights)
        out, acc = [], 0
        for w, wt in zip(words, weights):
            start = voice_start + voice_dur * acc / total_w
            acc += wt
            end = voice_start + voice_dur * acc / total_w
            out.append({"word": w, "start": round(start, 3),
                        "end": round(end, 3)})
        return out
    step = (duration * 0.72) / len(words)
    out = []
    for i, w in enumerate(words):
        start = round(0.25 + i * step, 3)
        end = round(0.25 + (i + 1) * step, 3) if i + 1 < len(words) else duration
        out.append({"word": w, "start": start, "end": end})
    return out


# ---------------------------------------------------------------- layout
def _font(kind, size):
    from PIL import ImageFont
    return ImageFont.truetype(SERIF if kind in ("song", "shayari") else SANS, size)


def layout_line(line, kind):
    """Wrapped word positions safe zone ke andar. Returns (rows, fontsize)
    rows = [[{word,x,y,w,h}...], ...] centre x=490 (right rail se bacha ke)."""
    from PIL import Image, ImageDraw
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    max_w = SAFE["x1"] - SAFE["x0"] - 40          # 820
    for size in range(82, 50, -4):
        font = _font(kind, size)
        space = probe.textlength(" ", font=font)
        rows, cur, cur_w = [], [], 0.0
        for w in line.split():
            ww = probe.textlength(w, font=font)
            add = ww if not cur else cur_w + space + ww
            if cur and add > max_w:
                rows.append((cur, cur_w)); cur, cur_w = [(w, ww)], ww
            else:
                cur.append((w, ww)); cur_w = add
        rows.append((cur, cur_w))
        if len(rows) <= 2:
            break
    line_h = int(size * 1.32)
    y = 1460 - line_h * len(rows)                  # caption zone, bottom se upar
    out = []
    for row, row_w in rows:
        x = 490 - row_w / 2
        placed = []
        for w, ww in row:
            placed.append({"word": w, "x": round(x), "y": y,
                           "w": round(ww), "h": line_h})
            x += ww + space
        out.append(placed); y += line_h
    return out, size


def layout_boxes(line, kind):
    rows, _ = layout_line(line, kind)
    return [b for row in rows for b in row]


def boxes_in_safe_zone(boxes):
    return all(SAFE["x0"] <= b["x"] and b["x"] + b["w"] <= SAFE["x1"]
               and SAFE["y0"] <= b["y"] and b["y"] + b["h"] <= SAFE["y1"]
               for b in boxes)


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


def _hero_variants(hero_path, n, start=0):
    """Ek hero photo se per-line alag crop/pan/grade variants."""
    from PIL import Image, ImageEnhance, ImageFilter
    src = Image.open(hero_path).convert("RGB")
    # neeche ka route-logo/watermark crop — frame mein nahi aana chahiye
    src = src.crop((0, 0, src.width, int(src.height * 0.94)))
    crops = [(0.00, 0.00, 1.00), (0.07, 0.03, 0.86),
             (0.00, 0.08, 0.88), (0.10, 0.00, 0.84)]
    grades = [(1.00, 1.05), (1.06, 1.12), (0.94, 1.00), (1.03, 1.15)]
    # per-line halka rang-taap badlaav: garam -> thanda -> gehra -> garam
    temps = [(1.03, 1.00, 0.95), (1.00, 0.99, 1.03),
             (0.96, 0.98, 1.06), (1.05, 1.00, 0.93)]
    out = []
    for j in range(n):
        i = start + j
        fx, fy, fz = crops[i % len(crops)]
        cw, ch = src.width * fz, src.height * fz
        box = (int(src.width * fx), int(src.height * fy),
               int(src.width * fx + cw), int(src.height * fy + ch))
        img = src.crop(box).resize((W, H), Image.LANCZOS)
        bright, color = grades[i % len(grades)]
        # andheri photo ho toh grade tez — dikhe bhi, detail bhi aaye
        import numpy as np
        mean = float(np.asarray(img.convert("L")).mean())
        if mean < 85:
            bright *= 1.38; color *= 1.22
            img = ImageEnhance.Contrast(img).enhance(1.18)
        img = ImageEnhance.Brightness(img).enhance(bright)
        img = ImageEnhance.Color(img).enhance(color)
        img = ImageEnhance.Contrast(img).enhance(1.04)
        # chhoti hero (576px) upscale hoti hai — halki sharpness, zyada nahi
        img = ImageEnhance.Sharpness(img).enhance(1.35)
        r, g, b = img.split()
        tr, tg, tb = temps[i % len(temps)]
        img = Image.merge("RGB", (r.point(lambda v: min(255, int(v * tr))),
                                  g.point(lambda v: min(255, int(v * tg))),
                                  b.point(lambda v: min(255, int(v * tb)))))
        out.append(_scrim(img))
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


def ramtech_scene(idx, total):
    """Motion-graphics shop + phone website scene (painting BAN hai).
    Har line par alag element highlight hota hai."""
    from PIL import Image, ImageDraw
    img = _gradient((6, 18, 44), (10, 44, 84))
    d = ImageDraw.Draw(img, "RGBA")
    for gx in range(60, W, 90):                    # grid dots
        for gy in range(60, H, 90):
            d.ellipse([gx, gy, gx + 5, gy + 5], fill=(120, 180, 255, 46))
    d.ellipse([-260, 240, 340, 840], fill=(0, 190, 220, 42))     # glows
    d.ellipse([780, 820, 1260, 1300], fill=(255, 150, 40, 22))
    # dukaan awning (left)
    for i in range(6):
        c = (235, 84, 60) if i % 2 == 0 else (250, 240, 225)
        d.polygon([(70 + i * 52, 470), (122 + i * 52, 470),
                   (112 + i * 52, 545), (80 + i * 52, 545)], fill=c)
    _rr(d, [82, 545, 370, 800], 14, fill=(16, 34, 66), outline=(90, 150, 220), width=3)
    jar_cols = [(255, 170, 60), (90, 200, 160), (240, 110, 130),
                (110, 150, 255), (255, 220, 90), (170, 120, 255)]
    for row, sy in enumerate(range(610, 800, 62)):  # shelf + samaan
        d.line([(98, sy), (354, sy)], fill=(120, 165, 220), width=6)
        for j in range(5):
            jx = 108 + j * 50
            _rr(d, [jx, sy - 42, jx + 36, sy - 4], 7,
                fill=jar_cols[(row * 5 + j) % len(jar_cols)])
            d.rectangle([jx + 8, sy - 50, jx + 28, sy - 42], fill=(240, 240, 240))
    for bx in range(110, 360, 62):                  # latke bulb
        d.line([(bx, 545), (bx, 572)], fill=(200, 210, 230), width=3)
        d.ellipse([bx - 11, 572, bx + 11, 596], fill=(255, 214, 110))
    _rr(d, [112, 392, 340, 452], 16, fill=(255, 176, 32))
    _text(d, (226, 422), "DUKAAN", 40, (30, 20, 0), SANS, "mm")
    # phone mockup (right-centre)
    px, py, pw, ph = 470, 380, 470, 820
    _rr(d, [px, py, px + pw, py + ph], 54, fill=(12, 14, 22),
        outline=(170, 200, 235), width=5)
    _rr(d, [px + 22, py + 22, px + pw - 22, py + ph - 22], 40, fill=(246, 249, 252))
    d.ellipse([px + pw // 2 - 11, py + 40, px + pw // 2 + 11, py + 62],
              fill=(30, 36, 50))
    _rr(d, [px + 22, py + 84, px + pw - 22, py + 196], 0, fill=(0, 150, 160))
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
    tiles = [(255, 170, 60), (90, 200, 160), (240, 110, 130), (110, 150, 255)]
    for i, c in enumerate(tiles):
        cx = px + 48 + (i % 2) * 196; cy = py + 318 + (i // 2) * 196
        _rr(d, [cx, cy, cx + 178, cy + 178], 20, fill=(255, 255, 255),
            outline=(215, 224, 238), width=3)
        _rr(d, [cx + 16, cy + 14, cx + 162, cy + 96], 14, fill=c)
        d.ellipse([cx + 58, cy + 26, cx + 120, cy + 88], fill=(255, 255, 255, 190))
        _rr(d, [cx + 16, cy + 108, cx + 120, cy + 126], 8, fill=(190, 200, 215))
        _text(d, (cx + 16, cy + 140), f"Rs {199 + i * 150}", 29, (20, 120, 90), SANS)
    _rr(d, [px + 48, py + ph - 118, px + pw - 48, py + ph - 44], 36,
        fill=(255, 122, 26))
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
    cards = [("Google par", "milega", (0, 190, 220)),
             ("72 ghante", "mein live", (255, 176, 32)),
             ("Order seedha", "phone par", (80, 220, 140))]
    for i, (a, b, c) in enumerate(cards):
        cy = 830 + i * 138
        hot = (idx == i + 1) or idx == total - 1
        _rr(d, [70, cy, 445, cy + 122], 24, fill=(13, 32, 64, 235),
            outline=c if hot else (70, 110, 165), width=6 if hot else 3)
        d.ellipse([96, cy + 28, 162, cy + 94], fill=c)
        if hot:  # check mark, glyph par bharosa nahi
            d.line([(112, cy + 62), (126, cy + 78), (150, cy + 44)],
                   fill=(10, 24, 44), width=9)
        else:
            d.ellipse([122, cy + 54, 136, cy + 68], fill=(10, 24, 44))
        _text(d, (188, cy + 28), a, 36, (255, 255, 255), SANS)
        _text(d, (188, cy + 74), b, 32, (180, 205, 240))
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
    own = f"{job['id']}-photo-hero.jpg"
    cands = []
    env = os.environ.get("REEL_FACTORY_HERO_FALLBACK")
    if env:
        cands.append(env)
    cands += sorted(glob.glob(os.path.join(out_dir, "assets", "*-photo-hero.jpg")))
    parent = os.path.dirname(os.path.abspath(out_dir))
    if os.path.basename(parent) == "output" or \
            os.environ.get("REEL_FACTORY_HERO_SEARCH") == "1":
        cands += glob.glob(os.path.join(parent, "*", "assets", "*-photo-hero.jpg"))
    ok = [c for c in cands if os.path.basename(c) != own
          and os.path.exists(c) and os.path.getsize(c) > 20000]
    if not ok:
        return None
    ok.sort(key=lambda c: (os.path.basename(c) != "snap-song-photo-hero.jpg",
                           -os.path.getmtime(c)))
    return ok[0]


def _real_input_images(env_name, *default_dirs):
    """Asal input photo/screenshot folder se (env ya output/inputs/...).
    RamTech = asal software screenshot, Editing = before/after jodi
    (before-1.jpg/after-1.jpg ...). Na mile toh khaali list."""
    dirs = [os.environ.get(env_name)] + list(default_dirs)
    for d in dirs:
        if d and os.path.isdir(d):
            imgs = sorted(glob.glob(os.path.join(d, "*.jpg")) +
                          glob.glob(os.path.join(d, "*.png")))
            if imgs:
                return imgs
    return []

def _cover_image(path):
    from PIL import Image
    img = Image.open(path).convert("RGB")
    scale = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1),
                     Image.LANCZOS)
    x = (img.width - W) // 2; y = (img.height - H) // 2
    return _scrim(img.crop((x, y, x + W, y + H)))

def _before_after_image(before_path, after_path, idx):
    from PIL import Image, ImageDraw
    before, after = _cover_image(before_path), _cover_image(after_path)
    frac = [0.25, 0.55, 0.8, 0.55][idx % 4]
    split = int(W * frac)
    img = after.copy()
    img.paste(before.crop((0, 0, split, H)), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    d.line([(split, 0), (split, H)], fill=(255, 255, 255), width=7)
    _rr(d, [40, 300, 300, 375], 18, fill=(20, 20, 26, 205))
    _text(d, (170, 338), "BEFORE", 38, (220, 220, 220), SANS, "mm")
    _rr(d, [W - 300, 300, W - 40, 375], 18, fill=(255, 122, 26, 235))
    _text(d, (W - 170, 338), "AFTER", 38, (255, 255, 255), SANS, "mm")
    return img

def backgrounds(job, n_lines, out_dir, lines=None):
    """Returns (variant images, source label). Snap = HAR LINE ki alag
    photo-realistic photo gen_images router se (Cloudflare -> Zhipu ->
    Pollinations; stock aur painting style dono BAN). Per line: cached
    line-photo -> router generate -> cached/borrowed hero photo ->
    drawn-fallback. Label mein har line ka
    source gin kar likha jata hai, jhootha daava nahi.
    REEL_FACTORY_FORCE_IMAGE=1 cache chhodkar dobara generate karta hai.
    RamTech/Editing = drawn scene (painting/stock dono BAN, format rule)."""
    kind = job["kind"]
    if kind == "ramtech":
        shots = _real_input_images(
            "RAMTECH_SCREENSHOTS_DIR",
            os.path.join(out_dir, "inputs", "ramtech"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "ramtech"))
        if shots:
            return [_cover_image(shots[i % len(shots)])
                    for i in range(n_lines)], \
                f"asal software screenshot x{len(shots)} (painting BAN)"
        return [ramtech_scene(i, n_lines) for i in range(n_lines)], \
            "drawn-motion-graphics MOCKUP (painting BAN; asal screenshot " \
            "inputs/ramtech mein daalo toh wahi chalega)"
    if kind == "editing":
        imgs = _real_input_images(
            "EDITING_BEFORE_AFTER_DIR",
            os.path.join(out_dir, "inputs", "editing"),
            os.path.join(os.path.dirname(os.path.abspath(out_dir)),
                         "inputs", "editing"))
        befores = [i for i in imgs if "before" in os.path.basename(i).lower()]
        afters = [i for i in imgs if "after" in os.path.basename(i).lower()]
        if befores and afters:
            return [_before_after_image(befores[i % len(befores)],
                                         afters[i % len(afters)], i)
                    for i in range(n_lines)], \
                f"asal before/after jodi x{min(len(befores), len(afters))}"
        return [editing_scene(i, n_lines, (job.get("variety") or {}).get("style")) for i in range(n_lines)], \
            "drawn-before-after MOCKUP (asal jodi inputs/editing mein " \
            "before-1.jpg/after-1.jpg daalo toh wahi chalegi)"
    assets = os.path.join(out_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    force = os.environ.get("REEL_FACTORY_FORCE_IMAGE") == "1"
    no_net = os.environ.get("REEL_FACTORY_NO_NET") == "1"
    hero = os.path.join(assets, f"{job['id']}-photo-hero.jpg")
    borrowed = None  # lazy, sirf zaroorat par
    imgs, counts, errs = [], {}, []
    for i in range(n_lines):
        line_path = os.path.join(assets, f"{job['id']}-photo-line{i + 1}.jpg")
        have = os.path.exists(line_path) and os.path.getsize(line_path) > 20000
        src = None
        if have and not force:
            route_file = line_path + ".route"
            route = (open(route_file).read().strip()
                     if os.path.exists(route_file) else "route-unknown")
            src = f"cached-line-photo via {route}"
        elif not no_net:
            try:
                import gen_images
                route = gen_images.generate(
                    line_prompt(kind, i), line_path,
                    seed=200 + i * 17 + len(job["id"]))
                src = f"generated-line-photo via {route}"
            except Exception as e:
                errs.append(f"line{i + 1}: {e}")
        if src is None and have:
            src = "cached-line-photo via route-unknown (router fail)"
        if src is not None:
            try:
                imgs.append(_hero_variants(line_path, 1, start=i)[0])
            except Exception as e:
                errs.append(f"line{i + 1} photo khuli nahi: {e}")
                imgs.append(_fallback_scene(kind, i, n_lines))
                src = "drawn-fallback (photo fail)"
        else:
            # aakhiri sahara: hero photo cache -> borrowed photo -> drawn
            if os.path.exists(hero) and os.path.getsize(hero) > 20000:
                imgs.append(_hero_variants(hero, 1, start=i)[0])
                src = "hero-photo (cached fallback)"
            else:
                if borrowed is None:
                    borrowed = _borrowed_hero(job, out_dir) or ""
                if borrowed:
                    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
                    src = f"hero-photo (borrowed {os.path.basename(borrowed)} fallback)"
                else:
                    imgs.append(_fallback_scene(kind, i, n_lines))
                    src = "drawn-fallback"
        counts[src] = counts.get(src, 0) + 1
    label = "per-line photo: " + ", ".join(
        f"{k} x{v}" for k, v in sorted(counts.items()))
    if errs:
        label += " | router errors: " + " ; ".join(errs)[:300]
    return imgs, label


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
    return 440.0 * 2 ** ((midi - 69) / 12)


def make_music_bed(kind, durations, out_wav, gain=1.0):
    """Chord-progression pad + bass + halki arpeggio pluck, code se.
    Ye music-bed hai, gaya gaana NAHI (woh ACE-Step se aayega).
    gain<1 awaaz ke neeche duck karne ke liye (peak 0.72*gain)."""
    import numpy as np
    sr = 44100
    chords = CHORDS[kind]
    total = sum(durations)
    n = int(total * sr)
    mix = np.zeros((n, 2), dtype=np.float64)
    pos = 0
    for ci, dur in enumerate(durations):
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
        beat = 0.62 if kind == "bakchodi" else 0.78
        k = 0
        while k * beat < dur - 0.1:              # arpeggio pluck
            note = chord[k % len(chord)] + 12
            start = int(k * beat * sr)
            ln = min(m - start, int(0.55 * sr))
            tt = np.arange(ln) / sr
            pluck = (np.sin(2 * np.pi * _hz(note) * tt)
                     + 0.35 * np.sin(2 * np.pi * _hz(note) * 2 * tt)) \
                * np.exp(-tt * 5.5) * 0.20
            seg[start:start + ln, k % 2] += pluck
            seg[start:start + ln, 1 - k % 2] += pluck * 0.55
            k += 1
        seg *= env[:, None]
        end = min(n, pos + m)
        mix[pos:end] += seg[:end - pos]
        pos += m
    fade = int(0.4 * sr)
    mix[:fade] *= np.linspace(0, 1, fade)[:, None]
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = np.abs(mix).max() or 1.0
    pcm = (mix / peak * 0.72 * gain * 32767).astype("<i2")
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    import math as _m
    return {"chords": len({c for c in chords}), "kind": "chord-pad-music-bed",
            "bed_gain": gain,
            "bed_peak_dbfs": round(20 * _m.log10(0.72 * gain), 1),
            "note": "music-bed hai, gaya gaana nahi"}


# ------------------------------------------------------------- voiceover
# Shayari/bakchodi mein asal awaaz; gaana ACE-Step ka hai, RamTech/
# Editing abhi bed par hain. REEL_FACTORY_NO_VOICE=1 se band.
VOICE_PROFILES = {
    "shayari": {"voice": "hi-IN-SwaraNeural", "rate": "-8%",
                "pitch": "+2Hz"},
    "bakchodi": {"voice": "hi-IN-MadhurNeural", "rate": "-4%",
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
    return SHAYARI_SPOKEN.get(line, line)


def _tts_python():
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.environ.get("REEL_FACTORY_TTS_PYTHON"),
             os.path.join(here, "..", "tools", "ttsvenv", "bin", "python"),
             "/tmp/ttsvenv/bin/python", sys.executable]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return sys.executable


def _read_wav_mono(path):
    import numpy as np
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le",
         "-ar", "44100", "-ac", "1", "-"])
    return np.frombuffer(raw, dtype=np.float32).copy()


import re as _re
_VOICE_RE = _re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")
_RATE_RE = _re.compile(r"^[+-]\d+%$")
_PITCH_RE = _re.compile(r"^[+-]\d+Hz$")


def validate_voice_profile(prof):
    """Voice naam/rate/pitch jaanch — galat profile par TTS chup-chaap
    fail hone ke bajaye saaf wajah (ChatGPT P0)."""
    problems = []
    if not _VOICE_RE.match(str(prof.get("voice") or "")):
        problems.append(f"voice naam galat: {prof.get('voice')!r} "
                        "(hi-IN-SwaraNeural jaisa chahiye)")
    if not _RATE_RE.match(str(prof.get("rate") or "")):
        problems.append(f"rate galat: {prof.get('rate')!r} (-8% jaisa)")
    if not _PITCH_RE.match(str(prof.get("pitch") or "")):
        problems.append(f"pitch galat: {prof.get('pitch')!r} (+2Hz jaisa)")
    return problems


def validate_voice_part(part, line):
    """Bani awaaz asal hai: lambai, peak, khamoshi nahi."""
    problems = []
    dur = float(part.get("duration") or 0)
    if not (0.4 <= dur <= 20):
        problems.append(f"awaaz lambai {dur}s ajeeb hai ({line!r})")
    if float(part.get("peak") or 0) < 0.05:
        problems.append(f"awaaz lagbhag khamosh hai ({line!r})")
    return problems


def synth_voice(lines, kind, assets_dir):
    """Har line poori EK saans mein Edge TTS se. Returns list of
    {samples(float32 mono), duration, peak, spoken}. Cache assets/voice
    mein — wahi line dobara quota nahi khaati. Fail ho toh exception,
    caller imaandaari se gate block karega."""
    import time
    import numpy as np
    prof = VOICE_PROFILES[kind]
    _vp = validate_voice_profile(prof)
    if _vp:
        raise RuntimeError("voice profile galat: " + "; ".join(_vp))
    here = os.path.dirname(os.path.abspath(__file__))
    tunnel = os.path.join(here, "edge_tts_tunnel.py")
    vdir = os.path.join(assets_dir, "voice")
    os.makedirs(vdir, exist_ok=True)
    parts = []
    for line in lines:
        spoken = spoken_text(line)
        key = hashlib.sha1(
            f"{prof['voice']}|{prof['rate']}|{prof['pitch']}|{spoken}"
            .encode()).hexdigest()[:16]
        mp3 = os.path.join(vdir, f"{kind}-{key}.mp3")
        if not (os.path.exists(mp3) and os.path.getsize(mp3) > 2000):
            last = None
            for attempt in range(3):
                try:
                    _r = subprocess.run(
                        [_tts_python(), tunnel, spoken, prof["voice"], mp3,
                         prof["rate"], prof["pitch"]],
                        capture_output=True, text=True, timeout=90)
                    if _r.returncode != 0:
                        raise RuntimeError(
                            "edge-tts tunnel fail: "
                            + ((_r.stderr or _r.stdout or "").strip()[-300:]
                               or f"exit {_r.returncode}"))
                    if os.path.getsize(mp3) > 2000:
                        break
                    raise RuntimeError("TTS khaali file")
                except Exception as e:
                    last = e
                    time.sleep(2 + attempt * 2)
            else:
                raise RuntimeError(f"TTS fail ({spoken!r}): {last}")
        wav = os.path.join(vdir, f"{kind}-{key}.wav")
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", mp3,
                               "-af", VOICE_CHAIN, "-ar", "44100",
                               "-ac", "1", wav])
        x = _read_wav_mono(wav)
        idx = np.where(np.abs(x) > 0.012)[0]      # kinare ki khamoshi kaato
        if len(idx):
            x = x[max(0, idx[0] - 900):idx[-1] + 1600]
        f = int(0.02 * 44100)                     # click na aaye
        if len(x) > 2 * f:
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        # har misra ek jitna zor: RMS -19dBFS, peak 0.90 se upar nahi
        rms = float(np.sqrt(np.mean(x ** 2))) or 1.0
        gain = min(10 ** (-19 / 20) / rms, 0.90 / (np.abs(x).max() or 1))
        x = (x * gain).astype(np.float32)
        part = {"samples": x, "duration": round(len(x) / 44100, 3),
                "peak": round(float(np.abs(x).max()), 3),
                "spoken": spoken}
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
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", bed_wav, "-f", "f32le",
         "-ar", str(sr), "-ac", "2", "-"])
    bed = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()
    n = int(total * sr)
    mix = np.zeros((n, 2), dtype=np.float32)
    m = min(n, len(bed))
    mix[:m] += bed[:m]
    for part, off in zip(parts, offsets):
        a = int(off * sr)
        x = part["samples"]
        b = min(n, a + len(x))
        if b > a:
            mix[a:b, 0] += x[:b - a]
            mix[a:b, 1] += x[:b - a]
    peak = float(np.abs(mix).max()) or 1.0
    if peak > 0.94:
        mix *= 0.94 / peak
        peak = 0.94
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return round(peak, 3)


# ------------------------------------------------------------ quality gate
def image_detail(img):
    """Blank gradient pakadne ka metric: padosi pixel ka ausat farak.
    Naapa hua: v1 blank gradient 0.94, asal photo variant 1.96-2.35
    (scrim ke baad), drawn scene 3.5+. Threshold beech mein 1.6."""
    import numpy as np
    a = np.asarray(img.convert("L").resize((270, 480)), dtype=float)
    return float((np.abs(np.diff(a, axis=1)).mean()
                  + np.abs(np.diff(a, axis=0)).mean()) / 2)


DETAIL_MIN = 1.6


def quality_gate(bg_images, lines, kind, audio_meta=None,
                 bg_source=None):
    """'preview-ready' tabhi jab background asal visual ho (blank nahi),
    har line ka word-timing ho, text safe zone mein fit ho — aur
    shayari mein asal awaaz ho (sirf music-bed = adhuri reel)."""
    reasons, details = [], []
    # Real-life niyam: Snap background painting/anime/cartoon/drawn/
    # stock source se aaya ho toh preview-ready kabhi nahi, detail
    # kitna bhi zyada ho. (RamTech/Editing ke labelled mockup alag hain:
    # woh photo hone ka daava hi nahi karte.)
    if kind in ("song", "shayari", "bakchodi") and bg_source:
        bad = banned_style_in(bg_source)
        # 14 Dec asal test: Pollinations/OVH soft painting-jaisi
        # tasveer dete hain, cache ka route na pata ho toh woh bhi
        # wahi purani painting ho sakti hai. Sirf Cloudflare/Zhipu
        # se aayi photo hi preview-ready hogi — baaki gate par ruke.
        low = bg_source.lower()
        draft = any(k in low for k in (
            "pollinations", "ovh", "route-unknown", "hero-photo",
            "borrowed", "drawn"))
        if bad or draft:
            reasons.append(
                f"background asal normal photo nahi ({bg_source}) — "
                "ye draft route ki painting-jaisi tasveer hai; "
                "Cloudflare/Zhipu se asal photo generate hone par hi "
                "preview-ready milega")
    for i, img in enumerate(bg_images):
        d = image_detail(img); details.append(round(d, 2))
        if d < DETAIL_MIN:
            reasons.append(f"line {i}: background blank/gradient "
                           f"(detail {d:.2f} < {DETAIL_MIN})")
    words = 0
    for line in lines:
        timings = word_timings(line, line_duration(line))
        words += len(timings)
        if len(timings) != len(line.split()):
            reasons.append(f"word-timing adhura: {line!r}")
        if any(t["start"] >= t["end"] for t in timings):
            reasons.append(f"word-timing ulta: {line!r}")
        if not boxes_in_safe_zone(layout_boxes(line, kind)):
            reasons.append(f"text safe zone se bahar: {line!r}")
    if kind == "shayari":
        if not audio_meta or not audio_meta.get("voice"):
            reasons.append("shayari mein awaaz nahi (sirf music-bed) — "
                           "adhuri reel, preview-ready nahi")
        else:
            if audio_meta.get("mix_peak", 0) > 0.97:
                reasons.append(f"audio clipping: peak "
                               f"{audio_meta['mix_peak']}")
            if audio_meta.get("bed_peak_dbfs", -99) > -24:
                reasons.append(f"music-bed awaaz par bhaari: "
                               f"{audio_meta['bed_peak_dbfs']}dBFS")
    return {"ok": not reasons, "reasons": reasons,
            "bg_detail": details, "words_timed": words}


# ----------------------------------------------------------------- render
def _overlay_pill(img, job, idx, total):
    """Pehle jaisa logo pill (channel + kind), sirf progress
    bindu/dots nahi — Rishabh 14 Dec sudhaar."""
    from PIL import ImageDraw, ImageFont
    d = ImageDraw.Draw(img, "RGBA")
    label = f"{CHANNEL_NAMES[job['channel']]}  ·  {KIND_LABELS.get(job['kind'], job['kind'])}"
    font = ImageFont.truetype(SANS, 40)
    tw = d.textlength(label, font=font)
    _rr(d, [48, 110, 48 + tw + 96, 182], 36, fill=(8, 10, 24, 165),
        outline=(255, 196, 96, 200), width=2)
    d.ellipse([72, 132, 100, 160], fill=(255, 140, 40, 255))
    d.text((116, 146), label, font=font, fill=(255, 244, 224), anchor="lm")
    return img


def _drawtext_chain(job, line, duration, tmp, timings=None):
    """Har shabd apne samay par aata hai (cumulative), current shabd
    sunehra, pehle wale cream — asal word-by-word, daava nahi.
    timings mile toh awaaz-sync wale, warna pace wale."""
    rows, size = layout_line(line, job["kind"])
    if timings is None:
        timings = word_timings(line, duration)
    flat = [b for row in rows for b in row]
    font = SERIF if job["kind"] in ("song", "shayari") else SANS
    parts = []
    for i, (box, tm) in enumerate(zip(flat, timings)):
        tf = os.path.join(tmp, f"w{i}.txt")
        with open(tf, "w", encoding="utf-8") as f:
            f.write(box["word"])
        base = (f"drawtext=fontfile={font}:textfile={tf}:fontsize={size}"
                f":x={box['x']}:y={box['y']}:shadowcolor=black@0.85"
                f":shadowx=3:shadowy=4:borderw=2:bordercolor=black@0.45")
        fade = f"min(1\\,(t-{tm['start']})/0.22)"
        parts.append(f"{base}:fontcolor=0xFFC860"
                     f":enable='between(t,{tm['start']},{tm['end']})'"
                     f":alpha='{fade}'")
        if tm["end"] < duration:
            parts.append(f"{base}:fontcolor=0xFFF3DC"
                         f":enable='between(t,{tm['end']},{duration})'"
                         f":alpha='1'")
    return ",".join(parts)


def render_with_meta(job, lines, out_dir, line_seconds=None,
                     audio_path=None, out_name=None):
    """audio_path mile toh wahi asal audio (ACE-Step gaya gaana) reel
    mein lagega. Shayari/bakchodi mein Edge TTS voiceover + ducked
    bed, segment lambai asal boli gayi awaaz se banti hai. Baaki
    chord music-bed. out_name file ka naam badalta hai (v2 jaisi)."""
    os.makedirs(out_dir, exist_ok=True)
    stem = out_name or job["id"]
    # ---- voiceover pehle, taaki timing awaaz se bane
    voice_parts, voice_err = None, None
    want_voice = (job["kind"] in VOICE_PROFILES and not audio_path
                  and line_seconds is None
                  and os.environ.get("REEL_FACTORY_NO_VOICE") != "1"
                  and os.environ.get("REEL_FACTORY_NO_NET") != "1")
    if want_voice:
        try:
            voice_parts = synth_voice(
                lines, job["kind"], os.path.join(out_dir, "assets"))
        except Exception as e:
            voice_err = str(e)
    audio_dur = None
    if audio_path and os.path.exists(audio_path):
        try:
            from media_probe import probe_audio
            _pr = probe_audio(audio_path)
            if _pr.get("ok") and _pr.get("duration"):
                audio_dur = float(_pr["duration"])
        except Exception:
            audio_dur = None
    if audio_dur and lines:
        # Poora gaana video mein — 60s gaana 15s par kaatna nahi.
        each = audio_dur / len(lines)
        durations = [round(each + (0.30 if i else 0), 3)
                     for i in range(len(lines))]
    elif voice_parts:
        durations = [round(max(2.8, VOICE_LEAD + p["duration"]
                               + (MISRA_PAUSE if i < len(lines) - 1
                                  else LAST_HOLD)), 3)
                     for i, p in enumerate(voice_parts)]
    else:
        durations = [line_seconds or line_duration(l) for l in lines]
    bgs, bg_source = backgrounds(job, len(lines), out_dir, lines)
    tmp = tempfile.mkdtemp(prefix="reel_factory_")
    xfade = 0.30
    total = sum(durations) - xfade * (len(durations) - 1)
    # ---- audio pehle taiyaar, gate usi par faisla karega
    if audio_path and os.path.exists(audio_path):
        wav = audio_path
        audio_meta = {"kind": "ace-step-generated-song",
                      "file": audio_path, "voice": True,
                      "note": "ACE-Step se gaya gaana, reel mein laga"}
    else:
        bed_wav = os.path.join(tmp, "bed.wav")
        bed_durs = [d - (xfade if i else 0)
                    for i, d in enumerate(durations)]
        audio_meta = make_music_bed(
            job["kind"], bed_durs, bed_wav,
            gain=BED_GAIN_WITH_VOICE if voice_parts else 1.0)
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
                "voice_offsets": offsets,
                "misra_pause_sec": MISRA_PAUSE,
                "mix_peak": mix_voice_and_bed(voice_parts, offsets,
                                              bed_wav, total, wav),
                "note": "asal awaaz + ducked music-bed, echo nahi"})
        else:
            audio_meta["voice"] = False
            if voice_err:
                audio_meta["voice_error"] = voice_err
    gate = quality_gate(bgs, lines, job["kind"], audio_meta,
                        bg_source=bg_source)
    segments = []
    for i, (line, dur) in enumerate(zip(lines, durations)):
        frame = _overlay_pill(bgs[i].copy(), job, i, len(lines))
        bg_png = os.path.join(out_dir, f"{stem}-{i}.png")
        frame.save(bg_png)
        seg = os.path.join(tmp, f"seg{i}.mp4")
        frames = int(dur * 30)
        zoom_in = i % 2 == 0
        z = (f"min(1+{0.11 / frames:.6f}*on,1.11)" if zoom_in
             else f"max(1.11-{0.11 / frames:.6f}*on,1.0)")
        pan = 46 if i % 2 == 0 else -46
        timings = (word_timings(line, dur, VOICE_LEAD,
                                voice_parts[i]["duration"])
                   if voice_parts else None)
        vf = (f"scale=1350:2400:flags=lanczos,zoompan=z='{z}'"
              f":x='iw/2-(iw/zoom/2)+{pan}*(on/{frames}-0.5)'"
              f":y='ih/2-(ih/zoom/2)-30*(on/{frames}-0.5)'"
              f":d={frames}:s=1080x1920:fps=30"
              + "," + _drawtext_chain(job, line, dur, tmp, timings)
              + ",unsharp=5:5:0.55:5:5:0.0,eq=saturation=1.06:contrast=1.02,format=yuv420p")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", bg_png,
                        "-vf", vf, "-t", str(dur), "-c:v", "libx264",
                        "-crf", "17", "-preset", "medium", seg], check=True)
        segments.append(seg)
    # crossfade chain (fadeblack dip) — text scene ghost nahi hota
    inputs = []
    for s in segments:
        inputs += ["-i", s]
    filt, prev, offset = [], "0:v", 0.0
    for i in range(1, len(segments)):
        offset += durations[i - 1] - xfade
        out = f"vx{i}"
        filt.append(f"[{prev}][{i}:v]xfade=transition=fadeblack"
                    f":duration={xfade}:offset={offset:.2f}[{out}]")
        prev = out
    mp4 = os.path.join(out_dir, stem + ".mp4")
    # awaaz wali reel: halki loudnorm (LRA kam, bed pump na kare) +
    # aakhir mein naram fade; gaana/bed par purani setting
    if audio_path:
        af = ("loudnorm=I=-14:TP=-1.5:LRA=11,"
              f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2")
    elif voice_parts:
        af = ("loudnorm=I=-15:TP=-1.5:LRA=7,"
              f"afade=t=out:st={max(total - 0.9, 0):.2f}:d=0.9")
    else:
        af = "loudnorm=I=-14:TP=-1.5:LRA=11"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-i", wav,
                    "-filter_complex", ";".join(filt) + f";[{prev}]format=yuv420p[vout]",
                    "-map", "[vout]", "-map", f"{len(segments)}:a",
                    "-c:v", "libx264", "-crf", "17", "-preset", "medium",
                    # loudnorm 96kHz kar deta hai — phone-safe 48kHz pakka
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-af", af,
                    "-t", f"{total:.2f}", "-movflags", "+faststart", mp4],
                   check=True)
    return {"file": mp4, "duration_sec": round(total, 2),
            "background_source": bg_source, "quality": gate,
            "audio": audio_meta,
            "status": "preview-ready" if gate["ok"]
                      else "preview-blocked-quality"}


def render(job, lines, out_dir, seconds_per_line=None):
    return render_with_meta(job, lines, out_dir,
                            line_seconds=seconds_per_line)["file"]


def run(out_dir, only=None, out_name=None):
    os.makedirs(out_dir, exist_ok=True)
    manifest = {"posting": "BAND — 16 Dec taala, final OK ke baad hi",
                "reels": []}
    for job in QUEUE:
        if only and job["id"] != only:
            continue
        lines, src = script_lines(job)
        ace_job, audio_path = None, None
        if job["kind"] == "song":
            # pehle se gaya gaana pada ho toh quota dobara mat jalao
            prev_path = os.path.join(out_dir, "ace-song-job.json")
            if os.path.exists(prev_path):
                try:
                    prev = json.load(open(prev_path))
                except Exception:
                    prev = {}
                if prev.get("status") == "audio-ready" and \
                        prev.get("audio_file") and \
                        os.path.exists(prev["audio_file"]):
                    ace_job, audio_path = prev, prev["audio_file"]
                elif prev.get("status") == "error" and \
                        os.environ.get("ACE_ENABLED") != "true":
                    # pichli asal koshish ka error dry-run se mat mitao
                    ace_job = prev
            if ace_job is None:
                ace_job = ace_submit(ace_payload(lines), out_dir)
                if ace_job.get("status") == "audio-ready":
                    audio_path = ace_job.get("audio_file")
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
                 "word_timing": "word-by-word cumulative reveal"}
        if job["kind"] == "song":
            entry["ace"] = ace_job["status"]
            entry["note"] = (
                "ACE-Step gaya gaana reel mein laga hai"
                if audio_path else
                "preview chord music-bed par hai; asal gaya gaana "
                "ACE-Step job se aayega (HF token quota) — gaya "
                "gaana hone ka daava nahi")
        try:
            from storage_archive import archive_file
            entry["archive"] = archive_file(
                meta["file"], caption=job["id"],
                manifest_path=os.path.join(out_dir, "archive-manifest.json"))
        except Exception as e:
            entry["archive"] = {"status": f"archive jaanch fail: {e}"[:200]}
        manifest["reels"].append(entry)
        print(job["id"], entry["status"], src, meta["background_source"],
              "detail", meta["quality"]["bg_detail"])
    json.dump(manifest, open(os.path.join(out_dir, "manifest.json"), "w"),
              ensure_ascii=False, indent=2)
    return manifest


if __name__ == "__main__":
    # istemaal: reel_factory.py [out_dir] [--only snap-shayari]
    #           [--out-name snap-shayari-v2] [--force-image]
    args = sys.argv[1:]
    only = out_name = None
    if "--force-image" in args:
        os.environ["REEL_FACTORY_FORCE_IMAGE"] = "1"
        args.remove("--force-image")
    for flag in ("--only", "--out-name"):
        if flag in args:
            i = args.index(flag)
            if flag == "--only":
                only = args[i + 1]
            else:
                out_name = args[i + 1]
            del args[i:i + 2]
    out = args[0] if args else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "output",
        "reel_queue_14dec_v2")
    run(os.path.abspath(out), only=only, out_name=out_name)
